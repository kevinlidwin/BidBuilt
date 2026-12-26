"""The full development model's screen (Finance window, "Development model (monthly)").

devfinance.development_model does every calculation. This module gives the screen its inputs (grouped, labeled, with
defaults and limits), checks what the user types, runs one case with its annual roll-up, stress scenarios, warnings and
headline numbers, and runs a Monte Carlo around the user's own case (devfinance.simulate only shakes the kit's example).

Inputs travel as a flat dict of the changed values: the case's own names ("rent", "hard_curve", "tiers"), the permanent
loan screen's as "takeout.<name>" and the Monte Carlo's settings as "mc_<name>". Tax results are a planning estimate
under simplified U.S. federal rules (see devfinance.after_tax), not tax advice."""
import copy
import math
import random
import statistics

import devfinance as df

KIT = df.KIT_RETAIL_CASE
MC_DEFAULTS = {"mc_trials": 2000, "mc_seed": 27, "mc_rent_sd": 0.10, "mc_cap_sd": 0.0075, "mc_cap_corr": -0.5,
               "mc_cost_sd": 0.08, "mc_delay_short": 2, "mc_delay_long": 4, "mc_calls_limit": 4500000.0}
SCREEN_DEFAULTS = {"income_tax": True}   # the screen shows after-tax returns unless the user turns them off
# The kit's shocks are clamped (rent 18-38 around 28 at a 2.8 spread, cap 4.00-10.50% around 6.75% at 0.75 points, cost
# 0.80-1.35 at 8%); the same limits, counted in spreads, keep a user's case on the same footing.
RENT_CLAMP = 10 / 2.8
CAP_CLAMP = (0.0275 / 0.0075, 0.0375 / 0.0075)
COST_CLAMP = (0.20 / 0.08, 0.35 / 0.08)


def F(key, fmt, label, help_="", lo=None, hi=None, options=None):
    return {"key": key, "fmt": fmt, "label": label, "help": help_, "lo": lo, "hi": hi, "options": options}


GROUPS = [
    {"key": "cost", "title": "Land and development cost", "open": True, "fields": [
        F("land", "$", "Land", "Paid at closing (month 0). Not depreciated.", 0),
        F("soft_at_close", "$", "Soft cost at closing", "Design, permits, legal and other soft cost paid at month 0.", 0),
        F("soft_monthly", "$", "Soft cost per construction month", "", 0),
        F("hard_budget", "$", "Hard cost budget", "The construction contract.", 0),
        F("hard_factor", "x", "Hard cost factor", "1.10 means a 10% overrun on the budget.", 0.01, 5),
        F("ti_lc_monthly", "$", "Tenant improvements and leasing commissions per month", "", 0),
        F("ti_lc_months", "int", "Months of tenant improvements", "Paid from the month before construction ends, after any delay.", 0, 120),
        F("capex_annual", "$", "Capital reserve per year", "Spent monthly once the building opens.", 0)]},
    {"key": "schedule", "title": "Schedule", "open": True, "fields": [
        F("hard_curve", "curve", "Hard cost by construction month (%)",
          "One number per month, adding to 100. How many numbers there are sets the construction period."),
        F("delay", "int", "Opening delay (months)", "Months the opening slips after construction ends.", 0, 60),
        F("delay_cost_monthly", "$", "Carrying cost per delay month", "", 0),
        F("hold_months", "int", "Sale month", "Months from closing to the sale and the loan payoff.", 1, 600)]},
    {"key": "leasing", "title": "Leasing and operations", "open": True, "fields": [
        F("rentable_sf", "n", "Rentable area (SF)", "", 1),
        F("rent", "$2", "Base rent ($/SF/yr)", "", 0.01),
        F("recoveries", "$2", "Expense recoveries ($/SF/yr)", "Billed to tenants on occupied area.", 0),
        F("expense_per_sf", "$2", "Operating expenses ($/SF/yr)",
          "On the whole area. When you enter a property tax rate below, leave the tax out of this number.", 0),
        F("stabilized_occupancy", "%", "Stabilized occupancy", "", 0.01, 1),
        F("occupancy_ramp", "ramp", "Occupancy by month after opening (%)", "The last number holds until the sale."),
        F("rent_growth", "%", "Rent growth per year", "From the first anniversary of opening.", -0.5, 1),
        F("expense_growth", "%", "Expense growth per year", "On expenses, recoveries and operating property tax.", -0.5, 1)]},
    {"key": "loan", "title": "Construction loan and equity", "open": True, "fields": [
        F("equity_first_loss", "$", "Equity before the loan", "Equity pays the first costs; then the loan funds the rest.", 0),
        F("loan_commitment", "$", "Loan commitment", "", 0),
        F("loan_rate", "%", "Interest rate", "Nominal annual, charged monthly on the opening balance.", 0, 1),
        F("loan_fee", "%", "Origination fee", "Share of the commitment, paid at closing.", 0, 0.2),
        F("mortgage_recording_tax", "%", "Mortgage recording tax", "Share of the commitment, paid at closing where the state charges one.", 0, 0.2),
        F("interest_reserve", "bool", "Interest reserve",
          "Yes: interest is drawn on the loan until opening while it has room. No: equity pays the interest.")]},
    {"key": "ptax", "title": "Property tax", "open": True, "fields": [
        F("property_tax_rate", "%", "Property tax rate", "Annual, on assessed value. 0 means the operating expense already holds the tax.", 0, 0.2),
        F("assessment_ratio", "%", "Assessment ratio", "Assessed value as a share of the basis.", 0, 2),
        F("assessed_on", "select", "Assessed after opening on", "While building, the tax is on the land.",
          options=[["cost", "Total development cost"], ["value", "Value (NOI / exit cap rate)"]]),
        F("property_tax_recovery", "%", "Share billed to tenants", "Recovered from tenants on occupied space.", 0, 1)]},
    {"key": "itax", "title": "Income tax", "open": True, "fields": [
        F("income_tax", "bool", "Work out after-tax returns", "For one investor taxed at the rates below. A planning estimate, not tax advice."),
        F("tax_rate_ordinary", "%", "Federal ordinary rate", "On operating income and on released losses.", 0, 1),
        F("tax_rate_capital_gains", "%", "Federal capital gains rate", "On the gain above the depreciation taken.", 0, 1),
        F("tax_rate_recapture", "%", "Depreciation recapture rate", "Unrecaptured section 1250 gain: at most 25% federal.", 0, 1),
        F("tax_rate_niit", "%", "Net investment income tax", "3.8% for a passive investor above the income threshold; 0 otherwise.", 0, 1),
        F("tax_rate_state", "%", "State and local rate", "Added to every rate above.", 0, 1),
        F("depreciation_years", "n", "Building life (years)", "39 nonresidential, 27.5 residential rental; straight line, mid-month.", 1, 100),
        F("ti_years", "n", "Improvements life (years)", "Tenant improvements, leasing commissions and capital spending.", 1, 100),
        F("passive_losses", "select", "Tax losses", "Carried: a passive investor's losses wait for the sale. Used each year: they offset other income.",
          options=[["carry", "Carried to the sale"], ["offset", "Used each year"]])]},
    {"key": "exit", "title": "Sale", "open": True, "fields": [
        F("exit_cap", "%", "Exit cap rate", "Sale price = NOI in the year of sale / this rate.", 0.001, 1),
        F("sale_cost", "%", "Sale cost", "Brokerage, legal and closing, as a share of the price.", 0, 0.5),
        F("transfer_tax", "%", "Transfer tax", "The seller's share of the gross price.", 0, 0.2)]},
    {"key": "rates", "title": "Discount rates", "open": False, "fields": [
        F("property_discount", "%", "Property discount rate", "For the unlevered NPV.", -0.5, 2),
        F("equity_discount", "%", "Equity discount rate", "For the equity NPV.", -0.5, 2)]},
    {"key": "waterfall", "title": "Partnership waterfall", "open": False, "fields": [
        F("capital_lp_share", "%", "LP share of the capital", "", 0, 1),
        F("tiers", "tiers", "Hurdles", "Each tier pays until the partners reach its annual return, split as shown. Hurdles must rise."),
        F("residual_lp_share", "%", "LP share above the last hurdle", "", 0, 1)]},
    {"key": "takeout", "title": "Permanent loan screen", "open": False, "fields": [
        F("takeout.rate", "%", "Permanent loan rate", "", 0, 1),
        F("takeout.years", "n", "Amortization (years)", "", 1, 50),
        F("takeout.ltv", "%", "Maximum loan to value", "", 0.01, 1),
        F("takeout.min_dscr", "x", "Minimum debt service coverage", "", 0.5, 5),
        F("takeout.min_debt_yield", "%", "Minimum debt yield", "", 0.001, 1),
        F("takeout.reserves", "$", "Replacement reserves per year", "Taken off NOI for the coverage test.", 0),
        F("takeout.test_loan", "$", "Loan to test", "Its coverage is shown beside the limits.", 0)]},
    {"key": "risk", "title": "Stress tests and Monte Carlo", "open": False, "fields": [
        F("stress_cost", "%", "Cost stress", "Hard cost up by this share.", 0, 2),
        F("stress_delay", "int", "Delay stress (months)", "", 0, 36),
        F("stress_rent", "%", "Rent stress", "Rent down by this share.", 0, 0.9),
        F("stress_cap", "%", "Exit cap stress", "Added to the exit cap rate: 1% is 100 basis points.", 0, 0.1),
        F("mc_trials", "int", "Monte Carlo trials", "", 50, 20000),
        F("mc_seed", "int", "Random seed", "The same seed gives the same draws.", 0, 2 ** 31 - 1),
        F("mc_rent_sd", "%", "Rent spread (one standard deviation)", "Relative to the rent.", 0, 0.5),
        F("mc_cap_sd", "%", "Exit cap spread (one standard deviation)", "In rate points: 0.75 is 75 basis points.", 0, 0.05),
        F("mc_cap_corr", "n", "Cap rate and rent correlation", "Negative: weak rents come with higher cap rates.", -1, 1),
        F("mc_cost_sd", "%", "Hard cost spread (one standard deviation)", "", 0, 0.5),
        F("mc_delay_short", "int", "Short delay (months)", "Added when the timing shock is moderate.", 0, 36),
        F("mc_delay_long", "int", "Long delay (months)", "Added when the timing shock is large.", 0, 36),
        F("mc_calls_limit", "$", "Equity limit to test", "The share of trials whose equity calls go over it.", 0)]},
]
FIELDS = {f["key"]: f for g in GROUPS for f in g["fields"]}


def default(key):
    if key in MC_DEFAULTS:
        return MC_DEFAULTS[key]
    if key in SCREEN_DEFAULTS:
        return SCREEN_DEFAULTS[key]
    if key.startswith("takeout."):
        return KIT["takeout"][key[8:]]
    return KIT[key]


def schema():
    """The screen's input groups, each field with its default."""
    out = copy.deepcopy(GROUPS)
    for g in out:
        for f in g["fields"]:
            f["default"] = copy.deepcopy(default(f["key"]))
    return {"groups": out, "notes": [
        "The example is the finance kit's invented retail deal: its rents, costs and rates are illustrative, not market terms.",
        "Tax results follow simplified U.S. federal rules and are a planning estimate, not tax advice."]}


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _check(f, v):
    """The value in its stored type, or a ValueError naming the field."""
    fmt, label = f["fmt"], f["label"]

    def rng(x):
        if (f["lo"] is not None and x < f["lo"]) or (f["hi"] is not None and x > f["hi"]):
            raise ValueError(f"{label}: out of range")
        return x
    if fmt == "bool":
        if not isinstance(v, bool):
            raise ValueError(f"{label}: yes or no")
        return v
    if fmt == "select":
        if v not in [o[0] for o in f["options"]]:
            raise ValueError(f"{label}: not one of the choices")
        return v
    if fmt == "int":
        if not _num(v) or v != int(v):
            raise ValueError(f"{label}: a whole number")
        return rng(int(v))
    if fmt in ("curve", "ramp"):
        if not isinstance(v, list) or not 1 <= len(v) <= 120 or not all(_num(x) and x >= 0 for x in v):
            raise ValueError(f"{label}: a list of 1 to 120 numbers, none negative")
        if fmt == "ramp" and any(x > 1 for x in v):
            raise ValueError(f"{label}: occupancy above 100%")
        return [float(x) for x in v]
    if fmt == "tiers":
        if not isinstance(v, list) or not 1 <= len(v) <= 5:
            raise ValueError(f"{label}: 1 to 5 tiers")
        out = []
        for t in v:
            if not isinstance(t, dict) or not _num(t.get("hurdle")) or not _num(t.get("lp_share")) \
                    or not -0.5 <= t["hurdle"] <= 2 or not 0 <= t["lp_share"] <= 1:
                raise ValueError(f"{label}: each tier needs a hurdle and an LP share between 0 and 100%")
            out.append({"hurdle": float(t["hurdle"]), "lp_share": float(t["lp_share"])})
        return out
    if not _num(v):
        raise ValueError(f"{label}: a number")
    return rng(float(v))


def clean(overrides, strict=True):
    """The user's changed inputs, checked one by one. strict: a bad or unknown one is a ValueError; else it is dropped."""
    out = {}
    for k, v in (overrides or {}).items():
        f = FIELDS.get(k)
        try:
            if f is None:
                raise ValueError(f"Unknown input: {k}")
            out[k] = _check(f, v)
        except ValueError:
            if strict:
                raise
    return out


def to_case(ov):
    """The devfinance case for checked overrides (the Monte Carlo's settings left out)."""
    a = copy.deepcopy(KIT)
    a.update(copy.deepcopy(SCREEN_DEFAULTS))
    for k, v in ov.items():
        if k.startswith("mc_"):
            continue
        if k.startswith("takeout."):
            a["takeout"][k[8:]] = v
        else:
            a[k] = copy.deepcopy(v)
    return a


def mc_settings(ov):
    return {k: ov.get(k, d) for k, d in MC_DEFAULTS.items()}


def _fit_hold(a):
    """A delay can push the tenant work past the sale: the sale then moves later by just enough. Returns the moved months."""
    need = len(a["hard_curve"]) + a["delay"] + a["ti_lc_months"]
    moved = max(0, need - a["hold_months"])
    a["hold_months"] += moved
    return moved


def _model(a):
    return df.development_model(a, full=True, lenient=True)


def annual(rows, hold):
    """Tax-year roll-up: months 0-11 are year 1, 12-23 year 2, ... with the sale month in the last year."""
    last = (hold - 1) // 12 + 1
    keys = ["spend", "interest", "noi", "capex", "net_sale", "draw", "payoff", "equity_cf"]
    if rows and "tax" in rows[0]:
        keys += ["tax", "after_tax_equity_cf"]
    out = {}
    for r in rows:
        y = min(r["month"] // 12 + 1, last)
        d = out.setdefault(y, dict({k: 0.0 for k in keys}, year=y, months=0, closing=0.0))
        for k in keys:
            d[k] += r[k]
        d["months"] += 1
        d["closing"] = r["closing"]
    return [out[y] for y in sorted(out)]


def stress(a):
    """The case and its stresses, relative to the user's own numbers."""
    sc, sd, sr, scap = a["stress_cost"], a["stress_delay"], a["stress_rent"], a["stress_cap"]
    table = [("Base case", {}),
             (f"Hard cost +{sc * 100:g}%", {"hard_factor": a["hard_factor"] * (1 + sc)}),
             (f"Opening {sd} months late", {"delay": a["delay"] + sd}),
             (f"Rent -{sr * 100:g}%", {"rent": a["rent"] * (1 - sr)}),
             (f"Exit cap +{scap * 1e4:g} bp", {"exit_cap": a["exit_cap"] + scap})]
    table.append(("All four together", {k: v for _, ov in table[1:] for k, v in ov.items()}))
    out = []
    for name, ov in table:
        b = df.case(ov, a)
        moved = _fit_hold(b)
        row = {"name": name, "moved": moved}
        try:
            s, _ = _model(b)
        except (ValueError, ArithmeticError) as e:
            row["error"] = str(e)
            out.append(row)
            continue
        at = s.get("after_tax")
        row.update(cost=s["cost"], yield_on_cost=s["yield_on_cost"], peak_debt=s["peak_debt"], gross_calls=s["gross_calls"],
                   property_irr=s["property_cf"]["irr"], equity_irr=s["equity_cf"]["irr"], equity_npv=s["equity_npv"],
                   equity_multiple=s["equity_cf"]["multiple"],
                   after_tax_equity_irr=at["equity"]["irr"] if at else None, after_tax_equity_npv=at["equity"]["npv"] if at else None)
        out.append(row)
    return out


def _money(v):
    return f"${v:,.0f}" if v >= 0 else f"-${-v:,.0f}"


def _pct(v):
    return "not defined" if v is None else f"{v * 100:.2f}%"


def run(overrides=None, brief=False):
    """One run for the screen: headline numbers, warnings, notes and (unless brief) the ledger, roll-up and stresses."""
    ov = clean(overrides)
    a = to_case(ov)
    s, rows = _model(a)
    at = s.get("after_tax")
    eq, pr = s["equity_cf"], s["property_cf"]
    tk = s["takeout"]
    payoff = math.fsum(r["payoff"] for r in rows)
    first_used = min(a["equity_first_loss"], s["cost"])
    loan_for_cost = math.fsum(r["draw"] - r["interest_drawn"] for r in rows)
    shortfall = s["cost"] - first_used - loan_for_cost
    interest_drawn = math.fsum(r["interest_drawn"] for r in rows)
    warnings, notes = [], []
    if s.get("waterfall_error"):
        why = {"Later call needs a re-entry/clawback rule": "the equity is called again after the first hurdle was paid, "
               "and the waterfall has no re-entry or clawback rule", "Tiers must have rising hurdles": "the hurdles must rise from tier to tier"}
        warnings.append(f"The waterfall cannot run: {why.get(s['waterfall_error'], s['waterfall_error'])}. The partners' results are left out.")
    if shortfall > 1:
        months = [r["month"] for r in rows if r["closing"] >= a["loan_commitment"] - 1e-6 and r["spend"] > r["draw"] + 1e-6 and r["month"] > 0]
        warnings.append(f"The loan runs out: equity pays {_money(shortfall)} of cost beyond its {_money(first_used)} first-loss amount"
                        + (f", from month {months[0]}" if months else "") + ".")
    if eq["irr"] is None:
        warnings.append("The equity cash flows change sign more than once, so the equity IRR is not defined. Use the NPV.")
    if at and at["equity"]["irr"] is None and eq["irr"] is not None:
        warnings.append("The after-tax equity cash flows change sign more than once, so their IRR is not defined. Use the NPV.")
    if s["yield_on_cost"] < a["exit_cap"]:
        warnings.append(f"The yield on cost ({_pct(s['yield_on_cost'])}) is below the exit cap rate ({_pct(a['exit_cap'])}): "
                        "at stabilization the building is worth less than it costs.")
    if tk["capacity"] < payoff - 1:
        warnings.append(f"The permanent loan screen sizes {_money(tk['capacity'])} ({tk['binding'].replace('_', ' ')} limit), "
                        f"less than the {_money(payoff)} construction loan it would repay.")
    lev = "levered" if eq["irr"] is not None and pr["irr"] is not None and eq["irr"] > pr["irr"] else None
    notes.append(f"Total cost {_money(s['cost'])}, stabilized NOI {_money(s['noi'])}: a {_pct(s['yield_on_cost'])} yield on cost "
                 f"against a {_pct(a['exit_cap'])} exit cap rate.")
    notes.append(f"The property earns {_pct(pr['irr'])} before tax and the equity {_pct(eq['irr'])}"
                 + (" (leverage helps)" if lev else "") + f", on {_money(s['gross_calls'])} of equity calls.")
    if at:
        notes.append(f"After tax the equity earns {_pct(at['equity']['irr'])} and pays {_money(at['equity']['tax_total'])} of income tax, "
                     f"{_money(at['equity']['tax_on_sale'])} of it on the sale. Rates used: ordinary {_pct(at['rates']['ordinary'])}, "
                     f"capital gains {_pct(at['rates']['capital_gains'])}, recapture {_pct(at['rates']['recapture'])}, "
                     "each with the state rate and the investment income tax added.")
    else:
        notes.append("After-tax returns are off: turn on Work out after-tax returns under Income tax.")
    if not a["property_tax_rate"]:
        notes.append("No property tax rate is entered, so the operating expense per SF is taken to include the tax.")
    if interest_drawn > 0:
        notes.append(f"The interest reserve draws {_money(interest_drawn)} of construction interest on the loan.")
    hero = at["equity"]["irr"] if at else eq["irr"]
    kpis = [
        {"label": "Equity IRR after tax" if at else "Equity IRR", "value": hero, "fmt": "%", "tone": "hero",
         "sub": f"Before tax {_pct(eq['irr'])}" if at else f"Multiple {eq['multiple']:.2f}x" if eq["multiple"] else ""},
        {"label": "Property IRR" + (" after tax" if at else ""), "value": at["property"]["irr"] if at else pr["irr"], "fmt": "%",
         "sub": f"Before tax {_pct(pr['irr'])}" if at else "Unlevered"},
        {"label": "Total development cost", "value": s["cost"], "fmt": "$", "sub": f"Interest {_money(s['interest'])} on top"},
        {"label": "Yield on cost", "value": s["yield_on_cost"], "fmt": "%", "sub": f"Exit cap {_pct(a['exit_cap'])}",
         "tone": "bad" if s["yield_on_cost"] < a["exit_cap"] else ""},
        {"label": "Peak loan balance", "value": s["peak_debt"], "fmt": "$", "sub": f"Commitment {_money(a['loan_commitment'])}"},
        {"label": "Equity calls", "value": s["gross_calls"], "fmt": "$", "sub": f"Multiple {eq['multiple']:.2f}x" if eq["multiple"] else ""},
        {"label": "Equity NPV" + (" after tax" if at else ""), "value": at["equity"]["npv"] if at else s["equity_npv"], "fmt": "$",
         "sub": f"At {_pct(a['equity_discount'])}", "tone": "bad" if (at["equity"]["npv"] if at else s["equity_npv"]) < 0 else ""},
        {"label": "Value at sale", "value": s["gross_value"], "fmt": "$", "sub": f"Month {a['hold_months']}"},
    ]
    out = {"inputs": ov, "kpis": kpis, "warnings": warnings, "notes": notes}
    if brief:
        return out
    summary = {k: v for k, v in s.items()}
    summary.update(equity_first_loss_used=first_used, loan_for_cost=loan_for_cost, cost_shortfall=max(0.0, shortfall),
                   interest_drawn=interest_drawn, interest_paid_by_equity=s["interest"] - interest_drawn, loan_payoff=payoff)
    uses = [["Land", math.fsum(r["land"] for r in rows)], ["Soft cost", math.fsum(r["soft"] for r in rows)],
            ["Hard cost", math.fsum(r["hard"] for r in rows)], ["Delay carrying cost", math.fsum(r["extension"] for r in rows)],
            ["Tenant improvements and commissions", math.fsum(r["ti_lc"] for r in rows)],
            ["Loan fee and recording tax", math.fsum(r["financing"] for r in rows)],
            ["Property tax while building", math.fsum(r["property_tax"] for r in rows)]]
    out.update(case=a, summary=summary, rows=rows, annual=annual(rows, a["hold_months"]), scenarios=stress(a), uses=uses,
               mc=mc_settings(ov))
    return out


def _pctl(v, p):
    return v[max(0, math.ceil(len(v) * p / 100) - 1)]


def _dist(vals):
    v = sorted(vals)
    if not v:
        return None
    return {"p5": _pctl(v, 5), "p50": _pctl(v, 50), "p95": _pctl(v, 95), "mean": statistics.fmean(v), "min": v[0], "max": v[-1]}


def simulate_case(overrides=None, n=None, seed=None):
    """Monte Carlo around the user's case: correlated rent, exit cap, hard cost and delay shocks (the kit's experiment,
    with each shock taken relative to the case). Percentiles are nearest-rank. The spreads are assumptions: a percentile
    is conditional on them, never a guaranteed ceiling. On the kit's example with the kit's settings it reproduces
    devfinance.simulate."""
    ov = clean(overrides)
    a0, mc = to_case(ov), mc_settings(ov)
    n = int(n or mc["mc_trials"])
    seed = mc["mc_seed"] if seed is None else seed
    if n < 1:
        raise ValueError("Need trials")
    if mc["mc_delay_long"] < mc["mc_delay_short"]:
        raise ValueError("The long delay must be at least the short delay")
    df.development_model(a0, full=False)   # the case itself must run
    taxed = bool(a0["income_tax"])
    rsd, csd, corr, ksd = mc["mc_rent_sd"], mc["mc_cap_sd"], mc["mc_cap_corr"], mc["mc_cost_sd"]
    rent0, cap0, hf0, d0 = a0["rent"], a0["exit_cap"], a0["hard_factor"], a0["delay"]
    rng = random.Random(seed)
    pts, moved, failed = [], 0, 0
    for _ in range(n):
        demand, cost, noise, delay_noise = [rng.gauss(0, 1) for _ in range(4)]
        rent = max(rent0 - RENT_CLAMP * rent0 * rsd, min(rent0 + RENT_CLAMP * rent0 * rsd, rent0 + rent0 * rsd * demand))
        cap = max(max(cap0 - CAP_CLAMP[0] * csd, 0.2 * cap0), min(cap0 + CAP_CLAMP[1] * csd,
                                                                 cap0 + csd * (corr * demand + math.sqrt(1 - corr * corr) * noise)))
        hard = hf0 * max(1 - COST_CLAMP[0] * ksd, min(1 + COST_CLAMP[1] * ksd, 1 + ksd * cost))
        timing = 0.60 * cost + 0.80 * delay_noise
        delay = d0 + (0 if timing < 0.5 else (mc["mc_delay_short"] if timing < 1.5 else mc["mc_delay_long"]))
        a = df.case({"hard_factor": max(hard, 0.01), "delay": delay, "rent": rent, "exit_cap": cap}, a0)
        moved += _fit_hold(a) > 0
        try:
            p, rows = df.development_model(a, full=False)
        except ValueError:   # e.g. NOI at or below zero at a low rent: counted, left out of the percentiles
            failed += 1
            continue
        p.update(rent=rent, exit_cap=cap, hard_factor=hard, delay=delay,
                 equity_irr=df.irr([r["equity_cf"] for r in rows]), property_irr=df.irr([r["property_cf"] for r in rows]),
                 peak_debt=max(r["closing"] for r in rows))
        if taxed:
            t = df.after_tax(a, rows)
            p.update(after_tax_equity_irr=t["equity"]["irr"], after_tax_equity_npv=t["equity"]["npv"])
        pts.append(p)
    if not pts:
        raise ValueError("No trial could run: the shocks are too wide for this case")
    m = len(pts)
    out = {"n": n, "ran": m, "failed": failed, "sale_moved": moved, "seed": seed, "settings": mc, "taxed": taxed,
           "calls_limit": mc["mc_calls_limit"]}
    keys = ["property_npv", "equity_npv", "gross_calls", "interest", "peak_debt", "equity_irr", "property_irr"]
    keys += ["after_tax_equity_irr", "after_tax_equity_npv"] if taxed else []
    for key in keys:
        vals = [p[key] for p in pts if p[key] is not None]
        out[key] = _dist(vals)
        if out[key] is not None and key.endswith("irr"):
            out[key]["undefined"] = m - len(vals)
    for key in ["property_npv", "equity_npv"] + (["after_tax_equity_npv"] if taxed else []):
        out[key]["negative_fraction"] = sum(p[key] < 0 for p in pts) / m
    out["calls_over_limit"] = sum(p["gross_calls"] > mc["mc_calls_limit"] for p in pts) / m
    target = "after_tax_equity_npv" if taxed else "equity_npv"
    v = sorted(p[target] for p in pts)
    lo, hi = v[0], v[-1]
    bins = 24
    width = (hi - lo) / bins or 1.0
    counts = [0] * bins
    for x in v:
        counts[min(bins - 1, int((x - lo) / width))] += 1
    out["histogram"] = {"of": target, "edges": [lo + i * width for i in range(bins + 1)], "counts": counts}
    drivers = []
    for key, label in [("rent", "Rent"), ("exit_cap", "Exit cap rate"), ("hard_factor", "Hard cost"), ("delay", "Delay")]:
        xs = [p[key] for p in pts]
        if len(set(xs)) > 1 and len(set(v)) > 1:
            drivers.append({"driver": label, "correlation": statistics.correlation(xs, [p[target] for p in pts])})
    out["drivers"] = sorted(drivers, key=lambda d: -abs(d["correlation"]))
    return out
