"""Formatted Excel workbook with live formulas: Summary, Takeoff, Bill of Materials, Value Engineering, Sheets."""
import datetime as dt, io
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
import store

INK = "13263A"
HEAD = PatternFill("solid", fgColor=INK)
BAND = PatternFill("solid", fgColor="E6ECF1")
LOW = PatternFill("solid", fgColor="FFF2B8")
LATE = PatternFill("solid", fgColor="F8D0C8")
WHITE = Font(bold=True, color="FFFFFF")
INPUT = Font(color="1D5C99")
THIN = Side(style="thin", color="C4CFD9")
MONEY, UNIT, QTY = '"$"#,##0', '"$"#,##0.00', '#,##0.##'

def _head(ws, row, labels, widths=None):
    for i, l in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=l)
        c.font, c.fill = WHITE, HEAD
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 30
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

def _title(ws, text, sub):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=16, color=INK)
    ws["A2"] = sub
    ws["A2"].font = Font(italic=True, color="4F6275")

def _walls_block(sm, p, r):
    """Retaining-wall projects are priced in the wall estimator: show the estimate it saved to this project and the walls read
    from the drawings. Returns the next free row."""
    st, rd = p.get("walls_state") or {}, p.get("walls") or {}
    sm.cell(row=r, column=1, value="RETAINING WALLS - priced in the wall estimator").font = Font(bold=True, size=12)
    r += 1
    summ = st.get("summary") or {}
    if st.get("bid"):
        items = [("Bid price", float(st["bid"]), MONEY), ("Direct cost", summ.get("direct cost"), MONEY), ("Gross margin", summ.get("gross margin"), None),
                 ("Wall face (SF)", summ.get("face SF"), "#,##0"), ("Location", summ.get("location"), None),
                 ("Union scaling", summ.get("union scaling"), None), ("Saved from the estimator", st.get("saved"), None)]
        for k, v, nf in items:
            if v in (None, ""):
                continue
            sm.cell(row=r, column=1, value=k).font = Font(bold=k == "Bid price")
            c = sm.cell(row=r, column=2, value=v)
            if nf:
                c.number_format = nf
            if k == "Bid price":
                c.font = Font(bold=True, size=12)
            r += 1
        sm.cell(row=r, column=1, value="The full estimate is the wall estimator's own workbook: Price in the wall estimator, then Save to Excel.").font = Font(italic=True, color="4F6275")
    else:
        sm.cell(row=r, column=1, value="Not priced yet: press Price in the wall estimator in Bidline, then Save to Excel there for the full estimate.").font = Font(italic=True, color="9C1C10")
    r += 2
    walls = rd.get("walls") or []
    if walls:
        _head(sm, r, ["Walls read from the drawings", "Type", "Length (LF)", "Max height (ft)", "Avg height (ft)", "Cut / fill"])
        for w in walls:
            r += 1
            for col, v, nf in ((1, w.get("id"), None), (2, w.get("type"), None), (3, w.get("length"), "#,##0"), (4, w.get("max_ht"), "0.0"),
                               (5, w.get("avg_ht"), "0.00"), (6, w.get("cond"), None)):
                c = sm.cell(row=r, column=col, value=v)
                if nf and isinstance(v, (int, float)):
                    c.number_format = nf
        r += 1
        sm.cell(row=r, column=1, value="Total").font = Font(bold=True)
        c = sm.cell(row=r, column=3, value=sum(float(w.get("length") or 0) for w in walls))
        c.number_format, c.font = "#,##0", Font(bold=True)
        for col, wd in ((4, 15), (5, 15), (6, 12)):
            if (sm.column_dimensions[chr(64 + col)].width or 0) < wd:
                sm.column_dimensions[chr(64 + col)].width = wd
    return r + 2


def build(p):
    info, T = p["info"], p.get("totals", {})
    wb = Workbook()
    sm = wb.active
    sm.title = "Summary"
    sub = f"{info.get('name')} · {info.get('location') or info.get('state')} · {float(info.get('gsf') or 0):,.0f} SF · {info.get('labor')}"

    # ---- Takeoff
    tk = wb.create_sheet("Takeoff")
    _title(tk, "QUANTITY TAKEOFF", sub)
    _head(tk, 4, ["CSI", "Code", "Description", "Qty", "Unit", "Method", "Confidence", "Mat $/Unit", "Lab $/Unit",
                  "Material", "Labor", "Total", "Basis", "Subcontractors' markup is on"], [10, 13, 46, 11, 6, 10, 11, 12, 12, 13, 13, 14, 60, 16])
    import engine
    A = engine.assemblies()
    r = 5
    for it in p["takeoff"]:
        a = A.get(it["code"], {})
        tk.append([a.get("csi", ""), it["code"], it["desc"], float(it["qty"]), it["unit"], it["method"], it["confidence"],
                   float(it.get("mat_unit") or 0), float(it.get("lab_unit") or 0)])
        tk[f"J{r}"], tk[f"K{r}"], tk[f"L{r}"] = f"=D{r}*H{r}", f"=D{r}*I{r}", f"=J{r}+K{r}"
        tk[f"M{r}"] = it.get("basis", "")
        sub_m, sub_l = it.get("subbed") or (0, 0)       # 1 where the side is BidLine's price of subcontracted work
        tk[f"N{r}"] = f"={sub_m}*J{r}*(1+Summary!$B$18)+{sub_l}*K{r}"
        tk[f"N{r}"].number_format = MONEY
        tk[f"D{r}"].number_format = QTY
        for col in "DHI":
            tk[f"{col}{r}"].font = INPUT
        for col in "HI":
            tk[f"{col}{r}"].number_format = UNIT
        for col in "JKL":
            tk[f"{col}{r}"].number_format = MONEY
        if it["confidence"] == "low" or it["code"] == "OTHER":
            for col in "ABCDEFG":
                tk[f"{col}{r}"].fill = LOW
        r += 1
    tl = r - 1
    tk[f"C{r}"] = "TOTAL DIRECT COST"
    for col in "JKLN":
        tk[f"{col}{r}"] = f"=SUM({col}5:{col}{tl})" if tl >= 5 else 0   # no lines: a SUM here would include itself
        tk[f"{col}{r}"].number_format = MONEY
        tk[f"{col}{r}"].border = Border(top=Side(style="medium"))
    tk[f"C{r}"].font = Font(bold=True)
    t_total = r
    tk.freeze_panes = "D5"
    tk.auto_filter.ref = f"A4:M{max(tl, 5)}"

    # ---- Labor by craft (hours per unit x crew rate; labor.py)
    L = p.get("labor")
    if L and p.get("takeoff"):
        lb = wb.create_sheet("Labor by Craft")
        _title(lb, "LABOR BY CRAFT", L.get("label", ""))
        _head(lb, 4, ["Craft", "Code", "Hours", "Rate $/h", "Labor", "Rate source"], [30, 7, 11, 11, 14, 90])
        for c in L.get("crafts", []):
            lb.append([c["name"], c["craft"], c["hours"], c["rate"], c["cost"], c["source"]])
        for label, v, note in [("Equipment & other cost in the reference price", L.get("other"), "State labor factor applied"),
                               ("Assemblies with no crew on file", L.get("no_crew"), "Reference labor $/unit"),
                               ("Lines priced by hand or from the Takeoff Workbench", L.get("manual"), "Not split by craft")]:
            if v:
                lb.append([label, "", None, None, v, note])
        last = lb.max_row
        lb.append(["TOTAL LABOR", "", f"=SUM(C5:C{last})", None, f"=SUM(E5:E{last})", ""])
        for row in lb.iter_rows(min_row=5, max_row=lb.max_row):
            row[2].number_format, row[3].number_format, row[4].number_format = QTY, UNIT, MONEY
        lb.cell(row=lb.max_row, column=1).font = Font(bold=True)
        for i, w in enumerate(L.get("warnings", [])):
            lb.cell(row=lb.max_row + 2 + i, column=1, value=w).font = Font(italic=True, color="9C1C10")

    # ---- Bill of materials
    bm = wb.create_sheet("Bill of Materials")
    _title(bm, "BILL OF MATERIALS", sub + " · quantities include waste; purchase rounded to full packs")
    _head(bm, 4, ["CSI", "Material", "Unit", "Net Qty", "Pack Size", "Pack", "Packs", "Buy Qty", "Unit Price", "Extended",
                  "Lead p50 (wk)", "Lead p90 (wk)", "Needed On Site", "Order By", "Status", "Used By"],
          [10, 40, 6, 11, 9, 16, 8, 11, 11, 13, 10, 10, 13, 12, 9, 30])
    r = 5
    for b in p["bom"]:
        bm.append([b["csi"], b["desc"], b["unit"], b["qty"], b["pack_size"], b["pack_name"]])
        bm[f"G{r}"] = f"=ROUNDUP(D{r}/E{r},0)"
        bm[f"H{r}"] = f"=G{r}*E{r}"
        bm[f"I{r}"], bm[f"K{r}"], bm[f"L{r}"] = b["unit_price"], b["lead_p50"], b["lead_p90"]
        bm[f"J{r}"] = f"=H{r}*I{r}"
        bm[f"M{r}"] = dt.date.fromisoformat(b["needed_by"])
        bm[f"N{r}"] = f"=M{r}-(L{r}+1)*7"
        bm[f"O{r}"] = f'=IF(N{r}<TODAY(),"LATE",IF(N{r}<TODAY()+14,"TIGHT","OK"))'
        bm[f"P{r}"] = ", ".join(b["used_by"])
        bm[f"D{r}"].number_format = bm[f"H{r}"].number_format = QTY
        bm[f"I{r}"].number_format = '"$"#,##0.00##'
        bm[f"J{r}"].number_format = MONEY
        bm[f"M{r}"].number_format = bm[f"N{r}"].number_format = "yyyy-mm-dd"
        for col in "IKLM":
            bm[f"{col}{r}"].font = INPUT
        r += 1
    bl = r - 1
    bm[f"B{r}"] = "TOTAL MATERIAL PURCHASE"
    bm[f"B{r}"].font = Font(bold=True)
    bm[f"J{r}"] = f"=SUM(J5:J{bl})" if bl >= 5 else 0   # no lines: a SUM here would include itself
    bm[f"J{r}"].number_format = MONEY
    bm[f"J{r}"].border = Border(top=Side(style="medium"))
    if bl >= 5:
        bm.conditional_formatting.add(f"O5:O{bl}", CellIsRule(operator="equal", formula=['"LATE"'], fill=LATE, font=Font(bold=True, color="9C1C10")))
        bm.conditional_formatting.add(f"O5:O{bl}", CellIsRule(operator="equal", formula=['"TIGHT"'], fill=LOW))
    bm.freeze_panes = "C5"
    bm.auto_filter.ref = f"A4:P{max(bl, 5)}"

    # ---- Value engineering
    ve = wb.create_sheet("Value Engineering")
    _title(ve, "VALUE ENGINEERING LOG", "Set Accept to Y to carry a saving into the Summary. Savings are direct cost before markups.")
    _head(ve, 4, ["ID", "Suggestion", "Applies To", "Scope", "Current Cost", "Alternate Cost", "Savings", "Lead Time Δ (wk)",
                  "Trade-off / Risk", "Approval Needed", "Accept (Y/N)"], [14, 52, 14, 40, 13, 13, 12, 11, 50, 22, 10])
    r = 5
    for v in p["ve"]:
        ve.append([v["id"], v["title"], v["code"], v["scope"], v["current"], v["alternate"]])
        ve[f"G{r}"] = f"=E{r}-F{r}"
        ve[f"H{r}"], ve[f"I{r}"], ve[f"J{r}"] = v["lead_delta"], v["tradeoff"], v["approval"]
        ve[f"K{r}"] = "Y" if v.get("accepted") else "N"
        ve[f"K{r}"].font = INPUT
        for col in "EFG":
            ve[f"{col}{r}"].number_format = MONEY
        for col in "BDI":
            ve[f"{col}{r}"].alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    vl = r - 1
    if vl >= 5:
        dv = DataValidation(type="list", formula1='"Y,N"', allow_blank=True)
        ve.add_data_validation(dv)
        dv.add(f"K5:K{vl}")
        ve.conditional_formatting.add(f"A5:K{vl}", FormulaRule(formula=[f'$K5="Y"'], fill=PatternFill("solid", fgColor="DDF1E4")))
    ve[f"B{r + 1}"] = "Accepted savings"
    ve[f"B{r + 1}"].font = Font(bold=True)
    ve[f"G{r + 1}"] = f'=SUMIF(K5:K{vl},"Y",G5:G{vl})' if vl >= 5 else 0
    ve[f"G{r + 1}"].number_format = MONEY
    ve_acc = f"'Value Engineering'!G{r + 1}"
    r += 3
    if p.get("ve_ai"):
        ve[f"A{r}"] = "Ideas from the local AI model (not priced, verify before use)"
        ve[f"A{r}"].font = Font(bold=True, color=INK)
        r += 1
        for i in p["ve_ai"]:
            ve[f"B{r}"] = i.get("title")
            ve[f"C{r}"] = i.get("applies_to")
            ve[f"D{r}"] = i.get("rationale")
            ve[f"H{r}"] = i.get("lead_time_effect")
            ve[f"I{r}"] = f"Est. savings {i.get('est_savings_pct', '?')}% · risk {i.get('risk', '?')}"
            for col in "BDI":
                ve[f"{col}{r}"].alignment = Alignment(wrap_text=True, vertical="top")
            r += 1
    ve.freeze_panes = "C5"

    # ---- Sheets reviewed
    sh = wb.create_sheet("Sheets")
    _title(sh, "SHEETS READ", "What was measured from each sheet")
    _head(sh, 4, ["File", "Page", "Sheet", "Title", "Kind", "Scale", "Partition LF", "Symbols Counted", "Schedules", "Notes"],
          [30, 6, 10, 26, 9, 14, 12, 40, 24, 70])
    for s in p["sheets"]:
        lf = sum(w["len_ft"] for w in s["walls"] if w["code"] != "EXISTING")
        sym = "; ".join(f"{c['id']} {c['count']}x {c.get('code') or 'unlabeled'}" for c in s["clusters"][:10])
        sch = "; ".join(f"{x['kind']} ({len(x['entries'])})" for x in s["schedules"])
        sh.append([s["file"], s["page"], s["sheet_no"], s["title"], s["kind"], s["scale"] or "none found", round(lf, 1), sym, sch, " | ".join(s["notes"])[:500]])

    # ---- GC modules
    import gc_tools
    lv = gc_tools.level(p)
    bl_ws = wb.create_sheet("Bid Leveling")
    _title(bl_ws, "BID LEVELING", "Leveled = base bid + plug at in-house cost for any scope the bidder left out. Carry = the bid you are using.")
    _head(bl_ws, 4, ["Package", "In-House Estimate", "Bidder", "Base Bid", "Scope Plug", "Leveled", "vs In-House", "Missing Scope", "Flags", "Carry"],
          [30, 15, 26, 13, 13, 14, 11, 30, 60, 8])
    r = 5
    for pk in lv:
        rows = pk["bids"] or [None]
        first = r
        for b in rows:
            bl_ws.cell(row=r, column=1, value=pk["name"])
            bl_ws.cell(row=r, column=2, value=pk["estimate"]).number_format = MONEY
            if b:
                bl_ws.cell(row=r, column=3, value=b["bidder"])
                c = bl_ws.cell(row=r, column=4, value=float(b["amount"] or 0)); c.number_format = MONEY; c.font = INPUT
                bl_ws.cell(row=r, column=5, value=b["plug"]).number_format = MONEY
                bl_ws.cell(row=r, column=6, value=f"=D{r}+E{r}").number_format = MONEY
                bl_ws.cell(row=r, column=7, value=f"=IF(B{r}=0,0,F{r}/B{r}-1)").number_format = "0.0%"
                bl_ws.cell(row=r, column=8, value=", ".join(b["missing"]))
                bl_ws.cell(row=r, column=9, value="; ".join(b["flags"])).alignment = Alignment(wrap_text=True, vertical="top")
                bl_ws.cell(row=r, column=10, value="Y" if b.get("selected") else "")
            else:
                bl_ws.cell(row=r, column=3, value="(no bids: carry in-house)")
            r += 1
        for rr in range(first, r):
            for col in range(1, 11):
                if (lv.index(pk) % 2) == 0:
                    bl_ws.cell(row=rr, column=col).fill = BAND
    bl_ws.freeze_panes = "C5"

    rf = wb.create_sheet("RFIs")
    _title(rf, "RFI LOG", sub)
    _head(rf, 4, ["#", "Subject", "Question", "Sheet", "Status", "Created", "Due", "Answer", "Cost / Schedule Impact", "Source"],
          [5, 34, 70, 9, 11, 11, 11, 40, 18, 13])
    for x in p.get("rfis", []):
        rf.append([x["no"], x["subject"], x["question"], x["sheet"], x["status"], x["created"], x["due"], x["answer"], x["cost_impact"], x["source"]])
        for col in (2, 3, 8):
            rf.cell(row=rf.max_row, column=col).alignment = Alignment(wrap_text=True, vertical="top")

    co = wb.create_sheet("Change Orders")
    _title(co, "CHANGE ORDER LOG", "Priced from the estimate's assemblies and ML unit costs")
    _head(co, 4, ["CO #", "Title", "Status", "Code", "Qty", "Mat $/Unit", "Lab $/Unit", "Line Total", "Note"], [7, 40, 11, 13, 10, 12, 12, 13, 40])
    r = 5
    co_tot_rows = []
    for c in p.get("cos", []):
        start = r
        for l in c["lines"]:
            co.append([c["no"], c["title"], c["status"], l["code"], l["qty"], l["mat_unit"], l["lab_unit"]])
            co[f"H{r}"] = f"=E{r}*(F{r}+G{r})"
            co[f"I{r}"] = l.get("note", "")
            for col in "FGH":
                co[f"{col}{r}"].number_format = MONEY if col == "H" else UNIT
            r += 1
        if c.get("lump"):
            co.append([c["no"], c["title"], c["status"], "LUMP", 1, 0, 0])
            co[f"H{r}"] = float(c["lump"]); co[f"H{r}"].number_format = MONEY; co[f"I{r}"] = c.get("lump_note", "")
            r += 1
        mat_sum = f"SUMPRODUCT(E{start}:E{r - 1},F{start}:F{r - 1})" if r > start else "0"
        sub_note = f", subcontractors' overhead and profit {c['sub_pct']:g}%" if c.get("sub") else ""
        co[f"B{r}"] = f"CO {c['no']} total (tax {float(p['info'].get('markup_tax') or 0):g}% on material{sub_note}, markup {c['markup_pct']:g}%)"
        co[f"B{r}"].font = Font(bold=True)
        co[f"C{r}"] = c["status"]
        co[f"H{r}"] = (f"=(SUM(H{start}:H{r - 1})+{mat_sum}*{float(p['info'].get('markup_tax') or 0) / 100}+{float(c.get('sub') or 0)})*(1+{float(c['markup_pct']) / 100})"
                       if r > start else 0)
        co[f"H{r}"].number_format = MONEY
        co[f"H{r}"].font = Font(bold=True)
        co[f"H{r}"].border = Border(top=THIN)
        co_tot_rows.append(r)
        r += 2
    if co_tot_rows:
        co[f"B{r}"] = "Approved change orders"
        co[f"H{r}"] = "=" + "+".join(f'IF(C{x}="approved",H{x},0)' for x in co_tot_rows)
        co[f"B{r + 1}"] = "Pending / submitted change orders"
        co[f"H{r + 1}"] = "=" + "+".join(f'IF(OR(C{x}="pending",C{x}="submitted"),H{x},0)' for x in co_tot_rows)
        for rr in (r, r + 1):
            co[f"B{rr}"].font = Font(bold=True)
            co[f"H{rr}"].number_format = MONEY

    su = wb.create_sheet("Submittals")
    _title(su, "SUBMITTAL LOG", "Submit-by = order-by minus 2 weeks for design review")
    _head(su, 4, ["Section", "Products", "Lead p90 (wk)", "Submit By", "Order By", "Needed On Site", "Status", "Risk"], [11, 60, 11, 12, 12, 14, 18, 10])
    for x in sorted(p.get("submittals", []), key=lambda x: x["submit_by"]):
        su.append([x["csi"], x["desc"], x["lead_p90"], dt.date.fromisoformat(x["submit_by"]), dt.date.fromisoformat(x["order_by"]),
                   dt.date.fromisoformat(x["needed_by"]), x["status"], x["risk"]])
        for col in (4, 5, 6):
            su.cell(row=su.max_row, column=col).number_format = "yyyy-mm-dd"
        if x["risk"] == "late":
            su.cell(row=su.max_row, column=8).fill = LATE

    # ---- Summary (formulas reference the other sheets)
    _title(sm, "ESTIMATE SUMMARY", sub)
    rows = [("Project", info.get("name")), ("Location", info.get("location") or info.get("state")), ("Gross area (SF)", float(info.get("gsf") or 0)),
            ("Labor basis", (p.get("labor") or {}).get("label") or info.get("labor")), ("Construction start", dt.date.fromisoformat(info.get("start_date")[:10])),
            ("Duration (weeks)", float(info.get("duration_weeks") or 0)), ("Wall height used (ft)", float(info.get("wall_height") or 0)),
            ("Prepared", dt.date.today())]
    for i, (k, v) in enumerate(rows):
        sm.cell(row=4 + i, column=1, value=k).font = Font(bold=True)
        c = sm.cell(row=4 + i, column=2, value=v)
        if isinstance(v, dt.date):
            c.number_format = "yyyy-mm-dd"
    sm["B6"].number_format = "#,##0"
    sm.column_dimensions["A"].width = 34
    sm.column_dimensions["B"].width = 16
    sm.column_dimensions["C"].width = 16
    walls_job = store.is_geo(info.get("kind"))
    if walls_job:
        sm.cell(row=13, column=1, value="Retaining-wall project: the wall estimate is under RETAINING WALLS below; this building takeoff is empty.").font = Font(bold=True, color="9C1C10")
    r = 14
    _head(sm, r, ["Cost", "Rate", "Amount"])
    lines = [("Material", None, f"=Takeoff!J{t_total}"), ("Labor", None, f"=Takeoff!K{t_total}"), ("Direct cost", None, "=C15+C16"),
             ("Sales tax on material", float(info.get("markup_tax") or 0) / 100, "=C15*B18"),
             ("Subcontractors' overhead & profit", float(T.get("sub_pct") or 0) / 100, f"=Takeoff!N{t_total}*B19"),
             ("Contingency", float(info.get("markup_cont") or 0) / 100, "=(C17+C18+C19)*B20"),
             ("Overhead & profit", float(info.get("markup_ohp") or 0) / 100, "=(C17+C18+C19+C20)*B21"),
             ("Building takeoff total" if walls_job else "TOTAL ESTIMATE", None, "=C17+C18+C19+C20+C21"), ("Cost per SF", None, "=IF(B6=0,0,C22/B6)"),
             ("Accepted value engineering (direct)", None, f"=-{ve_acc}"),
             ("Revised total after accepted VE", None, "=C22+C24*(1+B19)*(1+B20)*(1+B21)"),
             ("Material purchase per BOM (pack-rounded)", None, f"='Bill of Materials'!J{bl + 1}")]
    for i, (k, rate, f) in enumerate(lines):
        rr = r + 1 + i
        sm.cell(row=rr, column=1, value=k)
        if rate is not None:
            c = sm.cell(row=rr, column=2, value=rate)
            c.number_format, c.font = "0.000%", INPUT
        c = sm.cell(row=rr, column=3, value=f)
        c.number_format = UNIT if k == "Cost per SF" else MONEY
        if k in ("Direct cost", "TOTAL ESTIMATE", "Revised total after accepted VE"):
            sm.cell(row=rr, column=1).font = Font(bold=True, size=12 if k == "TOTAL ESTIMATE" else 11)
            c.font = Font(bold=True, size=12 if k == "TOTAL ESTIMATE" else 11)
            c.border = Border(top=THIN)
    rr = r + len(lines) + 2
    sm.cell(row=rr, column=1, value="Blue cells are inputs. Unit prices and lead times come from the ML models; quantities from measured geometry, schedules, symbol counts and the local vision model.").font = Font(italic=True, color="4F6275")
    if walls_job:
        rr = _walls_block(sm, p, rr + 2)
    late = [b for b in p["bom"] if b["status"] == "late"]
    if late:
        sm.cell(row=rr + 2, column=1, value="Materials already past their order-by date").font = Font(bold=True, color="9C1C10")
        for i, b in enumerate(sorted(late, key=lambda b: b["order_by"])[:12]):
            sm.cell(row=rr + 3 + i, column=1, value=b["desc"])
            sm.cell(row=rr + 3 + i, column=2, value=f"p90 {b['lead_p90']:g} wk")
            sm.cell(row=rr + 3 + i, column=3, value=f"order by {b['order_by']}")
    import names
    names.stamp(wb, p)        # the Names tab: who prepared it, for whom, and every party
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
