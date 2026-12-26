"""Which sheets a house is priced from (woodwalls.counted, stories) and when a set that calls itself a house gets wood studs."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())

import woodwalls

FAILS = []


def check(what, ok, got=None):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


sheet = lambda i, title, ft, n=12, **k: {"id": i, "title": title, "kind": "drawing", "ppf": 18.0, "walls": [{"code": "WD-WALL-2X4", "len_ft": ft / n, "o": "h", "a": 0, "b": 18.0 * ft / n, "c": 40.0 * j, "thick_in": 4.5} for j in range(n)], **k}
pick = lambda *q: woodwalls.counted({"info": {"studs": "wood"}, "sheets": list(q)})
floors = lambda title, *plans: woodwalls.stories({"title": title, "plans": list(plans)})

# a street named for a number is an address
check("Third Street in the title block is no third floor", floors("Third Street Cambridge Plans", "NEW FIRST FLOOR PLAN", "EXISTING BASEMENT FLOOR PLAN") == {"first", "basement"}, floors("Third Street Cambridge Plans", "NEW FIRST FLOOR PLAN", "EXISTING BASEMENT FLOOR PLAN"))
check("nor when the title block comes out of order", floors("Street Cambridge Third", "THIRD FLOOR PLAN", "SECOND FLOOR PLAN") == {"second", "third"} and floors("Street Cambridge Third", "SECOND FLOOR PLAN") == {"second"}, floors("Street Cambridge Third", "SECOND FLOOR PLAN"))
check("First Ave and 2nd St. are streets too", floors("12 FIRST AVE", "BASEMENT PLAN") == {"basement"} and floors("40 2ND ST. RENOVATION PLANS", "ATTIC PLAN") == {"attic"})
check("a floor keeps its name", floors("THIRD FLOOR PLAN") == {"third"} and floors("FIRST FLOOR PLAN", "FIRST FLOOR PLAN") == {"first"} and floors("PROPOSED PLANS", "1ST FLOOR", "2ND FLOOR") == {"first", "second"} and floors("FIRST STORY PLAN") == {"first"})
check("a title block that names the floors is still asked", floors("FIRST AND SECOND FLOOR PLANS", "UNIT A") >= {"first", "second"})
got = pick(sheet("a", "Third Street", 600, plans=["NEW FIRST FLOOR PLAN", "EXISTING BASEMENT FLOOR PLAN"]), sheet("b", "Street Cambridge Third", 500, plans=["THIRD FLOOR PLAN", "SECOND FLOOR PLAN"]))
check("so the upper floors of a house on Third Street are priced", sorted(got) == ["a", "b"], got)

# small plans shaded to add up areas
got = pick(sheet("z", "AREA ANALYSIS PLANS", 780, plans=["1ST FLOOR", "2ND FLOOR", "ATTIC LEVEL"], ppf=7.2), sheet("a", "FIRST FLOOR - UNIT 1", 215, plans=["1ST FLOOR"], ppf=13.5),
           sheet("b", "SECOND FLOOR - UNIT 2", 348, plans=["2ND FLOOR"], ppf=13.5), sheet("c", "ATTIC LEVEL - UNIT 2", 254, plans=["ATTIC LEVEL"], ppf=13.5))
check("an area analysis sheet gives way to the floor plans", "z" not in got and {"a", "b", "c"} <= set(got), got)
check("alone it is still priced", pick(sheet("z", "AREA ANALYSIS PLANS", 780, plans=["1ST FLOOR", "2ND FLOOR"])) == ["z"])

# a sheet of electrical plans with one other drawing on it
elec = sheet("e", "", 980, plans=["PROPOSED THIRD FLOOR ELEC/MECH", "PROPOSED THIRD FLOOR ELEC/MECH", "PROPOSED SECOND FLOOR ELEC/MECH", "PROPOSED THIRD FLOOR WALL TYPES"])
got = pick(elec, sheet("a", "SECTION A-A", 360, plans=["PROPOSED THIRD FLOOR"]))
check("ELEC/MECH plans give way to the floor plan", got == ["a"], got)
check("ELEC and MECH are trades", bool(woodwalls.TRADE.search("THIRD FLOOR ELEC/MECH") and woodwalls.TRADE.search("MECH. PLAN")) and not woodwalls.TRADE.search("SELECT FLOOR PLAN"))
got = pick(sheet("m", "PLANS", 500, plans=["FIRST FLOOR PLAN", "FIRST FLOOR ELECTRICAL PLAN"]), sheet("x", "ROOF PLAN", 100))
check("half floor plans, half trade plans is a floor plan sheet", "m" in got, got)

# pictures of the house and plans of the lot
got = pick(sheet("v", "3D VIEWS", 740), sheet("a", "PROPOSED BASEMENT", 330))
check("a sheet of 3D views gives way to a floor", got == ["a"], got)
check("a floor plan view is still a floor plan", not woodwalls.no_floor({"title": "FIRST FLOOR PLAN VIEW"}) and woodwalls.no_floor({"title": "3D VIEWS"}) and woodwalls.no_floor({"title": "PERSPECTIVES"}))
check("a setback and open space plan shows the lot", woodwalls.land({"title": "SETBACK AND USABLE OPEN SPACE PLAN"}) and pick(sheet("s", "SETBACK AND USABLE OPEN SPACE PLAN", 144)) == [])
check("a floor plan with setbacks on it is still a floor", not woodwalls.land({"title": "FIRST FLOOR PLAN AND SETBACKS"}))

# an enlarged part of a plan, and sheet numbers that look like an engineer's
whole = sheet("w", "PROPOSED BASEMENT AND 1ST FLOOR PLANS", 830, plans=["PROPOSED BASEMENT PLAN", "PROPOSED 1ST FLOOR PLAN"], ppf=9.0)
got = pick(whole, sheet("d", "", 60, plans=["PROPOSED 1ST FLOOR PLAN"], ppf=18.0), sheet("u", "PROPOSED 2ND AND 3RD FLOOR PLANS", 850, plans=["PROPOSED 2ND FLOOR PLAN", "PROPOSED 3RD FLOOR PLAN"], ppf=9.0))
check("an enlarged corner of the first floor does not push out the whole floor", "w" in got and "u" in got, got)
got = pick(sheet("z", "FLOOR PLANS", 700, plans=["FIRST FLOOR", "SECOND FLOOR", "THIRD FLOOR"], ppf=6.75), sheet("a", "FIRST FLOOR PLAN", 300, ppf=13.5), sheet("b", "SECOND FLOOR PLAN", 280, ppf=13.5), sheet("c", "THIRD FLOOR PLAN", 150, ppf=13.5))
check("small plans of every floor still give way to the full-size ones", sorted(got) == ["a", "b", "c"], got)
got = pick(sheet("z", "ZONING - PROPOSED GFA", 700, plans=["PROPOSED FIRST FLOOR", "PROPOSED SECOND FLOOR"], ppf=6.75), sheet("b", "PROPOSED SECOND FLOOR", 360, ppf=13.5, sheet_no="E02"))
check("a floor plan whose number was read as E02 is still a floor plan", got[0] == "b", got)
got = pick(sheet("e", "FIRST FLOOR PLAN", 400, sheet_no="E1"), sheet("a", "FIRST FLOOR PLAN", 380, sheet_no="A1"))
check("of two sheets titled alike the architect's is taken", got == ["a"], got)
got = pick(sheet("e", "LIGHTING", 400, sheet_no="E1"), sheet("a", "FIRST FLOOR PLAN", 380, sheet_no="A1"))
check("an engineer's sheet that names no floor is still set back", got == ["a"], got)

# existing conditions by sheet number, and a plan beside its demolition plan
check("a sheet numbered EX0.1 or EC-2 holds the existing conditions", woodwalls.was({"title": "", "sheet_no": "EX0.1"}) and woodwalls.was({"title": "", "plans": ["SECOND FLOOR PLAN"], "sheet_no": "EC-2"}))
check("unless it says proposed, and E-1 is no such number", not woodwalls.was({"title": "PROPOSED FIRST FLOOR PLAN", "sheet_no": "EX-1"}) and not woodwalls.was({"title": "FIRST FLOOR PLAN", "sheet_no": "E-1"}))
got = pick(sheet("x", "", 1470, sheet_no="EX0.1"), sheet("a", "", 340, sheet_no="A0.3"))
check("so the architect's sheet is priced, not the existing conditions", got == ["a"], got)
check("a floor plan with its demolition plan beside it is the new floor", not woodwalls.was({"title": "FLOOR PLANS 2", "plans": ["1ST. FLOOR DEMO PLAN", "1ST. FLOOR PLAN"]}))
check("a sheet of existing and demolition plans is still what was there", woodwalls.was({"title": "EXISTING PLANS", "plans": ["FIRST FLOOR PLAN", "FIRST FLOOR DEMO PLAN"]}) and woodwalls.was({"title": "", "plans": ["EXISTING FIRST FLOOR PLAN", "DEMOLITION PLAN"]}))
nocode = sheet("e", "EXISTING & PROPOSED LEFT", 60)
for w in nocode["walls"]:
    w["code"] = None
check("lines with no item on them make no sheet a floor", woodwalls.counted({"info": {}, "sheets": [nocode]}) == [], woodwalls.counted({"info": {}, "sheets": [nocode]}))

# studs
kind = lambda **k: woodwalls.framing({"sheets": [{"framing": {"wood": 0, "metal": 0, **k}}]})
check("a set that calls itself a residence is wood, with no rooms read", kind(home=True) == "wood")
rooms = {"spaces": {"rooms": [{"name": n} for n in ("BEDROOM 1", "BEDROOM 2", "KITCHEN")]}}
check("one metal stud in a list of abbreviations does not change that when the rooms of a home are named", woodwalls.framing({"sheets": [{"framing": {"wood": 0, "metal": 1, "home": True}, **rooms}]}) == "wood")
check("without rooms it stays a question", kind(home=True, metal=1) != "wood")
check("metal studs named twice do", kind(home=True, metal=2) != "wood")
check("an apartment building is not taken for a house", kind(home=True, flats=True) != "wood")
check("nothing said is metal as before", kind() == "metal")

# ---- a set that reads as a house (section 195)
HOUSE = "THIRD FLOOR PLAN  NEW SHED DORMER  EXISTING GABLE ROOF  BEDROOM  BEDROOM  ATTIC  PORCH  TWO-FAMILY DWELLING  KITCHEN"
h = woodwalls.house_words(HOUSE)
check("the words of a house are counted by kind", h["homey"].get("BEDROOM") == 2 and len(h["homey"]) >= 6 and h["shop"] == 0, h)
check("no stud named and the lettering of a house: wood", kind(**h) == "wood")
check("the same lettering with a metal stud named stays as it was", kind(**h, metal=3) == "metal")
check("a few house words are not enough", kind(**woodwalls.house_words("KITCHEN  KITCHEN  LIVING ROOM  PORCH")) == "metal")
check("flats over shops keep the old answer", kind(**woodwalls.house_words(HOUSE + " RETAIL TENANT ELEVATOR LOBBY CORRIDOR COMMERCIAL SUITE OFFICE")) == "metal")
check("a sheet read before this section has no such count and changes nothing", woodwalls.framing({"sheets": [{"framing": {"wood": 0, "metal": 0}}, {"framing": {}}]}) == "metal")
check("words_of carries the count for new reads", "homey" in woodwalls.words_of(HOUSE) and "shop" in woodwalls.words_of(HOUSE))

# ---- one drawing, two floor names (section 197)
W1 = [{"len_ft": 60, "code": "WD-WALL-2X4"}]
P = {"info": {"studs": "wood"}, "sheets": [
    {"id": "1-8", "sheet_no": "A1.01", "title": "FIRST FLOOR PLAN", "plans": ["FIRST FLOOR PLAN"], "ppf": 18, "walls": W1},
    {"id": "1-9", "sheet_no": "A1.02", "title": "SECOND FLOOR PLAN", "plans": ["FIRST FLOOR PLAN"], "ppf": 18, "walls": W1 * 2}]}
check("a second floor sheet whose drawing is titled first floor by mistake does not push out the first floor", sorted(woodwalls.counted(P)) == ["1-8", "1-9"], woodwalls.counted(P))
P["sheets"][0]["title"] = P["sheets"][0]["plans"][0] = "THIRD FLOOR PLAN"
check("with no other sheet to say which name is wrong, both floors stay with the sheet", sorted(woodwalls.counted(P)) == ["1-8", "1-9"], woodwalls.counted(P))
P["sheets"][1]["plans"] = ["FIRST FLOOR PLAN", "SECOND FLOOR PLAN"]
P["sheets"][0]["title"] = P["sheets"][0]["plans"][0] = "FIRST FLOOR PLAN"
check("a sheet that really draws two floors still stands for both", woodwalls.counted(P) == ["1-9"], woodwalls.counted(P))

# ---- a sheet number read short is no older issue (section 192)
import docintel
A = {"id": "1-20", "file": "set.pdf", "sheet_no": "A1", "plans": ["Proposed First Floor Plan"], "title": ""}
B2 = {"id": "1-21", "file": "set.pdf", "sheet_no": "A1", "plans": ["Proposed Second Floor Plan"], "title": ""}
check("two pages of one file numbered alike that name different floors are two sheets", docintel._other_floor(A, B2))
check("the same floor twice in one file is an older issue", not docintel._other_floor(A, {**B2, "plans": ["Proposed First Floor Plan"]}))
check("so is the same number in a later file", not docintel._other_floor(A, {**B2, "file": "addendum.pdf"}))
check("and a sheet that names no floor", not docintel._other_floor({**A, "plans": [], "title": "ELEVATIONS"}, B2))
check("an existing plan is no older issue of the proposed plan of the same floor", docintel._other_floor({**A, "plans": ["Existing Attic Plan"]}, {**B2, "plans": ["Proposed Attic Plan"]}))
check("a floor plan is no older issue of an elevation that got its number", docintel._other_floor({**A, "plans": [], "title": "PROPOSED FIRST FLOOR"}, {**B2, "plans": [], "title": "PROPOSED LEFT ELEVATION"}))
check("nor of a building section", docintel._other_floor({**A, "plans": ["BASEMENT FLOOR PLAN", "BASEMENT FLOOR DEMO PLAN"]}, {**B2, "plans": [], "title": "LONGITUDINAL BUILDING PRINTING DATE/TIME"}))
check("an existing plan stays when nothing could be read on the page that has its number", docintel._other_floor({**A, "plans": ["EXISTING 1ST FLOOR PLAN"]}, {**B2, "plans": [], "title": ""}))
check("two proposed plans of one floor numbered alike are still an older and a newer issue", not docintel._other_floor({**A, "plans": ["Proposed Attic Plan"]}, {**B2, "plans": ["Proposed Attic Plan"]}))

# ---- a town form, a list of abbreviations, a new plan that could not be read (section 200)
FORM = {"id": "1-12", "kind": "text", "title": "Demolition Delay Ordinance and Application Information"}
check("a town form named Demolition Delay Ordinance is no drawing of the house as it is", not woodwalls.was(FORM))
check("a demolition plan still is", woodwalls.was({**FORM, "kind": "drawing", "title": "FIRST FLOOR DEMOLITION PLAN"}))
LIST = "\n".join(f"{a}\n{b}" for a, b in [("AFF", "ABOVE FINISHED FLOOR"), ("BLDG", "BUILDING"), ("BOT", "BOTTOM"), ("CLG", "CEILING"), ("CFMF", "COLD-FORMED METAL FRAMING"), ("CPT", "CARPET"),
    ("DN", "DOWN"), ("DTL", "DETAIL"), ("EL", "ELEVATION"), ("EQ", "EQUAL"), ("FD", "FLOOR DRAIN"), ("GYP", "GYPSUM"), ("HM", "HOLLOW METAL"), ("INSUL", "INSULATION"), ("JT", "JOINT"), ("LAV", "LAVATORY"),
    ("MTL", "METAL"), ("NIC", "NOT IN CONTRACT"), ("OPNG", "OPENING"), ("PLY", "PLYWOOD"), ("RM", "ROOM"), ("SIM", "SIMILAR")]) + "\nFC BRK FACE BRICK\n"
got = woodwalls.words_of(LIST)
check("a list of abbreviations calls for no metal studs and no brick", got["metal"] == 0 and got["clad"] == {}, got)
got = woodwalls.words_of(LIST + "PARTITIONS: 3 5/8 IN. METAL STUDS AT 16 IN. O.C.\nFACE BRICK ON FRONT WALL\n")
check("what the notes beside the list call for still counts", got["metal"] == 1 and got["clad"] == {"BRICK-VEN": 1}, got)
check("and a sheet without a list is read whole", woodwalls.words_of("CFMF\nCOLD-FORMED METAL FRAMING")["metal"] > 0)
P = {"info": {"studs": "wood"}, "sheets": [
    {"id": "1-31", "sheet_no": "D1.1", "title": "EXISTING / DEMO PLANS", "plans": ["FIRST FLOOR PLAN"], "ppf": 18, "vector": True, "walls": W1},
    {"id": "1-33", "sheet_no": "A1.1", "title": "NEW WORK PLANS", "plans": [], "ppf": None, "vector": True, "walls": []}]}
check("the house as it is is not priced in place of a new plan that could not be read", woodwalls.counted(P) == [], woodwalls.counted(P))
check("a set with nothing but the existing plan is priced as before", woodwalls.counted({**P, "sheets": P["sheets"][:1]}) == ["1-31"])

# ---- a site plan known by the title under its drawing, and small plans of all floors (section 226)
import wallsense
says = lambda *lines: woodwalls.on_the_lot(wallsense.views([(x + 30 * k, y, x + 30 * k + 28, y + 12, w, i, 0, k) for i, (x, y, t) in enumerate(lines) for k, w in enumerate(t.split())]))
check("PROPOSED SITE PLAN over a scale note is a plan of the lot", says((100, 700, "PROPOSED SITE PLAN"), (100, 714, "1/8\" = 1'-0\"")))
check("a floor plan is not, nor a sheet with both", not says((100, 700, "FIRST FLOOR PLAN"), (100, 714, "1/8\" = 1'-0\"")) and not says((100, 700, "PROPOSED SITE PLAN"), (100, 714, "1/8\" = 1'-0\""), (100, 300, "FIRST FLOOR PLAN"), (100, 314, "1/4\" = 1'-0\"")))
LAND = [{"rank": 1, "ppf": 7.2, "title": "EXISTING CONDITIONS"}]
check("a surveyor's plan at 10 feet to the inch is a plan of the lot", woodwalls.on_the_lot(LAND, 7.2, "WALKER SURVEYORS PLAN OF LAND IN CAMBRIDGE") and woodwalls.on_the_lot([], 3.6, "N69\u00b028'49\"E 32.03"))
check("an architect's scale, a floor plan at 10 feet to the inch or a sheet that says nothing of land is not", not woodwalls.on_the_lot(LAND, 9.0, "PLAN OF LAND") and not woodwalls.on_the_lot([{**LAND[0], "rank": 2}], 7.2, "PLAN OF LAND") and not woodwalls.on_the_lot(LAND, 7.2, "BEDROOM KITCHEN 9'-6\""))
got = pick(sheet("a", "FLOOR PLANS", 700, plans=["PROPOSED - BSMT", "PROPOSED - 1ST FLR"]), sheet("b", "ENLARGED 1ST FLR", 300, plans=["ENLARGED - 1ST FLR PLAN"], ppf=36.0), sheet("c", "FLOOR PLANS", 500, plans=["PROPOSED - 2ND FLR"]))
check("a sheet with the basement on it is not dropped because the first floor beside it is drawn larger elsewhere", sorted(got) == ["a", "c"], got)
got = pick(sheet("a", "PROPOSED PLANS", 700, plans=["BASEMENT PLAN", "1ST FLOOR PLAN"], ppf=9.0), sheet("b", "", 350, plans=["1ST FLOOR PLAN"]))
check("small plans still give way", got == ["b"], got)
LOT, LOW = sheet("s", "K B A", 800, lot=True), sheet("g", "K B A", 350, plans=["GARDEN LEVEL PROPOSED"], ppf=13.5)
SMALL = sheet("z", "GFA DIAGRAM", 900, plans=["GARDEN LEVEL PROPOSED AREA PLAN", "1ST FLOOR PROPOSED AREA PLAN", "2ND FLOOR PROPOSED AREA PLAN", "3RD FLOOR PROPOSED AREA PLAN"], ppf=7.2)
check("nor is a plan of a parking space", pick(sheet("s", "PROPOSED PARKING SPACE PLAN", 800)) == [] and pick(sheet("s", "PARKING LEVEL PLAN", 800)) == ["s"])
check("a plan of the lot is not priced as a floor", pick(LOT, LOW) == ["g"], pick(LOT, LOW))
check("small plans of all floors are priced when only one floor has a plan of its own", pick(LOT, LOW, SMALL) == ["z"], pick(LOT, LOW, SMALL))
got = pick(LOW, SMALL, sheet("b", "FIRST FLOOR PLAN", 350, ppf=13.5))
check("but not when two floors have one: the others are often left as they are", sorted(got) == ["b", "g"], got)
got = pick(LOW, {**SMALL, "plans": [q.replace("PROPOSED", "EXISTING") for q in SMALL["plans"]]})
check("and small plans of the house as it is never take that place", got == ["g"], got)

# ---- sheets that add up areas (section 247)
REAL = [sheet("a", "FLOOR PLANS", 300, plans=["PROPOSED BASEMENT"]), sheet("b", "FLOOR PLANS", 320, plans=["PROPOSED FIRST FLOOR"])]
for name in ("NET FLOOR AREA (EXISTING & PROPOSED)", "PROPOSED AREA PLANS", "AREA DIAGRAMS"):
    got = pick(sheet("z", name, 900, plans=["PROPOSED BASEMENT", "PROPOSED FIRST FLOOR"], ppf=13.5), *REAL)
    check(f"{name.split(' (')[0]}: the floor plans themselves are priced", sorted(got) == ["a", "b"], got)
check("an area of the house in a floor plan's title is no such sheet", pick(sheet("a", "FIRST FLOOR PLAN, LIVING AREA", 300)) == ["a"])
check("a carriage house is a house", bool(woodwalls.HOME.search("CARRIAGE HOUSE RENOVATION")) and not woodwalls.HOME.search("CARRIAGE BOLTS"))

print()
print("sheet choice: all checks pass" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
