"""Add the Construction Finance AI Kit to Bidline's knowledge seed. Run: python packaging/finance_kit/add_finance_kit.py

What goes in (app/data/knowledge/seed.json):
  * the kit's 59 notes (knowledge.jsonl) as records numbered from 101 in their category (KNW-FIN-000101.., KNW-PC-000101..), each citing the textbook pages it was read from and the
    kit itself, marked AI-extracted until someone reviews it;
  * 13 formula records KNW-FIN-000027..39 for what the library lacked (pricing on margin, overhead recovery, residual land,
    sale proceeds, first-loss draws, funding gaps, reserve cures, market vacancy, rent abatement, contractor ratios, the
    promote and hurdle accrual), each with test cases that knowledge.validate() runs, and their estimating_formulas rows;
  * the kit's textbooks as cataloged sources (license left "Not confirmed", like every third-party book) and the kit.
Not added: the kit's practice dialogues (chat-model training data) and its evaluation questions and key, which live in
tests/finance_eval/ so the answers never enter the search index.

Safe to run again: it removes what an earlier run added before adding it anew, and bumps the seed version so every
installed library rebuilds its seed tables (the user's own records and reviews are kept)."""
import datetime as dt, hashlib, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "..", "..", "app", "data", "knowledge", "seed.json")
CAT = "Construction Financial Management"
NOTE_BASE = 100            # kit notes are numbered from 101 within their category
KIT_SRC = "SRC-BL-FINKIT"
LICENSE = "Not confirmed: record the permission before extracting, indexing, training on or redistributing anything from it."

# kit textbook id -> Bidline source id, author, short title
BOOKS = {
    "B01": ("SRC-FK-STAIGER", "Roger Staiger", "Foundations of Real Estate Financial Modelling", "3rd edition", "2024", "Routledge"),
    "B02": ("SRC-FK-LONG", "Charles Long", "Finance for Real Estate Development", "", "2011", "Urban Land Institute"),
    "B03": ("SRC-FK-PETERSON-ACCT", "Steven J. Peterson", "Construction Accounting and Financial Management", "", "", "Pearson"),
    "B04": ("SRC-FK-GELTNER", "David Geltner, Norman Miller, Jim Clayton, Piet Eichholtz",
            "Commercial Real Estate Analysis and Investments", "2nd edition", "", "South-Western"),
    "B05": ("SRC-FK-HENDRICKSON", "Chris Hendrickson, Tung Au", "Project Management for Construction", "", "", "Carnegie Mellon University"),
    "B06": ("SRC-FK-COLLIER", "Nathan S. Collier, Courtland A. Collier, Don A. Halperin", "Construction Funding", "4th edition", "2008", "Wiley"),
    "B07": ("SRC-FK-BRUEGGEMAN", "William B. Brueggeman, Jeffrey D. Fisher", "Real Estate Finance and Investments", "17th edition", "", "McGraw-Hill"),
    "B08": ("SRC-FK-HAVARD", "Tim Havard", "Financial Feasibility Studies for Property Development", "", "2014", "Routledge"),
    "B09": ("SRC-FK-PEISER", "Richard B. Peiser, David Hamilton", "Professional Real Estate Development", "4th edition", "2023", "Urban Land Institute"),
    "B10": ("SRC-FK-MILES", "Mike E. Miles, Laurence M. Netherton, Adrienne Schmitz", "Real Estate Development", "5th edition", "2015", "Urban Land Institute"),
    "B11": ("SRC-FK-HIGHAM", "Anthony Higham, Carl Bridge, Peter Farrell", "Project Finance for Construction", "", "2017", "Routledge"),
    "B12": ("SRC-FK-BODMER", "Edward Bodmer", "Corporate and Project Finance Modeling", "", "2015", "Wiley"),
    "PET3": ("SRC-FK-PETERSON3", "Steven J. Peterson", "Construction Accounting and Financial Management", "3rd edition", "", "Pearson"),
    "BF16": ("SRC-FK-BRUEGGEMAN16", "William B. Brueggeman, Jeffrey D. Fisher", "Real Estate Finance and Investments", "16th edition", "", "McGraw-Hill"),
    "YES2": ("SRC-YESCOMBE", "E. R. Yescombe", "Principles of Project Finance", "2nd edition", "2014", "Academic Press (Elsevier)"),
    "FIN3": ("SRC-FK-FINNERTY3", "John D. Finnerty", "Project Financing: Asset-Based Financial Engineering", "3rd edition", "2013", "Wiley"),
    "A13": ("SRC-FK-READINGLIST", "The user", "Reading list: teaching an AI to read construction plans and estimate", "", "2026", ""),
}

# public online sources the user named (Dec 2026): read through their published pages, cited by page, section or chapter
WEB_LICENSE_GOV = "U.S. government work: "
WEB = {
    "GAO20": dict(sid="SRC-WEB-GAO-COST", author="U.S. Government Accountability Office", title="Cost Estimating and Assessment Guide (GAO-20-195G)",
                  publisher="GAO", edition="", year="2020", url="https://www.gao.gov/assets/gao-20-195g.pdf", type="U.S. government publication",
                  license=WEB_LICENSE_GOV + "GAO states the guide is not subject to U.S. copyright and may be reproduced without its permission; images it took from others may need their owners' permission.",
                  read="Read online: the table of contents, chapters 1 and 3, the chapter 11 and 12 page and figure listings and chapters 3-5 in full; the chapter 11-12 body text was not available in the copy reached, so those notes rest on the listings and are cited by chapter and page."),
    "FHWA": dict(sid="SRC-WEB-FHWA-P3VALUE", author="Wim Verdouw, Marcel Ham (IMG Rebel) for FHWA", title="Guide to P3-VALUE 2.3: User Guide and Concept Guide (FHWA-HIN-21-004)",
                 publisher="Federal Highway Administration", edition="2.3", year="2021", url="https://www.fhwa.dot.gov/ipd/pdfs/p3/p3_value_2_3_user_guide_0221.pdf",
                 type="U.S. government publication", license=WEB_LICENSE_GOV + "FHWA report; its distribution statement reads 'No restrictions'.",
                 read="Read online: Part I through section 3.1.15 (pp. 1-34) and the Part II contents; later calculation chapters known from the contents only."),
    "DOE": dict(sid="SRC-WEB-DOE-DATACENTER", author="Otto Van Geet, David Sickinger (NREL) for DOE FEMP", title="Best Practices Guide for Energy-Efficient Data Center Design",
                publisher="U.S. Department of Energy, Federal Energy Management Program", edition="revised", year="2024",
                url="https://www.energy.gov/sites/default/files/2024-07/best-practice-guide-data-center-design_0.pdf", type="Government-funded publication",
                license="Not confirmed: written by NREL staff for DOE; the guide and its web page carry no reuse statement. Methods are restated in Bidline's own words.",
                read="Read online in full."),
    "OCC": dict(sid="SRC-WEB-OCC-CRE", author="Office of the Comptroller of the Currency", title="Comptroller's Handbook: Commercial Real Estate Lending",
                publisher="OCC", edition="", year="2022", url="https://www.occ.gov/publications-and-resources/publications/comptrollers-handbook/files/commercial-real-estate-lending/pub-ch-commercial-real-estate.pdf",
                type="U.S. government publication", license=WEB_LICENSE_GOV + "a federal agency publication; the page gives no separate statement.",
                read="Read online: the risk discussion, policy guidelines and interagency LTV table (to about p. 45); the later monitoring and disbursement sections were not reached."),
    "MIT11431": dict(sid="SRC-WEB-MIT-11431", author="David Geltner, Tod McGrath", title="MIT OpenCourseWare 11.431J Real Estate Finance and Investment (Fall 2006), lecture notes",
                     publisher="MIT OpenCourseWare", edition="", year="2006", url="https://ocw.mit.edu/courses/11-431j-real-estate-finance-and-investment-fall-2006/pages/lecture-notes/",
                     type="Open courseware", license="Not confirmed for commercial use: published under Creative Commons BY-NC-SA 4.0 (non-commercial, share-alike). Nothing is copied; methods are restated in Bidline's own words.",
                     read="Read online: the lecture list and the notes for lectures 12 and 15."),
}
SRC_ID = {**{k: v[0] for k, v in BOOKS.items()}, **{k: v["sid"] for k, v in WEB.items()}, "HEN": "SRC-FK-HENDRICKSON"}
HEN_URL = "https://www.cmu.edu/cee/projects/PMbook/index.html"   # the kit's B05 source: Hendrickson's book is free online (educational use with citation)

# which notes are cost control or contract administration rather than development finance, and where each kind is used
CATEGORY = {"YS02": "Contract Administration", "YS03": "Contract Administration", "YS04": "Construction Risk Management",
            "PT03": "Project Controls", "W01": "Construction Risk Management", "W02": "Construction Risk Management", "W03": "Construction Risk Management",
            "W07": "Estimating Methodology and Calculations", "W08": "Estimating Methodology and Calculations", "H01": "Estimating Methodology and Calculations", "H02": "Project Controls", "X02": "Project Controls",
            "X03": "Project Controls", "H03": "Project Controls", "F02": "Contract Administration"}
PREFIX = {CAT: "FIN", "Project Controls": "PC", "Contract Administration": "CA", "Estimating Methodology and Calculations": "EST",
          "Construction Risk Management": "RISK"}
ALREADY_CATALOGED = {"SRC-YESCOMBE"}   # in the seed already, with its own note: cite it, do not add it again
CONTRACTOR = {"YS02", "YS03", "YS04", "PT01", "PT02", "PT03", "PT04", "PT05", "PT06", "PT07", "PT08", "PT09", "PT10", "PT11", "PT12", "P01", "P02", "P03", "F01", "F02", "F03", "H01", "H02", "H03", "X01", "X02", "X03"}
MODULES = [  # (ids or prefixes, modules)
    (("W01", "W02", "W03"), [28, 15]), (("W04", "W05", "W06"), [42, 43]), (("W07", "W08"), [44, 13]), (("W09", "W10", "W11", "W14"), [42, 39]),
    (("W12",), [32, 42]), (("W13",), [43, 41]), (("W15",), [41, 43]),
    (("YS01", "YS06", "YS07", "YS08", "YS09", "FN02", "FN03", "FN04"), [42, 39]), (("YS02", "YS03"), [37, 29]), (("YS04",), [28, 42]),
    (("YS05", "FN06"), [42, 28]), (("FN01",), [43, 28]), (("FN05",), [43, 41]),
    (("PT01", "PT02", "PT05", "PT06", "PT07", "PT08", "PT10", "PT11", "PT12"), [24, 38, 46]),
    (("PT04",), [24, 14]), (("PT09",), [32, 36]), (("PT03",), [31, 32]),
    (("BF01", "BF03", "BF04"), [42]), (("BF02",), [41]), (("BF05", "BF06"), [41, 28]), (("BF07", "BF08"), [42, 39]), (("BF09",), [41, 42]),
    (("A00", "I", "E", "Q01", "B72", "P01"), [41, 45]),
    (("S01", "G", "U", "V0", "M", "L01", "L02", "C01", "X04", "X05", "R01", "R02", "R04"), [39, 41, 43]),
    (("S02", "C02", "C03", "D", "X06", "X07", "B71"), [42, 39]),
    (("S03", "L03", "R03"), [41, 42]),
    (("S04", "V03", "R05", "R06"), [28, 41]),
    (("P02", "P03", "F01", "F03"), [24, 38, 46]),
    (("H01",), [14, 15]),
    (("H02", "X02"), [33, 31]),
    (("H03", "X03", "F02"), [32, 36]),
    (("X01",), [12, 14]),
]
# notes whose arithmetic Bidline now runs, and where
IMPLEMENTED = {"S03": "distribute()", "R03": "distribute()", "R02": "development_model()", "R01": "KIT_RETAIL_CASE",
               "R04": "takeout(), loan_size()", "R05": "scenarios()", "R06": "simulate()", "X04": "residual_land()",
               "X05": "irr(), irr_roots()", "X06": "loan_size(), funding_gap()", "X07": "sculpted_debt()", "C03": "interest_on_balances()",
               "P02": "overhead_recovery()", "P03": "price_at_margin()", "F02": "pay_certificate()", "F03": "operating_ratios()",
               "H03": "peak_borrowing()", "X03": "earned_value()", "G01": "market_vacancy()", "G02": "net_sale_proceeds()",
               "D03": "reserve_cure()", "U04": "rent_abatement_loss()", "PT01": "contractor_ratios()", "PT02": "contractor_ratios()",
               "PT04": "labor_burden()", "PT06": "required_revenue()", "PT09": "peak_borrowing()", "PT11": "effective_loan_cost(), apy()",
               "BF01": "effective_loan_cost()", "BF02": "effective_rent()", "BF03": "loan_from_dcr()", "BF04": "leverage_break_even_rate()",
               "BF05": "irr_partition(), simulate()", "BF07": "capitalized_construction_loan()", "BF08": "release_prices()", "BF09": "distribute()"}
# kit notes written when the supplied Peterson and Brueggeman copies were unreadable: point them at the complete copies read later
IMPLEMENTED.update({"YS01": "leverage_return()", "YS03": "delay_ld_rate()", "YS05": "swap_all_in_rate()", "YS06": "debt_capacity()",
                    "YS07": "repayment_schedule(), average_life()", "YS08": "commitment_fees()", "YS09": "takeout(), loan_size()",
                    "FN02": "debt_capacity(), coverage_ratios()", "FN03": "wacc(), capm()", "FN04": "development_model()",
                    "FN05": "expand_option_value()", "FN06": "swap_all_in_rate()"})
SUPERSEDED = {"P01": "PT04", "B71": "BF07", "B72": "BF09"}
ONLINE_NOTES = "online_notes.jsonl"   # Bidline's own notes from the public online sources in WEB
TEXTBOOK_NOTES = "textbook_notes.jsonl"   # Bidline's own notes from the complete Peterson (3rd ed.) and Brueggeman & Fisher (16th ed.)


def modules_for(kid):
    for keys, mods in MODULES:
        if any(kid == k or (len(k) < 3 and kid.startswith(k)) for k in keys):
            return mods
    return [41]


def plain(s):
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = s.replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def split_note(text):
    """(definition, procedure lines): the first paragraph, then every later paragraph and table row as one line each."""
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    lines = []
    for p in paras[1:]:
        if p.startswith("|"):
            rows = [r for r in p.splitlines() if r.strip().startswith("|")]
            head = [plain(c) for c in rows[0].strip().strip("|").split("|")]
            for r in rows[2:]:
                cells = [plain(c) for c in r.strip().strip("|").split("|")]
                lines.append("; ".join(f"{h}: {c}" if h and i else c for i, (h, c) in enumerate(zip(head, cells)) if c))
        else:
            lines.append(plain(p))
    return plain(paras[0]), lines


def pages(intervals):
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in intervals)


def io(*items):
    return [{"symbol": s, "description": d, "unit": u} for s, d, u in items]


# ---------------------------------------------------------------- the formulas the library lacked
FORMULAS = [
    dict(n=27, concept="Selling price from a target margin", sub="Contractor pricing",
         definition="A margin is profit as a share of the selling price, so the price is cost divided by one minus the margin. Adding the margin to cost (a markup) under-prices the job.",
         formula="price = cost / (1 - margin)", expr="cost / (1 - margin)",
         inputs=io(("cost", "All-in job cost", "$"), ("margin", "Target gross margin on price", "fraction")), outputs=io(("price", "Selling price", "$")),
         tests=[{"inputs": {"cost": 600000, "margin": 0.2}, "expected": 750000}], rules=["0 <= margin < 1", "Name the denominator: price, not cost"],
         limits="Margin on price; a markup on cost is cost x (1 + markup).", kit="P03", fn="price_at_margin()", modules=[16, 24, 35], apps=["walls", "framing", "gc"]),
    dict(n=28, concept="Overhead under-recovery", sub="Contractor overhead",
         definition="Overhead allocated at a rate set on the budgeted base recovers only that rate times the actual base; the rest of the overhead is unrecovered.",
         formula="under-recovery = overhead x (1 - actual base / budgeted base)", expr="overhead * (1 - actual_base / budget_base)",
         inputs=io(("overhead", "Company overhead for the period", "$"), ("budget_base", "Budgeted allocation base", "$"), ("actual_base", "Actual eligible base", "$")),
         outputs=io(("under", "Unrecovered overhead (negative is over-recovery)", "$")),
         tests=[{"inputs": {"overhead": 600000, "budget_base": 6000000, "actual_base": 5000000}, "expected": 100000}],
         rules=["budget_base > 0"], limits="The rate is overhead / budgeted base; recompute it when volume forecasts change.", kit="P02",
         fn="overhead_recovery()", modules=[24, 38, 46], apps=["walls", "framing", "gc"]),
    dict(n=29, concept="Residual land value (profit on all cost)", sub="Development feasibility",
         definition="The price a seller can be paid when profit is a share of all cost: the total cost the net value supports, less non-land cost, divided by one plus acquisition charges that scale with the land price. A negative result means even free land misses the target.",
         formula="L = (V / (1 + p) - C) / (1 + a)", expr="(value / (1 + profit) - nonland) / (1 + acq)",
         inputs=io(("value", "Net value or proceeds at realization", "$"), ("profit", "Required profit on all cost", "fraction"),
                   ("nonland", "All non-land cost", "$"), ("acq", "Acquisition charges as a share of land price", "fraction")),
         outputs=io(("L", "Price to the seller", "$")),
         tests=[{"inputs": {"value": 16800000, "profit": 0.2, "nonland": 11900000, "acq": 0.05}, "expected": 2000000}],
         rules=["Same date and basis for value and cost", "Charges apply to the land price, not to land plus charges"],
         limits="Assumes the land price changes nothing else (debt, fees, taxes, tiers); otherwise solve the whole model.", kit="X04",
         fn="residual_land()", modules=[39, 41, 43], apps=["gc", "store"]),
    dict(n=30, concept="Net equity proceeds from a sale", sub="Valuation",
         definition="Sale value is next year's NOI capitalized at the exit cap rate; selling cost comes off the gross value and the loan payoff off what is left.",
         formula="equity = NOI x (1 + g) / cap x (1 - selling cost) - payoff", expr="noi * (1 + g) / cap * (1 - sc) - payoff",
         inputs=io(("noi", "Final year NOI", "$/yr"), ("g", "Forward NOI growth", "fraction"), ("cap", "Exit cap rate", "fraction"),
                   ("sc", "Selling cost", "fraction"), ("payoff", "Loan payoff at sale", "$")),
         outputs=io(("equity", "Net equity sale proceeds", "$")),
         tests=[{"inputs": {"noi": 588235.2941176471, "g": 0.02, "cap": 0.06, "sc": 0.02, "payoff": 0}, "expected": 9800000}],
         rules=["Capitalize the forward year's NOI", "Deduct the payoff once"], limits="Excludes the final year's operating cash.", kit="G02",
         fn="net_sale_proceeds()", modules=[41, 43], apps=["gc", "store", "datacenter"]),
    dict(n=31, concept="Construction draw after first-loss equity", sub="Construction finance",
         definition="When equity funds costs first, the loan advances only once the equity is spent, and never more than the undrawn commitment.",
         formula="draw = min(undrawn, max(0, spend - equity remaining))", expr="min(undrawn, max(0, spend - equity_left))",
         inputs=io(("spend", "This month's eligible cost", "$"), ("equity_left", "First-loss equity not yet spent", "$"), ("undrawn", "Undrawn loan commitment", "$")),
         outputs=io(("draw", "Loan advance", "$")),
         tests=[{"inputs": {"spend": 900000, "equity_left": 250000, "undrawn": 5000000}, "expected": 650000},
                {"inputs": {"spend": 900000, "equity_left": 250000, "undrawn": 400000}, "expected": 400000}],
         rules=["Keep requested, approved and funded draws apart"], limits="Cost beyond the commitment falls to equity or is a funding gap.",
         kit="R02", fn="development_model()", modules=[42, 39], apps=["gc"]),
    dict(n=32, concept="Construction funding gap with an interest-only sublimit", sub="Construction finance",
         definition="Remaining sources against remaining uses, where part of the undrawn loan may only pay interest: that part counts only up to the interest still to pay.",
         formula="gap = max(0, uses + interest - cash - equity - (undrawn - sublimit) - min(sublimit, interest))",
         expr="max(0, uses + interest - cash - equity - (undrawn - sublimit) - min(sublimit, interest))",
         inputs=io(("uses", "Remaining non-interest uses", "$"), ("interest", "Remaining interest", "$"), ("cash", "Cash on hand", "$"),
                   ("equity", "Committed equity not yet funded", "$"), ("undrawn", "Undrawn loan, sublimit included", "$"),
                   ("sublimit", "Interest-only sublimit (not transferable)", "$")),
         outputs=io(("gap", "Shortfall", "$")),
         tests=[{"inputs": {"uses": 1000000, "interest": 50000, "cash": 100000, "equity": 0, "undrawn": 1000000, "sublimit": 200000}, "expected": 100000}],
         rules=["Restricted capacity counts only for its permitted use"], limits="Assumes every source is available when needed.", kit="X06",
         fn="funding_gap()", modules=[42], apps=["gc"]),
    dict(n=33, concept="Debt service uncovered after a reserve draw", sub="Debt service cover",
         definition="A reserve draw pays part of a service shortfall; it does not raise CFADS, so the cover ratio before the cure is unchanged.",
         formula="uncovered = max(0, service - CFADS - reserve)", expr="max(0, service - cfads - reserve)",
         inputs=io(("cfads", "Cash flow available for debt service", "$"), ("service", "Scheduled debt service", "$"), ("reserve", "Reserve available to draw", "$")),
         outputs=io(("uncovered", "Service still uncovered", "$")),
         tests=[{"inputs": {"cfads": 800000, "service": 1000000, "reserve": 150000}, "expected": 50000}],
         rules=["Report DSCR = CFADS / service before the cure"], limits="Covenant tests may define cures differently: read the loan.", kit="D03",
         fn="reserve_cure()", modules=[42], apps=["gc", "datacenter"]),
    dict(n=34, concept="Market vacancy after deliveries and absorption", sub="Market analysis",
         definition="Occupied space grows by net absorption; total space grows by deliveries less removals; vacancy is the unoccupied share of the new total.",
         formula="vacancy = 1 - (inventory x (1 - vacancy0) + absorption) / (inventory + delivered - removed)",
         expr="1 - (inventory * (1 - vac0) + absorbed) / (inventory + delivered - removed)",
         inputs=io(("inventory", "Starting inventory", "SF"), ("vac0", "Starting vacancy", "fraction"), ("delivered", "New deliveries", "SF"),
                   ("removed", "Space removed", "SF"), ("absorbed", "Net absorption", "SF")),
         outputs=io(("vacancy", "Ending vacancy", "fraction")),
         tests=[{"inputs": {"inventory": 1000000, "vac0": 0.1, "delivered": 100000, "removed": 0, "absorbed": 50000}, "expected": 0.13636363636363635}],
         rules=["Use one market definition for every term"], limits="A market-level identity; it says nothing about one building's lease-up.",
         kit="G01", fn="market_vacancy()", modules=[43], apps=["gc", "store"]),
    dict(n=35, concept="Temporary rent abatement loss", sub="Leasing",
         definition="Rent lost while a lease provision cuts base rent to a share of normal for a fixed number of months.",
         formula="loss = SF x annual rent / 12 x (1 - share paid) x months", expr="sf * rent / 12 * (1 - paid) * months",
         inputs=io(("sf", "Leased area", "SF"), ("rent", "Base rent", "$/SF/yr"), ("paid", "Share of rent still paid", "fraction"), ("months", "Months affected", "months")),
         outputs=io(("loss", "Rent lost", "$")),
         tests=[{"inputs": {"sf": 10000, "rent": 24, "paid": 0.5, "months": 3}, "expected": 30000}],
         rules=["Confirm whether rent is quoted annually or monthly"], limits="A temporary loss: do not capitalize it as if permanent.", kit="U04",
         fn="rent_abatement_loss()", modules=[41], apps=["store", "gc"]),
    dict(n=36, concept="Contractor operating margin", sub="Contractor financial statements",
         definition="Operating profit (sales less cost of sales less operating overhead) as a share of sales.",
         formula="margin = (sales - cost of sales - overhead) / sales", expr="(sales - cos - overhead) / sales",
         inputs=io(("sales", "Revenue", "$"), ("cos", "Cost of sales", "$"), ("overhead", "Operating overhead", "$")),
         outputs=io(("margin", "Operating margin", "fraction")),
         tests=[{"inputs": {"sales": 1000000, "cos": 800000, "overhead": 100000}, "expected": 0.1}],
         rules=["sales > 0"], limits="Read it with the balance sheet and cash flow: margin alone hides working capital strain.", kit="F03",
         fn="operating_ratios()", modules=[38, 46], apps=["walls", "framing", "gc"]),
    dict(n=37, concept="Return on average capital employed", sub="Contractor financial statements",
         definition="Operating profit divided by the average capital employed over the period.",
         formula="ROCE = (sales - cost of sales - overhead) / average capital employed", expr="(sales - cos - overhead) / capital",
         inputs=io(("sales", "Revenue", "$"), ("cos", "Cost of sales", "$"), ("overhead", "Operating overhead", "$"), ("capital", "Average capital employed", "$")),
         outputs=io(("roce", "Return on capital employed", "fraction")),
         tests=[{"inputs": {"sales": 1000000, "cos": 800000, "overhead": 100000, "capital": 500000}, "expected": 0.2}],
         rules=["Name both the profit and the capital definition"], limits="Year-end capital can mislead for a growing contractor; use the average.",
         kit="F03", fn="operating_ratios()", modules=[38, 46], apps=["walls", "framing", "gc"]),
    dict(n=38, concept="Limited partner's share of a one-period promote", sub="Joint ventures",
         definition="One distribution pays partners pro rata to their capital until capital plus a compounded hurdle is returned; the excess is split at the promote shares.",
         formula="LP = min(D, C x (1 + h)^n) x LP capital share + max(0, D - C x (1 + h)^n) x LP excess share",
         expr="min(D, C * (1 + h) ** n) * lp_cap + max(0, D - C * (1 + h) ** n) * lp_excess",
         inputs=io(("D", "Distributable cash", "$"), ("C", "Total contributed capital", "$"), ("h", "Annual hurdle", "fraction"),
                   ("n", "Years since contribution", "years"), ("lp_cap", "LP share of capital", "fraction"), ("lp_excess", "LP share of the excess", "fraction")),
         outputs=io(("LP", "Limited partner's distribution", "$")),
         tests=[{"inputs": {"D": 1300, "C": 1000, "h": 0.1, "n": 1, "lp_cap": 0.9, "lp_excess": 0.6}, "expected": 1110}],
         rules=["Ask for accrual, contribution basis, priority, catch-up and clawback before allocating"],
         limits="One contribution and one distribution; real agreements need the full waterfall (Bidline's devfinance.distribute).", kit="S03",
         fn="one_period_promote()", modules=[41, 42], apps=["gc"]),
    dict(n=39, concept="Monthly hurdle balance accrual", sub="Joint ventures",
         definition="What partners are owed toward an annual effective hurdle grows each month by (1 + h)^(1/12), plus new capital, less distributions.",
         formula="owed_next = owed x (1 + h)^(1/12) + call - distribution", expr="max(0, owed * (1 + h) ** (1 / 12) + call - dist)",
         inputs=io(("owed", "Balance owed at the start of the month", "$"), ("h", "Annual effective hurdle", "fraction"),
                   ("call", "Capital called this month", "$"), ("dist", "Distributed this month", "$")),
         outputs=io(("owed_next", "Balance owed at month end", "$")),
         tests=[{"inputs": {"owed": 1000000, "h": 0.08, "call": 0, "dist": 0}, "expected": 1006434.2648739371}],
         rules=["A higher hurdle's balance never falls below a lower one's"], limits="Equal monthly periods; for calendar dates use the agreed day count.",
         kit="S03", fn="distribute()", modules=[41, 42], apps=["gc"]),
    # ---- from the complete Peterson (3rd ed.) and Brueggeman & Fisher (16th ed.): Bidline's notes PT.. and BF..
    dict(n=40, concept="Labor burden markup on productive wages", sub="Labor burden",
         definition="An employee's full annual cost (wages plus allowances, employer payroll taxes, unemployment and workers' compensation insurance, liability, benefits, retirement and union payments) over the wages paid for time actually worked, less one. Paid time off and bonuses are carried by the markup.",
         formula="markup = (wages + burden) / (wages - time-off pay - bonus) - 1", expr="(wages + burden) / (wages - time_off - bonus) - 1",
         inputs=io(("wages", "Total annual wages", "$"), ("burden", "Annual burden costs and allowances", "$"), ("time_off", "Wages paid for time off", "$"),
                   ("bonus", "Bonuses", "$")), outputs=io(("markup", "Burden markup on productive wages", "fraction")),
         tests=[{"inputs": {"wages": 50000, "burden": 15000, "time_off": 2000, "bonus": 1000}, "expected": 0.3829787234042553}],
         rules=["Employee-paid payroll taxes are not burden", "Do not apply the markup to overtime premium", "Check each year's tax rates and wage caps"],
         limits="Rates and caps change yearly; workers' compensation depends on class code and experience modifier.", kit="PT04",
         fn="labor_burden()", modules=[24, 14], apps=["walls", "framing", "gc"]),
    dict(n=41, concept="Revenue needed to cover fixed overhead and a profit target", sub="Contractor profit planning",
         definition="With a contribution margin ratio (revenue less construction cost and variable overhead, over revenue), the revenue a contractor needs is fixed overhead plus the profit target divided by that ratio.",
         formula="revenue = (fixed overhead + profit) / CM ratio", expr="(fixed + profit) / cm",
         inputs=io(("fixed", "Fixed general overhead", "$/yr"), ("profit", "Target profit", "$/yr"), ("cm", "Contribution margin ratio", "fraction")),
         outputs=io(("revenue", "Revenue needed", "$/yr")),
         tests=[{"inputs": {"fixed": 400000, "profit": 200000, "cm": 0.12}, "expected": 5000000}],
         rules=["cm > 0"], limits="Assumes construction cost and variable overhead move in proportion to revenue.", kit="PT06",
         fn="required_revenue()", modules=[24, 46], apps=["walls", "framing", "gc"]),
    dict(n=42, concept="Collection period (days in receivables)", sub="Contractor financial statements",
         definition="Average accounts receivable times 365 over revenue: how many days of revenue the contractor is financing for its clients.",
         formula="days = average receivables x 365 / revenue", expr="receivables * 365 / revenue",
         inputs=io(("receivables", "Average accounts receivable", "$"), ("revenue", "Annual revenue", "$/yr")), outputs=io(("days", "Collection period", "days")),
         tests=[{"inputs": {"receivables": 500000, "revenue": 4000000}, "expected": 45.625}],
         rules=["Average the start and end balances", "State whether retention is included"], limits="Seasonal firms should average monthly balances.",
         kit="PT01", fn="contractor_ratios()", modules=[38, 46], apps=["walls", "framing", "gc"]),
    dict(n=43, concept="Average age of accounts payable", sub="Contractor financial statements",
         definition="Average accounts payable times 365 over the materials and subcontract invoices that pass through payables: how long the contractor takes to pay.",
         formula="days = average payables x 365 / (materials + subcontracts)", expr="payables * 365 / purchases",
         inputs=io(("payables", "Average accounts payable", "$"), ("purchases", "Annual materials and subcontract invoices", "$/yr")),
         outputs=io(("days", "Age of payables", "days")),
         tests=[{"inputs": {"payables": 300000, "purchases": 2000000}, "expected": 54.75}],
         rules=["Compare with the collection period"], limits="Overstated when other bills pass through payables but are left out of purchases.",
         kit="PT01", fn="contractor_ratios()", modules=[38, 46], apps=["walls", "framing", "gc"]),
    dict(n=44, concept="Working capital turns", sub="Contractor financial statements",
         definition="Revenue less subcontract payments, over average working capital (current assets less current liabilities): the revenue each dollar of working capital supports.",
         formula="turns = (revenue - subcontracts) / working capital", expr="(revenue - subs) / (current_assets - current_liabilities)",
         inputs=io(("revenue", "Annual revenue", "$/yr"), ("subs", "Subcontract payments", "$/yr"), ("current_assets", "Average current assets", "$"),
                   ("current_liabilities", "Average current liabilities", "$")), outputs=io(("turns", "Working capital turns", "times/yr")),
         tests=[{"inputs": {"revenue": 4000000, "subs": 1000000, "current_assets": 700000, "current_liabilities": 450000}, "expected": 12}],
         rules=["Working capital must be positive"], limits="Very high turns can mean the firm is under-capitalized.", kit="PT01",
         fn="contractor_ratios()", modules=[38, 46], apps=["walls", "framing", "gc"]),
    dict(n=45, concept="Months in backlog", sub="Contractor financial statements",
         definition="Uncompleted work on hand (cost to complete on current jobs plus signed work not started) over average monthly revenue of the last twelve months.",
         formula="months = uncompleted work / (last 12 months' revenue / 12)", expr="uncompleted / (revenue12 / 12)",
         inputs=io(("uncompleted", "Uncompleted work on hand", "$"), ("revenue12", "Revenue, last 12 months", "$")), outputs=io(("months", "Months in backlog", "months")),
         tests=[{"inputs": {"uncompleted": 1500000, "revenue12": 3600000}, "expected": 5}],
         rules=["Read with the required completion dates"], limits="Ignores when the work must be done.", kit="PT02",
         fn="contractor_ratios()", modules=[4, 38, 46], apps=["walls", "framing", "gc"]),
    dict(n=46, concept="Annual percentage yield", sub="Interest conventions",
         definition="The yearly rate a nominal rate earns when compounded c times a year.",
         formula="APY = (1 + r / c)^c - 1", expr="(1 + r / c) ** c - 1",
         inputs=io(("r", "Nominal annual rate", "fraction"), ("c", "Compounding periods a year", "count")), outputs=io(("apy", "Annual percentage yield", "fraction")),
         tests=[{"inputs": {"r": 0.12, "c": 12}, "expected": 0.12682503013196977}],
         rules=["c >= 1"], limits="Unequal periods (actual days) change it slightly.", kit="PT11", fn="apy()", modules=[42, 46], apps=["walls", "framing", "gc"]),
    dict(n=47, concept="Effective annual rate of an early-payment discount", sub="Interest conventions",
         definition="Paying a supplier early to take a discount earns the discount on the net amount for the days paid early, annualized.",
         formula="rate = discount / (1 - discount) x 365 / days early", expr="d / (1 - d) * 365 / days",
         inputs=io(("d", "Discount", "fraction"), ("days", "Days paid early", "days")), outputs=io(("rate", "Annual rate earned", "fraction")),
         tests=[{"inputs": {"d": 0.02, "days": 20}, "expected": 0.37244897959183676}],
         rules=["Compare with the cost of borrowing to pay early"], limits="Simple annualizing; compounding would give more.", kit="PT11",
         fn="early_payment_discount_rate()", modules=[21, 46], apps=["walls", "framing", "gc"]),
    dict(n=48, concept="Effective rate of a discounted-interest loan", sub="Interest conventions",
         definition="When interest is taken out of the loan up front, the borrower pays the interest on less cash than the face amount.",
         formula="rate = P / (P - I) - 1", expr="P / (P - I) - 1",
         inputs=io(("P", "Face amount", "$"), ("I", "Interest deducted up front", "$")), outputs=io(("rate", "Effective rate for the term", "fraction")),
         tests=[{"inputs": {"P": 50000, "I": 4000}, "expected": 0.08695652173913043}],
         rules=["For a one-period loan; annualize for other terms"], limits="Fees taken at closing raise it further.", kit="PT11",
         fn="effective_loan_cost()", modules=[42, 46], apps=["walls", "framing", "gc"]),
    dict(n=49, concept="Loan balance after t payments", sub="Loan mathematics",
         definition="The balance of a level-payment loan after t of n payments is the present value of the payments still due.",
         formula="balance = A x (1 - (1 + i)^-(n - t)) / i, with A the level payment", expr="P * i / (1 - (1 + i) ** -n) * (1 - (1 + i) ** -(n - t)) / i",
         inputs=io(("P", "Original principal", "$"), ("i", "Periodic rate", "fraction"), ("n", "Number of payments", "count"), ("t", "Payments made", "count")),
         outputs=io(("balance", "Outstanding balance", "$")),
         tests=[{"inputs": {"P": 200000, "i": 0.005, "n": 360, "t": 60}, "expected": 186108.7136456388}],
         rules=["i > 0", "0 <= t <= n"], limits="Level payments and a fixed rate.", kit="PT11", fn="loan_balance()", modules=[42], apps=["gc", "walls"]),
    dict(n=50, concept="Profit from bidding and buyout", sub="Profit center analysis",
         definition="The contract price less the project budget less the minimum profit built into the markup: what was gained or given up at the bid and in buyout, apart from the crews and management.",
         formula="profit = price - budget - budget x minimum markup", expr="price - budget - budget * min_markup",
         inputs=io(("price", "Contract price", "$"), ("budget", "Project budget", "$"), ("min_markup", "Minimum profit and overhead markup", "fraction")),
         outputs=io(("profit", "Estimating and buyout profit", "$")),
         tests=[{"inputs": {"price": 1200000, "budget": 1000000, "min_markup": 0.05}, "expected": 150000}],
         rules=["Freeze the budget at award"], limits="Crew and management profit are budget less cost for their own parts.", kit="PT08",
         fn="", modules=[31, 38], apps=["walls", "framing", "gc"]),
    dict(n=51, concept="Construction loan balance with borrowed interest", sub="Construction finance",
         definition="When a construction loan funds its own interest, each month's balance is the prior balance plus its interest plus the month's draw; summing the interest gives the carry.",
         formula="balance_next = balance x (1 + rate / 12) + draw", expr="balance * (1 + rate / 12) + draw",
         inputs=io(("balance", "Balance at the start of the month", "$"), ("rate", "Annual interest rate", "fraction"), ("draw", "Draw this month", "$")),
         outputs=io(("balance_next", "Balance at month end", "$")),
         tests=[{"inputs": {"balance": 500000, "rate": 0.12, "draw": 200000}, "expected": 705000}],
         rules=["The final balance is the takeout amount"], limits="Floating rates and a slower pace change the carry.", kit="BF07",
         fn="capitalized_construction_loan()", modules=[42, 39], apps=["gc"]),
    dict(n=52, concept="Land release price per parcel", sub="Land development finance",
         definition="The share of each parcel sale paid to the land development lender is the present value of loan draws over the present value of sales revenue at the loan rate, raised by the lender's acceleration; times the parcel price it is the release price.",
         formula="release = price x PV(draws) / PV(revenue) x acceleration", expr="price * pv_draws / pv_revenue * accel",
         inputs=io(("price", "Parcel sale price", "$"), ("pv_draws", "PV of loan draws at the loan rate", "$"), ("pv_revenue", "PV of sales revenue at the loan rate", "$"),
                   ("accel", "Repayment acceleration (1.2 = 20% faster)", "factor")), outputs=io(("release", "Release price", "$")),
         tests=[{"inputs": {"price": 40000, "pv_draws": 1495049.504950495, "pv_revenue": 1980198.0198019801, "accel": 1.2}, "expected": 36240}],
         rules=["accel >= 1"], limits="Lenders usually fix a dollar amount per parcel type.", kit="BF08", fn="release_prices()", modules=[42, 39], apps=["gc"]),
    dict(n=53, concept="Break-even interest rate for leverage", sub="Financial leverage",
         definition="Leverage raises the return on equity only while the after-tax cost of debt is below the property's after-tax unlevered return; the break-even loan rate is that return divided by one minus the tax rate.",
         formula="break-even rate = unlevered after-tax IRR / (1 - tax rate)", expr="irr / (1 - tax)",
         inputs=io(("irr", "Unlevered after-tax IRR (before-tax IRR with tax 0)", "fraction"), ("tax", "Tax rate", "fraction")),
         outputs=io(("rate", "Break-even interest rate", "fraction")),
         tests=[{"inputs": {"irr": 0.09, "tax": 0.3}, "expected": 0.12857142857142856}],
         rules=["Compare with the effective cost of debt, fees included"], limits="Assumes the loan's cost is level over the hold.", kit="BF04",
         fn="leverage_break_even_rate()", modules=[42, 41], apps=["gc", "store"]),
    dict(n=54, concept="Loan amount from a target debt coverage ratio", sub="Debt sizing",
         definition="The largest level-payment loan first-year NOI supports: NOI over the target debt coverage ratio, over the loan's annual constant.",
         formula="loan = NOI / DCR / annual constant", expr="noi / dcr / (rate / (1 - (1 + rate / 12) ** (-12 * years)))",
         inputs=io(("noi", "First-year NOI", "$/yr"), ("dcr", "Target debt coverage ratio", "ratio"), ("rate", "Annual interest rate", "fraction"),
                   ("years", "Amortization", "years")), outputs=io(("loan", "Loan amount", "$")),
         tests=[{"inputs": {"noi": 300000, "dcr": 1.25, "rate": 0.07, "years": 25}, "expected": 2829738.0677173003}],
         rules=["Also test LTV and debt yield; the lowest governs"], limits="Monthly payments; interest-only periods change the constant.", kit="BF03",
         fn="loan_from_dcr()", modules=[42], apps=["gc", "store", "datacenter"]),
    # ---- from Yescombe (2nd ed., by section) and Finnerty (3rd ed., by chapter): Bidline's notes YS.. and FN..
    dict(n=55, concept="Return on equity at a given leverage", sub="Financial leverage",
         definition="Pre-tax return on the equity in a project when a share of its cost is borrowed: revenue less interest, over the equity left after the debt.",
         formula="ROE = (revenue - cost x debt share x debt rate) / (cost x (1 - debt share))", expr="(revenue - cost * d * rate) / (cost * (1 - d))",
         inputs=io(("cost", "Project cost", "$"), ("d", "Debt share of cost", "fraction"), ("revenue", "Annual net revenue", "$/yr"), ("rate", "Interest rate on the debt", "fraction")),
         outputs=io(("roe", "Return on equity", "fraction")),
         tests=[{"inputs": {"cost": 2000, "d": 0.7, "revenue": 180, "rate": 0.06}, "expected": 0.16}],
         rules=["0 <= d < 1"], limits="Ignores tax, repayment and timing; a screen, not a return.", kit="YS01", fn="leverage_return()", modules=[42, 39], apps=["gc"]),
    dict(n=56, concept="Commitment fee on the undrawn loan", sub="Construction finance",
         definition="A commitment fee is paid on the undrawn part of a loan while it can still be drawn: the average undrawn amount times the fee rate times the years of availability.",
         formula="fee = average undrawn x fee rate x years", expr="undrawn * fee * years",
         inputs=io(("undrawn", "Average undrawn commitment", "$"), ("fee", "Commitment fee rate", "fraction/yr"), ("years", "Availability period", "years")),
         outputs=io(("fees", "Commitment fees", "$")),
         tests=[{"inputs": {"undrawn": 400000, "fee": 0.01, "years": 2}, "expected": 8000}],
         rules=["Often about half the loan margin"], limits="Use devfinance.commitment_fees with the monthly draw schedule for the budget.", kit="YS08",
         fn="commitment_fees()", modules=[42], apps=["gc", "datacenter"]),
    dict(n=57, concept="Daily delay liquidated damages", sub="Construction contract",
         definition="The least daily rate of delay damages that keeps the owner whole: its interest and fixed overheads per day during the delay, plus penalties it owes its own client for each day late.",
         formula="LD per day = (annual interest + annual fixed costs) / 365 + daily penalties", expr="(interest + fixed) / 365 + penalty",
         inputs=io(("interest", "Owner's annual interest cost", "$/yr"), ("fixed", "Owner's annual fixed overheads", "$/yr"), ("penalty", "Penalties owed per day late", "$/day")),
         outputs=io(("ld", "Daily delay damages", "$/day")),
         tests=[{"inputs": {"interest": 500000, "fixed": 200000, "penalty": 300}, "expected": 2217.808219178082}],
         rules=["Ideally covers lost net revenue instead", "Check the cap: often 15-20% of the contract"], limits="A minimum; the contract governs.", kit="YS03",
         fn="delay_ld_rate()", modules=[37, 29], apps=["walls", "framing", "gc"]),
    dict(n=58, concept="Borrowing capacity from present value and coverage", sub="Debt sizing",
         definition="The most a project can borrow is the present value, at the loan rate, of the cash available for debt service divided by the target cash-flow coverage ratio, discounted again for any years between drawing the loan and the start of operations.",
         formula="D = PV(CFADS) / coverage / (1 + i)^M", expr="pv / coverage / (1 + i) ** m",
         inputs=io(("pv", "PV of cash available for debt service at the loan rate", "$"), ("coverage", "Target cash-flow coverage ratio", "ratio"),
                   ("i", "Loan interest rate", "fraction"), ("m", "Years from drawdown to operations", "years")), outputs=io(("D", "Maximum loan", "$")),
         tests=[{"inputs": {"pv": 408.8215093737857, "coverage": 1.5, "i": 0.1, "m": 2}, "expected": 225.24601067426212}],
         rules=["coverage > 1"], limits="devfinance.debt_capacity builds the PV from first-year revenue, expenses, growth and tax.", kit="FN02",
         fn="debt_capacity()", modules=[42], apps=["gc", "datacenter"]),
    dict(n=59, concept="Fixed-charge coverage ratio", sub="Debt service cover",
         definition="Earnings before interest and taxes plus the interest part of rent, over interest plus that same rent part; by convention one third of rental expense is treated as interest.",
         formula="FCC = (EBIT + rent/3) / (interest + rent/3)", expr="(ebit + rent / 3) / (interest + rent / 3)",
         inputs=io(("ebit", "Earnings before interest and taxes", "$/yr"), ("rent", "Annual rental expense", "$/yr"), ("interest", "Annual interest", "$/yr")),
         outputs=io(("fcc", "Fixed-charge coverage", "ratio")),
         tests=[{"inputs": {"ebit": 500, "rent": 90, "interest": 100}, "expected": 4.076923076923077}],
         rules=["Below 1.0 the fixed charges are not covered"], limits="Off-balance-sheet rent matters most for equipment-heavy firms.", kit="FN02",
         fn="coverage_ratios()", modules=[42, 38], apps=["gc", "walls", "framing"]),
    dict(n=60, concept="Debt service coverage with principal grossed up for tax", sub="Debt service cover",
         definition="Cash earnings (EBIT plus depreciation and amortization, plus the interest part of rent) over interest, that rent part and principal divided by one minus the tax rate, because principal is repaid from after-tax cash.",
         formula="DSC = (EBITDA + rent/3) / (interest + rent/3 + principal / (1 - tax))", expr="(ebitda + rent / 3) / (interest + rent / 3 + principal / (1 - tax))",
         inputs=io(("ebitda", "EBIT plus depreciation and amortization", "$/yr"), ("rent", "Annual rental expense", "$/yr"), ("interest", "Annual interest", "$/yr"),
                   ("principal", "Annual principal repaid", "$/yr"), ("tax", "Income tax rate", "fraction")), outputs=io(("dsc", "Debt service coverage", "ratio")),
         tests=[{"inputs": {"ebitda": 700, "rent": 90, "interest": 100, "principal": 150, "tax": 0.25}, "expected": 2.212121212121212}],
         rules=["Below 1.0 the project must borrow or call equity to pay debt service"],
         limits="A corporate-style test; project lenders usually use CFADS over scheduled service (existing ADSCR record).", kit="FN02",
         fn="coverage_ratios()", modules=[42, 38], apps=["gc", "datacenter"]),
    dict(n=61, concept="Weighted average cost of capital", sub="Cost of capital",
         definition="The project's hurdle rate: the required return on equity and the after-tax cost of debt, weighted by their shares of the project's value.",
         formula="WACC = (1 - D/V) x re + D/V x rd x (1 - tax)", expr="(1 - dv) * re + dv * rd * (1 - tax)",
         inputs=io(("re", "Required return on equity", "fraction"), ("rd", "Pre-tax cost of debt", "fraction"), ("dv", "Debt share of value", "fraction"), ("tax", "Marginal tax rate", "fraction")),
         outputs=io(("wacc", "Weighted average cost of capital", "fraction")),
         tests=[{"inputs": {"re": 0.15, "rd": 0.08, "dv": 0.6, "tax": 0.3}, "expected": 0.0936}],
         rules=["Weights on value, not on cost"], limits="Assumes a steady financing mix; project leverage falls as debt is repaid.", kit="FN03",
         fn="wacc()", modules=[43, 41], apps=["gc", "datacenter", "store"]),
    dict(n=62, concept="Required return on equity (CAPM)", sub="Cost of capital",
         definition="The capital asset pricing model sets the required return at the risk-free rate plus beta times the market's excess return.",
         formula="re = rf + beta x (rm - rf)", expr="rf + beta * (rm - rf)",
         inputs=io(("rf", "Risk-free rate", "fraction"), ("beta", "Beta", "ratio"), ("rm", "Expected market return", "fraction")), outputs=io(("re", "Required return on equity", "fraction")),
         tests=[{"inputs": {"rf": 0.04, "beta": 1.2, "rm": 0.1}, "expected": 0.112}],
         rules=["Use a beta for comparable projects, adjusted for leverage"], limits="Market inputs are dated; confirm them.", kit="FN03",
         fn="capm()", modules=[43], apps=["gc", "datacenter"]),
    dict(n=63, concept="One-step real option to invest", sub="Real options",
         definition="The value today of being able to decide on an investment after learning whether the project is worth the up or down value: risk-neutral probabilities from the up and down factors weight the payoffs of investing only when worthwhile.",
         formula="value = [p x max(0, Vu - K) + (1 - p) x max(0, Vd - K)] / (1 + rf), p = (1 + rf - d) / (u - d)",
         expr="(((1 + rf - d) / (u - d)) * max(0, vu - k) + (1 - (1 + rf - d) / (u - d)) * max(0, vd - k)) / (1 + rf)",
         inputs=io(("vu", "Project value if favorable", "$"), ("vd", "Project value if unfavorable", "$"), ("k", "Investment cost", "$"), ("u", "Up factor", "ratio"),
                   ("d", "Down factor", "ratio"), ("rf", "Risk-free rate for the step", "fraction")), outputs=io(("value", "Option value", "$")),
         tests=[{"inputs": {"vu": 150, "vd": 60, "k": 100, "u": 1.5, "d": 0.6, "rf": 0.05}, "expected": 23.809523809523807}],
         rules=["d < 1 + rf < u"], limits="One step; staged projects need a full lattice.", kit="FN05", fn="expand_option_value()", modules=[43], apps=["gc", "datacenter"]),
    dict(n=64, concept="Data center annual power cost", sub="Data center energy",
         definition="The grid energy a data center buys in a year is its IT load times the hours it runs, times its average utilization, times its PUE; priced at the power rate.",
         formula="cost = IT kW x 8,760 x utilization x PUE x price per kWh", expr="it_kw * 8760 * util * pue * price",
         inputs=io(("it_kw", "Critical IT load", "kW"), ("util", "Average IT utilization", "fraction"), ("pue", "Power usage effectiveness", "ratio"), ("price", "Power price", "$/kWh")),
         outputs=io(("cost", "Annual power cost", "$/yr")),
         tests=[{"inputs": {"it_kw": 10000, "util": 0.8, "pue": 1.5, "price": 0.1}, "expected": 10512000.0}],
         rules=["PUE is at least 1.0; about 1.6 standard, 1.4 good, 1.1 better (DOE guide p. 29)"], limits="A flat annual average; demand charges and seasonal PUE need a monthly model.",
         kit="W07", fn="finmodules.data_center()", modules=[44, 43], apps=["datacenter"]),
    dict(n=65, concept="Energy saved by a more efficient UPS or power supply", sub="Data center energy",
         definition="The energy drawn to deliver a load is the load divided by the conversion efficiency, so raising efficiency saves the difference.",
         formula="saving (kWh) = load x (1 / e1 - 1 / e2)", expr="load * (1 / e1 - 1 / e2)",
         inputs=io(("load", "Energy delivered to the load", "kWh/yr"), ("e1", "Present efficiency", "fraction"), ("e2", "Improved efficiency", "fraction")),
         outputs=io(("saving", "Energy saved", "kWh/yr")),
         tests=[{"inputs": {"load": 13140000, "e1": 0.9, "e2": 0.95}, "expected": 768421.0526315788}],
         rules=["Efficiency falls at low load: size UPS modules to run well loaded"], limits="Cooling the lost heat saves more again, through the PUE.",
         kit="W08", fn="", modules=[44], apps=["datacenter"]),
    dict(n=66, concept="Break-even ratio", sub="Debt underwriting",
         definition="The share of potential gross income needed to pay operating expenses and debt service: the occupancy at which the property just pays its way.",
         formula="BER = (debt service + operating expenses) / potential gross income", expr="(ds + opex) / pgi",
         inputs=io(("ds", "Annual debt service", "$/yr"), ("opex", "Operating expenses", "$/yr"), ("pgi", "Potential gross income", "$/yr")),
         outputs=io(("ber", "Break-even ratio", "fraction")),
         tests=[{"inputs": {"ds": 500, "opex": 300, "pgi": 1000}, "expected": 0.8}],
         rules=["Lenders typically want 85% or less, and below market occupancy less a margin (MIT 11.431J lecture 12)"], limits="Uses potential, not effective, gross income.",
         kit="W14", fn="finmodules.debt_underwriting()", modules=[42], apps=["gc", "datacenter", "store"]),
    dict(n=67, concept="Rent needed for the permanent loan (front door)", sub="Development feasibility",
         definition="Working from cost: the loan at the LTV, its debt service at the mortgage constant and the coverage ratio give the NOI the lender needs; add expenses and divide by occupancy and area for the rent needed.",
         formula="rent = (cost x LTV x constant x DCR + operating expenses) / occupancy / rentable area",
         expr="(cost * ltv * k * dcr + opex) / occ / area",
         inputs=io(("cost", "Total development cost", "$"), ("ltv", "Permanent loan to value", "fraction"), ("k", "Annual mortgage constant", "fraction"),
                   ("dcr", "Required debt coverage", "ratio"), ("opex", "Operating expenses", "$/yr"), ("occ", "Occupancy", "fraction"), ("area", "Rentable area", "SF")),
         outputs=io(("rent", "Rent needed", "$/SF/yr")),
         tests=[{"inputs": {"cost": 1000000, "ltv": 0.8, "k": 0.12, "dcr": 1.25, "opex": 30000, "occ": 0.9, "area": 10000}, "expected": 16.666666666666668}],
         rules=["Lenders size on value, not cost: check the answer against market rent and the NPV test"], limits="Assumes value equals cost, as the traditional check does.",
         kit="W15", fn="finmodules.feasibility()", modules=[41, 42], apps=["gc", "store"]),
    dict(n=68, concept="Adjusted present value of a financing plan", sub="Financing evaluation",
         definition="A project with its financing is worth the operating cash flows' NPV at the required return plus the financing cash flows' NPV at the borrowing rate.",
         formula="APV = NPV(operating flows at the required return) + NPV(financing flows at the borrowing rate)", expr="npv_op + npv_fin",
         inputs=io(("npv_op", "NPV of the operating cash flows", "$"), ("npv_fin", "NPV of the financing cash flows", "$")), outputs=io(("apv", "Adjusted present value", "$")),
         tests=[{"inputs": {"npv_op": 767000, "npv_fin": -283000}, "expected": 484000}],
         rules=["Choose design and financing together: the best pair can differ from the best design alone (Hendrickson 6.10-6.11)"], limits="Assumes financing flows are as certain as the borrowing rate implies.",
         kit="W12", fn="", modules=[42, 43], apps=["gc", "datacenter", "walls", "framing"]),
]


def main():
    seed = json.load(open(SEED, encoding="utf-8"))
    t = seed["tables"]
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    notes = [json.loads(line) for name in ("knowledge.jsonl", TEXTBOOK_NOTES)
             for line in open(os.path.join(HERE, name), encoding="utf-8") if line.strip()]
    notes += [json.loads(line) for line in open(os.path.join(HERE, ONLINE_NOTES), encoding="utf-8") if line.strip()]
    online = {n["id"] for n in notes if n["source_refs"] and (n["source_refs"][0]["id"] in WEB or n["source_refs"][0]["id"] == "HEN")}
    own = {n["id"] for n in notes if "book_pages" in (n["source_refs"] or [{}])[0]}
    ids, counter = {}, {}
    for n in notes:   # ids follow the record's category, as the rest of the library does: KNW-PC-000101 is a project-controls note
        pre = PREFIX[CATEGORY.get(n["id"], CAT)]
        counter[pre] = counter.get(pre, NOTE_BASE) + 1
        ids[n["id"]] = f"KNW-{pre}-{counter[pre]:06d}"
    added_ids = {f"KNW-FIN-{f['n']:06d}" for f in FORMULAS}

    # remove an earlier run's rows
    def ours(kid):
        return kid in added_ids or kid in ids.values()
    for name in ("knowledge_records", "knowledge_source_references", "knowledge_application_mapping", "knowledge_csi_mapping", "estimating_formulas"):
        t[name] = [r for r in t[name] if not ours(r.get("knowledge_id", ""))]
    t["knowledge_sources"] = [s for s in t["knowledge_sources"] if not (s["source_id"].startswith(("SRC-FK-", "SRC-WEB-")) or s["source_id"] == KIT_SRC)]
    if any(r["knowledge_id"] in added_ids for r in t["knowledge_records"]):
        raise SystemExit("A formula id is already taken in the seed: pick new numbers")
    if any(r["knowledge_id"] in ids.values() for r in t["knowledge_records"]):
        raise SystemExit("A note id is already taken in the seed: raise NOTE_BASE")

    # sources
    reg = json.load(open(os.path.join(HERE, "sources.json"), encoding="utf-8"))["sources"]
    for bid, (sid, author, title, ed, year, pub) in BOOKS.items():
        if sid in ALREADY_CATALOGED:
            continue
        s = reg.get(bid) or {"status": "complete", "note": "Complete copy read for Bidline's own notes in " + TEXTBOOK_NOTES
                             + "; cited by printed page, section or chapter (PDF pages where the copy has none)."}
        read = {"selected_passages": "Selected passages read for the kit's notes; page numbers are the PDF viewer pages of the copy read.",
                "partial": "Partial copy: only the pages noted were readable.", "exclude": "Not used: the supplied copy had no readable chapter text.",
                "different_title_edition": "Read in the edition named here, which differs from the one requested.",
                "supplemental": "The user's own material.",
                "complete": "Complete copy; the finance chapters were read and restated in Bidline's own words."}[s["status"]]
        t["knowledge_sources"].append({
            "source_id": sid, "title": title, "author": author, "publisher": pub, "edition": ed, "year": year, "isbn": "",
            "license": LICENSE, "source_type": "Reading list" if bid == "A13" else "Textbook", "read_status": read,
            "categories": "Development finance, construction finance, contractor finance", "category_codes": "FIN, PC, CA",
            "applications": "GC, Retail, Retaining Walls, FrameOps", "csi_divisions": "None (finance)", "priority": "",
            "modules": [24, 28, 32, 36, 38, 39, 41, 42, 43],
            "note": ("Notes restated in Bidline's own words" if s["status"] == "complete" else "Notes restated in the Construction Finance AI Kit's own words")
                    + "; no text, table, figure or worked example is reproduced. " + s["note"]})
    for w in WEB.values():
        t["knowledge_sources"].append({
            "source_id": w["sid"], "title": w["title"], "author": w["author"], "publisher": w["publisher"], "edition": w["edition"], "year": w["year"],
            "isbn": "", "license": w["license"], "source_type": w["type"], "read_status": w["read"],
            "categories": "Development finance, construction finance, cost risk" if w["sid"] != "SRC-WEB-DOE-DATACENTER" else "Data center energy and operations",
            "category_codes": "FIN, RISK, EST", "applications": "GC, Data center, Retail, Retaining Walls, FrameOps", "csi_divisions": "None (finance)", "priority": "",
            "modules": [28, 41, 42, 43, 44],
            "note": "Public source named by the user; notes restated in Bidline's own words, cited by page, section or chapter; no text, table, figure or worked example is reproduced. " + w["url"]})
    for s_ in t["knowledge_sources"]:
        if s_["source_id"] == "SRC-FK-HENDRICKSON":
            s_["read_status"] = "Chapters 6 and 7 read online for Bidline's own notes; the rest as the kit cited it."
            s_["note"] = s_["note"] + " Free online at " + HEN_URL + " (the author permits reproduction for educational use with citation)."
    t["knowledge_sources"].append({
        "source_id": KIT_SRC, "title": "Construction Finance AI Kit (notes, engine and evaluation set)", "author": "The user's kit; engine generalized by Bidline",
        "publisher": "", "edition": "", "year": "2026", "isbn": "", "license": "The user's own material, shipped inside Bidline.",
        "source_type": "Bidline model", "read_status": "Every note and the engine were read; the engine's figures are reproduced by tests/test_devfinance.py.",
        "categories": "Development finance, construction finance, contractor finance", "category_codes": "FIN, PC, CA",
        "applications": "GC, Retail, Retaining Walls, FrameOps", "csi_divisions": "None (finance)", "priority": "",
        "modules": [24, 28, 32, 36, 38, 39, 41, 42, 43],
        "note": "Its worked case and simulation use invented figures. Its practice dialogues are not loaded; its evaluation set is in tests/finance_eval."})

    def add_maps(kid, mods, apps, sub):
        for app in apps:
            for i, m in enumerate(mods):
                t["knowledge_application_mapping"].append({"knowledge_id": kid, "application": app, "module": m,
                                                           "relationship": "primary" if i == 0 else "related", "submodule": sub})

    # the notes
    for n in notes:
        kid = ids[n["id"]]
        definition, steps = split_note(n["text"])
        if n["also_retrieve"]:
            steps.append("Read with: " + ", ".join(ids[x] for x in n["also_retrieve"]))
        synthetic = n["kind"] == "synthetic_case"
        cls = "AI-generated recommendations" if n["kind"] in ("implementation", "visible_development_checks") else "Textbook knowledge"
        t["knowledge_records"].append({
            "knowledge_id": kid, "category": CATEGORY.get(n["id"], CAT), "subcategory": n["section"].split("|")[-1].strip(),
            "concept": n["title"], "definition": definition, "procedure": steps, "formula": "", "expr": None, "inputs": [], "outputs": [],
            "units": "", "validation_rules": [], "confidence": "Kit notes, not yet reviewed",
            "limitations": ("Invented teaching case: the figures are not market data. " if synthetic else "")
            + ("Bidline's note " + n["id"] + " from a public source read online; cited by its pages, sections or chapters as published. "
               if n["id"] in online else
               "Bidline's note " + n["id"] + " from a complete copy; cited by the book's printed pages or section numbers (PDF pages where the copy has none). "
               if n["id"] in own else
               "From the Construction Finance AI Kit (note " + n["id"] + "); page numbers are PDF viewer pages of the copy read. ")
            + ("A complete copy was read later: see " + ids[SUPERSEDED[n["id"]]] + ". " if n["id"] in SUPERSEDED else "")
            + "Project documents and the governing agreements take precedence.",
            "verification_status": "AI-extracted", "version": "1.0", "trade": "", "knowledge_class": cls,
            "used_in": [], "tests": [], "origin": "seed", "updated": now})
        for ref in n["source_refs"]:
            t["knowledge_source_references"].append({"knowledge_id": kid, "source_id": SRC_ID[ref["id"]], "chapter": "",
                                                     "page": ref.get("book_pages") or pages(ref.get("pdf_pages") or []), "section": n["section"],
                                                     "figure": "", "tbl": "", "relation": "Read for this record"})
        if n["id"] not in own:
            t["knowledge_source_references"].append({"knowledge_id": kid, "source_id": KIT_SRC, "chapter": "", "page": "", "section": "note " + n["id"],
                                                     "figure": "", "tbl": "", "relation": "Read for this record"})
        if n["id"] in IMPLEMENTED:
            t["knowledge_source_references"].append({"knowledge_id": kid, "source_id": KIT_SRC, "chapter": "", "page": "",
                                                     "section": "app/devfinance.py " + IMPLEMENTED[n["id"]], "figure": "", "tbl": "",
                                                     "relation": "Implemented in Bidline"})
        apps = ["gc"] + (["walls", "framing"] if n["id"] in CONTRACTOR or n["id"] in ("W01", "W02", "W03", "W12") else []) \
            + (["store"] if n["id"].startswith("U04") else []) + (["datacenter"] if n["id"] in online and n["id"] != "W12" else [])
        add_maps(kid, modules_for(n["id"]), apps, n["section"].split("|")[0].strip())

    # the formulas
    for f in FORMULAS:
        kid, fid = f"KNW-FIN-{f['n']:06d}", f"FRM-FIN-{f['n']:06d}"
        t["knowledge_records"].append({
            "knowledge_id": kid, "category": CAT, "subcategory": f["sub"], "concept": f["concept"], "definition": f["definition"],
            "procedure": [], "formula": f["formula"], "expr": f["expr"], "inputs": f["inputs"], "outputs": f["outputs"],
            "units": f["outputs"][0]["unit"], "validation_rules": f["rules"], "limitations": f["limits"], "confidence": "Standard definition",
            "verification_status": "AI-extracted", "version": "1.0", "trade": "", "knowledge_class": "Textbook knowledge",
            "used_in": [], "tests": f["tests"], "origin": "seed", "updated": now})
        t["estimating_formulas"].append({"formula_id": fid, "knowledge_id": kid, "name": f["concept"], "description": f["definition"],
                                         "inputs": f["inputs"], "units": f["outputs"][0]["unit"],
                                         "logic": f"{f['formula']}  [computed as: {f['expr']}]", "tests": f["tests"],
                                         "source": f"note {f['kit']}; Bidline app/devfinance.py {f['fn'] or '(record only)'}"})
        note = next(x for x in notes if x["id"] == f["kit"])
        for ref in note["source_refs"]:
            t["knowledge_source_references"].append({"knowledge_id": kid, "source_id": SRC_ID[ref["id"]], "chapter": "",
                                                     "page": ref.get("book_pages") or pages(ref.get("pdf_pages") or []), "section": note["section"],
                                                     "figure": "", "tbl": "",
                                                     "relation": "Read for this record" if f["kit"] in own else "Related reference (not read)"})
        t["knowledge_source_references"].append({"knowledge_id": kid, "source_id": KIT_SRC, "chapter": "", "page": "",
                                                 "section": "app/devfinance.py " + (f["fn"] or "(record only)"), "figure": "", "tbl": "", "relation": "Implemented in Bidline"})
        add_maps(kid, f["modules"], f["apps"], f["sub"])

    t["knowledge_records"].sort(key=lambda r: r["knowledge_id"])
    seed["counts"] = {k: len(v) for k, v in sorted(t.items())}
    seed["built"] = now
    digest = hashlib.sha1(json.dumps(t, sort_keys=True).encode()).hexdigest()[:10]
    seed["version"] = dt.date.today().strftime("%Y.%m.%d") + "-" + digest
    with open(SEED, "w", encoding="utf-8") as fh:
        json.dump(seed, fh, ensure_ascii=False, indent=0, sort_keys=True)
    print(f"seed {seed['version']}: {len(notes)} notes ({len(own)} from the complete textbooks), {len(FORMULAS)} formulas, {len(BOOKS) + 1} sources; "
          f"{seed['counts']['knowledge_records']} records in all")


if __name__ == "__main__":
    main()
