"""Development and construction finance calculations: Bidline's general version of the Construction Finance AI Kit's engine.

The kit's finance_lab.py modelled one invented retail deal, with every rate, split and loan term written into the code. Here
the same arithmetic takes its inputs: development_model() runs a month-by-month development budget, construction loan,
lease-up, sale and two-hurdle partnership waterfall from an assumptions dict, and KIT_RETAIL_CASE holds the kit's deal so the
results can be checked against the kit's own ledgers (tests/test_devfinance.py does, to the cent).

Conventions (the kit's):
  * money in dollars, rates as fractions (0.08 is 8%), months counted from 0 (closing) to the hold period;
  * costs, draws, interest and payoff are positive amounts; NOI, property and equity cash flows are signed (+ in, - out);
  * an IRR of None means the flows have no unique conventional root inside the solver's bounds: say so, do not guess.
Rates from a case are illustrative: never treat them as current market terms. No outside packages; Python 3.10+.
"""
from __future__ import annotations

import copy
import math
import random
import statistics

# ---------------------------------------------------------------- time value of money


def pv(cf, annual, periods_per_year=12):
    """Present value at time 0 of end-of-period flows cf[0], cf[1], ... at an annual effective rate."""
    if annual <= -1:
        raise ValueError("Rate must exceed -100%")
    return math.fsum(x / (1 + annual) ** (i / periods_per_year) for i, x in enumerate(cf))


def npv(cf, annual, periods_per_year=1):
    """Net present value; with yearly flows by default (cf[0] is today)."""
    return pv(cf, annual, periods_per_year)


def _sign_changes(cf):
    signs = [x > 0 for x in cf if abs(x) > 1e-7]
    return signs, sum(a != b for a, b in zip(signs, signs[1:]))


def irr(cf, periods_per_year=12, lo=-0.99, hi=20.0):
    """Annual effective IRR of a conventional series (outflows first, one sign change), or None.

    Abstains (None) for non-conventional flows, which can have several IRRs (see irr_roots), or when no root is bracketed."""
    signs, changes = _sign_changes(cf)
    if not signs or signs[0] or changes != 1:
        return None
    if pv(cf, lo, periods_per_year) < 0 or pv(cf, hi, periods_per_year) > 0:
        return None
    for _ in range(85):
        m = (lo + hi) / 2
        if pv(cf, m, periods_per_year) > 0:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def irr_roots(cf, periods_per_year=1, lo=-0.99, hi=10.0, steps=20000):
    """Every annual rate in [lo, hi] at which NPV is zero (several when the flows change sign more than once)."""
    def f(r):
        return pv(cf, r, periods_per_year)
    roots, step = [], (hi - lo) / steps
    a, fa = lo, f(lo)
    for k in range(1, steps + 1):
        b = lo + k * step
        fb = f(b)
        if fa == 0:
            roots.append(a)
        elif fa * fb < 0:
            x, y = a, b
            for _ in range(80):
                m = (x + y) / 2
                if f(x) * f(m) <= 0:
                    y = m
                else:
                    x = m
            roots.append((x + y) / 2)
        a, fa = b, fb
    return roots


def pmt_factor(annual_nominal, years):
    """Monthly payment per dollar of a level, fully amortizing loan (monthly compounding of a nominal annual rate)."""
    i = annual_nominal / 12
    if years <= 0 or i < 0:
        raise ValueError("Invalid amortization")
    return 1 / (12 * years) if i == 0 else i / (1 - (1 + i) ** (-12 * years))


# ---------------------------------------------------------------- contractor finance


def price_at_margin(cost, margin):
    """Selling price giving a gross margin on price (not a markup on cost): price = cost / (1 - margin)."""
    if not 0 <= margin < 1:
        raise ValueError("Margin must be at least 0 and under 1")
    price = cost / (1 - margin)
    return {"price": price, "profit": price - cost}


def overhead_recovery(overhead, budget_base, actual_base):
    """Overhead rate set on the budgeted base, what it recovers on the actual base, and the shortfall."""
    if budget_base <= 0:
        raise ValueError("Budget base must be positive")
    rate = overhead / budget_base
    recovered = rate * actual_base
    return {"rate": rate, "recovered": recovered, "under_recovery": overhead - recovered}


def operating_ratios(sales, cost_of_sales, overhead, average_capital):
    """Operating profit, margin on sales and return on average capital employed."""
    profit = sales - cost_of_sales - overhead
    return {"operating_profit": profit, "operating_margin": profit / sales, "operating_roce": profit / average_capital}


def pay_certificate(installed_to_date, stored_to_date, retention, prior_net):
    """This certificate's net amount: cumulative installed plus eligible stored, less retention, less prior net certificates.

    installed_to_date already contains stored material since built in; stored_to_date is only what is still stored."""
    gross = installed_to_date + stored_to_date
    net_cumulative = gross * (1 - retention)
    return {"gross_to_date": gross, "retained": gross * retention, "net_to_date": net_cumulative, "current": net_cumulative - prior_net}


def peak_borrowing(costs, receipts, opening=0.0):
    """Lowest cash balance when each period's costs go out before its receipts come in (as a positive borrowing need)."""
    bal, low = opening, opening
    for c, r in zip(costs, receipts):
        bal -= c
        low = min(low, bal)
        bal += r
    return max(0.0, -low)


def eac_from_commitments(committed, uncommitted_scope, risk):
    """Estimate at completion from the cost side: every committed dollar (incurred or not) plus scope still to buy and risk.
    An accrual inside a commitment moves cost from open to incurred and leaves EAC unchanged."""
    return committed + uncommitted_scope + risk


def earned_value(bac, ev, ac, pv_):
    """CPI, SPI and EAC at constant cumulative cost efficiency (BAC / CPI)."""
    cpi, spi = ev / ac, ev / pv_
    return {"cpi": cpi, "spi": spi, "cv": ev - ac, "sv": ev - pv_, "eac": bac / cpi, "etc": bac / cpi - ac}


# ---------------------------------------------------------------- property and land


def noi_from_occupancy(rentable_sf, occupancy, base_rent, recoveries, expense_per_total_sf):
    """Annual NOI: rent and recoveries on the occupied area, expenses on the whole area (no second vacancy factor)."""
    occupied = rentable_sf * occupancy
    revenue = occupied * (base_rent + recoveries)
    expense = rentable_sf * expense_per_total_sf
    return {"occupied_sf": occupied, "revenue": revenue, "expense": expense, "noi": revenue - expense}


def market_vacancy(inventory, vacancy, delivered, removed, net_absorption):
    """Market vacancy after new supply, demolitions and net absorption."""
    occupied = inventory * (1 - vacancy) + net_absorption
    total = inventory + delivered - removed
    return {"occupied": occupied, "total": total, "vacancy": (total - occupied) / total}


def rent_abatement_loss(sf, annual_rent_per_sf, share_paid, months):
    """Rent lost while a temporary provision cuts rent to share_paid of base, for a set number of months."""
    monthly = sf * annual_rent_per_sf / 12
    return {"monthly_base": monthly, "loss": monthly * (1 - share_paid) * months}


def residual_land(net_proceeds, profit_on_cost, nonland_cost, acquisition_rate=0.0):
    """Supportable price to the seller: total cost allowed by the profit target, less non-land costs, less buyer charges.

    Negative means the target cannot be met even with free land."""
    max_cost = net_proceeds / (1 + profit_on_cost)
    land_all_in = max_cost - nonland_cost
    return {"max_total_cost": max_cost, "land_all_in": land_all_in, "seller_price": land_all_in / (1 + acquisition_rate)}


def net_sale_proceeds(final_noi, growth, exit_cap, sale_cost, payoff):
    """Equity's sale proceeds: forward NOI capped, less selling cost, less loan payoff (final operations excluded)."""
    forward = final_noi * (1 + growth)
    gross = forward / exit_cap
    net = gross * (1 - sale_cost)
    return {"forward_noi": forward, "gross_value": gross, "net_property_sale": net, "equity_sale": net - payoff}


# ---------------------------------------------------------------- debt


def loan_size(noi, coverage_cash, value, ltv, min_dscr, loan_constant, min_debt_yield):
    """Permanent loan: the lowest of the value, coverage and debt-yield limits, and which one binds."""
    limits = {"ltv": ltv * value, "coverage": coverage_cash / (min_dscr * loan_constant), "debt_yield": noi / min_debt_yield}
    binding = min(limits, key=limits.get)
    return {"limits": limits, "binding": binding, "loan_limit": limits[binding]}


def interest_on_balances(opening, draws, annual_nominal):
    """Interest paid in cash each month on the opening balance; draws arrive at month end. Returns per-month and total."""
    bal, rows = opening, []
    for d in draws:
        i = bal * annual_nominal / 12
        rows.append({"opening": bal, "interest": i, "draw": d})
        bal += d
    return {"months": rows, "interest": math.fsum(r["interest"] for r in rows), "closing": bal}


def funding_gap(remaining_uses, remaining_interest, cash, committed_equity, undrawn, interest_only_sublimit=0.0):
    """Shortfall of sources against uses when part of the undrawn loan may only pay interest (and cannot move to cost)."""
    general = undrawn - interest_only_sublimit
    usable_sub = min(interest_only_sublimit, remaining_interest)
    sources = cash + committed_equity + general + usable_sub
    uses = remaining_uses + remaining_interest
    return {"sources": sources, "uses": uses, "shortfall": max(0.0, uses - sources), "surplus": max(0.0, sources - uses)}


def reserve_cure(cfads, debt_service, reserve_available):
    """Debt service still uncovered after a reserve draw, and the cover ratio before the draw (a draw does not change CFADS)."""
    return {"dscr": cfads / debt_service, "reserve_draw": min(reserve_available, max(0.0, debt_service - cfads)),
            "uncovered": max(0.0, debt_service - cfads - reserve_available)}


def sculpted_debt(cfads, target_dscr, annual_rate):
    """Opening debt a fully amortizing loan can carry when each year's service is CFADS / target DSCR."""
    service = [c / target_dscr for c in cfads]
    return {"service": service, "opening": math.fsum(s / (1 + annual_rate) ** (t + 1) for t, s in enumerate(service))}


def concrete_order(length_ft, width_ft, thickness_in, waste):
    """Cubic yards to order before rounding: net volume plus waste."""
    net = length_ft * width_ft * thickness_in / 12 / 27
    return {"net_cy": net, "order": net * (1 + waste)}


def one_period_promote(contributions, distributable, hurdle, years, excess_split):
    """Single distribution: pro rata to partners through return of capital plus a compounded hurdle, the excess split.

    contributions: {partner: capital}; excess_split: {partner: share}, shares adding to 1."""
    total = math.fsum(contributions.values())
    if abs(math.fsum(excess_split.values()) - 1) > 1e-9:
        raise ValueError("Excess shares must add to 1")
    owed = total * (1 + hurdle) ** years
    first = min(distributable, owed)
    excess = distributable - first
    return {p: first * c / total + excess * excess_split.get(p, 0.0) for p, c in contributions.items()}


# ---------------------------------------------------------------- the monthly development model
KIT_RETAIL_CASE = {
    "land": 2000000.0,                  # paid at month 0
    "soft_at_close": 180000.0,          # soft cost at month 0
    "soft_monthly": 60000.0,            # each construction month
    "hard_budget": 6000000.0,
    "hard_curve": [2, 4, 7, 9, 12, 14, 15, 13, 10, 7, 5, 2],   # % of hard cost by construction month (months 1..n)
    "hard_factor": 1.0,                 # cost overrun multiplier
    "delay": 0,                         # months the opening slips after construction
    "delay_cost_monthly": 50000.0,      # carrying cost per delay month
    "ti_lc_monthly": 200000.0,          # tenant improvements and leasing commissions
    "ti_lc_months": 4,                  # paid over this many months, starting the month before construction ends (+ delay)
    "equity_first_loss": 3700000.0,     # equity funds spend first, then the loan
    "loan_commitment": 6000000.0,
    "loan_rate": 0.08,                  # nominal annual, interest paid monthly on the opening balance
    "hold_months": 36,                  # sale and loan payoff month
    "rentable_sf": 40000.0,
    "rent": 28.0,                       # $/SF/yr base rent
    "recoveries": 6.0,                  # $/SF/yr expense recoveries on occupied area
    "stabilized_occupancy": 0.95,
    "expense_per_sf": 9.0,              # $/SF/yr on the whole area
    "occupancy_ramp": [0.25, 0.45, 0.65, 0.80, 0.90, 0.95],    # by month after opening, last value held
    "capex_annual": 20000.0,
    "exit_cap": 0.0675,
    "sale_cost": 0.02,
    "property_discount": 0.12,
    "equity_discount": 0.18,
    # waterfall: each tier pays until partners reach its annual hurdle (compounded monthly from each call); then the residual
    "capital_lp_share": 0.90,
    "tiers": [{"hurdle": 0.08, "lp_share": 0.90}, {"hurdle": 0.14, "lp_share": 0.75}],
    "residual_lp_share": 0.60,
    # takeout (refinancing) screen: separate from the sale flows
    "takeout": {"rate": 0.065, "years": 25, "ltv": 0.65, "min_dscr": 1.30, "min_debt_yield": 0.095,
                "reserves": 20000.0, "test_loan": 6000000.0},
    # --- added by Bidline (the kit has none of these; at these values the kit's ledgers are unchanged) ---
    "loan_fee": 0.0,                    # origination fee, share of the commitment, paid at closing
    "mortgage_recording_tax": 0.0,      # share of the commitment, paid at closing (e.g. New York)
    "interest_reserve": False,          # True: construction-period interest is drawn on the loan while it has room
    "rent_growth": 0.0,                 # annual, from the first anniversary of opening
    "expense_growth": 0.0,              # annual, on expenses, recoveries and operating property tax
    "property_tax_rate": 0.0,           # annual, on assessed value (0: the expense per SF already holds the tax)
    "assessment_ratio": 1.0,            # assessed value / basis
    "assessed_on": "cost",              # after opening: "cost" (total development cost) or "value" (NOI / exit cap)
    "property_tax_recovery": 0.0,       # share of operating property tax billed to tenants on occupied space
    "transfer_tax": 0.0,                # seller's transfer tax, share of the gross sale price
    # income tax at the investor level (after-tax returns; the waterfall stays pre-tax)
    "income_tax": False,
    "tax_rate_ordinary": 0.37,          # federal ordinary rate
    "tax_rate_state": 0.0,              # state and local income tax, added to every rate
    "tax_rate_capital_gains": 0.20,
    "tax_rate_recapture": 0.25,         # unrecaptured section 1250 gain (straight-line depreciation)
    "tax_rate_niit": 0.038,             # net investment income tax, for a passive investor
    "depreciation_years": 39.0,         # 39 nonresidential, 27.5 residential rental; straight line, mid-month
    "ti_years": 15.0,                   # tenant improvements, leasing commissions and capital expenditures
    "passive_losses": "carry",          # "carry": suspended until sale; "offset": used against other income each year
    # stress scenarios, relative to the case
    "stress_cost": 0.10, "stress_delay": 3, "stress_rent": 0.10, "stress_cap": 0.01,
}

KIT_SCENARIOS = {"base": {}, "cost": {"hard_factor": 1.10}, "delay": {"delay": 3}, "rent": {"rent": 25.20},
                 "exit": {"exit_cap": 0.0775},
                 "combined": {"hard_factor": 1.10, "delay": 3, "rent": 25.20, "exit_cap": 0.0775}}


def case(overrides=None, base=None):
    a = copy.deepcopy(base or KIT_RETAIL_CASE)
    for k, v in (overrides or {}).items():
        if k not in a:
            raise KeyError("Unknown assumption: " + k)
        a[k] = v
    return a


def _g(a, k):
    return a.get(k, KIT_RETAIL_CASE[k])


def financing_costs(a):
    return (_g(a, "loan_fee") + _g(a, "mortgage_recording_tax")) * a["loan_commitment"]


def construction_property_tax(a):
    """Monthly property tax while building: on the land's assessed value."""
    return _g(a, "property_tax_rate") * _g(a, "assessment_ratio") * a["land"] / 12


def budget_cost(a):
    """Total development cost (the spend the ledger must add up to)."""
    n_build, delay = len(a["hard_curve"]), a["delay"]
    return (a["land"] + a["soft_at_close"] + a["soft_monthly"] * n_build + a["hard_budget"] * a["hard_factor"]
            + a["delay_cost_monthly"] * delay + a["ti_lc_monthly"] * a["ti_lc_months"] + financing_costs(a)
            + construction_property_tax(a) * (n_build + delay))


def operating_property_tax(a, rent=None):
    """Annual property tax once open, in the first operating year (before expense growth)."""
    r, ratio = _g(a, "property_tax_rate"), _g(a, "assessment_ratio")
    if not r:
        return 0.0
    if _g(a, "assessed_on") == "value":   # assessed on NOI / exit cap, and the tax lowers NOI: solved, not iterated
        rent = a["rent"] if rent is None else rent
        noi0 = a["rentable_sf"] * ((rent + a["recoveries"]) * a["stabilized_occupancy"] - a["expense_per_sf"])
        net = 1 - _g(a, "property_tax_recovery") * a["stabilized_occupancy"]
        return r * ratio * noi0 / (a["exit_cap"] + r * ratio * net)
    return r * ratio * budget_cost(a)


def stabilized_noi(a, rent=None):
    rent = a["rent"] if rent is None else rent
    tax = operating_property_tax(a, rent) * (1 - _g(a, "property_tax_recovery") * a["stabilized_occupancy"])
    return a["rentable_sf"] * ((rent + a["recoveries"]) * a["stabilized_occupancy"] - a["expense_per_sf"]) - tax


def noi_in_year(a, y, occ):
    """Annual NOI in operating year y (0 = the first year after opening) at occupancy occ, with growth."""
    gr, ge = (1 + _g(a, "rent_growth")) ** y, (1 + _g(a, "expense_growth")) ** y
    tax = operating_property_tax(a) * ge * (1 - _g(a, "property_tax_recovery") * occ)
    return a["rentable_sf"] * ((a["rent"] * gr + a["recoveries"] * ge) * occ - a["expense_per_sf"] * ge) - tax


def takeout(noi, exit_cap, t):
    """Refinancing screen at stabilization: value, coverage and debt-yield limits on a level amortizing loan."""
    k = 12 * pmt_factor(t["rate"], t["years"])
    ncf = noi - t["reserves"]
    limits = {"ltv": t["ltv"] * noi / exit_cap, "coverage": ncf / (t["min_dscr"] * k), "debt_yield": noi / t["min_debt_yield"]}
    if min(limits.values()) <= 0:
        raise ValueError("No positive capacity")
    return dict(limits, binding=min(limits, key=limits.get), capacity=min(limits.values()), constant=k,
                dscr_at_test_loan=ncf / (t["test_loan"] * k))


def distribute(rows, a):
    """Waterfall over the equity flows of rows (adds tier1.., low_due/high_due style balances, lp_cf, gp_cf to each row).

    Each tier's balance grows at its hurdle (monthly compounding) plus each call, and falls by each distribution. A call after
    the first tier has been cleared needs a re-entry or clawback rule the model does not have, so it stops with an error."""
    tiers = a["tiers"]
    if not tiers or any(t2["hurdle"] < t1["hurdle"] for t1, t2 in zip(tiers, tiers[1:])):
        raise ValueError("Tiers must have rising hurdles")
    owed = [0.0] * len(tiers)
    cleared = False
    for row in rows:
        net = row["equity_cf"]
        call = max(0.0, -net)
        if cleared and call > 1e-7:
            raise ValueError("Later call needs a re-entry/clawback rule")
        avail = max(0.0, net)
        owed = [b * (1 + t["hurdle"]) ** (1 / 12) + call for b, t in zip(owed, tiers)]
        if any(b2 + 1e-6 < b1 for b1, b2 in zip(owed, owed[1:])):
            raise ArithmeticError("Tier inversion")
        paid, left = [], avail
        for i, b in enumerate(owed):
            amt = min(left, max(0.0, b - math.fsum(paid)))
            paid.append(amt)
            left -= amt
        residual = max(0.0, left)
        owed = [max(0.0, b - avail) for b in owed]
        cleared = cleared or (avail > 0 and owed[0] < 1e-7)
        lp = -a["capital_lp_share"] * call + math.fsum(p * t["lp_share"] for p, t in zip(paid, tiers)) + a["residual_lp_share"] * residual
        gp = -(1 - a["capital_lp_share"]) * call + math.fsum(p * (1 - t["lp_share"]) for p, t in zip(paid, tiers)) \
            + (1 - a["residual_lp_share"]) * residual
        if abs(lp + gp - net) > 1e-5:
            raise ArithmeticError("Partner imbalance")
        for i, p in enumerate(paid):
            row[f"tier{i + 1}"] = p
        row[f"tier{len(tiers) + 1}"] = residual
        if len(tiers) == 2:   # the kit's column names
            row["low_due"], row["high_due"] = owed
        else:
            for i, b in enumerate(owed):
                row[f"due{i + 1}"] = b
        row["lp_cf"], row["gp_cf"] = lp, gp


def development_model(a=None, full=True, lenient=False):
    """Month-by-month ledger and summary for one development case. Returns (summary, rows).

    lenient=True: a waterfall the model cannot run (a later capital call) is reported in summary["waterfall_error"] and
    the partner results are left out, instead of stopping the whole run."""
    a = case(base=a) if a is not None else case()
    n_build = len(a["hard_curve"])
    delay, hold = a["delay"], a["hold_months"]
    if not (isinstance(delay, int) and 0 <= delay and a["hard_factor"] > 0 and a["exit_cap"] > 0 and a["rent"] > 0):
        raise ValueError("Invalid scenario")
    if abs(sum(a["hard_curve"]) - 100) > 1e-9:
        raise ValueError("The hard cost curve must add to 100%")
    if hold < n_build + delay + a["ti_lc_months"]:
        raise ValueError("The hold must run past construction, any delay and tenant work")
    noi = stabilized_noi(a)
    if noi <= 0:
        raise ValueError("Nonpositive stabilized NOI, review valuation method")
    rows, balance, first_loss, ramp = [], 0.0, a["equity_first_loss"], a["occupancy_ramp"]
    ti_start = n_build - 1 + delay
    fin_costs, ptax_build = financing_costs(a), construction_property_tax(a)
    exit_noi = noi_in_year(a, (hold - n_build - delay) // 12, a["stabilized_occupancy"]) if (_g(a, "rent_growth") or _g(a, "expense_growth")) else noi
    if exit_noi <= 0:
        raise ValueError("Nonpositive NOI at the sale")
    sale_share = 1 - a["sale_cost"] - _g(a, "transfer_tax")
    for t in range(hold + 1):
        land = a["land"] if t == 0 else 0.0
        soft = a["soft_at_close"] if t == 0 else (a["soft_monthly"] if t <= n_build else 0.0)
        hard = a["hard_budget"] * a["hard_factor"] * a["hard_curve"][t - 1] / 100 if 1 <= t <= n_build else 0.0
        extension = a["delay_cost_monthly"] if n_build < t <= n_build + delay else 0.0
        tenant = a["ti_lc_monthly"] if ti_start <= t < ti_start + a["ti_lc_months"] else 0.0
        financing = fin_costs if t == 0 else 0.0
        ptax = ptax_build if 1 <= t <= n_build + delay else 0.0
        spend = land + soft + hard + extension + tenant + financing + ptax
        first = min(first_loss, spend)
        first_loss -= first
        interest = balance * a["loan_rate"] / 12
        funded = interest if _g(a, "interest_reserve") and t <= n_build + delay else 0.0
        draw = min(a["loan_commitment"] - balance, spend - first + funded)
        drawn_interest = max(0.0, draw - (spend - first))
        payoff = balance + draw if t == hold else 0.0
        opening = balance
        balance += draw - payoff
        age = t - n_build - delay
        occ = ramp[min(age, len(ramp)) - 1] if age > 0 else 0.0
        operating = noi_in_year(a, (age - 1) // 12, occ) / 12 if age > 0 else 0.0
        capex = a["capex_annual"] / 12 if age > 0 else 0.0
        sale = sale_share * exit_noi / a["exit_cap"] if t == hold else 0.0
        prop = -(spend - financing) + operating - capex + sale     # unlevered: the loan's fees are not a property cost
        equity = prop - financing + draw - interest - payoff
        if abs(spend + interest + capex + payoff + equity - operating - sale - draw) > 1e-5:
            raise ArithmeticError("Sources and uses mismatch")
        rows.append(dict(month=t, land=land, soft=soft, hard=hard, extension=extension, ti_lc=tenant, financing=financing,
                         property_tax=ptax, spend=spend, occupancy=occ,
                         noi=operating, capex=capex, net_sale=sale, property_cf=prop, opening=opening, draw=draw, interest=interest,
                         payoff=payoff, closing=balance, equity_cf=equity, interest_drawn=drawn_interest))
        if draw < -1e-9:
            raise ArithmeticError("Negative draw")

    def series(key):
        return [r[key] for r in rows]

    def total(key):
        return math.fsum(series(key))

    def calls(key):
        return math.fsum(max(0, -x) for x in series(key))
    if balance != 0 or abs(total("spend") - budget_cost(a)) > 1e-5:
        raise ArithmeticError("Payoff or cost mismatch")
    r = dict(cost=total("spend"), interest=total("interest"), peak_debt=max(series("closing")), noi=noi, net_sale=total("net_sale"),
             gross_calls=calls("equity_cf"), property_npv=pv(series("property_cf"), a["property_discount"]),
             equity_npv=pv(series("equity_cf"), a["equity_discount"]))
    if full:
        before, wf_error = set(rows[0]), None
        try:
            distribute(rows, a)
        except ValueError as e:
            if not lenient:
                raise
            wf_error = str(e)
            for row in rows:
                for k in set(row) - before:
                    del row[k]
        r["waterfall_error"] = wf_error
        r.update(exit_noi=exit_noi, financing_costs=fin_costs, property_tax_construction=ptax_build * (n_build + delay),
                 property_tax_operating=operating_property_tax(a))
        r.update(noi_during_hold=total("noi"), capex=total("capex"), gross_value=exit_noi / a["exit_cap"], yield_on_cost=noi / r["cost"],
                 takeout=takeout(noi, a["exit_cap"], a["takeout"]),
                 tiers=[total("tier" + str(j)) for j in range(1, len(a["tiers"]) + 2)] if wf_error is None else None)
        for key in ["property_cf", "equity_cf"] + (["lp_cf", "gp_cf"] if wf_error is None else []):
            paid = calls(key)
            received = math.fsum(max(0, x) for x in series(key))
            r[key] = dict(irr=irr(series(key)), out=paid, inflow=received, multiple=received / paid if paid else None)
        r["after_tax"] = after_tax(a, rows) if _g(a, "income_tax") else None
    return r, rows


def after_tax(a, rows):
    """After-tax cash flows to the equity (levered) and to the property (unlevered), for an investor taxed at the case's
    rates. Adds tax and after_tax_equity_cf to each row and returns the summary with the annual schedule.

    The method (U.S. federal rules, simplified): land is not depreciated. Everything spent before opening (soft and hard
    cost, delay cost, construction property tax and, for the levered case, construction-period interest and the loan's
    fees as they amortize) is the building's basis, depreciated straight line over depreciation_years with the mid-month
    convention from the opening month (26 U.S.C. 168). Tenant improvements, leasing commissions and capital spending are
    written off straight line over ti_years from the later of when they are paid and opening. Taxable income each year is
    NOI less interest, amortized loan fees, depreciation and amortization; a loss is suspended until the sale ("carry", a
    passive investor) or saves tax that year ("offset"). At the sale the gain over the adjusted basis is taxed at the
    recapture rate up to the depreciation taken and at the capital gains rate above it; suspended losses are released
    at the ordinary rate. The state rate and the net investment income tax are added to every rate. Tax years are
    months 0-11, 12-23, ... with the sale month in the last; each year's tax on operations is paid evenly over its
    operating months (like estimated payments) and the tax on the sale in the sale month. Not tax advice: a planning
    estimate."""
    n_build, delay, hold = len(a["hard_curve"]), a["delay"], a["hold_months"]
    open_m = n_build + delay + 1
    add = _g(a, "tax_rate_state") + _g(a, "tax_rate_niit")
    r_ord, r_cg, r_rc = _g(a, "tax_rate_ordinary") + add, _g(a, "tax_rate_capital_gains") + add, _g(a, "tax_rate_recapture") + add
    life, ti_life = float(_g(a, "depreciation_years")), float(_g(a, "ti_years"))
    if life <= 0 or ti_life <= 0:
        raise ValueError("Depreciation lives must be positive")
    carry = _g(a, "passive_losses") != "offset"
    fin = sum(x["financing"] for x in rows)
    amort = [fin / hold if 1 <= x["month"] <= hold else 0.0 for x in rows]   # loan fees over the loan's life

    def run(levered):
        pre = [x for x in rows if x["month"] < open_m]
        basis_b = math.fsum(x["soft"] + x["hard"] + x["extension"] + x["property_tax"] for x in pre)
        cap_int = math.fsum(x["interest"] + amort[x["month"]] for x in pre) if levered else 0.0
        basis_b += cap_int
        dep = [0.0] * len(rows)
        mb = basis_b / (life * 12)
        for t in range(open_m, hold + 1):
            dep[t] = mb * (0.5 if t in (open_m, hold) else 1.0)
        for x in rows:   # improvements and capital spending: each from the later of when paid and opening
            amt = x["ti_lc"] + x["capex"]
            if amt <= 0:
                continue
            m0, mi = max(x["month"], open_m), amt / (ti_life * 12)
            for t in range(m0, hold + 1):
                dep[t] += mi * (0.5 if t in (m0, hold) else 1.0)
        dep_total = math.fsum(dep)
        basis = a["land"] + basis_b + math.fsum(x["ti_lc"] + x["capex"] for x in rows)
        years = sorted({min(x["month"] // 12 + 1, (hold - 1) // 12 + 1) if x["month"] < hold else (hold - 1) // 12 + 1 for x in rows})
        year_of = lambda t: min(t // 12 + 1, years[-1])
        sched, suspended, tax_by_month = [], 0.0, [0.0] * len(rows)
        for y in years:
            ms = [x for x in rows if year_of(x["month"]) == y]
            noi = math.fsum(x["noi"] for x in ms if x["month"] >= open_m)
            intr = math.fsum(x["interest"] + amort[x["month"]] for x in ms if x["month"] >= open_m) if levered else 0.0
            d = math.fsum(dep[x["month"]] for x in ms)
            ti = noi - intr - d
            if carry:
                if ti < 0:
                    suspended += -ti
                    taxable = 0.0
                else:
                    used = min(ti, suspended)
                    suspended -= used
                    taxable = ti - used
            else:
                taxable = ti
            tax = taxable * r_ord
            row = dict(year=y, noi=noi, interest=intr, depreciation=d, taxable_income=ti, taxable=taxable, tax=tax, suspended=suspended)
            if y == years[-1]:
                realized = math.fsum(x["net_sale"] for x in rows)
                gain = realized - (basis - dep_total)
                rec = min(max(gain, 0.0), dep_total)
                cg = gain - rec
                sale_tax = rec * r_rc + (cg * r_cg if cg >= 0 else cg * r_ord)   # a loss on the sale is ordinary (section 1231)
                released = suspended * r_ord if carry else 0.0
                row.update(gain=gain, recapture=rec, capital_gain=cg, sale_tax=sale_tax, released_losses=suspended if carry else 0.0)
                tax += sale_tax - released
                suspended = 0.0
                row["tax"], row["suspended"] = tax, 0.0
            sched.append(row)
            ops = [x["month"] for x in ms if x["month"] >= open_m]   # estimated payments over the year's operating months
            for t in ops:
                tax_by_month[t] += taxable * r_ord / len(ops)
            tax_by_month[hold] += tax - taxable * r_ord
        flow = "equity_cf" if levered else "property_cf"
        cf = [x[flow] - tax_by_month[x["month"]] for x in rows]
        paid = math.fsum(max(0.0, -v) for v in cf)
        got = math.fsum(max(0.0, v) for v in cf)
        disc = a["equity_discount"] if levered else a["property_discount"]
        last = sched[-1]
        return dict(irr=irr(cf), npv=pv(cf, disc), out=paid, inflow=got, multiple=got / paid if paid else None,
                    tax_total=math.fsum(r_["tax"] for r_ in sched), tax_on_sale=last["sale_tax"] - last["released_losses"] * r_ord,
                    gain=last["gain"], recapture=last["recapture"], depreciation=dep_total, building_basis=basis_b,
                    capitalized_interest=cap_int, schedule=sched, cf=cf, tax_by_month=tax_by_month)

    lev, unl = run(True), run(False)
    for x, tx, cf in zip(rows, lev["tax_by_month"], lev["cf"]):
        x["tax"], x["after_tax_equity_cf"] = tx, cf
    for d in (lev, unl):
        d.pop("cf"), d.pop("tax_by_month")
    pre = irr([x["property_cf"] for x in rows])
    return {"equity": lev, "property": unl,
            "rates": {"ordinary": r_ord, "capital_gains": r_cg, "recapture": r_rc},
            "leverage_break_even_rate": (unl["irr"] / (1 - r_ord)) if unl["irr"] is not None and r_ord < 1 else None,
            "pre_tax_property_irr": pre}


def scenarios(base=None, table=None):
    """The summary of every scenario: {name: (summary, rows)}."""
    return {name: development_model(case(ov, base)) for name, ov in (table or KIT_SCENARIOS).items()}


def simulate(n=5000, seed=27, base=None):
    """The kit's synthetic risk experiment: correlated rent, cap rate, cost and delay shocks; nearest-rank percentiles.

    The shock sizes are invented for teaching: a percentile is conditional on them, never a guaranteed ceiling."""
    if n < 1:
        raise ValueError("Need trials")
    a0 = base or KIT_RETAIL_CASE
    rng = random.Random(seed)
    points = []
    for _ in range(n):
        demand, cost, noise, delay_noise = [rng.gauss(0, 1) for _ in range(4)]
        rent = max(18.0, min(38.0, 28 + 2.8 * demand))
        cap = max(0.04, min(0.105, 0.0675 + 0.0075 * (-0.5 * demand + math.sqrt(0.75) * noise)))
        hard = max(0.80, min(1.35, 1 + 0.08 * cost))
        timing = 0.60 * cost + 0.80 * delay_noise
        delay = 0 if timing < 0.5 else (2 if timing < 1.5 else 4)
        point, _ = development_model(case({"hard_factor": hard, "delay": delay, "rent": rent, "exit_cap": cap}, a0), full=False)
        points.append(point)
    out = dict(n=n, seed=seed)
    for key in ["property_npv", "equity_npv", "gross_calls", "interest"]:
        v = sorted(x[key] for x in points)
        out[key] = {f"p{p}": v[math.ceil(n * p / 100) - 1] for p in (5, 50, 95)}
        out[key]["mean"] = statistics.fmean(v)
    for key in ["property_npv", "equity_npv"]:
        out[key]["negative_fraction"] = sum(x[key] < 0 for x in points) / n
    out["calls_over_4500000"] = sum(x["gross_calls"] > 4500000 for x in points) / n
    return out


# ---------------------------------------------------------------- added from Peterson (Construction Accounting and Financial
# Management, 3rd ed.) and Brueggeman & Fisher (Real Estate Finance and Investments, 16th ed.): methods restated, not copied


def labor_burden(wages_total, wages_time_off, bonus, burden_costs, hours_worked):
    """Annual cost of an employee, hourly cost, and burden markup on wages for productive time (Peterson ch. 8).

    burden_costs: employer payroll taxes, unemployment, workers' compensation, liability, insurance, retirement, union and
    other benefits, plus allowances, for the year. The markup is applied to wages for hours worked, so time-off pay and
    bonuses are carried by it; overtime premium is not, so price overtime hours separately."""
    total = wages_total + burden_costs
    productive = wages_total - wages_time_off - bonus
    if productive <= 0 or hours_worked <= 0:
        raise ValueError("Productive wages and hours must be positive")
    return {"annual_cost": total, "hourly_cost": total / hours_worked, "burden_markup": total / productive - 1}


def required_revenue(fixed_overhead, profit_target, cm_ratio):
    """Revenue needed for the contribution margin to cover fixed overhead and a profit target (Peterson ch. 10)."""
    if cm_ratio <= 0:
        raise ValueError("The contribution margin ratio must be positive")
    return (fixed_overhead + profit_target) / cm_ratio


def contractor_ratios(revenues, receivables, payables, materials_and_subs, current_assets, current_liabilities, subcontracts,
                      uncompleted_work, revenues_last_12):
    """Peterson's ch. 6 liquidity and backlog measures. Use average balances (start and end of the period) for balance-sheet items."""
    wc = current_assets - current_liabilities
    return {"collection_period_days": receivables * 365 / revenues, "payables_age_days": payables * 365 / materials_and_subs,
            "current_ratio": current_assets / current_liabilities, "working_capital": wc,
            "working_capital_turns": (revenues - subcontracts) / wc, "months_in_backlog": uncompleted_work / (revenues_last_12 / 12)}


def apy(nominal, periods_per_year):
    """Annual percentage yield of a nominal rate compounded c times a year."""
    return (1 + nominal / periods_per_year) ** periods_per_year - 1


def early_payment_discount_rate(discount, days_early):
    """Annual rate earned by paying early to take a discount (simple annualizing, as Peterson ch. 16 does)."""
    return discount / (1 - discount) * 365 / days_early


def loan_balance(principal, periodic_rate, n, t):
    """Balance after t of n level payments."""
    a = principal * periodic_rate / (1 - (1 + periodic_rate) ** -n) if periodic_rate else principal / n
    if not periodic_rate:
        return principal - a * t
    return a * (1 - (1 + periodic_rate) ** -(n - t)) / periodic_rate


def effective_loan_cost(amount, annual_rate, years, fee_rate, repay_year=None, periods_per_year=12):
    """Effective annual borrowing cost (nominal, as lenders quote it) of a level-payment loan with an up-front fee,
    repaid early or at maturity (Brueggeman & Fisher ch. 4): the rate equating net proceeds with payments and payoff."""
    n = years * periods_per_year
    i = annual_rate / periods_per_year
    pay = amount * i / (1 - (1 + i) ** -n)
    k = n if repay_year is None else int(repay_year * periods_per_year)
    flows = [-(amount * (1 - fee_rate))] + [pay] * k
    flows[-1] += loan_balance(amount, i, n, k)
    lo, hi = 0.0, 1.0
    for _ in range(200):
        m = (lo + hi) / 2
        if math.fsum(x / (1 + m) ** j for j, x in enumerate(flows)) > 0:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2 * periods_per_year


def capitalized_construction_loan(opening, draws, annual_rate, periods_per_year=12):
    """A construction loan whose interest is borrowed: each period the balance grows by its interest and the draw
    (Brueggeman & Fisher ch. 16). Returns the closing balance (the takeout amount) and the interest carry."""
    bal, carry = opening, 0.0
    for d in draws:
        interest = bal * annual_rate / periods_per_year
        carry += interest
        bal += interest + d
    return {"loan_amount": bal, "interest_carry": carry}


def release_prices(draws, revenues, annual_rate, sale_prices, acceleration=1.0, periods_per_year=12):
    """Share of each sale paid to a land development lender, and the release price per parcel (Brueggeman & Fisher ch. 17).

    draws and revenues are per period from closing (period 0). The share is PV(draws) / PV(revenues) at the loan rate, raised by
    the acceleration the lender asks for (1.2 repays the loan 20% faster than sales come in)."""
    i = annual_rate / periods_per_year
    pv_d = math.fsum(x / (1 + i) ** t for t, x in enumerate(draws))
    pv_r = math.fsum(x / (1 + i) ** t for t, x in enumerate(revenues))
    share = pv_d / pv_r * acceleration
    return {"share": share, "release": {k: v * share for k, v in sale_prices.items()}}


def leverage_break_even_rate(unlevered_irr, tax_rate=0.0):
    """Highest loan rate before leverage turns unfavorable: the unlevered return, grossed up for the interest deduction."""
    return unlevered_irr / (1 - tax_rate)


def loan_from_dcr(noi, dcr, annual_rate, years, periods_per_year=12):
    """Largest level-payment loan the first-year NOI supports at a target debt coverage ratio."""
    i = annual_rate / periods_per_year
    k = periods_per_year * i / (1 - (1 + i) ** -(years * periods_per_year))
    return noi / dcr / k


def effective_rent(net_rents, rate, concessions=0.0):
    """Level annual rent with the same present value as a lease's net rents less up-front concessions (per SF, year-end rents)."""
    pv_ = math.fsum(r / (1 + rate) ** (t + 1) for t, r in enumerate(net_rents)) - concessions
    n = len(net_rents)
    return pv_ * rate / (1 - (1 + rate) ** -n)


def irr_partition(operating_cf, sale_cf, irr_):
    """Share of an investment's present value that comes from operations and from the sale (cash flows from year 1)."""
    pv_ops = math.fsum(c / (1 + irr_) ** (t + 1) for t, c in enumerate(operating_cf))
    pv_sale = sale_cf / (1 + irr_) ** len(operating_cf)
    total = pv_ops + pv_sale
    return {"operations": pv_ops / total, "sale": pv_sale / total}


# ---------------------------------------------------------------- added from Yescombe (Principles of Project Finance, 2nd ed.,
# cited by section) and Finnerty (Project Financing: Asset-Based Financial Engineering, 3rd ed., cited by chapter)


def leverage_return(cost, debt_share, revenue, debt_rate):
    """Pre-tax return on equity for a given share of debt (Yescombe §2.6): (revenue - interest) / equity."""
    debt = cost * debt_share
    equity = cost - debt
    return (revenue - debt * debt_rate) / equity


def repayment_schedule(loan, rate, years, kind="annuity"):
    """Yearly debt service for an annuity (level payment) or equal-principal loan (Yescombe §12.5.3)."""
    rows, bal = [], loan
    pay = loan * rate / (1 - (1 + rate) ** -years) if rate else loan / years
    for t in range(1, years + 1):
        interest = bal * rate
        principal = pay - interest if kind == "annuity" else loan / years
        rows.append({"year": t, "interest": interest, "principal": principal, "service": interest + principal})
        bal -= principal
    return rows


def average_life(principal_repayments, drawdown_years=0.0):
    """Weighted average life of a repayment schedule (payments at the end of years 1, 2, ...), optionally plus the
    drawdown period, one of the conventions Yescombe §12.5.2 lists."""
    total = math.fsum(principal_repayments)
    return drawdown_years + math.fsum((t + 1) * p for t, p in enumerate(principal_repayments)) / total


def commitment_fees(commitment, drawn_balances, fee_rate, periods_per_year=12):
    """Commitment fee on the undrawn loan during construction (Yescombe §12.6.3: often about half the margin)."""
    return math.fsum(max(0.0, commitment - b) * fee_rate / periods_per_year for b in drawn_balances)


def delay_ld_rate(annual_interest, annual_fixed_costs, daily_penalties=0.0, annual_net_revenue=0.0, cover_revenue=False):
    """Minimum daily delay liquidated damages (Yescombe §8.2.8): interest and fixed overheads per day plus penalties
    the Project Company owes for late completion; ideally the lost revenue net of variable costs instead."""
    base = (annual_interest + annual_fixed_costs) / 365 + daily_penalties
    return max(base, annual_net_revenue / 365 + daily_penalties) if cover_revenue else base


def debt_capacity(revenue1, expenses1, years, rate, coverage, tax=0.0, noncash=0.0, g_revenue=0.0, g_expenses=0.0, deferral_years=0.0):
    """Finnerty ch. 9 borrowing capacity: the present value at the loan rate of after-tax cash available for debt service
    (revenue and expenses growing from the first full year, plus the tax saved by noncash charges) divided by the target
    cash-flow coverage ratio, and discounted again for the years before operations begin when the loan is drawn earlier."""
    pv_ = math.fsum(((revenue1 * (1 + g_revenue) ** (t - 1) - expenses1 * (1 + g_expenses) ** (t - 1)) * (1 - tax) + tax * noncash)
                    / (1 + rate) ** t for t in range(1, years + 1))
    return {"pv": pv_, "max_debt": pv_ / coverage / (1 + rate) ** deferral_years}


def coverage_ratios(ebit, depreciation, interest, rentals=0.0, principal=0.0, tax=0.0):
    """Finnerty's annual tests. rentals: the interest part of rent (one third of rental expense, by the SEC convention).
    Principal is grossed up by 1 / (1 - tax) because it is repaid from after-tax cash."""
    return {"interest_coverage": ebit / interest, "fixed_charge_coverage": (ebit + rentals) / (interest + rentals),
            "debt_service_coverage": (ebit + depreciation + rentals) / (interest + rentals + principal / (1 - tax))}


def wacc(cost_equity, cost_debt, debt_share, tax):
    """Weighted average cost of capital, with debt at its after-tax cost (Finnerty ch. 10)."""
    return (1 - debt_share) * cost_equity + debt_share * cost_debt * (1 - tax)


def capm(risk_free, beta, market_return):
    """Required return on equity: the risk-free rate plus beta times the market risk premium (Finnerty ch. 10)."""
    return risk_free + beta * (market_return - risk_free)


def swap_all_in_rate(fixed_swap_rate, loan_margin):
    """A floating-rate loan swapped to fixed costs the swap's fixed rate plus the loan's own margin (Finnerty ch. 14; Yescombe §10.3)."""
    return fixed_swap_rate + loan_margin


def expand_option_value(pv_up, pv_down, cost, up, down, risk_free):
    """One-step real option to invest (Finnerty ch. 12): value the choice to spend `cost` after learning whether the
    project is worth pv_up or pv_down, using risk-neutral probabilities from the up and down factors."""
    p = (1 + risk_free - down) / (up - down)
    if not 0 <= p <= 1:
        raise ValueError("Up and down factors must straddle 1 + the risk-free rate")
    return (p * max(0.0, pv_up - cost) + (1 - p) * max(0.0, pv_down - cost)) / (1 + risk_free)
