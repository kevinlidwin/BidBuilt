"""Rooms from a sheet's measured walls: closes doorways and windows, finds each enclosed space, measures it.

Works on the output of geometry.detect_walls. The sheet is cut along every wall face, so the areas of square-cornered
rooms are exact and do not depend on a pixel size.
"""
import math, os, re
from bisect import bisect_left
from collections import defaultdict
import numpy as np
import geometry

MAX_GAP_FT = 8.0        # widest opening treated as a doorway or window between two rooms
MIN_ROOM_SF = 10.0      # smaller spaces are chases, shafts and wall leftovers
MIN_SIDE_FT = 2.0
WALL_IN = 22            # thickest wall, for old masonry and insulated outside walls
MAX_WALLS = 4000        # more pieces than this is hatching, not a plan
MAX_LINES = 6000        # the same for the lines of a plan with angled walls
PASSAGE_FT = 5.5        # an opening this wide with no door swing joins the floor on both sides


def _rect(w, ppf):
    """Wall as a rectangle (x0, y0, x1, y1) in points."""
    h = w["thick_in"] / 24 * ppf
    if w["o"] == "h":
        return (w["a"], w["c"] - h, w["b"], w["c"] + h)
    return (w["c"] - h, w["a"], w["c"] + h, w["b"])


def _closings(walls, ppf, max_gap, swings=()):
    """Carry each wall end straight on to the next wall. Returns [(rect, gap in feet, orientation)]; a gap of 0 only
    fills the corner where two walls meet."""
    tol, corner = 0.1 * ppf, 1.4 * ppf
    rects = [_rect(w, ppf) for w in walls]
    # each wall as (start, end, low side, high side) along the two directions
    along = {"h": [(r[0], r[2], r[1], r[3]) for r in rects], "v": [(r[1], r[3], r[0], r[2]) for r in rects]}
    out, seen = [], set()
    def add(o, p, q, lo, hi, ft):
        key = (o, round(p / tol), round(q / tol), round((lo + hi) / (4 * tol)))
        if q > p and key not in seen:
            seen.add(key)
            out.append(((p, lo, q, hi) if o == "h" else (lo, p, hi, q), ft, o))
    free = {"h": [], "v": []}
    for i, w in enumerate(walls):
        a, b, lo, hi = along[w["o"]][i]
        mid, t = (lo + hi) / 2, hi - lo + tol       # at a corner the other wall may stop one thickness short
        for side in (-1, 1):
            end = b if side > 0 else a
            best = None                             # (gap, how far to fill)
            for j, (a2, b2, lo2, hi2) in enumerate(along[w["o"]]):
                if j == i or not (lo2 - t <= mid <= hi2 + t):
                    continue
                near, far = (a2 - end, b2 - end) if side > 0 else (end - b2, end - a2)
                if far <= tol or near > max_gap * ppf:
                    continue
                reach = far if far - max(near, 0) <= corner and walls[j]["o"] != w["o"] else max(near, 0)
                if best is None or max(near, 0) < best[0] - tol or (abs(max(near, 0) - best[0]) <= tol and reach > best[1]):
                    best = (max(near, 0), reach)
            if best is None:
                free[w["o"]].append((end, lo, hi, side))
            elif best[1] > 0:
                p, q = (end, end + best[1]) if side > 0 else (end - best[1], end)
                add(w["o"], p, q, lo, hi, best[0] / ppf)
    # an entrance between the ends of two parallel walls, known by its door swing
    for o, ends in free.items():
        across = "v" if o == "h" else "h"
        for i, (e1, lo1, hi1, s1) in enumerate(ends):
            for e2, lo2, hi2, s2 in ends[i + 1:]:
                if abs(e1 - e2) > 0.9 * ppf:
                    continue
                p, q = (hi1, lo2) if lo2 > hi1 else (hi2, lo1)
                if not 1.5 * ppf <= q - p <= max_gap * ppf:
                    continue
                m = 0.2 * ppf
                strip = (min(e1, e2) - m, max(e1, e2) + m)
                rect = (strip[0], p, strip[1], q) if across == "v" else (p, strip[0], q, strip[1])
                if _has_swing(rect, swings, ppf, across):
                    add(across, p, q, strip[0], strip[1], (q - p) / ppf)
    return out


def door_swings(drawings, ppf, low=1.5, high=5.0):
    """Boxes of the quarter circles doors are drawn with, low to high feet each way."""
    out = []
    for d in drawings:
        run = []
        for it in list(d["items"]) + [("end",)]:
            if it[0] == "c" and (not run or abs(run[-1][0] - it[1].x) + abs(run[-1][1] - it[1].y) < 0.05 * ppf):
                run += [(p.x, p.y) for p in (it[1:] if not run else it[2:])]
                continue
            if run:
                # the end points carry the size; Bezier handles of a quarter circle stay inside its box
                x, y = [p[0] for p in run], [p[1] for p in run]
                w, h = (max(x) - min(x)) / ppf, (max(y) - min(y)) / ppf
                if low <= min(w, h) and max(w, h) <= high and max(w, h) <= 1.35 * min(w, h) and abs(x[0] - x[-1]) > 0.7 * w * ppf and abs(y[0] - y[-1]) > 0.7 * h * ppf:
                    out.append((min(x), min(y), max(x), max(y)))
            run = [(p.x, p.y) for p in it[1:]] if it[0] == "c" else []
    return out


def _has_swing(rect, swings, ppf, orient):
    """A door swing sits on this opening: its box reaches the wall and covers most of the gap."""
    x0, y0, x1, y1 = rect
    e = 0.5 * ppf
    for a0, b0, a1, b1 in swings:
        if a1 < x0 - e or a0 > x1 + e or b1 < y0 - e or b0 > y1 + e:
            continue
        over = min(x1, a1) - max(x0, a0) if orient == "h" else min(y1, b1) - max(y0, b0)
        if over >= 0.5 * ((x1 - x0) if orient == "h" else (y1 - y0)):
            return True
    return False


def _uniq(vals, tol):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def _ring(mask, xs, ys):
    """Outer outline of one block of cells, corners only, as points on the sheet."""
    nxt = {}
    H, W = mask.shape
    at = lambda r, c: 0 <= r < H and 0 <= c < W and mask[r, c]
    inner = np.zeros_like(mask)
    inner[1:-1, 1:-1] = mask[1:-1, 1:-1] & mask[:-2, 1:-1] & mask[2:, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:]
    for r, c in zip(*np.nonzero(mask & ~inner)):
        r, c = int(r), int(c)
        if not at(r - 1, c): nxt.setdefault((c, r), []).append((c + 1, r))
        if not at(r, c + 1): nxt.setdefault((c + 1, r), []).append((c + 1, r + 1))
        if not at(r + 1, c): nxt.setdefault((c + 1, r + 1), []).append((c, r + 1))
        if not at(r, c - 1): nxt.setdefault((c, r + 1), []).append((c, r))
    best, best_area = [], 0.0
    while nxt:
        start = next(iter(nxt))
        ring, cur = [], start
        while cur in nxt:
            ring.append(cur)
            step = nxt[cur].pop()
            if not nxt[cur]:
                del nxt[cur]
            cur = step
        pts = [(xs[c], ys[r]) for c, r in ring]
        n = len(pts)
        area = abs(sum(pts[k][0] * pts[(k + 1) % n][1] - pts[(k + 1) % n][0] * pts[k][1] for k in range(n))) / 2
        if area > best_area:
            best, best_area = pts, area
    n = len(best)
    return [[round(best[k][0], 1), round(best[k][1], 1)] for k in range(n)
            if not ((best[k - 1][0] == best[k][0] == best[(k + 1) % n][0]) or (best[k - 1][1] == best[k][1] == best[(k + 1) % n][1]))]


def _join_passages(lab, gaps, doors, xs, ys, near, outside, ppf):
    root = list(range(int(lab.max()) + 1))
    def find(k):
        while root[k] != k:
            k = root[k]
        return k
    lab = lab.copy()
    for (rect, ft, o), door in zip(gaps, doors):
        if door or ft < PASSAGE_FT:
            continue
        r0, r1, c0, c1 = near(ys, rect[1]), near(ys, rect[3]), near(xs, rect[0]), near(xs, rect[2])
        if r1 <= r0 or c1 <= c0:
            continue
        a, b = (lab[r0 - 1, c0:c1], lab[r1, c0:c1]) if o == "h" else (lab[r0:r1, c0 - 1], lab[r0:r1, c1])
        a, b = {find(int(v)) for v in a if v}, {find(int(v)) for v in b if v}
        if len(a) == 1 and len(b) == 1 and outside not in a | b:
            keep = a.pop()
            root[b.pop()] = keep
            block = lab[r0:r1, c0:c1]
            block[block == 0] = keep
    return np.vectorize(find, otypes=[int])(lab)


# ---------------- plans with walls at an angle ----------------
def angled_walls(drawings, page_rect, ppf, exclude=(), swings=()):
    """Wall pieces in any direction, from pairs of near-parallel lines: (n x 5) x0, y0, x1, y1 of the centerline, thickness."""
    segs = geometry.drop_leaves(geometry._segments(drawings, page_rect, ppf, exclude, thin=True), swings, ppf)
    segs = np.array([s[:4] for s in segs], float).reshape(-1, 4)
    d = segs[:, 2:] - segs[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    keep = L >= 0.3 * ppf
    segs, d, L = segs[keep], d[keep], L[keep]
    if len(segs) > MAX_LINES / 2:
        keep = L >= ppf
        segs, d, L = segs[keep], d[keep], L[keep]
    if not len(segs) or len(segs) > MAX_LINES:
        return np.zeros((0, 5))
    # every line runs left to right (or down), so "on its left" means the same thing for both lines of a pair
    back = (d[:, 0] < -0.02 * L) | ((np.abs(d[:, 0]) <= 0.02 * L) & (d[:, 1] < 0))
    segs[back], d[back] = segs[back][:, [2, 3, 0, 1]], -d[back]
    u = d / L[:, None]
    out = []
    for i in range(len(segs)):
        p, q = segs[i, :2], u[i]
        n = np.array([-q[1], q[0]])
        par = np.abs(u @ n) < 0.05
        A, B = segs[:, :2] - p, segs[:, 2:] - p
        off = ((A + B) / 2) @ n                     # each pair is seen once: from the line with the other on its left
        ta, tb = A @ q, B @ q
        lo, hi = np.maximum(np.minimum(ta, tb), 0), np.minimum(np.maximum(ta, tb), L[i])
        ok = par & (off >= 3.5 / 12 * ppf) & (off <= WALL_IN / 12 * ppf) & (hi - lo >= 0.3 * ppf) & ((off <= 14 / 12 * ppf) | (hi - lo >= 3 * ppf))
        left = [(0.0, L[i])]
        for j in sorted(np.nonzero(ok)[0], key=lambda j: off[j]):
            rest = []
            for a, b in left:
                v, w = max(a, lo[j]), min(b, hi[j])
                if w - v < 0.3 * ppf:
                    rest.append((a, b))
                    continue
                c = n * off[j] / 2
                out.append((*(p + q * v + c), *(p + q * w + c), off[j]))
                rest += [r for r in ((a, v), (w, b)) if r[1] - r[0] >= 0.3 * ppf]
            left = rest
            if not left:
                break
    return np.array(out).reshape(-1, 5)


def off_axis(pieces):
    """Share of the wall length that is not square to the sheet."""
    d = np.abs(pieces[:, 2:4] - pieces[:, :2])
    L = np.hypot(d[:, 0], d[:, 1])
    return float(L[d.min(1) > 0.004 * L].sum() / max(L.sum(), 1e-9))


def _simplify(p, tol):
    """Douglas-Peucker on a closed outline."""
    p = np.asarray(p, float)
    if len(p) < 5:
        return p
    far = int(np.hypot(*(p - p[0]).T).argmax())
    keep = np.zeros(len(p) + 1, bool)
    q = np.r_[p, p[:1]]
    keep[[0, far, len(p)]] = True
    todo = [(0, far), (far, len(p))]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        v = q[b] - q[a]
        n = math.hypot(*v)
        w = q[a + 1:b] - q[a]
        dist = np.abs(w[:, 0] * v[1] - w[:, 1] * v[0]) / n if n > 1e-9 else np.hypot(*w.T)
        k = int(dist.argmax())
        if dist[k] > tol:
            keep[a + 1 + k] = True
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return q[:-1][keep[:-1]]


def find_rooms_angled(pieces, ppf, swings=(), max_gap=MAX_GAP_FT, min_sf=MIN_ROOM_SF):
    """find_rooms for walls in any direction. Areas come from a fine grid, good to about one percent."""
    from PIL import Image, ImageDraw
    from scipy import ndimage
    none = {"rooms": [], "openings": []}
    if len(pieces) < 3:
        return none
    lo = np.minimum(pieces[:, :2], pieces[:, 2:4]).min(0) - 3 * ppf
    span = (np.maximum(pieces[:, :2], pieces[:, 2:4]).max(0) + 3 * ppf - lo) / ppf
    res = min(24.0, math.sqrt(1.4e7 / (span[0] * span[1])))             # grid cells per foot
    if res < 4:
        return none
    k = res / ppf
    W, H = int(span[0] * res) + 1, int(span[1] * res) + 1
    img = Image.new("L", (W, H), 0)
    pen = ImageDraw.Draw(img)
    A, B, T = (pieces[:, :2] - lo) * k, (pieces[:, 2:4] - lo) * k, pieces[:, 4] * k
    def strip(draw, p, q, t, v):
        d = q - p
        n = np.array([-d[1], d[0]]) / max(math.hypot(*d), 1e-9) * t / 2
        draw.polygon([tuple(c) for c in (p + n, q + n, q - n, p - n)], fill=v)
    for p, q, t in zip(A, B, T):
        strip(pen, p, q, t, 1)
    wall = np.asarray(img).copy()
    boxes = [((x0 - lo[0]) * k, (y0 - lo[1]) * k, (x1 - lo[0]) * k, (y1 - lo[1]) * k) for x0, y0, x1, y1 in swings]
    def swing_at(p, q):
        m, g, e = (p + q) / 2, math.hypot(*(q - p)), 0.6 * res
        return any(b[0] - e <= m[0] <= b[2] + e and b[1] - e <= m[1] <= b[3] + e and max(b[2] - b[0], b[3] - b[1]) >= 0.5 * g for b in boxes)
    def at(P):
        x, y = P[..., 0].astype(int), P[..., 1].astype(int)
        ok = (x >= 0) & (y >= 0) & (x < W) & (y < H)
        return np.where(ok, wall[np.clip(y, 0, H - 1), np.clip(x, 0, W - 1)], 0)
    gaps, free = [], []
    reach = np.arange(2, int((max_gap + 2) * res))
    for p, q, t in list(zip(A, B, T)) + list(zip(B, A, T)):             # q is the end being carried on
        L = math.hypot(*(q - p))
        u = (q - p) / L
        n = np.array([-u[1], u[0]])
        ray = np.stack([at(q + u * reach[:, None] + n * c * t) for c in (-0.9, 0.0, 0.9)], 1).any(1)
        if not ray.any() or ray.argmax() > max_gap * res:
            free.append((q, u, t))
            continue
        i = int(ray.argmax())
        run = ray[i:]
        j = i + (int((~run).argmax()) if (~run).any() else len(run))
        j = min(j, i + int(1.4 * res))                                  # through the wall it meets, no further
        gaps.append((q, q + u * reach[i], q + u * reach[min(j, len(reach) - 1)], t, i / res))
    for a in range(len(free)):
        for b in range(a + 1, len(free)):
            p, q = free[a][0], free[b][0]
            g = math.hypot(*(p - q)) / res
            if 1.5 <= g <= max_gap and swing_at(p, q):
                gaps.append((p, q, q, min(free[a][2], free[b][2]), g))
    doors = [g[4] >= 1.5 and swing_at(g[0], g[1]) for g in gaps]
    for g in gaps:
        strip(pen, g[0], g[2], g[3], 1)
    solid = np.asarray(img) > 0
    lab, count = ndimage.label(~solid)
    outside = lab[0, 0]
    def sides(g):
        m, d = (g[0] + g[1]) / 2, g[1] - g[0]
        n = np.array([-d[1], d[0]]) / max(math.hypot(*d), 1e-9) * (g[3] / 2 + 0.3 * res)
        return [int(lab[int(c[1]), int(c[0])]) if 0 <= c[0] < W and 0 <= c[1] < H else 0 for c in (m + n, m - n)]
    root = np.arange(count + 1)
    if any(doors):
        for g, door in zip(gaps, doors):
            a, b = sides(g)
            if not door and g[4] >= PASSAGE_FT and a and b and outside not in (a, b) and root[a] != root[b]:
                root[root == root[b]] = root[a]
                part = Image.new("L", (W, H), 0)
                strip(ImageDraw.Draw(part), g[0], g[1], g[3], 1)
                lab[(np.asarray(part) > 0) & (wall == 0)] = a
        lab = root[lab]
    size = np.bincount(lab.ravel(), minlength=count + 1) / res ** 2
    rooms, idx = [], {}
    for v, box in enumerate(ndimage.find_objects(lab), 1):
        if box is None or v == outside or size[v] < min_sf:
            continue
        m = lab[box] == v
        r, c = box
        thick = ndimage.binary_erosion(np.pad(m, 1), iterations=max(1, int(MIN_SIDE_FT * res / 2) - 1))
        if not thick.any():
            continue
        edge = _ring(m, np.arange(c.start, c.stop + 1), np.arange(r.start, r.stop + 1))
        ring = _simplify(edge, 0.12 * res)
        e = np.roll(ring, -1, 0) - ring
        per = np.hypot(e[:, 0], e[:, 1])
        turn = math.atan2(*e[per.argmax()][::-1])                       # width and length along its longest wall
        ca, sa = math.cos(turn), math.sin(turn)
        w, l = sorted((np.ptp(ring @ (ca, sa)) / res, np.ptp(ring @ (-sa, ca)) / res))
        pts = ring / k + lo
        idx[v] = len(rooms)
        rooms.append({"id": f"R{len(rooms) + 1}", "sf": round(float(size[v] + per.sum() / res * 0.5 / res), 1), "perimeter_ft": round(float(per.sum() / res), 1),
                      "w_ft": round(float(w), 2), "l_ft": round(float(l), 2),
                      "bbox": [round(float(x), 1) for x in (*pts.min(0), *pts.max(0))], "ring": [[round(float(x), 1), round(float(y), 1)] for x, y in pts]})
    openings = []
    for g, door in zip(gaps, doors):
        if g[4] < 1.5:
            continue
        a, b = sides(g)
        if a == b:
            continue
        p = np.array([g[0], g[1]]) / k + lo
        openings.append({"door": bool(door), "width_ft": round(float(g[4]), 2), "bbox": [round(float(x), 1) for x in (*p.min(0), *p.max(0))],
                         "between": [rooms[idx[v]]["id"] if v in idx else "outside" for v in (a, b)]})
    return {"rooms": rooms, "openings": openings}


def rooms_of(drawings, page_rect, ppf, exclude=()):
    """Rooms of a sheet by the method that fits it: exact for square plans, a fine grid for plans with angled walls."""
    swings = door_swings(drawings, ppf)
    pieces = angled_walls(drawings, page_rect, ppf, exclude, swings)
    if len(pieces) and off_axis(pieces) > 0.03:
        return find_rooms_angled(pieces, ppf, swings)
    for min_ft in (0.3, 1.5):
        walls = geometry.detect_walls(drawings, page_rect, ppf, exclude, min_ft=min_ft, max_in=WALL_IN, swings=swings)
        if len(walls) <= MAX_WALLS:
            return find_rooms(walls, ppf, swings)
    return {"rooms": [], "openings": []}


def find_rooms(walls, ppf, swings=(), max_gap=MAX_GAP_FT, min_sf=MIN_ROOM_SF, min_side=MIN_SIDE_FT):
    """Enclosed spaces of a sheet: [{id, sf, perimeter_ft, w_ft, l_ft, bbox, ring}], and the openings between them.

    Where the sheet draws door swings, an opening without one is a passage, and the floor on both sides is one space."""
    from scipy import ndimage
    if not ppf or len(walls) < 3:
        return {"rooms": [], "openings": []}
    rects = [_rect(w, ppf) for w in walls]
    gaps = _closings(walls, ppf, max_gap, swings)
    every = rects + [g[0] for g in gaps]
    pad, tol = 2 * ppf, 0.02 * ppf
    xs = _uniq([v for r in every for v in (r[0], r[2])], tol)
    ys = _uniq([v for r in every for v in (r[1], r[3])], tol)
    xs, ys = [xs[0] - pad] + xs + [xs[-1] + pad], [ys[0] - pad] + ys + [ys[-1] + pad]
    solid = np.zeros((len(ys) - 1, len(xs) - 1), bool)
    near = lambda arr, v: min((k for k in (bisect_left(arr, v) - 1, bisect_left(arr, v)) if 0 <= k < len(arr)), key=lambda k: abs(arr[k] - v))
    for r in every:
        solid[near(ys, r[1]):near(ys, r[3]), near(xs, r[0]):near(xs, r[2])] = True
    lab, n = ndimage.label(~solid)
    outside = lab[0, 0]
    doors = [_has_swing(g[0], swings, ppf, g[2]) for g in gaps]
    if any(doors):
        lab = _join_passages(lab, gaps, doors, xs, ys, near, outside, ppf)
        n = int(lab.max())
    dx, dy = np.diff(xs) / ppf, np.diff(ys) / ppf
    cell = np.outer(dy, dx)
    sf = np.bincount(lab.ravel(), cell.ravel(), n + 1)
    rooms, idx = [], {}
    for k, box in enumerate(ndimage.find_objects(lab), 1):
        if box is None or k == outside or sf[k] < min_sf:
            continue
        r, c = box
        w, l = xs[c.stop] - xs[c.start], ys[r.stop] - ys[r.start]
        if min(w, l) / ppf < min_side:
            continue
        m = lab[box] == k
        ring = _ring(m, xs[c.start:c.stop + 1], ys[r.start:r.stop + 1])
        per = sum(abs(ring[i][0] - ring[i - 1][0]) + abs(ring[i][1] - ring[i - 1][1]) for i in range(len(ring))) / ppf
        idx[k] = len(rooms)
        rooms.append({"id": f"R{len(rooms) + 1}", "sf": round(float(sf[k]), 1), "perimeter_ft": round(per, 1),
                      "w_ft": round(min(w, l) / ppf, 2), "l_ft": round(max(w, l) / ppf, 2),
                      "bbox": [round(xs[c.start], 1), round(ys[r.start], 1), round(xs[c.stop], 1), round(ys[r.stop], 1)], "ring": ring})
    def room_at(x, y):
        i, j = bisect_left(ys, y) - 1, bisect_left(xs, x) - 1
        return idx.get(int(lab[i, j])) if 0 <= i < lab.shape[0] and 0 <= j < lab.shape[1] else None
    openings = []
    for ((x0, y0, x1, y1), ft, o), door in zip(gaps, doors):
        if ft < 1.5:
            continue
        cx, cy, e = (x0 + x1) / 2, (y0 + y1) / 2, 0.25 * ppf
        s = (room_at(cx, y0 - e), room_at(cx, y1 + e)) if o == "h" else (room_at(x0 - e, cy), room_at(x1 + e, cy))
        if s[0] == s[1]:
            continue
        openings.append({"door": door, "width_ft": round(ft, 2), "bbox": [round(v, 1) for v in (x0, y0, x1, y1)],
                         "between": [rooms[k]["id"] if k is not None else "outside" for k in s]})
    return {"rooms": rooms, "openings": openings}


# ---------------- what an unlabeled room probably is ----------------
FEATURES = ["sf", "w_ft", "l_ft", "aspect", "fill", "share", "rank", "rooms", "doors", "passages", "outside",
            "widest_ft", "narrowest_ft", "biggest_neighbor", "opens_to_biggest"]


def features(found):
    """One row per room, from its size and shape and how it connects to the others. Sizes in feet."""
    rooms = found["rooms"]
    total = sum(r["sf"] for r in rooms) or 1.0
    order = sorted(range(len(rooms)), key=lambda i: -rooms[i]["sf"])
    rank = {rooms[i]["id"]: k for k, i in enumerate(order)}
    size = {r["id"]: r["sf"] for r in rooms}
    top = rooms[order[0]]["id"] if rooms else None
    rows = []
    for r in rooms:
        ops = [o for o in found["openings"] if r["id"] in o["between"]]
        other = [next((x for x in o["between"] if x != r["id"]), "outside") for o in ops]
        widths = [o["width_ft"] for o in ops]
        rows.append([r["sf"], r["w_ft"], r["l_ft"], r["l_ft"] / max(r["w_ft"], 0.1), r["sf"] / max(r["w_ft"] * r["l_ft"], 0.1),
                     r["sf"] / total, rank[r["id"]], len(rooms), sum(o["door"] for o in ops), sum(not o["door"] for o in ops),
                     other.count("outside"), max(widths, default=0), min(widths, default=0),
                     max([size[x] / r["sf"] for x in other if x in size], default=0), int(top in other)])
    return np.array(rows, float).reshape(len(rows), len(FEATURES))


def load_model(path):
    import json
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def guess_types(found, model):
    """Adds guess and confidence (0 to 1) to each room. A guess is a suggestion for a room with no name on the plan."""
    X = features(found)
    if not len(X):
        return found
    score = np.tile(np.array(model["base"], float), (len(X), 1))
    for tree in model["trees"]:
        feat, cut, left, right, val = tree["f"], tree["t"], tree["l"], tree["r"], tree["v"]
        for i, x in enumerate(X):
            k = 0
            while left[k] >= 0:
                k = left[k] if x[feat[k]] <= cut[k] else right[k]
            score[i, tree["c"]] += val[k]
    p = np.exp(score - score.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    for r, q in zip(found["rooms"], p):
        k = int(q.argmax())
        r["guess"], r["confidence"] = model["classes"][k], round(float(q[k]), 2)
    return found


# ---------------- a whole sheet ----------------
NOT_NAME = re.compile(r"\b(SF|S\.F\.|SQ|SCALE|NOTE|TYP|SEE|DETAIL|SHEET|PLAN|ELEV|CLG|U\.?N\.?O|DN|UP|REF|DW|WALK|CHECKOUT|TABLE|EXIT|ALIGN|AED|OCC|MIN|EQ|VERIFY)\b|\d\s*['’]\s*-?|^\W*$", re.I)
DWELLING = re.compile(r"\b(BED\s?ROOM|MASTER BED|PRIMARY BED|LIVING|DWELLING|APARTMENT|TOWNHO|ADU)", re.I)
MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "roomsense", "room_types.json")
_model = {}


def _inside(ring, x, y):
    hit = False
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i - 1], ring[i]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def _phrases(words):
    """Words joined into the phrases they were set in: same line, no wide gap. [(x, y, text, height)] at each phrase's middle."""
    lines = defaultdict(list)
    for w in words:
        lines[(w[5], w[6])].append(w)
    out = []
    for ws in lines.values():
        ws.sort(key=lambda w: w[0])
        run = [ws[0]]
        for w in ws[1:] + [None]:
            if w is not None and w[0] - run[-1][2] < 1.5 * (w[3] - w[1]):
                run.append(w)
                continue
            out.append(((run[0][0] + run[-1][2]) / 2, (run[0][1] + run[0][3]) / 2, " ".join(x[4] for x in run), run[0][3] - run[0][1]))
            run = [w]
    return out


def name_rooms(found, words):
    """Room names and printed areas from the text standing inside each room. The name is the largest lettering in the room,
    so the label on a counter or a refrigerator is not taken for it; a name set on two lines is read as one."""
    phrases = sorted(_phrases(words), key=lambda p: p[1])
    for r in found["rooms"]:
        r["name"], r["tag_sf"] = "", None
        can = []
        for x, y, text, high in phrases:
            if not _inside(r["ring"], x, y):
                continue
            m = geometry.AREA_RX.search(text)
            if m and r["tag_sf"] is None:
                r["tag_sf"] = float(m.group(1).replace(",", ""))
            elif 3 <= len(re.sub(r"[^A-Za-z]", "", text)) and len(text) <= 32 and not NOT_NAME.search(text):
                can.append((x, y, text, high))
        if can:
            top = max(c[3] for c in can)
            x, y, r["name"], high = next(c for c in can if c[3] > 0.9 * top)
            low = next((c for c in can if 0 < c[1] - y < 1.7 * high and abs(c[0] - x) < 1.5 * high and abs(c[3] - high) < 0.1 * high), None)
            if low and len(r["name"]) + len(low[2]) < 32:
                r["name"] += " " + low[2]
    return found


def mark_repeats(found, ppf):
    """The same plan drawn twice on a sheet (floor plan beside ceiling plan): marks the second set with repeat_of."""
    rooms, votes = found["rooms"], defaultdict(list)
    for i, a in enumerate(rooms):
        for b in rooms[i + 1:]:
            if abs(a["sf"] - b["sf"]) <= 0.02 * a["sf"] and abs(a["w_ft"] - b["w_ft"]) < 0.2 and abs(a["l_ft"] - b["l_ft"]) < 0.2:
                one, two = (a, b) if (a["bbox"][0], a["bbox"][1]) <= (b["bbox"][0], b["bbox"][1]) else (b, a)
                dx, dy = two["bbox"][0] - one["bbox"][0], two["bbox"][1] - one["bbox"][1]
                votes[(round(dx / ppf), round(dy / ppf))].append((one, two))
    if votes:
        (dx, dy), _ = max(votes.items(), key=lambda kv: len(kv[1]))
        pairs = [p for (x, y), v in votes.items() if abs(x - dx) <= 1 and abs(y - dy) <= 1 for p in v]
        # most rooms repeat at one offset, and the two sets stand apart instead of mixing (a row of equal units mixes)
        left, right = [p[0] for p in pairs], [p[1] for p in pairs]
        ax = 0 if abs(dx) >= abs(dy) else 1
        first, second = (left, right) if (dx, dy)[ax] >= 0 else (right, left)
        apart = max(r["bbox"][ax + 2] for r in first) + 4 * ppf < min(r["bbox"][ax] for r in second)
        if len(pairs) >= 4 and 2 * len(pairs) >= 0.6 * len(rooms) and apart:
            for one, two in pairs:
                two["repeat_of"] = one["id"]
    return found


def scale_doubt(drawings, ppf, rooms=()):
    """A sentence when door swings or printed room areas do not fit the scale (half-size prints), else ''."""
    tagged = [(r["sf"] / r["tag_sf"]) for r in rooms if r.get("tag_sf")]
    if len(tagged) >= 3:
        k = float(np.median(tagged))
        if not 0.8 <= k <= 1.25:
            return f"Check the scale: measured rooms come out at {k:.2f} times the areas printed in them."
        return ""
    ft = [max(b[2] - b[0], b[3] - b[1]) / ppf for b in door_swings(drawings, ppf, 0.8, 12)]
    if len(ft) >= 4:
        m = float(np.median(ft))
        if m < 1.9 or m > 5:
            return f"Check the scale: the doors on this sheet measure {m * 12:.0f} in. wide. It may be a reduced or enlarged print."
    return ""


def without_letters(drawings, words):
    """The line work without strokes that sit inside a word: some programs draw lettering as lines as well as text."""
    if not len(words) or not drawings:
        return drawings
    W = np.array([w[:4] for w in words], float) + (-1, -1, 1, 1)
    B = np.array([tuple(d["rect"]) for d in drawings], float)
    keep = np.ones(len(B), bool)
    for a in range(0, len(B), 1000):
        b = B[a:a + 1000, None]
        keep[a:a + 1000] = ~((b[..., 0] >= W[:, 0]) & (b[..., 1] >= W[:, 1]) & (b[..., 2] <= W[:, 2]) & (b[..., 3] <= W[:, 3])).any(1)
    return [d for d, k in zip(drawings, keep) if k]


def drop_note_boxes(found, words, page_rect):
    """Ruled boxes full of writing (code notes, legends) are not rooms: a room holds a name and a few tags. Neither is a box
    with writing in the title block down the right edge."""
    if not found["rooms"] or not len(words):
        return
    W = np.array([w[:4] for w in words], float)
    mid, size = (W[:, :2] + W[:, 2:]) / 2, (W[:, 2] - W[:, 0]) * (W[:, 3] - W[:, 1])
    gone = set()
    for r in found["rooms"]:
        x0, y0, x1, y1 = r["bbox"]
        m = (mid[:, 0] > x0) & (mid[:, 0] < x1) & (mid[:, 1] > y0) & (mid[:, 1] < y1)
        full = size[m].sum() / max((x1 - x0) * (y1 - y0), 1e-9)
        if (m.sum() >= 12 and full > 0.10) or (m.sum() >= 4 and full > 0.30) or (m.sum() >= 2 and x0 > 0.9 * page_rect.width):
            gone.add(r["id"])
    if gone:
        found["rooms"] = [r for r in found["rooms"] if r["id"] not in gone]
        found["openings"] = [o for o in found["openings"] if not gone & set(o["between"])]


def drop_loose(found, walls, ppf):
    """Spaces hardly any of whose edge runs along a wall that was read are not rooms: paving, table cells, a title block."""
    if sum(w["len_ft"] for w in walls) < 40:
        return
    P = np.array([(*w["p"][0], *w["p"][1], w["thick_in"]) if w["o"] == "x" else (w["a"], w["c"], w["b"], w["c"], w["thick_in"]) if w["o"] == "h"
                  else (w["c"], w["a"], w["c"], w["b"], w["thick_in"]) for w in walls], float)
    d = P[:, 2:4] - P[:, :2]
    LL = np.maximum((d ** 2).sum(1), 1e-9)
    gone = set()
    for r in found["rooms"]:
        ring = np.array(r["ring"], float).reshape(-1, 2)
        nxt = np.roll(ring, -1, 0)
        n = np.maximum((np.hypot(*(nxt - ring).T) / ppf).astype(int), 1)
        pts = np.concatenate([a + (b - a) * ((np.arange(c) + 0.5) / c)[:, None] for a, b, c in zip(ring, nxt, n)])
        v = pts[:, None] - P[None, :, :2]
        t = np.clip((v * d).sum(2) / LL, 0, 1)
        far = np.hypot(*np.moveaxis(v - t[..., None] * d, 2, 0)) - P[:, 4] / 24 * ppf
        if (far.min(1) < 0.5 * ppf).mean() < 0.2:
            gone.add(r["id"])
    if gone:
        found["rooms"] = [r for r in found["rooms"] if r["id"] not in gone]
        found["openings"] = [o for o in found["openings"] if not gone & set(o["between"])]


def by_walls(walls, drawings, words, page_rect, ppf):
    """Rooms between the walls the wall reader kept, so counters, fixtures and dimension lines do not cut them up."""
    square = [w for w in walls if w["o"] != "x"]
    if len(square) < 4 or sum(w["len_ft"] for w in walls) > 1.05 * sum(w["len_ft"] for w in square):
        return None
    found = find_rooms(square, ppf, door_swings(drawings, ppf), min_side=1.5)
    drop_note_boxes(found, words, page_rect)
    name_rooms(found, words)
    gone = {r["id"] for r in found["rooms"] if not r["name"] and min(r["w_ft"], r["l_ft"]) < MIN_SIDE_FT}
    found["rooms"] = [r for r in found["rooms"] if r["id"] not in gone]
    found["openings"] = [o for o in found["openings"] if not gone & set(o["between"])]
    return found


def read_sheet(drawings, page_rect, ppf, exclude=(), words=(), text="", walls=()):
    """Everything the Sheets page shows about rooms: {rooms, openings, note}. walls: what the wall reader kept on the sheet;
    its rooms are used when more of them hold a name than of the rooms cut from every line."""
    drawings = without_letters(drawings, words)
    found = rooms_of(drawings, page_rect, ppf, exclude)
    drop_note_boxes(found, words, page_rect)
    drop_loose(found, walls, ppf)
    name_rooms(found, words)
    other = by_walls(walls, drawings, words, page_rect, ppf) if len(walls) else None
    named = lambda f: sum(bool(r["name"]) for r in f["rooms"])
    if other and named(other) > named(found):
        found = other
    if DWELLING.search(text) and os.path.exists(MODEL):
        if not _model:
            _model.update(load_model(MODEL))
        guess_types(found, _model)
    mark_repeats(found, ppf)
    found["note"] = scale_doubt(drawings, ppf, found["rooms"])
    return found
