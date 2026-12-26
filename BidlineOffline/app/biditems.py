"""Allowances and alternates read from the bid documents.

Sources, in issue order: specification sections (01 21 00 Allowances and 01 23 00 Alternates, or wherever an item is
scheduled), the bid / proposal form, addenda, and notes on the drawings. A numbered item ("Allowance No. 2:",
"Alternate No. 1 - Add:", "ADD ALTERNATE 3") is read with the lines under it; a sentence such as "Include an allowance
of $5,000 for signage" is read too. When a later issue gives the same item a different amount, the later amount
stands and the earlier one is kept in the item's history.

The user's decisions (carry an allowance, the quantity of a unit-cost allowance, the price of an alternate and whether
the proposal offers it) are kept in p["bid_items_state"] and applied by state() below. Carried allowances go into the
forecast and the proposal; priced alternates go into the proposal.
"""
import re

ITEM = re.compile(r"^[ \t]*(?:[A-Z][.)]|\d{1,2}[.)]|\(\w\)|[-\u2022*])?[ \t]*(?P<sign>(?i:add(?:itive)?|deduct(?:ive)?|credit)\s+)?"
                  r"(?P<kind>(?i:allowance|alternate))\s*(?:(?i:no\.?|number|#)\s*)?(?P<no>\d{1,3}|[A-H])\b(?P<rest>.*)$", re.M)
STOP = re.compile(r"^\s*(?:[A-Z]\.\s|\d+\.\d+\s|PART\s+\d|SECTION\s|END OF SECTION)", re.I)
MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
UNITS = [("SF", r"square f(?:oo|ee)t|sq\.?\s?ft\.?|SF"), ("SY", r"square yards?|SY"), ("CY", r"cubic yards?|CY"),
         ("LF", r"lineal f(?:oo|ee)t|linear f(?:oo|ee)t|LF"), ("TON", r"tons?"), ("EA", r"each|EA"), ("HR", r"hours?|HR"),
         ("LB", r"pounds?|LBS?")]
PER = re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?\s*(?:per|/)\s*(" + "|".join(u for _, u in UNITS) + r")\b", re.I)
QTY = re.compile(r"\b(\d[\d,]*(?:\.\d+)?)\s*(" + "|".join(u for _, u in UNITS) + r")\b", re.I)
SENT = re.compile(r"(?i)\b(?:include|carry|provide)\b[^.$]{0,60}?\ballowance\b[^.$]{0,40}?\$\s?(\d[\d,]*(?:\.\d{2})?)"
                  r"(?:\s*(?:per|/)\s*\w+(?:\s\w+)?)?\s*(?:for|to cover)\s+([^.;\n]{3,160})")
GENERIC = re.compile(r"^(?:(?:lump[- ]sum|unit[- ]cost|quantity|contingency|cash)\s+allowance|allowance|add|deduct|additive|deductive)?\W*$", re.I)


def _unit(word):
    for u, rx in UNITS:
        if re.fullmatch(rx, word.strip(), re.I):
            return u
    return ""


def _num(s):
    return float(s.replace(",", ""))


def _clean(s):
    s = re.sub(r"_{2,}|\.{3,}", " ", s)
    s = re.sub(r"\bDollars\b|\(\s*\$?\s*\)?\s*$|\$\s*(?!\d)", " ", s, flags=re.I)   # the blanks of a bid form
    s = re.sub(r"\s+", " ", s).strip(" :.,-\u2013\u2014()")
    return re.sub(r"^(?:include|carry|provide)\s+(?:the\s+(?:lump[- ]sum\s+)?sum\s+of\s+)?", "", s, flags=re.I)


def _blocks(text):
    lines = text.splitlines()
    hits = [(i, m) for i, ln in enumerate(lines) for m in [ITEM.match(ln)] if m]
    for j, (i, m) in enumerate(hits):
        end = hits[j + 1][0] if j + 1 < len(hits) else len(lines)
        body = [lines[i]]
        for ln in lines[i + 1:min(end, i + 10)]:
            if STOP.match(ln):
                break
            body.append(ln)
        yield m, "\n".join(body)


def _item(m, block):
    kind = m.group("kind").lower()
    no = m.group("no")
    rest = _clean(m.group("rest"))
    flat = re.sub(r"\s+", " ", block)
    lines = [l.strip() for l in block.splitlines()[1:] if l.strip()]
    desc = rest
    # "Lump-Sum Allowance: Include the sum of $25,000 for exterior signage." -> exterior signage
    parts = [p for p in re.split(r":\s+", rest) if p]
    if parts and GENERIC.match(parts[0]) and len(parts) > 1:
        desc = _clean(": ".join(parts[1:]))
    it = {"kind": kind, "no": no, "text": flat[:500]}
    if kind == "allowance":
        mm = MONEY.search(flat)
        per = PER.search(flat)
        it["amount"] = _num(mm.group(1)) if mm else None
        it["unit"] = _unit(per.group(1)) if per else ""
        q = None if mm else QTY.search(flat)
        it["qty"] = _num(q.group(1)) if q else None
        if q:
            it["unit"] = _unit(q.group(2))
        it["type"] = ("contingency" if re.search(r"contingency", flat, re.I) else "unit cost" if per else
                      "quantity" if (q or re.search(r"quantity allowance", flat, re.I)) else "lump sum")
        f = re.search(r"\b(?:for|to cover)\s+([^.;]{3,160})", flat)
        if f and (not desc or GENERIC.match(desc) or "$" in desc or re.search(r"\ballowance of\b", desc, re.I)):
            desc = _clean(f.group(1))
    else:
        sign = (m.group("sign") or "").lower()
        it["type"] = ("deduct" if sign.startswith(("deduct", "credit")) or re.search(r"\b(deduct(?:ive)?|credit)\b", flat, re.I) else
                      "add" if sign.startswith("add") or re.search(r"\b(add(?:itive)?)\b", flat, re.I) else "add or deduct")
        base = re.search(r"Base Bid:\s*([^\n]+)", block, re.I)
        alt = re.search(r"\n\s*(?:\d+\.\s*)?Alternate:\s*([^\n]+)", block, re.I)
        it["base"] = _clean(base.group(1))[:200] if base else ""
        it["alt"] = _clean(alt.group(1))[:200] if alt else ""
        desc = re.sub(r"^\(?(?:add|deduct|additive|deductive)\)?\s*[:\-\u2013\u2014]\s*|^\((?:add|deduct)\)\s*", "", desc, flags=re.I)
        desc = re.sub(r"\$\s*[\d,.]*\s*$", "", desc).strip()
        mm = MONEY.search(flat)
        it["amount"] = _num(mm.group(1)) if mm else None
    if (not desc or GENERIC.match(desc)) and lines:
        desc = _clean(lines[0])
    if it.get("type") == "contingency" and "contingency" not in desc.lower():
        desc = f"Contingency allowance ({desc})" if desc else "Contingency allowance"
    it["desc"] = desc[:200]
    return it


def extract(pages):
    """pages: [{sid, where, set, doc_type, section, text}] in issue order. Returns {allowances, alternates}."""
    found, order = {}, []
    for pg in pages:
        text = pg["text"] or ""
        seen_amounts = set()
        for m, block in _blocks(text):
            it = _item(m, block)
            if it["kind"] == "allowance" and it.get("amount"):
                seen_amounts.add(it["amount"])
            _merge(found, order, it, pg)
        if pg["doc_type"] == "spec" or re.search(r"allowance", text, re.I):
            n = 0
            for s in SENT.finditer(text):
                amt = _num(s.group(1))
                if amt in seen_amounts:
                    continue   # the sentence inside a numbered item already read
                n += 1
                desc = _clean(s.group(2))
                it = {"kind": "allowance", "no": "", "desc": desc[:200], "amount": amt, "unit": "", "qty": None,
                      "type": "contingency" if re.search(r"contingency", s.group(0), re.I) else "lump sum",
                      "text": re.sub(r"\s+", " ", s.group(0))[:500]}
                per = PER.search(s.group(0))
                if per:
                    it["unit"], it["type"] = _unit(per.group(1)), "unit cost"
                _merge(found, order, it, pg)
    out = {"allowances": [], "alternates": []}
    for k in order:
        it = found[k]
        out["allowances" if it["kind"] == "allowance" else "alternates"].append(it)
    for lst in out.values():
        lst.sort(key=lambda x: (not x["no"], int(x["no"]) if str(x["no"]).isdigit() else 999, str(x["no"]), x["desc"]))
    return out


def _key(it):
    if it["no"]:
        return f"{'ALW' if it['kind'] == 'allowance' else 'ALT'}-{it['no']}"
    return "ALW-" + re.sub(r"[^a-z0-9]+", "-", it["desc"].lower())[:40].strip("-")


def _merge(found, order, it, pg):
    k = _key(it)
    src = {"sid": pg["sid"], "where": pg["where"], "set": pg.get("set", ""), "doc_type": pg["doc_type"], "section": pg.get("section", "")}
    if k not in found:
        it["id"] = k
        it["sources"] = [src]
        it["history"] = []
        found[k] = it
        order.append(k)
        return
    cur = found[k]
    if not any(s["sid"] == src["sid"] for s in cur["sources"]):
        cur["sources"].append(src)
    if len(it["desc"]) > len(cur["desc"]) and not GENERIC.match(it["desc"]):
        cur["desc"] = it["desc"]
    for f in ("unit", "base", "alt", "qty"):
        if it.get(f) and not cur.get(f):
            cur[f] = it[f]
    if it.get("type") and cur.get("type") in ("lump sum", "add or deduct") and it["type"] not in ("lump sum", "add or deduct"):
        cur["type"] = it["type"]
    if it.get("amount") is not None:
        if cur.get("amount") is not None and abs(cur["amount"] - it["amount"]) > 0.005 and src["set"] != cur["sources"][0]["set"]:
            cur["history"].append({"amount": cur["amount"], "set": cur["sources"][0]["set"],
                                   "changed_to": it["amount"], "by": f"{src['set']} ({src['where']})"})
            cur["amount"] = it["amount"]
        elif cur.get("amount") is None:
            cur["amount"] = it["amount"]


def pages_for(p, texts, specs):
    """The current pages to read, in issue order, with the specification section each page belongs to."""
    sec_of = {}
    for x in specs or []:
        for sid in x.get("pages", []):
            sec_of.setdefault(sid, x["section"])
    files_seq = {f["name"]: i for i, f in enumerate(p.get("files", []))}
    out = []
    for s in sorted(p.get("sheets") or [], key=lambda s: (s.get("set_seq", 0), files_seq.get(s["file"], 0), s["page"])):
        if s.get("superseded_by"):
            continue
        where = s.get("sheet_no") or f"{s['file']} p.{s['page']}"
        out.append({"sid": s["id"], "where": where, "set": s.get("set", "Bid set"), "doc_type": s.get("doc_type", ""),
                    "section": sec_of.get(s["id"], ""), "text": texts.get(s["id"], "")})
    return out


def state(p):
    """The items with the user's decisions applied: carry, quantity and carried amount for allowances; price and
    whether the proposal offers it for alternates."""
    B = ((p.get("docs") or {}).get("bid_items")) or {"allowances": [], "alternates": []}
    S = p.get("bid_items_state") or {}
    alw, alt = [], []
    for a in B.get("allowances", []):
        st = S.get(a["id"], {})
        qty = st.get("qty", a.get("qty"))
        amount = st.get("amount")
        if amount is None:
            if a["type"] == "unit cost":
                amount = (a["amount"] or 0) * float(qty or 0) if a.get("amount") is not None else None
            else:
                amount = a.get("amount")
        default = a["type"] in ("lump sum", "contingency") and a.get("amount") is not None
        carry = bool(st.get("carry", default)) and bool(amount)
        alw.append({**a, "qty": qty, "carried_amount": round(float(amount), 2) if amount else 0.0, "carry": carry,
                    "note": st.get("note", "")})
    for a in B.get("alternates", []):
        st = S.get(a["id"], {})
        price = st.get("price")
        alt.append({**a, "price": price, "include": bool(st.get("include", True)) and price not in (None, ""),
                    "note": st.get("note", "")})
    return {"allowances": alw, "alternates": alt}


def forecast_items(p):
    out = []
    for a in state(p)["allowances"]:
        if a["carry"] and a["carried_amount"]:
            src = a["sources"][0]
            out.append({"id": a["id"], "source": "Bid documents", "ref": f"Allowance {a['no']}".strip() if a["no"] else "Allowance",
                        "desc": a["desc"], "amount": a["carried_amount"], "status": "allowance", "prob": 1.0,
                        "basis": f"Allowance the bid documents require ({src['section'] or src['where']})",
                        "where": ", ".join(s["where"] for s in a["sources"][:2])})
    return out


def proposal_lines(p):
    """Carried allowances and priced alternates for the proposal: ([{desc, amount}], [{desc, amount}])."""
    S = state(p)
    alw = [{"desc": (f"Allowance {a['no']}: " if a["no"] else "") + a["desc"], "amount": round(a["carried_amount"], 2)}
           for a in S["allowances"] if a["carry"] and a["carried_amount"]]
    alt = []
    for a in S["alternates"]:
        if a["include"]:
            v = abs(float(a["price"]))
            v = -v if a["type"] == "deduct" else v
            tag = " (deduct)" if a["type"] == "deduct" and "deduct" not in a["desc"].lower() else ""
            alt.append({"desc": f"Alternate {a['no']}: {a['desc']}{tag}" if a["no"] else a["desc"] + tag, "amount": round(v, 2)})
    return alw, alt


def checks(p):
    S = state(p)
    out = []
    unpriced = [a for a in S["alternates"] if a.get("price") in (None, "")]
    if unpriced:
        out.append(f"The bid documents list {len(unpriced)} alternate{'s' if len(unpriced) != 1 else ''} with no price yet "
                   f"({', '.join(('No. ' + a['no']) if a['no'] else a['desc'][:30] for a in unpriced[:6])}). "
                   f"Price {'them' if len(unpriced) != 1 else 'it'} on Review, Allowances & alternates.")
    loose = [a for a in S["allowances"] if not a["carry"]]
    if loose:
        out.append(f"{len(loose)} allowance{'s' if len(loose) != 1 else ''} from the bid documents {'are' if len(loose) != 1 else 'is'} not carried "
                   "in the bid. Check Review, Allowances & alternates.")
    return out
