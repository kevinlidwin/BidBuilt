"""Plane and solid geometry for the building modeler (bim.py): polygons, offsets, triangles, prisms and room outlines.

Everything is in feet, counter-clockwise polygons are solid, and a mesh is a flat list of triangle corners (9 numbers a
triangle, wound so that the outside faces out). Written for BidLine; no outside geometry library is used."""
import math

EPS = 1e-9


def area(poly):
    """Signed area: positive when the corners run counter-clockwise."""
    s = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i - 1]
        x1, y1 = poly[i]
        s += x0 * y1 - x1 * y0
    return s / 2


def ccw(poly):
    return list(poly) if area(poly) >= 0 else list(reversed(poly))


def clean(poly, tol=1e-6):
    """Without repeated corners."""
    out = []
    for p in poly:
        if not out or math.dist(p, out[-1]) > tol:
            out.append((float(p[0]), float(p[1])))
    while len(out) > 1 and math.dist(out[0], out[-1]) <= tol:
        out.pop()
    return out


def straight(poly, tol=1e-4):
    """Without corners that lie on a straight side."""
    out = [p for i, p in enumerate(poly) if abs(cross(poly[i - 1], p, poly[(i + 1) % len(poly)])) > tol * max(1.0, math.dist(poly[i - 1], poly[(i + 1) % len(poly)]))]
    return out if len(out) >= 3 else poly


def perimeter(poly):
    return sum(math.dist(poly[i - 1], poly[i]) for i in range(len(poly)))


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def inside(pt, poly):
    x, y = pt
    hit = False
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i - 1], poly[i]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def _meet(p, d, q, e):
    """Where p + s d crosses q + t e, or None when they run parallel."""
    det = d[0] * e[1] - d[1] * e[0]
    if abs(det) < 1e-7 * math.hypot(*d) * math.hypot(*e):
        return None
    s = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / det
    return (p[0] + s * d[0], p[1] + s * d[1])


def _cross_at(a, b, c, d):
    """Where segments ab and cd properly cross, or None."""
    o1, o2, o3, o4 = cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b)
    return (o1 > EPS) != (o2 > EPS) and (o3 > EPS) != (o4 > EPS) and min(map(abs, (o1, o2, o3, o4))) > EPS


def simple(poly):
    """True when no two sides cross."""
    n = len(poly)
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _cross_at(poly[i], poly[(i + 1) % n], poly[j], poly[(j + 1) % n]):
                return False
    return True


def convex(poly, tol=1e-6):
    p = ccw(poly)
    return all(cross(p[i - 2], p[i - 1], p[i]) >= -tol for i in range(len(p)))


def offset(poly, dist):
    """Moves every side to its left by dist (one number, or one for each side i running from corner i to i+1). For a
    counter-clockwise outline a positive distance goes inward."""
    n = len(poly)
    ds = dist if isinstance(dist, (list, tuple)) else [dist] * n
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        nrm = (-u[1], u[0])
        lines.append(((a[0] + nrm[0] * ds[i], a[1] + nrm[1] * ds[i]), u, (b[0] + nrm[0] * ds[i], b[1] + nrm[1] * ds[i])))
    out = []
    for i in range(n):
        (p, u, pe), (q, v, _) = lines[i - 1], lines[i]
        m = _meet(p, u, q, v)
        if m is None:   # one side runs on into the next: step across where the thickness changes
            out += [pe] if math.dist(pe, q) < 1e-6 else [pe, q]
        else:
            out.append(m)
    return out


def clip(poly, fn):
    """The part of a polygon where fn(point) >= 0, for a function that is linear in x and y."""
    out = []
    for i in range(len(poly)):
        p, q = poly[i - 1], poly[i]
        a, b = fn(p), fn(q)
        if (a >= 0) != (b >= 0):
            t = a / (a - b)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        if b >= 0:
            out.append(q)
    return clean(out, 1e-7)


# ---------------------------------------------------------------- triangles
def _bands(rings):
    """Triangles of an outline and its openings by level bands: each band between two corner heights holds plain trapezoids,
    so openings may touch each other or the edge."""
    ys = sorted({round(p[1], 7) for r in rings for p in r})
    out = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1 - y0 < 1e-6:
            continue
        mid, hits = (y0 + y1) / 2, []
        for r in rings:
            for i in range(len(r)):
                p, q = r[i - 1], r[i]
                if (p[1] > mid) != (q[1] > mid):
                    x = lambda y: p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1])
                    hits.append((x(mid), x(y0), x(y1)))
        hits.sort()
        for (_, a0, a1), (_, b0, b1) in zip(hits[::2], hits[1::2]):
            a, b, c, d = (a0, y0), (b0, y0), (b1, y1), (a1, y1)
            out += [t for t in ((a, b, c), (a, c, d)) if cross(*t) > 1e-9]
    return out


def triangles(poly, holes=()):
    """Splits an outline with openings into triangles: level bands, or its own corners only (ear clipping) without openings."""
    P = ccw(poly)
    if holes:
        return _bands([P, *holes])
    idx = list(range(len(P)))
    out = []
    guard = 0
    while len(idx) > 3 and guard < 20000:
        guard += 1
        done = False
        for k in range(len(idx)):
            i, j, l = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = P[i], P[j], P[l]
            cr = cross(a, b, c)
            if cr < -EPS:
                continue
            if cr <= EPS:   # a straight corner: nothing to cut off
                if (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) >= 0 or math.dist(a, c) < 1e-9:
                    idx.pop(k)
                    done = True
                    break
                continue
            bad = False
            for m in idx:
                q = P[m]
                if m in (i, j, l) or q == a or q == b or q == c:
                    continue
                if cross(a, b, q) >= -EPS and cross(b, c, q) >= -EPS and cross(c, a, q) >= -EPS:
                    bad = True
                    break
            if not bad:
                out.append((a, b, c))
                idx.pop(k)
                done = True
                break
        if not done:
            break
    if len(idx) == 3:
        a, b, c = (P[i] for i in idx)
        if cross(a, b, c) > EPS:
            out.append((a, b, c))
    if abs(sum(cross(*t) for t in out) / 2 - area(P)) > 1e-4 * max(1.0, area(P)):
        return _bands([P])
    return out


# ---------------------------------------------------------------- solids
def shared(poly, hole):
    """The area two outlines have in common."""
    tot = 0.0
    for t in triangles(hole):
        a, b, c = ccw(t)
        part = list(poly)
        for p, q in ((a, b), (b, c), (c, a)):
            part = clip(part, lambda x: cross(p, q, x)) if len(part) > 2 else []
        tot += abs(area(part)) if len(part) > 2 else 0.0
    return tot


def prism(poly, bottom, top, holes=()):
    """(mesh, volume) of an outline standing from bottom to top. Each is a height or a function of (x, y)."""
    zb = bottom if callable(bottom) else (lambda p: bottom)
    zt = top if callable(top) else (lambda p: top)
    m, vol = [], 0.0
    for a, b, c in triangles(poly, holes):
        A = cross(a, b, c) / 2
        vol += A * sum(zt(p) - zb(p) for p in (a, b, c)) / 3
        for p in (a, b, c):
            m += [p[0], p[1], zt(p)]
        for p in (c, b, a):
            m += [p[0], p[1], zb(p)]
    for ring in [ccw(poly)] + [list(reversed(ccw(h))) for h in holes]:
        for i in range(len(ring)):
            p, q = ring[i - 1], ring[i]
            m += quad((p[0], p[1], zb(p)), (q[0], q[1], zb(q)), (q[0], q[1], zt(q)), (p[0], p[1], zt(p)))
    return m, vol


def quad(a, b, c, d):
    return [*a, *b, *c, *a, *c, *d]


def ring_edges(ring, z):
    fz = z if callable(z) else (lambda p: z)
    e = []
    for i in range(len(ring)):
        p, q = ring[i - 1], ring[i]
        e += [p[0], p[1], fz(p), q[0], q[1], fz(q)]
    return e


def prism_edges(poly, bottom, top, holes=()):
    fb = bottom if callable(bottom) else (lambda p: bottom)
    ft = top if callable(top) else (lambda p: top)
    e = []
    for ring in [poly, *holes]:
        e += ring_edges(ring, bottom) + ring_edges(ring, top)
        for p in ring:
            e += [p[0], p[1], fb(p), p[0], p[1], ft(p)]
    return e


def rect(cx, cy, w, d, rot=0.0):
    """A w by d rectangle about a center, turned by rot degrees."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]


def circle(cx, cy, r, n=20):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def bar(a, b, section):
    """(mesh, edges) of a section, given as (across, up) points running counter-clockwise, carried from a to b."""
    d = [b[i] - a[i] for i in range(3)]
    L = math.sqrt(sum(x * x for x in d)) or 1.0
    d = [x / L for x in d]
    h = math.hypot(d[0], d[1])
    side = (d[1] / h, -d[0] / h, 0.0) if h > 1e-6 else (1.0, 0.0, 0.0)
    up = (side[1] * d[2] - side[2] * d[1], side[2] * d[0] - side[0] * d[2], side[0] * d[1] - side[1] * d[0])
    at = lambda o, u, v: tuple(o[i] + side[i] * u + up[i] * v for i in range(3))
    A, B = [at(a, u, v) for u, v in section], [at(b, u, v) for u, v in section]
    m, e = [], []
    n = len(section)
    for i in range(n):
        j = (i + 1) % n
        m += quad(A[i], B[i], B[j], A[j])
        e += [*A[i], *A[j], *B[i], *B[j]]
        if n <= 8:
            e += [*A[i], *B[i]]
    for t in triangles(section):                # both ends, whatever the section's outline
        m += [v for u, w in t for v in at(a, u, w)] + [v for u, w in reversed(t) for v in at(b, u, w)]
    if mesh_volume(m) < 0:
        m = [v for t in range(0, len(m), 9) for v in (*m[t:t + 3], *m[t + 6:t + 9], *m[t + 3:t + 6])]
    return m, e


def mesh_volume(m):
    """Volume enclosed by a mesh, from the signed tetrahedra to one point: a second way to measure every solid."""
    if len(m) < 9:
        return 0.0
    ox, oy, oz = m[0], m[1], m[2]
    v = 0.0
    for i in range(0, len(m), 9):
        ax, ay, az, bx, by, bz, cx, cy, cz = m[i:i + 9]
        ax -= ox; bx -= ox; cx -= ox; ay -= oy; by -= oy; cy -= oy; az -= oz; bz -= oz; cz -= oz
        v += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
    return v / 6


def mesh_area(m):
    s = 0.0
    for i in range(0, len(m), 9):
        ux, uy, uz = m[i + 3] - m[i], m[i + 4] - m[i + 1], m[i + 5] - m[i + 2]
        vx, vy, vz = m[i + 6] - m[i], m[i + 7] - m[i + 1], m[i + 8] - m[i + 2]
        s += math.sqrt((uy * vz - uz * vy) ** 2 + (uz * vx - ux * vz) ** 2 + (ux * vy - uy * vx) ** 2)
    return s / 2


# ---------------------------------------------------------------- closed loops in a set of lines (rooms)
def loops(segs, tol=0.12, outlines=False):
    """The enclosed spaces in a set of lines. segs: [(a, b, key)]. Lines are split where they meet and loose ends dropped.
    Returns [(ring, keys, holes)]: ring counter-clockwise on the lines, keys the line behind each side, and holes
    [(ring clockwise, keys)] for separate groups of lines standing inside. With outlines=True it returns the outer outlines
    instead, one for each separate group: [(ring clockwise, keys)]."""
    nodes = []

    def node(p):
        for i, q in enumerate(nodes):
            if abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol:
                return i
        nodes.append((p[0], p[1]))
        return len(nodes) - 1
    cuts = []
    for a, b, k in segs:
        cuts.append([(0.0, node(a)), (1.0, node(b))])
    for i, (a, b, _) in enumerate(segs):
        d = (b[0] - a[0], b[1] - a[1])
        L2 = d[0] ** 2 + d[1] ** 2
        if L2 < tol * tol:
            continue
        for j, (c, e, _) in enumerate(segs):
            if i == j:
                continue
            for p in (c, e):   # an end resting on this line
                t = ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / L2
                if 0 < t < 1 and math.dist(p, (a[0] + t * d[0], a[1] + t * d[1])) <= tol:
                    cuts[i].append((t, node(p)))
            if j > i and _cross_at(a, b, c, e):
                m = _meet(a, d, c, (e[0] - c[0], e[1] - c[1]))
                if m:
                    n = node(m)
                    cuts[i].append((math.dist(a, m) / math.sqrt(L2), n))
                    cuts[j].append((math.dist(c, m) / math.dist(c, e), n))
    edge = {}
    for (a, b, k), cs in zip(segs, cuts):
        cs.sort()
        for (_, u), (_, v) in zip(cs, cs[1:]):
            if u != v:
                edge.setdefault((u, v), k)
                edge.setdefault((v, u), k)
    while True:   # drop loose ends
        deg = {}
        for u, v in edge:
            deg.setdefault(u, []).append(v)
        loose = [u for u, vs in deg.items() if len(vs) == 1]
        if not loose:
            break
        for u in loose:
            v = deg[u][0]
            edge.pop((u, v), None)
            edge.pop((v, u), None)
    order = {u: sorted(vs, key=lambda v: math.atan2(nodes[v][1] - nodes[u][1], nodes[v][0] - nodes[u][0])) for u, vs in deg.items()}
    seen, solid, outer = set(), [], []
    for s in edge:
        if s in seen:
            continue
        ring, keys, e = [], [], s
        while e not in seen:
            seen.add(e)
            u, v = e
            ring.append(nodes[u])
            keys.append(edge[e])
            vs = order[v]
            e = (v, vs[vs.index(u) - 1])   # the next line clockwise keeps the space on the left
        A = area(ring)
        if A > 0.5:
            solid.append((ring, keys, []))
        elif A < -0.5:
            outer.append((ring, keys))
    if outlines:
        return outer
    for ring, keys in outer:   # a separate group of lines: a hole in the smallest space around it
        mine = {round(p[0], 6) + 1j * round(p[1], 6) for p in ring}
        best = None
        for sp in solid:
            if any((round(p[0], 6) + 1j * round(p[1], 6)) in mine for p in sp[0]):
                continue
            if inside(ring[0], sp[0]) and (best is None or area(sp[0]) < area(best[0])):
                best = sp
        if best:
            best[2].append((ring, keys))
    return solid


def minus(poly, others, least=2.0):
    """What is left of an outline after others are taken out of it: [outline], counter-clockwise, largest first. Pieces under
    `least` square feet, and slivers under 3 in wide, are dropped."""
    rings = [[tuple(p) for p in r] for r in [poly, *others] if len(r) > 2]
    segs = [(r[i], r[(i + 1) % len(r)], 0) for r in rings for i in range(len(r)) if math.dist(r[i], r[(i + 1) % len(r)]) > .05]
    out = []
    for ring, _, _ in loops(segs, tol=.05):
        c = max(triangles(ring), key=lambda t: abs(area(t)), default=None)
        if not c:
            continue
        m = (sum(p[0] for p in c) / 3, sum(p[1] for p in c) / 3)
        if inside(m, rings[0]) and not any(inside(m, r) for r in rings[1:]) and area(ring) > max(least, perimeter(ring) * .125):
            out.append(straight(ring))
    return sorted(out, key=lambda r: -area(r))


def packed(vals):
    """A flat list of numbers as base64 float32, the form the viewer loads."""
    import base64
    from array import array
    import sys
    a = array("f", vals)
    if sys.byteorder == "big":
        a.byteswap()
    return base64.b64encode(a.tobytes()).decode("ascii")
