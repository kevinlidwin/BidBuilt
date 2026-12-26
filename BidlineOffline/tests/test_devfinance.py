"""Development finance (app/devfinance.py) against the Construction Finance AI Kit's own results. Run: python tests/test_devfinance.py
  1. The kit's six scenarios: every column of every monthly ledger matches the kit's CSVs to the cent, and every summary figure
     (cost, equity, IRRs, NPVs, takeout, waterfall tiers) matches its results.json.
  2. The 5,000-trial seeded simulation reproduces the kit's percentiles exactly.
  3. The model is general: a changed assumption changes the result the way it should, and bad input is refused.
  4. The smaller calculators give the hand-worked answers.
  5. The server runs the model: GET /api/devfinance/case and POST /api/devfinance/model.
  6. The methods added from Peterson and Brueggeman & Fisher reproduce the books' own worked results.
  7. The methods added from Yescombe and Finnerty: leverage, repayment profiles, average life, fees, LDs, debt capacity,
     coverage tests, cost of capital and a one-step real option."""
import copy, csv, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import devfinance as df  # noqa: E402

KIT = os.path.join(HERE, "finance_kit")
FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def close(a, b, tol=0.005):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, dict):
        return set(a) == set(b) and all(close(a[k], b[k], tol) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= (tol if abs(float(b)) >= 1 else 1e-9)   # cents on money, 1e-9 on rates and ratios


def main():
    ref = json.load(open(os.path.join(KIT, "results.json"), encoding="utf-8"))
    runs = df.scenarios()
    for name, (summary, rows) in runs.items():
        with open(os.path.join(KIT, name + ".csv"), encoding="utf-8") as f:
            kit_rows = list(csv.DictReader(f))
        cols = list(kit_rows[0])
        worst = max(abs(float(k[c]) - float(r[c])) for k, r in zip(kit_rows, rows) for c in cols)
        check(f"{name}: all {len(kit_rows)} months x {len(cols)} columns match the kit's ledger to the cent",
              len(rows) == len(kit_rows) and all(c in rows[0] for c in cols) and worst < 0.005, f"worst difference {worst:.2e}")
        exp = copy.deepcopy(ref[name])
        exp["takeout"]["dscr_at_test_loan"] = exp["takeout"].pop("dscr_at_6m")
        got = {k: summary[k] for k in exp}
        bad = [k for k in exp if not close(got[k], exp[k])]
        check(f"{name}: every summary figure matches results.json", not bad, ", ".join(bad))
    b, c = runs["base"][0], runs["combined"][0]
    check("the headline figures: $9.70M / $10.45M cost, $3.91M / $4.81M equity, 30.89% / 0.75% IRR, $1.27M / -$1.53M NPV",
          round(b["cost"]) == 9700000 and round(c["cost"]) == 10450000 and round(b["equity_cf"]["out"], -4) == 3910000
          and round(c["equity_cf"]["out"], -4) == 4810000 and round(b["equity_cf"]["irr"], 4) == 0.3089
          and round(c["equity_cf"]["irr"], 4) == 0.0075 and round(b["equity_npv"], -4) == 1270000 and round(c["equity_npv"], -4) == -1530000)

    sim = df.simulate(5000, 27)
    check("the seeded 5,000-trial simulation reproduces the kit's percentiles and shares exactly", close(sim, ref["simulation"], 1e-6))

    # general: inputs, not constants
    hi_rate, _ = df.development_model(df.case({"loan_rate": 0.10}))
    check("a higher loan rate raises interest and lowers equity NPV", hi_rate["interest"] > b["interest"] and hi_rate["equity_npv"] < b["equity_npv"])
    three, rows3 = df.development_model(df.case({"tiers": [{"hurdle": 0.08, "lp_share": 0.90}, {"hurdle": 0.12, "lp_share": 0.80},
                                                           {"hurdle": 0.16, "lp_share": 0.70}], "residual_lp_share": 0.55}))
    check("a three-hurdle waterfall pays four tiers that add to the distributions and keeps the partners whole",
          len(three["tiers"]) == 4 and abs(math.fsum(three["tiers"]) - math.fsum(max(0, r["equity_cf"]) for r in rows3)) < 1e-4
          and all(abs(r["lp_cf"] + r["gp_cf"] - r["equity_cf"]) < 1e-5 for r in rows3))
    longer, rowsl = df.development_model(df.case({"hard_curve": [5, 10, 15, 20, 20, 15, 10, 5], "hold_months": 30}))
    check("a shorter build curve and hold change the timeline: 31 months, sale and payoff in the last one",
          len(rowsl) == 31 and rowsl[-1]["net_sale"] > 0 and rowsl[-1]["closing"] == 0 and rowsl[9]["hard"] == 0)
    for label, over in [("a hard cost curve that does not add to 100%", {"hard_curve": [50, 40]}),
                        ("a negative NOI", {"rent": 1.0}), ("a hold too short for the build", {"hold_months": 10}),
                        ("falling hurdles", {"tiers": [{"hurdle": 0.14, "lp_share": 0.9}, {"hurdle": 0.08, "lp_share": 0.75}]})]:
        try:
            df.development_model(df.case(over))
            check(f"refuses {label}", False)
        except (ValueError, ArithmeticError):
            check(f"refuses {label}", True)
    try:
        df.case({"rent_psf": 30})
        check("refuses an unknown assumption name", False)
    except KeyError:
        check("refuses an unknown assumption name", True)

    # the smaller calculators (numbers worked by hand, not the evaluation set's)
    p = df.price_at_margin(600000, 0.20)
    check("price at a 20% margin on $600k cost is $750k, profit $150k", close(p, {"price": 750000, "profit": 150000}))
    o = df.overhead_recovery(600000, 6000000, 5000000)
    check("overhead at 10% on a $5m actual base recovers $500k, $100k short", close(o["under_recovery"], 100000) and close(o["rate"], 0.1, 1e-12))
    land = df.residual_land(12000000, 0.20, 7000000, 0.04)
    check("residual land: $12m / 1.2 - $7m = $3m all in, $2,884,615.38 to the seller", close(land["seller_price"], 3000000 / 1.04))
    s = df.net_sale_proceeds(500000, 0.03, 0.065, 0.02, 4000000)
    check("net equity sale proceeds on $500k NOI, 3% growth, 6.5% cap, 2% cost, $4m payoff", close(s["equity_sale"], 515000 / 0.065 * 0.98 - 4000000))
    loan = df.loan_size(1000000, 900000, 15000000, 0.65, 1.25, 0.085, 0.10)
    check("loan size picks the lowest limit (coverage, $8,470,588.24)", loan["binding"] == "coverage" and close(loan["loan_limit"], 900000 / 1.25 / 0.085))
    i = df.interest_on_balances(100000, [50000, 50000], 0.12)
    check("interest on the actual balance path: $1,000 then $1,500", close(i["interest"], 2500))
    cert = df.pay_certificate(500000, 20000, 0.10, 400000)
    check("pay certificate: ($500k + $20k) x 90% - $400k = $68k", close(cert["current"], 68000))
    g = df.funding_gap(1000000, 50000, 100000, 0, 1000000, 200000)
    check("funding gap counts only the interest-only capacity interest can use", close(g["shortfall"], 1050000 - (100000 + 800000 + 50000)))
    check("peak borrowing sees the low point before receipts", close(df.peak_borrowing([100, 100], [50, 300]), 150))
    ev = df.earned_value(1000000, 400000, 500000, 500000)
    check("earned value: CPI 0.8, SPI 0.8, EAC $1.25m", close(ev, {**ev, "cpi": 0.8, "spi": 0.8, "eac": 1250000}, 1e-9))
    rc = df.reserve_cure(90, 100, 5)
    check("reserve cure: DSCR 0.9 before the draw, 5 still uncovered", close(rc["dscr"], 0.9, 1e-12) and close(rc["uncovered"], 5))
    sd = df.sculpted_debt([120, 132], 1.2, 0.10)
    check("sculpted debt: 100/1.1 + 110/1.21 = 181.82", close(sd["opening"], 100 / 1.1 + 110 / 1.21, 1e-9))
    roots = df.irr_roots([-100, 230, -132])
    check("irr_roots finds both IRRs (10% and 20%) of a two-sign-change series, and irr() abstains",
          len(roots) == 2 and close(roots, [0.1, 0.2], 1e-6) and df.irr([-100, 230, -132], 1) is None, roots)
    pr = df.one_period_promote({"LP": 900, "GP": 100}, 1300, 0.10, 1, {"LP": 0.6, "GP": 0.4})
    check("one-period promote: $1,100 pro rata through the hurdle, $200 split 60/40", close(pr, {"LP": 990 + 120, "GP": 110 + 80}))
    check("concrete order: 100 x 10 ft x 6 in with 5% waste", close(df.concrete_order(100, 10, 6, 0.05)["order"], 500 / 27 * 1.05, 1e-9))
    mv = df.market_vacancy(1000, 0.10, 100, 0, 50)
    check("market vacancy after deliveries: 950 occupied of 1,100", close(mv["vacancy"], 150 / 1100, 1e-12))
    check("rent abatement: 10,000 SF at $24, half rent for three months loses $30k", close(df.rent_abatement_loss(10000, 24, 0.5, 3)["loss"], 30000))
    n = df.noi_from_occupancy(10000, 0.9, 20, 5, 6)
    check("NOI from occupied area: 9,000 x $25 - 10,000 x $6 = $165k", close(n["noi"], 165000))
    r = df.operating_ratios(1000, 800, 100, 500)
    check("operating margin 10% and return on capital 20%", close(r["operating_margin"], 0.1, 1e-12) and close(r["operating_roce"], 0.2, 1e-12))
    check("EAC from commitments ignores an accrual inside a commitment", df.eac_from_commitments(1000, 200, 50) == 1250)
    # 6. methods added from the complete Peterson (3rd ed.) and Brueggeman & Fisher (16th ed.): each reproduces the book's
    #    own worked result, which shows the method was read the way the book applies it
    lb = df.labor_burden(21195, 1020, 200, 5276, 2220)
    check("labor burden: $26,471 a year, $11.92 an hour, 32.5% markup on productive wages (Peterson ch. 8)",
          close(lb["annual_cost"], 26471) and round(lb["hourly_cost"], 2) == 11.92 and round(lb["burden_markup"], 3) == 0.325)
    check("revenue needed: ($350k fixed + $190k profit) at a 9.5% CM ratio is $5,684,211 (Peterson ch. 10)",
          round(df.required_revenue(350000, 190000, 0.095)) == 5684211)
    check("effective cost of a 12% 30-year loan with 3 points is 12.41% (Brueggeman & Fisher ch. 4)",
          round(df.effective_loan_cost(60000, 0.12, 30, 0.03), 4) == 0.1241)
    check("early payoff raises the effective cost of the same loan", df.effective_loan_cost(60000, 0.12, 30, 0.03, repay_year=5) > 0.128)
    cl = df.capitalized_construction_loan(0, [1557938] * 4 + [259656] * 8, 0.12)
    check("construction loan with borrowed interest: $9,001,416 loan, $692,416 carry (Brueggeman & Fisher ch. 16)",
          round(cl["loan_amount"]) == 9001416 and round(cl["interest_carry"]) == 692416)
    check("effective rent of $10, 9, 18, 17, 16 at 10% is $13.61 (Brueggeman & Fisher ch. 9)", round(df.effective_rent([10, 9, 18, 17, 16], 0.10), 2) == 13.61)
    rp = df.release_prices([1000000, 500000], [0, 2000000], 0.12, {"lot": 40000}, 1.2)
    check("release price: PV of draws over PV of sales, accelerated 20%", close(rp["release"]["lot"], 40000 * (1000000 + 500000 / 1.01) / (2000000 / 1.01) * 1.2))
    check("leverage break-even rate grosses the after-tax return up for the interest deduction", close(df.leverage_break_even_rate(0.09, 0.3), 0.09 / 0.7, 1e-12))
    check("loan from a coverage target: NOI / DCR / annual constant", close(df.loan_from_dcr(300000, 1.25, 0.07, 25) * 1.25 * 12 * df.pmt_factor(0.07, 25), 300000))
    check("loan balance is the principal at the start and zero at the end",
          close(df.loan_balance(100000, 0.01, 360, 0), 100000) and close(df.loan_balance(100000, 0.01, 360, 360), 0))
    check("APY and the early-payment discount", close(df.apy(0.12, 12), 1.01 ** 12 - 1, 1e-12) and close(df.early_payment_discount_rate(0.02, 20), 0.02 / 0.98 * 365 / 20, 1e-12))
    cr = df.contractor_ratios(4e6, 500000, 300000, 2e6, 700000, 450000, 1e6, 1.5e6, 3.6e6)
    check("contractor ratios: 45.6 days to collect, 54.8 to pay, 12 working capital turns, 5 months of backlog",
          close(cr["collection_period_days"], 45.625) and close(cr["payables_age_days"], 54.75) and close(cr["working_capital_turns"], 12)
          and close(cr["months_in_backlog"], 5))
    part = df.irr_partition([100, 100], 1100, 0.10)
    check("IRR partition: operations and sale shares add to one", close(part["operations"] + part["sale"], 1, 1e-12) and part["sale"] > part["operations"])

    # 7. methods added from Yescombe (2nd ed.) and Finnerty (3rd ed.)
    check("leverage: 30% debt at 5% gives about 12% on equity, 80% debt at 7% gives 22% (Yescombe §2.6)",
          round(df.leverage_return(1000, 0.3, 100, 0.05), 2) == 0.12 and round(df.leverage_return(1000, 0.8, 100, 0.07), 2) == 0.22)
    eq, an = df.repayment_schedule(1000, 0.10, 10, "equal"), df.repayment_schedule(1000, 0.10, 10)
    check("equal-principal service is 200 in year 1 and 110 in year 10; annuity service is level (Yescombe §12.5.3)",
          close(eq[0]["service"], 200) and close(eq[-1]["service"], 110) and max(r["service"] for r in an) - min(r["service"] for r in an) < 1e-9
          and close(sum(r["principal"] for r in an), 1000))
    check("average life of 4 repaid 1 a year is 2.5 years, 4.5 with a 2-year drawdown added (Yescombe §12.5.2)",
          close(df.average_life([1, 1, 1, 1]), 2.5, 1e-12) and close(df.average_life([1, 1, 1, 1], 2), 4.5, 1e-12))
    check("commitment fees fall as the loan is drawn", close(df.commitment_fees(1200, [0, 600, 1200], 0.012), 1200 * 0.001 + 600 * 0.001))
    check("delay LDs: interest and fixed costs per day plus penalties, or lost net revenue if higher",
          close(df.delay_ld_rate(365000, 365000, 100), 2100) and close(df.delay_ld_rate(365000, 365000, 0, 3650000, True), 10000))
    dc = df.debt_capacity(100, 40, 12, 0.10, 1.5)
    check("borrowing capacity: PV of cash for debt service over the coverage ratio, less for a deferred start (Finnerty ch. 9)",
          close(dc["max_debt"] * 1.5, dc["pv"], 1e-9) and close(df.debt_capacity(100, 40, 12, 0.10, 1.5, deferral_years=2)["max_debt"], dc["max_debt"] / 1.21, 1e-9)
          and df.debt_capacity(100, 40, 12, 0.10, 1.5, g_revenue=0.03, g_expenses=0.03)["max_debt"] > dc["max_debt"])
    cv = df.coverage_ratios(500, 200, 100, 30, 150, 0.25)
    check("coverage tests: interest 5.0, fixed charge with a third of rent, principal grossed up for tax (Finnerty ch. 9)",
          close(cv["interest_coverage"], 5, 1e-12) and close(cv["fixed_charge_coverage"], 530 / 130, 1e-12) and close(cv["debt_service_coverage"], 730 / 330, 1e-12))
    check("WACC and CAPM (Finnerty ch. 10)", close(df.wacc(0.15, 0.08, 0.6, 0.3), 0.0936, 1e-12) and close(df.capm(0.04, 1.2, 0.10), 0.112, 1e-12))
    check("one-step real option is worth more than investing now when the down case loses money (Finnerty ch. 12)",
          df.expand_option_value(150, 60, 100, 1.5, 0.6, 0.05) > 0 and close(df.swap_all_in_rate(0.04, 0.0225), 0.0625, 1e-12))

    # 5. the server: the model over HTTP
    import tempfile
    os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_devfinance_test_")
    import server  # noqa: E402
    c = server.app.test_client()
    k = c.get("/api/devfinance/case").get_json()
    check("GET /api/devfinance/case gives the example's assumptions and its six scenarios",
          k["assumptions"]["loan_commitment"] == 6000000 and set(k["scenarios"]) == set(df.KIT_SCENARIOS))
    res = c.post("/api/devfinance/model", json={"assumptions": {"hard_factor": 1.1, "delay": 3, "rent": 25.2, "exit_cap": 0.0775}, "rows": False}).get_json()
    check("POST /api/devfinance/model runs the combined downside: $10.45M cost, 0.75% equity IRR",
          round(res["summary"]["cost"]) == 10450000 and round(res["summary"]["equity_cf"]["irr"], 4) == 0.0075 and res["rows"] is None)
    bad = c.post("/api/devfinance/model", json={"assumptions": {"rent_psf": 30}})
    bad2 = c.post("/api/devfinance/model", json={"assumptions": {"hard_curve": [50, 40]}})
    check("it refuses an unknown assumption and an impossible one with a 400 and a reason",
          bad.status_code == 400 and "rent_psf" in bad.get_json()["error"] and bad2.status_code == 400 and "100%" in bad2.get_json()["error"])
    print(f"\n{len(FAILS)} FAILED" if FAILS else "\nALL PASS")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
