"""General-contractor modules that sit on top of the estimate: bid leveling, RFIs, change orders, submittals.

Everything here reuses the project's own takeoff and the ML unit costs, so a sub bid, an RFI and a change order
are all measured against the same in-house numbers.
"""
import datetime as dt, json, re, statistics, uuid
import docintel, store, submarkup, vision

# Bid packages the way a GC buys out a retail fit-out. Each package owns a set of assembly codes.
PACKAGES = [
    ("demo", "Selective demolition", ["DEMO-INT"]),
    ("drywall", "Framing, drywall & GWB ceilings", ["PART-362-2S", "PART-600-2S", "PART-362-1S", "CLG-GWB", "MISC-BLOCK"]),
    ("act", "Acoustical ceilings", ["CLG-ACT"]),
    ("flooring", "Flooring & base", ["FLR-LVT", "FLR-CPT", "FLR-SEAL", "BASE-RB"]),
    ("tile", "Tile", ["FLR-PT", "WT-CER"]),
    ("paint", "Painting & wall finishes", ["PNT-WALL", "PNT-WALL-RES", "FRP"]),
    ("doors", "Doors, frames & hardware", ["DOOR-HM", "DOOR-WD"]),
    ("storefront", "Storefront & glazing", ["SF-ALUM"]),
    ("millwork", "Millwork & casework", ["CW-PLAM", "CW-CTOP"]),
    ("specialties", "Specialties", ["SP-FE", "SP-TA"]),
    ("sealants", "Joint sealants", ["MISC-SEAL"]),
    ("fp", "Fire protection", ["FP-HEAD"]),
    ("plumbing", "Plumbing", ["PL-WC", "PL-LAV", "PL-MOP", "PL-WH", "PL-DW", "PL-SAN"]),
    ("hvac", "HVAC", ["HV-DIFF", "HV-DUCT", "HV-RTU", "HV-EF"]),
    ("electrical", "Electrical & lighting", ["LT-TROFFER", "LT-DOWN", "LT-TRACK", "LT-EXIT", "LT-EM", "EL-RECEP", "EL-PANEL", "EL-XFMR"]),
    ("lowvolt", "Low voltage / data", ["DATA-DROP"]),
    ("fa", "Fire alarm", ["FA-DEV"]),
]
PKG_OF = {c: k for k, _, codes in PACKAGES for c in codes}
PKG_NAME = {k: n for k, n, _ in PACKAGES}

def _id():
    return uuid.uuid4().hex[:8]

def _today():
    return dt.date.today().isoformat()

# ------------------------------------------------------------------ bid leveling
def packages(p):
    """Bid packages present in this takeoff with the in-house direct cost of each scope line."""
    import engine, trades as trade_est
    A, of, tnames = engine.assemblies(), trade_est.csi_index(), trade_est.names()   # scope beyond the fit-out packages goes by trade
    out = {}
    whole = {b["trade"]: b["package"] for b in p.get("bids") or [] if b.get("trade")}   # a trade bid (tradebid.py) covers the trade's lines together
    for t in p.get("takeoff", []):
        tid = trade_est.trade_of_line(t, A, of)
        k = whole.get(tid) or t.get("trade_form") or PKG_OF.get(t["code"]) or tid
        pk = out.setdefault(k, {"key": k, "name": PKG_NAME.get(k) or tnames.get(k, "Other scope"), "scope": [], "estimate": 0.0, "ids": []})
        pk["ids"].append(t.get("id"))
        pk["scope"].append({"code": t["code"], "desc": t["desc"], "qty": t["qty"], "unit": t["unit"], "cost": round(float(t.get("total") or 0), 2)})
        pk["estimate"] += float(t.get("total") or 0)
    for pk in out.values():
        pk["estimate"] = round(pk["estimate"], 2)
    return out

def level(p):
    """Level each package: a bid that leaves out scope gets a plug at our own cost for that scope, so bids compare on the same scope."""
    pk = packages(p)
    import trades as trade_est
    for b in p.get("bids", []):          # a bid for work that is not in our own takeoff still shows
        k = b.get("package")
        if k and k not in pk:
            pk[k] = {"key": k, "name": PKG_NAME.get(k) or trade_est.names().get(k, "Other scope"), "scope": [], "estimate": 0.0, "ids": []}
    m = 1 + submarkup.level_percent(p["info"]) / 100   # subs price their own overhead & profit
    for pack in pk.values():
        pack["direct"], pack["sub_pct"] = pack["estimate"], submarkup.level_percent(p["info"])
        pack["estimate"] = round(pack["estimate"] * m, 2)
        for s_ in pack["scope"]:
            s_["cost"] = round(s_["cost"] * m, 2)
    result = []
    for key, pack in pk.items():
        bids = [b for b in p.get("bids", []) if b.get("package") == key]
        scope_codes = list(dict.fromkeys(s["code"] for s in pack["scope"]))
        rows = []
        for b in bids:
            inc = set(b.get("includes") or [])
            exc = set(b.get("excludes") or [])
            missing = [c for c in scope_codes if c not in inc or c in exc]
            plug = sum(s["cost"] for s in pack["scope"] if s["code"] in missing)   # two lines can share a code
            amt = float(b.get("amount") or 0)
            rows.append({**b, "missing": missing, "plug": round(plug, 2), "leveled": round(amt + plug, 2),
                         "vs_estimate": round((amt + plug) / pack["estimate"] - 1, 4) if pack["estimate"] else None})
        if rows:
            med = statistics.median(r["leveled"] for r in rows)
            for r in rows:
                flags = []
                if r["leveled"] < 0.85 * med or (r["vs_estimate"] is not None and r["vs_estimate"] < -0.20):
                    flags.append("Low outlier: confirm scope and quantities before carrying")
                if r["leveled"] > 1.20 * med:
                    flags.append("High: ask for a breakdown")
                if r["missing"]:
                    flags.append(f"{len(r['missing'])} scope item(s) not included: plugged at in-house cost")
                flags += r.get("qty_flags") or []
                if r.get("exclusions_text"):
                    flags.append("Has written exclusions: review")
                if r["vs_estimate"] is not None and r["vs_estimate"] > 0.25 and "High: ask for a breakdown" not in flags:
                    flags.append(f"{r['vs_estimate'] * 100:.0f}% over in-house: check quantities and labor basis")
                r["flags"] = flags
            best = min(rows, key=lambda r: r["leveled"])
            for r in rows:
                r["recommended"] = r is best
        carried = next((r for r in rows if r.get("selected")), None)
        result.append({**pack, "bids": sorted(rows, key=lambda r: r["leveled"]), "carried": carried["leveled"] if carried else None,
                       "carried_bidder": carried["bidder"] if carried else None})
    order = [k for k, _, _ in PACKAGES] + list(trade_est.names()) + ["other"]
    result.sort(key=lambda x: order.index(x["key"]) if x["key"] in order else 99)
    return result

def bid_summary(p):
    lv = level(p)
    est = sum(x["direct"] for x in lv)
    carried = sum(x["carried"] if x["carried"] is not None else x["direct"] for x in lv)
    return {"packages": len(lv), "with_bids": sum(1 for x in lv if x["bids"]), "bids": sum(len(x["bids"]) for x in lv),
            "estimate_direct": round(est, 2), "carried_direct": round(carried, 2), "covered": sum(1 for x in lv if x["carried"] is not None)}

# ------------------------------------------------------------------ RFIs
def rfi_candidates(p):
    """Things the drawing reader could not settle: these are the questions to send the architect."""
    out = []
    for s in p.get("sheets", []):
        lab = s.get("sheet_no") or s["id"]
        if s["kind"] == "drawing" and s.get("vector") and not s.get("ppf"):
            out.append({"subject": f"Scale on {lab}", "question": f"Sheet {lab} has no graphic or written scale. Please confirm the drawing scale.", "sheet": lab})
        for n in s.get("notes", []):
            if n.startswith(("No scale note", "Vision model failed", "Scanned page:")):
                continue
            out.append({"subject": n[:60], "question": f"Sheet {lab}: {n} Please clarify the intended scope and responsibility.", "sheet": lab})
    for t in p.get("takeoff", []):
        if t["code"] == "OTHER":
            out.append({"subject": t["desc"][:60], "question": f"{t['desc']} ({t['basis']}). Please confirm specification, quantity and whether it is in the contractor's scope.", "sheet": ""})
        elif t.get("confidence") == "low":
            out.append({"subject": f"Confirm {t['desc'][:50]}", "question": f"Please confirm the extent of {t['desc'].lower()}: our reading is {t['qty']:,.0f} {t['unit']} ({t['basis']}).", "sheet": ""})
    out += [dict(q) for q in ((p.get("walls") or {}).get("questions") or [])]
    D = p.get("docs") or {}
    for c in D.get("conflicts", []):          # documents that disagree or point at sheets that were not issued
        if c["severity"] in ("high", "medium"):
            where = sorted({w for v in c.get("values", []) for w in v.get("where", [])})[:4]
            ask = " Please confirm which governs." if c["type"] == "value" else (
                " Please issue the sheet or correct the reference." if c["type"] == "reference" else " Please clarify.")
            out.append({"subject": c["topic"][:80], "question": c["summary"] + ask, "sheet": ", ".join(where)})
    for g in p.get("gaps") or []:             # scope the documents show but nobody prices, or that they never mention
        if not g["resolved"] and not g["carry"] and g["severity"] in ("high", "medium") and g["trade"] != "Estimator checklist":
            where = ", ".join(e["where"] for e in g.get("evidence", [])[:3])
            out.append({"subject": f"Scope: {g['item']}"[:80],
                        "question": f"{g['item']} ({g['trade']}): {g['status'].lower()}{' (' + where + ')' if where else ''}. "
                                    "Please confirm whether this work is in the contract scope, and the drawing or specification that defines it.",
                        "sheet": where})
    for a in D.get("addenda", []):            # sheets an addendum names that did not come with it
        have = {docintel.norm_sheet(r["sheet_no"]) for r in D.get("revisions", []) if any(v["set"] == a["set"] for v in r["versions"])}
        miss = [x for x in a.get("sheets_named", []) if docintel.norm_sheet(x) not in have]
        if miss:
            out.append({"subject": f"{a['set']}: sheets not received"[:80],
                        "question": f"{a['set']} refers to {', '.join(miss[:8])}, but those sheets were not included with it. Please issue them or confirm they are unchanged.",
                        "sheet": ", ".join(miss[:4])})
    seen, uniq = set(), []
    for c in out:
        k = c["subject"].lower()
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq

def add_rfis(p, drafts, source):
    p.setdefault("rfis", [])
    have = {r["subject"].lower() for r in p["rfis"]}
    n = max([r["no"] for r in p["rfis"]] + [0])
    added = 0
    for d in drafts:
        subj = str(d.get("subject") or "").strip()[:90]
        if not subj or subj.lower() in have:
            continue
        n += 1
        p["rfis"].append({"id": _id(), "no": n, "subject": subj, "question": str(d.get("question") or "").strip(),
                          "sheet": str(d.get("sheet") or ""), "status": "draft", "created": _today(),
                          "due": (dt.date.today() + dt.timedelta(days=7)).isoformat(), "answer": "", "cost_impact": "", "source": source})
        have.add(subj.lower())
        added += 1
    return added

def ai_rfis(p):
    st = store.get_settings()
    cands = rfi_candidates(p)
    if not cands:
        return []
    prompt = ("You are a general contractor's project engineer. Rewrite these open items as clear, professional RFIs to the architect. "
              "One question per RFI, reference the sheet, ask for a decision not an opinion, and state the cost or schedule exposure if it is obvious.\n\n"
              + "\n".join(f"- [{c['sheet']}] {c['question']}" for c in cands[:25]) +
              '\n\nReply with JSON only: {"rfis":[{"subject":"short subject","question":"full question","sheet":"A-101"}]}')
    r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, timeout=st["vision_timeout_s"])
    return [x for x in (r.get("rfis") or []) if isinstance(x, dict)]

# ------------------------------------------------------------------ change orders
def price_co(p, co):
    uc = p.get("unit_costs") or {}
    info = p["info"]
    mat = lab = 0.0
    lead = 0.0
    lines = []
    import engine
    import trades as trade_est
    A, of, pct, subs = engine.assemblies(), trade_est.csi_index(), submarkup.percent(info), 0.0
    for ln in co.get("lines", []):
        code = ln.get("code")
        q = float(ln.get("qty") or 0)
        mu, lu, ld = (uc.get(code) or [0, 0, 0])[:3]
        mat += q * mu
        lab += q * lu
        lead = max(lead, ld if q else 0)
        if pct and code in uc and submarkup.subbed(info, trade_est.trade_of_line({"code": code}, A, of)):
            subs += q * (mu * (1 + float(info.get("markup_tax") or 0) / 100) + lu) * pct / 100
        lines.append({**ln, "qty": q, "mat_unit": mu, "lab_unit": lu, "total": round(q * (mu + lu), 2)})
    lump = float(co.get("lump") or 0)
    direct = mat + lab + lump
    tax = mat * float(info.get("markup_tax") or 0) / 100
    mk = float(co.get("markup_pct") if co.get("markup_pct") not in (None, "") else 15.0)
    total = (direct + tax + subs) * (1 + mk / 100)
    co.update({"lines": lines, "material": round(mat, 2), "labor": round(lab, 2), "direct": round(direct, 2), "tax": round(tax, 2),
               "sub": round(subs, 2), "sub_pct": pct, "markup_pct": mk, "total": round(total, 2), "lead_p90": round(lead, 1)})
    return co

def ai_co(p, description):
    st = store.get_settings()
    import engine
    A = engine.assemblies()
    asm = "\n".join(f"{a['code']}: {a['desc']} [{a['unit']}]" for a in A.values())
    prompt = (f"You are a general contractor's estimator pricing a change. The change: {description}\n\n"
              f"Project partition height is {p['info'].get('wall_height')} ft (partition assemblies are priced per SF of wall = LF x height).\n"
              f"Use only these assembly codes:\n{asm}\n\n"
              "Break the change into assembly quantities (adds positive, deletes negative). Put anything that fits no code in lump_sum as a dollar estimate with a note.\n"
              'Reply with JSON only: {"title":"short title","reason":"owner request|design change|field condition|code requirement","lines":[{"code":"PART-362-2S","qty":240,"note":"20 LF x 12 ft"}],"lump_sum":0,"lump_note":"","schedule_days":0}')
    r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, timeout=st["vision_timeout_s"])
    lines = [{"code": l.get("code"), "qty": float(l.get("qty") or 0), "note": str(l.get("note") or "")}
             for l in (r.get("lines") or []) if isinstance(l, dict) and l.get("code") in A]
    return {"title": str(r.get("title") or description[:60]), "reason": str(r.get("reason") or ""), "lines": lines,
            "lump": float(r.get("lump_sum") or 0), "lump_note": str(r.get("lump_note") or ""), "days": float(r.get("schedule_days") or 0),
            "description": description}

def add_co(p, data, source):
    p.setdefault("cos", [])
    n = max([c["no"] for c in p["cos"]] + [0]) + 1
    co = {"id": _id(), "no": n, "title": data.get("title") or "Change", "description": data.get("description", ""),
          "reason": data.get("reason", ""), "status": "pending", "created": _today(), "lines": data.get("lines", []),
          "lump": float(data.get("lump") or 0), "lump_note": data.get("lump_note", ""), "days": float(data.get("days") or 0),
          "markup_pct": data.get("markup_pct", 15.0), "source": source}
    p["cos"].append(price_co(p, co))
    return co

# ------------------------------------------------------------------ submittals
def submittals(p):
    """One submittal per spec section, dated back from the material's order-by date (2 weeks for review)."""
    status = p.get("submittal_status", {})
    groups = {}
    for b in p.get("bom", []):
        g = groups.setdefault(b["csi"], {"csi": b["csi"], "items": [], "lead_p90": 0, "needed_by": b["needed_by"], "order_by": b["order_by"]})
        g["items"].append(b["desc"])
        g["lead_p90"] = max(g["lead_p90"], b["lead_p90"])
        g["needed_by"] = min(g["needed_by"], b["needed_by"])
        g["order_by"] = min(g["order_by"], b["order_by"])
    out = []
    today = dt.date.today()
    for csi, g in sorted(groups.items()):
        if g["lead_p90"] < 1:   # commodity items bought off the shelf rarely need a formal submittal
            continue
        submit_by = dt.date.fromisoformat(g["order_by"]) - dt.timedelta(weeks=2)
        stt = status.get(csi, {})
        state = stt.get("status", "not submitted")
        risk = "ok" if p.get("start_guess") else "late" if (submit_by < today and state in ("not submitted", "revise & resubmit")) else (
            "due soon" if submit_by < today + dt.timedelta(weeks=2) and state == "not submitted" else "ok")
        row = {"csi": csi, "desc": ", ".join(g["items"][:4]) + ("…" if len(g["items"]) > 4 else ""), "lead_p90": g["lead_p90"],
               "submit_by": submit_by.isoformat(), "order_by": g["order_by"], "needed_by": g["needed_by"], "status": state,
               "updated": stt.get("date", ""), "risk": risk}
        spec = _spec_for(p, csi)
        if spec:   # the project's own section: its SD list says what this package must include and who approves it
            sd = spec.get("sd_submittals") or []
            row["spec_section"] = spec["section"]
            row["spec_items"] = [f"{x['sd']} {x['item']}" + (f" ({x['cls']})" if x["cls"] else "") for x in sd][:15] or spec.get("submittals", [])[:15]
            row["gov_approval"] = sum(1 for x in sd if x["cls"] in ("G", "S"))
        out.append(row)
    return out

def _spec_for(p, csi):
    """The project's specification section with the same number as a BOM group (first match on the base number)."""
    base = re.sub(r"\D", "", str(csi or ""))[:6]
    if len(base) < 6:
        return None
    for sec in (p.get("docs") or {}).get("specs", []):
        if re.sub(r"\D", "", sec.get("section", ""))[:6] == base:
            return sec
    return None

def refresh(p):
    for co in p.get("cos", []):
        price_co(p, co)
    p["submittals"] = submittals(p)
    p["gc_summary"] = {"bids": bid_summary(p),
                       "rfis_open": sum(1 for r in p.get("rfis", []) if r["status"] in ("draft", "open")),
                       "cos_pending": round(sum(c["total"] for c in p.get("cos", []) if c["status"] == "pending"), 2),
                       "cos_approved": round(sum(c["total"] for c in p.get("cos", []) if c["status"] == "approved"), 2),
                       "submittals_late": sum(1 for s in p["submittals"] if s["risk"] == "late")}
    return p

# ------------------------------------------------------------------ assistant
def project_brief(p, limit=9000):
    """Compact plain-text picture of the project for the assistant."""
    i, T = p["info"], p.get("totals", {})
    L = [f"Project: {i.get('name')} | {i.get('location') or i.get('state')} | {i.get('gsf')} SF | {i.get('labor')} | start {i.get('start_date')}, {i.get('duration_weeks')} weeks",
         f"Estimate: total ${T.get('total', 0):,.0f} (direct ${T.get('direct', 0):,.0f}, material ${T.get('material', 0):,.0f}, labor ${T.get('labor', 0):,.0f}, subcontractors' overhead and profit ${T.get('sub', 0):,.0f}); ${T.get('per_sf', 0):,.2f}/SF",
         "Takeoff:"]
    L += [f"  {t['code']} {t['desc']}: {t['qty']:,.0f} {t['unit']} ${t.get('total', 0):,.0f} [{t['method']}, {t['confidence']}]" for t in p.get("takeoff", [])]
    late = [b for b in p.get("bom", []) if b["status"] != "ok"]
    if late:
        L.append("Procurement risk: " + "; ".join(f"{b['desc']} p90 {b['lead_p90']}wk order by {b['order_by']} ({b['status']})" for b in late[:10]))
    if p.get("ve"):
        L.append("Value engineering: " + "; ".join(f"{v['title']} saves ${v['savings']:,.0f}" + (" [accepted]" if v["accepted"] else "") for v in p["ve"][:10] if v["savings"] > 0))
    lv = level(p)
    for x in lv:
        if x["bids"]:
            L.append(f"Bids {x['name']} (estimate ${x['estimate']:,.0f}): " + "; ".join(f"{b['bidder']} ${b['amount']:,.0f} leveled ${b['leveled']:,.0f}" + (f" missing {','.join(b['missing'])}" if b["missing"] else "") for b in x["bids"]))
    if p.get("rfis"):
        L.append("RFIs: " + "; ".join(f"#{r['no']} {r['subject']} ({r['status']})" for r in p["rfis"][:15]))
    if p.get("cos"):
        L.append("Change orders: " + "; ".join(f"CO{c['no']} {c['title']} ${c['total']:,.0f} ({c['status']})" for c in p["cos"][:15]))
    W = p.get("walls") or {}
    if W.get("walls"):
        L.append("Retaining walls read from the drawings: " + "; ".join(
            f"{w['id']} {w.get('type') or 'type unknown'} {w.get('length') or '?'} LF avg {w.get('avg_ht') or '?'} ft max {w.get('max_ht') or '?'} ft {w.get('cond') or ''}".strip()
            for w in W["walls"]))
        if W.get("geotech"):
            L.append("Soil report: " + "; ".join(f"{g['topic']}: {g['finding'][:120]}" for g in W["geotech"][:10]))
        ws = p.get("walls_state") or {}
        if ws.get("bid"):
            L.append(f"Wall estimate saved {ws.get('saved')}: bid ${ws['bid']:,.0f}" + "".join(f", {k} {v}" for k, v in (ws.get("summary") or {}).items()))
    lg = (p.get("docs") or {}).get("legend") or {}
    if lg.get("abbrevs"):   # the project's own abbreviations govern over generic meanings
        L.append("Abbreviations as the project's drawings define them (use these meanings; they govern over generic ones): " + "; ".join(
            f"{a['abbr']} = {a['meaning']}" + (f" (not the generic {a['library'][0]['meaning'].lower()})" if a.get("status") == "differs" and a.get("library") else "")
            for a in lg["abbrevs"][:80]))
    if lg.get("symbols"):
        L.append("Legend symbols on the drawings: " + "; ".join(f"{y['text']} ({y['sheet']})" for y in lg["symbols"][:30]))
    notes = [n for s in p.get("sheets", []) for n in s.get("notes", [])][:12]
    if notes:
        L.append("Drawing notes: " + "; ".join(notes))
    return "\n".join(L)[:limit]

def chat(p, messages):
    st = store.get_settings()
    import requests
    sysmsg = ("You are Bidline Assist, the AI assistant inside a general contractor's estimating and preconstruction program. "
              "You run locally on the contractor's own computer. Answer from the project data below; when the data does not say, say so. "
              "Be concise and practical, use dollar figures and quantities from the data, and suggest the next action in the program "
              "(Takeoff, Bill of materials, Value engineering, Bid leveling, RFIs, Change orders, Submittals) when useful.\n\nPROJECT DATA\n" + project_brief(p))
    last = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), "")
    try:   # methods from Bidline's knowledge library that match the question, each with its record id to cite
        import knowledge
        methods = knowledge.context_for(last)
    except Exception:   # noqa: BLE001 - the assistant answers without them
        methods = ""
    if methods:
        sysmsg += ("\n\nMETHODS FROM BIDLINE'S KNOWLEDGE LIBRARY (use them when they answer the question and cite the record id in brackets; "
                   "the project's own documents govern where they differ)\n" + methods)
    msgs = [{"role": "system", "content": sysmsg}] + [{"role": m["role"], "content": str(m["content"])[:6000]}
                                                      for m in messages[-12:] if m.get("role") in ("user", "assistant")]
    r = requests.post(st["ollama_url"].rstrip("/") + "/api/chat",
                      json={"model": st["vision_model"], "messages": msgs, "stream": False, "options": {"temperature": 0.3, "num_ctx": 16384}},
                      timeout=st["vision_timeout_s"])
    r.raise_for_status()
    return r.json()["message"]["content"]

PKG_WORDS = {"drywall": r"drywall|gypsum|gwb|framing|metal stud", "act": r"acoustical|act\b|ceiling tile", "flooring": r"flooring|carpet|lvt|vinyl",
             "tile": r"\btile\b|porcelain|ceramic", "paint": r"paint|coating|wallcovering", "doors": r"doors?\b|frames|hardware",
             "storefront": r"storefront|glazing|glass", "millwork": r"millwork|casework", "fp": r"fire protection|sprinkler",
             "plumbing": r"plumbing", "hvac": r"hvac|mechanical", "electrical": r"electrical|lighting", "lowvolt": r"low.voltage|data|cabling",
             "fa": r"fire alarm", "demo": r"demolition", "specialties": r"specialties|toilet accessories", "sealants": r"sealants|caulk"}


def read_bid(p, text, package_hint=None):
    """A proposal read without the local AI: the rule-based reader (readers.py), with everything it has been taught."""
    import readers
    pk = packages(p)
    r = readers.read_proposal(text)
    key = package_hint if package_hint in pk else None
    if not key:
        low = text.lower()
        key = next((k for k in pk if re.search(PKG_WORDS.get(k, r"$^"), low)), None) or next(iter(pk), "other")
    alts = "; ".join(f"{a['desc']}: {'add' if a['amount'] >= 0 else 'deduct'} ${abs(a['amount']):,.0f}" for a in r["alternates"])
    return {"bidder": r["bidder"] or "Unknown bidder", "package": key, "amount": r["amount"] or 0.0, "includes": [], "excludes": [],
            "exclusions_text": r["exclusions"][:20], "alternates": alts, "reader": "rules",
            "notes": "Read by Bidline's proposal reader (the local AI is off). Check the amount and scope; corrections teach it."}


def extract_bid(p, text, package_hint=None):
    """Read a pasted sub proposal: bidder, price, which of our scope lines it covers, written exclusions. The proposals
    you corrected before go into the prompt as worked examples (readers.examples)."""
    import readers
    st = store.get_settings()
    pk = packages(p)
    scope = "\n".join(f"{k} ({v['name']}): " + ", ".join(f"{s['code']} {s['desc']}" for s in v["scope"]) for k, v in pk.items())
    shots = "".join(f"\n\nA PROPOSAL A PERSON CHECKED\n{e['input'][:2500]}\nITS CORRECT READING\n{json.dumps(e['output'], default=str)}"
                    for e in readers.examples("proposal", text, 2))
    prompt = ("You are a general contractor's estimator leveling subcontractor bids. Read this proposal and map it to our bid packages.\n\n"
              f"OUR BID PACKAGES AND SCOPE LINES\n{scope}{shots}\n\nPROPOSAL\n{text[:20000]}\n\n"
              'Reply with JSON only: {"bidder":"company","package":"package key from the list","amount":0,"includes":["scope codes clearly included"],'
              '"excludes":["scope codes excluded or not mentioned"],"exclusions_text":["exclusions and qualifications as written"],"alternates":"","valid_until":""}')
    r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, timeout=st["vision_timeout_s"])
    key = r.get("package") if r.get("package") in pk else (package_hint or next(iter(pk), "other"))
    codes = {s["code"] for s in pk.get(key, {"scope": []})["scope"]}
    return {"bidder": str(r.get("bidder") or "Unknown bidder"), "package": key, "amount": _num(r.get("amount")),
            "includes": [c for c in (r.get("includes") or []) if c in codes], "excludes": [c for c in (r.get("excludes") or []) if c in codes],
            "exclusions_text": [str(x) for x in (r.get("exclusions_text") or [])][:20], "alternates": str(r.get("alternates") or ""),
            "notes": "Read from pasted proposal by the local AI. Check the amount and scope."}

def _num(v):
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(v)) or 0)
    except ValueError:
        return 0.0

def add_bid(p, b):
    p.setdefault("bids", [])
    pk = packages(p).get(b.get("package"), {"scope": []})
    codes = [s["code"] for s in pk["scope"]]
    rec = {"id": _id(), "bidder": b.get("bidder") or "Bidder", "package": b.get("package"), "amount": _num(b.get("amount")),
           "includes": b.get("includes") if b.get("includes") is not None else codes, "excludes": b.get("excludes") or [],
           "exclusions_text": b.get("exclusions_text") or [], "alternates": b.get("alternates", ""), "notes": b.get("notes", ""),
           "received": _today(), "selected": False}
    if b.get("source_text") and isinstance(b.get("read"), dict):    # read from a proposal: kept so a correction can teach the reader
        rec["source_text"], rec["read"] = str(b["source_text"])[:12000], b["read"]
    p["bids"].append(rec)
    return rec
