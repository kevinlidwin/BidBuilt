"""Project types, grouped by build. Run: python tests/test_kinds.py
  1. New projects are offered the geotechnical types and the data center, residential & commercial, framing (FrameOps) and retail
     store builds; retail fit-out (the older takeoff-by-division type) is hidden
     (store.SHOW_RETAIL = False) and a request for it starts a retaining-wall project. An existing retail project keeps its type
     and can still be saved. A data center project keeps its type and is not read as walls.
  2. Each geotechnical type reads its drawings and soil report like retaining walls: a slope project with the Riverside set gets
     its walls, soil values and the seismic coefficient kh = 0.16 for the estimator.
  3. Switching SHOW_RETAIL back on offers retail again."""
import io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_kinds_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import engine, server, store  # noqa: E402

FAILS = []
PLANS = ["building"]                      # a house, office or other building read from its plans: first in the list
GEO = ["walls", "shoring", "foundations", "slopes", "earthwork"]
DC = ["datacenter"]
GC = ["gc"]
FR = ["framing"]
RS = ["store"]


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def main():
    c = server.app.test_client()
    k = c.get("/api/kinds").get_json()
    check("new projects are offered a building from plans, the five geotechnical types and the data center, residential & commercial, framing and retail store builds, not retail fit-out",
          [v for v, _ in k["offered"]] == PLANS + GEO + DC + GC + FR + RS
          and not k["show_retail"] and k["labels"]["retail"] == "Retail fit-out", json.dumps(k["offered"]))
    check("the types come grouped by build: from your plans, geotechnical & site, data center, residential & commercial, carpentry & framing, retail stores",
          [(b["key"], [x[0] for x in b["kinds"]]) for b in k["builds"]] == [("plans", PLANS), ("geo", GEO), ("datacenter", DC), ("gc", GC), ("framing", FR), ("store", RS)], json.dumps(k["builds"]))
    for kind, build, test in (("gc", "gc", store.is_gc), ("framing", "framing", store.is_framing), ("store", "store", store.is_store)):
        x = c.post("/api/projects", json={"name": f"a {kind} project", "kind": kind, "state": "NY"}).get_json()
        check(f"a {kind} project keeps its type, is not geotechnical and belongs to its build",
              x["info"]["kind"] == kind and not store.is_geo(kind) and test(kind) and store.build_of(kind) == build)
    d = c.post("/api/projects", json={"name": "a data center", "kind": "datacenter", "state": "VA"}).get_json()
    check("a data center project keeps its type, is not geotechnical and belongs to the data center build",
          d["info"]["kind"] == "datacenter" and not store.is_geo("datacenter") and store.is_dc("datacenter") and store.build_of("datacenter") == "datacenter")
    p = c.post("/api/projects", json={"name": "asked for retail", "kind": "retail", "state": "NJ"}).get_json()
    check("a request for a retail project starts a retaining-wall project while retail is hidden", p["info"]["kind"] == "walls")
    made = {kd: c.post("/api/projects", json={"name": f"a {kd} job", "kind": kd, "state": "NJ"}).get_json()["id"] for kd in GEO}
    lst = {x["id"]: x["kind"] for x in c.get("/api/projects").get_json()}
    check("each geotechnical type is kept and listed", all(lst[pid] == kd for kd, pid in made.items()), json.dumps(lst))
    r = c.put(f"/api/projects/{made['foundations']}/info", json={"kind": "retail", "name": "renamed"}).get_json()
    check("an existing geotechnical project cannot be switched to the hidden retail type (the rest of the edit is saved)",
          r["info"]["kind"] == "foundations" and r["info"]["name"] == "renamed")
    old = store.load_project(made["walls"])
    old["info"]["kind"] = "retail"            # as a retail project made before the change
    store.save_project(old)
    r = c.put(f"/api/projects/{old['id']}/info", json={"kind": "retail", "location": "Paramus, NJ"}).get_json()
    check("an existing retail project keeps its type and still saves", r["info"]["kind"] == "retail" and r["info"]["location"] == "Paramus, NJ")
    check("is_geo: the five types yes, retail and blank no", all(store.is_geo(x) for x in GEO) and not store.is_geo("retail") and not store.is_geo(None))

    # 2. a slope project reads the Riverside set like a wall project and picks up kh from the soil report
    pid = made["slopes"]
    files = [(io.BytesIO(open(os.path.join(HERE, f), "rb").read()), f) for f in ("Riverside_Transit_Base_Walls_and_Shoring.pdf", "Riverside_Geotechnical_Report.pdf")]
    r = c.post(f"/api/projects/{pid}/files", data={"files": files}, content_type="multipart/form-data").get_json()
    engine.process(pid)
    p = store.load_project(pid)
    W = p.get("walls") or {}
    gt = {x["name"]: x["value"] for x in W.get("inputs", []) if x["name"].startswith("GT_")}
    check("a slope project's drawings and soil report are read like a wall project's", engine.JOBS[pid]["status"] == "done" and len(W.get("walls", [])) == 4,
          f"{len(W.get('walls', []))} walls")
    check("the soil report's seismic coefficient goes to the estimator as GT_Kh = 0.16", gt.get("GT_Kh") == 0.16, json.dumps(gt))
    st = c.get(f"/api/projects/{pid}/walls").get_json()
    check("the estimator's view of the project carries the reading and the type", st["info"]["kind"] == "slopes" and st["reading"] is not None)

    # 3. retail can be switched back on
    store.SHOW_RETAIL = True
    k = c.get("/api/kinds").get_json()
    p = c.post("/api/projects", json={"name": "retail again", "kind": "retail"}).get_json()
    check("with SHOW_RETAIL on, retail fit-out is offered and kept", "retail" in [v for v, _ in k["offered"]] and p["info"]["kind"] == "retail"
          and [b["key"] for b in k["builds"]] == ["plans", "geo", "datacenter", "gc", "framing", "store", "retail"])
    store.SHOW_RETAIL = False
    print("all project type checks pass" if not FAILS else f"{len(FAILS)} FAILED")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
