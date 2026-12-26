"""The two sheets a restaurant kitchen needs: the equipment, numbered on a larger plan and listed with its gas, power, water and
drain; and the hood, seen along the cook line and cut through, with its air, its fans and its makeup air unit. Everything comes from
the objects of the model as it stands. drawsheets.pdf() calls KEYS for these."""
import copy
import math
import re

import bim
import drawgas
import drawmep
import restaurant

G = bim.G
SKIP = {"RS-T4", "RS-T2", "RS-BOOTH", "RS-HOST", "RS-FS", "RS-GI", "RS-EF", "RS-MAU", "RS-FEK"}
FIRST = ("RS-CHAR", "RS-RANGE", "RS-GRID", "RS-FRY", "RS-HOOD", "RS-TABLE", "RS-PREP", "RS-3C", "RS-DTABLE", "RS-DISH", "RS-HAND", "RS-REACH", "RS-ICE", "RS-WALK", "FT-STOCK", "RS-WH", "FT-MOP", "FT-CASH", "FT-BACK")
WATER = {"RS-PREP": "Cold, hot", "RS-3C": "Cold, hot", "RS-HAND": "Cold, hot", "RS-DISH": "Hot", "RS-ICE": "Cold", "RS-WH": "Cold, hot", "FT-MOP": "Cold, hot"}
WASTE = {"RS-PREP": "Floor sink", "RS-3C": "Interceptor", "RS-HAND": "Sewer", "RS-DISH": "Floor sink", "RS-ICE": "Floor sink", "RS-WALK": "Floor sink", "FT-MOP": "Sewer"}
VOLTS = {1: "120 V", 2: "208 V", 3: "208 V, 3 ph"}
HOT, FRESH, STEEL = (.72, .22, .16), (.24, .48, .36), (.93, .94, .95)
ROUGH = "All of this is laid out by rule for a first estimate. The kitchen designer, the health department and the makers' cut sheets decide the real kitchen."


def has(B):
    return any(r["type"] == "RS-HOOD" for r in B.R.values())


def listed(B):
    """[{no, type, name, size, n, mbh, power, water, waste, ids}] of the equipment, the same kind and size under one number."""
    rows = {}
    for i, r in B.R.items():
        y = r["type"]
        if r["kind"] != "item" or y in SKIP or not y.startswith(FIRST):
            continue
        e, t = B.E[i], B.T[y]
        w, d = float(e.get("w") or t["w"]), float(e.get("d") or t["d"])
        q = rows.setdefault((y, round(w, 1)), {"type": y, "name": t["name"].split(", ")[0] if y.startswith("RS-WALK") else t["name"], "w": w, "d": d, "h": t["h"], "ids": []})
        q["ids"].append(i)
    rank = lambda q: (next(j for j, f in enumerate(FIRST) if q["type"].startswith(f)), -q["w"])
    out = sorted(rows.values(), key=rank)
    pick = lambda D_, y: next((v for f, v in D_.items() if y.startswith(f)), "")
    name = {"RS-DISH": "Dishwasher", "RS-ICE": "Ice machine", "RS-REACH": "Reach-in refrigerator", "RS-WALK": "Walk-in cooler", "RS-HOOD": "Hood controls and lights", "RS-WH": "Water heater controls"}
    for n, q in enumerate(out, 1):
        y = q["type"]
        amp = restaurant.POWER.get(pick(name, y))
        q |= {"no": n, "n": len(q["ids"]), "mbh": restaurant.MBH.get(y) or 0, "power": f"{amp[0]} A, {VOLTS[amp[1]]}" if amp else "Shared 20 A, 120 V" if y in restaurant.DUTY else "", "water": pick(WATER, y), "waste": pick(WASTE, y)}
    return out


def _inch(x):
    return f"{round(x * 12 * 2) / 2:g}"


def symbol(sh, name, w, d, box, at, shade, p, D, skip=()):
    """A piece of restaurant furniture or equipment on a plan; False where it is not one. Its back is at +d/2."""
    k = sh.k
    if name.startswith("booth"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        for s in (-1, 1):
            sh.line(at(s * (w / 2 - .4), -d / 2), at(s * (w / 2 - .4), d / 2), "thin", shade)
            sh.line(at(s * (w / 2 - 1.75), -d / 2), at(s * (w / 2 - 1.75), d / 2), "thin", shade)
        box(-w / 2 + 1.95, -d / 2 + .15, w / 2 - 1.95, d / 2, fill=D.WHITE)
    elif name.startswith("table with"):
        four = "four" in name
        for s in (-1, 1):
            for y in ((-d / 4, d / 4) if four else (0,)):
                sh.circle(at(s * (w / 2 - .78), y), .75 * p, "thin", shade, fill=D.WHITE)
        box(-w / 2 + 1.65, -d / 2 + .1, w / 2 - 1.65, d / 2 - .1, fill=D.WHITE)
    elif name.startswith("gas fryer"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        for s in (-1, 1):
            box(s * w / 4 - .22, -d / 2 + .45, s * w / 4 + .22, d / 2 - .5)
    elif name.startswith("gas griddle"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        box(-w / 2 + .15, -d / 2 + .45, w / 2 - .15, d / 2 - .2)
    elif name.startswith("gas charbroiler"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        for j in range(9):
            x = -w / 2 + .25 + (w - .5) * j / 8
            sh.line(at(x, -d / 2 + .45), at(x, d / 2 - .2), "thin", shade)
    elif name.startswith("gas range"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        for x in (-w / 3, 0, w / 3):
            for y in (-.55, .55):
                sh.circle(at(x, y), .33 * p, "thin", shade)
    elif name.startswith("three-compartment"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        for x in (-1.4, 0, 1.4):
            box(x - .62, -d / 2 + .35, x + .62, d / 2 - .5)
        for s in (-1, 1):
            for j in range(1, 4):
                x = s * (w / 2 - .27 * j)
                sh.line(at(x, -d / 2 + .5), at(x, d / 2 - .6), "thin", shade)
    elif name.startswith(("prep sink", "hand sink")):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        m = .16 if name.startswith("hand") else .4
        box(-w / 2 + m, -d / 2 + m, w / 2 - m, d / 2 - m - .15)
    elif name.startswith("stainless"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        box(-w / 2 + .14, -d / 2 + .14, w / 2 - .14, d / 2 - .14)
    elif name.startswith("walk-in"):
        box(-w / 2, -d / 2, w / 2, d / 2, w="medium", fill=D.WHITE)
        box(-w / 2 + .33, -d / 2 + .33, w / 2 - .33, d / 2 - .33)
        x = -w / 2 + 1.0                                              # its door, in the front
        box(x, -d / 2 - .02, x + 2.8, -d / 2 + .35, fill=D.WHITE)
        sh.line(at(x, -d / 2), at(x, -d / 2 - 2.8), "thin", shade)
        sh.path([at(x + 2.8 * math.sin(a), -d / 2 - 2.8 * math.cos(a)) for a in [j * math.pi / 24 for j in range(13)]], "thin", shade)
        sh.text(*at(0, d * .12), "WALK-IN", 7, anchor="m", color=shade)
        sh.text(*at(0, -d * .02), "COOLER", 7, anchor="m", color=shade)
    elif name.startswith("floor sink"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        sh.circle(at(0, 0), w * .3 * p, "thin", shade)
    elif name.startswith(("grease interceptor", "exhaust hood")):
        box(-w / 2, -d / 2, w / 2, d / 2, dash="dash")
    elif name.startswith("ice machine"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        if "ICE" not in skip:
            sh.text(*at(0, 0), "ICE", 7, anchor="m", color=shade, take=False)
    elif name.startswith("host stand"):
        box(-w / 2, -d / 2, w / 2, d / 2, fill=D.WHITE)
        sh.text(*at(0, 0), "HOST", 6, anchor="m", color=shade, take=False)
    else:
        return False
    return True


def _part(B, l, bx):
    """The model inside a window, walls cut off at its edge."""
    B2 = copy.copy(B)
    B2.R = {}
    for i, r in B.R.items():
        q = r.get("plan") or {}
        if r["kind"] == "wall" and q.get("poly"):
            v = q["poly"]
            lo, hi = [max(min(p[j] for p in v), bx[j]) for j in (0, 1)], [min(max(p[j] for p in v), bx[j + 2]) for j in (0, 1)]
            if lo[0] < hi[0] - .01 and lo[1] < hi[1] - .01:
                B2.R[i] = {**r, "plan": {**q, "poly": [[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]]}}
        elif r["kind"] in ("door", "window") and q and bx[0] + q["w"] / 2 * (abs(q["u"][0]) > .5) < q["c"][0] < bx[2] - q["w"] / 2 * (abs(q["u"][0]) > .5) and bx[1] < q["c"][1] < bx[3]:
            B2.R[i] = r
        elif r["kind"] == "item" and all(bx[0] - .3 < p[0] < bx[2] + .3 and bx[1] - .3 < p[1] < bx[3] + .3 for p in q.get("poly") or [(1e9, 0)]):
            B2.R[i] = r
    return B2


def equipment(sh, B, S, info, l):
    """The kitchen at a larger scale with a number on each piece, and what each piece needs."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    rows = listed(B)
    R = [r["plan"]["poly"] for i, r in B.rooms(l) if (B.E[i].get("name") or "").startswith(("Kitchen", "Storage"))]
    if not R or not rows:
        sh.notes(x0, y0, 400 * k, "Kitchen", ["There is no kitchen in this model."])
        return
    b = [f(p[j] for P in R for p in P) for f in (min, max) for j in (0, 1)]
    here = {i for q in rows for i in q["ids"]}
    front = [B.sol["els"][i]["plan"]["poly"] for i in here if B.E[i]["type"] in ("FT-CASH", "FT-BACK")]
    if front:                                                         # the order counter in front of it
        b[1] = min(b[1], min(p[1] for P in front for p in P) - 1)
    bx = (b[0] - 1.0, b[1] - 1.0, b[2] + 1.0, b[3] + 1.0)
    right = max(560 * k, (x1 - x0) * .42)
    X1 = x1 - right - 22 * k
    s, label = D.fit(bx[2] - bx[0] + 5, bx[3] - bx[1] + 3.5, X1 - x0, y1 - y0 - 50 * k, .5)
    X = D.View(sh, s, (x0 + X1) / 2 - ((bx[0] + bx[2]) / 2 - .8) * s * 72, (y0 + y1 - 44 * k) / 2 + ((bx[1] + bx[3]) / 2 - .4) * s * 72)
    B2 = _part(B, l, bx)
    D.shell(sh, X, B2, l, tags=False, skip=("DW", "W", "REF", "ICE", "Order here"))
    hood = next(i for i, r in B.R.items() if r["type"] == "RS-HOOD")
    sh.path([X(p) for p in B.R[hood]["plan"]["poly"]], "medium", D.BLACK, dash="dash", close=True)
    for q in rows:
        for i in q["ids"]:
            e, P = B.E[i], B.R[i]["plan"]["poly"]
            if i not in B2.R:
                continue
            m = [sum(p[j] for p in P) / len(P) for j in (0, 1)]
            c = X(m)
            r = 9.5 * k
            if q["type"] == "RS-HOOD":                                # its number at the front edge, off the things under it
                a = math.radians(e.get("rot") or 0)
                c = X((m[0] + math.sin(a) * (q["d"] / 2 + .75), m[1] - math.cos(a) * (q["d"] / 2 + .75)))
            elif q["type"].startswith("RS-WALK"):
                c = X((m[0], m[1] - 1.6))
            sh.circle(c, r, "medium", fill=D.WHITE)
            sh.text(*c, str(q["no"]), 8.5, True, anchor="m", take=False)
            sh.taken.append((c[0] - r, c[1] - r, c[0] + r, c[1] + r))
    n = next(i for i, r in B.rooms(l) if (B.E[i].get("name") or "").startswith("Kitchen"))
    D.room_names(sh, X, _only(B2, B, l), l, area=False, clg=False)
    # the clear ways and the size of the room
    K = B.R[n]["plan"]["poly"]
    kx0, kx1, ky0, ky1 = min(p[0] for p in K), max(p[0] for p in K), min(p[1] for p in K), max(p[1] for p in K)
    D.dim(sh, X, (kx0, b[3] + .4), (kx1, b[3] + .4), 1.4)
    D.dim(sh, X, (kx0 - .6, ky0), (kx0 - .6, ky1), 1.3)
    x = restaurant.exhaust(B.m)
    line = [B.R[q[0]]["plan"]["poly"] for q in x["line"]] if x else []
    if line:
        lx = (min(p[0] for P in line for p in P), max(p[0] for P in line for p in P))
        mid = max(line, key=lambda P: P[0][1] + P[2][1])
        cy = sum(p[1] for p in mid) / 4
        left = lx[0] - kx0 < kx1 - lx[1]
        other = [P for q in rows if not q["type"].startswith(("RS-HOOD", *restaurant.DUTY)) for i in q["ids"] if i in B2.R for P in [B.R[i]["plan"]["poly"]] if min(p[1] for p in P) < cy < max(p[1] for p in P)]
        edge = min((min(p[0] for p in P) for P in other if min(p[0] for p in P) > lx[1]), default=None) if left else max((max(p[0] for p in P) for P in other if max(p[0] for p in P) < lx[0]), default=None)
        if edge is not None:
            a, c = sorted((lx[1] if left else lx[0], edge))
            D.dim(sh, X, (a, cy), (c, cy), 1e-6)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, "Kitchen equipment plan", label)
    D.bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
    nx = x1 - right
    T = [[q["no"], q["name"], f"{_inch(q['w'])} x {_inch(q['d'])}", q["n"], q["mbh"] or "", q["power"], q["water"], q["waste"]] for q in rows]
    y, _ = D.table(sh, nx, y0, right, "Kitchen equipment", ["No.", "Item", "Inches", "Qty", "MBH each", "Power", "Water", "Drain"], T, [.55, 3.5, 1.35, .6, .95, 1.75, 1.2, 1.35], y1 - 200 * k, S["note"] * .94)
    y = sh.para(nx, y + 7 * k, "MBH: thousand Btu an hour of natural gas, a usual input. Amps are of the circuit, not of the machine.", right, S["small"], color=D.MID) + 10 * k
    y = drawmep.pricelist(sh, B, nx, y, right, y1 - 150 * k, lambda t: t.get("sys") in ("Kitchen", "Makeup air", "Kitchen exhaust") or t["id"].startswith("RS-") and t["kind"] == "window", D)
    sh.notes(nx, y + 14 * k, right, "Kitchen notes", [ROUGH,
        "Equipment prices are averages for a first budget. Get a quote for the kitchen package before any bid.",
        "The dashed box over the cook line is the exhaust hood. See the hood sheet.",
        "Floors are quarry tile with a tile base, walls are washable panels and ceilings are washable tile. The health department reviews all of it before work starts.",
        "Keep a hand sink within reach of the cook line and the dish area. Prep sinks, ice bins and dishwashers drain to a floor sink with an air gap.",
        "Shelves, tables, chairs and booths are drawn to show the space they take. They are not priced."], bottom=y1)


def _only(B2, B, l):
    """The same window with only the rooms that belong on it."""
    B3 = copy.copy(B2)
    B3.R = {**{i: r for i, r in B2.R.items() if r["kind"] != "room"}, **{i: r for i, r in B.rooms(l) if (B.E[i].get("name") or "").startswith(("Kitchen", "Storage"))}}
    return B3


def _ends(e, t):
    """The two ends of an object along its width."""
    a = math.radians(e.get("rot") or 0)
    w = float(e.get("w") or t["w"]) / 2
    return [(e["p"][0] + s * w * math.cos(a), e["p"][1] + s * w * math.sin(a)) for s in (-1, 1)]


def hood_sheet(sh, B, S, info, l):
    """The cook line and the hood from the front and cut through, the roof with its fans, and the air they move."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    x = restaurant.exhaust(B.m)
    if not x:
        sh.notes(x0, y0, 400 * k, "Exhaust hood", ["There is no hood with cooking equipment under it in this model."])
        return
    right = max(430 * k, (x1 - x0) * .31)
    X1 = x1 - right - 22 * k
    hood = B.E[x["hood"]]
    ht = B.T["RS-HOOD"]
    a = math.radians(hood.get("rot") or 0)
    u, back = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    along = lambda p: (p[0] - hood["p"][0]) * u[0] + (p[1] - hood["p"][1]) * u[1]
    off = lambda p: (p[0] - hood["p"][0]) * back[0] + (p[1] - hood["p"][1]) * back[1]
    L, dp = x["feet"], float(hood.get("d") or ht["d"])
    hz = float(hood["z"] if hood.get("z") is not None else ht["z"])
    hh, top, no = ht["h"], B.top - l["elev"], {i: q["no"] for q in listed(B) for i in q["ids"]}
    ceil = next((r["q"]["height"] for i, r in B.rooms(l) if (B.E[i].get("name") or "").startswith("Kitchen")), 9.0)
    fans = [(i, B.E[i]) for i, r in B.R.items() if r["type"] == "RS-EF"]
    ducts = [B.E[i] for i, r in B.R.items() if r["type"] == "RS-GREASE"]
    mau = next(((i, B.E[i]) for i, r in B.R.items() if r["type"] == "RS-MAU"), None)
    mdu = next((B.E[i] for i, r in B.R.items() if r["type"] == "RS-MADUCT"), None)
    tall = top + 4.4
    # ---- 1 the cook line from the front, 2 cut through
    half = (y1 - y0) * .5
    w1, w2 = L + 7, dp + 9.5
    s, label = D.fit(w1 + w2 + 1, tall + 1.4, X1 - x0, half - 52 * k, .5)
    base = y0 + (tall + .4) * s * 72 + 4 * k
    V = D.View(sh, s, x0 + (w1 / 2 + .8) * s * 72, base)
    rect = lambda V, a0, z0, a1, z1, w="medium", fill=D.WHITE, **kw: sh.path([V((a0, z0)), V((a1, z0)), V((a1, z1)), V((a0, z1))], w, close=True, fill=fill, **kw)

    def frame(V, a0, a1, low=.1):
        """Floor, ceiling and roof of a view."""
        sh.line(V((a0, 0)), V((a1, 0)), "heavy")
        sh.line(V((a0, ceil)), V((a1, ceil)), "medium")
        rect(V, a0, top, a1, top + .5, "medium", (.8, .8, .8))
        sh.text(*V((a0 + low, ceil + .32)), "CEILING", S["small"], color=D.MID)
        sh.text(*V((a0 + .1, top + .85)), "ROOF", S["small"], color=D.MID)
    frame(V, -w1 / 2, w1 / 2)
    face = -1 if True else 1                                          # seen from the kitchen, its back away: the width runs the other way
    see = lambda v: v * -face
    for i, r in sorted(((q[0], B.R[q[0]]) for q in x["line"]), key=lambda q: along(B.E[q[0]]["p"])):
        e, t = B.E[i], B.T[r["type"]]
        c, w = see(along(e["p"])), float(e.get("w") or t["w"])
        z1 = t["h"]
        leg = .5 if e["type"] in ("RS-RANGE", "RS-FRY") else 1.9
        if leg > 1:                                                   # on a stand with a shelf
            for q in (-w / 2 + .12, w / 2 - .12):
                sh.line(V((c + q, 0)), V((c + q, leg)), "medium")
            rect(V, c - w / 2 + .12, .6, c + w / 2 - .12, .7, "thin")
        else:
            for q in (-w / 2 + .15, w / 2 - .15):
                sh.line(V((c + q, 0)), V((c + q, leg)), "medium")
        rect(V, c - w / 2, leg, c + w / 2, z1, "medium")
        sh.line(V((c - w / 2, z1 - .45)), V((c + w / 2, z1 - .45)), "thin")
        for j in range(n := (6 if e["type"] == "RS-RANGE" else 1 if e["type"] == "RS-FRY" else 3)):
            sh.circle(V((c - w / 2 + w * (j + .5) / n, z1 - .23)), .09 * V.p, "thin")
        if e["type"] == "RS-RANGE":
            rect(V, c - w / 2 + .25, .75, c + w / 2 - .25, z1 - .65, "thin")
            sh.line(V((c - w / 2 + .5, z1 - .85)), V((c + w / 2 - .5, z1 - .85)), "medium")
        elif e["type"] == "RS-FRY":
            rect(V, c - w / 2 + .12, .7, c + w / 2 - .12, z1 - .65, "thin")
        p = V((c, z1 + .5))
        sh.circle(p, 9 * k, "medium", fill=D.WHITE)
        sh.text(*p, str(no.get(i, "")), 8, True, anchor="m")
    for q in ducts:
        c = see(along(q["path"][0]))
        z = q["zs"]
        rect(V, c - 8 / 12, min(z), c + 8 / 12, top + 1.2, "medium", (.90, .88, .85))
    rect(V, -L / 2, hz, L / 2, hz + hh, "medium", STEEL)
    n = max(3, int(L / 1.67))
    for j in range(n):                                                # the grease filters
        c0 = -L / 2 + .3 + (L - .6) * j / n
        rect(V, c0, hz + .35, c0 + (L - .6) / n - .06, hz + 1.4, "thin")
    for i, e in fans:
        _fan(sh, V, see(along(e["p"])), top + .5, D)
        sh.put([V((see(along(e["p"])) + v, top + 3.6)) for v in (0, 1.8, -1.8)], e.get("mark") or "EF", S["small"], bold=True, box=True)
    D.dim(sh, V, (L / 2, 0), (L / 2, hz), -1.0)
    D.dim(sh, V, (-L / 2, hz + hh), (L / 2, hz + hh), .55 if ceil - hz - hh > .1 else -.6)
    line = [see(along(p)) for q in x["line"] for p in _ends(B.E[q[0]], B.T[B.E[q[0]]["type"]])]
    D.dim(sh, V, (-L / 2, hz), (min(line), hz), -.42)
    D.dim(sh, V, (max(line), hz), (L / 2, hz), -.42)
    ty = base + 30 * k
    sh.view_title(x0 + 4 * k, ty, 1, "Cook line and hood", label)
    V2 = D.View(sh, s, x0 + (w1 + 1 + w2 / 2) * s * 72, base)
    frame(V2, -w2 / 2, w2 / 2, w2 - 1.6)
    wf = max(off(p) for p in B.R[x["hood"]]["plan"]["poly"])          # the wall it hangs on
    m = -w2 / 2 + 1.0 - (-wf)                                         # the wall's face stands 1 ft in from the left edge of the view
    at = lambda o: m - o
    rect(V2, -w2 / 2 + .4, 0, at(wf), top, "medium", (.8, .8, .8))
    deep = max((B.E[q[0]] for q in x["line"]), key=lambda e: B.T[e["type"]]["d"])
    t = B.T[deep["type"]]
    o = off(deep["p"])
    rect(V2, at(o + t["d"] / 2), .5, at(o - t["d"] / 2), t["h"], "medium")
    for q in ducts[:1]:
        c = at(off(q["path"][0]))
        rect(V2, c - 8 / 12, hz + hh, c + 8 / 12, top + 1.2, "medium", (.90, .88, .85))
    if mdu:
        w = (mdu.get("d") or B.T["RS-MADUCT"]["d"] / 12)
        c = at(off(mdu["path"][-1]))
        z = mdu["zs"][-2]
        rect(V2, c - w / 2, hz + hh, c + w / 2, z, "medium", (.88, .94, .90))
        sh.line(V2((c, z - .3)), V2((c, hz + hh + .3)), "medium", FRESH)
        _tip(sh, V2((c, hz + hh + .2)), (0, 1), FRESH)
    hx0, hx1 = at(wf), at(wf - dp)
    sh.path([V2(p) for p in ((hx0, hz), (hx0, hz + hh), (hx1, hz + hh), (hx1, hz))], "heavy", fill=STEEL, close=True)
    sh.line(V2((hx0 + .25, hz + 1.55)), V2((hx1 - 1.3, hz + .3)), "medium")      # the filters lean
    for j in (.25, .5, .75):
        p = V2((hx0 + .4 + (dp - 1.6) * j, t["h"] + .5))
        q = (p[0] - 6 * k * (j - .5), V2((0, hz - .3))[1])
        sh.line(p, q, "medium", HOT)
        _tip(sh, q, (0, -1), HOT)
    c = at(off(ducts[0]["path"][0])) if ducts else hx0 + 1
    _fan(sh, V2, c, top + .5, D)
    D.dim(sh, V2, (hx1, 0), (hx1, hz), -.9)
    D.dim(sh, V2, (hx0, hz + hh), (hx1, hz + hh), .45 if ceil - hz - hh > .1 else -.6)
    D.dim(sh, V2, (at(o - t["d"] / 2), t["h"]), (at(o - t["d"] / 2), hz), -.35 if hx1 - at(o - t["d"] / 2) > .5 else -.5)
    if mdu:
        p = V2((at(off(mdu["path"][-1])) + .9, (ceil + top) / 2 + .4))
        sh.text(p[0], p[1], "Makeup air", S["small"], color=FRESH)
    sh.view_title(x0 + (w1 + 1) * s * 72 + 4 * k, ty, 2, "Section through the hood", label)
    # ---- 3 the roof
    ry = ty + 34 * k
    b = B.box
    box = (x0, ry, X1, y1)
    X, rl, _ = drawmep._place(sh, box, (b[1] - 3, -b[2] - 3, b[3] + 3, -b[0] + 3), S["plan_scale"], D)      # turned, front to the left, to fill a wide place
    Z = lambda p: X((p[1], -p[0]))
    Z.p = X.p
    sh.path([Z(p) for p in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))], "medium", close=True)
    sh.path([Z(p) for p in ((b[0] + .67, b[1] + .67), (b[2] - .67, b[1] + .67), (b[2] - .67, b[3] - .67), (b[0] + .67, b[3] - .67))], "thin", close=True)
    sh.path([Z(p) for p in B.R[x["hood"]]["plan"]["poly"]], "thin", D.MID, dash="dash", close=True)
    if mau:
        for i, e in fans:                                             # ten feet around the exhaust
            for j in range(60):                                       # only what lies on the roof
                P = [(e["p"][0] + 10 * math.cos(q), e["p"][1] + 10 * math.sin(q)) for q in (math.pi * j / 30, math.pi * (j + .6) / 30)]
                if all(b[0] < p[0] < b[2] and b[1] < p[1] < b[3] for p in P):
                    sh.line(Z(P[0]), Z(P[1]), "thin", D.MID)
    if mdu:
        P = [Z(p) for p in mdu["path"]]
        w = (mdu.get("w") or 20 / 12) / 2 * X.p
        for p, q in zip(P, P[1:]):
            n = math.dist(p, q)
            if n > 1:
                v = (-(q[1] - p[1]) / n * w, (q[0] - p[0]) / n * w)
                sh.path([(p[0] + v[0], p[1] + v[1]), (q[0] + v[0], q[1] + v[1]), (q[0] - v[0], q[1] - v[1]), (p[0] - v[0], p[1] - v[1])], "thin", FRESH, fill=(.88, .94, .90), close=True)
    for i, r in B.R.items():
        e = B.E[i]
        if (r["type"] or "").startswith("FT-RTU") or mau and i == mau[0]:
            sh.path([Z(p) for p in r["plan"]["poly"]], "medium", fill=D.WHITE, close=True)
            c = Z(e["p"])
            sh.text(c[0], c[1] - 5 * k, (e.get("mark") or "RTU").split(",")[0], 7.5, True, anchor="m")
            sh.text(c[0], c[1] + 6 * k, f"{e['cfm']:,.0f} CFM" if e.get("cfm") else (e.get("mark") or "").split(", ")[-1], 6.5, anchor="m")
    for i, e in fans:
        c = Z(e["p"])
        sh.circle(c, 1.2 * X.p, "medium", fill=D.WHITE)
        sh.circle(c, .5 * X.p, "thin")
        sh.put([(c[0] + dx * k, c[1] + dy * k) for dx, dy in ((0, 1.2 * X.p / k + 9), (0, -1.2 * X.p / k - 9), (40, 0), (-40, 0))], f"{e.get('mark')}, {e.get('cfm') or 0:,.0f} CFM", 7, bold=True, box=True)
    for i, r in B.R.items():
        if r["type"] in ("DG-VTR", "DG-FLUE"):
            c = Z(B.E[i]["p"] if r["type"] == "DG-VTR" else B.E[i]["path"][-1])
            sh.circle(c, 2.5 * k, "medium", fill=D.WHITE)
            sh.put([(c[0] + dx * k, c[1] + dy * k) for dx, dy in ((0, 10), (0, -10), (22, 0), (-22, 0))], "Vent" if r["type"] == "DG-VTR" else "Water heater vent", 6.5, box=True)
    c = Z(((b[0] + b[2]) / 2, b[1]))
    sh.text(c[0] - 10 * k, c[1], "STOREFRONT", S["small"], color=D.MID, anchor="m", rot=90)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 3, "Roof plan, front at the left", rl)
    D.bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
    # ---- the numbers
    nx = x1 - right
    cnt = {}
    for i, name, duty, per in x["line"]:
        q = cnt.setdefault(name, [str(no.get(i, "")), name, 0, duty, per])
        q[2] += 1
    y, _ = D.table(sh, nx, y0, right, "Under the hood", ["No.", "Equipment", "Qty", "Duty", "CFM a foot"], list(cnt.values()), [.6, 2.2, .6, 1.2, 1.3], y1)
    air = [["Hood length", f"{D.feet(L)}"], [f"Exhaust at {x['per']} CFM a foot, the {x['duty']} duty rate", f"{x['cfm']:,} CFM"], ["Exhaust fans", f"{len(fans)} of {x['cfm'] / max(1, len(fans)):,.0f} CFM"],
           ["Grease ducts, 16 x 16 in", f"{len(ducts)}, air at {x['cfm'] / max(1, len(ducts)) / (16 * 16 / 144):,.0f} ft a minute"], ["Makeup air unit", f"{mau[1].get('cfm') or 0:,.0f} CFM" if mau else "None placed"],
           ["Left for the rooftop units to replace", f"{x['cfm'] - (mau[1].get('cfm') or 0 if mau else 0):,.0f} CFM"]]
    y, _ = D.table(sh, nx, y + 16 * k, right, "Kitchen air", ["What", "Amount"], air, [3.2, 2], y1)
    y = drawmep.pricelist(sh, B, nx, y + 16 * k, right, y1 - 210 * k, lambda t: t.get("sys") in ("Kitchen exhaust", "Makeup air"), D)
    sh.notes(nx, y + 14 * k, right, "Hood notes", [
        "All of this is laid out by rule for a first estimate. A mechanical engineer and the hood maker design the real system, and the fire marshal approves the fire suppression.",
        "The heaviest equipment under a hood sets the air for its whole length. A listed hood can need less. The rates are for a hood on a wall.",
        "The hood reaches at least 6 in past the equipment on its open sides. Keep it 18 in from anything that burns, or protect the wall.",
        "The grease duct is welded steel with no dampers, wrapped for fire, with cleanouts at each turn. Its fan is hinged and blows up, at least 40 in above the roof.",
        "Makeup air enters 10 ft or more from any grease exhaust, or 3 ft below it. The dashed rings show 10 ft.",
        "When the fire suppression trips it shuts off the gas and the power under the hood. Keep a Class K extinguisher within 30 ft of the fryers.",
        "An engineer checks the roof framing under the fans and units."], bottom=y1)


def _tip(sh, p, v, color):
    k = sh.k
    sh.path([p, (p[0] - v[0] * 8 * k - v[1] * 3.2 * k, p[1] - v[1] * 8 * k - v[0] * 3.2 * k), (p[0] - v[0] * 8 * k + v[1] * 3.2 * k, p[1] - v[1] * 8 * k + v[0] * 3.2 * k)], "thin", color, fill=color, close=True)


def _fan(sh, V, c, z, D):
    """A fan on its curb that blows up."""
    sh.path([V(p) for p in ((c - 1.0, z), (c + 1.0, z), (c + 1.0, z + 1.0), (c - 1.0, z + 1.0))], "medium", fill=D.WHITE, close=True)
    sh.path([V(p) for p in ((c - 1.2, z + 1.0), (c + 1.2, z + 1.0), (c + .9, z + 2.6), (c - .9, z + 2.6))], "medium", fill=D.WHITE, close=True)
    a = V((c, z + 1.5))
    sh.line(a, V((c, z + 2.4)), "medium", HOT)
    _tip(sh, V((c, z + 2.5)), (0, -1), HOT)


KEYS = {"kitchen": equipment, "hood": hood_sheet}
