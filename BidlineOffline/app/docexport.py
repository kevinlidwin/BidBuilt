"""Excel exports for document review and estimating:

register(p)      Document register and review workbook: register, one review log of every open item, revisions, addendum
                 changes, references, conflicts, scope gaps, specification requirements and submittals, the documents by
                 CSI division, the questions asked of the documents with their cited answers, and every page's text.
scope_sheets(p)  One scope sheet per trade, for bid packages and subcontract buyout.
estimate(p)      Estimate by CSI division with live formulas, every line traced to its sheet, page and file, the
                 measurements behind the visual takeoff, the forecast and the monthly cash flow.
"""
import io
import re

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from export import BAND, HEAD, INK, INPUT, LOW, MONEY, QTY, UNIT, WHITE, _head, _title
import biditems
import docintel
import docqa
import store
import ufgs

GRAY = Font(color="7A8794", italic=True)
WRAP = Alignment(wrap_text=True, vertical="top")
SEV_FILL = {"high": PatternFill("solid", fgColor="F8D0C8"), "medium": LOW, "low": PatternFill("solid", fgColor="EEF2F5")}
DIVISIONS = {"01": "General Requirements", "02": "Existing Conditions", "03": "Concrete", "04": "Masonry", "05": "Metals",
             "06": "Wood, Plastics and Composites", "07": "Thermal and Moisture Protection", "08": "Openings", "09": "Finishes",
             "10": "Specialties", "21": "Fire Suppression", "22": "Plumbing", "23": "HVAC", "26": "Electrical", "27": "Communications",
             "28": "Electronic Safety and Security", "31": "Earthwork", "32": "Exterior Improvements", "33": "Utilities", "99": "Other"}

def _sub(p):
    i = p["info"]
    return f"{i.get('name')} · {i.get('location') or i.get('state')} · prepared by Bidline Offline"

def _bytes(wb, p=None):
    if p is not None:
        import names
        names.stamp(wb, p)    # the Names tab: who prepared it, for whom, and every party
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()

def _rows(ws, start, rows, wrap_cols=(), fmt=None):
    r = start
    for row in rows:
        for j, v in enumerate(row, 1):
            c = ws.cell(row=r, column=j, value=v)
            if j in wrap_cols:
                c.alignment = WRAP
            if fmt and j in fmt:
                c.number_format = fmt[j]
        r += 1
    return r

def _sheet_name(name, used):
    n = re.sub(r"[\[\]:*?/\\]", "-", name)[:31]
    base, k = n, 2
    while n.lower() in used:
        n = f"{base[:28]} {k}"
        k += 1
    used.add(n.lower())
    return n

def _review_cols(ws, row0, row1, col):
    """Reviewer, response and status columns with a status drop-down."""
    for j, lab in enumerate(["Reviewer", "Response / decision", "Review status"]):
        c = ws.cell(row=row0 - 1, column=col + j, value=lab)
        c.font, c.fill = WHITE, HEAD
    if row1 >= row0:
        dv = DataValidation(type="list", formula1='"Open,Answered,RFI sent,Priced,Excluded,Closed"', allow_blank=True)
        ws.add_data_validation(dv)
        L = ws.cell(row=row0, column=col + 2).column_letter
        dv.add(f"{L}{row0}:{L}{row1}")
        for r in range(row0, row1 + 1):
            for j in range(3):
                ws.cell(row=r, column=col + j).font = INPUT

# ---------------------------------------------------------------- register and review
def register(p):
    D = p.get("docs") or {}
    wb = Workbook()
    ws = wb.active
    ws.title = "Register"
    _title(ws, "DOCUMENT REGISTER", _sub(p) + f" · indexed {D.get('built', '')}")
    c = D.get("counts", {})
    ws["A3"] = (f"{c.get('pages', 0)} pages · {c.get('drawings', 0)} drawing sheets · {c.get('spec_sections', 0)} specification sections · "
                f"{c.get('ocr_pages', 0)} pages read by OCR · {c.get('unreadable', 0)} with no readable text · "
                f"{c.get('refs', 0)} references ({c.get('refs_broken', 0)} to check) · {c.get('conflicts', 0)} possible conflicts · "
                f"{len(p.get('qa') or [])} questions asked")
    _head(ws, 5, ["Status", "Type", "Discipline", "Sheet / doc no.", "Title", "Issue", "Rev", "Rev date", "File", "Page", "Scale",
                  "Text from", "Words", "Refs out", "Refs in", "Spec sections"], [11, 11, 14, 13, 44, 13, 6, 11, 34, 6, 18, 8, 8, 8, 8, 24])
    r = _rows(ws, 6, [[x["status"], x["doc_type"], x["discipline"], x["sheet_no"], x["title"], x["set"], x["rev"], x["rev_date"], x["file"],
                       x["page"], x["scale"], x["text_method"].upper(), x["words"], x["refs_out"], x["refs_in"], ", ".join(x["sections"])]
                      for x in D.get("register", [])])
    ws.conditional_formatting.add(f"A6:P{max(6, r - 1)}", FormulaRule(formula=['$A6="superseded"'], font=GRAY))
    ws.freeze_panes, ws.auto_filter.ref = "E6", f"A5:P{max(6, r - 1)}"

    _review_log(wb, p, D)

    rv = wb.create_sheet("Revisions")
    _title(rv, "REVISION HISTORY BY SHEET", "Newest version of each sheet is current; earlier versions are superseded")
    _head(rv, 4, ["Sheet", "Title", "Versions", "Current issue", "Current rev", "History (issue · rev · date · description)"], [12, 40, 9, 14, 10, 90])
    _rows(rv, 5, [[x["sheet_no"], x["title"], len(x["versions"]), next(v["set"] for v in x["versions"] if v["current"]),
                   next(v["rev"] for v in x["versions"] if v["current"]),
                   "  →  ".join(f"{v['set']} · rev {v['rev'] or '-'} · {v['date'] or '-'} · {v['desc'] or ''}".strip(" ·") for v in x["versions"])]
                  for x in D.get("revisions", [])], wrap_cols=(6,))
    rv.freeze_panes = "C5"

    ch = wb.create_sheet("Addendum Changes")
    _title(ch, "ADDENDUM AND REVISION COMPARISON", "Text, numbers and drawing areas that changed between the previous and the current version")
    _head(ch, 4, ["Item", "From", "To", "Change", "Before", "After", "Changed areas", "Summary"], [34, 13, 13, 15, 60, 60, 10, 40])
    rows = []
    for x in D.get("changes", []):
        if x.get("title_block_only"):
            rows.append([x["item"], x["from"], x["to"], "title block only", "", "", len(x["boxes"]), "Reissued; only the title block changed"])
            continue
        if not x["text"]:
            rows.append([x["item"], x["from"], x["to"], x["kind"], "", "", len(x["boxes"]), x.get("summary", "")])
        for i, t in enumerate(x["text"]):
            rows.append([x["item"] if i == 0 else "", x["from"] if i == 0 else "", x["to"] if i == 0 else "", t["kind"], t["old"], t["new"],
                         len(x["boxes"]) if i == 0 else "", x.get("summary", "") if i == 0 else ""])
    r = _rows(ch, 5, rows, wrap_cols=(5, 6, 8))
    ch.freeze_panes = "B5"
    for a in D.get("addenda", []):
        r += 1
        ch.cell(row=r, column=1, value=f"{a['set']} narrative ({a['file']})").font = Font(bold=True, color=INK)
        r += 1
        for it in a["items"]:
            ch.cell(row=r, column=1, value=f"Item {it['no']}")
            ch.cell(row=r, column=5, value=it["text"]).alignment = WRAP
            r += 1

    lg = wb.create_sheet("Legend & Abbreviations")
    L = D.get("legend") or {}
    _title(lg, "THE PROJECT'S LEGEND AND ABBREVIATIONS", "Read from the drawings; they govern over generic conventions. "
           "Status compares each one with the generic meaning in Bidline's knowledge library")
    _head(lg, 4, ["Abbreviation", "Meaning on the drawings", "Sheet", "Generic meaning (library)", "Status", "Also defined as"], [14, 60, 12, 44, 16, 50])
    rows = [[a["abbr"], a["meaning"], ", ".join(a.get("sheets") or [a.get("sheet", "")]), "; ".join(x["meaning"] for x in a.get("library") or []),
             {"differs": "Differs: the project governs", "same": "Same", "project only": "Project only"}.get(a.get("status"), a.get("status") or ""),
             "; ".join(f"{x['meaning']} ({x['sheet']})" for x in a.get("also") or [])] for a in L.get("abbrevs") or []]
    r = _rows(lg, 5, rows, wrap_cols=(2, 4, 6))
    lg.conditional_formatting.add(f"A5:F{max(5, r - 1)}", FormulaRule(formula=['LEFT($E5,7)="Differs"'], fill=LOW))
    if r > 5:
        lg.auto_filter.ref = f"A4:F{r - 1}"
    r += 1
    lg.cell(row=r, column=1, value="Legend symbols").font = Font(bold=True, color=INK)
    _head(lg, r + 1, ["Symbol", "Meaning on the drawings", "Sheet"], None)
    r = _rows(lg, r + 2, [["(see the sheet)", y["text"], ", ".join(y.get("sheets") or [y.get("sheet", "")])] for y in L.get("symbols") or []], wrap_cols=(2,))
    if not (L.get("abbrevs") or L.get("symbols")):
        lg.cell(row=5, column=1, value="No legend or abbreviation list was found on the drawings.").font = GRAY
    lg.freeze_panes = "B5"

    rf = wb.create_sheet("References")
    _title(rf, "SHEET AND DETAIL REFERENCES", "Every detail, section and sheet callout found, and whether it resolves in the set received")
    _head(rf, 4, ["From", "Kind", "Detail", "Target sheet", "Status", "Text"], [16, 9, 8, 13, 24, 90])
    r = _rows(rf, 5, [[x["from"], x["kind"], x["detail"], x["target"], x["status"], x["text"]] for x in D.get("refs", [])])
    rf.conditional_formatting.add(f"A5:F{max(5, r - 1)}", FormulaRule(formula=['$E5<>"ok"'], fill=LOW))
    rf.auto_filter.ref = f"A4:F{max(5, r - 1)}"

    cf = wb.create_sheet("Conflicts")
    _title(cf, "POSSIBLE CONFLICTS AND COORDINATION ISSUES", "Values that disagree between documents, references that do not resolve, missing sections and sheets")
    _head(cf, 4, ["ID", "Severity", "Type", "Topic", "Summary", "Values and where"], [7, 9, 13, 30, 70, 70])
    rows = [[x["id"], x["severity"], x["type"], x["topic"], x["summary"],
             "\n".join(f"{v['value']}: {', '.join(v['where'])}" for v in x.get("values", []))] for x in D.get("conflicts", [])]
    r = _rows(cf, 5, rows, wrap_cols=(5, 6))
    _review_cols(cf, 5, r - 1, 7)
    for i, x in enumerate(D.get("conflicts", [])):
        cf.cell(row=5 + i, column=2).fill = SEV_FILL[x["severity"]]
    cf.column_dimensions["G"].width, cf.column_dimensions["H"].width, cf.column_dimensions["I"].width = 14, 40, 13
    cf.freeze_panes = "D5"

    gp = wb.create_sheet("Scope Gaps")
    _title(gp, "SCOPE GAP ANALYSIS", "What the documents require compared with what the estimate prices")
    _head(gp, 4, ["ID", "Trade", "Item", "Severity", "Finding", "Evidence", "Action", "Allowance", "Carried"], [22, 24, 40, 9, 36, 60, 40, 12, 8])
    gaps = p.get("gaps") or []
    r = _rows(gp, 5, [[g["id"], g["trade"], g["item"], g["severity"], g["status"], "\n".join(f"{e['where']}: {e['text']}" for e in g["evidence"]),
                       g["action"], g["allowance"] or None, "Yes" if g["carry"] else ""] for g in gaps], wrap_cols=(3, 6, 7), fmt={8: MONEY})
    _review_cols(gp, 5, r - 1, 10)
    for i, g in enumerate(gaps):
        gp.cell(row=5 + i, column=4).fill = SEV_FILL[g["severity"]]
        gp.cell(row=5 + i, column=8).font = INPUT
    gp.freeze_panes = "D5"

    S = biditems.state(p)
    ba = wb.create_sheet("Allowances & Alternates")
    _title(ba, "ALLOWANCES AND ALTERNATES", "What the bid documents require every bidder to include or price separately")
    _head(ba, 4, ["ID", "Kind", "No.", "Description", "Type", "Stated $", "Unit", "Qty", "Carried / priced $", "Carried / in proposal", "Source", "Text"],
          [22, 10, 6, 44, 12, 12, 6, 9, 14, 10, 30, 70])
    rows = [[a["id"], "Allowance", a["no"], a["desc"] + "".join(f" (changed from {h['amount']:,.0f} by {h['by']})" for h in a["history"]),
             a["type"], a.get("amount"), a.get("unit") or "", a.get("qty"), a["carried_amount"] or None, "Yes" if a["carry"] else "",
             ", ".join(f"{x['section'] or x['where']} ({x['set']})" for x in a["sources"]), a["text"]] for a in S["allowances"]]
    rows += [[a["id"], "Alternate", a["no"], a["desc"] + (f" | Base bid: {a['base']}" if a.get("base") else "") + (f" | Alternate: {a['alt']}" if a.get("alt") else ""),
              a["type"], a.get("amount"), "", None, a.get("price"), "Yes" if a["include"] else "",
              ", ".join(f"{x['section'] or x['where']} ({x['set']})" for x in a["sources"]), a["text"]] for a in S["alternates"]]
    _rows(ba, 5, rows, wrap_cols=(4, 11, 12), fmt={6: MONEY, 9: MONEY})
    ba.freeze_panes = "D5"

    sr = wb.create_sheet("Spec Requirements")
    _title(sr, "SPECIFICATION REQUIREMENTS", "Requirements extracted from each section: products, execution, testing, submittals")
    _head(sr, 4, ["Section", "Title", "Part", "Article", "Kind", "Requirement"], [11, 30, 6, 24, 11, 110])
    rows = [[x["section"], x["title"], r_["part"], r_["article"], r_["kind"], r_["text"]] for x in D.get("specs", []) for r_ in x["requirements"]]
    r = _rows(sr, 5, rows, wrap_cols=(6,))
    sr.freeze_panes, sr.auto_filter.ref = "C5", f"A4:F{max(5, r - 1)}"

    sb = wb.create_sheet("Spec Submittals")
    _title(sb, "SUBMITTAL REGISTER FROM THE SPECIFICATIONS", "One row per submittal the specifications ask for; dates and status are for you to fill in")
    _head(sb, 4, ["Section", "Title", "SD", "Type", "Submittal", "Approval", "Standards cited", "Submit by", "Status"],
          [11, 30, 7, 22, 60, 16, 40, 12, 14])
    first = set()
    rows = []
    for x in ufgs.register_rows(D.get("specs", [])):
        sec = next((s_ for s_ in D.get("specs", []) if s_["section"] == x["section"]), {})
        std = ", ".join(sec.get("standards", [])[:6]) if x["section"] not in first else ""
        first.add(x["section"])
        rows.append([x["section"], x["title"], x["sd"], x["type"], x["item"], x["approval"], std, None, None])
    r = _rows(sb, 5, rows, wrap_cols=(5, 7))
    dv = DataValidation(type="list", formula1='"Not submitted,Submitted,Approved,Approved as noted,Revise and resubmit,Rejected"', allow_blank=True)
    sb.add_data_validation(dv)
    if r > 5:
        dv.add(f"I5:I{r - 1}")
    for rr in range(5, r):
        sb.cell(row=rr, column=8).number_format = "yyyy-mm-dd"
        sb.cell(row=rr, column=8).font = sb.cell(row=rr, column=9).font = INPUT

    _divisions_sheet(wb, p)
    _questions_sheet(wb, p)
    _page_text_sheet(wb, p, D)
    return _bytes(wb, p)

def _clean(t, n=32000):
    """Text an Excel cell can hold: no control characters, at most n characters."""
    t = ILLEGAL_CHARACTERS_RE.sub("", str(t or ""))
    return t if len(t) <= n else t[: n - 40] + "\n[... cut here: the page continues in Bidline]"

PRIORITY = {"high": "High", "medium": "Medium", "low": "Low"}

def _review_log(wb, p, D):
    """One list of every open item: findings between documents, unreadable pages, scope gaps and unanswered questions."""
    lg = wb.create_sheet("Review Log")
    _title(lg, "REVIEW LOG", "Every open item from the document review in one list; record the disposition and status as you work it")
    _head(lg, 4, ["ID", "Kind", "Priority", "Source / trade", "Page or sheet", "Issue / question", "Disposition", "Status", "Owner"],
          [8, 15, 9, 22, 26, 80, 40, 13, 14])
    rows = []
    for x in D.get("conflicts", []):
        where = [w for v in x.get("values", []) for w in v.get("where", [])]
        rows.append([x["id"], x["type"], PRIORITY.get(x["severity"], x["severity"]), "Document review", ", ".join(dict.fromkeys(where))[:200],
                     f"{x['topic']}: {x['summary']}"])
    for g in p.get("gaps") or []:
        if g.get("resolved"):
            continue
        rows.append([g["id"], "scope gap", PRIORITY.get(g["severity"], g["severity"]), g["trade"],
                     ", ".join(e["where"] for e in g.get("evidence", [])[:3]), f"{g['item']}: {g['status']}. {g.get('action', '')}".strip()])
    for q in p.get("qa") or []:
        if q.get("found") and not q.get("follow_up"):
            continue
        rows.append([q["id"], "open question", "Medium", "Questions asked", ", ".join(c["label"] for c in q.get("cites", [])[:3]),
                     (q.get("follow_up") or q["q"]) + ("  (RFI drafted)" if q.get("rfi") else "")])
    if not rows:
        rows.append(["-", "review", "Low", "", "", "Nothing open. Check the register's sheet numbers, titles and issues against the transmittal."])
    r = _rows(lg, 5, [[_clean(v, 2000) if isinstance(v, str) else v for v in row] + ["", "Open", ""] for row in rows], wrap_cols=(5, 6, 7))
    dv = DataValidation(type="list", formula1='"Open,Answered,RFI sent,Priced,Excluded,Closed"', allow_blank=True)
    lg.add_data_validation(dv)
    dv.add(f"H5:H{max(5, r - 1)}")
    for rr in range(5, r):
        for col in (7, 8, 9):
            lg.cell(row=rr, column=col).font = INPUT
        pr = lg.cell(row=rr, column=3)
        pr.fill = SEV_FILL.get(str(pr.value).lower(), SEV_FILL["low"])
    lg.freeze_panes, lg.auto_filter.ref = "C5", f"A4:I{max(5, r - 1)}"

def _divisions_sheet(wb, p):
    dv = wb.create_sheet("By Division")
    _title(dv, "DOCUMENTS BY CSI DIVISION", "Specification sections, drawings by discipline, scope-sheet trades and open findings for each division")
    rows = docqa.divisions(p)
    est = any(x["estimate"] for x in rows)
    _head(dv, 4, ["Division", "Name", "Specification sections", "Drawings", "Scope-sheet trades", "Findings"] + (["Estimate"] if est else []),
          [9, 30, 60, 50, 30, 9] + ([15] if est else []))
    out = []
    for x in rows:
        out.append([x["div"], x["name"], "\n".join(f"{s['section']} {s['title']}" for s in x["specs"]),
                    ", ".join(filter(None, (s["sheet_no"] for s in x["sheets"])))[:2000], ", ".join(t["name"] for t in x["trades"]),
                    x["findings"] or None] + ([x["estimate"]] if est else []))
    _rows(dv, 5, out, wrap_cols=(3, 4, 5), fmt={7: MONEY} if est else None)
    dv.freeze_panes = "C5"

def _questions_sheet(wb, p):
    qs = wb.create_sheet("Questions")
    _title(qs, "QUESTIONS ASKED OF THE DOCUMENTS", "Each answer is cited to the pages it came from; check the pages before relying on an answer")
    _head(qs, 4, ["ID", "Asked", "Question", "Answer", "How answered", "Confidence", "Cited pages", "Follow-up / RFI"], [7, 16, 40, 80, 14, 10, 50, 40])
    rows = []
    for q in p.get("qa") or []:
        ans = q.get("answer") or ""
        if q.get("method") != "ai" and q.get("bullets"):
            ans = (ans + "\n" if ans else "") + "\n".join(f"- {b['text']} [{', '.join(map(str, b['cite']))}]" for b in q["bullets"])
        lib = q.get("library") or {}
        if lib.get("abbr") or lib.get("notes"):        # general practice, kept apart from what the documents say
            ans += "\n\nFrom Bidline's library (general practice; the documents govern):"
            ans += "".join(f"\n- {a['abbr']}: {'; '.join(a['meanings'])}" for a in lib.get("abbr") or [])
            ans += "".join(f"\n- [{x['n']}] {x['text']} ({x['id']}" + (f"; {x['sources'][0]['name']}, {x['sources'][0]['where']}" if x.get("sources") else "") + ")" for x in lib.get("notes") or [])
        cites = "\n".join(f"[{c['n']}] {c['label']} ({c['where']}{', ' + c['set'] if c.get('set') and c['set'] != 'Bid set' else ''})" for c in q.get("cites", []))
        rows.append([q["id"], q.get("at", ""), _clean(q["q"], 500), _clean(ans, 6000),
                     "local AI, from the cited pages" if q.get("method") == "ai" else "from the pages' own words",
                     q.get("confidence", ""), _clean(cites, 3000), _clean((q.get("follow_up") or "") + ("  (RFI drafted)" if q.get("rfi") else ""), 1000)])
    if not rows:
        rows.append(["", "", "No questions asked yet. Ask them on the Documents page (Ask).", "", "", "", "", ""])
    _rows(qs, 5, rows, wrap_cols=(3, 4, 7, 8))
    qs.freeze_panes = "D5"

def _page_text_sheet(wb, p, D):
    pt = wb.create_sheet("Page Text")
    _title(pt, "TEXT OF EVERY PAGE", "As read from the PDF's text layer, or by OCR for scans; search it with Find, check figures against the page")
    _head(pt, 4, ["File", "Page", "Sheet / doc no.", "Title", "Issue", "Text from", "Words", "Text"], [30, 6, 13, 34, 12, 9, 8, 110])
    pid = p["id"]
    r = 5
    for x in D.get("register", []):
        text = docintel.page_text(pid, x["sid"])
        _rows(pt, r, [[x["file"], x["page"], x["sheet_no"] or ", ".join(x["sections"]), _clean(x["title"], 300), x["set"],
                       x["text_method"].upper(), x["words"], _clean(text)]], wrap_cols=(8,))
        pt.row_dimensions[r].height = 96
        r += 1
    pt.freeze_panes, pt.auto_filter.ref = "D5", f"A4:H{max(5, r - 1)}"

# ---------------------------------------------------------------- trade scope sheets
def scope_sheets(p):
    S = (p.get("scope") or {}).get("trades", [])
    gaps = p.get("gaps") or []
    wb = Workbook()
    ix = wb.active
    ix.title = "Index"
    _title(ix, "TRADE SCOPE SHEETS", _sub(p))
    _head(ix, 4, ["Trade", "Spec sections", "Sheets", "Drawing notes", "Quantities", "Open gaps", "Tab"], [40, 12, 9, 13, 11, 10, 30])
    used = {"index"}
    r = 5
    for t in S:
        name = _sheet_name(t["name"], used)
        n_g = sum(1 for g in gaps if g["trade"] == t["name"] and not g["resolved"])
        _rows(ix, r, [[t["name"], len(t["specs"]), len(t["sheets"]), len(t["notes"]), len(t["quantities"]), n_g, name]])
        ix.cell(row=r, column=7).hyperlink = f"#'{name}'!A1"
        ix.cell(row=r, column=7).font = Font(color="1D5C99", underline="single")
        r += 1
        ws = wb.create_sheet(name)
        ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 26, 100
        ws.column_dimensions["C"].width, ws.column_dimensions["D"].width = 14, 10
        _title(ws, f"SCOPE OF WORK - {t['name'].upper()}", _sub(p) + f" · CSI {', '.join(t['csi'])}")
        rr = 4
        def block(title, lines, cols=None):
            nonlocal rr
            if not lines:
                return
            c = ws.cell(row=rr, column=1, value=title)
            c.font, c.fill = WHITE, HEAD
            for j in range(2, 5):
                ws.cell(row=rr, column=j).fill = HEAD
            rr += 1
            for ln in lines:
                if isinstance(ln, (list, tuple)):
                    for j, v in enumerate(ln, 1):
                        cell = ws.cell(row=rr, column=j, value=v)
                        cell.alignment = WRAP
                        if j == 3 and isinstance(v, (int, float)):
                            cell.number_format = QTY
                else:
                    ws.cell(row=rr, column=1, value="•")
                    ws.cell(row=rr, column=2, value=ln).alignment = WRAP
                rr += 1
            rr += 1
        ai = t.get("ai") or {}
        if ai.get("scope_narrative"):
            block("Scope narrative (local AI, check it)", [ai["scope_narrative"]])
        block("Specification sections", [[f"Section {x['section']}", x["title"], None, None] for x in t["specs"]])
        block("Drawings showing this work", [[x["sheet_no"], x["title"], x["mentions"], "mentions"] for x in t["sheets"]])
        block("Quantities in the estimate", [[x["source"] or x["method"], x["desc"], x["qty"], x["unit"]] for x in t["quantities"]])
        block("Included", t["inclusions"] + (ai.get("include") or []))
        block("Excluded and clarifications", t["exclusions"] + (ai.get("exclude") or []))
        block("Products (from the specifications)", t["requirements"]["product"])
        block("Execution (from the specifications)", t["requirements"]["execution"])
        block("Testing and inspection", t["requirements"]["testing"])
        block("Submittals", t["submittals"])
        block("Standards cited", [", ".join(t["standards"])] if t["standards"] else [])
        block("Drawing notes", [[x["where"], x["text"], None, None] for x in t["notes"]])
        open_g = [[g["severity"], f"{g['item']}: {g['status']}. {g['action']}", None, None] for g in gaps if g["trade"] == t["name"] and not g["resolved"]]
        block("Open items before buyout", open_g + [[ "question", q, None, None] for q in (ai.get("questions") or [])])
        ws.freeze_panes = "A4"
    if not S:
        ix["A5"] = "No trade scope found yet: read the documents first."
    return _bytes(wb, p)

# ---------------------------------------------------------------- estimate
def estimate(p):
    import engine
    A = engine.assemblies()
    info, T, F = p["info"], p.get("totals") or {}, p.get("forecast") or {}
    wb = Workbook()
    sm = wb.active
    sm.title = "Summary"
    dt_ = wb.create_sheet("Detail")
    _title(dt_, "ESTIMATE DETAIL", _sub(p) + " · every line traced to the sheet, page and file it came from")
    _head(dt_, 4, ["Div", "CSI", "Code", "Description", "Qty", "Unit", "Mat $/Unit", "Lab $/Unit", "Material", "Labor", "Total",
                   "Method", "Confidence", "Sheets", "File · page · issue", "Basis", "Measurements", "Subcontractors' markup is on"],
          [5, 10, 13, 46, 11, 6, 11, 11, 13, 13, 14, 9, 10, 14, 40, 60, 22, 16])
    r = 5
    for it in sorted(p.get("takeoff") or [], key=lambda x: ((A.get(x["code"]) or {}).get("csi", "99"), x["code"])):
        csi = (A.get(it["code"]) or {}).get("csi", "")
        div = csi[:2] if csi else "99"
        tr = it.get("trace") or []
        vals = [div, csi, it["code"], it["desc"], float(it["qty"]), it["unit"], float(it.get("mat_unit") or 0), float(it.get("lab_unit") or 0)]
        for j, v in enumerate(vals, 1):
            dt_.cell(row=r, column=j, value=v)
        dt_[f"I{r}"], dt_[f"J{r}"], dt_[f"K{r}"] = f"=E{r}*G{r}", f"=E{r}*H{r}", f"=I{r}+J{r}"
        dt_[f"L{r}"], dt_[f"M{r}"] = it["method"], it["confidence"]
        dt_[f"N{r}"] = ", ".join(dict.fromkeys(t["sheet_no"] for t in tr))
        dt_[f"O{r}"] = "; ".join(dict.fromkeys(f"{t['file']} p.{t['page']} ({t['set']})" for t in tr))
        dt_[f"P{r}"] = it.get("basis", "") + (f" · {it['problem']}" if it.get("problem") else "")
        dt_[f"Q{r}"] = ", ".join(t["mid"] for t in tr if t.get("mid"))
        sub_m, sub_l = it.get("subbed") or (0, 0)       # 1 where the side is BidLine's price of subcontracted work
        dt_[f"R{r}"] = f"={sub_m}*I{r}*(1+{float(info.get('markup_tax') or 0) / 100})+{sub_l}*J{r}"
        dt_[f"R{r}"].number_format = MONEY
        dt_[f"E{r}"].number_format = QTY
        for col in "GH":
            dt_[f"{col}{r}"].number_format = UNIT
            dt_[f"{col}{r}"].font = INPUT
        dt_[f"E{r}"].font = INPUT
        for col in "IJK":
            dt_[f"{col}{r}"].number_format = MONEY
        if it["confidence"] == "low" or it["code"] == "OTHER":
            for col in "ABCDEF":
                dt_[f"{col}{r}"].fill = LOW
        r += 1
    last = r - 1
    dt_.freeze_panes, dt_.auto_filter.ref = "E5", f"A4:R{max(5, last)}"
    rng = lambda col: f"Detail!${col}$5:${col}${max(5, last)}"

    _title(sm, "ESTIMATE SUMMARY BY CSI DIVISION", _sub(p))
    sm.column_dimensions["A"].width, sm.column_dimensions["B"].width = 8, 38
    for col in "CDE":
        sm.column_dimensions[col].width = 16
    _head(sm, 4, ["Div", "Division", "Material", "Labor", "Total"])
    divs = sorted({((A.get(it["code"]) or {}).get("csi") or "99")[:2] for it in p.get("takeoff") or []})
    r = 5
    for d in divs:
        sm[f"A{r}"], sm[f"B{r}"] = d, DIVISIONS.get(d, f"Division {d}")
        sm[f"C{r}"] = f'=SUMIFS({rng("I")},{rng("A")},A{r})' if last >= 5 else 0
        sm[f"D{r}"] = f'=SUMIFS({rng("J")},{rng("A")},A{r})' if last >= 5 else 0
        sm[f"E{r}"] = f"=C{r}+D{r}"
        for col in "CDE":
            sm[f"{col}{r}"].number_format = MONEY
        r += 1
    d0, d1 = 5, r - 1
    sm[f"B{r}"] = "Direct cost"
    sm[f"B{r}"].font = Font(bold=True)
    for col in "CDE":
        sm[f"{col}{r}"] = f"=SUM({col}{d0}:{col}{d1})" if d1 >= d0 else 0
        sm[f"{col}{r}"].number_format = MONEY
        sm[f"{col}{r}"].font = Font(bold=True)
    direct = r
    r += 2
    sm[f"B{r}"], sm[f"D{r}"] = "Markups (edit the blue rates)", "Rate"
    sm[f"B{r}"].font = Font(bold=True, color=INK)
    r += 1
    marks = [("Sales tax on material", info.get("markup_tax") or 0), ("Subcontractors' overhead and profit", T.get("sub_pct") or 0), ("Contingency", info.get("markup_cont") or 0),
             ("Overhead and profit", info.get("markup_ohp") or 0)]
    rows_m = []
    for lab, rate in marks:
        sm[f"B{r}"] = lab
        sm[f"D{r}"] = float(rate) / 100
        sm[f"D{r}"].number_format, sm[f"D{r}"].font = "0.00%", INPUT
        rows_m.append(r)
        r += 1
    t_, s_, c_, o_ = rows_m
    sm[f"E{s_}"] = f"=SUM({rng('R')})*D{s_}" if last >= 5 else 0
    sm[f"E{t_}"] = f"=C{direct}*D{t_}"
    sm[f"E{c_}"] = f"=(E{direct}+E{t_}+E{s_})*D{c_}"
    sm[f"E{o_}"] = f"=(E{direct}+E{t_}+E{s_}+E{c_})*D{o_}"
    for rr in rows_m:
        sm[f"E{rr}"].number_format = MONEY
    sm[f"B{r}"] = "TOTAL - BIDLINE TAKEOFF ESTIMATE"
    sm[f"E{r}"] = f"=E{direct}+SUM(E{t_}:E{o_})"
    sm[f"B{r}"].font = sm[f"E{r}"].font = Font(bold=True, size=12)
    sm[f"E{r}"].number_format = MONEY
    tot = r
    r += 2
    if F:
        sm[f"B{r}"] = "Forecast (see the Forecast tab)"
        sm[f"B{r}"].font = Font(bold=True, color=INK)
        r += 1
        for lab, key in (("Wall estimator bid", "estimator_bid"), ("Baseline used", "baseline"), ("Forecast at completion", "fac"),
                         ("Risk-adjusted forecast", "risk_adjusted")):
            sm[f"B{r}"], sm[f"E{r}"] = lab, F.get(key) or 0
            sm[f"E{r}"].number_format = MONEY
            r += 1
    sm.freeze_panes = "A5"

    ms = wb.create_sheet("Measurements")
    _title(ms, "VISUAL TAKEOFF MEASUREMENTS", "Lengths, areas and counts drawn on the sheets; points are stored in PDF points of the original page")
    _head(ms, 4, ["ID", "Sheet", "File", "Page", "Issue", "Kind", "Code", "Label", "Measured", "Unit", "Conversion", "Multiplier", "Quantity", "Unit", "Points", "Note"],
          [10, 10, 34, 6, 12, 8, 13, 22, 11, 6, 12, 10, 11, 6, 7, 40])
    sh = {s["id"]: s for s in p.get("sheets", [])}
    r = 5
    for m in p.get("measures") or []:
        s = sh.get(m["sid"], {})
        vals = [m["id"], s.get("sheet_no") or m["sid"], s.get("file", ""), s.get("page"), s.get("set", ""), m["kind"], m["code"], m.get("label", ""),
                m.get("base"), m.get("base_unit"), m.get("conv", ""), m.get("mult"), None, m.get("unit"), len(m["points"]), m.get("problem", "")]
        for j, v in enumerate(vals, 1):
            ms.cell(row=r, column=j, value=v)
        ms[f"M{r}"] = f'=IF(OR(I{r}="",L{r}=""),0,I{r}*L{r})'
        for col in "IM":
            ms[f"{col}{r}"].number_format = QTY
        ms[f"L{r}"].number_format = "0.0000"
        r += 1

    fc = wb.create_sheet("Forecast")
    _title(fc, "FORECAST AT COMPLETION", "Baseline, then addendum changes, change orders, RFI impacts and carried scope allowances")
    fc.column_dimensions["A"].width, fc.column_dimensions["B"].width, fc.column_dimensions["C"].width = 14, 16, 60
    for col, w in zip("DEFGH", (14, 12, 10, 16, 40)):
        fc.column_dimensions[col].width = w
    fc["A4"], fc["G4"] = "Baseline", F.get("baseline") or 0
    fc["C4"] = f"Source: {F.get('baseline_source', '')} (wall estimator bid {F.get('estimator_bid', 0):,.0f}; Bidline takeoff {F.get('takeoff_total', 0):,.0f})"
    fc["G4"].number_format, fc["G4"].font = MONEY, INPUT
    _head_at(fc, 6, ["ID", "Source", "Description", "Reference", "Status", "Probability", "Amount", "Basis"])
    r = 7
    for i in F.get("items", []):
        for j, v in enumerate([i["id"], i["source"], i["desc"], i["ref"], i["status"], i["prob"], i["amount"], i["basis"]], 1):
            fc.cell(row=r, column=j, value=v)
        fc[f"F{r}"].number_format, fc[f"G{r}"].number_format = "0%", MONEY
        fc[f"F{r}"].font = fc[f"G{r}"].font = INPUT
        r += 1
    i0, i1 = 7, max(7, r - 1)
    r += 1
    lines = [("Approved changes", f'=SUMIFS(G{i0}:G{i1},E{i0}:E{i1},"approved")'),
             ("Addendum changes", f'=SUMIFS(G{i0}:G{i1},B{i0}:B{i1},"Addendum")'),
             ("Carried allowances", f'=SUMIFS(G{i0}:G{i1},E{i0}:E{i1},"allowance")'),
             ("Forecast at completion", None),
             ("Pending exposure (amount x probability)", f'=SUMPRODUCT((E{i0}:E{i1}<>"approved")*(E{i0}:E{i1}<>"allowance")*(B{i0}:B{i1}<>"Addendum")*F{i0}:F{i1}*G{i0}:G{i1})'),
             ("Risk-adjusted forecast", None)]
    rr = {}
    for lab, f in lines:
        fc[f"C{r}"] = lab
        rr[lab] = r
        if f:
            fc[f"G{r}"] = f
        r += 1
    fc[f"G{rr['Forecast at completion']}"] = f"=G4+G{rr['Approved changes']}+G{rr['Addendum changes']}+G{rr['Carried allowances']}"
    fc[f"G{rr['Risk-adjusted forecast']}"] = f"=G{rr['Forecast at completion']}+G{rr['Pending exposure (amount x probability)']}"
    for lab in rr:
        fc[f"G{rr[lab]}"].number_format = MONEY
    for lab in ("Forecast at completion", "Risk-adjusted forecast"):
        fc[f"C{rr[lab]}"].font = fc[f"G{rr[lab]}"].font = Font(bold=True)

    cw = wb.create_sheet("Cash Flow")
    _title(cw, "MONTHLY COST AND CASH FLOW", f"S-curve over {info.get('duration_weeks')} weeks from {info.get('start_date')}; billing less retainage, paid one month later")
    _head(cw, 4, ["Month", "Cost", "Billed", "Received", "Cumulative cost", "Cumulative billed", "Cumulative received", "Cash position"], [10, 14, 14, 14, 16, 16, 18, 15])
    r = 5
    for m in F.get("curve") or []:
        cw[f"A{r}"], cw[f"B{r}"], cw[f"C{r}"], cw[f"D{r}"] = m["month"], m["cost"], m["billed"], m["received"]
        prev = r - 1
        cw[f"E{r}"] = f"=B{r}" if r == 5 else f"=E{prev}+B{r}"
        cw[f"F{r}"] = f"=C{r}" if r == 5 else f"=F{prev}+C{r}"
        cw[f"G{r}"] = f"=D{r}" if r == 5 else f"=G{prev}+D{r}"
        cw[f"H{r}"] = f"=G{r}-E{r}"
        for col in "BCDEFGH":
            cw[f"{col}{r}"].number_format = MONEY
        r += 1
    return _bytes(wb, p)

def _head_at(ws, row, labels):
    for i, l in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=l)
        c.font, c.fill = WHITE, HEAD
