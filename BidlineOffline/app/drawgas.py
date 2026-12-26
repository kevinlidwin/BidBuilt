"""Natural gas in a house that BidLine lays out: the meter, the pipe to the furnace, water heater, range and dryer, the vent of the
water heater, and the sheet that shows them.

The house stays the same; what changes is what heats it. The air handlers become gas furnaces with a cooling coil, and the range,
dryer and water heater get a gas connection and a plain 120 V outlet in place of a 240 V circuit.

Pipe is sized by the longest length method: the run from the meter to the farthest appliance, rounded up to ten feet, gives one row
for the whole system, and each piece carries the loads past it. The capacity is worked out from the low-pressure flow equation of the
fuel gas code for steel pipe, 0.60 gravity and a loss of half an inch of water. The inputs are usual ones, not those of a chosen
appliance, and no heat loss is calculated. A plumber sizes the real system, and the sheet says so.
"""
import math

import bim
import restaurant

G = bim.G
_t = lambda id_, kind, name, color, cost, **k: {"id": id_, "kind": kind, "name": name, "color": color, "cost": cost, **k}
# size: (outside, inside) diameter of standard steel pipe
STEEL = {"1/2 in": (.84, .622), "3/4 in": (1.05, .824), "1 in": (1.315, 1.049), "1-1/4 in": (1.66, 1.38), "1-1/2 in": (1.9, 1.61), "2 in": (2.375, 2.067)}
TYPES = [
    _t("DG-GAS", "pipe", "Gas pipe, black steel", "#D9B32E", [["PL-GAS", "length", 1]], dia=1.315, sys="Gas", size="1 in",
       sizes=[{"n": n, "dia": od, "cost": [["PL-GAS2" if n in ("1-1/2 in", "2 in") else "PL-GAS", "length", 1]]} for n, (od, _) in STEEL.items()]),
    _t("DG-FLUE", "pipe", "Water heater vent, 3 in plastic", "#B9BEC2", [["PL-PVC3", "length", 1]], dia=3.5, sys="Flue"),
    # the furnace's own price holds its vent, so these two are drawn and measured but add nothing to the estimate
    _t("DG-FVENT", "pipe", "Furnace vent, plastic, in the furnace's price", "#A7ADB2", [], dia=2.4, sys="Flue"),
    _t("DG-FAIR", "pipe", "Furnace air pipe from outside, plastic, in the furnace's price", "#C6D3DC", [], dia=2.4, sys="Flue"),
    _t("DG-GMETER", "item", "Gas meter and regulator, set by the gas company", "#C9CED1", [], w=1.6, d=.9, h=1.5, z=1.2, sys="Gas"),
    _t("DG-GCONN", "item", "Gas connection: shutoff valve, connector and drip leg", "#D9B32E", [["PL-GASCONN", "count", 1]], w=.35, d=.35, h=.5, z=1, sys="Gas"),
]
MBH = {"DG-RANGE": 65, "DG-DRY": 35, "I-WH": 40}                      # thousand Btu an hour: usual inputs
NAMES = {"DG-RANGE": "Range", "DG-DRY": "Dryer", "I-WH": "Water heater"}
FURNACES = (40, 60, 80, 100, 120)
HEAT = 40                                                             # Btu an hour for each heated square foot, a rough figure for a cold winter
HEATING_VALUE = 1000                                                  # Btu in a cubic foot
YELLOW, GRAY = (.62, .46, .02), (.42, .45, .48)


def furnace(area):
    """The input of the furnace for so many square feet, in thousand Btu an hour, with nine tenths of it reaching the air."""
    return next((s for s in FURNACES if s * 900 >= area * HEAT), FURNACES[-1])


def capacity(size, feet):
    """What a steel pipe carries over a length, in cubic feet an hour."""
    row = max(10, math.ceil(round(feet, 1) / 10) * 10)
    return (STEEL[size][1] * 19.17 * (.5 / (.6094 * row)) ** .206) ** (1 / .381)


def pick(mbh, feet):
    """The smallest pipe that carries a load over the longest length."""
    return next((n for n in STEEL if capacity(n, feet) >= mbh * 1000 / HEATING_VALUE), "2 in")


# ---------------------------------------------------------------- the objects
def _nodes(lines):
    """The pieces of pipe as joined points: [(i, a, b, length)] and the points, near ones taken as one."""
    pts, out = [], []

    def at(p):
        for j, q in enumerate(pts):
            if math.dist(p, q) < .12:
                return j
        pts.append(p)
        return len(pts) - 1
    for i, P in lines:
        N = [at(p) for p in P]
        out += [(i, a, b, math.dist(P[j], P[j + 1])) for j, (a, b) in enumerate(zip(N, N[1:])) if a != b]
    return out, pts


def reach(lines, start):
    """{point number: feet of pipe from the meter}, and the points."""
    legs, pts = _nodes(lines)
    if not pts:
        return {}, pts
    near = {}
    for _, a, b, d in legs:
        near.setdefault(a, []).append((b, d))
        near.setdefault(b, []).append((a, d))
    s = min(range(len(pts)), key=lambda j: math.dist(pts[j], start))
    far, todo = {s: 0.0}, [s]
    while todo:
        a = todo.pop(0)
        for b, d in near.get(a, []):
            if b not in far or far[a] + d < far[b] - 1e-6:
                far[b] = far[a] + d
                todo.append(b)
    return far, pts


def _spots(k, e, home, busy):
    """Where a pipe can come to a standing unit, best first: beside it, in its room, clear of the other pipes and of what stands there."""
    w, d = k.T[e["type"]]["w"] / 2 + .3, k.T[e["type"]]["d"] / 2 + .3
    x, y = e["p"]
    cand = [(x + a * w, y + b * d) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, .7), (1, -.7), (-1, .7), (-1, -.7), (.7, 1), (-.7, 1), (.7, -1), (-.7, -1))]
    boxes = [r["plan"]["poly"] for i, r in k.sol["els"].items() if r["kind"] == "item" and i != e["id"] and r["level"] == e["level"] and k.T[r["type"]]["h"] > 1]
    good = lambda p: (home is None or all(G.inside((p[0] + a, p[1] + b), home) for a in (-.15, .15) for b in (-.15, .15)), not any(G.inside(p, q) for q in boxes), min([1.0] + [math.dist(p, q) for q in busy]))
    return sorted(cand, key=good, reverse=True)


def _spot(k, e, home, busy):
    return _spots(k, e, home, busy)[0]


def _face(k, want, rooms, shun, more=None):
    """A place on the outside face of the first floor near a point, clear of doors and windows: (point on the wall's middle, the
    way out of the house, half the wall). rooms: feet to keep from openings, best first; less is taken where that saves a long way."""
    stoops = [e["poly"] for e in k.c["els"] if e["kind"] == "floor" and e["type"] in ("DG-STOOP", "DG-DECK")]
    shells = [h["poly"] for h in k.sol["shells"] if h["level"] == k.main[0]]
    best = None
    for room in rooms:
        k.outer(want, room)
        for p, turn in [q for q in k.faces[room] if not any(G.inside(q[0], h) for h in shells)]:
            c = math.dist(p, want) + 5 * (rooms[0] - room) + sum(25 for q, r in shun if math.dist(p, q) < r)
            if best and c >= best[0]:
                continue
            w = min((e for e in k.ext if abs(math.sin(math.radians(turn) - math.atan2(e["b"][1] - e["a"][1], e["b"][0] - e["a"][0]))) < .1), key=lambda e: _off(p, e["a"], e["b"])[0])
            _, s = _off(p, w["a"], w["b"])
            far = math.dist(p, s) or 1
            n = ((p[0] - s[0]) / far, (p[1] - s[1]) / far)
            if more:
                c += more(s, n)
            if any(G.inside((p[0] + n[0] * .8, p[1] + n[1] * .8), q) for q in stoops):
                c += 25
            if best is None or c < best[0]:
                best = (c, s, n, k.T[w["type"]]["thick"] / 24)
    return best[1:]


def _off(p, a, b):
    L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1
    t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
    s = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    return math.dist(p, s), s


def add(k):
    """The meter, the pipe and the connections, and the vent of the water heater."""
    import drawair
    k.m["types"] += [dict(t) for t in TYPES]
    k.again()
    lo, top = k.main[0], k.main[-1]
    two = len(k.main) > 1
    plate = k.z[k.lv[-1]["id"]] - k.z[top]
    grade = -1.4 if k.below else 0.0
    plane = {top: plate + .5}
    plane[lo] = -.78 if k.below else 9.1 if two else plate + .5
    busy = [tuple(p) for e in k.c["els"] if e["kind"] == "pipe" for p, q in zip(e["path"], e["path"][1:]) if math.dist(p, q) < .05]
    busy += [tuple(e["p"]) for e in k.items() if k.T[e["type"]].get("sys") == "Power" or e["type"] in ("DG-SHUT", "DG-WBOX")]
    at = {}
    for e in k.items():
        y = e["type"]
        if y not in MBH and y not in ("DG-AHU", "DG-AHA"):
            continue
        r = math.radians(e.get("rot") or 0)
        base = float(e["z"] if e.get("z") is not None else k.T[y].get("z") or 0)
        if y in ("DG-RANGE", "DG-DRY"):
            p, q = k.near_wall(e), (.75 if y == "DG-RANGE" else .7)
            v = (p[0] - e["p"][0], p[1] - e["p"][1])
            v = (0, 1) if abs(v[0]) > abs(v[1]) else (1, 0) if abs(v[1]) > 0 else (math.cos(r), math.sin(r))      # to one side, along that wall
            p = max(((p[0] + s * q * v[0], p[1] + s * q * v[1]) for s in (-1, 1)), key=lambda p: min([1.0] + [math.dist(p, b) for b in busy]))
            z = .5 if y == "DG-RANGE" else 1.5
        else:
            home = next((s["poly"] for s in k.sol["spaces"] if s["level"] == e["level"] and G.inside(e["p"], s["poly"])), None) if y != "DG-AHA" else None
            p, z = _spot(k, e, home, busy), base + (.9 if y == "DG-AHA" else 1.4 if y == "I-WH" else 2.2)
        busy.append(p)
        load = MBH.get(y) or k.furnace[y]
        name = NAMES.get(y) or e.get("mark") or "Furnace"
        k.item("DG-GCONN", e["level"], p, 0, z=round(z, 3), mark=f"{name}, {load} MBH")
        at.setdefault(e["level"], []).append({"p": p, "z": z, "load": load, "least": 0, "mark": name, "e": e})
    if not at:
        return
    heater = next((x["e"] for v in at.values() for x in v if x["e"]["type"] == "I-WH"), None)
    first = next((x for v in at.values() for x in v if x["e"]["type"] == "DG-AHU"), next(iter(at.values()))[0])
    outside = [(tuple(e["p"]), 3.2) for e in k.items() if e["type"] in ("DG-OUT", "DG-MINO")] + [(tuple(e["p"]), 1.6) for e in k.items() if e["type"] == "DG-HB" or e["type"] == "DG-240" and e.get("z") == 4.0]
    way = _outlet(k, heater, outside) if heater else None               # the vent has fewer places to go than the meter
    ends = [(way[1], 3.8)] if way else []
    ends += _breathe(k, busy, outside + ends)
    S, n, t = _face(k, first["p"], (3.0, 2.0, 1.0), outside + ends)
    M = (S[0] + n[0] * (t + .6), S[1] + n[1] * (t + .6))
    k.item("DG-GMETER", lo, M, math.degrees(math.atan2(n[1], n[0])) - 90, z=round(grade + 1.2, 3))
    k.gasload = {}
    n0 = len(k.m["els"])
    every = [x for v in at.values() for x in v]
    whole = sum(x["load"] for x in every)
    tag = lambda q: f"{q:g}"
    zin = round(grade + 2.4, 3)
    r3 = lambda p: [round(p[0], 3), round(p[1], 3)]
    k.add("pipe", "DG-GAS", level=lo, size=tag(whole), path=[r3(M), r3(S), r3(S)], zs=[zin, zin, plane[lo]], z=zin, shut=[[*r3(M), zin]])
    well = k.avoid(top, top) if two else []
    under = k.avoid(lo, lo) if k.below else well
    ups = at.get(top, []) if two else []
    T = list(at.get(lo, [])) + [{**x, "z": x["z"] + k.z[k.below] - k.z[lo]} for x in at.get(k.below, [])] if k.below else list(at.get(lo, []))
    R = None
    if ups:
        want = (sum(x["p"][0] * x["load"] for x in ups) / sum(x["load"] for x in ups), sum(x["p"][1] * x["load"] for x in ups) / sum(x["load"] for x in ups))
        for dx, dy in ((0, 0), (1.5, 0), (-1.5, 0), (0, 1.5), (0, -1.5), (3, 0), (-3, 0), (0, 3), (0, -3)):      # not in the place of another riser
            R = k.through((want[0] + dx, want[1] + dy), [lo, top], well)
            if all(math.dist(R, q) > .45 for q in busy):
                break
        T.append({"p": R, "z": None, "load": sum(x["load"] for x in ups), "least": 0})
    k.lay("DG-GAS", lo, S, plane[lo], None, T, tag, avoid=under)
    if R:
        k.lay("DG-GAS", top, R, plane[top], plane[lo] - (k.z[top] - k.z[lo]), ups, tag, avoid=[])
    for e in k.m["els"][n0:]:
        k.gasload[e["id"]] = float(e["size"])
        e["size"] = "1 in"
    k.meter = (*M, k.z[lo] + zin)
    if heater:
        drawair.lay(k, lo, "DG-FLUE", way[0])


def _breathe(k, busy, shun):
    """The two plastic pipes of each furnace: its vent, and the air it burns, which comes from outside so that the furnace takes none
    from the house. A furnace with only the roof over it sends them straight up, any other out through the wall. The places on the
    wall come back, for the meter to keep off."""
    import drawair
    lo, top, out = k.main[0], k.main[-1], []
    for e in [e for e in k.items() if e["type"] in ("DG-AHU", "DG-AHA")]:
        attic = e["type"] == "DG-AHA"
        home = None if attic else next((s["poly"] for s in k.sol["spaces"] if s["level"] == e["level"] and G.inside(e["p"], s["poly"])), None)
        base = k.z[e["level"]] + float(e["z"] if e.get("z") is not None else k.T[e["type"]].get("z") or 0)
        h = base + k.T[e["type"]]["h"] * (.5 if attic else .8)
        spots = [p for p in _spots(k, e, home, busy) if home is None or G.inside(p, home)][:7]
        size = "2 in" if k.furnace[e["type"]] <= 80 else "3 in"
        n0 = len(k.m["els"])
        if attic or e["level"] == top:
            for typ, more in (("DG-FVENT", 1.6), ("DG-FAIR", 1.0)):     # the vent ends higher, so its damp air is not drawn in again
                near = [p for p in spots if all(math.dist(p, q) > .4 for q in busy)] or spots
                drawair.lay(k, top, typ, [[(p, h), (p, k.roof(p) + more)] for p in near])
                busy.append(tuple(k.m["els"][-1]["path"][0]))
        else:
            ways, end = [], None
            for p in spots[:3]:
                w, q = _outlet(k, e, shun + out, (p, h))
                if end is None or math.dist(q, end) < .1:
                    ways, end = ways + w, q
            drawair.lay(k, lo, "DG-FVENT", ways)
            vent = k.m["els"][-1]
            P = [(*p, z) for p, z in zip(vent["path"], vent["zs"])]
            drawair.lay(k, lo, "DG-FAIR", [[((x, y), z + k.z[lo]) for x, y, z in _beside(P, s)] for s in (.42, -.42)])
            busy += [tuple(x["path"][0]) for x in k.m["els"][n0:]]
            out.append((end, 3.4))
        for x in k.m["els"][n0:]:
            x["size"], x["mark"] = size, e.get("mark") or "Furnace"
    return out


def _beside(P, s):
    """A run of pipe set over by s feet in plan, corners kept square."""
    flat = [P[0]]
    for q in P[1:]:
        if math.dist(q[:2], flat[-1][:2]) > .05:
            flat.append(q)
    way = [((b[0] - a[0]) / math.dist(a[:2], b[:2]), (b[1] - a[1]) / math.dist(a[:2], b[:2])) for a, b in zip(flat, flat[1:])] or [(1, 0)]
    out, j = [], 0
    for i, p in enumerate(P):
        if i and j < len(flat) - 1 and math.dist(p[:2], flat[j + 1][:2]) < .05:
            j += 1
        a, b = way[max(0, j - 1)], way[min(j, len(way) - 1)]
        n = (-a[1] * s, a[0] * s) if a == b else (-a[1] * s - b[1] * s, a[0] * s + b[0] * s)
        out.append((p[0] + n[0], p[1] + n[1], p[2]))
    return out


def _outlet(k, e, shun, start=None):
    """The vent of the water heater, or of a furnace from its start: out through the nearest outside wall, clear of openings, the meter and the outdoor units. It
    stays in the room of the heater where that room has an outside wall, else it runs in the floor above."""
    lo, two = k.main[0], len(k.main) > 1
    p = start[0] if start else tuple(e["p"])
    home = next((s for s in k.sol["spaces"] if s["level"] == e["level"] and G.inside(p, s["poly"])), None)
    bare = home and "arage" in (k.E[home["room"]].get("name") or "") if home and home["room"] else False

    def ways(s, n):
        """Square to the walls: straight over to the line of the outlet and out, or along the outside wall just inside it."""
        i = 0 if abs(n[0]) > abs(n[1]) else 1
        put = lambda a, b: (a, b) if i == 0 else (b, a)
        near = s[i] - n[i] * 1.2
        return [(p, put(p[i], s[1 - i]), s), (p, put(near, p[1 - i]), put(near, s[1 - i]), s)]

    holes = k.avoid(k.main[-1], k.main[-1]) if two and e["level"] == lo else []

    def open_air(P):
        """Whether a way runs through the stair opening."""
        return any(x0 - .3 < q[0] < x1 + .3 and y0 - .3 < q[1] < y1 + .3 for a, b in zip(P, P[1:]) for i in range(21) for q in [(a[0] + (b[0] - a[0]) * i / 20, a[1] + (b[1] - a[1]) * i / 20)] for x0, y0, x1, y1 in holes)

    def out_of(P):
        """Feet of a way that pass through other rooms."""
        n = 0
        for a, b in zip(P, P[1:]):
            m = max(1, int(math.dist(a, b) * 2))
            n += sum(not G.inside((a[0] + (b[0] - a[0]) * (i + .5) / m, a[1] + (b[1] - a[1]) * (i + .5) / m), home["poly"]) for i in range(m)) * math.dist(a, b) / m
        return n
    rooms = home and e["level"] == lo and not (two and not bare)
    past = lambda s, n: 3 * max(0, min(out_of(P) for P in ways(s, n)) - .6) if rooms else 60 * all(open_air(P) for P in ways(s, n))
    above = [(tuple(g["c"]), g["w"] / 2 + 2) for g in k.openings(k.main[-1])] if two and e["level"] == lo and not bare else []
    s, n, t = _face(k, p, (4.0, 3.0, 2.0, 1.0), shun + above, past)
    end = (s[0] + n[0] * (t + .35), s[1] + n[1] * (t + .35))
    a = start[1] if start else k.z[e["level"]] + float(e.get("z") or 0) + k.T[e["type"]]["h"]
    zs = (-.4, -.3) if e["level"] == k.below else (9.4, 9.55) if two and not bare else (7.9, 7.6, 8.2)
    W = sorted(ways(s, n), key=lambda P: out_of(P) if home else 0)
    W = [P for P in W if not rooms or out_of(P) < out_of(W[0]) + .5]
    W = [P for P in W if not open_air(P)] or W
    return [[(p, a)] + [(q, z) for q in (*P[:-1], end)] for z in zs for P in W], end


def sizes(k):
    """Every piece in the size its load asks for, once the pipes have stepped past the ducts."""
    E = [e for e in k.m["els"] if e["id"] in k.gasload]
    far, _ = reach([(e["id"], _path(e, k.z)) for e in E], k.meter)
    run = max(far.values())
    for e in E:
        e["size"] = pick(k.gasload[e["id"]], run)


def _path(e, z):
    H = e.get("zs") or [e["z"]] * len(e["path"])
    return [(p[0], p[1], h + z[e["level"]]) for p, h in zip(e["path"], H)]


# ---------------------------------------------------------------- the sheet
def has(B):
    return any(r["type"] == "DG-GMETER" for r in B.R.values())


def pipes(B, level=None, kinds=("DG-GAS", "DG-FLUE", "DG-FVENT", "DG-FAIR")):
    return [(B.E[i], r) for i, r in B.R.items() if r["kind"] == "pipe" and r["type"] in kinds and (level is None or r["level"] == level)]


def study(B):
    """What the sheet tells: the appliances with their input and the feet from the meter, the longest run and the feet of each size."""
    z = {l["id"]: l["elev"] for l in B.m["levels"]}
    meter = next(B.E[i] for i, r in B.R.items() if r["type"] == "DG-GMETER")
    P = pipes(B, kinds=("DG-GAS",))
    far, pts = reach([(e["id"], _path(e, z)) for e, _ in P], (*meter["p"], z[meter["level"]] + float(meter.get("z") or 0) + 1.2))
    rows, feet = [], {}
    for i, r in B.R.items():
        if r["type"] != "DG-GCONN":
            continue
        e = B.E[i]
        name, load = (e.get("mark") or "Appliance, 0 MBH").rsplit(", ", 1)
        q = (*e["p"], z[e["level"]] + float(e.get("z") or 0))
        end = min(far, key=lambda j: math.dist(pts[j], q))
        last = min(P, key=lambda x: min(math.dist(p, q) for p in (_path(x[0], z)[0], _path(x[0], z)[-1])))
        rows.append({"id": i, "name": name, "mbh": float(load.split()[0]), "feet": far[end], "size": last[0].get("size") or "", "gap": math.dist(pts[end], q), "level": e["level"], "where": _where(B, e)})
    for e, r in P:
        feet[e.get("size") or "1 in"] = feet.get(e.get("size") or "1 in", 0) + r["q"]["length"]
    lost = [e["id"] for e, _ in P if not any(math.dist(_path(e, z)[0], pts[j]) < .13 for j in far)]
    rows.sort(key=lambda r: (-r["mbh"], r["name"]))
    return {"rows": rows, "mbh": sum(r["mbh"] for r in rows), "run": max(far.values()), "feet": feet, "lost": lost}


def _where(B, e):
    if any(r["type"] == "DG-AHA" and r["level"] == e["level"] and math.dist(B.E[i]["p"], e["p"]) < 3 and abs(float(B.E[i].get("z") or 0) - float(e.get("z") or 0)) < 2 for i, r in B.R.items()):
        return "Attic"
    unit = min((B.E[i]["p"] for i, r in B.R.items() if r["level"] == e["level"] and r["type"] in (*MBH, "DG-AHU", *restaurant.MBH)), key=lambda p: math.dist(p, e["p"]), default=e["p"])      # the pipe can come up in the wall behind it
    near = next((s for s in B.sol["spaces"] if s["level"] == e["level"] and s["room"] and G.inside(unit, s["poly"])), None)
    return B.E[near["room"]].get("name") or "" if near else ""


SHORT = {"Water heater": "WH", "Range": "RANGE", "Dryer": "DRYER", "Griddle": "GRIDDLE", "Charbroiler": "BROILER", "Fryer": "FRYER"}
short = lambda n: SHORT.get(n) or n.replace("Furnace ", "F-").replace("Furnace", "F-1").replace("Fryer", "FRYER").replace("Range", "RANGE")


def _put(sh, c, t, color, k):
    w = sh.len(t, 7, True) / 2
    sh.put([(c[0] + dx * (7 * k + w), c[1] + dy * k) for dy in (0, -9, 9, -18, 18) for dx in (1, -1)] + [(c[0], c[1] + s * v * k) for v in (11, 20) for s in (1, -1)], t, 7, bold=True, color=color)


def plan(sh, X, B, l, D):
    k = sh.k
    D.shell(sh, X, B, l, walls="gray", tags=False)
    marks = []
    for e, r in pipes(B, l["id"]):
        gas = r["type"] == "DG-GAS"
        color, pen = (YELLOW, "heavy") if gas else (GRAY, "medium")
        P = [X(p) for p in e["path"]]
        flat = [P[0]] + [b for a, b in zip(P, P[1:]) if math.dist(a, b) > .5]
        if len(flat) > 1:
            sh.path(flat, pen, color, dash=None if gas else "dash")
            for a, b in zip(flat, flat[1:]):
                m = max(1, int(math.dist(a, b) / (9 * k)))
                sh.taken += [(p[0] - 1.5 * k, p[1] - 1.5 * k, p[0] + 1.5 * k, p[1] + 1.5 * k) for p in ((a[0] + (b[0] - a[0]) * j / m, a[1] + (b[1] - a[1]) * j / m) for j in range(m + 1))]
        if not gas:
            if r["type"] == "DG-FLUE":
                marks.append((P[-1], '3" vent, WH', GRAY))
            else:
                up = len(flat) < 2
                if up:                                                # straight up from the furnace through the roof
                    sh.circle(P[0], 3 * k, "medium", GRAY, fill=D.WHITE)
                if r["type"] == "DG-FVENT":
                    marks.append((P[-1], f"{short(e.get('mark') or 'Furnace')} {(e.get('size') or '2 in').replace(' in', chr(34))} vent and air" + (" up" if up else ""), GRAY))
        elif len(B.floors) > 1 and len(P) == 2 and math.dist(*P) < .5:
            tip = next((B.E[i] for i, q in B.R.items() if q["type"] == "DG-GCONN" and math.dist(B.E[i]["p"], e["path"][0]) < .3), None)
            if tip and tip["level"] == l["id"]:
                continue                                              # the drop to an appliance here has the dot of its valve
            sh.circle(P[0], 4 * k, "medium", color, fill=D.WHITE)
            marks.append((P[0], (e.get("size") or "").replace(" in", '"') + (f" down to {short(tip['mark'].rsplit(', ', 1)[0])}" if tip else " riser"), color))
    rings = [m[0] for m in marks]
    for i, r in B.R.items():                                              # a drop to an appliance on the floor below, at the end of a longer pipe
        if r["type"] == "DG-GCONN" and r["level"] != l["id"]:
            c = X(B.E[i]["p"])
            e = next((e for e, q in pipes(B, l["id"], ("DG-GAS",)) if math.dist(e["path"][-1], B.E[i]["p"]) < .3), None)
            if e and not any(math.dist(c, q) < 6 * k for q in rings):
                sh.circle(c, 4 * k, "medium", YELLOW, fill=D.WHITE)
                marks.append((c, (e.get("size") or "").replace(" in", '"') + f" down to {short(B.E[i]['mark'].rsplit(', ', 1)[0])}", YELLOW))
    for i, r in B.on(l):
        if r["type"] in ("DG-AHU", "I-WH", "DG-DRY", "RS-WH"):                         # its letters are already there
            c = X(B.E[i]["p"])
            sh.taken.append((c[0] - 6 * k, c[1] - 5 * k, c[0] + 6 * k, c[1] + 5 * k))
        if r["type"] == "DG-GCONN":
            c = X(B.E[i]["p"])
            sh.circle(c, 2.6 * k, "thin", YELLOW, fill=YELLOW)
            marks.append((c, short(B.E[i]["mark"].rsplit(", ", 1)[0]), D.BLACK))
        elif r["type"] == "DG-GMETER":
            marks.append((X(B.E[i]["p"]), "GAS METER", D.BLACK))
    for c, t, color in marks:
        _put(sh, c, t, color, k)
    _labels(sh, [(e, [X(p) for p in e["path"]]) for e, r in pipes(B, l["id"], ("DG-GAS",))], k)


def _labels(sh, runs, k):
    """The size on each straight length that has room for it."""
    legs = sorted(((math.dist(a, b), a, b, e) for e, P in runs for a, b in zip(P, P[1:])), key=lambda q: -q[0])
    for d, a, b, e in legs:
        t = (e.get("size") or "").replace(" in", '"')
        w = sh.len(t, 6.8) / 2 + k
        if d < 2.6 * w:
            continue
        up = abs(a[0] - b[0]) < abs(a[1] - b[1]) * .2
        for f in (.5, .3, .7):
            c = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            q = next((q for q in (((c[0] + s * 6.5 * k, c[1]) if up else (c[0], c[1] + s * 6.5 * k)) for s in (-1, 1)) for h in [(3.4 * k, w) if up else (w, 3.4 * k)] if sh.free((q[0] - h[0], q[1] - h[1], q[0] + h[0], q[1] + h[1]), .5)), None)
            if q:
                sh.text(*q, t, 6.8, anchor="m", rot=90 if up else 0, color=YELLOW)
                break


def diagram(sh, B, box, D):
    """The whole system in a slanted view from the front, with the input of each appliance."""
    k = sh.k
    z = {l["id"]: l["elev"] for l in B.m["levels"]}
    iso = lambda p: ((p[0] - p[1] * .62) * .9, p[2] * 1.25 + (p[0] * .16 + p[1] * .5))
    L3 = [(e, r, [iso(p) for p in _path(e, z)]) for e, r in pipes(B, kinds=("DG-GAS",))]
    pts = [p for _, _, P in L3 for p in P]
    b = (min(p[0] for p in pts) - 3, min(p[1] for p in pts) - 2, max(p[0] for p in pts) + 3, max(p[1] for p in pts) + 2)
    s = min((box[2] - box[0]) / (b[2] - b[0]), (box[3] - box[1] - 40 * k) / (b[3] - b[1])) / 72
    V = D.View(sh, s, (box[0] + box[2]) / 2 - (b[0] + b[2]) / 2 * s * 72, (box[1] + box[3] - 40 * k) / 2 + (b[1] + b[3]) / 2 * s * 72)
    runs = []
    for e, r, P in L3:
        Q = [V(p) for p in P]
        sh.path(Q, "heavy", YELLOW)
        runs.append((e, Q))
        for a, c in zip(Q, Q[1:]):
            m = max(1, int(math.dist(a, c) / (7 * k)))
            sh.taken += [(p[0] - k, p[1] - k, p[0] + k, p[1] + k) for p in ((a[0] + (c[0] - a[0]) * j / m, a[1] + (c[1] - a[1]) * j / m) for j in range(m + 1))]
    for i, r in B.R.items():
        e = B.E[i]
        if r["type"] == "DG-GCONN":
            n, load = e["mark"].rsplit(", ", 1)
            c = V(iso((*e["p"], z[e["level"]] + float(e.get("z") or 0))))
            sh.circle(c, 2.4 * k, "thin", YELLOW, fill=YELLOW)
            _put(sh, c, f"{short(n)} {load}", D.BLACK, k)
        elif r["type"] == "DG-GMETER":
            c = V(iso((*e["p"], z[e["level"]] + float(e.get("z") or 0) + 1.2)))
            sh.circle(c, 6 * k, "medium", D.BLACK, fill=D.WHITE)
            sh.text(*c, "M", 7, True, anchor="m", take=False)
            sh.taken.append((c[0] - 7 * k, c[1] - 7 * k, c[0] + 7 * k, c[1] + 7 * k))
            _put(sh, c, "GAS METER", D.BLACK, k)
    _labels(sh, runs, k)


def sheet(sh, B, S, info, l):
    import drawmep
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    right = max(400 * k, (x1 - x0) * .3)
    X1 = x1 - right - 20 * k
    q, food = study(B), restaurant.is_one(r["type"] for r in B.R.values())
    on = [f for f in B.floors if pipes(B, f["id"], ("DG-GAS",))]
    b = B.box
    past = [B.E[i]["p"] for i, r in B.R.items() if r["type"] == "DG-GMETER"]
    past += [p for i, r in B.R.items() if r["type"] in ("DG-OUT", "DG-MINO") for p in r["plan"]["poly"]]
    step = D.stoops(B, B.main[0])
    b = (min(b[0], *(p[0] for p in past)) - 2.5, min(b[1] - step.get("bottom", 0), *(p[1] for p in past)) - 2, max(b[2], *(p[0] for p in past)) + 2.5, max(b[3] + step.get("top", 0), *(p[1] for p in past)) + 1.5)
    vents = [e["path"] for e, _ in pipes(B, kinds=("DG-FVENT",))]
    n = len(on) + 1
    cols = [[(x0 + (X1 - x0) * j / c + 4 * k, y0 + (y1 - y0) * i / rws + 4 * k, x0 + (X1 - x0) * (j + 1) / c - 4 * k, y0 + (y1 - y0) * (i + 1) / rws - 2 * k) for i in range(rws) for j in range(c)] for c, rws in ((n, 1), (1, n), (2, 2)) if c * rws >= n]
    boxes = max(cols, key=lambda c: drawmep._place(sh, c[0], b, S["plan_scale"], D)[2])
    for j, (f, bx) in enumerate(zip(on, boxes), 1):
        X, label, _ = drawmep._place(sh, bx, b, S["plan_scale"], D)
        plan(sh, X, B, f, D)
        if f not in B.below:
            D.room_names(sh, X, B, f, area=False, color=D.MID)
        sh.view_title(bx[0] + 4 * k, bx[3] - 14 * k, j, f"{f['name']} gas piping" if len(B.floors) > 1 else "Gas piping plan", label)
    diagram(sh, B, boxes[len(on)], D)
    sh.view_title(boxes[len(on)][0] + 4 * k, boxes[len(on)][3] - 14 * k, n, "Gas piping diagram", None)
    nx = x1 - right
    rows = [[r["name"], r["where"], f"{r['mbh']:,.0f}", f"{r['feet']:,.0f}", r["size"].replace(" in", '"')] for r in q["rows"]]
    y, _ = D.table(sh, nx, y0, right, "Gas appliances", ["Appliance", "Where", "MBH", "Feet from meter", "Last pipe"], [*rows, ["Total", "", f"{q['mbh']:,.0f}", "", ""]], [2.1, 1.7, .8, 1.5, 1.1], y1)
    row = max(10, math.ceil(round(q["run"], 1) / 10) * 10)
    y = sh.para(nx, y + 8 * k, f"MBH: thousand Btu an hour. The longest run is {q['run']:,.0f} ft, so every pipe is sized for {row} ft.", right, S["small"]) + 12 * k
    y, _ = D.table(sh, nx, y, right, f"What steel pipe carries over {row} ft", ["Size", "MBH", "Feet drawn"], [[s.replace(" in", '"'), f"{capacity(s, row):,.0f}", f"{q['feet'][s]:,.0f}" if s in q["feet"] else "-"] for s in list(STEEL)[:max(4, 1 + max(list(STEEL).index(s) for s in q["feet"]))]], [1, 1, 1.2], y1)
    y = drawmep.pricelist(sh, B, nx, y + 14 * k, right, y1 - 260 * k, lambda t: t.get("sys") in ("Gas", "Flue"), D)
    sh.notes(nx, y + 14 * k, right, "Gas notes", [
        "All of this is laid out by rule for a first estimate. A licensed plumber designs and sizes the real system from the chosen appliances and tests it before it is covered.",
        "Sizes are for natural gas under 2 psi, 0.60 gravity and a loss of 0.5 in of water, by the longest length method. The gas company confirms the pressure at the meter.",
        "The inputs are usual ones" + (" for equipment of this kind. The kitchen supplier's list decides." if food else ". Each furnace is sized at " + str(HEAT) + " Btu an hour for a square foot, not by a heat loss calculation."),
        "Every appliance has a shutoff valve in the same room. Bond the pipe, and keep it out of ducts and chimneys.",
        *(["The water heater vents up through the roof. When the fire suppression over the cook line trips, a valve in the pipe to it shuts off the gas.", "Gas to the rooftop units and the makeup air unit is not drawn, sized or priced here. It can make the meter and the main larger."] if food else ["The water heater is a kind with a fan that vents through the wall. Each furnace burns air from outside, not from the house: one plastic pipe brings it in and one beside it vents, " + ("up through the roof with the vent ending above the air pipe" if all(p[0][:2] == p[-1][:2] for p in vents) else "out through the wall" if not any(p[0][:2] == p[-1][:2] for p in vents) else "through the roof from the attic and through the wall from below") + ". The price of the furnace covers both. The maker's table sets their size and how far apart they end."]),
        *(["In the garage, set each burner at least 18 in above the floor and guard the appliances from cars."] if any(r["where"] == "Garage" for r in study(B)["rows"]) else []),
        "The meter is drawn where it clears doors, windows and the outdoor units. The gas company chooses the place. Its line from the street is not drawn or priced."], bottom=y1)


KEYS = {"gas": sheet}
