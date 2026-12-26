"""The client's files of a building drawn in BidLine: its drawings, the plans colored by what was measured, and what Finish the
estimate offers such a job. Run: python tests/test_modelmarks.py"""
import io, os, sys, tempfile, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_marks_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import numpy as np  # noqa: E402
import pymupdf  # noqa: E402
import bim, clientpack, finish, modelmarks, planmarks, server, store  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" else ""))
    if not ok:
        FAILS.append(label)


def J(method, url, body=None, code=200):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != code:
        check(f"{method} {url} gives {code}", False, (r.status_code, r.get_data(as_text=True)[:300]))
    return r.get_json()


def drawn(name, text):
    """A project with the building of a description in its model and its price in the takeoff."""
    pid = J("post", "/api/projects", {"name": name, "kind": "building", "location": "Ridgewood, NJ"})["id"]
    J("post", f"/api/projects/{pid}/drawings/make", {"brief": J("post", "/api/drawings/read", {"text": text})["brief"]})
    J("post", f"/api/projects/{pid}/drawings/source", {"use": "draft", "copy": True})
    J("post", f"/api/projects/{pid}/model/send/model", {})
    return pid


def sums(p):
    tot = {}
    for s in modelmarks.sheets(p):
        for g in s["groups"]:
            for i, q in g["lines"].items():
                tot[i] = tot.get(i, 0) + q
    return tot


# ---------------------------------------------------------------- the colored plans hold the whole count, once
house, clinic = drawn("House", "Two story house, 3 bedrooms, 2 baths, 2,000 sf"), drawn("Clinic", "Doctor's office, 2,400 sf, 4 exam rooms")
for name, pid in (("house", house), ("clinic", clinic)):
    p = store.load_project(pid)
    held, tot = {x["id"]: x["qty"] for x in p["takeoff"] if x.get("bim")}, sums(p)
    off = [(i, q, tot.get(i)) for i, q in held.items() if abs(q - tot.get(i, 0)) > .006]
    check(f"over all colored plans of a {name} each line adds up to the estimate", len(held) > 40 and not off, off[:4] or len(held))
for use, floors in (("house", 1), ("office", 2), ("warehouse", 1)):
    m = bim.clean(bim.start_building(use, 80, 50, floors))
    p = {"id": "x", "info": {"name": use}, "takeoff": [], "bim": {"model": m}}
    bim.apply(p, bim.lines(m, bim.solve(m, geometry=False)))
    tot, G = sums(p), [g for s in modelmarks.sheets(p) for g in s["groups"]]
    check(f"the same for a plain {use}, with something colored for every group", all(abs(x["qty"] - tot.get(x["id"], 0)) <= .006 for x in p["takeoff"]) and all(g["marks"] for g in G), [g["name"] for g in G if not g["marks"]])
S = modelmarks.sheets(store.load_project(house))
check("a house has its lot, its floors and its roof apart", [s["title"] for s in S][:2] == ["First floor: on the lot", "First floor: floors, footings, stairs and framing"] and any(s["part"] == "roof" for s in S) and len({s["title"] for s in S}) == len(S), [s["title"] for s in S])
check("foundation walls are with the footings", any("oncrete" in g["name"] and "footing" not in g["name"] for g in S[1]["groups"]) and not any("Cast-in-place" in g["name"] for s in S if s["part"] == "walls" for g in s["groups"]), [g["name"] for g in S[1]["groups"]])
check("a room's name stands inside a room with a bend", modelmarks._inside(modelmarks._middle([(0, 0), (30, 0), (30, 4), (4, 4), (4, 30), (0, 30)]), [(0, 0), (30, 0), (30, 4), (4, 4), (4, 30), (0, 30)]))

# ---------------------------------------------------------------- the files
D = J("get", f"/api/projects/{clinic}/client")
check("the page offers the drawings and the colored plans", D["drawings"] and D["model_plans"] >= 6 and D["options"]["drawings"], (D["drawings"], D["model_plans"]))
z = zipfile.ZipFile(io.BytesIO(C.get(f"/api/projects/{clinic}/client/package.zip").data))
names = [n.split(" - ")[1] for n in z.namelist()]
check("the zip holds the estimate, the marked plans and the drawings", names == ["Estimate.xlsx", "Estimate.pdf", "Marked plans.pdf", "Drawings.pdf"], names)
d = pymupdf.open("pdf", z.read(z.namelist()[2]))
text = [pg.get_text() for pg in d]
flat = " ".join(" ".join(text).split())
check("the index names each line with its quantity and its sheet", "Items measured on the building's plans" in flat and "Items marked on the drawings" not in flat and "T-1" in text[0], text[0][:300])
last = [t for t in text if "TAKEOFF LEGEND" in t]
check("each sheet has a legend and its own number", len(last) >= D["model_plans"] and all(f"T-{n + 1}" in t for n, t in enumerate(last)), len(last))
check("no line of the model is said to be typed in", "Entered by the estimator" not in flat)
check("the contents of the PDF lead to the sheets", [t[1] for t in d.get_toc()][1].startswith("T-1 ") and d[d.get_toc()[1][2] - 1].get_text().count("T-1") == 1, d.get_toc()[:3])
check("the drawings are the set that was drawn", len(pymupdf.open("pdf", z.read(z.namelist()[3]))) >= 14)
J("put", f"/api/projects/{clinic}/client", {"drawings": False, "plans": False})
z = zipfile.ZipFile(io.BytesIO(C.get(f"/api/projects/{clinic}/client/package.zip").data))
check("both can be left out", len(z.namelist()) == 2, z.namelist())
bare = J("post", "/api/projects", {"name": "Bare", "kind": "building", "location": "Ridgewood, NJ"})["id"]
check("a project with no model has neither", (lambda x: (x["drawings"], x["model_plans"]))(J("get", f"/api/projects/{bare}/client")) == (False, 0))
check("and asking for its drawings says why", "drawn in BidLine" in J("get", f"/api/projects/{bare}/client/drawings.pdf", code=400)["error"])

# ---------------------------------------------------------------- a model that moved on, a line taken out
p = store.load_project(house)
p["takeoff"] = [x for x in p["takeoff"] if x["code"] != "DOOR-GARAGE" and not x["code"].startswith("CW-")]
check("a line taken out of the takeoff is no change of the model", modelmarks.count(p)["changed"] == 0 and planmarks.drawn_model(p) is not None)
out = [e for e in p["bim"]["model"]["els"] if e["kind"] == "window"][0]
p["bim"]["model"]["els"] = [e for e in p["bim"]["model"]["els"] if e["id"] != out["id"]]
said = [t for a, t in clientpack.checks(p) if a == "fix" and "has changed since its price" in t]
check("a window taken out of the model is, and the client page says so", modelmarks.count(p)["changed"] > 0 and len(said) == 1, said)
try:
    planmarks.build(p); check("plans that disagree with the price are not made", False)
except ValueError as ex:
    check("plans that disagree with the price are not made", "Send to the project" in str(ex), str(ex))

# ---------------------------------------------------------------- what Finish the estimate offers
p = store.load_project(clinic)
L = {x["code"]: x for x in finish.lines(p)}
check("a space drawn without sprinklers starts without them", not L["FP-HEAD"]["on"] and "without sprinklers" in L["FP-HEAD"]["how"] and not L["FP-DESIGN"]["on"] and L["GEN-SUPER"]["on"], L["FP-HEAD"]["how"])
q = {**p, "drawings": {**p["drawings"], "brief": {**p["drawings"]["brief"], "sprinklers": True}}}
check("one drawn with them has them", {x["code"]: x for x in finish.lines(q)}["FP-HEAD"]["on"])
U = finish.usual_out(p)
check("a clinic's list of exclusions names medical equipment and sprinklers", any(x.startswith("Exam tables") for x in U) and "Fire sprinklers" in U, U)
check("a house's does not", not any(x.startswith("Exam tables") for x in finish.usual_out(store.load_project(house))))

# ---------------------------------------------------------------- new roofing and siding on a house that stands
m = J("get", f"/api/projects/{house}/model")["model"]
m["els"] = [e for e in m["els"] if not str(e.get("type") or "").startswith("DG-SITE-")]
for e in m["els"]:
    e["phase"] = "old"
    if e["kind"] == "roof" or e.get("type") == "W-WOOD6-FC":
        e["skin"] = e["type"]
J("put", f"/api/projects/{house}/model", {"model": m})
J("post", f"/api/projects/{house}/model/send/model", {})
p = store.load_project(house)
check("a job of roofing and siding on a house is a house", finish.kind_of(p) == "house" and finish.remodel(p), finish.kind_of(p))
L = finish.lines(p)
check("it is offered what running the job takes and nothing else", {x["code"] for x in L} == {"GEN-SUPER", "GEN-TOILET", "GEN-TEMP-UTIL", "GEN-DUMPSTER", "GEN-PERMIT"} and all(x["on"] for x in L), [x["code"] for x in L])
U = finish.usual_out(p)
check("its exclusions name hidden damage, not rock or a new water service", any("hidden damage" in x for x in U) and not any("Rock" in x or "Utility" in x for x in U), U)
off = next(x for x in p["takeoff"] if x["code"] == "DEMO-INT")
check("old siding is called that", off["desc"] == "Old siding taken off", off["desc"])
G = [g["name"] for s in modelmarks.sheets(p) for g in s["groups"]]
check("the legend says new roofing and new siding", any(g.startswith("New siding") for g in G) and any(g.startswith("New roof") for g in G), G)
text = " ".join(pg.get_text() for pg in pymupdf.open("pdf", clientpack.drawings(p)))
check("its drawings tell what stands from what is new", "existing and stay" in text)

# ---------------------------------------------------------------- an opened Revit or IFC building
import bimifc, refmarks  # noqa: E402
m = bim.clean(bim.start_building("office", 80, 50, 2))
ifc = bimifc.write(m, bim.solve(m), bim.types_of(m), bim.marks(m), "2026-01-01T00:00:00").encode()


def opened(pid):
    C.post(f"/api/projects/{pid}/model/open", data={"file": (io.BytesIO(ifc), "office.ifc")})
    for _ in range(200):
        j = J("get", f"/api/projects/{pid}/model/open")
        if j["state"] != "running":
            break
        time.sleep(.1)
    u = f"/api/projects/{pid}/model"
    G = J("get", f"{u}/ref/{j['ref']}")["groups"]
    J("put", f"{u}/picks/{j['ref']}", {"picks": {g["key"]: g["suggest"] for g in G if g["suggest"]}})
    J("post", f"{u}/send/{j['ref']}", {})
    return j["ref"]


far = J("post", "/api/projects", {"name": "Opened", "kind": "building", "location": "Ridgewood, NJ"})["id"]
rid = opened(far)
p = store.load_project(far)
held, tot = {x["id"]: x["qty"] for x in p["takeoff"]}, sums(p)
off = [(i, q, tot.get(i)) for i, q in held.items() if abs(q - tot.get(i, 0)) > .02]
check("over all colored plans of an opened building each line adds up to the estimate", len(held) > 8 and not off, off or len(held))
S = modelmarks.sheets(p)
check("floors and parts of the work are apart, lowest floor first", {"walls", "frame", "roof"} <= {s["part"] for s in S} and [s["title"] for s in S][0].startswith("Level 1"), [s["title"] for s in S])
D = J("get", f"/api/projects/{far}/client")
check("the page offers its drawings and colored plans", D["drawings"] and D["model_plans"] == len(S) and not any("has changed" in x["text"] for x in D["checks"]), D["model_plans"])
b, info = clientpack.marked(p)
d = pymupdf.open("pdf", b)
last = [pg for pg in d if "TAKEOFF LEGEND" in pg.get_text()]
check("each sheet has its legend and number", len(last) >= len(S) and all(f"T-{n + 1}" in pg.get_text() for n, pg in enumerate(last)) and info["undrawn"] == 0, info)
pix = [pg.get_pixmap(dpi=40, clip=(30, 40, 890, 700)) for pg in last]
def color(x):
    a = np.frombuffer(x.samples, np.uint8).reshape(-1, 3).astype(int)
    return int((a.max(1) - a.min(1) > 40).sum())


check("and something in color on it", all(color(x) > 20 for x in pix), [color(x) for x in pix])
text = " ".join(pg.get_text() for pg in pymupdf.open("pdf", clientpack.drawings(p)))
check("its floor plans are the drawings", "plan" in text and "Objects by type" in text)
row = p["bim"]["refs"][0]
key = next(k for k, v in row["picks"].items() if v)
q = {**p, "bim": {**p["bim"], "refs": [{**row, "picks": {k: v for k, v in row["picks"].items() if k != key}}]}}
check("a type priced another way after the price was sent is a change", modelmarks.count(q)["changed"] > 0 and planmarks.drawn_model(q) is None)
said = [t for a, t in clientpack.checks(q) if a == "fix" and "no price line" in t]
check("a type without a price line is named on the client page", len(said) == 1 and len(refmarks.unpriced(q)) == len(refmarks.unpriced(p)) + 1, said)
q["bim"]["refs"][0]["picks"][key] = None
check("one left out on purpose is not", len(refmarks.unpriced(q)) == len(refmarks.unpriced(p)))
two = drawn("Both", "Doctor's office, 2,400 sf, 4 exam rooms")
opened(two)
p = store.load_project(two)
held, tot, own = {x["id"]: x["qty"] for x in p["takeoff"] if x.get("bim")}, sums(p), [s for s in modelmarks.sheets(p) if not s.get("ref")]
check("a drawn and an opened building in one project have both", own and len(modelmarks.sheets(p)) == len(own) + len(S) and all(abs(v - tot.get(i, 0)) <= .02 for i, v in held.items()), (len(own), len(S)))
b, d = clientpack.drawings(p), pymupdf.open("pdf", clientpack._own_drawings(p, modelmarks.own_model(p)))
check("and the drawings of both", len(pymupdf.open("pdf", b)) > len(d) >= 14)
for a, b, say in (({"kind": "Wall", "type": "Basic Wall:Exterior - Brick"}, "Exterior - Brick", "a type by its own name"), ({"kind": "Door", "type": "M_Single-Flush:0915 x 2134mm"}, "Single-Flush 0915 x 2134mm", "a size with its family"),
                  ({"kind": "Panel or plate", "type": "System Panel:Glazed"}, "System Panel Glazed", "one word with its family")):
    check(f"the legend names {say}", refmarks._name(a) == b, refmarks._name(a))
check("equipment is with its trade, a tree on the lot", refmarks._part({"kind": "Other object"}, {"csi": "26 24 16"}) == "power" and refmarks._part({"kind": "Equipment"}, {"csi": "23 81 46"}) == "air" and refmarks._part({"kind": "Other object"}, {"csi": "32 93 43"}) == "lot"
      and refmarks._part({"kind": "Wall"}, {"csi": "04 22 00"}) == "walls")

print("\nAll passed" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")
sys.exit(bool(FAILS))
