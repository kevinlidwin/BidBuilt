"""The twelve finance modules (app/finmodules.py) and the Finance window's server routes. Run: python tests/test_finmodules.py
  1. Every module runs on its example, returns what the screen draws, and cites knowledge records that exist.
  2. Each module against figures worked by hand or by a second, independent route (small cases where the answer is known).
  3. Bad input is refused with a reason.
  4. The server: the schema, a run, the overview, the project's saved inputs and the page itself."""
import json, math, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import finmodules as fm  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def near(a, b, tol=0.005):
    return a is not None and b is not None and abs(a - b) <= tol


def kpi(out, label):
    for k in out["kpis"]:
        if k["label"] == label:
            return k["value"]
    raise KeyError(label)


def main():
    # 1. shape and references
    seed = json.load(open(os.path.join(HERE, "..", "app", "data", "knowledge", "seed.json"), encoding="utf-8"))
    t = seed["tables"] if "tables" in seed else seed
    ids = {r["knowledge_id"] for r in t["knowledge_records"]}
    check("twelve modules, in the five groups the window lists", len(fm.MODULES) == 12 and
          {m["group"] for m in fm.MODULES.values()} == {"Contractor", "Development & investment", "Debt", "Risk", "Sectors"})
    for key, m in fm.MODULES.items():
        out = fm.run(key)
        ok = out["kpis"] and all({"label", "value", "fmt"} <= set(k) for k in out["kpis"]) and isinstance(out["tables"], list)
        ok = ok and all(len(r) == len(tb["cols"]) for tb in out["tables"] for r in tb["rows"])
        heads = [k["label"] for k in out["kpis"]]
        missing = [r for r in m["refs"] if r not in ids]
        check(f"{m['title']}: runs on its example, every table row fits its columns, headline '{m['headline']}' shown, {len(m['refs'])} library records exist",
              ok and m["headline"] in heads and not missing and json.dumps(out) is not None, ", ".join(missing))
    json.dumps(fm.schema())

    # 2. hand-worked results
    p = fm.run("profitability")
    check("profitability: $850,000 at 12% markup is $952,000, a 10.71% margin; burden $81,000 / 1,840 h = $44.02 and 81,000 / 56,200 - 1 = 44.13%",
          near(kpi(p, "Bid price"), 952000) and near(kpi(p, "Gross margin"), 0.12 / 1.12, 1e-12) and near(kpi(p, "Burdened labor cost"), 81000 / 1840)
          and near(kpi(p, "Labor burden markup"), 81000 / 56200 - 1, 1e-12))
    check("profitability: 7.5% overhead rate on $7.2M volume leaves $60,000 unrecovered; $900,000 / 10.71% = $8.4M revenue needed",
          near(kpi(p, "Overhead under-recovery"), 60000) and near(kpi(p, "Revenue needed for the year"), 900000 / (0.12 / 1.12)))

    b = fm.run("bid", {"estimated_cost": 1e6})
    check("bid: minimum price = 1,000,000 x 1.03 x 1.08 x 1.04 x 1.01 = 1,168,467.84", near(kpi(b, "Minimum acceptable price"), 1e6 * 1.03 * 1.08 * 1.04 * 1.01))
    check("bid: expected value = 30% x 9% x 1,112,400 - 15,000 = 15,034.80; score 3.5 -> Bid",
          near(kpi(b, "Expected value of bidding"), 0.3 * 0.09 * 1.0e6 * 1.03 * 1.08 - 15000) and kpi(b, "Weighted score") == 3.5 and kpi(b, "Recommendation") == "Bid")
    nb = fm.run("bid", {"estimated_cost": 1e6, "market_price": 1.1e6})
    check("bid: a going price under the minimum turns it to No bid", kpi(nb, "Recommendation") == "No bid")

    c = fm.run("cashflow", {"contract_value": 1000, "margin": 0.1, "months": 2, "curve": "straight", "retainage": 0.1, "pay_lag_months": 1,
                            "cost_pay_lag_months": 0, "retainage_release_months": 1, "credit_rate": 0.12})
    cum = [r[5] for r in c["tables"][0]["rows"]]
    check("cash flow: two months of $450 cost against $500 billed, 10% retained, paid a month late: -450, -450, 0, +100",
          all(near(a, b_, 1e-9) for a, b_ in zip(cum, [-450, -450, 0, 100, 100, 100])) and near(kpi(c, "Peak working capital need"), 450)
          and near(kpi(c, "Retainage held at completion"), 100) and near(kpi(c, "Cost of carrying it"), 450 * 0.01 * 2, 1e-9))

    f = fm.run("feasibility", {"loan_ltc": 0.0})
    budget = {r[0]: r[1] for r in f["tables"][0]["rows"]}
    hard = 22e6
    check("feasibility without a loan: TDC = 3M land + 22M hard + 4.4M soft + 1.32M contingency = 30.72M, no interest",
          near(kpi(f, "Total development cost"), 3e6 + hard * 1.2 * 1.05) and near(budget["Construction interest (borrowed)"], 0))
    noi = 100000 * 0.93 * 34 - 100000 * 11
    check("feasibility: NOI 3,162,000 - 1,100,000 = 2,062,000; yield on cost NOI / TDC; residual land at 15% on cost",
          near(kpi(f, "Stabilized NOI"), noi) and near(kpi(f, "Yield on cost"), noi / (3e6 + hard * 1.26), 1e-12)
          and near(kpi(f, "Residual land value"), noi / 0.055 * 0.97 / 1.15 - hard * 1.26))
    f2 = fm.run("feasibility")
    tdc2 = kpi(f2, "Total development cost")
    loan = {r[0]: r[1] for r in f2["tables"][1]["rows"]}["Construction loan"]
    check("feasibility with a loan: the loan is 65% of the total cost including its own interest and fee", near(loan, 0.65 * tdc2, 0.01))

    k = 0.065 / 12 / (1 - (1 + 0.065 / 12) ** -360) * 12
    check("feasibility, front door (MIT 11.431J lecture 15): rent = (TDC x 65% x constant x 1.25 + expenses) / 93% / SF",
          near(kpi(f2, "Rent needed for the permanent loan"), (tdc2 * 0.65 * k * 1.25 + 1.1e6) / 0.93 / 100000, 1e-9))
    fn = fm.run("feasibility", {"loan_ltc": 0, "build_months": 12, "value_rate": 0, "cost_rate": 0})
    check("feasibility: with zero discount rates the development NPV is net value less cost",
          near(kpi(fn, "Development NPV"), kpi(fn, "Stabilized value") * 0.97 - kpi(fn, "Total development cost"), 0.01))
    i0 = fm.run("investment", {"price": 1000, "noi1": 100, "noi_growth": 0, "exit_cap": 0.10, "sale_cost": 0, "buy_cost": 0, "ltv": 0, "hold_years": 5})
    check("investment: $1,000 bought at a 10% cap, flat NOI, sold at 10%: IRR exactly 10%, NPV 0 at 10%, levered = unlevered without a loan",
          near(kpi(i0, "Unlevered IRR"), 0.10, 1e-9) and near(kpi(i0, "Levered IRR"), 0.10, 1e-9) and near(fm.run("investment", {"price": 1000, "noi1": 100, "noi_growth": 0, "exit_cap": 0.10, "sale_cost": 0, "buy_cost": 0, "ltv": 0, "hold_years": 5, "discount_rate": 0.10})["kpis"][2]["value"], 0, 1e-6)
          and near(kpi(i0, "Equity multiple"), 1.5, 1e-9))

    cf = fm.run("confin")
    rows = cf["tables"][0]["rows"]
    total = kpi(cf, "Total project cost")
    check("construction financing: the loan ends exactly at its commitment, 65% of total cost with interest and fee",
          near(rows[-1][5], kpi(cf, "Loan commitment"), 0.01) and near(kpi(cf, "Loan commitment"), 0.65 * total, 0.01))
    check("construction financing: equity is spent before the first loan dollar, and interest is 8%/12 of each opening balance",
          all(r[3] < 0.005 for r in rows if r[2] < r[1] - 0.005 and r is rows[0]) and all(near(rows[t][4], rows[t - 1][5] * 0.08 / 12, 1e-6) for t in range(1, len(rows)))
          and near(sum(r[4] for r in rows), kpi(cf, "Interest reserve (capitalized)"), 0.01))

    d = fm.run("debt")
    const = 0.065 / 12 / (1 - (1 + 0.065 / 12) ** -360) * 12
    check("debt: LTC binds at 13.0M; 14.0M has DSCR 1.5M / (14M x 7.585%) = 1.41 and fails LTC only",
          near(kpi(d, "Maximum loan"), 13e6) and near(kpi(d, "DSCR"), 1.5e6 / (14e6 * const), 1e-9)
          and [r[3] for r in d["tables"][0]["rows"]] == ["Fail", "Pass", "Pass", "Pass"])
    pgi = (1.5e6 + 9e5) / 0.93
    check("debt: break-even ratio (MIT 11.431J lecture 12) = (debt service + expenses) / potential gross income",
          near(kpi(d, "Break-even ratio"), (14e6 * const + 9e5) / pgi, 1e-12))
    d3 = fm.run("debt", {"stage": "land", "max_ltv": 0.7})
    check("debt: an LTV above the OCC supervisory limit for raw land (65%) is flagged", kpi(d3, "Supervisory LTV limit") == 0.65 and any("supervisory" in x for x in d3["notes"]))
    d2 = fm.run("debt", {"noi": 1e6, "requested_loan": 0})
    check("debt: with a weaker NOI the DSCR test binds: 1,000,000 / (1.25 x constant)", near(kpi(d2, "Maximum loan"), 1e6 / (1.25 * const), 0.01))

    fixed = {f"{k}_{s}": v for k, v in zip(["site", "struct", "mep", "finish", "gc"], [1, 2, 3, 4, 5]) for s in ("low", "ml", "high")}
    fixed.update({"ev1_prob": 1, "ev1_impact": 7, "ev2_prob": 0, "ev2_impact": 100, "ev3_prob": 0, "ev3_impact": 100})
    r = fm.run("risk", fixed)
    check("risk: with no spread and one certain event the P80 is exactly 15 + 7 = 22", near(kpi(r, "P80"), 22, 1e-9) and near(kpi(r, "Contingency to that confidence"), 7, 1e-9))
    r1, r2 = fm.run("risk"), fm.run("risk")
    tri_mean = (1.6 + 1.8 + 2.3 + 4.2 + 4.5 + 5.2 + 3.0 + 3.3 + 4.1 + 2.0 + 2.2 + 2.6 + 1.1 + 1.2 + 1.5) * 1e6 / 3 + 0.25 * 4e5 + 0.15 * 6e5 + 0.4 * 2.5e5
    check("risk: the same seed gives the same answer, and the simulated mean is within 0.5% of the exact triangular mean plus EMV",
          r1 == r2 and abs(kpi(r1, "Mean") / tri_mean - 1) < 0.005, f"{kpi(r1, 'Mean'):,.0f} vs {tri_mean:,.0f}")

    j = fm.run("jv", {"lp_share2": 0.9, "lp_share3": 0.9})
    check("joint venture: when every tier splits like the capital, LP, GP and project IRRs are equal",
          near(kpi(j, "LP IRR"), kpi(j, "Project equity IRR"), 1e-7) and near(kpi(j, "GP IRR"), kpi(j, "Project equity IRR"), 1e-7) and near(kpi(j, "GP promote"), 0, 0.01))
    j2 = fm.run("jv")
    check("joint venture: the promote gives the GP a higher return than the LP", kpi(j2, "GP IRR") > kpi(j2, "LP IRR") and kpi(j2, "GP promote") > 0)

    dc = fm.run("datacenter", {"it_mw": 10, "phases": 1, "cost_per_mw": 10e6, "land_site": 5e6, "pue": 1.5, "utilization": 0.8, "power_price": 0.1})
    check("data center: 10 MW at $10M/MW plus $5M land = $105M, $10.5 per watt; power 10,000 kW x 8,760 h x 0.8 x 1.5 x $0.10 = $10,512,000",
          near(kpi(dc, "Total capital"), 105e6) and near(kpi(dc, "Cost per watt"), 10.5, 1e-12) and near(kpi(dc, "Power cost at full load"), 10512000, 0.01))
    check("data center: the PUE is set against the DOE guide's 1.6 / 1.4 / 1.1 benchmarks", any("'good' (1.4)" in x for x in fm.run("datacenter")["notes"]))
    dcp = fm.run("datacenter", {"phases": 3})
    check("data center: phases add megawatts one year apart", [r[2] for r in dcp["tables"][0]["rows"]][:5] == [0, 8, 16, 24, 24])

    hc = fm.run("civil", {"gearing": 1.0})
    dscr = [row[6] for row in hc["tables"][0]["rows"] if row[6] is not None]
    check("heavy civil: sculpted debt with no gearing cap holds every year's DSCR, and the LLCR, at the 1.30 target",
          all(near(x, 1.3, 1e-9) for x in dscr) and near(kpi(hc, "Loan life cover ratio"), 1.3, 1e-9) and near(kpi(hc, "Minimum DSCR"), 1.3, 1e-9))
    need = kpi(fm.run("civil"), "Availability payment for the target return")
    check("heavy civil: at the solved availability payment the equity IRR is the 10% target",
          near(kpi(fm.run("civil", {"availability_payment": need}), "Equity IRR"), 0.10, 1e-6))

    e = fm.run("exit")
    check("exit: selling now nets 1.8M / 6% x 98% - 15M = 14.4M", near(kpi(e, "Sell now, net to equity"), 14.4e6))
    be = kpi(e, "Break-even exit cap")
    e2 = fm.run("exit", {"exit_cap": be})
    check("exit: at the break-even exit cap, holding is worth exactly what selling now is", near(kpi(e2, "Hold, present value"), kpi(e2, "Sell now, net to equity"), 0.5))
    check("exit: the return from holding is the IRR of giving up today's sale proceeds", kpi(e, "Return from holding") < 0.10 and kpi(e, "Best option") == "Sell now")

    # 3. bad input
    for label, key, ins in [("text where a number belongs", "debt", {"noi": "lots"}), ("an unknown choice", "cashflow", {"curve": "zigzag"}),
                            ("scores outside 1-5", "bid", {"score_fit": 9}), ("a high below the most likely", "risk", {"mep_high": 1}),
                            ("a debt tenor longer than the concession", "civil", {"debt_tenor": 40})]:
        try:
            fm.run(key, ins)
            check(f"refuses {label}", False)
        except ValueError as ex:
            check(f"refuses {label}", True, str(ex))

    # 4. the server
    os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_finmodules_test_")
    import server  # noqa: E402
    import store  # noqa: E402
    cl = server.app.test_client()
    s = cl.get("/api/finance/modules").get_json()
    check("GET /api/finance/modules lists the twelve with their inputs in order and the names of the records they use",
          len(s["modules"]) == 12 and all(m["inputs"] and m["order"] == list(fm.MODULES[m["key"]]["inputs"]) for m in s["modules"])
          and s["modules"][0]["ref_names"]["KNW-EST-000009"] == "Markup on cost and margin on price")
    rr = cl.post("/api/finance/run/debt", json={"inputs": {"noi": 1e6, "requested_loan": 0}})
    check("POST /api/finance/run/debt runs with the inputs given", rr.status_code == 200 and near(kpi(rr.get_json(), "Maximum loan"), 1e6 / (1.25 * const), 0.01))
    bad = cl.post("/api/finance/run/debt", json={"inputs": {"noi": "x"}})
    check("a bad input is a 400 with a reason; an unknown module a 404", bad.status_code == 400 and "number" in bad.get_json()["error"]
          and cl.post("/api/finance/run/nope", json={}).status_code == 404)
    ov = cl.post("/api/finance/overview", json={"inputs": {"bid": {"score_fit": 9}}}).get_json()
    check("POST /api/finance/overview: a headline for every module, and the error for one whose inputs fail",
          len(ov) == 12 and "error" in ov["bid"] and ov["debt"]["label"] == "Maximum loan")
    pr = store.new_project({"name": "Finance test", "kind": "gc"})
    pid = pr["id"] if isinstance(pr, dict) else pr
    put = cl.put(f"/api/projects/{pid}/finance/state", json={"inputs": {"debt": {"noi": 1e6, "bogus": 3}, "nope": {"a": 1}}})
    got = cl.get(f"/api/projects/{pid}/finance").get_json()
    check("a project keeps its finance inputs (known modules and inputs only)", put.status_code == 200 and got["state"]["inputs"] == {"debt": {"noi": 1e6}})
    page = cl.get("/finance/")
    js = cl.get("/finance/app.js")
    check("the Finance window and its script are served", page.status_code == 200 and b"Finance" in page.data and js.status_code == 200 and b"/api/finance/run/" in js.data)
    main_page = open(os.path.join(HERE, "..", "app", "static", "index.html"), encoding="utf-8").read()
    check("Bidline's start screen and every project link to Finance", main_page.count('"finance","Finance"') == 2)

    print(f"\n{len(FAILS)} FAILED" if FAILS else "\nALL PASS")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
