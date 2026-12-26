"""Sprinklers for a house or a townhouse: a head in every room that needs one, the plastic pipe from the water service to each
of them, the valves beside the water heater, and the sheets that show them.

Everything is an object in the building model, so the sheets and the estimate hold the same counts. Heads are placed for the
fewest that reach the whole floor of a room, clear of lights, fans, air outlets and boxed ducts. It is a first layout by rule: a
licensed fire protection designer picks the listed head, tests the water supply and works out the pipe sizes.

Lengths are feet."""
import math

import bim
import bimmep
import drawclear
import drawfire
import drawgen

G = bim.G
_t = drawgen._t
SYS = drawfire.SYS
HEAD, PIPE, VALVES, DRY = "I-HEAD-R", "P-SPR-CPVC", "DG-SPVALVE", "DG-DRYHEAD"
SIDES = (16, 18)        # the square a home head reaches, small one first; 20 where nothing else does
APART = 8.0             # home heads stand at least this far apart in one room
DENSE = .05             # gallons a minute for each SF of that square, the least a home head gives
SMALL_BATH, SMALL_CLOSET, NARROW = 55, 24, 3.05       # SF, SF and feet: up to here no head is needed
CEIL = 9.0
ATTIC, JOISTS, UNDER = .45, 9.62, -.34                 # where the pipe runs: over the top ceiling, in the second floor, in the floor over a basement
BLOCKS = {"DG-LIGHT": 3.0, "DG-FAN": 3.0, "DG-REG": 2.5, "I-DIFF": 2.5, "DG-RET": 1.8, "DG-SMOKE": 1.2, "DG-SMCO": 1.2}      # feet kept clear where there is room


def types(k, area):
    return [_t(VALVES, "item", "Home sprinkler valves, with the test, the design and the permit", "#A3211B", [["PL-VALVE", "count", 1], ["PL-CHECK", "count", 1], ["FP-ITC", "count", 1], ["FP-TEST", "count", 1], ["FP-DESIGN", "count", round(area)]], w=.7, d=.4, h=1.6, z=3.2, sys=SYS),
            _t(DRY, "item", "Dry sprinkler head over the attic furnace", "#D0342C", [["FP-DRYPEND", "count", 1]], w=.3, d=.3, h=.3, z=11, sys=SYS)]


# ---------------------------------------------------------------- which rooms, and where in them
def spared(name, sf, side):
    """Why a room needs no head, or None."""
    n = name.lower()
    if "garage" in n:
        return "Garage"
    if "bath" in n and sf <= SMALL_BATH + .5:
        return f"Bath of {SMALL_BATH} SF or less"
    if n.startswith(("closet", "linen", "pantry")) and sf <= SMALL_CLOSET + .5 and side <= NARROW:
        return f"Closet of {SMALL_CLOSET} SF or less, 3 ft deep or less"
    return None


def _side(poly):
    """The narrow side of a room, by its largest part."""
    x0, y0, x1, y1 = max(drawfire.rects(poly), key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    return min(x1 - x0, y1 - y0)


def _box(P):
    return min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)


def _sees(a, b, edges):
    """Whether nothing of the room's outline stands between two points."""
    for p, q in edges:
        d1 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        d2 = (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])
        if d1 * d2 < 0:
            e1 = (q[0] - p[0]) * (a[1] - p[1]) - (q[1] - p[1]) * (a[0] - p[0])
            e2 = (q[0] - p[0]) * (b[1] - p[1]) - (q[1] - p[1]) * (b[0] - p[0])
            if e1 * e2 < 0:
                return False
    return True


def _edge(p, poly):
    """How far a point stands from the walls of its room."""
    d = 99.0
    for a, b in zip(poly, poly[1:] + poly[:1]):
        L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1
        t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
        d = min(d, math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))))
    return d


def reached(p, q, side, poly, edges):
    return abs(p[0] - q[0]) <= side / 2 + .01 and abs(p[1] - q[1]) <= side / 2 + .01 and (len(poly) == 4 or _sees(p, q, edges))


def floor_points(poly, holes, step=1.0):
    """Points over the floor of a room, a little in from the walls, without the open stairwell."""
    x0, y0, x1, y1 = _box(poly)
    nx, ny = max(2, math.ceil((x1 - x0 - .06) / step) + 1), max(2, math.ceil((y1 - y0 - .06) / step) + 1)
    P = [(x0 + .03 + (x1 - x0 - .06) * i / (nx - 1), y0 + .03 + (y1 - y0 - .06) * j / (ny - 1)) for i in range(nx) for j in range(ny)]
    return [p for p in P if G.inside(p, poly) and not any(h[0] < p[0] < h[2] and h[1] < p[1] < h[3] for h in holes)]


def choose(poly, holes, soft, hard, others=()):
    """The fewest heads that reach the whole floor of a room: ([point], side of the square each reaches). soft: (x, y, feet kept
    clear where there is room). hard: rectangles where no head can stand. others: heads seen through a wide opening."""
    F = floor_points(poly, holes)
    if not F:
        return [], SIDES[0]
    x0, y0, x1, y1 = _box(poly)
    edges = list(zip(poly, poly[1:] + poly[:1]))
    small = (x1 - x0) * (y1 - y0) < 260
    n = lambda a, b: max(2, round((b - a - 1) * (2 if small else 1)) + 1)
    grid = lambda a, b: [(a + b) / 2] if b - a < 1.6 else sorted({round(a + .5 + (b - a - 1) * i / (n(a, b) - 1), 3) for i in range(n(a, b))} | {round((a + b) / 2, 3)})
    C = [(x, y) for x in grid(x0, x1) for y in grid(y0, y1) if G.inside((x, y), poly) and not any(h[0] - .5 < x < h[2] + .5 and h[1] - .5 < y < h[3] + .5 for h in (*holes, *hard))]
    C = [p for p in C if _edge(p, poly) > min(.45, _side(poly) / 2 - .05)]
    if not C:
        return [], SIDES[0]
    room = {}                                                         # what each place reaches, worked out once

    def reach(p, side):
        if (p, side) not in room:
            if side == 20:
                room[p, side] = sum(1 << j for j, q in enumerate(F) if reached(p, q, side, poly, edges))
            else:
                room[p, side] = reach(p, 20) & sum(1 << j for j, q in enumerate(F) if abs(p[0] - q[0]) <= side / 2 + .01 and abs(p[1] - q[1]) <= side / 2 + .01)
        return room[p, side]

    def at(ease, side, least, most):
        D = [p for p in C if (ease < .7 or _edge(p, poly) > min(1.4, _side(poly) / 2 - .3)) and all(math.dist(p, s) >= r * ease for *s, r in soft) and all(math.dist(p, q) >= APART * min(1, ease + .25) for q in others)]
        return _fewest(D, F, [reach(p, side) for p in D], poly, least, most)
    for near, sides in ((.5, SIDES), (.3, SIDES), (.5, (20,)), (.3, (20,))):      # how few it takes a little closer to the lights, then as far from them as that many can stand
        best = None
        for side in sides[::-1]:
            got = at(near, side, 1, len(best[0]) if best else 6)
            if got:
                best = (got, side)
        if best:
            for ease in (1, .75):
                for side in sides:
                    got = at(ease, side, len(best[0]), len(best[0]))
                    if got:
                        return got, side
            return best
    left, out = list(F), []                                           # a room of an odd shape: one after the other, as much floor as each can take
    while left and len(out) < 9:
        D = [p for p in C if all(math.dist(p, q) >= APART for q in out)]
        c = max(D, key=lambda p: sum(reached(p, q, SIDES[1], poly, edges) for q in left), default=None)
        rest = [q for q in left if c is None or not reached(c, q, SIDES[1], poly, edges)]
        if len(rest) == len(left):
            break
        left = rest
        out.append(c)
    return out, SIDES[1]


def _fewest(C, F, M, poly, least, most):
    """The fewest of the places C that reach every point of F, and of those the ones that sit most evenly over the floor. M: the
    points each place reaches, as bits."""
    if not C:
        return None
    full = (1 << len(F)) - 1
    alls = 0
    for v in M:
        alls |= v
    if alls != full:
        return None
    by = [[i for i, v in enumerate(M) if v >> j & 1] for j in range(len(F))]
    order = sorted(range(len(F)), key=lambda j: len(by[j]))           # the hard corners first
    size = max(bin(v).count("1") for v in M)                        # the most points one place reaches
    for n in range(max(least, math.ceil(len(F) / size)), most + 1):
        found, turns = [], [0]

        def add(have, left):
            turns[0] += 1
            if not left:
                found.append(tuple(have))
                return
            if len(have) == n or bin(left).count("1") > (n - len(have)) * size or turns[0] > 6000 or len(found) > 600:
                return
            j = next(j for j in order if left >> j & 1)
            for i in sorted(by[j], key=lambda i: -bin(M[i] & left).count("1")):
                if all(math.dist(C[i], C[h]) >= APART for h in have):
                    add(have + [i], left & ~M[i])
        add([], full)
        if found:
            step = max(1, len(F) // 90)
            even = lambda H: sum(min(math.dist(C[i], q) for i in H) ** 2 for q in F[::step]) + .02 * step * sum(_edge(C[i], poly) < 1.5 for i in H)
            return [C[i] for i in min(found, key=even)]
    return None


def _hangs(k, level):
    """What is in or under the ceilings of a floor: (soft circles, hard rectangles)."""
    soft, hard = [], []
    for e in k.items(level):
        if e["type"] in BLOCKS and float(e["z"] if e.get("z") is not None else k.T[e["type"]].get("z") or 0) > 6.5:
            soft.append((*e["p"], BLOCKS[e["type"]]))
        elif k.T[e["type"]].get("kind") == "item" and any(w in k.T[e["type"]]["name"].lower() for w in ("range", "furnace", "water heater", "air handler", "heat pump")):
            soft.append((*e["p"], 2.6))                               # a head beside something hot opens too soon, and a tall cabinet blocks it
    if level == k.below:
        around = lambda a, b, w: hard.append((min(a[0], b[0]) - w, min(a[1], b[1]) - w, max(a[0], b[0]) + w, max(a[1], b[1]) + w))
        for e in k.c["els"]:
            if e.get("type") == "DG-SOFFIT":
                w = max(abs(q[0]) for q in e["prof"])
                for a, b in zip(e["path"], e["path"][1:]):
                    around(a, b, w + .1)
            elif e["kind"] == "duct" and not k.T[e["type"]].get("flex"):
                w = bimmep.part(e, k.T[e["type"]])["w"] / 2
                H = [k.z[e["level"]] + h for h in bimmep.heights(e)]
                for a, b, x, y in zip(e["path"], e["path"][1:], H, H[1:]):
                    if min(x, y) < -.9 and math.dist(a, b) > .5:
                        around(a, b, w)
            elif e["kind"] == "beam" and e["level"] == k.main[0]:
                around(e["a"], e["b"], .3)
    return soft, hard


def place(k):
    """The heads of every room of the home: [{p, level, z (of the head, over its floor), side, wall}]."""
    out = []
    E = {e["id"]: e for e in k.c["els"]}
    wells = {}                                                        # open stairwells over each floor
    for j, l in enumerate(k.lv[:-1]):
        up = k.lv[j + 1]["id"]
        wells[l["id"]] = [_box(h) for e in k.c["els"] if e["kind"] == "floor" and e["level"] == up for h in e.get("holes") or []]
    wide = {o for o in E if E[o]["kind"] == "door" and k.T[E[o]["type"]].get("leaf") == 0 and float(E[o].get("w") or k.T[E[o]["type"]]["w"]) >= 5}
    S = [s for s in k.sol["spaces"] if s["room"] and s["level"] in ([k.below] if k.below else []) + k.main]
    near = {}
    for s in sorted(S, key=lambda s: -s["area"]):
        r, poly = E[s["room"]], [tuple(p) for p in s["poly"]]
        nm = r.get("name") or "Room"
        if spared(nm, s["area"], _side(poly)):
            continue
        high = float(r.get("height") or CEIL)
        soft, hard = _hangs(k, s["level"])
        low = [e for e in k.items(s["level"]) if e["type"] == "DG-LIGHT" and (e.get("z") or 9) < 7 and G.inside(e["p"], poly)]
        P, side = ([], SIDES[0]) if low else choose(poly, wells[s["level"]], [q for q in soft if _box(poly)[0] - 1 < q[0] < _box(poly)[2] + 1 and _box(poly)[1] - 1 < q[1] < _box(poly)[3] + 1], hard,
                                                    [p for o in s["open"] if o in wide for p in near.get(o, [])])
        for p in P:
            out.append({"p": p, "level": s["level"], "z": high - .3, "side": side, "wall": False, "room": nm})
        if not P:                                                     # under a stair or over one: a head in the wall
            p = _in_wall(k, s, poly, wells[s["level"]])
            if p:
                out.append({"p": p[0], "at": p[1], "level": s["level"], "z": 7.5 if p[2] else 6.0 if low else high - .9, "side": SIDES[0], "wall": True, "room": nm})
                P = [p[0]]
        for o in s["open"]:
            if o in wide:
                near.setdefault(o, []).extend(P)
    return out


def _in_wall(k, s, poly, wells):
    """A place on an inside wall of a small room, beside its doors or over one, whose pipe can come down without crossing the open
    stairwell: (the head, the pipe in the wall, whether it is over a door)."""
    x0, y0, x1, y1 = _box(poly)
    mid = ((x0 + x1) / 2, (y0 + y1) / 2)
    gaps = k.openings(s["level"])
    high = float(k.E[s["room"]].get("height") or CEIL)
    best = None
    for a, b in zip(poly, poly[1:] + poly[:1]):
        n = math.dist(a, b)
        if n < 2:
            continue
        u = ((b[0] - a[0]) / n, (b[1] - a[1]) / n)
        v = next((v for v in ((-u[1], u[0]), (u[1], -u[0])) if G.inside((a[0] + u[0] * n / 2 + v[0] * .1, a[1] + u[1] * n / 2 + v[1] * .1), poly)), None)
        if not v:
            continue
        for j in range(1, 24):
            q = (a[0] + u[0] * n * j / 24, a[1] + u[1] * n * j / 24)
            back = (q[0] - v[0] * .2, q[1] - v[1] * .2)
            wall = next((e for e in k.c["els"] if e["kind"] == "wall" and e["level"] == s["level"] and G.inside(back, k.sol["els"][e["id"]]["plan"]["poly"])), None)
            g = next((g for g in gaps if math.dist(q, g["c"]) < g["w"] / 2 + .5), None)
            over = bool(g) and math.dist(q, g["c"]) < g["w"] / 2 - .3 and high >= 8.5
            if not wall or g and not over:
                continue
            cold = k.T[wall["type"]].get("ext") or min(back[0] - k.box[0], k.box[2] - back[0], back[1] - k.box[1], k.box[3] - back[1]) < 1.2      # an outside wall, or the furring on one
            rank = 5 * bool(cold) + 50 * (wall["type"] == "DG-PARTY") + 20 * any(h[0] + .1 < back[0] < h[2] - .1 and h[1] + .1 < back[1] < h[3] - .1 for h in wells) + math.dist(q, mid) + .17 * abs(j - 12) + over
            if best is None or rank < best[0]:
                best = (rank, (q[0] + v[0] * .16, q[1] + v[1] * .16), back, over)
    return best and best[1:]


# ---------------------------------------------------------------- the valves and the pipe
def add(k):
    """Heads, valves and pipe, as objects in the model."""
    k.again()
    rooms = [s for s in k.sol["spaces"] if s["room"]]
    area = sum(s["area"] for s in rooms if "arage" not in (k.E[s["room"]].get("name") or ""))
    k.m["types"] += types(k, area)
    H = place(k)
    shut = next((e for e in k.items() if e["type"] == "DG-SHUT"), None)
    if not H or not shut:
        return
    lo, top, hz = k.main[0], k.main[-1], shut["level"]
    plate = k.z[k.lv[-1]["id"]] - k.z[top]
    S = _valves(k, shut, hz)
    k.item(VALVES, hz, S)
    a, b = ([round(v, 3) for v in q] for q in (shut["p"], S))         # from the water shutoff to the bottom of the valves
    turn = [[a[0], b[1]]] if min(abs(a[0] - b[0]), abs(a[1] - b[1])) > .06 else []
    k.add("pipe", PIPE, level=hz, size="1 in", path=[a, *turn, b, b], zs=[2.8] * (2 + len(turn)) + [3.2], z=2.8, shut=[[*b, 3.2]])
    from_ = {}                                                        # which run of pipe feeds a head: under the first floor, in the second, or over the top ceiling
    for h in H:
        k.item(HEAD, h["level"], h["p"], z=round(h["z"], 3), cover=h["side"] ** 2, **({"mark": "Wall"} if h["wall"] else {}))
        zone = "under" if h["level"] == k.below else "attic" if h["level"] == top else "floor"
        tip = h["z"] + (.15 if h["wall"] else .3)
        from_.setdefault(zone, (h["level"], []))[1].append({"p": h.get("at") or h["p"], "z": round(tip, 3), "load": 1, "least": 0, "head": h["p"] if h["wall"] else None})
    ah = next((e for e in k.items(top) if e["type"] == "DG-AHA"), None) if getattr(k, "gas", False) else None
    if ah:                                                            # what burns gas in the attic has a head over it; its barrel comes up from the warm side
        d = k.T["DG-AHA"]["d"]
        spots = [k.back(ah, 0, .7), k.back(ah, 0, -d - .7), (ah["p"][0] + 2.9, ah["p"][1]), (ah["p"][0] - 2.9, ah["p"][1])]
        q = max(spots, key=lambda p: min(k.roof(p) - k.z[top] - plate, 5.2) - (3 if not any(G.inside(p, s["poly"]) for s in rooms if s["level"] == top) else 0))
        z = round(min(k.roof(q) - k.z[top] - .7, plate + 4.6), 3)
        k.item(DRY, top, q, z=z)
        from_.setdefault("attic", (top, []))[1].append({"p": q, "z": None, "load": 1, "least": 0, "head": None})
    k.again(False)
    plane = {"under": UNDER + k.z[lo] - (k.z[k.below] if k.below else 0), "floor": JOISTS, "attic": plate + ATTIC}
    one = lambda n: "1 in"
    came, at = 4.8 + k.z[hz], S                                       # the top of the valves, and where they stand
    zones = [z for z in ("under", "floor", "attic") if z in from_]
    for n, zone in enumerate(zones):
        lv, T = from_[zone]
        z = plane[zone]
        start = at
        if n:                                                         # up in a wall to the next run
            crossed = [lo] if zone == "floor" else [top] if zones[n - 1] == "floor" else k.main
            c = (sum(t["p"][0] for t in T) / len(T), sum(t["p"][1] for t in T) / len(T))
            start = _riser(k, c, crossed)
        T = list(T)
        if n + 1 < len(zones):                                        # and on to the riser of the run above
            above = from_[zones[n + 1]][1]
            crossed = [lo] if zones[n + 1] == "floor" else [top] if zone == "floor" else k.main
            c = (sum(t["p"][0] for t in above) / len(above), sum(t["p"][1] for t in above) / len(above))
            T.append({"p": _riser(k, c, crossed), "z": None, "load": len(above), "least": 0})
        avoid = {"under": lambda: k.avoid(lo, lo), "floor": lambda: k.avoid(top, top), "attic": list}[zone]()
        k.lay(PIPE, lv, start, round(z, 3), round(came - k.z[lv], 3), T, one, avoid=avoid)
        for t in T:                                                   # a head in a wall: the short nipple through the board
            if t.get("head"):
                k.add("pipe", PIPE, level=lv, size="1 in", path=[[round(v, 3) for v in p] for p in (t["p"], t["head"])], zs=[t["z"], t["z"]], z=t["z"], shut=[[*(round(v, 3) for v in t["head"]), t["z"]]])
        came = z + k.z[lv]
    k.again(False)
    k.left = drawclear.settle(k)


def _valves(k, shut, level):
    """Beside the water shutoff, on the side away from the heater and inside the room."""
    home = next((s["poly"] for s in k.sol["spaces"] if s["level"] == level and G.inside(shut["p"], s["poly"])), None)
    busy = [e for e in k.items(level) if e is not shut and e["type"] != "DG-SHUT" and float(e["z"] if e.get("z") is not None else k.T[e["type"]].get("z") or 0) < 6]
    best = None
    for r in (.8, 1.1, 1.5, 2.0, 2.6):
        for j in range(16):
            p = (shut["p"][0] + r * math.cos(j * math.pi / 8), shut["p"][1] + r * math.sin(j * math.pi / 8))
            if home and (not G.inside(p, home) or _edge(p, home) < .3):
                continue
            hit = sum(math.dist(p, e["p"]) < max(k.T[e["type"]].get("w") or 1, k.T[e["type"]].get("d") or 1) / 2 + .45 for e in busy)
            rank = 10 * hit + r + (.6 * _edge(p, home) if home else 0)
            if best is None or rank < best[0]:
                best = (rank, p)
    return best[1] if best else (shut["p"][0] + .8, shut["p"][1])


def _riser(k, c, levels):
    """A place in a wall that stands on these floors, off the other pipes that go up in one."""
    key = (round(c[0], 2), round(c[1], 2), tuple(levels))
    keep = k.__dict__.setdefault("fire_up", {})
    if key not in keep:
        up = [e["path"][0] for e in k.c["els"] if e["kind"] in ("pipe", "duct") and any(math.dist(a, b) < .05 for a, b in zip(e["path"], e["path"][1:]))]
        wells = k.avoid(k.main[-1], k.main[-1]) if len(k.main) > 1 else []
        tries = [k.through((c[0] + dx, c[1] + dy), levels, wells) for dx, dy in ((0, 0), (1.5, 0), (-1.5, 0), (0, 1.5), (0, -1.5), (3, 3), (-3, 3), (3, -3), (-3, -3), (5, 0), (-5, 0))]
        keep[key] = min(tries, key=lambda q: (sum(math.dist(q, u) < .6 for u in up), math.dist(q, c)))
    return keep[key]


# ---------------------------------------------------------------- what is on it, for the checks and the sheets
def has(m):
    return any(e.get("type") == HEAD and e.get("kind") == "item" for e in m["els"]) and any(e.get("type") == VALVES for e in m["els"])


def table(m, sol):
    """One row for each room of the home: {name, number, level, sf, heads, wall, side, flow, why, bare (SF out of reach), near}."""
    E = {e["id"]: e for e in m["els"]}
    lv = sorted(m["levels"], key=lambda l: l["elev"])
    H = [e for e in m["els"] if e.get("type") == HEAD]
    out = []
    for s in sol["spaces"]:
        if not s["room"]:
            continue
        r, poly = E[s["room"]], [tuple(p) for p in s["poly"]]
        edges = list(zip(poly, poly[1:] + poly[:1]))
        mine = [e for e in H if e["level"] == s["level"] and G.inside(e["p"], poly)]
        j = next(j for j, l in enumerate(lv) if l["id"] == s["level"])
        holes = [_box(h) for e in m["els"] if j + 1 < len(lv) and e["kind"] == "floor" and e["level"] == lv[j + 1]["id"] for h in e.get("holes") or []]
        F = floor_points(poly, holes)
        side = max((math.sqrt(e["cover"]) for e in mine), default=0)
        wall = sum(e.get("mark") == "Wall" for e in mine)
        dry = [q for q in F if not any(e.get("mark") == "Wall" and math.dist(e["p"], q) < SIDES[0] or reached(e["p"], q, math.sqrt(e["cover"]), poly, edges) for e in mine)]
        near = min((math.dist(a["p"], b["p"]) for i, a in enumerate(mine) for b in mine[:i]), default=99)
        out.append({"id": s["room"], "name": r.get("name") or "Room", "number": r.get("number") or "", "level": s["level"], "sf": s["area"], "heads": len(mine), "wall": wall, "side": side, "flow": side * side * DENSE,
                    "why": None if mine else spared(r.get("name") or "", s["area"], _side(poly)), "bare": s["area"] * len(dry) / len(F) if F and mine else 0, "near": near})
    return out


def checks(m, sol):
    if not has(m):
        return []
    R = table(m, sol)
    out = []
    lost = [r["name"] for r in R if not r["heads"] and not r["why"]]
    out.append([not lost, f"Every room that needs a sprinkler head has one; {sum(bool(r['why']) for r in R)} small baths, closets and garages need none." if not lost else f"No sprinkler head in {', '.join(lost)}."])
    for r in R:
        if r["bare"] > .02 * r["sf"] + 1:
            out.append([False, f"{r['name']}: about {r['bare']:.0f} SF of the floor is out of reach of its sprinkler heads."])
        if r["near"] < APART - .02:
            out.append([False, f"{r['name']}: two sprinkler heads are {r['near']:.1f} ft apart, closer than {APART:.0f} ft."])
    if len(out) == 1:
        out.append([True, f"Sprinkler heads stand at least {APART:.0f} ft apart, and each reaches a square of {max((r['side'] for r in R), default=16):.0f} ft at most."])
    return out


def count(m):
    """What the set shows: {heads, dry, feet}."""
    c = bim.clean(m)
    sol = bim.solve(c, geometry=False)
    return {"heads": sum(e.get("type") == HEAD for e in c["els"]), "dry": sum(e.get("type") == DRY for e in c["els"]), "feet": sum(r["q"]["length"] for r in sol["els"].values() if r["type"] == PIPE)}


# ---------------------------------------------------------------- the sheets
RED = drawfire.RED
MINE = drawfire.MINE
ROUGH = "Laid out by rule for a first estimate. A licensed fire protection designer picks the listed head, tests the water, does the hydraulic calculation, sizes the pipe and gets the permit."


def shown(B):
    return any(r["type"] == VALVES for r in B.R.values())


def on(B, l):
    """The pipes a floor's sheet shows."""
    return [(e, r) for e, r in drawfire.pipes(B) if e["level"] == l["id"]]


def has_plan(B, l):
    return bool(on(B, l)) or any(r["type"] == HEAD for _, r in B.on(l))


def _cold(B, l):
    """Whether the valves of this floor stand in a garage."""
    P = [B.E[i]["p"] for i, r in B.on(l) if r["type"] == VALVES]
    return bool(P) and any("arage" in (B.E[s["room"]].get("name") or "") and G.inside(P[0], s["poly"]) for s in B.sol["spaces"] if s["room"] and s["level"] == l["id"])


def _mark(sh, c, k, t):
    """A sprinkler device as a square with a letter."""
    import drawsheets as D
    sh.rect(c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k, "heavy", RED, fill=D.WHITE)
    sh.text(*c, t, 7, True, anchor="m", color=RED, take=False)


def _wall_head(sh, c, k):
    sh.path([(c[0] - 4.6 * k, c[1] + 3 * k), (c[0] + 4.6 * k, c[1] + 3 * k), (c[0], c[1] - 4.6 * k)], "medium", RED, fill=(1, 1, 1), close=True)


def _side_of(e):
    return round(math.sqrt(e["cover"]))


def plan(sh, B, S, info, l):
    """One floor: its heads, and the pipe over its ceiling that feeds them."""
    import drawsheets as D
    import fitsheets
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    past = D.stoops(B, l)
    X, label = D.plan_box(sh, B, nw, D.pads(B, l, (3, 3 + past.get("bottom", 0), 3, 3 + past.get("top", 0))), most=S["plan_scale"])
    D.shell(sh, X, B, l, walls="gray", items=False, tags=False)
    H = [(B.E[i], r) for i, r in B.on(l) if r["type"] == HEAD]
    for i, r in B.on(l):                                              # lights, fans and air outlets, pale
        if r["type"] in BLOCKS and float(B.E[i]["z"] if B.E[i].get("z") is not None else B.T[r["type"]].get("z") or 0) > 6.5:
            c = X(B.E[i]["p"])
            if "LIGHT" in r["type"] or "SM" in r["type"]:
                sh.circle(c, 4 * k, "thin", D.LIGHT)
            else:
                sh.rect(c[0] - 4 * k, c[1] - 4 * k, c[0] + 4 * k, c[1] + 4 * k, "thin", D.LIGHT)
    marks = []
    for e, r in on(B, l):
        P = [X(p) for p in e["path"]]
        flat = [P[0]] + [b for a, b in zip(P, P[1:]) if math.dist(a, b) > .5]
        z = e.get("zs") or [e["z"]] * len(P)
        if len(flat) > 1:
            sh.path(flat, "heavy", RED)
            for a, b in zip(flat, flat[1:]):
                m = max(1, int(math.dist(a, b) / (9 * k)))
                sh.taken += [(p[0] - 1.5 * k, p[1] - 1.5 * k, p[0] + 1.5 * k, p[1] + 1.5 * k) for p in ((a[0] + (b[0] - a[0]) * j / m, a[1] + (b[1] - a[1]) * j / m) for j in range(m + 1))]
        if max(z) - min(z) > 4 and min(z) < 1 and not any(math.dist(e["path"][-1], h["p"]) < .6 for h, _ in H):      # a riser that comes up here
            marks.append((P[0], "From below"))
    for c, t in marks:
        sh.circle(c, 4 * k, "medium", RED, fill=D.WHITE)
        sh.taken.append((c[0] - 5 * k, c[1] - 5 * k, c[0] + 5 * k, c[1] + 5 * k))
    gone = [e for e, _ in drawfire.pipes(B) if e["level"] != l["id"] and max(e.get("zs") or [e["z"]]) - min(e.get("zs") or [e["z"]]) > 4]
    lev = {q["id"]: q["elev"] for q in B.m["levels"]}
    for e in gone:                                                    # a riser that starts here and is counted on the floor above
        if abs(min(e.get("zs") or [e["z"]]) + lev[e["level"]] - lev[l["id"]] - 9) < 1.7:
            c = X(e["path"][0])
            if not any(math.dist(c, q) < 6 * k for q, _ in marks):
                sh.circle(c, 4 * k, "medium", RED, fill=D.WHITE)
                marks.append((c, "Up"))
                sh.taken.append((c[0] - 5 * k, c[1] - 5 * k, c[0] + 5 * k, c[1] + 5 * k))
    for e, r in H:
        c = X(e["p"])
        (_wall_head if e.get("mark") == "Wall" else drawfire.symbol)(sh, c, k)
        sh.taken.append((c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k))
    for i, r in B.on(l):
        if r["type"] in (VALVES, DRY):
            c = X(B.E[i]["p"])
            _mark(sh, c, k, "V" if r["type"] == VALVES else "D")
            sh.taken.append((c[0] - 7 * k, c[1] - 7 * k, c[0] + 7 * k, c[1] + 7 * k))
            t = "Sprinkler valves" if r["type"] == VALVES else "Dry head over the attic furnace"
            w = sh.len(t, 7, True) / 2
            way = (-1, 1) if B.E[i]["p"][0] > (B.box[0] + B.box[2]) / 2 else (1, -1)
            sh.put([(c[0] + d * (w + 9 * k), c[1] + v * k) for v in (0, -10, 10, 20, -20) for d in way] + [(c[0], c[1] + v * k) for v in (-13, 13, -24, 24)], t, 7, bold=True, color=RED, box=True)
    for c, t in marks:
        sh.put([(c[0] + dx * (6 * k + sh.len(t, 7) / 2), c[1] + dy * k) for dy in (-7, 7, 0) for dx in (1, -1)], t, 7, color=RED)
    D.room_names(sh, X, B, l, area=False, clg=False, color=D.MID)
    for e, r in H:                                                    # how far a head has to reach
        c, t = X(e["p"]), f"{_side_of(e)}"
        sh.put([(c[0] + dx * 11 * k, c[1] + dy * k) for dy in (-7, 7, 0) for dx in (1, -1)], t, 7, bold=True, color=RED)
    title = f"{l['name']} sprinkler plan" if len(B.floors) > 1 else "Sprinkler plan"
    fitsheets._foot(sh, X, title, label)
    nx = x1 - nw + 18 * k
    y = fitsheets._head(sh, nx, y0, x1, "Legend and counts")
    wall = sum(e.get("mark") == "Wall" for e, _ in H)
    dry = sum(r["type"] == DRY for _, r in B.on(l))
    rows = [(lambda c: drawfire.symbol(sh, c, k), "Home sprinkler head in the ceiling", len(H) - wall), (lambda c: _wall_head(sh, c, k), "Home sprinkler head in a wall", wall), (lambda c: _mark(sh, c, k, "D"), "Dry head in the attic", dry),
            (lambda c: _mark(sh, c, k, "V"), "Shutoff, check valve, test and drain", sum(r["type"] == VALVES for _, r in B.on(l))),
            (lambda c: sh.line((c[0] - 14 * k, c[1]), (c[0] + 14 * k, c[1]), "heavy", RED), "Plastic (CPVC) sprinkler pipe, 1 in", f"{sum(r['q']['length'] for _, r in on(B, l)):,.0f} ft"), (lambda c: sh.circle(c, 4 * k, "medium", RED, fill=D.WHITE), "Pipe that passes to the next floor", len(marks))]
    for draw, t, n in rows:
        if n in (0, "0 ft"):
            continue
        draw((nx + 14 * k, y))
        ye = sh.para(nx + 36 * k, y - S["note"] * k * .5, t, x1 - nx - 96 * k)
        sh.text(x1, y, str(n), bold=True, anchor="r")
        y = max(y + 22 * k, ye + 9 * k)
    y = sh.para(nx, y, "The number beside a head is the side, in feet, of the square it has to reach. Feet include the drops and the risers. Pale marks are lights, alarms, fans and air outlets.", x1 - nx, S["small"], color=D.MID) + 8 * k
    top, below = l is B.main[-1], l in B.below
    spare = sorted({r["name"] for r in table(B.m, B.sol) if r["level"] == l["id"] and r["why"]})
    sh.notes(nx, y, x1 - nx, "Sprinkler notes", [ROUGH, *(["The valves stand beside the water shutoff, after the meter. Put the test and drain where the water can run off."] if any(r["type"] == VALVES for _, r in B.on(l)) else []),
             *(["The water comes in through the garage. Cover the pipe over the garage with insulation, as for the water pipes beside it, or bring the water in at a heated room."] if _cold(B, l) else []),
             "The pipe runs in the floor over this basement, through holes the joist maker allows." if below else "The pipe lies on top of the ceiling framing in the attic. Lay the attic insulation over it, with none under it, so it stays warm." if top else "The pipe runs in the floor above, through holes the joist maker allows.",
             *(["No head here: " + ", ".join(spare).lower() + ". Baths up to 55 SF, closets up to 24 SF that are 3 ft deep or less, and garages need none under the usual home rule."] if spare else []),
             *(["A gas furnace stands in the attic, so a head goes over it. It is the dry type, with its water kept below the insulation."] if dry else []),
             *(["The head at the basement stair is the wall type, with its pipe in the wall."] if wall else []),
             "Heads keep away from lights, fans and air outlets where the room allows it. Use heads for higher temperatures near the range, the heater and the furnace.",
             "Never paint a head or hang anything from it. Keep pipe out of walls between homes and out of unheated garages." if B.party else "Never paint a head or hang anything from it. Keep pipe out of outside walls and unheated garages."], bottom=y1)


def _ceiling(sh, box, attic):
    """A head in a gypsum ceiling under the attic, from the side, not to scale."""
    import drawsheets as D
    k, S = sh.k, sh.S
    x0, y0, x1, y1 = box
    w = (x1 - x0) * .6
    cx, ceil, top = x0 + w * .55, y1 - 30 * k, y0 + 34 * k
    deep = ceil - 34 * k                                              # top of the ceiling framing
    step = 13 * k
    for j in range(int(w / step)):                                    # insulation
        a = x0 + j * step
        sh.path([(a, top + 8 * k), (a + step / 2, top), (a + step, top + 8 * k)], "thin", D.LIGHT)
    for j in (.12, .92):                                              # ceiling framing, cut across
        sh.rect(x0 + w * j - 5 * k, deep, x0 + w * j + 5 * k, ceil - 5 * k, "medium", fill=D.WHITE)
    for d in (-3, 3):                                                 # the pipe over the framing, and the drop
        sh.line((x0, deep - 6 * k + d * k), (x0 + w, deep - 6 * k + d * k), "medium", RED)
        sh.line((cx + d * k, deep - 3 * k), (cx + d * k, ceil - 3 * k), "medium", RED)
    sh.rect(x0, ceil - 5 * k, x0 + w, ceil, "medium", fill=D.PALE)
    sh.path([(cx - 12 * k, ceil), (cx + 12 * k, ceil), (cx + 8 * k, ceil + 4 * k), (cx - 8 * k, ceil + 4 * k)], "medium", fill=D.WHITE, close=True)
    sh.path([(cx - 4 * k, ceil + 4 * k), (cx, ceil + 13 * k), (cx + 4 * k, ceil + 4 * k)], "medium", RED)
    sh.line((cx - 7 * k, ceil + 14 * k), (cx + 7 * k, ceil + 14 * k), "heavy", RED)
    lx = x0 + w + 26 * k
    T = [((x0 + w - 4 * k, top + 5 * k), "Attic insulation over the pipe, none under it" if attic else "Floor framing above"), ((x0 + w, deep - 6 * k), "1 in plastic sprinkler pipe on straps, over the ceiling framing" if attic else "1 in plastic sprinkler pipe"),
         ((cx + 3 * k, (deep + ceil) / 2), "Drop to the head"), ((x0 + w, ceil - 2.5 * k), "Gypsum board"), ((cx + 7 * k, ceil + 14 * k), "Home sprinkler head with its trim ring")]
    for i, (p, t) in enumerate(T):
        y = top - 6 * k + i * (ceil + 16 * k - top) / 4.3
        sh.path([p, (lx - 14 * k, y), (lx - 4 * k, y)], "thin", D.MID)
        sh.para(lx, y - S["small"] * k * .5, t, x1 - lx, S["small"])


def _train(sh, box):
    """The valves beside the water service, in the order the water passes them, not to scale."""
    import drawsheets as D
    k, S = sh.k, sh.S
    x0, y0, x1, y1 = box
    y, a, b = y0 + (y1 - y0) * .52, x0 + 20 * k, x1 - 20 * k
    P = [a + (b - a) * j / 6 for j in range(7)]
    sh.line((a - 14 * k, y), (b, y), "heavy", D.BLACK)
    sh.line((P[1], y), (b, y), "heavy", RED)
    sh.path([(P[1], y), (P[1], y - 44 * k)], "heavy", D.BLACK)
    sh.path([(b, y), (b, y - 44 * k)], "heavy", RED)
    r = 9 * k
    sh.circle((P[0] + 12 * k, y), r, "medium", fill=D.WHITE)
    sh.text(P[0] + 12 * k, y, "M", 7, True, anchor="m", take=False)
    bow = lambda c: [sh.path([(c - r, y - r * .7), (c - r, y + r * .7), (c + r, y - r * .7), (c + r, y + r * .7)], "medium", RED, fill=D.WHITE, close=True)]
    bow(P[2])
    sh.circle((P[3], y), r, "medium", RED, fill=D.WHITE)
    sh.path([(P[3] - 4 * k, y - 4 * k), (P[3] + 5 * k, y), (P[3] - 4 * k, y + 4 * k)], "medium", RED)
    sh.rect(P[4] - r, y - r * .8, P[4] + r, y + r * .8, "medium", RED, fill=D.WHITE)
    sh.text(P[4], y, "F", 7, True, anchor="m", color=RED, take=False)
    g = (P[4] + P[5]) / 2
    sh.line((g, y), (g, y - 18 * k), "medium", RED)
    sh.circle((g, y - 25 * k), 7 * k, "medium", RED, fill=D.WHITE)
    sh.path([(P[5], y), (P[5], y + 26 * k), (P[5] + 18 * k, y + 26 * k)], "medium", RED)
    sh.path([(P[5] - 5 * k, y + 8 * k), (P[5] + 5 * k, y + 8 * k), (P[5] - 5 * k, y + 20 * k), (P[5] + 5 * k, y + 20 * k)], "medium", RED, fill=D.WHITE, close=True)
    wide = (b - a) / 6 - 6 * k
    for c, yy, t in ((P[0] + 12 * k, y + 15 * k, "Meter"), (P[1], y - 62 * k, "To the house piping"), (P[2], y + 15 * k, "Shutoff, locked open"), (P[3], y + 15 * k, "Check valve"), (P[4], y + 15 * k, "Flow switch, where asked for"), (g, y - 48 * k, "Gauge"), (P[5] + 4 * k, y + 34 * k, "Test and drain"), (b - 14 * k, y - 62 * k, "To the heads")):
        for i, q in enumerate(sh.wrap(t, max(wide, 60 * k), S["small"])):
            sh.text(c, yy + i * S["small"] * k * 1.2, q, S["small"], anchor="m")


def diagram(sh, B, box):
    """Every sprinkler pipe of the house in a slanted view from the front."""
    import drawsheets as D
    k = sh.k
    lev = {q["id"]: q["elev"] for q in B.m["levels"]}
    iso = lambda p: ((p[0] - p[1] * .62) * .9, p[2] * 1.3 + (p[0] * .16 + p[1] * .5))
    L3 = [(e, [iso((*p, z + lev[e["level"]])) for p, z in zip(e["path"], e.get("zs") or [e["z"]] * len(e["path"]))]) for e, _ in drawfire.pipes(B)]
    pts = [p for _, P in L3 for p in P]
    b = (min(p[0] for p in pts) - 3, min(p[1] for p in pts) - 2, max(p[0] for p in pts) + 3, max(p[1] for p in pts) + 2)
    s = min((box[2] - box[0]) / (b[2] - b[0]), (box[3] - box[1] - 40 * k) / (b[3] - b[1])) / 72
    V = D.View(sh, s, (box[0] + box[2]) / 2 - (b[0] + b[2]) / 2 * s * 72, (box[1] + box[3] - 40 * k) / 2 + (b[1] + b[3]) / 2 * s * 72)
    for e, P in L3:
        Q = [V(p) for p in P]
        sh.path(Q, "medium", RED)
        for a, c in zip(Q, Q[1:]):
            m = max(1, int(math.dist(a, c) / (7 * k)))
            sh.taken += [(p[0] - k, p[1] - k, p[0] + k, p[1] + k) for p in ((a[0] + (c[0] - a[0]) * j / m, a[1] + (c[1] - a[1]) * j / m) for j in range(m + 1))]
    for i, r in B.R.items():
        e = B.E.get(i)
        if r["type"] == HEAD:
            c = V(iso((*e["p"], r["z"][0])))
            sh.path([(c[0] - 3.5 * k, c[1]), (c[0] + 3.5 * k, c[1]), (c[0], c[1] + 5 * k)], "thin", RED, fill=RED, close=True)
        elif r["type"] in (VALVES, DRY):
            c, t = V(iso((*e["p"], sum(r["z"]) / 2))), "Valves" if r["type"] == VALVES else "Dry head, attic"
            if r["type"] == VALVES:                                   # the pipe through them
                sh.line(V(iso((*e["p"], 3.2 + lev[e["level"]]))), V(iso((*e["p"], 4.8 + lev[e["level"]]))), "medium", RED)
            else:                                                     # its barrel, up from the pipe
                sh.line(V(iso((*e["p"], lev[B.floors[-1]["id"]] + CEIL + ATTIC))), c, "medium", RED, "dash")
            _mark(sh, c, k, "V" if r["type"] == VALVES else "D")
            w = sh.len(t, 8, True) / 2
            sh.put([(c[0] + d * (w + 10 * k), c[1] + v * k) for v in (0, -13, 13, 24) for d in (1, -1)], t, 8, bold=True)
    tall = [(e, P) for e, P in L3 if max(e.get("zs") or [0]) - min(e.get("zs") or [0]) > 4]
    for zone, t in ((lambda e: B.below and e["level"] == B.below[0]["id"], "Under the first floor"), (lambda e: len(B.main) > 1 and e["level"] == B.main[0]["id"], "In the second floor"), (lambda e: e["level"] == B.main[-1]["id"], "Over the top ceiling")):
        Q = [V(P[j]) for e, P in L3 if zone(e) and not any(e is q for q, _ in tall) for j in (0, -1) if math.dist(e["path"][0], e["path"][-1]) > 2]
        if Q:
            c = min(Q, key=lambda p: p[0])
            w = sh.len(t, 8, True) / 2
            sh.put([(c[0] + dx * k + s_ * w, c[1] + v * k) for v in (-10, 12, -20, 22, -32, 34) for dx, s_ in ((0, 1), (-6, -1), (30, 1))], t, 8, bold=True)


def schedule(sh, B, S, info, l):
    """The whole system in a slanted view, a head and the valves up close, the heads room by room, and what the estimate counts."""
    import drawmep
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    right = max(430 * k, (x1 - x0) * .36)
    X1 = x1 - right - 20 * k
    low = 190 * k
    diagram(sh, B, (x0, y0, X1, y1 - low - 10 * k))
    sh.view_title(x0 + 4 * k, y1 - low - 24 * k, 1, "Sprinkler piping diagram", None)
    mid = x0 + (X1 - x0) * .5
    _ceiling(sh, (x0 + 4 * k, y1 - low + 10 * k, mid - 16 * k, y1 - 38 * k), True)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 2, "Head under the attic", None)
    _train(sh, (mid + 10 * k, y1 - low + 10 * k, X1, y1 - 38 * k))
    sh.view_title(mid + 4 * k, y1 - 14 * k, 3, "Valves beside the water service", None)
    nx = x1 - right
    names = {q["id"]: q["name"] for q in B.m["levels"]}
    order = [q["id"] for q in B.floors]
    R = sorted(table(B.m, B.sol), key=lambda r: (order.index(r["level"]), str(r["number"]), r["name"]))
    got = [r for r in R if r["heads"]]
    rows = [[names[r["level"]] if len(order) > 1 else r["number"], r["name"], f"{r['sf']:,.0f}", r["heads"], f"{r['side']:.0f} x {r['side']:.0f}", f"{r['flow']:.1f}"] for r in got]
    y, _ = D.table(sh, nx, y0, right, "Heads by room", ["Floor" if len(order) > 1 else "No.", "Room", "SF", "Heads", "Reach, ft", "Least flow"], rows + [["", "Total", f"{sum(r['sf'] for r in got):,.0f}", sum(r["heads"] for r in got), "", ""]], [1.5, 2.4, .75, .85, 1.1, 1.1], y1 - 270 * k, S["note"] * .92)
    none = [r for r in R if r["why"]]
    if none:
        tally = {}
        for r in none:
            tally[r["why"]] = tally.get(r["why"], 0) + 1
        y = sh.para(nx, y + 8 * k, "Rooms without a head: " + "; ".join(f"{t[0].lower() + t[1:]} ({n})" for t, n in tally.items()) + ".", right, S["small"]) + 4 * k
    y = drawmep.pricelist(sh, B, nx, y + 12 * k, right, y1 - 130 * k, MINE, D)
    two = sorted((r["flow"] for r in got for _ in range(r["heads"])), reverse=True)[:2]
    sh.notes(nx, y + 12 * k, right, "Schedule notes", [
        ROUGH, f"Least flow is gallons a minute for one head: {DENSE} for each SF of the square it reaches. The listing of the chosen head can ask for more. The largest two together need {sum(two):.0f} gallons a minute, on top of what the house uses.",
        "The table above holds the same quantities as the estimate. Pipe lines include the usual fittings and hangers." + " All of it is 1 in here, the smallest BidLine prices.",
        "Not counted: a larger water service or meter, a tank and pump where the street pressure is low, a backflow preventer if the water company asks for one, and a flow switch with its bell.",
        "The town or the state says whether a home needs sprinklers. Ask before leaving them in or out."], bottom=y1)


KEYS = {"homefire": plan, "homefiresched": schedule}
