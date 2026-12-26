"""New walls of a remodel that are filled in: gray or black strips as thick as a wall, found on the picture of the sheet.

Reading walls from lines alone misses them where a new wall is short, drawn in one piece with others, or crowded by fixtures.
What says that a fill means new is the key on the sheet, or that no plan of the house as it is has walls in it."""
import copy

import numpy as np

SLIM, FAT = 2.6, 14.0           # inches: the thickness of a filled wall
SHORT = 1.4                     # feet: longer than any wall is thick
ZOOM = 3                        # oldwalls.picture: dots to the point


def tone(px, share=0.55):
    """The one gray (0 black to 255 white) that fills most of a sample, or None: open, hatched and speckled ones have none."""
    if px.size < 12:
        return None
    n = np.bincount(px.ravel(), minlength=256)
    near = np.convolve(n, np.ones(9), "same")
    v = int(near.argmax())
    if near[v] >= share * px.size and (v < 240 or near[v] >= 0.9 * px.size):
        return v if v < 240 else None
    n[240:] = 0                 # a sample cut wider than its box: the fill must still stand as one solid block
    v = int(np.convolve(n, np.ones(9), "same").argmax())
    solid = (np.abs(px.astype(int) - v) <= 4).mean(0) > 0.85
    return v if px.ndim == 2 and solid.sum() >= max(12, 0.25 * px.shape[1]) else None


def _mask(img, t):
    return img < 70 if t < 60 else np.abs(img.astype(int) - t) <= 7


def _pen(rows):
    """How many rows out from a strip the line along its side is drawn, or 0 when there is none. rows: nearest first."""
    if not rows.shape[0]:
        return 0
    first = rows[:2].any(0)
    if first.mean() < 0.5:
        return 0
    return int(np.median([(rows[:, i].argmin() if not rows[:, i].all() else rows.shape[0]) if rows[0, i] else 1 + (rows[1:, i].argmin() if not rows[1:, i].all() else rows.shape[0] - 1)
                          for i in np.nonzero(first)[0][::3]]))


def _straight(on, long):
    """A shape cut where its top or bottom steps: walls in line that differ in thickness, or lie a little beside each other."""
    top, low = on.argmax(0), on.shape[0] - on[::-1].argmax(0)
    out, at = [], 0
    n = on.shape[1]
    for i in range(1, n + 1):
        if i == n or abs(int(top[i]) - int(top[at])) > 2 or abs(int(low[i]) - int(low[at])) > 2:
            if i - at >= 0.6 * long:
                y0, y1 = int(np.median(top[at:i])), int(np.median(low[at:i]))
                if on[y0:y1, at:i].mean() > 0.8:
                    out.append((at, y0, i, y1))
            at = i
    return out


def _along_rows(m, n, close):
    """The mask closed (gaps under n dots filled) or opened (runs under n dots dropped) along its rows."""
    from scipy.ndimage import maximum_filter1d as grow, minimum_filter1d as shrink
    shift = -1 if n % 2 == 0 else 0
    m = np.asarray(m, np.uint8)
    for f, at in ((grow, 0), (shrink, shift)) if close else ((shrink, 0), (grow, shift)):
        m = f(m, n, axis=1, mode="constant", cval=0, origin=at)
    return m > 0


def _strips(m, dark, ppf, need):
    """The level strips of a mask: (x0, y0, x1, y1) in dots, with the lines along their sides. A thin line over the fill does
    not cut it."""
    from scipy import ndimage as N
    ft = ppf * ZOOM
    k = max(5, int(round(0.12 * ft)) | 1)
    long = int(round(SHORT * ft))
    pad = np.pad(m, ((0, 0), (k, k)))
    c = _along_rows(_along_rows(pad, k, True)[:, k:-k], long, False)
    lab, n = N.label(c)
    out = []
    H = m.shape[0]
    far = max(3, int(round(0.13 * ft)))
    for i, (r, q) in enumerate(N.find_objects(lab), 1):
        if r.stop - r.start < 4 or q.stop - q.start < long:
            continue
        for x0, y0, x1, y1 in _straight(lab[r, q] == i, long):
            x0, y0, x1, y1 = x0 + q.start, y0 + r.start, x1 + q.start, y1 + r.start
            up, down = _pen(dark[max(0, y0 - far):y0, x0:x1][::-1]), _pen(dark[y1:min(H, y1 + far), x0:x1])
            if y1 - y0 < 4 or need and not (up and down) or not SLIM / 12 * ft <= y1 - y0 + up + down <= FAT / 12 * ft:
                continue
            out.append((x0, y0 - up, x1, y1 + down))
    return out


def strips(img, t, ppf):
    """Walls (x0, y0, x1, y1, thickness) in points that are filled with one gray."""
    m, dark = _mask(img, t), img < max(40, t - 40)
    out = []
    for x0, y0, x1, y1 in _strips(m, dark, ppf, t >= 60):
        out.append((x0 / ZOOM, (y0 + y1) / 2 / ZOOM, x1 / ZOOM, (y0 + y1) / 2 / ZOOM, (y1 - y0) / ZOOM))
    for y0, x0, y1, x1 in _strips(m.T, dark.T, ppf, t >= 60):
        out.append(((x0 + x1) / 2 / ZOOM, y0 / ZOOM, (x0 + x1) / 2 / ZOOM, y1 / ZOOM, (x1 - x0) / ZOOM))
    return np.array(out, float).reshape(-1, 5)


def joined(new, have, ppf, by=0.7):
    """Those that belong to the plan: they meet its walls, or one another on the way there. A key, a scale bar and a filled
    title do not."""
    if not len(new) or not len(have):
        return new[:0]
    box = lambda w: (np.minimum(w[:, :2], w[:, 2:4]) - (w[:, 4:5] / 2), np.maximum(w[:, :2], w[:, 2:4]) + (w[:, 4:5] / 2))
    (a, b), (c, d) = box(new), box(have)
    meets = lambda a, b, c, d: ((a[:, None] < d[None] + by * ppf) & (b[:, None] > c[None] - by * ppf)).all(2)
    on, near = meets(a, b, c, d).any(1) | ((a > c.min(0) - 0.5 * ppf) & (b < d.max(0) + 0.5 * ppf)).all(1), meets(a, b, a, b)
    for _ in range(len(new)):
        more = on | (near & on[None]).any(1)
        if (more == on).all():
            break
        on = more
    # a chimney or a post drawn filled, standing by itself
    of = np.arange(len(new))
    while True:
        to = np.where(near, of[None], len(new)).min(1)
        if (to == of).all():
            break
        of = to
    touch = ((a[:, None] < d[None] + 0.2 * ppf) & (b[:, None] > c[None] - 0.2 * ppf)).all(2).any(1)
    for k in set(of.tolist()):
        g = of == k
        size = b[g].max(0) - a[g].min(0)
        if not touch[g].any() and size.max() < 4 * ppf and size.min() > 1.2 * ppf:
            on = on & ~g
    return new[on]


def _rows(walls, ppf):
    import planfix
    return np.array([[*(v for e in planfix.ends(w) for v in e), w["thick_in"] / 12 * ppf] for w in walls], float).reshape(-1, 5)


def _along(img, t, walls, ppf):
    """The stretches of the walls that were read which have this fill, also those too short to be found by themselves."""
    import planfix
    H, W = img.shape
    out = []
    for w in walls:
        P, n = planfix.along(w, ppf)
        a, b = (np.array(e, float) for e in planfix.ends(w))
        u = (b - a) / max(float(np.hypot(*(b - a))), 1e-9)
        s = np.linspace(-0.28, 0.28, 7) * w["thick_in"] / 12 * ppf
        q = P[:, None] + np.array([-u[1], u[0]]) * s[None, :, None]
        x, y = (q[..., 0] * ZOOM).astype(int), (q[..., 1] * ZOOM).astype(int)
        ok = (x >= 0) & (x < W) & (y >= 0) & (y < H)
        on = (_mask(img[y.clip(0, H - 1), x.clip(0, W - 1)], t) & ok).mean(1) >= 0.7
        for yes, i, j in planfix.runs(on.tolist()):
            if yes and (j - i) / n * w["len_ft"] >= 0.35:
                p0, p1 = a + (b - a) * i / n, a + (b - a) * j / n
                out.append((*p0, *p1, w["thick_in"] / 12 * ppf))
    return np.array(out, float).reshape(-1, 5)


def _glass(img, rows, ppf):
    """The windows in new walls: the gap between two filled pieces in line, with a line drawn along inside it. What stands
    there already between two new pieces is drawn open."""
    out = []
    for flat in (True, False):
        c, a, b = (1, 0, 2) if flat else (0, 1, 3)
        R = rows[np.abs(rows[:, 1] - rows[:, 3]) < 0.5] if flat else rows[np.abs(rows[:, 0] - rows[:, 2]) < 0.5]
        im = img if flat else img.T
        for r in R:
            near = [q for q in R if abs(q[c] - r[c]) < 0.3 * ppf and q[a] > r[b] - 0.2 * ppf and q[b] > r[b] + 0.2 * ppf]
            if not near:
                continue
            q = min(near, key=lambda q: q[a])
            gap, thick, mid = q[a] - r[b], min(q[4], r[4]), (q[c] + r[c]) / 2
            if not 1.2 * ppf <= gap <= 9 * ppf:
                continue
            px = im[max(0, int((mid - 0.3 * thick) * ZOOM)):int((mid + 0.3 * thick) * ZOOM) + 1, max(0, int((r[b] + 0.1 * gap) * ZOOM)):int((q[a] - 0.1 * gap) * ZOOM)]
            if px.size and (px < 215).mean(1).max() > 0.85:
                out.append((r[b], mid, q[a], mid, thick) if flat else (mid, r[b], mid, q[a], thick))
    return np.array(out, float).reshape(-1, 5)


def look(img, walls, ppf, only=None):
    """[{"tone", "walls": rows, "ft"}] for the fills of a plan: the one gray given, or the commonest ones that come in strips."""
    have = _rows(walls, ppf)
    if not len(have):
        return []
    lo, hi = np.minimum(have[:, :2], have[:, 2:4]).min(0) - 2 * ppf, np.maximum(have[:, :2], have[:, 2:4]).max(0) + 2 * ppf
    x0, y0 = (np.maximum(lo, 0) * ZOOM).astype(int)
    img = img[y0:int(hi[1] * ZOOM) + 1, x0:int(hi[0] * ZOOM) + 1]
    if not img.size:
        return []
    at = np.array([x0, y0, x0, y0, 0]) / ZOOM
    here = [{**w, "p": [[p[0] - at[0], p[1] - at[1]] for p in w["p"]]} if w["o"] == "x" else {**w, "c": w["c"] - at[int(w["o"] == "h")], "a": w["a"] - at[int(w["o"] != "h")], "b": w["b"] - at[int(w["o"] != "h")]} for w in walls]
    least = 3 * ppf * ppf * ZOOM * ZOOM * SLIM / 12             # dots in three feet of thin wall
    if only is None:
        n = np.bincount(img.ravel(), minlength=256)
        tones = [0] if n[:70].sum() > least else []
        for v in np.argsort(-n[70:236])[:12] + 70:
            if n[v] >= least and all(abs(int(v) - q) > 14 for q in tones):
                tones.append(int(v))
        tones = tones[:5]
    else:
        tones = [only]
    out = []
    for t in tones:
        w = joined(strips(img, t, ppf), have - at, ppf)
        ft = float(np.hypot(w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]).sum() / ppf)
        if len(w) and (only is not None or len(w) >= 2 and ft >= 6):
            w = np.concatenate([w, _along(img, t, here, ppf)])
            w = np.concatenate([w, _glass(img, w, ppf)]) + at
            out.append({"tone": int(t), "ft": round(ft, 1), "walls": np.round(w, 2).tolist()})
    return out


def alike(walls, fills, ppf):
    """More walls of a plan whose walls are filled in with one gray: when at least half of what was read has that fill, the
    other strips of it are walls too. Black is left out, for letters and the lines of a lot are black as well, and so is a gray
    that turns up nearly everywhere, such as the joints between pavers."""
    import wallsense
    have = _rows(walls, ppf)
    size = lambda q: float(np.hypot(q[:, 2] - q[:, 0], q[:, 3] - q[:, 1]).sum() / ppf) if len(q) else 0.0
    whole = size(have)
    for f in sorted(fills, key=lambda f: -f["ft"]):
        rows = np.array(f["walls"], float).reshape(-1, 5)
        if not 70 <= f["tone"] < 235 or not len(rows) or whole < 40 or size(wallsense._missing(have, rows, ppf)) > 0.5 * whole:
            continue
        more = wallsense._missing(rows, have, ppf)
        more = np.array([r for i, r in enumerate(more) if len(wallsense._missing([r], more[:i], ppf))]).reshape(-1, 5)       # a strip and what was seen along a wall beside it can say the same
        return wallsense.as_walls(more, ppf, min_ft=1.0) if 0 < size(more) <= 0.6 * whole else []
    return []


def put(walls, rows, ppf, rest=None):
    """The walls with the filled ones in them as new. A wall that was read is cut where the fill starts and ends; what was not
    read is added. rest: what the others are said to be (True: there already), or None to leave them as they are."""
    import planfix
    import wallsense
    have = _rows(walls, ppf)
    lines = [[float(v) for v in r[:4]] for r in rows]
    fat = [r[4] for r in rows]
    out = []
    for w in walls:
        P, n = planfix.along(w, ppf)
        on = np.zeros(n, bool)
        for q, t in zip(lines, fat):
            a, b = np.array(q[:2]), np.array(q[2:])
            u = (b - a) / max(float(np.hypot(*(b - a))), 1e-9)
            e = np.subtract(*map(np.array, reversed(planfix.ends(w))))
            if abs(e @ u) < 0.98 * np.hypot(*e):
                continue
            s, off = (P - a) @ u, np.abs((P - a) @ np.array([-u[1], u[0]]))
            on |= (off < max(0.12 * ppf, 0.2 * t)) & (s > -0.1 * ppf) & (s < np.hypot(*(b - a)) + 0.1 * ppf)
        for yes, i, j in planfix.runs(on.tolist()):
            q = planfix.part(copy.deepcopy(w), i / n, j / n, ppf)
            if yes:
                q.update(stays=False, filled=True)
                q.pop("gray", None)
            elif rest is not None:
                q["stays"] = rest
            out.append(q)
    more = wallsense._missing(rows, have, ppf) if len(have) else np.array(rows, float).reshape(-1, 5)
    if len(more):               # a strip and what was seen along a wall beside it can say the same
        more = np.array([r for i, r in enumerate(more) if len(wallsense._missing([r], more[:i], ppf))]).reshape(-1, 5)
    return out + [{**w, "stays": False, "filled": True} for w in wallsense.as_walls(more, ppf, min_ft=1.0)]


def agrees(walls, fill, ppf):
    """Whether the filled walls and the old plan tell the same story: a good part of the walls stand on the old plan and next to
    none of the filled ones does."""
    old = sum(w["len_ft"] for w in walls if w.get("stays"))
    on = sum(w["len_ft"] for w in put([{**w, "_was": w.get("stays")} for w in walls], fill["walls"], ppf) if w.get("filled") and w.get("_was"))
    rest = sum(w["len_ft"] for w in walls) - old
    return old >= 0.2 * (old + rest) and fill["ft"] >= 0.25 * rest and on <= 0.15 * fill["ft"]


HATCH = 4.5                     # points: hatching has its lines closer than this


def hatched(img, words, walls, ppf):
    """The picture with what is hatched in solid black and all else no darker than gray: the gaps between lines that run
    close together are closed, and what is then no thicker than a line is not hatching. Lettering is left out first."""
    from scipy.ndimage import maximum_filter1d as grow, minimum_filter1d as shrink
    out = np.maximum(img, 80)
    have = _rows(walls, ppf)
    if not len(have):
        return out
    lo, hi = np.minimum(have[:, :2], have[:, 2:4]).min(0) - 2 * ppf, np.maximum(have[:, :2], have[:, 2:4]).max(0) + 2 * ppf
    (x0, y0), (x1, y1) = (np.maximum(lo, 0) * ZOOM).astype(int), (hi * ZOOM).astype(int) + 1
    dark = (img[y0:y1, x0:x1] < 170).astype(np.uint8)
    if not dark.size:
        return out
    for w in words:
        a, b, c, d = (max(0, int(v * ZOOM) - o) for v, o in zip(w[:4], (x0, y0, x0, y0)))
        dark[b:d + 1, a:c + 1] = 0
    k, thick = int(HATCH * ZOOM), max(4, int(0.8 * SLIM / 12 * ppf * ZOOM))
    for f, n, off in ((grow, k, 0), (shrink, k, 0), (shrink, thick, 0), (grow, thick, -1 if thick % 2 == 0 else 0)):
        for ax in (0, 1):
            dark = f(dark, n, axis=ax, mode="constant", cval=1 if f is shrink and n == k else 0, origin=off)
    out[y0:y1, x0:x1][dark > 0] = 0
    return out


def same(a, b):
    return abs(a - b) <= 8


def share(f, walls, ppf):
    """Of the fill's feet that lie on walls already told apart, the share on walls called new; None when too few are."""
    import planfix
    rows = np.array(f["walls"], float).reshape(-1, 5)
    on = {True: 0.0, False: 0.0}
    for w in walls:
        if w.get("stays") is None:
            continue
        P, n = planfix.along(w, ppf)
        hit = np.zeros(n, bool)
        for q in rows:
            a, b = q[:2], q[2:4]
            u = (b - a) / max(float(np.hypot(*(b - a))), 1e-9)
            s, off = (P - a) @ u, np.abs((P - a) @ np.array([-u[1], u[0]]))
            hit |= (off < max(0.12 * ppf, 0.2 * q[4])) & (s > -0.1 * ppf) & (s < np.hypot(*(b - a)) + 0.1 * ppf)
        on[not w.get("stays")] += hit.sum() / n * w["len_ft"]
    return on[True] / (on[True] + on[False]) if on[True] + on[False] >= 6 else None


def proven(s, was, others=()):
    """The fill that means new on a sheet without a sample of it: a minority of the walls on this titled floor plan have it,
    the plan of the same floor as it is now (which must be in the set, with walls) has next to none, and no other plan of the
    work is drawn with it throughout. others: the other sheets of the work."""
    import woodwalls as W
    floors = W.stories(s)
    was = [q for q in was if sum(w["len_ft"] for w in q.get("walls") or []) >= 30 and (W.stories(q) & floors or not W.stories(q))]
    if not was or not s.get("plans"):
        return None
    total = sum(w["len_ft"] for w in s["walls"])
    everywhere = lambda q, t: sum(g["ft"] for g in q.get("fills") or [] if same(g["tone"], t)) > 0.6 * sum(w["len_ft"] for w in q.get("walls") or [])
    good = [f for f in s.get("fills") or [] if f["ft"] < 0.5 * total and all(sum(g["ft"] for g in q.get("fills") or [] if same(g["tone"], f["tone"])) < 0.12 * f["ft"] for q in was)
            and not any(everywhere(q, f["tone"]) for q in others)]
    return max(good, key=lambda f: f["ft"], default=None)
