"""The guided check of the Fix the walls page (wallask.py): which question comes first, and what an answer does.  python tests/test_wallask.py"""
import copy, io, os, sys, tempfile
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import drawgen, drawlearn, drawsheets, engine, planfix, proof, server, store, wallask  # noqa: E402

FAILS = []
P = 18.0


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def wall(x0, y0, x1, y1, **k):
    return {**planfix.made((x0 * P, y0 * P), (x1 * P, y1 * P), P, 4.5), "code": "WD-WALL-2X4", **k}


# ---- the parts by themselves
s = {"id": "1-1", "ppf": P, "walls": [wall(0, 0, 40, 0, outside=True), wall(0, 10, 12, 10), wall(15, 10, 30, 10), wall(0, 0, 0, 20, outside=True), wall(40, 0, 40, 20, outside=True), wall(70, 40, 76, 40)]}
r = wallask.runs(s)
check("the pieces of a wall go on past a door", r[1] == r[2] and len(set(r)) == 5, r)
check("a line far off the plan stands apart", wallask.apart(s) == [False] * 5 + [True], wallask.apart(s))
check("printed dimensions back a scale, or not", [wallask.agrees({"ppf": P}, q) for q in ((18.1, 9, 10), (9.0, 9, 10), (18, 3, 10), None)] == ["ok", "off", None, None])
right = planfix.mark(copy.deepcopy(s["walls"][:3]), {"as": "right", "lines": [[*planfix.ends(s["walls"][0])[0], *planfix.ends(s["walls"][0])[1]]], "old": [[*planfix.ends(s["walls"][1])[0], *planfix.ends(s["walls"][1])[1]]]}, P)
check("one answer for a floor keeps new walls new and old ones old", [(bool(w.get("hand")), bool(w.get("stays"))) for w in right] == [(True, False), (True, True), (False, False)], right)
said = {"info": {}, "sheets": [{"id": "1-1", "framing": {"home": True, "metal": 1, "wood": 0}}]}
check("a home priced with metal studs is asked about", wallask._studs(said, []))
check("but not once you said what they are", not wallask._studs({**said, "info": {"studs": "metal"}}, []))
check("nor when the drawings call for metal studs", not wallask._studs({"info": {}, "sheets": [{"id": "1-1", "framing": {"home": True, "metal": 6, "wood": 0}}]}, []))

# ---- the page, on a house drawn by Bidline
m, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "sf": 1400}), drawlearn.sizes())
pdf, _ = drawsheets.pdf(m, drawlearn.habits(), {"project": "Sample house", "lines": [], "draft": True}, {})
c = server.app.test_client()
pid = c.post("/api/projects", json={"name": "Sample house", "kind": "gc", "state": "NJ"}).json["id"]
c.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(pdf), "house.pdf")}, content_type="multipart/form-data")
engine.process(pid)
u = f"/api/projects/{pid}/planfix"
sid = next(q["id"] for q in c.get(u).json["sheets"] if q["used"])
get = lambda: c.get(f"{u}?sheet={sid}").json
a = get()
kinds = [q["kind"] for q in a["ask"]["list"] if q["sheet"] == sid]
check("it asks about the walls and about missing ones", {"outside", "inside", "missing"} <= set(kinds), kinds)
check("every sheet in the price has its dollars", all(q["dollars"] for q in a["sheets"] if q["used"]))
start = a["total"]
q = next(q for q in a["ask"]["list"] if q["kind"] == "inside")
check("the biggest walls carry their dollars", q["big"] and q["big"][0][2] >= q["big"][-1][2] > 0)
i = max(q["walls"], key=lambda i: abs(a["sheet"]["walls"][i][0] - a["sheet"]["walls"][i][2]) + abs(a["sheet"]["walls"][i][1] - a["sheet"]["walls"][i][3]))
w = a["sheet"]["walls"][i]
at = [(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]
b = c.post(f"{u}/{sid}/fix", json={"do": "flip", "at": at}).json
check("one click takes a wall out of the price", b["total"] < start, (start, b["total"]))
check("and undo puts it back", abs(c.delete(f"{u}/{sid}/fix").json["total"] - start) < 1)
b = c.post(f"{u}/{sid}/fix", json={"do": "answer", "kind": "inside", "as": "right"}).json
b = get()
check("saying a group is right leaves the price alone", abs(b["total"] - start) < 1, (start, b["total"]))
check("and ends that question", "inside" not in [q["kind"] for q in b["ask"]["list"] if q["sheet"] == sid] and b["ask"]["seen"] > 0)
c.delete(f"{u}/{sid}/fix")
c.post(f"{u}/{sid}/fix", json={"do": "answer", "kind": "all", "as": "right"})
b = get()
check("one answer settles all walls of the floor at the same price", abs(b["total"] - start) < 1 and not [q for q in b["ask"]["list"] if q["sheet"] == sid and "walls" in q], b["ask"]["list"])
c.post(f"{u}/{sid}/fix", json={"do": "answer", "kind": "missing", "as": "right"})
check("nothing is missing ends that question too", "missing" not in [q["kind"] for q in get()["ask"]["list"] if q["sheet"] == sid])
c.delete(f"{u}/{sid}/fix?all=1")
check("starting over asks it all again", {"inside", "missing"} <= {q["kind"] for q in get()["ask"]["list"] if q["sheet"] == sid})
b = c.post(f"{u}/{sid}/fix", json={"do": "answer", "kind": "inside", "as": "none"}).json
check("none of them walls takes the group out", b["total"] < start)
check("an answer nobody asked for is refused", c.post(f"{u}/{sid}/fix", json={"do": "answer", "kind": "inside", "as": "none"}).status_code == 400)
c.delete(f"{u}/{sid}/fix")

# ---- a wrong scale comes before the walls of its sheet
p = store.load_project(pid)
S = next(q for q in p["sheets"] if q["id"] == sid)
L = wallask.ask(p, lambda q: 0, {sid: (S["ppf"] / 2, 8, 9)})["list"]
check("which sheets are the floor plans is asked before anything else, with the plans to choose from", L[0]["kind"] == "floors" and sid in L[0]["plans"] and len(L[0]["plans"]) >= 2 and sum(q["kind"] == "floors" for q in L) == 1, L[:1])
L = [q for q in L if q["sheet"] == sid and q["kind"] != "floors"]
check("the scale is asked first when the dimensions disagree", L[0]["kind"] == "scale" and L[0]["how"] == "off", L[:1])
p["info"]["house_sheets"] = wallask.W.counted(p)
check("once you chose the sheets it is not asked again", not any(q["kind"] == "floors" for q in wallask.ask(p, lambda q: 0, {})["list"]))
p["info"].pop("house_sheets")
check("printed dimensions of too few sorts say nothing", proof.printed_scale([], []) is None)

# ---- the first question: are these the floor plans?
pid2 = c.post("/api/projects", json={"name": "Sample house 2", "kind": "gc", "state": "NJ"}).json["id"]
c.post(f"/api/projects/{pid2}/files", data={"files": (io.BytesIO(pdf), "house.pdf")}, content_type="multipart/form-data")
engine.process(pid2)
u2 = f"/api/projects/{pid2}/planfix"
a = c.get(u2).json
q = a["ask"]["list"][0]
used = [x["id"] for x in a["sheets"] if x["used"]]
check("the page opens on the floor plan question, the priced sheets first among its pictures", q["kind"] == "floors" and q["plans"][:len(used)] and set(q["plans"][:len(used)]) == set(used) and len(q["plans"]) > len(used), q)
check("every sheet it shows has its small picture", all(c.get(f"/api/projects/{pid2}/sheets/{i}_t.png").status_code == 200 for i in q["plans"]))
other = next(i for i in q["plans"] if i not in used)
b = c.put(u2 + "/sheets", json={"sheets": used + [other], "asking": True}).json
check("a click on a picture puts the sheet in the price and the question stays", other in [x["id"] for x in b["sheets"] if x["used"]] and b["ask"]["list"][0]["kind"] == "floors", b["ask"]["list"][:1])
b = c.put(u2 + "/sheets", json={"sheets": used, "asking": True}).json
check("a second click takes it out again", [x["id"] for x in b["sheets"] if x["used"]] == used and round(b["total"]) == round(a["total"]), (b["total"], a["total"]))
b = c.put(u2 + "/sheets", json={"sheets": used}).json
check("\"These are the floor plans\" ends the question", not any(x["kind"] == "floors" for x in b["ask"]["list"]) and b["chosen"])
b = c.put(u2 + "/sheets", json={"sheets": []}).json
check("giving the choice back to Bidline brings it up again", b["ask"]["list"][0]["kind"] == "floors" and not b["chosen"])
check("one plan only: nothing to choose, nothing asked", wallask._pick({"info": {}, "sheets": [{"id": "1-1", "kind": "drawing", "title": "FIRST FLOOR PLAN", "walls": [{"len_ft": 90, "code": "W1"}]}]}) is None)

# sheets set aside as an older issue of another sheet are offered with the pictures when their walls differ
_w = lambda ft: [{"len_ft": ft, "code": "WD-WALL-2X4"}]
_p = lambda ft: {"info": {}, "sheets": [{"id": "1-1", "kind": "drawing", "title": "FIRST FLOOR PLAN", "ppf": 18, "walls": _w(200)},
                                        {"id": "1-2", "kind": "drawing", "title": "SECOND FLOOR PLAN", "ppf": 18, "walls": _w(ft), "superseded_by": "1-1"}]}
check("a set-aside sheet with other walls is offered", wallask.older(_p(120)) == ["1-2"] and (wallask._pick(_p(120)) or {}).get("older") == ["1-2"], wallask._pick(_p(120)))
check("a true second copy is not", wallask.older(_p(200)) == [] and not wallask._pick(_p(200)))
import planfix_routes, planfix
q = _p(120)
q["sheets"][1]["walls"] = []
_look, planfix_routes._look = planfix_routes._look, lambda *a: None
try:
    pick = next(c.cell_contents for c in planfix_routes.pick.__closure__ if callable(c.cell_contents))         # without the saving and pricing around it
    pick(q, "x", {"sheets": ["1-1", "1-2"], "asking": True})
    check("a click on a set-aside sheet brings it back", planfix.picked(q) == ["1-1", "1-2"] and q["sheets"][1].get("kept") == "1-1", q["sheets"][1])
    pick(q, "x", {"sheets": ["1-1"], "asking": True})
    check("a second click sets it aside again", q["sheets"][1].get("superseded_by") == "1-1" and "kept" not in q["sheets"][1], q["sheets"][1])
finally:
    planfix_routes._look = _look
import docintel, inspect
check("a sheet you chose stays in when the documents are read again", 'not s.get("kept")' in inspect.getsource(docintel.analyze))

print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(bool(FAILS))
