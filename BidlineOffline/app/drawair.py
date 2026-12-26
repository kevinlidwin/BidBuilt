"""The heating and cooling of a building that BidLine lays out, and the sheets that show it.

units() puts the equipment in the model and ducts() the registers, thermostats, ducts, refrigerant lines and vents. They are real
objects, priced by the same rule as everything else in the model, so what the sheets count is what the estimate counts.

A house gets a split heat pump for its first floor and, with two stories, a second one in the attic for the floor under the roof,
so no large duct has to climb through the rooms. A store or an office gets rooftop units, each with its own part of the floor.
Unit sizes come from the floor area and duct sizes from bimlayout.lay(). It is laid out by rule for a first estimate: a mechanical
designer has to work out the loads, and every sheet says so.

Lengths are feet, air is in cubic feet a minute (CFM)."""
import collections
import math
import re

import bim
import bimlayout as L
import bimmep
import bimroof
import drawclear
import clinic
import restaurant

G = bim.G
_t = lambda id_, kind, name, color, cost, **k: {"id": id_, "kind": kind, "name": name, "color": color, "cost": cost, **k}
_flex = lambda id_, name, cost: _t(id_, "duct", name, "#7FB9E6", cost(8), dia=8, sys="Supply air", flex=True, size="8 in", sizes=[{"n": f"{d} in", "dia": d, "cost": cost(d)} for d in (6, 8, 12)])
_metal = lambda id_, name, color, sys_, wrap: _t(id_, "duct", name, color, [["HV-DUCT", "lb", 1], *([["HV-DUCT-INS", "surface", 1]] if wrap else [])], w=14, d=8, sys=sys_)
SUPPLY, RETURN = "Supply air", "Return air"
AIR = 400                       # CFM for a ton of cooling
HOUSE_SF = 600                  # floor area a ton serves in a house
SHOP_CFM = 1.0                  # CFM a square foot in a store or an office
EACH = 110                      # CFM a house register gives, at most about
SPLITS = (1.5, 2, 2.5, 3, 3.5, 4, 5)
ROOFTOP = {3: "HV-RTU3", 5: "HV-RTU", 10: "HV-RTU10"}
DRY = re.compile(r"garage|closet|basement$|mechanical|storage|utility|stair$", re.I)      # no register: a closet, or a space that is not finished
HOUSE = [
    _t("DG-REG", "item", "Supply register, 4 x 12 in", "#4C9BD6", [["HV-RESREG", "count", 1]], w=1, d=.35, h=.1, z=0, sys="HVAC", feed={"kind": "duct", "sys": SUPPLY, "reach": 3, "dia": 6}),
    _t("DG-RET", "item", "Return grille, 20 x 20 in, with filter", "#E08A3C", [["HV-GRILLE", "count", 1]], w=1.7, d=1.7, h=.1, z=0, sys="HVAC", feed={"kind": "duct", "sys": RETURN, "reach": 3, "dia": 14}),
    _t("DG-OUT", "item", "Outdoor unit on a pad, priced with its air handler", "#C9CED2", [], w=2.7, d=2.7, h=2.8, z=0, sys="HVAC"),
    _t("DG-DVENT", "item", "Dryer vent, 4 in, with wall cap", "#8FA35A", [["HV-DRYERVENT", "count", 1]], w=.4, d=.4, h=.4, z=1, sys="HVAC"),
    _t("DG-RVENT", "item", "Range hood duct to the outside", "#8FA35A", [["HV-RANGEVENT", "count", 1]], w=.6, d=.4, h=.5, z=7, sys="HVAC"),
    _flex("DG-FLEX", "Flexible duct, insulated", lambda d: [[f"HV-FLEX{d}", "length", 1]]),
    _metal("DG-DUCT-RA", "Return duct, sheet metal, insulated", "#E08A3C", RETURN, True),
]
BOTH = [
    _t("DG-TSTAT", "item", "Thermostat", "#F4F6F7", [["HV-TSTAT", "count", 1]], w=.4, d=.1, h=.4, z=4.5, sys="HVAC"),
    _metal("DG-DUCT-SA", "Supply duct, sheet metal, insulated", "#4C9BD6", SUPPLY, True),
]
FITOUT = [
    _flex("DG-RUNOUT", "Flexible runout, priced with its diffuser", lambda d: []),
    _metal("FT-DUCT-RA", "Return duct, sheet metal", "#E08A3C", RETURN, False),
    *[_t(f"FT-RTU{n}", "item", f"Rooftop unit, {n} ton, with roof curb", "#AEB7BD", [[c, "count", 1], ["HV-CURB", "count", 1]], w=w, d=d, h=h, z=.6, sys="HVAC") for (n, c), (w, d, h) in zip(ROOFTOP.items(), ((5.5, 3.8, 3), (7, 4.5, 3.8), (10, 6, 4.5)))],
]
ZONES = [                                                             # the rooms of a finished basement, each with its own unit
    _t("DG-MINI", "item", "Ductless heat pump, wall unit", "#F4F6F7", [["HV-MINISPLIT", "count", 1]], w=2.8, d=.75, h=1, z=6.4, sys="HVAC"),
    _t("DG-MINO", "item", "Outdoor unit for a wall unit, priced with it", "#C9CED2", [], w=2.7, d=1.2, h=2, z=0, sys="HVAC"),
    _t("DG-HEAT", "item", "Electric baseboard heater, 4 ft", "#D9903C", [["EL-BASEBOARD", "count", 1]], w=4, d=.25, h=.6, z=.05, sys="Power"),
]
UNITS = ("DG-AHU", "DG-AHA", "FT-RTU3", "FT-RTU5", "FT-RTU10")


def name_of(k, s):
    return k.E[s["room"]].get("name") or "" if s["room"] else ""


def served(k, level):
    """The rooms on a level that get air."""
    return [s for s in k.sol["spaces"] if s["level"] == level and s["room"] and s["area"] > 24 and not DRY.search(name_of(k, s))]


def nominal(area):
    return next((t for t in SPLITS if t >= area / HOUSE_SF - .1), SPLITS[-1])


def _box(e, t, grow=0.0):
    """The place an object takes in plan, turned to the nearest square angle."""
    w, d = e.get("w") or t["w"], e.get("d") or t["d"]
    if round((e.get("rot") or 0) / 90) % 2:
        w, d = d, w
    return (e["p"][0] - w / 2 - grow, e["p"][1] - d / 2 - grow, e["p"][0] + w / 2 + grow, e["p"][1] + d / 2 + grow)


def _hit(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ---------------------------------------------------------------- the equipment
def units(k):
    k.m["types"] += [dict(t) for t in BOTH + (HOUSE if k.house else FITOUT)]
    (house_units if k.house else roof_units)(k)


def house_units(k):
    ah = next((e for e in k.m["els"] if e.get("type") == "DG-AHU"), None)
    if not ah:
        return
    top, two = k.main[-1], len(k.main) > 1
    area = {l: sum(s["area"] for s in served(k, l)) for l in k.main}
    T = {t["id"]: t for t in k.m["types"]}
    pairs = [(ah, k.main[0])]
    T["DG-AHU"]["cost"] = [["HV-SPLIT", "count", nominal(area[k.main[0]])]]
    T["DG-AHU"]["name"] = f"Split heat pump, {nominal(area[k.main[0]]):g} ton, upright air handler"
    if k.gas:
        import drawgas
        k.furnace = {"DG-AHU": drawgas.furnace(area[k.main[0]]), "DG-AHA": drawgas.furnace(area[top])}
        burner = lambda t, how: (f"Gas furnace, {k.furnace[t]} MBH, {how}, with a {nominal(area[k.main[0] if t == 'DG-AHU' else top]):g} ton cooling coil", [["HV-FURNACE", "count", 1], ["HV-SPLIT", "count", nominal(area[k.main[0] if t == "DG-AHU" else top])]])
        T["DG-AHU"]["name"], T["DG-AHU"]["cost"] = burner("DG-AHU", "upright")
        T["DG-OUT"]["name"] = "Outdoor unit on a pad, priced with its cooling coil"
    if two:
        plate = k.z[k.lv[-1]["id"]] - k.z[top]
        hall = next((s for s in k.sol["spaces"] if s["level"] == top and name_of(k, s) == "Hall"), None) or served(k, top)[0]
        c = (sum(p[0] for p in hall["poly"]) / len(hall["poly"]), sum(p[1] for p in hall["poly"]) / len(hall["poly"]))
        spots = [(c[0] + dx, c[1] + dy) for dx in range(-8, 9) for dy in range(-8, 9)]
        room = lambda p: min(k.roof((p[0] + a * 2.2, p[1] + b * 1.2)) for a in (-1, 1) for b in (-1, 1)) - k.z[top] - plate
        fit = [p for p in spots if room(p) > 3.0]
        p = min(fit, key=lambda p: math.dist(p, c)) if fit else max(spots, key=room)
        t = nominal(area[top])
        k.m["types"].append(_t("DG-AHA", "item", f"Split heat pump, {t:g} ton, flat air handler in the attic", "#DDE1E3", [["HV-SPLIT", "count", t]], w=4.0, d=1.8, h=1.7, z=round(plate + .35, 3), sys="HVAC"))
        if k.gas:
            k.m["types"][-1]["name"], k.m["types"][-1]["cost"] = burner("DG-AHA", "flat in the attic")
        up = k.item("DG-AHA", top, p, z=round(plate + .35, 3), mark="Furnace 2" if k.gas else "Air handler 2")
        ah["mark"] = "Furnace 1" if k.gas else "Air handler 1"
        pairs.append((up, top))
    zones = walls_units(k) if k.below else []
    # the outdoor units on the ground beside the house, clear of doors, landings and window wells
    grade = lambda p: round(-1.4 if k.below else 0.0, 3)
    back = next((e for e in k.m["els"] if e.get("type") == "DG-STRIPR"), None)
    walls = []
    if k.below and back:                                              # the ground falls to the back, along the house or between two walls
        import drawbelow
        held = not any(e.get("type") == "DG-SLABW" for e in k.m["els"])
        u, v = sorted((back["a"][0], back["b"][0]))
        grade = lambda p: round(-drawbelow.ground(p[1] if not held or u < p[0] < v else 0, k.box[3], held) + .3, 3)
        walls = [(x - 4, k.box[3], x + 2.5, k.box[3] + 30) if x == u else (x - 2.5, k.box[3], x + 4, k.box[3] + 30) for x in (u, v)] if held else []
    shut = [r["plan"]["poly"] for i, r in k.sol["els"].items() if r["kind"] in ("floor", "stair", "item") and (k.E[i]["type"] in ("DG-STOOP", "DG-DECK") or r["kind"] == "stair" or r["kind"] == "item" and "well" in k.T[k.E[i]["type"]]["name"].lower())]
    shut = [(min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)) for q in shut] + walls
    inside = [s["poly"] for s in k.sol["spaces"]]
    garage = [s["poly"] for s in k.sol["spaces"] if s["level"] == k.main[0] and "arage" in name_of(k, s)]
    here, k.small = [], {}
    for j, (e, small) in enumerate([(e, False) for e, _ in pairs] + [(e, True) for e in zones]):
        best = None
        for x in range(int(k.box[0]) + 2, int(k.box[2]) - (0 if k.row else 1), 1 if small or k.row else 2):
            for want in ((x, k.box[3] + 2), *(((k.box[0] - 2, x), (k.box[2] + 2, x)) if k.box[1] + 3 < x < k.box[3] - 3 else ())):
                o, rot = k.outer(want, 1.2 if small else 2.0, 2.9 + grade(want) if k.row and not small else 0.0)      # the back of a townhouse is short: a unit may stand under the kitchen window
                r = math.radians(rot)
                n = next((v for v in ((-math.sin(r), math.cos(r)), (math.sin(r), -math.cos(r))) if not any(G.inside((o[0] + v[0] * 1.5, o[1] + v[1] * 1.5), q) or G.inside((o[0] - v[0] * .0 + v[0] * .8, o[1] + v[1] * .8), q) for q in inside) and any(G.inside((o[0] - v[0] * 1.6, o[1] - v[1] * 1.6), q) for q in inside)), None)
                if not n:
                    continue
                g, h = (1.55, .8) if small else (1.9, 1.9)            # half of its place along the wall and across it
                for more in ((0, 4.6) if k.row and not small else (0,)):        # behind the first one, where the back of a townhouse is full
                    p = (o[0] + n[0] * (h + .6 + more), o[1] + n[1] * (h + .6 + more))
                    g, h = (h, g) if abs(n[0]) > .5 else (g, h)
                    b = (p[0] - g, p[1] - h, p[0] + g, p[1] + h)
                    if any(_hit(b, q) for q in shut + here) or any(G.inside(c, q) for q in inside for c in ((b[0], b[1]), (b[0], b[3]), (b[2], b[1]), (b[2], b[3]), p)):
                        continue
                    d = abs(p[0] - e["p"][0]) + abs(p[1] - e["p"][1]) + ((60 if k.row else 25) if p[1] < k.box[1] else 0) + (15 if small and any(G.inside((o[0] - n[0] * 1.6, o[1] - n[1] * 1.6), q) for q in garage) else 0)      # not in front of the house, nor past the garage
                    if k.row and not small:                               # from the corner on, so that the second one fits beside the first
                        d += 3 * min(p[0] - k.box[0], k.box[2] - p[0]) + 3 * more
                    if best is None or d < best[0]:
                        best = (d, p, b, rot, o)
        if best and small:
            here.append(best[2])
            k.item("DG-MINO", k.main[0], best[1], best[3], z=grade(best[1]), mark="Small outdoor unit " + e["mark"].split()[-1])
            k.small[e["mark"].split()[-1]] = best[4]
        elif best:
            here.append(best[2])
            k.item("DG-OUT", k.main[0], best[1], 0, z=grade(best[1]), mark=f"Outdoor unit {j + 1}" if two else "Outdoor unit")


def walls_units(k):
    """A ductless unit high on a wall of each large room, an outside one where there is space, of a finished basement, and a baseboard heater in its bath.
    The first floor's ducts stay off the basement: a second set of them would not fit past the beam and the drains."""
    out, S = [], served(k, k.below)
    if S:
        k.m["types"] += [dict(t) for t in ZONES]
    gaps = k.openings(k.below)
    rooms = [s["poly"] for s in k.sol["spaces"] if s["level"] == k.below]
    beams = [(r["plan"]["a"], r["plan"]["b"]) for r in k.sol["els"].values() if r["kind"] == "beam"]
    for s in sorted(S, key=lambda s: -s["area"]):
        bath, best = "bath" in name_of(k, s).lower() and "bed" not in name_of(k, s).lower(), None
        long_, deep = (4, .25) if bath else (2.8, .75)
        solid = _solid(k, k.below, 0, 1) if bath else _stairs(k, k.below)
        P = s["poly"]
        for a, b in zip(P, P[1:] + P[:1]):
            d = math.dist(a, b)
            if d < long_ + .3:
                continue
            u = ((b[0] - a[0]) / d, (b[1] - a[1]) / d)
            n = next(v for v in ((-u[1], u[0]), (u[1], -u[0])) if G.inside((a[0] + u[0] * d / 2 + v[0] * .3, a[1] + u[1] * d / 2 + v[1] * .3), P))
            for j in range(int((d - long_) * 4)):
                t = long_ / 2 + .1 + j / 4
                q = (a[0] + u[0] * t, a[1] + u[1] * t)
                far = (q[0] - n[0] * 2.4, q[1] - n[1] * 2.4)
                outer = not any(G.inside(far, r) for r in rooms) and not (k.box[0] + 1.6 < far[0] < k.box[2] - 1.6 and k.box[1] + 1.6 < far[1] < k.box[3] - 1.6)
                if any(math.dist(q, g["c"]) < g["w"] / 2 + long_ / 2 + .4 for g in gaps):
                    continue
                p = (q[0] + n[0] * (deep / 2 + .03), q[1] + n[1] * (deep / 2 + .03))
                rot = math.degrees(math.atan2(u[1], u[0]))
                if any(_hit(_box({"p": p, "rot": rot}, {"w": long_, "d": deep}), v) for v in solid):
                    continue
                c = abs(t - d / 2) * .2 + (0 if outer or bath else 12 + min(q[0] - k.box[0], k.box[2] - q[0], k.box[3] - q[1])) + (6 if q[1] < k.box[1] + 2.5 else 0) + sum(5 for v, w in beams if L._apart(p, p, v, w) < 1.9)
                if best is None or c < best[0] - 1e-6:
                    best = (c, p, rot)
        if not best:
            continue
        if bath:
            k.item("DG-HEAT", k.below, best[1], best[2], mark="Bath heater")
        else:
            out.append(k.item("DG-MINI", k.below, best[1], best[2], mark=f"Wall unit {len(out) + 1}"))
    return out


def flows(k):
    """The air of each diffuser: its share of its room, and of the rooms that have none. {id: CFM}, {id: room}."""
    S = [s for s in k.sol["spaces"] if s["level"] == k.main[0]]
    diff = [e for e in k.items(k.main[0]) if e["type"] == "I-DIFF"]
    fed = [next((j for j, s in enumerate(S) if G.inside(e["p"], s["poly"])), None) for e in diff]
    if restaurant.is_one(e["type"] for e in k.items(k.main[0])):      # a full dining room and a kitchen need more air than a shop
        rate = lambda j: restaurant.AIR.get(k.E[S[j]["room"]].get("name") or "", SHOP_CFM) if S[j]["room"] else SHOP_CFM
        return {e["id"]: 5 * round(S[j]["area"] * rate(j) / fed.count(j) / 5) if j is not None else 200 for e, j in zip(diff, fed)}, {e["id"]: S[j]["room"] if j is not None else None for e, j in zip(diff, fed)}
    use = sum(S[j]["area"] for j in set(fed) if j is not None) or 1
    rate = SHOP_CFM * sum(s["area"] for s in S if s["room"]) / use
    return {e["id"]: 5 * round(S[j]["area"] * rate / fed.count(j) / 5) if j is not None else 200 for e, j in zip(diff, fed)}, {e["id"]: S[j]["room"] if j is not None else None for e, j in zip(diff, fed)}


def roof_units(k):
    """One unit for a small space; else the front and the back, or more parts, each with its own, split between rooms where it can be."""
    lo = k.main[0]
    flow, room = flows(k)
    outs = sorted((e for e in k.items(lo) if e["type"] == "I-DIFF"), key=lambda e: (e["p"][1], e["p"][0]))
    k.zones = []
    if not outs:
        return
    parts = [outs]
    while sum(flow[e["id"]] for e in max(parts, key=len)) > (2000 if len(parts) == 1 else 4000) * 1.07:
        big = max(parts, key=lambda q: sum(flow[e["id"]] for e in q))
        if len(big) < 2:
            break
        whole = sum(flow[e["id"]] for e in big)
        cut = min(range(1, len(big)), key=lambda j: abs(sum(flow[e["id"]] for e in big[:j]) / whole - .5) + .4 * bool({room[e["id"]] for e in big[:j]} & {room[e["id"]] for e in big[j:]}))
        at = parts.index(big)
        parts[at:at + 1] = [big[:cut], big[cut:]]
    for j, mine in enumerate(parts):
        cfm = sum(flow[e["id"]] for e in mine)
        n = next((t for t in ROOFTOP if t * AIR >= cfm * .93), 10)
        y = (min(e["p"][1] for e in mine) + max(e["p"][1] for e in mine)) / 2
        y = min(max(y, k.box[1] + 10), k.box[3] - 10)                 # back from the edge of the roof
        if k.zones:
            y = max(y, k.zones[-1]["y"] + 11)
        p = ((k.box[0] + k.box[2]) / 2, y)
        mark = f"RTU-{j + 1}, {n} ton"
        k.item(f"FT-RTU{n}", k.lv[-1]["id"], p, 0, mark=mark)
        k.item("FT-JBOX", lo, (p[0] + 3, p[1]), 0, z=12.6, mark=mark)
        by = {}
        for e in mine:
            by[room[e["id"]]] = by.get(room[e["id"]], 0) + flow[e["id"]]
        k.zones.append({"y": y, "p": p, "outs": [e["id"] for e in mine], "cfm": cfm, "room": max(by, key=by.get)})


# ---------------------------------------------------------------- what gets air, and where from
def _solid(k, level, z0, z1):
    """What stands or hangs between two heights over a level, in plan."""
    return [_box(e, k.T[e["type"]], .35) for e in k.items(level) for z in [float(e["z"] if e.get("z") is not None else k.T[e["type"]].get("z") or 0)] if z < z1 and z + k.T[e["type"]]["h"] > z0]


def _stairs(k, level):
    """The stairs that go up from a level and the ones that come up to it, in plan."""
    lv = [l["id"] for l in k.lv]
    near = (level, lv[lv.index(level) - 1] if lv.index(level) else None)
    return [(min(p[0] for p in q) - .3, min(p[1] for p in q) - .3, max(p[0] for p in q) + .3, max(p[1] for p in q) + .3) for r in k.sol["els"].values() if r["kind"] == "stair" and r["level"] in near for q in [r["plan"]["poly"]]]


def _holes(k, level):
    """The openings in a floor, where a stair comes up through it."""
    return [(min(p[0] for p in h), min(p[1] for p in h), max(p[0] for p in h), max(p[1] for p in h)) for e in k.c["els"] if e["kind"] == "floor" and e["level"] == level for h in e.get("holes") or []]


def registers(k, level, tons, z, floor):
    """Registers for the rooms of one unit, by the windows. Returns them with the airflow of each."""
    S = served(k, level)
    if not S:
        return []
    per = tons * AIR / sum(s["area"] for s in S)
    taken = _solid(k, level, z - .5, z + .5)
    if floor:                                                         # not right over a beam
        taken += [(min(a[0], b[0]) - .4, min(a[1], b[1]) - .4, max(a[0], b[0]) + .4, max(a[1], b[1]) + .4) for r in k.sol["els"].values() if r["kind"] == "beam" for a, b in [(r["plan"]["a"], r["plan"]["b"])]] + _stairs(k, level)      # nor in a stair
    elif level != k.main[-1]:                                         # and not where a stair takes the ceiling away
        taken += k.avoid(level, k.main[k.main.index(level) + 1])
    out = []
    for s in S:
        q = s["area"] * per
        n = max(1, math.ceil(q / EACH - .15))
        xs, ys = [p[0] for p in s["poly"]], [p[1] for p in s["poly"]]
        glass = [k.sol["els"][o]["plan"] for o in s["open"] if k.E[o]["kind"] == "window"]
        doors = [k.sol["els"][o]["plan"] for o in s["open"] if k.E[o]["kind"] == "door"]
        off = .75 if floor else 1.6
        cells = []
        for i in range(int((max(xs) - min(xs)) * 2) + 1):
            for j in range(int((max(ys) - min(ys)) * 2) + 1):
                p = (min(xs) + i / 2 + .1, min(ys) + j / 2 + .1)
                if not all(G.inside((p[0] + a * .7, p[1] + b * .7), s["poly"]) for a in (-1, 1) for b in (-1, 1)):
                    continue
                if any(b[0] - .45 < p[0] < b[2] + .45 and b[1] - .3 < p[1] < b[3] + .3 for b in taken) or floor and any(math.dist(p, d["c"]) < d["w"] / 2 + .8 for d in doors):
                    continue
                cells.append(p)
        mid = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        aims = [min(((w["c"][0] - w["u"][1] * v * (off + w["t"] / 2), w["c"][1] + w["u"][0] * v * (off + w["t"] / 2)) for v in (1, -1)), key=lambda p: math.dist(p, mid)) for w in glass]
        here = []
        for j in range(n):
            if not cells:
                break
            far = lambda p: min((math.dist(p, x) for x in here), default=9)
            if j < len(aims):
                p = min(cells, key=lambda p: math.dist(p, aims[j]) + (20 if far(p) < 4 else 0))
            elif here or aims:
                p = max(cells, key=lambda p: (min(far(p), 9), -math.dist(p, mid)))
            else:
                p = min(cells, key=lambda p: math.dist(p, mid) + (3 if any(math.dist(p, d["c"]) < 2 for d in doors) else 0))
            here.append(p)
        for p in here:
            w = min(glass, key=lambda w: math.dist(w["c"], p), default=None)
            rot = math.degrees(math.atan2(w["u"][1], w["u"][0])) if w else 0
            out.append(k.item("DG-REG", level, p, rot, z=z, cfm=max(30, 5 * round(q / len(here) / 5))))
    return out


def grilles(k, level, cfm, z, floor):
    """The return grilles of one unit: in the hall, or the largest room where there is none."""
    S = [s for s in k.sol["spaces"] if s["level"] == level and s["room"]]
    hall = next((s for s in S if name_of(k, s) in ("Hall", "Stair hall", "Recreation room")), None) or max(served(k, level), key=lambda s: s["area"])
    taken = _solid(k, level, z - .5, z + .5)
    holes = _stairs(k, level)
    holes += k.avoid(level, level) if floor else []
    if floor:                                                         # not over a beam: the duct has to come up there
        holes += [(min(a[0], b[0]) - .4, min(a[1], b[1]) - .4, max(a[0], b[0]) + .4, max(a[1], b[1]) + .4) for r in k.sol["els"].values() if r["kind"] == "beam" for a, b in [(r["plan"]["a"], r["plan"]["b"])]]
    xs, ys = [p[0] for p in hall["poly"]], [p[1] for p in hall["poly"]]
    regs = [e["p"] for e in k.m["els"] if e.get("type") == "DG-REG" and e["level"] == level]
    doors = [k.sol["els"][o]["plan"] for o in hall["open"] if k.E[o]["kind"] == "door"]
    cells = [p for i in range(int((max(xs) - min(xs)) * 2)) for j in range(int((max(ys) - min(ys)) * 2)) for p in [(min(xs) + i / 2, min(ys) + j / 2)]
             if all(G.inside((p[0] + a * .95, p[1] + b * .95), hall["poly"]) for a in (-1, 1) for b in (-1, 1)) and not any(b[0] - .85 < p[0] < b[2] + .85 and b[1] - .85 < p[1] < b[3] + .85 for b in taken + holes)
             and not (floor and any(math.dist(p, d["c"]) < 2.2 for d in doors))]
    cells = next((c for away in (6, 4.5, 3.2, 2.5) for c in [[p for p in cells if all(math.dist(p, r) > away for r in regs)]] if c), [])      # clear of the supply air
    n = 1 if cfm <= 1000 else 2
    ctr = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    out = []
    for _ in range(n):
        ok = [p for p in cells if all(math.dist(p, e["p"]) > 2.4 for e in out)]
        if ok:
            out.append(k.item("DG-RET", level, min(ok, key=lambda p: math.dist(p, ctr)), z=z))
    for e in out:
        e["cfm"] = 5 * round(cfm / len(out) / 5)
    return out


def stat(k, level, near, rx=r"^hall|stair hall|sales|open office|living", only=None):
    """A thermostat on an inside wall, away from the outlets and doors, 4 ft 6 in above the floor."""
    S = sorted((s for s in k.sol["spaces"] if s["level"] == level and s["room"] and (s["room"] == only if only else re.search(rx, name_of(k, s), re.I))), key=lambda s: (not re.search("hall|sales|open", name_of(k, s), re.I), math.dist(near, k.E[s["room"]]["p"])))
    gaps = k.openings(level)
    wall = [e["p"] for e in k.items(level) if 0 < float(e["z"] if e.get("z") is not None else k.T[e["type"]].get("z") or 0) < 6.5] + [e["p"] for e in k.m["els"] if e.get("type") == "DG-TSTAT"]
    solid = _solid(k, level, 3, 6) + _stairs(k, level)
    walls = [(e["a"], e["b"], k.T[e["type"]]["thick"] / 24 + .15) for e in k.c["els"] if e["kind"] == "wall" and e["level"] == level]
    out = [e for e in k.ext]
    best = None
    more = [] if only else sorted((s for s in served(k, level) if s not in S), key=lambda s: math.dist(near, k.E[s["room"]]["p"]))
    for S, near_door in ((S, .9), (S, .4), (more, .9)):               # a short hall full of doors has less room to spare
        if best:
            break
        for s in S:
            for a, b in zip(s["poly"], s["poly"][1:] + s["poly"][:1]):
                d = math.dist(a, b)
                u = ((b[0] - a[0]) / (d or 1), (b[1] - a[1]) / (d or 1))
                for j in range(3, int(d * 2) - 2):
                    q = (a[0] + u[0] * j / 2, a[1] + u[1] * j / 2)
                    n = next((v for v in ((-u[1], u[0]), (u[1], -u[0])) if G.inside((q[0] + v[0] * .3, q[1] + v[1] * .3), s["poly"])), None)
                    if not n or not any(L._apart(q, q, *w[:2]) < w[2] for w in walls) or any(math.dist(q, g["c"]) < g["w"] / 2 + near_door for g in gaps) or any(math.dist(q, w) < near_door + .3 for w in wall) or any(b_[0] < q[0] < b_[2] and b_[1] < q[1] < b_[3] for b_ in solid):
                        continue
                    edge = min(L._apart(q, q, e["a"], e["b"]) for e in out)
                    c = math.dist(q, near) + (30 if edge < 1 else 0)
                    if best is None or c < best[0]:
                        best = (c, (q[0] + n[0] * .08, q[1] + n[1] * .08), math.degrees(math.atan2(u[1], u[0])))
            if best and best[0] < 30:
                break
    if best:
        k.item("DG-TSTAT", level, best[1], best[2])


# ---------------------------------------------------------------- the ducts
def crossings(k, new, old):
    """How many of the new ducts run into a drain, another duct, a beam or a column. A smaller pipe can bend out of the way."""
    A, B = [x for e in new if not k.T[e["type"]].get("flex") for x in drawclear.pieces(k, e)], [(x, 1.0) for x in drawclear.solids(k)]
    for e in old:
        t = k.T[e["type"]]
        if not t.get("flex"):
            B += [(x, 1.0 if e["kind"] == "duct" or t.get("sys") == "Sanitary" else .3) for x in drawclear.pieces(k, e)]
    return sum(max((w for y, w in B if drawclear.meet(x, y)), default=0) for x in A)


def beside(k, level, sys_, grow):
    """Strips along the long ducts of the other system, so one does not run right over the other."""
    k.again(False)
    out = []
    for e in k.c["els"]:
        if e["kind"] == "duct" and e["level"] == level and k.T[e["type"]]["sys"] == sys_ and not k.T[e["type"]].get("flex"):
            w = bimmep.part(e, k.T[e["type"]])["w"] / 2 + grow
            for a, b in zip(e["path"], e["path"][1:]):
                if math.dist(a, b) > 3:
                    x, y = (0, w) if abs(a[0] - b[0]) > abs(a[1] - b[1]) else (w, 0)
                    out.append((min(a[0], b[0]) - x, min(a[1], b[1]) - y, max(a[0], b[0]) + x, max(a[1], b[1]) + y))
    return out


def risers(k, lo, hi):
    """Where a pipe goes up or down past the ducts, with half the width of a duct around it."""
    k.again(False)
    out = []
    for e in k.c["els"]:
        if e["kind"] == "pipe":
            H = [k.z[e["level"]] + h for h in bimmep.heights(e)]
            for p, q, a, b in zip(e["path"], e["path"][1:], H, H[1:]):
                if math.dist(p, q) < .05 and min(a, b) < lo + .3 and max(a, b) > hi - .3:
                    out.append((p[0] - .85, p[1] - .85, p[0] + .85, p[1] + .85))
    return out


def skins(k, level):
    """The outside walls of a level with half the width of a duct inside them, and the ground beside them: a duct stays in the
    house. The outside walls of the floor above, where they stand over a garage wall: a duct crosses those, it does not run in them."""
    out = []
    up = k.main[k.main.index(level) + 1] if level in k.main[:-1] else None
    for s in k.sol.get("shells") or []:
        if s.get("level") not in (level, up):
            continue
        P, far = s["poly"], -12.0 if s["level"] == level else -1.3
        for a, b in zip(P, P[1:] + P[:1]):
            if math.dist(a, b) < 1:
                continue
            u = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
            n = next(((v * -u[1], v * u[0]) for v in (1, -1) if G.inside(((a[0] + b[0]) / 2 - v * u[1] * .05, (a[1] + b[1]) / 2 + v * u[0] * .05), P)), (0, 0))
            Q = [(q[0] + n[0] * d, q[1] + n[1] * d) for q in (a, b) for d in (far, 1.1)]
            out.append((min(q[0] for q in Q), min(q[1] for q in Q), max(q[0] for q in Q), max(q[1] for q in Q)))
    return out


def _over(els, strips):
    """Feet of duct that run inside the strips."""
    n = 0.0
    for e in els:
        for a, b in zip(e["path"], e["path"][1:]):
            m = max(1, int(math.dist(a, b) * 2))
            n += math.dist(a, b) / m * sum(any(r[0] < x < r[2] and r[1] < y < r[3] for r in strips) for j in range(m) for x, y in [(a[0] + (b[0] - a[0]) * (j + .5) / m, a[1] + (b[1] - a[1]) * (j + .5) / m)])
    return n


def dip(k, els):
    """Takes a duct under a beam that it would run through, and back up on the other side: three pieces in place of one."""
    B = [(r["plan"]["a"][:2], r["plan"]["b"][:2], r["z"]) for r in k.sol["els"].values() if r["kind"] == "beam"]
    if not B:
        return els
    ends, out = [p for e in els for p in (e["path"][0], e["path"][-1])], []
    parts = []
    for e in els:                                                     # the turn up to a register is a piece of its own
        H = bimmep.heights(e)
        if len(e["path"]) == 3 and math.dist(*e["path"][1:]) < .05 and abs(H[0] - H[1]) < .05:
            for path, zs in ((e["path"][:2], H[:2]), (e["path"][1:], H[1:])):
                parts.append({**e, "path": path, "zs": list(zs), "z": zs[0], **({"shut": [c for c in e["shut"] if any(math.dist(c, (*u, h)) < .06 for u, h in zip(path, zs))]} if e.get("shut") else {})})
        else:
            parts.append(e)
    for e in parts:
        t, H = k.T[e["type"]], bimmep.heights(e)
        z, tall = k.z[e["level"]] + H[0], bimmep.part(e, t).get("d") or t.get("dia", 8) / 12
        p, q = e["path"][0], e["path"][1]
        i = 0 if abs(p[0] - q[0]) > abs(p[1] - q[1]) else 1           # the way it runs
        half = (bimmep.part(e, t).get("w") or 1) / 2
        for (a, b, (lo, hi)), g in [(b_, g) for b_ in B for g in sorted({max(1.15, half + .27), 1.15}, reverse=True)] if len(e["path"]) == 2 and abs(H[0] - H[1]) < .05 else ():
            x = a[i]
            if abs(a[i] - b[i]) > .1 or not min(a[1 - i], b[1 - i]) < p[1 - i] < max(a[1 - i], b[1 - i]) or not min(p[i], q[i]) + g + .51 < x < max(p[i], q[i]) - g - .51 or z - tall / 2 > hi or z + tall / 2 < lo:
                continue
            if any(abs(c[i] - x) < g + .51 and abs(c[1 - i] - p[1 - i]) < .1 for c in ends):
                continue
            v, low = (1 if q[i] > p[i] else -1), round(H[0] + lo - tall / 2 - .06 - z, 3)
            at = lambda d: [round(x + v * d, 3), p[1]] if i == 0 else [p[0], round(x + v * d, 3)]
            for path, zs in (([p, at(-g - .5), at(-g)], [H[0], H[0], low]), ([at(-g), at(g)], [low, low]), ([at(g), at(g + .5), q], [low, H[0], H[0]])):
                out.append({**e, "path": path, "zs": zs, "z": zs[0], **({"shut": [c for c in e["shut"] if any(math.dist(c, (*u, h)) < .06 for u, h in zip(path, zs))]} if e.get("shut") else {})})
            break
        else:
            out.append(e)
    return out


LID = .45           # from the middle of a duct in the attic to the roof: half of an 8 in duct, with room for its insulation


def _slack(k, level, items, z):
    """Where the hard duct to each outlet has to stop so that it stays under the roof: {id: place}. The rest of the way is flexible duct."""
    out = {}
    for e in items:
        q = k.clear_of_roof(tuple(e["p"]), k.z[level] + z + LID)
        if math.dist(q, e["p"]) > .1:
            out[e["id"]] = q
    return out


def _to_outlets(k, level, els, items, moved):
    """Leads the flexible ducts from where the hard ones stop down to their outlets, over the ceiling and under the roof."""
    for e in els:
        if e["kind"] != "duct" or not e.get("zs") or len(e["path"]) < 2 or not k.T[e["type"]].get("flex"):
            continue
        at = min((i for i in items if i["id"] in moved), key=lambda i: math.dist(moved[i["id"]], e["path"][-1]), default=None)
        if at is None or math.dist(moved[at["id"]], e["path"][-1]) > .3:      # a run is laid straight past places nearly in line
            continue
        p, low = [round(v, 3) for v in at["p"]], e["zs"][-1]
        over = max(low + .16, min(low + .5, k.roof(p) - k.z[level] - .33))
        e["path"], e["zs"] = [*e["path"][:-1], p, p], [*e["zs"][:-1], round(over, 3), low]
        e["shut"] = [[*p, low]]
        moved.pop(at["id"])


def _from_unit(k, level, els, start, foot, rise, z):
    """The duct that goes up from a unit near the eaves: straight up as far as the roof lets it, then on a slope to where the others are."""
    for e in els:
        if e.get("zs") and len(e["path"]) == 2 and all(math.dist(p, foot) < .02 for p in e["path"]) and abs(e["zs"][0] - rise) < .02:
            p = [round(v, 3) for v in start]
            e["path"], e["zs"] = [p, p, e["path"][1]], [e["zs"][0], round(max(9.3, min(z, k.roof(p) - k.z[level] - LID)), 3), e["zs"][1]]
            e["shut"] = [[*p, e["zs"][0]]]
            return


def under_roof(k):
    """Bends the water, gas and refrigerant pipes in an attic down where they come near the eaves, so that none meets the roof. The
    vents, which go through it, stay."""
    for e in k.m["els"]:
        t = k.T.get(e.get("type")) or {}
        if e["kind"] != "pipe" or t.get("sys") not in ("Cold water", "Hot water", "Domestic water", "Gas", "Refrigerant", "Condensate"):
            continue
        base = k.z[e["level"]]
        plate = base + 8.0                                            # also over a garage beside a two-story house, and where an eave hangs down
        H = [base + z for z in (e.get("zs") or [float(e.get("z") or 0)] * len(e["path"]))]
        lid = lambda p, h: k.cover(p, h) - .12
        between = [([a[i] + (b[i] - a[i]) * t / 8 for i in (0, 1)], u + (v - u) * t / 8) for a, b, u, v in zip(e["path"], e["path"][1:], H, H[1:]) for t in range(9)]
        if not any(h > plate and h > lid(p, h) + .02 for p, h in between):
            continue
        path, zs = [], []
        for j, (p, h) in enumerate(zip(e["path"], H)):
            if j and math.dist(p, e["path"][j - 1]) > .1:
                a, u = e["path"][j - 1], H[j - 1]
                n = max(2, int(math.dist(a, p) * 8))
                pts = [([a[i] + (p[i] - a[i]) * m / n for i in (0, 1)], u + (h - u) * m / n) for m in range(1, n)]
                run = [(a, min(u, lid(a, u)) if u > plate else u), *((q, min(z, *(lid(o, z) for o, _ in [(a, u), *pts, (p, h)][i:i + 3])) if z > plate else z) for i, (q, z) in enumerate(pts)), (p, min(h, lid(p, h)) if h > plate else h)]
                for (_, c), (q, z), (_, d) in zip(run, run[1:], run[2:]):
                    if abs(c + d - 2 * z) > .004:                     # it bends here
                        path.append([round(v, 3) for v in q])
                        zs.append(z)
            path.append(p)
            zs.append(min(h, lid(p, h)) if h > plate else h)
        was = dict(zip([(round(p[0], 2), round(p[1], 2), round(h, 2)) for p, h in zip(e["path"], H)], [min(h, lid(p, h)) if h > plate else h for p, h in zip(e["path"], H)]))
        for s in e.get("shut") or []:
            s[2] = round(was.get((round(s[0], 2), round(s[1], 2), round(s[2] + base, 2)), s[2] + base) - base, 3)
        e["path"], e["zs"] = path, [round(z - base, 3) for z in zs]
        e["z"] = e["zs"][0]
    k.again(False)


def run(k, level, sysn, starts, rise, items, heights, types, avoid=(), comes="", deep=8.0, lid=False):
    """The ducts of one system, from the start and at the height where they meet the fewest other things. starts: best place first.
    lid: they lie in the attic, under the roof."""
    if not items:
        return
    k.again(False)
    old = [e for e in k.c["els"] if e["kind"] in ("duct", "pipe")]
    T = {**k.T, **{a: k.T[b] for a, b in types.items()}}
    if len(starts) > 2 and rise is not None:                          # the two where the duct can go up or down past the rest
        R = drawclear.Runs(k)
        R.sys["new"] = T[types["M-DUCT-RA" if sysn == "return" else "M-DUCT-2414"]]["sys"]
        R.duct.add("new")
        up = lambda p: R.cost("new", [(tuple(p), tuple(p), *(k.z[level] + v for v in sorted((rise, sum(heights) / len(heights)))), .53, 0)])
        starts = sorted(starts, key=up)[:2]
    way = lambda P, load, at, outline, tol, weigh, turn=0: k.route(P, load, at, outline, weigh, avoid, False, tol)[0]
    best = None
    for start, z in ((s, z) for s in starts for z in heights):
        moved = _slack(k, level, items, z) if lid and sysn == "supply" else {}
        model = {**k.c, "els": [{**e, "p": list(moved[e["id"]])} if e["id"] in moved else e for e in k.c["els"]]} if moved else k.c
        foot = k.clear_of_roof(tuple(start), k.z[level] + z + LID) if lid and rise is not None else start
        got = L.lay(model, k.sol, T, level, sysn, foot, only={e["id"] for e in items}, z=z, deep=deep, comes=comes, way=way, rise=rise, replace=False)
        _to_outlets(k, level, got["els"], items, moved)
        if math.dist(foot, start) > .1:
            _from_unit(k, level, got["els"], start, foot, rise, z)
        got["els"] = dip(k, got["els"])
        n = crossings(k, got["els"], old)
        c = n + 4 * crossings(k, got["els"], []) + .04 * _over(got["els"], avoid) + (2 * _pokes(k, level, got["els"]) if lid else 0)      # a pipe can move over, a beam or a column cannot
        if best is None or c < best[0] - .02:
            best = (c, got["els"], n)
        if c < .1:
            break
    k.meets = getattr(k, "meets", 0) + best[2]
    k.toll = getattr(k, "toll", 0) + best[0]
    for e in best[1]:
        k.add(e.pop("kind"), e.pop("type"), **e)


def through_roof(m):
    """The names of the ducts and pipes in the attic of a house that reach its roof. Vents go through it, so they are left out."""
    T, Z = bim.types_of(m), {l["id"]: l["elev"] for l in m["levels"]}
    lids = [f for e in m["els"] if e["kind"] == "roof" for f in bimroof.surface(e, T[e["type"]], Z[e["level"]] + float(e.get("offset") or 0)).faces]
    bad = set()
    for e in m["els"]:
        if e["kind"] not in ("duct", "pipe") or T[e["type"]].get("sys") in ("Vent", "Flue", "Sanitary"):
            continue
        r = float(e.get("d") or 0) / 2 if e["kind"] == "duct" and not T[e["type"]].get("flex") else .25 if e["kind"] == "duct" else .05
        zs = e.get("zs") or [float(e.get("z") or 0)] * len(e["path"])
        for a, b, u, v in zip(e["path"], e["path"][1:], zs, zs[1:]):
            for t in (0, .25, .5, .75, 1):
                p = [a[i] + (b[i] - a[i]) * t for i in (0, 1)]
                h = Z[e["level"]] + u + (v - u) * t
                over = [c[0] * p[0] + c[1] * p[1] + c[2] for part, c in lids if G.inside(p, part)]
                top = min((z for z in over if max(over) - 5 > z > h - 1), default=max(over, default=None))      # a lower roof can lie under the edge of the upper one
                if top is not None and top - 1.0 < h and h + r > top + .02:
                    bad.add(T[e["type"]]["name"].split(",")[0])
    return sorted(bad)


def _pokes(k, level, els):
    """How many lengths of duct come out of the roof."""
    top = lambda e: (e.get("d") or .5) / 2 - .01
    return sum(any(z + k.z[level] + top(e) > k.roof(p) for p, z in zip(e["path"], e.get("zs") or [e["z"]] * len(e["path"]))) for e in els if e["kind"] == "duct")


def both(k, ways, more=()):
    """The supply and the return of one unit, chosen together: the way in which they meet the fewest other things. more: the
    ways to try only where those leave a duct that meets something it cannot pass."""
    els, meets, best = list(k.m["els"]), getattr(k, "meets", 0), None
    for j, way in enumerate([*ways, *more]):
        if j == len(ways) and best[0] < .9:
            break
        k.m["els"], k.meets, k.toll = list(els), meets, 0
        way()
        if best is None or k.toll < best[0] - .02:
            best = (k.toll, k.m["els"], k.meets)
        if k.toll < .15:
            break
    k.m["els"], k.meets = best[1:]
    k.again()


def ducts(k):
    if k.house:
        house_ducts(k)
    elif getattr(k, "zones", None):
        shop_ducts(k)
    if k.house:
        under_roof(k)
    k.left = drawclear.settle(k)                                      # what still meets, for the note on the sheets


def house_ducts(k):
    lo, top = k.main[0], k.main[-1]
    types = {"M-DUCT-2414": "DG-DUCT-SA", "M-FLEX": "DG-FLEX", "M-DUCT-RA": "DG-DUCT-RA"}
    plate = k.z[k.lv[-1]["id"]] - k.z[top]
    for e in [e for e in k.items() if e["type"] in ("DG-AHU", "DG-AHA")]:
        attic = e["type"] == "DG-AHA"
        lv = top if attic else lo
        tons = k.T[e["type"]]["cost"][0][2]
        floor = bool(k.below) and not attic
        ceil = plate if lv == top else 9.0
        z = 0.0 if floor else round(ceil - .1, 3)
        regs = registers(k, lv, tons, z, floor)
        if not regs:
            continue
        rets = grilles(k, lv, sum(r["cfm"] for r in regs), z, floor)
        x, y = e["p"]
        base = k.z[e["level"]] - k.z[lv] + float(e.get("z") or 0)
        h = k.T[e["type"]]["h"]
        if attic:
            hs, hr = [round(ceil + v, 3) for v in (1.2, 1.6, 2.0)], [round(ceil + v, 3) for v in (1.2, 1.9, 2.4)]
            s0, r0, up, back = (x + 2.0, y), [(x - 2.0, y)], None, None
        else:
            s0, up = (x, y), base + h
            free = [(x + dx, y + dy) for dx, dy in ((0, -1.4), (-1.8, 0), (1.8, 0), (0, 1.4), *((v, w) for w in (-1.4, 1.4) for v in (-1.25, 1.25, -.6, .6)), *((v, w) for v in (-1.8, 1.8) for w in (-.9, .9)))]
            home = next((s["poly"] for s in k.sol["spaces"] if s["level"] == e["level"] and G.inside(e["p"], s["poly"])), None)
            solid = [_box(i, k.T[i["type"]]) for i in k.items(e["level"]) if i["id"] != e["id"] and k.T[i["type"]]["h"] > 1]
            bad = lambda p: (home is not None and not G.inside(p, home), sum(_hit((p[0] - .5, p[1] - .4, p[0] + .5, p[1] + .4), b) for b in solid), home is not None and not all(G.inside((p[0] + a, p[1]), home) for a in (-.8, .8)))
            r0 = sorted(free, key=bad)
            r0 = [p for p in r0 if bad(p) == bad(r0[0])]              # every side of the unit that is as open as the best
            back = base + .5
            if floor:
                hs, hr = [-1.45, -2.3, -2.6, -2.96], [-1.45, -2.3, -2.6, -2.96]
            elif lv == top:
                hs, hr = [round(ceil + v, 3) for v in (1.0, 1.4, 1.8, 2.3)], [round(ceil + v, 3) for v in (1.0, 1.4, 1.8, 2.3)]
            else:                                                     # in the floor over the rooms, else under it in a dropped ceiling
                hs, hr = [9.7, 8.55, 8.39], [9.7, 8.55, 9.05]
        avoid = k.avoid(lv, top if lv == lo and not floor else lo) if not attic and len(k.main) > 1 else []
        avoid = [(a - .6, b - .6, c + .6, d + .6) for a, b, c, d in avoid + [(q[0] - .5, q[1] - .5, q[0] + .5, q[1] + .5) for c in k.c["els"] if c["kind"] == "column" and c["level"] == k.below for q in [c["p"]]] + _holes(k, lv)] if floor else avoid      # half the width of a large duct
        avoid = avoid + risers(k, k.z[lv] + min(hs), k.z[lv] + max(hs))
        if not attic and not floor:
            avoid = avoid + skins(k, lv)
        elif floor:                                                   # nor around the stair through the ground outside
            u0, v0, u1, v1 = k.box
            avoid = avoid + [(u0 - 12, v0 - 12, u0 + .3, v1 + 12), (u1 - .3, v0 - 12, u1 + 12, v1 + 12), (u0, v0 - 12, u1, v0 + .3), (u0, v1 - .3, u1, v1 + 12)]
        lid = not floor
        one = lambda z, grow: lambda: (run(k, lv, "supply", [s0], up, regs, [z], types, avoid, lid=lid), run(k, lv, "return", r0, back, rets, hr, types, avoid + (beside(k, lv, SUPPLY, grow) if grow else []), lid=lid))
        both(k, [one(z, .7) for z in hs], [one(z, 0) for z in hs])       # side by side, else one under the other
        stat(k, lv, rets[0]["p"] if rets else e["p"])
        lines(k, e, lv)
    small_lines(k)
    for e in k.items():
        if e["type"] in ("DG-DRY", "DG-RANGE"):
            k.item("DG-DVENT" if e["type"] == "DG-DRY" else "DG-RVENT", e["level"], k.near_wall(e), e.get("rot") or 0)


def lay(k, lv, typ, ways):
    """The best of several ways, each a list of (point, height)."""
    R, best = drawclear.Runs(k), None
    sys_ = k.T[typ]["sys"]
    for P in ways:
        path, zs = [], []
        for p, h in P:
            if not path or math.dist((*path[-1], zs[-1]), (*p, h - k.z[lv])) > .06:
                path.append([round(p[0], 3), round(p[1], 3)])
                zs.append(round(h - k.z[lv], 3))
        if len(path) < 2:
            continue
        got = {"id": "new", "kind": "pipe", "type": typ, "level": lv, "path": path, "zs": zs, "z": zs[0]}
        R.sys["new"] = sys_
        c = R.cost("new", drawclear.pieces(k, got)) + .02 * sum(math.dist((*p, i), (*q, j)) for p, q, i, j in zip(path, path[1:], zs, zs[1:]))
        if best is None or c < best[0] - 1e-6:
            best = (c, path, zs)
    if best:
        _, path, zs = best
        k.add("pipe", typ, level=lv, path=path, zs=zs, z=zs[0], shut=[[*path[0], zs[0]], [*path[-1], zs[-1]]])
        k.again(False)


def _within(k, a, wall):
    """Two turns from a to a place on an outside wall that stay inside the house: across first, or along the wall."""
    x, y = wall
    if min(abs(y - k.box[1]), abs(y - k.box[3])) < .6:
        y += 1.4 if y < (k.box[1] + k.box[3]) / 2 else -1.4
        return ((x, a[1]), (x, y)), ((a[0], y), (x, y))
    x += 1.4 if x < (k.box[0] + k.box[2]) / 2 else -1.4
    return ((a[0], y), (x, y)), ((x, a[1]), (x, y))


def small_lines(k):
    """From each wall unit in a basement up and out over the foundation wall to its outdoor unit, with the hose of its small pump."""
    outs = {(o.get("mark") or "").split()[-1]: o for o in k.items() if o["type"] == "DG-MINO"}
    for e in [e for e in k.items() if e["type"] == "DG-MINI"]:
        o = outs.get(e["mark"].split()[-1])
        if not o:
            continue
        lv, r = k.main[0], math.radians(e.get("rot") or 0)
        wall, turn = k.small[e["mark"].split()[-1]], float(o.get("rot") or 0)
        top = k.z[k.below] + float(e.get("z") or k.T["DG-MINI"]["z"]) + .8
        g, u, w = float(o.get("z") or 0) + .8, (math.cos(r), math.sin(r)), (math.cos(math.radians(turn)), math.sin(math.radians(turn)))
        for typ, side in (("P-REFRIG", .5), ("P-COND", -.5)):
            a = (e["p"][0] + u[0] * side * 2, e["p"][1] + u[1] * side * 2)
            m = (wall[0] + w[0] * side, wall[1] + w[1] * side)
            end = (o["p"][0] + w[0] * side, o["p"][1] + w[1] * side) if side > 0 else m
            lay(k, lv, typ, [[(a, top), (a, z), (c, z), (m, z), (m, g), (end, g)] for z in (-1.2, -.6, -1.7) for c in ((m[0], a[1]), (a[0], m[1]))])


def lines(k, e, lv):
    """Refrigerant to the outdoor unit, and the condensate drain to the nearest fixture drain, each the way that meets the least."""
    n = (e.get("mark") or "").split()[-1:]
    outs = [o for o in k.items() if o["type"] == "DG-OUT"]
    out = next((o for o in outs if (o.get("mark") or "").split()[-1:] == n), outs[0] if outs else None)
    x, y = e["p"]
    base, attic = k.z[e["level"]] + float(e.get("z") or 0), e["type"] == "DG-AHA"
    w, d = k.T[e["type"]]["w"] / 2 + .2, k.T[e["type"]]["d"] / 2 + .2
    sides = [(x + p * w, y + q * d * .5) for p in (1, -1) for q in (1, -1)] + [(x + p * w * .5, y + q * d) for p in (1, -1) for q in (1, -1)]
    home = next((s["poly"] for s in k.sol["spaces"] if s["level"] == e["level"] and G.inside(e["p"], s["poly"])), None)
    if home and not attic:
        sides = [p for p in sides if G.inside(p, home)] or sides

    if out:
        wall, _ = k.outer(out["p"], .6 if k.row else 1.0)
        first = k.z[lv] + 9.8 if attic else -1.2 if k.below else 9.25 if len(k.main) > 1 else 9.5
        up = base + .8 if attic else base + 2.5
        o = out["p"]
        low = k.z[k.main[0]] + float(out.get("z") or 0) + 1.0
        lay(k, lv, "P-REFRIG", [[(a, up), (a, z), (c, z), (wall, z), (wall, low), (o, low)]
                         for z in (first + v for v in ((0, .5, 1, 1.5) if attic else (0, -.9, -1.5) if k.below else (0, .5, -.7) if len(k.main) > 1 else (0, .6, 1.2, 1.8))) for a in sides for c in ((wall[0], a[1]), (a[0], wall[1]))] if not k.row else
            [[(a, up), (a, z), (c, z), (d, z), (wall, z), (wall, low), (o, low)] for z in (first + v for v in ((0, .5, 1, 1.5) if attic else (0, -.9, -1.5) if k.below else (0, .5, -.7))) for a in sides for c, d in _within(k, a, wall)])
    # the drain pan
    ends = []
    for q in k.c["els"]:
        if q["kind"] == "pipe" and k.T[q["type"]].get("sys") == "Sanitary":
            ends += [(abs(p[0] - x) + abs(p[1] - y) + .5 * abs(k.z[q["level"]] + h - base), p, k.z[q["level"]] + h) for p, h in zip(q["path"], bimmep.heights(q))]
    ends = sorted(ends)
    ways = []
    for near, p, h in ends:
        if near > ends[0][0] + 6:
            break
        for a in sides:
            for c in ((p[0], a[1]), (a[0], p[1])):                    # up from a basement with a small pump, else down at the end
                ways.append([(a, base + .2), (a, h), (c, h), (p, h)] if h > base else [(a, base + .2), (c, base + .2), (p, base + .2), (p, h)])
    if ways:
        lay(k, lv, "P-COND", ways)


def shop_ducts(k):
    lo = k.main[0]
    types = {"M-DUCT-2414": "DG-DUCT-SA", "M-FLEX": "DG-RUNOUT", "M-DUCT-RA": "FT-DUCT-RA"}
    gr = [e for e in k.items(lo) if e["type"] == "I-GRILLE"]
    flow, _ = flows(k)
    same = {tuple(round(v, 2) for v in e["p"]): e for e in k.m["els"] if e.get("type") in ("I-DIFF", "I-GRILLE")}
    note = lambda e, q: same[tuple(round(v, 2) for v in e["p"])].__setitem__("cfm", q)
    for e in k.items(lo):
        if e["id"] in flow:
            note(e, flow[e["id"]])
    rooms = [q["poly"] for q in k.sol["spaces"] if q["level"] == lo]
    at = lambda e: next((i for i, p in enumerate(rooms) if bimmep.G.inside(e["p"], p)), None)
    given = collections.Counter()
    for e in k.items(lo):
        given[at(e)] += flow.get(e["id"], 0)
    each = collections.Counter(at(g) for g in gr)
    got = {g["id"]: max(1, given[at(g)] / each[at(g)]) for g in gr}
    for z in k.zones:
        z["ret"] = []
    for g in gr:
        min(k.zones, key=lambda z: math.dist(z["p"], g["p"]))["ret"].append(g)
    for z in k.zones:                                                 # a unit with no return of its own takes the nearest one over
        if not z["ret"] and gr:
            rich = max(k.zones, key=lambda q: len(q["ret"]))
            if len(rich["ret"]) > 1:
                g = min(rich["ret"], key=lambda g: math.dist(g["p"], z["p"]))
                rich["ret"].remove(g)
                z["ret"].append(g)
    most = lambda R, cfm: max((got[g["id"]] for g in R), default=0) * cfm / max(1, sum(got[g["id"]] for g in R)) if R else 1e9
    for _ in gr:                                                      # and one that leans on a single grille takes a second from its neighbor
        z = max(k.zones, key=lambda z: most(z["ret"], z["cfm"]) if z["ret"] else 0, default=None)
        if not z or not z["ret"] or most(z["ret"], z["cfm"]) <= 1000:
            break
        now, ways = most(z["ret"], z["cfm"]), []
        for y in k.zones:
            for h in y["ret"] if y is not z and len(y["ret"]) > 1 else []:
                new = max(most(z["ret"] + [h], z["cfm"]), most([g for g in y["ret"] if g is not h], y["cfm"]))
                if new < now - 100:
                    ways.append((max(new, 1000), math.dist(h["p"], z["p"]), h["id"], y, h))
        if not ways:
            break
        *_, y, h = min(ways, key=lambda q: q[:3])
        y["ret"].remove(h)
        z["ret"].append(h)
    for z in k.zones:
        share = {g["id"]: got[g["id"]] for g in z["ret"]}             # as much as its room is given
        all_ = sum(share.values())
        for g in z["ret"]:
            note(g, max(50, 5 * round(z["cfm"] * share[g["id"]] / all_ / 5)))
    for z in k.zones:
        x, y = z["p"]
        ids = {e["id"]: e for e in k.items(lo)}
        one = lambda i, j: lambda: (run(k, lo, "supply", [(x + i, y + j)], None, [ids[q] for q in z["outs"]], (11.6, 11.9, 12.2, 9.95), types, comes="up", deep=12.0),
                                    run(k, lo, "return", [(x - i, y - j)], None, z["ret"], (12.8, 11.6, 9.95, 12.4), types, comes="up", deep=12.0))
        both(k, [one(0, 1.3), one(0, -1.3)], [one(1.6, 0), one(-1.6, 0)])
        stat(k, lo, (x, y), only=z["room"])


# ---------------------------------------------------------------- on the sheets
BLUE, ORANGE = (.16, .42, .66), (.76, .42, .12)
TINT = {SUPPLY: (BLUE, (.86, .93, .98)), RETURN: (ORANGE, (.99, .92, .84))}
OUTLETS = {"DG-REG": "s", "I-DIFF": "s", "DG-RET": "r", "I-GRILLE": "r", "DG-TSTAT": "t", "DG-FAN": "f", "DG-DVENT": "d", "DG-RVENT": "h"}
TEXT = {"s": "Supply outlet, with its CFM", "r": "Return grille, with its CFM", "t": "Thermostat, 4 ft 6 in above the floor", "f": "Exhaust fan, ducted outside", "d": "Dryer vent, 4 in, to a wall cap", "h": "Range hood duct to the outside"}
ROUGH = "All of this is laid out by rule for a first estimate. A mechanical designer has to calculate the loads and design the real system."
AIRS = lambda t: t["kind"] == "duct" or t["kind"] == "pipe" and t.get("sys") in ("Refrigerant", "Condensate") or t["kind"] == "item" and t.get("sys") == "HVAC"


def runs(B, level=None):
    """The supply and return ducts of the building being drawn."""
    return [(B.E[i], r) for i, r in B.R.items() if r["kind"] == "duct" and B.T[r["type"]].get("sys") in TINT and (level is None or r["level"] == level)]


def on(B, l):
    return runs(B, l["id"]) or l in B.below and any(r["kind"] == "item" and r["type"] in UNITS and r["level"] == l["id"] for r in B.R.values())


def tags(B):
    """The mark of every unit on the sheets: {id: "AH-1"}."""
    out = {}
    gas = any(r["type"] == "DG-GMETER" for r in B.R.values())
    for pre, kinds in (("F" if gas else "AH", ("DG-AHU", "DG-AHA")), ("OU", ("DG-OUT",)), ("WU", ("DG-MINI",)), ("SU", ("DG-MINO",)), ("RTU", (*(t for t in UNITS if t.startswith("FT-")), "I-RTU"))):
        for j, i in enumerate(sorted((i for i, r in B.R.items() if r["type"] in kinds), key=lambda i: (B.E[i].get("mark") or "", i)), 1):
            out[i] = f"{pre}-{j}"
    return out


def _size(B, e):
    t = B.T[e["type"]]
    return (e.get("size") or t.get("size") or "").replace(" in", '"') if t.get("flex") else f"{(e.get('w') or t['w'] / 12) * 12:.0f}x{(e.get('d') or t['d'] / 12) * 12:.0f}"


def _mark(sh, c, q, h=.5, w=.5, rot=0.0):
    """An outlet or a thermostat; w and h are half its size on the paper."""
    import drawsheets as D
    k = sh.k
    r = math.radians(rot)
    at = lambda x, y: (c[0] + x * math.cos(r) + y * math.sin(r), c[1] - x * math.sin(r) + y * math.cos(r))
    if q in "sr":
        color = BLUE if q == "s" else ORANGE
        sh.path([at(-w, -h), at(w, -h), at(w, h), at(-w, h)], "medium", color, fill=D.WHITE, close=True)
        sh.line(at(-w, -h), at(w, h), "thin", color)
        if q == "s":
            sh.line(at(-w, h), at(w, -h), "thin", color)
        return
    if q == "f":
        sh.rect(c[0] - 6.5 * k, c[1] - 6.5 * k, c[0] + 6.5 * k, c[1] + 6.5 * k, "medium", fill=D.WHITE)
    else:
        sh.circle(c, 6.5 * k, "medium", fill=D.WHITE)
    sh.text(*c, {"t": "T", "f": "F", "d": "DV", "h": "RV"}[q], 7 if q in "tf" else 6, True, anchor="m", take=False)


def air_plan(sh, B, S, info, l):
    """Units, ducts, outlets with their airflow and thermostats on one floor."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    past = D.stoops(B, l)
    X, label = D.plan_box(sh, B, nw, D.pads(B, l, (5.5, 3 + past.get("bottom", 0), 5.5, 6 + past.get("top", 0))), most=S["plan_scale"])
    D.shell(sh, X, B, l, walls="gray", tags=False, skip=("AH", "F", "OU"))
    below, mk = l in B.below, tags(B)
    first = B.main[0]
    if below:                                                         # the ducts that hang from the floor above
        for e, r in runs(B, first["id"]):
            z = e.get("zs") or [e["z"]] * len(e["path"])
            for a, b, p, q in zip(e["path"], e["path"][1:], z, z[1:]):
                if min(p, q) < 0 and math.dist(a, b) > .1 and not B.T[e["type"]].get("flex"):
                    w = (e.get("w") or B.T[e["type"]]["w"] / 12) / 2
                    u = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
                    sh.path([X((s[0] - u[1] * w * v, s[1] + u[0] * w * v)) for s, v in ((a, 1), (b, 1), (b, -1), (a, -1))], "thin", D.MID, dash="dash", close=True)
                    if math.dist(a, b) > 6:                           # its size, so the basement sheet can be read alone
                        c = X(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
                        up = abs(u[1]) > abs(u[0])
                        sh.text(c[0], c[1], _size(B, e), S["small"], color=D.MID, anchor="m", box=True, rot=90 if up else 0)
    mine = sorted(runs(B, l["id"]), key=lambda q: min(q[0].get("zs") or [q[0]["z"]]))
    metal = [q for q in mine if not B.T[q[0]["type"]].get("flex")]
    long_, drops, flat = [], [], []
    for sysn in (RETURN, SUPPLY):
        part = [q for q in metal if B.T[q[0]["type"]]["sys"] == sysn]
        color, tint = TINT[sysn]
        shapes = []
        for e, r in part:
            t = B.T[e["type"]]
            w, d = e.get("w") or t["w"] / 12, e.get("d") or t["d"] / 12
            for a, b in zip(e["path"], e["path"][1:]):
                n = math.dist(a, b)
                if n < .05:
                    drops.append((a, w, d, color, tint))
                    continue
                u = ((b[0] - a[0]) / n, (b[1] - a[1]) / n)
                shapes.append([X((s[0] - u[1] * w / 2 * v, s[1] + u[0] * w / 2 * v)) for s, v in ((a, 1), (b, 1), (b, -1), (a, -1))])
                long_.append((n, a, b, w, _size(B, e), color))
        flat += shapes
        for q in shapes:
            sh.path(q, "medium", color, close=True)
        for q in shapes:                                              # the fill covers the lines where two pieces meet
            sh.path(q, "thin", tint, fill=tint, close=True)
    for (x, y), w, d, color, tint in drops:                           # a duct that goes up or down
        c, w, d = X((x, y)), max(w, .8) / 2 * X.p, max(d, .6) / 2 * X.p
        sh.rect(c[0] - w, c[1] - d, c[0] + w, c[1] + d, "medium", color, fill=tint)
        sh.line((c[0] - w, c[1] - d), (c[0] + w, c[1] + d), "thin", color)
        sh.line((c[0] - w, c[1] + d), (c[0] + w, c[1] - d), "thin", color)
        sh.taken.append((c[0] - w, c[1] - d, c[0] + w, c[1] + d))
    for e, r in mine:
        if B.T[e["type"]].get("flex"):
            P = [X(p) for p in e["path"]]
            P = [P[0]] + [b for a, b in zip(P, P[1:]) if math.dist(a, b) > .5]
            if len(P) > 1:
                sh.path(P, "heavy", BLUE)
                for a, b in zip(P, P[1:]):                            # lettering keeps off it
                    m = max(1, int(math.dist(a, b) / (7 * k)))
                    sh.taken += [(q[0] - 1.5 * k, q[1] - 1.5 * k, q[0] + 1.5 * k, q[1] + 1.5 * k) for q in ((a[0] + (b[0] - a[0]) * j / m, a[1] + (b[1] - a[1]) * j / m) for j in range(m + 1))]
    for i, r in B.R.items():
        s = B.T[r["type"]].get("sys") if r["kind"] == "pipe" and r["level"] == l["id"] else None
        if s in ("Refrigerant", "Condensate"):
            sh.path([X(p) for p in B.E[i]["path"]], "medium", (.12, .50, .46) if s == "Refrigerant" else D.MID, dash="dash")
    # the units and the outlets
    cnt, said = {}, []
    for i, r in B.R.items():
        if i not in mk:
            continue
        e = B.E[i]
        t = B.T[r["type"]]
        if r["level"] == l["id"] or r["type"].startswith(("FT-RTU", "I-RTU")) and l is first:
            b = _box(e, t)
            p, q = X((b[0], b[3])), X((b[2], b[1]))
            up = r["type"] == "DG-AHA" or r["type"].startswith(("FT-RTU", "I-RTU"))
            sh.path([p, (q[0], p[1]), q, (p[0], q[1])], "medium", D.BLACK, fill=None if up else D.WHITE, dash="dash" if up else None, close=True)
            c = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            sh.taken.append((p[0], p[1], q[0], q[1]))
            sh.text(*c, mk[i], 8, True, anchor="m", box=True)
    for i, r in B.on(l):
        if r["type"] == "DG-HEAT":
            q = [X(p) for p in r["plan"]["poly"]]
            sh.path(q, "medium", D.BLACK, fill=D.WHITE, close=True)
            sh.put([((q[0][0] + q[2][0]) / 2 + a * k, (q[0][1] + q[2][1]) / 2 + b * k) for a, b in ((0, 9), (0, -9), (10, 0), (-10, 0))], "H", 8, bold=True)
        q = OUTLETS.get(r["type"])
        if not q:
            continue
        e, t = B.E[i], B.T[r["type"]]
        cnt[q] = cnt.get(q, 0) + 1
        c = X(e["p"])
        w, h = max(t["w"] / 2 * X.p, 4 * k), max(t["d"] / 2 * X.p, 2.6 * k)
        _mark(sh, c, q, h, w, e.get("rot") or 0)
        g = max(w, h) if q in "sr" else 7 * k
        sh.taken.append((c[0] - g, c[1] - g, c[0] + g, c[1] + g))
        if q in "sr" and e.get("cfm"):
            said.append((c, g, f"{e['cfm']:,.0f}", BLUE if q == "s" else ORANGE))
    n = len(sh.taken)                                                 # names and airflow stay off the ducts where they can
    sh.taken += [(min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)) for q in flat]
    if not below:
        D.room_names(sh, X, B, l, area=False, color=D.MID)
    for c, g, t, color in said:
        w = sh.len(t, 7.2, True) / 2
        sh.put([(c[0] + dx * (g + w + 2 * k), c[1] + dy * (g + 5 * k)) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1), (2, 0), (-2, 0), (0, 2), (0, -2), (1.6, 1.6), (-1.6, 1.6), (1.6, -1.6), (-1.6, -1.6))], t, 7.2, bold=True, color=color)
    del sh.taken[n:n + len(flat)]
    done = []
    for n, a, b, w, t, color in sorted(long_, key=lambda q: -q[0]):   # a size on each length of duct that has room for it
        tw = sh.len(t, 6.8, True) + 3 * k
        side = abs(a[0] - b[0]) < abs(a[1] - b[1])
        for f in (.5, .3, .7, .15, .85):
            c = X((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
            if n * X.p < tw * 1.1 or any(t == u and math.dist(c, v) < 60 * k for u, v in done):
                break
            wide = w * X.p > 8.5 * k
            for v in (0,) if wide else (1, -1):
                o = v * (w / 2 * X.p + 5 * k)
                p = (c[0] + o, c[1]) if side else (c[0], c[1] + o)
                hx, hy = (3.6 * k, tw / 2) if side else (tw / 2, 3.6 * k)
                if sh.free((p[0] - hx, p[1] - hy, p[0] + hx, p[1] + hy), .2):
                    sh.text(*p, t, 6.8, True, anchor="m", rot=90 if side else 0, color=color)
                    done.append((t, c))
                    break
            else:
                continue
            break
    title = f"{l['name'] + ' h' if len(B.floors) > 1 else 'H'}eating and cooling plan"
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, title, label)
    D.bar(sh, x0 + max(330 * k, sh.len(title, S["head"], True) + 70 * k), y1 - 16 * k, X.p)
    nx = x1 - nw + 18 * k
    sh.text(nx, y0 + S["head"] * k * .5, "LEGEND AND COUNTS", S["head"], True)
    y = y0 + S["head"] * k * 1.35
    sh.line((nx, y), (x1, y), "medium")
    y += 18 * k
    for q, t in TEXT.items():
        if cnt.get(q):
            _mark(sh, (nx + 14 * k, y), q, 4 * k if q == "s" else 6 * k, 9 * k if q == "s" else 6 * k)
            sh.text(nx + 34 * k, y, t)
            sh.text(x1, y, str(cnt[q]), bold=True, anchor="r")
            y += 21 * k
    for pre, t in (("WU", "Wall unit, ductless"), ("SU", "Outdoor unit of a wall unit"), ("H", "Electric baseboard heater, 4 ft")):
        n = sum(r["type"] == "DG-HEAT" for i, r in B.on(l)) if pre == "H" else sum(m.startswith(pre) and B.R[i]["level"] == l["id"] for i, m in mk.items())
        if n:
            sh.text(nx + 14 * k, y, pre, 8, True, anchor="m")
            sh.text(nx + 34 * k, y, t)
            sh.text(x1, y, str(n), bold=True, anchor="r")
            y += 21 * k
    feet = {}
    for e, r in mine:
        n = (B.T[e["type"]]["sys"], bool(B.T[e["type"]].get("flex")))
        feet[n] = feet.get(n, 0) + r["q"]["length"]
    for (sysn, flex), n in sorted(feet.items(), key=lambda q: (q[0][0] == RETURN, q[0][1])):
        color, tint = TINT[sysn]
        if flex:
            sh.line((nx, y), (nx + 28 * k, y), "heavy", color)
        else:
            sh.rect(nx, y - 4 * k, nx + 28 * k, y + 4 * k, "medium", color, fill=tint)
        sh.text(nx + 34 * k, y, "Flexible duct" if flex else f"{sysn[:-4]} duct, width x depth in inches")
        sh.text(x1, y, f"{n:,.0f} ft", bold=True, anchor="r")
        y += 21 * k
    if below:
        sh.line((nx, y), (nx + 28 * k, y), "thin", D.MID, "dash")
        y = sh.para(nx + 34 * k, y - 6 * k, "Ducts under the first floor overhead, counted on its own sheet", x1 - nx - 34 * k) + 10 * k
    if any(r["kind"] == "pipe" and r["level"] == l["id"] and B.T[r["type"]].get("sys") == "Refrigerant" for r in B.R.values()):
        sh.line((nx, y), (nx + 28 * k, y), "medium", (.12, .50, .46), "dash")
        sh.text(nx + 34 * k, y, "Refrigerant lines to the outdoor unit")
        y += 21 * k
        sh.line((nx, y), (nx + 28 * k, y), "medium", D.MID, "dash")
        sh.text(nx + 34 * k, y, "Condensate drain")
        y += 21 * k
    sh.notes(nx, y + 8 * k, x1 - nx, "Heating and cooling notes", _notes(B, l), bottom=y1)


PASS = "Where a duct and a pipe cross, one steps over, under or around the other. Where two still meet, in this drawing or on site, the drain keeps its slope and the other one moves."


def _notes(B, l):
    import fitout
    below, first = l in B.below, l is B.main[0]
    n = [ROUGH]
    if fitout.is_fitout(B.m):
        return n + ["The rooftop units are taken as new. Where the building already has units, take them out of the estimate and check their size and age.", "An engineer checks the roof framing for the weight of the units and the openings under them.", "Ducts run above the ceiling, over the pipes and lights. Find the depth of the roof framing before the ducts are made.", PASS,
                    "The flexible runout to each diffuser is in the price of the diffuser.", "Restrooms draw their air from the hall under the door and send it out through the fan.", *(["The kitchen has no return, so grease and smells stay out of the ducts. Its hood takes the air out: see the hood sheet for the exhaust, the makeup air and their ducts."] if restaurant.is_one(r["type"] for r in B.R.values()) else []), *(["Soiled holding has no return. Its fan sends the air outside, so it draws from the hall under the door."] if clinic.is_one(B.m) else []), "Smoke detectors and shutdown for the units, and outside air amounts, follow the code in force."]
    import drawhard
    if not drawhard.lived_in(B):                                       # a clinic, a school, an office building from the modeler
        T = {r["type"] for r in B.R.values()}
        top = l is B.main[-1]
        return n + ["Ducts hang under the first floor. Keep head room where people walk." if below else "Ducts run above the ceiling, under the " + ("roof" if top else "floor over it") + ". Find the depth of the framing before the ducts are made, and leave room for lights and pipes under them.", PASS,
                    *(["An engineer checks the framing for the weight of the units and the openings under them."] if any("RTU" in (t or "") for t in T) else ["No heating or cooling unit stands in the model. Place one, or price it apart."] if not tags(B) else []),
                    *(["The first feet of flexible runout to each diffuser are in the price of the diffuser."] if "I-DIFF" in T else []),
                    *(["Exhaust fans and grilles send the air of restrooms and rooms that smell outside. Those rooms draw from the hall under the door."] if T & {"DG-FAN", "I-EXH"} else ["No exhaust fan stands in the model. Restrooms, janitor rooms and soiled rooms need one."]),
                    "Smoke detectors and shutdown for the units, fire dampers where a duct crosses a rated wall, and outside air amounts follow the code in force."]
    flat = [r for r in B.R.values() if r["type"] == "DG-AHA"]
    hot = any(r["type"] == "DG-GMETER" for r in B.R.values())
    where = "Ducts hang under the first floor and dip under the beam where they cross it. Keep head room where people walk, and seal and insulate them." if below or first and B.below else "Ducts and the " + ("furnace" if hot else "air handler") + " are in the attic. Seal the joints and insulate the ducts for an attic." if flat and not first else "Ducts run in the attic, over the ceiling. Seal the joints and insulate them for an attic." if len(B.main) == 1 else "Ducts run in the floor over these rooms. Where one crosses the joists, use open-web joists or drop the ceiling under it. That work is not priced here."
    n += [where, PASS]
    if below:
        return n + (["Each wall unit heats and cools the room it is in, with its own outdoor unit and thermostat. A small pump lifts its water outside. The bath has an electric heater.", "The storage and mechanical rooms get no heat of their own."] if any(r["type"] == "DG-MINI" for r in B.R.values()) else ["The basement is unfinished and gets no register."])
    n += ["Every sleeping room needs a way for air to get back to the return: a gap under the door or a grille over it.", "Bath fans, the range hood and the dryer each have their own duct to the outside."]
    if flat and not first:
        n += ["Put a drain pan with its own drain or a float switch under the attic " + ("furnace" if hot else "air handler") + ", and a floor, a light and a way in to serve it.", "The attic framing carries the " + ("furnace" if hot else "air handler") + ". The engineer checks it."]
    if "Garage" in " ".join(e.get("name") or "" for e in B.m["els"] if e["kind"] == "room"):
        n.append("No duct opens into the garage. Seal ducts that pass through its wall or ceiling the way the code asks.")
    return n


def schedules(sh, B, S, info, l):
    """The units, the air of every room and what the estimate counts."""
    import drawmep
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    right = max(430 * k, (x1 - x0) * .34)
    w = x1 - x0 - right - 26 * k
    mk = tags(B)
    lev = {q["id"]: q["name"] for q in B.m["levels"]}
    outs = [(B.E[i], OUTLETS[r["type"]], r["level"]) for i, r in B.R.items() if r["type"] in OUTLETS]
    shop = any(m.startswith("RTU") for m in mk.values())
    main = [q["id"] for q in B.main]
    rows = []
    for i, m in sorted(mk.items(), key=lambda q: (("AH", "F", "OU", "WU", "SU", "RTU").index(q[1].split("-")[0]), q[1])):
        t = B.T[B.R[i]["type"]]
        tons = next((float(c[2]) for c in t["cost"] if c[0] == "HV-SPLIT"), None) or next((float(n) for n in re.findall(r"(\d+) ton", t["name"])), 0)
        if m.startswith("RTU"):
            serves, where = "The part of the floor under it", "On the roof"
        elif m[:2] in ("OU", "SU"):
            serves, where = (("F" if "F-1" in mk.values() else "AH") if m[0] == "O" else "WU") + m[2:], "Outside, on a pad"
        elif m.startswith("WU"):
            serves = where = next((B.E[s["room"]]["name"] for s in B.sol["spaces"] if s["level"] == B.R[i]["level"] and s["room"] and G.inside(B.E[i]["p"], s["poly"])), "Basement")
        else:
            lv = B.R[i]["level"]
            serves = ("The first floor" if any(q.startswith("WU") for q in mk.values()) else "The house") if len(main) == 1 else lev[lv] if lv in main else lev[main[0]]
            where = "Attic" if B.R[i]["type"] == "DG-AHA" else next((B.E[s["room"]]["name"] for s in B.sol["spaces"] if s["level"] == lv and s["room"] and G.inside(B.E[i]["p"], s["poly"])), lev[lv])
        rows.append([m, t["name"].split(",")[0], where, serves, f"{tons:g}" if tons else "-", f"{tons * AIR:,.0f}" if tons else "-"])
    y, _ = D.table(sh, x0, y0, w, "Equipment schedule", ["Mark", "Unit", "Where", "Serves", "Tons", "CFM, nominal"], rows, [.8, 3.0, 2.1, 2.6, .7, 1.2], y1)
    food = restaurant.is_one(r["type"] for r in B.R.values())
    rule = f"{restaurant.AIR['Dining room']:g} CFM for each SF of dining room, {restaurant.AIR['Kitchen']:g} in the kitchen and 1 elsewhere" if food else f"a ton for each {AIR} SF, at 1 CFM for each SF" if shop else f"about a ton for each {HOUSE_SF} SF"
    import drawhard
    import fitout
    hand = not fitout.is_fitout(B.m) and not drawhard.lived_in(B)    # a clinic, a school or an office building from the modeler
    y = sh.para(x0, y + 8 * k, f"The units are the ones placed in the model. A ton is taken as {AIR} CFM. Nobody has calculated the loads yet." if hand else f"Unit sizes are by floor area: {rule}. A ton is taken as {AIR} CFM. They are not the result of a load calculation.", w, S["small"]) + 14 * k
    rows, tot = [], [0, 0, 0, 0]
    for s in sorted((s for s in B.sol["spaces"] if s["room"]), key=lambda s: (str(B.E[s["room"]].get("number") or ""), B.E[s["room"]].get("name") or "")):
        e = B.E[s["room"]]
        a = [[o.get("cfm") or 0 for o, q, lv in outs if q == kind and lv == s["level"] and G.inside(o["p"], s["poly"])] for kind in "sr"]
        fan = any(q == "f" and lv == s["level"] and G.inside(o["p"], s["poly"]) for o, q, lv in outs)
        if not a[0] and not a[1] and not fan:
            continue
        rows.append([str(e.get("number") or ""), e.get("name") or "Room", f"{s['area']:,.0f}", str(len(a[0]) or "-"), f"{sum(a[0]):,.0f}" if a[0] else "-", str(len(a[1]) or "-"), f"{sum(a[1]):,.0f}" if a[1] else "-", "Fan" if fan else "-"])
        for j, v in enumerate((len(a[0]), sum(a[0]), len(a[1]), sum(a[1]))):
            tot[j] += v
    rows.append(["", "Total", "", *(f"{v:,.0f}" for v in tot), ""])
    size = S["note"]
    while size > 6.5 and (len(rows) + 3) * size * 1.75 * k > y1 - y:
        size -= .3
    D.table(sh, x0, y, w, "Air for each room", ["No.", "Room", "SF", "Supply outlets", "Supply CFM", "Return grilles", "Return CFM", "Exhaust"], rows, [.7, 3, .8, 1.3, 1.2, 1.3, 1.2, .9], y1, size)
    nx = x1 - right
    y = drawmep.pricelist(sh, B, nx, y0, right, y1 - 200 * k, AIRS, D)
    sh.notes(nx, y + 16 * k, right, "Schedule notes", ["The table above holds the same quantities as the estimate. Sheet metal is priced by the pound and its insulation by the square foot of duct surface.", ROUGH,
             *(["Ducts are sized for a pressure loss of 0.08 in of water in each 100 ft. The mechanical contractor sets the final sizes and balances the air."]),
             *(["Each furnace is priced with its vent, as one of about 80 MBH whatever its size here. The cooling coil and its outdoor unit are priced by the ton.", "Gas pipe, the furnace vents and the sizes they were given are on the gas piping sheet."] if any(m.startswith("F-") for m in mk.values()) else ["The price of a split heat pump covers its air handler and its outdoor unit. Backup heat is chosen with the unit.", "For gas heat, choose it under Heating, hot water and cooking and draw the set again."] if not shop and not hand else [*(["Curbs, cranes, structural work and roof patching are not in this list."] if shop else ["No rooftop unit stands in the model, so none is in this list."])] if hand else ["Each rooftop unit is priced with its curb. Cranes, structural work and roof patching are not in this list.", "Gas piping to the units is not drawn or priced."]),
             "Testing and balancing, permits and controls beyond the thermostats are not in this list."], bottom=y1)


HIDE = {"DG-REG", "DG-RET", "DG-TSTAT", "DG-DVENT", "DG-RVENT"}
KEYS = {"air": air_plan, "airsched": schedules}
