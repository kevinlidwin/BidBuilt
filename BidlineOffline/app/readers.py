"""Document readers that learn from corrections: supplier quotes, subcontractor proposals and specification sections.

Each reader works without the local AI: rules for the usual wording, plus what it has been taught. A correction (on the
bid leveling page, the Models page or the AI learning page) teaches it in two ways:

  learned cues     the words that stood before a value it missed ("our price for this work is", "prices firm for") are
                   kept and looked for next time: learned_cues(task, field, cue) in the learning store
  worked examples  the document and its corrected reading are kept; when the local AI reads a similar document, the
                   closest examples go into its prompt (in-context learning): ai_examples(task, input, output)

  rows_from_pdf(bytes) / rows_from_text(text)   a document as rows of cells, whichever way it came
  read_quote(rows) / read_proposal(text) / read_spec(text)   rule-based readings
  ai_read(task, text)                           the local AI's reading, with worked examples (None if it is not running)
  learn_from(task, text, wrong, right)          teach: cues for the fields it missed, and a worked example
"""
import datetime as dt, json, math, re, time
import store

# ------------------------------------------------------------------ documents as rows of cells
def rows_from_pdf(data):
    """Each page's words grouped into lines by height, and each line split into cells where a wide gap separates them
    (a table's columns, a label and its value)."""
    import pymupdf
    doc = pymupdf.open("pdf", data)
    rows = []
    for page in doc:
        words = page.get_text("words")
        words.sort(key=lambda w: (round((w[1] + w[3]) / 2), w[0]))
        lines = []
        for w in words:
            yc = (w[1] + w[3]) / 2
            if lines and abs(lines[-1]["y"] - yc) <= 2.6:
                lines[-1]["w"].append(w)
            else:
                lines.append({"y": yc, "w": [w]})
        for ln in lines:
            ws = sorted(ln["w"], key=lambda w: w[0])
            cells, cur = [], [ws[0]]
            for a, b in zip(ws, ws[1:]):
                if b[0] - a[2] > max(7.0, (a[3] - a[1]) * 0.95):
                    cells.append(cur)
                    cur = [b]
                else:
                    cur.append(b)
            cells.append(cur)
            rows.append([_lig(" ".join(w[4] for w in c)) for c in cells])
    return rows


def _lig(s):
    return (s.replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\ufb00", "ff").replace("\ufb03", "ffi").replace("\ufb04", "ffl")
            .replace("\u2019", "'"))


def rows_from_text(text):
    return [[c.strip() for c in re.split(r"\t|\s{2,}|\s\|\s", ln) if c.strip()] for ln in str(text or "").splitlines() if ln.strip()]


def text_of(rows):
    return "\n".join(" ".join(r) for r in rows)


# ------------------------------------------------------------------ values
MONEY = re.compile(r"(?<![\w.])-?\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?(?!\d)|(?<![\w.$,])\d{1,3}(?:,\d{3})+(?:\.\d{2})?(?![\d,])")
NUM = re.compile(r"(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?")


def money(s):
    try:
        return float(re.sub(r"[^\d.\-]", "", str(s)))
    except ValueError:
        return None


def first_money(s):
    m = MONEY.search(s or "")
    return money(m.group(0)) if m else None


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(s):
    s = str(s or "").strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", s)
    if m:
        y = int(m.group(3)); y = y + 2000 if y < 100 else y
        try:
            return dt.date(y, int(m.group(1)), int(m.group(2)))
        except ValueError:
            return None
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b", s)
    if m and m.group(1)[:3].lower() in MONTHS:
        return dt.date(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
    m = re.search(r"\b(\d{1,2})-([A-Za-z]{3})-(\d{4})\b", s)
    if m and m.group(2).lower() in MONTHS:
        return dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    return None


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "").lower()).strip()


# ------------------------------------------------------------------ learned cues
def cues(task, field):
    con = store.db()
    out = [r["cue"] for r in con.execute("SELECT cue FROM learned_cues WHERE task=? AND field=? ORDER BY uses DESC, id", (task, field))]
    con.close()
    return out


def all_cues():
    con = store.db()
    out = [dict(r) for r in con.execute("SELECT * FROM learned_cues ORDER BY task, field, uses DESC")]
    con.close()
    return out


def add_cue(task, field, cue, source="correction"):
    cue = _norm(cue).strip(" :;,.-—–")
    if len(cue) < 3:
        return False
    con = store.db()
    con.execute("INSERT INTO learned_cues(task, field, cue, uses, source, updated) VALUES(?,?,?,1,?,?) "
                "ON CONFLICT(task, field, cue) DO UPDATE SET uses=uses+1, updated=excluded.updated",
                (task, field, cue[:80], source, time.strftime("%Y-%m-%d %H:%M")))
    con.commit()
    con.close()
    return True


def remove_cue(cid):
    con = store.db()
    con.execute("DELETE FROM learned_cues WHERE id=?", (int(cid),))
    con.commit()
    con.close()


def _after(text, cue, width=220):
    """The text after each place the cue appears (case and spacing ignored)."""
    t = _norm(text)
    out, i = [], t.find(cue)
    while i >= 0:
        out.append(t[i + len(cue): i + len(cue) + width])
        i = t.find(cue, i + 1)
    return out


NUMBER_WORDS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
                   "eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million and dollars".split())


def _cue_before(text, value_rx, max_words=6):
    """The words just before the first place a value appears: the label a reader should look for next time. The amount
    written out in words before its figures ("Fifty Thousand Dollars ($50,000)") is skipped: the label is before it."""
    t = _norm(text)
    m = re.search(value_rx, t)
    if not m:
        return None
    head = re.split(r"[\n.;!?]", t[:m.start()])[-1]
    head = re.sub(r"[\(\[]\s*$", "", head).strip(" :=$-—–(")
    words = [w for w in re.split(r"\s+", head) if w]
    while words and all(p in NUMBER_WORDS for p in re.split(r"-", words[-1].strip(",()")) if p):
        words.pop()
    head = " ".join(words)
    head = re.split(r"[,:]", head)[-1].strip() or head            # the clause the value belongs to
    words = [w for w in head.split(" ") if w]
    if not words:
        return None
    return " ".join(words[-max_words:])


def _money_rx(v):
    v = abs(float(v))
    whole = f"{v:,.0f}" if abs(v - round(v)) < 0.005 else f"{v:,.2f}"
    alt = whole.replace(",", "")
    return r"\$?\s?(?:" + re.escape(whole) + "|" + re.escape(alt) + r")(?:\.00)?(?!\d)"


def _num_rx(v):
    v = float(v)
    s = f"{v:g}"
    s2 = f"{v:,.0f}" if v >= 1000 and abs(v - round(v)) < 1e-9 else s
    return r"(?<![\d.])(?:" + re.escape(s2) + "|" + re.escape(s) + r")(?![\d])"


# ------------------------------------------------------------------ worked examples for the local AI
def examples(task, text, k=2):
    con = store.db()
    rows = [dict(r) for r in con.execute("SELECT id, input, output FROM ai_examples WHERE task=? ORDER BY id DESC LIMIT 200", (task,))]
    con.close()
    if not rows:
        return []
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    docs = [r["input"] for r in rows]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=40000).fit(docs + [text])
    sim = cosine_similarity(vec.transform([text]), vec.transform(docs))[0]
    best = sorted(range(len(rows)), key=lambda i: -sim[i])[:k]
    return [{"input": rows[i]["input"], "output": json.loads(rows[i]["output"]), "similarity": round(float(sim[i]), 2)} for i in best if sim[i] > 0.05]


def add_example(task, text, output, source="correction"):
    con = store.db()
    con.execute("INSERT INTO ai_examples(task, input, output, source, created) VALUES(?,?,?,?,?)",
                (task, str(text)[:6000], json.dumps(output, default=str)[:6000], source, time.strftime("%Y-%m-%d %H:%M")))
    con.commit()
    con.close()


def example_rows():
    con = store.db()
    out = [{"id": r["id"], "task": r["task"], "source": r["source"], "created": r["created"], "input": r["input"][:160],
            "output": r["output"][:300]} for r in con.execute("SELECT * FROM ai_examples ORDER BY id DESC")]
    con.close()
    return out


def remove_example(eid):
    con = store.db()
    con.execute("DELETE FROM ai_examples WHERE id=?", (int(eid),))
    con.commit()
    con.close()


# ------------------------------------------------------------------ supplier quotes
QUOTE_HEAD = {"desc": ("description", "product", "item / description", "material"), "qty": ("qty", "quantity", "qty ord"),
              "unit": ("unit", "uom", "u/m"), "price": ("unit price", "net price", "price each", "price", "net"),
              "ext": ("extended", "ext price", "amount", "ext", "total")}
NOT_MATERIAL_LINE = re.compile(r"\b(freight|delivery|fuel|surcharge|sales tax|tax|handling|shipping)\b", re.I)
DATE_CUES = ["quote date", "date"]
VALID_RX = re.compile(r"valid (?:for )?(\d{1,3}) days", re.I)


HEAD_RX = {"desc": r"\b(description|product|item|material)\b", "qty": r"\b(qty|quantity|qty ord)\b", "unit": r"\b(unit|uom|u/m)\b",
           "price": r"\b(price|net|each|rate)\b", "ext": r"\b(ext|extended|amount|total)\b"}


def _header(row):
    """A table's heading row: at least four of description, quantity, unit, price and extended, however the cells split."""
    j = " ".join(row).lower()
    if MONEY.search(j):
        return False
    return sum(1 for rx in HEAD_RX.values() if re.search(rx, j)) >= 4


_PRICE_TOK = re.compile(r"^-?\$?\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?$|^-?\$?\d+(?:\.\d{1,4})?$")


def _quote_line(joined):
    """One priced line: [line no.] description quantity [unit] unit-price extended. The quantity times the price must
    come to the extended amount (within 2 %), so a phone number or a date never passes for a line."""
    toks = joined.split()
    if len(toks) < 4:
        return None
    if not (_PRICE_TOK.match(toks[-1]) and _PRICE_TOK.match(toks[-2])):
        return None
    ext, price = money(toks[-1]), money(toks[-2])
    i = len(toks) - 3
    unit = ""
    if re.fullmatch(r"[A-Za-z]{1,4}", toks[i]):
        unit, i = toks[i].upper(), i - 1
    if i < 0 or not re.fullmatch(r"\d[\d,]*(?:\.\d+)?", toks[i]):
        return None
    qty = money(toks[i])
    if not (ext and price and qty) or abs(qty * price - ext) > max(0.02 * ext, 0.05):
        return None
    start = 1 if re.fullmatch(r"\d{1,3}", toks[0]) and i > 1 else 0
    desc = " ".join(toks[start:i]).strip()
    if not desc:
        return None
    return {"desc": desc, "qty": qty, "unit": unit, "unit_price": price, "ext": ext,
            "kind": "other" if NOT_MATERIAL_LINE.search(desc) else "material"}


def read_quote(rows, task="quote"):
    text = text_of(rows)
    out = {"vendor": "", "quote_no": "", "date": None, "valid_days": None, "state": "", "lines": [], "total": None}
    for r in rows[:3]:
        c = r[0].strip()
        if c and not re.search(r"quotation|quote|page \d", c, re.I) and not re.match(r"^[\d$(]", c):
            out["vendor"] = c
            break
    m = re.search(r"(?:quote|quotation|ref)\s*(?:no\.?|#|number)?\s*[:#]?\s*([A-Z]{0,3}\d{4,})", text, re.I)
    if m:
        out["quote_no"] = m.group(1)
    for cue in cues(task, "date") + DATE_CUES:            # what you taught it first, then the usual labels
        for tail in _after(text, cue + ":") + _after(text, cue):
            d = parse_date(tail[:40])
            if d:
                out["date"] = d.isoformat()
                break
        if out["date"]:
            break
    m = VALID_RX.search(text)
    if m:
        out["valid_days"] = int(m.group(1))
    else:
        for cue in cues(task, "valid_days"):
            for tail in _after(text, cue):
                n = re.match(r"\s*:?\s*(\d{1,3})\s*days", tail)
                d = parse_date(tail[:30])
                if n:
                    out["valid_days"] = int(n.group(1))
                elif d and out["date"]:
                    out["valid_days"] = (d - dt.date.fromisoformat(out["date"])).days
                if out["valid_days"] is not None:
                    break
            if out["valid_days"] is not None:
                break
    import ml
    states = ml.regions()["states"]
    m = re.search(r"ship\s*to\s*:?.*?,\s*([A-Z]{2})\b", text, re.I)
    if m and m.group(1).upper() in states:
        out["state"] = m.group(1).upper()
    # the line table: read each row from the right (extended, unit price, unit, quantity), whatever its columns
    hi = next((i for i, r in enumerate(rows) if _header(r)), None)
    mt = ml.Matcher()
    if hi is not None:
        last = None
        for r in rows[hi + 1:]:
            joined = " ".join(r).strip()
            first_word = joined.split(" ")[0] if joined else ""
            if re.match(r"^(sub ?total|total|sales\b|tax)", joined, re.I):
                if re.match(r"^total\b", joined, re.I):
                    out["total"] = first_money(joined)
                    break
                continue
            line = _quote_line(joined)
            if line:
                out["lines"].append(line)
                last = line
            elif last is not None and not MONEY.search(joined) and len(joined) < 60 and not re.match(r"^(prices|quotation|page|terms)\b", joined, re.I):
                last["desc"] = (last["desc"] + " " + joined).strip()       # a description wrapped onto a second line
            else:
                last = None
        if out["total"] is None:
            for r in rows:
                j = " ".join(r).strip()
                if re.match(r"^total\b", j, re.I):
                    out["total"] = first_money(j)
    for ln in out["lines"]:
        if ln["kind"] == "material":
            k, sc = mt.match(ln["desc"])
            ln["key"], ln["score"] = k, round(float(sc), 2)
            if not k:
                ln["kind"] = "not in catalog"
            else:
                ln.update(catalog_units(k, ln["unit"], ln["unit_price"], ln["qty"]))
        else:
            ln["key"], ln["score"] = None, 0.0
    return out


# quoted units the catalog does not use: how many catalog units one quoted unit holds
STD_UNITS = {("MSF", "SF"): 1000, ("MLF", "LF"): 1000, ("TON", "LB"): 2000, ("M", "EA"): 1000, ("CWT", "LB"): 100}


def unit_rules():
    """{(material key, quoted unit): factor} taught from corrections ("this supplier prices studs per 10-ft piece")."""
    out = {}
    for c in cues("unit", "factor"):
        m = re.match(r"([a-z0-9_]+)\|([a-z/]+)=(\d+(?:\.\d+)?)$", c)
        if m:
            out[(m.group(1), m.group(2).upper())] = float(m.group(3))
    return out


def catalog_units(key, unit, price, qty):
    """A quoted price in the catalog's unit: per MSF -> per SF, per TON -> per LB, and the conversions you taught."""
    import ml
    cu = (ml.catalog().get(key) or {}).get("unit", "")
    u = (unit or "").upper()
    if not u or u == cu or price is None:
        return {"catalog_unit": cu, "catalog_price": price, "catalog_qty": qty, "converted": False}
    f = STD_UNITS.get((u, cu)) or unit_rules().get((key, u))
    if not f:
        return {"catalog_unit": cu, "catalog_price": price, "catalog_qty": qty, "converted": False, "unit_unknown": True}
    return {"catalog_unit": cu, "catalog_price": round(price / f, 6), "catalog_qty": round((qty or 0) * f, 3), "converted": True}


# ------------------------------------------------------------------ subcontractor proposals
COMPANY = re.compile(r"\b(LLC|L\.L\.C\.|Inc\.?|Co\.?|Corp\.?|Company|Corporation|Group|Systems|Works|Contracting|Builders)\s*$", re.I)
BID_CUES = ["total base bid", "base bid", "lump sum of", "lump sum"]
ALT_RX = re.compile(r"\b(alternate|alt\.)\s*(?:no\.?\s*)?(\d+)?\s*[:—–-]?\s*(.*?)\s*[:—–-]?\s*(add|deduct)\s*\$\s?([\d,]+(?:\.\d{2})?)", re.I)
ELECT_RX = re.compile(r"should the owner elect to (include|remove|add|delete) (.+?),\s*(add|deduct)\s*\$\s?([\d,]+(?:\.\d{2})?)", re.I)
EXCL_HEAD = re.compile(r"^(exclusions?|excludes|not included|the following are not included[^:]*):?\s*$", re.I)
VALID_DAYS = [re.compile(r"valid (?:for )?(\d{1,3}) days", re.I), re.compile(r"within (\d{1,3}) days", re.I)]


def _clause(s):
    """The last clause of a run of text: what a sentence ending "by others" is about, without the heading or the
    alternate written just before it on the page."""
    parts = re.split(r"(?:[.;:—–]\s+|\$[\d,]+(?:\.\d+)?\s+|\b(?:clarifications|exclusions|qualifications|notes)\b\s*)", s.strip(" :,-"), flags=re.I)
    return parts[-1].strip(" :,-") if parts else ""


def read_proposal(text, task="proposal"):
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    t = "\n".join(lines)
    out = {"bidder": "", "amount": None, "alternates": [], "exclusions": [], "valid_days": None}
    m = re.search(r"^bidder\s*:?\s*(.+)$", t, re.I | re.M)
    if m:
        out["bidder"] = m.group(1).strip()
    elif lines and re.fullmatch(r"[A-Za-z][A-Za-z&.,'\- ]{2,58}", lines[0]) and not re.match(r"^(proposal|quotation|date|to)\b", lines[0], re.I):
        out["bidder"] = lines[0]                 # the letterhead
    else:
        for ln in lines[:4]:
            if COMPANY.search(ln) and len(ln) < 60:
                out["bidder"] = ln
                break
    for cue in cues(task, "amount") + BID_CUES:
        for tail in _after(t, cue):
            v = first_money(tail[:200])
            if v:
                out["amount"] = v
                break
        if out["amount"]:
            break
    # alternates: the usual wording, then the words you taught it ("option", "voluntary alternate")
    words = ["alternate", "alt."] + cues(task, "alternate")
    seen = set()
    for ln in lines:
        low = ln.lower()
        for w in words:
            i = low.find(w)
            if i < 0:
                continue
            m = re.search(r"(add|deduct)\s*\$\s?([\d,]+(?:\.\d{2})?)", ln[i:], re.I)
            if not m:
                continue
            desc = re.sub(r"^\s*(?:no\.?\s*)?\d*\s*[:—–-]?\s*", "", ln[i + len(w): i + m.start()]).strip(" :—–-")
            amt = money(m.group(2)) * (-1 if m.group(1).lower() == "deduct" else 1)
            if (desc, amt) not in seen and desc:
                seen.add((desc, amt))
                out["alternates"].append({"desc": desc, "amount": amt})
            break
    for m in ELECT_RX.finditer(t.replace("\n", " ")):
        amt = money(m.group(4)) * (-1 if m.group(3).lower() == "deduct" else 1)
        if not any(abs(a["amount"] - amt) < 1 for a in out["alternates"]):
            out["alternates"].append({"desc": m.group(2).strip().capitalize(), "amount": amt})
    # exclusions: a heading and the list under it, sentences like "We exclude ...", and the wording you taught it
    ex = []
    for i, ln in enumerate(lines):
        if EXCL_HEAD.match(ln) or re.match(r"^the following are not included", ln, re.I):
            for nx in lines[i + 1:]:
                if re.match(r"^(this proposal|proposal valid|sincerely|clarifications|alternates?)\b", nx, re.I) or len(nx) > 90:
                    break
                ex.append(re.sub(r"^[•\-–*\d.)\s]+", "", nx).strip())
    for m in re.finditer(r"\bwe\s+exclude\s+([^.;]+)[.;]", t, re.I):
        ex.append(m.group(1).strip().capitalize())
    sentences = re.split(r"(?<=[.;])\s+", re.sub(r"\s+", " ", t))      # a paragraph's sentences, across its line breaks
    for cue in cues(task, "exclusion"):
        kind, _, phrase = cue.partition(":")
        for s in sentences:
            body = s.strip().rstrip(".;").strip()
            low = body.lower()
            if kind == "suffix" and phrase and low.endswith(phrase) and len(body) > len(phrase) + 2:
                item = _clause(body[: len(body) - len(phrase)])
                if item:
                    ex.append(item.capitalize())
            elif kind == "prefix" and phrase and low.startswith(phrase) and len(body) > len(phrase) + 2:
                ex.append(body[len(phrase):].strip(" :,-").capitalize())
    out["exclusions"] = list(dict.fromkeys(re.sub(r"\s+", " ", x) for x in ex if 2 < len(x) < 90))
    for rx in VALID_DAYS:
        m = rx.search(t)
        if m:
            out["valid_days"] = int(m.group(1))
            break
    if out["valid_days"] is None:
        for cue in cues(task, "valid_days"):
            for tail in _after(t, cue):
                m = re.match(r"\s*:?\s*(\d{1,3})\s*days", tail)
                if m:
                    out["valid_days"] = int(m.group(1))
                    break
            if out["valid_days"] is not None:
                break
    return out


# ------------------------------------------------------------------ specification sections
SPEC_FIELDS = {   # field: (pattern on lower-case text with the value in group 1, unit word for teaching)
    "concrete_psi": r"(?:compressive strength(?: of)?|f'c\s*=?)\s*(?:of\s*)?(\d,?\d{3})\s*psi",
    "wc_ratio": r"(?:water[- ]c(?:ement|ementitious)(?: materials)? ratio|w/cm?)[^\d]{0,30}?(0?\.\d{2})",
    "slump_in": r"slump[^\d\n]{0,40}?(\d+(?:\.\d+)?)\s*(?:inches|inch|in\.?|\")",
    "air_pct": r"air(?: content| entrainment)?[^\d\n]{0,40}?(\d+(?:\.\d+)?)\s*(?:%|percent)",
    "rebar_grade": r"a615[^\n]{0,25}?grade\s*(\d{2})",
    "cylinder_cy": r"(?:each|every|per)\s+(\d+)\s*(?:cubic yards|cy|c\.y\.)",
    "compaction_pct": r"(\d{2})\s*(?:%|percent)[^\n()]{0,80}?\(?\s*(?:astm\s*)?d\s?(?:1557|698)",
    "lift_in": r"(?:lifts?|layers?)[^\d\n]{0,40}?(\d{1,2})\s*(?:inches|inch|in\.?|\")",
    "test_sf": r"(?:per|every|for every|/)\s*([\d,]{3,})\s*(?:square feet|sq\.?\s?ft\.?|sf)",
    "unit_psi": r"(?:compressive strength of not less than|minimum compressive strength|compressive strength)\s*(\d,?\d{3})\s*psi",
    "warranty_years": r"(?:(\d+)[- ]year warranty|warrant\w*[^\d\n]{0,60}?(\d+)\s*years?)",
    "screw_spacing_in": r"(?:space screws|fasten at|screws)[^\d\n]{0,30}?(\d{1,2})\s*(?:inches|in\.?|\")\s*(?:o\.?\s?c|on cent)",
}
NUMERIC = {"wc_ratio": float, "slump_in": float, "air_pct": float}


def read_spec(text, task="spec"):
    import docintel
    t = str(text or "")
    low = t.lower()
    secs = docintel.parse_specs([("doc", t)])
    sec = secs[0] if secs else {"section": "", "title": "", "standards": [], "facts": [], "submittals": []}
    out = {"section": sec.get("section", ""), "title": sec.get("title", ""), "standards": [], "facts": {}, "submittals": list(sec.get("submittals", []))}
    # the items listed under a SUBMITTALS article, one per lettered paragraph
    lines = t.splitlines()
    for i, ln in enumerate(lines):
        if re.match(r"^\s*\d\.\d{1,2}\s+(ACTION\s+|INFORMATIONAL\s+)?SUBMITTALS?\b", ln, re.I):
            for nx in lines[i + 1:]:
                if re.match(r"^\s*(\d\.\d{1,2}\s+[A-Z]|PART\s+\d)", nx):
                    break
                m = re.match(r"^\s*[A-H]\.\s+(.+)", nx)
                if m:
                    out["submittals"].append(m.group(1).strip().rstrip("."))
    out["submittals"] = list(dict.fromkeys(out["submittals"]))
    stds = set()
    for s in sec.get("standards", []):
        s = re.sub(r"\b([A-F])\s(\d)", r"\1\2", s.upper())
        s = re.sub(r"^OSHA\s*(?:29\s*CFR\s*)?1926.*", "OSHA 1926", s)
        stds.add(s)
    for c in cues(task, "standard"):          # bare designations you taught it: "d1557=>ASTM D1557"
        a, _, b = c.partition("=>")
        if a and b and re.search(r"(?<![\w])" + re.escape(a) + r"(?![\w])", low):
            stds.add(b.upper())
    out["standards"] = sorted(stds)
    is_srw = out["section"].startswith("32 32")
    for f, rx in SPEC_FIELDS.items():
        if f in ("concrete_psi", "unit_psi"):
            continue
        m = re.search(rx, low)
        if m:
            v = next(g for g in m.groups() if g)
            out["facts"][f] = NUMERIC.get(f, int)(float(v.replace(",", "")))
    # strengths: the structural one (not lean or fill concrete); for segmental walls it is the unit's
    psi = None
    for fct in sec.get("facts", []):
        if fct["topic"] == "concrete strength" and fct["cls"] in ("structural concrete", "precast wall units"):
            psi = int(fct["value"].split()[0].replace(",", ""))
            break
    if psi is None:
        m = re.search(SPEC_FIELDS["concrete_psi"], low)
        psi = int(m.group(1).replace(",", "")) if m else None
    if psi is not None:
        out["facts"]["unit_psi" if is_srw else "concrete_psi"] = psi
    if "compaction_pct" in out["facts"]:
        m = re.search(r"d\s?(1557|698)", low)
        out["facts"]["compaction_std"] = "D" + m.group(1) if m else ""
    for f in list(SPEC_FIELDS) + ["unit_psi"]:        # what you taught it: the words before a value it missed
        if f in out["facts"]:
            continue
        for cue in cues(task, f):
            for tail in _after(t, cue, 60):
                m = re.match(r"\s*[:=>≥ ]*\s*(?:of\s*|not less than\s*)?(\d[\d,]*(?:\.\d+)?)", tail)
                if m:
                    out["facts"][f] = NUMERIC.get(f, int)(float(m.group(1).replace(",", "")))
                    break
            if f in out["facts"]:
                break
    return out


# ------------------------------------------------------------------ the local AI, with worked examples
PROMPTS = {
    "proposal": ("You read subcontractor proposals for a general contractor's estimator. Return JSON only: "
                 '{"bidder":"company","amount":0,"alternates":[{"desc":"","amount":0}],"exclusions":[""],"valid_days":0}. '
                 "amount is the total base bid (not labor or material alone, not a unit price, not a bond deduct). "
                 "Deduct alternates are negative."),
    "quote": ("You read supplier quotations. Return JSON only: "
              '{"vendor":"","date":"YYYY-MM-DD","valid_days":0,"state":"two-letter ship-to state","lines":[{"desc":"","qty":0,"unit":"","unit_price":0}]}. '
              "Leave out freight, tax and surcharges."),
    "spec": ("You read construction specification sections. Return JSON only: "
             '{"section":"00 00 00","standards":["ASTM ..."],"facts":{"concrete_psi":0,"wc_ratio":0,"slump_in":0,"air_pct":0,"rebar_grade":0,'
             '"cylinder_cy":0,"compaction_pct":0,"lift_in":0,"test_sf":0,"unit_psi":0,"warranty_years":0,"screw_spacing_in":0}}. '
             "Leave out facts the section does not state."),
}


def ai_ready():
    import vision
    st = store.get_settings()
    o = vision.status(st["ollama_url"])
    return o["ok"] and any(m.split(":")[0] == st["vision_model"].split(":")[0] for m in o["models"])


def ai_read(task, text, k=2):
    """The local AI's reading, with the closest worked examples from your corrections in the prompt. None when the local
    AI is not running."""
    if not ai_ready():
        return None
    import vision
    st = store.get_settings()
    ex = examples(task, text, k)
    shots = "".join(f"\n\nEXAMPLE {i + 1} (a reading a person checked)\nDOCUMENT:\n{e['input'][:2500]}\nREADING:\n{json.dumps(e['output'], default=str)}"
                    for i, e in enumerate(ex))
    prompt = f"{PROMPTS[task]}{shots}\n\nDOCUMENT:\n{str(text)[:12000]}\n\nREADING:"
    try:
        r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, timeout=st["vision_timeout_s"])
    except Exception:
        return None
    if isinstance(r, dict):
        r["_examples"] = len(ex)
    return r


# ------------------------------------------------------------------ learning from a correction
def learn_from(task, text, wrong, right, source="correction"):
    """wrong: what the reader gave; right: what a person says it is. Keeps the cues for missed fields and a worked
    example. Returns what was learned: [{"field", "cue"}]."""
    learned = []
    t = str(text or "")
    if task == "proposal":
        if right.get("amount") and abs((wrong.get("amount") or 0) - right["amount"]) > 0.5:
            c = _cue_before(t, _money_rx(right["amount"]).replace(r"\$?\s?", r"\$\s?"))
            if c is None:
                c = _cue_before(t, _money_rx(right["amount"]))
            if c and add_cue(task, "amount", c, source):
                learned.append({"field": "amount", "cue": c})
        if right.get("valid_days") and wrong.get("valid_days") != right["valid_days"]:
            c = _cue_before(t, rf"(?<!\d){int(right['valid_days'])}\s*days")
            if c and add_cue(task, "valid_days", c.split(" ")[-2] + " " + c.split(" ")[-1] if len(c.split(" ")) >= 2 else c, source):
                learned.append({"field": "valid_days", "cue": c})
        got = {round(a["amount"]) for a in wrong.get("alternates") or []}
        for a in right.get("alternates") or []:
            if round(a["amount"]) in got:
                continue
            low = _norm(t)
            i = low.find(_norm(a["desc"])[:24]) if a.get("desc") else -1
            if i > 0:
                head = re.split(r"[\n.;]", low[:i])[-1].strip()
                w = re.sub(r"\s*\d+\s*[—–:-]*\s*$", "", head).strip(" :—–-")
                if w and len(w) <= 30 and add_cue(task, "alternate", w, source):
                    learned.append({"field": "alternate", "cue": w})
        have = [_norm(x) for x in wrong.get("exclusions") or []]
        for x in right.get("exclusions") or []:
            nx = _norm(x)
            if any(nx[:18] in h or h[:18] in nx for h in have):
                continue
            for s in re.split(r"(?<=[.;])\s+", re.sub(r"\s+", " ", t)):
                ls = _norm(s).rstrip(".;").strip()
                i = ls.find(nx)
                if i < 0:
                    continue
                pre, post = ls[:i].strip(), ls[i + len(nx):].strip()
                if post and len(post) < 24:
                    cue = "suffix:" + post
                elif pre and len(pre) < 24:
                    cue = "prefix:" + pre
                else:
                    continue
                if add_cue(task, "exclusion", cue, source):
                    learned.append({"field": "exclusion", "cue": cue})
                break
    elif task == "quote":
        for f, rx in (("date", None), ("valid_days", None)):
            if not right.get(f) or wrong.get(f) == right.get(f):
                continue
            if f == "date":
                d = dt.date.fromisoformat(right["date"])
                for form in (d.isoformat(), d.strftime("%m/%d/%Y"), d.strftime("%B %d, %Y").replace(" 0", " "), d.strftime("%d-%b-%Y").upper()):
                    c = _cue_before(t, re.escape(form.lower()))
                    if c:
                        c = c.split(" ")[-1]
                        if add_cue(task, "date", c, source):
                            learned.append({"field": "date", "cue": c})
                        break
            else:
                c = _cue_before(t, rf"(?<!\d){int(right['valid_days'])}\s*days")
                if not c and right.get("date"):
                    exp = dt.date.fromisoformat(right["date"]) + dt.timedelta(days=int(right["valid_days"]))
                    c = _cue_before(t, re.escape(exp.strftime("%m/%d/%Y")))
                if c:
                    c = " ".join(c.split(" ")[-2:])
                    if add_cue(task, "valid_days", c, source):
                        learned.append({"field": "valid_days", "cue": c})
        import ml
        for ln in right.get("lines") or []:
            if ln.get("kind") == "material" or ln.get("key"):
                hit = next((w for w in wrong.get("lines") or [] if _norm(w.get("desc"))[:14] == _norm(ln["desc"])[:14]), None)
                if hit is not None and hit.get("key") != ln.get("key"):
                    ml.add_alias(hit["desc"], ln.get("key") or "", source)
                    learned.append({"field": "match", "cue": f"{hit['desc']} -> {ln.get('key') or 'not a catalog item'}"})
                if ln.get("trap") == "unit" and ln.get("key"):
                    f = round(ln["unit_price"] / ln["catalog_unit_price"]) if ln.get("catalog_unit_price") else None
                    u = ln.get("unit", "").upper()
                    if f and (u, ml.catalog()[ln["key"]]["unit"]) not in STD_UNITS and add_cue("unit", "factor", f"{ln['key']}|{u.lower()}={f}", source):
                        learned.append({"field": "unit", "cue": f"{ln['key']} priced per {u} = {f} {ml.catalog()[ln['key']]['unit']}"})
            elif ln.get("kind") == "not in catalog":
                hit = next((w for w in wrong.get("lines") or [] if _norm(w.get("desc"))[:14] == _norm(ln["desc"])[:14]), None)
                if hit is not None and hit.get("key"):
                    ml.add_alias(hit["desc"], "", source)
                    learned.append({"field": "match", "cue": f"{hit['desc']} -> not a catalog item"})
    elif task == "spec":
        for f, v in (right.get("facts") or {}).items():
            if f == "compaction_std" or (wrong.get("facts") or {}).get(f) == v:
                continue
            c = _cue_before(t, _num_rx(v))
            if c:
                c = " ".join(c.split(" ")[-3:])
                if add_cue(task, f, c, source):
                    learned.append({"field": f, "cue": c})
        have = set(wrong.get("standards") or [])
        for s in right.get("standards") or []:
            if s in have:
                continue
            bare = s.split(" ", 1)[-1].lower().replace(" ", "")
            if re.search(r"(?<![\w])" + re.escape(bare) + r"(?![\w])", _norm(t).replace(" 1557", "1557").replace(" 698", "698")):
                if add_cue(task, "standard", f"{bare}=>{s}", source):
                    learned.append({"field": "standard", "cue": f"{bare} means {s}"})
    if learned or right:
        add_example(task, t, {k: v for k, v in right.items() if k not in ("not_the_bid", "trade", "title")}, source)
    return learned
