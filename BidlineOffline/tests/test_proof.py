"""Walls held against what else is printed on the sheet, and the warnings that come of it, on plans drawn here.  python tests/test_proof.py"""
import os, sys, tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf  # noqa: E402
import proof, surety, wallsense, woodwalls  # noqa: E402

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


def house(**k):
    """30 by 20 ft, with one wall across the middle."""
    return [wall(5, 5, 35, 5, outside=True, **k), wall(35, 5, 35, 25, outside=True, **k), wall(5, 25, 35, 25, outside=True, **k), wall(5, 5, 5, 25, outside=True, **k), wall(20, 5, 20, 25, **k)]


def sheet(no, title, walls, **k):
    return {"id": no, "sheet_no": no, "title": title, "plans": [title], "kind": "drawing", "ppf": P, "vector": True, "walls": walls, "notes": [],
            "framing": {"wood": 3, "metal": 0, "home": True, "flats": False, "clad": {}, "stays": 0, "clg": []}, **k}


def judged(*sheets, hand=False):
    p = {"info": {}, "sheets": list(sheets), "takeoff": [{"method": "geometry", "trace": [{"sid": s["id"]} for s in sheets]}]}
    woodwalls.apply(p)
    return surety.judge(p)


says = lambda q, rx: any(rx in x["what"] and x["bad"] for x in q["why"])

# a page with walls, dimensions and names on it
doc = pymupdf.open()
page = doc.new_page(width=800, height=560)


def dim(x0, x1, y, text):
    page.draw_line((x0 * P, y * P), (x1 * P, y * P))
    for x in (x0, x1):
        page.draw_line((x * P, y * P - 5), (x * P, y * P + 5))
    page.insert_text(((x0 + x1) / 2 * P - 12, y * P - 3), text, fontsize=8)


dim(5, 20, 2, "15'-0\"")
dim(20, 35, 2, "15'-0\"")
for x, t in ((10, "KITCHEN"), (25, "LIVING"), (41, "DECK")):
    page.insert_text((x * P, 15 * P), t, fontsize=9)
page.insert_text((5 * P, 28 * P), "FIRST FLOOR 600 SF", fontsize=9)
drawings, words = page.get_drawings(), page.get_text("words")
s = {"ppf": P, "walls": house()}
d = proof.dimensions(drawings, words, P)
check("Two printed dimensions are matched with their marks", sorted(round(q[4]) for q in d) == [15, 15], d)
ends = proof.dimension_ends(s, d)
check("Their ends stand at walls", len(ends) >= 3 and all(q[2] for q in ends), ends)
gone = {"ppf": P, "walls": [w for w in house() if w["o"] == "h"]}
check("An end with no wall is noticed", any(not q[2] for q in proof.dimension_ends(gone, d)))
r = proof.read(s, drawings, words)
check("Both rooms have walls round them", (r["rooms"], r["rooms_ok"]) == (2, 2), r)
check("The printed floor area is read", any(a == 600 for a, _ in r["areas"]) and 540 < r["footprint"] < 660, r)
check("A deck with no walls round it is left alone", r["open"] == [], r)
s["walls"] += [wall(35, 10, 48, 10), wall(48, 10, 48, 20), wall(35, 20, 48, 20)]
check("A deck with walls all round it is noticed", [q[0] for q in proof.read(s, drawings, words)["open"]] == ["DECK"], proof.read(s, drawings, words))

# the warnings
fine = {"ends": 10, "ends_ok": 9, "rooms": 6, "rooms_ok": 6, "open": [], "areas": [[600.0, "FIRST FLOOR 600 SF"]], "footprint": 600}
q = judged(sheet("A1", "FIRST FLOOR PLAN", house(), proof=fine))
check("A plan that agrees with its print is not doubted", q["level"] != "unsure", q)
for label, change, rx in (("Dimensions that end at nothing", {"ends_ok": 2}, "printed dimension starts or ends"), ("Rooms without walls", {"rooms_ok": 2}, "named rooms"),
                          ("A floor area that does not fit", {"areas": [[1200.0, "FIRST FLOOR 1,200 SF"]]}, "square feet for the floor"), ("Nothing printed to check with", {"ends": 1, "ends_ok": 1, "rooms": 1, "rooms_ok": 1}, "nothing on them backs up")):
    q = judged(sheet("A1", "FIRST FLOOR PLAN", house(), proof={**fine, **change}))
    check(label, q["level"] == "unsure" and says(q, rx), q)
garage = sheet("A1", "FIRST FLOOR PLAN", house(), proof={**fine, "areas": [[400.0, "FIRST FLOOR 400 SF"]]}, spaces={"rooms": [{"name": "2-CAR GARAGE"}]})
check("A printed area that leaves the garage out", not says(judged(garage), "square feet for the floor"))
eave = house() + [wall(2.5, 5, 2.5, 25, outside=True), wall(37.5, 5, 37.5, 25, outside=True)]
q = judged(sheet("A1", "FIRST FLOOR PLAN", house(), proof=fine), sheet("A2", "SECOND FLOOR PLAN", eave, proof=fine))
check("The edge of a roof beside the wall", says(q, "runs close along another wall"), q)
short = house()
short[0]["outside"] = False
q = judged(sheet("A1", "FIRST FLOOR PLAN", short, proof=fine))
check("One whole side of the house missing", says(q, "ft of outside wall was found"), q)
q = judged(sheet("A1", "FIRST FLOOR PLAN", house(), proof=fine, notes=["Check the scale: measured rooms come out at 2.36 times the areas printed in them."]))
check("Dimensions that fit clear the scale", not says(q, "scale of"), q)
q = judged(sheet("A1", "FIRST FLOOR FURNITURE PLAN", house(), proof=fine))
check("A furniture plan is a floor plan", not says(q, "does not say that it is a floor plan"), q)
flat = sheet("A1", "FIRST FLOOR PLAN", house(), spaces={"rooms": [{"name": n} for n in ("BEDROOM", "BATH", "KITCHEN")]})
flat["framing"] = {"wood": 0, "metal": 0, "home": False, "flats": True, "clad": {}, "stays": 0, "clg": []}
p = {"info": {}, "sheets": [flat], "takeoff": [{"method": "geometry", "trace": [{"sid": "A1"}]}]}
check("A home priced with metal studs", says(surety.judge(p), "looks like a home"), surety.judge(p))
old = sheet("A1", "", house())
old["plans"] = ["EXISTING FIRST FLOOR PLAN", "EXISTING SECOND FLOOR PLAN", "PROPOSED SECOND FLOOR PLAN"]
check("Plans of the house as it is beside the new one", says(judged(old), "as it is beside the new one"), judged(old))
p = {"info": {}, "sheets": [sheet("A1", "FIRST FLOOR PLAN", house())], "takeoff": []}
check("Walls found and none in the price", says(surety.judge(p), "takes none of them"), surety.judge(p))
check("Walls measured by hand are not doubted", surety.judge({**p, "takeoff": [{"method": "manual"}]}) is None)

# which sheets are counted
frame = sheet("A3", "", house() + [wall(10, 5, 10, 25), wall(28, 5, 28, 25)])
frame["plans"] = ["FIRST FLOOR FRAMING PLAN"]
p = {"info": {}, "sheets": [sheet("A1", "FIRST FLOOR PLAN", house()), frame], "takeoff": []}
woodwalls.apply(p)
check("A framing plan does not take the place of the floor plan", woodwalls.counted(p) == ["A1"], woodwalls.counted(p))
small = sheet("Z1", "FIRST FLOOR PLAN", house() + [wall(10, 5, 10, 25)], ppf=P / 2)
p = {"info": {}, "sheets": [small, sheet("A1", "FIRST FLOOR PLAN", house())], "takeoff": []}
woodwalls.apply(p)
check("A small plan for the zoning figures gives way", woodwalls.counted(p) == ["A1"], woodwalls.counted(p))
check("A line drawn twice is one wall", len(wallsense.once(house() + house(), P)) == 5)

print("\nALL PASSED" if not FAILS else f"\n{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
