"""What the doors of a plan say about its scale.

A house door is about 2 ft 6 in. wide wherever it is drawn, so the swings of the doors measure the drawing: a quarter circle
with a leaf from its centre is a door, and its radius is the leaf. Where the scale note is missing, misread, or the sheet was
printed at another size, the doors come out far too wide or too narrow, and that is said. The rule and its limits are BidLine's
own, set from house plans corrected by hand: with three doors or more the middle width lay between 2.1 and 2.9 ft on all of them.
Nothing is changed here; read() only reports."""
import numpy as np

LEAF = 2.6                      # ft, between the 2'-6" and 2'-8" doors of a house
FITS = (2.0, 3.3)               # ft: a middle door width in here backs the scale up
OFF = (1.8, 3.6)                # ft: outside this the scale is doubted
SCALES = (4.5, 6.75, 9, 13.5, 18, 27, 36, 54, 72)          # points to a foot of the usual drawing scales
INCH = {4.5: '1/16"', 6.75: '3/32"', 9: '1/8"', 13.5: '3/16"', 18: '1/4"', 27: '3/8"', 36: '1/2"', 54: '3/4"', 72: '1"'}


def label(q):
    """The scale the doors point to, in words."""
    return f"{INCH[q['ppf']]} = 1'-0\"" if q.get("usual", True) and q["ppf"] in INCH else f"about 1 in. = {72 / q['ppf']:.1f} ft"


def _curve(p0, p1, p2, p3, n=7):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def _circle(P):
    """(centre, radius, farthest a point lies off it) of the circle through the points, by least squares."""
    A = np.c_[2 * P, np.ones(len(P))]
    (cx, cy, k), *_ = np.linalg.lstsq(A, (P ** 2).sum(1), rcond=None)
    c = np.array([cx, cy])
    r = float(np.sqrt(max(k + cx * cx + cy * cy, 0)))
    return c, r, float(np.abs(np.hypot(*(P - c).T) - r).max())


def _chains(E, L, short=40.0):
    """Arcs drawn as runs of short straight pieces: the points of each run of five pieces or more that bends one way."""
    idx = np.flatnonzero((L < short) & (L > 0.2))
    if len(idx) < 5 or len(idx) > 60000:
        return []
    at = {}
    for i in idx:
        for k in (0, 2):
            at.setdefault((round(E[i, k] * 4), round(E[i, k + 1] * 4)), []).append((int(i), k))
    far = lambda i, k: (round(E[i, 2 - k] * 4), round(E[i, 3 - k] * 4))          # the other end of piece i, entered at end k
    used, out = set(), []
    for i in map(int, idx):
        if i in used:
            continue
        chain = [(i, 0)]
        used.add(i)
        for back in (False, True):
            j, k = (i, 2) if back else (i, 0)
            while True:
                here = at.get(far(j, k), [])
                nxt = [q for q in here if q[0] not in used]
                if len(here) != 2 or len(nxt) != 1:
                    break
                j, k = nxt[0]
                used.add(j)
                if back:
                    chain.insert(0, (j, 2 - k))
                else:
                    chain.append((j, k))
        if len(chain) < 5:
            continue
        P = np.array([E[chain[0][0], chain[0][1]:chain[0][1] + 2]] + [E[j, 2 - k:4 - k] for j, k in chain], float)
        d = np.diff(P, axis=0)
        turn = d[:-1, 0] * d[1:, 1] - d[:-1, 1] * d[1:, 0]
        if (turn > 0).all() or (turn < 0).all():
            out.append(P)
    return out


def swings(drawings, least=55):
    """[(centre x, centre y, radius)] in points: the door swings among a page's drawings. least: degrees a door has to stand open."""
    arcs, ends = [], []
    for d in drawings:
        if d.get("type") == "f":
            continue
        run = []
        for it in list(d["items"]) + [("end",)]:
            if it[0] == "c":
                q = [np.array((p.x, p.y), float) for p in it[1:5]]
                if run and np.hypot(*(q[0] - run[-1][3])) > 0.6:
                    arcs.append(run)
                    run = []
                run.append(q)
                continue
            if run:
                arcs.append(run)
                run = []
            if it[0] == "l":
                ends.append((it[1].x, it[1].y, it[2].x, it[2].y))
            elif it[0] == "qu":                     # a leaf drawn as a thin four-sided shape
                c4 = [it[1].ul, it[1].ur, it[1].lr, it[1].ll]
                ends += [(u.x, u.y, v.x, v.y) for u, v in zip(c4, c4[1:] + c4[:1])]
            elif it[0] == "re":
                r = it[1]
                ends += [(r.x0, r.y0, r.x1, r.y0), (r.x1, r.y0, r.x1, r.y1), (r.x1, r.y1, r.x0, r.y1), (r.x0, r.y1, r.x0, r.y0)]
    E = np.array(ends, float).reshape(-1, 4)
    if not len(E):
        return []
    L = np.hypot(E[:, 2] - E[:, 0], E[:, 3] - E[:, 1])
    out = []
    for P in [np.vstack([_curve(*q) for q in run]) for run in arcs] + _chains(E, L):
        if len(P) < 5:
            continue
        c, r, off = _circle(P)
        if not 4 < r < 400 or off > 0.03 * r + 0.3:
            continue
        a = np.unwrap(np.arctan2(P[:, 1] - c[1], P[:, 0] - c[0]))
        if not np.radians(least) < abs(a[-1] - a[0]) < np.radians(100):
            continue
        near = 0.15 * r + 1.5               # the leaf: a line about as long as the radius that starts at the centre
        leaf = (np.abs(L - r) < 0.15 * r + 1) & ((np.hypot(E[:, 0] - c[0], E[:, 1] - c[1]) < near) | (np.hypot(E[:, 2] - c[0], E[:, 3] - c[1]) < near))
        if leaf.any() and not any(abs(c[0] - x) < 2 and abs(c[1] - y) < 2 and abs(r - q) < 2 for x, y, q in out):
            out.append((float(c[0]), float(c[1]), r))
    return out


def read(s, drawings):
    """{"n": doors, "ft": their middle width at the sheet's scale, "fits": True, False or None, "ppf": the usual scale the doors
    point to, or their own figure with "usual" False on a reduced or enlarged print} for a sheet with walls and a scale, or None with fewer than three doors in its plans."""
    walls, ppf = s.get("walls") or [], s.get("ppf")
    if len(walls) < 4 or not ppf:
        return None
    xs = [v for w in walls for v in ((w["p"][0][0], w["p"][1][0]) if w["o"] == "x" else (w["a"], w["b"]) if w["o"] == "h" else (w["c"],))]
    ys = [v for w in walls for v in ((w["p"][0][1], w["p"][1][1]) if w["o"] == "x" else (w["a"], w["b"]) if w["o"] == "v" else (w["c"],))]
    pad = 3 * ppf
    r = np.array([q[2] for q in swings(drawings) if min(xs) - pad < q[0] < max(xs) + pad and min(ys) - pad < q[1] < max(ys) + pad and q[2] > 6])
    if len(r) < 3:
        return None
    r = r[r >= 0.75 * np.percentile(r, 80)]                # pairs of narrow leaves on closets and cabinets are not the usual door
    if len(r) < 3:
        return None
    ft = float(np.median(r)) / ppf
    fits = True if FITS[0] <= ft <= FITS[1] else False if not OFF[0] <= ft <= OFF[1] and len(r) >= 4 else None
    own = float(np.median(r)) / LEAF
    best = min(SCALES, key=lambda v: abs(np.log(own / v)))
    usual = abs(best / own - 1) < 0.06             # else the sheet is a reduced or enlarged print, and the doors give its size roughly
    return {"n": int(len(r)), "ft": round(ft, 2), "fits": fits, "ppf": best if usual else round(own, 2), "usual": usual}


def alone(leaves):
    """Points to a foot for plans with no scale written on them, from the leaves of their doors in points, or None. Doors come
    in widths two inches apart and most in a house are 2 ft 2 in. to 3 ft 1 in., so at the right scale nearly every leaf is
    such a width. The usual scales are tried first. A reduced print has a scale of its own: that one is only believed when four
    widths or more agree on it."""
    r = np.sort([v for v in leaves if v > 4])
    if len(r) < 5:
        return None
    groups = [(float(np.median(g)), len(g)) for g in np.split(r, np.flatnonzero(np.diff(r) > 0.012 * r[:-1]) + 1) if len(g) >= 2]
    if sum(n for _, n in groups) < 5:
        return None
    large = 0.75 * np.percentile(r, 80)
    middle = float(np.median(r[r >= large]))

    def explained(ppf):
        """(share of the leaves that are a made width at this scale, how many widths)"""
        inch = [(12 * v / ppf, n) for v, n in groups if 11 <= 12 * v / ppf <= 45]
        hits = [n for v, n in inch if abs(v / (2 * round(v / 2)) - 1) < 0.009]
        return sum(hits) / max(sum(n for _, n in inch), 1), len(hits)

    usual = max(((*explained(v), v) for v in SCALES if 26 <= 12 * middle / v <= 37), default=(0,))
    if usual[0] >= 0.8:
        return float(usual[-1])
    main = max((g for g in groups if g[0] >= large), key=lambda g: g[1], default=None)
    if not main:
        return None
    own = sorted(((*explained(12 * main[0] / v), 12 * main[0] / v) for v in (28, 30, 32, 34, 36)), reverse=True)
    own = [q for q in own if q[0] >= 0.9 and q[1] >= 4]
    return own[0][-1] if own and (len(own) == 1 or own[0][0] > own[1][0] + 0.05) else None
