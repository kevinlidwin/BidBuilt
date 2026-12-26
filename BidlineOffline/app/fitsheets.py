"""The sheets a tenant fit-out needs besides the floor plan and schedules: exits and people, ceiling plan, storefront and
section with partition types, restroom at a larger scale, power and data. drawsheets.pdf() calls draw() for these."""
import copy
import math

import bim
import drawfire
import drawmep
import bimgeom as G
import clinic
import restaurant
import drawsheets as D
import fitout

SHEETS = [("G-001", "Cover sheet and general notes", "cover"), ("G-002", "Exits and occupants", "exits"), ("D-101", "Demolition plan", "demo"), ("A-101", "Floor plan", "plan"), ("A-102", "Ceiling and lighting plan", "ceiling"),
          ("A-201", "Storefront, section and partitions", "storefront"), ("A-401", "Restroom plan and heights", "restroom"), ("A-601", "Schedules", "schedules"), ("E-101", "Power and data plan", "power"),
          ("E-601", "Panel schedule", "panel"), ("P-101", "Plumbing plan", "plumbing"), ("P-601", "Plumbing riser diagrams", "riser"),
          ("M-101", "Heating and cooling plan", "air"), ("M-601", "Heating and cooling schedules", "airsched"),
          ("FP-101", "Sprinkler plan", "fireplan"), ("FP-601", "Sprinkler piping and schedules", "firesched")]
KEYS = {"exits", "ceiling", "storefront", "restroom", "power"} | set(drawfire.KEYS)
LIGHTS = {"I-TROFFER": "t", "I-DOWN": "l", "I-DIFF": "d", "I-GRILLE": "g", "DG-FAN": "f", "FT-EXIT": "x", "FT-EM": "e", "DG-SW": "s"}
CEIL_TEXT = {"t": "LED light, 2 x 4, in the ceiling grid", "l": "LED downlight", "d": "Supply air diffuser, 2 x 2", "g": "Return air grille, 2 x 2", "f": "Exhaust fan, ducted outside", "x": "Exit sign with battery", "e": "Emergency light with battery", "s": "Switch, 48 in above the floor"}
POWER = {"DG-RECEP": "r", "DG-GFCI": "g", "FT-DATA": "d", "FT-JBOX": "j", "I-PANEL": "p"}
POWER_TEXT = {"r": "Receptacle, 20 A duplex", "g": "Receptacle with ground-fault protection", "d": "Data outlet, two jacks", "j": "Junction box for a sign, furniture or equipment", "p": "Panelboard, existing or new"}
FOOD_ABBR = [("CFM", "cubic feet of air a minute"), ("EF", "exhaust fan"), ("MAU", "makeup air unit"), ("MBH", "thousand Btu an hour"), ("RTU", "rooftop unit"), ("WH", "water heater")]
ABBR = [("ACT", "acoustical ceiling tile"), ("AFF", "above finished floor"), ("CLG", "ceiling"), ("DF", "drinking fountain"), ("FE", "fire extinguisher"), ("GWB", "gypsum wallboard"), ("OC", "on center"), ("REF", "refrigerator"), ("SF", "square feet"), ("TYP", "typical"), ("UNO", "unless noted otherwise")]
# BidLine's own words where a house note would not fit a store or an office
NOTES = {
    "dim_basis": "Strings outside the suite run to the outside of the existing walls and to the centers of new partitions. Strings within a room are clear between finished faces.",
    "gfci": "Receptacles in restrooms, at sinks and drinking fountains, and within 6 ft of any sink have ground-fault protection.",
    "safety_glass": "Use tempered glass in and beside doors, in the storefront, and in low, large panes as the code requires.",
    "insulation": "Fill new partitions around restrooms, conference rooms and offices with sound batts.",
    "moisture_gyp": "Use moisture-resistant board in restrooms, and cement board behind wall tile.",
    "submittals": "Send storefront, doors, lights, ceiling, casework and equipment sheets for review before ordering.",
    "accessible": "New work meets the accessibility standard in force, along with the path to it from the public entrance. Have it checked before the permit set goes out.",
}
EXTRA = [
    ("existing", "Walls, slab, roof and services that are gray or named existing stay. Protect them, and report damage or hidden conditions before covering them."),
    ("exit_signs", "Keep exit signs and emergency lights lit at all times the suite is open, with at least 90 minutes of battery."),
    ("door_clear", "Doors on the way out open from inside without a key or special knowledge, with lever handles no higher than 48 in."),
    ("sprinkler", "Sprinkler heads and alarm devices are not drawn. A licensed fire protection contractor lays out and permits any change to them."),
    ("landlord", "Check the landlord's rules for working hours, roof openings, sign size and the contractors allowed to work on shared systems."),
]


FIRED = "Sprinkler heads and pipe are laid out by rule on the FP sheets. A licensed fire protection designer calculates the system, draws it for the permit and coordinates the alarm."


def notes(H, off, fire=False):
    base = D.note_list(H, off, False, False)
    out = [(k, NOTES.get(k, t)) for k, t in base]
    have = {k for k, _ in out}
    out += [(k, NOTES.get(k, t)) for k, t in D.NOTES if k in ("gfci", "safety_glass", "accessible") and k not in have and k not in off]
    return out + [(k, FIRED if k == "sprinkler" and fire else t) for k, t in EXTRA if k not in off]


CLG = {"CLG-ACT": "ACT", "CLG-VINYL": "Washable ACT"}
WHAT = {"store": ("store", "M, mercantile"), "office": ("offices", "B, business"), "restaurant": ("restaurant", ""), "clinic": ("clinic", "B, business (outpatient care)")}


def data(B, info):
    g = fitout.egress(B.m, B.sol)
    x0, y0, x1, y1 = B.box
    use = g["use"]
    return [["Work", f"Interior fit-out of an existing one-story space, {WHAT[use][0]}"], ["Suite, outside of walls", f"{D.feet(x1 - x0)} x {D.feet(y1 - y0)}, {g['sf']:,.0f} SF"], ["Usual use group", ("A-2, assembly, food and drink" if g["total"] >= 50 else "B, business, under 50 people") if use == "restaurant" else WHAT[use][1]], ["People, by floor area", str(g["total"])],
            ["Exits", str(len(g["exits"]))], ["Sprinklers", f"Yes, {len(drawfire.heads_of(B))} heads on the building's own riser" if drawfire.heads_of(B) else "Yes, as described" if info.get("sprinklers") else "None assumed"], ["Ceilings", ("Acoustical tile at 9'-0\", washable in the kitchen, gypsum board at 8'-6\" in restrooms" if use == "restaurant" else "Acoustical tile at 9'-0\", gypsum board at 8'-6\" in restrooms")], ["Existing building", "Assumed: masonry front and rear, 14'-0\" to the roof deck. Measure before use."],
            ["Construction type, fire ratings", "To be confirmed by the reviewer"]]


def _items(B, l, table):
    return [(i, r, table[r["type"]]) for i, r in B.on(l) if r["kind"] == "item" and r["type"] in table]


def _head(sh, x, y, x1, t):
    S, k = sh.S, sh.k
    sh.text(x, y + S["head"] * k * .5, t.upper(), S["head"], True)
    y += S["head"] * k * 1.35
    sh.line((x, y), (x1, y), "medium")
    return y + 18 * k


def _foot(sh, X, title, label, n=1):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, title, label)
    D.bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)


def _clip(poly, a, b, ax):
    """The parts of a line (constant in one direction) that lie inside a room."""
    hit = sorted(p[1 - ax] + (q[1 - ax] - p[1 - ax]) * (a - p[ax]) / (q[ax] - p[ax]) for p, q in zip(poly, poly[1:] + poly[:1]) if (p[ax] > a) != (q[ax] > a))
    return list(zip(hit[::2], hit[1::2]))


def csym(sh, X, e, r, kind):
    """Ceiling devices, to scale where they are large enough to be."""
    k = sh.k
    p = e["p"]
    c = X(p)
    f = lambda x, y: X((p[0] + x, p[1] + y))
    if kind == "t":
        sh.path([f(-1, -2), f(1, -2), f(1, 2), f(-1, 2)], "medium", fill=(.93, .93, .93), close=True)
        sh.line(f(0, -2), f(0, 2), "thin")
    elif kind in "dg":
        sh.path([f(-1, -1), f(1, -1), f(1, 1), f(-1, 1)], "medium", fill=D.WHITE, close=True)
        if kind == "d":
            sh.line(f(-1, -1), f(1, 1), "thin")
            sh.line(f(-1, 1), f(1, -1), "thin")
        else:
            for t in (-.6, -.2, .2, .6):
                sh.line(f(-1, t), f(1, t), "thin")
    elif kind == "x":
        sh.circle(c, 7.5 * k, "medium", fill=D.WHITE)
        sh.text(*c, "X", 9, True, anchor="m", take=False)
    elif kind == "e":
        sh.rect(c[0] - 9 * k, c[1] - 5 * k, c[0] + 9 * k, c[1] + 5 * k, "medium", fill=D.WHITE)
        sh.text(*c, "EM", 7, True, anchor="m", take=False)
    else:
        D.esym(sh, c, kind, math.radians(e.get("rot") or 0), k)
    h = max(9 * k, X.p * (2 if kind == "t" else 1 if kind in "dg" else 0))
    sh.taken.append((c[0] - (X.p if kind in "tdg" else 9 * k), c[1] - h, c[0] + (X.p if kind in "tdg" else 9 * k), c[1] + h))


def psym(sh, c, kind, rot, k):
    if kind == "d":
        sh.path([(c[0] - 6 * k, c[1] + 5 * k), (c[0] + 6 * k, c[1] + 5 * k), (c[0], c[1] - 6 * k)], "thin", fill=D.WHITE, close=True)
    elif kind == "j":
        sh.circle(c, 6 * k, "medium", fill=D.WHITE)
        sh.text(*c, "J", 8, True, anchor="m", take=False)
    else:
        D.esym(sh, c, kind, rot, k)


def _legend(sh, x, y, x1, title, texts, cnt, draw):
    k, S = sh.k, sh.S
    y = _head(sh, x, y, x1, title)
    for q, t in texts.items():
        if not cnt.get(q):
            continue
        draw((x + 14 * k, y), q)
        ye = sh.para(x + 36 * k, y - S["note"] * k * .5, t, x1 - x - 76 * k)
        sh.text(x1, y, str(cnt[q]), bold=True, anchor="r")
        y = max(y + 25 * k, ye + 11 * k)
    return y


def exits(sh, B, S, info, l):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    g = fitout.egress(B.m, B.sol)
    X, label = D.plan_box(sh, B, nw, D.pads(B, l, (5, 5, 5, 5)), most=S["plan_scale"])
    D.shell(sh, X, B, l, walls="gray", tags=False)
    # the walk, over everything but the names
    P = [X(p) for p in g["path"]]
    sh.path(P, "heavy", dash="dash")
    a, b = P[-2], P[-1]
    L = math.dist(a, b) or 1
    v = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    sh.path([b, (b[0] - v[0] * 13 * k - v[1] * 6 * k, b[1] - v[1] * 13 * k + v[0] * 6 * k), (b[0] - v[0] * 13 * k + v[1] * 6 * k, b[1] - v[1] * 13 * k - v[0] * 6 * k)], "thin", fill=D.BLACK, close=True)
    sh.circle(P[0], 5 * k, "heavy", fill=D.WHITE)
    for p, q in zip(P, P[1:]):
        for t in (.25, .5, .75):
            c = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
            sh.taken.append((c[0] - 6 * k, c[1] - 6 * k, c[0] + 6 * k, c[1] + 6 * k))
    hall = [r["plan"]["poly"] for i, r in B.rooms(l) if B.E[i].get("name") == "Back hall"]
    legs = [s for s in zip(P, P[1:], g["path"], g["path"][1:]) if not any(G.inside(((s[2][0] + s[3][0]) / 2, (s[2][1] + s[3][1]) / 2), h) for h in hall)] or [(P[0], P[1])]
    p, q = max(legs, key=lambda s: math.dist(s[0], s[1]))[:2]
    sh.put([((p[0] + q[0]) / 2 + d * k, (p[1] + q[1]) / 2 + e * k) for d, e in ((0, 16), (62, 14), (62, 0), (-62, 0), (0, -16), (0, 30))], f"Farthest walk {g['far']:.0f} ft", S["note"], bold=True, box=True)
    mid = (B.box[1] + B.box[3]) / 2
    for i, e in enumerate(g["exits"]):
        d = -1 if e["c"][1] < mid else 1
        c = X((e["c"][0], e["c"][1] + d * 2.2))
        sh.text(c[0], c[1] - (0 if d < 0 else 12 * k), f"EXIT {i + 1}", S["head"], True, anchor="m", box=True)
        sh.text(c[0], c[1] + (15 * k if d < 0 else 3 * k), f"{e['clear']} in clear, serves up to {int(e['clear'] / .2)}", anchor="m", box=True)
    n = 0
    for i, r, q in _items(B, l, {"FT-FE": "fe", "RS-FEK": "fek", "FT-EXIT": "x", "FT-EM": "e"}):
        c = X(B.E[i]["p"])
        if q in ("fe", "fek"):
            hk = 8 if q == "fe" else 9.5
            sh.rect(c[0] - hk * k, c[1] - 6 * k, c[0] + hk * k, c[1] + 6 * k, "medium", fill=D.BLACK)
            sh.text(*c, "FE" if q == "fe" else "FE-K", 7, True, color=D.WHITE, anchor="m")
            n += 1
        else:
            csym(sh, X, B.E[i], r, q)
    D.room_names(sh, X, B, l, area=False, clg=False)
    _foot(sh, X, "Exits and occupants", label)
    nx = x1 - nw + 18 * k
    y, _ = D.table(sh, nx, y0, x1 - nx, "People by floor area", ["Area", "SF", "SF each", "People"], [[a, f"{s:,.0f}", f, p] for a, s, f, p in g["people"]] + [["Total", f"{sum(p[1] for p in g['people']):,.0f}", "", g["total"]]], [3, 1, 1, 1.05], y1)
    y, _ = D.table(sh, nx, y + 16 * k, x1 - nx, "Checks", ["Result", "Item"], [["OK" if ok else "Fix", t] for ok, t in fitout.checks(B.m, B.sol, bool(info.get("sprinklers"))) if any(w in t for w in ("exit", "walk", "toilet room", "aisle", "Exits", "exits", "group A-2", "group B", "between tables", "seats are"))], [.7, 4.6], y1)
    y = _head(sh, nx, y + 16 * k, x1, "Symbols")
    for d, t in ((lambda c: (sh.circle(c, 7.5 * k, "medium"), sh.text(*c, "X", 9, True, anchor="m")), "Exit sign with battery"), (lambda c: (sh.rect(c[0] - 9 * k, c[1] - 5 * k, c[0] + 9 * k, c[1] + 5 * k, "medium"), sh.text(*c, "EM", 7, True, anchor="m")), "Emergency light with battery"),
                 (lambda c: (sh.rect(c[0] - 8 * k, c[1] - 6 * k, c[0] + 8 * k, c[1] + 6 * k, "medium", fill=D.BLACK), sh.text(*c, "FE", 7, True, color=D.WHITE, anchor="m")), "Fire extinguisher" + (". FE-K: Class K, for cooking oil" if any(r["type"] == "RS-FEK" for r in B.R.values()) else "")), (lambda c: sh.line((c[0] - 14 * k, c[1]), (c[0] + 14 * k, c[1]), "heavy", D.BLACK, "dash"), "Farthest walk to an exit")):
        d((nx + 14 * k, y))
        sh.text(nx + 40 * k, y, t)
        y += 23 * k
    sh.notes(nx, y + 6 * k, x1 - nx, "Exit notes", ["People are counted by floor area with common model-code figures. The code adopted where the building stands decides.", "The walk is measured on the floor around walls and furniture, from the farthest open spot.", "Where the two ways out first part, dead ends and shared exits of the building are not checked here.", "Keep the back hall and the space at each exit free of stock.",
             *(["A door that people leave by from a room for 50 or more gets a panic bar where it has a lock or latch. The rear exit is drawn and priced with one. The entrance doors keep a key lock only where the building department allows it, with a sign that they stay unlocked while the restaurant is open."] if any(r["type"] == "RS-EXIT" for r in B.R.values()) else [])])


def ceiling(sh, B, S, info, l):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    X, label = D.plan_box(sh, B, nw, D.pads(B, l, (3, 3, 3, 3)), most=S["plan_scale"])
    for i, r in B.rooms(l):
        poly = [tuple(p) for p in r["plan"]["poly"]]
        if B.E[i].get("ceiling") not in fitout.GRID:
            continue
        gx, gy = fitout.tiles(poly)
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        for ax, s, step, hi in ((0, gx, 2, max(xs)), (1, gy, 4, max(ys))):
            v = s
            while v < hi:
                for a, b in _clip(poly, v, None, ax):
                    sh.line(X((v, a) if ax == 0 else (a, v)), X((v, b) if ax == 0 else (b, v)), 0.2, D.LIGHT)
                v += step
    D.shell(sh, X, B, l, items=False, tags=False)
    drawmep.legs(sh, X, B, l)
    cnt = {}
    for i, r, q in _items(B, l, LIGHTS):
        csym(sh, X, B.E[i], r, q)
        cnt[q] = cnt.get(q, 0) + 1
    for i, r in B.rooms(l):                                           # name and height of each ceiling
        e, poly = B.E[i], r["plan"]["poly"]
        c = X(e["p"])
        t = [e["name"], f"{CLG.get(e.get('ceiling'), 'GWB')} {D.feet(r['q']['height'])}"]
        w = max(sh.len(t[0], S["small"], True), sh.len(t[1], S["small"])) / 2 + 3 * k
        best = None
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        nx_, ny_ = max(3, int((max(xs) - min(xs)) / 1.0)), max(3, int((max(ys) - min(ys)) / 1.0))
        for a in range(1, nx_):
            for b in range(1, ny_):
                p = (min(xs) + (max(xs) - min(xs)) * a / nx_, min(ys) + (max(ys) - min(ys)) * b / ny_)
                q = X(p)
                bx = (q[0] - w, q[1] - 13 * k, q[0] + w, q[1] + 13 * k)
                if not all(G.inside((p[0] + s * w / X.p, p[1] + u * 13 * k / X.p), poly) for s in (-1, 1) for u in (-1, 1)):
                    continue
                hit = sum(max(0, min(bx[2], t_[2]) - max(bx[0], t_[0])) * max(0, min(bx[3], t_[3]) - max(bx[1], t_[1])) for t_ in sh.taken)
                s = (hit, math.dist(q, c))
                if best is None or s < best[0]:
                    best = (s, q)
        q = best[1] if best else c
        sh.text(q[0], q[1] - 6 * k, t[0], S["small"], True, anchor="m", box=True)
        sh.text(q[0], q[1] + 6 * k, t[1], S["small"], anchor="m", box=True)
    drawmep.numbers(sh, X, B, [i for i, r, q in _items(B, l, LIGHTS)])
    fire = drawfire.heads_of(B)
    for e, r in fire:
        drawfire.symbol(sh, X(e["p"]), k)
    _foot(sh, X, "Ceiling and lighting plan", label)
    nx = x1 - nw + 18 * k
    F = {"p": (0, 0)}

    def draw(c, q):
        if q == "t":                                                  # turned on its side to fit the row
            sh.rect(c[0] - 14 * k, c[1] - 7 * k, c[0] + 14 * k, c[1] + 7 * k, "medium", fill=(.93, .93, .93))
            sh.line((c[0] - 14 * k, c[1]), (c[0] + 14 * k, c[1]), "thin")
        elif q == "h":
            drawfire.symbol(sh, c, k)
        elif q in "dg":
            V2 = lambda p: (c[0] + p[0] * 8.5 * k, c[1] - p[1] * 8.5 * k)
            V2.p = 8.5 * k
            csym(sh, V2, F, None, q)
        else:
            V2 = lambda p: c
            V2.p = 1
            csym(sh, V2, F, None, q)
    y = _legend(sh, nx, y0, x1, "Legend and counts", {**CEIL_TEXT, "h": "Sprinkler head, see sheet FP-101"}, {**cnt, "h": len(fire)}, draw)
    sh.notes(nx, y + 6 * k, x1 - nx, "Ceiling notes", ["Tiles are 2 x 4 ft. The grid is centered so cut tiles match at opposite walls.", "Lights are spaced by rule, not by a light level calculation. The lighting designer confirms them and the energy code controls.", "Ducts, air amounts and rooftop units are on the heating and cooling plan.",
             (f"By each light: its mark in the light fixture schedule on sheet {S['panel_sheet']}, L1 and so on, and its circuit. Dashed" if S.get("panel_sheet") else "The small number by a light is its circuit in the panel schedule. Dashed") + " lines join a switch to its lights.", "Emergency lights and exit signs connect ahead of the switches.", "Hang the grid from the structure, not from pipes or ducts. Add seismic bracing where the code asks for it.", "Sprinkler heads stand in the middle or at the quarter points of tiles." if fire else "Sprinkler heads are not drawn; center them in tiles where that is allowed."])


def power(sh, B, S, info, l):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 300 * k
    X, label = D.plan_box(sh, B, nw, D.pads(B, l, (3, 3, 3, 3)), most=S["plan_scale"])
    D.shell(sh, X, B, l, walls="gray", tags=False)
    cnt = {}
    for i, r, q in _items(B, l, POWER):
        c = X(B.E[i]["p"])
        psym(sh, c, q, math.radians(B.E[i].get("rot") or 0), k)
        sh.taken.append((c[0] - 9 * k, c[1] - 9 * k, c[0] + 9 * k, c[1] + 9 * k))
        cnt[q] = cnt.get(q, 0) + 1
    D.room_names(sh, X, B, l, area=False, color=D.MID)
    drawmep.numbers(sh, X, B, [i for i, r, q in _items(B, l, POWER)])
    _foot(sh, X, "Power and data plan", label)
    nx = x1 - nw + 18 * k
    y = _legend(sh, nx, y0, x1, "Legend and counts", POWER_TEXT, cnt, lambda c, q: psym(sh, c, q, 0, k))
    sh.notes(nx, y + 6 * k, x1 - nx, "Power notes", ["Outlets are laid out by rule. The electrician confirms them against the code, the furniture plan and the equipment chosen.", "The junction box above the storefront feeds the sign, on its own circuit. Outlets in the ceiling line there serve the show window.", "Each named box feeds one machine on a circuit of its own, sized from its nameplate. The boxes under and over the hood shut off when the fire suppression trips." if restaurant.is_one(r["type"] for r in B.R.values()) else "Checkout, printers, refrigerator, water heater and data rack get circuits of their own, sized from their nameplates.",
             "The boxes at the roof feed the rooftop units. The service and the panel size are not checked here. The electrician does the load calculation.", "The small number by an outlet is its circuit in the panel schedule.", "Boxes on opposite sides of a sound wall stand in different stud bays.", "Run data cable back to the panel area in open hooks above the ceiling.",
             *(["Outlets and lights where patients are examined need two paths to ground: a metal raceway or cable listed for it, and a green insulated wire. The price holds ordinary wiring."] if clinic.is_one(B.m) else [])])


def storefront(sh, B, S, info, l):
    k = sh.k
    x0, y0, x1, y1 = sh.area
    w, d = B.box[2] - B.box[0], B.box[3] - B.box[1]
    h = B.top - B.grade + 1
    ph = 190 * k                                                      # the row of partition types
    room = y1 - y0 - ph
    se = D.fit(w + 6, h, (x1 - x0) * .9, room * .5 - 62 * k, .375)
    ss = D.fit(d + 8, h, x1 - x0 - 150 * k, room * .5 - 62 * k, .25)
    he, hs = h * se[0] * 72 + 62 * k, h * ss[0] * 72 + 62 * k
    gap = max(0, (room - he - hs) / 3)
    half, xe = w * se[0] * 36, x1                                     # half the front, as drawn
    if (x1 - x0) / 2 - half - 175 * k < 300 * k:                      # a narrow sheet: the front moves left, the glass table keeps its place
        xe = max(x0 + 2 * half + 130 * k, x1 - 2 * (300 * k - ((x1 - x0) / 2 - half - 175 * k)))
    X, V = D.elevation(sh, B, "+y", "Storefront elevation", 1, (x0, y0 + gap * .5, xe, y0 + gap * .5 + he), se)
    _front_sizes(sh, B, X)
    glass_table(sh, B, (X((B.box[2], 0))[0] + 175 * k, y0 + gap * .5, x1))
    at = cut_at(B)
    X2 = D.section(sh, B, at, (x0, y0 + gap * 1.5 + he, x1, y0 + gap * 1.5 + he + hs), ss, "A", "Building section")
    for i, r in B.rooms(l):                                           # the new ceilings
        poly = r["plan"]["poly"]
        for a, b in _clip(poly, at, None, 0):
            z = l["elev"] + r["q"]["height"]
            sh.line(X2((a, z)), X2((b, z)), "heavy")
            for t in range(1, max(2, int((b - a) / 8) + 1)):
                u = a + (b - a) * t / max(2, int((b - a) / 8) + 1)
                sh.line(X2((u, z)), X2((u, B.top)), "thin", D.LIGHT)
            if b - a > 10:
                D.dim(sh, X2, (b - 2.2, l["elev"]), (b - 2.2, z), 1e-6)
    a, b = X2((B.box[1], B.top)), X2((B.box[3], B.top))
    sh.line(a, b, "heavy")
    sh.text((a[0] + b[0]) / 2, a[1] - 9 * k, "Existing roof structure, not drawn", S["small"], anchor="m", box=True)
    partitions(sh, B, (x0, y1 - ph, x1, y1))


def _front(B):
    """The openings in the front wall, left to right."""
    return sorted(((r["plan"]["c"][0], r["plan"]["w"], i, r) for i, r in B.R.items() if r["kind"] in ("window", "door") and abs(r["plan"]["c"][1] - B.box[1]) < 1.5 and B.T[B.E[B.E[i]["host"]]["type"]].get("ext")), key=lambda q: q[0])


def _front_sizes(sh, B, X):
    """Openings and the wall between them along the front, and the heights of sills and heads."""
    k, ops = sh.k, _front(B)
    if not ops:
        return
    base = B.main[0]["elev"]
    top = max(r["z"][1] for *_, r in ops)
    us = [B.box[0]]
    for u, w, _, _ in ops:
        us += [u - w / 2, u + w / 2]
    us.append(B.box[2])
    z = min(top + 2.6, B.top - .5)                                    # above the marks, still on the wall
    if z > top + 1.4:
        for a, b in zip(us, us[1:]):
            if b - a > .15:
                D.dim(sh, X, (a, z), (b, z), 1e-6, D.feet(b - a, sh.S["spaced"]))
    left, seen = B.box[0], set()
    for u, w, i, r in ops:                                            # each height once, beside the first opening that has it
        for z0, z1 in ((base, r["z"][0]), (r["z"][0], r["z"][1])):
            key = (round(z0, 2), round(z1, 2))
            if z1 - z0 < .15 or key in seen:
                continue
            seen.add(key)
            if r["kind"] == "window":
                D.dim(sh, X, (left, z0), (left, z1), 26 * k / X.p)
            else:
                D.dim(sh, X, (u, z0), (u, z1), 1e-6)


def glass(B):
    """[[mark, how many, frame, glass area of all, why it must be safety glass]] of the glass in the front, from the model."""
    ops = _front(B)
    base = B.main[0]["elev"]
    doors = [(u - w / 2, u + w / 2) for u, w, i, r in ops if r["kind"] == "door"]
    out = {}
    for u, w, i, r in ops:
        t = B.T[r["type"]]
        if not t.get("glass"):
            continue
        h, sill = r["z"][1] - r["z"][0], r["z"][0] - base
        why = []
        if r["kind"] == "door":
            why = ["in a door"]
        else:
            if any(min(abs(u - w / 2 - b), abs(u + w / 2 - a)) < 2 for a, b in doors) and sill < 5:
                why.append("within 24 in of a door")
            if w * h > 9 and sill < 1.5 and sill + h > 3:
                why.append("large and low")
        key = (str(B.marks[i]) if r["kind"] == "window" else "Door", f"{D.feet(w)} x {D.feet(h)}")
        q = out.setdefault(key, [0, 0.0, {}])
        q[0] += 1
        q[1] += w * h
        for y in why:
            q[2][y] = q[2].get(y, 0) + 1
    say = lambda n, why: "; ".join(y if c == n else f"{c} {y}" for y, c in sorted(why.items(), key=lambda v: -v[1])) or "not by size or place"
    return [[m, str(n), size, f"{a:,.0f}", say(n, why)] for (m, size), (n, a, why) in sorted(out.items(), key=lambda q: (q[0][0] == "Door", q[0]))]


def glass_table(sh, B, at):
    x, y, x1 = at
    k, rows = sh.k, glass(B)
    if not rows or x1 - x < 290 * k:
        return
    w = min(480 * k, x1 - x)
    y, _ = D.table(sh, x1 - w, y, w, "Glass in the front", ["Mark", "Count", "Frame", "SF", "Safety glass because it is"], rows, [.8, .8, 2.1, .7, 3], y + 220 * k)
    sh.para(x1 - w, y + 8 * k, "Sizes are the openings in the model. The estimate prices the glass as tempered storefront by its area, the doors by the leaf. The usual rules for safety glass are in IBC 2406.4: in doors, within 24 in of a door, and panes over 9 SF that start under 18 in and end over 36 in above the floor. The glazier sets the panes, the frame's depth and the anchors for the wind.", w, sh.S["small"], color=D.MID)


def partitions(sh, B, box):
    """A slice through each new wall type, at 1-1/2 in to the foot, with its layers named."""
    k, S = sh.k, sh.S
    x0, y0, x1, y1 = box
    sh.line((x0, y0), (x1, y0), "thin", D.LIGHT)
    wet = next((s for s in B.sol["spaces"] if s["room"] and B.E[s["room"]]["name"].startswith("Restroom")), None)
    kinds = sorted({B.E[i]["type"] for i, r in B.R.items() if r["kind"] == "wall" and i not in B.ext})
    rows = [(B.T[t], "P" + str(n + 1), "Stops 6 in above the ceiling. Brace to the structure every 4 ft.", None) for n, t in enumerate(kinds)]
    if wet and kinds:
        rows.append((B.T[kinds[0]], f"P{len(kinds) + 1}", "At restrooms: tile on cement board on the wet side, sound batts, solid backing for bars and basins.", 1))
    rows.append((None, "E", "Existing wall. Patch, furr where uneven, and paint.", None))
    s = 1.5 * 72 * k                                                    # points for a foot
    cw = (x1 - x0) / max(3, len(rows))
    for n, (t, tag, note, tile) in enumerate(rows):
        x, L = x0 + n * cw + 8 * k, 190 * k
        y = y0 + 58 * k
        sh.rect(x, y0 + 12 * k, x + 30 * k, y0 + 32 * k, "medium")
        sh.text(x + 15 * k, y0 + 22 * k, tag, 10, True, anchor="m")
        sh.text(x + 38 * k, y0 + 22 * k, "New partition" if t else "Existing wall", S["note"], True)
        layers = [(q["name"], q["t"] / 12) for q in t["layers"]] if t else [("Existing wall", 7.25 / 12)]
        if tile:
            layers = [("Wall tile on cement board", .9 / 12)] + layers[1:]
        yy = y
        for j, (nm, th) in enumerate(layers):
            h = max(th * s, 2.2 * k)
            stud = "stud" in nm.lower()
            sh.rect(x, yy, x + L, yy + h, "medium", fill=D.PALE if not t else D.WHITE)
            if stud:
                for u in (.12, .5, .88):                              # studs, open side to the right
                    c = x + L * u
                    sh.path([(c + 7 * k, yy + 1.5 * k), (c, yy + 1.5 * k), (c, yy + h - 1.5 * k), (c + 7 * k, yy + h - 1.5 * k)], "heavy")
                m = 16
                sh.path([(x + L * q / m, yy + h * (.3 if q % 2 else .7)) for q in range(m + 1)], "thin", D.LIGHT)
            ly = y - 3 * k + j * 15 * k if len(layers) > 1 else yy + h / 2
            ly = max(ly, yy + h / 2) if j == len(layers) - 1 else ly
            sh.path([(x + L - 4 * k, yy + h / 2), (x + L + 14 * k, ly), (x + L + 20 * k, ly)], "thin")
            sh.para(x + L + 24 * k, ly - S["small"] * k * .5, nm, cw - L - 40 * k, S["small"])
            yy += h
        ye = sh.para(x, max(yy, y + 45 * k) + 8 * k, note, cw - 26 * k, S["note"])
    sh.view_title(x0, y1 - 14 * k, 2, "Partition types", '1 1/2" = 1\'-0"' if k == 1 else None)


def cut_at(B):
    """Where the building section is taken: along the hall, so it passes both exits where it can."""
    h = next((r["plan"]["poly"] for l in B.floors[:1] for i, r in B.rooms(l) if B.E[i].get("name") == "Back hall"), None)
    if h:
        xs = [p[0] for p in h]
        return min(xs) + (max(xs) - min(xs)) * .28
    return (B.box[0] + B.box[2]) / 2 + .37


def restroom(sh, B, S, info, l):
    """The first restroom at a larger scale with the clear spaces it must keep, its two fixture walls, and mounting heights."""
    k = sh.k
    x0, y0, x1, y1 = sh.area
    rm = next((r for i, r in B.rooms(l) if B.E[i].get("name", "").startswith("Restroom")), None)
    if not rm:
        sh.notes(x0, y0, 400 * k, "Restroom", ["There is no restroom in this model."])
        return
    P = rm["plan"]["poly"]
    a0, b0, a1, b1 = min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)
    pad = 1.0
    bx = (a0 - pad, b0 - pad, a1 + pad, b1 + pad)
    B2 = copy.copy(B)
    B2.R = {}
    for i, r in B.R.items():
        q = r.get("plan") or {}
        if r["kind"] == "wall" and q.get("poly"):
            v = q["poly"]
            lo, hi = [max(min(p[j] for p in v), bx[j]) for j in (0, 1)], [min(max(p[j] for p in v), bx[j + 2]) for j in (0, 1)]
            if lo[0] < hi[0] - .01 and lo[1] < hi[1] - .01:
                B2.R[i] = {**r, "plan": {**q, "poly": [[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]]}}
        elif r["kind"] in ("door", "window") and q and bx[0] < q["c"][0] < bx[2] and bx[1] < q["c"][1] < bx[3] or r["kind"] == "item" and q.get("poly") and G.inside(B.E[i]["p"], P):
            B2.R[i] = r
    lw = (x1 - x0) * .42
    s, label = D.fit(a1 - a0 + 6, b1 - b0 + 6, lw, (y1 - y0) * .6, 1)
    X = D.View(sh, s, x0 + lw / 2 - (a0 + a1) / 2 * s * 72, y0 + (y1 - y0) * .31 + (b0 + b1) / 2 * s * 72)
    E = B.E
    wc = next((E[i] for i in B2.R if E[i].get("type") == "I-WC"), None)
    lav = next((E[i] for i in B2.R if E[i].get("type") == "I-LAV"), None)
    far = 1 if wc and wc["p"][0] > (a0 + a1) / 2 else -1              # the fixture wall is the right or the left one
    fx = a1 if far > 0 else a0
    box = lambda ax, ay, bx_, by, **kw: sh.path([X((ax, ay)), X((bx_, ay)), X((bx_, by)), X((ax, by))], "medium", close=True, **kw)
    if wc:                                                            # tint first, so walls and fixtures lie over it
        box(fx, b0, fx - far * 56 / 12, b0 + 5, fill=(.93, .95, .97), dash="dash")
    if lav:
        f = lav["p"][0] - far * .75
        box(f + far * 17 / 12, lav["p"][1] - 1.25, f - far * 31 / 12, lav["p"][1] + 1.25, dash="dash")
    D.shell(sh, X, B2, l, tags=False)
    c = X((a0 + 2.5 + .15 if far > 0 else a1 - 2.65, b1 - 2.65))
    sh.circle(c, 2.5 * X.p, "medium", dash="dash")
    sh.put([(c[0], c[1] + 5 * k), (c[0], c[1] + 30 * k)], "60 in turning circle", S["note"], box=True)
    if wc:
        q = X((fx - far * 42 / 12, b0 + 1.0))
        sh.text(q[0], q[1], "60 x 56 in clear", S["small"], anchor="m", box=True)
        sh.text(q[0], q[1] + 12 * k, "at the toilet", S["small"], anchor="m", box=True)
    if lav:
        q = X((lav["p"][0] - far * 1.9, lav["p"][1] + .85))
        sh.text(q[0], q[1], "30 x 48 in", S["small"], anchor="m", box=True)
    D.dim(sh, X, (a0, b1), (a1, b1), 1.7)
    D.dim(sh, X, (bx[2 if far < 0 else 0] , b0), (bx[2 if far < 0 else 0], b1), .8 * (1 if far > 0 else -1))
    if wc:
        D.dim(sh, X, (bx[2] if far > 0 else bx[0], b0), (bx[2] if far > 0 else bx[0], wc["p"][1]), -.8 * far)
        if lav:
            D.dim(sh, X, (bx[2] if far > 0 else bx[0], wc["p"][1]), (bx[2] if far > 0 else bx[0], lav["p"][1]), -.8 * far)
    ty = X((0, bx[1]))[1] + 46 * k
    sh.view_title(x0 + 30 * k, ty, 1, "Restroom plan", label)
    # the two walls
    ew = b1 - b0
    ey = y1 - 60 * k
    es, elabel = D.fit(max(ew, a1 - a0) * 2 + 7, 10, lw + 60 * k, ey - ty - 50 * k, .75)
    H = 8.5
    for n, (title, wd) in enumerate((("Fixture wall", ew), ("Side wall at the toilet", a1 - a0))):
        ox = x0 + 60 * k + n * (ew + 4.2) * es * 72
        Y = D.View(sh, es, ox, ey)
        sh.path([Y((0, 0)), Y((wd, 0)), Y((wd, H)), Y((0, H))], "heavy", close=True)
        t = 4
        sh.line(Y((0, t)), Y((wd, t)), "thin", D.LIGHT)
        if n == 0:
            # seen from inside: the toilet stands beside the right-hand corner when the fixture wall is on the right
            u = (lambda v: wd - v) if far > 0 else (lambda v: v)
            q = u(1.5)
            sh.path([Y((q - .75, 1.2)), Y((q + .75, 1.2)), Y((q + .75, 2.5)), Y((q - .75, 2.5))], "medium", close=True)
            sh.path([Y((q - .55, .05)), Y((q + .55, .05)), Y((q + .62, 1.45)), Y((q - .62, 1.45))], "medium", fill=D.WHITE, close=True)
            g0, g1 = u(1.5 - 1), u(1.5 + 2)
            sh.path([Y((g0, 2.83)), Y((g1, 2.83)), Y((g1, 2.95)), Y((g0, 2.95))], "medium", fill=D.PALE, close=True)
            v = u(ew - 1.3)
            sh.path([Y((v - .87, 2.25)), Y((v + .87, 2.25)), Y((v + .87, 2.8)), Y((v - .87, 2.8))], "medium", fill=D.WHITE, close=True)
            sh.path([Y((v - .75, 3.3)), Y((v + .75, 3.3)), Y((v + .75, 6.1)), Y((v - .75, 6.1))], "medium", fill=D.WHITE, close=True)
            sh.text(*Y((v, 4.7)), "Mirror", S["small"], anchor="m")
            sh.text(*Y((q, 3.25)), "36 in bar", S["small"], anchor="m", box=True)
        else:
            u = (lambda v: v) if far > 0 else (lambda v: wd - v)      # v: out from the fixture wall
            sh.path([Y((u(0), 1.2)), Y((u(.65), 1.2)), Y((u(.65), 2.5)), Y((u(0), 2.5))], "medium", close=True)
            sh.path([Y((u(.65), .05)), Y((u(1.7), .05)), Y((u(2.35), 1.3)), Y((u(2.35), 1.45)), Y((u(.65), 1.45))], "medium", fill=D.WHITE, close=True)
            sh.path([Y((u(1), 2.83)), Y((u(4.5), 2.83)), Y((u(4.5), 2.95)), Y((u(1), 2.95))], "medium", fill=D.PALE, close=True)
            sh.text(*Y((u(2.75), 3.25)), "42 in bar", S["small"], anchor="m", box=True)
            sh.path([Y((u(3.0), 1.75)), Y((u(3.5), 1.75)), Y((u(3.5), 2.2)), Y((u(3.0), 2.2))], "medium", close=True)
            sh.text(*Y((u(4.1) , 1.98)), "Paper", S["small"], anchor="m")
        sh.view_title(ox, ey + 34 * k, n + 2, title, elabel)
    # words
    nx = x0 + lw + 100 * k
    y, _ = D.table(sh, nx, y0, x1 - nx, "Heights and clear spaces", ["Item", "Set at", "Allowed range"], [
        ["Toilet, centerline to the side wall", "18 in", "16 to 18 in"], ["Toilet seat, top", "18 in", "17 to 19 in"], ["Grab bars, top of the gripping surface", "34 in", "33 to 36 in"], ["Side bar", "42 in long", "Starts within 12 in of the rear wall, reaches 54 in"],
        ["Rear bar", "36 in long", "12 in to the wall side, 24 in to the open side"], ["Paper holder, center", "8 in past the bowl", "7 to 9 in past the bowl, outlet 15 to 48 in high"], ["Basin rim", "33 in", "34 in at most, knees clear below"], ["Mirror over the basin, bottom of the glass", "39 in", "40 in at most"],
        ["Soap, towels, switch, hook", "44 in", "48 in at most"], ["Clear floor at the toilet", "60 x 56 in", "Nothing else in it, the basin included"], ["Turning space", "60 in circle", "The door may swing through it"], ["Restroom door", "3'-0\"", "32 in clear at least, 18 in beside the latch on the pull side"],
        ["Checkout or reception, low section", "34 in", "36 in high at most, 36 in long at least"], ["Drinking fountain spouts", "36 and 40 in", "36 in at most low, 38 to 43 in high"], ["Counter at a sink", "34 in", "34 in at most where it has to be reached"]], [2.5, 1.2, 2.8], y1)
    sh.notes(nx, y + 18 * k, x1 - nx, "Restroom notes", ["Ranges are common federal accessibility figures for adults. State rules can be tighter.", "Wrap or cover the hot water and drain pipes under the basin.", "Fasten bars to solid backing that holds 250 lb in any direction.", "The door closes by itself and locks from inside with one motion.", "Tile the floor and base, and slope only to a drain where there is one.", ("Restroom 2 is the same room again." if n_ == 2 else f"Restrooms 2 to {n_} are the same room again; those across the hall are turned around.") if (n_ := sum(B.E[i].get("name", "").startswith("Restroom") for i, _ in B.rooms(l))) > 1 else "Put a sign with raised letters and braille on the latch side of the door, 48 to 60 in high."])


def draw(sh, key, B, S, info, l):
    {"exits": exits, "ceiling": ceiling, "storefront": storefront, "restroom": restroom, "power": power, **drawfire.KEYS}[key](sh, B, S, info, l)
