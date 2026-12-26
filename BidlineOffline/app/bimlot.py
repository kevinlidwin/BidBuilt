"""What stands on a lot: fences, parking stalls, trees, inlets, light poles and curbs. They stand on the ground drawn in the modeler
(bimsite.py), whatever level they were placed on, and go on the site plan. BidLine's own simplified shapes, on starter prices."""
import math

import bimgeom as G
import bimlook
import bimsite


def _i(tid, name, color, w, d, h, draw, *cost, **more):
    return {"id": tid, "kind": "item", "name": name, "color": color, "cost": [list(c) for c in cost], "w": w, "d": d, "h": h, "z": 0, "sys": "On the lot", "site": True, "draw": draw, "use": "both", **more}


def _f(tid, name, color, code, h, fill, **more):
    return {"id": tid, "kind": "railing", "name": name, "color": color, "cost": [[code, "length", 1]], "h": h, "fill": fill, "rail_w": 2, "rail_d": 2, "post_w": 3, "post_s": 8, "site": True, "use": "both", **more}


TYPES = [
    _i("I-STALL", "Parking stalls, 9 x 18 ft, painted", "#E8E8E2", 9, 18, .02, "stall", ("STRIPE-STALL", "count", 1)),
    _i("I-STALL-STOP", "Parking stalls, 9 x 18 ft, with wheel stops", "#E8E8E2", 9, 18, .5, "stall", ("STRIPE-STALL", "count", 1), ("WHEEL-STOP", "count", 1), stop=True),
    _i("I-STALL-ACC", "Accessible stall, 8 ft with a 5 ft aisle, symbol and sign", "#7FA8D8", 13, 18, .5, "stall", ("STRIPE-STALL", "count", 1), ("STRIPE-SYM", "count", 1), ("STRIPE-LINE", "count", 45), ("SIGN-SITE", "count", 1), aisle=5),
    _i("I-CURBRAMP", "Curb ramp, concrete", "#C4C6C2", 5, 6, .1, "flat", ("ADA-RAMP", "count", 1)),
    _i("I-TREE", "Tree, 2.5 in trunk, planted", "#6F9A5B", 12, 12, 14, "tree", ("TREE-PLANT", "count", 1)),
    _i("I-EVERGREEN", "Evergreen tree, 7 to 8 ft, planted", "#4F7D52", 6, 6, 8, "cone", ("LAND-EVERGRN", "count", 1)),
    _i("I-SHRUB", "Shrub, 5 gal", "#7FA86A", 3, 3, 2.5, "bush", ("SHRUB", "count", 1)),
    _i("I-LIGHTPOLE", "Site light on a pole, with its base", "#5F666B", 1.5, 1.5, 20, "pole", ("LT-POLE", "count", 1)),
    _i("I-BOLLARD", "Bollard, concrete-filled pipe", "#E2B33C", .55, .55, 3.5, "post", ("STL-BOLLARD", "count", 1)),
    _i("I-FUELPUMP", "Fuel pump on an island, two hoses", "#C9493C", 5, 3, 7, "figure", ("FUEL-DISP", "count", 1), fig="pump"),
    _i("I-FUELTANK", "Fuel tank above the ground, double wall, about 6,000 gal, its pad apart", "#D9DDD8", 22, 8, 9.2, "figure", ("FUEL-TANKAG", "count", 1), fig="fueltank"),
    _i("I-FUELGAUGE", "Tank gauge with leak sensors and alarm, and the test of the fuel system before use", "#7F868B", 1.5, .6, 1.5, "figure", ("FUEL-LEAK", "count", 1), ("FUEL-TEST", "count", 1)),
    _i("I-FUELCARD", "Card reader for the fuel pumps", "#7F868B", 1.5, 1, 5, "figure", ("FUEL-CARD", "count", 1)),
    _i("I-INLET", "Storm inlet or catch basin", "#7A8084", 4, 4, .1, "flat", ("STRUCT-INLET", "count", 1)),
    _i("I-MANHOLE", "Manhole, to 6 ft deep", "#7A8084", 4, 4, .1, "round", ("MANHOLE", "count", 1)),
    _i("I-HYDRANT", "Fire hydrant with its valve", "#C4453A", 1.2, 1.2, 2.6, "post", ("HYDRANT", "count", 1)),
    _i("I-ENCLOSURE", "Dumpster enclosure with gates", "#A9927A", 12, 10, 6, "pen", ("ENCLOSURE", "count", 1)),
    _i("I-GATE", "Swing gate in a chain link fence, 12 ft", "#8E979D", 12, .3, 6, "gate", ("GATE-SWING", "count", 1)),
    _f("H-FENCE-CL", "Chain link fence, 6 ft", "#8E979D", "FENCE-CL", 6, "mesh", round=True, post_s=10),
    _f("H-FENCE-WOOD", "Wood fence, 6 ft", "#A9794A", "FENCE-WOOD", 6, "solid", post_w=3.5),
    _f("H-FENCE-VINYL", "Vinyl privacy fence, 6 ft", "#E6E4DC", "FENCE-VINYL", 6, "solid", post_w=5),
    _f("H-FENCE-ORN", "Ornamental metal fence", "#33393D", "FENCE-ORN", 5, "balusters", gap=4.5, bal_w=.75),
    _f("H-GUIDE", "Wood guide rail", "#A9794A", "RAIL-SITE", 3, "rails", rails=2, post_w=6),
]
CURBS = {"concrete": ("CONC-CURB", "Concrete curb, 6 x 18 in"), "asphalt": ("PAVE-CURBASPH", "Asphalt curb")}


def ground(els, levels, T, demo=()):
    """A function (x, y) -> height of what is under foot out on the lot: a level pad where one lies there, else the ground, else None."""
    gone = lambda e: e["id"] in demo
    base = lambda e: levels[e["level"]]["elev"] + float(e.get("z") or 0)
    land = [bimsite.surface(e, base(e)) for e in els if e["kind"] == "shape" and e.get("form") == "ground" and not gone(e)]
    if not land:
        return None
    flats = [([tuple(p) for p in e["poly"]], [[tuple(p) for p in h] for h in e.get("holes") or []], base(e) + e["h"]) for e in els
             if e["kind"] == "shape" and T[e["type"]].get("pad") and e.get("poly") and not e.get("lies") and not gone(e)]

    def at(x, y):
        z = next((top for P, H, top in flats if G.inside((x, y), P) and not any(G.inside((x, y), h) for h in H)), None)
        return z if z is not None else next((h for g in land for h in [bimsite.height(g, x, y)] if h is not None), None)
    return at


def fence(path, at, z):
    """The line a fence stands on: a point every 4 ft at most, each on the ground, or at height z off it."""
    out = []
    for a, b in zip(path, path[1:]):
        n = max(1, math.ceil(math.dist(a, b) / 4))
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    out.append(tuple(path[-1]))
    pts = []
    for p in out:
        h = at(*p)
        pts.append((p[0], p[1], h if h is not None else pts[-1][2] if pts else z))
    first = next((at(*p) for p in out if at(*p) is not None), None)
    return [(x, y, first) if first is not None and at(x, y) is None and h == z else (x, y, h) for x, y, h in pts]


def _cone(c, r, lo, hi, n=10, flip=False):
    ring = G.circle(c[0], c[1], r, n)
    m = []
    for i in range(n):
        a, b = ring[i - 1], ring[i]
        m += [*b, lo, *a, lo, *c, hi] if flip else [*a, lo, *b, lo, *c, hi]
    return m


def _strip(a, b, w, z):
    """A painted line from a to b on the ground, its corners as high as z(x, y)."""
    L = math.dist(a, b) or 1
    n = (-(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2)
    q = [(a[0] - n[0], a[1] - n[1]), (b[0] - n[0], b[1] - n[1]), (b[0] + n[0], b[1] + n[1]), (a[0] + n[0], a[1] + n[1])]
    return G.quad(*[(x, y, z(x, y)) for x, y in q])


def figure(t, e, v, at, z):
    """(parts, edges, quantities, plan, [foot, top]) of something on the lot. at: ground() or None; z: where it stands without ground."""
    p, rot, n = tuple(e["p"]), float(e.get("rot") or 0), int(e.get("row") or 1)
    foot = (at(*p) if at else None)
    foot = z if foot is None else foot + float(e.get("z") or 0)
    w, d, h, draw, c = v["w"], v["d"], v["h"], t["draw"], t["color"]
    a = math.radians(rot)
    out = lambda x, y: (p[0] + x * math.cos(a) - y * math.sin(a), p[1] + x * math.sin(a) + y * math.cos(a))
    on = lambda x, y: (h_ if at and (h_ := at(x, y)) is not None else foot) + .07
    if draw == "stall":                                     # its head is the back edge, +y
        W = w * n
        ring = [out(x, y) for x, y in ((-W / 2, -d / 2), (W / 2, -d / 2), (W / 2, d / 2), (-W / 2, d / 2))]
        aisle = float(t.get("aisle") or 0)
        lines = [((-W / 2 + w * i, -d / 2), (-W / 2 + w * i, d / 2)) for i in range(n + 1)]
        m, body, ed = [], [], []
        for i in range(n if aisle else 0):
            x0 = -W / 2 + w * i + w - aisle
            lines += [((x0, -d / 2), (x0, d / 2))] + [((x0, y), (x0 + aisle, min(d / 2, y + aisle))) for y in range(int(-d / 2), int(d / 2) - 1, 3)]
        for q, r in lines:
            k = max(1, math.ceil(math.dist(q, r) / 6))
            for j in range(k):
                f = lambda s: (q[0] + (r[0] - q[0]) * s / k, q[1] + (r[1] - q[1]) * s / k)
                m += _strip(out(*f(j)), out(*f(j + 1)), 1 / 3, on)
        for i in range(n if t.get("stop") else 0):
            s = out(-W / 2 + w * (i + .5), d / 2 - 2)
            b = G.rect(*s, 6, .5, rot)
            zz = on(*s)
            body += G.prism(b, zz - .1, zz + .45)[0]
            ed += G.prism_edges(b, zz - .1, zz + .45)
        zs = [on(*q) for q in ring]
        return ([{"c": c, "m": m}, {"c": "#B9BBB6", "m": body}], ed, {"count": n, "width": W}, {"poly": [list(q) for q in ring], "mark": [[list(out(*q)), list(out(*r))] for q, r in lines]}, [min(zs) - .05, max(zs) + (.45 if t.get("stop") else 0)])
    ring = G.rect(*p, w, d, rot)
    q, top = {"count": 1, "width": w}, foot + h
    if draw in ("tree", "cone", "bush", "round", "post"):
        ring = G.circle(*p, w / 2, 14)
    if draw == "tree":
        trunk = G.circle(*p, .25, 6)
        parts = [{"c": "#8A6B4B", "m": G.prism(trunk, foot, foot + h * .45)[0]}, {"c": c, "m": _cone(p, w / 2, foot + h * .6, foot + h) + _cone(p, w / 2, foot + h * .6, foot + h * .32, flip=True)}]
        return parts, [], q, {"poly": [list(x) for x in ring], "mark": []}, [foot, top]
    if draw == "cone":
        return [{"c": c, "m": _cone(p, w / 2, foot + .6, top) + _cone(p, w / 2, foot + .6, foot + .55, flip=True)}], [], q, {"poly": [list(x) for x in ring], "mark": []}, [foot, top]
    if draw == "bush":
        return [{"c": c, "m": _cone(p, w / 2, foot + h * .5, top) + _cone(p, w / 2, foot + h * .5, foot, flip=True)}], [], q, {"poly": [list(x) for x in ring], "mark": []}, [foot, top]
    if draw == "pole":
        base, pole, arm = G.circle(*p, w / 2, 10), G.circle(*p, .25, 8), G.rect(*out(0, -1.4), 1.1, 2.6, rot)
        m = G.prism(base, foot, foot + 2.5)[0] + G.prism(pole, foot + 2.5, top)[0] + G.prism(arm, top - .4, top)[0]
        return [{"c": c, "m": m}], G.prism_edges(arm, top - .4, top), q, {"poly": [list(x) for x in ring], "mark": []}, [foot, top]
    if draw == "pen":                                       # three walls and a pair of gates in front, -y
        m, ed = [], []
        for x, y, ww, dd in ((0, d / 2 - .33, w, .67), (-w / 2 + .33, 0, .67, d), (w / 2 - .33, 0, .67, d)):
            r = G.rect(*out(x, y), ww, dd, rot)
            m += G.prism(r, foot, top)[0]
            ed += G.prism_edges(r, foot, top)
        gate = G.rect(*out(0, -d / 2 + .2), w - 1.4, .2, rot)
        return [{"c": c, "m": m}, {"c": "#7C6A55", "m": G.prism(gate, foot + .3, top - .3)[0]}], ed, q, {"poly": [list(x) for x in ring], "mark": [[list(out(-w / 2 + .67, -d / 2 + .2)), list(out(w / 2 - .67, -d / 2 + .2))]]}, [foot, top]
    if draw == "figure" and (got := bimlook.place(t.get("fig"), p, w, d, h, rot, foot, c)):
        return got[0], got[1], q, {"poly": [list(x) for x in ring], "mark": [], "sym": got[2]}, [foot, top]
    lift = .08 if draw in ("flat", "round") else 0
    return [{"c": c, "a": .55 if draw == "gate" else 1, "m": G.prism(ring, foot - (.05 if lift else 0), top + lift)[0]}], G.prism_edges(ring, foot, top + lift), q, {"poly": [list(x) for x in ring], "mark": []}, [foot, top + lift]


def curb(e, r, others, lots, at):
    """The curb along the edge of a piece of paving: (mesh, edges, length). It stays open on the edge of the lot, where a drive comes
    in, and where the paving meets a walk or other paving."""
    P = G.ccw([tuple(p) for p in e["poly"]])
    m, ed, L = [], [], 0.0
    near = lambda p, Q: G.inside(p, Q) or min(bimsite._seg(p, Q[i - 1], Q[i]) for i in range(len(Q))) < .75
    edge = lambda p, Q: min(bimsite._seg(p, Q[i - 1], Q[i]) for i in range(len(Q))) < .75
    for ring in [P] + [list(reversed(G.ccw([tuple(p) for p in h]))) for h in e.get("holes") or []]:
        for i in range(len(ring)):
            a, b = ring[i - 1], ring[i]
            l = math.dist(a, b)
            if l < .01:
                continue
            n = max(1, math.ceil(l / 2))
            f = lambda s: (a[0] + (b[0] - a[0]) * s / n, a[1] + (b[1] - a[1]) * s / n)
            u = ((b[0] - a[0]) / l, (b[1] - a[1]) / l)
            run = []
            for j in range(n + 1):
                c = f(j + .5)
                if j < n and not any(near(c, Q) for Q in others) and not any(edge(c, Q) for Q in lots):
                    run.append(j)
                elif run:
                    s, t = run[0], run[-1] + 1
                    for k in range(s, t, 4):
                        q0, q1 = f(k), f(min(t, k + 4))
                        z0, z1 = (h if h is not None else r["z"][1] for h in (at(*q0) if at else None, at(*q1) if at else None))
                        o = (u[1] * .5, -u[0] * .5)     # half a foot wide, outside the paving
                        A, B, C, D = q0, q1, (q1[0] + o[0], q1[1] + o[1]), (q0[0] + o[0], q0[1] + o[1])
                        lo, hi = -.4, .5
                        for v in (((A, z0 + hi), (D, z0 + hi), (C, z1 + hi), (B, z1 + hi)), ((B, z1 + lo), (B, z1 + hi), (A, z0 + hi), (A, z0 + lo))[::-1], ((D, z0 + lo), (C, z1 + lo), (C, z1 + hi), (D, z0 + hi)), ((A, z0 + lo), (D, z0 + lo), (D, z0 + hi), (A, z0 + hi)), ((C, z1 + lo), (B, z1 + lo), (B, z1 + hi), (C, z1 + hi))):
                            m += G.quad(*[(*x, y) for x, y in v])
                        ed += [*A, z0 + hi, *B, z1 + hi, *D, z0 + hi, *C, z1 + hi]
                    L += (t - s) * l / n
                    run = []
    return m, ed, L


def ticks(path, size, every=20.0):
    """Little crosses along a fence on a site plan, so it reads as one where it runs on a lot line: [(point, point)], size in feet."""
    out, gone, whole = [], 0.0, sum(math.dist(a, b) for a, b in zip(path, path[1:]))
    n = max(1, round(whole / every))
    stops = [(j + .5) * whole / n for j in range(n)] if whole >= 2 * size else []
    for a, b in zip(path, path[1:]):
        L = math.dist(a, b)
        while stops and stops[0] <= gone + L and L > 1e-9:
            f = (stops.pop(0) - gone) / L
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            c = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            for s in (1, -1):
                dx, dy = (ux - s * uy) * size / 2, (uy + s * ux) * size / 2
                out.append(((c[0] - dx, c[1] - dy), (c[0] + dx, c[1] + dy)))
        gone += L
    return out
