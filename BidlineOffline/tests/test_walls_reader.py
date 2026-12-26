"""Checks the retaining-wall reader against two sample sets with known answers. Run: python tests/test_walls_reader.py
  1. sample_wall_plans.pdf + sample_geotech_report.pdf: callouts, TW/BW spots on the plan, a schedule with heights.
  2. sample_wall_profiles.pdf: a schedule without average heights, wall profiles with TW/BW at each station,
     BEGIN/END station labels, shoring given by stations, and a two-page soil report.
  3. The four example plan sets (make_example_plans.py), each a drawing set plus its separate geotechnical report: every
     wall's length, heights and cut/fill against the drawn profiles, plus rail, lagging, shoring, trees, pavement, the soil
     values the report states and the Geotechnical Check inputs."""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import store, engine, walls

def read(files):
    p = store.new_project({"name": "reader test", "state": "NJ", "start_date": "2027-03-01", "kind": "walls"})
    for i, f in enumerate(files):
        shutil.copy(os.path.join(HERE, f), store.project_path(p["id"], "files", f"f{i}.pdf"))
        p["files"].append({"name": f, "stored": f"f{i}.pdf", "size": 0})
    p["sheets"] = engine.ingest(p, p["id"])
    return walls.combine(p)

def check(name, R, want_walls, want_soil, flags=(), unchanged=()):
    bad = []
    by = {w["id"]: w for w in R["walls"]}
    for wid, e in want_walls.items():
        w = by.get(wid)
        if not w:
            bad.append(f"{wid} not found"); continue
        for k, v in e.items():
            got = w.get(k)
            ok = abs((got or 0) - v) <= 0.05 if isinstance(v, (int, float)) and not isinstance(v, bool) else got == v
            if not ok:
                bad.append(f"{wid} {k}: read {got!r}, expected {v!r}")
    soil = {s["key"]: s["value"] for s in R.get("soil", [])}
    for k, v in want_soil.items():
        if soil.get(k) != v:
            bad.append(f"soil {k}: read {soil.get(k)!r}, expected {v!r}")
    scope = {x["no"]: x for x in R["scope"]}
    for no in flags:
        if no not in scope:
            bad.append(f"scope item {no} not flagged")
    for no in unchanged:
        if no in scope and scope[no]["status"] not in (None, scope[no]["current"]):
            bad.append(f"scope item {no} changed to {scope[no]['status']} although the plans say it is not required")
    print(f"{name}: {len(R['walls'])} walls, {len(R['scope'])} scope items, {len(R.get('soil', []))} soil values, {len(R['questions'])} questions")
    for b in bad:
        print("   MISMATCH", b)
    return len(bad)

def main():
    for gen in ("make_sample_wall_plans.py", "make_sample_wall_profiles.py"):
        if gen == "make_sample_wall_plans.py" and os.path.exists(os.path.join(HERE, "sample_wall_plans.pdf")):
            continue
        if gen == "make_sample_wall_profiles.py" and os.path.exists(os.path.join(HERE, "sample_wall_profiles.pdf")):
            continue
        os.system(f'"{sys.executable}" "{os.path.join(HERE, gen)}"')
    n = check("Sample 1 (plans + callouts)", read(["sample_wall_plans.pdf", "sample_geotech_report.pdf"]), {
        "RW-1": {"type": "CIP Cantilever", "length": 420, "avg_ht": 12, "max_ht": 16, "cond": "Cut", "shoring_lf": 80},
        "RW-2": {"type": "SRW / Geogrid (MSE)", "length": 640, "avg_ht": 8, "max_ht": 11, "cond": "Fill"},
        "RW-3": {"type": "Soldier Pile & Lagging", "length": 260, "avg_ht": 14, "max_ht": 17, "cond": "Cut", "rail": "Yes", "lagging": "Precast"},
        "RW-4": {"type": "Modular Block Gravity", "length": 300, "avg_ht": 6, "max_ht": 8, "cond": "Fill"}},
        {"groundwater": [8.0, 12.0], "rock": 18.0, "bearing": 3000, "frost": 42.0, "site_class": "D", "osha": "C"})
    E = json.load(open(os.path.join(HERE, "sample_wall_profiles_expected.json")))
    kmap = {"type": "type", "length": "length", "avg_h": "avg_ht", "max_h": "max_ht", "cut_fill": "cond", "rail": "rail",
            "lagging": "lagging", "temp_support": "shoring_lf", "trees": "trees", "pavement": "pave_sf"}
    want = {wid: {kmap[k]: v for k, v in e.items() if k in kmap} for wid, e in E["walls"].items()}
    G = E["geotech"]
    n += check("Sample 2 (profiles + stations)", read(["sample_wall_profiles.pdf"]), want,
               {"groundwater": G["groundwater_ft"], "rock": G["rock_ft"], "bearing": G["bearing_psf"], "phi": G["phi_deg"],
                "gamma": G["unit_weight_pcf"], "frost": float(G["frost_in"]), "osha": G["osha_type"], "reuse_no": False},
               flags=E["scope_flags"], unchanged=E["not_flagged"])
    # Geotechnical Check inputs (estimating workbook v1.6): the design values each soil report states, routed by their wording
    for nm_, files, want in (("Sample 1", ["sample_wall_plans.pdf", "sample_geotech_report.pdf"], {"GT_G1": 125, "GT_G2": 125, "GT_Qall": 3000, "GT_Dw": 8.0}),
                             ("Sample 2", ["sample_wall_profiles.pdf"], {"GT_Qall": 3000, "GT_Dw": 8.0})):
        got = {x["name"]: x["value"] for x in read(files)["inputs"] if x["name"].startswith("GT_")}
        if got != want:
            n += 1
            print("   GEOTECH INPUTS", nm_, got, "expected", want)
    # the four example plan sets the installer puts in 'Example plan sets' (drawn by make_example_plans.py): the walls'
    # drawn geometry from example_plans_expected.json, plus what else the reader should find on each set
    if not os.path.exists(os.path.join(HERE, "example_plans_expected.json")):
        os.system(f'"{sys.executable}" "{os.path.join(HERE, "make_example_plans.py")}" "{HERE}"')
    X = json.load(open(os.path.join(HERE, "example_plans_expected.json")))
    more = {
        "Harborview_Retaining_Walls.pdf": (
            {"RW-1": {"type": "CIP Cantilever", "shoring_lf": 140}, "RW-2": {"type": "SRW / Geogrid (MSE)", "trees": 9, "pave_sf": 1200},
             "RW-3": {"type": "Soldier Pile & Lagging", "rail": "Yes", "lagging": "Precast"}, "RW-4": {"type": "Modular Block Gravity"},
             "RW-5": {"type": "CIP Cantilever"}},
            {"groundwater": [6.0, 10.0], "rock": 22.0, "bearing": 3500, "phi": 32, "gamma": 120, "efp": 37, "mu": 0.45, "frost": 36.0,
             "site_class": "D", "osha": "C", "reuse_no": False},
            {"GT_Phi1": 32, "GT_Phi2": 32, "GT_Qall": 3500, "GT_EFP": 37, "GT_Mu": 0.45, "GT_Dw": 6.0}),
        "Route23_Interchange_Retaining_Walls.pdf": (     # walls drawn side by side with stationing that runs on from wall to wall
            {"RW-11": {"type": "SRW / Geogrid (MSE)"}, "RW-12": {"type": "CIP Cantilever", "trees": 14, "pave_sf": 2400},
             "RW-13": {"type": "Soldier Pile & Lagging", "lagging": "Precast", "rail": "No"}, "RW-14": {"type": "CIP Cantilever"}},
            {"groundwater": [12.0, 15.0], "rock": 18.0, "bearing": 6000, "efp": 35, "mu": 0.45, "phi": 34, "gamma": 125, "frost": 36.0,
             "site_class": "C", "osha": "B", "reuse_no": False},
            {"GT_Phi1": 34, "GT_G1": 125, "GT_Qall": 6000, "GT_EFP": 35, "GT_Mu": 0.45, "GT_Dw": 12.0}),
        "Lakeview_Townhomes_Site_Walls.pdf": (           # clay given as an undrained shear strength (phi = 0), perched water
            {"RW-1": {"type": "SRW / Geogrid (MSE)"}, "RW-2": {"type": "Modular Block Gravity"}, "RW-3": {"type": "Modular Block Gravity"}},
            {"groundwater": [4.0, 6.0], "bearing": 2500, "coh": 1500, "efp": 45, "mu": 0.3, "phi": 32, "gamma": 125, "frost": 42.0, "osha": "B",
             "site_class": "D", "reuse_no": False},
            {"GT_Phi1": 32, "GT_G1": 125, "GT_Qall": 2500, "GT_EFP": 45, "GT_Mu": 0.3, "GT_C2": 1500, "GT_Phi2": 0, "GT_Dw": 4.0}),
        "Riverside_Transit_Base_Walls_and_Shoring.pdf": (
            {"RW-21": {"type": "Soldier Pile & Lagging", "rail": "Yes", "lagging": "Precast"}, "RW-22": {"type": "CIP Cantilever", "shoring_lf": 260},
             "RW-23": {"type": "CIP Cantilever"}, "RW-24": {"type": "SRW / Geogrid (MSE)"}},
            {"groundwater": [5.0, 8.0], "bearing": 4000, "phi": 34, "gamma": 125, "efp": 35, "mu": 0.45, "frost": 12.0, "site_class": "D",
             "osha": "C", "reuse_no": False, "kh": 0.16},
            {"GT_Phi1": 34, "GT_Phi2": 34, "GT_G1": 125, "GT_G2": 125, "GT_Qall": 4000, "GT_EFP": 35, "GT_Mu": 0.45, "GT_Dw": 5.0, "GT_Kh": 0.16})}
    for f, k in X.items():
        walls_, soil_, gt_ = more[f]
        want = {wid: dict({"length": a["length"], "max_ht": a["max_h"], "avg_ht": a["avg_h"], "cond": a["cut_fill"]}, **walls_.get(wid, {}))
                for wid, a in k["walls"].items()}
        R = read([f, k["report"]])
        n += check(f"Example: {f} + {k['report']}", R, want, soil_)
        if len(R["walls"]) != len(want):
            n += 1
            print("   WALL COUNT", f, len(R["walls"]), "expected", len(want))
        got = {x["name"]: x["value"] for x in R["inputs"] if x["name"].startswith("GT_")}
        if got != gt_:
            n += 1
            print("   GEOTECH INPUTS", f, got, "expected", gt_)
    print(f"Geotechnical Check inputs: {2 + len(X)} plan sets checked")
    for st, loc, want_loc in [("NJ", "Paramus, NJ", "NJ | North New Jersey - union CBA rates"), ("NJ", "Trenton", "NJ | Trenton-Princeton"),
                              ("NY", "Brooklyn, NY", "NY | New York City (5 boroughs) - union CBA rates"),
                              ("TX", "Houston, TX", "TX | Houston-Pasadena-The Woodlands"), ("", "Denver, CO 80202", "CO | Denver-Aurora-Centennial"),
                              ("VT", "Smalltown", "VT | Statewide average (metro-weighted)"), ("WA", "Kent, WA", "WA | Seattle (King County) - union CBA rates")]:
        got = (walls.pick_location(st, loc) or {}).get("name")
        if got != want_loc:
            n += 1
            print("   LOCATION MISMATCH", st, loc, "->", got, "expected", want_loc)
    print(f"Locations: {len(walls.LOCATIONS)} in the list, 7 picks checked")
    print("All readings match the known answers." if not n else f"{n} mismatch(es).")
    return 1 if n else 0

if __name__ == "__main__":
    sys.exit(main())
