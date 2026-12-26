"""Lays out a small restaurant inside an existing one-story shell: a dining room behind the storefront, a kitchen on one side of
the rear band, and the hall to the rear exit with the restrooms on its other side. fitout.py calls it for that use and keeps doing
what a store, an office and a restaurant share: the shell, the hall, the restrooms, the lights, the outlets and the way out.

Table service seats people at once and passes plates through an opening. Counter service puts an order counter in front of the
kitchen. The kitchen has one cook line under a wall hood, the sinks on the wall across from it, work tables between where the room
is wide enough, a walk-in cooler and a storage room behind.

systems() adds what only a kitchen needs: gas pipe, the ducts and fans of the hood, the air that replaces what the hood takes, and
the vent of the water heater. The grease waste is laid out with the other drains in drawmep.plumbing(). Everything is an object with
the starter price it already had, so the sheets and the estimate count the same things.

The numbers are common ones, laid out by rule for a first estimate. They are not a health department, mechanical or gas design.
Lengths are feet, as in fitout.py."""
import math

import bim

G = bim.G
_t = lambda id_, kind, name, color, cost, **k: {"id": id_, "kind": kind, "name": name, "color": color, "cost": cost, **k}
STEEL, KIT = "#C9CED1", "Kitchen"
TYPES = [
    _t("RS-T4", "item", "Table with four chairs", "#CDB89A", [], w=6, d=4, h=2.5, z=0),
    _t("RS-EXIT", "door", "Hollow metal door with panic bar, 3'-0\" x 7'-0\"", "#7D8790", [["DOOR-HM", "count", 1], ["PNT-DOOR", "count", 1], ["HW-PANIC", "count", 1]], w=3, h=7, leaf=1),
    _t("RS-T2", "item", "Table with two chairs", "#CDB89A", [], w=5.5, d=2.5, h=2.5, z=0),
    _t("RS-BOOTH", "item", "Booth, four seats", "#A98A6A", [], w=6, d=4, h=3.6, z=0),
    _t("RS-HOST", "item", "Host stand", "#B98F62", [], w=2.2, d=1.5, h=3.5, z=0),
    _t("RS-RANGE", "item", "Gas range, six burners with oven", STEEL, [["FS-ITEM", "count", 1]], w=3, d=2.7, h=3, z=0, sys=KIT),
    _t("RS-GRID", "item", "Gas griddle on a stand", STEEL, [["FS-ITEM", "count", 1]], w=3, d=2.6, h=3, z=0, sys=KIT),
    _t("RS-CHAR", "item", "Gas charbroiler on a stand", STEEL, [["FS-ITEM", "count", 1]], w=3, d=2.6, h=3, z=0, sys=KIT),
    _t("RS-FRY", "item", "Gas fryer, 40 lb", STEEL, [["FS-ITEM", "count", 1]], w=1.3, d=2.55, h=3.7, z=0, sys=KIT),
    _t("RS-TABLE", "item", "Stainless work table", "#DDE1E3", [["FS-COUNTER", "width", 1]], w=6, d=2.5, h=3, z=0, sys=KIT),
    _t("RS-DTABLE", "item", "Stainless dish table", "#DDE1E3", [["FS-COUNTER", "width", 1]], w=2.5, d=2.5, h=3, z=0, sys=KIT),
    _t("RS-HAND", "item", "Hand sink", "#F4F6F7", [["PL-LAV", "count", 1]], w=1.3, d=1.4, h=1, z=2, sys="Plumbing"),
    _t("RS-3C", "item", "Three-compartment sink with drainboards", "#F4F6F7", [["FS-SINK", "count", 1]], w=6.5, d=2.5, h=3.4, z=0, sys="Plumbing"),
    _t("RS-PREP", "item", "Prep sink", "#F4F6F7", [["FS-SINK", "count", 1]], w=2.5, d=2.5, h=3.4, z=0, sys="Plumbing"),
    _t("RS-DISH", "item", "Dishwasher, door type", "#DDE1E3", [["FS-DISH", "count", 1]], w=2.1, d=2.3, h=5.6, z=0, sys="Plumbing"),
    _t("RS-ICE", "item", "Ice machine with bin", "#DDE1E3", [["FS-ITEM", "count", 1]], w=2.5, d=2.6, h=5.8, z=0, sys=KIT),
    _t("RS-REACH2", "item", "Reach-in refrigerator, two doors", "#DDE1E3", [["FS-ITEM", "count", 1]], w=4.5, d=2.7, h=6.8, z=0, sys=KIT),
    _t("RS-REACH1", "item", "Reach-in refrigerator, one door", "#DDE1E3", [["FS-ITEM", "count", 1]], w=2.3, d=2.7, h=6.8, z=0, sys=KIT),
    *[_t(f"RS-WALK{w}", "item", f"Walk-in cooler, {w} x 8 ft", "#E4E9EB", [["FS-WALKIN", "count", w * 8]], w=w, d=8, h=7.6, z=0, sys=KIT) for w in (6, 8, 10)],
    _t("RS-HOOD", "item", "Exhaust hood, grease type, with fire suppression", STEEL, [["HV-HOOD", "width", 1], ["FS-HOODFIRE", "count", 1]], w=8, d=4, h=2, z=6.7, sys="Kitchen exhaust"),
    _t("RS-EF", "item", "Exhaust fan on the roof, grease type, on a curb", STEEL, [["HV-EF-ROOF", "count", 1]], w=2.4, d=2.4, h=2.4, z=1.2, sys="Kitchen exhaust"),
    _t("RS-MAU", "item", "Makeup air unit on the roof", STEEL, [["HV-MAU", "count", 4000]], w=6.5, d=3.2, h=3.2, z=.8, sys="Kitchen exhaust"),
    _t("RS-GREASE", "duct", "Grease duct, black steel, welded, with fire wrap", "#6B6B6B", [["HV-GREASEDUCT", "length", 1], ["HV-GREASEWRAP", "surface", 1]], w=16, d=16, sys="Kitchen exhaust"),
    _t("RS-MADUCT", "duct", "Makeup air duct", "#8FB5A0", [["HV-DUCT", "lb", 1]], w=20, d=14, sys="Makeup air", sizes=[{"n": f"{w} x {d} in", "w": w, "d": d} for w, d in ((14, 12), (18, 12), (20, 14), (24, 14), (28, 14), (30, 16))]),
    _t("RS-FS", "item", "Floor sink with grate", "#4F6E8A", [["PL-FLRSINK", "count", 1]], w=1, d=1, h=.05, z=0, sys="Plumbing"),
    _t("RS-GI", "item", "Grease interceptor, set in the floor", "#6E5B3C", [["PL-GREASE-HM", "count", 1]], w=2.5, d=1.6, h=2, z=0, sys="Plumbing"),
    _t("RS-WH", "item", "Water heater, gas, 100 gal", "#C9CED2", [["PL-WH-COMM", "count", 1]], w=2.3, d=2.3, h=6.2, z=0, sys="Plumbing"),
    {**next(dict(t) for t in bim.library()["types"] if t["id"] == "P-SAN-PVC"), "id": "RS-GWASTE", "name": "Grease waste, PVC", "color": "#8C6A2A", "sys": "Grease waste"},
    _t("RS-FEK", "item", "Class K extinguisher for cooking oil", "#D65745", [], w=.5, d=.5, h=1.6, z=2.4, sys="Life safety"),
    _t("RS-PASS", "window", "Pass opening with stainless shelf", "#DDE1E3", [["FS-COUNTER", "width", 1]], w=3, h=2.2, sill=3.6),
]
FIN = {"dining": ("FLR-LVT", "CLG-ACT", "BASE-RB", "PNT-WALL"), "kitchen": ("FLR-QUARRY", "CLG-VINYL", "BASE-TILE", "FRP")}
SERVICE = {"table": "Table service", "counter": "Counter service"}
FEATURES = {"r_deep": "a narrow, deep restaurant", "r_center": "a restaurant entrance in the middle of the storefront", "r_kitchen": "a large kitchen"}
LIMIT = (1200, 4000, 2200)
SEATS = (16, 110)
# thousand Btu an hour, usual inputs; amps and poles of what has a circuit of its own
MBH = {"RS-RANGE": 210, "RS-GRID": 90, "RS-CHAR": 90, "RS-FRY": 90, "RS-WH": 199}
SHORT = {"RS-RANGE": "Range", "RS-GRID": "Griddle", "RS-CHAR": "Charbroiler", "RS-FRY": "Fryer", "RS-WH": "Water heater"}
POWER = {"Dishwasher": (60, 3), "Walk-in cooler": (20, 2), "Ice machine": (20, 1), "Reach-in refrigerator": (20, 1), "Exhaust fan": (20, 3), "Makeup air unit": (20, 3), "Hood controls and lights": (20, 1), "Cook line controls": (20, 1), "Water heater controls": (15, 1)}
DUTY = {"RS-RANGE": ("heavy", 400), "RS-CHAR": ("heavy", 400), "RS-GRID": ("medium", 300), "RS-FRY": ("medium", 300)}      # CFM a foot of a wall canopy hood
FAN, BACK = 3000, .8    # most CFM a fan takes, the share of it that the makeup air unit brings back
AIR = {"Dining room": 2.0, "Kitchen": 1.2}      # CFM a square foot from the rooftop units
AISLE, COOK = 3.0, 3.9  # clear ways: between tables, along the cook line
BOOTH, WIDE = 4.0, 5.0  # how far a booth comes out from the wall, the way from the entrance to the hall
LINES = ("RS-RANGE", "RS-GRID", "RS-FRY"), ("RS-RANGE", "RS-GRID", "RS-FRY", "RS-FRY"), ("RS-CHAR", "RS-RANGE", "RS-GRID", "RS-FRY", "RS-FRY"), ("RS-CHAR", "RS-RANGE", "RS-RANGE", "RS-GRID", "RS-FRY", "RS-FRY")
_T = {t["id"]: t for t in TYPES}
_wide = lambda ids: sum(_T[i]["w"] for i in ids) + .05 * (len(ids) - 1)


# ---------------------------------------------------------------- the dining room
def _hits(b, blocks):
    return any(b[0] < q[2] - .01 and b[2] > q[0] + .01 and b[1] < q[3] - .01 and b[3] > q[1] + .01 for q in blocks)


def seating(c, F):
    """[(type, x, y, rot)] of the tables: booths along the side walls, columns of tables between them, each reached from a clear way
    along it. The ways from the entrance to the hall, to the kitchen door and to the counter stay open."""
    W, x0, x1, y0, y1 = c["W"], F.TD, c["W"] - F.TD, F.TF, c["yb"] - F.TP / 2
    xc = (c["xh"] + c["xr"]) / 2
    main = x1 - BOOTH - WIDE                                          # left edge of the way to the hall
    deep = 12.9 if c["service"] == "counter" else 4.6
    keep = [(c["xd"] - 3.3, y0, c["xd"] + 3.3, y0 + 6.3), (xc - 3, y1 - 5, xc + 3, y1), (x0 - 1, y1 - deep, xc, y1)]
    if c["center"]:                                                   # from the middle of the front over to that way
        keep.append((min(c["xd"], main), y0, main + WIDE, y0 + 4))
    out = []
    host = (x1 - 3.6, y0 + 1.5, x1, y0 + 6) if not c["center"] else None

    def column(x, w, typ, rot, long, gap, y, end):
        """Fills a column from the front to the back."""
        while y + long <= end + .01:
            b = (x - w / 2, y, x + w / 2, y + long)
            if _hits(b, keep) or host and c["service"] == "table" and _hits(b, [host]):
                y += .5
                continue
            out.append((typ, x, y + long / 2, rot))
            y += long + gap
        if typ == "RS-T4" and y + 2.5 <= end + .01 and not _hits((x - w / 2, y, x + w / 2, y + 2.5), keep):
            out.append(("RS-T2", x, y + 1.25, 0))
    column(x0 + BOOTH / 2, BOOTH, "RS-BOOTH", 90, 6.0, 0, y0 + .4, y1 - .4)
    column(x1 - BOOTH / 2, BOOTH, "RS-BOOTH", 270, 6.0, 0, y0 + .4, y1 - .4)
    a = x0 + BOOTH
    room = main - a
    n = int((room + .01) // (6 + AISLE))
    if n:
        gap = (room - 6 * n) / n
        for i in range(n):
            column(a + gap + 3 + i * (6 + gap), 6.0, "RS-T4", 0, 4.0, 1.5, y0 + AISLE + .3, y1 - .4)
    return out


seats = lambda T: sum(2 if t[0] == "RS-T2" else 4 for t in T)


# ---------------------------------------------------------------- the kitchen
def kitchen(c, F, people=60):
    """Where everything in the kitchen stands: {"line", "hood", "wall", "island", "front", "walk", ...}, or None where it does not fit."""
    x0, ky0, xk = F.TD, c["yb"] + F.TP / 2, c["xh"] - F.TP / 2
    KW, rear = xk - x0, c["D"] - F.TF
    walk = 0 if KW < 13 else 6 if KW < 16.1 else 8 if KW < 19 else 10
    deep = 8.2 if walk else 6.0                                       # the strip at the back: walk-in cooler and storage
    ys = rear - deep - F.TP / 2                                       # middle of the wall in front of it
    ky1 = ys - F.TP / 2
    q = {"KW": KW, "ky0": ky0, "ky1": ky1, "ys": ys, "walk": walk, "front": c["service"] == "counter" or KW >= 16.1, "items": []}
    put = lambda typ, x, y, rot, w=None: q["items"].append((typ, x, y, rot, w))
    # the cook line on the side wall, with the hood 6 in past it at both ends
    y, end = ky0 + .65, ky1 - 3.4
    most = 2 if people <= 45 else 3 if people <= 95 else 4
    line = next((s for s in reversed(LINES[:most]) if _wide(s) <= end - y), None)
    if not line:
        return None
    q["line"], q["span"] = line, (y, y + _wide(line))
    for typ in line:
        put(typ, x0 + .15 + _T[typ]["d"] / 2, y + _T[typ]["w"] / 2, 90)
        y += _T[typ]["w"] + .05
    q["hood"] = (x0 + 2.0, sum(q["span"]) / 2, _wide(line) + 1.0)
    # the sinks on the wall of the hall, clear of the door
    a, b = ky0 + 4.4, ky1 - .1
    wall = [("RS-HAND", 1.7), ("RS-PREP", 2.6), ("RS-3C", 6.6)]
    free = b - a - sum(w for _, w in wall)
    if free < 0:
        return None
    more = [("RS-ICE", 2.6), ("RS-REACH1" if walk else "RS-REACH2", 2.4 if walk else 4.6)]
    q["dish"] = free >= 7.3 and people > 24
    if q["dish"]:
        wall += [("RS-DTABLE", 2.55), ("RS-DISH", 2.15), ("RS-DTABLE", 2.55)]
        free -= 7.25
    for t in list(more):
        if free >= t[1]:
            wall.insert(1, t)
            free -= t[1]
            more.remove(t)
    y = a
    for typ, w in wall:
        put(typ, xk - .1 - _T[typ]["d"] / 2, y + w / 2, 270)
        y += w
    # on the front wall, right of the way along the cook line
    f0, f1 = x0 + 3 + COOK + .4, xk - 4.7
    used = 0
    if q["front"]:
        for t in list(more):
            if f0 + used + t[1] <= f1:
                put(t[0], f0 + used + t[1] / 2, ky0 + .1 + _T[t[0]]["d"] / 2, 180)
                used += t[1]
                more.remove(t)
    q["left"] = [t[0] for t in more]                                  # what goes to the storage room
    # work tables between the two
    top = ky0 + (2.8 + 3.6 if used else 4.0)
    L = min(12, math.floor((ky1 - 3.5 - top) * 2) / 2)
    x = x0 + 3 + COOK + 1.25
    free = xk - 2.8 - (x + 1.25)
    if free >= 3.6 and L >= 4:
        put("RS-TABLE", x, top + L / 2, 90, L)
        n = max(0, min(2, int((free - 3.6) // 6.1)))                  # more of them where the kitchen is wide, with even ways between
        for i in range(n):
            x += 2.5 + (free - 2.5 * n) / (n + 1)
            put("RS-TABLE", x, top + L / 2, 90, L)
    return q


def candidates(brief, F):
    lo, hi, usual = LIMIT
    ask, out = brief["seats"], []
    if brief["sf"] or brief["width"] and brief["depth"]:
        areas = [brief["sf"]]
    elif ask:                                                         # the size that this many seats take
        areas = [min(hi, max(lo, ask * k)) for k in (30, 34, 38, 43)]
    else:
        areas = [usual]
    seen = set()
    for sf in dict.fromkeys(areas):
        for W, D in F._shapes({**brief, "sf": sf}):
            if not 26 <= W <= 50 or not 40 <= D <= 130 or (W, D) in seen or not lo * .97 <= W * D <= hi * 1.03:
                continue
            seen.add((W, D))
            xr = W - F.TD - F.WR - F.TP / 2
            xh = xr - F.HALL - F.TP
            x1 = W - F.TD
            for baths in ((2,) if not brief["baths"] else (brief["baths"],)):
                low = baths * (F.WR + F.TP) + 4.3 + F.TF
                for extra in range(0, 49):
                    bh = F.half(low + extra / 2)
                    yb = D - bh
                    if yb < 17:
                        break
                    for service in (brief["service"],):
                        for center in (0, 1) if W >= 34 else (0,):
                            c = {"W": W, "D": D, "xr": xr, "xh": xh, "yb": yb, "bh": bh, "baths": baths, "service": service, "center": center, "xd": W / 2 if center else x1 - BOOTH - WIDE / 2}
                            c["tables"] = seating(c, F)
                            n = c["seats"] = seats(c["tables"])
                            if n < 12:
                                continue
                            q = kitchen(c, F, n)
                            if not q:
                                continue
                            c["kitchen"] = q
                            own = {"Dining room": (W - 2 * F.TD) * (yb - F.TF - F.TP / 2), "Kitchen": q["KW"] * (q["ys"] - yb) + (q["walk"] * 8.2)}
                            people = sum(p[3] for p in F.persons("restaurant", W * D, own))
                            if people > 150:
                                continue
                            share = q["KW"] * (bh - F.TF) / (W * D)
                            cost = 12 * max(0, abs(share - .30) - .03) ** 2 * 10 + .45 * abs(math.log(D / W / 1.7)) + .1 * center + (.35 if n > 30 and not q["dish"] else 0) + .15 * len(q["left"]) * bool(q["walk"])
                            cost += 3.0 * abs(math.log(n / ask)) if ask else 1.2 * max(0, W * D / n - 30) / 30
                            cost += .6 if people >= 100 and not brief["sprinklers"] else 0
                            out.append({**c, "people": people, "cost": cost, "f": {"r_deep": F._c((D / W - 1.7) * 1.6), "r_center": 1.0 if center else -1.0, "r_kitchen": F._c((share - .30) * 14)}})
    return out


# ---------------------------------------------------------------- the rooms and what stands in them
def rear(K, c, F, hall_r, y):
    """Behind the restrooms: the janitor's closet with the water heater, and an office where there is room for one."""
    W, D, xr = c["W"], c["D"], c["xr"]
    left = D - F.TF - y
    if left >= 13.6:
        a = y + left - 5.2                                            # the office first, the closet at the back
        K.wall(xr, a - F.TP / 2, W - F.TD / 2, a - F.TP / 2)
        K.room("Office", (xr + W - F.TD) / 2, y + 3.2, "office", "support")
        K.opening(hall_r, xr, y + 2.1, "D-WD-3070", swing=(xr + 3, y + 2.1), toward=(xr, y))
        K.item("FT-DESK", W - F.TD - 1.3, y + (a - F.TP - y) / 2 + .8, 90)
        y, left = a, 5.2
    ym = y + left / 2
    K.room("Janitor", (xr + W - F.TD) / 2, y + left * .3, "back", "support")
    out = left < 5.6
    K.opening(hall_r, xr, ym if left < 4.6 else y + 2.1, "D-WD-3070", swing=(xr - 3 if out else xr + 3, ym), toward=(xr, y))
    K.item("FT-MOP", W - F.TD - 1.05, D - F.TF - 1.05)
    K.item("RS-WH", W - F.TD - 2.05 - 1.6, D - F.TF - 1.3)
    if left >= 8:
        L = min(8, left - 3)
        K.item("FT-STOCK", W - F.TD - .85, y + .4 + L / 2, 270, w=L)


def rooms(K, c, brief, F, front, back, hall_l):
    W, D, yb, xh, xr = c["W"], c["D"], c["yb"], c["xh"], c["xr"]
    x0, x1, q = F.TD, W - F.TD, c["kitchen"]
    F._front(K, c, front, c["xd"], c["people"] >= 50)
    K.room("Dining room", x1 - BOOTH - WIDE / 2, yb / 2, "dining", "dining")
    K.opening(back, (xh + xr) / 2, yb, "FT-OPEN5")
    for typ, x, y, rot in c["tables"]:
        K.item(typ, x, y, rot)
    if c["service"] == "table":
        K.item("RS-HOST", x1 - 1.4, F.TF + 4, 270) if not c["center"] else K.item("RS-HOST", c["xd"] - 2.2, F.TF + 5.4, 0)
    else:                                                             # the order counter, 3 ft for the clerk behind it, and a gate at its end
        end = xh - 5.2
        L = min(16.0, end - x0)
        if end - L - x0 < 3:
            L = math.floor((end - x0 - .05) * 2) / 2                   # to the wall; a filler closes what is left
        K.item("FT-CASH", end - L / 2, yb - F.TP / 2 - 1.8 - 3.05 - 1.25, 180, w=L)
        b0 = max(end - L, x0 + .05)
        K.item("FT-BACK", (b0 + end) / 2, yb - F.TP / 2 - .9, 180, w=end - b0)
    # kitchen
    K.room("Kitchen", x0 + 3 + COOK / 2 if q["KW"] < 16.1 else x0 + (3.8 if K.m else .62 * q["walk"]) if q["walk"] else (x0 + xh - 2.7) / 2, q["ky0"] + 1.6 if q["KW"] < 16.1 else q["ky1"] - 1.6, "kitchen", "kitchen")
    if q["front"]:
        K.opening(back, xh - 2.6, yb, "D-WD-3070", swing=(xh - 2.6, yb + 3), toward=(xh, yb))
    else:
        K.opening(hall_l, xh, yb + 2.4, "D-WD-3070", swing=(xh - 3, yb + 2.4), toward=(xh, yb))
    K.opening(back, x0 + 3 + COOK / 2 + .4, yb, "RS-PASS", "window", w=3)
    for typ, x, y, rot, w in q["items"]:
        K.item(typ, x, y, rot, **({"w": w} if w else {}))
        if typ == "RS-3C":
            K.item("RS-GI", x, y, rot, z=-2.0)
        if typ in ("RS-PREP", "RS-DTABLE") and (typ == "RS-PREP" or not any(e["type"] == "RS-FS" and abs(e["p"][1] - y) < 5 for e in K.els if e["kind"] == "item")):
            K.item("RS-FS", x, y, 0)
    for typ, x, y, rot, w in q["items"]:                              # the ice machine drains into a floor sink within reach
        if typ == "RS-ICE" and not any(e.get("type") == "RS-FS" and math.dist(e["p"], (K.mx(x), y)) < 5 for e in K.els):
            K.item("RS-FS", x, y + _T[typ]["d"] / 2 + .55, 0) if rot == 180 else K.item("RS-FS", x - _T[typ]["d"] / 2 - .55, y, 0)
    K.item("RS-HOOD", q["hood"][0], q["hood"][1], 90, w=q["hood"][2])
    # the strip at the back
    ys, rear_, xk = q["ys"], D - F.TF, xh - F.TP / 2
    xs = x0
    if q["walk"]:
        K.item(f"RS-WALK{q['walk']}", x0 + .1 + q["walk"] / 2, rear_ - .1 - 4, 0)
        xw = x0 + q["walk"] + .25 + F.TP / 2
        K.wall(xw, ys, xw, D - F.TF / 2)
        K.wall(xw, ys, xh, ys)
        K.item("RS-FS", x0 + (1.0 if K.m else q["walk"] - .9), q["ky1"] - 1.0, 0)      # past the swing of its door
        xs = xw + F.TP / 2
    else:
        K.wall(F.TD / 2, ys, xh, ys)
    part = K.els[-1] if not q["walk"] else K.els[-2]
    K.room("Storage room", (xs + xk) / 2 + .4, (ys + D) / 2, "kitchen", "storage")
    K.opening(part, xs + 2.1, ys, "D-WD-3070", swing=(xs + 2.1, ys + 3), toward=(xs, ys))
    if q["front"]:                                                    # deliveries and trash go this way, not through the dining room
        wide = xk - xs >= 7.2
        K.opening(hall_l, xh, ys + F.TP / 2 + 1.9, "D-WD-3070", swing=(xh - 3 if wide else xh + 3, ys + 2.0), toward=(xh, ys))
    x, end = xs + .1, xk - 3.1
    for typ in reversed(q["left"]) if not q["walk"] else []:                    # a small kitchen keeps its refrigerator here
        w = _T[typ]["w"]
        if x + w <= end:
            K.item(typ, x + w / 2, rear_ - .1 - _T[typ]["d"] / 2, 0)
            if typ == "RS-ICE":
                K.item("RS-FS", x + w / 2, rear_ - .1 - _T[typ]["d"] - .55, 0)
            x += w + .1
    if end - x >= 2.5:
        K.item("FT-STOCK", (x + end) / 2, rear_ - .85, 0, w=math.floor((end - x) * 2) / 2)
    if q["walk"]:
        a, b = ys + 4.2, rear_ - 1.8
        if b - a >= 2.4:
            K.item("FT-STOCK", xs + .85, (a + b) / 2, 90, w=b - a)
    K.item("RS-FEK", xk - .35, q["ky0"] + 4.1, 90)
    hall = next(e for e in K.els if e["kind"] == "room" and e.get("name") == "Back hall")      # its name where no door number is
    at = [yb + e["at"] for e in K.els if e["kind"] == "door" and e.get("host") not in (front["id"], back["id"])] + [yb, D - F.TF]
    hall["p"][1] = round(max((yb + 3 + .25 * i for i in range(int((D - F.TF - yb - 6) * 4))), key=lambda y: (min(3.0, min(abs(y - a) for a in at)), -abs(y - (yb + D) / 2)), default=hall["p"][1]), 3)


# ---------------------------------------------------------------- what the kitchen needs besides water and power
def is_one(types):
    return any((t or "").startswith("RS-") for t in types)


def exhaust(m, T=None):
    """The hood by the usual rule: the heaviest thing under it sets the air for its whole length.
    {"line": [(object id, short name, duty)], "duty", "per", "feet", "cfm", "fans", "back"}, or None where there is no hood."""
    E = {e["id"]: e for e in m["els"]}
    hood = next((e for e in E.values() if e.get("type") == "RS-HOOD"), None)
    if not hood:
        return None
    line = [(e["id"], SHORT[e["type"]], *DUTY[e["type"]]) for e in E.values() if e.get("type") in DUTY]
    if not line:
        return None
    duty, per = max((q[2:] for q in line), key=lambda q: q[1])
    feet = float(hood.get("w") or _T["RS-HOOD"]["w"])
    cfm = 50 * math.ceil(per * feet / 50 - .001)
    return {"hood": hood["id"], "line": line, "duty": duty, "per": per, "feet": feet, "cfm": cfm, "fans": max(1, math.ceil(cfm / FAN - .02)), "back": 50 * round(cfm * BACK / 50)}


def _along(e, s, off=0.0):
    """A point of an object, s along its width from the middle and off toward its front."""
    r = math.radians(e.get("rot") or 0)
    return (e["p"][0] + s * math.cos(r) + off * math.sin(r), e["p"][1] + s * math.sin(r) - off * math.cos(r))


def equipment(k):
    """The boxes for what has a circuit of its own, each with its name, and the water box of the ice machine."""
    lo, n = k.main[0], {}
    for e in list(k.items(lo)):
        y = e["type"]
        name = {"RS-DISH": "Dishwasher", "RS-ICE": "Ice machine", "RS-REACH1": "Reach-in refrigerator", "RS-REACH2": "Reach-in refrigerator", "RS-WH": "Water heater controls"}.get(y) or ("Walk-in cooler" if y.startswith("RS-WALK") else None)
        if y == "RS-ICE":
            w = k.near_wall(e)
            r = math.radians(e.get("rot") or 0)
            k.item("DG-IBOX", lo, (w[0] + .8 * math.cos(r), w[1] + .8 * math.sin(r)), e.get("rot") or 0)
        if name:
            n[name] = n.get(name, 0) + 1
            p = _along(e, 0, .3) if y.startswith("RS-WALK") else k.near_wall(e)
            k.item("FT-JBOX", lo, p, 0, z=8.2 if y.startswith("RS-WALK") else 4.0 if y == "RS-WH" else 1.5, mark=name + (f" {n[name]}" if n[name] > 1 else ""))
        elif y == "RS-HOOD":
            wide = float(e.get("w") or 8)
            k.item("FT-JBOX", lo, _along(e, wide / 2 - .4, -1.8), 0, z=9.4, mark="Hood controls and lights")
            k.item("FT-JBOX", lo, _along(e, -wide / 2 + .4, -1.9), 0, z=2.0, mark="Cook line controls")


def systems(k):
    """The hood's ducts, fans and makeup air, the gas pipe, and the vent of the water heater. Called once the drains and the water
    are in and before the ducts of the rooftop units, which then keep clear of these."""
    import drawgas
    lo, deck = k.main[0], k.lv[-1]["id"]
    top = k.z[deck] - k.z[lo]
    r3 = lambda p: [round(p[0], 3), round(p[1], 3)]
    x = exhaust(k.c)
    fans = []
    if x:
        hood = k.E[x["hood"]]
        up = float(hood.get("z") or _T["RS-HOOD"]["z"]) + _T["RS-HOOD"]["h"]
        for j in range(x["fans"]):
            p = _along(hood, x["feet"] * ((j + .5) / x["fans"] - .5), -.4)
            fans.append(p)
            k.add("duct", "RS-GREASE", level=lo, path=[r3(p), r3(p)], zs=[round(up, 3), round(top + 1.2, 3)], z=round(up, 3), shut=[[*r3(p), round(up, 3)], [*r3(p), round(top + 1.2, 3)]])
            k.item("RS-EF", deck, p, 0, mark=f"EF-{j + 1}", cfm=5 * round(x["cfm"] / x["fans"] / 5))
            k.item("FT-JBOX", lo, (p[0], p[1] + 1.1), 0, z=round(top - 1.0, 3), mark=f"Exhaust fan EF-{j + 1}")
        _makeup(k, x, hood, fans, up, top)
    k.again()
    # ---- gas, from the building's own meter behind the rear wall
    k.m["types"] += [dict(t) for t in drawgas.TYPES]
    k.again()
    burn = [e for e in k.items(lo) if e["type"] in MBH]
    if not burn:
        return
    line, rest = [], []
    n = {}
    many = {t for t in MBH if sum(e["type"] == t for e in burn) > 1}
    for e in sorted(burn, key=lambda e: e["p"][1]):
        n[e["type"]] = n.get(e["type"], 0) + 1
        name = SHORT[e["type"]] + (f" {n[e['type']]}" if e["type"] in many else "")
        load = MBH[e["type"]]
        if e["type"] == "RS-WH":
            p, z = (e["p"][0] - _T["RS-WH"]["w"] / 2 - .2, e["p"][1] + .4), 1.4
        else:
            p, z = k.near_wall(e), .8
        k.item("DG-GCONN", lo, p, 0, z=z, mark=f"{name}, {load} MBH")
        (rest if e["type"] == "RS-WH" else line).append({"p": p, "z": z, "load": load, "least": 0, "mark": name, "e": e})
    heater = next((q["e"] for q in rest), None)
    want = (heater["p"][0] - 3 * (1 if heater["p"][0] > sum(k.box[::2]) / 2 else -1), k.box[3] + .5) if heater else ((k.box[0] + k.box[2]) / 2, k.box[3] + .5)
    S, d, t = drawgas._face(k, want, (2.0, 1.2, .8), [])
    M = (S[0] + d[0] * (t + .6), S[1] + d[1] * (t + .6))
    k.item("DG-GMETER", lo, M, math.degrees(math.atan2(d[1], d[0])) - 90, z=1.2)
    k.gasload, first = {}, len(k.m["els"])
    tag = lambda q: f"{q:g}"
    whole = sum(q["load"] for q in line + rest)
    high, low = 13.35, 1.3
    k.add("pipe", "DG-GAS", level=lo, size=tag(whole), path=[r3(M), r3(S), r3(S)], zs=[2.4, 2.4, high], z=2.4, shut=[[*r3(M), 2.4]])
    T = list(rest)
    if line:                                                          # one drop at the back end of the cook line, and a header behind it
        last = max(line, key=lambda q: q["p"][1])
        way = 1 if last["e"]["p"][1] >= min(q["e"]["p"][1] for q in line) else -1
        drop = (last["p"][0], last["p"][1] + way * (_T[last["e"]["type"]]["w"] / 2 + .35))
        T.append({"p": drop, "z": None, "load": sum(q["load"] for q in line), "least": 0})
    k.lay("DG-GAS", lo, S, high, None, T, tag)
    if line:
        k.lay("DG-GAS", lo, drop, low, high, line, tag)
    for e in k.m["els"][first:]:
        if e["type"] == "DG-GAS":
            k.gasload[e["id"]] = float(e["size"])
            e["size"] = "1 in"
    k.meter = (*M, k.z[lo] + 2.4)
    if heater:
        p, a = r3(heater["p"]), _T["RS-WH"]["h"]
        k.add("pipe", "DG-FLUE", level=lo, path=[p, p], zs=[a, round(top + 1.5, 3)], z=a, shut=[[*p, a], [*p, round(top + 1.5, 3)]])
    k.again()


def _makeup(k, x, hood, fans, up, top):
    """The makeup air unit on the roof, 10 ft from every exhaust fan and clear of the rooftop units, with one duct to the front of
    the hood."""
    lo, deck = k.main[0], k.lv[-1]["id"]
    cfm = x["back"]
    t = next(s for s in _T["RS-MADUCT"]["sizes"] if s["w"] * s["d"] / 144 * 1300 >= cfm or s is _T["RS-MADUCT"]["sizes"][-1])
    F = _along(hood, 0, _T["RS-HOOD"]["d"] / 2 - .75)                 # the front edge of the hood, where the air comes in
    units = [(e, k.T[e["type"]]) for e in k.items(deck) if e["type"].startswith("FT-RTU")]
    w, d = _T["RS-MAU"]["w"] / 2, _T["RS-MAU"]["d"] / 2
    b, best = k.box, None
    for i in range(int(b[2] - b[0]) * 2):
        for j in range(int(b[3] - b[1]) * 2):
            p = (b[0] + i / 2, b[1] + j / 2)
            if not (b[0] + 4 + w < p[0] < b[2] - 4 - w and b[1] + 8 < p[1] < b[3] - 4 - d):
                continue
            gap = min((math.dist(p, f) for f in fans), default=99)
            if gap < 10 + 1.2 or any(abs(p[0] - e["p"][0]) < w + t_["w"] / 2 + 2.5 and abs(p[1] - e["p"][1]) < d + t_["d"] / 2 + 2.5 for e, t_ in units):
                continue
            c = abs(p[0] - F[0]) + abs(p[1] - F[1])
            if best is None or c < best[0]:
                best = (c, p)
    if not best:
        return
    p = best[1]
    for t_ in k.m["types"]:                                           # the unit is priced by the air it brings in
        if t_["id"] == "RS-MAU":
            t_["cost"] = [["HV-MAU", "count", cfm]]
    k.item("RS-MAU", deck, p, 0, mark="MAU-1", cfm=cfm)
    k.item("FT-JBOX", k.main[0], (p[0] + 2.4, p[1]), 0, z=round(top - 1.0, 3), mark="Makeup air unit")
    r3 = lambda q: [round(q[0], 3), round(q[1], 3)]
    z = round(top - 1.15, 3)
    turn = (F[0], p[1]) if abs(p[1] - F[1]) > .3 else None
    if not turn:
        F = (F[0], p[1])
    P = [p, p, *([turn] if turn else []), F, F]
    H = [round(top + .8, 3), z, *([z] if turn else []), z, round(up + .05, 3)]
    k.add("duct", "RS-MADUCT", level=k.main[0], size=t["n"], path=[r3(q) for q in P], zs=H, z=H[0], shut=[[*r3(p), H[0]], [*r3(F), H[-1]]])


# ---------------------------------------------------------------- what is checked
def _bb(p):
    return min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p)


def checks(m, sol, T, people, sprinklers):
    """What a restaurant is checked against besides what every fit-out is: common model-code and food-code figures."""
    E = {e["id"]: e for e in m["els"]}
    out = []
    if people < 50:
        out.append([True, f"With {people} people it is usually a business, group B; from 50 it is an assembly, group A-2."])
    else:
        ok = sprinklers or people < 100
        out.append([ok, f"{people} people make it an assembly, group A-2. " + ("Sprinklers are drawn." if sprinklers else "It usually needs sprinklers from 100 people" + (". This space has fewer." if ok else ": choose a building with sprinklers, or fewer seats."))])
    box = lambda i: _bb(sol["els"][i]["plan"]["poly"])
    B = [(e, box(e["id"])) for e in E.values() if e.get("type") in ("RS-T4", "RS-T2", "RS-BOOTH")]
    n = sum(2 if e["type"] == "RS-T2" else 4 for e, _ in B)
    room = next((sol["els"][i]["q"]["area"] for i, e in E.items() if e["kind"] == "room" and (e.get("name") or "").startswith("Dining")), 0)
    if B and room:
        out.append([room / n >= 12, f"{n} seats are drawn in {room:,.0f} SF of dining room, {room / n:.0f} SF each. At least {math.ceil(n * .05)} of them need a table a wheelchair can use."])
    gap = min((max(a[0] - b[2], b[0] - a[2]) for i, (_, a) in enumerate(B) for _, b in B[i + 1:] if min(a[3], b[3]) - max(a[1], b[1]) > .2), default=None)
    if gap is not None:
        out.append([gap >= 2.98, f"The narrowest way between tables is {gap:.1f} ft; 3 ft is the least for a wheelchair."])
    x = exhaust(m)
    line = [box(q[0]) for q in x["line"]] if x else []
    if line:
        L = (min(b[0] for b in line), min(b[1] for b in line), max(b[2] for b in line), max(b[3] for b in line))
        h = box(x["hood"])
        over = min(L[1] - h[1], h[3] - L[3])
        out.append([over >= .48, f"The hood reaches {over * 12:.0f} in past the cook line at its ends; 6 in is the least."])
        near = [box(i) for i, e in E.items() if e.get("type") in ("RS-TABLE", "RS-3C", "RS-PREP", "RS-DISH", "RS-DTABLE", "RS-ICE", "RS-REACH1", "RS-REACH2", "RS-HAND")]
        way = min((max(b[0] - L[2], L[0] - b[2]) for b in near if min(L[3], b[3]) - max(L[1], b[1]) > .2), default=None)
        if way is not None:
            out.append([way >= 3.5, f"The way along the cook line is {way:.1f} ft; 3.5 ft is about the least that works."])
        fans, mau = [e["p"] for e in E.values() if e.get("type") == "RS-EF"], next((e["p"] for e in E.values() if e.get("type") == "RS-MAU"), None)
        if fans and mau:
            d = min(math.dist(mau, f) for f in fans)
            out.append([d >= 10, f"The makeup air unit stands {d:.0f} ft from the exhaust fans; 10 ft is the usual least."])
        elif fans:
            out.append([False, "No place for the makeup air unit was found on the roof 10 ft from the exhaust fans."])
    for typ, t in (("RS-HAND", "hand sink"), ("RS-3C", "three-compartment sink"), ("FT-MOP", "mop sink"), ("RS-GI", "grease interceptor")):
        if not any(e.get("type") == typ for e in E.values()):
            out.append([False, f"The kitchen has no {t}."])
    return out
