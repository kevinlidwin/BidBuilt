"""The Takeoff Workbench inside Bidline (app/workbench.py and its routes). Run: python tests/test_workbench.py
  1. The page and its libraries are served at /takeoff/.
  2. A project hands the Workbench its own plan files, and only those: no other file of the project or the computer.
  3. The Workbench's takeoff is kept in the project's folder and comes back as saved; anything else is refused.
  4. Approved measurements sent from the Workbench become measured lines of Bidline's takeoff with the same quantity;
     a cut-out comes off its area, a closed run is closed, counts are counted.
  5. Sending again replaces what was sent and leaves the estimator's own measurements alone; taking it back removes it.
  6. Nothing has to be read first: a sheet Bidline has not read is listed to hold the measurement, and reading the plans
     later leaves it on its sheet. Scales: every sent measurement keeps the scale it was measured at; a sheet Bidline has
     no scale for takes the Workbench's; where they differ it is reported, and Bidline's sheet only changes when asked.
     An unknown assembly and bad points are refused with a reason.
  7. What an item carries goes with it: a multiplier, a rise and drop, a quantity to buy (waste or a roll order) that
     replaces the assembly's own waste, and the item's own rates. Rates typed on Bidline's Takeoff tab stay.
  8. A TIFF plan is handed over as a PDF of the same pages. A save over a copy the agent server changed is refused."""
import io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_workbench_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import engine, server, store, workbench  # noqa: E402

PDF = os.path.join(HERE, "sample_floor_plan.pdf")
FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def near(a, b, tol=0.02):
    return a is not None and abs(a - b) <= tol


c = server.app.test_client()
pid = store.new_project({"name": "Workbench test", "kind": "retail", "location": "Garfield, NJ", "state": "NJ"})["id"]
base = f"/api/projects/{pid}/workbench"

# ---- 1. the page
r = c.get("/takeoff/")
check("the Workbench page is served at /takeoff/", r.status_code == 200 and b"Takeoff Workbench" in r.data and b"hostStart" in r.data)
check("/takeoff keeps the project in the address when it adds the slash", c.get("/takeoff?project=abc").headers.get("Location", "").endswith("/takeoff/?project=abc"))
for lib in ("lib/pdf.min.js", "lib/pdf.worker.min.js", "lib/exceljs.min.js", "lib/jspdf.umd.min.js", "lib/tesseract/worker.min.js"):
    r = c.get("/takeoff/" + lib)
    check(f"its library {lib} is served as JavaScript", r.status_code == 200 and "javascript" in r.headers.get("Content-Type", ""), r.headers.get("Content-Type", ""))
    r.close()

# ---- 2. the project's plans
r = c.get(base).get_json()
check("a project with no plans says so", r["files"] == [] and r["state"] is None and r["read"] is False and r["name"] == "Workbench test", str(r)[:200])
with open(PDF, "rb") as fh:
    raw = fh.read()
up = c.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(raw), "sample_floor_plan.pdf")}, content_type="multipart/form-data").get_json()
check("the plan is added to the project", up["added"] == ["sample_floor_plan.pdf"], str(up)[:200])
info = c.get(base).get_json()
stored = info["files"][0]["stored"]
check("the Workbench is handed the plan file by the name the project stores it under", len(info["files"]) == 1 and info["files"][0]["name"] == "sample_floor_plan.pdf" and info["files"][0]["size"] == len(raw))
r = c.get(f"{base}/files/{stored}")
check("the file comes back byte for byte", r.status_code == 200 and r.data == raw)
r.close()
for bad in ("project.json", "..%2Fproject.json", "nope.pdf", stored + "x"):
    check(f"a file the project does not list is not served ({bad})", c.get(f"{base}/files/{bad}").status_code == 404)
check("an unknown project is a 404", c.get("/api/projects/nope/workbench").status_code == 404)

# ---- 3. the takeoff kept with the project
check("something that is not a takeoff is refused", c.put(f"{base}/state", json={"hello": 1}).status_code == 400 and c.put(f"{base}/state", data="not json", content_type="application/json").status_code == 400)
check("nothing was written by the refused saves", not os.path.exists(workbench.state_path(pid)))
state = {"v": 1, "app": "takeoff-workbench", "name": "Workbench test", "sheets": {"f0p1": {"scale": {"upp": 1 / 18, "text": "1/4\" = 1'-0\"", "confirmed": True}}},
         "conditions": [{"id": "c1", "name": "LVT flooring", "kind": "area"}, {"id": "c2", "name": "Rubber base", "kind": "linear"}],
         "shapes": [{"id": "s1", "condId": "c1", "kind": "area", "sheetId": "f0p1", "pts": [[100, 100], [280, 100], [280, 280], [100, 280]], "approved": True},
                    {"id": "s2", "condId": "c2", "kind": "linear", "sheetId": "f0p1", "pts": [[100, 100], [280, 100]], "approved": False}],
         "hostFiles": {stored: 0}, "stamp": 1234567890}
r = c.put(f"{base}/state", json=state).get_json()
check("the takeoff is saved with the project", r.get("ok") and r["shapes"] == 2 and r["items"] == 2 and os.path.isfile(store.project_path(pid, "workbench.json")), str(r))
check("it comes back exactly as saved", c.get(base).get_json()["state"] == json.loads(json.dumps(state)))
check("a closing window can save with a POST (a beacon)", c.post(f"{base}/state", data=json.dumps(state), content_type="application/json").get_json().get("ok"))
check("asked only for the sheets, the takeoff is not sent again", c.get(base + "?brief=1").get_json()["state"] is None)
s = c.get(f"{base}/summary").get_json()
check("the Takeoff tab's summary counts items, approved and pending", s["takeoff"]["items"] == 2 and s["takeoff"]["approved"] == 1 and s["takeoff"]["pending"] == 1 and s["sent"]["measures"] == 0 and s["read"] is False, str(s))
check("project.json does not carry the Workbench takeoff", "hostFiles" not in open(store.project_path(pid, "project.json"), encoding="utf-8").read())

# ---- 6a. nothing has to be read first
SQ = [[100, 100], [280, 100], [280, 280], [100, 280]]           # 180 pt square: at 1/4" = 1'-0" (18 pt per ft) it is 10 x 10 ft
one = {"measures": [{"stored": stored, "page": 1, "kind": "area", "points": SQ, "code": "FLR-LVT", "label": "LVT flooring", "item": "c1"}],
       "items": [{"id": "c1", "name": "LVT flooring", "measured": 100.0, "unit": "SF"}], "scales": [{"stored": stored, "page": 1, "upp": 1 / 18, "text": "1/4\" = 1'-0\""}]}
r = c.post(f"{base}/send", json=one)
j = r.get_json()
p = store.load_project(pid)
check("sending before the plans are read lists the sheet and sends", r.status_code == 200 and j["added"] == 1 and len(j["listed"]) == 1 and len(p["sheets"]) == 1
      and p["sheets"][0]["id"] == "1-1" and p["sheets"][0].get("listed_only") is True and near(j["lines"][0]["bidline_base"], 100.0), str(j)[:300])
check("the listed sheet has its picture and says Bidline has not read it itself", os.path.isfile(store.project_path(pid, "sheets", "1-1.png")) and "not read" in p["sheets"][0]["notes"][0])
check("Bidline's own pages still open on a project that was only listed", c.get(f"/api/projects/{pid}").status_code == 200 and len(c.get(f"/api/projects/{pid}").get_json()["takeoff"]) == 1)
c.delete(f"{base}/send")
p = store.load_project(pid); p["sheets"] = []; store.save_project(p)        # back to unread, as the rest of this file expects
c.post(f"{base}/send", json=one)

engine.process(pid)
p = store.load_project(pid)
check("Bidline read the plan", len(p["sheets"]) >= 1 and p["sheets"][0]["file"] == "sample_floor_plan.pdf", engine.JOBS.get(pid, {}).get("error") or "")
check("reading the plans afterwards replaces the listed sheet in place: the measurement is still on it and still 100 SF",
      not p["sheets"][0].get("listed_only") and [m["sid"] for m in p["measures"] if m.get("src") == "workbench"] == [p["sheets"][0]["id"]]
      and any(t["method"] == "visual" and near(t["qty"], 100.0) for t in p["takeoff"]), str([(t["method"], t["qty"]) for t in p["takeoff"]])[:200])
c.delete(f"{base}/send")
sid = p["sheets"][0]["id"]
b = c.get(base + "?brief=1").get_json()["sheets"][0]
check("the Workbench is told each sheet's size in points, to place measurements on it", b["page"] == 1 and b["file"] == "sample_floor_plan.pdf" and b["w"] > 100 and b["h"] > 100, str(b))
own = c.post(f"/api/projects/{pid}/measures", json={"sid": sid, "kind": "count", "points": [[50, 50], [60, 60]], "code": "DOOR-HM", "label": "mine"}).get_json()
own_id = [m for m in own["measures"] if m.get("label") == "mine"][0]["id"]

# ---- 6b. scales
p = store.load_project(pid); p["sheets"][0]["ppf"] = None; p["sheets"][0]["scale"] = ""; store.save_project(p)
r = c.post(f"{base}/send", json=one).get_json()
p = store.load_project(pid)
check("a sheet Bidline has no scale for takes the Workbench's, and says where it came from", near(p["sheets"][0]["ppf"], 18, 1e-3) and "Takeoff Workbench" in p["sheets"][0]["scale"] and len(r["scale_set"]) == 1 and r["scale_differs"] == [], str(r)[:300])

# ---- 4. the same quantity on both sides
ln = r["lines"][0]
check("a 10 x 10 ft square is 100 SF in Bidline too, and is said to agree", r["added"] == 1 and near(ln["bidline_base"], 100.0) and ln["agrees"] is True and ln["problem"] == "" and ln["code"] == "FLR-LVT", str(ln))
t = [x for x in p["takeoff"] if x["code"] == "FLR-LVT" and x["method"] == "visual"]
check("it is a measured line of Bidline's takeoff, traced to its sheet", len(t) == 1 and near(t[0]["qty"], 100.0) and t[0]["trace"][0]["sid"] == sid and "LVT flooring" in t[0]["desc"], str(t)[:300])
check("it is priced like any other line", (t[0].get("total") or 0) > 0, str(t[0].get("total")))

HOLE = SQ + [SQ[0], [150, 150], [150, 186], [186, 186], [186, 150], [150, 150], SQ[0]]      # a 2 x 2 ft cut-out, the other way round
RUN = [[100, 100], [280, 100], [280, 280], [100, 280], [100, 100]]                            # a closed run: 40 LF
more = {"measures": [{"stored": stored, "page": 1, "kind": "area", "points": HOLE, "code": "FLR-LVT", "label": "LVT flooring", "item": "c1"},
                     {"stored": stored, "page": 1, "kind": "length", "points": RUN, "code": "BASE-RB", "label": "Rubber base", "item": "c2"},
                     {"stored": stored, "page": 1, "kind": "count", "points": [[120, 120], [140, 120], [160, 120]], "code": "OTHER", "label": "Floor boxes", "item": "c3"},
                     {"stored": stored, "page": 1, "kind": "length", "points": [[100, 100], [280, 100]], "code": "PART-362-2S", "conv": "9", "label": "Partition", "item": "c4"},
                     {"stored": "gone.pdf", "page": 1, "kind": "count", "points": [[1, 1]], "code": "OTHER", "label": "Lost", "item": "c5"}],
        "items": [{"id": "c1", "name": "LVT flooring", "measured": 96.0, "unit": "SF"}, {"id": "c2", "name": "Rubber base", "measured": 40.0, "unit": "LF"},
                  {"id": "c3", "name": "Floor boxes", "measured": 3, "unit": "EA"}, {"id": "c4", "name": "Partition", "measured": 10.0, "unit": "LF"}],
        "scales": one["scales"]}
r = c.post(f"{base}/send", json=more).get_json()
by = {l["id"]: l for l in r["lines"]}
check("a cut-out comes off the area it sits in (100 less 4 is 96 SF)", near(by["c1"]["bidline_base"], 96.0) and by["c1"]["agrees"], str(by["c1"]))
check("a closed run is closed (40 LF), and counts are counted", near(by["c2"]["bidline_base"], 40.0) and by["c2"]["agrees"] and by["c3"]["bidline_base"] == 3 and by["c3"]["agrees"], str(by["c2"]) + str(by["c3"]))
check("a length sent to an area assembly is turned by the height given (10 LF at 9 ft is 90 SF)", near(by["c4"]["qty"], 90.0) and by["c4"]["unit"] == "SF" and near(by["c4"]["bidline_base"], 10.0), str(by["c4"]))
check("a measurement whose file left the project is reported, not dropped in silence", r["unplaced"] == [{"why": "their plan file is no longer in this project", "count": 1}], str(r["unplaced"]))

# ---- 5. replace, keep the estimator's own, take back
p = store.load_project(pid)
sent = [m for m in p["measures"] if m.get("src") == "workbench"]
check("sending again replaced what was sent before", r["replaced"] == 1 and r["added"] == 4 and len(sent) == 4, f"replaced {r['replaced']} added {r['added']} now {len(sent)}")
check("the estimator's own measurement is still there", any(m["id"] == own_id for m in p["measures"]))
check("an item with no assembly becomes its own line under its name", any(x["code"] == "OTHER" and "Floor boxes" in x["desc"] and near(x["qty"], 3) for x in p["takeoff"]), str([x["desc"] for x in p["takeoff"]])[:300])
s = c.get(f"{base}/summary").get_json()
check("the summary says how many were sent and when", s["sent"]["measures"] == 4 and s["sent"]["at"])

# ---- 6c. a scale that differs: what is sent keeps the scale it was measured at
other = dict(one, scales=[{"stored": stored, "page": 1, "upp": 1 / 9, "text": "1/8\" = 1'-0\""}], items=[{"id": "c1", "name": "LVT flooring", "measured": 400.0, "unit": "SF"}])
other["measures"] = [dict(one["measures"][0], upp=1 / 9, scale_text="1/8\" = 1'-0\"")]
r = c.post(f"{base}/send", json=other).get_json()
p = store.load_project(pid)
check("where the scales differ the sent quantity keeps the Workbench's scale, Bidline's sheet keeps its own, and both are reported",
      near(p["sheets"][0]["ppf"], 18, 1e-3) and len(r["scale_differs"]) == 1 and r["lines"][0]["agrees"] is True and near(r["lines"][0]["bidline_base"], 400.0), str(r)[:400])
mine = [m for m in p["measures"] if m.get("src") == "workbench"][0]
check("the measurement says what scale it was measured at", "Workbench's scale" in mine.get("note", "") and near(mine["ppf"], 9, 1e-3), mine.get("note", ""))
own2 = [m for m in c.get(f"/api/projects/{pid}").get_json()["measures"] if m["id"] == own_id]
check("the estimator's own measurement on that sheet still follows Bidline's scale", len(own2) == 1 and not own2[0].get("ppf"))
r = c.post(f"{base}/send", json=dict(other, use_scale=True)).get_json()
p = store.load_project(pid)
check("asked to, Bidline's sheet takes the Workbench's scale too", near(p["sheets"][0]["ppf"], 9, 1e-3) and r["lines"][0]["agrees"] is True and near(r["lines"][0]["bidline_base"], 400.0), str(r)[:300])

# ---- 6d. refusals leave everything as it was
before = json.dumps(store.load_project(pid)["measures"], sort_keys=True)
for label, body in (("an assembly Bidline does not have", dict(one, measures=[dict(one["measures"][0], code="NOPE-1")])),
                    ("points that are not numbers", dict(one, measures=[dict(one["measures"][0], points=[[1, 2], ["x", 3], [4, 5]])])),
                    ("an area with two points", dict(one, measures=[dict(one["measures"][0], points=[[1, 2], [3, 4]])])),
                    ("a kind Bidline does not know", dict(one, measures=[dict(one["measures"][0], kind="volume")])),
                    ("nothing at all", {"measures": []})):
    rr = c.post(f"{base}/send", json=body)
    check(f"{label} is refused and nothing changes", rr.status_code == 409 and json.dumps(store.load_project(pid)["measures"], sort_keys=True) == before, str(rr.get_json()))

r = c.delete(f"{base}/send").get_json()
p = store.load_project(pid)
check("Take back removes what the Workbench sent and nothing else", r["removed"] == 1 and not any(m.get("src") == "workbench" for m in p["measures"]) and any(m["id"] == own_id for m in p["measures"])
      and not any(x["code"] == "FLR-LVT" and x["method"] == "visual" for x in p["takeoff"]), str(r))
check("the Workbench's own takeoff is untouched by sending and taking back", c.get(base).get_json()["state"]["shapes"][0]["id"] == "s1")

# ---- matching names to assemblies
g = c.post(f"{base}/suggest", json={"names": ["LVT flooring", "Rubber base", "qzxv wkjp"]}).get_json()["codes"]
check("item names are matched to assemblies, and a name that matches nothing gets none", g["LVT flooring"] == "FLR-LVT" and g["Rubber base"] == "BASE-RB" and g["qzxv wkjp"] is None, str(g))

# ---- 7. what an item carries goes with it
p = store.load_project(pid); p["sheets"][0]["ppf"] = 18.0; store.save_project(p)
RUN = [[100, 100], [280, 100]]                                   # 10 ft
carry = {"measures": [
    {"stored": stored, "page": 1, "kind": "area", "points": SQ, "code": "FLR-LVT", "label": "LVT flooring", "item": "c1", "upp": 1 / 18,
     "adj": {"times": 3, "order_k": 1.1, "why": "10.0% waste"}},
    {"stored": stored, "page": 1, "kind": "length", "points": RUN, "code": "OTHER", "label": "Conduit", "item": "c2", "upp": 1 / 18, "adj": {"extra": 12, "times": 2}},
    {"stored": stored, "page": 1, "kind": "length", "points": RUN, "code": "OTHER", "label": "Conduit", "item": "c2", "upp": 1 / 18, "adj": {"extra": 12, "times": 2}},
    {"stored": stored, "page": 1, "kind": "count", "points": [[10, 10], [20, 20]], "code": "OTHER", "label": "Floor boxes", "item": "c3", "adj": {"times": 4}}],
    "items": [{"id": "c1", "name": "LVT flooring", "measured": 100.0, "unit": "SF", "qty": 300, "order": 330, "unit_here": "SF", "material": 990.0, "labour": 450.0, "use_rates": False},
              {"id": "c2", "name": "Conduit", "measured": 20.0, "unit": "LF", "qty": 88, "order": 88, "unit_here": "LF", "material": 176.0, "labour": 264.0, "use_rates": True},
              {"id": "c3", "name": "Floor boxes", "measured": 2, "unit": "EA", "qty": 8, "order": 8, "unit_here": "EA", "material": 0, "labour": 0, "use_rates": False}], "scales": []}
r = c.post(f"{base}/send", json=carry).get_json()
by = {x["id"]: x for x in r["lines"]}
p = store.load_project(pid)
t = {x["code"] + "|" + x["desc"]: x for x in p["takeoff"] if x["method"] == "visual"}
lvt = next(x for x in p["takeoff"] if x["method"] == "visual" and x["code"] == "FLR-LVT")
check("a multiplier goes with it: 100 SF measured three times over is 300 SF to install", near(by["c1"]["bidline_base"], 100.0) and near(by["c1"]["qty"], 300.0) and near(lvt["qty"], 300.0), str(by["c1"]))
check("its waste goes as the quantity to buy: 330 SF", near(by["c1"]["order"], 330.0) and near(lvt.get("mat_qty"), 330.0) and "330.00" in lvt["basis"], lvt["basis"])
A = engine.assemblies()["FLR-LVT"]
uc = p["unit_costs"]["FLR-LVT"]
bare = sum(engine._factor(m["f"], 12) * p["mat_pred"][m["m"]][0] for m in A["materials"])
check("materials are priced on the quantity to buy with no second waste allowance, labor on the installed quantity",
      near(lvt["total"], 330 * bare + 300 * uc[1], 0.5), f"{lvt['total']} vs {330 * bare + 300 * uc[1]:.2f}")
bom = {b["key"]: b for b in p["bom"]}
first = A["materials"][0]
check("the materials list buys for 330 SF, not 300 SF plus the assembly's own waste", near(bom[first["m"]]["qty"], 330 * engine._factor(first["f"], 12), 0.02), str(bom[first["m"]]["qty"]))
con = next(x for x in p["takeoff"] if x["method"] == "visual" and "Conduit" in x["desc"])
check("a rise and drop is added to each run, then the multiplier: (10 + 12) x 2, twice, is 88 LF", near(by["c2"]["bidline_base"], 20.0) and near(by["c2"]["qty"], 88.0) and near(con["qty"], 88.0), str(by["c2"]))
check("priced at the item's own rates, the line costs in Bidline what it costs in the Workbench", near(con["total"], 440.0, 0.01) and near(by["c2"]["total"], 440.0, 0.01) and by["c2"]["cost_here"] == 440.0
      and near(con["mat_unit"], 2.0) and near(con["lab_unit"], 3.0), f"{con['total']} {con['mat_unit']} {con['lab_unit']}")
box = next(x for x in p["takeoff"] if x["method"] == "visual" and "Floor boxes" in x["desc"])
check("counts are multiplied too: 2 markers at x 4 is 8", near(box["qty"], 8.0) and near(by["c3"]["qty"], 8.0))
check("the takeoff line says what it carried", "From the Takeoff Workbench" in con["basis"] and "rise and drop" in con["basis"] and "multiplier" in lvt["basis"], con["basis"])
ms = [m for m in p["measures"] if m.get("wb_item") == "c2"]
check("each measurement says it too", all("rise and drop" in m["note"] and "x 2" in m["note"] and "own rates" in m["note"] for m in ms), ms[0]["note"])
# rates typed in Bidline for a line with no assembly stay, through a rebuild and through sending again
items = c.get(f"/api/projects/{pid}").get_json()["takeoff"]
for x in items:
    if x["id"] == box["id"]:
        x["mat_unit"], x["lab_unit"] = 25, 15
c.put(f"/api/projects/{pid}/takeoff", json={"items": items})
p = store.load_project(pid)
box = next(x for x in p["takeoff"] if x["method"] == "visual" and "Floor boxes" in x["desc"])
check("rates typed on the Takeoff tab for a measured line with no assembly are kept", near(box["mat_unit"], 25) and near(box["lab_unit"], 15) and near(box["total"], 320.0), str(box.get("total")))
r = c.post(f"{base}/send", json=carry).get_json()
p = store.load_project(pid)
box = next(x for x in p["takeoff"] if x["method"] == "visual" and "Floor boxes" in x["desc"])
check("and they are still there after sending again", near(box["total"], 320.0) and len([m for m in p["measures"] if m.get("src") == "workbench"]) == 4, str(box.get("total")))
plain = dict(one, measures=[dict(one["measures"][0], upp=1 / 18)])
r = c.post(f"{base}/send", json=plain).get_json()
p = store.load_project(pid)
lvt = next(x for x in p["takeoff"] if x["method"] == "visual" and x["code"] == "FLR-LVT")
uc = p["unit_costs"]["FLR-LVT"]
check("an item that carries nothing is priced exactly as before", lvt.get("mat_qty") is None and near(lvt["total"], 100 * (uc[0] + uc[1]), 0.5) and "From the Takeoff Workbench" not in lvt["basis"], str(lvt["total"]))
c.delete(f"{base}/send")

# ---- 7b. while Bidline is reading the plans, nothing is sent: the read saves its own copy when it ends
engine.JOBS[pid] = {"status": "running", "log": [], "progress": 10}
r = c.post(f"{base}/send", json=one)
check("a send while the plans are being read is refused with what to do, and nothing changes", r.status_code == 409 and "reading" in r.get_json()["error"]
      and not any(m.get("src") == "workbench" for m in store.load_project(pid).get("measures") or []), str(r.get_json()))
check("so is taking back", c.delete(f"{base}/send").status_code == 409)
engine.JOBS[pid]["status"] = "done"
check("once the read has finished it goes through", c.post(f"{base}/send", json=one).status_code == 200 and c.delete(f"{base}/send").get_json()["removed"] == 1)

# ---- 7c. decisions about machine-made measurements are kept in the project's folder
r = c.post(f"{base}/capture", json={"rows": [{"kind": "area", "good": True, "item": "LVT flooring", "how": "room", "file": "sample_floor_plan.pdf", "page": 1, "upp": 1 / 18, "pts": SQ},
                                              {"kind": "area", "good": False, "item": "LVT flooring", "how": "find", "pts": SQ}, {"kind": "nonsense", "good": True, "pts": SQ}, {"kind": "area", "good": "yes", "pts": SQ}]}).get_json()
cap = c.get(f"{base}/capture").get_json()
rows = [json.loads(x) for x in open(store.project_path(pid, "workbench_capture.jsonl"), encoding="utf-8")]
check("approvals and rejections are kept one line each in the project's folder, and anything malformed is left out", r["kept"] == 2 and cap["lines"] == 2 and rows[0]["good"] is True
      and rows[1]["good"] is False and rows[0]["item"] == "LVT flooring" and rows[0]["pts"][2] == [280.0, 280.0], str(r) + str(cap))
check("a capture that is not a list is refused", c.post(f"{base}/capture", json={"rows": "x"}).status_code == 400)

# ---- 8a. a TIFF plan comes as a PDF of the same pages
from PIL import Image  # noqa: E402
buf = io.BytesIO()
a, b2 = Image.new("L", (1700, 1100), 255), Image.new("L", (1100, 1700), 200)
a.save(buf, format="TIFF", save_all=True, append_images=[b2], dpi=(100, 100))
up = c.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(buf.getvalue()), "scan.tif")}, content_type="multipart/form-data").get_json()
info = c.get(base).get_json()
tif = [f for f in info["files"] if f["name"] == "scan.tif"][0]
check("a TIFF plan is marked to be opened as a PDF, a PDF is not", tif["as_pdf"] is True and [f for f in info["files"] if f["name"].endswith(".pdf")][0]["as_pdf"] is False, str(up)[:120])
r = c.get(f"{base}/files/{tif['stored']}?pdf=1")
doc = engine.pymupdf.open(stream=r.data, filetype="pdf")
src = engine.pymupdf.open(store.project_path(pid, "files", tif["stored"]))
check("its PDF has the same pages, at the size Bidline itself gives them", r.status_code == 200 and r.data[:4] == b"%PDF" and doc.page_count == 2 == src.page_count
      and all(near(doc[i].rect.width, src[i].rect.width, 0.5) and near(doc[i].rect.height, src[i].rect.height, 0.5) for i in range(2)), f"{doc[0].rect} {src[0].rect}")
r.close()
check("the copy is kept beside the project for the agent server", os.path.isfile(store.project_path(pid, "workbench_cache", tif["stored"] + ".pdf")))
tsend = {"measures": [{"stored": tif["stored"], "page": 2, "kind": "area", "points": [[0, 0], [72, 0], [72, 72], [0, 72]], "code": "OTHER", "label": "Scan area", "item": "t1", "upp": 0.1}],
         "items": [{"id": "t1", "name": "Scan area", "measured": 51.84, "unit": "SF"}], "scales": []}
r = c.post(f"{base}/send", json=tsend).get_json()
p = store.load_project(pid)
check("a measurement on page 2 of the TIFF lands on Bidline's sheet for that page", r["added"] == 1 and near(r["lines"][0]["bidline_base"], 51.84) and r["lines"][0]["agrees"]
      and [m["sid"] for m in p["measures"] if m.get("src") == "workbench"] == ["2-2"], str(r)[:300])
c.delete(f"{base}/send")

# ---- 8b. a save over a copy something else changed is refused, and hands that copy back
st = c.get(base).get_json()["state"]
st["stamp"] = 1000
check("a save that names the copy it started from is taken", c.put(f"{base}/state?base={c.get(base + '/stamp').get_json()['stamp'] or ''}", json=st).status_code == 200 and c.get(base + "/stamp").get_json()["stamp"] == 1000)
agent = json.loads(json.dumps(st)); agent["stamp"] = 2000; agent["shapes"].append(dict(agent["shapes"][0], id="fromagent", approved=False))
workbench.save_state(pid, agent)                                # the agent server writes the file directly
late = json.loads(json.dumps(st)); late["stamp"] = 3000
r = c.put(f"{base}/state?base=1000", json=late)
j = r.get_json()
check("a save that started from an older copy is refused and gets the newer one back", r.status_code == 409 and j["newer"] is True and any(x["id"] == "fromagent" for x in j["state"]["shapes"])
      and c.get(base + "/stamp").get_json()["stamp"] == 2000, str(j)[:200])
check("saved again from the newer copy, it goes through", c.put(f"{base}/state?base=2000", json=dict(agent, stamp=3000)).status_code == 200 and c.get(base + "/stamp").get_json()["stamp"] == 3000)

print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)
