"""Questions to Bidline's knowledge library, answered from its own notes with each note's source named.

ask(question)   Ranks every record of the library (knowledge.py) against the question, picks the sentences of the best
                notes that hold the question's words, and names the book, manual or page each was read from. When no note
                covers enough of the question it says so instead of offering a near miss.
notes_for(q)    The same, as short numbered notes for a page or a model that also has other things to answer from.
export()        Writes the library, ready to search, to the data folder, where the Takeoff Workbench's agent server
                (workbench-agent/agent/lookup.js) reads it. Both sides rank the same way: tests/test_lookup.py compares them.

What the library says is general practice. The project's own drawings and specifications govern, and every answer says so.
"""
import json
import math
import os
import re
import threading

import docqa
import knowledge
import store

FILE = "library_notes.json"
VERSION = 2
GOVERNS = "General practice from Bidline's library. The project's own drawings and specifications govern."
NOTHING = "Bidline's library has no note that answers that."
OWN = "That is about this project, so only its own documents can answer it."
# a question about this job's people, dates and places, which no general note can answer
ABOUT_JOB = r"\b(?:phone|telephone|e-?mail|fax|address|who (?:is|are|was)|bid (?:date|due)|(?:what|which)\b.*\b(?:specified|scheduled|called for)\b|(?:when|where) (?:is|are) (?:the )?(?:bids?|site|project|job)|this (?:project|job|building|set)|project (?:name|number|address))\b"
# What kind of answer a question wants, and how a sentence that gives one reads. The words that ask for it ("how is ... measured",
# "how long does ... take") name no subject, so without this a note about the subject that answers something else wins.
# [kind, the question, the sentence, the record ids that are about that kind, a title that promises it]. The first that fits counts. The agent server
# reads the same expressions, so they keep to what Python and JavaScript both understand.
KINDS = [
    ["time", r"\bhow long\b.*\b(?:take|takes|last|lasts|cure|cures|dry|dries|wait|before|good|valid|keep|stay|need|should)\b|\bhow soon\b|\bhow many (?:days|hours|weeks|months)\b|\b(?:curing|cure|drying|setting|lead|open) times?\b|\bwhen can\b",
     r"\b\d+(?:[- ](?:to |or )?\d+)*[- ]?(?:hours?|hrs?|days?|weeks?|months?|years?|minutes?|min)\b|\b(?:one|two|three|four|five|six|seven|ten|fourteen|twenty-eight) (?:hours?|days?|weeks?|months?|years?)\b", "", ""],
    ["size", r"\bhow (?:thick|deep|wide|high|tall|far apart|close|big|large|steep|much (?:overlap|lap|cover|clearance|slope))\b|\bwhat (?:size|thickness|depth|width|height|spacing|slope|clearance)\b|\b(?:minimum|maximum|lap length|spacing of)\b",
     r"\b\d[\d./-]*(?: \d+/\d+)? ?(?:to [\d./-]+ ?)?(?:in|inch|inches|ft|feet|foot|mm|percent|bar diameters)\b|\b\d[\d./-]*(?: ?%|\"|')", "", ""],
    ["measure", r"\b(?:measure[ds]?|measuring|take[- ]?offs?|take off|taken off|quantit(?:y|ies)|quantify|calculate[ds]?|compute|figure|estimate[ds]?|estimating|count(?:ed)?|how (?:much|many))\b",
     r"\b(?:measured?|measuring|take[- ]?off|takes? off|taken off|counts?|counted|quantit(?:y|ies)|multiply|multiplied|divided? by|times the|perimeter|square f(?:ee|oo)t|cubic (?:yards?|feet)|line(?:ar|al) f(?:ee|oo)t|contact area|net area|gross area|per 100|by the (?:square|cubic|linear|lineal|foot|yard|ton|piece|each))\b", r"^KNW-EST-",
     r"\b(?:areas?|volume|gallons|squares|tons|tonnage|units|pieces|sheets|rolls|cubic yards|board feet|lineal feet|takeoff)\b"],
]
_lock = threading.Lock()
_built = None       # (stamp, index)

# Words that say what kind of thing is asked for, not what about: they never decide which note answers.
ASIDE = {docqa._stem(w) for w in """typical typically usual usually normal normally common good best way ways general rule thumb mean means meaning
define definition explain describe difference calculate calculated calculation figure work works used use using make take takes many much
long often standard kind type types include includes included thing things know want get does one two should construction building allow far apart measure measured figured look looks stand stands estimate estimated estimating count counted takeoff quantity quantities inch inches taken time number deep wide high tall size center centers""".split()}
# how the same thing is said in a question and in a note, beside docqa's list
SYN = {"apart": ["spacing"], "close": ["spacing"], "waste": ["wastage"], "sheetrock": ["gypsum", "drywall"], "drywall": ["gypsum"], "gypsum": ["drywall"], "handicap": ["accessible"], "handicapped": ["accessible"], "residential": ["house", "irc"], "rfi": ["information"],
       "swell": ["bulking"], "shrink": ["shrinkage"], "gc": ["contractor"], "sub": ["subcontractor"], "subs": ["subcontractor"], "crew": ["labor"],
       "abbreviation": ["symbol"], "takeoff": ["quantity"], "o&p": ["overhead", "profit"], "ductwork": ["duct"], "outlet": ["receptacle"]}


def _split(text):
    """A note's text in sentences. Notes are written as running prose, so a full stop inside 'ch. 2' or '3 in. pipe' does not end one."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    parts = re.split(r"(?<=[a-z0-9)%\"][.;])\s+(?=[A-Z0-9])", t)
    out = []
    for x in parts:
        if out and re.search(r"\b(?:in|ft|ch|sec|fig|no|nos|approx|min|max|vs|e\.g|i\.e|cu|sq|lb|st|dia|pp?|art|div|vol|ed|co|inc|avg|std|oz|psi|hr)\.$", out[-1], re.I):
            out[-1] += " " + x
        else:
            out.append(x)
    return [x for x in out if len(x) > 12]


def _words(v):
    if isinstance(v, list):
        return " ".join(_words(x) for x in v)
    if isinstance(v, dict):
        return " ".join(_words(x) for x in v.values())
    return str(v or "")


def _short(where):
    """A long place in a book cut in its middle, so that the chapter in front and the page numbers behind both stay."""
    where = re.sub(r"\s+", " ", where).strip()
    if len(where) <= 130:
        return where
    pages = re.search(r"(?:printed |PDF )?pp?\. \d[\d, -]*\d(?: \([^()]{1,60}\))?|\((?:PDF|scan)[^()]{1,60}\)", where[60:])
    tail = pages.group(0)[:80] if pages else ""
    front = where[:125 - len(tail)].rsplit(" ", 1)[0].rstrip(",;")
    return front + " \u2026" + (" " + tail if tail and tail not in front else "")


def _source(r):
    """One line that names a source: author, title, edition, and where in it."""
    who = "; ".join((r.get("author") or "").split(";")[:2]).strip()
    title = (r.get("title") or r.get("source_id") or "").strip()
    name = re.sub(r"\s+", " ", ", ".join(x for x in (who, title, (r.get("edition") or "").strip()[:60]) if x))
    return {"id": r.get("source_id") or "", "name": name[:260], "where": _short(r.get("page") or r.get("section") or "")}


def _stamp():
    knowledge.ensure()
    con = knowledge._con()
    try:
        meta = {k: v for k, v in con.execute("SELECT key, value FROM meta")}
        edits = [con.execute(f"SELECT COUNT(*), COALESCE(MAX({c}), '') FROM {t}").fetchone() for t, c in (("user_state", "reviewed"), ("record_history", "id"))]
        users = con.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(data)), 0) FROM user_records").fetchone()
    finally:
        con.close()
    return json.dumps([VERSION, meta.get("seed_version"), [list(e) for e in edits], list(users)])


def _build(stamp):
    recs = knowledge.records()
    con = knowledge._con()
    try:
        refs = {}
        for r in con.execute("SELECT r.knowledge_id, r.source_id, r.page, r.section, s.title, s.author, s.edition FROM knowledge_source_references r "
                             "LEFT JOIN knowledge_sources s ON s.source_id = r.source_id"):
            refs.setdefault(r["knowledge_id"], []).append(_source(dict(r)))
    finally:
        con.close()
    notes, post, size = [], {}, []
    for kid in sorted(recs):
        r = recs[kid]
        if r.get("verification_status") == "Rejected":
            continue
        said = _split(r.get("definition"))
        steps = r.get("procedure") if isinstance(r.get("procedure"), list) else [r.get("procedure")]
        for s in steps:
            s = str(s or "").strip()
            if s and not s.startswith("In Bidline:"):       # what Bidline itself should do with the note is not an answer
                said += _split(s)
        limits = re.sub(r"Bidline's note [A-Z]+\d+, restated from the pages cited \([^)]*\)\.?\s*", "", _words(r.get("limitations"))).strip()
        limits = re.sub(r"\s*Generic practice: the project's drawings, specifications and the engineer of record govern\.?", "", limits).strip()
        units = r.get("units") or ""
        notes.append({"id": kid, "title": r.get("concept") or "", "about": r.get("subcategory") or "", "category": r.get("category") or "",
                      "said": said, "formula": r.get("formula") or "", "units": units if isinstance(units, str) else "", "limits": limits[:500],
                      "status": r.get("verification_status") or "Unverified", "sources": refs.get(kid, [])[:3]})
        tf = {}
        # the name of a note counts three times and its subject twice: they say what the note is about
        for text, w in ((r.get("concept"), 3), (r.get("subcategory"), 2), (" ".join(said), 1), (limits, .5), (_words(r.get("trade")), 1), (_words(r.get("inputs")), .5)):
            for t in docqa._tokens(_words(text)):
                tf[t] = tf.get(t, 0) + w
        size.append(sum(tf.values()) or 1)
        for t, f in tf.items():
            post.setdefault(t, []).extend((len(notes) - 1, f))
    return {"v": VERSION, "stamp": stamp, "notes": notes, "post": post, "size": size, "mean": sum(size) / max(1, len(size)),
            "stop": sorted(docqa.STOP_STEMS), "aside": sorted(ASIDE), "syn": {**docqa.SYN, **SYN}, "kinds": KINDS, "governs": GOVERNS, "nothing": NOTHING, "own": OWN, "about_job": ABOUT_JOB,
            "abbr": {k: sorted({x["meaning"] for x in v}) for k, v in sorted(knowledge.abbreviation_index().items())}}


def index():
    global _built
    with _lock:
        stamp = _stamp()
        if not _built or _built[0] != stamp:
            _built = (stamp, _build(stamp))
        return _built[1]


def _terms(ix, q):
    """The question's own words (weight 1) and what else they may be called (0.45), as stems."""
    own, also = [], {}
    for w in docqa.TOKEN.findall(q):
        st = docqa._stem(w)
        if not st or st in docqa.STOP_STEMS:
            continue
        if st not in own:
            own.append(st)
        for s in ix["syn"].get(w.lower(), []) + ix["syn"].get(st, []):
            for t in docqa._tokens(s):
                also.setdefault(t, st)
    asked = [t for t in own if t not in ASIDE]
    for t, of in also.items():      # "how far apart" asks for a spacing
        if of in ASIDE and t not in asked and own[0] != of:
            asked.append(t)
    asked = asked or own
    return asked, {t: of for t, of in also.items() if t not in asked and of in asked}


def _kind(q):
    """(what a sentence that answers must hold, which records are about it, whether it is asked of a thing, a title that promises it), or None when the question asks for no quantity."""
    for name, asks, says, ids, named in KINDS:
        if re.search(asks, q, re.I):
            return re.compile(says, re.I), re.compile(ids) if ids else None, name != "time", re.compile(named, re.I) if named else None
    return None


def _head(q, asked):
    """What a question for a quantity or a size is about, and the words that only narrow it: in "retaining wall footing" the
    footing is what gets measured, so a note on footings answers and a note on retaining walls without one does not."""
    seq = [docqa._stem(w) for w in docqa.TOKEN.findall(q)]
    if re.search(r"\bhow many\b", q, re.I):
        return next((t for t in seq if t in asked), None), set()
    n = max((i for i, t in enumerate(seq) if t in asked and not t[0].isdigit()), default=None)
    if n is None:
        return None, set()
    j = n
    while j and seq[j - 1] in asked:
        j -= 1
    return seq[n], set(seq[j:n]) - {seq[n]} if n - j > 1 else set()


def _idf(ix, t):
    n = len(ix["notes"])
    df = len(ix["post"].get(t, ())) // 2
    return math.log(1 + (n - df + .5) / (df + .5))


def _pairs(q, asked):
    """Words that stand together in the question, such as (schedule, value) in "schedule of values"."""
    t = docqa._tokens(q)
    return [(a, b) for a, b in zip(t, t[1:]) if a != b and (a in asked or b in asked)]


def _holds(toks, pairs):
    beside = set(zip(toks, toks[1:]))
    return {p for p in pairs if p in beside}


def _read(note, weight, also, pairs, kind=None):
    """How well a note's own sentences answer: the best sentences with what each one holds of the question, and the share
    of the question the best one holds together with the sentence after it. A word that is missing but whose other name is
    there counts 0.7; two words that belong together count half again when they stand together. fit is how well the note
    gives the kind of answer asked for: a length of time, a size, a way to measure (1 when the question wants none of these)."""
    whole = sum(weight.values()) or 1
    both = {p: .25 * (weight.get(p[0], 0) + weight.get(p[1], 0)) for p in pairs}
    title = docqa._tokens(note["title"] + " . " + note["about"])
    named = _holds(title, pairs)
    got, seen, gives = [], [], []
    for n, text in enumerate(note["said"]):
        toks = docqa._tokens(text)
        have = set(toks)
        hit = {t: 1 for t in weight if t in have}
        for t, of in also.items():
            if t in have and of in weight:
                hit[of] = max(hit.get(of, 0), .7)
        seen.append(hit)
        gives.append(bool(kind and kind[0].search(text)))
        w = sum(weight[t] * v for t, v in hit.items())
        if w:
            w += sum(both[p] for p in _holds(toks, pairs)) + (.35 * whole if gives[n] else 0)
            got.append((round(w / whole, 4), n))
    best, titled, fit = 0, set(title), 0 if kind else 1
    for n, hit in enumerate(seen):
        near = dict(hit)
        for t, v in (seen[n + 1] if n + 1 < len(seen) else {}).items():
            near[t] = max(near.get(t, 0), v)
        for t in weight:        # what the note is named for need not be said again in the sentence
            if t in titled and hit:
                near[t] = max(near.get(t, 0), .85)
        part = sum(weight[t] * v for t, v in near.items()) / whole
        best = max(best, part)
        if kind and hit and (gives[n] or (n + 1 < len(seen) and gives[n + 1])):
            fit = max(fit, part * (1 if gives[n] else .7))
    in_title = sum(w for t, w in weight.items() if t in titled) / whole
    if kind and (kind[0].search(note["title"]) or (kind[3] and note["formula"] and kind[3].search(note["title"]))):
        fit = max(fit, .9 * in_title)
    if kind and kind[1]:        # how to measure is what the estimating notes are for, a tested formula above all
        fit = (.7 * fit + .3 * max(in_title, best if note["formula"] else 0)) if kind[1].search(note["id"]) else fit * (.65 if in_title >= .5 else .3)
    close = sum(both[p] for p in named) / whole + sum(1 for t in title if t in weight) / max(3, len(title))      # a note named for just this
    got.sort(key=lambda x: (-x[0], x[1]))
    top = got[0][0] if got else 0
    keep = sorted(n for w, n in got[:3] if w >= .6 * top)
    return keep, best, in_title, close, top, fit


def rank(ix, q, k=5):
    """The best notes for a question: [{i, score, cover, keep}]. cover is the share of the question, each word weighed by
    how rare it is in the library, that the note answers in one place; keep is which of its sentences do."""
    asked, also = _terms(ix, q)
    if not asked:
        return []
    weight, kind = {t: _idf(ix, t) * (.4 if t[0].isdigit() else 1) for t in asked}, _kind(q)
    if kind and kind[2]:
        head, narrows = _head(q, asked)
        for t in weight:
            weight[t] *= 1.5 if t == head else .15 if t in narrows else 1
    pairs = _pairs(q, asked)
    by = {}     # what each word of the question adds to each note: said itself or by another name, whichever adds more, never both
    for t in [*asked, *also]:
        idf = weight[t] if t in weight else _idf(ix, t) * .45
        p, add = ix["post"].get(t, ()), by.setdefault(also.get(t, t), {})
        for j in range(0, len(p), 2):
            i, f = p[j], p[j + 1]
            add[i] = max(add.get(i, 0), idf * f * 2.2 / (f + 1.2 * (.4 + .6 * ix["size"][i] / ix["mean"])))
    score = {}
    for add in by.values():
        for i, v in add.items():
            score[i] = score.get(i, 0) + v
    first = sorted(score.items(), key=lambda x: (-round(x[1], 6), x[0]))[:160]
    out = []
    for i, s in first:
        keep, best, in_title, close, top, fit = _read(ix["notes"][i], weight, also, pairs, kind)
        cover = max(best, in_title)
        out.append({"i": i, "score": round(s * (.25 + .75 * cover) * (.6 + .4 * min(1, max(top, in_title))) * (1 + .5 * in_title + close + .5 * max(0, top - 1)) * (.4 + .6 * fit), 5), "fit": round(fit, 4), "named": round(in_title, 4), "cover": round(cover, 4), "keep": keep})
    out.sort(key=lambda x: (-x["score"], x["i"]))
    return out[:k]


def notes_for(q, k=4, floor=.77):
    """Up to k notes that cover the question, best first, each giving the kind of answer asked for (or else the one note named for just this), with its sentences, formula, limits and sources."""
    ix = index()
    out = []
    for h in rank(ix, q, k):
        if h["cover"] < floor or (h["fit"] < .35 and (out or h["named"] < .95)) or (out and h["score"] < .55 * out[0]["score"]):
            continue
        n = ix["notes"][h["i"]]
        out.append({**{f: n[f] for f in ("id", "title", "about", "category", "formula", "units", "limits", "status", "sources")},
                    "text": [n["said"][j] for j in h["keep"]] or n["said"][:2], "score": h["score"], "cover": h["cover"]})
    return out


def abbreviations(q):
    """Abbreviations written in capitals in the question that the library's drawing conventions define."""
    ix, out = index(), []
    for w in re.findall(r"\b[A-Z](?:[A-Z0-9&/]|\.(?=[A-Z])){1,6}\b", q):
        m = ix["abbr"].get(knowledge.abbr_key(w))
        if m and not any(x["abbr"] == w for x in out):
            out.append({"abbr": w, "meanings": m})
    return out[:4]


def ask(q, k=4):
    """{found, answer, notes, abbr}: what the library has on a question. answer is one line that says how to take it."""
    q = re.sub(r"\s+", " ", q or "").strip()[:400]
    if len(q) < 3:
        raise ValueError("Type a question for the library.")
    own = bool(re.search(ABOUT_JOB, q, re.I))
    notes, abbr = ([], []) if own else (notes_for(q, k), abbreviations(q))
    if abbr and re.search(r"\b(?:mean|means|stand|stands|abbreviat\w*)\b", q, re.I):       # asked what the letters mean: a note only if it is named for them
        notes = [n for n in notes if any(re.search(r"\b%s\b" % re.escape(a["abbr"]), n["title"]) for a in abbr)]
    return {"q": q, "found": bool(notes or abbr), "answer": GOVERNS if notes or abbr else OWN if own else NOTHING, "notes": notes, "abbr": abbr}


def export():
    """The library as a file the agent server can search. Written again only when the library has changed."""
    path = os.path.join(store.USER_DIR, FILE)
    stamp = _stamp()
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(4000)
        if json.dumps({"v": VERSION, "stamp": stamp})[:-1] in head:
            return path
    except OSError:
        pass
    ix = index()
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ix, f)
    os.replace(tmp, path)
    return path
