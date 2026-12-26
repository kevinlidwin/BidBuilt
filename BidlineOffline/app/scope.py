"""Trade scope sheets and scope-gap analysis.

A scope sheet gathers, for one trade, what the documents say: the specification sections and their requirements, the
sheets and notes that mention the work, the quantities in the estimate, inclusions, exclusions, submittals and open items.
The gap analysis then compares what the documents require with what the estimate prices.
"""
import datetime as dt
import re
from collections import defaultdict

import docintel
import zlib
import store

def trades():
    return store.load_data("trades.json")

def trade_of_csi(csi):
    best, n = None, -1
    c = re.sub(r"\s+", " ", csi or "").strip()
    for t in trades():
        for pre in t["csi"]:
            if c.startswith(pre) and len(pre) > n:
                best, n = t["id"], len(pre)
    return best

def _kw_rx(words):
    return re.compile(r"(?<![A-Z])(" + "|".join(re.escape(w.upper()) for w in words) + r")", re.I)

NOTE_LINE = re.compile(r"^\s*(?:\d{1,2}[.)]|[-•])\s+\S")
BY_OTHERS = re.compile(r"\bBY OTHERS\b|\bNOT IN CONTRACT\b|\bN\.?I\.?C\.?\b|\bBY OWNER\b|\bOWNER[- ]FURNISHED\b|\bUNDER SEPARATE CONTRACT\b", re.I)

def _note_lines(text):
    """Note sentences from a sheet: numbered or bulleted notes joined with their continuation lines."""
    out, cur = [], None
    for raw in text.splitlines():
        l = raw.strip()
        if not l:
            continue
        if NOTE_LINE.match(l):
            if cur:
                out.append(cur)
            cur = l
        elif cur and len(cur) < 400 and (l[:1].isupper() or l[:1].isdigit()) and not re.match(r"^[A-Z0-9 &/-]{3,40}:?$", l):
            cur += " " + l
        else:
            if cur:
                out.append(cur)
            cur = None
            if len(l) > 30 and re.search(r"(?<!-)\b(SHALL|PROVIDE|INSTALL|REMOVE|MAINTAIN|COMPACT|PLACE|FURNISH|CONTRACTOR)\b(?!-)", l.upper()):
                out.append(l)
    if cur:
        out.append(cur)
    return [re.sub(r"\s+", " ", x)[:300] for x in out]

def _wall_quantities(p):
    """Quantities by trade from the retaining-wall reading."""
    q = defaultdict(list)
    for w in ((p.get("walls") or {}).get("walls") or []):
        L, H = w.get("length") or 0, w.get("avg_ht") or 0
        face = L * H if L and H else 0
        t = (w.get("type") or "").lower()
        line = {"desc": f"{w['id']} {w.get('type') or 'wall'}: {L:,.0f} LF, average height {H:g} ft" + (f", {face:,.0f} SF face" if face else ""),
                "qty": round(face or L, 1), "unit": "SF face" if face else "LF", "source": ", ".join(w.get("sheets") or []), "method": "wall reading"}
        if "cip" in t or "cantilever" in t or "gravity" in t and "modular" not in t:
            q["03-concrete"].append(line)
        if "srw" in t or "mse" in t or "segmental" in t or "modular" in t or "redi" in t:
            q["32-walls"].append(line)
        if "soldier" in t or "sheet" in t or "lagging" in t:
            q["31-support"].append(line)
        if w.get("shoring_lf"):
            q["31-support"].append({"desc": f"{w['id']} temporary shoring", "qty": w["shoring_lf"], "unit": "LF", "source": ", ".join(w.get("sheets") or []), "method": "wall reading"})
        if w.get("pave_sf"):
            q["32-paving"].append({"desc": f"{w['id']} pavement removal and replacement", "qty": w["pave_sf"], "unit": "SF", "source": ", ".join(w.get("sheets") or []), "method": "wall reading"})
        if w.get("trees"):
            q["02-demo"].append({"desc": f"{w['id']} trees to remove", "qty": w["trees"], "unit": "EA", "source": ", ".join(w.get("sheets") or []), "method": "wall reading"})
        if L:
            q["31-earthwork"].append({"desc": f"{w['id']} excavation and backfill along {L:,.0f} LF ({w.get('cond') or 'cut/fill not read'})", "qty": L, "unit": "LF",
                                      "source": ", ".join(w.get("sheets") or []), "method": "wall reading"})
    return q

def build(p, pid):
    docs = p.get("docs") or {}
    T = trades()
    A = {a["code"]: a for a in store.load_data("assemblies.json")}
    cur = [s for s in p.get("sheets", []) if not s.get("superseded_by")]
    texts = {s["id"]: docintel.page_text(pid, s["id"]) for s in cur}
    notes = []                       # (sid, sheet label, note)
    for s in cur:
        if s.get("doc_type") in ("drawing", "addendum", "document"):
            lab = s.get("sheet_no") or f"{s['file']} p.{s['page']}"
            notes += [(s["id"], lab, n) for n in _note_lines(texts[s["id"]])]
    wq = _wall_quantities(p)
    out = []
    for t in T:
        rx = _kw_rx(t["keywords"])
        specs = [x for x in docs.get("specs", []) if trade_of_csi(x.get("csi") or x["section"]) == t["id"]]
        tnotes = [(sid, lab, n) for sid, lab, n in notes if rx.search(n)]
        sheets = defaultdict(int)
        for s in cur:
            if s.get("doc_type") == "drawing":
                k = len(rx.findall(texts[s["id"]]))
                if k:
                    sheets[s["id"]] = k
        sheet_rows = sorted(sheets.items(), key=lambda kv: -kv[1])[:14]
        qty = [{"desc": it["desc"], "qty": it["qty"], "unit": it["unit"], "source": "; ".join(f"{x['sheet_no']}" for x in it.get("trace") or []) or it.get("basis", "")[:60],
                "method": it["method"], "total": it.get("total", 0)}
               for it in p.get("takeoff") or [] if trade_of_csi((A.get(it["code"]) or {}).get("csi", "")) == t["id"]]
        qty += wq.get(t["id"], [])
        if not (specs or tnotes or qty):
            continue
        if t.get("building") and store.is_geo(p["info"].get("kind")) and not (specs or qty):
            continue                 # building trades only show on geotechnical jobs when specified or priced
        reqs = [r for sec in specs for r in sec["requirements"]]
        incl = list(t["inclusions"])
        incl += [f"{r['text'][:150]} (Spec {sec['section']})" for sec in specs for r in sec["requirements"] if r["kind"] == "product"][:10]
        excl = list(t["exclusions"])
        excl += [f"{lab}: {n[:160]}" for sid, lab, n in tnotes if BY_OTHERS.search(n)][:8]
        out.append({"id": t["id"], "name": t["name"], "csi": t["csi"],
                    "specs": [{"section": x["section"], "title": x["title"], "sid": x["pages"][0], "counts": x.get("counts", {})} for x in specs],
                    "sheets": [{"sid": sid, "sheet_no": next((s.get("sheet_no") or sid for s in cur if s["id"] == sid), sid),
                                "title": next((s.get("title", "") for s in cur if s["id"] == sid), ""), "mentions": k} for sid, k in sheet_rows],
                    "notes": [{"sid": sid, "where": lab, "text": n} for sid, lab, n in tnotes[:30]],
                    "quantities": qty[:40],
                    "requirements": {k: [f"{r['text'][:220]}" for r in reqs if r["kind"] == k][:12] for k in ("product", "execution", "testing")},
                    "submittals": list(dict.fromkeys(x for sec in specs for x in sec["submittals"]))[:20],
                    "standards": sorted({x for sec in specs for x in sec["standards"]})[:25],
                    "inclusions": list(dict.fromkeys(incl))[:20], "exclusions": list(dict.fromkeys(excl))[:14],
                    "ai": (p.get("ai_notes") or {}).get(f"trade:{t['id']}")})
    p["scope"] = {"built": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "trades": out}
    p["gaps"] = gaps(p, pid, out, texts)
    return p["scope"]

def _estimator_status():
    """The wall estimator's scope checklist: item name -> default status (the reading may change it)."""
    try:
        return {x["item"]: x["status"] for x in store.load_data("walls_scope.json")["items"]}
    except Exception:
        return {}

def gaps(p, pid, built, texts):
    T = {t["id"]: t for t in trades()}
    docs = p.get("docs") or {}
    state = p.get("gap_state") or {}
    geo = store.is_geo(p["info"].get("kind"))
    est = _estimator_status()
    for x in ((p.get("walls") or {}).get("scope") or []):
        if x.get("status"):
            est[x["item"]] = x["status"]
    priced_text = " ".join(f"{it['desc']} {it.get('basis', '')}" for it in p.get("takeoff") or []).upper()
    priced_text += " " + " ".join(f"{b.get('bidder', '')} {' '.join(b.get('inclusions') or [])}" for b in (p.get("bids") or [])).upper()
    alltext = {sid: t.upper() for sid, t in texts.items()}
    sheet_lab = {s["id"]: s.get("sheet_no") or f"{s['file']} p.{s['page']}" for s in p.get("sheets", [])}
    out = []
    def add(gid, trade, item, severity, status, evidence, action):
        st = state.get(gid, {})
        out.append({"id": gid, "trade": trade, "item": item, "severity": severity, "status": status, "evidence": evidence[:5], "action": action,
                    "allowance": float(st.get("allowance") or 0), "carry": bool(st.get("carry")), "resolved": bool(st.get("resolved")),
                    "note": st.get("note", ""), "rfi": st.get("rfi")})
    for tr in built:
        t = T[tr["id"]]
        has_qty = bool(tr["quantities"])
        for mi in t.get("missed", []):
            rx = _kw_rx(mi["keywords"])
            where = [(sid, sheet_lab.get(sid, sid), _snip(txt, rx)) for sid, txt in alltext.items() if _affirmed(txt, rx)]
            in_est = None
            if geo:
                hits = [(k, v) for k, v in est.items() if rx.search(k.upper())]
                if hits:
                    in_est = any(v in ("Included", "Unit price") for k, v in hits)
                    if any(v == "Verify" for k, v in hits):
                        continue         # the estimator checklist item below already asks for the decision
            priced = bool(rx.search(priced_text)) or bool(in_est)
            gid = f"G-{tr['id']}-{re.sub(r'[^a-z]+', '-', mi['item'].lower())[:30]}"
            ev = [{"where": w, "sid": sid, "text": sn} for sid, w, sn in where[:5]]
            if where and not priced:
                add(gid, tr["name"], mi["item"], "high" if has_qty else "medium",
                    "Shown in the documents, not found in the estimate", ev, "Price it, carry an allowance, or confirm it is excluded")
            elif not where and (has_qty or tr["specs"]):
                add(gid, tr["name"], mi["item"], "low", "Not mentioned in the documents", [],
                    "Confirm it is not required (RFI) or state it as an exclusion")
        for sec in tr["specs"]:
            if not has_qty and not (geo and tr["id"] in ("03-concrete", "32-walls", "31-support", "31-earthwork", "33-utilities")):
                add(f"G-spec-{sec['section'].replace(' ', '')}", tr["name"], f"Section {sec['section']} {sec['title']}", "medium",
                    "Specified, but no quantity in the estimate covers this trade", [{"where": f"Spec {sec['section']}", "sid": sec["sid"], "text": ""}],
                    "Take off and price the work, or confirm it is in another package")
    # specification sections with no trade in Bidline's list
    for sec in docs.get("specs", []):
        if not trade_of_csi(sec.get("csi") or sec["section"]):
            add(f"G-spec-{sec['section'].replace(' ', '')}", "Other", f"Section {sec['section']} {sec['title']}", "low",
                "Specified; no trade package in Bidline covers this division", [{"where": f"Spec {sec['section']}", "sid": sec["pages"][0], "text": ""}],
                "Assign it to a subcontract or confirm it is not in this scope")
    # notes that put work on others: carry them as exclusions
    for tr in built:
        for n in tr["notes"]:
            if BY_OTHERS.search(n["text"]):
                add(f"G-x-{zlib.crc32(n['text'].encode()) % 99999}", tr["name"], n["text"][:120], "low", "The documents assign this work to others",
                    [{"where": n["where"], "sid": n["sid"], "text": n["text"][:200]}], "List it as an exclusion on the bid")
    # estimator checklist items the plans flag that still need a decision
    for x in ((p.get("walls") or {}).get("scope") or []):
        if x.get("status") == "Verify":
            add(f"G-est-{x['no']}", "Estimator checklist", x["item"], "medium", "The plans mention it; its status in the estimator is Verify",
                [{"where": n.split(":")[0], "sid": None, "text": n[:200]} for n in x.get("notes", [])[:3]], "Set it to Included or Excluded in the estimator")
    sev = {"high": 0, "medium": 1, "low": 2}
    seen, uniq = set(), []
    for g in sorted(out, key=lambda g: (g["resolved"], sev[g["severity"]], g["trade"])):
        if g["id"] not in seen:
            seen.add(g["id"])
            uniq.append(g)
    return uniq

def _affirmed(text, rx):
    """The keyword appears at least once without being negated ("TIEBACKS ARE NOT REQUIRED")."""
    import walls
    for m in rx.finditer(text):
        try:
            if not walls.negated(text, m):
                return True
        except Exception:
            return True
    return False

def _snip(text, rx):
    m = rx.search(text)
    if not m:
        return ""
    return re.sub(r"\s+", " ", text[max(0, m.start() - 60): m.end() + 80]).strip()[:200]
