"""The client package: what an estimator hands over after pricing a set of plans.

  workbook(p)   Estimate.xlsx: summary by division, priced takeoff, material list, structural quantities, scope, drawings
  report(p)     the same estimate as a PDF to read and print
  package(p)    one zip with both, and the marked plans (planmarks.py)
  checks(p)     what to look at before it goes out; shown on the page, never put in the files

Unlike the working exports (export.py, docexport.py), nothing here carries BidLine's own notes: no confidence marks, no
price-model remarks, no lead-time risk, no RFIs or bids from others.

Two sources of price. A project priced in its own model (walls, data center, framing) shows the model's total and sections,
and the takeoff goes along as quantities. A contractor or store project uses the takeoff when it has prices, because those
models open on a sample portfolio whose price is not this job's until someone picks the project. The page lets you choose.

Lines carry BidLine's own line codes and names (assemblies.json: line, group, parent, variation). With "detail" on, the
takeoff is laid out like a cost book: code, description, crew, daily output, labor-hours, unit, then material, labor,
equipment, bare total and total with overhead and profit per unit, and the summary runs general requirements, sales tax,
overhead and profit, contingency, bond and location, each a rate that can be changed in the workbook.
"""
import datetime as dt
import io
import re
import zipfile

import billing
import finish
import surety
import planmarks
import store
import structqty
import submarkup
import windowsin

class F(str):
    """A formula this module wrote; any other text that starts with = stays text."""


OPTIONS = {"prices": True, "split": True, "markups": "lines", "basis": "auto", "structural": True, "materials": True, "plans": True, "drawings": True, "detail": True}


def options(p, upd=None):
    o = {**OPTIONS, **(p.get("client_pack") or {})}
    for k, v in (upd or {}).items():
        if k in ("prices", "split", "structural", "materials", "plans", "drawings", "detail"):
            o[k] = bool(v)
        elif k == "markups" and v in ("lines", "spread"):
            o[k] = v
        elif k == "basis" and v in ("auto", "takeoff", "model"):
            o[k] = v
    if upd:
        p["client_pack"] = {k: o[k] for k in OPTIONS}
    return o


def _div(csi):
    d = str(csi or "")[:2]
    return d if d.isdigit() else "99"


def _merged(rows):
    """Lines of the same item at the same price as one line: a building model sends a line for each of its door types."""
    out = {}
    for x in rows:
        k = (x["desc"], x["unit"], x["mat"], x["lab"])
        if k not in out:
            out[k] = {**x}
        else:
            y = out[k]
            y["qty"] += x["qty"]
            y["sheets"] = ", ".join(dict.fromkeys(s for s in f"{y['sheets']}, {x['sheets']}".split(", ") if s))
    return list(out.values())


def _div_name(d):
    from docexport import DIVISIONS
    more = {"11": "Equipment", "12": "Furnishings", "13": "Special Construction", "14": "Conveying Equipment", "25": "Integrated Automation",
            "34": "Transportation", "35": "Waterway and Marine Construction"}
    return DIVISIONS.get(d) or more.get(d) or f"Division {d}"


def stack(mat, lab, marks, base=0.0):
    """Markups in the order they are added: (label, rate, "material", "sub" or "all"). "all" is on everything above it, "sub"
    on base: BidLine's price of the subcontracted work with the tax on its material (submarkup.py)."""
    out, run = [], mat + lab
    for label, rate, on in marks:
        v = (mat if on == "material" else base if on == "sub" else run) * rate
        run += v
        out.append({"label": label, "rate": rate, "on": on, "amount": v})
    return out


def detailed(d):
    """Whether these files show the crew, output and equipment columns: only where every price is shown bare."""
    o = d["o"]
    return bool(o.get("detail") and o["prices"] and o["split"] and o["markups"] == "lines" and d["basis"] == "takeoff" and d["rows"])


SUMMARY = (("General requirements", r"general (req|cond)"), ("Sales tax on material", r"\btax\b"), ("Overhead and profit", r"overhead|profit|o&p"), ("Contingency", r"contingen"),
           ("Bond", r"\bbond"), ("Location adjustment", r"location"))


def cost_book_order(marks):
    """The markups in cost-book order, with a 0% line for each kind that is not used. Rates multiply, so the total is the same."""
    left, out = list(marks), []
    for label, rx in SUMMARY:
        got = [m for m in left if m[1] is not None and re.search(rx, m[0], re.I)]
        out += got or [(label, 0.0, "material" if "tax" in label else "all")]
        left = [m for m in left if m not in got]
    return out + left


def names(a, desc):
    """The code and name of a line. A description someone typed over stays as typed, with no parent."""
    own = str(desc or "") != str(a.get("desc") or "")
    par, var = ("", "") if own else (a.get("parent") or "", a.get("variation") or "")
    if a.get("group") in ("Interior painting", "High-performance coatings") and "aint" not in par and par:      # "Door and frame" alone, among the finishes, reads as a door
        par = f"Paint on {par[0].lower()}{par[1:]}"
    par, var = billing.client_words(par), billing.client_words(var)
    return {"line": a.get("line") or a.get("csi") or "", "group": a.get("group") or "", "parent": par, "variation": var,
            "desc": f"{par}, {var}" if par and var else par or billing.client_words(desc)}


def crew_text(code):
    """IRS4-OPC1 in words: Structural ironworkers: 4, Crane operators: 1."""
    import labor
    crafts = labor.data()["crafts"]
    out = []
    for x in str(code or "").split("-"):
        m = re.fullmatch(r"([A-Z]{3})(\d+(?:\.\d+)?)", x)
        if m:
            out.append(f"{(crafts.get(m.group(1)) or {}).get('name') or m.group(1)}: {m.group(2)}")
    return ", ".join(out)


def from_lines(p, rows, marks=(), total=None, **over):
    """The same files for a list of priced lines that is not the whole project, such as one trade's bid. Pass what this
    returns to workbook(p, d) and report(p, d).
      rows    [{"csi", "desc", "qty", "unit", "mat", "lab", "sheets"}], mat and lab in $ per unit; lab includes equipment.
              Also, when known: "eq" (the equipment part of lab), "line", "group", "parent", "variation", "crew", "output", "hours"
      marks   [(label, rate, "material" or "all")], in the order they are added
      total   a price that differs from the sum; the difference shows as its own line
      over    scope, inclusions, exclusions, clarifications (lists), alternates, allowances ([{"desc", "amount"}]), company, client, title, o (options)"""
    o = {**OPTIONS, "structural": False, "materials": False, **(over.pop("o", None) or {})}
    d = data({**p, "takeoff": [], "bom": [], "ve": []}, {**o, "basis": "takeoff"})
    rows = [{"csi": "", "sheets": "", **x, "qty": float(x["qty"]), "mat": round(float(x.get("mat") or 0), 2), "lab": round(float(x.get("lab") or 0), 2), "div": _div(x.get("csi"))} for x in rows if float(x.get("qty") or 0)]
    rows.sort(key=lambda r: (r["div"], r.get("line") or r["csi"], r["desc"]))
    mat, lab = sum(x["qty"] * x["mat"] for x in rows), sum(x["qty"] * x["lab"] for x in rows)
    if detailed({"o": o, "basis": "takeoff", "rows": rows}):
        marks = cost_book_order(marks)
    marks = stack(mat, lab, marks)
    made = mat + lab + sum(m["amount"] for m in marks)
    if total is not None and abs(total - made) >= 0.5:
        marks.append({"label": "Adjustment to the bid price", "rate": None, "on": "", "amount": total - made})
        made = total
    d.update(rows=rows, mat=mat, lab=lab, marks=marks, total=made, per_sf=0, gsf=0, struct=None, allowances=[], alternates=[], inclusions=[], exclusions=[], sheets=[])
    d.update({k: v for k, v in over.items() if v is not None})
    return d


def data(p, o=None):
    """Everything both files show, worked out once so they cannot disagree."""
    import engine
    o = o or options(p)
    A, info = engine.assemblies(), p["info"]
    B = billing.estimate_basis(p)
    D = billing.proposal_defaults(p)
    own_model = B["build"] in ("geo", "datacenter", "gc", "framing", "store") or bool(info.get("bid_trade"))
    basis = o["basis"]
    if basis == "auto":
        priced = float((p.get("totals") or {}).get("total") or 0) > 0 and not info.get("bid_trade")
        basis = "model" if own_model and B["total"] and not (B["build"] in ("gc", "store") and priced) else "takeoff"
    if basis == "model" and not own_model:
        basis = "takeoff"
    rate = lambda k: float(info.get(k) or 0) / 100
    tax, cont, ohp = rate("markup_tax"), rate("markup_cont"), rate("markup_ohp")
    spread = o["markups"] == "spread"
    km, kl = ((1 + tax) * (1 + cont) * (1 + ohp), (1 + cont) * (1 + ohp)) if spread else (1.0, 1.0)
    rows, spc, sub_base = [], float((p.get("totals") or {}).get("sub_pct") or 0) / 100, 0.0
    for it in p.get("takeoff") or []:
        q = float(it.get("qty") or 0)
        if not q:
            continue
        on = it.get("subbed") or [0, 0]
        sub_base += submarkup.base(it, tax)
        fm, fl = (1 + spc * on[0], 1 + spc * on[1]) if spread else (1.0, 1.0)
        a = A.get(it["code"]) or {}
        crew = {}
        if it.get("lab_hours"):       # priced from crew hours, not a typed price
            crew = {"crew": a.get("crew") or "", "hours": it["lab_hours"], "output": round(float(a.get("daily_output") or 0) * float(a.get("lab_hours") or 0) / it["lab_hours"], 2) or None}
        rows.append({"div": _div(a.get("csi")), "csi": a.get("csi") or "", **names(a, it["desc"]), **crew, "subbed": on, "eq": round(float(it.get("equip_unit") or 0) * kl * fl, 2), "qty": q, "unit": it["unit"],
                     "mat": round(submarkup.exact(it, "mat") * km * fm, 6), "lab": round(submarkup.exact(it, "lab") * kl * fl, 6),
                     "sheets": ", ".join(dict.fromkeys(t.get("sheet_no") or "" for t in it.get("trace") or [])).strip(", ")})
    rows.sort(key=lambda r: (r["div"], r.get("line") or r["csi"], r["desc"]))
    mat = sum(r["qty"] * r["mat"] for r in rows)
    lab = sum(r["qty"] * r["lab"] for r in rows)
    marks = [("Sales tax on material", tax, "material")] + ([("Subcontractors' overhead and profit", spc, "sub")] if spc and sub_base else []) + [("Contingency", cont, "all"), ("Overhead and profit", ohp, "all")]
    if detailed({"o": o, "basis": basis, "rows": rows}):
        marks = cost_book_order(marks)
    marks = [] if spread else stack(mat, lab, marks, sub_base)
    total = B["total"] if basis == "model" else mat + lab + sum(m["amount"] for m in marks)
    gsf = float(info.get("gsf") or 0)
    use = {t.get("sid") for it in p.get("takeoff") or [] for t in it.get("trace") or []}
    seen = {m["sheet"] for m in (p.get("structural") or {}).get("members") or [] if m.get("ok") and m.get("sheet")}
    sheets = [{"no": s.get("sheet_no") or "", "title": s.get("title") or "", "scale": s.get("scale") or "", "set": s.get("set") or "", "file": s["file"], "page": s["page"], "used": s["id"] in use or (s.get("sheet_no") or s["id"]) in seen}
              for s in p.get("sheets") or [] if s.get("kind") == "drawing" and not s.get("superseded_by")]
    L = lambda k: [x for x in billing._lines_text(D[k]) if str(x).strip()]
    clar = L("clarifications")
    typed = (billing.billing(p)["proposal"].get("scope") or "").strip()
    where = info.get("location") or ""
    modeled, drew = any(t.get("bim") for t in p.get("takeoff") or []), bool(sheets)
    scope = D["scope"] if typed or basis == "model" else f"The work itemized in the takeoff for {info.get('name') or 'the project'}{', ' + where if where else ''}, {'as shown on the drawings listed' if drew else 'as drawn in the building model' if modeled else 'by item'}."
    if basis == "takeoff" and o["prices"]:
        clar.append("Material and labor prices are the estimator's reference prices for the project's area, not supplier or subcontractor quotes.")
    guess = [t for t in p.get("takeoff") or [] if t.get("trade_form") == finish.FORM and float(t.get("qty") or 0)]
    if basis == "takeoff" and guess:
        clar.append(f"{len(guess)} quantities are allowances worked out from the building's floor area, outside walls and rooms, not measured item by item.")
    clar.append(("Other quantities" if basis == "takeoff" and guess else "Quantities") + f" are net{', measured from the ' * (drew or modeled)}{'drawings listed' * drew}{' and the ' * (drew and modeled)}{'building model' * modeled}; allow for waste when ordering unless the material list is used.")
    return {"o": o, "basis": basis, "rows": rows, "mat": mat, "lab": lab, "marks": marks, "total": total, "per_sf": total / gsf if gsf else 0, "gsf": gsf,
            "sections": B["lines"] if basis == "model" else [], "scope": scope, "inclusions": L("inclusions"), "exclusions": L("exclusions") + [f"{x}: by others" for x in finish.left_out(p)], "clarifications": clar,
            "allowances": D["allowances"] or [], "alternates": D["alternates"] or [], "sheets": sheets,
            "bom": p.get("bom") or [], "struct": structqty.totals(p) if (p.get("structural") or {}).get("members") else None,
            "ve": [v for v in p.get("ve") or [] if float(v.get("savings") or 0) > 0 and v.get("rule") != "SCHED" and v.get("accepted")],
            "client": billing.billing(p)["client"], "company": store.get_company(), "info": info}


def _has_struct(d):
    return d["o"]["structural"] and d["struct"] and (d["struct"]["totals"]["cy"] or d["struct"]["totals"]["steel_lb"])


# ---------------------------------------------------------------- before it goes out
def checks(p):
    """[(level, message)]: "fix" stops a good package, "look" is worth a look."""
    import engine
    d, A, out = data(p), engine.assemblies(), []
    co = d["company"]
    if not co.get("name"):
        out.append(("fix", "Enter your company name on Company profile: it heads every file."))
    if not d["client"].get("name"):
        out.append(("fix", "Enter who it is for on Proposals & billing, under Client."))
    if not d["rows"] and not d["sections"]:
        out += windowsin.checks(p) or [("fix", "There is nothing in the takeoff yet: read the drawings or add lines.")]
        return out
    many = lambda k, one, more: f"{k:,} {one if k == 1 else more}"
    if d["basis"] == "model" and store.build_of(d["info"].get("kind")) == "gc":
        other = str(((p.get("gc_state") or {}).get("summary") or {}).get("project") or "")
        if other and other.strip().lower() != str(d["info"].get("name") or "").strip().lower():
            out.append(("fix", f"The price is the contractor model's estimate for \"{other}\". Make sure that is this job, or choose the takeoff as the price."))
    if d["basis"] == "takeoff":
        out += windowsin.checks(p)
    lack = finish.missing(p) if d["basis"] == "takeoff" else []
    if lack:
        out.append(("fix", f"Nothing is priced for: {', '.join(x['name'] for x in lack)}. Add them on Finish the estimate, or mark them there as not in your price."))
    more = finish.unused(p) if d["basis"] == "takeoff" and not lack else None
    if more:
        out.append(("fix", f"The price has no supervision, permit or cleanup in it. Finish the estimate offers {more['lines']} more items, about ${more['amount']:,.0f} before overhead and profit: {', '.join(more['names'])} and others. Add them there, or mark them as not in your price."))
    sure = surety.judge(p) if d["basis"] == "takeoff" else None
    two = finish.twice(p) if d["basis"] == "takeoff" else None
    if two:
        out.append(("fix", f"{two['lines']} kinds of work are priced two times, about ${two['amount']:,.0f}: once from the building model and once from the plans or Finish the estimate. Take one of them out: \"Take out of the project\" on the model's Estimate tab, or untick the same lines on Finish the estimate."))
    if sure and sure["level"] == "unsure":
        out.append(("fix", ("BidLine is not sure of the walls it measured. " if sure["sheets"] else sure["says"] + " ") + " ".join(q["what"] for q in sure["why"] if q["bad"])))
    T = [t for t in p.get("takeoff") or [] if float(t.get("qty") or 0)]
    names = lambda L: "; ".join(t["desc"].split(" (")[0][:60] for t in L[:4]) + (f" and {len(L) - 4} more" if len(L) > 4 else "")
    bad = [t for t in T if t.get("problem")]
    if bad:
        out.append(("fix", f"{many(len(bad), 'takeoff line has', 'takeoff lines have')} a measuring problem: {names(bad)}."))
    zero = [t for t in T if not float(t.get("mat_unit") or 0) + float(t.get("lab_unit") or 0)]
    if zero and d["o"]["prices"] and d["basis"] == "takeoff":
        out.append(("fix", f"{many(len(zero), 'line has', 'lines have')} no price: {names(zero)}."))
    low = [t for t in T if t.get("confidence") == "low" and t not in bad]
    if low:
        out.append(("look", f"{many(len(low), 'quantity', 'quantities')} BidLine is not sure of: {names(low)}. Check on the sheets."))
    st = [t for t in T if (A.get(t["code"]) or {}).get("starter") and t.get("mat_own") is None and t.get("lab_own") is None and not t.get("price_override") and not t.get("wb_rates")]
    if st and d["o"]["prices"] and d["basis"] == "takeoff":
        out.append(("look", f"{many(len(st), 'line still uses', 'lines still use')} BidLine's starter prices, which are assumptions: {names(st)}. Type your own prices if you have them."))
    guess = [t for t in T if t.get("trade_form") == finish.FORM]
    if guess and d["basis"] == "takeoff":
        out.append(("look", f"{many(len(guess), 'line is a starting quantity', 'lines are starting quantities')} from Finish the estimate, worked out by rule and not measured. Check the large ones against the drawings."))
    gen = sum(x["amount"] for x in d["sections"] if re.fullmatch(r"General conditions", x["desc"], re.I))
    if d["basis"] == "model" and store.is_geo(d["info"].get("kind")) and gen > 0.3 * d["total"]:
        staffed = ("The staff is already sized to the job; the rest is site costs, such as the office, toilets, fencing and surveying. Lower what this job does not need on the General Conditions report."
                   if ((p.get("walls_state") or {}).get("staff") or {}).get("on")
                   else "This estimate carries the staff of a large job. On the wall estimate's Setup page, press Size the staff to the job.")
        out.append(("look", f"General conditions are {gen / d['total']:.0%} of the price (${gen:,.0f}). {staffed}"))
    noscale = [s for s in p.get("sheets") or [] if s.get("kind") == "drawing" and not s.get("superseded_by") and s.get("vector") and not s.get("ppf")]
    if noscale:
        out.append(("look", f"{many(len(noscale), 'drawing has', 'drawings have')} no scale, so nothing was measured on {'it' if len(noscale) == 1 else 'them'}: {', '.join(s.get('sheet_no') or s['id'] for s in noscale[:8])}."))
    if d["struct"]:
        if d["struct"]["unconfirmed"]:
            out.append(("fix", f"{many(d['struct']['unconfirmed'], 'structural member', 'structural members')} read from the drawings still waiting for you to confirm them. They are not counted yet."))
        if d["struct"]["incomplete"]:
            out.append(("fix", f"{many(d['struct']['incomplete'], 'structural member is', 'structural members are')} missing a size or a bar note."))
        t = d["struct"]["totals"]
        now = {x["code"]: float(x["qty"]) for x in p.get("takeoff") or [] if x.get("structural")}
        want = {c: round(t[k], 2) for c, k in structqty.LINES if t[k] > 0}
        if want and now != want:
            out.append(("look", "The structural quantities are not in the takeoff, or changed since they were added. Press Add to the takeoff."))
    dup = structqty.overlaps(p)
    if dup:
        out.append(("look", f"The takeoff also has {', '.join(dup)} from another source. Check that the same concrete or steel is not priced twice."))
    if d["basis"] == "takeoff" and not (float(d["info"].get("markup_ohp") or 0)) and d["o"]["prices"]:
        out.append(("look", "Overhead and profit is 0%."))
    import modelmarks
    import refmarks
    C = modelmarks.count(p) or {}
    bare = refmarks.unpriced(p, C["refs"]) if C.get("refs") else []
    if bare:
        out.append(("fix", f"{len(bare)} {'types' if len(bare) > 1 else 'type'} of objects in the opened building {'have' if len(bare) > 1 else 'has'} no price line and {'are' if len(bare) > 1 else 'is'} missing from the estimate: "
                    + "; ".join(bare[:5]) + (f"; and {len(bare) - 5} more" if len(bare) > 5 else "") + ". Choose a price line for each on the model's Estimate page, or leave it out there."))
    if C.get("changed"):
        out.append(("fix", "The building model has changed since its price was sent. Press Send to the project on its Estimate page again, so that the price, the drawings and the colored plans agree."))
    if not d["exclusions"]:
        out.append(("look", "No exclusions are listed, so the client is not told what is outside the price. " + ("Start from the list on this page, or write" if d["basis"] == "takeoff" and finish.usual_out(p) else "Write") + " them on Proposals & billing."))
    return out


# ---------------------------------------------------------------- the workbook
def workbook(p, d=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as col
    d = d or data(p)
    o, info, co, cl = d["o"], d["info"], d["company"], d["client"]
    INK, SOFT = "1B3A4B", "5E6B76"
    head, band = PatternFill("solid", fgColor=INK), PatternFill("solid", fgColor="E8EEF2")
    thin, wrap = Side(style="thin", color="C9D2D9"), Alignment(wrap_text=True, vertical="top")
    M0, MN, M2, Q = '"$"#,##0', '"$"#,##0;-"$"#,##0', '"$"#,##0.00', "#,##0.##"
    wb = Workbook()

    def sheet(title, name, widths, landscape=True):
        ws = wb.create_sheet(name)
        ws["A1"] = title
        text(ws["A2"], " · ".join(x for x in [info.get("name"), info.get("location")] if x))
        ws["A1"].font, ws["A2"].font = Font(bold=True, size=15, color=INK), Font(color=SOFT)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[col(i)].width = w
        ws.sheet_view.showGridLines = False
        ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape" if landscape else "portrait", 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.oddFooter.left.text, ws.oddFooter.right.text = (co.get("name") or "").replace("&", "&&"), "Page &P of &N"
        return ws

    def text(c, v):
        c.value = str(v) if isinstance(v, F) else v
        if isinstance(v, str) and not isinstance(v, F) and v.startswith("="):
            c.data_type = "s"       # typed text never turns into a formula
        return c

    def header(ws, r, labels, right=()):
        for i, x in enumerate(labels, 1):
            c = ws.cell(row=r, column=i, value=x)
            c.font, c.fill = Font(bold=True, color="FFFFFF"), head
            c.alignment = Alignment(horizontal="right" if i in right else "left", vertical="center", wrap_text=True, indent=1 if i > 1 and i not in right else 0)
        ws.row_dimensions[r].height = 28

    def put(ws, r, vals, fmts=None, bold=False, fill=None, top=False):
        for i, v in enumerate(vals, 1):
            c = text(ws.cell(row=r, column=i), v)
            if fmts and fmts.get(i):
                c.number_format = fmts[i]
            if bold:
                c.font = Font(bold=True)
            if fill:
                c.fill = fill
            c.border = Border(top=Side(style="thin", color=INK)) if top else Border(bottom=thin)
            c.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True, indent=1 if i > 1 else 0) if isinstance(v, str) and not isinstance(v, F) else Alignment(vertical="top")

    priced = o["prices"] and d["basis"] == "takeoff"
    full = detailed(d)
    has_sub = any(m["on"] == "sub" for m in d["marks"])      # then a last column holds what that markup goes on
    tax_r = next((m["rate"] for m in d["marks"] if m["on"] == "material"), 0.0)
    sm = sheet(d.get("title") or ("ESTIMATE" if o["prices"] else "QUANTITY TAKEOFF"), "Summary", [9, 46, 17, 17, 17, 18] if full else [9, 46, 17, 17, 18], landscape=False)
    wb.remove(wb["Sheet"])
    r = 4
    addr = ", ".join(x for x in [cl.get("street"), cl.get("city"), " ".join(x for x in [cl.get("state"), cl.get("zip")] if x)] if x)
    for k, v in [("Prepared by", ", ".join(x for x in [co.get("name"), co.get("phone"), co.get("email")] if x)), ("Prepared for", ", ".join(x for x in [cl.get("name"), addr] if x)),
                 ("Date", dt.date.today()), ("Gross area", d["gsf"] or None)]:
        if v:
            sm.cell(row=r, column=1, value=k).font = Font(bold=True, color=SOFT)
            c = text(sm.cell(row=r, column=2), v)
            c.alignment = Alignment(horizontal="left", wrap_text=True)
            if isinstance(v, dt.date):
                c.number_format = "mmmm d, yyyy"
            elif isinstance(v, float):
                c.number_format = '#,##0" SF"'
            r += 1
    sm.column_dimensions["A"].width = 14
    r += 1

    # the takeoff, priced or not
    if full:
        labels = ["Code", "Description", "Crew", "Daily output", "Labor-hours / unit", "Unit", "Material / unit", "Labor / unit", "Equipment / unit", "Bare total / unit", "Total incl O&P / unit",
                  "Quantity", "Material", "Labor", "Equipment", "Total", "Sheets"] + (["Subcontractors' markup is on"] if has_sub else [])
        tk = sheet("QUANTITY TAKEOFF AND ESTIMATE", "Takeoff", [17, 50, 14, 9, 10, 7, 11, 11, 11, 11, 12, 11, 13, 13, 13, 14, 20] + ([15] if has_sub else []))
        header(tk, 4, labels, right=(4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18))
        tk.row_dimensions[4].height = 42
        tk.freeze_panes, tk.print_title_rows = "C5", "4:4"
        fm = {4: "#,##0.##", 5: "0.000", 7: M2, 8: M2, 9: M2, 10: M2, 11: M2, 12: Q, 13: M0, 14: M0, 15: M0, 16: M0, 18: M0}
        n, subs = 5, {}
        pads = lambda *a: list(a) + [None] * (len(labels) - len(a))
        for dv in dict.fromkeys(x["div"] for x in d["rows"]):
            put(tk, n, pads(f"Division {dv}" if dv != "99" else "Other", _div_name(dv)), bold=True, fill=band)
            n += 1
            a, R, grp, par = n, [x for x in d["rows"] if x["div"] == dv], None, None
            shared = lambda x: x.get("parent") and x.get("variation") and sum(1 for y in R if y.get("group") == x.get("group") and y.get("parent") == x["parent"]) > 1
            for x in R:
                code = x.get("line") or x["csi"]
                g = (code.split("-")[0], x.get("group") or "")
                if g[1] and g != grp:
                    put(tk, n, pads(g[0], g[1]), bold=True)
                    n += 1
                if g != grp:
                    grp, par = g, None
                if shared(x):
                    if par != x["parent"]:
                        par = x["parent"]
                        if par != g[1]:
                            put(tk, n, pads(None, par))
                            n += 1
                else:
                    par = None
                eq = float(x.get("eq") or 0)
                put(tk, n, [code, x["variation"] if par else x["desc"], x.get("crew") or None, x.get("output") or None, x.get("hours") or None, x["unit"], x["mat"], round(x["lab"] - eq, 6), eq,
                            F(f"=SUM(G{n}:I{n})"), F(f"=G{n}*$J$3+(H{n}+I{n})*$K$3" + (f"+R{n}/L{n}*$R$3" if has_sub else "")), x["qty"], F(f"=L{n}*G{n}"), F(f"=L{n}*H{n}"), F(f"=L{n}*I{n}"), F(f"=SUM(M{n}:O{n})"), x["sheets"]]
                    + ([F(f"=L{n}*({x['subbed'][0]}*G{n}*(1+{tax_r})+{x['subbed'][1]}*(H{n}+I{n}))")] if has_sub else []), fm)
                if par:
                    tk.cell(row=n, column=2).alignment = Alignment(horizontal="left", vertical="top", wrap_text=True, indent=3)
                n += 1
            put(tk, n, pads(None, f"Division {dv} subtotal" if dv != "99" else "Other subtotal", *[None] * 10, *[F(f"=SUM({c}{a}:{c}{n - 1})") for c in "MNOP"], *([None, F(f"=SUM(R{a}:R{n - 1})")] if has_sub else [])), fm, bold=True, top=True)
            subs[dv] = n
            n += 2
    else:
        tk = sheet("QUANTITY TAKEOFF AND ESTIMATE" if priced else "QUANTITY TAKEOFF", "Takeoff",
                   [16, 52, 12, 7] + ([12, 12, 14, 14, 15] if priced and o["split"] else [13, 15] if priced else []) + [22])
        labels = ["Code", "Item", "Quantity", "Unit"] + (["Material / unit", "Labor / unit", "Material", "Labor", "Total"] if priced and o["split"] else ["Price / unit", "Total"] if priced else []) + ["Sheets"]
        header(tk, 4, labels, right=(3, 5, 6, 7, 8, 9) if priced else (3,))
        tk.freeze_panes, tk.print_title_rows = "C5", "4:4"
        n, subs = 5, {}
        for dv in dict.fromkeys(x["div"] for x in d["rows"]):
            put(tk, n, [f"Division {dv}" if dv != "99" else "Other", _div_name(dv)] + [None] * (len(labels) - 2), bold=True, fill=band)
            n += 1
            a = n
            for x in (x for x in d["rows"] if x["div"] == dv):
                base = [x.get("line") or x["csi"], x["desc"], x["qty"], x["unit"]]
                if priced and o["split"]:
                    put(tk, n, base + [x["mat"], x["lab"], F(f"=C{n}*E{n}"), F(f"=C{n}*F{n}"), F(f"=G{n}+H{n}"), x["sheets"]], {3: Q, 5: M2, 6: M2, 7: M0, 8: M0, 9: M0})
                elif priced:
                    put(tk, n, base + [round(x["mat"] + x["lab"], 6), F(f"=C{n}*E{n}"), x["sheets"]], {3: Q, 5: M2, 6: M0})
                else:
                    put(tk, n, base + [x["sheets"]], {3: Q})
                n += 1
            if priced:
                if o["split"]:
                    put(tk, n, [None, f"Division {dv} subtotal" if dv != "99" else "Other subtotal", None, None, None, None] + [F(f"=SUM({c}{a}:{c}{n - 1})") for c in "GHI"] + [None], {7: M0, 8: M0, 9: M0}, bold=True, top=True)
                else:
                    put(tk, n, [None, f"Division {dv} subtotal" if dv != "99" else "Other subtotal", None, None, None, F(f"=SUM(F{a}:F{n - 1})"), None], {6: M0}, bold=True, top=True)
                subs[dv] = n
                n += 2

    # the summary
    if d["basis"] == "model" and o["prices"]:
        header(sm, r, ["Code", "Section", "", "Share", "Amount"], right=(4, 5))
        a = r = r + 1
        end = a + len(d["sections"])
        for x in d["sections"]:
            put(sm, r, [x["code"], x["desc"], None, F(f"=E{r}/E${end}"), float(x["amount"])], {4: "0.0%", 5: M0})
            r += 1
        put(sm, r, [None, "TOTAL ESTIMATE", None, None, F(f"=SUM(E{a}:E{r - 1})") if r > a else d["total"]], {5: M0}, bold=True, top=True)
        tot = r
    elif priced:
        split = o["split"]
        header(sm, r, ["Division", "Description", "Material", "Labor", "Equipment", "Total"] if full else ["Division", "Description", "Material" if split else "", "Labor" if split else "", "Total"], right=(3, 4, 5, 6))
        a = r = r + 1
        E, pc = ("F", 5) if full else ("E", 4)      # the column of the totals, and the one of the rates before it
        P = col(pc)
        cells = lambda label, a, last, fm, code=None, **k: put(sm, r, [code, label] + a + [last], fm, **k)
        money = {3: M0, 4: M0, 5: M0, 6: M0}
        for dv, k in subs.items():
            parts = [F(f"=Takeoff!{c}{k}") for c in ("MNO" if full else "GH")] if split else [None, None]
            cells(_div_name(dv), parts, F(f"=Takeoff!{'P' if full else 'I' if split else 'F'}{k}"), money, dv if dv != "99" else "")
            r += 1
        S = lambda c: F(f"=SUM({c}{a}:{c}{r - 1})") if r > a else 0
        final = not d["marks"]
        cells("TOTAL ESTIMATE" if final else "Subtotal, bare costs" if full else "Subtotal", [S(c) if split else None for c in ("CDE" if full else "CD")], S(E), money, bold=True, top=True)
        sub = tot = r
        fac_s = ""               # and what a dollar of the subcontracted base adds, their markup and what goes on it
        fac_m = fac_l = "1"      # what a dollar of material, and of labor or equipment, comes to with every markup on it
        if d["marks"]:
            for m in d["marks"]:
                r += 1
                live = m["rate"] is not None and (split or m["on"] != "material")
                if m["on"] == "sub":
                    base = "+".join(f"Takeoff!R{k}" for k in subs.values()) if full else round(m["amount"] / m["rate"], 4)
                    cells(m["label"], [None] * (pc - 3) + [m["rate"]], F(f"=({base})*{P}{r}"), {pc: "0.0##%", pc + 1: MN})
                    fac_s = f"Summary!${P}${r}"
                    continue
                f = F(f"=C{sub}*{P}{r}") if m["on"] == "material" else F(f"=SUM({E}{sub}:{E}{r - 1})*{P}{r}")
                label = m["label"] + (" (prices are already set for the project's area)" if full and m["label"].startswith("Location") and not m["rate"] else "")
                cells(label, [None] * (pc - 3) + [m["rate"]], f if live else round(m["amount"], 2), {pc: "0.0##%", pc + 1: MN})
                if m["rate"] is not None:
                    at = f"Summary!${P}${r}"
                    fac_m = f"({fac_m}+{at})" if m["on"] == "material" else f"{fac_m}*(1+{at})"
                    fac_l = fac_l if m["on"] == "material" else f"{fac_l}*(1+{at})"
                    fac_s = f"{fac_s}*(1+{at})" if fac_s and m["on"] != "material" else fac_s
            r += 1
            cells("TOTAL ESTIMATE", [None] * (pc - 2), F(f"=SUM({E}{sub}:{E}{r - 1})"), {pc + 1: M0}, bold=True, top=True)
            tot = r
        if full:
            for c, v in ((9, "All markups"), (10, F("=" + fac_m)), (11, F("=" + fac_l))):
                text(tk.cell(row=3, column=c), v).font = Font(color=SOFT, italic=True, size=9)
                tk.cell(row=3, column=c).number_format = "0.0000"
            if has_sub:
                text(tk.cell(row=3, column=18), F("=" + fac_s)).font = Font(color=SOFT, italic=True, size=9)
                tk.cell(row=3, column=18).number_format = "0.0000"
            tk.cell(row=2, column=10, value="Material").font = tk.cell(row=2, column=11, value="Labor, equip.").font = Font(color=SOFT, italic=True, size=9)
    else:
        header(sm, r, ["Division", "Description", "Items", "", ""], right=(3,))
        for dv in dict.fromkeys(x["div"] for x in d["rows"]):
            r += 1
            put(sm, r, [dv if dv != "99" else "", _div_name(dv), sum(x["div"] == dv for x in d["rows"]), None, None])
        tot = 0
    if tot:
        for i in range(1, 7 if full else 6):
            sm.cell(row=tot, column=i).fill, sm.cell(row=tot, column=i).font = band, Font(bold=True, size=13, color=INK)
        if d["gsf"]:
            r += 1
            c = "F" if full else "E"
            put(sm, r, [None, "Cost per square foot of gross area"] + [None] * (3 if full else 2) + [F(f"={c}{tot}/{d['gsf']:g}")], {5: M2, 6: M2})
    r += 2

    def listing(ws, r, title, items):
        if items:
            ws.cell(row=r, column=1, value=title).font = Font(bold=True, size=12, color=INK)
            for x in items:
                r += 1
                ws.cell(row=r, column=1, value="•").alignment = Alignment(horizontal="right", vertical="top")
                ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
                text(ws.cell(row=r, column=2), str(x)).alignment = wrap
                ws.row_dimensions[r].height = 15 * (1 + len(str(x)) // 95)
            r += 2
        return r

    if _has_struct(d):
        s, T = d["struct"], d["struct"]["totals"]
        ws = sheet("STRUCTURAL QUANTITIES", "Structural", [12, 26, 8, 11, 11, 11, 11, 12, 12, 12, 12, 34])
        k = 4
        header(ws, k, ["", "Total", "", "Quantity", "Unit"], right=(4,))
        for lab, v, u in [("Concrete, net", T["cy"], "CY"), (f"Concrete to order, with {s['settings']['waste_pct']:g}% waste", T["order_cy"], "CY"), ("Formwork contact area", T["forms_sf"], "SF"),
                          ("Reinforcing steel", T["rebar_tons"], "TON"), ("Structural steel", T["steel_tons"], "TON")]:
            if v:
                k += 1
                put(ws, k, [None, lab, None, round(v, 2), u], {4: "#,##0.00"})
        k += 2
        header(ws, k, ["Mark", "Member", "Count", "Length (ft)", "Width (ft)", "Depth (ft)", "Height (ft)", "Concrete (CY)", "Forms (SF)", "Rebar (lb)", "Steel (lb)", "Bars or shape"], right=range(3, 12))
        a = k + 1
        for m in s["members"]:
            if not m["ok"]:
                continue
            q = m["q"]
            k += 1
            what = m["section"] if m["type"] == "steel" else "; ".join(f"{structqty.TYPES[m['type']]['bars'][x]}: {v}" for x, v in m["bars"].items() if v)
            put(ws, k, [m["mark"], structqty.TYPES[m["type"]]["label"], m["count"]] + [m[x] or None for x in ("length", "width", "depth", "height")]
                + [round(q["cy"], 2) or None, round(q["forms_sf"], 1) or None, round(q["rebar_lb"], 1) or None, round(q["steel_lb"], 1) or None, what],
                {4: Q, 5: Q, 6: Q, 7: Q, 8: "#,##0.00", 9: "#,##0", 10: "#,##0", 11: "#,##0"})
        k += 1
        put(ws, k, [None, "Total", None, None, None, None, None] + [F(f"=SUM({c}{a}:{c}{k - 1})") for c in "HIJK"] + [None], {8: "#,##0.00", 9: "#,##0", 10: "#,##0", 11: "#,##0"}, bold=True, top=True)
        if s["by_bar"]:
            k += 2
            header(ws, k, ["Bar size", "", "Pieces", "Length (ft)", "Weight (lb)"], right=(3, 4, 5))
            for x in s["by_bar"]:
                k += 1
                put(ws, k, [f"#{x['size']}", None, x["pieces"], round(x["lf"], 1), round(x["lb"], 1)], {3: "#,##0", 4: "#,##0.0", 5: "#,##0"})
            bl = sheet("BAR LIST", "Bar list", [12, 26, 28, 10, 14, 10, 13, 12, 12])
            header(bl, 4, ["Mark", "Member", "Where", "Bar", "Shape", "Pieces", "Length (ft)", "Laps", "Weight (lb)"], right=(6, 7, 8, 9))
            j = 4
            for m in s["members"]:
                for b in m["q"]["bars"] if m["ok"] else []:
                    j += 1
                    put(bl, j, [m["mark"], structqty.TYPES[m["type"]]["label"], b["where"], f"#{b['size']}", b["shape"], b["qty"], b["length"], b["laps"], round(b["lb"], 1)], {7: "#,##0.00", 9: "#,##0.0"})
            bl.cell(row=j + 2, column=1, value=f"For estimating, not a fabrication schedule. Laps are {s['settings']['lap_db']:g} bar diameters where a bar is longer than {s['settings']['stock_ft']:g} ft; hooks and dowels are not included unless listed.").font = Font(italic=True, color=SOFT)
            bl.freeze_panes = "A5"
        if s["by_shape"]:
            k += 2
            header(ws, k, ["Shape", "", "Pieces", "Length (ft)", "lb / ft", "Weight (lb)", "Tons"], right=(3, 4, 5, 6, 7))
            for x in s["by_shape"]:
                k += 1
                put(ws, k, [x["section"], None, x["pieces"], round(x["lf"], 1), x["plf"], round(x["lb"], 1), round(x["lb"] / 2000, 3)], {3: "#,##0.##", 4: "#,##0.0", 5: "0.0#", 6: "#,##0", 7: "0.00"})

    if o["materials"] and d["bom"]:
        pr = o["prices"] and d["basis"] == "takeoff" and o["split"] and o["markups"] == "lines"      # with markups spread, bare material prices would show the markup
        ws = sheet("MATERIAL LIST", "Materials", [12, 54, 8, 13, 13, 18] + ([13, 15] if pr else []))
        header(ws, 4, ["Section", "Material", "Unit", "Needed", "To buy", "Pack"] + (["Unit price", "Cost"] if pr else []), right=(4, 5, 7, 8))
        k = 4
        for b in sorted(d["bom"], key=lambda b: (b["csi"], b["desc"])):
            if not b["qty"]:
                continue
            k += 1
            pack = f"{b['packs']:,} x {b['pack_name']}" if b.get("pack_size", 1) != 1 else ""
            put(ws, k, [b["csi"], re.sub(r"\s*\(starter material price\)$", "", b["desc"]), b["unit"], b["qty"], b["buy_qty"], pack] + ([b["unit_price"], F(f"=E{k}*G{k}")] if pr else []), {4: Q, 5: Q, 7: '"$"#,##0.00##', 8: M0})
        if pr and k > 4:
            put(ws, k + 1, [None, "Total material, full packs", None, None, None, None, None, F(f"=SUM(H5:H{k})")], {8: M0}, bold=True, top=True)
            k += 1
        ws.cell(row=k + 2, column=1, value="Needed includes a waste allowance. To buy is rounded up to full packs, so its total differs from the material in the estimate.").font = Font(italic=True, color=SOFT)
        ws.freeze_panes, ws.print_title_rows = "C5", "4:4"

    crews = sorted({x["crew"] for x in d["rows"] if x.get("crew")}) if full else []
    if crews:
        ws = sheet("CREWS", "Crews", [20, 80], landscape=False)
        header(ws, 4, ["Crew", "Workers"])
        for k, c in enumerate(crews, 5):
            put(ws, k, [c, crew_text(c)])
        ws.cell(row=k + 2, column=1, value="Daily output is for the whole crew in an 8 hour day. Labor-hours are all workers' hours for one unit.").font = Font(italic=True, color=SOFT)

    ws = sheet("SCOPE AND ASSUMPTIONS", "Scope", [5, 60, 14, 14, 16], landscape=False)
    k = listing(ws, 4, "Scope", [d["scope"]] if d["scope"] else [])
    k = listing(ws, k, "Included", d["inclusions"])
    k = listing(ws, k, "Not included", d["exclusions"])
    k = listing(ws, k, "Assumptions", d["clarifications"])
    if o["prices"]:
        for title, L in (("Allowances in the price", d["allowances"]), ("Alternates, not in the price", d["alternates"])):
            if L:
                header(ws, k, ["", title, "", "", "Amount"], right=(5,))
                for x in L:
                    k += 1
                    put(ws, k, [None, x.get("desc") or "", None, None, float(x.get("amount") or 0)], {5: MN})
                k += 2
        if d["ve"]:
            header(ws, k, ["", "Ways to save, not taken out of the price", "", "", "Saving"], right=(5,))
            for v in d["ve"]:
                k += 1
                put(ws, k, [None, f"{v['title']}. {v['tradeoff']}", None, None, float(v["savings"])], {5: M0})

    if d["sheets"]:
        ws = sheet("DRAWINGS", "Drawings", [12, 48, 20, 18, 44, 7, 12])
        header(ws, 4, ["Sheet", "Title", "Scale", "Set", "File", "Page", "Quantities taken"])
        for i, s in enumerate(d["sheets"], 5):
            put(ws, i, [s["no"], s["title"], s["scale"], s["set"], s["file"], s["page"], "Yes" if s["used"] else ""])
        ws.freeze_panes = "A5"
    b = io.BytesIO()
    wb.properties.creator, wb.properties.title = co.get("name") or "BidLine", f"{info.get('name')} estimate"
    wb.save(b)
    return b.getvalue()


# ---------------------------------------------------------------- the PDF
def report(p, d=None):
    d = d or data(p)
    e, T, ul, money = billing.e, billing._table, billing._ul, billing.money
    o, info, co = d["o"], d["info"], d["company"]
    q = planmarks.fmt
    title = d.get("title") or ("ESTIMATE" if o["prices"] else "QUANTITY TAKEOFF")
    named = any(d["client"].get(k) for k in ("name", "contact", "street", "email"))
    who = f'<td width="50%" style="border:none"><b>Prepared for</b><br/>{billing._client_block(d["client"])}</td>' if named else ""
    body = [billing._letterhead(co, title, billing._fmt_long(dt.date.today())),
            f'<table class="kv"><tr>{who}'
            f'<td width="50%" style="border:none"><b>Project</b><br/>{e(info.get("name"))}<br/>{e(info.get("location") or "")}{("<br/>" + format(d["gsf"], ",.0f") + " SF gross") if d["gsf"] else ""}</td></tr></table>']
    priced = o["prices"] and d["basis"] == "takeoff"
    if o["prices"]:
        body.append(f'<div class="box"><div class="big">{money(d["total"], False)}</div><div class="small muted">Total estimate{", " + money(d["per_sf"]) + " per SF" if d["per_sf"] else ""}</div></div>')
    if d["scope"]:
        body += ["<h2>Scope</h2>", f"<p>{e(d['scope'])}</p>"]
    if d["basis"] == "model" and o["prices"]:
        body += ["<h2>Estimate by section</h2>", T(["Code", "Section", "Amount"], [[e(x["code"]), e(x["desc"]), money(x["amount"], False)] for x in d["sections"]], num_cols=(2,), total=["", "Total estimate", money(d["total"], False)])]
    elif priced:
        rows = []
        for dv in dict.fromkeys(x["div"] for x in d["rows"]):
            R = [x for x in d["rows"] if x["div"] == dv]
            m, l = sum(x["qty"] * x["mat"] for x in R), sum(x["qty"] * x["lab"] for x in R)
            rows.append([dv if dv != "99" else "", e(_div_name(dv))] + ([money(m, False), money(l, False)] if o["split"] else []) + [money(m + l, False)])
        gap = [""] * (2 if o["split"] else 0)
        for m in (m for m in d["marks"] if m["rate"] != 0 or not detailed(d)):
            rows.append(["", e(m["label"]) + (f", {m['rate'] * 100:g}%" if m["rate"] is not None else "")] + gap + [money(m["amount"], False)])
        body += ["<h2>Summary by division</h2>", T(["Div", "Description"] + (["Material", "Labor"] if o["split"] else []) + ["Total"], rows, num_cols=(2, 3, 4), total=["", "Total estimate"] + gap + [money(d["total"], False)])]
    if d["rows"]:
        body.append("<h2>Quantities and prices</h2>" if priced else "<h2>Quantities</h2>")
        for dv in dict.fromkeys(x["div"] for x in d["rows"]):
            R = _merged([x for x in d["rows"] if x["div"] == dv])
            head = ["Item", "Quantity", "Unit"] + (["Material", "Labor", "Total"] if priced and o["split"] else ["Total"] if priced else ["Sheets"])
            rows = [[e(x["desc"]), q(x["qty"]), e(x["unit"])] + ([money(x["qty"] * x["mat"], False), money(x["qty"] * x["lab"], False)] if priced and o["split"] else [])
                    + ([money(x["qty"] * (x["mat"] + x["lab"]), False)] if priced else [e(x["sheets"])]) for x in R]
            w = ["42%", "12%", "7%", "13%", "13%", "13%"] if priced and o["split"] else ["60%", "14%", "8%", "18%"]
            body += [f"<h3>{e(_div_name(dv))}</h3>", T(head, rows, num_cols=(1, 3, 4, 5) if priced else (1,), widths=w)]
    if _has_struct(d):
        s, t = d["struct"], d["struct"]["totals"]
        rows = [[e(x["label"]), q(x["count"]), f"{x['cy']:,.1f}" if x["cy"] else "", q(x["forms_sf"]) if x["forms_sf"] else "", q(x["rebar_lb"]) if x["rebar_lb"] else "", q(x["steel_lb"]) if x["steel_lb"] else ""] for x in s["by_type"]]
        body += ["<h2>Structural quantities</h2>", T(["Member", "Count", "Concrete CY", "Forms SF", "Rebar lb", "Steel lb"], rows, num_cols=(1, 2, 3, 4, 5),
                 total=["Total", "", f"{t['cy']:,.1f}", q(t["forms_sf"]), q(t["rebar_lb"]), q(t["steel_lb"])])]
        if s["by_bar"]:
            body += ["<h3>Reinforcing by bar size</h3>", T(["Bar", "Pieces", "Length ft", "Weight lb"], [[f"#{x['size']}", q(x["pieces"]), q(x["lf"]), q(x["lb"])] for x in s["by_bar"]], num_cols=(1, 2, 3))]
        if s["by_shape"]:
            body += ["<h3>Steel by shape</h3>", T(["Shape", "Pieces", "Length ft", "Weight lb"], [[e(x["section"]), q(x["pieces"]), q(x["lf"]), q(x["lb"])] for x in s["by_shape"]], num_cols=(1, 2, 3))]
    for t, k in (("Included", "inclusions"), ("Not included", "exclusions"), ("Assumptions", "clarifications")):
        if d[k]:
            body += [f"<h2>{t}</h2>", ul(d[k])]
    if o["prices"]:
        for t, k in (("Allowances in the price", "allowances"), ("Alternates, not in the price", "alternates")):
            if d[k]:
                body += [f"<h2>{t}</h2>", T(["Item", "Amount"], [[e(x.get("desc")), money(x.get("amount"), False)] for x in d[k]], num_cols=(1,))]
        if d["ve"]:
            body += ["<h2>Ways to save, not taken out of the price</h2>", T(["Change", "Saving"], [[e(f"{v['title']}. {v['tradeoff']}"), money(v["savings"], False)] for v in d["ve"]], num_cols=(1,))]
    used = [s for s in d["sheets"] if s["used"]]
    if used:
        body += ["<h2>Drawings measured</h2>", T(["Sheet", "Title", "Scale"], [[e(s["no"] or f"p. {s['page']}"), e(s["title"]), e(s["scale"])] for s in used])]
    foot = f"{co.get('name') or 'Estimate'} · {info.get('name')}"
    if not detailed(d):
        return billing._render("".join(body), foot)
    return _join([(("".join(body)), False), (_cost_lines(d), True)], foot)


def _cost_lines(d):
    """The priced lines in the cost-book layout, for the sideways pages at the end of the report."""
    e, money, q = billing.e, billing.money, planmarks.fmt
    fm = fl = 1.0
    fs, tax = 0.0, next((m["rate"] for m in d["marks"] if m["on"] == "material"), 0.0)
    for m in d["marks"]:
        if m["on"] == "sub":
            fs = m["rate"]
        elif m["rate"] is not None:
            fs = fs if m["on"] == "material" else fs * (1 + m["rate"])
            fm, fl = (fm + m["rate"], fl) if m["on"] == "material" else (fm * (1 + m["rate"]), fl * (1 + m["rate"]))
    out = ["<h2>Cost lines, per unit</h2>"]
    for dv in dict.fromkeys(x["div"] for x in d["rows"]):
        rows, grp = [], None
        for x in (x for x in d["rows"] if x["div"] == dv):
            if x.get("group") and x["group"] != grp:
                grp = x["group"]
                rows.append(["", f"<b>{e(grp)}</b>"] + [""] * 10)
            eq, h = float(x.get("eq") or 0), x.get("hours")
            rows.append([e(x.get("line") or x["csi"]).replace(" ", "&#160;"), e(x["desc"]), e(x.get("crew") or ""), q(x["output"]) if x.get("output") else "", f"{h:.3f}" if h else "", e(x["unit"]), money(x["mat"]), money(x["lab"] - eq), money(eq),
                         money(x["mat"] + x["lab"]), money(x["mat"] * fm + x["lab"] * fl + (fs * (x["subbed"][0] * x["mat"] * (1 + tax) + x["subbed"][1] * x["lab"]) if fs else 0)), q(x["qty"])])
        out += [f"<h3>{e(_div_name(dv))}</h3>", billing._table(["Code", "Description", "Crew", "Daily output", "Labor-hours", "Unit", "Material", "Labor", "Equipment", "Bare total", "Total incl O&P", "Quantity"], rows,
                num_cols=(3, 4, 6, 7, 8, 9, 10, 11), widths=["11%", "25%", "9%", "6%", "6%", "4%", "7%", "7%", "7%", "6%", "7%", "5%"])]
    return "".join(out)


def _join(parts, foot):
    """Several bodies as one PDF, each upright or sideways, with one run of page numbers."""
    import pymupdf
    whole = pymupdf.open()
    for body, sideways in parts:
        x = billing._place(body, sideways)
        whole.insert_pdf(x if isinstance(x, pymupdf.Document) else pymupdf.open("pdf", x))
    return billing._stamp(whole, foot, foot)


def name(p, what):
    base = "".join(c for c in str(p["info"].get("name") or "project") if c.isalnum() or c in " -_").strip() or "project"
    return f"{base} - {what}"


def marked(p):
    """The marked plans (planmarks.build), with the lines of a building model named as in the estimate."""
    import engine
    A = engine.assemblies()
    return planmarks.build(p, lambda x: names(A.get(x["code"]) or {}, x["desc"])["desc"])


def has_drawings(p):
    """The price comes from a building drawn in BidLine, so its drawings can go with it."""
    import modelmarks
    import refmarks
    return bool(modelmarks.own_model(p) or refmarks.sent(p))


def drawings(p):
    """The drawings of the buildings the price was sent from: the sheets of Make drawings, or the building model's own, and the
    floor plans of an opened Revit or IFC file."""
    import bimsheets
    import modelmarks
    import pymupdf
    import refmarks
    m, S = modelmarks.own_model(p), refmarks.sent(p)
    if not m and not S:
        raise ValueError("The price does not come from a building drawn in BidLine, so there are no drawings to add.")
    own = _own_drawings(p, m) if m else None
    if not S:
        return own
    out = pymupdf.open(stream=own) if own else pymupdf.open()
    for _, ref, _ in S:
        with pymupdf.open(stream=bimsheets.ref_pdf(ref, refmarks.shape(p, ref["id"]))) as d:
            out.insert_pdf(d)
    b = out.tobytes(deflate=True, garbage=3)
    out.close()
    return b


def _own_drawings(p, m):
    import bim
    import bimsheets
    import drawserver
    if (p.get("drawings") or {}).get("made") and not bim.phased(m):      # those sheets are for a new building; the model's own tell old from new
        try:
            return drawserver.draw(p, "model")[0]
        except ValueError:                              # changed in the modeler to something those sheets do not cover
            pass
    def picture(i):                                     # a 3D picture kept with the model, or None (bimserver.py writes them)
        try:
            with open(store.project_path(p["id"], "model_pictures", f"{i}.jpg"), "rb") as f:
                return f.read()
        except (OSError, KeyError):
            return None
    return bimsheets.pdf(m, p.get("info") or {}, picture=picture)


def package(p):
    """(zip bytes, note about the marked plans)."""
    d = data(p)
    note, buf = "", io.BytesIO()
    what = "Estimate" if d["o"]["prices"] else "Quantity takeoff"
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(name(p, what + ".xlsx"), workbook(p, d))
        z.writestr(name(p, what + ".pdf"), report(p, d))
        if d["o"]["plans"]:
            try:
                z.writestr(name(p, "Marked plans.pdf"), marked(p)[0])
            except ValueError as ex:
                note = str(ex)
        if d["o"]["drawings"] and has_drawings(p):
            z.writestr(name(p, "Drawings.pdf"), drawings(p))
    return buf.getvalue(), note
