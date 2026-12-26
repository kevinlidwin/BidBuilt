"""Wood-framed houses: every room found and named, walls priced as wood studs, metal stud jobs left alone.
Run: python tests/test_woodwalls.py"""
import io, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_wood_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import bim, drawgen, drawlearn, drawsheets, elevations, engine, server, store, woodwalls  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


# ---------------- what the words on a sheet mean
say = lambda t: tuple(woodwalls.words_of(t)[k] for k in ("wood", "metal"))
check("Wood stud notes", say("2x6 STUDS @ 16\" O.C.") == (1, 0) and say("INTERIOR WOOD 2X4 PARTITION") == (1, 0) and say("2 x 4 WALL") == (1, 0))
check("Metal stud notes", say("3 5/8\" METAL STUDS AT 16\" O.C.") == (0, 1) and say("20 GA. STUDS") == (0, 1))
check("A 2x4 light, wood blocking and a wood door are not wood framing", say("2X4 LED TROFFER, WOOD BLOCKING, WOOD DOOR") == (0, 0))
kind = lambda *q: woodwalls.framing({"sheets": [{"framing": {"wood": a, "metal": b}} for a, b in q]})
check("The drawings decide", (kind((1, 0), (2, 0)), kind((0, 9)), kind((1, 0)), kind((20, 20)), kind((1, 37)), kind()) == ("wood", "metal", "metal", "both", "metal", "metal"))
check("A set read before this existed stays as it was", woodwalls.framing({"sheets": [{}]}) == "metal")
clg = lambda *h: woodwalls.ceiling({"sheets": [{"framing": woodwalls.words_of(" ".join(f"CLG {x}" for x in h))}]})
check("Ceiling height", clg("9'-0\"", "9'-0\"", "9'-0\"") == 9 and clg("8'-6\"", "8'-6\"", "8'-6\"", "9'-0\"") == 8.5 and clg("9'-0\"") is None and clg("9'-0\"", "10'-0\"", "8'-0\"") is None)
check("An attic's ceiling is not the house's", not woodwalls.words_of("ATTIC CEILING 7'-0\"")["clg"])
check("House doors", [woodwalls.door({"desc": d, "material": ""}) for d in ("Insulated entry door", "Wood door", "Garage door", "Closet doors", "Sliding glass door")]
      == ["DOOR-RES-EXT", "DOOR-RES", "DOOR-GARAGE", "DOOR-RES", "DOOR-PATIO"])

check("Siding, brick and stucco by name", [list(woodwalls.cladding_of(x)) for x in ("HARDIE PLANK SIDING", "New fiber cement\nlap siding", "VINYL SIDING (TYP.)", "CEDAR CLAPBOARD SIDING", "FACE BRICK", "3-COAT STUCCO", "BRICK VENEER ON 2X6")]
      == [["FC-SIDING"], ["FC-SIDING"], ["VINYL-SIDING"], ["WD-SIDING"], ["BRICK-VEN"], ["STUCCO"], ["BRICK-VEN"]])
check("Siding taken off, roof shingles, tile backer and a brick ledge are not cladding",
      not any(woodwalls.cladding_of(x) for x in ("REMOVE EXISTING VINYL SIDING", "VINYL SIDING TO BE REMOVED", "ASPHALT SHINGLES", "fiber cement, fiber mat backer board", "BRICK LEDGE")))
clad = lambda *q: woodwalls.cladding({"sheets": [{"framing": {"clad": c}} for c in q]})
check("The kind named most covers the walls, the others are told", clad({"STUCCO": 3}, {"WD-SIDING": 1, "STUCCO": 1}) == ("STUCCO", ["WD-SIDING"]) and clad({}) == (None, []))
sheet = lambda i, title, ft, **k: {"id": i, "title": title, "walls": [{"code": "WD-WALL-2X4", "len_ft": ft}], **k}
pick = lambda *q: woodwalls.counted({"sheets": list(q)})
check("Each floor is counted once, from its floor plan", pick(sheet("a", "FIRST FLOOR PLAN", 200), sheet("b", "SECOND FLOOR PLAN", 150), sheet("c", "FIRST FLOOR ELECTRICAL PLAN", 230)) == ["a", "b"])
check("Levels by number, the ground level under a first level, and no site or engineers' plan", (pick(sheet("a", "PROPOSED LEVELS 1-2 PLAN", 100), sheet("b", "PROPOSED LEVELS 3-4 PLAN", 90), sheet("c", "PROPOSED LEVEL 5 PLAN", 80), sheet("d", "PROPOSED SITE PLAN", 300)),
       pick(sheet("a", "GROUND LEVEL FLOOR PLAN", 90), sheet("b", "FIRST LEVEL FLOOR PLAN", 80)), pick(sheet("a", "", 70, sheet_no="A1"), sheet("b", "", 120, sheet_no="P1"))) == (["a", "b", "c"], ["a", "b"], ["a"]))
check("What was there before is not counted beside the new plan", pick(sheet("a", "EXISTING FIRST FLOOR PLAN", 300), sheet("b", "PROPOSED FIRST FLOOR PLAN", 200), sheet("c", "EXISTING BASEMENT PLAN", 90)) == ["b"])
on = lambda i, ft, *plans: sheet(i, "PLANS", ft, plans=list(plans))
both = [on("a", 200, "NEW BUILDING - FIRST FLOOR", "NEW BUILDING - SECOND FLOOR"), on("b", 120, "FIRST FLOOR PLAN - EXISTING", "FIRST FLOOR PLAN - PROPOSED"), on("c", 110, "SECOND FLOOR PLAN - EXISTING", "SECOND FLOOR PLAN - PROPOSED")]
check("A new building beside a house that is altered: the floors of both", sorted(pick(*both)) == ["a", "b", "c"], pick(*both))
check("A plan titled ASBUILT, AS-BUILT or AS BUILT shows the house as it is", [pick(on("a", 200, f"{w} FIRST FLOOR PLAN"), on("b", 90, "PROPOSED FIRST FLOOR PLAN")) for w in ("ASBUILT", "AS-BUILT", "AS BUILT")] == [["b"]] * 3)
check("Building A and building B each have a first floor", sorted(pick(on("a", 200, "FIRST FLOOR PLAN - BUILDING A"), on("b", 210, "FIRST FLOOR PLAN - BUILDING B"))) == ["a", "b"])
check("A size or a number of floors after the word is no letter of a building", len(pick(on("a", 200, "FIRST FLOOR PLAN - BUILDING 9 UNITS"), on("b", 210, "FIRST FLOOR PLAN - BUILDING 3 STORIES"))) == 1)
same = [on("a", 200, "FIRST FLOOR", "SECOND FLOOR"), *both[1:]]
check("Without the words NEW BUILDING each floor is counted once", sorted(pick(*same)) != ["a", "b", "c"], pick(*same))
check("A sheet with no floor named is one floor", pick(sheet("a", "FLOOR PLAN", 100), sheet("b", "ELECTRICAL PLAN", 120)) == ["a"])
home = lambda **k: woodwalls.framing({"sheets": [{"framing": {"wood": 0, "metal": 0, **k}, "spaces": {"rooms": [{"name": n} for n in ("BEDROOM 1", "BEDROOM 2", "KITCHEN")]}}]})
check("A home with siding and no word on its studs is wood", (home(clad={"WD-SIDING": 1}), home(clad={}), home(clad={"WD-SIDING": 1}, metal=2)) == ("wood", "metal", "metal"))

framed = [on("a", 200, "LOWER LEVEL PLAN", "LOWER LEVEL/FIRST FLOOR FRAMING PLAN"), on("b", 220, "FIRST FLOOR PLAN/SECOND FLOOR FRAMING"), on("c", 180, "SECOND FLOOR PLAN & ROOF FRAMING")]
check("The joists of the floor above, drawn on a floor plan, are not that floor", (sorted(pick(*framed)), woodwalls.stories(framed[1]), woodwalls.stories(on("d", 9, "SECOND FLOOR FRAMING PLAN"))) == (["a", "b", "c"], {"first"}, {"second"}), pick(*framed))
plan = lambda i, no, title: on(i, 100, title) | {"sheet_no": no}
hill = [plan("a", "AE2.1", "LOWER LEVEL FLOOR PLAN"), plan("b", "AE2.2", "UPPER LEVEL DEMO FLOOR PLAN"), plan("c", "A2.1", "1ST FLOOR PLAN - PROPOSED"), plan("d", "A2.2", "2ND FLOOR PLAN")]
woodwalls.lettered(hill)
check("A plain titled plan numbered AE2.1 beside a demolition plan AE2.2 shows the house as it is", [woodwalls.was(s) for s in hill] == [True, True, False, False] and sorted(pick(*hill)) == ["c", "d"], [woodwalls.was(s) for s in hill])
check("Its lower level is what the new plans call the first floor", woodwalls.stories(hill[0]) == {"basement", "first"} and woodwalls.stories(hill[1]) == {"second"}, [woodwalls.stories(s) for s in hill])
alone = [plan("a", "AE2.1", "LOWER LEVEL FLOOR PLAN"), plan("c", "A2.2", "2ND FLOOR PLAN")]
woodwalls.lettered(alone)
check("Without an old plan in the set the number says nothing", not any(woodwalls.was(s) for s in alone))
check("Staff housing is a home", woodwalls.words_of("STAFF HOUSING")["home"] and not woodwalls.words_of("HOUSING AUTHORITY")["home"])


def box_set(title, **k):
    """A floor 40 by 30 ft with outside walls 9 in thick, no room names, and a loose sofa back in it."""
    P = 18.0
    side = lambda o, a, b, c, t, **q: {"o": o, "a": a * P, "b": b * P, "c": c * P, "len_ft": b - a, "thick_in": t, "code": "PART-600-2S" if t <= 8 else "EXISTING", "ink": [q.pop("fill", 1.0)] * 8, **q}
    ws = [side("h", 0, 40, y, 9.0, outside=True) for y in (0, 30)] + [side("v", 0, 30, x, 9.0, outside=True) for x in (0, 40)]
    ws += [side("v", 0, 30, x, 4.5) for x in (13, 26)] + [side("h", 0, 13, 15, 4.5), side("h", 26, 40, 15, 4.5), side("h", 4, 10, 7, 6.0, fill=0.0)]
    return {"info": {}, "sheets": [{"id": "1-1", "title": title, "plans": [title], "ppf": P, "walls": ws, "notes": [], "framing": woodwalls.words_of("STAFF HOUSING"), **k}]}


def feet(q):
    woodwalls.apply(q)
    return round(sum(w["len_ft"] for w in q["sheets"][0]["walls"] if w["code"] in woodwalls.WALLS))


inner = 30 + 30 + 13 + 14
check("The thick outside walls of a new house without room names are framed walls above the ground", (feet(box_set("FIRST FLOOR PLAN")), feet(box_set("BASEMENT PLAN"))) == (inner + 140, inner), (feet(box_set("FIRST FLOOR PLAN")), feet(box_set("BASEMENT PLAN"))))
check("not in a house that is altered, where they may be old", feet(box_set("FIRST FLOOR PLAN", framing={**woodwalls.words_of("STAFF HOUSING"), "stays": 1})) == inner)
q = box_set("FIRST FLOOR PLAN")
q["info"]["studs"] = "metal"
woodwalls.apply(q)
gone = [w["len_ft"] for w in q["sheets"][0]["walls"] if w.get("air")]
q["info"]["studs"] = "wood"
check("What was furniture on a job in metal studs still is after you change it to wood", gone == [6] and feet(q) == inner + 140, (gone, feet(q)))

# ---------------- houses drawn here and read back
WANT, H = drawlearn.sizes(), drawlearn.habits()


def read(brief, **info):
    """(project, {room name: [areas]} as drawn)."""
    m, _ = drawgen.build(brief if brief.get("use") else drawgen.clean_brief(brief), WANT)
    data, _ = drawsheets.pdf(m, H, {"project": "Test", "lines": [], "draft": True}, {})
    names = {e["id"]: e["name"] for e in m["els"] if e["kind"] == "room"}
    drawn = {}
    for q in bim.solve(m, geometry=False)["spaces"]:
        if q["room"]:
            drawn.setdefault(names[q["room"]].upper(), []).append(q["area"])
    pid = C.post("/api/projects", json={"name": "Test", "kind": "gc", "state": "NJ", **info}).get_json()["id"]
    r = C.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(data), "set.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    engine.process(pid)
    return store.load_project(pid), drawn


def rooms(p, drawn):
    """(rooms read with the right name and an area within 5%, rooms drawn, rooms read)."""
    got = next(s for s in p["sheets"] if s["sheet_no"] == "A-101")["spaces"]["rooms"]
    left, ok = {k: list(v) for k, v in drawn.items()}, 0
    for r in got:
        hit = next((x for x in left.get(r["name"].upper(), []) if abs(r["sf"] / x - 1) < 0.05), None)
        if hit:
            left[r["name"].upper()].remove(hit)
            ok += 1
    return ok, sum(map(len, drawn.values())), len(got)


if __name__ == "__main__":
    for brief in ({"beds": 3, "baths": 2, "garage": 2, "sf": 1600}, {"beds": 4, "baths": 3, "walls": "brick"}):
        p, drawn = read(brief)
        T = {t["code"]: t for t in p["takeoff"]}
        ok, n, got = rooms(p, drawn)
        check(f"{brief['beds']} bedrooms: every room found and named", ok == n == got, (ok, n, got))
        check("Walls are wood studs, none metal", "WD-WALL-2X4" in T and "WD-WALL-2X6" in T and not any(k.startswith("PART-") for k in T), sorted(T))
        check("Walls at the ceiling height printed in the rooms", p["info"]["wall_height"] == 9 and "x 9 ft" in T["WD-WALL-2X4"]["basis"])
        inn, out = T["WD-WALL-2X4"]["qty"], T["WD-WALL-2X6"]["qty"]
        check("Board, sheathing and insulation follow the walls", abs(T["DRY-WOOD"]["qty"] + p.get("board_out", 0) - 2 * inn - out) < 2 and abs(T["INS-BATT"]["qty"] - out) < 1)
        cover, other = ("BRICK-VEN", "FC-SIDING") if brief.get("walls") else ("FC-SIDING", "BRICK-VEN")
        e = elevations.totals(p, woodwalls.widest(p))
        run = 9 * sum(woodwalls.run_through(s) for s in p["sheets"] if s["sheet_no"] == "A-101")
        check("Sheathing and wrap run past the openings and up the gables", abs(T["WD-SHEATH-WALL"]["qty"] - run - e["gable"]) < 3 and T["WD-SHEATH-WALL"]["qty"] == T["WRB"]["qty"] and run >= out - 1 and e["gables"] == 2, (run, out, e))
        check("Siding or brick leaves out the windows and doors", cover in T and other not in T and abs(T[cover]["qty"] - run - e["gable"] + e["open"]) < 3 and e["open"] > 100, (sorted(T), e))
        check("No shower is taken for an elevator", not any(q["kind"] == "elevator" for s in p["sheets"] for q in s.get("recognized") or []))
        check("House doors, not hollow metal", "DOOR-RES" in T and "DOOR-RES-EXT" in T and "DOOR-HM" not in T, sorted(T))
        check("The sheet says so", any("wood studs" in x for s in p["sheets"] for x in s["notes"]))

    # a height you type stays, and moves every wall line with it
    p = C.put(f"/api/projects/{p['id']}/info", json={"wall_height": 10}).get_json()
    q = {t["code"]: t["qty"] for t in p["takeoff"]}
    check("A new height moves all the wall lines", all(abs(q[k] / T[k]["qty"] - 10 / 9) < 0.001 for k in ("WD-WALL-2X4", "WD-WALL-2X6", "DRY-WOOD", "INS-BATT")))
    engine.process(p["id"])
    check("A height you typed is not replaced", store.load_project(p["id"])["info"]["wall_height"] == 10)

    # both floors of a two-story house
    p, drawn = read({"beds": 4, "baths": 3, "stories": 2, "sf": 2400})
    T = {t["code"]: t for t in p["takeoff"]}
    ft = {s["sheet_no"]: sum(w["len_ft"] for w in s["walls"] if w["code"] == "WD-WALL-2X6") for s in p["sheets"]}
    check("Both floors of a two-story house are priced", ft.get("A-102", 0) > 50 and abs(T["WD-WALL-2X6"]["qty"] - 9 * (ft["A-101"] + ft["A-102"])) < 3, (ft, T["WD-WALL-2X6"]["qty"]))

    # an office with metal studs is priced as before
    p, drawn = read({"use": "office", "sf": 2800, "offices": 4, "confs": 1})
    T = {t["code"] for t in p["takeoff"]}
    check("An office stays metal studs", "PART-362-2S" in T and not any(k.startswith("WD-WALL") for k in T) and p["info"]["wall_height"] == 12, sorted(T))
    ok, n, got = rooms(p, drawn)
    check("Most of its rooms are found and named", ok >= 0.8 * n, (ok, n, got))
    print("wood walls:", "all checks pass" if not FAILS else f"{len(FAILS)} failed: {FAILS}")
    sys.exit(bool(FAILS))
