"""Where custom shapes meet the rest of the building model: nothing that two objects share is counted twice.

Each shape does one of four things ("meets", on the object or else on its type):
  cut    it is there first: walls, floors, ceilings, roofs, footings, concrete columns and beams, and shapes made after it lose
         what it fills
  yield  it gives way: it only counts what nothing else fills (fill inside a foundation)
  whole  nothing is cut (a molding, a desk)
  dig    it is a hole in the ground: it only shares soil, with other digs and with the soil dug for footings
Faces of a shape that lie against another object, or inside it, are not counted, because nobody forms or paints them.

Solids are worked on as sets of convex cells, so the volume two of them share is exact for the flat faces they are drawn with.
A cell is {"pl": [(normal, distance)], "f": [face polygons], "lo", "hi"}. A wall, floor, ceiling or roof loses the volume that is
cut out of it divided by its thickness as area, so a shape set halfway into a wall takes half of the area it covers."""
import hashlib
import math

import numpy as np

import bimgeom as G
import bimshape

MEETS = {"cut": "Cuts them", "yield": "Gives way to them", "whole": "Leaves them whole", "dig": "Digs soil only"}
NEAR = .002             # faces this close to each other touch, ft
TINY = 1e-7
MOST = 2500             # cells one object may take before BidLine leaves it uncut and says so


class TooMany(ValueError):
    pass


def meets(e, t):
    return e.get("meets") or t.get("meets") or "cut"


# ---------------------------------------------------------------- polygons and cells
def _normal(p):
    x = y = z = 0.0
    for i in range(len(p)):
        a, b = p[i - 1], p[i]
        x += (a[1] - b[1]) * (a[2] + b[2])
        y += (a[2] - b[2]) * (a[0] + b[0])
        z += (a[0] - b[0]) * (a[1] + b[1])
    n = math.sqrt(x * x + y * y + z * z)
    return ((x / n, y / n, z / n), n / 2) if n > 1e-12 else (None, 0.0)


def _split(p, n, d):
    """(the part of a polygon behind a plane, the part in front of it); either can be None."""
    s = [n[0] * v[0] + n[1] * v[1] + n[2] * v[2] - d for v in p]
    if max(s) <= TINY:
        return p, None
    if min(s) >= -TINY:
        return None, p
    back, front = [], []
    for i in range(len(p)):
        a, b, u, v = p[i - 1], p[i], s[i - 1], s[i]
        if u > TINY and v < -TINY or u < -TINY and v > TINY:
            k = u / (u - v)
            x = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)
            back.append(x)
            front.append(x)
        if v <= TINY:
            back.append(b)
        if v >= -TINY:
            front.append(b)
    return back if len(back) > 2 else None, front if len(front) > 2 else None


def _cell(faces, planes=None):
    """A cell from the faces around it, or None when it holds nothing."""
    V = [v for f in faces for v in f]
    if len(faces) < 4:
        return None
    lo, hi = tuple(map(min, zip(*V))), tuple(map(max, zip(*V)))
    if planes is None:
        c = [sum(v[i] for v in V) / len(V) for i in range(3)]
        planes, keep = [], []
        for f in faces:
            n, a = _normal(f)
            if a < 1e-9:
                continue
            d = sum(n[i] * f[0][i] for i in range(3))
            if sum(n[i] * c[i] for i in range(3)) > d:
                n, d, f = tuple(-x for x in n), -d, f[::-1]
            planes.append((n, d))
            keep.append(f)
        faces = keep
        if len(faces) < 4:
            return None
    return {"pl": planes, "f": faces, "lo": lo, "hi": hi}


def _halve(c, n, d):
    """The two parts of a cell on each side of a plane: (behind, in front)."""
    s = [n[0] * v[0] + n[1] * v[1] + n[2] * v[2] - d for f in c["f"] for v in f]
    if max(s) <= TINY:
        return c, None
    if min(s) >= -TINY:
        return None, c
    out = []
    pairs = [_split(f, n, d) for f in c["f"]]
    rim = {}
    for a, _ in pairs:
        for v in a or ():
            if abs(n[0] * v[0] + n[1] * v[1] + n[2] * v[2] - d) < 1e-6:
                rim[tuple(round(x, 5) for x in v)] = v
    R = list(rim.values())
    if len(R) < 3:
        return c, None
    m = [sum(v[i] for v in R) / len(R) for i in range(3)]
    u = max(((v[0] - m[0], v[1] - m[1], v[2] - m[2]) for v in R), key=lambda w: sum(x * x for x in w))
    k = math.sqrt(sum(x * x for x in u)) or 1
    u = [x / k for x in u]
    w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
    R.sort(key=lambda v: math.atan2(sum((v[i] - m[i]) * w[i] for i in range(3)), sum((v[i] - m[i]) * u[i] for i in range(3))))
    for side, cap, pl in ((0, R, (n, d)), (1, R[::-1], (tuple(-x for x in n), -d))):
        F = [(p[side], q) for p, q in zip(pairs, c["pl"]) if p[side]]
        out.append(_cell([f for f, _ in F] + [cap], [q for _, q in F] + [pl]))
    return out


def volume(c):
    o, v = c["f"][0][0], 0.0
    for f in c["f"]:
        a = [f[0][i] - o[i] for i in range(3)]
        for p, q in zip(f[1:], f[2:]):
            b, e = [p[i] - o[i] for i in range(3)], [q[i] - o[i] for i in range(3)]
            v += a[0] * (b[1] * e[2] - b[2] * e[1]) - a[1] * (b[0] * e[2] - b[2] * e[0]) + a[2] * (b[0] * e[1] - b[1] * e[0])
    return v / 6


def _apart(a, b, gap=0.0):
    return any(a["lo"][i] > b["hi"][i] + gap or b["lo"][i] > a["hi"][i] + gap for i in range(3))


def _common(a, b):
    """What two cells share, as a cell."""
    if _apart(a, b, -TINY):
        return None
    for n, d in b["pl"]:
        a = _halve(a, n, d)[0]
        if a is None:
            return None
    return a


def _less(parts, b):
    """A list of cells without what cell b fills."""
    out = []
    for a in parts:
        if _apart(a, b, -TINY):
            out.append(a)
            continue
        for n, d in b["pl"]:
            a, off = _halve(a, n, d)
            if off:
                out.append(off)
            if a is None:
                break
    return out


def _within(p, n, step, c):
    """The part of polygon p, tested step feet along its normal n, that lies in a cell."""
    for m, d in c["pl"]:
        p = _split(p, m, d - step * (m[0] * n[0] + m[1] * n[1] + m[2] * n[2]))[0]
        if p is None:
            return None
    return p


def _without(polys, n, step, cells):
    """The parts of polygons that lie in none of the cells, tested step feet along their normal."""
    for c in cells:
        lo, hi, out = c["lo"], c["hi"], []
        for p in polys:
            if any(min(v[i] for v in p) > hi[i] + NEAR or max(v[i] for v in p) < lo[i] - NEAR for i in range(3)) or _within(p, n, step, c) is None:
                out.append(p)
                continue
            for m, d in c["pl"]:
                p, off = _split(p, m, d - step * (m[0] * n[0] + m[1] * n[1] + m[2] * n[2]))
                if off:
                    out.append(off)
                if p is None:
                    break
        polys = out
        if not polys:
            break
    return polys


# ---------------------------------------------------------------- cells of a solid
def _winding(M, p):
    """How many times the closed mesh M (n, 3, 3) goes around a point."""
    a, b, c = (M[:, i] - p for i in range(3))
    la, lb, lc = (np.sqrt((x * x).sum(1)) for x in (a, b, c))
    top = (a * np.cross(b, c)).sum(1)
    low = la * lb * lc + (a * b).sum(1) * lc + (b * c).sum(1) * la + (c * a).sum(1) * lb
    return np.arctan2(top, low).sum() / (2 * math.pi)


def _box(lo, hi):
    (a, b, c), (x, y, z) = lo, hi
    return _cell([[(a, b, c), (a, y, c), (x, y, c), (x, b, c)], [(a, b, z), (x, b, z), (x, y, z), (a, y, z)], [(a, b, c), (x, b, c), (x, b, z), (a, b, z)],
                  [(x, b, c), (x, y, c), (x, y, z), (x, b, z)], [(x, y, c), (a, y, c), (a, y, z), (x, y, z)], [(a, y, c), (a, b, c), (a, b, z), (a, y, z)]])


def cells(mesh, lo, hi):
    """The part of a closed mesh that lies in a box, as cells."""
    M = np.asarray(mesh, float).reshape(-1, 3, 3)
    lo, hi = np.maximum(lo, M.min((0, 1)) - .01), np.minimum(hi, M.max((0, 1)) + .01)
    if (hi - lo <= 1e-6).any():
        return []
    root = _box(tuple(lo), tuple(hi))
    P = []
    for t in M[((M.min(1) <= hi) & (M.max(1) >= lo)).all(1)]:
        p = [tuple(map(float, v)) for v in t]
        n, a = _normal(p)
        if a > 1e-9:
            d = sum(n[i] * p[0][i] for i in range(3))
            for m, k in root["pl"]:
                p = p and _split(p, m, k)[0]
            if p:
                P.append((p, n, d))
    out, todo = [], [(root, P)]
    while todo:
        c, P = todo.pop()
        best = None
        seen = set()
        for p, n, d in P:
            k = tuple(round(x, 4) for x in (*n, d))
            if k in seen or tuple(-x for x in k) in seen:
                continue
            seen.add(k)
            cut = front = back = 0
            for q, _, _ in P:
                s = [n[0] * v[0] + n[1] * v[1] + n[2] * v[2] - d for v in q]
                f, b = max(s) > TINY, min(s) < -TINY
                cut += f and b
                front += f and not b
                back += b and not f
            score = 8 * cut + abs(front - back)
            if best is None or score < best[0]:
                a, b = _halve(c, n, d)
                if a and b and volume(a) > 1e-8 and volume(b) > 1e-8:
                    best = (score, n, d, a, b)
            if len(seen) > 14 and best:
                break
        if best is None:
            V = [v for f in c["f"] for v in f]          # the mean of all its corners is always inside it
            m = [sum(v[i] for v in V) / len(V) for i in range(3)]
            if _winding(M, np.array(m)) > .5:
                out.append(c)
            if len(out) + len(todo) > MOST:
                raise TooMany()
            continue
        _, n, d, a, b = best
        A, B = [], []
        for p, m, k in P:
            if max(abs(n[0] * v[0] + n[1] * v[1] + n[2] * v[2] - d) for v in p) <= 1e-6:
                continue                        # it lies in the cut itself
            x, y = _split(p, n, d)
            if x:
                A.append((x, m, k))
            if y:
                B.append((y, m, k))
        todo += [(a, A), (b, B)]
    return out


def _wedge(A, B):
    """The cell between two matching triangles."""
    return _cell([list(A), list(B)] + [[A[i - 1], A[i], B[i], B[i - 1]] for i in range(3)])


def shape_cells(e, z):
    """Cells of a whole custom shape, or None when they have to come from its mesh."""
    f, out = e.get("form") or "pull", []
    if f == "pull":
        if e.get("taper"):
            return None
        P, a = e["poly"], math.radians(float(e.get("dir") or 0))
        s = [p[0] * math.cos(a) + p[1] * math.sin(a) for p in P]
        top = lambda p: z + e["h"] - (e["fall"] * (p[0] * math.cos(a) + p[1] * math.sin(a) - min(s)) / (max(s) - min(s)) if e.get("fall") else 0)
        for t in G.triangles(P, [x for x in e.get("holes") or [] if all(G.inside(p, P) for p in x)]):
            out.append(_wedge([(p[0], p[1], z) for p in t], [(p[0], p[1], top(p)) for p in t]))
    else:
        for at in bimshape.rings(e):
            for t in G.triangles(e["prof"]):
                out.append(_wedge([(*at[0](u), z + v) for u, v in t], [(*at[1](u), z + v) for u, v in t]))
    return [c for c in out if c and volume(c) > 1e-9]


# ---------------------------------------------------------------- taking one solid out of another
def _tris(m):
    for i in range(0, len(m), 9):
        p = [tuple(m[i + k:i + k + 3]) for k in (0, 3, 6)]
        n, a = _normal(p)
        if a > 1e-10:
            yield p, n


def _fan(polys, flip=False):
    out = []
    for p in polys:
        p = p[::-1] if flip else p
        for a, b in zip(p[1:], p[2:]):
            out += [*p[0], *a, *b]
    return out


def shared(body, cutters):
    """The volume of the body's cells that the cutters fill, counting what several of them fill once."""
    got = 0.0
    for i, cut in enumerate(cutters):
        for b in body:
            for c in cut:
                x = _common(b, c)
                if x is None:
                    continue
                parts = [x]
                for before in cutters[:i]:
                    for o in before:
                        if parts:
                            parts = _less(parts, o)
                got += sum(map(volume, parts))
    return got


def carve(mesh, edges, body, cutters, skins):
    """A mesh and its edges without what the cutters fill. skins: the cutters' own meshes, which line the hollow."""
    out = []
    every = [c for cut in cutters for c in cut]
    for p, n in _tris(mesh):
        out += _fan(_without([p], n, -NEAR, every))
    for i, skin in enumerate(skins):
        rest = [c for j, cut in enumerate(cutters) if j != i for c in cut]
        for p, n in _tris(skin):
            for b in body:
                x = _within(p, n, NEAR, b) if not any(min(v[k] for v in p) > b["hi"][k] + NEAR or max(v[k] for v in p) < b["lo"][k] - NEAR for k in range(3)) else None
                for o in body if x else ():     # only where the body was on both sides: its own face is there already where it ended
                    y = _within(x, n, -NEAR, o)
                    if y:
                        out += _fan(_without([y], n, NEAR, rest), True)
    ed = []
    for i in range(0, len(edges), 6):
        parts = [(tuple(edges[i:i + 3]), tuple(edges[i + 3:i + 6]))]
        for c in every:
            keep = []
            for a, b in parts:
                t0, t1 = 0.0, 1.0
                for n, d in c["pl"]:
                    u, v = sum(n[k] * a[k] for k in range(3)) - d - 1e-4, sum(n[k] * b[k] for k in range(3)) - d - 1e-4
                    if u > 0 and v > 0:
                        t1 = -1
                    elif u > 0:
                        t0 = max(t0, u / (u - v))
                    elif v > 0:
                        t1 = min(t1, u / (u - v))
                if t1 - t0 < 1e-6:
                    keep.append((a, b))
                    continue
                at = lambda t: tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
                keep += [(p, q) for p, q in ((a, at(t0)), (at(t1), b)) if math.dist(p, q) > .005]
            parts = keep
        for a, b in parts:
            ed += [*a, *b]
    return out, ed


def hidden(mesh, cells_):
    """(top, underside, sides) of a mesh that lie against or inside the cells, in square feet."""
    got = {"top": 0.0, "under": 0.0, "side": 0.0}
    for p, n in _tris(mesh):
        a = _normal(p)[1] - sum(_normal(x)[1] for x in _without([p], n, NEAR, cells_))
        if a > 0:
            got["top" if n[2] > bimshape.FLAT else "under" if n[2] < -bimshape.FLAT else "side"] += a
    return got


# ---------------------------------------------------------------- a whole model
def _sign(*a):
    h = hashlib.md5()
    for x in a:
        h.update(x if isinstance(x, bytes) else repr(x).encode())
    return h.hexdigest()


class Solid:
    def __init__(self, e, r, t, role, z=0.0):
        self.e, self.r, self.t, self.role, self.zero = e, r, t, role, z
        self.part = r["_parts"][0]
        self.mesh = self.part["m"]
        A = np.asarray(self.mesh, float)
        self.key = _sign(A.tobytes())
        A = A.reshape(-1, 3)
        self.lo, self.hi = tuple(map(float, A.min(0))), tuple(map(float, A.max(0)))

    def meets(self, o, gap=0.0):
        return not any(self.lo[i] > o.hi[i] + gap or o.lo[i] > self.hi[i] + gap for i in range(3))

    def cells(self, o):
        """Its cells in the part of the model that solid o takes up."""
        return _cells(self, tuple(round(x - .05, 3) for x in o.lo), tuple(round(x + .05, 3) for x in o.hi))


_KEPT = {}


def _kept(key, make):
    if key in _KEPT:
        return _KEPT[key]
    if len(_KEPT) > 600:
        for k in list(_KEPT)[:300]:
            _KEPT.pop(k, None)
    got = _KEPT[key] = make()
    return got


def _cells(s, lo, hi):
    if s.e["kind"] == "shape":
        C = _kept((s.key, "all"), lambda: shape_cells(s.e, s.zero))
        if C is not None:
            box = {"lo": lo, "hi": hi}
            return [c for c in C if not _apart(c, box)]
    return _kept((s.key, lo, hi), lambda: cells(s.mesh, lo, hi))


SOLID = ("wall", "floor", "ceiling", "roof", "column", "beam", "footing")
FACED = ("wall", "floor", "ceiling", "roof")


def settle(els, res, T, phase, levels, note, dig_side):
    """Takes what shapes share with other objects, and with each other, out of the quantities and the picture in res."""
    if not any(e["kind"] == "shape" for e in els):
        return
    solids, shapes, digs, glass = [], [], [], []
    for e in els:
        r = res.get(e["id"])
        if not r or phase[e["id"]] == "demo" or e["kind"] not in (*SOLID, "shape") or not r["_parts"]:
            continue
        t = T[e["type"]]
        if e["kind"] == "shape" and (e.get("form") == "ground" or e.get("lies")):
            continue                            # the ground is not a body that cuts or is cut (bimsite.py)
        if e["kind"] == "shape":
            role = meets(e, t)
            s = Solid(e, r, t, role, levels[e["level"]]["elev"] + float(e.get("z") or 0))
            (digs if role == "dig" else shapes).append(s)
        elif t.get("glass"):
            glass.append((e, r, t))
        else:
            solids.append(Solid(e, r, t, "solid"))
    for y in [*solids, *shapes]:
        if y.role == "whole" or y.role == "solid" and y.e["kind"] in ("column", "beam") and (y.t.get("plf") or any(c[0].startswith("STL-") for c in y.t.get("cost") or [])):
            continue                            # steel stays whole: concrete is placed around it
        if y.role == "yield":
            before = [s for s in solids + shapes if s is not y and (s.role in ("solid", "cut") or s.role == "yield" and shapes.index(s) < shapes.index(y))]
        else:
            before = [s for s in shapes if s.role == "cut" and s is not y and (y.role == "solid" or shapes.index(s) < shapes.index(y))]
        before = [s for s in before if s.meets(y, -NEAR)]
        if not before:
            continue
        try:
            lost, mesh, edges = _kept(("cut", y.key, *(s.key for s in before)), lambda: _take(y, before))
        except TooMany:
            note(y.e, "This object has too many sides for BidLine to cut out what a custom shape shares with it, so that part is counted twice.")
            continue
        if lost < .0005:
            continue
        q = y.r["q"]
        if y.role == "solid" and phase[y.e["id"]] == "old":
            s = next(s for s in before if phase[s.e["id"]] == "new") if any(phase[s.e["id"]] == "new" for s in before) else None
            if s:
                note(s.e, "This shape runs into something that stands already. Cutting that out has no price: add it to the estimate if it is needed.")
        q["volume"] = round(max(0.0, q["volume"] - lost), 4)
        if y.e["kind"] in FACED:
            a = lost / (y.t["thick"] / 12)
            if q.get("plan") and q.get("area"):
                q["plan"] = round(max(0.0, q["plan"] - a * q["plan"] / q["area"]), 4)
            for k in ("area", *(("area_gross",) if y.e["kind"] == "wall" else ())):
                q[k] = round(max(0.0, q[k] - a), 4)
            q["cut"] = round(a, 4)
        else:
            q["cut_v"] = round(lost, 4)
        y.part["m"], y.r["_edges"] = mesh, edges
        if y.r["q"]["volume"] < .0005 and y.role != "solid":
            note(y.e, "This shape lies inside other objects, so nothing of it is counted.")
    y0 = [s for s in solids + shapes]
    for s in shapes:                            # faces against something else
        by = [o for o in y0 if o is not s and o.meets(s, NEAR)]
        if not by:
            continue
        try:
            H = _kept(("face", s.key, *(o.key for o in by)), lambda: hidden(s.mesh, [c for o in by for c in o.cells(s)]))
        except TooMany:
            continue
        q = s.r["q"]
        for k, v in H.items():
            if v > .001 and k in q:
                v = min(v, q[k])
                q[k] = round(q[k] - v, 4)
                q["surface"] = round(max(0.0, q["surface"] - v), 4)
                q["touch"] = round(q.get("touch", 0) + v, 4)
    for e, r, t in glass:
        w = {"_parts": [{"m": G.prism(r["plan"]["poly"], *r["z"])[0]}]}
        g = Solid(e, w, t, "solid")
        for s in shapes:
            if s.role == "cut" and s.meets(g, -NEAR) and shared(g.cells(s), [s.cells(g)]) > .01:
                note(s.e, "This shape runs into a glass wall. Glass walls are not cut, so end the wall at the shape.")
    _soil(els, res, T, phase, digs, dig_side)


def _take(y, before):
    region = [s.cells(y) for s in before]
    body = []
    lo, hi = [min(s.lo[i] for s in before) - .05 for i in range(3)], [max(s.hi[i] for s in before) + .05 for i in range(3)]
    if y.e["kind"] == "shape":
        body = _cells(y, tuple(lo), tuple(hi))
    else:
        body = cells(y.mesh, lo, hi)
    lost = shared(body, region)
    return (lost, *carve(y.mesh, y.r["_edges"], body, region, [s.mesh for s in before])) if lost >= .0005 else (0.0, y.mesh, y.r["_edges"])


def _soil(els, res, T, phase, digs, side):
    """Soil is dug once: a dig loses what an earlier one takes, and a footing what any dig takes."""
    for i, y in enumerate(digs):
        before = [s for s in digs[:i] if s.meets(y, -NEAR)]
        lost = shared(y.cells(y), [s.cells(y) for s in before]) if before else 0
        if lost > .0005:
            y.r["q"]["volume"] = round(max(0.0, y.r["q"]["volume"] - lost), 4)
            y.r["q"]["cut_v"] = round(lost, 4)
    for e in els if digs else ():
        r = res.get(e["id"])
        if e["kind"] != "footing" or not r or phase[e["id"]] == "demo":
            continue
        t, P = T[e["type"]], r["plan"]["poly"]
        w, L = t["w"] / 12 + 2 * side, r["q"]["length"] + (0 if t.get("strip") else 2 * side)
        c = [sum(p[k] for p in P) / 4 for k in (0, 1)]
        rot = math.degrees(math.atan2(P[1][1] - P[0][1], P[1][0] - P[0][0]))
        g = Solid(e, {"_parts": [{"m": G.prism(G.rect(*c, L, w, rot), r["z"][0], r["z"][0] + r["q"]["dig"] / (L * w))[0]}]}, t, "solid")
        by = [s for s in digs if s.meets(g, -NEAR)]
        lost = shared(g.cells(g), [s.cells(g) for s in by]) if by else 0
        if lost > .0005:
            r["q"]["dig"] = round(max(0.0, r["q"]["dig"] - lost), 4)
