"""Project controls: the logs and reports every project type shares (static/controls/, compiled from the owner's twelve
templates by ctlw/build_ctl_wb.py) — RFIs, submittals, change orders, pay applications, earned value and the WBS, bids and
procurement, insurance and risk, the punch list, closeout and lessons learned, and one status report across them.

The workbook's cells are the data: what the page saves is its list of changed cells ([["Sheet!A1", value], ...], like the
models). This module writes a new project's first entries — the project, the build's trades, parties and lists, and its
starting submittals, long-lead items, risks, work breakdown, checklists and lessons prompts (controls_seed.py) — and lets
Bidline add an RFI to the log and read the change orders and RFIs back for the forecast."""
import datetime as dt
import json
import os
import re

import billing
import controls_seed as CS
import store

SETUP = "Controls Setup"
# the setup tab's lists: (seed key, column, first row, rows)
LISTDEF = [("trades", "E", 6, 20), ("from", "F", 6, 10), ("to", "G", 6, 10), ("areas", "H", 6, 20), ("reasons", "I", 6, 10), ("risks", "J", 6, 12),
           ("lines", "K", 6, 17)]
SLOTS_PATH = os.path.join(store.STATIC_DIR, "controls", "slots.json")
_slots = None


def slots():
    global _slots
    if _slots is None:
        with open(SLOTS_PATH, encoding="utf-8") as f:
            _slots = json.load(f)
    return _slots


def xl_date(d):
    """an Excel date serial (the workbook's dates are numbers)"""
    if isinstance(d, str):
        try:
            d = dt.date.fromisoformat(d[:10])
        except ValueError:
            return None
    if isinstance(d, dt.datetime):
        d = d.date()
    return (d - dt.date(1899, 12, 30)).days if isinstance(d, dt.date) else None


def kind_label(kind):
    return store.all_kind_labels().get(kind or "retail", "Project")


def model_url(p):
    pid, kind = p["id"], p["info"].get("kind") or "retail"
    if store.is_dc(kind):
        return f"/datacenter/?pid={pid}"
    if store.is_gc(kind):
        return f"/gc/?pid={pid}"
    if store.is_framing(kind):
        return f"/framing/?pid={pid}#estimate"
    if store.is_store(kind):
        return f"/retail/?pid={pid}"
    if store.is_geo(kind):
        return f"/walls/?pid={pid}"
    return f"/#p/{pid}/overview"


def _client(p):
    return (((p.get("billing") or {}).get("client") or {}).get("name") or "").strip()


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return None


def _area(p):
    """the area the bid comparison divides by, from the project's model when it has one"""
    kind = p["info"].get("kind")
    if store.is_gc(kind):
        return _num(((p.get("gc_state") or {}).get("summary") or {}).get("gsf"))
    if store.is_geo(kind):
        return _num(((p.get("walls_state") or {}).get("summary") or {}).get("face SF"))
    if store.is_store(kind):
        return _num(((p.get("rs_state") or {}).get("summary") or {}).get("gla"))
    if store.is_framing(kind):
        return _num(((p.get("fr_state") or {}).get("summary") or {}).get("sf"))
    return None


def cost_lines(p, n=17):
    """the project's schedule of values from its model (billing.sov_lines), as at most n lines: the largest n-1 and the rest
    together, or None while the model has not been priced into more than one line"""
    try:
        rows = billing.sov_lines(p)
    except Exception:  # noqa: BLE001 — a project without a priced model
        return None
    rows = [r for r in rows if _num(r.get("value"))]
    if len(rows) < 2:
        return None
    if len(rows) > n:
        keep = rows[:n - 1]
        rest = sum(_num(r["value"]) or 0 for r in rows[n - 1:])
        rows = keep + [{"desc": f"Other ({len(rows) - n + 1} lines)", "value": rest}]
    return [(str(r.get("desc") or "")[:60], round(_num(r["value"]) or 0, 2)) for r in rows]


def estimate_lines(p):
    """[[address, value], ...] that put the model's schedule of values on the setup tab's cost lines and the pay application"""
    lines = cost_lines(p)
    if not lines:
        return []
    out = []
    for i in range(17):
        nm, val = lines[i] if i < len(lines) else (None, None)
        out.append([f"{SETUP}!K{6 + i}", nm])
        out.append([f"Pay Application!D{9 + i}", val])
    return out


def seed(p):
    """the first entries of a project's controls: the project itself, then its build's lists and starting entries"""
    info = p["info"]
    kind = info.get("kind") or "retail"
    build = store.build_of(kind)
    company = store.get_company()
    out = {}

    def put(addr, v):
        out[addr] = v

    put(f"{SETUP}!C6", info.get("name") or "")
    if info.get("location"):
        put(f"{SETUP}!C7", info["location"])
    if build == "store":          # the owner's own project: the owner is this company, the contractor is still to be chosen
        if company.get("name"):
            put(f"{SETUP}!C8", company["name"])
    else:
        if _client(p):
            put(f"{SETUP}!C8", _client(p))
        gc_name = company.get("name") or ""
        if build == "framing":    # a framing subcontract: the general contractor is the customer
            gc_name = (((p.get("fr_state") or {}).get("est") or {}).get("client") or "").strip()
        if gc_name:
            put(f"{SETUP}!C9", gc_name)
    if company.get("contact"):
        put(f"{SETUP}!C11", company["contact"])
    total = store.estimate_total(p)
    if total and build != "store":
        put(f"{SETUP}!C12", round(float(total), 2))
    area = _area(p)
    if area:
        put(f"{SETUP}!C13", round(area))
    gs = (p.get("gc_state") or {}).get("summary") or {}
    for key, cell in (("start", "C14"), ("finish", "C15")):
        if build == "gc" and gs.get(key) and xl_date(gs[key]):
            put(f"{SETUP}!{cell}", xl_date(gs[key]))
    if company.get("retainage_pct") not in (None, ""):
        r = _num(company.get("retainage_pct"))
        if r is not None:
            put(f"{SETUP}!C20", r / 100)

    S = CS.SEEDS.get(build)
    if S:
        for key, col, r0, n in LISTDEF:
            vals = S["lists"][key]
            for i in range(n):
                put(f"{SETUP}!{col}{r0 + i}", vals[i] if i < len(vals) else None)
        sl = slots()
        for sheet, d in sl.items():            # the store's own entries in every seeded log give way to this build's
            for a in d["base"]:
                put(f"{sheet}!{a}", None)

        def fill(sheet, groups, write, keep_labels=False):
            d = sl[sheet]
            tail = list(d["tail"])
            over = []
            for i, (hdr, rows) in enumerate(d["slots"]):
                if i < len(groups):
                    label, items = groups[i]
                    if not keep_labels:
                        put(f"{sheet}!{d['band']}{hdr}", label)
                    for j, it in enumerate(items):
                        if j < len(rows):
                            write(rows[j], it)
                        else:
                            over.append(it)
                elif keep_labels:
                    put(f"{sheet}!{d['band']}{hdr}", d["base"].get(f"{d['band']}{hdr}"))
            for it in over:
                if tail:
                    write(tail.pop(0), it)

        n = {"s": 0, "p": 0, "r": 0, "i": 0, "c": 0, "l": 0}

        def sub(r, it):
            spec, trade, typ, desc, lead = it
            n["s"] += 1
            for col, v in (("B", f"S-{n['s']:03d}"), ("C", "01"), ("D", spec), ("E", trade), ("F", typ), ("G", desc), ("O", lead)):
                put(f"Submittal Log!{col}{r}", v)

        def proc(r, it):
            trade, desc, lead = it
            n["p"] += 1
            for col, v in (("B", f"PO-{n['p']:03d}"), ("C", trade), ("D", desc), ("I", lead)):
                put(f"Procurement Log!{col}{r}", v)

        def risk(r, it):
            cat, desc, pr, im, cost, days, strat, plan, owner = it
            n["r"] += 1
            for col, v in (("B", f"R-{n['r']:03d}"), ("C", cat), ("D", desc), ("E", pr), ("F", im), ("I", cost), ("J", days), ("K", strat), ("L", plan),
                           ("M", owner), ("O", "Active")):
                put(f"Risk Register!{col}{r}", v)

        wb_n = {"g": 0, "j": 0, "last": None}

        def wbs_writer(gi):
            def w(r, it):
                csi, pkg, scope, resp, dur, crit = it
                if wb_n["last"] != gi:
                    wb_n["last"], wb_n["j"] = gi, 0
                wb_n["j"] += 1
                for col, v in (("B", f"{gi + 1}.{wb_n['j']}"), ("C", csi), ("D", pkg), ("E", scope), ("H", resp), ("I", dur), ("J", "—"), ("K", crit)):
                    put(f"WBS Dictionary!{col}{r}", v)
            return w

        def insp(r, text):
            n["i"] += 1
            put(f"Final Inspection!B{r}", n["i"])
            put(f"Final Inspection!C{r}", text)

        def close(r, text):
            n["c"] += 1
            put(f"Closeout Checklist!B{r}", n["c"])
            put(f"Closeout Checklist!C{r}", text)

        def lesson(r, it):
            phase, cat, q = it
            n["l"] += 1
            for col, v in (("B", n["l"]), ("C", phase), ("D", cat), ("F", q)):
                put(f"Lessons Learned!{col}{r}", v)

        fill("Submittal Log", S["submittals"], sub)
        fill("Procurement Log", S["procurement"], proc)
        fill("Risk Register", S["risks"], risk)
        for gi, grp in enumerate(S["wbs"]):     # each group numbers its own packages (1.1, 1.2, 2.1...)
            fill("WBS Dictionary", [grp if k == gi else (lab, []) for k, (lab, _) in enumerate(S["wbs"])], wbs_writer(gi))
        fill("Final Inspection", S["inspection"], insp)
        fill("Closeout Checklist", S["closeout"], close)
        fill("Lessons Learned", S["lessons"], lesson)
        P = S["parties"]

        def party(sheet, col_name="B", col_role="C"):
            def w(r, it):
                put(f"{sheet}!{col_name}{r}", it[0])
                put(f"{sheet}!{col_role}{r}", it[1])
            return w

        fill("COI Tracker", [("GENERAL CONTRACTOR", []), ("SUBCONTRACTORS", P["subs"]), ("VENDORS & CONSULTANTS", P["vendors"])], party("COI Tracker"))
        fill("Vendor Scorecard", [("GENERAL CONTRACTOR", []), ("SUBCONTRACTORS", P["subs"]), ("VENDORS & CONSULTANTS", P["vendors"])], party("Vendor Scorecard"))
        fill("Lien Waivers", [("GENERAL CONTRACTOR", []), ("SUBCONTRACTORS", (P["subs"] + P["vendors"])[:13])], party("Lien Waivers"))
        for sheet, cell, role in (("COI Tracker", "C16", "General Contractor"), ("Vendor Scorecard", "C7", "General Contractor"), ("Lien Waivers", "C8", "General")):
            put(f"{sheet}!{cell}", role)
        for a, v in CS.NON_RETAIL_LABELS.items():
            put(a, v)
        for i, alt in enumerate(S["alternates"]):
            put(f"Bid Comparison!C{41 + i}", alt)
    for a, v in estimate_lines(p):            # the model's own schedule of values, when it has one
        put(a, v)
    return [[a, v] for a, v in out.items()]


# ------------------------------------------------------------------ the RFI log, from Bidline's RFI drafts
RFI_ROWS = range(12, 212)


def _filled(state_map, base, addr):
    v = state_map.get(addr, base.get(addr))
    return v not in (None, "")


def log_rfi(p, rfi):
    """Add one of Bidline's RFI drafts (from the drawings, the document review or typed in) to the project's RFI log:
    the first empty row, dated today, with the question, the drawing reference and any cost impact. Returns its RFI number."""
    st = p.get("ctl_state")
    if not st or not isinstance(st.get("overrides"), list):
        st = {"model": "ctl-1.0", "overrides": seed(p), "summary": {}, "saved": ""}
    ov = {a: v for a, v in st["overrides"]}
    row = next((r for r in RFI_ROWS if not _filled(ov, {}, f"RFI Log!H{r}")), None)
    if row is None:
        raise ValueError("The RFI log is full (200 RFIs).")
    subj, q = str(rfi.get("subject") or "").strip(), str(rfi.get("question") or "").strip()
    text = f"{subj}: {q}" if subj and q and not q.startswith(subj) else (q or subj)
    sets = {"C": xl_date(dt.date.today()), "D": "GC", "G": "Normal", "H": text[:2000]}
    cost = _num(re.sub(r"[^\d.\-]", "", str(rfi.get("cost_impact") or "")) or None)
    if cost:
        sets["N"] = cost
    notes = "; ".join(x for x in (f"Sheet {rfi['sheet']}" if rfi.get("sheet") else "", f"From Bidline: {rfi.get('source')}" if rfi.get("source") else "") if x)
    if notes:
        sets["R"] = notes[:300]
    for col, v in sets.items():
        ov[f"RFI Log!{col}{row}"] = v
    st["overrides"] = [[a, v] for a, v in ov.items()]
    p["ctl_state"] = st
    return f"{row - 11:03d}", row


# ------------------------------------------------------------------ what the forecast reads
STATUS_CO = {"approved": "approved", "pending": "pending", "in negotiation": "pending", "rejected": "rejected", "voided": "void"}


def forecast_items(p):
    """the change orders and the RFIs with a cost impact in the project's logs, as forecast items; None while the project
    has no controls yet (the forecast then reads Bidline's own change orders and RFIs)"""
    st = p.get("ctl_state") or {}
    s = st.get("summary") or {}
    if not st or "co_log" not in s:
        return None
    items = []
    for c in s.get("co_log") or []:
        stt = STATUS_CO.get(str(c.get("status") or "pending").strip().lower(), "pending")
        amt = _num(c.get("approved")) if stt == "approved" and _num(c.get("approved")) is not None else _num(c.get("proposed"))
        no = c.get("no") if c.get("no") not in (None, "") else c.get("row")
        items.append({"id": f"CO-{no}", "source": "Change order", "ref": f"CO {no}", "desc": str(c.get("desc") or ""), "amount": amt or 0.0,
                      "status": stt, "basis": str(c.get("reason") or ""), "where": str(c.get("trade") or "")})
    for r in s.get("rfi_log") or []:
        amt = _num(r.get("cost"))
        if not amt:
            continue
        stt = "approved" if str(r.get("status") or "") == "Closed" else "void" if str(r.get("status") or "") == "Void" else "pending"
        items.append({"id": f"RFI-{r.get('no')}", "source": "RFI", "ref": f"RFI {r.get('no')}", "desc": str(r.get("question") or "")[:120], "amount": amt,
                      "status": stt, "basis": "Cost impact on the RFI log", "where": str(r.get("trade") or "")})
    return items
