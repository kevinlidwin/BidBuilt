"""Retaining walls on a plan: drawn as thin closed shapes, named by leader lines, labeled BEGIN and END, and their faces on an
elevation (invented walls and figures)."""
import math, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_wallstrips_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import docintel, planmarks, store, wallenv, walls, wallstrips  # noqa: E402

FAILS = []


def check(what, ok, got=""):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


def combine(*sheets):
    return walls.combine({"sheets": [{"file": "a.pdf", "page": i + 1, "sheet_no": f"W-{i + 1}", "rw": r} for i, r in enumerate(sheets)], "info": {}})


def shape(pg, *pts):
    s = pg.new_shape()
    s.draw_polyline([*pts, pts[0]])
    s.finish(width=0.5)
    s.commit()


def polyline(pg, pts, width, dashes=None):
    s = pg.new_shape()
    s.draw_polyline(pts)
    s.finish(width=width, closePath=False, dashes=dashes)
    s.commit()


def length(segs):
    return sum(math.dist(s[:2], s[2:]) for s in segs)


# -------------------------------------------------------------- 1. thin closed shapes and leader lines, 2 points to the foot
d = pymupdf.open()
pg = d.new_page(width=1200, height=800)
shape(pg, (100, 200), (300, 200), (300, 203), (100, 203))                                     # 100 ft wall, its name beside it
shape(pg, (500, 200), (603, 200), (603, 300), (600, 300), (600, 203), (500, 203))             # with a bend, about 100 ft, named by a leader
shape(pg, (100, 420), (420, 420), (420, 436), (100, 436))                                     # an 8 ft wide sidewalk
shape(pg, (700, 500), (900, 500), (900, 640), (700, 640))                                     # a building
polyline(pg, [(760, 120), (740, 120), (604, 250)], 0.4)
pg.insert_text((180, 192), "RW-1", fontsize=8)
pg.insert_text((762, 123), "RW-2", fontsize=8)
pg.insert_text((230, 415), "RW-3", fontsize=8)
pg.insert_text((40, 40), "RETAINING WALL PLAN", fontsize=10)
rw = walls.read_drawing(pg, "C-1", 2.0, True)
have = {w: next((s for s in rw["strips"] if w in s["names"]), None) for w in ("RW-1", "RW-2", "RW-3")}
check("a wall drawn as a thin shape is measured along its middle", have["RW-1"] and abs(have["RW-1"]["length"] - 100) < 2, have)
check("a leader line carries the name to a bent wall", have["RW-2"] and abs(have["RW-2"]["length"] - 100) < 3 and have["RW-2"]["names"]["RW-2"][0] == "leader", have)
check("a sidewalk and a building are no walls", all(s["width"] < 4.6 for s in rw["strips"]) and len(rw["strips"]) == 2, [(s["length"], s["width"]) for s in rw["strips"]])
got = wallstrips.assign(rw, {"RW-1": 100.0, "RW-2": 100.0, "RW-3": 160.0})
check("each shape goes to one wall, and a wall without a shape gets none", set(got) == {"RW-1", "RW-2"} and got["RW-1"]["segs"] != got["RW-2"]["segs"], got)
check("a name does not claim a shape of another length", "RW-1" not in wallstrips.assign(rw, {"RW-1": 300.0}), 0)


# -------------------------------------------------------------- 2. BEGIN and END labels on a sheet with no scale
def ends(slant=False, who="WALL NO. 4", stations=True, twice=False):
    d = pymupdf.open()
    pg = d.new_page(width=1200, height=800)
    a = math.radians(15) if slant else 0
    turn = pymupdf.Matrix(1, 0, 0, 1, 0, 0).prerotate(-15 if slant else 0)
    P = [(200, 500), (320, 420), (460, 380), (640, 370)]
    polyline(pg, P, 2.0)
    polyline(pg, [(x, y - 60) for x, y in P], 1.0)                                              # the road's edge
    polyline(pg, [(x, y + 90) for x, y in P], 0.4, "[6 4] 0")
    for i in range(12):
        polyline(pg, [(40, 640 + 5 * i), (180, 640 + 5 * i)], 0.4)
    for (x, y), t, st in ((P[0], "BEGIN " + who, "STA. 10+00.00 -L-"), (P[-1], "END " + who, "STA. 14+50.00 -L-")):
        o = pymupdf.Point(x + 30, y + 60)
        L = 190
        e = pymupdf.Point(o.x + L * math.cos(a), o.y + L * math.sin(a))
        polyline(pg, [e, o, (x, y)], 0.4)
        m = (o, pymupdf.Matrix(-15)) if slant else None
        up = pymupdf.Point(o.x + 3 * math.sin(a), o.y - 3 * math.cos(a))
        lo = pymupdf.Point(o.x - 11 * math.sin(a), o.y + 11 * math.cos(a))
        pg.insert_text(up, t, fontsize=9, morph=(up, pymupdf.Matrix(-15)) if slant else None)
        if stations:
            pg.insert_text(lo, st, fontsize=9, morph=(lo, pymupdf.Matrix(-15)) if slant else None)
    return d, pg, P


for slant in (False, True):
    d, pg, P = ends(slant)
    got = wallstrips.between(pg, walls.find_ids)
    want = sum(map(math.dist, P, P[1:]))
    check(f"the wall between its BEGIN and END labels is found{', labels slanted' if slant else ''}", len(got) == 1 and got[0]["id"] == "RW-4" and abs(got[0]["size"] - want) < 3, got)
    d, pg, P = ends(slant, "PROP. RETAINING WALL")
    one = wallenv.lone(pg)
    check("a sheet's one wall needs no number, and is as long as its stations", one and one.get("length") == 450, one)
    rw = walls.read_drawing(pg, "W-1", None, True)
    r = combine(rw)
    check("it is listed and has its line", [(w["id"], w["length"]) for w in r["walls"]] == [("RW-1", 450)] and rw["between"] and rw["between"][0]["id"] == "RW-1", (r["walls"], rw["between"]))
d, pg, P = ends(False, "EX. RETAINING WALL")
check("an existing wall is left alone", not wallenv.lone(pg) and not wallstrips.between(pg, walls.find_ids, (), "RW-1"), wallenv.lone(pg))

d, pg, P = ends(False, "WALL NO. 4", False)
for x, y in (P[0], P[-1]):
    pg.insert_text((x + 30, y + 71), "ELEV = 2,110.50'", fontsize=9)
check("labels that carry an elevation stand on the elevation, not on the plan", not wallstrips.between(pg, walls.find_ids), wallstrips.between(pg, walls.find_ids))
d, pg, P = ends(False, "WALL3- STA. 10+00", False)
got = wallstrips.between(pg, walls.find_ids)
check("a wall called by its own alignment", [x["id"] for x in got] == ["RW-3"], got)
pg.insert_text((700, 600), "RETAINING", fontsize=9)
pg.insert_text((700, 611), "WALL NO. 3", fontsize=9)
pg.insert_text((790, 605.5), "-WALL3-", fontsize=9)
pg.insert_text((860, 605.5), "* 1,250 SQUARE FEET", fontsize=9)
check("its printed area is read past the alignment's name", wallenv.stated(pg) == {"RW-3": 1250.0}, wallenv.stated(pg))

# -------------------------------------------------------------- 3. a pile wall dimensioned between its ends, panels drawn one by one
d = pymupdf.open()
pg = d.new_page(width=1200, height=800)
for x, t in ((90, "BEGIN SOLDIER PILE RETAINING WALL"), (703, "END SOLDIER PILE RETAINING WALL")):
    pg.insert_text((x, 97), t, fontsize=10)
polyline(pg, [(300, 100), (85, 100)], 0.5)
polyline(pg, [(915, 100), (700, 100)], 0.5)
polyline(pg, [(300, 100), (700, 100)], 0.5)
for x in (300, 700):
    polyline(pg, [(x, 180), (x, 92)], 0.5)
pg.insert_text((450, 97), "5 SPA. @ 8'-0\" = 40'-0\"", fontsize=10)
for i in range(5):
    for y in (184, 196):
        polyline(pg, [(304 + 80 * i, y), (376 + 80 * i, y)], 1.6)
for i in range(30):
    polyline(pg, [(40, 640 + 4 * i), (140, 640 + 4 * i)], 0.5)
for x, y, T in ((500, 400, ("TOP OF COPING", "EL. 1,214.50")), (300, 560, ("BOT. OF", "CONC. PANEL", "EL. 1,202.25")), (640, 560, ("TOP OF", "DRILLED HOLE", "EL. 1,201.00")), (900, 400, ("PRECAST CONC.", "PANEL (TYP.)"))):
    for k, t in enumerate(T):
        pg.insert_text((x, y + 11 * k), t, fontsize=9)
rw = walls.read_drawing(pg, "S-9", None, True)
r = combine(rw)
w = r["walls"][0] if r["walls"] else {}
check("length from the dimension, height from coping to panel", (w.get("type"), w.get("length"), w.get("avg_ht"), w.get("lagging")) == ("Soldier Pile & Lagging", 40, 12.25, "Precast"), w)
check("it says that the height includes the buried part", any("buried part" in q["subject"] for q in r["questions"]), r["questions"])
check("panels one after another are one wall", rw["between"] and abs(rw["between"][0]["size"] - 400) < 1, rw["between"])

# -------------------------------------------------------------- 4. a table of elevations down to the leveling pad, as lettering and as a picture
HEAD = ["STATION", "TOP OF WALL", "EXISTING GRADE", "TOP OF LEVELING PAD", "H"]
ROWS = [("20+10", 110.0, 109.0, 106.0), ("20+30", 111.0, 101.0, 98.0), ("20+50", 112.0, 98.0, 95.0), ("20+70.5", 113.0, 112.0, 110.0)]
table = [HEAD] + [[s, f"{t:.2f}", f"{g:.2f}", f"{b:.2f}", f"{t - b:.2f}"] for s, t, g, b in ROWS]
check("a table that stops at the leveling pad is read only as such", not wallenv.station_table(table) and [x[3] for x in wallenv.station_table(table, True)] == [4, 13, 17, 3], wallenv.station_table(table, True))
if docintel.tessdata():
    t = pymupdf.open()
    tp = t.new_page(width=500, height=200)
    for i, row in enumerate([["", "", "WALL ELEVATIONS", "", ""]] + table):
        for j, c in enumerate(row):
            tp.insert_textbox((100 * j + 3, 33 * i + 9, 100 * j + 97, 33 * i + 33), c, fontsize=8.5 if len(c) < 15 else 7.5, align=1)
    for i in range(7):
        tp.draw_line((0, min(199, 33 * i + 1)), (500, min(199, 33 * i + 1)), width=1)
    for j in range(6):
        tp.draw_line((min(499, 100 * j + 1), 33 if 0 < j < 5 else 0), (min(499, 100 * j + 1), 199), width=1)
    d = pymupdf.open()
    pg = d.new_page(width=1200, height=800)
    pg.insert_image((650, 100, 1150, 300), pixmap=tp.get_pixmap(dpi=250))
    pg.insert_text((60, 700), "RETAINING WALL NO. 7", fontsize=12)
    pg.insert_text((60, 400), "STA. 20+10.00", fontsize=9)
    rw = walls.read_drawing(pg, "W-7", None, True)
    r = combine(rw)
    w = r["walls"][0] if r["walls"] else {}
    face = sum((a[1] - a[3] + b[1] - b[3]) / 2 * (y - x) for a, b, x, y in zip(ROWS, ROWS[1:], (2010, 2030, 2050), (2030, 2050, 2070.5)))
    check("the same table pasted in as a picture", w.get("id") == "RW-7" and w.get("length") == 60.5 and abs(w["length"] * w["avg_ht"] - face) < 2 and w["max_ht"] == 17, w)
    check("and it says that the height includes the buried part", any("buried part" in q["subject"] for q in r["questions"]), r["questions"])

# -------------------------------------------------------------- 5. two systems to choose from
T = lambda n, *more: "\n".join([*more, "RETAINING WALL NO. 2", f"OPTION #{n}"])
a, b = walls.wall_option(T(1, "ANCHORED RETAINING WALL", "H-PILE", "TIMBER LAGGING"), ["RW-2"]), walls.wall_option(T(2, "SOIL NAIL WALL - TYPICAL SECTION", "EXIST. H-PILE AND LAGGING WALL"), ["RW-2"])
check("each option sheet names its system", a == ["RW-2", "1", "anchored soldier pile wall"] and b == ["RW-2", "2", "soil nail wall"], (a, b))
blank = {"table": [], "callouts": [], "elevations": [], "geometry": [], "notes": [], "vision": None, "profiles": [], "stations": [], "said": [], "stated": {}, "pavers": [], "paver_words": 0, "hits": 1, "label": ""}
one = {**blank, "callouts": [{"id": "RW-2", "length": (90, "x"), "avg_ht": (10, "x"), "max_ht": (12, "x")}], "option": a}
r = combine(one, {**blank, "said": [[["RW-2"], "Soil Nail", "x"]], "option": b})
check("the choice is asked, not made", r["walls"][0]["type"] is None and not r["walls"][0].get("other_system") and any(q["subject"] == "RW-2: which option" for q in r["questions"]), (r["walls"], r["questions"]))
r = combine(one)
check("one option sheet alone asks nothing", not any("which option" in q["subject"] for q in r["questions"]), r["questions"])

print("\nAll passed" if not FAILS else f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
