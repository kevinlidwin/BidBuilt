"""From a plan to a finished estimate: Finish the estimate, the client's total, the project's state, and a retaining wall
job's pavers, soil report and scope list. Run: python tests/test_finish.py"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_finish_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import billing, checksetup, clientpack, engine, finish, server, store, walls  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" else ""))
    if not ok:
        FAILS.append(label)


def J(method, url, body=None):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != 200:
        check(f"{method} {url}", False, (r.status_code, r.get_data(as_text=True)[:200]))
    return r.get_json()


# ---------------------------------------------------------------- a house: a floor plan's rooms and a few measured lines
p = J("post", "/api/projects", {"name": "House", "kind": "building", "location": "Ridgewood, NJ", "labor": "Open shop"})
check("a new building starts with no price of its own", store.build_of("building") == "retail" and not store.estimate_total(p))
rooms = [("LIVING ROOM", 320), ("KITCHEN", 200), ("BEDROOM 1", 180), ("BEDROOM 2", 150), ("BATH", 60), ("GARAGE", 420)]
p["sheets"] = [{"id": "1-1", "sheet_no": "A-101", "title": "FIRST FLOOR PLAN", "kind": "drawing", "file": "a.pdf", "page": 1,
                "spaces": {"rooms": [{"name": n, "sf": sf, "perimeter_ft": 50} for n, sf in rooms]}, "walls": [{"len_ft": 160, "outside": True, "code": "WD-WALL-26"}]}]
p["takeoff"] = [{"code": c, "qty": q, "method": "manual", "desc": engine.assemblies()[c]["desc"], "unit": engine.assemblies()[c]["unit"], "id": c, "raw_qty": q}
                for c, q in (("DOOR-RES", 6), ("DRY-WOOD", 2400))]
engine.compute(p); store.save_project(p)
check("a plan with bedrooms is taken for a house", finish.kind_of(p) == "house")
f = finish.measured(p, "house")
check("floor area is the rooms without the garage, plus the walls", abs(f["floor_sf"]["value"] - 910 * 1.08) < 1, f["floor_sf"])
check("bedrooms, baths and the outside wall are read", (f["bedrooms"]["value"], f["baths"]["value"], f["out_lf"]["value"]) == (2, 1, 160))
q = {**p, "sheets": p["sheets"] + [{"id": "1-2", "sheet_no": "A-201", "title": "EXTERIOR ELEVATIONS", "kind": "drawing", "file": "a.pdf", "page": 2}],
     "takeoff": [{"code": "FC-SIDING", "qty": 900, "method": "geometry", "trace": [{"sid": "1-1"}, {"sid": "1-2"}]}]}
check("siding measured on the elevations does not add a floor", finish.measured(q, "house")["floors"]["value"] == 1)
lack = {x["id"] for x in finish.missing(p)}
check("the trades with no price are listed", {"07-roofing", "22-plumbing", "26-electrical"} <= lack and "09-drywall" not in lack, sorted(lack))
check("the client package says so before it is sent", any(k == "fix" and "Roofing" in t for k, t in clientpack.checks(p)))

pid, before = p["id"], p["totals"]["total"]
L = {x["code"]: x for x in J("post", f"/api/projects/{pid}/finish/preview", {})["lines"]}
check("an item already measured starts unticked", not L["DOOR-RES"]["on"] if "DOOR-RES" in L else True)
check("the rest starts ticked, with its reason", L["ROOF-SHINGLE"]["on"] and L["ROOF-SHINGLE"]["how"] and L["ROOF-SHINGLE"]["total"] > 0)
pick = lambda L, off=(): {c: {"on": x["on"] and x["trade"] not in off} for c, x in L.items()}
J("put", f"/api/projects/{pid}/finish", {"lines": pick(L)})
p = store.load_project(pid)
n, total = len(p["takeoff"]), p["totals"]["total"]
check("adding them raises the total and leaves nothing unpriced", total > before * 3 and not finish.missing(p), (before, total))
check("the measured lines stay", {"DOOR-RES", "DRY-WOOD"} <= {x["code"] for x in p["takeoff"] if x.get("trade_form") != finish.FORM})
J("put", f"/api/projects/{pid}/finish", {"lines": pick(L)})
p = store.load_project(pid)
check("adding again replaces them, it does not double them", len(p["takeoff"]) == n and abs(p["totals"]["total"] - total) < 0.01)
check("the client's total is the program's", abs(clientpack.data(p)["total"] - p["totals"]["total"]) < 0.01, (clientpack.data(p)["total"], p["totals"]["total"]))
J("put", f"/api/projects/{pid}/finish", {"lines": pick(L, ("22-plumbing",)), "left_out": ["22-plumbing"]})
p = store.load_project(pid)
check("a trade left to others is not asked for again, and the client is told", "22-plumbing" not in {x["id"] for x in finish.missing(p)} and any("Plumbing" in x and "by others" in x for x in clientpack.data(p)["exclusions"]),
      clientpack.data(p)["exclusions"])

# ---------------------------------------------------------------- the rules stay near a Department of Energy takeoff of a 2,418 SF house
big = {"floor_sf": 2418, "garage_sf": 480, "ground_sf": 1458, "out_lf": 128, "floors": 2, "rooms": 10, "room_lf": 640, "bedrooms": 3, "baths": 2, "half_baths": 1, "wet_sf": 150, "soft_sf": 800,
       "kitchens": 1, "windows": 15, "inside_doors": 12, "pitch": 5, "weeks": 32}
H = {}
for r in finish._house(big, "slab"):
    H[r[1]] = H.get(r[1], 0) + r[2]
check("a house gets one furnace and two and a half tons, not two and four", (H["HV-FURNACE"], H["HV-SPLIT"]) == (1, 2.5), (H["HV-FURNACE"], H["HV-SPLIT"]))
check("its duct is near the takeoff's 697 lb", 600 < H["HV-DUCT"] < 850, H["HV-DUCT"])
check("its slab is the 4 in house slab", H["CONC-SOG4"] == 1458 and "CONC-SOG" not in H)
check("baseboard and outlets follow the walls round the rooms", (H["WD-BASE"], H["EL-RECEP"]) == (640 - 72, 54), (H["WD-BASE"], H["EL-RECEP"]))
check("the driveway, the lawn and the pipes to the street are offered", all(H.get(c, 0) > 0 for c in ("PAVE-HMA", "TOPSOIL-SEED", "WATER-SVC", "SAN-LATERAL")))
check("a footing drain only where there is a space below ground", not H["UNDERDRAIN-6"] and {r[1]: r[2] for r in finish._house(big, "basement")}["UNDERDRAIN-6"] == 128)
tons = {"HV-RTU3": 3, "HV-RTU": 5, "HV-RTU10": 10, "HV-RTU25": 25}
bad = [t / 10 for t in range(1, 1200) if not t / 10 <= sum(tons[u] * n for u, n in finish._rooftop(t / 10).items()) < t / 10 + 5]
check("rooftop units carry the tons and never five more", not bad and finish._rooftop(5.6) == {"HV-RTU3": 2}, bad[:5])
o = {"takeoff": [{"code": "PART-362-2S", "qty": 3000}], "info": {}}
check("office paint stops at the ceiling", finish._painted(o, {"room_lf": 500, "restrooms": 1}, "fitout") == 4410 and finish._painted(o, {"room_lf": 900, "restrooms": 0}, "fitout") == 6000)
check("house paint leaves out the garage and the tile", round(finish._painted({"takeoff": [{"code": "DRY-WOOD", "qty": 8000}]}, {"garage_sf": 400, "baths": 2}, "house")) == 8000 - 720 - 160)
check("every item the rules name is in the price list", all(r[1] in engine.assemblies() for r in finish._house(big, "crawl") + finish._commercial({**big, "restrooms": 2}, True)))
check("a room whose outline was not kept still has walls", finish.measured({**p, "sheets": [{**p["sheets"][0], "spaces": {"rooms": [{"name": "OFFICE", "sf": 100}]}}]}, "fitout")["room_lf"]["value"] == 42)

import openings, woodwalls  # noqa: E402
rows = ["01 3'-0\" x 6'-8\" Insulated entry door Hall Single", "02 2'-6\" x 6'-8\" Wood door Bath / Hall Single", "03 5'-0\" x 6'-8\" Closet doors Bedroom / Closet Pair",
        "04 16'-0\" x 7'-0\" Garage door Garage None", "05 3'-0\" x 7'-0\" Aluminum entrance door Kitchen Single", "06 6'-0\" x 7'-0\" Cased opening Kitchen / Living None"]
wall = lambda a, b, c, **k: {"o": "h", "a": a, "b": b, "c": c, "len_ft": (b - a) / 10, "thick_in": 4.5, "code": "WD-WALL-2X4", **k}
def house(walls):
    return {"info": {}, "sheets": [{"id": "1-1", "sheet_no": "A-101", "title": "FIRST FLOOR PLAN", "kind": "drawing", "ppf": 10, "walls": walls, "schedules": [{"kind": "door", "entries": [{"desc": d, "material": ""} for d in rows]}]}]}
solid = house([wall(0, 400, 0, outside=True), wall(0, 400, 300, outside=True), wall(0, 400, 150)])
got = openings.from_board(solid, 9)
check("board: the closet pair and the cased opening on both sides, the garage door on one", got and abs(got[1] - (2 * 5 * 80 / 12 + 2 * 42 + 112)) < .2, got)
split = house([wall(0, 120, 0, outside=True), wall(280, 400, 0, outside=True), wall(0, 400, 300, outside=True), wall(0, 400, 150)])
check("an opening the wall reader already left out is not taken out twice", abs(openings.from_board(split, 9)[1] - (2 * 5 * 80 / 12 + 2 * 42)) < .2, openings.from_board(split, 9))
f2 = {"garage_sf": 0, "baths": 0, "inside_doors": 2, "windows": 4}
want = 2 * (2.5 + 5) * 80 / 12 + 60 + 20 + 21 + 84
check("paint: every opening comes out, the garage door does not", abs(openings.from_paint(solid, f2) - want) < .5, (openings.from_paint(solid, f2), want))
t = {**solid, "board_out": got[1], "takeoff": [{"code": "DRY-WOOD", "qty": 1000, "method": "geometry"}]}
check("what the board already left out is not taken off the paint twice", abs(finish._painted(t, f2, "house") - (1000 + got[1] - want)) < .5, finish._painted(t, f2, "house"))
check("a glass door is a patio door in a house and a storefront entrance elsewhere", (woodwalls.door({"desc": rows[4]}, True), woodwalls.door({"desc": rows[4]})) == ("DOOR-PATIO", "DOOR-ALUM"))
check("a house gets plank flooring and house paint, an office keeps its own", {"FLR-LAM", "PNT-WALL-RES"} <= set(H) and not {"FLR-LVT", "PNT-WALL"} & set(H)
      and {"FLR-LVT", "PNT-WALL"} <= {r[1] for r in finish._commercial({**big, "restrooms": 2}, True)})

rem = {**p, "finish": {}, "takeoff": [x for x in p["takeoff"] if x.get("trade_form") != finish.FORM], "sheets": [{**p["sheets"][0], "remodel": True}]}
R = {x["code"]: x["on"] for x in finish.lines(rem, "house")}
check("on a remodel the foundation, frame, roof and windows start unticked, the finishes do not", not any(R[c] for c in ("CONC-FTG", "WD-TRUSS", "ROOF-SHINGLE", "WIN-VINYL", "PAVE-HMA")) and R["PNT-CLG"] and R["PL-TUB"])
check("and they are not asked for", not {"03-concrete", "07-roofing", "08-glazing"} & {x["id"] for x in finish.missing(rem)} and finish.state(rem)["remodel"])
# ---------------------------------------------------------------- windows from the schedule reader (schedules.py)
import schedules  # noqa: E402
real = schedules.counts
win = lambda new, old: lambda q: {"window": {"new": new, "unsure": 0, "existing": old, "sheets": ["A-601"]}}
schedules.counts = win(6, 31)
check("the new windows of a schedule are used", (finish.measured(p, "house")["windows"]["value"], "A-601" in finish.measured(p, "house")["windows"]["from"]) == (6, True))
W = {x["code"]: x for x in finish.lines(rem, "house")}
check("and on a remodel they start ticked", W["WIN-VINYL"]["on"] and W["WIN-VINYL"]["qty"] == 6 and not W["ROOF-SHINGLE"]["on"])
schedules.counts = win(0, 12)
check("a schedule of old windows only buys none", finish.measured(p, "house")["windows"]["value"] == 0 and "WIN-VINYL" not in {x["code"] for x in finish.lines(rem, "house")})
schedules.counts = real
blank = {**p, "takeoff": [], "finish": {}, "sheets": [{**p["sheets"][0], "spaces": {}, "walls": []}], "info": {**p["info"], "gsf": 0}}
check("plans nothing could be measured on ask for the floor area, not for a guess at a building", finish.missing(blank) and not finish.lines(blank) and len(finish.lines(blank, typed={"floor_sf": 1500})) > 20)
check("a cased opening is not a door", engine.NO_DOOR.search("CASED OPENING") and not engine.NO_DOOR.search("FLUSH WOOD DOOR"))

# ---------------------------------------------------------------- plans that show two floors, open rooms, and buildings from the modeler
rm = lambda n, x0, y0, x1, y1: {"name": n, "sf": (x1 - x0) * (y1 - y0) / 100, "perimeter_ft": (x1 - x0 + y1 - y0) / 5, "bbox": [x0, y0, x1, y1]}
sheet = lambda rooms, walls=(), **k: {"info": {}, "takeoff": [], "id": "none", "sheets": [{"id": "1-1", "sheet_no": "A-101", "title": "FLOOR PLANS", "kind": "drawing", "ppf": 10, "spaces": {"rooms": rooms}, "walls": list(walls), **k}]}
two = sheet([rm("LIVING", 0, 0, 300, 200), rm("KITCHEN", 0, 200, 300, 300), rm("BEDROOM 1", 500, 0, 800, 200), rm("PDR", 500, 200, 560, 260)],
            [wall(0, 300, 0, outside=True), wall(500, 800, 0, outside=True)], plans=["FIRST FLOOR PLAN", "SECOND FLOOR PLAN"], plan_at=[[0, 330], [500, 330]])
f = finish.measured(two, "house")
check("two plans on one sheet are two floors, and the footprint is the first", (f["floors"]["value"], f["ground_sf"]["value"], f["out_lf"]["value"]) == (2, 972, 30), {k: f[k]["value"] for k in ("floors", "ground_sf", "out_lf")})
check("PDR is a half bath", (f["half_baths"]["value"], f["wet_sf"]["value"]) == (1, 36), f["half_baths"])
box = [wall(0, 800, 0, outside=True), wall(0, 800, 450, outside=True), {**wall(0, 450, 0, outside=True), "o": "v"}, {**wall(0, 450, 800, outside=True), "o": "v"}]
f = finish.measured(sheet([rm("MECH", 0, 0, 100, 300)], box, title="FLOOR PLAN"), "fitout")
check("one closed room of an open office does not stand for the floor", f["floor_sf"]["value"] == 3600 and "check it" in f["floor_sf"]["from"] and f["rooms"]["value"] == 20, f["floor_sf"])
f = finish.measured(sheet([rm("OFFICE", 0, 0, 790, 440)], box, title="FLOOR PLAN"), "fitout")
check("rooms that fill the plan are still used", f["floor_sf"]["value"] == round(79 * 44 * 1.08), f["floor_sf"])

import bim, geometry, planmarks  # noqa: E402
M = bim.clean(bim.start_building("office", 60, 40, 2)) if isinstance(bim.start_building("office", 60, 40, 2), dict) else bim.clean({**bim.new_model(), "els": bim.start_building("office", 60, 40, 2)})
sol = bim.solve(M, geometry=False)
F = bim.storeys(M, sol)
q = {"id": "none", "info": {}, "sheets": [], "takeoff": []}
bim.apply(q, bim.lines(M, sol), "model", F, 9)
f = finish.measured(q, finish.kind_of(q))
check("a building from the modeler gives its floors, rooms and edge", finish.kind_of(q) == "building" and f["floors"]["value"] == 2 and 4300 < f["floor_sf"]["value"] < 5200 and 190 < f["out_lf"]["value"] < 215 and f["windows"]["value"] == 9,
      (finish.kind_of(q), {k: v["value"] for k, v in f.items()}))
sp = lambda n, x0, y0, x1, y1: {"kind": "Room", "name": n, "type": n, "level": 1, "q": {"area": (x1 - x0) * (y1 - y0)}, "box": [[x0, y0, 0], [x1, y1, 9]]}
slab = lambda x1: {"kind": "Floor or slab", "name": "S", "type": "S", "level": 1, "q": {"area": x1 * 30}, "box": [[0, 0, -1], [x1, 30, 0]]}
F = bim.ref_storeys({"levels": [{"id": 1, "name": "Level 1", "elev": 0}, {"id": 2, "name": "Roof", "elev": 10}], "els": [slab(60), slab(60), sp("OFFICE", 0, 0, 30, 30), sp("MEN", 30, 0, 60, 30), sp("Service", 0, 0, 60, 30)]})
check("a topping over a slab and an area drawn over the rooms count once", len(F) == 1 and F[0]["area"] == 1800 and [r[0] for r in F[0]["rooms"]] == ["OFFICE", "MEN"], F)
door = lambda t, w=3: bim.groups({"els": [{"kind": "Door", "type": t, "level": 1, "q": {"width": w}}]})[0]["suggest"]
check("a door of two leaves is priced as two", (door("Double-Flush 1830 x 2134")[2], door("Flush", 6)[2], door("Single-Flush")[2], door("Single-Flush Dbl Acting")[2]) == (2, 2, 1, 1))
lit = {**q, "takeoff": [{"id": "x", "desc": "a", "code": "LT-DOWN", "qty": 7, "bim": "model"}, {"id": "y", "desc": "a", "code": "CURTAIN-WALL", "qty": 9000, "bim": "model"}, {"id": "z", "desc": "a", "code": "SF-ALUM", "qty": 50, "bim": "model"}]}
D = {x["code"]: x for x in finish.lines(lit, "building")}
check("seven wall lights in a model do not light the building, and curtain wall leaves no storefront to add", D["LT-TROFFER"]["on"] and "less 7" in D["LT-TROFFER"]["how"] and not D["SF-ALUM"]["on"], (D["LT-TROFFER"]["how"], D["SF-ALUM"]["on"]))
check("a long job is not a year for each 25,000 SF", 60 < finish.measured({**q, "bim_sent": {"model": {"floors": [{"name": "1", "area": 55000, "edge": 0, "rooms": []}]}}}, "building")["weeks"]["value"] < 80)
check("the area of wall faces is not the building's gross area", geometry.area_tags([(0, 0, 1, 1, "P1 wall faces gross 4,400 SF")])[1] is None and geometry.area_tags([(0, 0, 1, 1, "Gross floor area 4,400 SF")])[1] == 4400)
full = {**q, "takeoff": [{"id": c, "code": c, "desc": c, "unit": "EA", "qty": 1, "bim": "model", "total": 1} for c in ("PART-362-2S", "DOOR-WD", "CLG-ACT", "FLR-VCT", "PNT-WALL", "PL-WC", "HV-RTU3", "EL-RECEP")],
        "bim_sent": {"model": {"floors": [{"name": "1", "area": 1500, "edge": 0, "rooms": [["DINING ROOM", 800, 120], ["KITCHEN", 500, 90]]}]}}, "info": {"kind": "building"}}
full = {**J("post", "/api/projects", {"name": "F", "kind": "building", "location": "Ridgewood, NJ"}), "takeoff": full["takeoff"], "bim_sent": full["bim_sent"]}
engine.compute(full)
un = finish.unused(full) if not finish.missing(full) else finish.missing(full)
check("a job with every trade priced still says it has no supervision or permit in it", isinstance(un, dict) and un["lines"] > 3 and un["amount"] > 5000 and "Superintendent" in un["names"][0], un)
U = finish.usual_out(full)
check("what a fit-out's price leaves out is offered for the client's list", {"Fire sprinklers", "Fire alarm", "Building permit and plan review fees"} <= set(U) and not any("landscaping" in x or "ppliances" in x for x in U), U)
U = finish.usual_out({**full, "takeoff": full["takeoff"] + [{"id": c, "code": c, "desc": c, "qty": 1} for c in ("FP-HEAD", "GEN-PERMIT")]})
check("but not what the takeoff holds", not {"Fire sprinklers", "Building permit and plan review fees"} & set(U) and "Fire alarm" in U, U)
check("a retaining wall job keeps its own list", finish.usual_out({**full, "info": {"kind": "walls"}}) == [])
check("and stops once Finish the estimate was used", finish.unused({**full, "finish": {"kind": "fitout"}}) is None)
check("the marked plans say an allowance is one", "size and rooms" in planmarks.FORMS["finish"])
doc = billing._place("<h2>A</h2>" + "<p>y</p>" * 33 + "<h2>B</h2><h3>C</h3><table><tr><th>Item</th></tr><tr><td>1</td></tr></table>")
check("a heading does not stand alone at the foot of a page", len(doc) == 2 and doc[1].get_text().split()[:4] == ["B", "C", "Item", "1"], doc[1].get_text().split() if len(doc) > 1 else "")
two_ = clientpack._merged([{"desc": "Door", "unit": "EA", "qty": 2, "mat": 5, "lab": 1, "sheets": "A1"}, {"desc": "Door", "unit": "EA", "qty": 3, "mat": 5, "lab": 1, "sheets": "A2"}, {"desc": "Door", "unit": "EA", "qty": 1, "mat": 9, "lab": 1, "sheets": ""}])
check("the client sees one line for each item and price", [(x["qty"], x["sheets"]) for x in two_] == [(5, "A1, A2"), (1, "")], two_)

# ---------------------------------------------------------------- the state follows the city, and the sales tax follows the state
i = J("post", "/api/projects", {"name": "W", "kind": "walls", "location": "Naperville, IL", "state": "NJ"})
check("a city in another state sets the state and its sales tax", (i["info"]["state"], i["info"]["markup_tax"]) == ("IL", 6.25), i["info"])
k = J("put", f"/api/projects/{i['id']}/info", {"location": "Portland, OR", "state": "IL", "markup_tax": 6.25})["info"]
check("so does changing the city later", (k["state"], k["markup_tax"]) == ("OR", 0), k)
k = J("put", f"/api/projects/{i['id']}/info", {"markup_tax": 8.25})["info"]
k = J("put", f"/api/projects/{i['id']}/info", {"location": "Dallas, TX", "state": "OR", "markup_tax": 8.25})["info"]
check("a tax rate typed in stays", (k["state"], k["markup_tax"]) == ("TX", 8.25), k)
k = J("post", "/api/projects", {"name": "W", "kind": "walls", "location": "the north lot", "state": "NJ"})["info"]
check("a location without a state changes nothing", (k["state"], k["markup_tax"]) == ("NJ", 6.625))
check("a leftover state does not price an Illinois wall in New Jersey", walls.pick_location("NJ", "Naperville, IL")["state"] == "IL")

# ---------------------------------------------------------------- a wall job: pavers, soil report, what the client reads
d = pymupdf.open(os.path.join(HERE, "Lakeview_Townhomes_Site_Walls.pdf"))
q = next(r for r in (walls.read_pavers(pg.get_text()) for pg in d) if r)
check("the paver schedule is read: areas from sizes, and from the sides on the plan", [x["area"] for x in q] == [7776, 4032, 864, 3240], [x["area"] for x in q])
check("with each area's paver, pattern and use", [x["system"] for x in q] == ["Concrete pavers 60 mm"] * 2 + ["Clay brick pavers", "Permeable pavers (PICP)"] and q[0]["pattern"] == "Herringbone 90" and q[0]["use"] == "Residential driveway")
check("no pavers are read from a sheet that only mentions them", not walls.read_pavers("SEE PAVER SCHEDULE ON L-101\nP-1\nDRIVEWAY 20 FT X 20 FT"))
g = pymupdf.open(os.path.join(HERE, "Lakeview_Geotechnical_Report.pdf"))
got = [x for n, pg in enumerate(g) for x in walls.read_report(pg.get_text(), f"p.{n + 1}")]
check("the soil report's contents page and boring log key are not findings", got and not any(x["basis"] == "p.3" or x["finding"].startswith("Triangle") for x in got), len(got))
check("its design values still are", any("2,500 psf" in x["finding"] for x in got) and any("42 inches" in x["finding"] for x in got))

w = store.load_project(i["id"])
S = [("Home-office overhead and profit", "Included", "9% overhead, 8% profit"), ("Retainage, payment terms and cash need", "Included", "Peak cash need $705,973 in month 2"),
     ("SRW units, unit fill and caps", "Included", ""), ("Soldier piles furnished & set; shaft concrete", "Included", ""), ("Tree removal", "Included", ""), ("Bid bond", "Included", "Normally no premium; confirm with the surety"),
     ("Rock excavation", "Unit price", ""), ("Mass grading outside the wall zone", "By others", ""), ("Tiebacks or anchors", "Excluded", "")]
w["walls_state"] = {"bid": 691213, "overrides": [], "summary": {"systems": ["SRW / Geogrid (MSE)"], "site": {"trees": 0}, "scope": [{"item": a, "status": b, "note": c} for a, b, c in S]}}
B = billing.estimate_basis(w)
check("a wall proposal lists only this job's work, and none of our own costs", B["inclusions"] == ["SRW units, unit fill and caps", "Bid bond"], B["inclusions"])
check("work outside the total is said plainly", any("Rock excavation" in x and "not in the total" in x for x in B["assumptions"]) and B["exclusions"] == ["Mass grading outside the wall zone"], (B["assumptions"], B["exclusions"]))

# ---------------------------------------------------------------- the setup's own check of the libraries
check("the setup check finds every library here", checksetup.main() == 0)
check("the setup check starts the program itself", checksetup.program() == 0)
with tempfile.TemporaryDirectory() as t:         # a program file this Python cannot load, as Python 3.10 met before
    app = os.path.join(t, "app")
    os.mkdir(app)
    with open(os.path.join(app, "server.py"), "w") as f:
        f.write("import other\n")
    with open(os.path.join(app, "other.py"), "w") as f:
        f.write("x = (1\n")
    ok, why = checksetup.starts(app)
    check("a program that cannot load is caught, with the reason", not ok and "SyntaxError" in why, why)
    check("setup stops on it", checksetup.program(app) == 1)

# ---------------------------------------------------------------- an opened Revit building
import math  # noqa: E402
import numpy as np  # noqa: E402
lv = [{"id": 1, "name": "Level 1", "elev": 0}, {"id": 2, "name": "Level 2", "elev": 12}]
twice = [sp("OFFICE", 0, 0, 30, 30), sp("LAB", 30, 0, 60, 30)] * 2
F = bim.ref_storeys({"levels": lv, "els": [slab(60), *twice]})
check("rooms a linked file brings a second time count once", [r[0] for r in F[0]["rooms"]] == ["OFFICE", "LAB"], F)
F = bim.ref_storeys({"levels": lv, "els": [slab(60), slab(110), *twice[:2]]})
check("a floor finish larger than the building does not set its area", F[0]["area"] == 1800, F)


def block(P, z0, z1, cap):
    """The triangles of an upright solid: its outline P and the triangles of its top."""
    out = [[(*P[i], z) for i in t] for t in cap for z in (z1,)] + [[(*P[i], z0) for i in reversed(t)] for t in cap]
    for a, b in zip(P, P[1:] + P[:1]):
        out += [[(*a, z0), (*b, z0), (*b, z1)], [(*a, z0), (*b, z1), (*a, z1)]]
    return np.array(out, float)


L = [(0, 0), (60, 0), (60, 20), (20, 20), (20, 50), (0, 50)]
t = block(L, -1, 0, [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)])
check("the outside edge of an L-shaped floor", abs(bim._outline(t) - 220) < .1, bim._outline(t))
e = {**slab(60), "q": {"area": 1800}, "box": [[0, 0, -1], [60, 50, 0]], "t0": 0, "tn": len(t)}
F = bim.ref_storeys({"levels": lv, "els": [e, sp("OFFICE", 0, 0, 60, 20), sp("LAB", 0, 20, 20, 50)]}, t)
check("it is the edge the page starts from", F[0]["edge"] == 220, F[0])
floors = [{"name": n, "area": 18000, "edge": 700, "rooms": [["OFFICE", 9000, 400], ["LAB", 8000, 400]]} for n in ("1", "2", "3")]
far = {**J("post", "/api/projects", {"name": "Far", "kind": "building", "location": "Ridgewood, NJ"}), "bim_sent": {"r1": {"floors": floors}},
       "takeoff": [{"id": c, "code": c, "desc": c, "unit": engine.assemblies()[c]["unit"], "qty": n, "bim": "r1"} for c, n in (("CONC-SOG", 18000), ("CONC-ELEV", 1100), ("CONC-COL", 60), ("STL-STRUCT", 2), ("HV-GSHP", 40), ("EL-PANEL400", 9), ("FLR-PT", 25000), ("FLR-CPT", 14000))]}
engine.compute(far)
check("an opened building with floors of its own is a building, not rooms in one", finish.kind_of(far) == "building", finish.kind_of(far))
D = {x["code"]: x for x in finish.lines(far)}
check("a building that stands on concrete gets no steel frame", not any(D[c]["on"] for c in ("STL-STRUCT", "STL-DECK") if c in D) and "are concrete" in D["STL-STRUCT"]["how"], D["STL-STRUCT"])
check("its own heat pumps, panels and floors are not bought twice", not any(x["on"] for c, x in D.items() if c in ("HV-RTU", "HV-RTU3", "HV-RTU10", "HV-RTU25", "EL-PANEL") or c.startswith("FLR-")), [c for c, x in D.items() if x["on"]])
steel = {**far, "takeoff": [x for x in far["takeoff"] if x["code"] not in ("CONC-ELEV", "CONC-COL")]}
check("one with no concrete floors still does", {x["code"]: x for x in finish.lines(steel)}["STL-STRUCT"]["on"])

up = lambda n, x0, x1, top, area=None: {"kind": "Floor or slab", "name": n, "type": n, "level": None, "q": {"area": area or (x1 - x0) * 30}, "box": [[x0, 0, top - 1], [x1, 30, top]]}
F = bim.ref_storeys({"levels": [{"id": 0, "name": "Whole model", "elev": -20}], "els": [up("Slab", 0, 30, 0), up("Slab", 30, 60, -2), up("Pile cap", 0, 4, -2, 16), up("Slab", 0, 60, 12)]})
check("a file that names no levels still gives its floors", [(x["name"], x["area"]) for x in F] == [("Floor 1", 1800), ("Floor 2", 1800)] and F[0]["edge"] == 0, F)
kinds = lambda k, t: (bim.groups({"levels": lv, "els": [{"kind": k, "type": t, "name": t, "level": 1, "q": {"area": 100, "volume": 50}}]})[0]["suggest"] or [None])[0]
check("a ceiling of 600 mm squares is tile and wood finish is flooring", (kinds("Ceiling or covering", "Compound Ceiling:Gips 600 x 600"), kinds("Ceiling or covering", "GWB on metal stud"), kinds("Floor or slab", "Standard Timber-Wood Finish"), kinds("Floor or slab", "Timber joist")) == ("CLG-ACT", "CLG-GWB", "FLR-WOOD", "WD-IJOIST"))
named = lambda k, t: (bim.groups({"levels": lv, "els": [{"kind": k, "type": t, "name": t, "level": 1, "q": {"skin": 100, "length": 20}}]})[0]["suggest"] or [None])[0]
check("an older IFC file's ducts and outlets are priced by their names", (named("Duct or pipe run", "duct"), named("Fixture or outlet", "air terminal"), named("Air terminal box", "grille_1"), named("Air terminal box", "vav_4"), named("Duct or pipe run", "air pipe")) == ("HV-DUCT", "HV-DIFF", "HV-GRILLE", "HV-VAV", None))
lay = lambda t, a, tn: {"kind": "Floor or slab", "type": t, "name": t, "level": 1, "q": {"area": a}, "tn": tn, "t0": 0, "box": [[0, 0, 0], [1, 1, 1]]}
two = {"id": "r1", "name": "x", "levels": lv, "els": [lay("Concrete slab", 10000, 60), lay("Fliesen 50 x 50", 16000, 12)]}
g = {x["type"]: x for x in bim.groups(two)}
row = [x for x in bim.ref_lines(two, {x["key"]: x["suggest"] for x in g.values()}) if x["code"].startswith("FLR-")]
check("a floor finish that lost its cuts stops at the slab under it, and the line says so", g["Fliesen 50 x 50"]["q"]["area"] == 10000 and "past" not in g["Concrete slab"] and row and row[0]["qty"] == 10000 and "6,000 SF past the edge" in row[0]["basis"], (g, row))
line = lambda c, n: {"id": c, "code": c, "desc": c, "unit": engine.assemblies()[c]["unit"], "qty": n, "bim": "r1"}
block = {**far, "takeoff": far["takeoff"] + [line("CMU-4", 6000), line("CLG-GWB", 900), line("PL-LAV", 2), line("FP-HEAD", 5), line("HV-EF", 1)]}
D = {x["code"]: x for x in finish.lines(block)}
check("block partitions are painted on both faces and gypsum ceilings once", (D["PNT-CMU"]["qty"], D["PNT-CLG"]["qty"], D["PNT-CMU"]["on"]) == (12000, 900, True), (D["PNT-CMU"], D["PNT-CLG"]))
check("a gypsum board ceiling is a ceiling", "09-ceilings" not in [x["id"] for x in finish.missing(block)])
finish.apply(block, {"lines": {}})
check("what this page adds to the model's own count is not that work twice", "less 5 in your building model" in next(x["basis"] for x in block["takeoff"] if x["id"] == "FN-FP-HEAD") and finish.twice(block) is None, finish.twice(block))

home = {**J("post", "/api/projects", {"name": "Home", "kind": "building", "location": "Ridgewood, NJ"}),
        "bim_sent": {"r1": {"windows": 4, "floors": [{"name": "1", "area": 1500, "edge": 160, "rooms": [["Living", 700, 110], ["Bedroom", 400, 80], ["Bath", 60, 32]]}]}},
        "takeoff": [line(c, n) for c, n in (("PART-362-2S", 400), ("WD-WALL-2X6", 1300), ("CLG-ACT", 300), ("PL-WC-WALL", 1), ("STL-GUARD", 30), ("CURTAIN-WALL", 100))]}
D = {x["code"]: x for x in finish.lines(home)}
check("an opened house gets board inside its outside walls, painted walls, and no second toilet", finish.kind_of(home) == "house" and D["DRY-WOOD"]["qty"] == math.ceil(1500 / 1.08 - 300 + 160 * 8.5 - 100) and 1400 < D["PNT-WALL-RES"]["qty"] < 1900 and not D["PL-WC-TANK"]["on"],
      (finish.kind_of(home), D["DRY-WOOD"], D["PNT-WALL-RES"], D["PL-WC-TANK"]))

# ---------------------------------------------------------------- a warehouse or a metal shop is not an office
def started(use, w, d, n=1):
    m = bim.start_building(use, w, d, n)
    m = bim.clean(m if isinstance(m, dict) else {**bim.new_model(), "els": m})
    so = bim.solve(m, geometry=False)
    p = J("post", "/api/projects", {"name": use, "kind": "building", "location": "Ridgewood, NJ"})
    bim.apply(p, bim.lines(m, so), "model", bim.storeys(m, so), 0)
    engine.compute(p)
    return p, {x["code"]: x for x in finish.lines(p)}


p, D = started("warehouse", 300, 200)
check("a drawn warehouse is taken for one", finish.kind_of(p) == "shed", finish.kind_of(p))
check("it gets heaters and high lights, no ceiling, desks or carpet", D["HV-UH-GAS"]["qty"] == 25 and D["LT-HIGHBAY"]["on"] and D["FP-HEAD"]["on"] and not {"CLG-ACT", "FLR-CPT", "LT-TROFFER", "HV-DUCT"} & {c for c, x in D.items() if x["on"]}, [c for c, x in D.items() if x["on"]])
finish.apply(p, {"lines": {}})
check("nothing it needs is then missing", not finish.missing(p) and finish.kind_of(p) == "shed", finish.missing(p))
D = {x["code"]: x for x in finish.lines(p, typed={"office_sf": 3000})}
check("offices typed in get their own ceilings, lights and cooling", D["CLG-ACT"]["qty"] > 2000 and D["LT-TROFFER"]["qty"] == 40 and D["LT-TROFFER"]["on"] and any(c.startswith("HV-RTU") for c in D), (D["CLG-ACT"], D["LT-TROFFER"]))
p, D = started("metal", 80, 50)
check("a metal building brings its frame and roof, and a small one needs no sprinklers", finish.kind_of(p) == "shed" and not any(D[c]["on"] for c in ("STL-STRUCT", "STL-DECK", "ROOF-TPO", "CONC-FTG", "FP-HEAD", "FP-DESIGN")) and "12,000" in D["FP-HEAD"]["how"] and not {"05-metals", "07-roofing"} & {x["id"] for x in finish.missing(p)}, [c for c, x in D.items() if x["on"]])
p, D = started("office", 240, 120, 3)
check("an office of three floors gets elevators, and the stairs it has are not bought twice", (D["ELEV-HYD"]["qty"], D["ELEV-STOP"]["qty"], D["ELEV-HYD"]["on"], D["STL-STAIR"]["on"]) == (2, 2, True, False), (D["ELEV-HYD"], D["STL-STAIR"]))
p, D = started("office", 60, 40, 2)
check("one of two small floors gets none", "ELEV-HYD" not in D and finish.kind_of(p) == "building")
bare = J("post", "/api/projects", {"name": "Bare", "kind": "building", "location": "Ridgewood, NJ"})
f = finish.figures(bare, "shed", {"floor_sf": "20,000", "office_sf": 1500, "floors": 2})
check("what follows from a typed figure follows it", (f["floor_sf"]["value"], f["ground_sf"]["value"], f["out_lf"]["value"], f["rooms"]["value"]) == (20000, 10000, 420, 10) and f["floor_sf"]["from"] == "typed by you" and f["floor_sf"]["read"] == 0, f)
room = lambda *R: [{"name": n, "sf": a} for n, a in R]
check("the rooms decide where they are named", (finish._shed_rooms(room(("Shop", 4000), ("OFFICE", 600)), {}), finish._shed_rooms(room(("SALES", 2000), ("STORAGE", 900)), {}), finish._shed_rooms(room(("COFFEE SHOP", 2000)), {})) == (True, False, False))

# ---------------------------------------------------------------- nothing is late before a start date is typed
import datetime as dt  # noqa: E402
u = f"/api/projects/{J('post', '/api/projects', {'name': 'New', 'kind': 'building', 'location': 'Ridgewood, NJ'})['id']}"
p = J("put", u + "/takeoff", {"items": [{"code": "EL-PANEL", "qty": 1}, {"code": "DOOR-HM", "qty": 3}]})
late = lambda p: (p["start_guess"], p["totals"]["late_items"], sum(x["risk"] == "late" for x in p["submittals"]), sum(x["rule"] == "SCHED" for x in p["ve"]))
check("a new project has nothing late", late(p) == (True, 0, 0, 0), late(p))
p = J("put", u + "/info", {"start_date": (dt.date.today() + dt.timedelta(days=20)).isoformat()})
check("with a start date typed it has", not late(p)[0] and min(late(p)[1:]) > 0, late(p))
p = J("put", u + "/info", {"start_date": dt.date.today().isoformat()})
check("also when the date typed is today", not late(p)[0] and late(p)[1] > 0, late(p))

# ---- section 328: a drawn row home, first look to the client's price
import drawgen, drawlearn, publiccost, tradebid  # noqa: E402
q = drawgen.clean_brief({"row": "middle", "basement": True, "sf": 1700, "beds": 3, "heat": "gas"})
m, i = drawgen.build(q, drawlearn.sizes())
m = bim.clean(m)
sol = bim.solve(m, geometry=False)
F, L = bim.storeys(m, sol), bim.lines(m, sol)
codes = {r["code"] for r in L}
office = {"DOOR-WD", "DOOR-HM", "DOOR-ALUM", "PART-FURR", "CLG-GWB", "CW-PLAM", "CW-CTOP", "CONC-SOG", "CONC-STAIR"}
check("A drawn house is priced with house items", not codes & office and {"DOOR-RES", "DOOR-RES-EXT", "DOOR-BIFOLD", "DRY-WOOD", "WD-CAB", "CTOP-QUARTZ", "CONC-SOG4"} <= codes, codes & office)
g, _ = drawgen.build(drawgen.clean_brief({"use": "office", "sf": 3000, "people": 12}), drawlearn.sizes())
check("A drawn office keeps office items", {"DOOR-WD"} <= {r["code"] for r in bim.lines(g, bim.solve(g, geometry=False))} and not any(t["id"] == "W-WOOD4" for t in g["types"]))
one = next(f for f in F if f["name"] == "First floor")
W, D = i["size"]
check("The opening of a stair is floor area, not outside wall", abs(one["edge"] - 2 * (W + D)) < 4 and .97 * W * D < one["area"] <= W * D, (one["edge"], one["area"], W, D))
check("The walls shared with the next homes are known", abs(one["shared"] - 2 * D) < 3, one.get("shared"))
check("Three steps at the door need no railing", not any("Railings" in a for a, _ in bim.missing(m, L)), bim.missing(m, L))
p = store.new_project({"name": "Row", "kind": "building", "location": "Ridgewood, NJ"})
p["drawings"] = {"brief": q}
bim.apply(p, L, "model", F, 13)
engine.compute(p)
x = {l["code"]: l for l in finish.lines(p)}
check("A footing drain and foundation insulation run only where a row home meets the ground", abs(x["UNDERDRAIN-6"]["qty"] - 2 * W) < 3 and abs(x["INS-FDN"]["qty"] - 8 * W) < 12 and abs(x["WD-SILL"]["qty"] - 2 * (W + D)) < 4,
      {c: x[c]["qty"] for c in ("UNDERDRAIN-6", "INS-FDN", "WD-SILL")})
r = tradebid.board(p)
check("The trade windows offer the floor area of the model", r["gsf"] == 0 and r["gsf_read"] and abs(r["gsf_read"]["sf"] - 2 * one["area"]) < 3 and "model" in r["gsf_read"]["from"], r.get("gsf_read"))
tradebid.set_area(p, r["gsf_read"]["sf"])
check("and stop offering it once there is one", tradebid.board(p)["gsf_read"] is None)

q = drawgen.clean_brief({"use": "store", "sf": 2400})
m, i = drawgen.build(q, drawlearn.sizes())
m = bim.clean(m)
sol = bim.solve(m, geometry=False)
p = store.new_project({"name": "Shop", "kind": "building", "location": "Ridgewood, NJ"})
p["drawings"] = {"brief": q, "made": {"x": 1}}
bim.apply(p, bim.lines(m, sol), "model", bim.storeys(m, sol), 0)
engine.compute(p)
x = {l["code"]: l for l in finish.lines(p)}
check("A drawn store's copper pipe is not priced again by rule", not x["PL-DW"]["on"] and x["PL-DW"]["have"], x["PL-DW"])
check("and it gets a few data drops, not one for each desk of an office", x["DATA-DROP"]["on"] and x["DATA-DROP"]["qty"] == 6, x["DATA-DROP"])

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
sys.exit(1 if FAILS else 0)
