"""Lays out what carries a flat roof or a floor: joists or infill beams at a spacing, beams where the span is too long, columns
under the beams and pads under the columns.

It works in lines across the outline. Along each joist line the outside walls, the inside walls that are said to carry, and new
beams are the supports; a gap longer than the joists may span is split by beams, and a beam longer than it may span gets
columns. Steel beams are the lightest of a short list that carries the load typed in, with a sag no more than the span over 240
under all of the load and over 360 under the live part. These are sizes for a first estimate: a structural engineer has to
design the real frame."""
import math
import re

import bimgeom as G
import bimroof

FAMILY = {                              # what is laid out: name, usual spacing, longest joist, longest beam, live and dead load in lb per SF
    "joist": ("Open-web steel joists", 5.0, 40.0, 32.0, 30, 20),
    "beam": ("Steel beams", 10.0, 30.0, 30.0, 50, 60),
    "wood": ("Wood joists", 16 / 12, 16.0, 10.0, 40, 15),
    "plank": ("Planks", 4.0, 28.0, 25.0, 50, 85),
    "truss": ("Wood roof trusses", 2.0, 60.0, 16.0, 30, 15),
}
# lb per foot, depth, flange width (in), section modulus (in3), moment of inertia (in4). Sizes of rolled shapes are plain facts
W_SHAPES = (("W8x10", 10, 7.89, 3.94, 7.81, 30.8), ("W10x12", 12, 9.87, 3.96, 10.9, 53.8), ("W12x14", 14, 11.9, 3.97, 14.9, 88.6), ("W12x16", 16, 12.0, 3.99, 17.1, 103), ("W12x19", 19, 12.2, 4.01, 21.3, 130),
            ("W12x22", 22, 12.3, 4.03, 25.4, 156), ("W14x22", 22, 13.7, 5.0, 29.0, 199), ("W14x26", 26, 13.9, 5.03, 35.3, 245), ("W16x26", 26, 15.7, 5.5, 38.4, 301), ("W16x31", 31, 15.9, 5.53, 47.2, 375),
            ("W18x35", 35, 17.7, 6.0, 57.6, 510), ("W18x40", 40, 17.9, 6.02, 68.4, 612), ("W21x44", 44, 20.7, 6.5, 81.6, 843), ("W21x50", 50, 20.8, 6.53, 94.5, 984), ("W24x55", 55, 23.6, 7.01, 114, 1350),
            ("W24x62", 62, 23.7, 7.04, 131, 1550), ("W24x68", 68, 23.7, 8.97, 154, 1830), ("W24x76", 76, 23.9, 8.99, 176, 2100), ("W27x84", 84, 26.7, 10.0, 213, 2850), ("W30x90", 90, 29.5, 10.4, 245, 3610),
            ("W30x99", 99, 29.7, 10.5, 269, 3990), ("W33x118", 118, 32.9, 11.5, 359, 5900), ("W36x135", 135, 35.6, 12.0, 439, 7800))
# name, lb per foot, side or depth, width (in), area (in2), least radius of gyration (in)
POSTS = (("HSS4x4x1/4", 12.21, 4, 4, 3.37, 1.52), ("HSS5x5x1/4", 15.62, 5, 5, 4.30, 1.93), ("HSS6x6x1/4", 19.02, 6, 6, 5.24, 2.34), ("HSS8x8x1/4", 25.82, 8, 8, 7.10, 3.15), ("W10x49", 49, 10, 10, 14.4, 2.54), ("W12x65", 65, 12.1, 12, 19.1, 3.02))
WOOD = (("B-LVL", 82.3, 488, 2600, 2.0e6), ("B-GLULAM", 276.8, 2491, 2400, 1.8e6))        # the two wood beams with a starter price: S, I, bending stress, stiffness
SEAT = 2.5 / 12                         # an open-web joist sits this far above its beam
SOIL = 2000                             # lb per SF, BidLine's assumption for pads
NEAR = .75
STANDS = re.compile(r"^(CMU|CONC-|PC-|STONE|ICF|WD-WALL|WD-STUD)")
STEEL = "#8A5A44"


LINES = 1500        # joists of a many-sided roof that a drawing shows one by one


class FrameError(ValueError):
    pass


def ground(t):
    return any(c[0].startswith(("CONC-SOG", "SLAB-BASE")) for c in t.get("cost") or [])


def family(t):
    """What usually carries a floor or roof of this type."""
    codes = [c[0] for c in t.get("cost") or []]
    if t.get("kind") == "roof" and any(c.startswith("WD-TRUSS") for c in codes):
        return "truss"
    if any(c.startswith("WD-") for c in codes):
        return "wood"
    if any(c.startswith(("PC-HOLLOW", "PC-")) for c in codes):
        return "plank"
    return "joist" if t["kind"] == "roof" else "beam"


def _sloped(e, t):
    return (e.get("shape") or t.get("shape") or "flat") in ("shed", "gable", "hip") and float(e["pitch"] if e.get("pitch") is not None else t.get("pitch") or 0) > 0


def _can_slope(e, t):
    """A flat roof, a shed, gable or hip roof, or any roof whose price holds trusses: those are laid out as trusses from wall to wall."""
    shape = e.get("shape") or t.get("shape") or "flat"
    if family(t) == "truss":
        return not e.get("pts")
    if e.get("edges") or e.get("dormers") and not _sloped(e, t):
        return False
    if e.get("pts"):                             # a flat roof with raised or lowered points gets a level frame under its lowest point
        return shape in ("flat", "shaped")
    if shape == "flat" or shape in ("shed", "gable", "hip") and not _sloped(e, t):
        return True
    return _sloped(e, t)


def targets(m, sol, T):
    """The floors and flat roofs that can be framed: [{"id", "name", "level", "family"}], highest last."""
    out = []
    for e in m["els"]:
        t = T.get(e.get("type")) or {}
        r = sol["els"].get(e["id"])
        if e["kind"] not in ("floor", "roof") or not r or r.get("ph") == "demo" or ground(t) or t.get("shell") or str(e["type"]).startswith("DG-"):
            continue
        if e["kind"] == "roof" and not _can_slope(e, t):
            continue
        if r["z"][0] < min(l["elev"] for l in m["levels"]) + 5:
            continue
        lv = next(l for l in m["levels"] if l["id"] == e["level"])
        out.append({"id": e["id"], "name": f"{t['name']}, {lv['name']}", "level": e["level"], "z": r["z"][0], "area": round(r["q"].get("area", 0)), "family": family(t), "done": any(x.get("set") == e["id"] for x in m["els"]) or bool(e.get("frame"))})
    return sorted(out, key=lambda x: x["z"])


def beam_size(span, w, live):
    """The lightest shape for an even load of w lb per foot, live of it live, or None. 0.66 of 50 ksi in bending."""
    for s in W_SHAPES:
        q = w + s[1]
        if q * span ** 2 / 8 * 12 / s[4] <= 33000 and all(5 * (x / 12) * (span * 12) ** 4 / (384 * 29e6 * s[5]) <= span * 12 / lim for x, lim in ((q, 240), (live, 360))):
            return s
    return None


def wood_size(span, w, live):
    for i, S, I, fb, E in WOOD:
        if w * span ** 2 / 8 * 12 / S <= fb and all(5 * (x / 12) * (span * 12) ** 4 / (384 * E * I) <= span * 12 / lim for x, lim in ((w, 240), (live, 360))):
            return i
    return None


def post_size(load, h):
    """The lightest column for a load in lb and a height in ft, pinned at both ends."""
    for s in POSTS:
        kl = h * 12 / s[5]
        fe = math.pi ** 2 * 29000 / kl ** 2
        fcr = .658 ** (50 / fe) * 50 if 50 / fe <= 2.25 else .877 * fe
        if kl <= 200 and load / 1000 <= fcr * s[4] / 1.67:
            return s
    return None


def _split(lo, hi, most, marks=(), soft=()):
    """lo to hi cut at the marks between them, and evenly wherever that leaves more than `most`. soft: places to cut at when that
    needs no more pieces, such as over the columns of the floor below."""
    pts = [lo, *sorted({round(x, 3) for x in marks if lo + 2 < x < hi - 2}), hi]
    if len(pts) == 2 and hi - lo > most * 1.02:
        got, here = [], lo
        while hi - here > most * 1.02:
            far = max((x for x in soft if here + 2 < x <= here + most * 1.02 and x < hi - 2), default=None)
            if far is None:
                got = []
                break
            got.append(far)
            here = far
        if got and len(got) < math.ceil((hi - lo) / most - .02) + 1:
            pts = [lo, *got, hi]
    out = [lo]
    for a, b in zip(pts, pts[1:]):
        n = max(1, math.ceil((b - a) / most - .02))
        out += [a + (b - a) * j / n for j in range(1, n + 1)]
    return out


def _scan(ring, v, ax=1):
    """The stretches inside a ring along the line where coordinate ax is v."""
    xs = []
    for p, q in zip(ring, [*ring[1:], ring[0]]):
        if (p[ax] > v) != (q[ax] > v):
            xs.append(p[1 - ax] + (v - p[ax]) / (q[ax] - p[ax]) * (q[1 - ax] - p[1 - ax]))
    xs.sort()
    return [(a, b) for a, b in zip(xs[::2], xs[1::2]) if b - a > .5]


def _to_seg(p, a, b):
    L = math.dist(a, b) or 1e-9
    k = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L ** 2))
    return math.dist(p, (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))


def steel_type(s):
    return {"id": "B-" + s[0].upper(), "kind": "beam", "name": f"Steel beam {s[0]}", "color": STEEL, "w": s[3], "d": s[2], "plf": s[1], "cost": [["STL-STRUCT", "length", round(s[1] / 2000, 5)]]}


def joist_type(span):
    d = max(10, min(30, 2 * math.ceil(span / 4 - .02)))          # half an inch of depth for each foot; the weight is a round figure, for taking it out
    return {"id": f"B-OWJ{d}", "kind": "beam", "name": f"Open-web steel joist, {d} in deep", "color": "#7C8891", "w": 4, "d": d, "web": True, "plf": round(.42 * d, 1), "cost": [["STL-JOIST", "length", 1]]}


def post_type(s):
    t = {"id": "C-" + s[0].upper().replace("/", "-"), "kind": "column", "name": f"Steel column {s[0]}", "color": STEEL, "w": s[3], "d": s[2],
              "cost": [["STL-STRUCT", "length", round(s[1] / 2000, 5)], ["GROUT-PLATE", "count", 1], ["ANCHOR-BOLT", "count", 4]]}
    return {**t, "plf": s[1]} if s[0].startswith("W") else t


def wood_post():
    return {"id": "C-WDPOST", "kind": "column", "name": "Wood post, 6 x 6 in", "color": "#B98F57", "w": 5.5, "d": 5.5, "cost": [["WD-POST", "count", 1]]}


def pad_type(load):
    side = max(3.0, math.ceil(math.sqrt(load / SOIL) * 2 - .02) / 2)
    d = 12 if side <= 4 else 18 if side <= 6 else 24
    return {"id": f"G-PAD{side * 12:.0f}X{d}", "kind": "footing", "name": f"Pad footing, {side:g} x {side:g} ft x {d} in", "color": "#A6A9A7", "w": side * 12, "d": d, "strip": False,
            "cost": [["CONC-FTG", "volume", 1 / 27], ["EXC-STRUC", "dig", 1 / 27]]}


def lay(m, sol, T, target, across=False, oc=None, span=None, reach=None, live=None, dead=None, edge="auto", inside=None, pads=True, posts=True):
    """The framing of one floor or roof. across: the joists run across its long side. oc, span, reach: spacing, longest joist and
    longest beam in ft. edge: "walls" when the outside walls carry it, "frame" for beams and columns all round, "auto" by the walls'
    type. inside: whether the inside walls carry too. Answers {"add", "drop", "types", "frame", "report"}; nothing is changed."""
    E = {e["id"]: e for e in m["els"]}
    if target not in {x["id"] for x in targets(m, sol, T)}:
        raise FrameError("Pick a floor above the ground, or a flat, shed, gable or hip roof.")
    e, r = E[target], sol["els"][target]
    if e["kind"] == "roof":                     # skylights and hatches open the roof too
        e = {**e, "holes": bimroof.cuts(e, m["els"], T)}
    kind = family(T[e["type"]])
    name, oc0, span0, reach0, live0, dead0 = FAMILY[kind]
    if e["kind"] == "roof":
        live0, dead0 = 30, 20 if kind != "plank" else 80
    oc, span, reach = oc or oc0, span or span0, reach or reach0
    live, dead = live0 if live is None else live, dead0 if dead is None else dead
    wooden = kind in ("wood", "truss")
    inside = kind == "wood" if inside is None else inside
    levels = {l["id"]: l["elev"] for l in m["levels"]}
    top, here = r["z"][0], levels[e["level"]]
    below = [l for l in m["levels"] if l["elev"] < top - 5]
    base = max(below, key=lambda l: l["elev"])
    lowest = base["elev"] == min(levels.values())
    poly = G.ccw(G.straight(e["poly"]))
    i = max(range(len(poly)), key=lambda i: math.dist(poly[i], poly[(i + 1) % len(poly)]))
    a, b = poly[i], poly[(i + 1) % len(poly)]
    turn = math.atan2(b[1] - a[1], b[0] - a[0]) + (math.pi / 2 if across else 0)
    roof = ridge = None
    mains, sides, hip, byface = [], [], False, False
    if e["kind"] == "roof" and (kind == "truss" or _sloped(e, T[e["type"]])):        # joists run down the slope, and a beam goes under the ridge
        roof = bimroof.surface(e, T[e["type"]], here + float(e.get("offset") or 0))
        size = {}
        for cell, pl in roof.faces:
            if math.hypot(pl[0], pl[1]) > 1e-6:
                g = size.setdefault((round(pl[0], 6), round(pl[1], 6), round(pl[2], 4)), [pl, 0.0])
                g[1] += abs(G.area(cell))
        sides = [g[0] for g in sorted(size.values(), key=lambda g: -g[1])]
        if sides:
            mains = [sides[0]] + [pl for pl in sides[1:] if abs(pl[0] * sides[0][1] - pl[1] * sides[0][0]) < 1e-4 and pl[0] * sides[0][0] + pl[1] * sides[0][1] < 0][:1]
            hip = len(sides) > len(mains)
        if kind == "truss":                      # trusses span from wall to wall across the ridge, their bottom at the top of the walls
            if mains:
                turn = math.atan2(mains[0][1], mains[0][0])
            roof, mains, sides, hip = None, [], [], False
        elif not mains:
            roof = None
        else:
            if hip and (len(poly) != 4 or len(sides) != 4 or len(mains) != 2 or any(abs((poly[j][0] - poly[j - 1][0]) * (poly[(j + 1) % 4][0] - poly[j][0]) + (poly[j][1] - poly[j - 1][1]) * (poly[(j + 1) % 4][1] - poly[j][1])) > .05 * math.dist(poly[j], poly[j - 1]) * math.dist(poly[j], poly[(j + 1) % 4]) for j in range(4))):
                byface = True
            if not hip and len(sides) > 2 or e.get("dormers") or e.get("cutoff") or e.get("holes"):
                byface = True
            turn = math.atan2(mains[0][1], mains[0][0])
            if byface:                           # an L, T or U shape, or dormers: every side of the roof gets joists down its own slope (_faces)
                if any(math.hypot(pl[0], pl[1]) <= 1e-6 for _, pl in roof.faces):
                    raise FrameError("Part of this roof is flat and part slopes, so BidLine cannot lay joists under it. Give the flat part a roof of its own.")
                turn, mains, hip = 0.0, [], False
    c, s = math.cos(turn), math.sin(turn)
    loc = lambda p: (p[0] * c + p[1] * s, -p[0] * s + p[1] * c)
    out_ = lambda u, v: [round(u * c - v * s, 3), round(u * s + v * c, 3)]
    # the walls that stand under it
    walls = []
    for w in m["els"]:
        q = sol["els"].get(w["id"])
        if w["kind"] != "wall" or not q or q.get("ph") == "demo" or w.get("bulge") or T[w["type"]].get("glass") or q["z"][0] > top - 4 or q["z"][1] < top - 1.6:
            continue
        walls.append((loc(w["a"]), loc(w["b"]), T[w["type"]]["thick"] / 12, any(STANDS.match(x[0]) for x in T[w["type"]].get("cost") or []), w["id"]))
    ring0 = [loc(p) for p in poly]
    if roof and len(mains) == 2:
        f = [[bimroof.at(pl, out_(u, 0)) for u in (0, 1)] for pl in mains]
        ridge = (f[1][0] - f[0][0]) / ((f[0][1] - f[0][0]) - (f[1][1] - f[1][0]))
    low = lambda p: min(range(len(sides)), key=lambda j: bimroof.at(sides[j], out_(*p)))        # the side of the roof over a point

    def breaks(a, b, deep=0):
        """Where the roof over the line from a to b changes from one side to another, as points in order."""
        d = math.dist(a, b)
        if not hip or d < .2 or deep > 6:
            return []
        e1, e2 = min(.02, d / 4) / d, 1 - min(.02, d / 4) / d
        mix = lambda k: (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        i, j = low(mix(e1)), low(mix(e2))
        if i == j:
            return []
        za, zb = [bimroof.at(sides[i], out_(*p)) - bimroof.at(sides[j], out_(*p)) for p in (a, b)]
        if abs(za - zb) < 1e-9:
            return []
        k = min(max(za / (za - zb), 0), 1)
        if k * d < .1 or (1 - k) * d < .1:
            return []
        m_ = mix(k)
        if low(m_) not in (i, j) and bimroof.at(sides[low(m_)], out_(*m_)) < bimroof.at(sides[i], out_(*m_)) - .01:
            return breaks(a, m_, deep + 1) + breaks(m_, b, deep + 1)      # a third side is lower here: look on each half
        return [m_]

    def chop(a, b):
        pts = [a, *breaks(a, b), b]
        return [(p, q) for p, q in zip(pts, pts[1:]) if math.dist(p, q) > .3]
    on_wall = lambda p, W, more=0: any(_to_seg(p, x[0], x[1]) < x[2] / 2 + .6 + more for x in W)
    along = lambda a, b: [(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k) for k in (.1, .3, .5, .7, .9)]
    rim = [w for w in walls if sum(on_wall(p, list(zip(ring0, [*ring0[1:], ring0[0]], [w[2]] * len(ring0)))) for p in along(w[0], w[1])) >= 4]
    carry_edge = []
    for a, b in zip(ring0, [*ring0[1:], ring0[0]]):
        holds = [w for w in walls if edge == "walls" or w[3]]
        carry_edge.append(edge != "frame" and sum(on_wall(p, holds) for p in along(a, b)) >= 3)
    back = min(.5 if not rim else max(w[2] for w in rim) / 2, 1)
    ring = [tuple(p) for p in G.offset(ring0, back)]
    if len(ring) != len(ring0) or G.area(ring) < 20:
        ring = [tuple(p) for p in ring0]
    mids = [w for w in walls if w not in rim and inside and math.dist(w[0], w[1]) > 3 and G.inside(((w[0][0] + w[1][0]) / 2, (w[0][1] + w[1][1]) / 2), ring) and abs(w[1][1] - w[0][1]) > .5 * math.dist(w[0], w[1])] if walls else []
    bears = [w for w in rim if edge == "walls" or w[3]] if edge != "frame" else []
    # beams drawn by hand at this height carry the joists that cross them
    own = [(loc(x["a"]), loc(x["b"]), T[x["type"]]["w"] / 12, True, x["id"]) for x in m["els"] if x["kind"] == "beam" and not x.get("set") and (q := sol["els"].get(x["id"])) and q.get("ph") != "demo"
           and abs(q["z"][1] - top) < 1.6 and G.inside(loc([(x["a"][j] + x["b"][j]) / 2 for j in (0, 1)]), ring)]
    mids += [x for x in own if abs(x[1][1] - x[0][1]) > .5 * math.dist(x[0], x[1])]
    bears += mids
    have = [(loc(x["p"]), x["id"]) for x in m["els"] if x["kind"] == "column" and x.get("set") != target and (q := sol["els"].get(x["id"])) and q.get("ph") != "demo" and q["z"][0] < top - 4 and q["z"][1] > top - 4]
    under = [loc(x["p"]) for x in m["els"] if x["kind"] == "column" and x.get("set") != target and x["id"] in sol["els"]]
    grids = [(loc(g["a"]), loc(g["b"])) for g in m.get("grids") or []]
    gu = [(a[0] + b[0]) / 2 for a, b in grids if abs(a[0] - b[0]) < .2]              # grid lines square to the joists, and along them
    gv = [(a[1] + b[1]) / 2 for a, b in grids if abs(a[1] - b[1]) < .2]
    holes = [(min(p[0] for p in h), max(p[0] for p in h), min(p[1] for p in h), max(p[1] for p in h)) for h in ([loc(p) for p in h] for h in e.get("holes") or [])]
    notes = []
    if len(own) and any(x not in mids for x in own):
        notes.append("Beams you drew run the same way as these joists, so they carry nothing here. Turn the joists, or take those beams out.")

    # stretches between supports, the same across a band
    vs = sorted({round(p[1], 3) for p in ring} | {round(p[1], 3) for w in mids for p in w[:2]})
    vs = [v for j, v in enumerate(vs) if not j or v - vs[j - 1] > .3]
    lo_v, hi_v = min(p[1] for p in ring), max(p[1] for p in ring)
    crossing = lambda v: [w[0][0] + (v - w[0][1]) / (w[1][1] - w[0][1]) * (w[1][0] - w[0][0]) for w in mids if min(w[0][1], w[1][1]) - .3 <= v <= max(w[0][1], w[1][1]) + .3]
    gaps = []
    for v0, v1 in ([] if byface else zip(vs, vs[1:])):
        v = (v0 + v1) / 2
        for a, b in _scan(ring, v):
            stops = [a, *sorted(x for x in crossing(v) if a + 1 < x < b - 1), b]
            for x, y in zip(stops, stops[1:]):
                old = next((g for g in gaps if g["v1"] == v0 and abs(g["a"] - x) < NEAR and abs(g["b"] - y) < NEAR), None)
                if old:
                    old["v1"] = v1
                else:
                    gaps.append({"a": x, "b": y, "v0": v0, "v1": v1})
    # columns go into the partitions below where that moves them no more than a quarter of a bay, clear of the doors
    hides, gates = [], []
    if posts and not under and not gu and not gv and not hip and not byface:
        for w in m["els"]:
            q = sol["els"].get(w["id"])
            if w["kind"] == "wall" and q and q.get("ph") != "demo" and not w.get("bulge") and w["level"] == base["id"] and not T[w["type"]].get("ext") and not T[w["type"]].get("glass") and q["z"][1] > q["z"][0] + 6:
                hides.append((loc(w["a"]), loc(w["b"])))
        gates = [(loc(q["plan"]["c"]), q["plan"]["w"] / 2 + .5) for q in sol["els"].values() if q["kind"] == "door" and q["level"] == base["id"]]
    hidden = lambda p: any(_to_seg(p, a, b) < .2 for a, b in hides) and all(math.dist(p, c) > d for c, d in gates)

    def settle(u, a, b, cut):
        """The cuts of a beam line, each moved to a partition near it, and how many of its columns stand in one."""
        cut, n = list(cut), 0
        cross = [p[1] + (u - p[0]) / (q[0] - p[0]) * (q[1] - p[1]) for p, q in hides if abs(q[0] - p[0]) > .1 and min(p[0], q[0]) - .1 <= u <= max(p[0], q[0]) + .1]
        for j in range(1, len(cut) - 1):
            bay = (cut[j + 1] - cut[j - 1]) / 2
            ok = [v for v in [cut[j], *cross, *(cut[j] + d for d in (-3, -2, 2, 3))] if abs(v - cut[j]) <= bay / 4 and v - cut[j - 1] <= reach * 1.02 and cut[j + 1] - v <= reach * 1.02 and hidden((u, v))]
            if ok:
                cut[j], n = min(ok, key=lambda v: abs(v - cut[j])), n + 1
        return cut, n
    settled, stirred = {}, False
    lines, longest = [], 0                      # beams across the joists: (u, from, to, width carried)
    for g in gaps:
        marks = [u for u in gu if g["a"] + 2 < u < g["b"] - 2]
        cut = _split(g["a"], g["b"], span, marks, sorted({round(p[0], 2) for p in under if g["v0"] < p[1] < g["v1"]}))
        if ridge is not None and g["a"] + 1 < ridge < g["b"] - 1 and all(abs(x - ridge) > .05 for x in cut):      # the joists of each side end on a beam under the ridge
            cut = _split(g["a"], ridge, span, [u for u in marks if u < ridge - 2]) + _split(ridge, g["b"], span, [u for u in marks if u > ridge + 2])[1:]
        for j in range(1, len(cut) - 1):
            for h in holes:
                if h[0] + .1 < cut[j] < h[1] - .1 and h[2] < g["v1"] and h[3] > g["v0"]:
                    cut[j] = min((h[0], h[1]), key=lambda x: abs(x - cut[j]))
                    notes.append("A beam line was moved to the edge of a floor opening.")
        for j in range(1, len(cut) - 1) if hides else ():
            if ridge is not None and abs(cut[j] - ridge) < .1 or any(abs(cut[j] - x) < .1 for h in holes for x in h[:2]):
                continue
            best, bay = None, (cut[j + 1] - cut[j - 1]) / 2
            for u in [cut[j], *{round((p[0] + q[0]) / 2, 3) for p, q in hides if abs(p[0] - q[0]) < .1 and abs(p[1] - q[1]) > 4}]:
                if abs(u - cut[j]) > bay / 4 or u - cut[j - 1] > span * 1.02 or cut[j + 1] - u > span * 1.02:
                    continue
                got, n, of = [], 0, 0
                for a, b in _scan(ring, u + 1e-4, 0):
                    a, b = max(a, g["v0"]), min(b, g["v1"])
                    if b - a > 1:
                        c_, k = settle(u, a, b, _split(a, b, reach))
                        got.append((round(a, 2), c_))
                        n, of = n + k, of + len(c_) - 2
                if of and (best is None or (n, -abs(u - cut[j])) > best[0]):
                    best = ((n, -abs(u - cut[j])), u, got)
            if best and best[0][0]:
                stirred, cut[j] = True, best[1]
                settled.update({(round(best[1], 3), a): c_ for a, c_ in best[2]})
        g["cut"] = cut
        longest = max([longest, *(b - a for a, b in zip(cut, cut[1:]))])
        for j in range(1, len(cut) - 1):
            for a, b in _scan(ring, cut[j] + 1e-4, 0):
                a, b = max(a, g["v0"]), min(b, g["v1"])
                if b - a > 1:
                    lines.append((cut[j], a, b, (cut[j + 1] - cut[j - 1]) / 2))
    if stirred:
        notes.append("Columns stand in the partitions below where one is near, and clear of the doors.")
    parts, stand = [], []                       # beams: (a, b, load per foot, live per foot); points that need a column: [point, load]

    def hold(p, load):
        if on_wall(p, bears):
            return
        near = next((x for x in stand if math.dist(x[0], p) < NEAR), None)
        if near:
            near[1] += load
        else:
            stand.append([p, load])

    on_face = {}                                # pieces that lie in one side of the roof: (a, b) to its plane

    def run(a, b, cuts, wide, pl=None, stands=True):
        """A beam from a to b in pieces that end at the cuts, given as lengths from a. pl: the side of the roof it lies in.
        stands: its ends need a wall or a column under them."""
        L = math.dist(a, b)
        at = lambda k: (a[0] + (b[0] - a[0]) * k / L, a[1] + (b[1] - a[1]) * k / L)
        for x, y in zip(cuts, cuts[1:]):
            if y - x < .3:
                continue
            w = wide * (live + dead)
            parts.append((at(x), at(y), w, wide * live))
            if pl:
                on_face[(at(x), at(y))] = pl
            if stands:
                hold(at(x), w * (y - x) / 2)
                hold(at(y), w * (y - x) / 2)
    rows_v = {round(lo_v, 3), round(hi_v, 3)}
    for u, a, b, wide in lines:
        marks = [v for v in gv if a + 2 < v < b - 2] + [p[1] for p, _ in have if abs(p[0] - u) < NEAR]
        marks += [p[1] for p in breaks((u, a), (u, b))]            # where a hip crosses, the beam ends on the hip beam
        cut = not marks and settled.get((round(u, 3), round(a, 2))) or _split(a, b, reach, marks, sorted(p[1] for p in under if abs(p[0] - u) < NEAR))
        rows_v |= {round(x, 3) for x in cut}
        run((u, a), (u, b), [x - a for x in cut], wide)
    for (a, b), stays in zip(zip(ring, [*ring[1:], ring[0]]), carry_edge):
        L = math.dist(a, b)
        if stays or L < 1:
            continue
        level = abs(b[1] - a[1]) < .1 * L                                             # it runs with the joists
        if level:
            marks = [abs(u - a[0]) * L / abs(b[0] - a[0]) for u, v0, v1, _ in lines if v0 - NEAR < (a[1] + b[1]) / 2 < v1 + NEAR and min(a[0], b[0]) < u < max(a[0], b[0])]
            cut, wide = _split(0, L, max(reach, span), marks), min(oc, 5) / 2 + 1
        else:
            marks = [abs(v - a[1]) * L / abs(b[1] - a[1]) for v in gv if min(a[1], b[1]) < v < max(a[1], b[1])]
            cut = _split(0, L, reach, marks)
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            by = [abs(y - x) / 2 for g in gaps if g["v0"] - .1 <= mid[1] <= g["v1"] + .1 for x, y in zip(g["cut"], g["cut"][1:]) if min(abs(x - mid[0]), abs(y - mid[0])) < 2]
            wide = max(by, default=span / 2)
            rows_v |= {round(a[1] + (b[1] - a[1]) * x / L, 3) for x in cut}
        run(a, b, cut, wide)

    if hip and ridge is not None:               # a beam under each hip, from the corner up to the end of the ridge
        parts[:] = [(p, q, w, lv) for a, b, w, lv in parts for p, q in chop(a, b)]
        tips = sorted(breaks((ridge, lo_v), (ridge, hi_v)) or [(ridge, (lo_v + hi_v) / 2)], key=lambda p: p[1])
        for p in ring:
            tip = tips[0] if abs(p[1] - lo_v) < abs(p[1] - hi_v) else tips[-1]
            L = math.dist(p, tip)
            if L < 2:
                continue
            marks = [abs(u - p[0]) * L / abs(tip[0] - p[0]) for u, v0, v1, _ in lines if min(p[0], tip[0]) + 1 < u < max(p[0], tip[0]) - 1] if abs(tip[0] - p[0]) > 1 else []
            run(p, tip, _split(0, L, reach, marks), max(longest, 4) / 2 * abs(tip[1] - p[1]) / L)
    joists = []
    if byface:
        joists = _faces(roof, ring, ring0, oc, span, reach, run, on_face, notes, [G.ccw([tuple(p) for p in h]) for h in e.get("holes") or []])
        if e.get("holes"):
            notes.append("At each opening the joists stop on a beam round it, which the joists beside it carry.")
        if e.get("cutoff"):
            notes.append("The joists end on a beam round the flat top where this roof is cut off. The top itself is not framed here: frame the roof that stands on it.")
    # the joists
    spots = sorted(rows_v)
    spots = [v for j, v in enumerate(spots) if not j or v - spots[j - 1] > 1]
    if kind in ("wood", "plank", "truss"):
        n = max(1, math.floor((hi_v - lo_v) / oc + 1e-6))
        at_v = [lo_v + oc * j for j in range(1, n + 1) if lo_v + oc * j < hi_v - .2]
        at_v = [lo_v + .06, *at_v, hi_v - .06]
    else:
        at_v = []
        for a, b in zip(spots, spots[1:]):
            n = max(1, math.ceil((b - a) / oc - .02))
            at_v += [a + (b - a) * j / n for j in range(1, n + 1)]
        at_v = at_v[:-1]
    for v in ([] if byface else at_v):
        for a, b in _scan(ring, v + 1e-4):
            stops = sorted({a, b, *(u for u, v0, v1, _ in lines if v0 - .1 <= v <= v1 + .1 and a + .3 < u < b - .3), *(x for x in crossing(v) if a + 1 < x < b - 1)})
            for x, y in zip(stops, stops[1:]):
                bits = [(x, y)]
                for h in holes:
                    if h[2] + .05 < v < h[3] - .05:
                        bits = [k for p, q in bits for k in (((p, min(q, h[0])), (max(p, h[1]), q)) if p < h[1] and q > h[0] else ((p, q),))]
                joists += [((p, v), (q, v)) for p, q in bits if q - p > NEAR]
    if hip:
        joists = [(p, q) for a, b in joists for p, q in chop(a, b) if q[0] - p[0] > NEAR]
    if kind in ("joist", "beam") and not byface:
        for h in holes:                         # a header at each end of the opening, carried by the joists beside it
            v0, v1 = max([v for v in [lo_v, *at_v] if v <= h[2] + .05]), min([v for v in [*at_v, hi_v] if v >= h[3] - .05])
            for u in h[:2]:
                if all(abs(u - x[0]) > NEAR for x in lines) and any(a + NEAR < u < b - NEAR for a, b in _scan(ring, (v0 + v1) / 2)) and v1 - v0 > .5:
                    wide = max((abs(q[0] - p[0]) / 2 for p, q in joists if min(abs(p[0] - u), abs(q[0] - u)) < .05 and v0 < p[1] < v1), default=2)
                    parts.append(((u, v0), (u, v1), wide * (live + dead), wide * live))
    types, add, deep = {}, [], 0
    use = lambda t: types.setdefault(t["id"], t) and t["id"]
    seat = SEAT if kind == "joist" else 0
    ends = {}                                   # how deep the beams at each point are
    weight = 0.0
    tally = {}

    def count(tid, tname, L):
        g = tally.setdefault(tid, [tname, 0, 0.0, 0.0])
        g[1], g[2], g[3] = g[1] + 1, g[2] + L, max(g[3], L)
    over = 0
    for a, b, w, lv in parts:
        L = math.dist(a, b)
        tid = wood_size(L, w, lv) if wooden else None
        if tid:
            t = T[tid]
        else:
            sh = beam_size(L, w, lv)
            if not sh:
                over += 1
                sh = W_SHAPES[-1]
            t = steel_type(sh)
            t = T.get(t["id"]) if t["id"] in T else t
            use(t)
            weight += t["plf"] * L
        for p in (a, b):
            k = next((k for k in ends if math.dist(k, p) < NEAR), p)
            ends[k] = max(ends.get(k, 0), t["d"] / 12)
        add.append({"kind": "beam", "type": t["id"], "level": e["level"], "a": out_(*a), "b": out_(*b), "offset": round(top - seat - here, 4), **({"_pl": on_face[(a, b)]} if (a, b) in on_face else {})})
        count(t["id"], t["name"], L)
    if over:
        notes.append(f"{over} beam{'s' if over > 1 else ''} would need more than the largest size BidLine lists. Shorten the longest beam or the joists.")
    if kind in ("joist", "beam"):
        for a, b in joists:
            L = math.dist(a, b)
            if kind == "joist":
                t = joist_type(L)
            else:
                sh = beam_size(L, oc * (live + dead), oc * live) or W_SHAPES[-1]
                t = steel_type(sh)
                weight += sh[1] * L
            t = T.get(t["id"], t)
            use(t)
            add.append({"kind": "beam", "type": t["id"], "level": e["level"], "a": out_(*a), "b": out_(*b), "offset": round(top - here, 4), "infill": True, **({"_pl": on_face[(a, b)]} if (a, b) in on_face else {})})
            count(t["id"], t["name"], L)
    n_post = n_pad = loose = 0
    if posts:
        for p, load in stand:
            if any(math.dist(p, x) < 1 for x, _ in have):
                continue
            d = max((v for k, v in ends.items() if math.dist(k, p) < NEAR), default=1)
            h = top - seat - d - base["elev"]
            if h < 1:
                continue
            sh = None if wooden and load < 18000 and h <= 12 else post_size(load, h)
            if sh is None and not (wooden and load < 18000 and h <= 12):
                notes.append("A column carries more than the largest size BidLine lists.")
                sh = POSTS[-1]
            t = post_type(sh) if sh else wood_post()
            t = T.get(t["id"], t)
            use(t)
            weight += sh[1] * h if sh else 0
            at = out_(*p)
            add.append({"kind": "column", "type": t["id"], "level": base["id"], "p": at, "height": round(h, 4), "rot": round(math.degrees(turn) % 90, 3), "load": round(load)})
            count(t["id"], t["name"], h)
            n_post += 1
            if lowest and pads and not any(x["kind"] == "footing" and x.get("set") != target and x.get("p") and math.dist(x["p"], at) < 2 for x in m["els"]):
                t = pad_type(load + 150 * 9 * 1.5)
                t = T.get(t["id"], t)
                use(t)
                add.append({"kind": "footing", "type": t["id"], "level": base["id"], "p": at, "offset": -1, "load": round(load)})
                count(t["id"], t["name"], 0)
                n_pad += 1
            elif not lowest and not any(x["kind"] == "column" and math.dist(x["p"], at) < 1 and sol["els"][x["id"]]["z"][0] < base["elev"] - 3 for x in m["els"] if sol["els"].get(x["id"])):
                loose += 1
    if loose:
        notes.append(f"{loose} column{'s stand' if loose > 1 else ' stands'} on {base['name']} with no column below. Lay out that floor too, or check what is under {'them' if loose > 1 else 'it'}.")
    side = [j for j, x in enumerate(carry_edge) if not x]
    frame = {"dir": round(math.degrees(turn) % 180, 3), "oc": round(oc, 4), "name": name} if kind in ("wood", "plank", "truss") else None
    if frame and byface:                        # they run more than one way: the drawing gets each one
        frame["lines"] = [[round(a[0], 2), round(a[1], 2), round(b[0], 2), round(b[1], 2)] for a, b in joists[:LINES]]
    feet = sum(math.dist(a, b) for a, b in joists)
    report = {"family": kind, "name": name, "oc": round(oc, 4), "span": span, "reach": reach, "live": live, "dead": dead, "inside": bool(inside), "edge": edge, "carried": len(carry_edge) - len(side), "edges": len(carry_edge),
              "across": bool(across), "rows": [[t[0], t[1], round(t[2], 1), round(t[3], 1)] for t in tally.values()], "joists": len(joists), "feet": round(feet, 1), "longest": round(max((math.dist(a, b) for a, b in joists), default=0), 1),
              "beam": round(max((math.dist(a, b) for a, b, _, _ in parts), default=0), 1), "columns": n_post, "pads": n_pad, "lb": round(weight), "psf": round(weight / max(abs(G.area(poly)), 1), 2), "notes": list(dict.fromkeys(notes))}
    if roof:                                    # every piece goes up to the underside of the roof where it stands
        lift = lambda p, pl=None: (bimroof.at(pl, p) if pl else roof.under(tuple(p))) - top
        for x in add:
            if x["kind"] == "beam":
                pl = x.pop("_pl", None)
                za, zb = lift(x["a"], pl), lift(x["b"], pl)
                x["offset"] = round(x["offset"] + za, 4)
                if abs(zb - za) > .004:
                    x["tilt"] = round(zb - za, 4)
            elif x["kind"] == "column":
                x["height"] = round(x["height"] + lift(x["p"]), 4)
        for row in report["rows"]:               # pieces are longer on the slope than on the plan
            mine = [math.hypot(math.dist(x["a"], x["b"]), x.get("tilt", 0)) if x["kind"] == "beam" else x["height"] for x in add if x["kind"] in ("beam", "column") and (types.get(x["type"]) or T[x["type"]])["name"] == row[0]]
            if mine:
                row[2], row[3] = round(sum(mine), 1), round(max(mine), 1)
        report["notes"].append("Joists run down every side of the roof, with beams under the ridges, hips and valleys." + (" Around each dormer the joists end on beams that the joists beside it carry." if e.get("dormers") else "") if byface else
                               "Joists run down the two long slopes, with beams under the ridge and under each hip." if hip else "Joists run down the slope" + (", with a beam under the ridge." if ridge is not None else "."))
        if byface and frame:                    # joists that are not drawn as objects: say how long they are on the slope
            sl = [math.hypot(math.dist(a, b), bimroof.at(on_face[(a, b)], b) - bimroof.at(on_face[(a, b)], a)) for a, b in joists if (a, b) in on_face]
            report["feet"], report["longest"] = round(sum(sl), 1), round(max(sl, default=0), 1)
    if e["kind"] == "roof" and e.get("pts") and kind != "truss":
        report["notes"].append("The frame is level, under the lowest point of this roof. Its raised and lowered points are taken as slope built up on top, such as tapered insulation.")
    if kind == "truss":
        report["notes"].append("Trusses span from wall to wall." + (" A truss this long is a special order: check it with a truss maker, or let inside walls carry it." if report["longest"] > 60 else ""))
    for x in add:
        x["set"] = target
    return {"add": add, "drop": [x["id"] for x in m["els"] if x.get("set") == target], "types": [t for i, t in types.items() if i not in T], "frame": frame, "report": report}


def _faces(roof, ring, ring0, oc, span, reach, run, on_face, notes, holes=()):
    """Joists and beams for a roof of several sides (an L, T or U shape, or dormers). Every side gets joists down its own slope,
    a beam goes under each ridge, hip and valley, and across the joists wherever they would be longer than `span`. Around a
    dormer the cut joists end on beams that the joists beside it carry, so those get no columns. ring: where joists may end
    (inside the walls), ring0: the outline. holes: openings in the roof, which joists and beams stop at and get a beam round them
    that the joists beside carry. Where the roof is cut off flat the joists end on a beam round the cut. Beams go through run();
    answers the joists [(a, b)] and notes their planes in on_face."""
    key = lambda pl: tuple(round(x, 6) for x in pl)
    main = {key(pl) for pl in roof.planes}
    groups = {}
    for cell, pl in roof.faces:
        groups.setdefault(key(pl), [pl, []])[1].append(G.ccw(cell))

    def clear(a, b):
        """The pieces of the line from a to b that lie outside every opening."""
        bits = [(a, b)]
        for h in holes:
            bits = [x for p, q in bits for x in inside(p, q, h, False)]
        return bits

    def inside(a, b, R, want=True):
        """The pieces of the line from a to b that lie inside ring R, or outside it."""
        ts = {0.0, 1.0}
        for p, q in zip(R, [*R[1:], R[0]]):
            d = (b[0] - a[0]) * (q[1] - p[1]) - (b[1] - a[1]) * (q[0] - p[0])
            if abs(d) < 1e-12:
                continue
            t = ((p[0] - a[0]) * (q[1] - p[1]) - (p[1] - a[1]) * (q[0] - p[0])) / d
            s = ((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / d
            if 1e-9 < t < 1 - 1e-9 and -1e-9 <= s <= 1 + 1e-9:
                ts.add(t)
        ts = sorted(ts)
        mix = lambda k: (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        out = []
        for x, y in zip(ts, ts[1:]):
            if y - x > 1e-9 and G.inside(mix((x + y) / 2), R) == want:
                if out and abs(out[-1][1] - x) < 1e-9:
                    out[-1][1] = y
                else:
                    out.append([x, y])
        return [(mix(x), mix(y)) for x, y in out if (y - x) * math.dist(a, b) > .3]

    def clip(cell, o, d):
        """The stretch of the line o + t d that lies in a convex cell, as (t0, t1), or None."""
        t0, t1 = -1e9, 1e9
        for p, q in zip(cell, [*cell[1:], cell[0]]):
            n = (-(q[1] - p[1]), q[0] - p[0])
            den, num = n[0] * d[0] + n[1] * d[1], n[0] * (p[0] - o[0]) + n[1] * (p[1] - o[1])
            if abs(den) < 1e-12:
                if num > 1e-9:
                    return None
            elif den > 0:
                t0 = max(t0, num / den)
            else:
                t1 = min(t1, num / den)
        return (t0, t1) if t1 - t0 > 1e-6 else None

    def joined(iv):
        out = []
        for a, b in sorted(iv):
            if out and a - out[-1][1] < .02:
                out[-1][1] = max(out[-1][1], b)
            else:
                out.append([a, b])
        return out
    joists, purlins = [], []
    eave = min(roof.under(tuple(p)) for p in ring0)
    deep = max((max(p[0] * pl[0] + p[1] * pl[1] for c in cells for p in c) + pl[2] - eave) / math.hypot(pl[0], pl[1]) for k, (pl, cells) in groups.items() if k in main)
    step = deep / max(1, math.ceil(deep / span - .02))          # beams across the joists stand this far apart on plan, on every side alike, so they meet at the hips
    for k, (pl, cells) in groups.items():
        g = math.hypot(pl[0], pl[1])
        up, ac = (pl[0] / g, pl[1] / g), (-pl[1] / g, pl[0] / g)
        vs = [p[0] * ac[0] + p[1] * ac[1] for c in cells for p in c]
        n = max(1, round((max(vs) - min(vs)) / oc))
        mine = []
        for j in range(n):
            v = min(vs) + (j + .5) * (max(vs) - min(vs)) / n
            o = (ac[0] * v, ac[1] * v)
            for a, b in joined([t for c in cells for t in [clip(c, o, up)] if t]):
                for p, q in inside((o[0] + up[0] * a, o[1] + up[1] * a), (o[0] + up[0] * b, o[1] + up[1] * b), ring):
                    mine += [(x, y, v) for x, y in clear(p, q)]
        if not mine:
            continue
        U = lambda p: p[0] * up[0] + p[1] * up[1]
        lo, hi = min(U(p) for p, _, _ in mine), max(U(q) for _, q, _ in mine)
        sp = (max(vs) - min(vs)) / n
        long = lambda p, q: U(q) - U(p) > span * 1.02
        levels = []
        if any(long(p, q) for p, q, _ in mine):                      # too long: beams across them, as far as the long ones go
            if k in main:
                u0 = (eave - pl[2]) / g
                levels = [u0 + step * j for j in range(1, 200) if lo + 2 < u0 + step * j < hi - 2]
                n = (hi - lo) / step
            else:
                n = math.ceil((hi - lo) / span - .02)
                levels = [lo + (hi - lo) * j / n for j in range(1, n)]
            for u in levels:
                o = (up[0] * u, up[1] * u)
                need = joined([(v - sp * .75, v + sp * .75) for p, q, v in mine if long(p, q) and U(p) + NEAR < u < U(q) - NEAR])
                for a, b in [(max(a, x), min(b, y)) for a, b in joined([t for c in cells for t in [clip(c, o, ac)] if t]) for x, y in need if min(b, y) - max(a, x) > 1]:
                    for p, q in [x for y in inside((o[0] + ac[0] * a, o[1] + ac[1] * a), (o[0] + ac[0] * b, o[1] + ac[1] * b), ring0) for x in clear(*y)]:
                        if math.dist(p, q) > 1:
                            purlins.append((p, q, (hi - lo) / n, pl, k in main))
        for p, q, _ in mine:
            stops = [U(p), *[u for u in levels if long(p, q) and U(p) + NEAR < u < U(q) - NEAR], U(q)]
            for a, b in zip(stops, stops[1:]):
                if b - a > NEAR:
                    x, y = (p[0] + up[0] * (a - U(p)), p[1] + up[1] * (a - U(p))), (p[0] + up[0] * (b - U(p)), p[1] + up[1] * (b - U(p)))
                    joists.append((x, y))
                    on_face[(x, y)] = pl
    longest = max((math.dist(a, b) for a, b in joists), default=span)
    face_at = lambda p: next((pl for c, pl in roof.faces if G.inside(p, c)), None)
    # the lines where two sides meet, each found once however the faces are cut
    lines = {}
    for kind, p, q, _ in roof.lines():
        if kind not in ("ridge", "hip", "valley", "step", "top") or math.dist(p, q) < 1e-4:
            continue
        if kind == "top" and min(_to_seg(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), a, b) for a, b in zip(ring0, [*ring0[1:], ring0[0]])) < 1.5:
            continue                             # the high edge of a one-way slope is on its wall; only the edge of a cut-off top gets a beam
        if (p[0], p[1]) > (q[0], q[1]):
            p, q = q, p
        L = math.dist(p, q)
        d = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
        off = -p[0] * d[1] + p[1] * d[0]
        g = next((x for x in lines.values() if abs(x["d"][0] - d[0]) < 1e-4 and abs(x["d"][1] - d[1]) < 1e-4 and abs(x["off"] - off) < .02), None)
        if g is None:
            g = lines[len(lines)] = {"d": d, "off": off, "o": p, "iv": []}
        s = (p[0] - g["o"][0]) * d[0] + (p[1] - g["o"][1]) * d[1]
        g["iv"].append((s, s + L, kind))
    beams = []
    for g in lines.values():
        for a, b in joined([(x, y) for x, y, _ in g["iv"]]):
            kinds = {k for x, y, k in g["iv"] if x < b - .01 and y > a + .01}
            P = lambda s: (g["o"][0] + g["d"][0] * s, g["o"][1] + g["d"][1] * s)
            for p, q in [x for y in inside(P(a), P(b), ring0) for x in clear(*y)]:
                m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                by = [x for x in (face_at((m[0] - g["d"][1] * .05 * s, m[1] + g["d"][0] * .05 * s)) for s in (1, -1)) if x]
                if not by:
                    continue
                pl = min(by, key=lambda x: bimroof.at(x, m))                    # beside a dormer's wall the beam is in the roof below
                dormer = "step" in kinds or any(key(x) not in main for x in by)
                beams.append((p, q, longest if kinds == {"ridge"} else longest / 2, pl, not dormer))
    for h in holes:                              # a beam round each opening, in the side of the roof it lies in
        for a, b in zip(h, [*h[1:], h[0]]):
            L = math.dist(a, b)
            if L < .5:
                continue
            d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            got = sorted((t[0], t[1], pl) for c, pl in roof.faces for t in [clip(G.ccw(c), a, d)] if t and min(t[1], L) - max(t[0], 0) > .05)
            for t0, t1, pl in got:
                t0, t1 = max(t0, 0), min(t1, L)
                p, q = (a[0] + d[0] * t0, a[1] + d[1] * t0), (a[0] + d[0] * t1, a[1] + d[1] * t1)
                old = next((x for x in beams if x[3] == pl and not x[4] and math.dist(x[1], p) < .02 and abs((x[1][0] - x[0][0]) * d[1] - (x[1][1] - x[0][1]) * d[0]) < 1e-6), None)
                if old:                          # the same side of the roof goes on in the next cell
                    beams[beams.index(old)] = (old[0], q, old[2], pl, False)
                else:
                    beams.append((p, q, longest / 2, pl, False))
    beams = [x for x in beams if math.dist(x[0], x[1]) > .5]
    ends = [x for p, q, _, _, stands in beams + purlins if stands for x in (p, q)]
    for p, q, wide, pl, stands in beams + purlins:
        L = math.dist(p, q)
        marks = [math.dist(p, x) for x in ends if _to_seg(x, p, q) < .05 and 1 < math.dist(p, x) < L - 1]
        pts = [0.0, *sorted({round(x, 2) for x in marks}), L]
        cuts = [0.0]
        for a, b in zip(pts, pts[1:]):
            cuts += _split(a, b, reach)[1:]
        run(p, q, cuts, wide, pl, stands)
    if len(joists) > LINES:
        notes.append(f"This roof has more than {LINES:,} joists, so the drawing shows the first {LINES:,}.")
    return joists


def stack(els, levels, T):
    """Sizes laid-out columns for everything above them. Each column placed by lay() keeps the load of its own floor or roof
    ("load", lb). A column whose foot stands on the head of another passes its whole load down, with its own weight, and so on to
    the pad. Columns and pads only ever grow here. els: the model's objects, changed in place. Returns (types to add, how many
    columns grew, how many pads grew)."""
    lev = {l["id"]: l["elev"] for l in levels}
    cols = [e for e in els if e["kind"] == "column" and e.get("set") and e.get("load") and e.get("height") and e.get("level") in lev]
    foot = lambda e: lev[e["level"]] + float(e.get("offset") or 0)
    cols.sort(key=lambda e: -foot(e))
    rank = {"C-" + s[0].upper().replace("/", "-"): n for n, s in enumerate(POSTS)}
    total, types, grew, pads = {}, {}, 0, 0
    for e in cols:
        head = foot(e) + e["height"]
        above = [o for o in cols if o is not e and math.dist(o["p"], e["p"]) < 1.5 and -.5 < foot(o) - head < 4]      # a beam, a seat and a slab lie between them
        down = e["load"] + sum(total[id(o)] + (T.get(o["type"]) or types.get(o["type"]) or {}).get("plf", 20) * o["height"] for o in above)
        total[id(e)] = down
        if not above:
            continue
        s = post_size(down, e["height"]) or POSTS[-1]
        t = post_type(s)
        if rank[t["id"]] > rank.get(e["type"], -1):
            if t["id"] not in T:
                types[t["id"]] = t
            e["type"] = t["id"]
            grew += 1
        for f in els:
            if f["kind"] == "footing" and f.get("set") and f.get("p") and f["level"] == e["level"] and math.dist(f["p"], e["p"]) < 2:
                t = pad_type(down + 150 * 9 * 1.5)
                old = T.get(f["type"]) or types.get(f["type"]) or {}
                if t["w"] > old.get("w", 0) + .01:
                    if t["id"] not in T:
                        types[t["id"]] = t
                    f["type"] = t["id"]
                    pads += 1
    return list(types.values()), grew, pads


# ---------------------------------------------------------------- the printed framing plan
def on_level(m, R):
    """Whether a level has framing that was laid out, so it gets a framing plan of its own."""
    E = {e["id"]: e for e in m["els"]}
    return any(r["kind"] == "beam" and E[i].get("set") or r["kind"] in ("floor", "roof") and E[i].get("frame") for i, r in R)


def _along(pg, a, b, text, size, color, off, font="helv"):
    """Words along a line on the page, just off it and never upside down. Nothing when they do not fit."""
    import pymupdf
    L = math.dist(a, b)
    w = pymupdf.get_text_length(text, fontname=font, fontsize=size)
    if w > L * .92:
        return False
    if a[0] > b[0] + .01 or abs(a[0] - b[0]) <= .01 and a[1] < b[1]:
        a, b = b, a
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    mid = ((a[0] + b[0]) / 2 + u[1] * off, (a[1] + b[1]) / 2 - u[0] * off)
    at = pymupdf.Point(mid[0] - u[0] * w / 2, mid[1] - u[1] * w / 2)
    turn = pymupdf.Matrix(u[0], -u[1], u[1], u[0], 0, 0)
    pg.insert_text(at, text, fontsize=size, fontname=font, color=color, morph=(at, turn))
    return True


def _clear(poly, holes, u, lines):
    """The middle and half length of the longest arrow along u that keeps off the lines, near the middle of the floor."""
    x0, y0, x1, y1 = min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)
    n, best = (-u[1], u[0]), None
    lines = [*lines, *((a, b) for h in holes for a, b in zip(h, h[1:] + h[:1]))]
    for i in range(1, 16):
        for j in range(1, 16):
            c = (x0 + (x1 - x0) * i / 16, y0 + (y1 - y0) * j / 16)
            if not G.inside(c, poly) or any(G.inside(c, h) for h in holes):
                continue
            free = [9.0, 9.0]
            for a, b in lines:                  # where each line comes within a foot of the arrow
                (s0, t0), (s1, t1) = (((q[0] - c[0]) * u[0] + (q[1] - c[1]) * u[1], (q[0] - c[0]) * n[0] + (q[1] - c[1]) * n[1]) for q in (a, b))
                if min(t0, t1) > 1.5 or max(t0, t1) < -.8:
                    continue
                if min(s0, s1) < 0 < max(s0, s1):
                    free = [0, 0]
                elif max(s0, s1) <= 0:
                    free[0] = min(free[0], -max(s0, s1))
                else:
                    free[1] = min(free[1], min(s0, s1))
            h = min(free) - .5
            score = min(h, 6) - math.dist(c, ((x0 + x1) / 2, (y0 + y1) / 2)) / 50
            if h > .5 and (best is None or score > best[0]):
                best = (score, c, min(h, 8))
    return best[1:] if best else (((x0 + x1) / 2, (y0 + y1) / 2), 3.0)


def framing_page(B, C, doc, size, no, project, m, sol, T, lv, R):
    """The framing under one level: joists, beams with their sizes, the columns under them and the walls that carry it."""
    E = {e["id"]: e for e in m["els"]}
    here = [(i, r) for i, r in R if r["kind"] == "beam"]
    held = [(i, r) for i, r in R if r["kind"] in ("floor", "roof") and (E[i].get("frame") or any(E[j].get("set") == i for j, _ in here))]
    top = max(r["z"][0] for _, r in held) if held else lv["elev"]
    below = [(i, r) for i, r in sol["els"].items() if r["kind"] in ("wall", "column") and r.get("ph") != "demo" and r.get("plan") and r["z"][0] < top - 4 and r["z"][1] > top - 4]
    box = C._box([*held, *below] or here)
    pg, p, X, k, area = C._page(B, doc, size, f"{lv['name']} framing plan", no, project, box, "Gray walls and dark columns stand on the level below. Sizes are for an estimate: a structural engineer has to design the real frame.")
    sh = pg.new_shape()
    for _, r in held:
        for ring in (r["plan"]["poly"], *(r["plan"].get("holes") or [])):
            q = [X(a) for a in ring]
            sh.draw_polyline(q + q[:1])
            sh.finish(color=B.LINE, width=.6 * k)
    C._walls(sh, [x for x in below if x[1]["kind"] == "wall"], X, k, (.86, .88, .9))
    small = [(i, r) for i, r in here if T[r["type"]].get("web") or E[i].get("infill")]
    big = [x for x in here if x not in small]
    for rows, width, color in ((small, .7, (.36, .47, .56)), (big, 2.2, (.42, .24, .17))):
        for _, r in rows:
            a, b = r["plan"]["a"], r["plan"]["b"]
            L = math.dist(a, b)
            cut = min(.35, L / 8)               # a gap at each end shows where a piece stops
            u = ((b[0] - a[0]) / L * cut, (b[1] - a[1]) / L * cut)
            sh.draw_line(X((a[0] + u[0], a[1] + u[1])), X((b[0] - u[0], b[1] - u[1])))
            sh.finish(color=color, width=width * k)
    for _, r in below:
        if r["kind"] == "column":               # never so small that it is lost under the beam
            c, q = C.middle(r["plan"]["poly"]), [X(a) for a in r["plan"]["poly"]]
            h = max((max(a[0] for a in q) - min(a[0] for a in q)) / 2, 2.6 * k)
            o = X(c)
            sh.draw_rect((o[0] - h, o[1] - h, o[0] + h, o[1] + h))
            sh.finish(color=(.2, .25, .3), fill=(.2, .25, .3), width=.4 * k)
    sh.commit()
    fs = max(5.5 * k, min(7.5 * k, .9 * p))
    for i, r in big:
        t = T[r["type"]]["name"].replace("Steel beam ", "").replace(" beam, ", " ").removesuffix(" in")
        _along(pg, X(r["plan"]["a"]), X(r["plan"]["b"]), t, fs, B.INK, 2.4 * k, "hebo") or _along(pg, X(r["plan"]["a"]), X(r["plan"]["b"]), t, fs * .8, B.INK, 2.4 * k, "hebo") or _along(pg, X(r["plan"]["a"]), X(r["plan"]["b"]), t.split(" ")[0], fs * .8, B.INK, 2.4 * k, "hebo")
    groups = {}                                 # joists alike, side by side: one label
    for i, r in small:
        a, b = sorted((tuple(r["plan"]["a"]), tuple(r["plan"]["b"])))
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        groups.setdefault((r["type"], round(a[0] * u[0] + a[1] * u[1]), round(L)), []).append((-a[0] * u[1] + a[1] * u[0], a, b))
    for (ty, _, _), g in groups.items():
        g.sort()
        gap = min((y[0] - x[0] for x, y in zip(g, g[1:]) if y[0] - x[0] > .2), default=0)
        name = T[ty]["name"].replace("Open-web steel joist", "open-web joist" + ("s" if len(g) > 1 else "")).replace("Steel beam ", "")
        _, a, b = g[len(g) // 2]
        text = f"{len(g)} {name}" + (f", up to {B.feet(max(y[0] - x[0] for x, y in zip(g, g[1:])))} apart" if gap else "")
        _along(pg, X(a), X(b), text, fs, B.INK, 2 * k) or _along(pg, X(a), X(b), f"{len(g)} {name}", fs * .85, B.INK, 2 * k)
    for i, r in held:                           # joists that are inside the floor: which way they run
        f = E[i].get("frame")
        if not f:
            continue
        if f.get("lines"):                      # a roof of several sides: every joist, thin
            for x in f["lines"]:
                pg.draw_line(X(x[:2]), X(x[2:]), color=B.SOFT, width=.35 * k)
            c = [sum(p[j] for p in r["plan"]["poly"]) / len(r["plan"]["poly"]) for j in (0, 1)]
            B._text_mid(pg, (X(c)[0], X(c)[1] - 7 * k), f"{len(f['lines'])} {f['name'].lower()}, {B.feet(f['oc'])} apart, down each side", fs, B.INK)
            continue
        a = math.radians(f["dir"])
        c, h = _clear(r["plan"]["poly"], r["plan"].get("holes") or [], (math.cos(a), math.sin(a)), [(x["plan"]["a"], x["plan"]["b"]) for _, x in here] + [s for _, x in below for s in zip(x["plan"]["poly"], x["plan"]["poly"][1:] + x["plan"]["poly"][:1])])
        P, Q = X((c[0] - math.cos(a) * h, c[1] - math.sin(a) * h)), X((c[0] + math.cos(a) * h, c[1] + math.sin(a) * h))
        pg.draw_line(P, Q, color=B.INK, width=.9 * k)
        t = math.atan2(Q[1] - P[1], Q[0] - P[0])
        for q, s in ((P, 1), (Q, -1)):
            for w in (-.45, .45):
                pg.draw_line(q, (q[0] + math.cos(t + w) * 7 * k * s, q[1] + math.sin(t + w) * 7 * k * s), color=B.INK, width=.9 * k)
        _along(pg, P, Q, f"{f['name']}, {B.feet(f['oc'])} apart", fs, B.INK, 3 * k) or B._text_mid(pg, ((P[0] + Q[0]) / 2, (P[1] + Q[1]) / 2 - 7 * k), f"{f['name']}, {B.feet(f['oc'])} apart", fs, B.INK)
    B._bar(pg, area, p, k)
