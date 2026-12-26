"""The Unified Facilities Guide Specifications (UFGS) and the Unified Master Reference List (UMRL) inside Bidline.

The data in app/data/ufgs/ is built by packaging/ufgs/build_ufgs_data.py from the November 2026 UFGS data set
(USACE / NAVFAC / AFCEC), its table of contents, the August 2026 table of contents and the October 2026 UMRL. All four
are U.S. government works approved for public release.

What the program does with it:
  * a library page (#ufgs) to look up any of the 680 sections: title, edition, preparing activity, outline, the master
    submittal list with its G / S classification, the publications it cites (titled from the UMRL) and, for the
    divisions Bidline estimates, the master text article by article; what changed between the August and November
    2026 editions; and a lookup of any UMRL publication
  * when a project's specification section is read (docintel.parse_specs): match it to the UFGS section of the same
    number, read a UFGS-style SD-01..SD-11 submittal list exactly (item, SD type, G / S approval), find every
    publication the UMRL knows in the text, and flag reference dates older than the UMRL's current edition
  * the submittal register (docexport "Spec Submittals" sheet) gets the SD type and approval columns

Rule: the project's own specifications govern. The master text is the unedited guide, with bracketed choices the
designer makes; the comparison only says where the project differs from the master, never which one is right.
"""
import functools
import gzip
import json
import os
import re

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ufgs")

SD_TITLES = {"SD-01": "Preconstruction Submittals", "SD-02": "Shop Drawings", "SD-03": "Product Data", "SD-04": "Samples",
             "SD-05": "Design Data", "SD-06": "Test Reports", "SD-07": "Certificates", "SD-08": "Manufacturer's Instructions",
             "SD-09": "Manufacturer's Field Reports", "SD-10": "Operation and Maintenance Data", "SD-11": "Closeout Submittals"}
SD_LINE = re.compile(r"^[\s\[\]]*SD-(\d{2})\s+(.+?)\s*$")
ARTICLE_LINE = re.compile(r"^[\s\[\]]*(\d{1,2}\.\d{1,2}(?:\.\d{1,2}){0,3})\s{2,}(\S.*)$")
ARTICLE_LOOSE = re.compile(r"^[\s\[\]]*(?:\d{1,2}\.\d{1,2}(?:\.\d{1,2}){0,3})\s+[A-Z][A-Z ,&/()\-]{3,}$")
PART_LINE = re.compile(r"^[\s\[\]]*PART\s+([1-9])\b")
FOOTER_LINE = re.compile(r"^SECTION\s+\d{2}\s?\d{2}\s?\d{2}(?:\.\d{2})?(?:\s\d{2})?\s+(?:Page|PAGE|-)\s*\d+")
CLASS = re.compile(r"(\[)?;\s*([GS])\b(?:\s*,\s*(?:,\s*)?\[?[A-Z_]*\]?)?(\])?")


# ------------------------------------------------------------------ data
def available():
    return os.path.exists(os.path.join(DATA, "sections.json"))


@functools.lru_cache(maxsize=1)
def _sections():
    with open(os.path.join(DATA, "sections.json"), encoding="utf-8") as f:
        d = json.load(f)
    by = {s["number"]: s for s in d["sections"]}
    return d["meta"], d["sections"], by


@functools.lru_cache(maxsize=1)
def _umrl():
    with open(os.path.join(DATA, "umrl.json"), encoding="utf-8") as f:
        d = json.load(f)
    idx = {}
    for r in d["refs"]:
        for k in _keys(r["id"]):
            idx.setdefault(k, r)
    heads = set()
    for r in d["refs"]:
        first = r["id"].split(" ")[0]
        if re.fullmatch(r"[A-Z][A-Za-z]{1,9}(?:/[A-Z][A-Za-z]{1,9})*", first) and first.upper() == first:
            heads.add(first)
    heads.discard("ANSI")   # ANSI is matched with the organization that follows it (ANSI/AHRI ...)
    heads.update({"ANSI", "AASHTO", "ACI", "ASTM", "AWS", "AWWA", "CRSI", "NCMA", "PCI", "OSHA"})
    alt = "|".join(sorted((re.escape(h) for h in heads), key=len, reverse=True))
    rx = re.compile(rf"(?<![A-Za-z0-9/])((?:{alt})(?:/[A-Z]{{2,8}})*[ \t]?(?:[A-Z]{{1,4}}[ \t-]?)?\d[\w.]*(?:-\d[\w.]*)*(?:/[A-Z]{{0,3}}\d[\w.]*M?)?)"
                    rf"|(?<![\w/])(\d{{1,2}}[ \t]CFR[ \t]\d{{1,4}}(?:\.\d+)?)")
    return d, idx, rx


@functools.lru_cache(maxsize=1)
def changes():
    p = os.path.join(DATA, "changes.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(maxsize=16)
def _division_text(div):
    p = os.path.join(DATA, "text", f"{div}.json.gz")
    if not os.path.exists(p):
        return {}
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def meta():
    m, secs, _ = _sections()
    d, _, _ = _umrl()
    return {**m, "umrl_count": len(d["refs"]), "umrl_orgs": len(d["orgs"]), "submittal_items": sum(len(s["submittals"]) for s in secs)}


# ------------------------------------------------------------------ section numbers
NUM_RX = re.compile(r"(\d{2})[ \t\-_]?(\d{2})[ \t\-_]?(\d{2})(?:\.(\d{2})(?:[ \t](\d{2})(?!\d))?)?")


def norm_number(s):
    """'033000', '03-30-00', '03 30 00.00 10' -> the UFGS form '03 30 00', '03 30 00.00 10'."""
    m = NUM_RX.search(str(s or ""))
    if not m:
        return ""
    n = f"{m.group(1)} {m.group(2)} {m.group(3)}"
    if m.group(4):
        n += "." + m.group(4)
        if m.group(5):
            n += " " + m.group(5)
    return n


def match(number):
    """The UFGS section for a project section number: (record, how) where how is exact | base | none."""
    if not available():
        return None, "none"
    _, secs, by = _sections()
    n = norm_number(number)
    if not n:
        return None, "none"
    if n in by:
        return by[n], "exact"
    base = n[:8]
    cands = [s for s in secs if s["number"][:8] == base]
    if base in by:
        return by[base], "base"
    if len(cands) == 1:
        return cands[0], "base"
    return None, "none"


def section(number, text=False):
    rec, how = match(number)
    if not rec:
        return None
    out = dict(rec)
    out["match"] = how
    d, idx, _ = _umrl()
    out["references"] = [{**r, **_umrl_fields(r["id"], r.get("date", ""))} for r in rec["references"]]
    ch = changes()
    out["change_note"] = ""
    if ch:
        if any(x["number"] == rec["number"] for x in ch.get("added", [])):
            out["change_note"] = f"New in the {ch['to']} edition (not in {ch['from']})."
        for x in ch.get("redated", []):
            if x["number"] == rec["number"]:
                out["change_note"] = f"Re-issued: {x['was']} in {ch['from']}, {x['now']} in {ch['to']}."
    if text:
        out["articles"] = _division_text(rec["number"][:2]).get(rec["number"], [])
        out["text_available"] = bool(out["articles"])
    return out


def _umrl_fields(rid, cited_date=""):
    r = lookup(rid)
    if not r:
        return {"umrl": False, "title": "", "umrl_date": "", "outdated": False}
    return {"umrl": True, "title": r["title"], "umrl_date": r["date"], "umrl_id": r["id"],
            "outdated": bool(cited_date) and _year(cited_date) is not None and _year(r["date"]) is not None and _year(cited_date) < _year(r["date"])}


def _year(s):
    ys = [int(y) for y in re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", s or "")]
    return max(ys) if ys else None


def search(q, limit=40):
    """Sections whose number, title or outline match the words of q, best first."""
    if not available():
        return []
    _, secs, by = _sections()
    q = (q or "").strip()
    n = norm_number(q) if re.search(r"\d{2}\s?\d{2}\s?\d{2}", q) else ""
    words = [w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 1 and w not in {"the", "and", "of", "for", "to", "in"}]
    out = []
    for s in secs:
        sc = 0
        if n and s["number"].startswith(n[:8]):
            sc += 100 + (50 if s["number"] == n else 0)
        title = s["title"].lower()
        outl = " ".join(t for _, t in s["outline"]).lower()
        for w in words:
            if re.search(rf"\b{re.escape(w)}", title):
                sc += 10
            elif re.search(rf"\b{re.escape(w)}", outl):
                sc += 2
        if words and all(re.search(rf"\b{re.escape(w)}", title) for w in words):
            sc += 15
        if sc:
            out.append((sc, s))
    out.sort(key=lambda x: (-x[0], x[1]["number"]))
    return [_brief(s) for _, s in out[:limit]]


def _brief(s):
    return {k: s.get(k) for k in ("number", "title", "date", "division", "division_title", "preparing_activity", "status")} | {
        "submittals": len(s["submittals"]), "references": len(s["references"]), "pages": s["pages"]}


def divisions():
    m, secs, _ = _sections()
    out = {}
    for s in secs:
        d = out.setdefault(s["division"], {"division": s["division"], "title": m["divisions"].get(s["division"], s["division_title"]), "sections": []})
        d["sections"].append(_brief(s))
    return [out[k] for k in sorted(out)]


def search_text(q, divisions_=None, limit=30):
    """Articles of the master text (the divisions shipped) that contain every word of q."""
    words = [w for w in re.findall(r"[a-z0-9]+", (q or "").lower()) if len(w) > 2]
    if not words:
        return []
    _, _, by = _sections()
    divs = divisions_ or meta().get("text_divisions", [])
    out = []
    for dv in divs:
        for num, arts in _division_text(dv).items():
            for a in arts:
                low = a["text"].lower()
                if all(w in low for w in words):
                    i = low.find(words[0])
                    out.append({"number": num, "title": by.get(num, {}).get("title", ""), "article": a["num"], "article_title": a["title"],
                                "snippet": a["text"][max(0, i - 120): i + 220].replace("\n", " "), "hits": sum(low.count(w) for w in words)})
    out.sort(key=lambda x: -x["hits"])
    return out[:limit]


# ------------------------------------------------------------------ UMRL publications
def _keys(rid):
    k = re.sub(r"[\s\-]", "", rid.upper())
    ks = [k]
    if "/" in k:
        ks.append(k.split("/")[0] if not k.startswith("ANSI/") else k)
        if k.startswith("ANSI/"):
            ks.append(k[5:])
            ks.append(k[5:].split("/")[0])
    return ks


def lookup(rid):
    """A UMRL publication by its designation, however it is spaced ('ASTM D1557', 'ASTM D 1557', 'ACI 318-19')."""
    if not available():
        return None
    _, idx, _ = _umrl()
    for cand in _candidates(rid):
        for k in _keys(cand):
            if k in idx:
                return idx[k]
    return None


def _candidates(rid):
    rid = re.sub(r"\s+", " ", rid.strip().strip(".,;:()[]"))
    out = [rid]
    m = re.match(r"^(.*?\d)[-–](\d{2}|\d{4})[a-z]?$", rid)        # ACI 318-19, ASTM C33-18
    if m:
        out.append(m.group(1))
    m = re.match(r"^(.*?)\s*\((?:19|20)\d{2}\)$", rid)
    if m:
        out.append(m.group(1))
    if "/" in rid and not rid.startswith("ANSI/"):
        out.append(rid.split("/")[0])
    return out


def find_standards(text, limit=200):
    """Every publication in the text that the UMRL lists: [{id, cited, title, umrl_date}] in order of first mention."""
    if not available() or not text:
        return []
    _, _, rx = _umrl()
    seen, out = set(), []
    for m in rx.finditer(text):
        raw = re.sub(r"\s+", " ", (m.group(1) or m.group(2)).strip().rstrip(".,;:"))
        r = lookup(raw)
        if not r and m.group(1):
            r = lookup(re.sub(r"[ \t]", "", raw[:raw.find(" ")]) + raw[raw.find(" "):] if " " in raw else raw)
        if not r or r["id"] in seen:
            continue
        seen.add(r["id"])
        out.append({"id": r["id"], "cited": raw, "org": r["org"], "title": r["title"], "umrl_date": r["date"]})
        if len(out) >= limit:
            break
    return out


def umrl_search(q, limit=60):
    if not available():
        return []
    d, _, _ = _umrl()
    q = (q or "").strip()
    hit = lookup(q) if q else None
    words = [w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 1]
    out = [hit] if hit else []
    for r in d["refs"]:
        if r is hit:
            continue
        hay = (r["id"] + " " + r["title"]).lower()
        if words and all(w in hay for w in words):
            out.append(r)
        if len(out) >= limit:
            break
    return [{**r, "org_name": d["orgs"].get(r["org"], "")} for r in out]


# ------------------------------------------------------------------ a project's own section
def parse_submittals(art_text):
    """A UFGS-style SD list: [{sd, sd_title, item, cls, cls_optional, optional}]. cls is G (Government approval),
    S (sustainability proof, also Government approved) or '' (Contractor QC approval); optional marks a bracketed item
    in the master, which the designer keeps or deletes."""
    out, sd, sd_title, depth = [], None, "", 0
    merged = []
    for l in (x.strip() for x in art_text.split("\n")):
        if not l or l == "UFGS" or FOOTER_LINE.match(l):     # page footers and running heads inside a list
            continue
        if merged and (re.match(r"^[a-z]", l) or merged[-1].endswith((" and", " for", " of", ",", " the", " to", " or", "-"))) \
                and not SD_LINE.match(l) and l not in ("[", "]", "]["):
            merged[-1] = merged[-1] + " " + l
        else:
            merged.append(l)
    for l in merged:
        m = SD_LINE.match(l)
        if m:
            depth = max(0, depth + l.count("[") - l.count("]"))
            sd = "SD-" + m.group(1)
            sd_title = SD_TITLES.get(sd) or re.sub(r"[\[\]]", "", m.group(2)).strip()
            continue
        if ARTICLE_LINE.match(l) or ARTICLE_LOOSE.match(l) or PART_LINE.match(l):
            break
        before = depth
        depth = max(0, depth + l.count("[") - l.count("]"))
        if sd is None:
            continue
        core = l.strip()
        if core.strip("[] ") == "":
            continue
        cls, cls_opt = "", False
        cm = CLASS.search(core)
        if cm:
            cls = cm.group(2)
            cls_opt = bool(cm.group(1))
            core = core[:cm.start()]
        name = core.replace("][", " / ")
        name = re.sub(r"[\[\]]", "", name)
        name = re.sub(r"\s+", " ", name).strip(" ;,")
        head, dot, _ = name.partition(". ")
        if dot and len(head) <= 60:
            name = head
        if not name or len(name) > 100 or name.lower().startswith(("submit ", "government approval", "submittals ")):
            continue
        out.append({"sd": sd, "sd_title": sd_title, "item": name, "cls": cls, "cls_optional": cls_opt,
                    "optional": before > 0 or _wholly_bracketed(core)})
    return out


def _wholly_bracketed(core):
    c = core.strip()
    if not c.startswith("["):
        return False
    depth = 0
    for i, ch in enumerate(c):
        depth += ch == "["
        depth -= ch == "]"
        if depth == 0:
            return c[i + 1:].strip() == ""
    return True


def section_submittals(text):
    """The SD list of a project section's text (from its first SD-nn line), or [] when the section has none."""
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if SD_LINE.match(l)), None)
    if start is None:
        return []
    return parse_submittals("\n".join(lines[start:]))


def _item_key(s):
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("&", "and"))


def compare_submittals(project, master):
    """Where a project's SD list differs from the UFGS master: items the designer added, and master items not marked
    optional that the project left out (the designer may have deleted them on purpose)."""
    pk = {(x["sd"], _item_key(x["item"])) for x in project}
    mk = {(x["sd"], _item_key(x["item"])) for x in master}
    added = [x for x in project if (x["sd"], _item_key(x["item"])) not in mk]
    left_out = [x for x in master if not x["optional"] and (x["sd"], _item_key(x["item"])) not in pk]
    return {"added": added, "left_out": left_out}


def project_references(text):
    """A UFGS-style 1.1 REFERENCES list in a project section: [{id, org, date}] with the UMRL's current date."""
    m = re.search(r"(?m)^[\s\[\]]*1\.\d{1,2}\s+REFERENCES\s*$", text)
    if not m:
        return []
    rest = text[m.end():]
    e = re.search(r"(?m)^[\s\[\]]*(?:\d\.\d{1,2}\s{1,}[A-Z][A-Z ,&/()\-]{3,}|PART\s+2\b)", rest)
    block = rest[: e.start()] if e else rest[:20000]
    refs = _reference_list(block.split("\n"))
    return [{**r, **_umrl_fields(r["id"], r["date"])} for r in refs]


def _reference_list(lines):
    """A light reader for a section's reference article: organization headers, then designation and (date) title."""
    org_rx = re.compile(r"^([A-Z][A-Z0-9 ,.&'/\-]{3,}?)\s*\(([A-Za-z0-9][A-Za-z0-9 /&.\-]*)\)\s*$")
    out, acr = [], None
    lines = [l.strip() for l in lines if l.strip()]
    i = 0
    while i < len(lines):
        s = lines[i]
        m = org_rx.match(s)
        if m and s.upper() == s:
            acr = m.group(2).strip()
            i += 1
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if acr and not s.startswith("(") and len(s) <= 45 and nxt.startswith("("):
            dm = re.match(r"^\(([^)]*)\)", nxt)
            out.append({"id": re.sub(r"\s+", " ", s.strip("[] ")), "org": acr, "date": dm.group(1) if dm else ""})
            i += 2
            continue
        i += 1
    return out


def enrich_spec(sec, text):
    """Adds the UFGS match, the SD submittal list, UMRL standards and reference-date checks to a parsed project section."""
    if not available():
        return sec
    rec, how = match(sec.get("section", ""))
    is_ufgs = bool(re.search(r"\bUFGS-\d{2} \d{2} \d{2}", text)) or "UNIFIED FACILITIES GUIDE SPECIFICATION" in text.upper()
    sds = section_submittals(text)
    if sds:
        sec["sd_submittals"] = sds
        sec["submittals"] = [f"{x['sd']} {x['sd_title']}: {x['item']}" + (f" ({x['cls']})" if x["cls"] else "") for x in sds]
    stds = find_standards(text)
    refs = project_references(text)
    cited = {r["id"]: r for r in refs}
    detail = []
    for s in stds:
        r = cited.get(s["id"]) or next((x for x in refs if x.get("umrl_id") == s["id"]), None)
        detail.append({**s, "cited_date": r["date"] if r else "", "outdated": bool(r and r.get("outdated"))})
    for r in refs:
        if r.get("umrl") and not any(d["id"] == r.get("umrl_id") for d in detail):
            detail.append({"id": r["umrl_id"], "cited": r["id"], "org": r["org"], "title": r["title"], "umrl_date": r["umrl_date"],
                           "cited_date": r["date"], "outdated": r["outdated"]})
    if detail:
        sec["standards_detail"] = detail
        have = {_base_key(x) for x in sec.get("standards", [])}
        extra = [d["id"] for d in detail if _base_key(d["id"]) not in have]
        sec["standards"] = sorted(set(sec.get("standards", [])) | set(extra))
    if rec:
        info = {"number": rec["number"], "title": rec["title"], "date": rec["date"], "edition": rec.get("edition", ""),
                "preparing_activity": rec.get("preparing_activity", ""), "match": how, "project_is_ufgs": is_ufgs,
                "master_submittals": len(rec["submittals"]), "master_references": len(rec["references"])}
        if sds and how == "exact":
            cmp_ = compare_submittals(sds, rec["submittals"])
            info["submittals_added"] = [f"{x['sd']} {x['item']}" for x in cmp_["added"]][:40]
            info["submittals_left_out"] = [f"{x['sd']} {x['item']}" for x in cmp_["left_out"]][:40]
        info["outdated_references"] = [f"{d['cited']} ({d['cited_date']}; UMRL {d['umrl_date']})" for d in detail if d.get("outdated")][:40]
        sec["ufgs"] = info
    return sec


def _base_key(s):
    return re.sub(r"[\s\-]", "", s.upper()).split("/")[0]


def register_rows(specs):
    """Submittal register rows for every section: SD type and approval when the section has an SD list."""
    rows = []
    for x in specs:
        if x.get("sd_submittals"):
            for s in x["sd_submittals"]:
                rows.append({"section": x["section"], "title": x["title"], "sd": s["sd"], "type": s["sd_title"], "item": s["item"],
                             "approval": {"G": "Government", "S": "Government (sustainability)"}.get(s["cls"], "Contractor QC")})
        else:
            for s in x.get("submittals", []):
                rows.append({"section": x["section"], "title": x["title"], "sd": "", "type": "", "item": s, "approval": ""})
    return rows
