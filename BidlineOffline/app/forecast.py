"""Financial forecast: the bid, then what the documents and the field have changed since.

Baseline is the wall estimator's saved bid (its own cash flow, EAC and profitability tabs stay the detailed model) and/or
Bidline's own takeoff estimate (priced with the ML unit prices and lead times). On top of it: addendum quantity changes,
change orders, RFI cost impacts and the scope-gap allowances you choose to carry. The result is a forecast at completion,
a risk-adjusted forecast, a monthly cost and cash curve, and the list of change items the estimator can take into its
change-order log.
"""
import datetime as dt
import math
from collections import defaultdict

import biditems
import controls
import store

STATUS_PROB = {"approved": 1.0, "pending": 0.5, "in review": 0.5, "draft": 0.25, "rejected": 0.0, "void": 0.0}

def _num(v):
    try:
        return float(str(v).replace(",", "").replace("$", "").strip() or 0)
    except ValueError:
        return 0.0

def wall_changes(p):
    """Walls that changed between the set before the latest issue and the current set (length, height, type...)."""
    import engine
    sheets = p.get("sheets") or []
    seqs = sorted({s.get("set_seq", 0) for s in sheets})
    if len(seqs) < 2 or not store.is_geo(p["info"].get("kind")):
        return [], None
    latest = seqs[-1]
    base = [s for s in sheets if s.get("set_seq", 0) < latest]
    try:
        before = engine.combine_walls(p, base)
    except Exception:
        return [], None
    after = p.get("walls") or engine.combine_walls(p)
    b = {w["id"]: w for w in before.get("walls", [])}
    a = {w["id"]: w for w in after.get("walls", [])}
    out = []
    for wid in sorted(set(a) | set(b)):
        wa, wb = a.get(wid), b.get(wid)
        if wa and not wb:
            out.append({"wall": wid, "change": "added", "fields": [], "face_before": 0, "face_after": _face(wa), "sheets": wa.get("sheets", [])})
            continue
        if wb and not wa:
            out.append({"wall": wid, "change": "removed", "fields": [], "face_before": _face(wb), "face_after": 0, "sheets": wb.get("sheets", [])})
            continue
        fields = []
        for f in ("type", "length", "avg_ht", "max_ht", "cond", "shoring_lf", "lagging", "rail"):
            if (wa.get(f) or None) != (wb.get(f) or None):
                fields.append({"field": f, "before": wb.get(f), "after": wa.get(f)})
        if fields:
            out.append({"wall": wid, "change": "revised", "fields": fields, "face_before": _face(wb), "face_after": _face(wa), "sheets": wa.get("sheets", [])})
    return out, latest

def _face(w):
    return round((w.get("length") or 0) * (w.get("avg_ht") or 0), 1)

def _set_label(p, seq):
    for f in p.get("files", []):
        import docintel
        if docintel.set_seq(f.get("set") or "Bid set") == seq:
            return f.get("set") or "Bid set"
    return f"Issue {seq}"

def build(p):
    info = p["info"]
    cfg = p.get("forecast_cfg") or {}
    geo = store.is_geo(info.get("kind"))
    dc = store.is_dc(info.get("kind"))
    gc = store.is_gc(info.get("kind"))
    fr = store.is_framing(info.get("kind"))
    rs = store.is_store(info.get("kind"))
    # the estimator of the project's build: the wall estimator for geotechnical work, the data center workbook for data
    # centers, the development workbook for residential & commercial work, FrameOps for framing bids, the store model for
    # a retail store (its total net investment)
    ws = ((p.get("dc_state") or {}) if dc else (p.get("gc_state") or {}) if gc else (p.get("fr_state") or {}) if fr
          else (p.get("rs_state") or {}) if rs else (p.get("walls_state") or {}))
    tot = ws.get("total") if (dc or gc or fr or rs) else ws.get("bid")
    est_bid = _num(tot) if tot else 0.0
    est_sum = ws.get("summary") or {}
    if dc or gc or fr or rs:
        geo = True       # an estimator price is the baseline, as for the geotechnical builds
    take = _num((p.get("totals") or {}).get("total"))
    src = cfg.get("baseline") or ("estimator" if geo and est_bid else "takeoff")
    if src == "estimator" and not est_bid:
        src = "takeoff"
    baseline = {"estimator": est_bid, "takeoff": take, "both": est_bid + take}.get(src, take)
    margin = None
    gm = str(est_sum.get("gross margin") or "").strip().rstrip("%")
    if gm:
        try:
            margin = float(gm) / 100
        except ValueError:
            margin = None
    if margin is None and dc:
        margin = 0.08     # the data center workbook carries fee and margin inside its lines: a GC fee of about 8% is assumed
    if margin is None and gc:
        margin = 0.0385   # the development workbook's builder's fee: 4% on cost, about 3.85% of the contract
    if margin is None and rs:
        margin = 0.0      # the owner's own store: no contractor margin in its investment
    if margin is None and fr:
        margin = _num(est_sum.get("margin")) / 100 if est_sum.get("margin") is not None else 0.16   # the bid scenario's gross margin
    if margin is None:
        ohp = _num(info.get("markup_ohp"))
        margin = ohp / (100 + ohp) if ohp else 0.1
    items = []
    # 1. addendum quantity changes on the walls, priced at the bid's own rate per SF of face
    wch, latest = wall_changes(p)
    face_total = _num(est_sum.get("face SF"))
    rate = est_bid / face_total if est_bid and face_total else 0.0
    lab = _set_label(p, latest) if latest is not None else ""
    for c in wch:
        d = c["face_after"] - c["face_before"]
        what = c["change"] if not c["fields"] else ", ".join(f"{f['field'].replace('_', ' ')} {f['before']} → {f['after']}" for f in c["fields"][:3])
        amt = round(d * rate, 2) if rate else 0.0
        items.append({"id": f"ADD-{c['wall']}", "source": "Addendum", "ref": lab, "desc": f"{c['wall']}: {what}" + (f" ({d:+,.0f} SF face)" if d else ""),
                      "amount": amt, "status": "pending", "prob": 1.0 if amt else 0.0, "basis": f"{d:+,.0f} SF x ${rate:,.2f}/SF bid rate" if rate else "Re-price in the estimator",
                      "where": ", ".join(c.get("sheets", [])[:4])})
    # 2. drawings changed by an addendum that the takeoff measured on
    D = p.get("docs") or {}
    changed = {c["old_sid"]: c for c in D.get("changes", []) if c["kind"] == "sheet" and not c.get("title_block_only")}
    for it in p.get("takeoff") or []:
        hit = [t for t in it.get("trace") or [] if t["sid"] in changed]
        if hit:
            items.append({"id": f"REM-{it['id']}", "source": "Addendum", "ref": changed[hit[0]["sid"]]["to"], "desc": f"Re-measure {it['desc'][:60]} ({it['qty']:,.0f} {it['unit']}) on the revised {', '.join(t['sheet_no'] for t in hit)}",
                          "amount": 0.0, "status": "pending", "prob": 0.0, "basis": "Quantity taken from a superseded sheet", "where": ", ".join(t["sheet_no"] for t in hit)})
    # 3-4. the project's change-order log and the RFIs with a cost impact on its RFI log (project controls); a project whose
    # controls have not been opened yet uses Bidline's own change orders and RFIs
    logged = controls.forecast_items(p)
    if logged is not None:
        for it in logged:
            it["prob"] = 1.0 if it["status"] == "approved" else 0.0 if it["status"] in ("rejected", "void") else STATUS_PROB.get(it["status"], 0.5)
            items.append(it)
    # 3. change orders
    for co in (p.get("cos") or []) if logged is None else []:
        st = (co.get("status") or "pending").lower()
        items.append({"id": f"CO-{co['no']}", "source": "Change order", "ref": f"CO {co['no']}", "desc": co.get("title", ""), "amount": _num(co.get("total")),
                      "status": st, "prob": STATUS_PROB.get(st, 0.5), "basis": co.get("reason", ""), "where": ""})
    # 4. RFIs with a cost impact
    for r in (p.get("rfis") or []) if logged is None else []:
        amt = _num(r.get("cost_impact"))
        if amt:
            st = "approved" if r.get("status") == "closed" else "pending"
            items.append({"id": f"RFI-{r['no']}", "source": "RFI", "ref": f"RFI {r['no']}", "desc": r.get("subject", ""), "amount": amt, "status": st,
                          "prob": STATUS_PROB[st], "basis": "Cost impact entered on the RFI", "where": r.get("sheet", "")})
    # 5. scope gaps you chose to carry
    for g in p.get("gaps") or []:
        if g.get("carry") and g.get("allowance"):
            items.append({"id": g["id"], "source": "Scope gap", "ref": g["trade"], "desc": g["item"], "amount": float(g["allowance"]), "status": "allowance",
                          "prob": 1.0, "basis": "Allowance carried for a scope gap", "where": ", ".join(e["where"] for e in g.get("evidence", [])[:2])})
    # 6. allowances the bid documents require, when carried (Review, Allowances & alternates)
    items += biditems.forecast_items(p)
    approved = sum(i["amount"] for i in items if i["status"] in ("approved",))
    allowances = sum(i["amount"] for i in items if i["status"] == "allowance")
    addenda = sum(i["amount"] for i in items if i["source"] == "Addendum")
    pending = [i for i in items if i["status"] not in ("approved", "allowance", "rejected", "void") and i["source"] != "Addendum"]
    exposure = sum(i["amount"] * i["prob"] for i in pending)
    fac = baseline + approved + allowances + addenda
    risk_adj = fac + exposure
    cost_at_bid = baseline * (1 - margin)
    cost_fac = cost_at_bid + (fac - baseline) * (1 - margin)
    curve = cash_curve(info, fac, cost_fac, cfg)
    out = {"built": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "baseline_source": src, "baseline": round(baseline, 2),
           "estimator_bid": round(est_bid, 2), "takeoff_total": round(take, 2), "estimator_summary": est_sum, "estimator_saved": ws.get("saved"),
           "margin": round(margin, 4), "approved": round(approved, 2), "allowances": round(allowances, 2), "addenda": round(addenda, 2),
           "pending_exposure": round(exposure, 2), "fac": round(fac, 2), "risk_adjusted": round(risk_adj, 2),
           "variance": round(fac - baseline, 2), "cost_fac": round(cost_fac, 2), "margin_fac": round(fac - cost_fac, 2),
           "items": items, "wall_changes": wch, "curve": curve,
           "escalation": escalation(p)}
    p["forecast"] = out
    return out

def cash_curve(info, contract, cost, cfg):
    """Monthly cost and billing on an S-curve over the project duration, with retainage and a payment lag."""
    try:
        start = dt.date.fromisoformat(str(info.get("start_date") or "")[:10])
    except ValueError:
        start = dt.date.today()
    weeks = max(1.0, _num(info.get("duration_weeks")) or 12)
    months = max(1, math.ceil(weeks / 4.345))
    ret = _num(cfg.get("retainage_pct", 10)) / 100
    lag = int(_num(cfg.get("pay_lag_months", 1)))
    S = lambda t: 3 * t * t - 2 * t * t * t
    rows, cum_cost, cum_bill, cum_recv = [], 0.0, 0.0, 0.0
    billed = []
    for m in range(months + lag + 1):
        t0, t1 = min(1.0, m / months), min(1.0, (m + 1) / months)
        share = S(t1) - S(t0) if m < months else 0.0
        c = cost * share
        b = contract * share
        billed.append(b)
        recv = billed[m - lag] * (1 - ret) if m - lag >= 0 else 0.0
        if m == months + lag:                       # retainage released after completion
            recv += contract * ret
        cum_cost += c; cum_bill += b; cum_recv += recv
        d = (start.replace(day=1) + dt.timedelta(days=32 * m)).replace(day=1)
        rows.append({"month": d.strftime("%Y-%m"), "cost": round(c, 2), "billed": round(b, 2), "received": round(recv, 2),
                     "cum_cost": round(cum_cost, 2), "cum_billed": round(cum_bill, 2), "cum_received": round(cum_recv, 2),
                     "cash_position": round(cum_recv - cum_cost, 2)})
    return rows

def escalation(p):
    """The ML price model's bill of materials at the project start date (as priced) vs bought today: the escalation carried."""
    bom = p.get("bom") or []
    if not bom:
        return None
    try:
        import ml
        st = (p["info"].get("state") or "US").upper()[:2]
        today = dt.date.today().isoformat()
        reqs = [(b["key"], b["buy_qty"]) for b in bom if b.get("buy_qty")]
        now = ml.predict_materials(reqs, st, today)
        tot_now = tot_later = 0.0
        for b in bom:
            if b["key"] in now:
                tot_now += b["buy_qty"] * now[b["key"]][0]
                tot_later += b["buy_qty"] * b["unit_price"]
        return {"bom_at_today": round(tot_now, 2), "bom_at_start": round(tot_later, 2), "delta": round(tot_later - tot_now, 2),
                "start_date": str(p["info"].get("start_date") or "")[:10]}
    except Exception:
        return None

def estimator_pcos(p):
    """Change items in the shape of the wall estimator's PCO log (description, reason, status, material $, sub $)."""
    f = p.get("forecast") or build(p)
    out = []
    reason = {"Addendum": "Design change", "Change order": "Owner change", "RFI": "Design change", "Scope gap": "Unforeseen condition"}
    status = {"approved": "Approved", "pending": "Pending", "in review": "In review", "draft": "Pending", "allowance": "Pending", "rejected": "Rejected"}
    for i in f["items"]:
        if not i["amount"]:
            continue
        out.append({"id": i["id"], "desc": f"{i['ref']}: {i['desc']}"[:90], "reason": reason.get(i["source"], "Design change"),
                    "status": status.get(i["status"], "Pending"), "sub": round(i["amount"], 2)})
    return out[:8]
