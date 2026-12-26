"""A simple site plan for a drawn house: an assumed lot, its setbacks, the driveway and walk, the lawn, the water and sewer lines to
the street and a silt fence. All of it is objects in the building model, so the sheet and the estimate hold the same amounts.

There is no survey behind any of it. The lot is a rectangle of the size asked for, or of the size the house needs; its heights
are in drawgrade.py. Objects of the site have a type whose id starts with DG-SITE: the other sheets leave them out."""
import math
import re

import bim
import bimgeom as G
import drawgrade

TAG = "DG-SITE-"
GROUND = -.67                   # the ground against a house on a slab, from its floor
SET = {"front": 25.0, "side": 10.0, "rear": 30.0}      # yards where the zoning is not known
CURB = 10.0                     # from the front lot line to the curb
DEEP = 4.0                      # water line below the ground
APART = 10.0                    # from the water line to the sewer
SCALES = [(.2, '1" = 5\'-0"'), (.125, '1/8" = 1\'-0"'), (.1, '1" = 10\'-0"'), (.05, '1" = 20\'-0"'), (1 / 30, '1" = 30\'-0"'), (.025, '1" = 40\'-0"'), (.02, '1" = 50\'-0"'), (.01, '1" = 100\'-0"')]


def _t(i, kind, name, color, cost, **kw):
    return {"id": TAG + i, "kind": kind, "name": name, "color": color, "cost": cost, **kw}


def types(yards):
    slab = lambda n, t: [{"name": n, "t": t}]
    return [_t("LAWN", "floor", "Lawn: topsoil, seed and mulch", "#A9C48A", [["TOPSOIL-SEED", "area", 1], ["GRADE-FINE", "area", 1]], layers=slab("Topsoil", 4), w=yards["front"], d=yards["side"], h=yards["rear"]),      # w, d, h hold the setbacks
            _t("DRIVE", "floor", "Asphalt driveway on stone", "#6F7276", [["PAVE-HMA", "area", 1]], layers=slab("Asphalt and stone", 10)),
            _t("APRON", "floor", "Concrete driveway apron at the street", "#C4C2BB", [["CONC-APRON", "area", 1]], layers=slab("Concrete", 8)),
            _t("WALK", "floor", "Concrete front walk", "#CFCDC6", [["CONC-WALK", "area", 1]], layers=slab("Concrete", 4)),
            _t("WATER", "pipe", "Water service from the street, 2 in, in its trench", "#2E7DD1", [["WATER-SVC", "length", 1], ["TRENCH-UTIL", "length", 1]], dia=2.375, sys="Water service"),
            _t("SEWER", "pipe", "Sewer lateral to the street, 6 in, in its trench", "#4F8A4B", [["SAN-LATERAL", "length", 1], ["TRENCH-UTIL", "length", 1]], dia=6.625, sys="Sewer lateral"),
            _t("FENCE", "railing", "Silt fence", "#3C3F42", [["ESC-SILT", "length", 1]], h=2.5, fill="none", rail_w=.5, rail_d=.5, post_w=1.5, post_s=6),
            _t("ENTRANCE", "item", "Stone construction entrance, while building", "#B9B4A6", [["ESC-ENTRANCE", "count", 1]], w=12, d=20, h=.05, z=0)]


def is_site(e):
    return str(e.get("type") or "").startswith(TAG)


# ---------------------------------------------------------------- the description
def read(t):
    """Lot size and yards in a description, in feet."""
    out = {}
    n = r"(\d{2,4}(?:\.\d+)?)"
    f = r"\s*(?:'|ft\.?|feet|foot)?\s*"
    m = re.search(n + f + r"(?:x|by)\s*" + n + f + r"(?:wide\s+|deep\s+)?(?:lot|parcel|site)\b", t) or re.search(r"\b(?:lot|parcel|site)\s*(?:of|is|size|,|:)?\s*" + n + f + r"(?:wide\s*)?(?:x|by)\s*" + n, t)
    if m:
        out["lot_w"], out["lot_d"] = float(m.group(1)), float(m.group(2))
    for k in SET:
        m = re.search(r"(\d{1,3})" + f + k + r"\s+(?:yard|setback)", t) or re.search(k + r"\s+(?:yard|setback)s?\s*(?:of|is|:)?\s*(\d{1,3})", t)
        if m:
            out["yard_" + k] = float(m.group(1))
    if re.search(r"\b(?:no|without)\s+(?:a\s+)?site\s*plan", t):
        out["site"] = False
    if re.search(r"\b(?:no|without)\s+(?:any\s+)?(?:retaining|wing)[\s-]*walls?", t):
        out["wings"] = "no"
    elif re.search(r"\b(?:retaining|wing)[\s-]*walls?", t):
        out["wings"] = "yes"
    return out


def clean(b, n, Error=ValueError):
    """The site fields of a brief. n reads one number: n(field, least, most, what it is when empty)."""
    out = {"site": b.get("site") is not False}
    for k, lo, hi in (("lot_w", 30, 1000), ("lot_d", 50, 2000)):
        out[k] = round(n(k, lo, hi, 0), 1) if b.get(k) not in (None, "", 0) else 0
    for k, v in SET.items():
        out["yard_" + k] = round(n("yard_" + k, 0, 300, v), 1)
    return out | drawgrade.clean(b, n, Error)


# ---------------------------------------------------------------- the objects
def _outline(cells, xs, ys):
    """The edges of a set of grid cells as closed rings: (outer rings, holes)."""
    E = {}
    for i, j in cells:
        a, b, c, d = (xs[i], ys[j]), (xs[i + 1], ys[j]), (xs[i + 1], ys[j + 1]), (xs[i], ys[j + 1])
        for p, q, near in ((a, b, (i, j - 1)), (b, c, (i + 1, j)), (c, d, (i, j + 1)), (d, a, (i - 1, j))):
            if near not in cells:
                E.setdefault(p, []).append(q)
    out, holes = [], []
    while E:
        p = next(iter(E))
        ring, q, way = [p], E[p].pop(), None
        if not E[p]:
            del E[p]
        way = (q[0] - p[0], q[1] - p[1])
        while q != ring[0]:
            ring.append(q)
            nxt = E[q]
            turn = lambda s: way[0] * (s[1] - q[1]) - way[1] * (s[0] - q[0])
            s = max(nxt, key=turn)                                    # two rings that touch at a corner stay two
            nxt.remove(s)
            if not nxt:
                del E[q]
            way, q = (s[0] - q[0], s[1] - q[1]), s
        R = [ring[k] for k in range(len(ring)) if abs((ring[k][0] - ring[k - 1][0]) * (ring[(k + 1) % len(ring)][1] - ring[k][1]) - (ring[k][1] - ring[k - 1][1]) * (ring[(k + 1) % len(ring)][0] - ring[k][0])) > 1e-9]
        (out if G.area(R) > 0 else holes).append(R)
    return out, holes


def _rects(P):
    """A right-angled outline as rectangles."""
    ys = sorted({round(p[1], 4) for p in P})
    out = []
    for a, b in zip(ys, ys[1:]):
        y = (a + b) / 2
        x = sorted(p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]) for p, q in zip(P, P[1:] + P[:1]) if (p[1] - y) * (q[1] - y) < 0)
        out += [(u, a, v, b) for u, v in zip(x[::2], x[1::2])]
    return out


def add(m, brief, Error=ValueError):
    """Puts the site around a finished house. The front of the house is the side toward y = 0."""
    if not brief.get("site"):
        return
    yards = {k: brief["yard_" + k] for k in SET}
    c = bim.clean(m)
    sol = bim.solve(c, geometry=False)
    T, E, R = bim.types_of(c), {e["id"]: e for e in c["els"]}, sol["els"]
    lv = {l["id"]: l["elev"] for l in c["levels"]}
    main = next(l["id"] for l in c["levels"] if l["elev"] > -1)
    stoops = [r["plan"]["poly"] for i, r in R.items() if r["kind"] in ("floor", "stair") and r["type"] in ("DG-STOOP", "DG-S-OUT")]
    ground = min([GROUND] + [r["z"][0] for r in R.values() if r["type"] == "DG-S-OUT"])
    walls = [r["plan"]["poly"] for i, r in R.items() if r["kind"] == "wall" and T[r["type"]].get("ext") and r["level"] == main]
    pts = [p for w in walls for p in w]
    x0, y0, x1, y1 = min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)
    shell = [s["poly"] for s in sol["shells"] if s["level"] == main]
    house = [q for P in shell for q in _rects([(round(p[0], 3), round(p[1], 3)) for p in P])] or [(x0, y0, x1, y1)]
    front = max(yards["front"], CURB)
    # the driveway: to the garage door, or a place to park beside the house
    door = next(((e, R[e["id"]]) for e in c["els"] if e["kind"] == "door" and e["type"].startswith("DG-OH") and R[e["id"]].get("plan")), None)
    beside = 0.0
    if door:
        at, w = door[1]["plan"]["c"], 20.0 if door[1]["plan"]["w"] > 12 else 12.0
        drive = [at[0] - w / 2, None, at[0] + w / 2, at[1] - door[1]["plan"]["t"] / 2]
        drive[0] = max(drive[0], x0)
    else:
        units = [r["plan"]["poly"][0][0] for r in R.values() if r["kind"] == "item" and T[r["type"]]["name"].lower().startswith("outdoor unit")]
        right = not any(u > x1 for u in units)
        beside = 14.0
        drive = [x1 + 3, None, x1 + 13, y0 + 20] if right else [x0 - 13, None, x0 - 3, y0 + 20]
    need_w, need_d = x1 - x0 + 2 * max(yards["side"], beside), y1 - y0 + front + yards["rear"]
    lot_w = brief["lot_w"] or max(60.0, 5 * math.ceil((need_w + 4) / 5))
    lot_d = brief["lot_d"] or max(100.0, 10 * math.ceil((need_d + 10) / 10))
    if lot_w < x1 - x0 + 2 * yards["side"] - .01 or lot_d < need_d - .01 or beside and lot_w < x1 - x0 + yards["side"] + beside - .01:
        raise Error(f"The house needs a lot at least {math.ceil(x1 - x0 + yards['side'] + max(yards['side'], beside))} ft wide and {math.ceil(need_d)} ft deep with these yards. The lot is {lot_w:g} x {lot_d:g} ft. Change the lot, the yards or the house, or leave the site plan out.")
    spare = lot_w - (x1 - x0)
    left = spare / 2 if not beside else min(max(spare / 2, yards["side"]), spare - beside) if drive[0] > x1 else max(spare / 2, beside)
    X0, Y0 = round(x0 - left, 3), round(y0 - front, 3)
    X1, Y1 = round(X0 + lot_w, 3), round(Y0 + lot_d, 3)
    drive = [round(v if v is not None else Y0, 3) for v in drive]
    m["types"] += types(yards)
    n = [0]

    def put(kind, typ, **kw):
        n[0] += 1
        m["els"].append({"id": f"site{n[0]}", "kind": kind, "type": TAG + typ, "level": main, **kw})
    z = round(ground - lv[main], 3)
    box = lambda a, b, c_, d: [[a, b], [c_, b], [c_, d], [a, d]]
    put("floor", "DRIVE", poly=box(*drive), offset=z)
    put("floor", "APRON", poly=[[drive[0] - 2, Y0 - CURB], [drive[2] + 2, Y0 - CURB], [drive[2], Y0], [drive[0], Y0]], offset=z)
    # the walk: out from the front door, then across to the driveway
    entry = min((r for i, r in R.items() if r["kind"] == "door" and r["type"] == "DG-ENTRY" and E[E[i]["host"]]["level"] == main and abs(r["plan"]["u"][0]) > .9 and T[E[E[i]["host"]]["type"]].get("ext")), key=lambda r: r["plan"]["c"][1])
    xd, yd = entry["plan"]["c"][0], entry["plan"]["c"][1] - entry["plan"]["t"] / 2
    foot = [min(p[1] for p in P) for P in stoops if min(p[0] for p in P) < xd < max(p[0] for p in P) and min(p[1] for p in P) < yd]
    yd = min([yd] + foot)
    go = drive[0] > xd                                                # the driveway is to the right of the door
    near = drive[0] if go else drive[2]
    walk = [(xd - 2, yd - 6.5, xd + 2, yd), (xd + 2, yd - 6.5, near, yd - 2.5) if go else (near, yd - 6.5, xd - 2, yd - 2.5)]
    walk = [tuple(round(v, 3) for v in q) for q in walk if q[2] - q[0] > .3]
    # the lawn: the lot without what is built on it
    solid = [tuple(round(v, 3) for v in q) for q in house] + [tuple(drive)] + [(round(min(p[0] for p in P), 3), round(min(p[1] for p in P), 3), round(max(p[0] for p in P), 3), round(max(p[1] for p in P), 3)) for P in stoops]

    def left_over(area, off):
        """The rings of the rectangles in area that are not under the ones in off."""
        xs, ys = (sorted({v for q in area + off for v in (q[i], q[i + 2])}) for i in (0, 1))
        cells = {(i, j) for i in range(len(xs) - 1) for j in range(len(ys) - 1) for u, v in [((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)] if any(q[0] < u < q[2] and q[1] < v < q[3] for q in area) and not any(q[0] < u < q[2] and q[1] < v < q[3] for q in off)}
        return _outline(cells, xs, ys)
    for rings, typ in ((left_over(walk, solid), "WALK"), (left_over([(X0, Y0, X1, Y1)], solid + walk), "LAWN")):
        for r in rings[0]:
            if abs(G.area(r)) > 1:
                put("floor", typ, poly=[list(p) for p in r], holes=[[list(p) for p in h] for h in rings[1] if G.inside(h[0], r) or G.inside(((h[0][0] + h[2][0]) / 2, (h[0][1] + h[2][1]) / 2), r)], offset=z)
    # the sewer goes on from the end of the house drain; the water comes in beside the heater
    ends = [(tuple(p), q) for e in c["els"] if e["kind"] == "pipe" and T[e["type"]].get("sys") == "Sanitary" and e["level"] == main for p, q in zip(e["path"], e.get("zs") or [e.get("z") or 0] * len(e["path"]))]
    sx = None
    if ends:
        p, h = min(ends, key=lambda q: q[0][1])
        if p[1] < y0 and p[1] > Y0 + 1:
            sx = p[0]
            fall = (p[1] - Y0) / 48
            a, b = [round(p[0], 3), round(p[1], 3)], [round(p[0], 3), Y0]
            put("pipe", "SEWER", path=[a, b], zs=[round(h, 3), round(h - fall, 3)], z=round(h, 3), shut=[[*a, round(h, 3)], [*b, round(h - fall, 3)]])
    shut = next((e for e in c["els"] if e.get("type") == "DG-SHUT"), None)
    if shut:
        q = [round(v, 3) for v in shut["p"]]
        xw = q[0]
        if sx is not None and abs(xw - sx) < APART:                   # clear of the sewer, inside the lines of the house
            xw = min((v for v in (sx - APART, sx + APART)), key=lambda v: (not x0 + 1 < v < x1 - 1, abs(v - q[0])))
        if abs(xw - x0) < 3.5 or abs(xw - x1) < 3.5:                  # not along a side footing
            v = x0 + 3.5 if abs(xw - x0) < 3.5 else x1 - 3.5
            xw = v if sx is None or abs(v - sx) >= APART - .1 else xw
        d = round(z - DEEP, 3)
        end = round(lv[shut["level"]] - lv[main] + .2, 3)
        path, zs = [[round(xw, 3), Y0]], [d]
        if lv[shut["level"]] < lv[main] - 4:                          # down beside the footing and under the basement floor
            low = round(lv[shut["level"]] - lv[main] - 1.6, 3)
            path += [[round(xw, 3), round(y0 - 1.5, 3)]] * 2
            zs += [d, low]
            d = low
        if abs(xw - q[0]) > .05:
            path.append([round(xw, 3), q[1]])
            zs.append(d)
        path += [q, q]
        zs += [d, end]
        put("pipe", "WATER", path=[list(p) for p in path], zs=zs, z=zs[0], shut=[[*path[0], zs[0]], [*q, end]])
    a, b = drive[0] - 1, drive[2] + 1
    i = 1.0
    ring = [[b, Y0 + i], [X1 - i, Y0 + i], [X1 - i, Y1 - i], [X0 + i, Y1 - i], [X0 + i, Y0 + i], [a, Y0 + i]]
    if b > X1 - i - .5:
        ring = ring[1:]
    if a < X0 + i + .5:
        ring = ring[:-1]
    put("railing", "FENCE", path=[[round(v, 3) for v in p] for p in ring], offset=z)
    put("item", "ENTRANCE", p=[round((drive[0] + drive[2]) / 2, 3), round(Y0 + 10, 3)], z=z)
    under = [(s["poly"], lv[s["level"]] - lv[main]) for s in sol["shells"] if lv[s["level"]] < lv[main] - 4]
    cellar = rear = None
    if under:
        P = [p for q, _ in under for p in q]
        cellar = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P), under[0][1])
        if brief.get("walkout"):
            rear = (cellar[0], cellar[2], cellar[3], cellar[4] - .5)
    drawgrade.add(m, brief, put, house, (X0, Y0, X1, Y1), (x0, y0, x1, y1), z, rear, cellar)


# ---------------------------------------------------------------- what the site comes to
def facts(els, T, R, shells):
    """The lot, the yards and the areas, read back from the objects, or None where there is no site.
    els: the model's objects; R: the solved ones; shells: the outlines of the walls."""
    lawn = [e for e in els if e.get("type") == TAG + "LAWN" and e["id"] in R]
    if not lawn:
        return None
    P = [p for e in els if e.get("type") in (TAG + "LAWN", TAG + "DRIVE") for p in e["poly"]]
    lot = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))
    t = T[lawn[0]["type"]]
    need = {"front": t.get("w") or 0, "side": t.get("d") or 0, "rear": t.get("h") or 0}
    h = [p for s in shells for p in s]
    if not h:
        return None
    box = (min(p[0] for p in h), min(p[1] for p in h), max(p[0] for p in h), max(p[1] for p in h))
    has = {"front": box[1] - lot[1], "left": box[0] - lot[0], "right": lot[2] - box[2], "rear": lot[3] - box[3]}
    total = (lot[2] - lot[0]) * (lot[3] - lot[1])
    foot = sum(abs(G.area(s)) for s in shells)
    paved = sum(R[e["id"]]["q"]["area"] for e in els if e.get("type") in (TAG + "DRIVE", TAG + "WALK") and e["id"] in R)
    return {"lot": lot, "need": need, "has": has, "box": box, "area": total, "foot": foot, "paved": paved}


def checks(m, sol):
    """Yards against the setbacks and the water line against the sewer: [(ok, text)]."""
    T = bim.types_of(m)
    low = next((l["id"] for l in m["levels"] if l["elev"] > -1), None)
    f = facts(m["els"], T, sol["els"], [s["poly"] for s in sol["shells"] if s["level"] == low])
    if not f:
        return []
    out = []
    for k, v in f["has"].items():
        n = f["need"]["side" if k in ("left", "right") else k]
        out.append([v >= n - .05, f"The {k + ' side' if k in ('left', 'right') else k} yard is {v:.0f} ft; the setback drawn is {n:.0f} ft."])
    return out + drawgrade.checks(m, sol)


def priced(B, ground=False):
    """The lines of the site plan, or of the grading plan."""
    names = {t["name"]: t for t in B.T.values() if t["id"].startswith(TAG) and (t["id"][len(TAG):] in drawgrade.MINE) == ground}
    out = []
    for r in bim.lines(B.m, B.sol):
        if r["source"] in names:
            out.append([r["source"], r["code"], f"{r['qty']:,.0f}", r["unit"]])
    return out


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 320 * k
    E, R = {i: B.E[i] for i in B.site}, B.site
    f = facts(B.m["els"], B.T, {**B.R, **B.site}, [s["poly"] for s in B.sol["shells"] if s["level"] == B.main[0]["id"]])
    a, b, c, d = f["lot"]
    of = lambda t: [(i, r) for i, r in R.items() if r["type"] == TAG + t]
    view = (a - 12, b - CURB - 16, c + 12, d + 9)
    X1, Y1 = x1 - nw, y1 - 44 * k
    s, label = next((q for q in SCALES if (view[2] - view[0]) * q[0] * 72 <= X1 - x0 and (view[3] - view[1]) * q[0] * 72 <= Y1 - y0), SCALES[-1])
    X = D.View(sh, s, (x0 + X1) / 2 - (view[0] + view[2]) / 2 * s * 72, (y0 + Y1) / 2 + (view[1] + view[3]) / 2 * s * 72)
    small = S["note"]
    # the ground
    for t, col in (("APRON", (.90, .90, .88)), ("DRIVE", (.84, .84, .84)), ("WALK", (.92, .92, .90))):
        for i, r in of(t):
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", fill=col, close=True)
    curb = b - CURB
    lip = [q for _, r in of("APRON") for q in r["plan"]["poly"]]
    u, v = (min(p[0] for p in lip), max(p[0] for p in lip)) if lip else (a, a)
    for p, q in ((view[0], u), (v, view[2])):
        sh.line(X((p, curb)), X((q, curb)), "medium")
        sh.line(X((p, curb - .5)), X((q, curb - .5)), "thin")
    sh.text(*X(((a + c) / 2, curb - 8)), "STREET", S["head"], True, D.MID, anchor="m")
    # setbacks and the lot line
    n = f["need"]
    I = (a + n["side"], b + n["front"], c - n["side"], d - n["rear"])
    sh.path([X(p) for p in ((I[0], I[1]), (I[2], I[1]), (I[2], I[3]), (I[0], I[3]))], "thin", D.MID, dash="dash", close=True)
    # the house: every floor's outside walls, hatched, with the roof edge dashed
    for i, r in B.R.items():
        if r["kind"] == "roof":
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", dash="dash", close=True)
    for q in [q["poly"] for q in B.sol["shells"] if q["level"] == B.main[0]["id"]]:
        sh.path([X(p) for p in q], "heavy", fill=(.95, .95, .95), close=True)
        for u, v in _hatch(q, 2.5):
            sh.line(X(u), X(v), "thin", D.PALE)
    for i, r in B.R.items():
        nm = B.T[r["type"]]["name"].lower() if r.get("type") else ""
        if r["kind"] == "item" and nm.startswith("outdoor unit") or r["type"] in ("DG-STOOP", "DG-S-OUT", "DG-DECK") if r.get("type") else False:
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", fill=D.WHITE, close=True)
            if r["type"] == "DG-DECK":
                q = r["plan"]["poly"]
                sh.text(*X(((q[0][0] + q[2][0]) / 2, (q[0][1] + q[2][1]) / 2)), "Deck", small, anchor="m", box=True)
    g = f["box"]
    mid = ((g[0] + g[2]) / 2, (g[1] + g[3]) / 2)
    wide = max((q for sh_ in B.sol["shells"] if sh_["level"] == B.main[0]["id"] for q in _rects([tuple(p) for p in sh_["poly"]])), key=lambda q: (q[2] - q[0]) * (q[3] - q[1]))
    mid = ((wide[0] + wide[2]) / 2, (wide[1] + wide[3]) / 2)
    sh.text(*X((mid[0], mid[1] + 11 * k / X.p)), "NEW HOUSE", S["head"], True, anchor="m", box=True)
    sh.text(*X((mid[0], mid[1] - 4 * k / X.p)), f"{'Two stories' if len(B.main) > 1 else 'One story'}{' and a basement' if B.below else ''}, {f['foot']:,.0f} SF of ground covered", small, anchor="m", box=True)
    # lines in the ground
    for t, col, nm in (("SEWER", (.20, .45, .20), "6 in sewer"), ("WATER", (.12, .40, .75), "2 in water")):
        for i, r in of(t):
            p = r["plan"]["path"]
            for u, v in zip(p, p[1:]):
                if math.dist(u, v) > .05:
                    sh.line(X(u), X(v), "medium", col, "dash" if t == "WATER" else "center")
            e = min(p, key=lambda q: q[1])
            sh.line(X(e), X((e[0], curb - 3)), "thin", col, "dot")
            sh.circle(X(e), 3 * k, "medium", col, D.WHITE)
            x = X((e[0], (b + g[1]) / 2 - (5 if t == "WATER" else 0)))
            sh.text(x[0] + 9 * k, x[1], nm, S["small"], True, col, anchor="m", rot=90, box=True)
    for i, r in of("WALL"):
        sh.path([X(p) for p in r["plan"]["poly"]], "medium", fill=(.35, .35, .35), close=True)
    for i, r in of("FENCE"):
        p = r["plan"]["path"]
        for u, v in zip(p, p[1:]):
            sh.line(X(u), X(v), "thin", D.BLACK)
            m_ = int(math.dist(u, v) // 6)
            for j in range(1, m_):
                q = X((u[0] + (v[0] - u[0]) * j / m_, u[1] + (v[1] - u[1]) * j / m_))
                sh.line((q[0] - 2.4 * k, q[1] - 2.4 * k), (q[0] + 2.4 * k, q[1] + 2.4 * k), "thin")
                sh.line((q[0] - 2.4 * k, q[1] + 2.4 * k), (q[0] + 2.4 * k, q[1] - 2.4 * k), "thin")
    sh.path([X(p) for p in ((a, b), (c, b), (c, d), (a, d))], "heavy", dash="center", close=True)
    for p in ((a, b), (c, b), (c, d), (a, d)):
        sh.circle(X(p), 3 * k, "medium", D.BLACK, D.WHITE)
    for i, r in of("DRIVE"):
        q = r["plan"]["poly"]
        cx, cy = sum(p[0] for p in q) / len(q), sum(p[1] for p in q) / len(q)
        up = max(p[1] for p in q) - min(p[1] for p in q) > max(p[0] for p in q) - min(p[0] for p in q)
        sh.text(*X((cx, cy)), "DRIVEWAY", small, True, anchor="m", rot=90 if up else 0, box=True)
    # lengths and yards
    for ft, p, nm, rot in _yard(n, I):
        if ft:
            q = X(p)
            sh.text(q[0], q[1] + (8 * k if nm == "front" else 0), f"{ft:g} ft {nm} setback", S["small"], color=D.MID, anchor="m", rot=rot, box=True)
    T_ = lambda v: D.feet(v, S["spaced"])
    D.dim(sh, X, (a, d), (c, d), 4.5)
    D.dim(sh, X, (a, b), (a, d), 6)
    h = f["has"]
    D.dim(sh, X, (a, g[3] - 4), (g[0], g[3] - 4), 0)
    D.dim(sh, X, (g[2], g[3] - 4), (c, g[3] - 4), 0)
    parts = [q for s_ in B.sol["shells"] if s_["level"] == B.main[0]["id"] for q in _rects([tuple(p) for p in s_["poly"]])]
    busy = [v for t in ("SEWER", "WATER") for _, r in of(t) for v in [min(r["plan"]["path"], key=lambda q: q[1])[0]]]
    busy += [p[0] for r in B.R.values() if r.get("type") in ("DG-STOOP", "DG-S-OUT") for p in r["plan"]["poly"]]
    gear = [p[0] for r in B.R.values() if r["kind"] == "item" and B.T[r["type"]]["name"].lower().startswith("outdoor unit") for p in r["plan"]["poly"]]
    drv = [(min(p[0] for p in r["plan"]["poly"]), max(p[0] for p in r["plan"]["poly"])) for _, r in of("DRIVE")]

    def clear(y, end, off, taken):
        """A place along the front or the back of the house, away from what stands or runs there."""
        spots = [q[0] + (q[2] - q[0]) * j / 20 for q in parts if abs(q[end] - y) < .1 for j in range(2, 19)]
        spots = [v for v in spots if end == 3 or not any(u - 1 < v < w_ + 1 for u, w_ in drv)] or spots
        return max(spots, key=lambda v: min([abs(v - t) for t in taken + off] + [9]) - abs(v - mid[0]) * .01)
    xf = clear(g[1], 1, [], busy)
    xr = clear(g[3], 3, [], busy + gear)
    D.dim(sh, X, (xf, b), (xf, g[1]), 0)
    D.dim(sh, X, (xr, g[3]), (xr, d), 0)
    D.dim(sh, X, (g[0], g[3]), (g[2], g[3]), 2.4)                       # the house itself, and each driveway across
    D.dim(sh, X, (g[2], g[1]), (g[2], g[3]), -2.4)
    for lo, hi in drv:
        if hi - lo > 4:
            D.dim(sh, X, (lo, b + 3), (hi, b + 3), 0)
    q = X(((a + c) / 2, d - 1.6))
    sh.text(q[0] + 90 * k, q[1], "PROPERTY LINE", S["small"], color=D.MID, anchor="m", box=True)
    q = X((a + 4, b - CURB - 1.8))
    sh.text(q[0], q[1], "EDGE OF STREET PAVING", S["small"], color=D.MID, box=True)
    af, ar = clear(g[1], 1, [xf], busy), clear(g[3], 3, [xr], busy + gear)
    for (px, py), (dx, dy) in (((g[0] - 3, (g[1] + g[3]) / 2 - 3), (-1, 0)), ((g[2] + 3, (g[1] + g[3]) / 2 - 3), (1, 0)), ((ar, g[3] + 3), (0, 1)), ((af, g[1] - 12), (0, -1))):
        u, v = X((px, py)), X((px + dx * 4, py + dy * 4))             # which way the ground falls
        sh.line(u, v, "medium", D.MID)
        q = (dx, -dy)
        sh.path([v, (v[0] - q[0] * 7 * k - q[1] * 3 * k, v[1] - q[1] * 7 * k + q[0] * 3 * k), (v[0] - q[0] * 7 * k + q[1] * 3 * k, v[1] - q[1] * 7 * k - q[0] * 3 * k)], "thin", D.MID, fill=D.MID, close=True)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, sh.title, label)
    D.bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
    D.north(sh, x0 + 560 * k, y1 - 24 * k)
    # the words
    nx = x1 - nw + 18 * k
    w = x1 - nx
    t = f"The lot, its size, the setbacks and the {'ground that falls to the back' if B.falls else 'flat ground'} are assumptions for a first estimate. A licensed surveyor measures the real lot, and the town's zoning sets the yards."
    asked = any(r["type"] == TAG + "SURVEYED" for r in R.values())
    if asked:
        t = "The heights at the corners of the lot were typed in from a survey. The lot's shape, its size and the setbacks are still taken as a plain rectangle for a first estimate. A licensed surveyor draws the real lot, and the town's zoning sets the yards."
    L = sh.wrap(t, w - 16 * k, S["note"])
    hh = (len(L) * S["note"] * 1.32 + 34) * k
    sh.rect(nx, y0, x1, y0 + hh, "heavy")
    sh.text(nx + 8 * k, y0 + 14 * k, "SURVEYED HEIGHTS, ASSUMED LOT" if asked else "ASSUMED LOT, NO SURVEY", S["head"], True)
    sh.para(nx + 8 * k, y0 + 25 * k, t, w - 16 * k)
    y = y0 + hh + 16 * k
    side = min(h["left"], h["right"])
    y, _ = D.table(sh, nx, y, w, "Lot", ["Item", "Drawn", "Setback"], [["Lot", f"{T_(c - a)} x {T_(d - b)}", ""], ["Lot area", f"{f['area']:,.0f} SF", ""], ["Front yard", T_(h["front"]), f"{n['front']:g} ft"], ["Side yard, the smaller", T_(side), f"{n['side']:g} ft"], ["Rear yard", T_(h["rear"]), f"{n['rear']:g} ft"],
                                                                                 ["Covered by the house", f"{f['foot'] / f['area']:.0%}", ""], ["House and paving", f"{(f['foot'] + f['paved']) / f['area']:.0%}", ""]], [2, 1.7, .9], y1)
    rows = priced(B)
    y, _ = D.table(sh, nx, y + 14 * k, w, "Priced from the model", ["Item", "BidLine code", "Quantity", "Unit"], rows, [2.5, 2.1, 1.05, .6], y1)
    y += 18 * k
    for col, dash, pen, t in (((.12, .40, .75), "dash", "medium", "Water service"), ((.20, .45, .20), "center", "medium", "Sewer lateral"), (D.MID, "dash", "thin", "Setback line"), (D.BLACK, None, "thin", "Silt fence, crosses on the line"), (D.BLACK, "center", "heavy", "Lot line")):
        sh.line((nx, y), (nx + 40 * k, y), pen, col, dash)
        sh.text(nx + 50 * k, y, t)
        y += 15 * k
    sh.notes(nx, y + 4 * k, w, "Site notes", ["Call the utility marking service before digging.", "Water and sewer are priced from the house to the front lot line. The taps in the street, their fees, street opening permits, and electric, gas and phone lines are not priced here.",
             f"Water runs {DEEP:g} ft below the ground and {APART:g} ft from the sewer. Go deeper where frost requires it.", "Arrows show the ground falling away from the house: at least 6 in within the first 10 ft. Send no water onto a neighbor's lot.", *([f"The basement opens to the back, so the ground there is taken {D.feet(round(B.grade - B.lowest))} lower than at the front of the house. {'Retaining walls hold it beside the low ground.' if B.held else 'It slopes down along the sides of the house.'}", "Ask the town whether the deck counts in the rear yard."] if B.falls else []),
             "Put the silt fence and a stone entrance, where the driveway will be, in before any digging, and keep them until the lawn holds.", "Clearing trees, rock, garden walls, fences, planting and storm drainage systems are not drawn or priced.", *(["Heights, slopes, soil and drains are on the grading plan."] if B.land else []),
             "Wells, septic systems, wetlands, flood zones, easements and tree rules can change this plan. Ask the town before pricing."], bottom=y1)


def _yard(n, I):
    q = I[0] + (I[2] - I[0]) * .14
    return [(n["front"], (I[2] - (I[2] - I[0]) * .09, I[1]), "front", 0), (n["rear"], (q, I[3]), "rear", 0), (n["side"], (I[0], I[1] + (I[3] - I[1]) * .86), "side", 90), (n["side"], (I[2], I[1] + (I[3] - I[1]) * .86), "side", 90)]


def _hatch(poly, step):
    """Slanted lines over a right-angled outline."""
    out = []
    for a, b, c, d in _rects([tuple(p) for p in poly]):
        lo, hi = a - d, c - b                                         # x - y of its corners
        v = step * math.ceil(lo / step)
        while v < hi:
            p, q = (max(a, b + v), max(a, b + v) - v), (min(c, d + v), min(c, d + v) - v)
            if q[0] - p[0] > .05:
                out.append((p, q))
            v += step
    return out
