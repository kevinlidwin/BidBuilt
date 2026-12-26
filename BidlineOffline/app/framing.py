"""FrameOps, the framing-subcontract build: one framing bid per Bidline project, priced in the FrameOps window (/framing/),
and the business it belongs to.

Business-level data lives in one file on this computer (frameops.json beside company.json): the pricing settings (four margin
scenarios and a minimum), default unit rates and proposal wording, the crew bench (vetting, certificates of insurance, rates),
the side-business and full-time financial models and the company / compliance checklist. The bid register is every framing
project in Bidline. The pricing rule is FrameOps' own, kept identical here and in the window (static/framing/app.js):

    unit-rate labor = (wood SF x $/SF + metal SF x $/SF + wall LF x $/LF + sheathing SF x $/SF + openings x $/EA) x market x (1 + complexity)
    labor           = the crew's lump-sum quote, or the unit-rate labor
    burden          = crew quote x insurance-audit %, or unit-rate labor x payroll burden %
    material        = (wood + metal + sheathing + openings at material rates) x (1 + waste) x market; none on a labor-only bid
    direct          = labor + burden + material + equipment + delivery + supervision + other
    cost            = direct x (1 + contingency) x (1 + overhead)
    price           = cost / (1 - gross margin), for each scenario

workbook(p) writes the estimate, the register, the crews, both financial models and the checklist to an Excel file, the
estimate and the models as live formulas.
"""
import copy
import datetime as dt
import io
import json
import os
import threading

import store

PATH = os.path.join(store.USER_DIR, "frameops.json")
_lock = threading.RLock()

MARKETS = [["North / Central NJ", 1.0], ["NYC five boroughs", 1.12], ["North NJ / NYC fringe", 1.06], ["South / West NJ", 0.98]]
SYSTEMS = ["Wood framing", "Light-gauge metal framing", "Mixed wood + metal"]
BASES = ["Labor and materials", "Labor only"]
METHODS = ["Crew quote (hired crew)", "Unit rates"]
STATUSES = ["Estimating", "Submitted", "Negotiation", "Awarded", "Lost", "On hold"]
SCENARIOS = ["Aggressive", "Competitive", "Target", "Premium"]
RATES = {"woodLabor": 4.75, "metalLabor": 3.85, "wallLabor": 5.5, "sheathLabor": 1.1, "openingLabor": 95, "burden": 28,
         "woodMat": 6.8, "metalMat": 3.25, "sheathMat": 1.65, "openingMat": 35, "equipment": 3500, "delivery": 1800,
         "supervision": 2500, "otherDirect": 0, "overhead": 7, "contingency": 3, "waste": 8, "complexity": 5, "winProb": 35, "crewIns": 2}
PROPOSAL = {
    "inclusions": "Labor and materials expressly identified in the accepted scope; standard installation tools; daily housekeeping of our work area.",
    "exclusions": "Permits and fees; engineering and delegated design; layout by others unless stated; firestopping; insulation; drywall; painting; "
                  "hazardous-material abatement; premium time; bonds; taxes where applicable; work outside listed scope.",
    "clarifications": "Pricing is based on the documents and quantities reviewed as of proposal date. Concealed conditions, design changes, schedule "
                      "acceleration, and quantity changes require written change order.",
    "terms": "Monthly progress billing; payment per executed subcontract",
    "schedule": "To be coordinated with the approved project schedule",
    "valid": 30, "prepared": "Estimating Department",
}
CHECKLIST = [
    "Review your employer's outside-business / conflict-of-interest policy before bidding",
    "Entity formation (LLC) and EIN; NJ business registration certificate; NYC/NY registrations if working there",
    "NJ Home Improvement Contractor registration if doing any residential work",
    "Ask broker how your GL/WC policies audit payments to subs without COIs",
    "CPA review: sales/use tax, payroll, entity and multi-state obligations",
    "Workers' compensation, general liability, auto, umbrella, tools/equipment",
    "Written subcontract templates, indemnity, change orders, pay-if-paid review",
    "OSHA program, competent-person coverage, fall protection, silica / hot-work controls as applicable",
    "Confirm contractor registration, permits, licensing and public-works requirements by jurisdiction",
    "Verify employee vs independent-contractor classification before using 1099 labor",
    "Supplier accounts, credit terms, lien waivers, certified payroll workflow where required",
]
DEFAULT = {
    "settings": {"margins": {"Aggressive": 10, "Competitive": 16, "Target": 22, "Premium": 30}, "minimum": 12, "market": "North / Central NJ"},
    "rates": dict(RATES),
    "proposal": dict(PROPOSAL),
    "crews": [],
    "side": {"bidsMo": 3, "win": 20, "avg": 50000, "gm": 18, "fixed": 24000, "draw": 0, "hrsBid": 6, "hrsJob": 25, "dso": 55, "crewPay": 14,
             "retain": 10, "crews": 2, "capacity": 400000},
    "full": {"revenue": 1500000, "gm": 24, "overhead": 180000, "owner": 90000, "avg": 250000, "win": 30, "dso": 55, "retain": 10, "crews": 1,
             "capacity": 650000},
    "checklist": [False] * len(CHECKLIST),
}
CREW_FIELDS = ("id", "name", "lead", "contact", "source", "trade", "size", "entity", "day", "wood", "metal", "gl", "wc", "w9", "agree", "rating", "status", "jobs", "notes")


def _num(v, d=0.0):
    try:
        x = float(v)
        return x if x == x and abs(x) != float("inf") else d
    except (TypeError, ValueError):
        return d


def get_business():
    """The FrameOps business record, with defaults for anything missing."""
    with _lock:
        try:
            with open(PATH, encoding="utf-8") as f:
                d = json.load(f)
        except (FileNotFoundError, ValueError):
            d = {}
    out = copy.deepcopy(DEFAULT)
    for k, v in d.items():
        if k in ("settings", "rates", "proposal", "side", "full") and isinstance(v, dict):
            out[k].update(v)
            if k == "settings" and isinstance(v.get("margins"), dict):
                out[k]["margins"] = {s: _num(v["margins"].get(s), DEFAULT["settings"]["margins"][s]) for s in SCENARIOS}
        elif k == "crews" and isinstance(v, list):
            out["crews"] = [c for c in v if isinstance(c, dict)]
        elif k == "checklist" and isinstance(v, list):
            out["checklist"] = [bool(x) for x in v][:len(CHECKLIST)] + [False] * max(0, len(CHECKLIST) - len(v))
    out["checklist_items"] = CHECKLIST
    return out


def put_business(upd):
    d = get_business()
    d.pop("checklist_items", None)
    old_margins = dict(d["settings"]["margins"])
    for k in ("settings", "rates", "proposal", "side", "full"):
        if isinstance(upd.get(k), dict):
            d[k].update(upd[k])
    if isinstance(upd.get("crews"), list):
        d["crews"] = [{f: c.get(f) for f in CREW_FIELDS if f in c} for c in upd["crews"] if isinstance(c, dict) and str(c.get("name") or "").strip()]
    if isinstance(upd.get("checklist"), list):
        d["checklist"] = [bool(x) for x in upd["checklist"]][:len(CHECKLIST)]
    with _lock:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, PATH)
    if d["settings"]["margins"] != old_margins:
        reprice_all(d["settings"]["margins"])
    return get_business()


def reprice_all(margins):
    """Margins are the business's: when they change, every saved framing bid is re-priced at its selected scenario. Its
    schedule of values scales with the price (each line is a share of the direct cost, marked up to the price)."""
    for row in store.list_projects():
        if not store.is_framing(row.get("kind")):
            continue
        try:
            p = store.load_project(row["id"])
        except FileNotFoundError:
            continue
        st = p.get("fr_state") or {}
        e = st.get("est")
        if not e:
            continue
        r = price(e, margins)
        sel = next((x for x in r["scenarios"] if x["name"] == e.get("selected")), r["scenarios"][1])
        old = _num(st.get("total"))
        s = st.setdefault("summary", {})
        if old > 0 and s.get("lines"):
            k = sel["price"] / old
            lines = [dict(x, amount=round(_num(x.get("amount")) * k, 2)) for x in s["lines"]]
            lines[-1]["amount"] = round(lines[-1]["amount"] + round(sel["price"], 2) - sum(x["amount"] for x in lines), 2)
            s["lines"] = lines
        s.update(price=sel["price"], gp=sel["gp"], margin=sel["margin"], cost=r["cost"], scenarios=[{k2: x[k2] for k2 in ("name", "margin", "price", "gp")} for x in r["scenarios"]])
        st["total"] = sel["price"]
        p["fr_state"] = st
        store.save_project(p)


def market_factor(name):
    return next((f for n, f in MARKETS if n == name), 1.0)


def price(e, margins):
    """The FrameOps pricing rule (see the module notes); e is a project's estimate, margins {scenario: % gross margin}."""
    g = lambda k: _num(e.get(k))
    m = market_factor(e.get("market"))
    waste, cx = 1 + g("waste") / 100, 1 + g("complexity") / 100
    q = {k: g(k) for k in ("wood", "metal", "wall", "sheath", "open")}
    unit = (q["wood"] * g("woodLabor") + q["metal"] * g("metalLabor") + q["wall"] * g("wallLabor") + q["sheath"] * g("sheathLabor")
            + q["open"] * g("openingLabor")) * m * cx
    crew = str(e.get("laborMethod") or "").startswith("Crew")
    labor = g("crewQuote") if crew else unit
    burden = labor * (g("crewIns") if crew else g("burden")) / 100
    material = 0.0 if e.get("basis") == "Labor only" else (q["wood"] * g("woodMat") + q["metal"] * g("metalMat") + q["sheath"] * g("sheathMat")
                                                          + q["open"] * g("openingMat")) * waste * m
    other = g("equipment") + g("delivery") + g("supervision") + g("otherDirect")
    direct = labor + burden + material + other
    cont = direct * g("contingency") / 100
    oh = (direct + cont) * g("overhead") / 100
    cost = direct + cont + oh
    sc = [{"name": s, "margin": _num(margins.get(s)), "price": cost / (1 - _num(margins.get(s)) / 100) if _num(margins.get(s)) < 100 else 0.0} for s in SCENARIOS]
    for x in sc:
        x["gp"] = x["price"] - cost
    return {"market": m, "unit_labor": unit, "labor": labor, "burden": burden, "material": material, "equipment": g("equipment"), "delivery": g("delivery"),
            "supervision": g("supervision"), "other": g("otherDirect"), "direct": direct, "contingency": cont, "overhead": oh, "cost": cost,
            "unit_check": unit * (1 + g("burden") / 100), "crew": crew, "scenarios": sc}


def register():
    """Every framing project in Bidline: the bid register."""
    out = []
    for row in store.list_projects():
        if not store.is_framing(row.get("kind")):
            continue
        try:
            p = store.load_project(row["id"])
        except FileNotFoundError:
            continue
        st = p.get("fr_state") or {}
        e, s = st.get("est") or {}, st.get("summary") or {}
        out.append({"id": p["id"], "name": p["info"].get("name") or "", "location": p["info"].get("location") or "", "created": p.get("created"),
                    "client": e.get("client") or "", "market": e.get("market") or "", "type": e.get("type") or "", "basis": e.get("basis") or "",
                    "due": e.get("due") or "", "status": e.get("status") or "Estimating", "selected": e.get("selected") or "Competitive",
                    "winProb": _num(e.get("winProb"), 35) / 100, "crew": s.get("crew") or "", "price": _num(st.get("total")), "cost": _num(s.get("cost")),
                    "gp": _num(s.get("gp")), "margin": _num(s.get("margin")), "saved": st.get("saved") or ""})
    return out


# ------------------------------------------------------------------ the Excel workbook
def workbook(p):
    """The project's framing estimate (live formulas), the bid register, the crew bench, the two financial models and the
    checklist, as an .xlsx (bytes)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation

    B = get_business()
    st = p.get("fr_state") or {}
    e = dict(RATES)
    e.update({"market": B["settings"].get("market"), "type": SYSTEMS[0], "basis": BASES[0], "laborMethod": METHODS[0], "selected": "Competitive",
              "status": "Estimating"})
    e.update(st.get("est") or {})
    crews = {str(c.get("id")): c for c in B["crews"]}
    wb = Workbook()
    F = "Arial"
    TITLE, H, BOLD, NOTE = Font(name=F, size=14, bold=True, color="FFFFFF"), Font(name=F, size=10, bold=True, color="FFFFFF"), Font(name=F, size=10, bold=True), Font(name=F, size=9, italic=True, color="666666")
    INP, CALC, LINK = Font(name=F, size=10, color="0000FF"), Font(name=F, size=10, color="000000"), Font(name=F, size=10, color="008000")
    NAVY, BAND, YEL, KEYF = PatternFill("solid", fgColor="14283F"), PatternFill("solid", fgColor="203B58"), PatternFill("solid", fgColor="FFF2CC"), PatternFill("solid", fgColor="D6E4F0")
    thin = Side(style="thin", color="DCE4ED")
    BOX = Border(top=thin, bottom=thin, left=thin, right=thin)
    USD, USD2, PCT, X = '$#,##0;($#,##0);"-"', '$#,##0.00;($#,##0.00);"-"', '0.0%', '#,##0'

    def title(ws, text, sub, width):
        ws.sheet_view.showGridLines = False
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=width)
        c = ws.cell(1, 1, text)
        c.font, c.fill, c.alignment = TITLE, NAVY, Alignment(vertical="center", indent=1)
        ws.row_dimensions[1].height = 28
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=width)
        c = ws.cell(2, 1, sub)
        c.font, c.alignment = NOTE, Alignment(wrap_text=True, vertical="top", indent=1)
        ws.row_dimensions[2].height = 30

    def band(ws, r, text, width):
        for col in range(1, width + 1):
            ws.cell(r, col).fill = BAND
        c = ws.cell(r, 1, text)
        c.font = H

    def head(ws, r, labels):
        for i, t in enumerate(labels):
            c = ws.cell(r, i + 1, t)
            c.font, c.fill, c.alignment = H, BAND, Alignment(horizontal="center", vertical="center", wrap_text=True)

    def put(ws, r, label, v, fmt=None, kind="in", note=None, key=False):
        ws.cell(r, 1, label).font = BOLD if key else CALC
        c = ws.cell(r, 2, v)
        c.font = INP if kind == "in" else LINK if kind == "link" else (BOLD if key else CALC)
        if kind == "in":
            c.fill = YEL
        elif key:
            c.fill = KEYF
        c.border = BOX
        if fmt:
            c.number_format = fmt
        if note:
            ws.cell(r, 3, note).font = NOTE
        return f"B{r}"

    # ---------------- Estimate
    ws = wb.active
    ws.title = "Estimate"
    title(ws, f"FRAMEOPS  —  FRAMING ESTIMATE: {p['info'].get('name') or 'Project'}",
          "Blue cells on yellow are inputs; black cells calculate. The pricing rule is the FrameOps window's: change an input here and the "
          "cost build-up, the four margin scenarios and the selected price follow.", 4)
    for col, w in zip("ABCD", (46, 20, 62, 14)):
        ws.column_dimensions[col].width = w
    r = 4
    band(ws, r, "1 · PROJECT", 4)
    rows = {}
    for lab, k in (("Project", None), ("GC / client", "client"), ("Location / market", "market"), ("Bid due", "due"), ("Framing system", "type"),
                   ("Contract basis", "basis"), ("Labor pricing method", "laborMethod"), ("Assigned crew", None), ("Status", "status"), ("Selected scenario", "selected")):
        r += 1
        v = p["info"].get("name") if lab == "Project" else (crews.get(str(e.get("crewId"))) or {}).get("name", "") if lab == "Assigned crew" else e.get(k)
        rows[lab] = put(ws, r, lab, v if v not in (None, "") else "", None, "in")
    est_ws, gc_cell = ws, rows["GC / client"]
    r += 1
    rows["Market factor"] = put(ws, r, "Market factor", f'=IFERROR(INDEX(Markets!B2:B{len(MARKETS) + 1},MATCH({rows["Location / market"]},Markets!A2:A{len(MARKETS) + 1},0)),1)',
                                '0.00', "calc", "From the Markets tab.")
    dv = DataValidation(type="list", formula1=f"=Markets!$A$2:$A${len(MARKETS) + 1}", allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(rows["Location / market"])
    for cell, opts in ((rows["Contract basis"], BASES), (rows["Labor pricing method"], METHODS), (rows["Status"], STATUSES), (rows["Selected scenario"], SCENARIOS),
                       (rows["Framing system"], SYSTEMS)):
        d = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True)
        ws.add_data_validation(d)
        d.add(cell)
    r += 2
    band(ws, r, "2 · QUANTITIES AND FACTORS", 4)
    for lab, k, fmt in (("Wood framing area (SF)", "wood", X), ("Metal framing area (SF)", "metal", X), ("Wall framing (LF)", "wall", X), ("Sheathing (SF)", "sheath", X),
                        ("Doors / openings (EA)", "open", X), ("Floors / levels", "floors", X), ("Waste factor", "waste", PCT), ("Complexity factor", "complexity", PCT),
                        ("Target bid win probability", "winProb", PCT)):
        r += 1
        v = _num(e.get(k))
        rows[k] = put(ws, r, lab, v / 100 if fmt == PCT else v, fmt, "in")
    r += 2
    band(ws, r, "3 · LABOR, MATERIAL AND OTHER COSTS", 4)
    for lab, k, fmt in (("Crew lump-sum labor quote", "crewQuote", USD), ("Insurance audit / GL charge on crew cost", "crewIns", PCT), ("Wood labor ($/SF)", "woodLabor", USD2),
                        ("Metal labor ($/SF)", "metalLabor", USD2), ("Wall labor ($/LF)", "wallLabor", USD2), ("Sheathing labor ($/SF)", "sheathLabor", USD2),
                        ("Opening labor ($/EA)", "openingLabor", USD2), ("Payroll burden on unit-rate labor", "burden", PCT), ("Wood material ($/SF)", "woodMat", USD2),
                        ("Metal material ($/SF)", "metalMat", USD2), ("Sheathing material ($/SF)", "sheathMat", USD2), ("Opening material ($/EA)", "openingMat", USD2),
                        ("Equipment / rentals", "equipment", USD), ("Delivery / freight", "delivery", USD), ("Supervision / field overhead", "supervision", USD),
                        ("Other direct costs", "otherDirect", USD), ("Contingency", "contingency", PCT), ("General overhead allocation", "overhead", PCT)):
        r += 1
        v = _num(e.get(k))
        rows[k] = put(ws, r, lab, v / 100 if fmt == PCT else v, fmt, "in")
    r += 2
    band(ws, r, "4 · MARGIN SCENARIOS (gross margin on the price)", 4)
    for s in SCENARIOS:
        r += 1
        rows["m_" + s] = put(ws, r, f"{s} margin", _num(B["settings"]["margins"].get(s)) / 100, PCT, "in")
    r += 1
    rows["minimum"] = put(ws, r, "Minimum gross margin", _num(B["settings"].get("minimum")) / 100, PCT, "in")
    R = rows
    r += 2
    band(ws, r, "5 · COST BUILD-UP", 4)
    calc = [
        ("unit", "Unit-rate labor (quantities x rates x market x complexity)",
         f"=({R['wood']}*{R['woodLabor']}+{R['metal']}*{R['metalLabor']}+{R['wall']}*{R['wallLabor']}+{R['sheath']}*{R['sheathLabor']}+{R['open']}*{R['openingLabor']})*{R['Market factor']}*(1+{R['complexity']})"),
        ("labor", "Labor (the crew's quote, or the unit-rate labor)", f'=IF(LEFT({R["Labor pricing method"]},4)="Crew",{R["crewQuote"]},{{unit}})'),
        ("burden", "Burden (insurance audit on a crew quote, payroll burden on unit rates)", f'=IF(LEFT({R["Labor pricing method"]},4)="Crew",{{labor}}*{R["crewIns"]},{{labor}}*{R["burden"]})'),
        ("material", "Materials (with waste and market factor; none on a labor-only bid)",
         f'=IF({R["Contract basis"]}="Labor only",0,({R["wood"]}*{R["woodMat"]}+{R["metal"]}*{R["metalMat"]}+{R["sheath"]}*{R["sheathMat"]}+{R["open"]}*{R["openingMat"]})*(1+{R["waste"]})*{R["Market factor"]})'),
        ("other", "Equipment, delivery, supervision and other", f"={R['equipment']}+{R['delivery']}+{R['supervision']}+{R['otherDirect']}"),
        ("direct", "Direct cost", "={labor}+{burden}+{material}+{other}"),
        ("cont", "Contingency", f"={{direct}}*{R['contingency']}"),
        ("oh", "Overhead allocation", f"=({{direct}}+{{cont}})*{R['overhead']}"),
        ("cost", "TOTAL ESTIMATED COST", "={direct}+{cont}+{oh}"),
        ("check", "Unit-rate cross-check with burden", f"={{unit}}*(1+{R['burden']})"),
        ("gap", "Crew quote vs the unit-rate cross-check", f'=IF(AND(LEFT({R["Labor pricing method"]},4)="Crew",{{check}}>0),{R["crewQuote"]}/{{check}}-1,"")'),
    ]
    ref = {}
    for k, lab, f in calc:
        r += 1
        ref[k] = f"B{r}"
        put(ws, r, lab, f.format(**ref), PCT if k == "gap" else USD, "calc", key=k == "cost")
        if k == "gap":
            ws.cell(r, 3, "Over 20% either way: recheck the scope with the crew.").font = NOTE
    r += 2
    band(ws, r, "6 · PRICE BY SCENARIO", 4)
    r += 1
    head(ws, r, ["Scenario", "Bid price", "Gross profit", "Margin"])
    first = r + 1
    for s in SCENARIOS:
        r += 1
        ws.cell(r, 1, s).font = CALC
        c = ws.cell(r, 2, f"={ref['cost']}/(1-{R['m_' + s]})")
        c.number_format, c.font, c.border = USD, CALC, BOX
        c = ws.cell(r, 3, f"=B{r}-{ref['cost']}")
        c.number_format, c.font, c.border = USD, CALC, BOX
        c = ws.cell(r, 4, f'={R["m_" + s]}')
        c.number_format, c.font = PCT, CALC
    last = r
    r += 2
    put(ws, r, "Selected scenario's bid price", f'=INDEX(B{first}:B{last},MATCH({R["Selected scenario"]},A{first}:A{last},0))', USD, "calc", key=True)
    sel = f"B{r}"
    r += 1
    put(ws, r, "Its gross margin", f'=INDEX(D{first}:D{last},MATCH({R["Selected scenario"]},A{first}:A{last},0))', PCT, "calc",
        note=None)
    ws.cell(r, 3, f'=IF(B{r}<{R["minimum"]},"Below your minimum margin","")').font = Font(name=F, size=10, bold=True, color="B42318")
    r += 1
    put(ws, r, "Weighted value (price x win probability)", f"={sel}*{R['winProb']}", USD, "calc")
    ws.freeze_panes = "A4"

    # ---------------- Markets
    wm = wb.create_sheet("Markets")
    head(wm, 1, ["Market", "Factor"])
    for i, (n, f) in enumerate(MARKETS):
        wm.cell(i + 2, 1, n).font = CALC
        c = wm.cell(i + 2, 2, f)
        c.font, c.fill, c.number_format = INP, YEL, "0.00"
    wm.column_dimensions["A"].width, wm.column_dimensions["B"].width = 28, 10

    # ---------------- Bid register
    wr = wb.create_sheet("Bid register")
    title(wr, "BID REGISTER  —  EVERY FRAMING BID IN BIDLINE", "Status, price and win probability as saved in each project; weighted value = price x win probability "
          "for bids still open (not awarded or lost).", 12)
    cols = ["Project", "GC / client", "Market", "Framing system", "Contract basis", "Crew", "Bid due", "Status", "Scenario", "Bid price", "Win prob.", "Weighted value"]
    head(wr, 4, cols)
    reg = register()
    for i, x in enumerate(reg):
        rr = 5 + i
        for j, v in enumerate([x["name"], x["client"], x["market"], x["type"], x["basis"], x["crew"], x["due"], x["status"], x["selected"], x["price"], x["winProb"]]):
            c = wr.cell(rr, j + 1, v)
            c.font = CALC
            if j == 9:
                c.number_format = USD
            if j == 10:
                c.number_format = PCT
        c = wr.cell(rr, 12, f'=IF(OR(H{rr}="Awarded",H{rr}="Lost"),0,J{rr}*K{rr})')
        c.number_format, c.font = USD, CALC
    tr = 5 + len(reg)
    wr.cell(tr, 1, "Total").font = BOLD
    for col in ("J", "L"):
        c = wr[f"{col}{tr}"]
        c.value = f"=SUM({col}5:{col}{tr - 1})" if reg else 0
        c.number_format, c.font, c.fill = USD, BOLD, KEYF
    for col, w in zip("ABCDEFGHIJKL", (30, 24, 22, 22, 20, 20, 12, 13, 13, 14, 10, 15)):
        wr.column_dimensions[col].width = w
    wr.freeze_panes = "B5"

    # ---------------- Crews
    wc = wb.create_sheet("Crews")
    title(wc, "CREW BENCH", "Framing crews that run as their own businesses: certificates of insurance, paperwork and status. Days to expiry count from the day the file was made.", 14)
    head(wc, 4, ["Crew / company", "Lead", "Contact", "Found via", "Trade", "Size", "Entity", "Day rate", "Wood $/SF", "Metal $/SF", "GL COI expires", "WC COI expires", "Status", "Open items"])
    today = dt.date.today()
    for i, c in enumerate(B["crews"]):
        rr = 5 + i
        flags = crew_flags(c, today)
        vals = [c.get("name"), c.get("lead"), c.get("contact"), c.get("source"), c.get("trade"), _num(c.get("size")), c.get("entity"), _num(c.get("day")),
                _num(c.get("wood")), _num(c.get("metal")), c.get("gl") or "", c.get("wc") or "", c.get("status"), "; ".join(flags) or "Clear"]
        for j, v in enumerate(vals):
            cell = wc.cell(rr, j + 1, v)
            cell.font = CALC
            if j in (7, 8, 9):
                cell.number_format = USD2 if j else USD
    for col, w in zip("ABCDEFGHIJKLMN", (28, 18, 22, 20, 14, 7, 16, 11, 10, 10, 14, 14, 11, 44)):
        wc.column_dimensions[col].width = w

    # ---------------- Financial model
    wf = wb.create_sheet("Financial model")
    title(wf, "FINANCIAL MODEL  —  SIDE BUSINESS (YEAR ONE) AND FULL-TIME SCALE", "Planning proxies, not cash forecasts. Inputs are blue on yellow.", 3)
    wf.column_dimensions["A"].width, wf.column_dimensions["B"].width, wf.column_dimensions["C"].width = 52, 18, 60
    S, U = B["side"], B["full"]
    r = 4
    band(wf, r, "1 · SIDE BUSINESS — YEAR ONE WHILE KEEPING THE DAY JOB", 3)
    sref = {}
    for lab, k, fmt in (("Bids submitted per month", "bidsMo", "0.0"), ("Bid win rate", "win", PCT), ("Average job size", "avg", USD), ("Gross margin", "gm", PCT),
                        ("Annual fixed costs", "fixed", USD), ("Owner draw per year", "draw", USD), ("Your hours per bid", "hrsBid", "0.0"), ("Your hours per job managed", "hrsJob", "0.0"),
                        ("GC payment cycle (days)", "dso", "0"), ("Crew pay terms (days)", "crewPay", "0"), ("Retainage", "retain", PCT), ("Approved crews", "crews", "0"),
                        ("Revenue capacity per crew per year", "capacity", USD)):
        r += 1
        v = _num(S.get(k))
        sref[k] = put(wf, r, lab, v / 100 if fmt == PCT else v, fmt, "in")
    out = [("bids", "Bids per year", f"={sref['bidsMo']}*12", "0"), ("jobs", "Jobs won per year", f"={{bids}}*{sref['win']}", "0.0"),
           ("rev", "Revenue", f"={{jobs}}*{sref['avg']}", USD), ("gross", "Gross profit", f"={{rev}}*{sref['gm']}", USD),
           ("net", "Net profit after fixed costs and draw (pre-tax)", f"={{gross}}-{sref['fixed']}-{sref['draw']}", USD),
           ("hrs", "Your hours per year", f"={{bids}}*{sref['hrsBid']}+{{jobs}}*{sref['hrsJob']}", "#,##0"),
           ("wk", "Your hours per week (50 working weeks)", "={hrs}/50", "0.0"),
           ("perhr", "What your hours earn (net + draw per hour)", f"=IF({{hrs}}>0,({{net}}+{sref['draw']})/{{hrs}},0)", USD2),
           ("be", "Jobs to cover fixed costs", f"=IF({sref['avg']}*{sref['gm']}>0,{sref['fixed']}/({sref['avg']}*{sref['gm']}),0)", "0.0"),
           ("cash", "Cash tied up (crew-pay gap + about a third of a year's retainage)",
            f"={{rev}}*(1-{sref['gm']})*MAX({sref['dso']}-{sref['crewPay']},0)/365+{{rev}}*{sref['retain']}*0.35", USD),
           ("use", "Revenue vs crew-bench capacity", f"=IF({sref['crews']}*{sref['capacity']}>0,{{rev}}/({sref['crews']}*{sref['capacity']}),0)", PCT)]
    r += 1
    oref = {}
    for k, lab, f, fmt in out:
        r += 1
        oref[k] = f"B{r}"
        put(wf, r, lab, f.format(**oref), fmt, "calc", key=k in ("net", "cash"))
    r += 2
    band(wf, r, "2 · FULL-TIME FRAMING CONTRACTOR — STARTUP TO SCALE", 3)
    fref = {}
    for lab, k, fmt in (("Annual revenue target", "revenue", USD), ("Gross margin target", "gm", PCT), ("Annual fixed overhead", "overhead", USD), ("Owner salary", "owner", USD),
                        ("Average project size", "avg", USD), ("Bid win rate", "win", PCT), ("Average collection cycle (days)", "dso", "0"), ("Retainage", "retain", PCT),
                        ("Crews at launch", "crews", "0"), ("Revenue capacity per crew per year", "capacity", USD)):
        r += 1
        v = _num(U.get(k))
        fref[k] = put(wf, r, lab, v / 100 if fmt == PCT else v, fmt, "in")
    out = [("g", "Gross profit", f"={fref['revenue']}*{fref['gm']}", USD), ("op", "Operating profit after owner salary and fixed overhead", f"={{g}}-{fref['overhead']}-{fref['owner']}", USD),
           ("bids", "Bids required per year", f"=ROUNDUP({fref['revenue']}/MAX({fref['avg']},1)/MAX({fref['win']},0.01),0)", "0"),
           ("cap", "Crew revenue capacity", f"={fref['crews']}*{fref['capacity']}", USD),
           ("wc", "Working-capital exposure (indicative)", f"={fref['revenue']}*(1-{fref['gm']})*{fref['dso']}/365+{fref['revenue']}*{fref['retain']}*0.35", USD),
           ("use", "Revenue target vs crew capacity", f"=IF({{cap}}>0,{fref['revenue']}/{{cap}},0)", PCT)]
    r += 1
    oref = {}
    for k, lab, f, fmt in out:
        r += 1
        oref[k] = f"B{r}"
        put(wf, r, lab, f.format(**oref), fmt, "calc", key=k in ("op", "wc"))

    # ---------------- Checklist
    wk = wb.create_sheet("Checklist")
    title(wk, "COMPANY AND COMPLIANCE CHECKLIST", "Have construction counsel, a CPA, an insurance broker and a payroll provider validate the setup before the first contract.", 2)
    head(wk, 4, ["Item", "Done"])
    for i, (t, done) in enumerate(zip(CHECKLIST, B["checklist"])):
        wk.cell(5 + i, 1, t).font = CALC
        c = wk.cell(5 + i, 2, "Yes" if done else "No")
        c.font, c.fill = INP, YEL
    wk.column_dimensions["A"].width, wk.column_dimensions["B"].width = 100, 8
    import names                 # the GC / client reads the Names tab, like every name in a Bidline export
    refs = names.names_sheet(wb, p)
    f = names.link_formula(refs, "gc.name", e.get("client") or "")
    if f:
        est_ws[gc_cell] = f
    wb.calculation.fullCalcOnLoad = True
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def crew_flags(c, today=None):
    """Open items on a crew: missing or expiring certificates, paperwork, a classification review for an individual."""
    today = today or dt.date.today()
    f = []
    for k, lab in (("gl", "GL"), ("wc", "WC")):
        d = str(c.get(k) or "")
        try:
            days = (dt.date.fromisoformat(d[:10]) - today).days
        except ValueError:
            days = None
        if days is None:
            f.append(f"No {lab} COI")
        elif days < 0:
            f.append(f"{lab} expired")
        elif days <= 30:
            f.append(f"{lab} expires in {days}d")
    if c.get("w9") != "Yes":
        f.append("No W-9")
    if c.get("agree") != "Yes":
        f.append("No sub agreement")
    if c.get("entity") == "Individual (no entity)":
        f.append("Classification review")
    return f
