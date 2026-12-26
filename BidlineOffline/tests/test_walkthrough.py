"""What broke when an office, a house and a set of retaining walls were taken from the plans to the client files.
Run: python tests/test_walkthrough.py"""
import os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_walk_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import docintel, engine, finish, server, woodwalls  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" else ""))
    if not ok:
        FAILS.append(label)


def wall(ft, code="PART-362-2S", x=0.0, y=0.0, **more):
    return {"len_ft": ft, "code": code, "o": "h", "a": x, "b": x + ft * 9, "c": y, "thick_in": 5, **more}


def sheet(i, no, title, walls, **more):
    return {"id": f"1-{i}", "sheet_no": no, "title": title, "kind": "drawing", "file": "a.pdf", "page": i, "ppf": 9.0, "walls": walls, **more}


# ---------------------------------------------------------------- an office: which sheets are priced
p = C.post("/api/projects", json={"name": "Office", "kind": "building", "location": "Somerville, MA"}).get_json()
office = [sheet(1, "A-1", "LIFE SAFTEY PLAN", [wall(900)]), sheet(2, "A-3", "PROPOSED FLOOR PLAN", [wall(800)]),
          sheet(3, "A-4", "REFLECTED CEILING PLAN", [wall(940)]), sheet(4, "A-6", "ENLARGED BATHROOM PLANS/ELEVATIONS", [wall(850)])]
p["sheets"] = office
check("the floor plan is priced, not the ceiling, life safety or enlarged plan that shows more wall", woodwalls.floor_plans(p) == {"1-2"}, woodwalls.floor_plans(p))
two = {**p, "sheets": [sheet(1, "A-1", "FIRST FLOOR PLAN", [wall(500)]), sheet(2, "A-2", "SECOND FLOOR PLAN", [wall(400)]), sheet(3, "A-3", "SECOND FLOOR CEILING PLAN", [wall(600)])]}
check("two floors are both priced", woodwalls.floor_plans(two) == {"1-1", "1-2"}, woodwalls.floor_plans(two))
wings = {**p, "sheets": [sheet(1, "A-1", "FLOOR PLAN - AREA A", [wall(500)]), sheet(2, "A-2", "FLOOR PLAN - AREA B", [wall(400)])]}
check("a plan drawn in areas is left to the older rule", not woodwalls.floor_plans(wings))
check("so is a set that names no floor plan", not woodwalls.floor_plans({**p, "sheets": [sheet(1, "A-1", "", [wall(500)])]}))

# ---------------------------------------------------------------- an office: the kind of job, the area and the restrooms
check("enlarged bathroom elevations do not make a fit-out a new building", finish.kind_of(p) == "fitout", finish.kind_of(p))
check("outside elevations still do", finish.kind_of({**p, "sheets": office + [sheet(5, "A-7", "BUILDING ELEVATIONS", [])]}) == "building")
rooms = [{"name": n, "sf": sf, "perimeter_ft": 60} for n, sf in (("OPEN OFFICE", 5000), ("TOILET ROOM", 3000), ("CONFERENCE ROOM", 700), ("MENS ROOM", 180))]
plan = lambda code: {**p, "sheets": [sheet(2, "A-3", "PROPOSED FLOOR PLAN", [wall(200), wall(200, x=0, y=1350), wall(200, code)], spaces={"rooms": rooms})]}
page, docintel.page_text = docintel.page_text, lambda *a: "OPEN OFFICE\nTOILET ROOM\nMENS ROOM\nWOMENS ROOM\nTOILET ROOM\nTEL. ROOM"
f = finish.measured(plan("EXISTING"), "fitout")
check("the neighbors' space on a remodel's plan is not counted", abs(f["floor_sf"]["value"] - 8880 * 1.08) < 1 and "check" in f["floor_sf"]["from"], f["floor_sf"])
check("on new work a plan of mostly open rooms still uses its walls", "spread" in finish.measured({**plan("PART-362-2S"), "sheets": [{**plan("PART-362-2S")["sheets"][0], "spaces": {"rooms": rooms[2:]}}]}, "fitout")["floor_sf"]["from"])
check("restrooms are counted by their names on the plan", f["restrooms"]["value"] == 4, f["restrooms"])
check("an open floor with a restroom's name in it is not tiled as one", f["wet_sf"]["value"] == 180 + 3 * 60, f["wet_sf"])
docintel.page_text = page

# ---------------------------------------------------------------- a house with no door schedule
h = C.post("/api/projects", json={"name": "House", "kind": "building", "location": "Princeton, NJ"}).get_json()
h["sheets"] = [sheet(1, "A-1", "FIRST FLOOR PLAN", [wall(160, "WD-WALL-2X6", outside=True)], spaces={"rooms": [{"name": n, "sf": sf, "perimeter_ft": 50} for n, sf in
               (("LIVING ROOM", 320), ("KITCHEN", 200), ("BEDROOM 1", 180), ("BATH", 60), ("GARAGE", 420))]})]
h["takeoff"] = []
engine.compute(h)
D = {r["code"]: r for r in finish.lines(h, "house") if r["trade"] == "08-openings"}
check("its doors are priced", {c: r["qty"] for c, r in D.items()} == {"DOOR-RES": finish.measured(h, "house")["inside_doors"]["value"], "DOOR-RES-EXT": 2, "DOOR-GARAGE": 2} and all(r["on"] and r["total"] > 0 for r in D.values()),
      {c: (r["qty"], r["total"]) for c, r in D.items()})
h["takeoff"] = [{"code": "DOOR-RES", "qty": 7, "method": "manual", "desc": "", "unit": "EA", "id": "d", "raw_qty": 7}]
check("doors that were read are not added again", not next(r for r in finish.lines(h, "house") if r["code"] == "DOOR-RES")["on"])
h["takeoff"], h["sheets"][0]["remodel"] = [], True
on = {r["code"]: r["on"] for r in finish.lines(h, "house")}
check("on a remodel the outside and garage doors are there already", on["DOOR-RES"] and not on["DOOR-RES-EXT"] and not on["DOOR-GARAGE"])

# ---------------------------------------------------------------- walls read from the plans stay on offer
js = open(os.path.join(HERE, "..", "app", "static", "walls", "app.js"), encoding="utf-8").read()
check("a wall estimate without walls offers the ones read from the plans", 'data-act="readwalls"' in js and "a.dataset.act === 'readwalls'" in js and re.search(r"!d\.state \|\| noWalls\(\)", js))

cols = re.search(r"const WALL_COLS = (\[\[.*?\]\]);", js, re.S).group(1)
wide = sum(int(n) + 12 for n in re.findall(r"'(?:text|wtype|num|select)', (\d+)", cols))
check("the walls table on Setup has the page's full width and its columns fit a 1440 px window", 'style="grid-column:1/-1"><h2>Walls</h2>' in js and "'Agency wall'" in cols and wide <= 1050, wide)

# ---------------------------------------------------------------- section 151: a house's trade windows, and work priced two times
import tradebid, clientpack  # noqa: E402
h["takeoff"], h["sheets"][0]["remodel"] = [], False
check("a house read from plans opens its trade windows on house values, not an office's", tradebid.type_of(h) == "house", tradebid.type_of(h))
h["info"]["sub_type"] = "office"
check("a type of construction chosen by hand is kept", tradebid.type_of(h) == "office")
del h["info"]["sub_type"]
line = lambda c, t, **m: {"code": c, "qty": 1, "total": t, "desc": c, "unit": "EA", "id": c + str(len(m)), "raw_qty": 1, "method": "manual", **m}
h["takeoff"] = [line("WD-WALL-2X6", 900), line("DRY-WOOD", 500), line("PNT-WALL-RES", 300), line("GEN-SUPER", 4000)]
check("an estimate from the plans alone is not called double", finish.twice(h) is None)
h["takeoff"] += [line("WD-WALL-2X6", 1000, bim=True), line("DRY-WOOD", 400, bim=True), line("ROOF-SHINGLE", 800, bim=True)]
check("two shared kinds of work are taken as meant", finish.twice(h) is None)
h["takeoff"].append(line("PNT-WALL-RES", 350, bim=True))
check("the same work from the building model and from the plans is found, with the smaller amount of each", finish.twice(h) == {"lines": 3, "amount": 1600.0}, finish.twice(h))
engine.compute(h)
check("the client page asks to fix it before sending", any(k == "fix" and "two times" in m for k, m in clientpack.checks(h)))
fj = open(os.path.join(HERE, "..", "app", "static", "finish.js"), encoding="utf-8").read()
check("the project and takeoff pages say so", "D.twice" in fj and "counted two times" in fj)
sb = open(os.path.join(HERE, "..", "setup.bat"), encoding="utf-8").read()
check("no answer to the optional AI model question is a No", "if errorlevel 2 goto :ai_skip" in sb and "if not errorlevel 1 goto :ai_skip" in sb)

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
