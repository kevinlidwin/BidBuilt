"""Questions to the documents, and where an answer sits on the page.

ask(p, pid, question)  Finds the passages of the current documents that answer a question (BM25 ranking over every page,
                       with construction synonyms and phrase matches), answers from them, and cites each point to the
                       sheet, specification section or report page it came from. Without the local AI the answer is the
                       passages' own sentences; with it (Ollama), the model words the answer from the numbered passages
                       only and must cite them. Questions and answers are kept with the project. Beside the documents' answer stands
                       what Bidline's knowledge library says (lookup.py), each note with its source: general practice, never
                       mixed into the documents' own answer and never counted as the documents answering.
find_rects(...)        Where words sit on a page, for highlighting them on the sheet image: the PDF's text layer, or the
                       OCR words saved when a scan was read.
divisions(p)           The documents by CSI division: specification sections, drawings by discipline, scope-sheet trades,
                       open findings and, for a data center estimate, the price of the matching division.
Everything here runs offline; the local AI is optional.
"""
import datetime as dt
import json
import math
import re
from collections import Counter, defaultdict

import docintel
import store

# ---------------------------------------------------------------- words
STOP = set("""a about above after all also am an and any are as at be been being below between both but by can could did do does
doing during each few for from further had has have having he her here hers how i if in into is it its itself just me more most
my no nor not now of off on once only or other our out over own same she should so some such than that the their them then there
these they this those through to too under until up very was we were what when where which while who whom why will with would you
your yours shall must may might please tell show give list find need needs needed required require requires requirement
requirements what's whats where's how's is there are there project documents document drawings drawing spec specs specification
specifications say says said according per specified specify specifies called listed shown noted indicated""".split())

# a word in the question also finds these in the documents (both directions are listed where it helps)
SYN = {
    "rebar": ["reinforcing", "reinforcement", "bar"], "reinforcing": ["rebar"], "reinforcement": ["rebar", "reinforcing"],
    "cmu": ["masonry", "block"], "masonry": ["cmu"], "block": ["cmu", "masonry"],
    "strength": ["psi", "f'c", "mpa"], "psi": ["strength"], "compaction": ["compact", "proctor", "d1557", "d698", "density"],
    "compact": ["compaction", "proctor"], "density": ["compaction", "proctor"], "backfill": ["fill", "aggregate"],
    "drain": ["drainage", "underdrain", "weep", "perforated"], "drainage": ["drain", "underdrain", "weep"],
    "waterproofing": ["dampproofing", "membrane"], "dampproofing": ["waterproofing"],
    "geogrid": ["geosynthetic", "reinforcement"], "geosynthetic": ["geogrid", "geotextile"], "fabric": ["geotextile", "filter"],
    "warranty": ["guarantee", "warrant"], "guarantee": ["warranty"],
    "submittal": ["submit", "shop", "product data", "samples"], "submit": ["submittal"],
    "test": ["testing", "inspection", "inspect"], "testing": ["test", "inspection"], "inspection": ["testing", "inspector", "inspect"],
    "bond": ["bonds", "surety"], "surety": ["bond"], "insurance": ["insured", "coverage", "liability"],
    "liquidated": ["damages"], "retainage": ["retention", "retained"], "retention": ["retainage"],
    "completion": ["substantial", "schedule", "duration", "days"], "schedule": ["completion", "duration", "milestone"],
    "addendum": ["addenda"], "addenda": ["addendum"], "footing": ["foundation", "footings"], "foundation": ["footing"],
    "excavation": ["excavate", "dig", "cut"], "cut": ["excavation"], "groundwater": ["water table", "dewatering", "seepage"],
    "dewatering": ["groundwater", "pumping"], "bearing": ["allowable", "capacity"], "friction": ["phi", "angle"],
    "seismic": ["earthquake", "pga"], "surcharge": ["load", "traffic"], "height": ["tall", "exposed", "elevation"],
    "cost": ["price", "pricing"], "price": ["cost", "pricing"], "allowance": ["allowances"], "alternate": ["alternates", "alternative"],
    "unit": ["units"], "prevailing": ["wage", "davis-bacon"], "wage": ["prevailing", "davis-bacon"], "union": ["labor", "agreement"],
    "hours": ["working", "work hours"], "permit": ["permits", "approval"], "erosion": ["sediment", "silt"], "silt": ["erosion", "sediment"],
    "paver": ["pavers", "paving", "unit pavers"], "fence": ["railing", "guardrail"], "railing": ["guardrail", "fence"],
    "cip": ["cast-in-place", "concrete"], "precast": ["pre-cast"], "steel": ["structural", "wide flange"],
}

# words whose endings the rules in _stem would cut into different stems
SAME = {"curing": "cure", "cured": "cure", "tiling": "tile", "tiled": "tile", "wiring": "wire", "wired": "wire", "piping": "pipe", "framing": "frame", "framed": "frame",
        "glazed": "glazing", "glaze": "glazing", "grading": "grade", "graded": "grade", "paved": "paving", "pave": "paving", "punched": "punched", "footing": "footing", "footings": "footing", "thickness": "thick"}

def _stem(w):
    w = w.lower().strip("'’.,;:()[]{}\"")
    if w.endswith(("'s", "’s")):
        w = w[:-2]
    if not w:
        return ""
    if w in SAME:
        return SAME[w]
    if re.fullmatch(r"[\d.,/'-]+", w):
        return w.replace(",", "")
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 4 and re.search(r"(?:s|x|z|ch|sh)es$", w):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    for suf in ("ations", "ation", "ments", "ment", "ings", "ing", "ions", "ion", "ed"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            if suf == "ed" and w[-3] in "cgsuvz":
                w = w[:-1]          # placed -> place, used -> use
            else:
                w = w[: -len(suf)]
            break
    return w[:7]

TOKEN = re.compile(r"[A-Za-z][A-Za-z'’]*[A-Za-z]|[A-Za-z]\d+[A-Za-z\d]*|\d+(?:[.,]\d+)*(?:'?-?\d*\"?)?|[A-Za-z]")

def _tokens(text):
    return [t for t in (_stem(x) for x in TOKEN.findall(text)) if t and t not in STOP_STEMS]

STOP_STEMS = {_stem(w) for w in STOP}

def _spec_nums(text):
    """Spec section numbers written as 31 23 23 or 312323 become one token."""
    return [re.sub(r"\s", "", m) for m in re.findall(r"\b\d{2}\s\d{2}\s\d{2}\b|\b\d{6}\b", text)]

# ---------------------------------------------------------------- passages
_INDEX = {}

def _passages(p, pid):
    """Every current page cut into passages of about 700 characters (with a line of overlap), each with its citation."""
    docs = p.get("docs") or {}
    spec_of = {}
    for sec in docs.get("specs", []):
        for sid in sec.get("pages", []):
            spec_of.setdefault(sid, f"Section {sec['section']} {sec['title']}".strip())
    out = []
    for s in p.get("sheets", []):
        if s.get("superseded_by"):
            continue
        t = docintel.page_text(pid, s["id"])
        if len(t.strip()) < 25:
            continue
        label = s.get("sheet_no") or spec_of.get(s["id"]) or (s.get("title") or "")[:70] or s["file"]
        if s.get("sheet_no") and s.get("title"):
            label = f"{s['sheet_no']} {s['title']}"[:90]
        base = {"sid": s["id"], "label": label, "where": f"{s['file']} p.{s['page']}", "doc_type": s.get("doc_type", ""),
                "set": s.get("set", "Bid set"), "title": f"{s.get('title', '')} {spec_of.get(s['id'], '')}"}
        lines = [re.sub(r"[ \t]+", " ", l).strip() for l in t.splitlines()]
        lines = [l for l in lines if l]
        cur, size = [], 0
        for l in lines:
            # cut after a line that ends a sentence once the passage is about 700 characters; never let one pass 1,100
            if cur and ((size > 700 and re.search(r"[.;:]\s*$", cur[-1])) or size + len(l) > 1100):
                out.append({**base, "text": "\n".join(cur)})
                keep = cur[-1:] if len(cur[-1]) < 220 else []
                cur, size = list(keep), sum(len(x) for x in keep)
            cur.append(l)
            size += len(l) + 1
        if cur and (not out or out[-1]["sid"] != s["id"] or size > 60):
            out.append({**base, "text": "\n".join(cur)})
    return out

def _index(p, pid):
    stamp = ((p.get("docs") or {}).get("built"), len(p.get("sheets") or []), sum(1 for s in p.get("sheets") or [] if s.get("superseded_by")))
    hit = _INDEX.get(pid)
    if hit and hit[0] == stamp:
        return hit[1]
    ps = _passages(p, pid)
    tf, df = [], Counter()
    for x in ps:
        c = Counter(_tokens(x["text"]) + _spec_nums(x["text"]))
        tf.append(c)
        df.update(c.keys())
    n = max(1, len(ps))
    avgdl = sum(sum(c.values()) for c in tf) / n if ps else 1
    ix = {"ps": ps, "tf": tf, "df": df, "n": n, "avgdl": avgdl or 1,
          "label_tokens": [set(_tokens(x["label"] + " " + x["title"])) for x in ps]}
    _INDEX[pid] = (stamp, ix)
    return ix

# ---------------------------------------------------------------- ranking
def _query(q):
    words = [w for w in TOKEN.findall(q)]
    terms = {}
    for w in words:
        st = _stem(w)
        if not st or st in STOP_STEMS:
            continue
        terms[st] = max(terms.get(st, 0), 1.0)
        for syn in SYN.get(w.lower(), []) + SYN.get(st, []):
            for t in _tokens(syn):
                if t not in terms:
                    terms[t] = 0.45
    for n in _spec_nums(q):
        terms[n] = 1.4
    content = [w.lower() for w in words if _stem(w) and _stem(w) not in STOP_STEMS]
    phrases = [f"{a} {b}" for a, b in zip(content, content[1:])]
    return terms, phrases, content

def rank(p, pid, q, k=8):
    ix = _index(p, pid)
    terms, phrases, _ = _query(q)
    if not terms or not ix["ps"]:
        return [], terms
    k1, b = 1.4, 0.6
    scored = []
    for i, x in enumerate(ix["ps"]):
        c = ix["tf"][i]
        dl = sum(c.values()) or 1
        s, matched = 0.0, 0
        for t, w in terms.items():
            f = c.get(t)
            if not f:
                continue
            idf = math.log(1 + (ix["n"] - ix["df"][t] + 0.5) / (ix["df"][t] + 0.5))
            s += w * idf * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / ix["avgdl"]))
            matched += w >= 1
        if not s:
            continue
        low = x["text"].lower()
        s += sum(1.2 for ph in phrases if ph in low)
        s += 0.6 * sum(1 for t, w in terms.items() if w >= 1 and t in ix["label_tokens"][i])
        n_main = sum(1 for w in terms.values() if w >= 1) or 1
        s *= 0.55 + 0.45 * matched / n_main          # passages holding more of the question's own words come first
        scored.append((s, i, matched / n_main))
    scored.sort(reverse=True)
    out, per = [], Counter()
    for s, i, cover in scored:
        x = ix["ps"][i]
        if per[x["sid"]] >= 2:
            continue
        per[x["sid"]] += 1
        out.append({**x, "score": round(s, 3), "cover": round(cover, 2)})
        if len(out) >= k:
            break
    return out, terms

# ---------------------------------------------------------------- answers
def _sentences(text):
    t = re.sub(r"[ \t]+", " ", text)
    # a line that runs on (lower case, or a figure with its unit: "...not over" / "8 in. loose.") joins the line before it;
    # article numbers (3.2 BACKFILL) and list items (1. / A.) start new sentences
    t = re.sub(r"(?<![.:;])\n(?=[a-z(]|\d+(?![.)\d])(?:\s|[-/]))", " ", t)
    parts = re.split(r"(?<=[.;:])\s+(?=[A-Z0-9(])|\n+", t)
    return [x.strip() for x in parts if len(x.strip()) > 8]

REQ_WORDS = re.compile(r"\b(shall|must|required?|provide|furnish|submit|include|paid|not\s+(?:be|exceed)|minimum|maximum|at least|no more than)\b", re.I)

def _is_heading(sent):
    """A title or heading line (SITE RETAINING WALLS, SECTION 32 32 23 - ...), not a statement."""
    words = sent.split()
    letters = [ch for ch in sent if ch.isalpha()]
    caps = sum(ch.isupper() for ch in letters) / max(1, len(letters))
    return (caps > 0.8 and len(words) < 12) or (len(words) < 4 and not re.search(r"\d", sent))

def _extract(passages, terms):
    """The passages' own sentences that hold most of the question's words, best first, each cited. Headings and title
    blocks are left out; statements with figures or requirement words come first."""
    main = {t for t, w in terms.items() if w >= 1}
    need = 2 if len(main) >= 2 else 1
    picks = []
    for n, x in enumerate(passages[:5], start=1):
        best = []
        for sent in _sentences(x["text"]):
            if _is_heading(sent):
                continue
            toks = set(_tokens(sent) + _spec_nums(sent))
            if len(main & toks) < need and not (main & toks and REQ_WORDS.search(sent)):
                continue
            got = sum(w for t, w in terms.items() if t in toks)
            if got <= 0:
                continue
            got += 0.35 * bool(re.search(r"\d", sent)) + 0.25 * bool(REQ_WORDS.search(sent))
            best.append((got / math.sqrt(max(6, len(toks))), sent))
        best.sort(reverse=True)
        for sc, sent in best[:2]:
            picks.append((sc + (6 - n) * 0.02, n, sent[:320]))
    picks.sort(key=lambda z: -z[0])
    seen, out = set(), []
    for sc, n, sent in picks:
        key = re.sub(r"\W+", "", sent.lower())[:80]
        if key in seen:
            continue
        seen.add(key)
        out.append({"text": sent, "cite": [n]})
        if len(out) >= 5:
            break
    return out

def _surface(passages, terms):
    """The words as written on the pages that matched the question, for highlighting them on the sheet."""
    c = Counter()
    for x in passages:
        for w in TOKEN.findall(x["text"]):
            st = _stem(w)
            if st in terms and len(w) >= 3:
                c[w.lower()] += terms[st]
    return [w for w, _ in c.most_common(8)]

def _whole(sentences, most):
    """As many whole sentences as fit, and at least the first."""
    out = ""
    for x in sentences:
        if out and len(out) + 1 + len(x) > most:
            break
        out = f"{out} {x}".strip()
    return out

def _library(q):
    """What the knowledge library has on the question: up to three notes with their sources. Never stops an answer."""
    try:
        import lookup
        r = lookup.ask(q, k=3)
    except Exception as e:      # noqa: BLE001 - the documents still answer
        return {"found": False, "answer": f"The library could not be searched: {str(e)[:120]}", "notes": [], "abbr": []}
    return {"found": r["found"], "answer": r["answer"], "abbr": r["abbr"],
            "notes": [{"n": f"L{n}", **{k: x[k] for k in ("id", "title", "formula", "units", "limits", "status", "sources")}, "text": _whole(x["text"], 900)}
                      for n, x in enumerate(r["notes"], start=1)]}

def _ai_answer(q, passages, st, library=None):
    import vision
    notes = (library or {}).get("notes") or []
    blocks = "\n\n".join(f"[{n}] ({x['label']}; {x['where']}{'; ' + x['set'] if x['set'] != 'Bid set' else ''})\n{x['text'][:900]}"
                         for n, x in enumerate(passages[:6], start=1))
    prompt = ("You answer a construction estimator's question about a project's bid documents, using ONLY the numbered "
              "extracts below. Cite every statement with the extract numbers in square brackets, like [2]. Quote numbers, "
              "dimensions and standards exactly as written. If the extracts do not answer the question, say so plainly and "
              "name the document that would. Do not use outside knowledge.\n\n"
              + ("After the extracts come notes from the estimator's own reference library, numbered [L1], [L2]. They are general "
                 "practice and say nothing about this project. Answer from the extracts first. Then, only if a note helps, add one sentence "
                 "that starts with 'General practice:' and cites it like [L1]. Never use a note to fill in what the extracts leave out.\n\n" if notes else "") +
              f"Question: {q}\n\nExtracts:\n{blocks}\n\n"
              + ("Library notes:\n" + "\n\n".join(f"[{x['n']}] {x['title'][:160]}\n{x['text'][:600]}" for x in notes) + "\n\n" if notes else "") +
              'Reply with JSON only: {"answer": "2-6 sentences with [n] citations", "cited": [1, 2], '
              '"confidence": "high|medium|low", "follow_up": "an RFI question if the documents leave the answer open, else an empty string"}')
    r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, timeout=min(int(st.get("vision_timeout_s") or 300), 300), num_ctx=8192)
    ans = str(r.get("answer") or "").strip()
    cited = sorted({int(n) for n in re.findall(r"\[(\d{1,2})\]", ans) if 1 <= int(n) <= min(6, len(passages))})
    if not ans or not cited:
        raise ValueError("the local AI's answer cited none of the extracts")
    ans = re.sub(r"\[(\d{1,2})\]", lambda m: m.group(0) if 1 <= int(m.group(1)) <= len(passages) else "", ans)
    have = {x["n"] for x in notes}
    ans = re.sub(r"\[(L\d{1,2})\]", lambda m: m.group(0) if m.group(1) in have else "", ans)
    return {"answer": ans, "cited": cited, "confidence": str(r.get("confidence") or "medium").lower()[:6],
            "follow_up": str(r.get("follow_up") or "").strip()[:400]}

def ask(p, pid, q, use_ai=True):
    q = re.sub(r"\s+", " ", (q or "")).strip()[:400]
    if len(q) < 3:
        raise ValueError("Type a question about the documents.")
    if not p.get("sheets"):
        raise ValueError("Add the drawings, specifications and reports on Plans & uploads first; then ask.")
    passages, terms = rank(p, pid, q)
    # answered when a passage holds at least half of the question's own words (not only its synonyms or one common word)
    found = bool(passages) and max(x["cover"] for x in passages[:3]) >= 0.5 and passages[0]["score"] >= 1.0
    res = {"q": q, "at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "found": found, "terms": [], "cites": [],
           "method": "extract", "answer": "", "bullets": [], "follow_up": "", "confidence": "", "library": _library(q)}
    if not passages:
        res["answer"] = "None of the pages read so far mentions that. Check the documents received, or send it as an RFI."
        res["follow_up"] = q
    else:
        res["cites"] = [{"n": n, "sid": x["sid"], "label": x["label"], "where": x["where"], "doc_type": x["doc_type"], "set": x["set"],
                         "text": x["text"][:900], "score": x["score"]} for n, x in enumerate(passages[:6], start=1)]
        res["terms"] = _surface(passages[:6], terms)
        res["bullets"] = _extract(passages, terms)
        st = store.get_settings()
        if use_ai:
            try:
                import vision
                if vision.status(st["ollama_url"])["ok"]:
                    a = _ai_answer(q, passages, st, res["library"])
                    res.update(method="ai", model=st["vision_model"], **a)
            except Exception as e:      # the passages still answer
                res["ai_error"] = str(e)[:200]
        if res["method"] == "extract":
            res["answer"] = ("From the documents:" if found else "Nothing answers that directly. The closest passages:")
            res["confidence"] = "medium" if found else "low"
            if not found:
                res["follow_up"] = q
    qa = p.setdefault("qa", [])
    n = max([int(x["id"][1:]) for x in qa if re.fullmatch(r"Q\d+", x.get("id", ""))] + [0]) + 1
    res["id"] = f"Q{n:03d}"
    qa.insert(0, res)
    del qa[80:]
    return res

# ---------------------------------------------------------------- where words sit on a page
def _words_path(pid, sid):
    return store.project_path(pid, "sheets", f"{sid}_words.json")

def save_words(pid, sid, tpage):
    """Keep a scanned page's OCR words (position and text) so search hits can be shown on the image later."""
    try:
        words = [[round(w[0], 1), round(w[1], 1), round(w[2], 1), round(w[3], 1), w[4], *w[5:7]] for w in tpage.get_text("words")]
        with open(_words_path(pid, sid), "w", encoding="utf-8") as f:
            json.dump(words, f)
    except Exception:
        pass

def saved_words(pid, sid):
    """The words save_words kept, in the form of page.get_text("words"). Files from before section 261 do not say which line a
    word is on. They are in reading order, so a word close after the one before it, at the same height, is on the same line."""
    try:
        with open(_words_path(pid, sid), encoding="utf-8") as f:
            kept = json.load(f)
    except (OSError, ValueError):
        return []
    if kept and all(len(w) > 6 for w in kept):
        return [(*w[:7], 0) for w in kept]
    out, line, last = [], -1, None
    for w in kept:
        tall = max(w[3] - w[1], 1)
        if not last or abs((w[1] + w[3]) - (last[1] + last[3])) > tall or not -0.5 * tall < w[0] - last[2] < 1.2 * tall:
            line += 1
        out.append((*w[:5], 0, line, 0))
        last = w
    return out

def find_rects(p, pid, s, terms, limit=240):
    """Rectangles [x0, y0, x1, y1] in the page's own coordinates (the sheet image's space) where the terms are written."""
    terms = [t.strip() for t in terms if len(t.strip()) >= 2][:12]
    if not terms:
        return []
    out = []
    if s.get("text_method") == "ocr":
        try:
            with open(_words_path(pid, s["id"]), encoding="utf-8") as f:
                words = json.load(f)
        except OSError:
            return []
        want = [[_stem(x) for x in TOKEN.findall(t)] for t in terms]
        stems = [_stem(w[4]) for w in words]
        for i in range(len(words)):
            for ws in want:
                if ws and stems[i:i + len(ws)] == ws:
                    for w in words[i:i + len(ws)]:
                        out.append(w[:4])
                    break
            if len(out) >= limit:
                break
        return out
    f = next((f for f in p.get("files", []) if f["name"] == s["file"]), None)
    if not f:
        return []
    import pymupdf
    try:
        doc = pymupdf.open(store.project_path(pid, "files", f["stored"]))
        page = doc[s["page"] - 1]
    except Exception:
        return []
    m = page.rotation_matrix
    for t in terms:
        for r in page.search_for(t, quads=False):
            r = r * m
            out.append([round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)])
            if len(out) >= limit:
                return out
    return out

# ---------------------------------------------------------------- by CSI division
DIVISIONS = {"00": "Procurement and Contracting Requirements", "01": "General Requirements", "02": "Existing Conditions", "03": "Concrete",
             "04": "Masonry", "05": "Metals", "06": "Wood, Plastics and Composites", "07": "Thermal and Moisture Protection", "08": "Openings",
             "09": "Finishes", "10": "Specialties", "11": "Equipment", "12": "Furnishings", "13": "Special Construction",
             "14": "Conveying Equipment", "21": "Fire Suppression", "22": "Plumbing", "23": "HVAC", "25": "Integrated Automation",
             "26": "Electrical", "27": "Communications", "28": "Electronic Safety and Security", "31": "Earthwork",
             "32": "Exterior Improvements", "33": "Utilities", "34": "Transportation", "35": "Waterway and Marine Construction",
             "40": "Process Interconnections", "48": "Electrical Power Generation"}
DISC_DIVS = {"Civil": ["31", "32", "33"], "Geotechnical": ["31"], "Survey": ["02"], "Demolition": ["02"], "Structural": ["03", "05"],
             "Architectural": ["04", "06", "07", "08", "09", "10"], "Interiors": ["09", "10", "12"], "Landscape": ["32"],
             "Mechanical": ["23"], "Plumbing": ["22"], "Electrical": ["26"], "Fire protection": ["21"], "Telecom": ["27"], "General": ["01"]}

def divisions(p):
    """The documents gathered by CSI division, with the estimate's figure for the division where the model prices by division."""
    D = p.get("docs") or {}
    out = defaultdict(lambda: {"specs": [], "sheets": [], "trades": [], "findings": 0, "estimate": None, "estimate_name": ""})
    for sec in D.get("specs", []):
        out[(sec.get("csi") or sec["section"])[:2]]["specs"].append({"section": sec["section"], "title": sec["title"], "sid": sec["pages"][0] if sec.get("pages") else None,
                                                 "requirements": len(sec.get("requirements") or [])})
    for r in D.get("register", []):
        if r.get("doc_type") != "drawing" or r.get("status") == "superseded":
            continue
        for d in DISC_DIVS.get(r.get("discipline") or "", []):
            out[d]["sheets"].append({"sid": r["sid"], "sheet_no": r.get("sheet_no", ""), "title": r.get("title", "")})
    for t in (p.get("scope") or {}).get("trades", []):
        for pre in t.get("csi") or []:
            d = re.sub(r"\D", "", pre)[:2]
            if len(d) == 2 and {"id": t["id"], "name": t["name"]} not in out[d]["trades"]:
                out[d]["trades"].append({"id": t["id"], "name": t["name"]})
    for c in D.get("conflicts", []):
        m = re.search(r"\b(\d{2})\s?\d{2}\s?\d{2}\b", f"{c.get('topic', '')} {c.get('summary', '')}")
        if m:
            out[m.group(1)]["findings"] += 1
    b = store.build_of(p["info"].get("kind"))
    if b in ("datacenter", "gc"):
        st = (p.get("dc_state") or {}) if b == "datacenter" else (p.get("gc_state") or {})
        sm = st.get("summary") or {}
        for x in (sm.get("sections") if b == "datacenter" else sm.get("lines")) or []:
            code = str(x.get("code") or "")
            if re.fullmatch(r"\d{2}", code):
                out[code]["estimate"] = x.get("amount")
                out[code]["estimate_name"] = x.get("name", "")
    rows = []
    for d in sorted(out):
        o = out[d]
        if not (o["specs"] or o["sheets"] or o["trades"] or o["estimate"]):
            continue
        rows.append({"div": d, "name": DIVISIONS.get(d, o["estimate_name"] or "Division " + d), **o})
    return rows
