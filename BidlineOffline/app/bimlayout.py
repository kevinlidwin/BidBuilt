"""Lays out a whole duct or pipe system on one level: from where it starts to every outlet or fixture it serves, with a main,
branches off it and a drop to each one, every piece sized by the flow past it.

Air comes from the size of the room each outlet is in, or from the airflow typed on the outlet. Duct is sized for an even
pressure loss per foot. Water is sized by speed from the likely demand of the fixtures past each piece, drains by the fixture
load a pipe of each size usually carries. These are sizes for a first estimate: a mechanical or plumbing designer has to
calculate the real system."""
import math
import re

import bimgeom as G
import bimmep

AIR, WATER, DRAIN = "air", "water", "drain"
SYSTEMS = {
    "supply": {"name": "Supply air", "flow": AIR, "type": "M-DUCT-2414", "small": "M-FLEX", "outlet": "I-DIFF"},
    "return": {"name": "Return air", "flow": AIR, "type": "M-DUCT-RA", "outlet": "I-GRILLE"},
    "exhaust": {"name": "Exhaust air", "flow": AIR, "type": "M-DUCT-EA", "outlet": "I-EXH"},
    "cold": {"name": "Cold water", "flow": WATER, "type": "P-CU-CW"},
    "hot": {"name": "Hot water", "flow": WATER, "type": "P-CU-HW"},
    "waste": {"name": "Sanitary", "flow": DRAIN, "type": "P-SAN-PVC"},
}
# what a fixture asks of the pipes, in fixture units: (name, cold, hot, drain, smallest drain in inches), in a home and in a public building
FIXTURES = (
    ("wc", r"water closet|toilet|\bwc\b", (2.5, 0, 3, 3), (10, 0, 4, 3)),
    ("urinal", r"urinal", (2.5, 0, 2, 2), (5, 0, 2, 2)),
    ("shower", r"shower|bath ?tub|\btub\b", (1.5, 1.5, 2, 2), (3, 3, 2, 2)),
    ("lav", r"lavator|basin|\blav\b", (.75, .75, 1, 2), (1.5, 1.5, 1, 2)),
    ("sink", r"sink", (1.5, 1.5, 2, 2), (3, 3, 3, 2)),
    ("drain", r"floor drain", (0, 0, 2, 2), (0, 0, 2, 2)),
    ("heater", r"water heater", (0, 0, 0, 0), (0, 0, 0, 0)),
)
SPEED = {"cold": 8.0, "hot": 5.0}                       # feet per second
CARRIES = ((2, 6), (3, 20), (4, 160), (6, 620))         # drain: inches, fixture units on a level run
SLOPE = 1 / 48                                          # a quarter inch a foot
STEP = 2.0                                              # duct sides come in even inches
NO_AIR = re.compile(r"stair|shaft|elevator|closet|storage|\bcl\b", re.I)
WET = re.compile(r"toilet|bath|restroom|powder|janitor|shower|\bwc\b", re.I)


class LayoutError(ValueError):
    pass


# ---------------------------------------------------------------- sizes
def round_duct(cfm, loss=.08):
    """Diameter, inches, of smooth metal duct that loses `loss` inches of water per 100 ft."""
    return (.109136 * cfm ** 1.9 / loss) ** (1 / 5.02)


def same_as(w, d):
    """The round duct that a w x d rectangular one works like."""
    return 1.30 * (w * d) ** .625 / (w + d) ** .25


def duct_size(cfm, deep=14.0, loss=.08):
    """The rectangular duct with the least metal, no deeper than `deep` and no wider than four times its depth where that can be."""
    need = round_duct(cfm, loss)
    best = None
    d = 6.0
    while d <= max(deep, 6) + .01:
        w = d
        while same_as(w, d) < need or cfm / (w * d / 144) > 1800:
            w += STEP
        k = (w > 4 * d, w + d, w)
        if best is None or k < best[0]:
            best = (k, w, d)
        d += STEP
    return best[1], best[2]


def demand(units, valves):
    """Likely gallons a minute for a group of fixtures: many fixtures are not used at once. A curve of BidLine's own through the
    usual values, for tank fixtures and for flush valves."""
    if units <= 0:
        return 0.0
    return 10.7 * units ** .4 if valves else max(min(units, 3.0), 1.47 * units ** .735)


def pipe_size(kind, units, valves, least=0.0):
    if kind == "waste":
        return next((n for n, c in CARRIES if n >= least and units <= c), 6)
    gpm = demand(units, valves)
    # inside diameter: 2.448 x speed x inches squared = gallons a minute
    return max(least, .5, math.sqrt(gpm / (2.448 * SPEED[kind])))


def inches(z):
    """A listed size as a number: its nominal size where the name gives one."""
    m = re.match(r"(?:(\d+)-)?(\d+)(?:/(\d+))? in$", z["n"])
    return int(m[1] or 0) + int(m[2]) / int(m[3] or 1) if m else z.get("dia") or z.get("w") or 0


def listed(t, inch):
    """The size in a type's list that is large enough, or its largest."""
    S = sorted(t["sizes"], key=inches)
    return next((z["n"] for z in S if inches(z) >= inch * .97), S[-1]["n"])


# things that stand beside a fixture and carry its name, but take no water
BESIDE = re.compile(r"\b(bars?|partitions?|stalls?|screens?|paper|holders?|dispensers?|mirrors?|accessor(y|ies)|cabinets?|vanity (base|top)|countertops?|shel(f|ves)|hooks?|rods?|curtains?|doors?|enclosures?|seats?|signs?)\b", re.I)


def fixture(t):
    if BESIDE.search(t["name"]) and not any(c[0].startswith("PL-") for c in t.get("cost") or []):
        return None
    n = f"{t['name']} {t['id'].replace('I-', '')}"
    return next((k for k, rx, *_ in FIXTURES if re.search(rx, n, re.I)), None)


def serves(sysn, t):
    """Whether an item of this type belongs to the system."""
    if t["kind"] != "item":
        return False
    s = SYSTEMS[sysn]
    if s["flow"] == AIR:
        if t.get("feed"):
            return t["feed"]["kind"] == "duct" and t["feed"]["sys"] == s["name"]
        n = t["name"].lower()
        if not re.search(r"diffuser|grille|grill\b|register", n):
            return False
        is_ = "exhaust" if re.search(r"exhaust|extract", n) else "return" if "return" in n else "supply"
        return is_ == sysn
    k = fixture(t)
    row = next((r for r in FIXTURES if r[0] == k), None)
    if not row or k == "heater":
        return sysn == "cold" and k == "heater"
    return row[3][("cold", "hot", "waste").index(sysn)] > 0


# ---------------------------------------------------------------- the route
def _near_groups(V, tol):
    """Values split where they are further apart than tol from the first of the group."""
    out = []
    for i in sorted(range(len(V)), key=lambda i: V[i]):
        if out and V[i] - V[out[-1][0]] <= tol:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def _tree(P, load, start, axis, c, tol):
    """A main along `axis` at offset c, branches square to it. [(from, to, what it carries: item numbers, "main"/"branch"/"tap")],
    each piece pointing away from the start."""
    a, b = axis, 1 - axis
    at = lambda s, t: (s, t) if a == 0 else (t, s)
    out, every = [], list(range(len(P)))
    s0 = start[a]
    if abs(start[b] - c) > .05:
        out.append((tuple(start), at(s0, c), every, "main"))
    stops = []
    for side in (1, -1):
        mine = [i for i in every if (P[i][b] - c) * side > tol / 2]
        for g in _near_groups([P[i][a] for i in mine], tol):
            g = [mine[k] for k in g]
            s = sorted(P[i][a] for i in g)[len(g) // 2]
            if abs(s - s0) < 1.0:                       # a branch right at the start leaves the main there
                s = s0
            stops.append((s, g, side))
    for i in every:                                     # right beside the main
        if abs(P[i][b] - c) <= tol / 2:
            stops.append((P[i][a], [i], 0))
    for way in (1, -1):
        far = sorted((x for x in stops if (x[0] - s0) * way > .05), key=lambda x: (x[0] - s0) * way)
        here = s0
        for k, (s, _, _) in enumerate(far):
            if abs(s - here) > .02:
                out.append((at(here, c), at(s, c), [i for x in far[k:] for i in x[1]], "main"))
                here = s
    for s, g, side in stops:
        if not side:
            i = g[0]
            out.append((at(s, c), P[i], [i], "tap"))
            continue
        g = sorted(g, key=lambda i: (P[i][b] - c) * side)
        here = c
        for k, i in enumerate(g):
            t = P[i][b]
            if abs(t - here) > .05:
                out.append((at(s, here), at(s, t), g[k:], "branch"))
                here = t
            out.append((at(s, here), P[i], [i], "tap"))
    return out


def _outside(a, b, outline):
    """Feet of a piece that run outside the building."""
    if not outline:
        return 0.0
    L = math.dist(a, b)
    n = max(1, int(L / 2))
    return L * sum(not any(G.inside((a[0] + (b[0] - a[0]) * (k + .5) / n, a[1] + (b[1] - a[1]) * (k + .5) / n), o) for o in outline) for k in range(n)) / n


def lean(model, level):
    """The angle the walls of a level mostly run at, 0 to 90 degrees, in radians, so runs go along them."""
    by = {}
    for w in model["els"]:
        if w["kind"] == "wall" and w["level"] == level and not w.get("bulge"):
            dx, dy = w["b"][0] - w["a"][0], w["b"][1] - w["a"][1]
            k = round(math.degrees(math.atan2(dy, dx)) % 90, 1) % 90
            by[k] = by.get(k, 0) + math.hypot(dx, dy)
    return math.radians(max(by, key=by.get)) if by else 0.0


def route(P, load, start, outline, tol, weigh, turn=0.0):
    """The main and branches that take the least pipe or duct, weighed by size, and stay in the building."""
    if turn:
        c, s = math.cos(turn), math.sin(turn)
        flat = lambda p: (p[0] * c + p[1] * s, p[1] * c - p[0] * s)
        back = lambda p: (p[0] * c - p[1] * s, p[0] * s + p[1] * c)
        return [(back(a), back(b), g, k) for a, b, g, k in route([flat(p) for p in P], load, flat(start), [[flat(p) for p in o] for o in outline], tol, weigh)]
    best = None
    for axis in (0, 1):
        V = sorted(p[1 - axis] for p in P)
        mid = [(x + y) / 2 for x, y in zip(V, V[1:]) if y - x > tol]
        for c in sorted({round(x, 2) for x in [start[1 - axis], V[len(V) // 2], sum(V) / len(V), *V, *mid]}):
            t = _tree(P, load, start, axis, c, tol)
            cost = sum(math.dist(a, b) * weigh(sum(load[i] for i in g)) * (3.0 if k == "main" and _outside(a, b, outline) > 1 else 1.0) for a, b, g, k in t)
            cost += sum(4.0 * _outside(a, b, outline) * weigh(sum(load[i] for i in g)) for a, b, g, k in t if k != "tap")
            if best is None or cost < best[0] - 1e-6:
                best = (cost, t)
    return best[1]


# ---------------------------------------------------------------- outlets where a room has none
def outlets(sysn, spaces, model, T, level):
    """Air outlets for the rooms that have none of this system, evenly spaced."""
    names = {e["id"]: e.get("name") or "" for e in model["els"] if e["kind"] == "room"}
    stood = {e["id"] for e in model["els"] if e["kind"] == "room" and e.get("phase") == "old"}
    if any(s.get("room") and s["room"] not in stood for s in spaces):      # beside new rooms, the existing ones keep the air they have
        spaces = [s for s in spaces if s.get("room") not in stood]
    here = [e for e in model["els"] if e["kind"] == "item" and e["level"] == level]
    have = [e["p"] for e in here if serves(sysn, T[e["type"]])]
    any_ = [e["p"] for e in here if re.search(r"diffuser|grille|register", T[e["type"]]["name"], re.I)]
    out = []
    for s in spaces:
        n = names.get(s.get("room"), "")
        if s["area"] < 35 or NO_AIR.search(n) or any(G.inside(p, s["poly"]) for p in have):
            continue
        if sysn == "exhaust":
            if not WET.search(n) and not any(fixture(T[e["type"]]) == "wc" and G.inside(e["p"], s["poly"]) for e in here):
                continue
            rows = bimmep.layout(s["poly"], 400, 40)[0]
        elif sysn == "return":
            if s["area"] < 80 or WET.search(n):
                continue
            rows = bimmep.layout(s["poly"], 900, 40)[0]
        else:
            rows = bimmep.layout(s["poly"], 225, 16)[0]
        for r in rows:
            for p in r:
                q = list(p)
                for dx, dy in ((0, 0), (3, 0), (-3, 0), (0, 3), (0, -3), (3, 3), (-3, -3)):      # not on top of another outlet
                    q = [round(p[0] + dx, 3), round(p[1] + dy, 3)]
                    if G.inside(q, s["poly"]) and all(math.dist(q, o) > 2.5 for o in any_):
                        break
                any_.append(q)
                out.append({"kind": "item", "type": SYSTEMS[sysn]["outlet"], "level": level, "p": q, "rot": 0})
    return out


def airflow(sysn, items, spaces, T, rate):
    """Cubic feet a minute at each outlet: typed on it, or its share of its room."""
    room = [next((k for k, s in enumerate(spaces) if G.inside(e["p"], s["poly"])), None) for e in items]
    out = []
    for e, k in zip(items, room):
        if e.get("cfm"):
            out.append(float(e["cfm"]))
        elif k is None:
            out.append(200.0)
        elif sysn == "exhaust":
            out.append(max(70.0, 5 * math.ceil(spaces[k].get("wcs", 0) * 70 / room.count(k) / 5)))
        else:
            typed = sum(float(o["cfm"]) for o, r in zip(items, room) if r == k and o.get("cfm"))
            left = sum(r == k and not o.get("cfm") for o, r in zip(items, room))
            out.append(max(30.0, 5 * math.ceil((spaces[k]["area"] * rate - typed) / left / 5 - 1e-6)))
    return out


# ---------------------------------------------------------------- all together
def lay(model, sol, T, level, sysn, start, only=None, place=False, z=None, deep=14.0, loss=.08, rate=1.0, public=False, comes="", replace=False, way=None, rise=None):
    """Everything to add for one system on one level. start: [x, y] of the unit, riser or stack; only: ids of the outlets or
    fixtures to serve, or None for all; z: height above the floor, or None to pick one that clears the other runs; comes: "up" or
    "down" where the start is a riser to the level above or below; rise: the height it starts from, for a unit that stands under or
    over its ducts; way: another way to find the route, called like route(); replace: take out this system's runs on the level first.
    Returns {"els", "set": {outlet id: airflow}, "drop": ids to take out, "report"}."""
    s = SYSTEMS[sysn]
    main, small = T[s["type"]], T.get(s.get("small"))
    lv = sorted(model["levels"], key=lambda l: l["elev"])
    k = next(i for i, l in enumerate(lv) if l["id"] == level)
    high = lv[k + 1]["elev"] - lv[k]["elev"] if k + 1 < len(lv) else 10.0
    spaces = [dict(x) for x in sol["spaces"] if x["level"] == level]
    outline = [x["poly"] for x in sol.get("shells") or [] if x.get("level") == level]
    fam = (main["kind"], main["sys"])
    old = [e for e in model["els"] if e["kind"] in ("duct", "pipe") and e["level"] == level and bimmep.family(T[e["type"]]) == fam]
    fed = [] if replace else old
    gone = {e["id"] for e in old} if replace else set()
    items = [e for e in model["els"] if e["kind"] == "item" and e["level"] == level and serves(sysn, T[e["type"]]) and (only is None or e["id"] in only)]
    wcs = [e["p"] for e in model["els"] if e["kind"] == "item" and e["level"] == level and fixture(T[e["type"]]) == "wc"]
    for x in spaces:
        x["wcs"] = sum(G.inside(p, x["poly"]) for p in wcs)
    new = outlets(sysn, spaces, model, T, level) if place and s["flow"] == AIR else []
    if fed and only is None:                    # already on a run of this system
        reach = [(math.dist(p, e["p"]), e["id"]) for r in fed for p in r["path"] for e in items]
        on = {i for d, i in reach if d < 1.0}
        items = [e for e in items if e["id"] not in on]
    todo = items + new
    if not todo:
        air, name = s["flow"] == AIR, "waste" if s["flow"] == DRAIN else s["name"].lower()
        if fed:
            raise LayoutError(f"Every one of the {'air outlets' if air else 'fixtures'} here is already connected.")
        if air and place and only is None:      # outlets were asked for and no room took one
            raise LayoutError("Exhaust air is laid out from rooms with a toilet, and there is none on this level. Place the toilets with Item first, or an exhaust grille where air should go out." if sysn == "exhaust" and spaces
                              else "No walls close a room on this level, so there is nowhere to put the outlets. Close the walls, or place outlets with Item.")
        raise LayoutError(f"There are no {'air outlets' if air else 'fixtures'} on this level for {name}. " + ("Set Outlets to “Add where a room has none”, or place them with Item." if air else "Place them with Item first."))
    if len(todo) > 1500:
        raise LayoutError("That is more than 1,500 outlets. Select part of the level.")
    P = [tuple(e["p"]) for e in todo]
    start = tuple(float(x) for x in start)
    air = s["flow"] == AIR
    if air:
        load = airflow(sysn, todo, spaces, T, rate)
    else:
        col = ("cold", "hot", "waste").index(sysn)
        rows = [next(r for r in FIXTURES if r[0] == fixture(T[e["type"]])) for e in todo]
        load = [r[3 if public else 2][col] for r in rows]
        heat = {i for i, r in enumerate(rows) if r[0] == "heater"}
        if heat:                                 # a heater takes what the hot side of its level uses
            hot = sum(next((r[3 if public else 2][1] for r in FIXTURES if r[0] == fixture(T[e["type"]])), 0) for e in model["els"] if e["kind"] == "item" and e["level"] == level)
            for i in heat:
                load[i] = max(2.0, hot / len(heat))
        side = {"cold": -.3, "hot": .3, "waste": 0.0}[sysn]
        P = [(p[0] + side * math.cos(math.radians(float(e.get("rot") or 0))), p[1] + side * math.sin(math.radians(float(e.get("rot") or 0)))) for p, e in zip(P, todo)]
    valve = lambda g: public and any(rows[i][0] in ("wc", "urinal") for i in g)
    least = lambda g: max([rows[i][3 if public else 2][3] for i in g]) if sysn == "waste" else 1.0 if valve(g) and any(rows[i][0] == "wc" for i in g) else 0.0
    weigh = (lambda q: round_duct(max(q, 30), loss)) if air else (lambda q: 1.0 + .5 * math.log1p(q))
    tree = (way or route)(P, load, start, outline, 5.0 if air and small else 3.0 if air else 1.5, weigh, lean(model, level))

    # sizes, from the start outward; a duct keeps its size until a smaller one saves a tenth of the metal
    sized, before = [], {}
    key = lambda p: (round(p[0], 2), round(p[1], 2))
    for a, b, g, kind in tree:
        q = sum(load[i] for i in g)
        if air:
            if kind == "tap" and small:
                sz = {"type": small["id"], "size": listed(small, round_duct(q, loss)), "flex": True}
            else:
                w, d = duct_size(q, deep, loss)
                was = before.get(key(a))
                if was and w + d > .9 * sum(was) and w + d <= sum(was):
                    w, d = was
                before[key(b)] = (w, d)
                sz = {"type": main["id"], "w": round(w / 12, 4), "d": round(d / 12, 4)}
        else:
            sz = {"type": main["id"], "size": listed(main, pipe_size(sysn, q, valve(g), least(g)))}
        sized.append((a, b, g, kind, sz))

    far = {key(start): 0.0}                      # feet from the start, for the slope of a drain
    for a, b, *_ in sized:
        far.setdefault(key(b), far.get(key(a), 0.0) + math.dist(a, b))
    drain = sysn == "waste"
    slope = SLOPE if drain else 0.0
    over = None
    if z is None:
        z = _clear(model, sol, T, level, sized, high, sysn, gone, over := max(float(e["z"] if e.get("z") is not None else T[e["type"]].get("z") or 0) + T[e["type"]]["h"] for e in todo))
    zat = lambda p: round(z + slope * far.get(key(p), 0.0), 4)
    if drain and only is None and z < 0:
        z = round(min(z, -.6 - slope * max(far.values())), 3)          # the far end stays under the floor

    els, i = [], 0
    base = {"kind": main["kind"], "level": level}
    end = [[start[0], start[1], zat(start)]]
    if comes == "up":
        end = [[start[0], start[1], round(high, 4)]]
    elif comes == "down" and k:
        end = [[start[0], start[1], round(lv[k - 1]["elev"] - lv[k]["elev"], 4)]]
    elif comes == "down":
        end = [[start[0], start[1], round(min(z, 0.0), 4)]]
    if rise is not None:
        end = [[start[0], start[1], round(rise, 4)]]
    if abs(end[0][2] - zat(start)) > .05:        # the riser it starts from
        first = next((x[4] for x in sized if key(x[0]) == key(start) and x[3] != "tap"), None)
        q = sum(load)
        if air:
            w, d = duct_size(q, deep, loss)
            first = {"type": main["id"], "w": round(w / 12, 4), "d": round(d / 12, 4)}
        else:
            every = list(range(len(P)))
            first = {"type": main["id"], "size": listed(main, pipe_size(sysn, q, valve(every), least(every)))}
        els.append({**base, **first, "path": [list(start), list(start)], "zs": [end[0][2], zat(start)], "z": end[0][2], "shut": end})
        end = []
    line = []                                    # straight pieces of one size become one run
    for a, b, g, kind, sz in sized:
        if kind == "tap":
            continue
        if math.dist(a, b) < .02:
            continue
        u = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
        got = next((r for r in line if r["sz"] == sz and key(r["b"]) == key(a) and r["u"][0] * u[0] + r["u"][1] * u[1] > .999), None)
        if got:
            got["b"] = b
        else:
            line.append({"a": a, "b": b, "u": u, "sz": sz})
    r2 = lambda p: [round(p[0], 3), round(p[1], 3)]
    for r in line:
        e = {**base, **r["sz"], "path": [r2(r["a"]), r2(r["b"])], "z": zat(r["a"])}
        if abs(zat(r["a"]) - zat(r["b"])) > .01:
            e["zs"] = [zat(r["a"]), zat(r["b"])]
        if end and key(r["a"]) == key(start):
            e["shut"], end = end, []
        els.append(e)
    for a, b, g, kind, sz in sized:              # from the branch over to each outlet or fixture, then up or down to it
        if kind != "tap":
            continue
        e, t = todo[g[0]], T[todo[g[0]]["type"]]
        bottom = float(e["z"] if e.get("z") is not None else t.get("z") or 0)
        to = bottom + t["h"] if air else bottom + .1 if drain else bottom + min(t["h"] * .6, 3.5)
        path, zs = [r2(a)], [zat(a)]
        if math.dist(a, b) > .06:
            path.append(r2(b))
            zs.append(zat(a))
        if abs(to - zat(a)) > .06:
            path.append(path[-1])
            zs.append(round(to, 3))
        if len(path) < 2:
            continue
        sz = {k: v for k, v in sz.items() if k != "flex"}
        els.append({**base, **sz, "path": path, "zs": zs, "z": zs[0], "shut": [[*path[-1], zs[-1]]] + ([[*path[0], zs[0]]] if end and key(a) == key(start) else [])})
    feet = {}
    for e in els:
        zs = e.get("zs") or [e["z"]] * len(e["path"])
        t = T[e["type"]]
        n = bimmep.part(e, t)["name"]
        name = f"Flexible, {n}" if t.get("flex") else n
        feet[name] = feet.get(name, 0) + sum(math.dist((*p, x), (*q, y)) for p, q, x, y in zip(e["path"], e["path"][1:], zs, zs[1:]))
    report = {"system": s["name"], "flow": s["flow"], "outlets": len(todo), "placed": len(new), "total": round(sum(load)), "gpm": 0 if air or drain else round(demand(sum(load), valve(range(len(P)))), 1),
              "z": round(z, 3), "feet": [[n, round(v, 1)] for n, v in feet.items()], "meets": _meets(model, T, level, sized, z, gone, slope), "out": round(sum(_outside(a, b, outline) for a, b, g, kind, _ in sized if kind != "tap"), 1), "joined": len(fed)}
    if air and (n := _beams(model, sol, T, level, sized, z)):
        report["beams"] = n[0]
        report["room"] = max(0, math.floor((n[1] - over - .1) * 6) * 2) if over is not None else 0      # inches free over the outlets and under the beams, in even inches
    if air:
        w, d = max(((z["w"], z["d"]) for *_, z in sized if "w" in z), default=(0, 1))
        if w > 6 * d:                            # more air than one duct of this depth can sensibly carry
            report["wide"] = f"{w * 12:.0f} x {d * 12:.0f} in"
        # True where there is no room for the duct between the outlets and the floor above
        report["low"] = z - max((x[4].get("d") or 0 for x in sized), default=0) / 2 < min(float(e["z"] if e.get("z") is not None else T[e["type"]].get("z") or 0) for e in todo)
    if air:
        for e, q in zip(new, load[len(items):]):
            e["cfm"] = q
    return {"els": new + els, "set": {e["id"]: q for e, q in zip(items, load)} if air else {}, "drop": sorted(gone), "report": report}


def _meets(model, T, level, sized, z, gone, slope=0.0):
    """How many of the ducts and pipes that are already there the new main and branches would run into."""
    n = 0
    for e in model["els"]:
        if e["kind"] not in ("duct", "pipe") or e["level"] != level or e["id"] in gone:
            continue
        s = bimmep.part(e, T[e["type"]])
        H = bimmep.heights(e)
        hit = False
        for p, q, x, y in zip(e["path"], e["path"][1:], H, H[1:]):
            for a, b, g, kind, sz in sized:
                if hit or kind == "tap" or math.dist(a, b) < .1 or e["kind"] == T[sz["type"]]["kind"] == "pipe" and math.dist(p, q) < .1:
                    continue                    # the last: a pipe steps around another one's drop
                o = bimmep.part({**sz, "path": []}, T[sz["type"]])
                if min(x, y) - (s["d"] + o["d"]) / 2 >= z + slope * 60 or max(x, y) + (s["d"] + o["d"]) / 2 <= z:
                    continue
                hit = _apart(a, b, p, q) < (s["w"] + o["w"]) / 2
        n += hit
    return n


def _beams(model, sol, T, level, sized, z):
    """The beams that ducts at this height would cut through: (how many, the lowest underside over the floor), or None. Open-web
    joists leave room for them."""
    elev, n, low = next(l["elev"] for l in model["levels"] if l["id"] == level), 0, 1e6
    for e in model["els"]:
        r = sol["els"].get(e["id"]) if e["kind"] == "beam" else None
        if not r or r.get("ph") == "demo" or T[e["type"]].get("web") or r["z"][1] < elev + 4:
            continue
        lo, hi = r["z"][0] - elev, r["z"][1] - elev
        if any(kind != "tap" and sz.get("d") and z - sz["d"] / 2 < hi - .02 and z + sz["d"] / 2 > lo + .02 and math.dist(a, b) > .1 and _apart(a, b, e["a"], e["b"]) < .05 for a, b, g, kind, sz in sized):
            n, low = n + 1, min(low, lo)
    return (n, low) if n else None


def _apart(a, b, p, q):
    """The gap between two straight pieces in plan."""
    side = lambda u, v, w: (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])
    if side(a, b, p) * side(a, b, q) < 0 and side(p, q, a) * side(p, q, b) < 0:
        return 0.0

    def to(u, v, w):
        dx, dy = v[0] - u[0], v[1] - u[1]
        L = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((w[0] - u[0]) * dx + (w[1] - u[1]) * dy) / L)) if L else 0.0
        return math.dist((u[0] + t * dx, u[1] + t * dy), w)
    return min(to(a, b, p), to(a, b, q), to(p, q, a), to(p, q, b))


def _clear(model, sol, T, level, sized, high, sysn, gone, over):
    """The first height under the floor above where the new runs go through no other run. Ducts stay over the outlets."""
    if sysn == "waste":
        return -1.0
    air = SYSTEMS[sysn]["flow"] == AIR
    deep = max(z.get("d") or 0 for *_, z in sized) if air else 0
    top = high - .75 - deep / 2
    step, low = (.25, over + deep / 2 + .1) if air else (.25, 7.5)
    tries = [round(top - k * step, 3) for k in range(24) if top - k * step >= min(top, low)]
    if air and low < tries[-1] - .02:
        tries.append(round(low, 3))              # right over the outlets
    return min(tries, key=lambda h: (_meets(model, T, level, sized, h, gone) + (2 * _beams(model, sol, T, level, sized, h)[0] if air and _beams(model, sol, T, level, sized, h) else 0), tries.index(h)))
