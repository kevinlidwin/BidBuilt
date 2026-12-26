"""Existing walls told from new ones, and how sure Bidline says it is, on small plans drawn here.  python tests/test_oldwalls.py"""
import copy, os, sys, tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import numpy as np, pymupdf  # noqa: E402
import oldwalls, surety, woodwalls  # noqa: E402

FAILS = []
P = 18.0            # 1/4 in to the foot


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def wall(x0, y0, x1, y1, thick=6.0, **k):
    """A wall from corner to corner, in feet."""
    w = {"o": "h", "a": x0 * P, "b": x1 * P, "c": y0 * P} if y0 == y1 else {"o": "v", "a": y0 * P, "b": y1 * P, "c": x0 * P}
    return {**w, "len_ft": abs(x1 - x0) + abs(y1 - y0), "thick_in": thick, "code": "PART-600-2S", **k}


OLD = [wall(5, 5, 35, 5), wall(35, 5, 35, 25), wall(5, 25, 35, 25), wall(5, 5, 5, 25), wall(20, 5, 20, 25)]
ADDED = [wall(35, 5, 50, 5), wall(50, 5, 50, 25), wall(35, 25, 50, 25)]
ALL = [wall(5, 5, 50, 5), wall(50, 5, 50, 25), wall(5, 25, 50, 25), wall(5, 5, 5, 25), wall(35, 5, 35, 25), wall(20, 5, 20, 25)]
there = lambda ws: round(sum(w["len_ft"] for w in ws if w.get("stays")))
feet = lambda ws: round(sum(w["len_ft"] for w in ws))


def sheet(old_fill, new_fill, key=True, labels=("EXISTING WALLS TO REMAIN", "NEW CONSTRUCTION"), right=False, read=ALL, on_plan=""):
    """The plan above with its old and new walls drawn in two ways, and a key."""
    g = pymupdf.open().new_page(width=1224, height=792)
    def box(r, how):
        if how in ("hatch", "red"):
            pen = {"color": (0, 0, 0), "width": 0.5} if how == "hatch" else {"color": (0.9, 0.1, 0.1), "width": 1.6}
            x = r.x0
            while r.width > r.height and x < r.x1:
                g.draw_line((x, r.y1), (min(x + r.height, r.x1), r.y0), **pen)
                x += 3
            y = r.y0
            while r.height >= r.width and y < r.y1:
                g.draw_line((r.x0, min(y + r.width, r.y1)), (r.x1, y), **pen)
                y += 3
            g.draw_rect(r, color=(0, 0, 0), width=1)
        else:
            g.draw_rect(r, color=(0, 0, 0), fill=how, width=1)
    for ws, how in ((OLD, old_fill), (ADDED, new_fill)):
        for w in ws:
            t = w["thick_in"] / 24 * P
            box(pymupdf.Rect(w["a"], w["c"] - t, w["b"], w["c"] + t) if w["o"] == "h" else pymupdf.Rect(w["c"] - t, w["a"], w["c"] + t, w["b"]), how)
    if key:
        for i, (how, t) in enumerate(((old_fill, labels[0]), (new_fill, labels[1]))):
            y = 600 + 25 * i
            box(pymupdf.Rect(300, y, 350, y + 9) if right else pymupdf.Rect(100, y, 150, y + 9), how)
            g.insert_text((165, y + 9), t, fontsize=9)
    g.insert_text((10 * P, 10 * P), on_plan, fontsize=9)
    s = {"id": "a", "sheet_no": "A-1", "title": "PROPOSED FIRST FLOOR PLAN", "kind": "drawing", "vector": True, "ppf": P, "walls": copy.deepcopy(read), "notes": []}
    oldwalls.mark(g, s, g.get_drawings(), g.get_text("words"))
    return s


for label, args in (("white old walls, gray new ones", (None, (0.6, 0.6, 0.6))), ("gray old walls, white new ones", ((0.7, 0.7, 0.7), None)), ("hatched old walls, gray new ones", ("hatch", (0.6, 0.6, 0.6))),
                    ("white old walls, hatched new ones", (None, "hatch"))):
    s = sheet(*args)
    check(f"By the key: {label}", s.get("told") == "key" and abs(there(s["walls"]) - 120) <= 2 and feet(s["walls"]) == feet(ALL), (s.get("told"), there(s["walls"]), feet(s["walls"])))
s = sheet(None, (0.3, 0.3, 0.3), labels=("EXISTING WALL", "NEW WALL"), right=True)
check("A key with its samples to the right of the words", s.get("told") == "key" and abs(there(s["walls"]) - 120) <= 2, there(s["walls"]))
s = sheet(None, "hatch", labels=("ExistingWalls ~~~", "NewWalls ~~~"), right=True)
check("A key read from a scan, its words run together and its hatching read as signs", s.get("told") == "key" and abs(there(s["walls"]) - 120) <= 2, (s.get("told"), there(s["walls"])))
for l in (("EXISTING WALLS", "NEW WALLS"), ("WALL KEY", "NEW WALLS")):
    s = sheet(None, "red", labels=l, right=True)
    check(f"New walls hatched in red, the key names {'both' if l[0] != 'WALL KEY' else 'only them, under a heading'}", s.get("told") == "key" and abs(there(s["walls"]) - 120) <= 3, (s.get("told"), there(s["walls"]), feet(s["walls"])))
check("No key, nothing said", "told" not in sheet(None, (0.6, 0.6, 0.6), key=False))
check("A key that draws both alike settles nothing", "told" not in sheet(None, None))
check("A wall to be removed is not a wall that stays", "told" not in sheet(None, (0.6, 0.6, 0.6), labels=("EXISTING WALL TO BE REMOVED", "NEW DOOR")))

real = oldwalls.picture
oldwalls.picture = lambda page, shaded=False: real(page, shaded) if shaded else np.where(np.abs(real(page).astype(int) - 178) < 12, np.uint8(255), real(page))
s = sheet(None, (0.7, 0.7, 0.7))
oldwalls.picture = real
check("A sample with the gray of a shadow still tells new from old", s.get("told") == "key" and abs(there(s["walls"]) - 120) <= 3, (s.get("told"), there(s["walls"])))

# by the existing plan: drawn elsewhere on the paper, and at another scale
moved = [{**w, "a": (w["a"] + (300 if w["o"] == "h" else 40)) / 2, "b": (w["b"] + (300 if w["o"] == "h" else 40)) / 2, "c": (w["c"] + (40 if w["o"] == "h" else 300)) / 2} for w in OLD]
got = oldwalls.by_plan(copy.deepcopy(ALL), P, moved, P / 2)
check("By the existing plan, at another place and scale", got and abs(there(got) - 120) <= 4 and feet(got) == feet(ALL), got and there(got))
check("Two plans that do not fit settle nothing", not any(w["stays"] for w in oldwalls.by_plan(copy.deepcopy(ALL), P, [wall(5, 5 + 3 * i, 9, 5 + 3 * i) for i in range(6)], P) or []) )


# by a note on the sheet, with no key
def noted(text, old_fill, new_fill, second=False, read=ALL, on_plan=""):
    """Two floors: the note stands on the first of them only."""
    a, b = (sheet(old_fill, new_fill, key=False, read=read, on_plan=on_plan) for _ in range(2))
    words = [(0, 0, 9, 9, w, 0, 0, i) for i, w in enumerate(text.split())]
    a["said"] = oldwalls.said(words)
    b = {**b, "id": "b", "sheet_no": "A-2", "title": "PROPOSED SECOND FLOOR PLAN"}
    oldwalls.settle({"info": {}, "sheets": [a, b]})
    return b if second else a


for text, fills in (("NEW WALLS SHOWN HATCHED: 2x4 FRAMING", (None, "hatch")), ("HATCHED WALLS INDICATE NEW CONSTRUCTION", (None, "hatch")), ("EXISTING WALLS TO REMAIN ARE SHADED", ((0.6, 0.6, 0.6), None)),
                    ("NEW 2 x 6 WALLS SHOWN SHADED IN GRAY", (None, (0.7, 0.7, 0.7)))):
    for second in (False, True):
        s = noted(text, *fills, second)
        check(f"By a note, {'the other floor' if second else 'the same sheet'}: {text}", s.get("told") == "note" and abs(there(s["walls"]) - 120) <= 3 and feet(s["walls"]) == feet(ALL), (s.get("told"), there(s["walls"])))
for text in ("HATCH AREA INDICATES NEW INFILL WALL", "NEW WALLS TO MATCH EXISTING", "EXISTING WALLS SHOWN SHADED IN GRAY NEW 2 x 6 WALLS SHOWN SHADED IN BLUE", "NEW WOOD FRAMING WITH SOLID BLOCKING", "PAINT NEW WALLS GRAY"):
    check(f"Not such a note: {text}", "told" not in noted(text, None, "hatch"), oldwalls.said([(0, 0, 0, 0, w) for w in text.split()]))
check("A note on plans where all walls are drawn alike settles nothing", "told" not in noted("NEW WALLS SHOWN HATCHED", None, None))


# a new wall that was not read, seen by its hatching
MISSED = [w for w in ALL if w["c"] != 50 * P]
for what, s in (("the key", sheet(None, "hatch", read=MISSED)), ("a note", noted("NEW WALLS SHOWN HATCHED", None, "hatch", read=MISSED)), ("a note on the other floor", noted("NEW WALLS SHOWN HATCHED", None, "hatch", True, MISSED)),
                ("a note, with the words existing wall on the plan", noted("NEW WALLS SHOWN HATCHED", None, "hatch", True, MISSED, "EXISTING WALL"))):
    new = [w for w in s["walls"] if not w.get("stays")]
    check(f"A hatched wall that was not read is added by {what}", abs(feet(new) - 50) <= 3 and any(w["o"] == "v" and abs(w["c"] - 50 * P) < 4 for w in new), [(w["o"], round(w["c"] / P, 1), w["len_ft"]) for w in new])
s = sheet(None, "hatch", key=False, read=MISSED)
check("Without a key or a note nothing is added", feet(s["walls"]) == feet(MISSED), feet(s["walls"]))


def project(*sheets, **info):
    return {"info": {"wall_height": 9, **info}, "sheets": [{"kind": "drawing", "vector": True, "ppf": P, "notes": [], "schedules": [], "clusters": [], **s} for s in sheets], "takeoff": [{"method": "geometry", "trace": []}]}


WORDS = {"wood": 3, "metal": 0, "clg": [9, 9, 9], "clad": {"WD-SIDING": 2}}
out = lambda ws: [{**w, "outside": not (w["o"] == "v" and w["c"] in (20 * P, 35 * P))} for w in copy.deepcopy(ws)]
plan = lambda i, title, ws, **k: {"id": i, "sheet_no": i, "title": title, "walls": out(ws), "framing": WORDS, **k}

p = project(plan("A1", "EXISTING FIRST FLOOR PLAN", OLD), plan("A2", "PROPOSED FIRST FLOOR PLAN", ALL))
woodwalls.apply(p)
new = p["sheets"][1]
check("The existing plan on another sheet", new["told"] == "plan" and abs(there(new["walls"]) - 120) <= 4 and round(sum(w["len_ft"] for w in new["walls"] if w["code"] in woodwalls.WALLS)) == feet(ALL) - there(new["walls"]), new.get("told"))
check("The sheet says what was left out", any(n.startswith(oldwalls.NOTE) for n in new["notes"]))
p["info"]["price_existing"] = True
woodwalls.apply(p)
check("Existing walls are priced when you ask for it", round(sum(w["len_ft"] for w in new["walls"] if w["code"] in woodwalls.WALLS)) == feet(ALL))
gray = [dict(w, gray=w in OLD) for w in OLD + ADDED]
p = project(plan("A1", "FIRST FLOOR PLAN, KITCHEN ADDITION", gray))
woodwalls.apply(p)
check("Gray walls in a remodel are there already", there(p["sheets"][0]["walls"]) == 120)
p = project(plan("A1", "FIRST FLOOR PLAN", gray))
woodwalls.apply(p)
check("Gray walls in a new house are walls to build", there(p["sheets"][0]["walls"]) == 0)

# old walls open and in gray, new ones filled in: a wall in a black pen can be part of each (section 247)
run = lambda i, y, n, gray, ink: {"o": "h", "a": 0.0, "b": n * P, "c": y * P, "p": 90, "len_ft": n, "thick_in": 5.5, "code": "PART-600-2S", "stays": gray, "gray": gray, "ink": ink}
s = {"ppf": P, "told": "pen", "walls": [run(0, 0, 40, True, [0.0] * 40), run(1, 10, 30, False, [1.0] * 18 + [0.0] * 12), run(2, 20, 20, False, [1.0] * 20)]}
oldwalls.by_pen_and_fill(s)
check("The filled part of a wall is new and its open part is there", s["told"] == "gray" and there(s["walls"]) == 52 and feet(s["walls"]) == 90, [(w["a"] / P, w["b"] / P, w["stays"]) for w in s["walls"]])
s = {"ppf": P, "told": "pen", "walls": [run(0, 0, 40, True, [0.0] * 40), run(1, 10, 30, False, [0.0] * 30), run(2, 20, 20, False, [1.0] * 4 + [0.0] * 16)]}
oldwalls.by_pen_and_fill(s)
check("Not where hardly any wall is filled", s["told"] == "pen" and there(s["walls"]) == 40)
s = {"ppf": P, "told": "pen", "walls": [run(0, 0, 40, True, [1.0] * 40), run(1, 10, 30, False, [1.0] * 18 + [0.0] * 12), run(2, 20, 20, False, [1.0] * 20)]}
oldwalls.by_pen_and_fill(s)
check("Nor where the old walls are filled too", s["told"] == "pen" and there(s["walls"]) == 40)

# how sure
level = lambda p: (woodwalls.apply(p), surety.judge(p))[1]
says = lambda q, rx: any(rx in x["what"] and x["bad"] for x in q["why"])
q = level(project(plan("A1", "FIRST FLOOR PLAN", ALL)))
check("A closed plan with its floor named is not doubted", q["level"] != "unsure", q)
q = level(project(plan("A1", "FIRST FLOOR PLAN", ALL), {**plan("A2", "SECOND FLOOR PLAN", []), "ppf": None}))
check("A floor that was not measured", q["level"] == "unsure" and says(q, "second floor plan"), q)
check("A named sheet is asked for", level(project(plan("C1", "GRADING", ALL)))["level"] == "unsure")
half = project({**plan("A1", "FIRST FLOOR PLAN", ALL)})
for w in half["sheets"][0]["walls"][:3]:
    w["outside"] = False
q = level(half)
check("An outline with most of it missing", says(q, "ft of outside wall was found"), q)
q = level(project(plan("A2", "PROPOSED FIRST FLOOR PLAN, ADDITION", ALL)))
check("A remodel with no way to tell old from new", says(q, "cannot tell"), q)
check("Nothing to say without walls from plans", surety.judge({"info": {}, "sheets": [], "takeoff": []}) is None)
q = surety.judge({"info": {}, "sheets": [{"id": "1", "sheet_no": "A1", "title": "FIRST FLOOR PLAN", "kind": "drawing", "ppf": None, "vector": False, "walls": []}], "takeoff": []})
check("Drawings that gave no walls at all", bool(q) and q["level"] == "unsure" and says(q, "scans or photos") and says(q, "No scale"), q)
q = level(project(plan("A2", "SECOND FLOOR PLAN", ALL)))
check("An upper floor with no first floor", q["level"] == "unsure" and says(q, "no first floor plan"), q)

# which sheet is which
sheet = lambda t, *plans: {"title": t, "plans": list(plans)}
check("A demolition plan with new work in its title block", woodwalls.was(sheet("ENLARGE OPENING FOR NEW WINDOW", "SECOND FLOOR DEMOLITION PLAN")))
check("A proposed plan beside the existing one", not woodwalls.was(sheet("", "EXISTING FIRST FLOOR PLAN", "PROPOSED FIRST FLOOR PLAN")))
check("The top floor and a short basement", woodwalls.stories(sheet("PROPOSED TOP FLOOR PLAN")) == {"attic"} and woodwalls.stories(sheet("Finished Bsmt. PLAN")) == {"basement"})

# reading the page
import numpy as np, wallsense
words = [(100, 300, 330, 318, "SECTION", 1, 0, 0), (340, 300, 400, 318, "A", 1, 0, 1), (560, 321, 600, 330, "Scale:", 2, 0, 0), (603, 321, 625, 330, "1/4\"", 2, 0, 1), (628, 321, 634, 330, "=", 2, 0, 2), (637, 321, 660, 330, "1'-0\"", 2, 0, 3)]
v = wallsense.views(words)
check("A title at the left end of its rule and the scale at the right end", len(v) == 1 and v[0]["title"] == "SECTION A" and v[0]["rank"] == 0 and v[0].get("end"), v)
check("What stands past the end of the rule is not under that title", wallsense.view_of(v + [{"x": 800, "y": 900, "title": "PLAN", "ppf": 18, "rank": 2}], np.array([200., 900.]), np.array([200., 200.])).tolist() == [0, 1])
hatch = [(40 + 40 * k, 0, 140 + 40 * k, 100, 6) for k in range(4)]
wing = [(500, 0, 600, 100, 6), (600, 100, 500, 200, 6), (500, 200, 400, 100, 6), (400, 100, 500, 0, 6)]
check("Hatching is not walls, and a wing at an angle is", wallsense._hatched(np.array(hatch + wing, float), 18).tolist() == [True] * 4 + [False] * 4, wallsense._hatched(np.array(hatch + wing, float), 18).tolist())

# ---- section 261: shadows, wall heights by the floor levels, brick at the base, thick outside walls, the lot
import scanlines
def shaded(both=False, fill=None):
    """Four walls of a house as black lines, each with a gray shadow along one side, or filled in with gray."""
    a = np.full((1500, 2000), 255, np.uint8)
    for x0, y0, x1, y1 in ((300, 300, 1500, 318), (300, 1100, 1518, 1118), (300, 300, 318, 1118), (1500, 300, 1518, 1118)):
        if fill is None:
            a[y0 + 20:y1 + 20, x0 + 20:x1 + 20] = 140
    for x0, y0, x1, y1 in ((300, 300, 1500, 318), (300, 1100, 1518, 1118), (300, 300, 318, 1118), (1500, 300, 1518, 1118)):
        a[y0:y1, x0:x1] = fill or 255
        for r in (np.s_[y0:y0 + 3, x0:x1], np.s_[y1 - 3:y1, x0:x1], np.s_[y0:y1, x0:x0 + 3], np.s_[y0:y1, x1 - 3:x1]):
            a[r] = 0
    return a
got = scanlines.shadows(shaded())
check("Shadows beside the walls are found", got is not None and got[330, 700] and not got[309, 700] and not got[700, 900], got is None)
check("Walls filled in with gray are not shadows", scanlines.shadows(shaded(fill=140)) is None)
check("A plan with no gray on it has none", scanlines.shadows(np.where(shaded() == 140, np.uint8(255), shaded())) is None)

check("Floor levels on an elevation", woodwalls.levels("ROOF RIDGE 30'-4\" THIRD FLOOR 21'-6 1/2\" SECOND FLOOR EL. 12'-0\" FIRST FLOOR 2'-6\"") == [[1, 2.5], [2, 12.0], [3, 21.542]], woodwalls.levels("THIRD FLOOR 21'-6 1/2\""))
check("Two heights for one floor say nothing of it", woodwalls.levels("FIRST FLOOR 2'-6\" SECOND FLOOR 12'-0\" SECOND FLOOR 13'-0\"") == [[1, 2.5]])
up = lambda title, *at: {"id": title, "title": title, "kind": "drawing", "framing": {"levels": [list(q) for q in at]}}
high = lambda *s: woodwalls.storey({"info": {}, "sheets": list(s)})
check("The walls are the height from floor to floor less a foot", high(up("FRONT ELEVATION", (1, 2.5), (2, 12.0), (3, 21.5))) == 8.5, high(up("FRONT ELEVATION", (1, 2.5), (2, 12.0), (3, 21.5))))
check("Levels on a floor plan, or too far apart, are not used", high(up("FIRST FLOOR PLAN", (1, 0), (2, 9.5))) is None and high(up("SECTION A", (1, 0), (2, 24))) is None)
check("Brick at the base of a wall is not its cladding", not woodwalls.cladding_of("BRICK VENEER AT BASE. BRICK VENEER @ NEW FOUNDATION").get("BRICK-VEN") and woodwalls.cladding_of("BRICK VENEER ON ALL WALLS").get("BRICK-VEN"), woodwalls.cladding_of("BRICK VENEER AT BASE"))

out = lambda ft, t, o=True: wall(0, 0, ft, 0, t, outside=o)
check("The usual thickness of the outside walls", woodwalls.outer([out(40, 10.1), out(30, 10.3), out(4, 12.5)], 4) == 10.1)
check("None when they differ, or the rooms have no names", woodwalls.outer([out(40, 9), out(30, 12)], 4) is None and woodwalls.outer([out(70, 10)], 1) is None)
line = lambda y, n, *ws: [(100 + 60 * k, y, 150 + 60 * k, y + 20, t, n, 0, k) for k, t in enumerate(ws)]
small = [w for k in range(12) for w in [(400, 300 + 14 * k, 430, 308 + 14 * k, "stone", 20 + k, 0, 0)]]
check("The last line of a note on the old building is not the title of a floor", not wallsense.views(line(100, 1, "TO", "BE", "DEMOLISHED") + line(122, 2, "GROUND", "LEVEL") + small) and [v["title"] for v in wallsense.views(line(122, 2, "GROUND", "LEVEL") + small)] == ["GROUND LEVEL"])
check("A picture of a floor in depth is no plan", [(v["title"], v["rank"]) for v in wallsense.views(line(122, 2, "2ND", "FLOOR", "AXON") + small)] == [("2ND FLOOR AXON", 0)], wallsense.views(line(122, 2, "2ND", "FLOOR", "AXON") + small))
check("A building of two units is a house, and the suite of the architect is no shop", woodwalls.words_of("INTO 2-UNIT BUILDING")["home"] and woodwalls.house_words("259 ELM STREET, SUITE 301")["shop"] == 0 and woodwalls.house_words("TENANT SUITE B")["shop"] == 2)
rooms = [{"name": n} for n in ("BEDROOM 1", "BEDROOM 2", "BATH", "KITCHEN")]
scan = {"id": "1", "title": "FIRST FLOOR PLAN", "kind": "drawing", "framing": {}, "spaces": {"rooms": rooms}, "text_method": "ocr"}
check("Named rooms of a home on a sheet whose lettering was read from its picture mean wood studs", woodwalls.framing({"info": {}, "sheets": [scan]}) == "wood" and woodwalls.framing({"info": {}, "sheets": [{**scan, "text_method": "pdf"}]}) == "metal")
print("old walls:", "all checks pass" if not FAILS else f"{len(FAILS)} failed: {FAILS}")
sys.exit(bool(FAILS))
