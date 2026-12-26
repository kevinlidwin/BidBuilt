"""Bidline's twelve finance modules: the calculators behind the Finance window (/finance/).

Each module takes a flat dict of inputs (money in dollars, rates as fractions, periods as stated in the input's label) and
returns what the screen shows:

    {"kpis":   [{"label", "value", "fmt", "sub"?, "tone"?}],      fmt: "$", "%", "x", "n", "yr", "mo" or "text"
     "tables": [{"title", "cols": [[label, fmt]], "rows": [[...]], "note"?}],
     "chart":  {"type": "line" | "column", "title", "labels", "series": [{"name", "values"}]} or None,
     "notes":  [plain-language findings and warnings]}

The arithmetic is devfinance's (one engine, tested against the books' worked results); this file arranges it into the screens
a contractor or developer works through. Defaults are illustrative, not market terms. No outside packages.
"""
from __future__ import annotations

import math
import random
import statistics

import devfinance as df


def _f(label, default, fmt="$", help_=""):
    return {"label": label, "default": default, "fmt": fmt, "help": help_}


def _sel(label, default, options, help_=""):
    return {"label": label, "default": default, "fmt": "select", "options": options, "help": help_}


def _k(label, value, fmt="$", sub="", tone=""):
    d = {"label": label, "value": value, "fmt": fmt}
    if sub:
        d["sub"] = sub
    if tone:
        d["tone"] = tone
    return d


def _irr_y(cf):
    return df.irr(cf, periods_per_year=1)


def _multiple(cf):
    out = -math.fsum(x for x in cf if x < 0)
    return math.fsum(x for x in cf if x > 0) / out if out > 0 else None


def _curve(n, shape):
    """Share of the spend in each of n periods: straight line or an S-curve (slow start, fast middle, slow finish)."""
    if n <= 0:
        raise ValueError("The period count must be positive")
    if shape == "s":
        w = [math.sin(math.pi * (t + 0.5) / n) ** 2 for t in range(n)]
    else:
        w = [1.0] * n
    s = math.fsum(w)
    return [x / s for x in w]


def _pos(v, name):
    if v <= 0:
        raise ValueError(f"{name} must be positive")


# ======================================================================== 1. contractor profitability
def profitability(a):
    price = a["direct_cost"] * (1 + a["markup"])
    gm = a["markup"] / (1 + a["markup"])
    lb = df.labor_burden(a["wages_total"], a["wages_time_off"], a["bonus"], a["burden_costs"], a["hours_worked"])
    oh = df.overhead_recovery(a["annual_overhead"], a["budget_volume"], a["actual_volume"])
    need = df.required_revenue(a["annual_overhead"], a["profit_target"], gm)
    ladder = [[m, m / (1 + m), a["direct_cost"] * (1 + m), a["direct_cost"] * m] for m in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30)]
    notes = [f"A {a['markup']:.1%} markup on cost is a {gm:.1%} gross margin on price: never quote one as the other."]
    if oh["under_recovery"] > 0:
        notes.append(f"Volume is below plan, so the overhead rate recovers {oh['recovered']:,.0f} of {a['annual_overhead']:,.0f}: "
                     f"{oh['under_recovery']:,.0f} of overhead comes out of profit unless the rate is raised.")
    return {"kpis": [_k("Bid price", price, "$", f"{a['markup']:.1%} markup on {a['direct_cost']:,.0f} cost", "hero"),
                     _k("Gross margin", gm, "%", "on price"), _k("Gross profit", price - a["direct_cost"]),
                     _k("Burdened labor cost", lb["hourly_cost"], "$2", "per hour worked"), _k("Labor burden markup", lb["burden_markup"], "%", "on productive wages"),
                     _k("Overhead rate", oh["rate"], "%", "of job cost"), _k("Overhead under-recovery", oh["under_recovery"], "$", "", "bad" if oh["under_recovery"] > 0 else "good"),
                     _k("Revenue needed for the year", need, "$", "to cover overhead and the profit target")],
            "tables": [{"title": "Markup and margin", "cols": [["Markup on cost", "%"], ["Gross margin on price", "%"], ["Price", "$"], ["Gross profit", "$"]], "rows": ladder},
                       {"title": "One employee's year", "cols": [["Item", "text"], ["Amount", "$"]],
                        "rows": [["Wages paid, all", a["wages_total"]], ["Paid time off and holidays", a["wages_time_off"]], ["Bonus", a["bonus"]],
                                 ["Taxes, insurance and benefits", a["burden_costs"]], ["Annual cost", lb["annual_cost"]]]}],
            "chart": None, "notes": notes}


# ======================================================================== 2. bid evaluation
BID_FACTORS = [("score_client", "Owner and payment history", 0.20), ("score_fit", "Fit with our work and crews", 0.20),
               ("score_competition", "Competition (5 = few bidders)", 0.15), ("score_terms", "Contract terms and risk transfer", 0.20),
               ("score_capacity", "Backlog and capacity to staff it", 0.15), ("score_location", "Location and logistics", 0.10)]


def bid_evaluation(a):
    cost = a["estimated_cost"]
    _pos(cost, "Estimated cost")
    cont = cost * a["contingency"]
    oh = (cost + cont) * a["overhead_rate"]
    profit_min = (cost + cont + oh) * a["min_profit"]
    sub = cost + cont + oh + profit_min
    bond = sub * a["bond_rate"]
    minimum = sub + bond
    base = cost + cont + oh
    target = base * (1 + a["target_profit"]) * (1 + a["bond_rate"])
    ev = a["win_probability"] * base * a["target_profit"] - a["bid_cost"]   # profit if won, weighted, less the cost of bidding
    for key, _, _ in BID_FACTORS:
        if not 1 <= a[key] <= 5:
            raise ValueError("Scores run from 1 to 5")
    score = math.fsum(a[k] * w for k, _, w in BID_FACTORS)
    go = score >= a["score_threshold"] and ev > 0 and (a["market_price"] <= 0 or a["market_price"] >= minimum)
    notes = []
    if a["market_price"] > 0:
        notes.append(f"The going price you expect ({a['market_price']:,.0f}) is {'above' if a['market_price'] >= minimum else 'below'} your minimum acceptable price.")
    notes.append(f"Weighted score {score:.2f} of 5 against a threshold of {a['score_threshold']:.2f}; expected value of bidding {ev:,.0f} "
                 f"after {a['bid_cost']:,.0f} to prepare the bid.")
    return {"kpis": [_k("Recommendation", "Bid" if go else "No bid", "text", "score, expected value and price together", "good" if go else "bad"),
                     _k("Minimum acceptable price", minimum, "$", "cost, contingency, overhead, minimum profit and bond", "hero"),
                     _k("Target price", target), _k("Weighted score", score, "n", f"threshold {a['score_threshold']:.2f}"),
                     _k("Expected value of bidding", ev, "$", f"at {a['win_probability']:.0%} to win", "good" if ev > 0 else "bad"),
                     _k("Walk-away markup on cost", minimum / cost - 1, "%")],
            "tables": [{"title": "Minimum acceptable price", "cols": [["Line", "text"], ["Basis", "text"], ["Amount", "$"]],
                        "rows": [["Estimated direct cost", "", cost], ["Contingency", f"{a['contingency']:.1%} of cost", cont],
                                 ["Overhead", f"{a['overhead_rate']:.1%}", oh], ["Minimum profit", f"{a['min_profit']:.1%}", profit_min],
                                 ["Bond", f"{a['bond_rate']:.2%}", bond], ["Minimum acceptable price", "", minimum]]},
                       {"title": "Bid / no-bid scorecard", "cols": [["Factor", "text"], ["Weight", "%"], ["Score (1-5)", "n"], ["Weighted", "n"]],
                        "rows": [[lab, w, a[k], a[k] * w] for k, lab, w in BID_FACTORS] + [["Total", 1.0, None, score]]}],
            "chart": None, "notes": notes}


# ======================================================================== 3. development feasibility
def _construction_interest(cost_ex_interest, ltc, rate, months, shape, fee):
    """Equity first, then the loan; interest borrowed monthly. Loan = LTC x total cost including interest and the fee (solved by iteration)."""
    spend = [cost_ex_interest * s for s in _curve(months, shape)]
    interest = 0.0
    for _ in range(60):
        total = cost_ex_interest + interest
        loan_commit = ltc * total / (1 - ltc * fee)   # the loan is ltc of every cost, its own fee included
        fee_amt = loan_commit * fee
        equity = total + fee_amt - loan_commit
        left, draws = equity - fee_amt, []
        for s in spend:
            e = min(left, s)
            left -= e
            draws.append(s - e)
        res = df.capitalized_construction_loan(0.0, draws, rate)
        if abs(res["interest_carry"] - interest) < 0.005:
            break
        interest = res["interest_carry"]
    return {"interest": interest, "loan": loan_commit, "fee": fee_amt, "equity": equity, "draws": draws, "spend": spend}


def _spread(total, months):
    return [total * s for s in _curve(months, "s")]


def feasibility(a):
    hard = a["hard_cost"]
    soft = hard * a["soft_pct"]
    cont = (hard + soft) * a["contingency"]
    base = a["land"] + hard + soft + cont
    fin = _construction_interest(base, a["loan_ltc"], a["loan_rate"], int(a["build_months"]), "s", a["loan_fee"])
    tdc = base + fin["interest"] + fin["fee"]
    noi = df.noi_from_occupancy(a["rentable_sf"], 1 - a["vacancy"], a["rent_psf"], 0.0, a["opex_psf"])["noi"]
    yoc = noi / tdc
    value = noi / a["exit_cap"]
    net = value * (1 - a["sale_cost"])
    poc = net / tdc - 1
    land = df.residual_land(net, a["target_profit"], tdc - a["land"])
    k = df.pmt_factor(a["perm_rate"], a["perm_amort"]) * 12
    opex = a["rentable_sf"] * a["opex_psf"]
    rent_needed = (tdc * a["perm_ltv"] * k * a["perm_dscr"] + opex) / (1 - a["vacancy"]) / a["rentable_sf"]
    months = int(a["build_months"])
    pv_cost = a["land"] + math.fsum(s / (1 + a["cost_rate"]) ** ((t + 1) / 12) for t, s in enumerate(_spread(base - a["land"], months)))
    dnpv = net / (1 + a["value_rate"]) ** (months / 12) - pv_cost
    notes = [f"Yield on cost {yoc:.2%} against a {a['exit_cap']:.2%} exit cap: a spread of {(yoc - a['exit_cap']) * 1e4:,.0f} basis points."]
    notes.append(f"The permanent loan needs rent of {rent_needed:,.2f} per SF against {a['rent_psf']:,.2f} entered (front-door check).")
    notes.append(f"Development NPV {dnpv:,.0f}: the completed value discounted at {a['value_rate']:.1%} less the costs discounted at {a['cost_rate']:.1%}"
                 + (": positive, so the project adds value." if dnpv > 0 else ": negative, so it can pass the loan tests and still lose value."))
    if poc < a["target_profit"]:
        notes.append(f"Profit on cost {poc:.1%} misses the {a['target_profit']:.0%} target: the land supports {land['seller_price']:,.0f}, not {a['land']:,.0f}.")
    rows = [["Land", a["land"]], ["Hard cost", hard], ["Soft cost", soft], ["Contingency", cont], ["Loan fee", fin["fee"]],
            ["Construction interest (borrowed)", fin["interest"]], ["Total development cost", tdc]]
    return {"kpis": [_k("Total development cost", tdc, "$", f"{tdc / a['rentable_sf']:,.0f} per rentable SF", "hero"), _k("Stabilized NOI", noi),
                     _k("Yield on cost", yoc, "%", "", "good" if yoc > a["exit_cap"] else "bad"), _k("Stabilized value", value, "$", f"at a {a['exit_cap']:.2%} cap"),
                     _k("Profit on cost", poc, "%", f"target {a['target_profit']:.0%}", "good" if poc >= a["target_profit"] else "bad"),
                     _k("Residual land value", land["seller_price"], "$", "what the land can cost at the target"),
                     _k("Rent needed for the permanent loan", rent_needed, "$2", "per SF per year", "bad" if rent_needed > a["rent_psf"] else "good"),
                     _k("Development NPV", dnpv, "$", "", "good" if dnpv > 0 else "bad")],
            "tables": [{"title": "Development budget", "cols": [["Line", "text"], ["Amount", "$"]], "rows": rows},
                       {"title": "Sources", "cols": [["Source", "text"], ["Amount", "$"]], "rows": [["Construction loan", fin["loan"]], ["Equity", fin["equity"]]]}],
            "chart": None, "notes": notes}


# ======================================================================== 4. investment analysis
def investment(a):
    n = int(a["hold_years"])
    _pos(n, "Hold")
    price = a["price"]
    loan = price * a["ltv"]
    pay = loan * df.pmt_factor(a["loan_rate"], a["amort_years"]) * 12 if loan else 0.0
    noi = [a["noi1"] * (1 + a["noi_growth"]) ** t for t in range(n + 1)]   # noi[n] is the buyer's forward year
    sale = df.net_sale_proceeds(noi[n - 1], a["noi_growth"], a["exit_cap"], a["sale_cost"], 0.0)["net_property_sale"]
    payoff = df.loan_balance(loan, a["loan_rate"] / 12, int(a["amort_years"] * 12), 12 * n) if loan else 0.0
    unlev = [-price * (1 + a["buy_cost"])] + [noi[t] - a["capex"] for t in range(n)]
    unlev[-1] += sale
    lev = [-(price * (1 + a["buy_cost"]) - loan)] + [noi[t] - a["capex"] - pay for t in range(n)]
    lev[-1] += sale - payoff
    ui, li = _irr_y(unlev), _irr_y(lev)
    rows = [[t, -price * (1 + a["buy_cost"]) if t == 0 else noi[t - 1], 0 if t == 0 else pay, sale if t == n else 0, unlev[t], lev[t]] for t in range(n + 1)]
    notes = []
    if ui is not None and li is not None:
        notes.append(f"Debt at {a['loan_rate']:.2%} {'raises' if li > ui else 'lowers'} the equity return from {ui:.2%} to {li:.2%}.")
    return {"kpis": [_k("Unlevered IRR", ui, "%", "", "hero"), _k("Levered IRR", li, "%"), _k("NPV, unlevered", df.npv(unlev, a["discount_rate"]), "$", f"at {a['discount_rate']:.1%}"),
                     _k("NPV, levered", df.npv(lev, a["discount_rate"])), _k("Equity multiple", _multiple(lev), "x", "levered"),
                     _k("Going-in cap rate", a["noi1"] / price, "%")],
            "tables": [{"title": "Discounted cash flow", "cols": [["Year", "n"], ["NOI / price", "$"], ["Debt service", "$"], ["Sale, net", "$"],
                                                                  ["Unlevered cash flow", "$"], ["Levered cash flow", "$"]], "rows": rows}],
            "chart": {"type": "column", "title": "Levered cash flow by year", "labels": [f"Yr {t}" for t in range(n + 1)], "series": [{"name": "Levered", "values": lev}]},
            "notes": notes}


# ======================================================================== 5. construction financing
def construction_financing(a):
    m = int(a["months"])
    fin = _construction_interest(a["cost"], a["ltc"], a["rate"], m, a["curve"], a["fee"])
    bal, rows, peak = 0.0, [], 0.0
    cum_e = 0.0
    for t, (s, d) in enumerate(zip(fin["spend"], fin["draws"])):
        i = bal * a["rate"] / 12
        bal += i + d
        cum_e += s - d
        peak = max(peak, bal)
        rows.append([t + 1, s, s - d, d, i, bal])
    undrawn = [max(0.0, fin["loan"] - r[5]) for r in rows]
    cfee = df.commitment_fees(fin["loan"], [r[5] for r in rows], a["commitment_fee"])
    ok = bal <= fin["loan"] + 0.01
    notes = [f"Equity of {fin['equity']:,.0f} goes in first; the loan then funds cost and borrows its own interest, so the interest reserve is {fin['interest']:,.0f}."]
    if not ok:
        notes.append("The loan balance passes the commitment: raise the LTC or the equity.")
    notes.append("Size the reserve to carry interest through lease-up or sale, not only construction, when the take-out depends on it (OCC).")
    notes.append(f"Commitment fees on the undrawn loan at {a['commitment_fee']:.2%} add {cfee:,.0f}." if a["commitment_fee"] else "No commitment fee entered.")
    return {"kpis": [_k("Loan commitment", fin["loan"], "$", f"{a['ltc']:.0%} of total cost", "hero"), _k("Equity required", fin["equity"]),
                     _k("Interest reserve (capitalized)", fin["interest"]), _k("Loan fee", fin["fee"]), _k("Peak loan balance", peak),
                     _k("Total project cost", a["cost"] + fin["interest"] + fin["fee"]), _k("Commitment fees", cfee),
                     _k("Average undrawn", statistics.fmean(undrawn) if undrawn else 0)],
            "tables": [{"title": "Monthly draw schedule", "cols": [["Month", "n"], ["Cost spent", "$"], ["Equity", "$"], ["Loan draw", "$"], ["Interest (borrowed)", "$"], ["Loan balance", "$"]],
                        "rows": rows}],
            "chart": {"type": "line", "title": "Loan balance", "labels": [f"M{r[0]}" for r in rows],
                      "series": [{"name": "Loan balance", "values": [r[5] for r in rows]}, {"name": "Commitment", "values": [fin["loan"]] * len(rows)}]},
            "notes": notes}


# ======================================================================== 6. debt underwriting
SUPERVISORY_LTV = {"land": ("Raw land", 0.65), "landdev": ("Land development", 0.75), "construction": ("Commercial or multifamily construction", 0.80),
                   "resconst": ("1-4 family construction", 0.85), "improved": ("Improved commercial property", 0.85)}


def debt_underwriting(a):
    const = df.pmt_factor(a["rate"], a["amort_years"]) * 12
    lim = {"LTC": a["max_ltc"] * a["total_cost"], "LTV": a["max_ltv"] * a["value"],
           "DSCR": a["noi"] / (a["min_dscr"] * const), "Debt yield": a["noi"] / a["min_debt_yield"]}
    bind = min(lim, key=lim.get)
    req = a["requested_loan"] or lim[bind]
    ds = req * const
    tests = [["Loan to cost", req / a["total_cost"], a["max_ltc"], "max", lim["LTC"]], ["Loan to value", req / a["value"], a["max_ltv"], "max", lim["LTV"]],
             ["Debt service coverage", a["noi"] / ds, a["min_dscr"], "min", lim["DSCR"]], ["Debt yield", a["noi"] / req, a["min_debt_yield"], "min", lim["Debt yield"]]]
    rows, fails = [], []
    for name, v, lim_, kind, mx in tests:
        ok = v <= lim_ + 1e-12 if kind == "max" else v >= lim_ - 1e-12
        if not ok:
            fails.append(name)
        f = (lambda x: f"{x:.2f}x") if name.startswith("Debt service") else (lambda x: f"{x:.2%}")
        rows.append([name, f(v), f(lim_), "Pass" if ok else "Fail", mx])
    pgi = (a["noi"] + a["opex"]) / (1 - a["vacancy"])
    ber = (ds + a["opex"]) / pgi
    stage, sup = SUPERVISORY_LTV[a["stage"]]
    notes = [f"The {bind} test binds: the most this deal supports is {lim[bind]:,.0f}."]
    if fails:
        notes.append(f"The requested loan of {req:,.0f} fails {', '.join(fails)}.")
    if a["max_ltv"] > sup + 1e-12:
        notes.append(f"Your maximum LTV of {a['max_ltv']:.0%} is above the {sup:.0%} supervisory limit for {stage.lower()} (OCC, interagency guidelines).")
    notes.append(f"Break-even ratio {ber:.1%}: the property pays its expenses and debt service at that occupancy; lenders typically want 85% or less.")
    return {"kpis": [_k("Maximum loan", lim[bind], "$", f"{bind} binds", "hero"), _k("Requested loan", req, "$", "", "bad" if fails else "good"),
                     _k("LTC", req / a["total_cost"], "%"), _k("LTV", req / a["value"], "%"), _k("DSCR", a["noi"] / ds, "x"), _k("Debt yield", a["noi"] / req, "%"),
                     _k("Annual debt service", ds), _k("Loan constant", const, "%"),
                     _k("Break-even ratio", ber, "%", "occupancy needed", "bad" if ber > 0.85 else ""), _k("Supervisory LTV limit", sup, "%", stage)],
            "tables": [{"title": "Underwriting tests at the requested loan",
                        "cols": [["Test", "text"], ["Actual", "text"], ["Limit", "text"], ["Result", "text"], ["Loan this test allows", "$"]], "rows": rows}],
            "chart": None, "notes": notes}


# ======================================================================== 7. cash flow: retainage, payment delays, working capital
def cash_flow(a):
    m = int(a["months"])
    cost = a["contract_value"] * (1 - a["margin"])
    spend = [cost * s for s in _curve(m, a["curve"])]
    bill = [a["contract_value"] * s for s in _curve(m, a["curve"])]
    end = m + int(a["pay_lag_months"]) + int(a["retainage_release_months"]) + 2
    paid_out = [0.0] * end
    recv = [0.0] * end
    held = 0.0
    for t in range(m):
        paid_out[min(end - 1, t + int(a["cost_pay_lag_months"]))] += spend[t]
        net = bill[t] * (1 - a["retainage"])
        held += bill[t] * a["retainage"]
        recv[min(end - 1, t + int(a["pay_lag_months"]))] += net
    recv[min(end - 1, m - 1 + int(a["pay_lag_months"]) + int(a["retainage_release_months"]))] += held
    bal, rows, low, low_t, fin_cost = 0.0, [], 0.0, 0, 0.0
    for t in range(end):
        bal += recv[t] - paid_out[t]
        if bal < low:
            low, low_t = bal, t + 1
        fin_cost += max(0.0, -bal) * a["credit_rate"] / 12
        rows.append([t + 1, spend[t] if t < m else 0, bill[t] if t < m else 0, paid_out[t], recv[t], bal])
    peak = -low
    notes = [f"Working capital peaks at {peak:,.0f} in month {low_t}: that is what the line of credit or cash must cover.",
             f"Retainage of {a['retainage']:.0%} holds {held:,.0f} until {int(a['retainage_release_months'])} months after completion.",
             f"Carrying the shortfall at {a['credit_rate']:.1%} costs about {fin_cost:,.0f}, {fin_cost / (a['contract_value'] - cost):.1%} of the job's gross profit." if a["contract_value"] > cost else ""]
    return {"kpis": [_k("Peak working capital need", peak, "$", f"month {low_t}", "hero"), _k("Retainage held at completion", held),
                     _k("Cost of carrying it", fin_cost, "$", f"at {a['credit_rate']:.1%}"), _k("Gross profit", a["contract_value"] - cost),
                     _k("Profit after carrying cost", a["contract_value"] - cost - fin_cost),
                     _k("Months cash-negative", sum(1 for r in rows if r[5] < 0), "n")],
            "tables": [{"title": "Monthly cash", "cols": [["Month", "n"], ["Cost incurred", "$"], ["Billed", "$"], ["Paid out", "$"], ["Received", "$"], ["Cumulative cash", "$"]],
                        "rows": rows}],
            "chart": {"type": "line", "title": "Cumulative cash position", "labels": [f"M{r[0]}" for r in rows], "series": [{"name": "Cumulative cash", "values": [r[5] for r in rows]}]},
            "notes": [x for x in notes if x]}


# ======================================================================== 8. risk: sensitivity, Monte Carlo, contingency
RISK_LINES = [("site", "Sitework"), ("struct", "Structure"), ("mep", "MEP"), ("finish", "Finishes"), ("gc", "General conditions")]
RISK_EVENTS = [("ev1", "Rock or bad soil"), ("ev2", "Long-lead equipment late"), ("ev3", "Design change")]


def _pct(sorted_vals, q):
    k = (len(sorted_vals) - 1) * q
    f = math.floor(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def risk(a):
    lines = []
    for k, lab in RISK_LINES:
        lo, ml, hi = a[k + "_low"], a[k + "_ml"], a[k + "_high"]
        if not lo <= ml <= hi:
            raise ValueError(f"{lab}: low, most likely and high must be in order")
        lines.append((lab, lo, ml, hi))
    events = []
    for k, lab in RISK_EVENTS:
        p = a[k + "_prob"]
        if not 0 <= p <= 1:
            raise ValueError(f"{lab}: probability must be 0 to 100%")
        events.append((lab, p, a[k + "_impact"]))
    n = int(a["iterations"])
    if not 100 <= n <= 50000:
        raise ValueError("Iterations must be 100 to 50,000")
    rng = random.Random(int(a["seed"]))
    tot = []
    for _ in range(n):
        s = math.fsum(rng.triangular(lo, hi, ml) for _, lo, ml, hi in lines)
        s += math.fsum(imp for _, p, imp in events if rng.random() < p)
        tot.append(s)
    tot.sort()
    base = math.fsum(ml for _, _, ml, _ in lines)
    conf = a["confidence"]
    pc = _pct(tot, conf)
    emv = math.fsum(p * imp for _, p, imp in events)
    tornado = sorted([[lab, base - ml + lo, base - ml + hi, hi - lo] for lab, lo, ml, hi in lines] +
                     [[lab, base, base + imp, imp] for lab, _, imp in events], key=lambda r: -r[3])
    lo_, hi_ = tot[0], tot[-1]
    bins = 12
    w = (hi_ - lo_) / bins or 1
    hist = [0] * bins
    for v in tot:
        hist[min(bins - 1, int((v - lo_) / w))] += 1
    return {"kpis": [_k("Most likely total", base, "$", "sum of most-likely values"), _k("Mean", statistics.fmean(tot)), _k("P50", _pct(tot, 0.5)),
                     _k(f"P{conf * 100:.0f}", pc, "$", "", "hero"), _k("Contingency to that confidence", pc - base, "$", f"{(pc - base) / base:.1%} of the most likely total"),
                     _k("Expected value of risk events", emv), _k("P90", _pct(tot, 0.9)), _k("Chance of staying within most likely", sum(1 for v in tot if v <= base) / n, "%")],
            "tables": [{"title": "Sensitivity (tornado): each line from low to high, the rest at most likely",
                        "cols": [["Item", "text"], ["Total at low / no event", "$"], ["Total at high / event", "$"], ["Swing", "$"]], "rows": tornado},
                       {"title": "Confidence levels", "cols": [["Confidence", "%"], ["Total cost", "$"], ["Contingency over most likely", "$"]],
                        "rows": [[q, _pct(tot, q), _pct(tot, q) - base] for q in (0.1, 0.5, 0.7, 0.8, 0.9, 0.95)]}],
            "chart": {"type": "column", "title": f"Distribution of total cost ({n:,} runs)", "labels": [f"{(lo_ + (i + 0.5) * w) / 1e6:,.1f}M" for i in range(bins)],
                      "series": [{"name": "Runs", "values": hist}], "yfmt": "n"},
            "notes": [f"{n:,} runs with seed {int(a['seed'])}: the same inputs give the same answer. Lines are triangular; events happen or not at their probability.",
                      "The lines move independently here. Costs that rise together (one market, one design change) widen the range: GAO's guide asks for that correlation to be modelled, so treat these percentiles as a floor."]}


# ======================================================================== 9. joint ventures
def joint_venture(a):
    n = int(a["hold_years"])
    eq = a["equity"]
    rows = [{"equity_cf": 0.0} for _ in range(12 * n + 1)]
    rows[0]["equity_cf"] = -eq
    for y in range(1, n + 1):
        rows[12 * y]["equity_cf"] += eq * a["cash_yield"]
    rows[12 * n]["equity_cf"] += a["sale_proceeds"]
    terms = {"tiers": [{"hurdle": a["pref"], "lp_share": a["lp_capital"]}, {"hurdle": a["hurdle2"], "lp_share": a["lp_share2"]}],
             "capital_lp_share": a["lp_capital"], "residual_lp_share": a["lp_share3"]}
    df.distribute(rows, terms)
    lp = [r["lp_cf"] for r in rows]
    gp = [r["gp_cf"] for r in rows]
    proj = [r["equity_cf"] for r in rows]
    yr = []
    for y in range(n + 1):
        r = rows[12 * y]
        yr.append([y, r["equity_cf"], r["tier1"], r["tier2"], r["tier3"], r["lp_cf"], r["gp_cf"]])
    gp_pro_rata = math.fsum(x for x in proj if x > 0) * (1 - a["lp_capital"])
    promote = math.fsum(x for x in gp if x > 0) - gp_pro_rata
    return {"kpis": [_k("Project equity IRR", df.irr(proj, 12), "%"), _k("LP IRR", df.irr(lp, 12), "%", "", "hero"), _k("GP IRR", df.irr(gp, 12), "%"),
                     _k("LP multiple", _multiple(lp), "x"), _k("GP multiple", _multiple(gp), "x"), _k("GP promote", promote, "$", "above its pro-rata share")],
            "tables": [{"title": "Distributions by year", "cols": [["Year", "n"], ["Equity flow", "$"], [f"Pref to {a['pref']:.0%}", "$"], [f"Tier to {a['hurdle2']:.0%}", "$"],
                                                                   ["Residual", "$"], ["LP", "$"], ["GP", "$"]], "rows": yr},
                       {"title": "Waterfall terms", "cols": [["Tier", "text"], ["LP share", "%"], ["GP share", "%"]],
                        "rows": [["Capital", a["lp_capital"], 1 - a["lp_capital"]], [f"Preferred return to {a['pref']:.0%}", a["lp_capital"], 1 - a["lp_capital"]],
                                 [f"Second hurdle to {a['hurdle2']:.0%}", a["lp_share2"], 1 - a["lp_share2"]], ["Above", a["lp_share3"], 1 - a["lp_share3"]]]}],
            "chart": None, "notes": ["Hurdles compound monthly on each partner's unreturned capital; distributions arrive at each year end."]}


# ======================================================================== 10. data centers
def data_center(a):
    mw = a["it_mw"]
    _pos(mw, "IT load")
    ph = int(a["phases"])
    gap = max(1, int(a["years_between_phases"]))
    n = int(a["hold_years"])
    per = mw / ph
    capex_ph = per * a["cost_per_mw"]
    years = n + 1
    capex = [0.0] * years
    online = [0.0] * years
    capex[0] += a["land_site"]
    for p in range(ph):
        start = p * gap
        if start < years:
            capex[start] += capex_ph
        for y in range(start + 1, years):
            online[y] += per
    kwh_per_mw = 1000 * 8760 * a["utilization"] * a["pue"]
    rows, cf = [], []
    for y in range(years):
        rev = online[y] * 1000 * a["rent_kw_month"] * 12 * a["leased"]
        power = online[y] * kwh_per_mw * a["power_price"]
        pass_ = power * a["leased"] if a["power_passthrough"] == "yes" else 0.0
        opex = online[y] * a["opex_per_mw"]
        noi = rev + pass_ - power - opex
        cf.append(noi - capex[y])
        rows.append([y, capex[y], online[y], rev, power, opex, noi])
    total = math.fsum(capex)
    stab_noi = mw * 1000 * a["rent_kw_month"] * 12 * a["leased"] + (mw * kwh_per_mw * a["power_price"] * a["leased"] if a["power_passthrough"] == "yes" else 0) \
        - mw * kwh_per_mw * a["power_price"] - mw * a["opex_per_mw"]
    exit_v = stab_noi * (1 + a["noi_growth"]) / a["exit_cap"] * (1 - a["sale_cost"])
    cf[-1] += exit_v
    rows[-1].append(exit_v)
    for r in rows[:-1]:
        r.append(0.0)
    power_full = mw * kwh_per_mw * a["power_price"]
    return {"kpis": [_k("Total capital", total, "$", f"{ph} phase{'s' if ph > 1 else ''} of {per:,.1f} MW", "hero"), _k("All-in cost per MW", total / mw),
                     _k("Cost per watt", total / (mw * 1e6), "$2"), _k("Power cost at full load", power_full, "$", f"{a['pue']:.2f} PUE, {a['utilization']:.0%} utilization"),
                     _k("Power cost per MW-year", power_full / mw), _k("Stabilized NOI", stab_noi), _k("Yield on cost", stab_noi / total, "%"),
                     _k("Unlevered IRR", _irr_y(cf), "%"), _k("NPV", df.npv(cf, a["discount_rate"]), "$", f"at {a['discount_rate']:.1%}")],
            "tables": [{"title": "Phased development and operations", "cols": [["Year", "n"], ["Capital", "$"], ["MW online", "n1"], ["Rent", "$"], ["Power", "$"],
                                                                              ["Other operating cost", "$"], ["NOI", "$"], ["Sale, net", "$"]], "rows": rows}],
            "chart": {"type": "column", "title": "Cash flow by year", "labels": [f"Yr {y}" for y in range(years)], "series": [{"name": "Cash flow", "values": cf}]},
            "notes": [f"Each MW of IT load at {a['utilization']:.0%} utilization and a PUE of {a['pue']:.2f} draws {kwh_per_mw / 1e6:,.2f} GWh a year from the grid.",
                      f"A PUE of {a['pue']:.2f} is " + ("better than the DOE guide's 1.1 'better' benchmark." if a["pue"] <= 1.1 else "between the guide's 'good' (1.4) and 'better' (1.1) benchmarks." if a["pue"] <= 1.4
                      else "between the guide's 'standard' (1.6) and 'good' (1.4) benchmarks." if a["pue"] <= 1.6 else "worse than the guide's 1.6 'standard' benchmark."),
                      "Power " + ("is billed to tenants at cost on the leased share." if a["power_passthrough"] == "yes" else "is paid by the owner: tenants pay rent only.")]}


# ======================================================================== 11. heavy civil: infrastructure financing, concessions, lifecycle
def _concession(a, payment):
    cy, oy = int(a["construction_years"]), int(a["operating_years"])
    tenor = int(a["debt_tenor"])
    if not 1 <= tenor <= oy:
        raise ValueError("Debt tenor must be within the operating years")
    rev = [payment * (1 + a["indexation"]) ** t for t in range(oy)]
    opex = [a["opex1"] * (1 + a["opex_growth"]) ** t for t in range(oy)]
    cyc = int(a["lifecycle_every"])
    life = [a["lifecycle_cost"] * (1 + a["opex_growth"]) ** t if cyc and (t + 1) % cyc == 0 else 0.0 for t in range(oy)]
    cfads = [r - o - l for r, o, l in zip(rev, opex, life)]
    scul = df.sculpted_debt(cfads[:tenor], a["target_dscr"], a["debt_rate"])
    debt = max(0.0, min(a["gearing"] * a["capex"], scul["opening"]))
    scale = debt / scul["opening"] if scul["opening"] > 0 else 0.0
    service = [s * scale for s in scul["service"]] + [0.0] * (oy - tenor)
    equity = a["capex"] - debt
    eq = [-equity / cy] * cy + [c - s for c, s in zip(cfads, service)]
    proj = [-a["capex"] / cy] * cy + cfads
    bal, princ = debt, []
    for s in service[:tenor]:
        i = bal * a["debt_rate"]
        princ.append(s - i)
        bal -= s - i
    return {"rev": rev, "opex": opex, "life": life, "cfads": cfads, "service": service, "debt": debt, "equity": equity, "eq": eq, "proj": proj,
            "binding": "DSCR" if scul["opening"] <= a["gearing"] * a["capex"] else "Gearing", "princ": princ}


def heavy_civil(a):
    c = _concession(a, a["availability_payment"])
    cy, oy = int(a["construction_years"]), int(a["operating_years"])
    tenor = int(a["debt_tenor"])
    dscr = [cf / s for cf, s in zip(c["cfads"][:tenor], c["service"][:tenor]) if s > 0]
    llcr = df.npv([0.0] + c["cfads"][:tenor], a["debt_rate"]) / c["debt"] if c["debt"] else None
    eirr = _irr_y(c["eq"])
    # the availability payment that just gives the equity its target return
    lo, hi = 0.0, a["availability_payment"] * 4 + a["capex"]
    need = None
    try:
        for _ in range(100):
            mid = (lo + hi) / 2
            r = _irr_y(_concession(a, mid)["eq"])
            if r is None or r < a["equity_target"]:
                lo = mid
            else:
                hi = mid
        need = (lo + hi) / 2
    except (ValueError, ZeroDivisionError):
        need = None
    whole = [a["capex"] / cy] * cy + [o + l for o, l in zip(c["opex"], c["life"])]
    pv_life = df.npv([0.0] + whole, a["discount_rate"])
    ann = pv_life * a["discount_rate"] / (1 - (1 + a["discount_rate"]) ** -(cy + oy)) if a["discount_rate"] else pv_life / (cy + oy)
    rows = [[t + 1, c["rev"][t], c["opex"][t], c["life"][t], c["cfads"][t], c["service"][t], c["cfads"][t] / c["service"][t] if c["service"][t] else None] for t in range(oy)]
    return {"kpis": [_k("Senior debt", c["debt"], "$", f"{c['debt'] / a['capex']:.0%} of cost; " + ("the cover ratio sets it" if c["binding"] == "DSCR" else "the gearing cap sets it"), "hero"), _k("Equity", c["equity"]),
                     _k("Project IRR", _irr_y(c["proj"]), "%"), _k("Equity IRR", eirr, "%", f"target {a['equity_target']:.0%}", "good" if eirr and eirr >= a["equity_target"] else "bad"),
                     _k("Minimum DSCR", min(dscr) if dscr else None, "x"), _k("Loan life cover ratio", llcr, "x"),
                     _k("Average life of the debt", df.average_life(c["princ"]) if c["princ"] and sum(c["princ"]) > 0 else None, "yr"),
                     _k("Availability payment for the target return", need, "$", "year 1, indexed"),
                     _k("Whole-life cost, present value", pv_life, "$", f"at {a['discount_rate']:.1%}"), _k("Equivalent annual cost", ann)],
            "tables": [{"title": "Concession years (from the start of operations)", "cols": [["Year", "n"], ["Availability payment", "$"], ["Operating cost", "$"],
                                                                                            ["Lifecycle (major maintenance)", "$"], ["CFADS", "$"], ["Debt service", "$"], ["DSCR", "x"]],
                        "rows": rows}],
            "chart": {"type": "line", "title": "CFADS and debt service", "labels": [f"Yr {t + 1}" for t in range(oy)],
                      "series": [{"name": "CFADS", "values": c["cfads"]}, {"name": "Debt service", "values": c["service"]}]},
            "notes": ["Debt is sculpted: each year's service is CFADS over the target cover ratio, then capped by gearing.",
                      "Interest during construction, tax and reserve accounts are left out of this screening model (FHWA's P3-VALUE sample case also holds a six-month debt service reserve)."]}


# ======================================================================== 12. exit strategy
def exit_strategy(a):
    n = int(a["hold_years"])
    _pos(n, "Hold")
    noi = [a["noi"] * (1 + a["noi_growth"]) ** t for t in range(n + 1)]
    value_now = a["noi"] / a["cap_now"]
    sell = value_now * (1 - a["sale_cost"]) - a["loan_balance"]
    sale_n = noi[n] / a["exit_cap"] * (1 - a["sale_cost"])
    # hold with today's loan, interest only
    hold = [noi[t] - a["loan_balance"] * a["loan_rate"] for t in range(n)]
    hold[-1] += sale_n - a["loan_balance"]
    pv_hold = df.npv([0.0] + hold, a["discount_rate"])
    # refinance now, then hold
    new = value_now * a["refi_ltv"]
    pay = new * df.pmt_factor(a["refi_rate"], a["refi_amort"]) * 12
    cash_out = new * (1 - a["refi_cost"]) - a["loan_balance"]
    bal_n = df.loan_balance(new, a["refi_rate"] / 12, int(a["refi_amort"] * 12), 12 * n)
    refi = [noi[t] - pay for t in range(n)]
    refi[-1] += sale_n - bal_n
    pv_refi = cash_out + df.npv([0.0] + refi, a["discount_rate"])
    opts = {"Sell now": sell, "Hold": pv_hold, "Refinance and hold": pv_refi}
    best = max(opts, key=opts.get)
    hold_irr = _irr_y([-sell] + hold)
    # exit cap at which holding is worth the same as selling now
    lo, hi, be = 0.01, 0.5, None
    def f(cap):
        h = [noi[t] - a["loan_balance"] * a["loan_rate"] for t in range(n)]
        h[-1] += noi[n] / cap * (1 - a["sale_cost"]) - a["loan_balance"]
        return df.npv([0.0] + h, a["discount_rate"]) - sell
    if f(lo) > 0 > f(hi):
        for _ in range(100):
            m = (lo + hi) / 2
            if f(m) > 0:
                lo = m
            else:
                hi = m
        be = (lo + hi) / 2
    rows = [[t + 1, noi[t], hold[t], refi[t]] for t in range(n)]
    return {"kpis": [_k("Best option", best, "text", "highest equity value today", "hero"), _k("Sell now, net to equity", sell),
                     _k("Hold, present value", pv_hold, "$", f"at {a['discount_rate']:.1%}"), _k("Refinance and hold, present value", pv_refi),
                     _k("Cash out at refinance", cash_out), _k("Return from holding", hold_irr, "%", "on the equity a sale would release"),
                     _k("Break-even exit cap", be, "%", "hold beats selling below this")],
            "tables": [{"title": "Equity cash flow by year", "cols": [["Year", "n"], ["NOI", "$"], ["Hold", "$"], ["Refinance and hold", "$"]], "rows": rows},
                       {"title": "Options today", "cols": [["Option", "text"], ["Equity value today", "$"]], "rows": [[k, v] for k, v in opts.items()]}],
            "chart": None, "notes": [f"Holding {n} years returns {hold_irr:.2%} on the {sell:,.0f} a sale would release today, against your {a['discount_rate']:.1%} required return."
                                     if hold_irr is not None else "Holding has no single return on this equity."]}


# ======================================================================== the registry
CURVES = [["s", "S-curve"], ["straight", "Straight line"]]
YESNO = [["yes", "Yes"], ["no", "No"]]

MODULES = {
    "profitability": {"title": "Contractor profitability", "group": "Contractor", "icon": "money", "run": profitability,
                      "blurb": "Gross margin, markup, labor burden and overhead recovery.",
                      "headline": "Bid price", "refs": ["KNW-EST-000009", "KNW-EST-000027", "KNW-FIN-000040", "KNW-FIN-000028", "KNW-FIN-000041", "KNW-FIN-000036"],
                      "inputs": {"direct_cost": _f("Job direct cost", 850000), "markup": _f("Markup on cost", 0.12, "%"),
                                 "wages_total": _f("One worker's wages for the year", 62000, "$", "All wages paid, including time off and bonus."),
                                 "wages_time_off": _f("Paid time off and holidays", 4800), "bonus": _f("Bonus", 1000),
                                 "burden_costs": _f("Payroll taxes, insurance and benefits", 19000), "hours_worked": _f("Hours actually worked", 1840, "n"),
                                 "annual_overhead": _f("Company overhead for the year", 600000), "budget_volume": _f("Planned job cost volume", 8000000, "$", "What the overhead rate was set on."),
                                 "actual_volume": _f("Actual job cost volume", 7200000), "profit_target": _f("Profit target for the year", 300000)}},
    "bid": {"title": "Bid evaluation", "group": "Contractor", "icon": "bids", "run": bid_evaluation,
            "blurb": "Bid or no-bid, and the minimum price you can accept.",
            "headline": "Minimum acceptable price", "refs": ["KNW-EST-000010", "KNW-EST-000012", "KNW-RISK-000104", "KNW-FIN-000027", "KNW-RISK-000002", "KNW-FIN-000050"],
            "inputs": {"estimated_cost": _f("Estimated direct cost", 2000000), "contingency": _f("Contingency", 0.03, "%"), "overhead_rate": _f("Overhead", 0.08, "%"),
                       "min_profit": _f("Minimum profit", 0.04, "%"), "target_profit": _f("Target profit", 0.09, "%"), "bond_rate": _f("Bond", 0.01, "%"),
                       "win_probability": _f("Chance of winning", 0.30, "%"), "bid_cost": _f("Cost to prepare the bid", 15000),
                       "market_price": _f("Price you expect it to go for (0 if unknown)", 0),
                       **{k: _f(lab, d, "n", f"1 to 5; weight {w:.0%}") for (k, lab, w), d in zip(BID_FACTORS, (4, 4, 3, 3, 3, 4))},
                       "score_threshold": _f("Score needed to bid", 3.0, "n")}},
    "cashflow": {"title": "Cash flow", "group": "Contractor", "icon": "cash", "run": cash_flow,
                 "blurb": "Retainage, payment delays and the working capital a job ties up.",
                 "headline": "Peak working capital need", "refs": ["KNW-FIN-000192", "KNW-CA-000003", "KNW-FIN-000018", "KNW-FIN-000042", "KNW-FIN-000043", "KNW-FIN-000044", "KNW-FIN-000047"],
                 "inputs": {"contract_value": _f("Contract value", 5000000), "margin": _f("Gross margin", 0.10, "%"), "months": _f("Duration (months)", 10, "n"),
                            "curve": _sel("Spending pattern", "s", CURVES), "retainage": _f("Retainage", 0.10, "%"),
                            "pay_lag_months": _f("Owner pays after (months)", 2, "n"), "cost_pay_lag_months": _f("You pay subs and suppliers after (months)", 1, "n"),
                            "retainage_release_months": _f("Retainage released after completion (months)", 2, "n"), "credit_rate": _f("Line of credit rate", 0.085, "%")}},
    "feasibility": {"title": "Development feasibility", "group": "Development & investment", "icon": "estimate", "run": feasibility,
                    "blurb": "Total development cost, residual land value and yield on cost.",
                    "headline": "Yield on cost", "refs": ["KNW-FIN-000004", "KNW-FIN-000029", "KNW-FIN-000067", "KNW-FIN-000195", "KNW-FIN-000005", "KNW-FIN-000006", "KNW-FIN-000051"],
                    "inputs": {"land": _f("Land", 3000000), "hard_cost": _f("Hard cost", 22000000), "soft_pct": _f("Soft cost, share of hard", 0.20, "%"),
                               "contingency": _f("Contingency", 0.05, "%"), "loan_ltc": _f("Construction loan to cost", 0.65, "%"), "loan_rate": _f("Loan rate", 0.08, "%"),
                               "loan_fee": _f("Loan fee", 0.01, "%"), "build_months": _f("Construction (months)", 18, "n"), "rentable_sf": _f("Rentable square feet", 100000, "n"),
                               "rent_psf": _f("Rent per SF per year", 34, "$2"), "vacancy": _f("Vacancy and credit loss", 0.07, "%"), "opex_psf": _f("Operating cost per SF", 11, "$2"),
                               "exit_cap": _f("Cap rate", 0.055, "%"), "sale_cost": _f("Cost of sale", 0.03, "%"), "target_profit": _f("Target profit on cost", 0.15, "%"),
                               "perm_ltv": _f("Permanent loan: LTV", 0.65, "%"), "perm_rate": _f("Permanent loan: rate", 0.065, "%"),
                               "perm_amort": _f("Permanent loan: amortization (years)", 30, "n"), "perm_dscr": _f("Permanent loan: required DSCR", 1.25, "x"),
                               "value_rate": _f("Required return on the completed property", 0.075, "%"), "cost_rate": _f("Opportunity cost of money during construction", 0.06, "%")}},
    "investment": {"title": "Investment analysis", "group": "Development & investment", "icon": "cost", "run": investment,
                   "blurb": "NPV, IRR, equity multiple and a discounted cash flow.",
                   "headline": "Levered IRR", "refs": ["KNW-FIN-000193", "KNW-FIN-000001", "KNW-FIN-000002", "KNW-FIN-000003", "KNW-FIN-000068", "KNW-FIN-000053", "KNW-FIN-000055"],
                   "inputs": {"price": _f("Purchase price or total cost", 10000000), "buy_cost": _f("Buying costs", 0.01, "%"), "noi1": _f("Year 1 NOI", 650000),
                              "noi_growth": _f("NOI growth per year", 0.03, "%"), "capex": _f("Capital reserve per year", 0), "hold_years": _f("Hold (years)", 7, "n"),
                              "exit_cap": _f("Exit cap rate", 0.065, "%"), "sale_cost": _f("Cost of sale", 0.02, "%"), "discount_rate": _f("Discount rate", 0.09, "%"),
                              "ltv": _f("Loan to value", 0.60, "%"), "loan_rate": _f("Loan rate", 0.065, "%"), "amort_years": _f("Amortization (years)", 30, "n")}},
    "jv": {"title": "Joint ventures", "group": "Development & investment", "icon": "company", "run": joint_venture,
           "blurb": "Preferred returns, equity waterfalls and profit distributions.",
           "headline": "LP IRR", "refs": ["KNW-FIN-000038", "KNW-FIN-000039", "KNW-FIN-000003"],
           "inputs": {"equity": _f("Total equity", 5000000), "lp_capital": _f("Investor (LP) share of capital", 0.90, "%"), "hold_years": _f("Hold (years)", 5, "n"),
                      "cash_yield": _f("Yearly cash distributions, share of equity", 0.06, "%"), "sale_proceeds": _f("Equity proceeds at sale", 8500000),
                      "pref": _f("Preferred return", 0.08, "%"), "hurdle2": _f("Second hurdle", 0.15, "%"), "lp_share2": _f("LP share between hurdles", 0.80, "%"),
                      "lp_share3": _f("LP share above the second hurdle", 0.70, "%")}},
    "exit": {"title": "Exit strategy", "group": "Development & investment", "icon": "forecast", "run": exit_strategy,
             "blurb": "Sale proceeds, refinancing and hold versus sell.",
             "headline": "Best option", "refs": ["KNW-FIN-000030", "KNW-FIN-000006", "KNW-FIN-000049", "KNW-FIN-000054"],
             "inputs": {"noi": _f("NOI this year", 1800000), "noi_growth": _f("NOI growth per year", 0.03, "%"), "cap_now": _f("Cap rate today", 0.06, "%"),
                        "exit_cap": _f("Cap rate at a later sale", 0.065, "%"), "sale_cost": _f("Cost of sale", 0.02, "%"), "loan_balance": _f("Loan balance today", 15000000),
                        "loan_rate": _f("Rate on today's loan (interest only)", 0.06, "%"), "hold_years": _f("Hold for (years)", 5, "n"),
                        "discount_rate": _f("Your required return", 0.10, "%"), "refi_ltv": _f("Refinance: loan to value", 0.65, "%"),
                        "refi_rate": _f("Refinance: rate", 0.065, "%"), "refi_amort": _f("Refinance: amortization (years)", 30, "n"), "refi_cost": _f("Refinance: costs", 0.01, "%")}},
    "confin": {"title": "Construction financing", "group": "Debt", "icon": "allow", "run": construction_financing,
               "blurb": "Loan draws, capitalized interest and the interest reserve.",
               "headline": "Interest reserve (capitalized)", "refs": ["KNW-FIN-000190", "KNW-FIN-000191", "KNW-FIN-000016", "KNW-FIN-000031", "KNW-FIN-000051", "KNW-FIN-000056", "KNW-CA-000011"],
               "inputs": {"cost": _f("Project cost before interest and fees", 20000000), "ltc": _f("Loan to total cost", 0.65, "%"), "rate": _f("Loan rate", 0.08, "%"),
                          "fee": _f("Loan fee", 0.01, "%"), "commitment_fee": _f("Commitment fee on undrawn", 0.005, "%"), "months": _f("Construction (months)", 20, "n"),
                          "curve": _sel("Spending pattern", "s", CURVES)}},
    "debt": {"title": "Debt underwriting", "group": "Debt", "icon": "review", "run": debt_underwriting,
             "blurb": "LTC, LTV, DSCR and debt yield: which test sets the loan.",
             "headline": "Maximum loan", "refs": ["KNW-FIN-000012", "KNW-FIN-000014", "KNW-FIN-000008", "KNW-FIN-000066", "KNW-FIN-000189", "KNW-FIN-000194", "KNW-FIN-000013", "KNW-FIN-000054"],
             "inputs": {"total_cost": _f("Total cost", 20000000), "value": _f("Appraised value", 24000000), "noi": _f("Stabilized NOI", 1500000),
                        "rate": _f("Loan rate", 0.065, "%"), "amort_years": _f("Amortization (years)", 30, "n"), "max_ltc": _f("Maximum LTC", 0.65, "%"),
                        "max_ltv": _f("Maximum LTV", 0.65, "%"), "min_dscr": _f("Minimum DSCR", 1.25, "x"), "min_debt_yield": _f("Minimum debt yield", 0.09, "%"),
                        "requested_loan": _f("Requested loan (0 = the maximum)", 14000000),
                        "opex": _f("Operating expenses", 900000), "vacancy": _f("Vacancy and credit loss", 0.07, "%"),
                        "stage": _sel("Property stage (for the supervisory LTV limit)", "improved", [[k, v[0]] for k, v in SUPERVISORY_LTV.items()])}},
    "risk": {"title": "Risk analysis", "group": "Risk", "icon": "risk", "run": risk,
             "blurb": "Sensitivity, Monte Carlo simulation and contingency.",
             "headline": "Contingency to that confidence", "refs": ["KNW-RISK-000103", "KNW-RISK-000102", "KNW-RISK-000104", "KNW-RISK-000004", "KNW-RISK-000002", "KNW-EST-000012", "KNW-RISK-000101"],
             "inputs": {**{f"{k}_{s}": _f(f"{lab}: {sl}", v) for (k, lab), vals in zip(RISK_LINES, [(1.6e6, 1.8e6, 2.3e6), (4.2e6, 4.5e6, 5.2e6), (3.0e6, 3.3e6, 4.1e6),
                                                                                                  (2.0e6, 2.2e6, 2.6e6), (1.1e6, 1.2e6, 1.5e6)])
                           for s, sl, v in zip(("low", "ml", "high"), ("low", "most likely", "high"), vals)},
                        **{f"{k}_{s}": (_f(f"{lab}: chance", p, "%") if s == "prob" else _f(f"{lab}: cost if it happens", c))
                           for (k, lab), (p, c) in zip(RISK_EVENTS, [(0.25, 400000), (0.15, 600000), (0.40, 250000)]) for s in ("prob", "impact")},
                        "confidence": _f("Confidence for the contingency", 0.80, "%"), "iterations": _f("Simulation runs", 5000, "n"), "seed": _f("Random seed", 27, "n")}},
    "datacenter": {"title": "Data centers", "group": "Sectors", "icon": "dc", "run": data_center,
                   "blurb": "Cost per MW, power expense and phased development.",
                   "headline": "All-in cost per MW", "refs": ["KNW-EST-000015", "KNW-FIN-000064", "KNW-EST-000102", "KNW-EST-000103", "KNW-FIN-000065", "KNW-FIN-000004", "KNW-FIN-000026"],
                   "inputs": {"it_mw": _f("Critical IT load (MW)", 24, "n"), "cost_per_mw": _f("Build cost per MW of IT load", 11000000), "land_site": _f("Land and site work", 15000000),
                              "phases": _f("Phases", 3, "n"), "years_between_phases": _f("Years between phases", 1, "n"), "pue": _f("PUE", 1.35, "n"),
                              "utilization": _f("Average IT utilization", 0.70, "%"), "power_price": _f("Power price per kWh", 0.07, "$2"),
                              "power_passthrough": _sel("Tenants pay power at cost", "yes", YESNO), "rent_kw_month": _f("Rent per kW per month", 140, "$2"),
                              "leased": _f("Share leased", 0.95, "%"), "opex_per_mw": _f("Other operating cost per MW per year", 450000),
                              "hold_years": _f("Hold (years)", 10, "n"), "noi_growth": _f("NOI growth at exit", 0.02, "%"), "exit_cap": _f("Exit cap rate", 0.065, "%"),
                              "sale_cost": _f("Cost of sale", 0.015, "%"), "discount_rate": _f("Discount rate", 0.09, "%")}},
    "civil": {"title": "Heavy civil", "group": "Sectors", "icon": "geo", "run": heavy_civil,
              "blurb": "Infrastructure financing, concessions and lifecycle costs.",
              "headline": "Equity IRR", "refs": ["KNW-FIN-000187", "KNW-FIN-000186", "KNW-FIN-000188", "KNW-FIN-000193", "KNW-FIN-000007", "KNW-FIN-000009", "KNW-FIN-000011", "KNW-FIN-000058", "KNW-FIN-000057"],
              "inputs": {"capex": _f("Construction cost", 300000000), "construction_years": _f("Construction (years)", 3, "n"), "operating_years": _f("Concession operating years", 30, "n"),
                         "availability_payment": _f("Availability payment, year 1", 30000000), "indexation": _f("Payment indexation", 0.02, "%"),
                         "opex1": _f("Operating cost, year 1", 6000000), "opex_growth": _f("Cost inflation", 0.025, "%"),
                         "lifecycle_cost": _f("Major maintenance per cycle (today's dollars)", 15000000), "lifecycle_every": _f("Major maintenance every (years)", 8, "n"),
                         "gearing": _f("Maximum debt share", 0.85, "%"), "debt_rate": _f("Debt rate", 0.06, "%"), "debt_tenor": _f("Debt tenor (years)", 25, "n"),
                         "target_dscr": _f("Target DSCR", 1.30, "x"), "equity_target": _f("Equity target return", 0.10, "%"),
                         "discount_rate": _f("Discount rate for whole-life cost", 0.05, "%")}},
}


def schema():
    """Everything the Finance window needs to draw the forms: no functions."""
    return [{"key": k, "order": list(m["inputs"]), **{f: v for f, v in m.items() if f != "run"}} for k, m in MODULES.items()]


def defaults(key):
    return {k: v["default"] for k, v in MODULES[key]["inputs"].items()}


def run(key, inputs=None):
    """Run one module on its defaults overlaid with inputs. Unknown keys are ignored; text where a number belongs is an error."""
    if key not in MODULES:
        raise KeyError(key)
    m = MODULES[key]
    a = defaults(key)
    for k, v in (inputs or {}).items():
        if k not in m["inputs"]:
            continue
        spec = m["inputs"][k]
        if spec["fmt"] == "select":
            if v not in [o[0] for o in spec["options"]]:
                raise ValueError(f"{spec['label']}: not one of the choices")
            a[k] = v
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError(f"{spec['label']}: enter a number")
            a[k] = float(v)
    out = m["run"](a)
    out["inputs"] = a
    return out


def headline(key, inputs=None):
    """The one number the overview card shows for a module."""
    out = run(key, inputs)
    for k in out["kpis"]:
        if k["label"] == MODULES[key]["headline"]:
            return k
    return out["kpis"][0]
