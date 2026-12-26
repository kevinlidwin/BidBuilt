"""Your corrections on a plan (planfix.py) and their page, on a small house drawn here.  python tests/test_planfix.py"""
import copy, io, os, sys, tempfile
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import drawgen, drawlearn, drawsheets, engine, planfix, server, store  # noqa: E402

FAILS = []
P = 18.0            # 1/4 in to the foot


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def wall(x0, y0, x1, y1, thick=5.5, **k):
    return {**planfix.made((x0 * P, y0 * P), (x1 * P, y1 * P), P, thick), "code": "WD-WALL-2X4", **k}


def ring(*q, **k):
    return {"do": "outline", "pts": [[x * P, y * P] for x, y in q], **k}


feet = lambda ws, **k: round(sum(w["len_ft"] for w in ws if all(bool(w.get(a)) == b for a, b in k.items())))
near = lambda a, b, by=1.5: abs(a - b) <= by

# ---- the corrections by themselves: a house of 40 x 20 ft with one wall across, a deck behind it and one side not found
HOUSE = [wall(5, 25, 45, 25, stays=True), wall(5, 5, 5, 25, stays=True), wall(5, 5, 45, 5), wall(25, 5, 25, 25), wall(10, 25, 10, 35), wall(10, 35, 30, 35), wall(30, 25, 30, 35)]
box = ring((5, 5), (45, 5), (45, 25), (5, 25))
got = planfix.trace(copy.deepcopy(HOUSE), [box], P)
check("the traced ring is the outside", near(feet(got, outside=True), 120), feet(got, outside=True))
check("a wall inside stays, the deck goes", near(feet(got, outside=False), 20), feet(got, outside=False))
check("old and new come from what was read there", near(feet(got, stays=True), 60), feet(got, stays=True))
check("the thickness comes from what was read there", all(abs(w["thick_in"] - 5.5) < 0.6 for w in got))
rough = ring((5.4, 4.7), (45.3, 5.4), (44.8, 25.4), (4.7, 24.8))
check("clicks a few inches off do not matter", near(feet(planfix.trace(copy.deepcopy(HOUSE), [rough], P), outside=False), 20))
got = planfix.trace(copy.deepcopy(HOUSE), [ring((5, 5), (45, 5), (45, 25), (5, 25), **{"as": "old"})], P)
check("a ring traced as existing is existing", near(feet(got, stays=True), 120))
half = [wall(5, 5, 25, 5, stays=True), wall(25, 5, 45, 5)]
got = [w for w in planfix.trace(half, [box], P) if w["o"] == "h" and w["c"] < 6 * P]
check("a side that is half old is cut where the new part starts", sorted((round(w["len_ft"]), bool(w["stays"])) for w in got) == [(20, False), (20, True)], got)
cellar = [wall(5, 5, 45, 5, 10), wall(5, 25, 45, 25, 10), wall(6, 6, 44, 6, 3.5), wall(25, 6, 25, 24, 3.5)]
got = planfix.trace(cellar, [ring((5, 5), (45, 5), (45, 25), (5, 25), base=True)], P)
check("a traced foundation is marked, and the stud wall standing inside it is kept", near(feet(got, base=True), 120) and near(feet(got, base=False), 56), [(w["len_ft"], w.get("base")) for w in got])
plain = [wall(0, 0, 20, 0), wall(0, 10, 20, 10), wall(0, 20, 20, 20, 10)]
got = planfix.mark(copy.deepcopy(plain), {"as": "none", "box": [5 * P, -P, 15 * P, P]}, P)
check("a box cuts the piece out of a wall", near(feet(got), 50) and len(got) == 4, [w["len_ft"] for w in got])
got = planfix.mark(copy.deepcopy(plain), {"as": "old", "at": [10 * P, 10.5 * P]}, P)
check("a click marks the nearest wall only", [bool(w.get("stays")) for w in got] == [False, True, False])
got = planfix.mark(copy.deepcopy(plain), {"as": "new", "box": [-P, -P, 21 * P, 21 * P]}, P)
check("a box of new walls leaves a thick wall to the usual rules", [bool(w.get("hand")) for w in got] == [True, True, False])
got = planfix.mark(copy.deepcopy(plain), {"as": "new", "at": [10 * P, 20 * P]}, P)
check("a thick wall clicked itself is priced", bool(got[2].get("hand")))
check("a click in the open finds nothing", planfix.nearest(plain, [10 * P, 5 * P], P) is None)


# ---- the page, on a house drawn by Bidline
m, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "sf": 1400}), drawlearn.sizes())
pdf, _ = drawsheets.pdf(m, drawlearn.habits(), {"project": "Sample house", "lines": [], "draft": True}, {})
c = server.app.test_client()
pid = c.post("/api/projects", json={"name": "Sample house", "kind": "gc", "state": "NJ"}).json["id"]
c.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(pdf), "house.pdf")}, content_type="multipart/form-data")
engine.process(pid)
u = f"/api/projects/{pid}/planfix"
r = c.get(u).json
used = [q for q in r["sheets"] if q["used"]]
check("the plan is read and priced", len(used) == 1 and used[0]["no"] == "A-101" and r["total"] > 0, used)
sid, start = used[0]["id"], r["total"]
sheet = lambda: next(q for q in store.load_project(pid)["sheets"] if q["id"] == sid)
row = lambda r: next(q for q in r["sheets"] if q["id"] == sid)
F = sheet()["ppf"]
E = [e for w in sheet()["walls"] if w.get("outside") for e in planfix.ends(w)]
X, Y, X1, Y1 = min(e[0] for e in E), min(e[1] for e in E), max(e[0] for e in E), max(e[1] for e in E)
WIDE, DEEP = (X1 - X) / F, (Y1 - Y) / F
CUT = round(WIDE * 0.7)               # the ring leaves a part of the house out, as it would a porch
at = lambda x, y: [X + x * F, Y + y * F]
post = lambda **k: c.post(f"{u}/{sid}/fix", json=k)
r = c.put(f"{u}/{sid}/scale", json={"ok": True}).json
check("the scale is confirmed", row(r)["scale_ok"] and r["total"] == start, r["total"])
r = post(do="outline", pts=[at(0, 0), at(CUT, 0), at(CUT, DEEP), at(0, DEEP)]).json
ws = sheet()["walls"]
check("the traced walls are the outside of the sheet", near(feet(ws, outside=True), 2 * (CUT + DEEP), 2), (feet(ws, outside=True), CUT, DEEP))
check("nothing past them is left", all(max(e[0] for e in planfix.ends(w)) < at(CUT, 0)[0] + F for w in ws))
check("the price follows, and the old one is still told", r["total"] < start and r["before"] == start, (r["total"], r["before"]))
check("the notice speaks of what you traced", any("You traced" in q["what"] for q in r["surety"]["why"]), r["surety"])
traced = r["total"]
r = post(do="mark", **{"as": "old"}, at=at(0, DEEP / 2)).json
check("a wall marked existing is not priced", r["total"] < traced and sum(w[5] == "old" for w in r["sheet"]["walls"]) == 1, r["total"])
marked = r["total"]
r = post(do="wall", pts=[at(7.3, 0.5), at(7.3, 8.5)]).json
check("a drawn wall is priced", r["total"] > marked and near(sheet()["walls"][-1]["len_ft"], 8, 0.1))
r = c.delete(f"{u}/{sid}/fix").json
r = c.delete(f"{u}/{sid}/fix").json
check("undo goes back one step at a time", abs(r["total"] - traced) < 0.01, (r["total"], traced))
engine.process(pid)
r = c.get(u + "?sheet=" + sid).json
check("corrections stay when the drawings are read again", len(r["sheet"]["fix"]) == 1 and abs(r["total"] - traced) < 0.01 and row(r)["scale_ok"], (r["total"], traced))
r = c.put(f"{u}/{sid}/scale", json={"points": [at(0, 0), at(20, 0)], "distance": "10"}).json
ws = sheet()["walls"]
check("a new scale measures everything again", near(feet(ws, outside=True), CUT + DEEP) and r["total"] < traced, (feet(ws, outside=True), r["total"]))
c.put(f"{u}/{sid}/scale", json={"points": [at(0, 0), at(20, 0)], "distance": "20'-0\""})
r = c.put(u + "/house", json={"height": "8"}).json
check("a lower wall height costs less", r["height"] == 8 and r["total"] < traced, r["total"])
wood = r["total"]
r = c.put(u + "/house", json={"studs": "metal"}).json
check("metal studs are priced as metal", r["studs"] == "metal" and not any(t["code"].startswith("WD-WALL") for t in store.load_project(pid)["takeoff"]))
r = c.put(u + "/house", json={"studs": "wood"}).json
check("and back to wood", abs(r["total"] - wood) < 0.01, (r["total"], wood))
r = c.put(u + "/sheets", json={"sheets": [sid]}).json
check("the picked sheet is priced once", r["chosen"] and abs(r["total"] - wood) < 0.01, r["total"])
r = c.delete(f"{u}/{sid}/fix?all=1").json
check("with everything taken back the walls are as read", "read" not in sheet(), r["total"])
for label, q in (("a ring of two corners", dict(do="outline", pts=[at(0, 0), at(9, 0)])), ("a click far from any wall", dict(do="mark", at=[5, 5], **{"as": "old"})), ("an unknown correction", dict(do="paint")), ("a place that is no number", dict(do="wall", pts=[["x", 1], [2, 3]]))):
    e = post(**q)
    check(f"{label} is refused in words", e.status_code == 400 and e.json.get("error"), e.data)
check("a height of 90 ft is refused", c.put(u + "/house", json={"height": "90"}).status_code == 400)
e = c.get(f"{u}/{sid}/view.png?x0=300&y0=300&x1=600&y1=500&w=600")
check("a sharp picture of part of the sheet", e.status_code == 200 and e.data[:4] == b"\x89PNG")
check("an unknown project is told", c.get("/api/projects/none/planfix").status_code == 404)
print("\nAll passed" if not FAILS else f"\n{len(FAILS)} failed: {FAILS}")
sys.exit(bool(FAILS))
