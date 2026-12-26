"""The full development model's screen (app/devmodel.py, devfinance's new inputs and after-tax returns). Run: python tests/test_devmodel.py
  1. With the new inputs at their neutral values the model is still the kit's (the screen only adds after-tax columns).
  2. Each new input, worked by hand: loan fee and mortgage recording tax, property tax on cost and on value (with
     recoveries), transfer tax, rent growth (forward NOI at the sale), the interest reserve and the loan running out.
  3. Income tax: depreciation, basis, gain and recapture re-worked independently for the unlevered case; carried losses
     and losses used each year pay the same total tax at different times; the leverage break-even rate.
  4. The stress tests are relative to the case and give the kit's scenarios on the kit's example.
  5. The Monte Carlo around the case reproduces the kit's 5,000-trial experiment on the kit's example, and moves with the case.
  6. Input checks: types, ranges, unknown names; lenient cleaning for saving.
  7. The server: schema, run, simulate, saving with a project, the page and its script."""
import math, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import devfinance as df  # noqa: E402
import devmodel as dm  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def near(a, b, tol=0.01):
    return a is not None and b is not None and abs(a - b) <= tol


def raises(fn, text):
    try:
        fn()
    except (ValueError, KeyError) as e:
        return text in str(e)
    return False


def main():
    # 1. neutral values: the kit's model
    kit, kit_rows = df.development_model()
    r0 = dm.run({"income_tax": False})
    check("the screen's run with tax off is the kit's case: $9.7M cost, 30.89% equity IRR, 20.06% property IRR",
          r0["summary"]["cost"] == kit["cost"] and r0["summary"]["equity_cf"]["irr"] == kit["equity_cf"]["irr"]
          and r0["summary"]["property_cf"]["irr"] == kit["property_cf"]["irr"] and r0["summary"]["after_tax"] is None)
    r1 = dm.run({})
    cols = ["spend", "draw", "interest", "payoff", "closing", "equity_cf", "property_cf", "noi", "net_sale", "lp_cf", "gp_cf"]
    check("turning income tax on (the screen's default) leaves every pre-tax column of the ledger unchanged",
          all(x[c] == y[c] for x, y in zip(r1["rows"], kit_rows) for c in cols) and r1["summary"]["after_tax"] is not None)
    check("the screen's headline is the after-tax equity IRR, with the pre-tax one beside it",
          r1["kpis"][0]["label"] == "Equity IRR after tax" and "30.89%" in r1["kpis"][0]["sub"])

    # 2. each new input by hand
    f, rows = df.development_model(df.case({"loan_fee": 0.01, "mortgage_recording_tax": 0.0205}))
    check("loan fee 1% + recording tax 2.05% on $6M: $183,000 at closing, in the cost and paid by the equity, not in the property flow",
          near(rows[0]["financing"], 183000) and near(f["cost"], 9883000) and near(rows[0]["equity_cf"], kit_rows[0]["equity_cf"] - 183000)
          and near(rows[0]["property_cf"], kit_rows[0]["property_cf"]))
    a = df.case({"property_tax_rate": 0.012})
    f, rows = df.development_model(a)
    check("property tax 1.2% on cost: $2,000 a month on the land while building, then 1.2% of $9,724,000 a year off NOI",
          near(rows[5]["property_tax"], 2000) and near(f["cost"], 9724000) and near(f["property_tax_operating"], 116688)
          and near(f["noi"], 932000 - 116688))
    f, _ = df.development_model(df.case({"property_tax_rate": 0.012, "property_tax_recovery": 0.8}))
    check("80% of the tax billed to tenants at 95% occupancy: NOI loses only 24% of it",
          near(f["noi"], 932000 - 116688 * (1 - 0.8 * 0.95)))
    b = df.case({"property_tax_rate": 0.012, "assessed_on": "value", "assessment_ratio": 0.8})
    tax = df.operating_property_tax(b)
    check("tax on value is solved, not guessed: tax = 1.2% x 80% x (NOI after the tax) / exit cap",
          near(tax, 0.012 * 0.8 * df.stabilized_noi(b) / b["exit_cap"], 1e-6))
    f, rows = df.development_model(df.case({"transfer_tax": 0.01}))
    check("a 1% transfer tax: net sale = (1 - 2% - 1%) x $932,000 / 6.75%", near(f["net_sale"], 0.97 * 932000 / 0.0675))
    g = df.case({"rent_growth": 0.03})
    f, rows = df.development_model(g)
    fwd = 40000 * ((28 * 1.03 ** 2 + 6) * 0.95 - 9)
    check("3% rent growth: month 25 (the second year open) earns the grown rent; the sale prices the forward year's NOI",
          near(rows[25]["noi"], 40000 * ((28 * 1.03 + 6) * 0.95 - 9) / 12) and near(rows[13]["noi"], kit_rows[13]["noi"])
          and near(f["exit_noi"], fwd) and near(f["net_sale"], 0.98 * fwd / 0.0675))
    run_ir = dm.run({"interest_reserve": True})
    rows = run_ir["rows"]
    t = next(x for x in rows if 0 < x["month"] <= 12 and x["draw"] > 0 and x["closing"] < 6e6 and x["opening"] > 0)
    check("interest reserve: while the loan has room, it draws the month's interest too and the equity pays nothing",
          near(t["draw"], t["spend"] + t["interest"]) and near(t["equity_cf"], 0) and run_ir["summary"]["interest_drawn"] > 0)
    check("the $6M loan then runs out before the tenant work is paid, and the screen says how much more equity it takes",
          any("The loan runs out" in w for w in run_ir["warnings"]) and near(run_ir["summary"]["cost_shortfall"], run_ir["summary"]["interest_drawn"], 1))
    check("the sources add up to the uses", near(run_ir["summary"]["equity_first_loss_used"] + run_ir["summary"]["loan_for_cost"]
                                                 + run_ir["summary"]["cost_shortfall"], run_ir["summary"]["cost"], 0.01))

    # 3. income tax, re-worked independently (unlevered: no interest)
    s, rows = df.development_model(df.case({"income_tax": True}))
    at = s["after_tax"]
    open_m, hold = 13, 36
    basis_b = 900000 + 6000000
    dep = [0.0] * 37
    for m in range(open_m, hold + 1):
        dep[m] += basis_b / 468 * (0.5 if m in (open_m, hold) else 1)
    for x in rows:
        amt = x["ti_lc"] + x["capex"]
        if amt:
            m0 = max(x["month"], open_m)
            for m in range(m0, hold + 1):
                dep[m] += amt / 180 * (0.5 if m in (m0, hold) else 1)
    d_total = sum(dep)
    adj = 2000000 + basis_b + 800000 + 24 * 20000 / 12 - d_total
    gain = s["net_sale"] - adj
    sale_tax = d_total * (0.25 + 0.038) + (gain - d_total) * (0.20 + 0.038)
    y2 = sum(x["noi"] for x in rows if 12 <= x["month"] < 24) - sum(dep[12:24])
    y3 = sum(x["noi"] for x in rows if x["month"] >= 24) - sum(dep[24:])
    p = at["property"]
    check("unlevered: basis $6.9M (soft + hard; land is not depreciated), 39-year straight line with half months at opening and sale",
          near(p["building_basis"], basis_b) and near(p["depreciation"], d_total))
    check("unlevered: gain over the adjusted basis, recapture taxed at 28.8% and the rest at 23.8% (federal + NIIT)",
          near(p["gain"], gain) and near(p["recapture"], d_total) and near(p["tax_on_sale"], sale_tax))
    check("unlevered: each year's operating income taxed at 40.8%; the year of sale adds the sale's tax",
          near(p["schedule"][1]["tax"], y2 * 0.408) and near(p["schedule"][2]["tax"], y3 * 0.408 + sale_tax))
    e = at["equity"]
    check("levered: construction interest is capitalized into the basis and the after-tax flows are the pre-tax ones less the tax",
          near(e["capitalized_interest"], sum(x["interest"] for x in rows if x["month"] < open_m))
          and near(sum(x["after_tax_equity_cf"] for x in rows), sum(x["equity_cf"] for x in rows) - e["tax_total"]))
    check("the leverage break-even loan rate is the unlevered after-tax IRR / (1 - 40.8%)",
          near(at["leverage_break_even_rate"], p["irr"] / (1 - 0.408), 1e-12) and e["irr"] < s["equity_cf"]["irr"])
    hi_rate = {"income_tax": True, "loan_rate": 0.12}
    sc, _ = df.development_model(df.case(dict(hi_rate, passive_losses="carry")))
    so, _ = df.development_model(df.case(dict(hi_rate, passive_losses="offset")))
    ec, eo = sc["after_tax"]["equity"], so["after_tax"]["equity"]
    check("a loss year: carried to the sale it saves nothing until then; used each year it saves tax now, for the same total and a higher IRR",
          ec["schedule"][1]["tax"] == 0 and ec["schedule"][1]["suspended"] > 0 and eo["schedule"][1]["tax"] < 0
          and near(ec["tax_total"], eo["tax_total"], 0.01) and eo["irr"] > ec["irr"])
    s27, _ = df.development_model(df.case({"income_tax": True, "depreciation_years": 27.5}))
    check("a 27.5-year life (residential) takes more depreciation and leaves less tax on operations",
          s27["after_tax"]["property"]["depreciation"] > p["depreciation"] and s27["after_tax"]["property"]["schedule"][1]["tax"] < p["schedule"][1]["tax"])
    rs = dm.run({"tax_rate_state": 0.0637})
    check("a state rate is added to every rate", near(rs["summary"]["after_tax"]["rates"]["ordinary"], 0.37 + 0.038 + 0.0637, 1e-12)
          and rs["summary"]["after_tax"]["equity"]["irr"] < r1["summary"]["after_tax"]["equity"]["irr"])

    # 4. stress tests
    ks = df.scenarios()
    names = ["base", "cost", "delay", "rent", "exit", "combined"]
    check("on the kit's example the relative stresses are the kit's six scenarios",
          all(near(x["equity_irr"], ks[n][0]["equity_cf"]["irr"], 1e-9) and near(x["cost"], ks[n][0]["cost"]) for x, n in zip(r0["scenarios"], names)))
    r30 = dm.run({"rent": 30.0, "stress_rent": 0.2, "income_tax": False})
    rr = df.development_model(df.case({"rent": 24.0}))[0]
    check("the stresses follow the case: rent $30 with a 20% stress tests $24",
          r30["scenarios"][3]["name"] == "Rent -20%" and near(r30["scenarios"][3]["equity_irr"], rr["equity_cf"]["irr"], 1e-9))
    tight = dm.run({"hold_months": 17, "income_tax": False})
    check("a delay stress that runs past the sale moves the sale later for that row and says so",
          tight["scenarios"][2]["moved"] == 2 and "error" not in tight["scenarios"][2])

    # 5. Monte Carlo
    m = dm.simulate_case({"income_tax": False, "mc_trials": 5000})
    k = df.simulate(5000, 27)
    same = all(abs(m[key][q] - k[key][q]) <= 1e-6 * max(1, abs(k[key][q])) for key in ["property_npv", "equity_npv", "gross_calls", "interest"]
               for q in ("p5", "p50", "p95", "mean"))
    check("on the kit's example the Monte Carlo reproduces the kit's 5,000 trials (percentiles, means, losses, calls over $4.5M)",
          same and m["equity_npv"]["negative_fraction"] == k["equity_npv"]["negative_fraction"] and m["calls_over_limit"] == k["calls_over_4500000"])
    check("it adds IRR percentiles, a histogram of every trial and the drivers, rent and exit cap first",
          m["equity_irr"]["p5"] < m["equity_irr"]["p50"] < m["equity_irr"]["p95"] and sum(m["histogram"]["counts"]) == 5000
          and {d["driver"] for d in m["drivers"][:2]} == {"Rent", "Exit cap rate"})
    lo = dm.simulate_case({"mc_trials": 300, "rent": 25.0})
    hi = dm.simulate_case({"mc_trials": 300, "rent": 32.0})
    check("it runs around the user's case: higher rent, higher median; after-tax results when tax is on",
          hi["equity_npv"]["p50"] > lo["equity_npv"]["p50"] and "after_tax_equity_irr" in hi and hi["histogram"]["of"] == "after_tax_equity_npv")
    z = dm.simulate_case({"mc_trials": 200, "mc_rent_sd": 0.0, "mc_cap_sd": 0.0, "mc_cost_sd": 0.0, "mc_delay_short": 0, "mc_delay_long": 0, "income_tax": False})
    check("with every spread at zero each trial is the case itself", near(z["equity_npv"]["p5"], kit["equity_npv"], 1e-6) and near(z["equity_npv"]["p95"], kit["equity_npv"], 1e-6))

    # 6. input checks
    check("bad inputs are refused with the field's name",
          raises(lambda: dm.clean({"rent": "x"}), "Base rent") and raises(lambda: dm.clean({"loan_rate": 2}), "out of range")
          and raises(lambda: dm.clean({"delay": 1.5}), "whole number") and raises(lambda: dm.clean({"occupancy_ramp": [0.5, 1.2]}), "above 100%")
          and raises(lambda: dm.clean({"tiers": [{"hurdle": 0.08}]}), "Hurdles") and raises(lambda: dm.clean({"nope": 1}), "Unknown input")
          and raises(lambda: dm.clean({"assessed_on": "market"}), "choices") and raises(lambda: dm.clean({"income_tax": 1}), "yes or no"))
    check("a curve that does not add to 100 and a sale before the tenant work are refused by the model",
          raises(lambda: dm.run({"hard_curve": [50.0, 40.0]}), "100%") and raises(lambda: dm.run({"hold_months": 14}), "hold"))
    check("lenient cleaning (for saving) keeps the good inputs and drops the rest",
          dm.clean({"rent": 30, "loan_rate": 5, "x": 1, "delay": 2.0}, strict=False) == {"rent": 30.0, "delay": 2})
    w = dm.run({"tiers": [{"hurdle": 0.14, "lp_share": 0.9}, {"hurdle": 0.08, "lp_share": 0.75}]})
    check("a waterfall that cannot run leaves the rest of the model working, with a warning",
          w["summary"]["waterfall_error"] and any("hurdles must rise" in x for x in w["warnings"]) and w["summary"]["equity_cf"]["irr"] is not None
          and "lp_cf" not in w["summary"] and "lp_cf" not in w["rows"][0])

    # 7. the server
    os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_devmodel_test_")
    import server  # noqa: E402
    import store  # noqa: E402
    c = server.app.test_client()
    sch = c.get("/api/devmodel/schema").get_json()
    fields = {f["key"]: f for g in sch["groups"] for f in g["fields"]}
    check("GET /api/devmodel/schema: eleven groups, tax inputs with defaults (37%, 20%, 25%, 3.8%, 39 years)",
          len(sch["groups"]) == 11 and fields["tax_rate_ordinary"]["default"] == 0.37 and fields["tax_rate_recapture"]["default"] == 0.25
          and fields["tax_rate_niit"]["default"] == 0.038 and fields["depreciation_years"]["default"] == 39.0 and fields["income_tax"]["default"] is True
          and fields["takeout.rate"]["default"] == 0.065 and fields["mc_trials"]["default"] == 2000)
    rr = c.post("/api/devmodel/run", json={"inputs": {"property_tax_rate": 0.012}})
    d = rr.get_json()
    check("POST /api/devmodel/run: headline, ledger, yearly roll-up, stresses and uses", rr.status_code == 200 and len(d["rows"]) == 37
          and len(d["annual"]) == 3 and len(d["scenarios"]) == 6 and near(d["summary"]["noi"], 932000 - 116688) and d["annual"][2]["months"] == 13)
    br = c.post("/api/devmodel/run", json={"inputs": {}, "brief": True}).get_json()
    bad = c.post("/api/devmodel/run", json={"inputs": {"rent": "x"}})
    check("a brief run has the headline only; a bad input is a 400 with a reason",
          "rows" not in br and br["kpis"][0]["value"] > 0 and bad.status_code == 400 and "Base rent" in bad.get_json()["error"])
    sm = c.post("/api/devmodel/simulate", json={"inputs": {"mc_trials": 100}})
    check("POST /api/devmodel/simulate runs the trials asked for", sm.status_code == 200 and sm.get_json()["ran"] == 100)
    pr = store.new_project({"name": "Dev model test", "kind": "gc"})
    pid = pr["id"] if isinstance(pr, dict) else pr
    put = c.put(f"/api/projects/{pid}/finance/state", json={"inputs": {"debt": {"noi": 1e6}, "devmodel": {"tax_rate_state": 0.05, "rent": "x", "bogus": 1}}})
    got = c.get(f"/api/projects/{pid}/finance").get_json()
    check("a project keeps the model's good inputs beside the modules' (bad ones dropped) and gives its bid total",
          put.status_code == 200 and got["state"]["inputs"] == {"debt": {"noi": 1e6}, "devmodel": {"tax_rate_state": 0.05}} and "bid_total" in got)
    page, js = c.get("/finance/"), c.get("/finance/devmodel.js")
    app_js = c.get("/finance/app.js").data
    check("the Finance window loads the model's screen, lists it and routes to it",
          b"devmodel.js" in page.data and js.status_code == 200 and b"/api/devmodel/run" in js.data and b"/api/devmodel/simulate" in js.data
          and b"'devmodel'" in app_js and b"DevModel.render()" in app_js)

    print(f"\n{len(FAILS)} FAILED" if FAILS else "\nALL PASS")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
