"""Framed walls in a basement (cellar.py), new walls set against old ones, and walls read from a scan (scanlines.py), on
drawings made here.  python tests/test_scans.py"""
import copy, io, os, sys, tempfile
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import numpy as np, pymupdf  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
import cellar, drawgen, drawlearn, drawsheets, engine, oldwalls, scanlines, store, wallsense, woodwalls  # noqa: E402

FAILS = []
P = 18.0            # 1/4 in to the foot


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def wall(x0, y0, x1, y1, thick=8.0, **k):
    w = {"o": "h", "a": x0 * P, "b": x1 * P, "c": y0 * P} if y0 == y1 else {"o": "v", "a": y0 * P, "b": y1 * P, "c": x0 * P}
    return {**w, "len_ft": abs(x1 - x0) + abs(y1 - y0), "thick_in": thick, "code": "PART-600-2S", **k}


feet = lambda ws: round(sum(w["len_ft"] for w in ws))

# ---- a walk-out basement: foundation on three sides, the fourth framed, studs along one foundation wall
BASE = [wall(5, 5, 45, 5, outside=True), wall(5, 5, 5, 30, outside=True), wall(45, 5, 45, 30, outside=True), wall(5, 30, 45, 30, 5.5, outside=True),
        wall(5.9, 6, 5.9, 29, 3.5, outside=True), wall(25, 6, 25, 30, 3.5), wall(26, 15, 44, 15, 3.5), wall(32, 6, 32, 14)]
OPEN, FULL = [0.0, 0.0, 0.0], [0.0, 1.0, 0.6]


def priced(walls, title="BASEMENT PLAN"):
    s = {"id": "1-1", "kind": "drawing", "title": title, "ppf": P, "walls": copy.deepcopy(walls), "notes": [], "framing": {"wood": 3}, "spaces": {"rooms": []}}
    woodwalls.apply({"info": {"studs": "wood"}, "sheets": [s]})
    return s


s = priced(BASE)
frame, line = [w for w in s["walls"] if w.get("frame")], [w for w in s["walls"] if w.get("lining")]
check("a thin side between foundation walls is framed and priced", feet(frame) == 40 and frame[0]["code"] in woodwalls.WALLS, frame)
check("studs along the foundation are priced, and are not outside walls", feet(line) == 23 and line[0]["code"] in woodwalls.WALLS and not line[0].get("outside"), line)
check("the foundation is not priced as studs", feet([w for w in s["walls"] if w["code"] == "EXISTING"]) == 90, [(w["len_ft"], w["code"]) for w in s["walls"]])
check("the note says so", any("40 ft of the basement's outside walls and 23 ft of walls along the foundation" in n for n in s["notes"]), s["notes"])
board = {c: sf for c, sf, _ in woodwalls.lines(s, 10)}["DRY-WOOD"]
check("the lining gets board on one side", abs(board - (2 * (24 + 18 + 8) + 23 + 40) * 10) < 1, board)
again = copy.deepcopy(s)
woodwalls.apply({"info": {"studs": "wood"}, "sheets": [again]})
check("working it out twice changes nothing", [(w["code"], w.get("outside")) for w in again["walls"]] == [(w["code"], w.get("outside")) for w in s["walls"]])
looks = [{**w, "look": OPEN if i in (0, 1, 2, 7) else FULL} for i, w in enumerate(BASE)]
looks[3]["thick_in"] = 8.0
s = priced(looks)
check("a side as thick as the foundation, filled like the partitions, is framed", feet([w for w in s["walls"] if w.get("frame")]) == 40)
check("a wall inside that is drawn like the foundation is not studs", [w["len_ft"] for w in s["walls"] if w.get("found")] == [8], s["walls"][7])
s = priced([{**w, "hand": True} if w["thick_in"] < 6.6 else w for w in looks])
check("marking the walls as new keeps the framed side", feet([w for w in s["walls"] if w.get("frame")]) == 40 and feet([w for w in s["walls"] if w.get("lining")]) == 23)
s = priced([{**w, "thick_in": 10.0} if w.get("outside") and w["thick_in"] > 5 else w for w in BASE])
check("a full basement has no framed side", not any(w.get("frame") for w in s["walls"]))
# the edge of a footing runs around the foundation, also where the foundation itself was not read
EDGE = [wall(3.6, 6, 3.6, 29, 6.0, outside=True), wall(6, 3.6, 44, 3.6, 7.0, outside=True), wall(46.4, 6, 46.4, 29, 6.0, outside=True)]
LOW = [{**w, "thick_in": 10.0} if i < 3 else w for i, w in enumerate(BASE)]
s = priced(LOW + EDGE)
check("the edge of a footing is not a wall", [w["code"] for w in s["walls"][-3:]] == ["EXISTING"] * 3, [(w["c"] / P, w["code"]) for w in s["walls"][-3:]])
check("and changes nothing about the walls inside it", [w["code"] for w in s["walls"][:-3]] == [w["code"] for w in priced(LOW)["walls"]])
LINER = wall(44.1, 6, 44.1, 29, 3.5)
s = priced([w for i, w in enumerate(LOW) if i != 2] + [LINER, wall(45.7, 6, 45.7, 29, 6.0, outside=True)])
check("nor is it where only the lining behind the foundation was read", s["walls"][-1]["code"] == "EXISTING" and s["walls"][-2]["code"] in woodwalls.WALLS, s["walls"][-2:])
s = priced(LOW + [wall(3.6, 6, 3.6, 29, 6.0, outside=True), wall(-8, 6, -8, 29, 6.0, outside=True)])
check("a thin wall with more of the house beyond it stays a wall", s["walls"][-2]["code"] in woodwalls.WALLS, s["walls"][-2:])
s = priced(BASE, "FIRST FLOOR PLAN")
check("other floors are priced as before", not any(w.get("frame") or w.get("lining") for w in s["walls"]) and feet([w for w in s["walls"] if w["code"] in woodwalls.WALLS]) == feet(BASE))

# ---- old and new side by side
OLD = [wall(0, 0, 40, 0, 12), wall(0, 0, 0, 24, 12), wall(40, 0, 40, 24, 12), wall(0, 24, 40, 24, 12)]
got = oldwalls.by_plan(copy.deepcopy(OLD) + [wall(1, 0.75, 39, 0.75, 4), wall(20, 1, 20, 23, 4)], P, OLD, P)
check("a new stud wall close along an old wall is new", feet([w for w in got if not w["stays"]]) == 60 and feet([w for w in got if w["stays"]]) == 128, [(w["len_ft"], w["stays"]) for w in got])
got = oldwalls.by_plan(copy.deepcopy(OLD) + [wall(20, 1, 20, 23, 4)], P, OLD + [wall(20, 1, 20, 23, 4)], P)
check("an old thin wall by itself stays old", all(w["stays"] for w in got))
check("keys in full sentences are read", bool(oldwalls.OLD.search("DENOTES EXISTING WALL TO REMAIN")) and bool(oldwalls.NEW.search("INDICATES A NEW WALL")) and not oldwalls.NEW.search("DENOTES EXISTING WALL"))
bay = [wall(0, 0, 10, 0, 6, stays=True), {**wall(10, 0, 14, 0, 6, stays=False), "_off": 0.1}, {"o": "x", "p": [[14 * P, 0], [17 * P, 3 * P]], "len_ft": 4.2, "thick_in": 6, "stays": False, "_off": 0.1}, {**wall(10, 0, 10, 12, 4, stays=False), "_off": 0.01}]
check("windows and the sides of a bay go with the old wall, a new partition does not", [w["stays"] for w in oldwalls._windows(copy.deepcopy(bay), P)] == [True, True, True, False])

O, S = [0.02, 0.05, 0.02], [0.98, 0.0, 0.0]
EX = [{**w, "look": O} for w in OLD]
NEWS = [{**wall(40, 5, 48, 5, 6), "look": S}, {**wall(40, 15, 48, 15, 6), "look": S}, {**wall(48, 5, 48, 8, 6), "look": S}, {**wall(48, 8, 48, 12, 6), "look": O}, {**wall(48, 12, 48, 15, 6), "look": S}]
got = oldwalls.by_fill(copy.deepcopy(EX + NEWS), EX)
check("solid black walls are new where the house as it is has open ones, with the window between them", got and [w["stays"] for w in got] == [True] * 4 + [False] * 5, got and [w["stays"] for w in got])
check("not where the old plan is drawn solid too", oldwalls.by_fill(copy.deepcopy(EX + NEWS), [{**w, "look": S} for w in OLD]) is None)
check("not without a plan of the house as it is", oldwalls.by_fill(copy.deepcopy(EX + NEWS), []) is None)
have = np.array([(18.0, 18.0, 400.0, 18.0, 8.0), (18.0, 18.0, 18.0, 300.0, 8.0)])
got = wallsense._solid(have, np.array([(400.0, 14.0, 408.0, 160.0), (100.0, 500.0, 244.0, 506.0)]), np.zeros((0, 5)), P)
check("a solid wall that meets the plan is added, a scale bar is not", len(got) == 3 and got[2][0] == 404, got)

# ---- a house drawn by Bidline, printed and scanned
m, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "sf": 1400}), drawlearn.sizes())
pdf, _ = drawsheets.pdf(m, drawlearn.habits(), {"project": "Sample house", "lines": [], "draft": True}, {})


def scanned(page, turn=0.6):
    x = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY, alpha=False)
    im = Image.frombytes("L", (x.width, x.height), x.samples).rotate(turn, resample=Image.BILINEAR, fillcolor=250).filter(ImageFilter.GaussianBlur(0.8))
    a = np.asarray(im).astype(int) - 8 + np.random.default_rng(0).normal(0, 5, (im.height, im.width)).astype(int)
    out = io.BytesIO()
    Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(out, "JPEG", quality=80)
    return out.getvalue()


doc = pymupdf.open("pdf", pdf)
plan = next(g for g in doc if "A-101" in g.get_text() and "Sheet index" not in g.get_text() and "SHEET INDEX" not in g.get_text())
true, _, ppf = wallsense.read_plan(plan.get_drawings(), plan.rect, P, words=plan.get_text("words"))
shot = pymupdf.open()
page = shot.new_page(width=plan.rect.width, height=plan.rect.height)
page.insert_image(page.rect, stream=scanned(plan))
check("a page that is one picture is taken for a scan, a drawing is not", engine._scan(page) and not engine._scan(plan))
got = scanlines.drawings(page, ppf)
level = [d for d in got if d["type"] == "s" and min(d["rect"].width, d["rect"].height) < 0.01]
check("the lines of a tilted scan come out level", len(level) > 0.6 * len(got) and len(got) > 60, (len(level), len(got)))
walls, _, _ = wallsense.read_plan(got, page.rect, ppf, words=plan.get_text("words"), scan=True)
check("about the same feet of wall as on the drawing itself", 0.85 < feet(walls) / feet(true) < 1.15, (feet(walls), feet(true)))
pale = np.asarray(Image.open(io.BytesIO(scanned(plan)))).astype(float)
pale = (246 - (246 - pale) * 0.25).clip(0, 255).astype(np.uint8)          # the same scan as a faint copy: its lines a quarter as dark
out = io.BytesIO()
Image.fromarray(pale).save(out, "PNG")
faint = pymupdf.open().new_page(width=plan.rect.width, height=plan.rect.height)
faint.insert_image(faint.rect, stream=out.getvalue())
fw, _, _ = wallsense.read_plan(scanlines.drawings(faint, ppf), faint.rect, ppf, words=plan.get_text("words"), scan=True)
check("a faint copy of the scan gives about the same feet of wall", 0.8 < feet(fw) / feet(true) < 1.2, (feet(fw), feet(true)))
check("a sheet with black on it keeps the usual cut, a faint one gets a lighter one", scanlines.cut(np.asarray(Image.open(io.BytesIO(scanned(plan))))) == 150 and 180 < scanlines.cut(pale) < 235, scanlines.cut(pale))
check("blank paper has no lines", scanlines.lines(np.full((900, 900), 245, np.uint8)) == [])
stripes = [(10.0, 100.0, 20.0 + 6 * i, 0.5) for i in range(9)]
check("deck boards go, the two at the edges stay", scanlines._boards(stripes, P) == [stripes[0], stripes[-1]])
check("the two faces of a wall are not deck boards", len(scanlines._boards([(0.0, 90.0, 10.0, 1.0), (0.0, 90.0, 18.0, 1.0), (0.0, 90.0, 60.0, 1.0)], P)) == 3)

s = {"id": "1-1", "kind": "drawing", "title": "FLOOR PLAN", "ppf": ppf, "scale": "1/4\" = 1'-0\"", "vector": False, "walls": [], "notes": [], "schedules": [], "framing": {}}
words = plan.get_text("words")
engine.read_scan(s, page, words, plan.get_text())
check("the sheet says its walls came from a scan", s.get("pictured") and engine.SCANNED in s["notes"] and feet(s["walls"]) > 0, s["notes"])
check("rooms are found on a scan", len(s["spaces"]["rooms"]) >= 3, len(s["spaces"]["rooms"]))

house = {"info": {}, "sheets": [{"id": "1-1", "framing": {}, "pictured": True, "spaces": {"rooms": [{"name": "BEDROOM"}, {"name": "BEDROOM 2"}]}}]}
check("a scanned house whose studs are not named has wood studs", woodwalls.framing(house) == "wood")
house["sheets"][0]["framing"] = {"metal": 2}
check("unless the scan names metal studs", woodwalls.framing(house) != "wood")

# ---------------------------------------------------------------- a new house in a scan, and a scan whose scale is set by hand
import geometry, oldwalls, server, store  # noqa: E402
sheet = pymupdf.open().new_page(width=600, height=400)
sheet.draw_rect(pymupdf.Rect(340, 192, 400, 202), fill=(0, 0, 0))
at = lambda t, x, y, n: (x, y, x + 9 * len(t), y + 10, t, n, 0, 0)
samples = lambda *w: oldwalls.key(oldwalls.picture(sheet), sheet.get_drawings(), list(w))["new"]
check("the word NEW out of a title is not a key", not samples(at("NEW", 300, 192, 0)) and samples(at("NEW", 300, 192, 0), at("EXISTING HOUSE", 40, 40, 1), at("WALL KEY", 300, 170, 2)))
C = server.app.test_client()
pid = C.post("/api/projects", json={"name": "Scan", "kind": "building", "location": "Ridgewood, NJ"}).get_json()["id"]
os.makedirs(os.path.dirname(store.project_path(pid, "files", "s.pdf")), exist_ok=True)
shot.save(store.project_path(pid, "files", "s.pdf"))
q = store.load_project(pid)
q["files"] = [{"name": "s.pdf", "stored": "s.pdf"}]
q["sheets"] = [{"id": "1-1", "sheet_no": "A-101", "file": "s.pdf", "page": 1, "kind": "drawing", "title": "FLOOR PLAN", "ppf": None, "scale": None, "vector": False, "walls": [], "clusters": [], "rooms": [], "notes": [], "schedules": [], "framing": {}, "rw": None}]
q["takeoff"] = []
store.save_project(q)
label = next(k for k, v in geometry.SCALE_CHOICES.items() if abs(v - ppf) < 0.01)
r = C.put(f"/api/projects/{pid}/sheets/1-1/scale", json={"scale": label})
q = store.load_project(pid)
check("setting the scale of a scan reads its walls", r.status_code == 200 and feet(q["sheets"][0]["walls"]) > 0.6 * feet(true) and q["takeoff"], (r.status_code, feet(q["sheets"][0]["walls"]), feet(true)))
print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
# ---- a sheet with one plan drawn and another pasted in as a picture (section 247)
doc = pymupdf.open()
page = doc.new_page(width=1000, height=700)
pic = io.BytesIO()
Image.new("RGB", (1000, 700), "white").save(pic, "PNG")
page.insert_image(page.rect, stream=pic.getvalue())
box = lambda x, title: [wall(x, 5, x + 15, 5), wall(x, 5, x, 20), wall(x + 15, 5, x + 15, 20), wall(x, 20, x + 15, 20), wall(x + 7, 5, x + 7, 20)]
names = ["EXISTING FIRST FLOOR PLAN", "PROPOSED FIRST FLOOR PLAN"]
heads = [{"x": 180, "y": 400, "title": names[0], "ppf": P, "rank": 2}, {"x": 700, "y": 400, "title": names[1], "ppf": P, "rank": 2}]
one = {"id": "1-1", "title": "FLOOR PLANS", "plans": names, "views": heads, "ppf": P, "scale": "", "before": [], "walls": box(4, ""), "notes": []}
real, engine.read_scan = engine.read_scan, lambda s, *a, **k: s.update(walls=box(4, "") + box(32, ""))
kept, engine.oldwalls.drawings_of = engine.oldwalls.drawings_of, lambda s, walls=None: [(n, {"first"}, "EXIST" in n, at) for n, at in ((names[0], [0]), (names[1], [5])) if len(s["walls"]) > at[0]]
s = copy.deepcopy(one)
check("the picture is read when it holds the plan that the lines do not", engine.half_picture(s, page, [], "") and s["pasted"] and len(s["walls"]) == 10, s.get("pasted"))
engine.read_scan = lambda s, *a, **k: s.update(walls=box(4, ""))
s = copy.deepcopy(one)
check("and left when it gives no more", not engine.half_picture(s, page, [], "") and "pasted" not in s and len(s["walls"]) == 5)
engine.read_scan = lambda s, *a, **k: s.update(walls=box(4, "") + box(32, ""))
bare = pymupdf.open().new_page(width=1000, height=700)
check("a sheet whose lines gave no wall is left alone: its picture can be shading", not engine.half_picture({**copy.deepcopy(one), "walls": []}, page, [], ""))
check("a sheet with no picture on it is read by its lines", not engine.half_picture(copy.deepcopy(one), bare, [], ""))
engine.read_scan, engine.oldwalls.drawings_of = real, kept

sys.exit(bool(FAILS))
