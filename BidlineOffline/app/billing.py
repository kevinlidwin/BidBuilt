"""Proposals, billing and QuickBooks for every build.

The price and the schedule of values come from the estimator of the project's build:
  geotechnical & site  the wall estimator's saved bid and the lines of its SOV & Pay App tab
  data center          the data center workbook's construction total and its budget sections (soft costs, general
                       conditions, commissioning and each CSI division)
  retail fit-out       Bidline's own takeoff estimate by CSI division, markups spread over the divisions

PDFs (made with PyMuPDF, which Bidline already uses, so no extra library is needed):
  proposal(p)            proposal / bid letter: scope, base bid in words and figures, price breakdown, alternates, unit
                         prices, allowances, inclusions, exclusions, clarifications, schedule, payment terms, acceptance
  estimate_summary(p)    client estimate summary by section with the key metrics (data centers add the cost check)
  invoice(p, n)          progress invoice for application n: a payment summary and a continuation sheet, with retainage
  change_order(p, id)    change order with the contract sum before and after and the change in contract time

QuickBooks:
  qbo_customers(p) / qbo_items(p) / qbo_invoices(p)   CSV files for QuickBooks Online's import screens. Invoices carry each
                         line net of retainage, because QuickBooks Online will not import negative lines.
  qbd_iif(p)             one IIF file for QuickBooks Desktop: the customer, the service items, the estimate (a non-posting
                         transaction) and the progress invoices, with retainage on its own line to Retainage Receivable
"""
import csv
import datetime as dt
import html
import io
import re

import biditems
import store
import wallquote

# ------------------------------------------------------------------ helpers
CLIENT_WORDS = tuple((re.compile(a), b) for a, b in (
    (r"(?:, )?(?:starter figure|an allowance) until [^,;]*$|, a quote should replace this line$|, quote(?: line)?$", ", allowance"),
    (r"\bquote required\b", "allowance"), (r", when not in Division \d+", ""), (r" counted apart(?=[,;]|$)", " counted separately"),
    (r"(?: priced (?:apart|separately)|(?<! day)(?<!spaced)(?<!hauled) apart)(?=[,;)]|$)", " not in this item")))


def client_words(desc):
    """A line as the client reads it. The notes that tell the estimator where the price stands (a starter figure, what is priced apart) become
    plain words of a bid: an allowance, not in this item."""
    s = str(desc or "")
    for rx, to in CLIENT_WORDS:
        s = rx.sub(to, s)
    return s


# The wall estimate's scope checklist is the estimator's own. These lines are how we run our business, not what a client buys.
OWN_BUSINESS = re.compile(r"wage determination|workers' comp|payroll tax|gross receipts|liquidated damages|retainage|^escalation|standby|^union wages|overtime premium|"
                          r"foreman premium|non-productive|badging|apprentice|steward|per diem|jurisdiction|small tools|punch-list reserve|contingency for|"
                          r"home-office|financing cost|geotechnical report and addenda reviewed", re.I)
OWN_NOTE = re.compile(r"\$|%|\btab\b|\bset\b|takeoff|overrid|crew|low-confidence|price it when", re.I)
# work that belongs to one wall system, and site work with a quantity of its own: named only when the job has it
SYSTEM_WORK = [(re.compile(r"mud mat|^forms - |^reinforcing furnished|^concrete - footings|waterstop|rubbed finish|form liner|epoxy-coated", re.I), {"CIP Cantilever"}),
               (re.compile(r"^SRW units|geogrid|reinforced zone", re.I), {"SRW / Geogrid (MSE)"}),
               (re.compile(r"^large precast block", re.I), {"Modular Block Gravity"}),
               (re.compile(r"^leveling pads", re.I), {"SRW / Geogrid (MSE)", "Modular Block Gravity"}),
               (re.compile(r"drilled shaft|temporary casing|soldier pile|lagging|drill rig|at piles|exposed steel|tiebacks", re.I), {"Soldier Pile & Lagging"}),
               (re.compile(r"cap beam|movement monitoring", re.I), {"Soldier Pile & Lagging", "Sheet Pile"}),
               (re.compile(r"^soil nail", re.I), {"Soil Nail"}), (re.compile(r"sheet pile", re.I), {"Sheet Pile"})]
SITE_WORK = [(re.compile(r"^tree removal", re.I), "trees"), (re.compile(r"^pavement / walk sawcut", re.I), "pave_sf"), (re.compile(r"^temporary excavation support", re.I), "shoring_lf"),
             (re.compile(r"^clearing", re.I), "clear_w")]


def in_this_job(item, summary, kind):
    """Whether a checklist line is work this job has, from the wall systems and site quantities saved with the estimate."""
    have, site = summary.get("systems"), summary.get("site") or {}
    if have and (kind or "walls") == "walls":
        for rx, systems in SYSTEM_WORK:
            if rx.search(item):
                return bool(systems & set(have))
    return not any(rx.search(item) and k in site and not _num(site[k]) for rx, k in SITE_WORK)


def _num(v, d=0.0):
    try:
        f = float(v)
        return f if f == f else d
    except (TypeError, ValueError):
        return d


def _c(v):
    """Round to cents."""
    return round(_num(v) + 0.0, 2)


def _today():
    return dt.date.today().isoformat()


def _date(s, default=None):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return default


def _mdY(s):
    d = _date(s, dt.date.today())
    return d.strftime("%m/%d/%Y")


def _fmt_long(d):
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def _long(s):
    d = _date(s)
    return _fmt_long(d) if d else ""


def money(v, cents=True):
    v = _num(v)
    s = f"{abs(v):,.2f}" if cents else f"{abs(round(v)):,.0f}"
    return ("-$" if v < 0 else "$") + s


def pct(v, dp=1):
    return f"{_num(v) * 100:.{dp}f}%"


def e(s):
    return html.escape(str(s if s is not None else ""))


def _lines_text(v):
    """A list from a textarea (one item per line) or a list."""
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip(" \t-•·") for x in str(v or "").splitlines() if x.strip(" \t-•·")]


ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen",
        "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _words999(n):
    out = []
    if n >= 100:
        out.append(ONES[n // 100] + " Hundred")
        n %= 100
    if n >= 20:
        out.append(TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else ""))
    elif n:
        out.append(ONES[n])
    return " ".join(out)


def money_words(v):
    """1234.5 -> 'One Thousand Two Hundred Thirty-Four and 50/100 Dollars'."""
    v = abs(_num(v))
    dollars, cents = int(v), int(round((v - int(v)) * 100))
    if cents == 100:
        dollars, cents = dollars + 1, 0
    if dollars == 0:
        words = "Zero"
    else:
        parts, scale = [], ["", " Thousand", " Million", " Billion", " Trillion"]
        i = 0
        while dollars:
            chunk = dollars % 1000
            if chunk:
                parts.insert(0, _words999(chunk) + scale[i])
            dollars //= 1000
            i += 1
        words = " ".join(parts)
    return f"{words} and {cents:02d}/100 Dollars"


# ------------------------------------------------------------------ project billing data
def billing(p):
    """The project's proposal and billing record, created with defaults on first use."""
    co = store.get_company()
    b = p.setdefault("billing", {})
    b.setdefault("client", {"name": "", "contact": "", "street": "", "city": "", "state": "", "zip": "", "email": "", "phone": ""})
    pid = p["id"]
    b.setdefault("contract", {"number": "", "date": "", "retainage_pct": _num(co.get("retainage_pct"), 10.0),
                              "retainage_stored_pct": _num(co.get("retainage_pct"), 10.0), "terms_days": int(_num(co.get("terms_days"), 30)),
                              "invoice_prefix": re.sub(r"[^A-Z0-9]", "", pid[-4:].upper()) + "-"})
    b.setdefault("proposal", {"number": "P-" + re.sub(r"[^A-Za-z0-9]", "", pid[-6:]).upper(), "date": _today(),
                              "valid_days": int(_num(co.get("validity_days"), 30)), "scope": "", "inclusions": "", "exclusions": "",
                              "clarifications": "", "schedule": "", "payment_terms": "", "alternates": [], "unit_prices": [],
                              "allowances": None, "show_breakdown": True})
    b.setdefault("sov", None)
    b.setdefault("apps", [])
    return b


def _build(p):
    return store.build_of(p["info"].get("kind"))


def estimate_basis(p):
    """Everything the documents need from the project's estimate, whichever build it is."""
    info = p["info"]
    build = _build(p)
    out = {"build": build, "lines": [], "metrics": [], "scope": "", "inclusions": [], "exclusions": [], "assumptions": [],
           "alternates": [], "allowances": [], "bench": [], "total": 0.0, "saved": "", "estimator": "", "start": info.get("start_date") or "",
           "finish": ""}
    if info.get("bid_trade"):          # a subcontractor's own project: one trade's bid is the whole price
        import tradebid
        out.update(tradebid.basis(p), estimator="Single-trade bid")
        out["metrics"] = [("Bid price", money(out["total"], False))]
        return out
    if wallquote.in_use(p):
        out.update(wallquote.basis(p))
        return out
    if build == "datacenter":
        st = p.get("dc_state") or {}
        s = st.get("summary") or {}
        out.update(estimator="Data center workbook", total=_c(st.get("total")), saved=st.get("saved") or "")
        out["lines"] = [{"code": x.get("code", ""), "desc": x.get("name", ""), "amount": _c(x.get("amount"))}
                        for x in s.get("sections") or [] if _num(x.get("amount"))]
        mw, gsf = _num(s.get("mw")), _num(s.get("gsf"))
        out["metrics"] = [("Construction estimate", money(out["total"], False)), ("IT load", f"{mw:,.1f} MW"),
                          ("Cost per MW", money(s.get("per_mw"), False)), ("Cost per watt", f"${_num(s.get('per_w')):,.2f}/W"),
                          ("Gross area", f"{gsf:,.0f} SF"), ("Cost per SF", money(s.get("per_sf"), False)),
                          ("All-in development cost", money(s.get("tdc"), False)), ("All-in per MW", money(s.get("tdc_per_mw"), False))]
        out["scope"] = (f"Construction of a {mw:,.0f} MW (critical IT) {s.get('archetype') or ''} data center campus of {gsf:,.0f} SF"
                        f" at {s.get('location') or info.get('location') or ''}: {s.get('tier') or ''}, {s.get('redundancy') or ''} redundancy,"
                        f" {s.get('cooling') or ''} cooling, {s.get('density') or ''} rack density. Work is priced by CSI division in the"
                        f" schedule of values below; the {s.get('pricing_tier') or ''} pricing tier and a {pct(s.get('contingency'), 0)} contingency"
                        f" are carried in the line items.").replace("  ", " ")
        out["assumptions"] = s.get("assumptions") or []
        out["inclusions"] = s.get("inclusions") or []
        out["exclusions"] = s.get("exclusions") or []
        out["allowances"] = [{"desc": a.get("desc", ""), "amount": _c(a.get("amount"))} for a in s.get("allowances") or [] if _num(a.get("amount"))]
        out["alternates"] = [{"desc": f"{a.get('no', '')} {a.get('desc', '')}".strip(), "amount": _c(a.get("net"))}
                             for a in s.get("alternates") or [] if _num(a.get("net"))]
        out["bench"] = s.get("bench") or []
        out["start"] = s.get("start") or out["start"]
        out["finish"] = s.get("finish") or ""
    elif build == "gc":
        st = p.get("gc_state") or {}
        s = st.get("summary") or {}
        detailed = bool(s.get("detailed"))
        out.update(estimator="Residential & commercial development model", total=_c(st.get("total")), saved=st.get("saved") or "")
        out["lines"] = [{"code": str(x.get("code", ""))[:12], "desc": x.get("name", ""), "amount": _c(x.get("amount"))}
                        for x in s.get("lines") or [] if _num(x.get("amount"))]
        gsf, units, rsf = _num(s.get("gsf")), _num(s.get("units")), _num(s.get("rsf"))
        out["metrics"] = [("Guaranteed maximum price" if detailed else "Current estimate", money(out["total"], False)), ("Gross area", f"{gsf:,.0f} GSF"),
                          ("Cost per GSF", money(s.get("per_gsf"), False))]
        if units:
            out["metrics"] += [("Residential units", f"{units:,.0f}"), ("Cost per unit", money(s.get("per_unit"), False))]
        if rsf:
            out["metrics"].append(("Commercial area", f"{rsf:,.0f} RSF"))
        out["metrics"] += [("Stage", str(s.get("stage") or "")), ("Estimate class", str(s.get("cls") or ""))]
        prog = ", ".join(x for x in [str(s.get("type") or s.get("family") or ""), f"{units:,.0f} units" if units else "",
                                      f"{rsf:,.0f} RSF of commercial space" if rsf else "", f"{gsf:,.0f} gross square feet" if gsf else ""] if x)
        out["scope"] = (f"Construction of {s.get('project') or info.get('name') or 'the project'} at {s.get('location') or info.get('location') or ''}: {prog}. "
                        f"{s.get('basis') or ''}.").replace(" at :", ":").replace("..", ".").replace(": . .", ".")
        out["inclusions"] = s.get("inclusions") or []
        out["exclusions"] = s.get("exclusions") or []
        out["allowances"] = [{"desc": a.get("desc", ""), "amount": _c(a.get("amount"))} for a in s.get("allowances") or [] if _num(a.get("amount"))]
        # the owner's open alternates (accepted ones are already in the price, rejected ones are off the table)
        out["alternates"] = [{"desc": f"{a.get('no', '')} {a.get('desc', '')}".strip(), "amount": _c(a.get("net"))} for a in s.get("alternates") or []
                             if _num(a.get("net")) and not str(a.get("accepted", "")).lower().startswith(("accept", "reject"))]
        out["start"] = s.get("start") or out["start"]
        out["finish"] = _long(s.get("finish")) if s.get("finish") else ""
    elif build == "framing":
        st = p.get("fr_state") or {}
        s = st.get("summary") or {}
        out.update(estimator="FrameOps framing estimate", total=_c(st.get("total")), saved=st.get("saved") or "")
        out["lines"] = [{"code": str(x.get("code", ""))[:12], "desc": x.get("name", ""), "amount": _c(x.get("amount"))}
                        for x in s.get("lines") or [] if _num(x.get("amount"))]
        area = sum(_num(q.get("qty")) for q in s.get("quantities") or [] if q.get("unit") == "SF" and "framing" in str(q.get("desc", "")).lower())
        out["metrics"] = [("Lump-sum framing price", money(out["total"], False)), ("Framing system", str(s.get("type") or "")),
                          ("Contract basis", str(s.get("basis") or ""))]
        if area:
            out["metrics"] += [("Framed area", f"{area:,.0f} SF"), ("Price per SF framed", f"${_num(out['total']) / area:,.2f}")]
        out["metrics"] += [(f"{q.get('desc')}", f"{_num(q.get('qty')):,.0f} {q.get('unit')}") for q in s.get("quantities") or []][:6]
        out["scope"] = str(s.get("scope") or "")
        out["inclusions"] = [str(x) for x in s.get("inclusions") or []]
        out["exclusions"] = [str(x) for x in s.get("exclusions") or []]
        out["assumptions"] = [x.strip() for x in re.split(r"(?<=[.;])\s+|\n", str(s.get("clarifications") or "")) if x.strip()]
        if s.get("schedule"):
            out["schedule_text"] = str(s["schedule"]).rstrip(".") + "."
        if s.get("terms"):
            out["payment_text"] = str(s["terms"]).rstrip(".") + "."
    elif build == "store":
        # the owner's own store: the 'price' is the store's total net investment from the store model, by opening-cost line
        st = p.get("rs_state") or {}
        s = st.get("summary") or {}
        out.update(estimator="Retail store model", total=_c(st.get("total")), saved=st.get("saved") or "")
        out["lines"] = [{"code": str(x.get("code", ""))[:12], "desc": x.get("name", ""), "amount": _c(x.get("amount"))}
                        for x in s.get("lines") or [] if _num(x.get("amount"))]
        gla = _num(s.get("gla"))
        out["metrics"] = [("Total net investment", money(out["total"], False)), ("Store", str(s.get("store") or info.get("name") or "")),
                          ("Gross leasable area", f"{gla:,.0f} SF" if gla else "—"), ("Investment per SF", money(out["total"] / gla) if gla else "—"),
                          ("Year 2 store EBITDA", money(s.get("ebitda2"), False) if s.get("ebitda2") else "—"),
                          ("Year 2 return on investment", f"{_num(s.get('roic2')) * 100:,.1f}%" if s.get("roic2") else "—")]
        out["start"] = s.get("start") or out["start"]
        out["finish"] = _long(s.get("opening")) if s.get("opening") else ""
        out["scope"] = (f"Build-out and opening of {s.get('store') or info.get('name') or 'the store'}"
                        + (f", {gla:,.0f} SF" if gla else "") + (f", at {info.get('location')}" if info.get("location") else "") + ".")
    elif build == "geo":
        st = p.get("walls_state") or {}
        s = st.get("summary") or {}
        out.update(estimator="Retaining wall & geotechnical estimator", total=_c(st.get("bid")), saved=st.get("saved") or "")
        out["start"] = s.get("start") or out["start"]
        out["finish"] = _long(s.get("finish"))
        sov = [x for x in s.get("sov") or [] if _num(x.get("value"))]
        if sov:
            out["lines"] = [{"code": f"{i + 1:02d}", "desc": re.sub(r"\s*[-–—]\s*$", "", x.get("desc") or ""), "amount": _c(x.get("value"))} for i, x in enumerate(sov)]
        elif out["total"]:
            out["lines"] = [{"code": "01", "desc": store.all_kind_labels().get(info.get("kind"), "Work") + " — lump sum", "amount": out["total"]}]
        face = _num(s.get("face SF"))
        out["metrics"] = [("Bid price", money(out["total"], False)), ("Location", str(s.get("location") or info.get("location") or "")),
                          ("Exposed face", f"{face:,.0f} SF" if face else "—"), ("Price per SF of face", money(out["total"] / face) if face else "—"),
                          ("Direct cost", money(s.get("direct cost"), False) if s.get("direct cost") else "—"), ("Union scaling", str(s.get("union scaling") or "—"))]
        walls = (p.get("walls") or {}).get("walls") or []
        desc = "; ".join(f"{w.get('id', '')} {w.get('system') or ''} {(_num(w.get('length'))):,.0f} LF".strip() for w in walls[:12])
        out["scope"] = (f"{store.all_kind_labels().get(info.get('kind'), 'Retaining walls')} at {info.get('location') or ''}"
                        + (f": {len(walls)} wall{'s' if len(walls) != 1 else ''} ({desc}{'; …' if len(walls) > 12 else ''})" if walls else "")
                        + (f", {face:,.0f} SF of exposed face" if face else "") + ", per the drawings" + (" and the geotechnical report." if ((p.get("walls") or {}).get("geotech") or any(x.get("is_report") for x in p.get("sheets") or [])) else "."))
        for it in s.get("scope") or []:
            stt, item = str(it.get("status") or "").lower(), str(it.get("item") or "").strip()
            if not item or OWN_BUSINESS.search(item) or not in_this_job(item, s, info.get("kind")):
                continue
            item = re.sub(r"\s*\(timber as alternate[^)]*\)", "", item)
            if stt.startswith(("excl", "by ", "not ", "owner")):
                note = str(it.get("note") or "").strip()
                out["exclusions"].append(item + (f" ({note})" if note and not OWN_NOTE.search(note) else ""))
            elif stt.startswith(("incl", "allow")):
                out["inclusions"].append(item)          # the checklist's notes hold our own costs and reminders: they stay in the estimate
            elif stt.startswith("unit"):
                out["assumptions"].append(f"{item}: not in the total; priced by the unit if it is met.")
            elif stt.startswith("alt"):
                out["assumptions"].append(f"{item}: an alternate, not in the total.")
            elif stt.startswith("verify"):
                out["assumptions"].append(f"{item}: to be confirmed before award.")
    else:
        T = p.get("totals") or {}
        out.update(estimator="Bidline takeoff estimate", total=_c(T.get("total")), saved="")
        try:
            import engine
            from docexport import DIVISIONS
            A = engine.assemblies()
        except Exception:
            A, DIVISIONS = {}, {}
        div = {}
        for it in p.get("takeoff") or []:
            csi = (A.get(it.get("code")) or {}).get("csi", "")
            d = csi[:2] if csi else "99"
            div[d] = div.get(d, 0.0) + _num(it.get("total"))
        direct = sum(div.values())
        k = out["total"] / direct if direct else 0
        lines = [{"code": d, "desc": DIVISIONS.get(d, f"Division {d}"), "amount": _c(v * k)} for d, v in sorted(div.items()) if v]
        if lines:
            lines[-1]["amount"] = _c(lines[-1]["amount"] + out["total"] - sum(x["amount"] for x in lines))
        out["lines"] = lines
        gsf = _num(info.get("gsf"))
        out["metrics"] = [("Estimate", money(out["total"], False)), ("Gross area", f"{gsf:,.0f} SF" if gsf else "—"),
                          ("Cost per SF", money(out["total"] / gsf) if gsf else "—"), ("Direct cost", money(T.get("direct"), False))]
        T_ = p.get("takeoff") or []
        drawn = info.get("kind") != "building" or any(s.get("kind") == "drawing" for s in p.get("sheets") or [])
        out["scope"] = f"{_work_named(p)} at {info.get('location') or ''}" + (f", {gsf:,.0f} SF" if gsf else "") + (
            ", per the drawings." if drawn else ", as drawn in the building model." if any(x.get("bim") for x in T_) else ", as itemized in the estimate.")
    # allowances carried and alternates priced from the bid documents (Review, Allowances & alternates), unless the
    # estimator's own list already has them
    alw, alt = biditems.proposal_lines(p)
    have = lambda lst, d: any(re.sub(r"\W+", " ", d.split(": ", 1)[-1].lower()).strip()[:24] in re.sub(r"\W+", " ", x["desc"].lower()) for x in lst)
    out["allowances"] += [a for a in alw if not have(out["allowances"], a["desc"])]
    out["alternates"] += [a for a in alt if not have(out["alternates"], a["desc"])]
    ba = p.get("bim_alts") or {}                # alternates of the building model, only when their switch is on (bim.alternates)
    if ba.get("print"):
        out["alternates"] += [{"desc": a["desc"], "amount": a["amount"]} for a in ba.get("rows") or [] if a.get("amount") and not have(out["alternates"], a["desc"])]
    return out


def sov_lines(p):
    """The schedule of values: the saved one, else the estimate's lines."""
    b = billing(p)
    if b.get("sov"):
        return b["sov"]
    return [{"id": f"L{i + 1}", "code": x["code"], "desc": x["desc"], "value": x["amount"]} for i, x in enumerate(estimate_basis(p)["lines"])]


def set_sov(p, rows):
    out, used = [], set()
    for i, r in enumerate(rows or []):
        lid = str(r.get("id") or f"L{i + 1}")[:20]
        while lid in used:
            lid += "x"
        used.add(lid)
        out.append({"id": lid, "code": str(r.get("code") or "")[:20], "desc": str(r.get("desc") or "")[:160], "value": _c(r.get("value"))})
    billing(p)["sov"] = out or None
    return out


def billing_lines(p):
    """SOV lines, then each approved change order as its own line."""
    out = [dict(l, kind="sov") for l in sov_lines(p)]
    for c in p.get("cos") or []:
        if str(c.get("status", "")).lower() == "approved":
            out.append({"id": "CO:" + c["id"], "code": f"CO {c['no']}", "desc": f"Change order {c['no']}: {c.get('title', '')}",
                        "value": _c(c.get("total")), "kind": "co"})
    return out


def _app(b, n):
    for a in b["apps"]:
        if int(a.get("no", 0)) == int(n):
            return a
    return None


def calc_app(p, n):
    """Application for payment n: one row per billing line and the summary, all in cents so the PDF and the QuickBooks
    files agree to the cent."""
    b = billing(p)
    cur = _app(b, n)
    if cur is None:
        raise KeyError(f"No application {n}")
    prev = _app(b, int(n) - 1)
    r = _num(b["contract"].get("retainage_pct"), 10) / 100
    rs = _num(b["contract"].get("retainage_stored_pct"), _num(b["contract"].get("retainage_pct"), 10)) / 100
    rows = []
    for i, l in enumerate(billing_lines(p), 1):
        v = _c(l["value"])
        pp = min(1.0, max(0.0, _num((prev or {}).get("pct", {}).get(l["id"]))))
        pn = min(1.0, max(0.0, _num(cur.get("pct", {}).get(l["id"], pp))))
        sp = _c((prev or {}).get("stored", {}).get(l["id"]))
        sn = _c(cur.get("stored", {}).get(l["id"]))
        wp, wn = _c(v * pp), _c(v * pn)
        rp, rn = _c(wp * r + sp * rs), _c(wn * r + sn * rs)
        total = _c(wn + sn)
        rows.append({"item": i, "id": l["id"], "code": l["code"], "desc": l["desc"], "kind": l["kind"], "value": v,
                     "prev": wp, "this": _c(wn - wp), "stored": sn, "total": total, "pct": (total / v) if v else 0.0,
                     "balance": _c(v - total), "retainage": rn, "ret_this": _c(rn - rp),
                     "gross_this": _c(wn - wp + sn - sp), "net_this": _c((wn - wp + sn - sp) - (rn - rp)), "earned_prev": _c(wp + sp - rp)})
    original = _c(sum(x["value"] for x in rows if x["kind"] == "sov"))
    net_co = _c(sum(x["value"] for x in rows if x["kind"] == "co"))
    completed = _c(sum(x["total"] for x in rows))
    ret = _c(sum(x["retainage"] for x in rows))
    earned = _c(completed - ret)
    prev_certs = _c(sum(x["earned_prev"] for x in rows))
    due = _c(earned - prev_certs)
    terms = int(_num(b["contract"].get("terms_days"), 30))
    inv_date = _date(cur.get("date"), dt.date.today())
    summ = {"original": original, "net_co": net_co, "contract": _c(original + net_co), "completed": completed,
            "ret_work": _c(sum(x["prev"] + x["this"] for x in rows) * r), "ret_stored": _c(sum(x["stored"] for x in rows) * rs),
            "retainage": ret, "earned": earned, "prev_certs": prev_certs, "due": due, "balance": _c(original + net_co - earned),
            "ret_pct": r, "ret_stored_pct": rs, "gross_this": _c(sum(x["gross_this"] for x in rows)), "ret_this": _c(sum(x["ret_this"] for x in rows)),
            "invoice_no": invoice_no(p, n), "date": inv_date.isoformat(), "due_date": (inv_date + dt.timedelta(days=terms)).isoformat(),
            "period_to": cur.get("period_to") or inv_date.isoformat(), "no": int(n), "terms_days": terms}
    return {"rows": rows, "summary": summ}


def invoice_no(p, n):
    pre = str(billing(p)["contract"].get("invoice_prefix") or "INV-")
    return (pre + f"{int(n):03d}")[-11:]          # QuickBooks Desktop invoice numbers hold 11 characters


def add_app(p, period_to=None):
    b = billing(p)
    n = max([int(a.get("no", 0)) for a in b["apps"]] + [0]) + 1
    prev = _app(b, n - 1)
    a = {"no": n, "period_to": period_to or _today(), "date": _today(), "pct": dict((prev or {}).get("pct", {})),
         "stored": dict((prev or {}).get("stored", {})), "notes": ""}
    b["apps"].append(a)
    return a


def update_app(p, n, data):
    b = billing(p)
    a = _app(b, n)
    if a is None:
        raise KeyError(f"No application {n}")
    for k in ("period_to", "date", "notes"):
        if k in data:
            a[k] = str(data[k] or "")[:200]
    if isinstance(data.get("pct"), dict):
        a["pct"] = {str(k)[:40]: min(1.0, max(0.0, _num(v))) for k, v in data["pct"].items()}
    if isinstance(data.get("stored"), dict):
        a["stored"] = {str(k)[:40]: max(0.0, _c(v)) for k, v in data["stored"].items()}
    return a


def delete_app(p, n):
    b = billing(p)
    last = max([int(a.get("no", 0)) for a in b["apps"]] + [0])
    if int(n) != last:
        raise ValueError("Only the latest application can be deleted, so earlier certificates stay as they were billed.")
    b["apps"] = [a for a in b["apps"] if int(a.get("no", 0)) != int(n)]


# ------------------------------------------------------------------ PDF
# No background fills: MuPDF's story layout repaints them, cut short, onto every later page. Header rows use a rule instead.
CSS = """
body{font-family:sans-serif;font-size:9.5pt;color:#1B2A33;line-height:1.35}
h1{font-size:17pt;color:#1B3A4B;margin:0 0 2pt 0}
h2{font-size:11.5pt;color:#1B3A4B;margin:12pt 0 4pt 0;border-bottom:0.8pt solid #1B3A4B;padding-bottom:2pt}
h3{font-size:10pt;margin:8pt 0 3pt 0;color:#1B3A4B}
p{margin:0 0 6pt 0}
table{border-collapse:collapse;width:100%}
th{color:#1B3A4B;font-weight:bold;padding:3pt 4pt;text-align:left;font-size:8.5pt;border-bottom:1.4pt solid #1B3A4B}
td{padding:2.5pt 4pt;border-bottom:0.5pt solid #C9D2D9;font-size:8.8pt;vertical-align:top}
td.n,th.n{text-align:right}
tr.tot td{font-weight:bold;border-top:1pt solid #1B3A4B;border-bottom:1.2pt solid #1B3A4B}
.muted{color:#5E6B76}
.small{font-size:8pt}
.lh{font-size:8.5pt;color:#40525E}
.box{border:0.8pt solid #1B3A4B;padding:6pt 8pt;margin:6pt 0}
.big{font-size:15pt;font-weight:bold;color:#1B3A4B}
.kv td{border-bottom:0.4pt solid #E1E6EA}
.sig td{border:none;padding-top:22pt}
.brk{page-break-before:always}
ul{margin:0 0 6pt 14pt;padding:0}
li{margin:0 0 2pt 0}
"""


def _letterhead(co, title, sub=""):
    addr = ", ".join(x for x in [co.get("street"), " ".join(x for x in [co.get("city") and co["city"] + ",", co.get("state"), co.get("zip")] if x)] if x)
    contact = " · ".join(x for x in [co.get("phone"), co.get("email"), co.get("website"), ("License " + co["license"]) if co.get("license") else ""] if x)
    name = co.get("name") or "Your company name"
    hint = "" if co.get("name") else '<div class="lh muted">Set your company details on Proposals &amp; billing → Company profile</div>'
    return (f'<table><tr><td width="60%" style="border:none;padding:0"><div style="font-size:15pt;font-weight:bold;color:#1B3A4B">{e(name)}</div>{hint}'
            f'<div class="lh">{e(addr)}</div><div class="lh">{e(contact)}</div></td>'
            f'<td width="40%" style="border:none;padding:0;text-align:right;vertical-align:bottom"><div style="font-size:13pt;font-weight:bold;letter-spacing:1pt;color:#1B3A4B">{e(title)}</div>'
            f'<div class="lh">{e(sub)}</div></td></tr></table><div style="border-bottom:1.6pt solid #1B3A4B;margin:4pt 0 10pt 0"></div>')


def _client_block(cl):
    lines = [cl.get("name"), cl.get("contact") and "Attn: " + cl["contact"], cl.get("street"),
             " ".join(x for x in [cl.get("city") and cl["city"] + ",", cl.get("state"), cl.get("zip")] if x), cl.get("email"), cl.get("phone")]
    return "<br/>".join(e(x) for x in lines if x) or '<span class="muted">Client not entered</span>'


def _place(body, landscape=False):
    """Lay the HTML out on letter pages; no footer yet. A heading that would stand alone at the foot of a page, with its first
    line or table row on the next, moves there with it."""
    n, parts, last = 0, [], 0
    for m in re.finditer(r"<h[23]>", body):                               # each heading, or two in a row, and the first text under it
        if m.start() < last:
            continue
        under = re.compile(r"<(?:td|p|li)(?=[ >])").search(body, m.end())
        if not under:
            break
        n += 1
        parts += [body[last:m.end() - 1], f' id="head{n}">', body[m.end():under.end()], f' id="under{n}"']
        last = under.end()
    body = "".join(parts) + body[last:]
    for _ in range(40):
        doc, at = _layout(body, landscape)
        k = next((k for k in range(1, n + 1) if at.get(f"head{k}", 0) != at.get(f"under{k}", at.get(f"head{k}", 0))), 0)
        if not k:
            break
        body = body.replace(f' id="head{k}"', ' class="brk"', 1)
    return doc


def _layout(body, landscape):
    """The pages, and the page each marked heading and first line landed on."""
    import pymupdf
    rect = pymupdf.paper_rect("letter-l" if landscape else "letter")
    story = pymupdf.Story(html=f"<body>{body}</body>", user_css=CSS)
    buf = io.BytesIO()
    w = pymupdf.DocumentWriter(buf)
    more, page, at = 1, 0, {}

    def seen(p):
        if p.id and p.open_close & 1:
            at.setdefault(p.id, page)
    while more:
        dev = w.begin_page(rect)
        more, _ = story.place(rect + (48, 44, -48, -48))
        story.element_positions(seen)
        story.draw(dev)
        w.end_page()
        page += 1
    w.close()
    return pymupdf.open("pdf", buf.getvalue()), at


def _stamp(doc, footers, title):
    """The footer line and "Page i of n" on every page. footers is one line, or a list with one line per page."""
    import pymupdf
    n = doc.page_count
    for i, page in enumerate(doc):
        rect = page.rect
        y = rect.height - 26
        f = footers[i] if isinstance(footers, list) else footers
        page.insert_text((48, y), f[:150], fontsize=7, color=(0.37, 0.42, 0.46))
        t = f"Page {i + 1} of {n}"
        page.insert_text((rect.width - 48 - pymupdf.get_text_length(t, fontsize=7), y), t, fontsize=7, color=(0.37, 0.42, 0.46))
    doc.set_metadata({"producer": "Bidline Offline", "creator": "Bidline Offline", "title": title[:120]})
    return doc.tobytes(garbage=3, deflate=True)


def _render(body, footer, landscape=False):
    return _stamp(_place(body, landscape), footer, footer)


def _table(head, rows, num_cols=(), widths=None, total=None):
    hs = "".join(f'<th class="{"n" if i in num_cols else ""}"{f" width={widths[i]}" if widths else ""}>{e(h)}</th>' for i, h in enumerate(head))
    body = "".join("<tr>" + "".join(f'<td class="{"n" if i in num_cols else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    if total:
        body += '<tr class="tot">' + "".join(f'<td class="{"n" if i in num_cols else ""}">{c}</td>' for i, c in enumerate(total)) + "</tr>"
    return f"<table><tr>{hs}</tr>{body}</table>"


def _ul(items):
    items = [x for x in items if str(x).strip()]
    return "<ul>" + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>" if items else ""


_NOUNS = {"house": "House", "apartments": "Apartment building", "hotel": "Hotel", "office": "Office building", "store": "Store", "restaurant": "Restaurant", "industrial": "Warehouse or shop",
          "health": "Medical building", "school": "School", "lab": "Laboratory", "safety": "Police or fire station", "recreation": "Community building", "garage": "Vehicle garage", "parking": "Parking garage"}


def _work_named(p):
    """What a proposal calls the work. A project of the kind "building" can be anything from a house to a school; the other builds
    this estimate covers are fit-outs."""
    if p["info"].get("kind") != "building":
        return "Interior fit-out"
    import finish
    kind = finish.kind_of(p)
    if finish.remodel(p):
        return "Remodeling work"
    return {"fitout": "Interior fit-out", "house": "House", "shed": "Warehouse or shop"}.get(kind) or _NOUNS.get(p["info"].get("sub_type")) or "Building"


def _own_dates(p):
    """(weeks, whether the start date is only what a new project began with) for a building whose schedule nobody typed: the weeks its
    floor area asks for (finish.py), not the 12 a new project starts with. (None, False) for the others."""
    if p["info"].get("kind") != "building":
        return None, False
    import engine
    import finish
    return finish.weeks_of(p), engine.start_guessed(p)


def proposal_defaults(p):
    """What the proposal form starts with (the saved values win)."""
    co, b, B = store.get_company(), billing(p), estimate_basis(p)
    pr = b["proposal"]
    info = p["info"]
    start = _date(B.get("start") or info.get("start_date"))
    dur = _num(info.get("duration_weeks"))
    if not (pr.get("schedule") or B.get("schedule_text")) and p.get("takeoff"):
        weeks, guessed = _own_dates(p)
        dur, start = weeks or dur, None if guessed else start
    sched = pr.get("schedule") or B.get("schedule_text") or (
        (f"Start {_fmt_long(start)}" if start else "Start on notice to proceed")
        + (f"; completion {B['finish']}" if B.get("finish") else (f"; about {dur:g} weeks of field work" if dur and B["build"] != "datacenter" else ""))
        + (". Dates assume notice to proceed, permits and site access by the start date." if start else "."))
    r = _num(b["contract"].get("retainage_pct"), 10)
    terms = int(_num(b["contract"].get("terms_days"), 30))
    pay = pr.get("payment_terms") or B.get("payment_text") or co.get("payment_terms") or (
        f"Monthly progress billing against the schedule of values; payment due {terms} days from the invoice date. "
        f"Retainage of {r:g}% is withheld from each payment and released at substantial completion. Changes are priced and approved in writing before the work proceeds.")
    return {"scope": pr.get("scope") or B["scope"], "inclusions": pr.get("inclusions") or "\n".join(B["inclusions"]),
            "exclusions": pr.get("exclusions") or "\n".join(B["exclusions"]),
            "clarifications": pr.get("clarifications") or "\n".join(B["assumptions"]), "schedule": sched, "payment_terms": pay,
            "allowances": B["allowances"] if pr.get("allowances") is None else pr["allowances"],
            "alternates": pr.get("alternates") or B["alternates"], "unit_prices": pr.get("unit_prices") or []}


def _proposal_html(p):
    if wallquote.in_use(p) and not p["info"].get("bid_trade"):
        return wallquote.proposal_html(p)
    co, b, B = store.get_company(), billing(p), estimate_basis(p)
    pr, cl, info = b["proposal"], b["client"], p["info"]
    D = proposal_defaults(p)
    total = B["total"]
    pdate = _date(pr.get("date"), dt.date.today())
    valid = int(_num(pr.get("valid_days"), 30))
    intro = co.get("proposal_intro") or (
        f"{co.get('name') or 'We'} {'is' if co.get('name') else 'are'} pleased to submit this proposal to furnish the labor, materials, "
        f"equipment and supervision for the work described below at {info.get('name')}{', ' + info['location'] if info.get('location') else ''}.")
    body = [_letterhead(co, "PROPOSAL", f"No. {pr.get('number')} · {_fmt_long(pdate)}"),
            f'<table class="kv"><tr><td width="50%" style="border:none"><b>To</b><br/>{_client_block(cl)}</td>'
            f'<td width="50%" style="border:none"><b>Project</b><br/>{e(info.get("name"))}<br/>{e(info.get("location") or "")}'
            f'<br/><span class="muted">Valid until {_fmt_long(pdate + dt.timedelta(days=valid))}</span></td></tr></table>',
            f"<p>{e(intro)}</p>",
            "<h2>Scope of work</h2>", f"<p>{e(D['scope'])}</p>",
            "<h2>Base bid</h2>",
            f'<div class="box"><div class="big">{money(total)}</div><div>{e(money_words(total))}</div>'
            f'<div class="small muted">Lump sum for the scope above{", including the allowances listed" if D["allowances"] else ""}. Sales tax is '
            f'{"included where it applies to materials" if B["build"] != "datacenter" else "carried as the estimate states"}.</div></div>']
    if pr.get("show_breakdown", True) and B["lines"]:
        rows = [[e(x["code"]), e(x["desc"]), money(x["amount"], False), pct(x["amount"] / total) if total else ""] for x in B["lines"]]
        body += ["<h3>Price breakdown</h3>", _table(["Code", "Description", "Amount", "Share"], rows, num_cols=(2, 3),
                                                     total=["", "Base bid", money(sum(x["amount"] for x in B["lines"]), False), "100.0%"])]
    if D["alternates"]:
        rows = [[e(a.get("desc")), ("Add " if _num(a.get("amount")) >= 0 else "Deduct ") + money(abs(_num(a.get("amount"))), False)] for a in D["alternates"]]
        body += ["<h2>Alternates</h2>", '<p class="small muted">Not included in the base bid. Each alternate adds to or deducts from the base bid if accepted in writing.</p>',
                 _table(["Alternate", "Price"], rows, num_cols=(1,))]
    if D["unit_prices"]:
        rows = [[e(u.get("desc")), e(u.get("unit")), money(u.get("price"))] for u in D["unit_prices"]]
        body += ["<h2>Unit prices</h2>", '<p class="small muted">For added or deleted quantities, installed, including overhead and profit.</p>',
                 _table(["Item", "Unit", "Price"], rows, num_cols=(2,))]
    if D["allowances"]:
        rows = [[e(a.get("desc")), money(a.get("amount"), False)] for a in D["allowances"]]
        body += ["<h2>Allowances included in the base bid</h2>",
                 '<p class="small muted">Allowances are reconciled against actual cost; the difference is added or credited by change order.</p>',
                 _table(["Allowance", "Amount"], rows, num_cols=(1,), total=["Total allowances", money(sum(_num(a.get("amount")) for a in D["allowances"]), False)])]
    for title, key in (("Inclusions", "inclusions"), ("Exclusions", "exclusions"), ("Clarifications and assumptions", "clarifications")):
        items = _lines_text(D[key])
        if items:
            body += [f"<h2>{title}</h2>", _ul(items)]
    body += ["<h2>Schedule</h2>", f"<p>{e(D['schedule'])}</p>", "<h2>Payment terms</h2>", f"<p>{e(D['payment_terms'])}</p>",
             f"<p>This proposal is valid for {valid} days from the date above. Once accepted it becomes part of the contract between the parties.</p>",
             "<h2>Acceptance</h2>",
             "<p>The prices, scope and terms above are accepted. The contractor is authorized to do the work as described.</p>",
             '<table class="sig"><tr>'
             f'<td width="50%"><b>{e(co.get("name") or "Contractor")}</b><br/><br/>By: ______________________________<br/>'
             f'Name: {e(co.get("contact") or "__________________________")}<br/>Title: {e(co.get("title") or "___________________________")}<br/>Date: ___________________________</td>'
             f'<td width="50%"><b>{e(cl.get("name") or "Owner / client")}</b><br/><br/>Accepted by: _______________________<br/>Name: ___________________________<br/>'
             'Title: ____________________________<br/>Date: ____________________________</td></tr></table>']
    foot = f"{co.get('name') or 'Proposal'} · Proposal {pr.get('number')} · {info.get('name')}"
    return "".join(body), foot


def proposal(p):
    return _render(*_proposal_html(p))


def _estimate_html(p):
    co, b, B = store.get_company(), billing(p), estimate_basis(p)
    cl, info = b["client"], p["info"]
    total = B["total"]
    mw = 0.0
    if B["build"] == "datacenter":
        mw = _num(((p.get("dc_state") or {}).get("summary") or {}).get("mw"))
    body = [_letterhead(co, "ESTIMATE SUMMARY", f"{_fmt_long(dt.date.today())}"),
            f'<table class="kv"><tr><td width="50%" style="border:none"><b>Prepared for</b><br/>{_client_block(cl)}</td>'
            f'<td width="50%" style="border:none"><b>Project</b><br/>{e(info.get("name"))}<br/>{e(info.get("location") or "")}<br/>'
            f'<span class="muted">{e(B["estimator"])}{", saved " + e(B["saved"]) if B["saved"] else ""}</span></td></tr></table>']
    m = B["metrics"]
    if m:
        cells = "".join(f'<td width="25%" style="border:none"><div class="small muted">{e(k)}</div><div style="font-size:11.5pt;font-weight:bold">{e(v)}</div></td>'
                        + ("</tr><tr>" if (i % 4 == 3 and i < len(m) - 1) else "") for i, (k, v) in enumerate(m))
        body.append(f'<div class="box"><table><tr>{cells}</tr></table></div>')
    if B["lines"]:
        head = ["Code", "Section / division", "Amount", "Share"] + (["Per MW"] if mw else [])
        rows = [[e(x["code"]), e(x["desc"]), money(x["amount"], False), pct(x["amount"] / total) if total else ""]
                + ([money(x["amount"] / mw, False)] if mw else []) for x in B["lines"]]
        tot = ["", "Total", money(sum(x["amount"] for x in B["lines"]), False), "100.0%"] + ([money(total / mw, False)] if mw else [])
        body += ["<h2>Estimate by section</h2>", _table(head, rows, num_cols=(2, 3, 4), total=tot)]
    if B["allowances"]:
        body += ["<h2>Allowances carried</h2>", _table(["Allowance", "Amount"], [[e(a["desc"]), money(a["amount"], False)] for a in B["allowances"]], num_cols=(1,),
                                                       total=["Total", money(sum(a["amount"] for a in B["allowances"]), False)])]
    if B["alternates"]:
        body += ["<h2>Alternates (not in the total)</h2>",
                 _table(["Alternate", "Net add / (deduct)"], [[e(a["desc"]), money(a["amount"], False)] for a in B["alternates"]], num_cols=(1,))]
    if B["bench"]:
        rows = [[e(x.get("label")), e(x.get("ours")), e(x.get("theirs")), e(x.get("delta")), e(x.get("note"))] for x in B["bench"]]
        srcs = sorted({(x.get("source"), x.get("url")) for x in B["bench"] if x.get("source")})
        body += ['<h2 class="brk">Cost check against published benchmarks</h2>',
                 _table(["Measure", "This estimate", "Published", "Difference", "Reading"], rows),
                 '<p class="small muted">Published figures are market averages with their own scope definitions; use them as a sense check, not a price. Sources: '
                 + "; ".join(f"{e(s)} ({e(u)})" for s, u in srcs) + ".</p>"]
    for title, items in (("Basis and assumptions", B["assumptions"]), ("Inclusions", B["inclusions"]), ("Exclusions", B["exclusions"])):
        if items:
            body += [f"<h2>{title}</h2>", _ul(items[:40])]
    foot = f"{co.get('name') or 'Estimate'} · Estimate summary · {info.get('name')}"
    return "".join(body), foot


def estimate_summary(p):
    return _render(*_estimate_html(p))


def _bid_body(p, cover=True):
    """The bid form: bidder, base bid in figures and words, alternates, unit prices, allowances, addenda received,
    completion, and the signature block. With cover=True a cover sheet listing the package comes first."""
    co, b, B = store.get_company(), billing(p), estimate_basis(p)
    pr, cl, info = b["proposal"], b["client"], p["info"]
    D = proposal_defaults(p)
    total = B["total"]
    pdate = _date(pr.get("date"), dt.date.today())
    adds = (p.get("docs") or {}).get("addenda") or []
    body = []
    if cover:
        contents = ["Bid form", "Proposal letter: scope, price, inclusions, exclusions, clarifications, schedule and terms", "Estimate summary"]
        body += [_letterhead(co, "BID SUBMISSION", _fmt_long(pdate)),
                 f'<div style="margin:60pt 0 18pt 0"><div class="muted">Bid for</div><div style="font-size:22pt;font-weight:bold;color:#1B3A4B">{e(info.get("name"))}</div>'
                 f'<div style="font-size:12pt">{e(info.get("location") or "")}</div></div>',
                 f'<table class="kv"><tr><td width="50%" style="border:none"><b>Submitted to</b><br/>{_client_block(cl)}</td>'
                 f'<td width="50%" style="border:none"><b>Submitted by</b><br/>{e(co.get("name") or "Bidder")}<br/>{e(co.get("contact") or "")}'
                 f'{"<br/>" + e(co.get("phone")) if co.get("phone") else ""}{"<br/>" + e(co.get("email")) if co.get("email") else ""}'
                 f'{"<br/>License " + e(co.get("license")) if co.get("license") else ""}</td></tr></table>',
                 f'<div class="box"><div class="small muted">Base bid</div><div class="big">{money(total)}</div><div>{e(money_words(total))}</div></div>',
                 "<h2>This package</h2>", "<ol>" + "".join(f"<li>{e(x)}</li>" for x in contents) + "</ol>",
                 '<div style="page-break-after:always"></div>']
    body += [_letterhead(co, "BID FORM", _fmt_long(pdate)),
             f'<p>To: {e(cl.get("name") or "the Owner")}. The undersigned bidder, having examined the bid documents{" and the addenda listed below" if adds else ""} and the site, '
             f'proposes to furnish all labor, materials, equipment and supervision for the work at {e(info.get("name"))}{", " + e(info.get("location")) if info.get("location") else ""} for:</p>',
             "<h2>Base bid</h2>",
             f'<div class="box"><div class="big">{money(total)}</div><div>{e(money_words(total))}</div>'
             f'<div class="small muted">Lump sum{", including the allowances listed below" if D["allowances"] else ""}.</div></div>']
    if D["alternates"]:
        rows = [[f"{i + 1}", e(a.get("desc")), ("Add " if _num(a.get("amount")) >= 0 else "Deduct ") + money(abs(_num(a.get("amount"))), False)] for i, a in enumerate(D["alternates"])]
        body += ["<h2>Alternates</h2>", _table(["No.", "Alternate", "Add / (deduct)"], rows, num_cols=(2,))]
    if D["unit_prices"]:
        rows = [[e(u.get("desc")), e(u.get("unit")), money(u.get("price"))] for u in D["unit_prices"]]
        body += ["<h2>Unit prices</h2>", _table(["Item", "Unit", "Price"], rows, num_cols=(2,))]
    if D["allowances"]:
        rows = [[e(a.get("desc")), money(a.get("amount"), False)] for a in D["allowances"]]
        body += ["<h2>Allowances included in the base bid</h2>", _table(["Allowance", "Amount"], rows, num_cols=(1,),
                                                                       total=["Total allowances", money(sum(_num(a.get("amount")) for a in D["allowances"]), False)])]
    rows = [[e(a.get("set") or f"Addendum {i + 1}"), e(a.get("file") or ""), "Received"] for i, a in enumerate(adds)] or [["Addendum No. ____", "", "Date received: __________"]] * 3
    body += ["<h2>Addenda received</h2>", _table(["Addendum", "Document", "Acknowledged"], rows),
             "<h2>Completion</h2>", f"<p>{e(D['schedule'])}</p>",
             "<h2>Bid conditions</h2>",
             _ul([f"This bid remains open for {int(_num(pr.get('valid_days'), 30))} days from the bid date.",
                  "Exclusions, clarifications and payment terms are as stated in the attached proposal letter, which forms part of this bid.",
                  "Bid security, bonds and insurance are provided as the bid documents require."]),
             '<table class="sig"><tr>'
             f'<td width="50%"><b>Bidder: {e(co.get("name") or "_______________________")}</b><br/><br/>By: ______________________________<br/>'
             f'Name: {e(co.get("contact") or "__________________________")}<br/>Title: {e(co.get("title") or "___________________________")}<br/>Date: {_fmt_long(pdate)}</td>'
             f'<td width="50%"><b>Bidder information</b><br/><br/>{e(co.get("street") or "")}<br/>{e(" ".join(x for x in [co.get("city") and co["city"] + ",", co.get("state"), co.get("zip")] if x))}'
             f'<br/>{e(co.get("phone") or "")}<br/>{"License " + e(co.get("license")) if co.get("license") else "License: ____________________"}</td></tr></table>']
    return "".join(body)


def bid_form(p):
    co, info = store.get_company(), p["info"]
    return _render(_bid_body(p, cover=False), f"{co.get('name') or 'Bid'} · Bid form · {info.get('name')}")


def bid_package(p):
    """One PDF to submit: the cover sheet and bid form, then the proposal letter, then the estimate summary,
    numbered straight through."""
    import pymupdf
    co, info = store.get_company(), p["info"]
    parts = [(_bid_body(p, cover=True), f"{co.get('name') or 'Bid'} · Bid submission · {info.get('name')}"), _proposal_html(p), _estimate_html(p)]
    out, foots = pymupdf.open(), []
    for body, foot in parts:
        d = _place(body)
        out.insert_pdf(d)
        foots += [foot] * d.page_count
    return _stamp(out, foots, f"Bid submission · {info.get('name')}")


def invoice(p, n):
    co, b = store.get_company(), billing(p)
    cl, info, ct = b["client"], p["info"], b["contract"]
    A = calc_app(p, n)
    S, rows = A["summary"], A["rows"]
    app = _app(b, n)
    summary_rows = [("1. Original contract sum", S["original"]), ("2. Net change by approved change orders", S["net_co"]),
                    ("3. Contract sum to date (1 + 2)", S["contract"]), ("4. Total completed and stored to date", S["completed"]),
                    (f"5. Retainage: {S['ret_pct'] * 100:g}% of completed work, {S['ret_stored_pct'] * 100:g}% of stored material", S["retainage"]),
                    ("6. Total earned less retainage (4 − 5)", S["earned"]), ("7. Less previous payment applications (line 6 of the last application)", S["prev_certs"]),
                    ("8. CURRENT PAYMENT DUE (6 − 7)", S["due"]), ("9. Balance to finish, including retainage (3 − 6)", S["balance"])]
    srows = "".join(f'<tr{" class=tot" if k.startswith("8.") else ""}><td width="78%">{e(k)}</td><td width="22%" class="n">{money(v)}</td></tr>' for k, v in summary_rows)
    body = [_letterhead(co, "PROGRESS INVOICE", f"Invoice {S['invoice_no']} · Application {S['no']}"),
            '<table class="kv"><tr>'
            f'<td width="34%" style="border:none"><b>Bill to</b><br/>{_client_block(cl)}</td>'
            f'<td width="33%" style="border:none"><b>Project</b><br/>{e(info.get("name"))}<br/>{e(info.get("location") or "")}<br/>'
            f'Contract {e(ct.get("number") or "—")}{" dated " + _long(ct["date"]) if ct.get("date") else ""}</td>'
            f'<td width="33%" style="border:none"><b>Invoice {e(S["invoice_no"])}</b><br/>Application no. {S["no"]} · period to {_long(S["period_to"])}<br/>'
            f'Invoice date {_long(S["date"])}<br/>Due {_long(S["due_date"])} (net {S["terms_days"]} days)</td></tr></table>',
            f'<div class="box"><table><tr><td width="40%" style="border:none"><div class="small muted">Amount due this application</div>'
            f'<div class="big">{money(S["due"])}</div></td><td width="60%" style="border:none;vertical-align:bottom"><div class="small">{e(money_words(S["due"]))}</div>'
            f'<div class="small muted">Billed this period {money(S["gross_this"])} less retainage {money(S["ret_this"])}.</div></td></tr></table></div>',
            "<h2>Application for payment</h2>",
            f"<table>{srows}</table>",
            '<p class="small" style="margin-top:8pt">The contractor certifies that the work billed on this application has been performed as the contract documents require, '
            'that payments received on earlier applications have been applied to the work they covered, and that the amount above is now due.</p>',
            f'<p class="small">Contractor: {e(co.get("name") or "")} &nbsp;&nbsp; By: _____________________________ &nbsp;&nbsp; Date: ____________'
            f'{" &nbsp;&nbsp; " + e(co.get("contact")) if co.get("contact") else ""}{", " + e(co.get("title")) if co.get("title") else ""}</p>']
    if app and app.get("notes"):
        body.append(f'<p class="small"><b>Notes:</b> {e(app["notes"])}</p>')
    head = ["Item", "Description of work", "Scheduled value", "From previous applications", "This period", "Materials stored now",
            "Completed & stored to date", "%", "Balance to finish", "Retainage"]
    trs = [[str(x["item"]), e((x["code"] + " ").lstrip() + x["desc"]), money(x["value"]), money(x["prev"]), money(x["this"]), money(x["stored"]),
            money(x["total"]), f"{x['pct'] * 100:.1f}%", money(x["balance"]), money(x["retainage"])] for x in rows]
    tot = ["", "Totals", money(sum(x["value"] for x in rows)), money(sum(x["prev"] for x in rows)), money(sum(x["this"] for x in rows)),
           money(sum(x["stored"] for x in rows)), money(S["completed"]), f"{(S['completed'] / S['contract'] * 100) if S['contract'] else 0:.1f}%",
           money(S["contract"] - S["completed"]), money(S["retainage"])]
    body += ['<h2 class="brk">Continuation sheet — application ' + str(S["no"]) + ", period to " + _long(S["period_to"]) + "</h2>",
             _table(head, trs, num_cols=(2, 3, 4, 5, 6, 7, 8, 9), total=tot,
                    widths=["4%", "22%", "10%", "10%", "9%", "8%", "10%", "5%", "11%", "11%"]),
             '<p class="small muted">Approved change orders are billed on their own lines after the schedule of values.</p>']
    foot = f"{co.get('name') or 'Invoice'} · Invoice {S['invoice_no']} · {info.get('name')}"
    return _render("".join(body), foot, landscape=True)


def change_order(p, cid):
    co, b = store.get_company(), billing(p)
    cl, info, ct = b["client"], p["info"], b["contract"]
    C = next((c for c in p.get("cos") or [] if c["id"] == cid), None)
    if C is None:
        raise KeyError("No such change order")
    original = _c(sum(_num(l["value"]) for l in sov_lines(p))) or estimate_basis(p)["total"]
    prior = _c(sum(_num(c.get("total")) for c in p.get("cos") or [] if str(c.get("status")).lower() == "approved" and c["no"] < C["no"]))
    amt = _c(C.get("total"))
    before = _c(original + prior)
    body = [_letterhead(co, "CHANGE ORDER", f"No. {C['no']} · {_long(C.get('created') or _today())}"),
            '<table class="kv"><tr>'
            f'<td width="50%" style="border:none"><b>Owner / client</b><br/>{_client_block(cl)}</td>'
            f'<td width="50%" style="border:none"><b>Project</b><br/>{e(info.get("name"))}<br/>{e(info.get("location") or "")}<br/>'
            f'Contract {e(ct.get("number") or "—")}{" dated " + _long(ct["date"]) if ct.get("date") else ""}<br/>Status: {e(C.get("status", "pending"))}</td></tr></table>',
            f"<h2>{e(C.get('title', 'Change'))}</h2>"]
    if C.get("description"):
        body.append(f"<p>{e(C['description'])}</p>")
    if C.get("reason"):
        body.append(f'<p class="small"><b>Reason:</b> {e(C["reason"])}</p>')
    lines = [l for l in C.get("lines") or [] if _num(l.get("qty"))]
    if lines:
        rows = [[e(l.get("code")), e(l.get("note") or ""), f"{_num(l.get('qty')):,.2f}", money(_num(l.get("mat_unit")) + _num(l.get("lab_unit"))), money(l.get("total"))] for l in lines]
        body += ["<h3>Pricing</h3>", _table(["Item", "Note", "Quantity", "Unit price", "Amount"], rows, num_cols=(2, 3, 4))]
    det = [("Direct cost", C.get("direct")), ("Sales tax on material", C.get("tax"))] if lines else [("Sales tax on material", C.get("tax"))]
    if _num(C.get("sub")):
        det.append((f"Subcontractors' overhead and profit ({_num(C.get('sub_pct')):g}%)", C.get("sub")))
    if _num(C.get("lump")):
        det.insert(0, ("Lump sum" + (f" ({C['lump_note']})" if C.get("lump_note") else ""), C.get("lump")))
    mk = _num(C.get("markup_pct"))
    rows = [[e(k), money(v)] for k, v in det if _num(v)]
    if mk:
        rows.append([f"Overhead and profit ({mk:g}%)", money(amt - _num(C.get("direct")) - _num(C.get("tax")) - _num(C.get("sub")))])
    body += [_table(["", "Amount"], rows, num_cols=(1,), total=["This change order", money(amt)])] if rows else []
    body += ["<h2>Contract sum and time</h2>",
             "<table>" + "".join(f'<tr{" class=tot" if k.startswith("New") else ""}><td>{e(k)}</td><td class="n">{v}</td></tr>' for k, v in [
                 ("Original contract sum", money(original)), ("Net change by previously approved change orders", money(prior)),
                 ("Contract sum before this change order", money(before)),
                 (f"This change order {'increases' if amt >= 0 else 'decreases'} the contract sum by", money(abs(amt))),
                 ("New contract sum including this change order", money(before + amt)),
                 ("Change in contract time", f"{_num(C.get('days')):+g} calendar days" if _num(C.get("days")) else "None")]) + "</table>",
             "<p>The change described above is agreed. The amounts and time shown are full compensation for it, including all "
             "direct and indirect costs, overhead and profit, unless noted otherwise above.</p>",
             '<table class="sig"><tr>'
             f'<td width="50%"><b>Contractor: {e(co.get("name") or "")}</b><br/><br/>By: ______________________________<br/>'
             f'Name: {e(co.get("contact") or "")}<br/>Date: ___________________________</td>'
             f'<td width="50%"><b>Owner / client: {e(cl.get("name") or "")}</b><br/><br/>By: ______________________________<br/>Name: ___________________________<br/>'
             'Date: ___________________________</td></tr></table>']
    foot = f"{co.get('name') or 'Change order'} · Change order {C['no']} · {info.get('name')}"
    return _render("".join(body), foot)


# ------------------------------------------------------------------ QuickBooks
QBO_ROW_LIMIT, QBO_INVOICE_LIMIT = 1000, 100


def _qb_text(s, n=4000):
    return re.sub(r"[\t\r\n]+", " ", str(s or "")).replace('"', "'").strip()[:n]


def item_name(p, line):
    """A QuickBooks product/service name for a billing line: no colons (QuickBooks reads them as sub-items), 31 characters
    at most so QuickBooks Desktop takes it too, prefix from the company profile."""
    pre = str(store.get_company().get("qb_item_prefix") or "")
    if line.get("kind") == "co" or str(line.get("id", "")).startswith("CO:"):
        base = f"{line['code']} {line['desc'].split(': ', 1)[-1]}"
    else:
        base = f"{line['code']} {line['desc']}" if line.get("code") else line["desc"]
    s = re.sub(r"\s+", " ", (pre + base).replace(":", "-")).strip()
    if len(s) > 31:              # cut at a word, not mid-word: "07 Thermal & Moisture Protection" -> "07 Thermal & Moisture"
        out = ""
        for w in s.split(" "):
            if len(out) + len(w) + (1 if out else 0) > 31:
                break
            out = (out + " " + w).strip()
        s = (out.rstrip(" &/,-·") if len(out) >= 12 else s[:31]).strip()
    return s or "Progress billing"


def _need_client(p):
    cl = billing(p)["client"]
    if not str(cl.get("name") or "").strip():
        raise ValueError("Enter the client's name under Client first: QuickBooks needs a customer.")
    return cl


def _csv(rows):
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\r\n")
    for r in rows:
        w.writerow(r)
    return f.getvalue().encode("utf-8-sig")


def qbo_customers(p):
    cl = _need_client(p)
    return _csv([["Name", "Company", "Email", "Phone", "Street", "City", "State", "ZIP", "Country"],
                 [_qb_text(cl.get("name"), 100), _qb_text(cl.get("name"), 100), _qb_text(cl.get("email"), 100), _qb_text(cl.get("phone"), 30),
                  _qb_text(cl.get("street"), 100), _qb_text(cl.get("city"), 50), _qb_text(cl.get("state"), 20), _qb_text(cl.get("zip"), 20), "USA"]])


def qbo_items(p):
    co = store.get_company()
    acct = _qb_text(co.get("qb_income_account") or "Construction Income", 100).replace(":", " ")
    rows = [["Product/Service Name", "Sales Description", "SKU", "Type", "Sales Price / Rate", "Income Account"]]
    seen = set()
    for l in billing_lines(p):
        n = item_name(p, l)
        if n in seen:
            continue
        seen.add(n)
        rows.append([n, _qb_text(l["desc"], 4000), _qb_text(l.get("code"), 100), "Service", f"{_c(l['value']):.2f}", acct])
    return _csv(rows)


def qbo_invoices(p, nos=None):
    """One invoice per application; each line is that line's amount this period net of retainage."""
    cl = _need_client(p)
    b = billing(p)
    co = store.get_company()
    apps = sorted(int(a["no"]) for a in b["apps"] if nos is None or int(a["no"]) in nos)
    if not apps:
        raise ValueError("Add a payment application first.")
    if len(apps) > QBO_INVOICE_LIMIT:
        raise ValueError(f"QuickBooks Online imports at most {QBO_INVOICE_LIMIT} invoices at a time; export fewer applications.")
    rows = [["InvoiceNo", "Customer", "InvoiceDate", "DueDate", "Terms", "Memo", "Item(Product/Service)", "ItemDescription",
             "ItemQuantity", "ItemRate", "ItemAmount", "Taxable"]]
    for n in apps:
        A = calc_app(p, n)
        S = A["summary"]
        if S["due"] <= 0:
            continue
        memo = (f"Application {n}, period to {_mdY(S['period_to'])}: billed {money(S['gross_this'])} less retainage {money(S['ret_this'])}"
                f" ({S['ret_pct'] * 100:g}%). Contract {b['contract'].get('number') or ''}".strip())
        lines = [x for x in A["rows"] if abs(x["net_this"]) >= 0.005]
        if any(x["net_this"] < 0 for x in lines):     # QuickBooks Online refuses negative lines: bill the net in one line
            lines = [{"id": "L", "code": "", "desc": f"Progress billing, application {n} (net of retainage)", "net_this": S["due"], "kind": "sov"}]
        for x in lines:
            amt = f"{x['net_this']:.2f}"
            rows.append([S["invoice_no"], _qb_text(cl["name"], 100), _mdY(S["date"]), _mdY(S["due_date"]), _qb_text(co.get("qb_terms") or f"Net {S['terms_days']}", 30),
                         _qb_text(memo, 1000), item_name(p, x), _qb_text(f"{x['desc']} — this period, net of {S['ret_pct'] * 100:g}% retainage", 4000),
                         "1", amt, amt, "N"])
    if len(rows) - 1 > QBO_ROW_LIMIT:
        raise ValueError(f"QuickBooks Online imports at most {QBO_ROW_LIMIT} invoice lines at a time ({len(rows) - 1} here); export fewer applications.")
    if len(rows) == 1:
        raise ValueError("No application has an amount due yet.")
    return _csv(rows)


def _iif_row(*cells):
    return "\t".join(_qb_text(c, 200) for c in cells)


def qbd_iif(p, include_accounts=True, include_estimate=True, nos=None):
    """QuickBooks Desktop import file (File > Utilities > Import > IIF Files)."""
    cl = _need_client(p)
    co, b = store.get_company(), billing(p)
    inc = (co.get("qb_income_account") or "Construction Income").strip()
    ar = (co.get("qb_ar_account") or "Accounts Receivable").strip()
    retacct = (co.get("qb_retainage_account") or "Retainage Receivable").strip()
    city = " ".join(x for x in [cl.get("city") and cl["city"] + ",", cl.get("state"), cl.get("zip")] if x)
    L = []
    if include_accounts:
        L += [_iif_row("!ACCNT", "NAME", "ACCNTTYPE", "DESC"), _iif_row("ACCNT", inc, "INC", "Contract revenue"),
              _iif_row("ACCNT", retacct, "OCASSET", "Retainage withheld by customers")]
    L += [_iif_row("!CUST", "NAME", "BADDR1", "BADDR2", "BADDR3", "PHONE1", "EMAIL", "CONT1"),
          _iif_row("CUST", cl["name"], cl["name"], cl.get("street"), city, cl.get("phone"), cl.get("email"), cl.get("contact"))]
    lines = billing_lines(p)
    L += [_iif_row("!INVITEM", "NAME", "INVITEMTYPE", "DESC", "ACCNT", "PRICE")]
    seen = set()
    for l in lines:
        n = item_name(p, l)
        if n not in seen:
            seen.add(n)
            L.append(_iif_row("INVITEM", n, "SERV", l["desc"], inc, f"{_c(l['value']):.2f}"))
    L.append(_iif_row("INVITEM", "Retainage", "OTHC", "Retainage withheld", retacct, "0"))
    L += [_iif_row("!TRNS", "TRNSID", "TRNSTYPE", "DATE", "ACCNT", "NAME", "CLASS", "AMOUNT", "DOCNUM", "MEMO", "CLEAR", "TOPRINT",
                   "ADDR1", "ADDR2", "ADDR3", "DUEDATE", "TERMS"),
          _iif_row("!SPL", "SPLID", "TRNSTYPE", "DATE", "ACCNT", "NAME", "CLASS", "AMOUNT", "DOCNUM", "MEMO", "CLEAR", "QNTY", "PRICE",
                   "INVITEM", "TAXABLE"),
          _iif_row("!ENDTRNS")]
    info = p["info"]
    if include_estimate:
        sov = [l for l in lines if l["kind"] == "sov" and _c(l["value"])]
        tot = _c(sum(_c(l["value"]) for l in sov))
        if tot:
            d = _mdY(b["proposal"].get("date") or _today())
            docnum = (str(b["contract"].get("invoice_prefix") or "") + "EST")[-11:]
            L.append(_iif_row("TRNS", "", "ESTIMATE", d, "Estimates", cl["name"], "", f"{tot:.2f}", docnum, f"Estimate for {info.get('name')}",
                              "N", "N", cl["name"], cl.get("street"), city, "", ""))
            for l in sov:
                v = _c(l["value"])
                L.append(_iif_row("SPL", "", "ESTIMATE", d, inc, cl["name"], "", f"{-v:.2f}", docnum, l["desc"], "N", "-1", f"{v:.2f}", item_name(p, l), "N"))
            L.append(_iif_row("ENDTRNS"))
    for a in sorted(b["apps"], key=lambda x: int(x["no"])):
        if nos is not None and int(a["no"]) not in nos:
            continue
        A = calc_app(p, a["no"])
        S = A["summary"]
        if abs(S["due"]) < 0.005 and abs(S["gross_this"]) < 0.005:
            continue
        d, due = _mdY(S["date"]), _mdY(S["due_date"])
        memo = f"Application {S['no']}, period to {_mdY(S['period_to'])} - {info.get('name')}"
        L.append(_iif_row("TRNS", "", "INVOICE", d, ar, cl["name"], "", f"{S['due']:.2f}", S["invoice_no"], memo, "N", "Y",
                          cl["name"], cl.get("street"), city, due, co.get("qb_terms") or f"Net {S['terms_days']}"))
        for x in A["rows"]:
            g = x["gross_this"]
            if abs(g) < 0.005:
                continue
            L.append(_iif_row("SPL", "", "INVOICE", d, inc, cl["name"], "", f"{-g:.2f}", S["invoice_no"], x["desc"], "N", "-1", f"{g:.2f}", item_name(p, x), "N"))
        rt = S["ret_this"]
        if abs(rt) >= 0.005:
            L.append(_iif_row("SPL", "", "INVOICE", d, retacct, cl["name"], "", f"{rt:.2f}", S["invoice_no"],
                              f"Retainage withheld {S['ret_pct'] * 100:g}%", "N", "-1", f"{-rt:.2f}", "Retainage", "N"))
        L.append(_iif_row("ENDTRNS"))
    return ("\r\n".join(L) + "\r\n").encode("cp1252", errors="replace")


def check(p):
    """What is missing before the documents can go out: a list of short messages (empty when ready)."""
    out = []
    co, b, B = store.get_company(), billing(p), estimate_basis(p)
    if not co.get("name"):
        out.append("Company profile: enter your company name (it heads every document).")
    if not b["client"].get("name"):
        out.append("Client: enter the client's name (QuickBooks needs a customer).")
    if not B["total"]:
        out.append({"datacenter": "Open the data center estimator from this project so its price is saved here.",
                    "gc": "Open the residential & commercial model from this project so its price is saved here.",
                    "framing": "Open FrameOps from this project and price the bid so its price is saved here.",
                    "geo": "Open the wall estimator from this project and price the walls so the bid is saved here."}.get(
            B["build"], "Read the drawings so the takeoff estimate has a price."))
    out += biditems.checks(p)
    sov = sov_lines(p)
    if sov and B["total"] and abs(sum(_num(l["value"]) for l in sov) - B["total"]) > 1:
        out.append(f"The schedule of values totals {money(sum(_num(l['value']) for l in sov), False)} but the estimate is {money(B['total'], False)}: "
                   "rebuild it from the estimate or adjust the lines.")
    return out
