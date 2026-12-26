"""Curved walls: two arcs round the same centre, a wall thickness apart.

The wall reader pairs straight lines, so a bow window or a rounded corner drawn as two arcs was passed over. Here every arc
on the sheet (a curve of the drawing program, or a run of short straight pieces turning evenly) gets its circle, arcs round
one centre a wall thickness apart are paired, and the part where both run is given back as short straight walls along the
middle of the two. One arc alone is a door swing, a table or a kerb, and is left. The rule is BidLine's own."""
import math

import numpy as np

THIN, THICK = 3.0, 16.0         # inches between the two faces
SMALL, LARGE = 2.0, 300.0       # ft of radius: smaller is a basin or a column, larger is a straight wall
SHORT = 2.0                     # ft of wall: shorter is not given
RING = math.radians(290)        # of sweep: more is a whole circle, and no wall
STEP = 1.5                      # ft: the longest straight piece a curve is given back in


FLAT = 0.5                      # inches a curve may bow and still be a straight line


def straight(drawings, ppf):
    """The drawings with every curve that is really a straight line given as a line: some drawing programs store them so,
    and the wall reader looks at lines only. Nothing else is changed."""
    out = []
    for d in drawings:
        items, new = d.get("items") or [], None
        for n, it in enumerate(items):
            if it[0] != "c":
                continue
            q = _curve(*it[1:5], n=4)
            a, v = q[0], q[-1] - q[0]
            L = math.hypot(*v)
            if L < 0.5 * ppf or np.abs((q[:, 0] - a[0]) * v[1] - (q[:, 1] - a[1]) * v[0]).max() / L > max(FLAT / 12 * ppf, 0.006 * L):
                continue
            if new is None:
                new = list(items)
            new[n] = ("l", it[1], it[4])
        out.append(d if new is None else {**d, "items": new})
    return out


def circle(q):
    """(cx, cy, r, worst distance of a point from it) of the circle through the points, or None when they lie in a line."""
    q = np.asarray(q, float)
    m = q.mean(0)
    x, y = (q - m).T
    A = np.c_[2 * x, 2 * y, np.ones(len(q))]
    try:
        (a, b, c), *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    except np.linalg.LinAlgError:
        return None
    r2 = c + a * a + b * b
    if not np.isfinite(r2) or r2 <= 0:
        return None
    r = math.sqrt(r2)
    return a + m[0], b + m[1], r, float(np.abs(np.hypot(x - a, y - b) - r).max())


def _curve(a, b, c, d, n=8):
    t = np.linspace(0, 1, n + 1)[:, None]
    P = [np.array([p.x, p.y]) if hasattr(p, "x") else np.asarray(p, float) for p in (a, b, c, d)]
    return (1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3]


def _span(q, cx, cy):
    """(start angle, signed sweep) of the points round the centre, in the order they are drawn."""
    a = np.unwrap(np.arctan2(q[:, 1] - cy, q[:, 0] - cx))
    return float(a[0]), float(a[-1] - a[0])


def arcs(drawings, ppf):
    """[(cx, cy, r, start angle, sweep)] of the arcs on the sheet, each with a sweep above zero."""
    runs = []
    for d in drawings:
        if d.get("fill") and not d.get("color"):         # a filled shape is not a line
            continue
        line = []
        def close():
            if len(line) >= 5:
                runs.append(np.array(line))
            line.clear()
        for it in d.get("items") or []:
            if it[0] == "c":
                q = _curve(*it[1:5])
                if line and np.hypot(*(q[0] - line[-1])) < 0.02 * ppf:
                    line.extend(q[1:].tolist())
                else:
                    close()
                    line.extend(q.tolist())
                continue
            if it[0] == "l":
                a, b = np.array([it[1].x, it[1].y]), np.array([it[2].x, it[2].y])
                L = np.hypot(*(b - a))
                if 0.01 * ppf < L < 1.2 * ppf and line and np.hypot(*(a - line[-1])) < 0.02 * ppf:
                    line.append(b.tolist())
                    continue
                close()
                if 0.01 * ppf < L < 1.2 * ppf:
                    line.extend([a.tolist(), b.tolist()])
                continue
            close()
        close()
    out = []
    for q in runs:
        for part in _even(q, ppf):
            f = circle(part)
            if not f:
                continue
            cx, cy, r, off = f
            if not SMALL * ppf <= r <= LARGE * ppf or off > max(0.02 * ppf, 0.004 * r):
                continue
            a0, sw = _span(part, cx, cy)
            if abs(sw) * r < 1.0 * ppf or abs(sw) > 2 * math.pi + 0.01:
                continue
            out.append((cx, cy, r, a0 if sw > 0 else a0 + sw, abs(sw)))
    return out


def _even(q, ppf):
    """The run cut where it stops turning one way: a curve that meets a straight wall, or an S."""
    if len(q) < 5:
        return []
    d = np.diff(q, axis=0)
    turn = (d[:-1, 0] * d[1:, 1] - d[:-1, 1] * d[1:, 0]) / np.maximum(np.hypot(*d[:-1].T) * np.hypot(*d[1:].T), 1e-9)
    way = np.sign(turn) * (np.abs(turn) > 0.004)
    parts, a = [], 0
    for i in range(1, len(way) + 1):
        if i == len(way) or way[i] != way[a]:
            if way[a] != 0 and i - a >= 3:
                parts.append(q[a:i + 2])
            a = i
    return parts


def _both(a0, s0, a1, s1):
    """(start, sweep) of the angles both arcs cover, or None."""
    best = None
    for k in (-1, 0, 1):
        lo, hi = max(a0, a1 + 2 * math.pi * k), min(a0 + s0, a1 + s1 + 2 * math.pi * k)
        if hi > lo and (best is None or hi - lo > best[1]):
            best = (lo, hi - lo)
    return best


def read(drawings, ppf, walls=()):
    """Walls along the pairs of arcs, as short straight pieces: [{"o": "x", "p", "len_ft", "thick_in", "code", "arc": True}].
    Pieces that lie on a wall already read are left out."""
    import geometry
    A = arcs(drawings, ppf)
    if len(A) < 2:
        return []
    A.sort(key=lambda a: a[2])
    C = np.array(A)
    ring = [C[(np.hypot(C[:, 0] - a[0], C[:, 1] - a[1]) < 0.08 * ppf) & (np.abs(C[:, 2] - a[2]) < 0.04 * ppf), 4].sum() > RING for a in A]
    pairs = []
    for i, (cx, cy, r, a0, s0) in enumerate(A):
        for j in range(i + 1, len(A)):
            dx, dy, r1, a1, s1 = A[j]
            gap = (r1 - r) / ppf * 12
            if gap > THICK:
                break
            if gap < THIN or ring[i] or ring[j] or math.hypot(dx - cx, dy - cy) > max(0.08 * ppf, 0.02 * r):       # a whole circle is a north arrow, a column or a table
                continue
            both = _both(a0, s0, a1, s1)
            if not both or both[1] * (r + r1) / 2 < SHORT * ppf or both[1] < 0.5 * min(s0, s1):
                continue
            pairs.append((-both[1] * r, gap, i, j, both))
    out, used = [], set()
    kept = [(geometry_ends(w), w["thick_in"]) for w in walls]
    for _, gap, i, j, (lo, sw) in sorted(pairs):
        if i in used or j in used:
            continue
        used |= {i, j}
        cx, cy = (A[i][0] + A[j][0]) / 2, (A[i][1] + A[j][1]) / 2
        r = (A[i][2] + A[j][2]) / 2
        n = max(2, int(math.ceil(sw * r / (STEP * ppf))), int(math.ceil(sw / math.radians(12))))
        t = lo + sw * np.arange(n + 1) / n
        P = np.c_[cx + r * np.cos(t), cy + r * np.sin(t)]
        for a, b in zip(P[:-1], P[1:]):
            if _on(kept, (a + b) / 2, ppf):
                continue
            out.append({"o": "x", "p": [[float(a[0]), float(a[1])], [float(b[0]), float(b[1])]], "len_ft": round(sw / n * r / ppf, 2), "thick_in": round(gap, 2),
                        "code": geometry.wall_type(gap), "arc": True})
    return out


def geometry_ends(w):
    return (np.array(w["p"][0], float), np.array(w["p"][1], float)) if w["o"] == "x" else (np.array([w["a"], w["c"]], float), np.array([w["b"], w["c"]], float)) if w["o"] == "h" \
        else (np.array([w["c"], w["a"]], float), np.array([w["c"], w["b"]], float))


def _on(kept, m, ppf, far=0.25):
    for (a, b), thick in kept:
        d = b - a
        t = np.clip(((m - a) * d).sum() / max((d * d).sum(), 1e-9), 0, 1)
        if np.hypot(*(a + d * t - m)) < (thick / 24 + far) * ppf:
            return True
    return False
