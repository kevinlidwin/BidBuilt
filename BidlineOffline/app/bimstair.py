"""Stairs and railings of the building modeler.

A stair is a chain of flights in its own frame: x runs up the first flight from the first riser, y is to its left. Every
flight is {x, y, a, n}: where the middle of its first riser stands, the way it climbs in degrees, and its number of risers;
a flight can narrow or widen on its way up: "w" is its width at the first riser, "w2" at the last one, and "sh" how far its middle
has moved to the left there; "t" is its own tread depth in inches;
a landing joins each flight to the next, or winding steps when the flight carries "wind", how many of them. The usual shapes (straight, L, U) are written as that chain, and a stair measured
from an opened model brings its own. A spiral is steps around a center. A railing follows a side of a stair, or a path of
its own."""
import math

import bimgeom as G

SHAPES = {"straight": "Straight", "L": "L, a quarter turn", "U": "U, a half turn", "spiral": "Spiral or curved", "legs": "As measured"}
BUILDS = {"solid": "Solid, one piece", "closed": "Treads and risers on stringers", "open": "Treads on stringers, open risers", "mono": "Treads on one middle stringer", "pan": "Steel pans with concrete fill"}
FILLS = {"balusters": "Balusters", "rails": "Level rails", "glass": "Glass panels", "none": "Handrail only", "solid": "Solid fence panels", "mesh": "Chain link mesh"}
HEADROOM = 6.67      # clear height above the nosings, ft
RISER = 7.5          # tallest riser and tread depth in inches where the type says nothing
TREAD = 11.0
SPIRAL_RISER = 9.5   # around a post steps may be taller
RIM = .15            # how far a railing round a floor opening stands from its edge
INSET = .12          # how far a railing stands in from the edge of the stair


def shape_of(e, t):
    s = e.get("shape") or t.get("shape") or "straight"
    return s if s in SHAPES and (s != "legs" or e.get("legs")) else "straight"


def layout(e, t, rise):
    """The flights and landings of a stair, in its own frame."""
    s = shape_of(e, t)
    w = float(e.get("w") or t.get("w") or 3.5)
    T = float(e.get("tread") or t.get("tread") or TREAD) / 12
    rad = float(e.get("rad") if e.get("rad") is not None else .25)
    top = SPIRAL_RISER if s == "spiral" and rad < 1 else float(t.get("rmax") or RISER)
    n = int(e.get("risers") or max(1, math.ceil(rise / (top / 12) - 1e-6)))
    k = -1 if e.get("turn") == "right" else 1
    L = {"shape": s, "w": w, "T": T, "n": n, "r": rise / n, "rise": rise, "k": k, "deep": float(e.get("landing") or w)}
    top_w = float(e.get("w2") or w)
    shift = {"left": 1, "right": -1}.get(e.get("flush"), 0) * (w - top_w) / 2
    if s == "spiral":
        step = float(e.get("step") or (30 if rad < 1 else min(60, math.degrees(T / (rad + w / 2)))))
        return L | {"rad": rad, "step": step, "legs": [], "land": []}
    if s == "legs":
        legs = [dict(l) for l in e["legs"]]
        L["n"] = n = sum(l["n"] for l in legs) + sum(l["wind"] - 1 for l in legs[:-1] if l.get("wind"))
        L["r"] = rise / n
    elif s in ("L", "U") and n > 2 or s == "straight" and e.get("rest") and n > 3:
        more = min(int(e.get("wind") or 1), n - 1) - 1 if s != "straight" else 0        # risers inside the turn
        a = min(n - more - 1, max(1, int(e.get("first") or (n - more + 1) // 2)))
        x = (a - 1) * T
        to = {"L": (x + top_w / 2, shift + k * top_w / 2, 90 * k), "U": (x, shift + k * (top_w + float(e.get("gap") if e.get("gap") is not None else .33)), 180), "straight": (x + L["deep"], shift, 0)}[s]
        legs = [{"x": 0, "y": 0, "a": 0, "n": a}, {"x": to[0], "y": to[1], "a": to[2], "n": n - more - a}]
        if more:
            legs[0]["wind"] = more + 1
    else:
        legs = [{"x": 0, "y": 0, "a": 0, "n": n}]
    z = 0
    if s != "legs" and top_w != w:          # the first flight tapers, on both sides or with one side straight; what follows keeps its width
        legs[0]["w2"], legs[0]["sh"] = top_w, shift
        for l in legs[1:]:
            l["w"] = top_w
    for l in legs:
        l["z"], z = z, z + (l["n"] + (l.get("wind") or 1) - 1) * L["r"]
        l["T"] = float(l["t"]) / 12 if l.get("t") else T
        l["run"] = (l["n"] - 1) * l["T"]
        l["w"] = float(l.get("w") or w)
        l["w2"], l["sh"] = float(l.get("w2") or l["w"]), float(l.get("sh") or 0)
    land = []
    for a, b in zip(legs, legs[1:]):        # a rectangle in the frame of the flight below it
        f, g = _frame(a), _back(a)
        ps = [(a["run"], edge(a, a["run"], k)) for k in (-1, 1)] + [g(_frame(b)(0, y)) for y in (-b["w"] / 2, b["w"] / 2)]
        x0, x1, y0, y1 = min(p[0] for p in ps), max(p[0] for p in ps), min(p[1] for p in ps), max(p[1] for p in ps)
        if x1 - x0 < .5:
            x1 = x0 + float(a.get("deep") or L["deep"])
        q = {"box": (x0, x1, y0, y1), "z": a["z"] + a["n"] * L["r"], "poly": [f(x0, y0), f(x1, y0), f(x1, y1), f(x0, y1)]}
        if a.get("wind"):
            _wind(q, a, b, f, g)
        land.append(q)
    return L | {"legs": legs, "land": land}


def _wind(q, a, b, f, g):
    """Winding steps in place of a landing: wedges around the inside corner, or around the gap of a half turn."""
    x0, x1, y0, y1 = q["box"]
    k = a["wind"]
    c = [g(_frame(b)(0, y)) for y in (-b["w"] / 2, b["w"] / 2)]
    way = 1 if (c[0][1] + c[1][1]) / 2 > 0 else -1                  # the side it turns to
    far = edge(a, a["run"], way)
    near = min(c, key=lambda p: abs(p[1] - far) + abs(p[0] - a["run"]))
    o = ((a["run"] + near[0]) / 2, (far + near[1]) / 2)
    full = min(abs((b["a"] - a["a"] + 180) % 360 - 180), 180.0) or 180.0
    R = 2 * (x1 - x0 + y1 - y0)
    ray = lambda d: (o[0] + R * math.sin(math.radians(d)), o[1] - way * R * math.cos(math.radians(d)))
    turn = lambda p: min(1.0, max(0.0, (math.degrees(math.atan2(p[0] - o[0], -way * (p[1] - o[1]))) + (360 if p[0] < o[0] - 1e-6 and p[1] * way > o[1] * way else 0)) / full))
    steps, lines = [], []
    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    side_of = lambda d: (lambda p, n=(math.cos(math.radians(d)), way * math.sin(math.radians(d))): (p[0] - o[0]) * n[0] + (p[1] - o[1]) * n[1])     # above 0 past the ray at d
    for i in range(k):
        lo, hi = side_of(full * i / k), side_of(full * (i + 1) / k)
        w = box if i == 0 and full < 91 else G.clip(box, lo)
        w = w if i == k - 1 and full < 91 else G.clip(w, lambda p: -hi(p))
        steps.append(G.ccw([f(*p) for p in G.clean(w, 1e-5)]))
        if i:
            far = max(G.clip(w, lambda p: 1e-6 - lo(p)), key=lambda p: math.dist(p, o))
            lines.append((f(*o), f(*far)))
    cuts = [side_of(full * i / k) for i in range(1, k)]
    q.update(wind=steps, rays=lines, turn=turn, cuts=cuts)


def edge(l, x, sg, inset=0.0):
    """How far left of its middle line a flight's side is, x feet from its first riser. sg: 1 for the left side, -1 the right."""
    f = min(1.0, max(0.0, x / l["run"])) if l["run"] > .01 else 0.0
    return l["sh"] * f + sg * ((l["w"] + (l["w2"] - l["w"]) * f) / 2 - inset)


def _frame(l):
    c, s = math.cos(math.radians(l["a"])), math.sin(math.radians(l["a"]))
    return lambda x, y: (l["x"] + c * x - s * y, l["y"] + s * x + c * y)


def _back(l):
    c, s = math.cos(math.radians(l["a"])), math.sin(math.radians(l["a"]))
    return lambda p: (c * (p[0] - l["x"]) + s * (p[1] - l["y"]), -s * (p[0] - l["x"]) + c * (p[1] - l["y"]))


def _around(box, a, b, left):
    """The way along a landing's edge from a to b, with the landing on the right hand (left side of the stair) or the left."""
    x0, x1, y0, y1 = box
    W, H = x1 - x0, y1 - y0
    P = 2 * (W + H)

    def at(p):          # distance counter-clockwise from the lower left corner
        x, y = min(max(p[0], x0), x1), min(max(p[1], y0), y1)
        d = [(y - y0, x - x0), (x1 - x, W + y - y0), (y1 - y, W + H + x1 - x), (x - x0, 2 * W + H + y1 - y)]
        return min(d)[1]
    pt = lambda s: (x0 + s, y0) if s <= W else (x1, y0 + s - W) if s <= W + H else (x1 - (s - W - H), y1) if s <= 2 * W + H else (x0, y1 - (s - 2 * W - H))
    s, e = at(a), at(b)
    go = (s - e if left else e - s) % P
    if go > P - 1e-6:
        go = 0
    turn = sorted(((s - c if left else c - s) % P, c) for c in (0, W, W + H, 2 * W + H))
    return [pt(s)] + [pt(c) for d, c in turn if 1e-6 < d < go - 1e-6] + [pt(e)]


def side(L, left, inset=INSET):
    """A side of the stair as points (x, y, height above the foot): the line of the nosings, level around the landings."""
    r, out = L["r"], []
    if L["shape"] == "spiral":
        R = L["rad"] + inset if left == (L["k"] > 0) else L["rad"] + L["w"] - inset
        m = max(1, math.ceil(L["step"] / 15))
        for i in range((L["n"] - 1) * m + 1):
            a = math.radians(L["k"] * L["step"] * i / m)
            out.append((R * math.cos(a), R * math.sin(a), r + r * i / m))
        return out
    sg = 1 if left else -1
    legs = L["legs"]
    for i, l in enumerate(legs):
        f = _frame(l)
        out += [(*f(0, edge(l, 0, sg, inset)), l["z"] + r), (*f(l["run"], edge(l, l["run"], sg, inset)), l["z"] + l["n"] * r)]
        if i < len(L["land"]):
            q = L["land"][i]
            g = _back(l)
            x0, x1, y0, y1 = q["box"]
            b = legs[i + 1]
            to = _frame(b)(0, sg * (b["w"] / 2 - inset))
            way = _around((x0 + inset, x1 - inset, y0 + inset, y1 - inset), g(out[-1]), g(to), left)
            if q.get("wind"):               # the line climbs from nosing to nosing around the turn
                up = lambda p: q["z"] + q["turn"](p) * l["wind"] * r
                way.append(g(to))
                for n, p in enumerate(way):
                    if n:
                        o = way[n - 1]
                        ks = sorted(d / (d - e) for c in q["cuts"] for d, e in [(c(o), c(p))] if d * e < -1e-12)
                        out += [(*f(*m), up(m)) for m in [(o[0] + (p[0] - o[0]) * v, o[1] + (p[1] - o[1]) * v) for v in ks]]
                    out.append((*f(*p), up(p)))
                continue
            for p in way:
                out.append((*f(*p), q["z"]))
            out.append((*to, q["z"]))
    keep = []
    for p in out:
        if keep and math.dist(p, keep[-1]) < .02:
            continue
        while len(keep) > 1 and _in_line(keep[-2], keep[-1], p):
            keep.pop()
        keep.append(p)
    return keep


def _in_line(a, b, c):
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - b[i] for i in range(3)]
    x = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return math.hypot(*x) < 1e-6 * max(1e-9, math.hypot(*u) * math.hypot(*v)) * 100 and sum(p * q for p, q in zip(u, v)) > 0


def length(pts):
    """Length of a railing along its slope; a step straight up at a landing is not counted."""
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]) if math.dist(a[:2], b[:2]) > .02)


def _plate(f, prof, y0, y1):
    """A plate standing on edge: prof is (x, z) points around it, carried across the flight from y0 to y1. Convex."""
    A, B = [(*f(x, y0), z) for x, z in prof], [(*f(x, y1), z) for x, z in prof]
    m, e, n = [], [], len(prof)
    for i in range(n):
        j = (i + 1) % n
        m += G.quad(A[i], A[j], B[j], B[i])
        e += [*A[i], *A[j], *B[i], *B[j], *A[i], *B[i]]
    for i in range(1, n - 1):
        m += [*A[0], *A[i + 1], *A[i], *B[0], *B[i], *B[i + 1]]
    if G.mesh_volume(m) < 0:
        m = [v for t in range(0, len(m), 9) for v in (*m[t:t + 3], *m[t + 6:t + 9], *m[t + 3:t + 6])]
    return m, e


def _dark(c):
    return "#" + "".join(f"{int(int(c[i:i + 2], 16) * .72):02X}" for i in (1, 3, 5))


def stair(e, t, rise, z, railed=()):
    """(parts, edges, quantities, plan) of a stair whose foot is at height z. railed: the sides that have a railing of their
    own, which the guardrail allowance of the type leaves out."""
    L = layout(e, t, rise)
    T, r, w = L["T"], L["r"], L["w"]
    c, s = math.cos(math.radians(float(e.get("dir") or 0))), math.sin(math.radians(float(e.get("dir") or 0)))
    put = lambda p: (e["p"][0] + c * p[0] - s * p[1], e["p"][1] + s * p[0] + c * p[1])
    build = t.get("build") if t.get("build") in BUILDS else "solid"
    waist = float(t.get("waist") or 6) / 12
    main, frame, edges, lines = [], [], [], []
    vol = land_sf = stringer = 0.0
    def prism(ring, lo, hi, to=main):
        nonlocal vol
        m, v = G.prism(ring, lo, hi)
        to += m
        vol += v
        return ring
    spiral = L["shape"] == "spiral"
    thick = {"solid": 0, "closed": .09, "open": .16, "mono": .2, "pan": .18}[build]
    if spiral:
        ring, m = [], max(1, math.ceil(L["step"] / 10))
        at = lambda d, R: put((R * math.cos(math.radians(L["k"] * d)), R * math.sin(math.radians(L["k"] * d))))
        R0, R1 = L["rad"], L["rad"] + w
        for i in range(L["n"] - 1):
            ds = [(i + j / m) * L["step"] for j in range(m + 1)]
            ring = G.ccw([at(d, R0) for d in ds] + [at(d, R1) for d in reversed(ds)]) if R0 > .01 else G.ccw([at(0, 0)] + [at(d, R1) for d in ds])
            top = z + (i + 1) * r
            lo = max(z, top - (waist + r if build == "solid" else thick or .17))
            prism(ring, lo, top)
            edges += G.prism_edges(ring, lo, top)
            if build in ("closed", "pan"):
                a, b = at(ds[0], R0), at(ds[0], R1)
                frame += G.quad((*a, top - r), (*b, top - r), (*b, top), (*a, top))
            lines.append([list(at(ds[0], R0)), list(at(ds[0], R1))])
        if R0 < 1:                      # the post in the middle
            pole = G.circle(*put((0, 0)), max(.17, min(R0, .25)), 14)
            m_, v = G.prism(pole, z, z + rise + 3)
            frame += m_
            edges += G.prism_edges(pole, z, z + rise + 3)
        elif build != "solid":
            for left in (True, False):
                ps = [(*put(p[:2]), z + p[2] - .35) for p in side(L, left, .06)]
                for a, b in zip(ps, ps[1:]):
                    mm, ee = G.bar(a, b, [(-.06, -.5), (.06, -.5), (.06, .5), (-.06, .5)])
                    frame += mm
                    edges += ee
                stringer += length(ps)
        full = (L["n"] - 1) * L["step"]
        N = max(8, math.ceil(min(full, 360) / 10))
        arc = [min(full, 360) * i / N for i in range(N + 1)]
        poly = [at(d, R1) for d in arc[:-1]] if full >= 359 else [at(d, R1) for d in arc] + ([at(d, R0) for d in reversed(arc)] if R0 > .01 else [at(0, 0)])
        arrow = [list(at(d, R0 + w / 2)) for d in [min(full, 340) * i / N for i in range(N + 1)]]
        run = math.radians(full) * (R0 + w / 2)
        well = [at(360 * i / 24, R1) for i in range(24)] if full > 200 else [at(d, R1) for d in arc] + ([at(d, R0) for d in reversed(arc)] if R0 > .01 else [at(0, 0)])
    else:
        run = 0.0
        for j, l in enumerate(L["legs"]):
            f0 = _frame(l)
            f = lambda x, y, f0=f0: put(f0(x, y))
            zb, X, T = z + l["z"], l["run"], l["T"]
            slope = math.hypot(T, r) / T
            y = lambda x, sg, off=0, l=l: edge(l, x, sg, off)
            run += X
            floor = zb if not j else zb - waist - .1
            drop = waist * slope
            sof = lambda x: max(floor, zb + x * r / T - drop)
            gb = _back(l)
            back = lambda p: gb((c * (p[0] - e["p"][0]) + s * (p[1] - e["p"][1]), -s * (p[0] - e["p"][0]) + c * (p[1] - e["p"][1])))[0]
            inset = {"solid": 0, "closed": .11, "open": .12, "mono": 0, "pan": .14}[build]
            for i in range(l["n"]):
                x, top = i * T, zb + (i + 1) * r
                lines.append([list(f(x, y(x, -1))), list(f(x, y(x, 1)))])
                if build == "solid":
                    if i < l["n"] - 1:
                        ring = [f(x, y(x, -1)), f(x + T, y(x + T, -1)), f(x + T, y(x + T, 1)), f(x, y(x, 1))]
                        prism(ring, lambda p: sof(back(p)), lambda p, top=top: top)
                        edges += [*ring[0], top, *ring[1], top, *ring[2], top, *ring[3], top, *ring[0], top, *ring[3], top]
                        for q in (0, 3):
                            edges += [*ring[q], top - r, *ring[q], top]
                        for q in (0, 3):
                            edges += [*ring[q], sof(x), *ring[(1, 0, 0, 2)[q]], sof(x + T)]
                    continue
                nose = .08
                if i < l["n"] - 1:
                    ring = [f(x - nose, y(x, -1, inset)), f(x + T, y(x + T, -1, inset)), f(x + T, y(x + T, 1, inset)), f(x - nose, y(x, 1, inset))]
                    prism(ring, top - thick, top)
                    edges += G.prism_edges(ring, top - thick, top)
                if build in ("closed", "pan"):
                    ring = [f(x, y(x, -1, inset)), f(x + .05, y(x, -1, inset)), f(x + .05, y(x, 1, inset)), f(x, y(x, 1, inset))]
                    prism(ring, top - r, top - (thick if i < l["n"] - 1 else 0))
            if build != "solid" and X > .1:
                deep, over = (1.0 if build != "mono" else .8) * slope, (.12 if build != "mono" else -.2)
                hi = lambda x: zb + r + x * r / T + over
                lo = lambda x: hi(x) - deep
                cut = floor if j else z
                xk = max(0.0, min(X, (cut - lo(0)) * T / r))
                prof = [(0, cut), (xk, cut), (X, lo(X)), (X, hi(X)), (0, hi(0))] if xk > .02 else [(0, lo(0)), (X, lo(X)), (X, hi(X)), (0, hi(0))]
                for sg, y0, y1 in ([(0, -.12, .12)] if build == "mono" else [(-1, 0, inset), (1, -inset, 0)]):
                    mm, ee = _plate(lambda x, v, sg=sg: f(x, y(x, sg) + v), prof, y0, y1)      # a plate follows its side
                    frame += mm
                    edges += ee
                    vol += abs(G.mesh_volume(mm))
                    stringer += X * slope if not sg else math.hypot(X * slope, y(X, sg) - y(0, sg))
        deep = {"solid": max(waist, .5), "closed": .95, "open": .95, "mono": .8, "pan": .5}[build]
        for j, q in enumerate(L["land"]):
            if q.get("wind"):
                for i, w_ in enumerate(q["wind"]):
                    ring, top = [put(p) for p in w_], z + q["z"] + i * r
                    lo = max(z, top - r - waist) if build == "solid" else top - thick
                    prism(ring, lo, top)
                    edges += G.prism_edges(ring, lo, top)
                    if i and build in ("closed", "pan"):
                        a, b = (put(p) for p in q["rays"][i - 1])
                        d = math.dist(a, b) or 1
                        n = (-(b[1] - a[1]) / d * .025, (b[0] - a[0]) / d * .025)
                        prism([(a[0] - n[0], a[1] - n[1]), (b[0] - n[0], b[1] - n[1]), (b[0] + n[0], b[1] + n[1]), (a[0] + n[0], a[1] + n[1])], top - r, top - thick)
                lines += [[list(put(a)), list(put(b))] for a, b in q["rays"]]
                if build != "solid":            # the string along the outside of the turn
                    out_left = q["turn"]((q["box"][0], q["box"][3])) > .5
                    ps = [p for p in side(L, not out_left, .06) if q["z"] - 1e-6 <= p[2] <= q["z"] + len(q["wind"]) * r + 1e-6]
                    for a, b in zip(ps, ps[1:]):
                        if math.dist(a[:2], b[:2]) > .02:
                            mm, ee = G.bar((*put(a[:2]), z + a[2] - .35), (*put(b[:2]), z + b[2] - .35), [(-.06, -.5), (.06, -.5), (.06, .5), (-.06, .5)])
                            frame += mm
                            edges += ee
                            vol += abs(G.mesh_volume(mm))
                    stringer += length(ps)
                continue
            ring = G.ccw([put(p) for p in q["poly"]])
            prism(ring, z + q["z"] - deep, z + q["z"])
            edges += G.prism_edges(ring, z + q["z"] - deep, z + q["z"])
            land_sf += abs(G.area(ring))
        a, b = [G.clean([put(p[:2]) for p in side(L, k, 0)]) for k in (True, False)]
        poly = [*b, *a[::-1]]
        arrow = []
        for j, l in enumerate(L["legs"]):
            f = _frame(l)
            if j:
                x0, x1, y0, y1 = L["land"][j - 1]["box"]
                g, bk = _frame(L["legs"][j - 1]), _back(L["legs"][j - 1])
                y = bk(f(0, 0))[1]
                if abs(y) > .1:
                    x = (x0 + x1) / 2
                    m = edge(L["legs"][j - 1], L["legs"][j - 1]["run"], 0)
                    arrow += [g(x, m), g(x, y)] if abs(l["a"] - L["legs"][j - 1]["a"]) % 360 > 91 else [g(x, m)]
            else:
                arrow.append(f(min(.4, l["run"] / 2), 0))
            if j == len(L["legs"]) - 1:
                arrow.append(f(max(l["run"] - .4, l["run"] / 2), edge(l, l["run"], 0)))
        arrow = [list(put(p)) for p in arrow]
        if len(L["legs"]) == 1:         # the floor above opens where a head would touch it
            l = L["legs"][0]
            x = min(l["run"] * .6, max(0, math.floor((rise - HEADROOM - 1.1) / r) - 1) * T)     # the first nosing is already one riser up; 1.1 ft is the floor over it
            well = [put((v, edge(l, v, sg))) for v, sg in ((x, -1), (l["run"], -1), (l["run"], 1), (x, 1))]
        elif L["shape"] == "L":
            well = poly
        else:
            ps = [p for l in L["legs"] for x in (0, l["run"]) for sg in (-1, 1) for p in [_frame(l)(x, edge(l, x, sg))]] + [p for q in L["land"] for p in q["poly"]]
            x0, x1, y0, y1 = min(p[0] for p in ps), max(p[0] for p in ps), min(p[1] for p in ps), max(p[1] for p in ps)
            well = [put(p) for p in _turnback(L, (x0, x1, y0, y1))]
    want = {"both": (True, False), "left": (True,), "right": (False,), "none": ()}.get(e.get("guard") or "both", (True, False))
    guard = sum(length(side(L, k, 0)) for k in want if ("left" if k else "right") not in railed and not (spiral and L["rad"] < 1 and k == (L["k"] > 0)))
    q = {"count": 1, "risers": L["n"], "riser_in": r * 12, "tread_in": min(l["T"] for l in L["legs"]) * 12 if not spiral else math.radians(L["step"]) * (L["rad"] + (1 if L["rad"] < 1 else w / 2)) * 12, "run": run, "width": w, "height": rise, "guard": guard,
         "landing": land_sf, "stringer": stringer, "volume": vol, "flights": max(1, len(L["legs"]))}
    if any(abs(l["w2"] - l["w"]) > .01 for l in L["legs"]):
        q["width_top"] = L["legs"][-1]["w2"]
        q["width"] = L["legs"][0]["w"]
    wound = sum(len(x.get("wind") or []) for x in L["land"])
    if wound:
        q["winders"] = wound
    plan = {"poly": [list(p) for p in poly], "lines": lines, "arrow": arrow, "well": [list(p) for p in well], "p": list(e["p"]), "dir": float(e.get("dir") or 0), "sides": [[list(put(p[:2])) for p in side(L, k)] for k in (True, False)], "legs": len(L["legs"])}
    return [{"c": t["color"], "m": main}, {"c": _dark(t["color"]), "m": frame}], edges, q, plan


def _turnback(L, box):
    """The opening over a stair that turns back: its whole outline, but the floor reaches the last step where the upper flight
    is the shorter one."""
    x0, x1, y0, y1 = box
    a, b = L["legs"][0], L["legs"][-1]
    if L["shape"] != "U" or len(L["legs"]) != 2 or abs(b["a"] - a["a"]) != 180:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    foot, head, k = 0.0, b["x"] - b["run"], L["k"]
    m = b["y"] - k * b["w2"] / 2                    # the inner side of the upper flight
    out, end = (y0, y1) if k > 0 else (y1, y0)
    return G.ccw(G.clean([(foot, out), (x1, out), (x1, end), (head, end), (head, m), (foot, m)]))


def steps(L):
    """Points on the line of the nosings, (x, y, height above the foot), across the width of every flight and landing. The
    last inch and a half before the floor is left out: the stair meets it there."""
    out = []
    for j, l in enumerate(L["legs"]):
        f, m, last = _frame(l), max(1, math.ceil(l["run"] / .05)), j == len(L["legs"]) - 1
        for i in range(m + 1):
            x = l["run"] * i / m
            if last:
                x = min(x, l["run"] - .125)
            if x >= 0:
                out += [(*f(x, edge(l, x, sg, .2)), l["z"] + L["r"] * (1 + x / l["T"])) for sg in (-1, 1)]
    for q in L["land"]:
        x, y = (sum(p[i] for p in q["poly"]) / len(q["poly"]) for i in (0, 1))
        out.append((x, y, q["z"]))
    return out


def clearance(e, t, rise, z, slabs):
    """The least height over the steps of a stair under the floors above it, (feet, id of that floor), or None where every floor
    is open over it. slabs: [(id, underside, outline, openings)]."""
    L = layout(e, t, rise)
    if L["shape"] == "spiral":
        return None
    c, s = math.cos(math.radians(float(e.get("dir") or 0))), math.sin(math.radians(float(e.get("dir") or 0)))
    least = None
    for x, y, h in steps(L):
        p = (e["p"][0] + c * x - s * y, e["p"][1] + s * x + c * y)
        for i, under, poly, holes in slabs:
            if (least is None or under - z - h < least[0]) and G.inside(p, poly) and not any(G.inside(p, q) for q in holes):
                least = (under - z - h, i)
    return least


def foot(e, t, rise, h=4.5):
    """The outlines in the plan of the part of a stair lower than h feet over its foot. Beside it nobody can step under the
    stair, so an opening in the floor is closed there; farther up the next stair is a bridge over the opening."""
    L = layout(e, t, rise)
    c, s = math.cos(math.radians(float(e.get("dir") or 0))), math.sin(math.radians(float(e.get("dir") or 0)))
    out = []
    for l in L["legs"]:
        x = min(l["run"], ((h - l["z"]) / L["r"] - 1) * l["T"])
        if x > .1:
            f = _frame(l)
            out.append([f(0, edge(l, 0, -1)), f(x, edge(l, x, -1)), f(x, edge(l, x, 1)), f(0, edge(l, 0, 1))])
    out += [q["poly"] for q in L["land"] if q["z"] < h]
    return [[(e["p"][0] + c * x - s * y, e["p"][1] + s * x + c * y) for x, y in q] for q in out]


def _parts(ring, walls, stairs):
    """The sides of an opening, cut where a wall beside it ends and where the low part of the next stair does."""
    out = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        d = math.dist(a, b)
        if d < .3:
            out.append(a)
            continue
        u, at = ((b[0] - a[0]) / d, (b[1] - a[1]) / d), []
        for q, r, w in walls:
            if all(abs((p[0] - a[0]) * u[1] - (p[1] - a[1]) * u[0]) < w / 2 + .75 for p in (q, r)):
                at += [(p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1] for p in (q, r)]
        for o in stairs:
            for q, r in zip(o, o[1:] + o[:1]):
                for g in (-.3, .3):
                    k = _cross((a[0] + u[1] * g, a[1] - u[0] * g), (b[0] + u[1] * g, b[1] - u[0] * g), q, r)
                    if k and _off(k, q, r) < .01:
                        at.append((k[0] - a[0]) * u[0] + (k[1] - a[1]) * u[1])
        out.append(a)
        last = 0
        for x in sorted(at):
            if x - last > .5 and d - x > .5:
                out.append((a[0] + u[0] * x, a[1] + u[1] * x))
                last = x
    return out


def around(e, t, rise, well, walls=(), stairs=()):
    """Where the floor above needs a railing round the opening of a stair: lines in the plan just outside it. The side the
    stair arrives on stays open, and so does a side along a wall or beside the foot of the next stair. walls: [(a, b,
    thickness)], stairs: outlines from foot(), both on the floor above."""
    L = layout(e, t, rise)
    if L["shape"] not in ("straight", "L", "U") or len(L["legs"]) > 2:
        return []
    c, s = math.cos(math.radians(float(e.get("dir") or 0))), math.sin(math.radians(float(e.get("dir") or 0)))
    l = L["legs"][-1]
    f = _frame(l)
    head = [(e["p"][0] + c * x - s * y, e["p"][1] + s * x + c * y) for x, y in (f(l["run"], edge(l, l["run"], sg)) for sg in (-1, 1))]
    ring, out = _parts(G.ccw([tuple(p) for p in well]), walls, stairs), []
    n = len(ring)
    need = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        d = math.dist(a, b)
        if d < .3:
            need.append(False)
            continue
        v = ((b[1] - a[1]) / d, -(b[0] - a[0]) / d)                 # away from the opening
        ps = [(a[0] + (b[0] - a[0]) * k / 8, a[1] + (b[1] - a[1]) * k / 8) for k in range(1, 8)]
        arrives = all(_off(p, *head) < .1 for p in ps)
        walled = any(all(_off(p, q, r) < w / 2 + .75 for p in ps) for q, r, w in walls)
        climbs = any(all(G.inside((p[0] + v[0] * g, p[1] + v[1] * g), o) for p in ps) for o in stairs for g in (-.3, .3))
        need.append(not (arrives or walled or climbs))
    if not any(need):
        return []
    start = next((i for i in range(n) if need[i] and not need[i - 1]), 0)
    runs = []
    for j in range(n):
        i = (start + j) % n
        if need[i]:
            if not runs or not j or not need[i - 1]:
                runs.append([])
            runs[-1].append((ring[i], ring[(i + 1) % n]))
    for r in runs:                                                  # stand the posts on the floor, clear of its edge
        moved = []
        for a, b in r:
            d = math.dist(a, b)
            v = ((b[1] - a[1]) / d * RIM, -(b[0] - a[0]) / d * RIM)
            moved.append(((a[0] + v[0], a[1] + v[1]), (b[0] + v[0], b[1] + v[1])))
        path = [moved[0][0]]
        for (a, b), (p, q) in zip(moved, moved[1:]):
            path.append(_cross(a, b, p, q) or b)
        path.append(moved[-1][1])
        if sum(math.dist(a, b) for a, b in zip(path, path[1:])) > 1.25:         # less than that is one tread beside the next flight
            out.append([[round(x, 3) for x in p] for p in path])
    return out


def _off(p, a, b):
    d = [b[0] - a[0], b[1] - a[1]]
    m = d[0] ** 2 + d[1] ** 2
    u = min(1.0, max(0.0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / m)) if m else 0
    return math.dist(p, (a[0] + d[0] * u, a[1] + d[1] * u))


def _cross(a, b, p, q):
    """Where the lines a-b and p-q meet, or None when they run alongside each other."""
    d, e = (b[0] - a[0], b[1] - a[1]), (q[0] - p[0], q[1] - p[1])
    m = d[0] * e[1] - d[1] * e[0]
    if abs(m) < 1e-9:
        return None
    u = ((p[0] - a[0]) * e[1] - (p[1] - a[1]) * e[0]) / m
    return a[0] + d[0] * u, a[1] + d[1] * u


def along(e, host, ht, rise):
    """The line a railing on a stair follows, in the model's plan, with heights above the stair's foot."""
    L = layout(host, ht, rise)
    c, s = math.cos(math.radians(float(host.get("dir") or 0))), math.sin(math.radians(float(host.get("dir") or 0)))
    return [(host["p"][0] + c * x - s * y, host["p"][1] + s * x + c * y, z) for x, y, z in side(L, e.get("side") != "right")], L["r"]


def runs(pts):
    """The path cut at its corners: a new run starts where it turns by more than 25 degrees in plan, or steps straight up."""
    out, now = [], [pts[0]]
    for a, b in zip(pts, pts[1:]):
        if math.dist(a[:2], b[:2]) < .02:
            if len(now) > 1:
                out.append(now)
            now = [b]
            continue
        if len(now) > 1:
            u, v = [now[-1][i] - now[-2][i] for i in (0, 1)], [b[i] - a[i] for i in (0, 1)]
            if (u[0] * v[0] + u[1] * v[1]) / math.hypot(*u) / math.hypot(*v) < math.cos(math.radians(25)):
                out.append(now)
                now = [a]
        now.append(b)
    return out + ([now] if len(now) > 1 else [])


def spaced(run, gap):
    """Points at even distances along a run in plan, at most gap apart, both ends included: [(point, direction in degrees)]."""
    d = [math.dist(a[:2], b[:2]) for a, b in zip(run, run[1:])]
    L = sum(d)
    n = max(1, math.ceil(L / gap - .02))
    out, i, past = [], 0, 0.0
    for k in range(n + 1):
        s = L * k / n
        while i < len(d) - 1 and s > past + d[i]:
            past += d[i]
            i += 1
        a, b, f = run[i], run[i + 1], min(1, (s - past) / d[i])
        out.append((tuple(a[q] + (b[q] - a[q]) * f for q in range(3)), math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))))
    return out


def railing(e, t, pts, drop=0.0):
    """(parts, edges, quantities, plan) of a railing along pts, the line its height is measured from. drop: how far its posts
    reach below that line, for a railing on steps."""
    H = float(e.get("height") or t.get("h") or 3.5)
    rw, rd, pw = float(t.get("rail_w") or 2) / 12, float(t.get("rail_d") or 1.5) / 12, float(t.get("post_w") or 2) / 12
    fill = t.get("fill") if t.get("fill") in FILLS else "none"
    sec = G.circle(0, 0, rw / 2, 8) if t.get("round") else [(-rw / 2, -rd), (rw / 2, -rd), (rw / 2, 0), (-rw / 2, 0)]
    thin = G.circle(0, 0, rw * .35, 6) if t.get("round") else [(-rw * .3, -rd * .7), (rw * .3, -rd * .7), (rw * .3, 0), (-rw * .3, 0)]
    body, bars, glass, edges = [], [], [], []
    foot = .3 if fill in ("balusters", "glass") else .15 if fill in ("solid", "mesh") else 0
    levels = [foot] if foot else []
    if fill == "rails":
        n = int(t.get("rails") or 1)
        levels = [H * (i + 1) / (n + 1) for i in range(n)]
    posts = balusters = 0
    panel = LF = lf = 0.0
    seg = [(a, b) for a, b in zip(pts, pts[1:])]
    for a, b in seg:
        flat = math.dist(a[:2], b[:2])
        m, ee = G.bar((*a[:2], a[2] + H), (*b[:2], b[2] + H), sec)
        body += m
        edges += ee
        if flat < .02:
            continue
        LF += math.dist(a, b)
        for h in levels:
            m, ee = G.bar((*a[:2], a[2] + h), (*b[:2], b[2] + h), thin)
            body += m
            edges += ee if fill == "rails" else []
            lf += math.dist(a, b)
        if fill in ("glass", "solid", "mesh"):
            u = ((b[0] - a[0]) / flat, (b[1] - a[1]) / flat)
            f = lambda x, y: (a[0] + u[0] * x - u[1] * y, a[1] + u[1] * x + u[0] * y)
            k, g = (b[2] - a[2]) / flat, min(.08, flat / 8)
            glass += _plate(f, [(g, a[2] + g * k + foot), (flat - g, a[2] + (flat - g) * k + foot), (flat - g, a[2] + (flat - g) * k + H - rd), (g, a[2] + g * k + H - rd)], -.02, .02)[0]
            panel += (flat - 2 * g) * (H - rd - foot)
    every = float(t.get("post_s") or 0)
    if fill == "balusters":
        bw = float(t.get("bal_w") or .75) / 12
        for run in runs(pts):
            for p, a in spaced(run, float(t.get("gap") or 4.5) / 12)[1:-1]:
                bars += G.prism(G.rect(p[0], p[1], bw, bw, a), p[2] + foot, p[2] + H - rd * .5)[0]
                balusters += 1
    if every:
        seen = []
        for p in [p for run in runs(pts) for p, _ in spaced(run, every)]:
            near = next((q for q in seen if math.dist(p[:2], q[:2]) < .4), None)
            if near is None:
                seen.append(list(p))
            else:                           # one post for both flights at a landing
                near[3:] = [min(p[2], *near[2:])]
                near[2] = max(near[2], p[2])
        for p in seen:
            lo = min(p[2:]) - drop
            ring = G.circle(p[0], p[1], pw / 2, 10) if t.get("round") else G.rect(p[0], p[1], pw, pw)
            top = p[2] + H + (.12 if t.get("caps") else -rd * .3)
            body += G.prism(ring, lo, top)[0]
            edges += G.prism_edges(ring, lo, top) if not t.get("round") else []
        posts = len(seen)
    q = {"count": 1, "length": LF, "height": H, "posts": posts, "balusters": balusters, "panel": panel, "rails": LF + lf}
    parts = [{"c": t["color"], "m": body}, {"c": t["color"], "m": bars}, {"c": t["color"], "a": 1 if fill == "solid" else .35, "m": glass} if fill in ("solid", "mesh") else {"c": "#9CCBE3", "a": .36, "m": glass}]
    z = [p[2] for p in pts]
    return parts, edges, q, {"path": [list(p[:2]) for p in G.clean([p[:2] for p in pts], 1e-6)] if len(pts) > 1 else [], "w": rw}, [min(z), max(z) + H]


def clean(e, o, t, f):
    """The fields of a stair, checked. f(value, name, low, high) returns a number or raises."""
    if e.get("shape") in SHAPES and (e["shape"] != "legs" or isinstance(e.get("legs"), list) and e["legs"]):
        o["shape"] = e["shape"]
    if o.get("shape") == "legs":
        o["legs"] = [{"x": f(l.get("x") or 0, "A flight", -500, 500), "y": f(l.get("y") or 0, "A flight", -500, 500), "a": f(l.get("a") or 0, "A flight", -3600, 3600), "n": max(1, int(f(l.get("n") or 1, "Risers", 1, 200))),
                      **{k: f(l[k], "A flight", .5, 100) for k in ("w", "w2", "t", "deep") if l.get(k)}, **({"sh": f(l["sh"], "A flight", -50, 50)} if l.get("sh") else {}), **({"wind": int(f(l["wind"], "Winding steps", 2, 12))} if l.get("wind") else {})} for l in e["legs"][:40] if isinstance(l, dict)]
    if e.get("turn") in ("left", "right"):
        o["turn"] = e["turn"]
    if e.get("guard") in ("left", "right", "none"):
        o["guard"] = e["guard"]
    if e.get("w2") not in (None, "") and o.get("shape") not in ("spiral", "legs"):
        o["w2"] = f(e["w2"], "Width at the top", .5, 100)
        if e.get("flush") in ("left", "right"):
            o["flush"] = e["flush"]
    if e.get("rest"):
        o["rest"] = True
    if e.get("wind"):
        o["wind"] = int(f(e["wind"], "Winding steps", 2, 12))
    for k, lo, hi in (("risers", 1, 400), ("first", 1, 400), ("tread", 3, 60), ("landing", .5, 100), ("gap", 0, 100), ("rad", 0, 200), ("step", 1, 90)):
        if e.get(k) not in (None, ""):
            o[k] = f(e[k], {"first": "Risers in the first flight", "rad": "Inside radius", "step": "Degrees for each step"}.get(k, k.capitalize()), lo, hi)
            if k in ("risers", "first"):
                o[k] = int(round(o[k]))
