"""Labor priced as hours per unit x crew wage rate, and prevailing-wage determinations by trade and county.
Run: python tests/test_labor.py"""
import io, json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_labor_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import engine, labor, ml, server, store  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


near = lambda a, b, tol=1e-6: abs(float(a) - float(b)) <= tol
A = engine.assemblies()
REG = ml.regions()
SAMPLE = open(os.path.join(HERE, "labor", "sample_wd.txt"), encoding="utf-8").read()


def priced(info, qty=10, codes=None):
    p = store.new_project({"labor_hours": "new", **info})     # a wall project starts on the old hours (test_hourfix.py)
    p["takeoff"] = [{"id": f"t{i}", "code": c, "desc": A[c]["desc"], "qty": qty, "unit": A[c]["unit"], "method": "manual", "confidence": "high"}
                    for i, c in enumerate(codes or A)]
    engine.compute(p)
    return p


def main():
    d = labor.data()
    c = server.app.test_client()
    # ---------------------------------------------------------------- the data
    check("every assembly has a crew and hours per unit", set(A) == set(d["assemblies"]), sorted(set(A) ^ set(d["assemblies"])))
    check("every crew craft has a reference wage", all(k in d["crafts"] for v in d["assemblies"].values() for k, _ in v["crew"]))
    check("crew shares add to 1", all(near(sum(s for _, s in v["crew"]), 1, 1e-5) for v in d["assemblies"].values() if v["crew"]))
    check("reference wages are BLS median annual pay / 2080", near(d["crafts"]["LAB"]["wage"], round(46680 / 2080, 4)) and near(d["crafts"]["ELE"]["wage"], round(63190 / 2080, 4))
          and d["reference"]["license"].startswith("U.S. government work"))
    seed = json.load(open(os.path.join(HERE, "..", "app", "data", "knowledge", "seed.json"), encoding="utf-8"))["tables"]
    prod = {r["productivity_id"]: r for r in seed["construction_productivity"]}
    from_table = {k: v for k, v in d["assemblies"].items() if v["basis"].startswith("Productivity table")}
    check("hours from the productivity table name rows that exist", len(from_table) >= 8 and all(v["basis"].split()[2].rstrip(":") in prod for v in from_table.values()),
          sorted(from_table))
    # worked by hand: structural excavation 520 CY per 8-hour day with 1 laborer + 1 operator = 16 / 520 h/CY
    ex = d["assemblies"]["EXC-STRUC"]
    check("structure excavation hours from the table: 16 crew-hours / 520 CY", near(ex["hours"], 16 / 520) and ex["crew"] == [["LAB", 0.5], ["OPE", 0.5]], ex)
    rb = d["assemblies"]["REBAR"]
    check("rebar hours: 4 ironworkers x 8 h / (1.6 ton x 2000 lb)", near(rb["hours"], 32 / 3200), rb["hours"])
    check("the part of the reference $ beyond crew wages is never negative", all(v["other"] >= 0 for v in d["assemblies"].values()))
    # ---------------------------------------------------------------- open shop: unchanged prices, now from hours x rate
    worst = 0
    for st in ("NJ", "TX", "CA"):
        p = priced({"labor": "Open shop", "state": st})
        lf = REG["states"][st][1]
        worst = max(worst, max(abs(p["unit_costs"][k][1] - A[k]["labor"] * lf) for k in A))
    check("open shop: every assembly prices exactly as before (reference $ x state factor)", worst < 1e-3, worst)
    p = priced({"labor": "Union / prevailing wage", "state": "NJ"})
    staff = {k for k, v in d["assemblies"].items() if v["crew"] and all(d["crafts"][c].get("staff") for c, _ in v["crew"])}
    worst = max(abs(p["unit_costs"][k][1] - A[k]["labor"] * REG["states"]["NJ"][1] * REG["union_labor_multiplier"]) for k in A if not any(d["crafts"][c].get("staff") for c, _ in d["assemblies"][k]["crew"]))   # a crew with salaried staff in it is only partly union
    check("union with no county: the old state factor x union multiplier, with a note to set the county", worst < 1e-3
          and p["labor"]["basis"] == "union-factor" and any("county" in w for w in p["labor"]["warnings"]), worst)
    worst = max(abs(p["unit_costs"][k][1] - A[k]["labor"] * REG["states"]["NJ"][1]) for k in staff)
    check("salaried staff (superintendent, project manager) are not given the union multiplier", {"GEN-SUPER", "GEN-PM"} <= staff and worst < 1e-3, (sorted(staff), worst))
    L = p["labor"]
    tot = sum(x["cost"] for x in L["crafts"]) + L["other"] + L["no_crew"] + L["manual"]
    check("labor by craft adds up to the estimate's labor", near(tot, p["totals"]["labor"], 0.05), (tot, p["totals"]["labor"]))
    lab = next(x for x in L["crafts"] if x["craft"] == "LAB")
    want = sum(10 * v["hours"] * s for k, v in d["assemblies"].items() for cc, s in v["crew"] if cc == "LAB")
    check("laborer hours = qty x hours per unit x crew share, summed", near(lab["hours"], round(want, 1), 0.05), (lab["hours"], want))
    # productivity factor
    p2 = priced({"labor": "Open shop", "state": "NJ", "productivity_factor": 1.2})
    p1 = priced({"labor": "Open shop", "state": "NJ"})
    check("productivity factor 1.2 raises labor 20%", near(p2["totals"]["labor"] / p1["totals"]["labor"], 1.2, 1e-6))
    # ---------------------------------------------------------------- reading a wage determination
    w = labor.parse_wd(SAMPLE)
    K = {k["name"]: k for k in w["classes"]}
    check("determination number, state, types", w["id"] == "NJ20269999" and w["state"] == "NJ" and w["types"] == ["Building", "Heavy", "Highway"], w["types"])
    check("counties over two lines, 'Union' kept as a county", w["counties"] == ["Bergen", "Essex", "Hudson", "Morris", "Passaic", "Union"], w["counties"])
    check("effective date from the last modification", w["effective"] == "2026-02-06" and w["modification"] == 2)
    check("every rate line read (14)", len(w["classes"]) == 14, len(w["classes"]))
    check("classification name over two lines", "ASBESTOS WORKER/HEAT & FROST INSULATOR" in K and K["ASBESTOS WORKER/HEAT & FROST INSULATOR"]["crafts"] == ["INS"])
    check("grouped classifications keep their heading", "POWER EQUIPMENT OPERATOR: Group B" in K and "POWER EQUIPMENT OPERATOR: Group C (including rollers and pumps)" in K, list(K))
    check("percent fringe: 3% of $64.00 + $36.00 = $37.92", near(K["ELECTRICIAN"]["fringe"], 37.92), K["ELECTRICIAN"])
    car = next(k for k in w["classes"] if k["name"].startswith("CARPENTER"))
    check("one classification can cover two crafts (carpenter incl. drywall)", car["crafts"] == ["CAR", "DRY"], car["crafts"])
    check("footnote letters noted, not added", K["PLUMBER/PIPEFITTER"]["fringe"] == 37.0 and K["PLUMBER/PIPEFITTER"]["notes"] == ["a"])
    check("survey rate with ** read", near(K["TRUCK DRIVER: Dump Truck"]["base"], 28.0) and near(K["TRUCK DRIVER: Dump Truck"]["fringe"], 9.5))
    check("structural and reinforcing ironworkers kept apart", K["IRONWORKER, STRUCTURAL"]["crafts"] == ["IRS"] and K["IRONWORKER, REINFORCING"]["crafts"] == ["IRW"])
    for bad, why in [("Some random text $ 12.00", "no decision number"), ("General Decision Number: NJ20269999 01/02/2026\nState: New Jersey\n", "no rates")]:
        try:
            labor.parse_wd(bad)
            check(f"rejects text with {why}", False)
        except ValueError:
            check(f"rejects text with {why}", True)
    r = c.post("/api/labor/determinations/import", json={"text": "hello"})
    check("import of non-determination text answers 400 with a reason", r.status_code == 400 and "General Decision Number" in r.get_json()["error"])
    r = c.post("/api/labor/determinations/import", json={"text": SAMPLE})
    check("import through the API", r.status_code == 200 and r.get_json()["id"] == "NJ20269999")
    # ---------------------------------------------------------------- prevailing wage by county
    stat = labor.settings()["statutory_burden"]
    p = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Bergen County", "kind": "walls"})
    L = p["labor"]
    check("project in Bergen County priced with the imported determination", L["basis"] == "prevailing" and L["wd"]["id"] == "NJ20269999", L["label"])
    R = {x["craft"]: x for x in L["crafts"]}
    check("laborer rate = $45.00 x (1 + burden) + $35.00", near(R["LAB"]["rate"], round(45 * (1 + stat) + 35, 2), 0.006), R["LAB"])
    check("operator uses the first group unless one is picked", near(R["OPE"]["rate"], round(60 * (1 + stat) + 39, 2), 0.006), R["OPE"])
    # worked by hand: EXC-STRUC = hours x (0.5 LAB + 0.5 OPE) + equipment & other x NJ factor
    lf = REG["states"]["NJ"][1]
    ref = lambda k: d["crafts"][k]["wage"] * (1 + d["open_shop_burden"])
    other = 16 - (16 / 520) * (0.5 * ref("LAB") + 0.5 * ref("OPE"))
    want = (16 / 520) * (0.5 * (45 * (1 + stat) + 35) + 0.5 * (60 * (1 + stat) + 39)) + other * lf
    check("structure excavation, prevailing: hours x crew rate + equipment & other x state factor", near(p["unit_costs"]["EXC-STRUC"][1], want, 1e-3),
          (p["unit_costs"]["EXC-STRUC"][1], want))
    check("crafts the determination lacks fall back and are named in a warning", R["PNT"]["basis"] == "union factor"
          and any("painters" in x for x in L["warnings"]), L["warnings"][:1])
    pm = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Morris", "kind": "walls"}, codes=["CMU-8"])
    Rm = {x["craft"]: x for x in pm["labor"]["crafts"]}
    check("bricklayer rate for the project's county (Morris: $50.50 + $32.50)", near(Rm["BRK"]["rate"], round(50.5 * (1 + stat) + 32.5, 2), 0.006), Rm["BRK"]["source"])
    gi = [i for i, k in enumerate(labor.get_wd("NJ20269999")["classes"]) if k["name"].endswith("Group C (including rollers and pumps)")][0]
    r = c.put("/api/labor/determinations/NJ20269999", json={"picks": {"OPE": gi}})
    check("pick a classification for a craft", r.status_code == 200 and r.get_json()["picks"]["OPE"] == gi)
    p = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Bergen", "kind": "walls"}, codes=["EXC-STRUC"])
    check("the picked classification prices the operator", near({x["craft"]: x for x in p["labor"]["crafts"]}["OPE"]["rate"], round(54 * (1 + stat) + 39, 2), 0.006))
    r = c.put("/api/labor/determinations/NJ20269999", json={"picks": {"OPE": 99}})
    check("a pick that is not in the determination is refused", r.status_code == 400)
    p = priced({"labor": "Open shop", "state": "NJ", "county": "Bergen"}, codes=["EXC-STRUC"])
    check("open shop ignores the determination", p["labor"]["basis"] == "open" and near(p["unit_costs"]["EXC-STRUC"][1], 16 * lf, 1e-3))
    p = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Bergen", "wd": "none"}, codes=["EXC-STRUC"])
    check("a project can switch prevailing rates off", p["labor"]["basis"] == "union-factor")
    p = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Camden"}, codes=["EXC-STRUC"])
    check("a county no determination covers says so", p["labor"]["basis"] == "union-factor" and any("Camden" in x for x in p["labor"]["warnings"]))
    p = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Camden", "wd": "NJ20269999"}, codes=["EXC-STRUC"])
    check("a determination picked on the project is used whatever the county", p["labor"]["basis"] == "prevailing")
    # two determinations for one county: heavy for a geotechnical job, building otherwise
    heavy = SAMPLE.replace("NJ20269999", "NJ20269998").replace("Construction Types: Building, Heavy and Highway", "Construction Type: Heavy")
    heavy = heavy.replace("$ 45.00", "$ 47.00")
    c.post("/api/labor/determinations/import", json={"text": heavy})
    bld = SAMPLE.replace("Construction Types: Building, Heavy and Highway", "Construction Type: Building")
    c.post("/api/labor/determinations/import", json={"text": bld})
    pw = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Essex", "kind": "walls"}, codes=["EXC-STRUC"])
    pd = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Essex", "kind": "datacenter"}, codes=["EXC-STRUC"])
    check("heavy determination for a retaining-wall job, building for a data center",
          pw["labor"]["wd"]["id"] == "NJ20269998" and pd["labor"]["wd"]["id"] == "NJ20269999", (pw["labor"]["wd"]["id"], pd["labor"]["wd"]["id"]))
    # starter rates from the wall estimator
    p = priced({"labor": "Union / prevailing wage", "state": "NY", "county": "Kings", "kind": "walls"}, codes=["EXC-STRUC"])
    R = {x["craft"]: x for x in p["labor"]["crafts"]}
    check("Brooklyn uses the starter NYC rates (Laborers Local 731: $46.60 + $57.77)", p["labor"]["wd"]["id"] == "BL-WALLS-NYC"
          and near(R["LAB"]["rate"], round(46.60 * (1 + stat) + 57.77, 2), 0.006) and any("starter" in x for x in p["labor"]["warnings"]))
    # the starter rates are the ones in force in December 2026, the same in the rate sets and the wall estimator's window
    want = {
        "NYC": {"LAB": (46.60, 57.77), "OPX": (98.67, 40.40), "OPC": (98.93, 40.40), "CAR": (62.59, 57.84), "CEM": (59.87, 34.76),
                "IRW": (47.85, 57.11), "PDR": (62.59, 57.84), "TMS": (47.07, 61.15)},
        "NNJ": {"LAB": (52.70, 40.63), "OPX": (63.22, 42.45), "OPC": (63.22, 42.45), "CAR": (58.52, 35.25), "CEM": (49.60, 37.96),
                "IRW": (51.14, 53.17), "PDR": (55.23, 54.49), "TMS": (47.61, 47.16)},
        "BOS": {"LAB": (50.75, 30.30), "OPX": (60.83, 33.65), "OPC": (60.83, 33.65), "CAR": (63.69, 30.55), "CEM": (54.49, 39.36),
                "IRW": (58.65, 37.00), "PDR": (55.79, 34.37), "TMS": (43.12, 39.43)},
        "CHI": {"LAB": (53.00, 39.11), "OPX": (66.45, 53.05), "OPC": (67.00, 53.05), "CAR": (58.51, 46.82), "CEM": (57.10, 43.75),
                "IRW": (64.19, 48.84), "PDR": (58.51, 46.82), "TMS": (47.55, 30.19)},
        "SEA": {"LAB": (52.92, 16.70), "OPX": (65.36, 30.20), "OPC": (65.36, 30.20), "CAR": (64.32, 20.63), "CEM": (60.16, 24.52),
                "IRW": (59.93, 34.89), "PDR": (65.53, 19.13), "TMS": (57.59, 28.52)}}
    for reg, w in want.items():
        got = {x["ref"][-3:]: (x["base"], x["fringe"]) for x in labor.get_wd("BL-WALLS-" + reg)["classes"]}
        check(f"{reg} starter rates", got == w, got)
    # North Jersey building trades (Dec 25 2026): a union job no longer prices these three at the open-shop wage x 1.3
    b = {x["crafts"][0]: (x["base"], x["fringe"]) for x in labor.get_wd("BL-BLDG-NNJ")["classes"]}
    check("North Jersey building trade starter rates", {k: b.get(k) for k in ("ELE", "PLU", "SHM", "LAB", "DRY", "BRK", "PNT", "GLZ")} == {"GLZ": (51.43, 31.74), "ELE": (62.90, 62.50), "PLU": (59.57, 46.45), "SHM": (59.08, 47.06), "LAB": (52.70, 40.63), "DRY": (58.52, 35.25), "BRK": (49.60, 37.96), "PNT": (45.55, 29.86)}, b)
    pe = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Essex", "kind": "gc", "wd": "BL-BLDG-NNJ"})   # the sheet imported above is newer and would win
    Re = {x["craft"]: x for x in pe["labor"]["crafts"]}
    check("an office on the North Jersey building set prices electricians at $62.90 x (1 + burden) + $62.50", pe["labor"]["wd"]["id"] == "BL-BLDG-NNJ"
          and "ELE" in Re and near(Re["ELE"]["rate"], round(62.90 * (1 + stat) + 62.50, 2), 0.006), pe["labor"]["label"])
    pn = priced({"labor": "Union / prevailing wage", "state": "NJ", "county": "Essex", "kind": "gc", "wd": "none"})
    check("with the wage set switched off on the project, the old rule of thumb is back", pn["labor"]["basis"] == "union-factor", pn["labor"]["label"])
    walls = os.path.join(os.path.dirname(labor.__file__), "static", "walls")
    ws = load_workbook(os.path.join(walls, "template.xlsx"))["Labor Rates"]
    js = open(os.path.join(walls, "model.js"), encoding="utf-8").read()
    js_rate = lambda row, col: float(re.search(rf'"{210000 + row}{col:03d}":([\d.]+)', js)[1])
    off = [(reg, cc) for row in range(19, 59) for reg, cc in [(ws.cell(row, 2).value, ws.cell(row, 4).value)]
           if not want[reg][cc] == (ws.cell(row, 7).value, ws.cell(row, 8).value) == (js_rate(row, 7), js_rate(row, 8))]
    check("the wall window has the same 40 rates", not off, off)
    r = c.put("/api/labor/determinations/BL-WALLS-NNJ", json={"counties": "Bergen, Passaic"})
    check("counties can be added to a starter set", r.status_code == 200 and r.get_json()["counties"] == ["Bergen", "Passaic"])
    check("a starter set cannot be deleted", c.delete("/api/labor/determinations/BL-WALLS-NNJ").status_code == 404)
    check("an imported one can", c.delete("/api/labor/determinations/NJ20269998").status_code == 200 and not labor.get_wd("NJ20269998"))
    # ---------------------------------------------------------------- settings
    r = c.put("/api/labor/settings", json={"open_shop_burden": 3})
    check("a burden over 200% is refused", r.status_code == 400)
    r = c.put("/api/labor/settings", json={"wages": {"XYZ": 20}})
    check("an unknown craft is refused", r.status_code == 400)
    r = c.put("/api/labor/settings", json={"wages": {"LAB": 30}})
    check("your own wage for a craft", r.status_code == 200 and next(x for x in r.get_json()["crafts"] if x["craft"] == "LAB")["wage"] == 30)
    p = priced({"labor": "Open shop", "state": "NJ"}, codes=["DEMO-INT"])
    h = d["assemblies"]["DEMO-INT"]["hours"]
    check("labor = hours x your wage x (1 + burden) x state factor", near(p["unit_costs"]["DEMO-INT"][1], h * 30 * (1 + d["open_shop_burden"]) * lf, 1e-3),
          (p["unit_costs"]["DEMO-INT"][1], h * 30 * 1.33 * lf))
    c.put("/api/labor/settings", json={"wages": {"LAB": None}})
    check("clearing the wage puts the reference back", labor.wage("LAB") == d["crafts"]["LAB"]["wage"])
    # ---------------------------------------------------------------- the project, the page, the workbook
    p = store.new_project({"name": "Labor", "labor": "Union / prevailing wage", "state": "NJ", "kind": "walls"})
    pid = p["id"]
    items = [{"code": "EXC-STRUC", "qty": 100}, {"code": "CONC-WALL", "qty": 20}, {"code": "OTHER", "desc": "Crane day", "qty": 1, "mat_unit": 0, "lab_unit": 2500}]
    r = c.put(f"/api/projects/{pid}/takeoff", json={"items": items})
    check("takeoff saved", r.status_code == 200)
    r = c.put(f"/api/projects/{pid}/info", json={"county": "Bergen", "productivity_factor": 1.1})
    P = r.get_json()
    check("county saved on the project reprices labor", P["labor"]["basis"] == "prevailing" and P["labor"]["productivity_factor"] == 1.1)
    L = P["labor"]
    check("a hand-priced line is kept apart from the crafts", near(L["manual"], 2500, 0.01))
    check("labor by craft adds up with a hand-priced line", near(sum(x["cost"] for x in L["crafts"]) + L["other"] + L["no_crew"] + L["manual"], P["totals"]["labor"], 0.05))
    exc = next(t for t in P["takeoff"] if t["code"] == "EXC-STRUC")
    check("the takeoff line shows its crew hours per unit", near(exc["lab_hours"], 16 / 520 * 1.1, 1e-4), exc.get("lab_hours"))
    r = c.get(f"/api/projects/{pid}/labor")
    # NJ20269999 is now a building determination and the starter heavy set was given Bergen above: a wall job takes the heavy one
    check("project labor route", r.status_code == 200 and r.get_json()["wd"]["id"] == "BL-WALLS-NNJ", r.get_json().get("wd"))
    r = c.get("/api/labor").get_json()
    check("labor rates route lists crafts, determinations and every assembly's crew", len(r["assemblies"]) == len(A) and len(r["crafts"]) == len(d["crafts"])
          and any(w["id"] == "NJ20269999" for w in r["determinations"]))
    r = c.get(f"/api/projects/{pid}/export.xlsx")
    wb = load_workbook(io.BytesIO(r.data))
    lb = wb["Labor by Craft"] if "Labor by Craft" in wb.sheetnames else None
    vals = [str(c.value) for row in lb.iter_rows() for c in row if c.value is not None] if lb else []
    check("estimate workbook has a Labor by Craft sheet", lb is not None and "Laborers" in vals and "TOTAL LABOR" in vals, wb.sheetnames)
    page = c.get("/").data.decode("utf-8", "replace")
    check("main window has the Labor rates page and the takeoff labor panel", "async function vLabor" in page and "function laborPanel" in page and '["labor","Labor rates"]' in page)
    print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
