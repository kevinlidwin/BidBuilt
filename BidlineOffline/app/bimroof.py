"""Roof shapes for the building modeler.

A roof is an outline and a rule that gives the height of its underside at every point of the plan. Each sloping side of the
outline lifts one plane from its eave; the outline itself says how those planes combine. At an outside corner the lower of
the two planes is the roof (a hip), at an inside corner the higher one is (a valley), so any outline that does not cross
itself can be roofed, L, T and U shapes included. Sides that do not slope are gable ends. Barrel vaults, one-way slopes and
flat roofs with points raised or lowered give planes of their own, and dormers are set into the finished surface.
The result is a list of flat faces: solids, areas and the lengths of eaves, rakes, ridges, hips and valleys come from them."""
import math

import bimgeom as G

SHAPES = ("flat", "shed", "gable", "hip", "slope", "vault", "shaped", "kept")
NAMES = {"flat": "Flat", "shed": "Shed", "gable": "Gable", "hip": "Hip", "slope": "One-way slope", "vault": "Barrel vault", "shaped": "Flat with raised or lowered points", "kept": "As opened"}
STRIPS = 24          # flat strips a barrel vault is drawn with
EPS = 1e-7


class RoofError(ValueError):
    pass


EDGES = ("metal", "parapet")         # besides the coping a flat roof's type is priced with
RIM = 3.0                            # feet a parapet stands over the roof until another height is typed
EDGE_COST = {"metal": (("RF-GRAVSTOP", "perimeter", 1), ("ROOF-NAILER", "perimeter", 1)), "parapet": (("ROOF-BASEFL", "parapet", 1), ("ROOF-CANT", "parapet", 1))}


def carries(w, t):
    """True for a wall that can run past a flat roof as its parapet: an outside wall, not of glass, whose top is not fixed."""
    return bool(t.get("ext") and not t.get("glass") and not w.get("height") and not w.get("top") and not w.get("prof") and w.get("phase") != "demo")


def within(e, walls, T):
    """The outline of a flat roof inside the parapet walls round it, and how many feet of its sides have one: (outline, feet)."""
    P, back, feet = e["poly"], [], 0.0
    for i, a in enumerate(P):
        b = P[(i + 1) % len(P)]
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L else (1, 0)
        on, deep = 0.0, 0.0
        for w in walls:
            th = T[w["type"]]["thick"] / 12
            s, off = zip(*[((p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1], abs((p[1] - a[1]) * u[0] - (p[0] - a[0]) * u[1])) for p in (w["a"], w["b"])])
            k = min(L, max(s) + th / 2) - max(0, min(s) - th / 2)
            if max(off) < th + .1 and k > .1 and not w.get("bulge"):
                on, deep = on + k, max(deep, max(off) + th / 2)
        back.append(deep if on > L / 2 else 0.0)
        feet += min(on, L) if on > L / 2 else 0.0
    try:
        Q = G.clean(G.offset(P, back))
    except (ZeroDivisionError, ValueError):
        Q = P
    if len(Q) < 3 or not G.simple(Q) or G.area(Q) < .5 * G.area(P):
        return P, 0.0
    return Q, feet * G.perimeter(Q) / G.perimeter(P)


def edge_cost(e, cost):
    """The price lines of a roof with what its edge changes: edge metal in place of coping, or flashing up the inside of a parapet."""
    kind = e.get("edge")
    if kind == "metal":
        cost = [c for c in cost if c[0] != "COPING"]
    return [*cost, *EDGE_COST.get(kind, ())]


def at(pl, p):
    return pl[0] * p[0] + pl[1] * p[1] + pl[2]


def _through(p, up, slope, z):
    """The plane at height z on the line through p, rising by slope in the direction up (a unit vector)."""
    a, b = up[0] * slope, up[1] * slope
    return (a, b, z - a * p[0] - b * p[1])


def _cut(poly, a, b, c):
    """The part of a convex outline where a x + b y + c >= 0."""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        f, g = a * p[0] + b * p[1] + c, a * q[0] + b * q[1] + c
        if f >= -EPS:
            out.append(p)
        if (f > EPS and g < -EPS) or (f < -EPS and g > EPS):
            t = f / (f - g)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out if len(out) >= 3 and abs(G.area(out)) > 1e-6 else []


def _minus(poly, hole):
    """A convex outline less another convex one (counter-clockwise), as convex pieces."""
    out, rest = [], poly
    for i in range(len(hole)):
        a, b = hole[i], hole[(i + 1) % len(hole)]
        n = (-(b[1] - a[1]), b[0] - a[0])
        L = math.hypot(*n)
        if L < 1e-9:
            continue
        n = (n[0] / L, n[1] / L)
        c = -(n[0] * a[0] + n[1] * a[1])
        o = _cut(rest, -n[0], -n[1], -c)
        if o:
            out.append(o)
        rest = _cut(rest, n[0], n[1], c)
        if not rest:
            break
    return out


# ---------------------------------------------------------------- how an outline's sides combine
def _hull(pts, idx):
    """Indices of the corners of the convex hull, counter-clockwise."""
    s = sorted(idx, key=lambda i: (pts[i][0], pts[i][1]))

    def half(seq):
        h = []
        for i in seq:
            while len(h) > 1 and G.cross(pts[h[-2]], pts[h[-1]], pts[i]) <= 1e-9:
                h.pop()
            h.append(i)
        return h[:-1]
    return half(s) + half(s[::-1])


def rule(poly):
    """The outline's sides as a nested rule: ("min", [...]) where they meet at outside corners, ("max", [...]) around an
    inside corner; a number is one side. Every side is used once."""
    n = len(poly)

    def chain(ids, op):
        # ids: a run of corners whose first and last lie on the hull of the run
        if len(ids) == 2:
            return ids[0]
        h = set(_hull(poly, ids)) | {ids[0], ids[-1]}
        keep = [k for k, i in enumerate(ids) if i in h]
        if len(keep) == 2:          # corners along a straight side
            return (op, ids[:-1])
        return (op, [chain(ids[a:b + 1], "max" if op == "min" else "min") for a, b in zip(keep, keep[1:])])
    h = set(_hull(poly, list(range(n))))
    s = min(h)
    ring = [(s + k) % n for k in range(n)] + [s]
    keep = [k for k, i in enumerate(ring) if i in h]
    return ("min", [chain(ring[a:b + 1], "max") for a, b in zip(keep, keep[1:])])


def _value(r, planes, p):
    if isinstance(r, int):
        return at(planes[r], p) if planes[r] else math.inf
    v = [_value(x, planes, p) for x in r[1]]
    return min(v) if r[0] == "min" else max(v)


def _split(r, planes, cell):
    """The cell cut into pieces with one plane each: [(piece, side or None)]."""
    if isinstance(r, int):
        return [(cell, r if planes[r] else None)]
    out = [(cell, None if r[0] == "min" else -1)]      # -1: nothing yet, the lowest there is
    for x in r[1]:
        nxt = []
        for c, i in out:
            for d, j in _split(x, planes, c):
                if i == -1 or i == j:
                    nxt.append((d, j))
                elif i is None or j is None:             # a side that does not slope sets no limit
                    nxt.append((d, (j if i is None else i) if r[0] == "min" else None))
                else:
                    a, b, k = (planes[i][m] - planes[j][m] for m in range(3))
                    if abs(a) < 1e-12 and abs(b) < 1e-12:
                        first = (k <= 0) == (r[0] == "min")
                        nxt.append((d, i if first else j))
                        continue
                    lo, hi = _cut(d, -a, -b, -k), _cut(d, a, b, k)   # where i is the lower plane, and where j is
                    if lo:
                        nxt.append((lo, i if r[0] == "min" else j))
                    if hi:
                        nxt.append((hi, j if r[0] == "min" else i))
        out = nxt
    return out


# ---------------------------------------------------------------- which sides slope
def _sides(poly):
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        L = math.dist(a, b)
        out.append((a, (-(b[1] - a[1]) / L, (b[0] - a[0]) / L), L))
    return out


def slopes(poly, shape, turn=False):
    """Which sides of the outline slope for a named shape: a list of True and False."""
    S = _sides(poly)
    n = len(poly)
    if shape == "hip":
        return [True] * n
    if n == 4 and G.convex(poly):
        long = 0 if S[0][2] + S[2][2] >= S[1][2] + S[3][2] - 1e-6 else 1
        k = long ^ (1 if turn else 0)
        return [i == k or shape == "gable" and i == k + 2 for i in range(4)]
    if shape == "shed":
        k = max(range(n), key=lambda i: S[i][2])
        k = (k + (1 if turn else 0)) % n
        return [i == k for i in range(n)]
    # a gable end: outside corners at both ends, where an all-hip roof would leave a triangle
    planes = [_through(a, k, 1.0, 0.0) for a, k, _ in S]
    r = rule(poly)
    size, deep = [0.0] * n, [0.0] * n
    for cell in G.triangles(poly):
        for c, i in _split(r, planes, G.ccw(cell)):
            size[i] += abs(G.area(c))
            deep[i] = max([deep[i]] + [at(planes[i], p) for p in c])
    corner = [G.cross(poly[i - 1], poly[i], poly[(i + 1) % n]) > 0 for i in range(n)]
    out = [not (corner[i] and corner[(i + 1) % n] and size[i] <= S[i][2] * deep[i] * .5 + .05) for i in range(n)]
    return out if any(out) else [True] * n


# ---------------------------------------------------------------- the surface
def over(poly, z, tops):
    """The roof over a ceiling: (its object, its surface), the lowest one that covers the middle of the ceiling and most of it."""
    c = max(G.triangles(poly), key=lambda t: abs(G.area(t)))
    m = (sum(p[0] for p in c) / 3, sum(p[1] for p in c) / 3)
    on = [(s.under(m), e, s) for e, s in tops if G.inside(m, s.outline) and s.under(m) > z - 1]
    on = min(on, key=lambda x: x[0], default=None)
    return on and on[1:]


def lid(poly, holes, base, thick, rise, s):
    """A ceiling that slopes with the roof over it. base: the height of its underside at the low side; rise: inches in 12 on the
    steepest side of the roof, never more than the roof's own. Answers faces [(outline, plane of the underside)], area along the
    slope, plan, mesh, edges, peak, around (mean height along its outline), over (how far it stands into the roof) and ridges."""
    parts = []
    for face, pl in s.faces:
        for f in [G.ccw(face)] if G.convex(face) else [G.ccw(t) for t in G.triangles(face)]:
            cut = list(poly)
            for i in range(len(f)):
                a, b = f[i - 1], f[i]
                cut = G.clip(cut, lambda x: G.cross(a, b, x)) if len(cut) > 2 else []
            if len(cut) > 2 and abs(G.area(cut)) > .01:
                parts.append((G.ccw(cut), pl))
    steep = max((math.hypot(pl[0], pl[1]) for _, pl in parts), default=0)
    k = min(1.0, rise / 12 / steep) if steep > 1e-6 else 0.0
    low = min((at(pl, p) for part, pl in parts for p in part), default=base)
    faces = [(part, (pl[0] * k, pl[1] * k, base + k * (pl[2] - low))) for part, pl in parts]
    out = {"faces": faces, "area": 0.0, "plan": 0.0, "mesh": [], "edges": [], "ridges": [], "peak": base, "over": max(0.0, base + thick - low)}
    z = lambda p: min(faces, key=lambda f: _far(p, f[0]))[1]
    for part, pl in faces:
        up = thick * math.sqrt(1 + pl[0] ** 2 + pl[1] ** 2)
        inn = [h for h in holes if all(G.inside(p, part) for p in h)]
        gone = sum(abs(G.area(h)) for h in inn) + sum(G.shared(part, h) for h in holes if h not in inn)
        out["mesh"] += G.prism(part, lambda p: at(pl, p), lambda p: at(pl, p) + up, inn)[0]
        out["plan"] += abs(G.area(part)) - gone
        out["area"] += (abs(G.area(part)) - gone) * math.sqrt(1 + pl[0] ** 2 + pl[1] ** 2)
        out["peak"] = max(out["peak"], *(at(pl, p) for p in part))
        for i in range(len(part)):
            a, b = part[i - 1], part[i]
            L = math.dist(a, b)
            if L < .01:
                continue
            m = ((a[0] + b[0]) / 2 + (b[1] - a[1]) / L * .02, (a[1] + b[1]) / 2 - (b[0] - a[0]) / L * .02)      # just outside this side
            mate = next((q for f, q in faces if f is not part and G.inside(m, f)), None)
            if mate is None or max(abs(x - y) for x, y in zip(mate, pl)) > 1e-4:
                for d in (0, up):
                    out["edges"] += [*a, at(pl, a) + d, *b, at(pl, b) + d]
                if mate is not None and [list(b), list(a)] not in out["ridges"]:
                    out["ridges"].append([list(a), list(b)])
    tot = run = 0.0
    for i in range(len(poly)):
        a, b = poly[i - 1], poly[i]
        L, n = math.dist(a, b), 24
        for j in range(n):
            t = (j + .5) / n
            p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            tot += at(z(p), p) * L / n
        run += L
    out["around"] = tot / run if run else base
    return out


def _far(p, ring):      # 0 inside, else how far outside
    if G.inside(p, ring):
        return 0.0
    out = 1e9
    for i in range(len(ring)):
        a, b = ring[i - 1], ring[i]
        L = math.dist(a, b) or 1e-9
        t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L ** 2))
        out = min(out, math.dist(p, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)))
    return out


class Surface:
    """faces: [(outline, plane)], where plane is (a, b, c) for z = a x + b y + c, the roof's underside."""

    def __init__(self, shape, outline, faces, planes, fn, notes=()):
        self.shape, self.outline, self.faces, self.planes, self.fn, self.notes = shape, outline, faces, planes, fn, list(notes)
        self.extra = []       # walls of dormers: [(four or three corners in space)]
        self.holes = []       # openings cut through the roof: outlines on plan
        self.dormers = {"count": 0, "wall": 0.0, "roof": 0.0}

    def under(self, p):
        return self.fn(p)

    def lines(self):
        """Every edge between or around the faces: [(kind, p, q, length in space)]."""
        out = []
        box = [(min(v[0] for v in f), min(v[1] for v in f), max(v[0] for v in f), max(v[1] for v in f)) for f, _ in self.faces]
        for me, (poly, pl) in enumerate(self.faces):
            n = len(poly)
            mine = box[me]
            by = [f for f, b in zip(self.faces, box) if f[0] is not poly and b[0] < mine[2] + .01 and b[2] > mine[0] - .01 and b[1] < mine[3] + .01 and b[3] > mine[1] - .01]     # faces next to this one
            for i in range(n):
                p, q = poly[i], poly[(i + 1) % n]
                L = math.dist(p, q)
                if L < 1e-4:
                    continue
                # a side may border several faces: cut it where theirs end
                u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
                cuts = {0.0, L}
                for other, _ in by:
                    for v in other:
                        s = (v[0] - p[0]) * u[0] + (v[1] - p[1]) * u[1]
                        if 1e-4 < s < L - 1e-4 and abs(-(v[0] - p[0]) * u[1] + (v[1] - p[1]) * u[0]) < 1e-4:
                            cuts.add(round(s, 5))
                cuts = sorted(cuts)
                for a, b in zip(cuts, cuts[1:]):
                    m = (p[0] + u[0] * (a + b) / 2, p[1] + u[1] * (a + b) / 2)
                    away = (m[0] + u[1] * .002, m[1] - u[0] * .002)
                    pa, pb = (p[0] + u[0] * a, p[1] + u[1] * a), (p[0] + u[0] * b, p[1] + u[1] * b)
                    rise = pl[0] * u[0] + pl[1] * u[1]
                    L3 = (b - a) * math.hypot(1, rise)
                    mate = next((x for f, x in by if G.inside(away, f)), None)
                    if mate is None:
                        up = -pl[0] * u[1] + pl[1] * u[0]      # does the face rise from this edge inward?
                        kind = "eave" if abs(rise) < 1e-6 and up >= -1e-9 else "top" if abs(rise) < 1e-6 else "rake"
                        if any(_near(m, h[j - 1], h[j]) < 1e-3 for h in self.holes for j in range(len(h))):
                            kind = "opening"                   # the edge of an opening is no eave
                        out.append((kind, pa, pb, L3))
                    elif max(abs(x - y) for x, y in zip(mate[:2], pl[:2])) < 1e-6:
                        if abs(at(mate, m) - at(pl, m)) > .01:
                            out.append(("step", pa, pb, L3 / 2))
                    elif abs(at(mate, m) - at(pl, m)) > .01:
                        out.append(("step", pa, pb, L3 / 2))
                    else:
                        inn = (m[0] - u[1], m[1] + u[0])         # one foot into this face
                        kind = "valley" if at(mate, inn) < at(pl, inn) else "ridge" if abs(rise) < 1e-6 else "hip"
                        out.append((kind, pa, pb, L3 / 2))       # each is met from both of its faces
        return out


def surface(e, t, z0):
    """The roof element e of type t with its eaves at height z0."""
    poly = G.ccw(e["poly"])
    over = float(e.get("overhang") or 0)
    shape = e.get("shape") or t.get("shape") or "flat"
    pitch = float(e["pitch"] if e.get("pitch") is not None else t.get("pitch") or 0) / 12
    turn = bool(e.get("turn"))
    notes = []
    own = e.get("edges") if len(e.get("edges") or []) == len(poly) else None
    reach = [-float(x["over"]) if x and x.get("over") is not None else -over for x in own or [None] * len(poly)]
    ring = [tuple(p) for p in (G.offset(poly, reach) if any(reach) else poly)]
    if not G.simple(ring) or G.area(ring) <= 0:
        ring, over = [tuple(p) for p in poly], 0
        notes.append("The overhang does not fit this outline, so it is left off.")
    cells = [G.ccw(c) for c in G.triangles(ring)]
    if shape in ("hip", "gable", "shed") and (pitch > 0 or own):
        S, on = _sides(poly), slopes(poly, shape, turn)
        planes = []
        for i, (a, n, _) in enumerate(S):
            x = (own[i] if own else None) or {}
            yes = x["on"] if x.get("on") is not None else on[i]
            p = float(x["pitch"]) / 12 if x.get("pitch") is not None else pitch
            planes.append(_through(a, n, p, z0 + float(x.get("up") or 0)) if yes and p > 0 else None)
        if not any(planes):
            return flat(ring, z0, cells, notes + ["No side of this roof slopes, so it is flat."])
        r = rule(poly)
        faces = [(c, planes[i]) for cell in cells for c, i in _split(r, planes, cell) if i not in (None, -1)]
        used = [p for p in planes if p]
        bare = [c for cell in cells for c, i in _split(r, planes, cell) if i in (None, -1)]
        if bare:             # no sloping side reaches here: carry the nearest plane on
            notes.append("Part of this roof has no sloping side of its own. Let another side slope.")
            faces += [(c, max(used, key=lambda pl: at(pl, c[0]))) for c in bare]

        def fn(p):
            v = _value(r, planes, p)
            return v if math.isfinite(v) else max(at(q, p) for q in used)
        s = Surface(shape, ring, _merge(faces), used, fn, notes)
    elif shape == "slope" and pitch > 0:
        d = math.radians(float(e.get("dir") or 0))
        u = (math.cos(d), math.sin(d))
        low = min(p[0] * u[0] + p[1] * u[1] for p in poly)
        pl = (u[0] * pitch, u[1] * pitch, z0 - low * pitch)
        s = Surface(shape, ring, [(c, pl) for c in cells], [pl], lambda p: at(pl, p), notes)
    elif shape == "vault":
        s = _vault(e, poly, ring, cells, z0, turn, notes)
    elif shape == "kept" and e.get("faces"):
        s = _kept(e, ring, z0, notes)
    elif shape == "shaped" and e.get("pts"):
        s = _shaped(e, ring, z0, notes)
    else:
        s = flat(ring, z0, cells, notes)
    if e.get("cutoff"):
        _top_off(s, z0 + float(e["cutoff"]))
    for d in e.get("dormers") or []:
        _dormer(s, d)
    for h in e.get("holes") or []:
        _hole(s, h)
    return s


def cuts(e, els, T):
    """The openings of roof e: those drawn in it, and one under every skylight or hatch (an item whose type has "roofcut")
    that stands on it, the size of the item."""
    out = [h for h in e.get("holes") or []]
    for x in els:
        t = T.get(x.get("type")) or {}
        if x.get("kind") == "item" and t.get("roofcut") and x.get("level") == e["level"] and x.get("p") and G.inside(x["p"], e["poly"]):
            w, d = (x[k] if x.get(k) is not None else t.get(k) or 2 for k in ("w", "d"))
            out.append([list(p) for p in G.rect(*x["p"], w, d, float(x.get("rot") or 0))])
    return out


def _near(p, a, b):
    L = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    t = min(1, max(0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L)) if L > 0 else 0
    return math.dist(p, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))


def _hole(s, h):
    """An opening cut through the roof, for a skylight, a hatch or a shaft: a convex outline on plan."""
    h = G.ccw([tuple(p) for p in h])
    if len(h) < 3 or abs(G.area(h)) < .25 or not G.convex(h, 1e-6):
        s.notes.append("An opening in a roof has to be a simple shape without notches, so one is left out.")
        return False
    if not all(G.inside(p, s.outline) for p in h) or any(G.inside(p, o) or G.inside(q, h) for o in s.holes for p in h for q in o):
        s.notes.append("An opening reaches past the edge of this roof or into another opening, so it is not cut out.")
        return False
    s.faces = [(b, pl) for f, pl in s.faces for b in (_minus(G.ccw(f), h) if _and(G.ccw(f), h) else [f])]
    s.holes.append(h)
    return True


def flat(ring, z0, cells, notes=()):
    pl = (0.0, 0.0, z0)
    return Surface("flat", ring, [(c, pl) for c in cells], [pl], lambda p: z0, notes)


def _vault(e, poly, ring, cells, z0, turn, notes):
    S = _sides(poly)
    k = max(range(len(S)), key=lambda i: S[i][2])
    n = S[k][1]                       # across the barrel: square to its longest side
    if turn:
        n = (-n[1], n[0])
    s_of = lambda p: p[0] * n[0] + p[1] * n[1]
    lo, hi = min(map(s_of, poly)), max(map(s_of, poly))
    w = hi - lo
    rise = min(float(e.get("rise") or w / 4), w / 2)
    R = (w * w / 4 + rise * rise) / (2 * rise)
    half = math.asin(min(1, w / 2 / R))
    arc = lambda q: (lo + w / 2 + R * math.sin(q), z0 + rise - R + R * math.cos(q))
    knots = [arc(-half + 2 * half * i / STRIPS) for i in range(STRIPS + 1)]
    planes = []
    for (s0, a), (s1, b) in zip(knots, knots[1:]):
        m = (b - a) / (s1 - s0)
        planes.append((n[0] * m, n[1] * m, a - m * s0))
    faces = []
    for i, pl in enumerate(planes):
        for c in cells:
            if i:
                c = _cut(c, n[0], n[1], -knots[i][0])
            if c and i < STRIPS - 1:
                c = _cut(c, -n[0], -n[1], knots[i + 1][0])
            if c:
                faces.append((c, pl))
    return Surface("vault", ring, _merge(faces), planes, lambda p: min(at(q, p) for q in planes), notes)


def _kept(e, ring, z0, notes):
    """The faces measured from an opened model: [[(x, y, height above the eave)]], flat and convex."""
    faces = []
    for f in e["faces"]:
        f = f if G.area([v[:2] for v in f]) >= 0 else f[::-1]
        a = max(range(1, len(f) - 1), key=lambda i: abs(G.cross(f[0], f[i], f[i + 1])))
        p, q, r = f[0], f[a], f[a + 1]
        D = G.cross(p, q, r)
        if abs(D) < 1e-6:
            continue
        gx = ((q[2] - p[2]) * (r[1] - p[1]) - (r[2] - p[2]) * (q[1] - p[1])) / D
        gy = ((r[2] - p[2]) * (q[0] - p[0]) - (q[2] - p[2]) * (r[0] - p[0])) / D
        pl = (gx, gy, z0 + p[2] - gx * p[0] - gy * p[1])
        pl = next((x for _, x in faces if max(abs(at(x, v) - at(pl, v)) for v in f) < .004 and abs(x[0] - gx) + abs(x[1] - gy) < .004), pl)     # one plane stays one plane
        faces.append(([tuple(v[:2]) for v in f], pl))
    if not faces:
        return flat(ring, z0, [G.ccw(c) for c in G.triangles(ring)], notes)
    planes = list({x: 1 for _, x in faces})
    box = [(min(v[0] for v in f), min(v[1] for v in f), max(v[0] for v in f), max(v[1] for v in f)) for f, _ in faces]

    def fn(p):
        for (f, pl), b in zip(faces, box):
            if b[0] - .01 <= p[0] <= b[2] + .01 and b[1] - .01 <= p[1] <= b[3] + .01 and all(G.cross(f[i - 1], f[i], p) >= -1e-3 for i in range(len(f))):
                return at(pl, p)
        return at(min(faces, key=lambda f: min(math.dist(p, q) for q in f[0]))[1], p)
    return Surface("vault" if len(planes) > 24 else "kept", ring, faces, planes, fn, notes)


def _shaped(e, ring, z0, notes):
    """A flat roof with points raised or lowered: corners near a point take its height, points inside make new corners."""
    pts = [[*p, 0.0] for p in ring]
    tri = []
    find = {(round(p[0], 6), round(p[1], 6)): i for i, p in enumerate(ring)}
    for t in G.triangles(ring):
        t = G.ccw(t)
        tri.append([find[(round(p[0], 6), round(p[1], 6))] for p in t])
    for x, y, dz in e["pts"]:
        near = next((i for i in range(len(ring)) if math.dist(ring[i], (x, y)) < 1.5 + 1.5 * float(e.get("overhang") or 0)), None)
        if near is not None:
            pts[near][2] = dz
            continue
        same = next((i for i in range(len(ring), len(pts)) if math.dist(pts[i][:2], (x, y)) < .1), None)
        if same is not None:
            pts[same][2] = dz
            continue
        if not G.inside((x, y), ring):
            notes.append("A raised or lowered point lies outside the roof, so it is not used.")
            continue
        n = len(pts)
        pts.append([x, y, dz])
        new = []
        for t in tri:
            c = [G.cross(pts[t[i]], pts[t[(i + 1) % 3]], (x, y)) for i in range(3)]
            if min(c) >= -1e-9:
                new += [[t[i], t[(i + 1) % 3], n] for i in range(3) if c[i] > 1e-9]
            else:
                new.append(t)
        tri = new
    fixed = {frozenset((i, (i + 1) % len(ring))) for i in range(len(ring))}
    for _ in range(4 * len(tri) * len(tri)):       # even triangles, so a point drains evenly
        own = {}
        for k, t in enumerate(tri):
            for i in range(3):
                own.setdefault(frozenset((t[i], t[(i + 1) % 3])), []).append((k, t[(i + 2) % 3]))
        for ed, ks in own.items():
            if ed in fixed or len(ks) != 2:
                continue
            (k0, c), (k1, d) = ks
            i = next(i for i in range(3) if tri[k0][i] == c)
            a, b = tri[k0][(i + 1) % 3], tri[k0][(i + 2) % 3]
            P = [pts[q] for q in (a, b, c, d)]
            if G.cross(P[2], P[0], P[3]) <= 1e-9 or G.cross(P[3], P[1], P[2]) <= 1e-9:
                continue
            ang = lambda o, p, q: math.atan2(abs(G.cross(o, p, q)), (p[0] - o[0]) * (q[0] - o[0]) + (p[1] - o[1]) * (q[1] - o[1]))
            if ang(P[2], P[0], P[1]) + ang(P[3], P[0], P[1]) > math.pi + 1e-7:
                tri[k0], tri[k1] = [c, a, d], [d, b, c]
                break
        else:
            break
    faces = []
    for t in tri:
        a, b, c = (pts[i] for i in t)
        D = G.cross(a, b, c)
        if abs(D) < 1e-9:
            continue
        gx = ((b[2] - a[2]) * (c[1] - a[1]) - (c[2] - a[2]) * (b[1] - a[1])) / D
        gy = ((c[2] - a[2]) * (b[0] - a[0]) - (b[2] - a[2]) * (c[0] - a[0])) / D
        faces.append(([tuple(a[:2]), tuple(b[:2]), tuple(c[:2])], (gx, gy, z0 + a[2] - gx * a[0] - gy * a[1])))

    def fn(p):
        for f, pl in faces:
            if all(G.cross(f[i], f[(i + 1) % 3], p) >= -1e-4 for i in range(3)):
                return at(pl, p)
        return at(min(faces, key=lambda f: min(math.dist(p, q) for q in f[0]))[1], p)
    return Surface("shaped", ring, faces, [f[1] for f in faces], fn, notes)


def _top_off(s, z):
    """Stops the roof at a level height, for a second roof to stand on."""
    out = []
    for c, pl in s.faces:
        c = _cut(c, -pl[0], -pl[1], z - pl[2]) if abs(pl[0]) + abs(pl[1]) > 1e-9 else c if pl[2] <= z else []
        if c:
            out.append((c, pl))
    s.faces = out
    f = s.fn
    s.fn = lambda p: min(z, f(p))
    s.planes = s.planes + [(0.0, 0.0, z)]


def _merge(faces):
    """Joins neighbouring pieces of one plane where the result stays convex, so fewer lines are drawn."""
    out = [(G.ccw(c), pl) for c, pl in faces]
    again = True
    while again:
        again = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                if max(abs(x - y) for x, y in zip(out[i][1], out[j][1])) > 1e-9:
                    continue
                u = _join(out[i][0], out[j][0])
                if u:
                    out[i] = (u, out[i][1])
                    del out[j]
                    again = True
                    break
            if again:
                break
    return out


def _join(a, b):
    same = lambda p, q: abs(p[0] - q[0]) < 1e-5 and abs(p[1] - q[1]) < 1e-5
    for i in range(len(a)):
        for j in range(len(b)):
            if same(a[i], b[(j + 1) % len(b)]) and same(a[(i + 1) % len(a)], b[j]):
                r = G.clean([a[(i + 1 + k) % len(a)] for k in range(len(a))] + [b[(j + 2 + k) % len(b)] for k in range(len(b) - 2)], 1e-5)
                k = 0
                while len(r) > 2 and k < len(r):        # pieces that share two sides in a row leave a spike behind
                    if same(r[k - 1], r[(k + 1) % len(r)]):
                        cut = {k, (k + 1) % len(r)}
                        r = G.clean([x for m, x in enumerate(r) if m not in cut], 1e-5)
                        k = 0
                    else:
                        k += 1
                if len(r) >= 3 and G.convex(r, 1e-5) and abs(G.area(r) - G.area(a) - G.area(b)) < 1e-4:
                    return r
    return None


# ---------------------------------------------------------------- dormers
def _dormer(s, d):
    """A dormer set into a sloping face: its front stands at d["p"], d["w"] wide with its eaves d["h"] above the roof there.
    Without a height it takes the tallest that fits, up to 4 ft."""
    if not d.get("h"):
        n = len(s.notes)
        for h in (4, 3.5, 3, 2.5, 2, 1.5, 1, .5):
            del s.notes[n:]
            if _dormer(s, {**d, "h": h}):
                break
        return
    p, w, h = tuple(d["p"]), float(d.get("w") or 6), float(d["h"])
    face = next(((c, pl) for c, pl in s.faces if G.inside(p, c)), None)
    if not face or math.hypot(*face[1][:2]) < .05:
        s.notes.append("A dormer has to stand on a sloping part of the roof.")
        return False
    pl = face[1]
    m = math.hypot(*pl[:2])
    u = (pl[0] / m, pl[1] / m)
    v = (-u[1], u[0])
    z = at(pl, p) + h
    k = float(d["pitch"]) / 12 if d.get("pitch") is not None else m
    q = lambda a, b: (p[0] + u[0] * a + v[0] * b, p[1] + u[1] * a + v[1] * b)     # a back into the roof, b across
    if d.get("shape") == "shed":
        k = min(k, m * .75) if d.get("pitch") is None or k >= m else k
        back = h / (m - k)
        parts = [([q(0, -w / 2), q(back, -w / 2), q(back, w / 2), q(0, w / 2)], _through(p, u, k, z))]
        front, side = w * h, h / m
    else:
        back = (h + k * w / 2) / m
        left = _through(q(0, w / 2), (-v[0], -v[1]), k, z)
        right = _through(q(0, -w / 2), v, k, z)
        parts = [([q(0, 0), q(back, 0), q(h / m, w / 2), q(0, w / 2)], left), ([q(0, -w / 2), q(h / m, -w / 2), q(back, 0), q(0, 0)], right)]
        front, side = w * h + k * w * w / 4, h / m
    parts = [(G.ccw(c), x) for c, x in parts]
    whole = sum(abs(G.area(c)) for c, _ in parts)
    held = sum(abs(G.area(x)) for c, _ in parts for f, fp in s.faces if fp == pl for x in [_and(c, f)] if x)
    if held < whole - .05:
        s.notes.append("A dormer runs past the edge or the ridge of its roof face, so it is left out. Move it, or make it lower or narrower.")
        return False
    faces = []
    for f, fp in s.faces:
        bits = [f]
        if fp == pl:
            for c, _ in parts:
                bits = [x for b in bits for x in _minus(b, c)]
        faces += [(b, fp) for b in bits]
    s.faces = _merge([f for f in faces if f[1] == pl]) + [f for f in faces if f[1] != pl] + parts
    a, b = q(0, -w / 2), q(0, w / 2)
    za, zb = at(pl, a), at(pl, b)
    if d.get("shape") == "shed":
        s.extra.append([(*a, za), (*b, zb), (*b, z), (*a, z)])
        end = (z + k * (h / (m - k)))
        for e, ze in ((a, za), (b, zb)):
            c = (e[0] + u[0] * back, e[1] + u[1] * back)
            s.extra.append([(*e, ze), (*c, end), (*e, z)])
        cheek = 2 * h * back / 2
    else:
        s.extra.append([(*a, za), (*b, zb), (*b, z), (*q(0, 0), z + k * w / 2), (*a, z)])
        for e, ze in ((a, za), (b, zb)):
            c = (e[0] + u[0] * side, e[1] + u[1] * side)
            s.extra.append([(*e, ze), (*c, z), (*e, z)])
        cheek = 2 * h * side / 2
    s.dormers["count"] += 1
    s.dormers["wall"] += front + cheek
    s.dormers["roof"] += sum(abs(G.area(c)) * math.sqrt(1 + x[0] ** 2 + x[1] ** 2) for c, x in parts)
    return True


def _and(a, b):
    """The common part of two convex outlines (counter-clockwise)."""
    b = G.ccw(b)
    for i in range(len(b)):
        p, q = b[i], b[(i + 1) % len(b)]
        n = (-(q[1] - p[1]), q[0] - p[0])
        L = math.hypot(*n)
        if L > 1e-9:
            a = _cut(a, n[0] / L, n[1] / L, -(n[0] * p[0] + n[1] * p[1]) / L)
            if not a:
                return []
    return a


def crease(s, o):
    """The valleys between two roofs that run into each other: [[p, q, length on the slope], ...]."""
    out = []
    for c, pl in s.faces:
        for f, fp in o.faces:
            both, (a, b, k) = _and(G.ccw(c), f), (fp[i] - pl[i] for i in range(3))
            if not both or abs(a) + abs(b) < 1e-9:
                continue
            on = []
            for i, p in enumerate(both):            # where the line of equal height crosses their common part
                q = both[(i + 1) % len(both)]
                u, v = a * p[0] + b * p[1] + k, a * q[0] + b * q[1] + k
                if abs(u) < 1e-9:
                    on.append(p)
                elif u * v < 0 and abs(v) > 1e-9:
                    on.append((p[0] + (q[0] - p[0]) * u / (u - v), p[1] + (q[1] - p[1]) * u / (u - v)))
            if len(on) > 1:
                p, q = max(((x, y) for x in on for y in on), key=lambda z: math.dist(*z))
                if math.dist(p, q) > .05:
                    out.append([p, q, math.hypot(math.dist(p, q), at(pl, p) - at(pl, q))])
    return out


def join(s, o):
    """Trims roof s where roof o covers it: what is left of s is the part that shows from above."""
    out, gone = [], 0.0
    for c, pl in s.faces:
        bits = [c]
        for f, fp in o.faces:
            both = _and(G.ccw(c), f)
            if not both:
                continue
            a, b, k = (fp[i] - pl[i] for i in range(3))
            hid = _cut(both, a, b, k) if abs(a) + abs(b) > 1e-9 else both if k > 1e-6 else []
            if hid:
                bits = [x for y in bits for x in _minus(y, G.ccw(hid))]
        gone += abs(G.area(c)) - sum(abs(G.area(x)) for x in bits)
        out += [(x, pl) for x in bits]
    s.faces = _merge(out)
    return gone
