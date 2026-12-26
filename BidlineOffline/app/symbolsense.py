"""Recognizes what is drawn on a floor plan: doors, windows, plumbing fixtures, stairs, elevators, furniture.

Reads line work, not pictures. Every stroke gets features from its own shape and the strokes round it, a boosted-tree
model names each stroke, and strokes of one name that sit together become one counted symbol. All lengths in feet.
Rotation and mirroring do not change the features. Layer names are not used, so a flattened PDF reads the same.
"""
import math, os
import numpy as np

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "symbolsense", "symbols.npz")
LINE, CURVE, ROUND = 0, 1, 2
NEAR = 40               # strokes looked at round each stroke
RADII = (0.4, 1.2, 3.0)
JOIN_FT = {"window": 0.35, "stairs": 1.3, "elevator": 1.0}
JOIN_DEFAULT = 0.5
MAX_STROKES = 60000
# Only what proved right at least three times in four on projects the model had never seen. The rest stays unreported.
REPORTED = ("door", "double door", "sliding door", "window", "sink", "toilet", "urinal", "range", "refrigerator",
            "stairs", "elevator")
ELEVATOR_FT = 4.0       # a shaft is at least this wide; the smaller crossed boxes are showers
SURE = {"stairs": 0.5}      # how sure the final check must be; 0.4 for the rest, where 86% still proved right
SURE_DEFAULT = 0.4


def strokes(drawings, ppf, exclude=()):
    """PDF paths as strokes in feet: [(kind, points)]. A run of joined curves is one stroke; a rectangle is four."""
    out = []
    def line(a, b):
        out.append((LINE, np.array([[a.x, a.y], [b.x, b.y]]) / ppf))
    def flush(run):
        if run:
            p = np.array(run) / ppf
            closed = np.hypot(*(p[0] - p[-1])) < 0.02
            out.append((ROUND if closed else CURVE, p))
    for d in drawings:
        r = d["rect"]
        if any(b[0] <= r.x0 and r.x1 <= b[2] and b[1] <= r.y0 and r.y1 <= b[3] for b in exclude):
            continue
        run = []
        for it in d["items"]:
            if it[0] == "c":
                p0, p1, p2, p3 = [np.array((q.x, q.y)) for q in it[1:5]]
                if run and np.hypot(*(run[-1] - p0)) > 0.02 * ppf:
                    flush(run); run = []
                t = np.linspace(0, 1, 7)[:, None]
                b = (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3
                run += list(b if not run else b[1:])
                continue
            flush(run); run = []
            if it[0] == "l":
                line(it[1], it[2])
            elif it[0] in ("re", "qu"):
                q = it[1].quad if it[0] == "re" else it[1]
                for a, b in ((q.ul, q.ur), (q.ur, q.lr), (q.lr, q.ll), (q.ll, q.ul)):
                    line(a, b)
        flush(run)
    return [s for s in out if np.ptp(s[1], axis=0).max() > 0.005]


def _table(st):
    """Per stroke: samples (n x 5 x 2), length, chord, direction, radius, turn."""
    n = len(st)
    P, L, chord, ang, rad, turn, kind = np.zeros((n, 5, 2)), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n, int)
    for i, (k, p) in enumerate(st):
        kind[i] = k
        seg = np.hypot(*np.diff(p, axis=0).T)
        s = np.r_[0, np.cumsum(seg)]
        L[i] = s[-1]
        q = np.linspace(0, s[-1], 5)
        P[i, :, 0], P[i, :, 1] = np.interp(q, s, p[:, 0]), np.interp(q, s, p[:, 1])
        d = P[i, 4] - P[i, 0]
        chord[i] = math.hypot(*d)
        ang[i] = math.atan2(d[1], d[0]) % math.pi
        if k == ROUND:
            P[i, 2] = p[:-1].mean(0)            # a circle is placed by its center
            rad[i], turn[i] = np.ptp(p, axis=0).mean() / 2, 2 * math.pi
        elif k == CURVE:
            v = np.diff(p, axis=0)
            a = np.unwrap(np.arctan2(v[:, 1], v[:, 0]))
            turn[i] = abs(a[-1] - a[0]) * len(v) / max(len(v) - 1, 1)
            rad[i] = L[i] / turn[i] if turn[i] > 0.05 else 50.0
    return P, L, chord, ang, np.minimum(rad, 50), turn, kind


def _groups(P, L, reach, skip):
    """Strokes that touch, numbered; strokes in skip stay alone."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    n = len(P)
    own = np.repeat(np.arange(n), 5)
    ok = ~skip[own]
    if not ok.any():
        return np.arange(n)
    pts, who = P.reshape(-1, 2)[ok], own[ok]
    # points in one small cell are together already, so only one of each cell looks further: hatching stays quick
    _, first, cell = np.unique(np.floor(pts / (reach / 6)).astype(np.int64) @ (1 << 32, 1), return_index=True, return_inverse=True)
    cell = cell.ravel()
    pr = who[first][cKDTree(pts[first]).query_pairs(reach, output_type="ndarray")]
    a, b = np.r_[pr[:, 0], who], np.r_[pr[:, 1], who[first][cell]]
    return connected_components(coo_matrix((np.ones(len(a)), (a, b)), (n, n)), False)[1]


TOUCH = ((0.07, 5.0), (0.25, 8.0))      # how close counts as touching, and the longest line that may tie strokes together


def _look(st):
    """What both looks need: the stroke table and which strokes touch at each reach."""
    t = _table(st)
    return t, [_groups(t[0], t[1], reach, t[1] > longest) for reach, longest in TOUCH]


def features(st, look=None):
    """One row per stroke."""
    from scipy.spatial import cKDTree
    (P, L, chord, ang, rad, turn, kind), touch = look or _look(st)
    n = len(st)
    curve, rnd = kind == CURVE, kind == ROUND
    X = [kind == LINE, curve, rnd, np.log1p(L), chord / np.maximum(L, 1e-6), rad, turn]
    # the strokes nearest its middle, by their nearest sample point
    mid = P[:, 2]
    own = np.repeat(np.arange(n), 5)
    k = min(NEAR * 2, 5 * n)
    dist, at = cKDTree(P.reshape(-1, 2)).query(mid, k=k)
    dist, at = dist.reshape(n, -1), at.reshape(n, -1)
    who = own[at]
    other = who != np.arange(n)[:, None]
    dl = np.abs(ang[who] - ang[:, None])
    dl = np.minimum(dl, math.pi - dl)
    par, perp = dl < 0.05, np.abs(dl - math.pi / 2) < 0.05
    lw = L[who]
    for r in RADII:
        m = other & (dist < r)
        c = np.maximum(m.sum(1), 1)
        X += [m.sum(1), (m & (kind[who] == CURVE)).sum(1), (m & rnd[who]).sum(1), (m & par & (kind[who] == LINE)).sum(1) / c,
              (m & perp & (kind[who] == LINE)).sum(1) / c, np.where(m, np.log1p(lw), 0).sum(1) / c, np.where(m, lw, 0).max(1)]
    X.append(np.minimum(dist[:, -1], 10))       # how crowded it is here
    for want, own_val in ((CURVE, rad), (ROUND, rad)):      # nearest curve and nearest circle: how far, how big, how long
        m = other & (kind[who] == want)
        j = m.argmax(1)
        has = m.any(1)
        i = np.arange(n)
        X += [np.where(has, dist[i, j], 10), np.where(has, own_val[who[i, j]], 0), np.where(has, turn[who[i, j]], 0)]
    # nearest parallel line: spacing and length against its own
    m = other & par & (kind[who] == LINE)
    j, i = m.argmax(1), np.arange(n)
    X += [np.where(m.any(1), dist[i, j], 10), np.where(m.any(1), lw[i, j] / np.maximum(L, 0.01), 0).clip(0, 20)]
    # what it touches, without the long lines that tie a whole plan together
    for lab in touch:
        g = lab.max() + 1
        size = np.bincount(lab, minlength=g)
        lo, hi = np.full((g, 2), 1e9), np.full((g, 2), -1e9)
        for q in range(5):
            np.minimum.at(lo, lab, P[:, q]); np.maximum.at(hi, lab, P[:, q])
        w = np.sort(hi - lo, 1)
        tot = np.bincount(lab, L, g)
        X += [np.log1p(size[lab]), w[lab, 0], w[lab, 1], np.bincount(lab, curve, g)[lab], np.bincount(lab, rnd, g)[lab],
              np.log1p(tot[lab]), np.bincount(lab, np.where(curve, rad, 0), g)[lab] / np.maximum(np.bincount(lab, curve, g)[lab], 1),
              np.hypot(*(mid - (lo + hi)[lab] / 2).T)]
    return np.stack([np.asarray(x, np.float32) for x in X], 1)


_cache = {}


def load(path=MODEL):
    """The three models of the file: first look, second look, and the check of each finished symbol."""
    if path not in _cache:
        with np.load(path, allow_pickle=False) as z:
            _cache[path] = {part: {k.split("/")[1]: z[k] for k in z.files if k.startswith(part + "/")} for part in ("first", "second", "check")}
    return _cache[path]


def context(st, X, p, look=None):
    """Second look: what the first look called the strokes this one touches and the ones round it."""
    from scipy.spatial import cKDTree
    (P, L, *_), touch = look or _look(st)
    w = np.sqrt(np.maximum(L, 0.02))
    out = [X, p]
    for lab in touch:
        tot = np.bincount(lab, w)
        out.append(np.stack([np.bincount(lab, w * q) / tot for q in p.T], 1)[lab])
    n = len(st)
    k = min(16, n)
    dist, at = cKDTree(P[:, 2]).query(P[:, 2], k=k)
    dist, at = dist.reshape(n, k), at.reshape(n, k)
    v = w[at] * np.exp(-dist)
    out.append((p[at] * v[..., None]).sum(1) / v.sum(1)[:, None])
    return np.concatenate(out, 1).astype(np.float32)


def name_strokes(st, m):
    look = _look(st)
    X = features(st, look)
    return predict(context(st, X, predict(X, m["first"]), look), m["second"])


def symbol_row(sym, st, p, classes):
    """What the final check looks at: the symbol's name, size, make-up and how sure its strokes are."""
    ix = sym["strokes"]
    x0, y0, x1, y1 = sym["bbox"]
    k = [st[i][0] for i in ix]
    q = p[ix].mean(0)
    L = [np.hypot(*np.diff(st[i][1], axis=0).T).sum() for i in ix]
    return [classes.index(sym["kind"]), sym["confidence"], min(x1 - x0, y1 - y0), max(x1 - x0, y1 - y0), len(ix), k.count(CURVE), k.count(ROUND),
            sum(L), max(L), *q]


def predict(X, m):
    """Class probabilities. Trees are stored end to end: feature (-1 at a leaf), cut, left, right, value.

    Each tree sorts the rows into its leaves, a pile at a time, which on a sheet of 50,000 strokes is several times
    faster than walking every row down every tree."""
    n, K = len(X), len(m["classes"])
    two = len(m["base"]) == 1               # a yes/no model keeps one score, for its second class
    s = np.zeros((K, n)) + (np.array([0.0, m["base"][0]]) if two else m["base"].astype(float))[:, None]
    cols = np.ascontiguousarray(X.T)
    feat, left, right, value, cut = *(m[k].tolist() for k in ("feat", "left", "right", "value")), m["cut"]
    every = np.arange(n)
    for t, start in enumerate(m["start"].tolist()):
        score = s[1 if two else t % K]
        piles = [(start, every)]
        while piles:
            at, rows = piles.pop()
            f = feat[at]
            if f < 0:
                score[rows] += value[at]
                continue
            low = cols[f][rows] <= cut[at]
            for side, pile in ((left, rows[low]), (right, rows[~low])):
                if len(pile):
                    piles.append((start + side[at], pile))
    s = s.T
    p = np.exp(s - s.max(1, keepdims=True))
    return p / p.sum(1, keepdims=True)


def group(st, name, prob, classes, least=0.5):
    """Symbols from named strokes: [{kind, bbox (ft), strokes, confidence}]."""
    P, L = _table(st)[:2]
    out = []
    for c in classes:
        if c in ("none", "wall", "furniture"):
            continue
        ix = np.nonzero(name == c)[0]
        if not len(ix):
            continue
        lab = _groups(P[ix], L[ix], JOIN_FT.get(c, JOIN_DEFAULT), np.zeros(len(ix), bool))
        for g in range(lab.max() + 1):
            m = ix[lab == g]
            conf = float(np.average(prob[m], weights=np.maximum(L[m], 0.05)))
            pts = P[m].reshape(-1, 2)
            lo, hi = pts.min(0), pts.max(0)
            if conf < least or (hi - lo).max() < 0.7:
                continue
            out.append({"kind": c, "bbox": [*lo, *hi], "strokes": m, "confidence": round(conf, 2)})
    return out


def find(st, m, sure=None):
    """Symbols among the strokes, each passed by the final check. sure: one cutoff for every kind instead of SURE."""
    p = name_strokes(st, m)
    classes = [str(c) for c in m["second"]["classes"]]
    got = group(st, np.array(classes)[p.argmax(1)], p.max(1), classes, 0.0)
    if got:
        ok = predict(np.array([symbol_row(s, st, p, classes) for s in got], np.float32), m["check"])
        yes = list(m["check"]["classes"]).index("yes")
        for s, q in zip(got, ok):
            s["confidence"] = round(float(q[yes]), 2)
    return [s for s in got if s["confidence"] >= (SURE.get(s["kind"], SURE_DEFAULT) if sure is None else sure)]


def read(drawings, ppf, exclude=()):
    """Symbols on a sheet, boxes in points: [{kind, bbox, confidence}]."""
    if not os.path.exists(MODEL) or not ppf or ppf >= 36:       # half-inch scale and up is details, not a plan
        return []
    st = strokes(drawings, ppf, exclude)
    if len(st) < 10 or len(st) > MAX_STROKES:
        return []
    m = load()
    return [{"kind": s["kind"], "bbox": [round(float(v) * ppf, 1) for v in s["bbox"]], "confidence": s["confidence"]}
            for s in find(st, m) if s["kind"] in REPORTED
            and not (s["kind"] == "elevator" and min(s["bbox"][2] - s["bbox"][0], s["bbox"][3] - s["bbox"][1]) < ELEVATOR_FT)]
