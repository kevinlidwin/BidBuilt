"""Trade estimators: a form per trade (MasterFormat Divisions 01-14, 21-28, 31-35) whose lines are priced like the rest
of the takeoff. Run: python tests/test_trades.py"""
import json, math, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_trades_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import engine, gc_tools, knowledge, labor, ml, scope, server, store, trades  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


near = lambda a, b, tol=1e-6: abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))
A = engine.assemblies()
T = trades.trades()
TB = {t["id"]: t for t in T}
L = labor.data()
CAT = ml.catalog()
SEED = json.load(open(os.path.join(HERE, "..", "app", "data", "knowledge", "seed.json"), encoding="utf-8"))["tables"]
F = {r["knowledge_id"]: r for r in SEED["knowledge_records"] if r.get("expr")}


def project(info=None, **kw):
    p = store.new_project({"name": "Trades test", "state": "NJ", **(info or {})})
    p["takeoff"] = []
    return p


def main():
    starter = [a for a in A.values() if a.get("starter")]
    # ---------------------------------------------------------------- coverage
    divs = [f"{d:02d}" for d in list(range(1, 15)) + [21, 22, 23, 25, 26, 27, 28, 31, 32, 33, 34, 35]]
    of = trades.csi_index()
    check("every MasterFormat division 01-14, 21-28 and 31-35 has a trade (24 is reserved)", all(of(f"{d} 00 00") or of(f"{d} 10 00") for d in divs),
          [d for d in divs if not (of(f"{d} 00 00") or of(f"{d} 10 00"))])
    check("every trade has a form with lines and a checklist", all(t["form"]["lines"] and t["quantify"] and t["watch"] and t["also_check"] for t in T),
          [t["id"] for t in T if not (t["form"]["lines"] and t["quantify"] and t["watch"] and t["also_check"])])
    check("the original 21 trade packages are all kept", {"01-general", "02-demo", "03-concrete", "03-precast", "04-masonry", "05-metals", "31-earthwork",
          "31-dewater", "31-support", "31-foundations", "31-erosion", "32-walls", "32-paving", "32-fence", "32-landscape", "33-utilities", "08-openings",
          "09-finishes", "22-plumbing", "23-hvac", "26-electrical"} <= set(TB))
    check("the trade of a MasterFormat number follows the longest prefix", (scope.trade_of_csi("28 46 00"), scope.trade_of_csi("27 15 13"), scope.trade_of_csi("26 51 00"),
          scope.trade_of_csi("07 22 00"), scope.trade_of_csi("08 41 13"), scope.trade_of_csi("08 11 13"), scope.trade_of_csi("02 82 13")) ==
          ("28-security", "27-communications", "26-electrical", "07-roofing", "08-glazing", "08-openings", "02-abatement"))
    check("fire alarm carries its MasterFormat 2018 number (28 46 00; 28 31 00 is intrusion detection)",
          A["FA-DEV"]["csi"] == "28 46 00" and CAT["fa_device"]["csi"] == "28 46 00")
    # ---------------------------------------------------------------- the starter data
    check("the program's own assemblies are kept and the new ones are all marked starter", len(A) - len(starter) == 83 and len(starter) >= 300, (len(A), len(starter)))
    check("every starter assembly says it is an assumption", all(a["basis"].startswith("Starter price") for a in starter))
    check("every assembly number is a MasterFormat section (NN NN NN)", all(re.fullmatch(r"\d\d \d\d \d\d", a["csi"]) for a in A.values()),
          [a["code"] for a in A.values() if not re.fullmatch(r"\d\d \d\d \d\d", a["csi"])])
    check("every starter assembly has a crew and hours, also marked starter", all(L["assemblies"][a["code"]].get("starter") for a in starter))
    check("crew crafts all have a reference wage; elevator, abatement and staff added from BLS May 2025",
          all(c in L["crafts"] for v in L["assemblies"].values() for c, _ in v["crew"]) and near(L["crafts"]["ELV"]["wage"], round(109910 / 2080, 4))
          and near(L["crafts"]["HAZ"]["wage"], round(49450 / 2080, 4)) and near(L["crafts"]["MGR"]["wage"], round(114990 / 2080, 4)) and L["crafts"]["MGR"].get("staff")
          and L["crafts"]["MGR"]["wage"] > L["crafts"]["SUP"]["wage"] and L["crafts"]["SUP"].get("staff"))
    rate = lambda crew: sum(s * L["crafts"][c]["wage"] * (1 + L["open_shop_burden"]) for c, s in crew)
    check("a starter assembly's reference labor $ = hours x open-shop crew rate + equipment",
          all(near(a["labor"], L["assemblies"][a["code"]]["hours"] * rate(L["assemblies"][a["code"]]["crew"]) + L["assemblies"][a["code"]]["other"], 1e-4) for a in starter))
    mats = [m for a in starter for m in a["materials"]]
    check("each starter material is one bundle in the catalog, in the assembly's unit, marked starter",
          all(CAT[m["m"]].get("starter") and m["f"] == 1 for m in mats) and all(CAT[a["materials"][0]["m"]]["unit"] == a["unit"] for a in starter if a["materials"]))
    check("the learned price model leaves the starter bundles out (it stays at the program's own materials)",
          set(ml.model_catalog()) == {k for k, m in CAT.items() if not m.get("starter")} and len(ml.model_catalog()) == 110)
    check("reading drawings still matches only the program's own assemblies", set(engine.AsmMatcher().codes) == {c for c, a in A.items() if not a.get("starter")})
    # ---------------------------------------------------------------- the forms
    keys_ok, expr_ok = True, True
    for t in T:
        ks = [d["key"] for d in t["form"]["drivers"]]
        keys_ok &= len(ks) == len(set(ks))
        for ln in t["form"]["lines"]:
            for e in [ln["qty"], ln.get("when"), ln.get("scale")] + list((ln.get("args") or {}).values()):
                if e:
                    try:
                        knowledge.parse_expr(e)
                    except ValueError:
                        expr_ok = False
    check("driver keys are unique in each form and every expression is the library's safe arithmetic", keys_ok and expr_ok)
    check("a form line that names a library formula carries that formula's current expression",
          all(ln["formula_expr"] == F[ln["formula"]]["expr"] for t in T for ln in t["form"]["lines"] if ln.get("formula")))
    check("every checklist note points to the library record that holds it",
          all(f"Bidline's note {n['note']}," in next(r for r in SEED["knowledge_records"] if r["knowledge_id"] == n["id"])["limitations"] for t in T for n in t["note_refs"]))
    errs = []
    for t in T:
        ins = {d["key"]: (3 if d.get("asm") else (d["default"] or 100)) for d in t["form"]["drivers"]}
        try:
            rows = trades.evaluate(t, ins)
            if not rows:
                errs.append((t["id"], "no lines"))
        except ValueError as e:
            errs.append((t["id"], str(e)))
    check("every form works out its lines from typical inputs", not errs, errs[:5])
    # ---------------------------------------------------------------- pricing a form
    p = project()
    lines = trades.apply(p, "07-roofing", {"shingle_plan_sf": 2400, "pitch": 6, "roof_tpo": 10000, "coping": 400, "roof_hatch": 1})
    engine.compute(p)
    got = {x["code"]: x for x in p["takeoff"]}
    sq = knowledge.evaluate(F["KNW-EST-000289"]["expr"], {"A": 2400, "r": 6}) / 100
    check("shingle squares come from the library's roof-area formula (plan area x slope factor / 100)", near(got["ROOF-SHINGLE"]["qty"], round(sq, 4), 1e-4),
          (got["ROOF-SHINGLE"]["qty"], sq))
    check("roof insulation and cover board follow the membrane area", got["ROOF-INS"]["qty"] == 10000 and got["ROOF-COVER"]["qty"] == 10000)
    check("form lines are priced, with labor hours from the crews", all(x["total"] > 0 for x in lines) and got["ROOF-TPO"]["lab_hours"] > 0)
    mf = ml.regions()["states"]["NJ"][0]
    st = CAT["tr_roof_tpo"]
    need = 10000 * 1.0
    exp = st["unit_cost"] * mf * 1.04 ** (ml.months(p["info"].get("start_date") or __import__("datetime").date.today().isoformat()) / 12 - 2.4) * (1 - 0.035 * math.log10(need))
    check("a starter material is priced at its catalog price x state factor x escalation x volume", near(got["ROOF-TPO"]["mat_unit"], round(exp, 2), 1e-2),
          (got["ROOF-TPO"]["mat_unit"], exp))
    row = next(r for r in p["trade_totals"] if r["id"] == "07-roofing")
    check("the trade's subtotal is the sum of its lines, all at starter prices but the program's own", near(row["total"], sum(x["total"] for x in lines), 1e-6)
          and row["starter_total"] > 0, row)
    n0 = len(p["takeoff"])
    trades.apply(p, "07-roofing", {"roof_tpo": 8000})
    check("applying a form again replaces its lines instead of adding to them", len([x for x in p["takeoff"] if x.get("trade_form") == "07-roofing"]) < n0
          and all(x["code"] != "ROOF-SHINGLE" for x in p["takeoff"]))
    trades.apply(p, "21-fire", {"area_sf": 13000, "coverage": 130, "fp_main": 200}, {"FP-MAIN": {"mat": 20}})
    engine.compute(p)
    fm = next(x for x in p["takeoff"] if x["code"] == "FP-MAIN")
    fh = next(x for x in p["takeoff"] if x["code"] == "FP-HEAD")
    check("sprinkler heads come from the coverage formula (ceil of area / coverage)", fh["qty"] == math.ceil(13000 / 130))
    check("a typed material price replaces only the material; labor keeps its crew hours", fm["mat_unit"] == 20 and fm["lab_unit"] > 0 and fm.get("lab_hours", 0) > 0)
    before = sorted(x["id"] for x in p["takeoff"])
    p["sheets"] = []
    engine.build_takeoff(p)
    check("form lines survive a re-read of the drawings", sorted(x["id"] for x in p["takeoff"]) == before and len(before) == 6, [x["code"] for x in p["takeoff"]])
    pk = gc_tools.packages(p)
    check("bid leveling groups a form's lines in that trade's package", set(pk) == {"07-roofing", "21-fire"} and pk["21-fire"]["name"] == "Fire suppression", sorted(pk))
    check("removing a form takes its lines out", trades.remove(p, "21-fire") == 3 and "21-fire" not in p["trade_forms"])
    try:
        trades.evaluate(TB["21-fire"], {"area_sf": 1000, "coverage": 0})
        check("a division by zero is reported on the line, not as a crash", False)
    except ValueError as e:
        check("a division by zero is reported on the line, not as a crash", "zero" in str(e), str(e))
    # ---------------------------------------------------------------- labor basis
    po = project({"state": "IL", "labor": "Open shop"})
    pp = project({"state": "IL", "county": "Cook"})
    for q in (po, pp):
        trades.apply(q, "01-general", {"weeks": 10})
        trades.apply(q, "06-wood", {"wd_wall_2x4": 1000})
        engine.compute(q)
    lo = {x["code"]: x for x in po["takeoff"]}
    lp = {x["code"]: x for x in pp["takeoff"]}
    check("prevailing wage reprices the crafts the determination covers", pp["labor"]["basis"] == "prevailing" and lp["WD-WALL-2X4"]["lab_unit"] != lo["WD-WALL-2X4"]["lab_unit"],
          (pp["labor"]["basis"], lp["WD-WALL-2X4"]["lab_unit"], lo["WD-WALL-2X4"]["lab_unit"]))
    sup = next((r for r in pp["labor"]["crafts"] if r["craft"] == "SUP"), None)
    check("superintendents and project managers stay at the staff rate under a wage determination", sup and sup["basis"] == "staff"
          and near(lp["GEN-SUPER"]["lab_unit"], lo["GEN-SUPER"]["lab_unit"], 1e-6) and not any("superintendent" in w.lower() for w in pp["labor"].get("warnings", [])),
          sup)
    # ---------------------------------------------------------------- brick veneer and clay paver lines (BIA notes BN13)
    new = ["MAS-ANCHOR", "MAS-WEEP", "BRICK-EJ", "BRICK-SILL", "MAS-MOCKUP", "SHELF-ANGLE", "CLAY-PAVER", "PAVER-SAND", "PAVER-EDGE"]
    check("the brick and paver lines are starter prices, each with a crew", all(A[c]["starter"] and A[c]["basis"].startswith("Starter price")
          and L["assemblies"][c].get("starter") for c in new))
    mas = TB["04-masonry"]
    got = {}
    for r in trades.evaluate(mas, {"brick_ven": 2000, "ven_openings": 10, "open_w": 4, "open_h": 5, "flash_thru": 150, "ven_length": 150,
                                   "ven_height": 20, "shelf_lf": 80}):
        got.setdefault(r["asm"], []).append(r)
    q = lambda c: [r["qty"] for r in got.get(c, [])]
    check("veneer anchors: net area / 2.67 SF plus openings' perimeter / 3 ft (750 + 60)", q("MAS-ANCHOR") == [810], q("MAS-ANCHOR"))
    check("lintels: (48 in + 2 x 4 in bearing) per opening, to the next inch, x 10 openings", q("STL-LINTEL") == [round(56 / 12 * 10, 4)], q("STL-LINTEL"))
    check("head and sill flashing run 8 in past each jamb, added to the base flashing typed in", q("FLASH-THRU") == [150, round(10 * (4 + 16 / 12) * 2, 4)], q("FLASH-THRU"))
    check("weeps at 24 in along the base flashing and over every head and sill", q("MAS-WEEP") == [76, 60], q("MAS-WEEP"))
    check("vertical expansion joints from the joint width and sealant (23 ft 2 in apart): 6 joints x 20 ft, plus the soft joint under 80 LF of shelf angle",
          q("BRICK-EJ") == [120, 80] and q("SHELF-ANGLE") == [80], (q("BRICK-EJ"), q("SHELF-ANGLE")))
    check("brick rowlock sills by the width of each opening", q("BRICK-SILL") == [40], q("BRICK-SILL"))
    tight = trades.evaluate(mas, {"brick_ven": 2000, "anchor_area": 2.67, "anchor_factor": 0.7})
    check("a code factor on the area per anchor raises the count (IBC wind case, 70 percent)",
          [r["qty"] for r in tight if r["asm"] == "MAS-ANCHOR"] == [math.ceil(2000 / (2.67 * 0.7) - 1e-9)])
    bare = {r["asm"] for r in trades.evaluate(mas, {"cmu_8": 1000})}
    check("with no veneer, openings or wall length typed, the new lines add nothing", not bare & set(new) and bare == {"CMU-8", "CMU-GROUT", "MAS-JR"}, bare)
    pav = {r["asm"]: r["qty"] for r in trades.evaluate(TB["32-paving"], {"clay_paver_sf": 1000, "geo_roll_w": 12.5, "paver_edge": 120})}
    check("clay pavers to order from their actual size plus joint, with 5 percent waste",
          pav.get("CLAY-PAVER") == math.ceil(1000 * 144 / (4.125 * 8.125) * 1.05 - 1e-9), pav.get("CLAY-PAVER"))
    check("bedding sand, base, fabric with 12 in laps and edge restraint follow the paver area",
          near(pav.get("PAVER-SAND", 0), round(1000 / 324 * 1.05, 4)) and pav.get("PAVE-BASE") == 1000 and near(pav.get("GEOTEX", 0), round(1000 * 12.5 / 11.5, 4))
          and pav.get("PAVER-EDGE") == 120, pav)
    pb = project()
    bl = trades.apply(pb, "04-masonry", {"brick_ven": 2000, "ven_openings": 10, "flash_thru": 150, "ven_length": 150})
    trades.apply(pb, "32-paving", {"clay_paver_sf": 1000, "paver_edge": 120})
    engine.compute(pb)
    rows = {r["id"]: r for r in pb["trade_totals"]}
    check("the new lines are priced and counted in each trade's starter total", all(x["total"] > 0 for x in pb["takeoff"])
          and rows["04-masonry"]["starter_total"] > 0 and rows["32-paving"]["starter_total"] > 0 and len(bl) == 10, (len(bl), sorted(rows)))
    # ---------------------------------------------------------------- routes
    c = server.app.test_client()
    r = c.get("/api/trades/catalog").get_json()
    check("the catalog route lists every trade with its form, checklist and spec links", len(r["trades"]) == len(T) and any(t["ufgs"] for t in r["trades"]))
    pid = c.post("/api/projects", json={"name": "Trades route test", "state": "NJ"}).get_json()["id"]
    pv = c.post(f"/api/projects/{pid}/trades/09-drywall/preview", json={"inputs": {"part_lf": 500, "part_ht": 10}}).get_json()
    check("a preview prices the lines without saving them", pv["lines"] and pv["lines"][0]["qty"] == 5000 and not store.load_project(pid).get("takeoff"))
    ap = c.post(f"/api/projects/{pid}/trades/09-drywall", json={"inputs": {"part_lf": 500, "part_ht": 10}}).get_json()
    saved = store.load_project(pid)
    check("adding a form saves its lines and the trade totals", ap["added"] == 1 and saved["takeoff"][0]["trade_form"] == "09-drywall"
          and any(x["id"] == "09-drywall" for x in saved["trade_totals"]))
    bad = c.post(f"/api/projects/{pid}/trades/21-fire", json={"inputs": {"area_sf": 100, "coverage": 0}})
    check("a form that cannot be worked out answers with the reason", bad.status_code == 400 and "zero" in bad.get_json()["error"])
    dl = c.delete(f"/api/projects/{pid}/trades/09-drywall").get_json()
    check("removing a form through the route", dl["removed"] == 1 and not store.load_project(pid)["takeoff"])
    lv = c.get(f"/api/projects/{pid}/leveling").get_json()
    check("bid leveling names include the trade packages", lv["names"].get("14-conveying") == "Conveying equipment")
    print("\n" + ("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
