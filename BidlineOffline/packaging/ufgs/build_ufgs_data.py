"""Builds BidLine's UFGS and UMRL library in app/data/ufgs/.

Sources (U.S. government works, public release):
  * UFGS - Data Set including Table of Contents (DoD, November 2026), the full Unified Facilities Guide Specifications
  * UFGS Table of Contents, November 2026 and August 2026 (to show what changed between the two editions)
  * UMRL - Unified Master Reference List (October 2026), every publication the UFGS cite

The PDFs are not shipped. This script reads them (with PyMuPDF) or a text dump of them (one JSON object per line,
{"p": page, "t": text}) and writes:

  sections.json   one record per UFGS section: number, title, division, edition date and change, preparing activity,
                  superseded sections, PDF pages, the section outline, its submittal list (SD-01..SD-11 with the G/S
                  classification and whether the item is bracketed as optional) and the publications it cites
  umrl.json       the reference list: organizations and every publication with its date and title
  changes.json    sections added, removed or re-dated between the August and November 2026 tables of contents
  text/DD.json.gz the body text of each section (specifier notes removed), split by article, for the divisions
                  BidLine estimates (01 general requirements, 02, 03, 04, 05, 31, 32, 33), so the program can search
                  and quote the master text

Run from the BidlineOffline folder:
  python packaging/ufgs/build_ufgs_data.py --ufgs UFGS_COMPLETE.pdf --toc UFGS_TOC.pdf --toc-prev UFGS_TOC_aug.pdf \
         --umrl UMRL.pdf
Any argument may be a .jsonl text dump instead of the PDF.
"""
import argparse, gzip, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "app", "data", "ufgs")
sys.path.insert(0, os.path.join(ROOT, "app"))
from ufgs import parse_submittals, SD_LINE  # noqa: E402  (the program reads a project's SD list with the same code)

TEXT_DIVISIONS = ("01", "02", "03", "04", "05", "31", "32", "33")

NUM = r"\d{2} \d{2} \d{2}(?:\.\d{2})?(?: \d{2})?|\d{2} \d{2}(?: \d{2})?"
FOOTER = re.compile(rf"(?m)^\s*SECTION ({NUM})\s+Page (\d+)\s*$")
STARS = re.compile(r"\*{20,}")
ARTICLE_LINE = re.compile(r"^[\s\[\]]*(\d{1,2}\.\d{1,2}(?:\.\d{1,2}){0,3})\s{2,}(\S.*)$")
PART_LINE = re.compile(r"^[\s\[\]]*PART\s+([1-9])\s{2,}(\S.*)$")
MONTHS = "January February March April May June July August September October November December".split()


def pages_of(path):
    if path.lower().endswith(".jsonl"):
        with open(path, encoding="utf-8") as f:
            return [json.loads(l)["t"] for l in f if l.strip()]
    import pymupdf
    doc = pymupdf.open(path)
    return [doc[i].get_text() for i in range(doc.page_count)]


def clean_lines(text):
    return [l.rstrip() for l in text.replace("\r", "").split("\n")]


# ------------------------------------------------------------------ table of contents
TOC_DATE = re.compile(r"^(\d{2}/\d{2})(?:[,;]\s*CHG\s*(\d+):\s*(\d{2}/\d{2}))?(?:\s+(\S.*))?$")
TOC_NUM = re.compile(rf"^({NUM})$")
DIV_LINE = re.compile(r"^DIVISION (\d{2}) - (.+)$")


def parse_toc(pages):
    """The master table of contents: [{number, date, change, change_date, title, division}] and division titles."""
    lines = []
    for t in pages:
        if "End of Master Table of Contents" in t or "TABLE OF CONTENTS" in t or lines:
            for l in clean_lines(t):
                s = l.strip()
                if not s or s == "UFGS" or s.startswith("MASTER TABLE OF CONTENTS") or s.startswith("UFGS TABLE OF CONTENTS"):
                    continue
                lines.append(s)
            if "End of Master Table of Contents" in t:
                break
    out, divs, div, i = [], {}, None, 0
    while i < len(lines):
        s = lines[i]
        if s.startswith("-- End of Master"):
            break
        m = DIV_LINE.match(s)
        if m:
            div = m.group(1)
            title = m.group(2)
            # a long division title can wrap
            while i + 1 < len(lines) and not TOC_NUM.match(lines[i + 1]) and not DIV_LINE.match(lines[i + 1]):
                i += 1
                title += " " + lines[i]
            divs[div] = title.strip()
            i += 1
            continue
        m = TOC_NUM.match(s)
        if m and i + 1 < len(lines) and TOC_DATE.match(lines[i + 1]):
            d = TOC_DATE.match(lines[i + 1])
            j, title = i + 2, [d.group(4)] if d.group(4) else []
            while j < len(lines) and not (TOC_NUM.match(lines[j]) and j + 1 < len(lines) and TOC_DATE.match(lines[j + 1])) \
                    and not DIV_LINE.match(lines[j]) and not lines[j].startswith("-- End of Master"):
                title.append(lines[j])
                j += 1
            out.append({"number": s, "date": d.group(1), "change": int(d.group(2)) if d.group(2) else 0,
                        "change_date": d.group(3) or "", "title": re.sub(r"\s+", " ", " ".join(title)).strip(),
                        "division": div or s[:2]})
            i = j
            continue
        i += 1
    return out, divs


def toc_changes(new, old):
    a = {r["number"]: r for r in old}
    b = {r["number"]: r for r in new}
    added = [b[k] for k in b if k not in a]
    removed = [a[k] for k in a if k not in b]
    redated = []
    for k in b:
        if k in a and (a[k]["date"], a[k]["change"], a[k]["change_date"]) != (b[k]["date"], b[k]["change"], b[k]["change_date"]):
            redated.append({"number": k, "title": b[k]["title"], "was": _ed(a[k]), "now": _ed(b[k])})
    retitled = [{"number": k, "was": a[k]["title"], "now": b[k]["title"]} for k in b if k in a and a[k]["title"] != b[k]["title"]]
    return {"added": added, "removed": removed, "redated": redated, "retitled": retitled}


def _ed(r):
    return r["date"] + (f", CHG {r['change']}: {r['change_date']}" if r["change"] else "")


# ------------------------------------------------------------------ reference lists (UMRL and each section's 1.1)
ORG_LINE = re.compile(r"^([A-Z][A-Z0-9 ,.&'/\-]{3,}?)\s*\(([A-Za-z0-9][A-Za-z0-9 /&.\-]*)\)\s*$")
DATE_START = re.compile(r"^\((?:[^()]|\([^()]*\))*\)\s*")
RUN_IN_DATE = re.compile(r"^(\S.*?\S)\s?(\((?:19|20)\d{2}[^)]*\))\s*(.*)$")


def _prefixes(acr):
    acr = acr.strip()
    ps = {acr, "ANSI", "ANSI/" + acr}
    for p in re.split(r"[/ ]", acr):
        if len(p) >= 2:
            ps.add(p)
    return ps


def parse_reference_list(lines):
    """Organization headers, then designation / (date) title entries. Returns (orgs {acronym: name}, [refs])."""
    orgs, refs = {}, []
    org = acr = None
    cur = None
    pending_org = None
    i = 0
    n = len(lines)
    while i < n:
        s = lines[i].strip()
        i += 1
        if not s or re.fullmatch(r"Page \d+", s) or s == "UFGS":
            continue
        if pending_org is not None:
            m = re.fullmatch(r"\(([A-Za-z0-9][A-Za-z0-9 /&.\-]*)\)", s)
            if m:
                org, acr = (pending_org + "").strip(), m.group(1).strip()
                orgs[acr] = org
                pending_org, cur = None, None
                continue
            pending_org = None
        m = ORG_LINE.match(s)
        if m and s.upper() == s and len(m.group(1)) > 6:
            org, acr = m.group(1).strip(), m.group(2).strip()
            orgs[acr] = org
            cur = None
            continue
        if s.upper() == s and len(s) > 25 and re.search(r"[A-Z]{4,} [A-Z]{3,}", s) and not re.search(r"\d", s) \
                and i < n and re.fullmatch(r"\([A-Za-z0-9 /&.\-]+\)", lines[i].strip()):
            pending_org = s
            continue
        if acr is None:
            continue
        nxt = lines[i].strip() if i < n else ""
        starts_date = s.startswith("(")
        if starts_date and cur is not None and not cur["date"] and not cur["title"]:
            dm = DATE_START.match(s)
            k = i
            joined = s
            while dm is None and k < n and k - i < 2 and joined.count("(") > joined.count(")"):
                joined = joined + " " + lines[k].strip()
                k += 1
                dm = DATE_START.match(joined)
            if dm is not None:
                s, i = joined, k
            else:
                um = re.match(r"^\(([^)]*?\d{4}[a-z]?)\s+(.*)$", s)
                cur["date"], cur["title"] = (um.group(1), um.group(2)) if um else ("", s)
                continue
            cur["date"] = dm.group(0).strip()[1:-1]
            cur["title"] = s[dm.end():].strip()
            continue
        run = RUN_IN_DATE.match(s)
        first = s.split(" ")[0]
        is_desig = (nxt.startswith("(") and not starts_date and len(s) <= 40) or \
                   (any(first == p or first.startswith(p + "/") or first.startswith(p + "-") or s.startswith(p + " ")
                        for p in _prefixes(acr)) and len(s) <= 45 and not (cur and cur["title"].endswith((" of", " and", " for", " the", ",", "-", "–"))))
        if run and not starts_date and len(run.group(1)) <= 45 and any(run.group(1).startswith(p) for p in _prefixes(acr)):
            cur = {"id": _norm_id(run.group(1)), "org": acr, "date": run.group(2)[1:-1], "title": run.group(3).strip()}
            refs.append(cur)
            continue
        if not is_desig and cur is not None and cur["title"] and len(s) <= 40 and _looks_like_designation(s):
            is_desig = True
        if is_desig:
            cur = {"id": _norm_id(s), "org": acr, "date": "", "title": ""}
            refs.append(cur)
            continue
        if cur is not None:
            cur["title"] = (cur["title"] + " " + s).strip() if cur["title"] else s
    kept = []
    for r in refs:
        ok = r["id"][:1].isupper() or r["id"][:1].isdigit()
        ok = ok and (any(r["id"].startswith(p) for p in _prefixes(r["org"])) or _looks_like_designation(r["id"])
                     or (r["date"] and len(r["id"]) <= 30 and not re.search(r"\b(?:of|and|for|the|with)\b", r["id"])))
        if not ok and kept and kept[-1]["org"] == r["org"]:
            # a wrapped title line read as a designation: give it back to the entry before
            tail = " ".join(x for x in (r["id"], f"({r['date']})" if r["date"] else "", r["title"]) if x)
            kept[-1]["title"] = (kept[-1]["title"] + " " + tail).strip()
            continue
        kept.append(r)
    refs = kept
    for r in refs:
        r["title"] = re.sub(r"\s+", " ", r["title"]).replace(" -- ", " - ").strip()
        r["title"] = re.sub(r"(\w)- (\w)", r"\1-\2", r["title"])
    return orgs, refs


def _looks_like_designation(s):
    """'29 CFR 1910.94', '40 USC 3141', 'MIL-DTL-5541', 'EM 385-1-1': an undated designation that follows a finished title."""
    if re.match(r"^\d+ (?:CFR|USC|FR)\b", s):
        return True
    first = s.split(" ")[0]
    return bool(re.search(r"[A-Z]", first)) and first.upper() == first and len(first) <= 12 and bool(re.search(r"\d", s)) \
        and not first.isalpha() or bool(re.match(r"^[A-Z]{2,8}[ -][A-Z]*\d", s))


def _norm_id(s):
    return re.sub(r"\s+", " ", s.strip().strip("[]")).strip()


# ------------------------------------------------------------------ the full data set
def split_sections(pages):
    """Groups pages by the 'SECTION nn nn nn  Page n' footer. Returns [(number, first_pdf_page, last_pdf_page, text)]."""
    secs = []
    for idx, t in enumerate(pages):
        m = None
        for m in FOOTER.finditer(t):
            pass
        if not m:
            h = HEAD.search(t)
            if h and not (secs and secs[-1][0] == h.group("num").strip()):
                secs.append([h.group("num").strip(), idx + 1, idx + 1, [re.sub(r"^\s*UFGS\s*\n", "", t, count=1)]])
            elif secs and idx + 1 > 18:
                secs[-1][2] = idx + 1
                secs[-1][3].append(re.sub(r"^\s*UFGS\s*\n", "", t, count=1))
            continue
        num = m.group(1)
        body = t[:m.start()]
        body = re.sub(r"^\s*UFGS\s*\n", "", body, count=1)
        if secs and secs[-1][0] == num:
            secs[-1][2] = idx + 1
            secs[-1][3].append(body)
        else:
            secs.append([num, idx + 1, idx + 1, [body]])
    return [(n, a, b, "\n".join(parts)) for n, a, b, parts in secs]


HEAD = re.compile(r"(?:UFGS-+)?(?P<num>\d{2} [\d .]+?)\s*\((?P<ed>[A-Za-z]+ \d{4})\)\s*\n(?:Change (?P<chg>\d+) - (?P<chgd>\d{2}/\d{2})\s*\n)?"
                  r"(?:-{5,}\s*\n)?Preparing Activity:\s*(?P<pa>[A-Z]+)\s*\n(?P<rest>(?:.*\n){0,8}?)UNIFIED FACILITIES GUIDE SPECIFICATIONS?")


def strip_notes(text):
    """Removes the specifier NOTE boxes and the header block (both are fenced by lines of asterisks)."""
    parts = STARS.split(text)
    out = [parts[0]]
    for seg in parts[1:]:
        if not seg.lstrip(" \t\n]").startswith(("NOTE", "USACE / NAVFAC")):
            out.append(seg)
            continue
        # a note box whose closing line of asterisks is missing: resume at the next heading or submittal list
        lines = seg.split("\n")
        for k, ln in enumerate(lines):
            if k and (ARTICLE_LINE.match(ln) or PART_LINE.match(ln) or SD_LINE.match(ln) or ln.startswith("Government approval is required")):
                out.append("\n".join(lines[k:]))
                break
    return "\n".join(out)


def parse_outline(text):
    i = text.find("SECTION TABLE OF CONTENTS")
    j = text.find("-- End of Section Table of Contents --")
    if i < 0 or j < 0:
        return [], ""
    toc = text[i:j]
    out = []
    for ln in clean_lines(toc):
        m = PART_LINE.match(ln) or ARTICLE_LINE.match(ln)
        if m:
            out.append([m.group(1) if not m.re is PART_LINE else "PART " + m.group(1), m.group(2).strip()])
        elif out and ln.strip() and not ln.strip().startswith(("SECTION", "DIVISION")) and ln.startswith("  "):
            out[-1][1] += " " + ln.strip()
        elif out and ln.strip() and re.match(r"^[a-z(]", ln.strip()):
            out[-1][1] += " " + ln.strip()
    return out, text[j + len("-- End of Section Table of Contents --"):]


def articles(body):
    """Splits a section body (notes removed) into [{num, title, part, text}]."""
    arts, cur, part = [], None, "0"
    for ln in clean_lines(body):
        pm = PART_LINE.match(ln)
        if pm:
            part = pm.group(1)
            cur = None
            continue
        am = ARTICLE_LINE.match(ln)
        if am and am.group(2)[:1].isupper() and len(am.group(2)) < 120:
            cur = {"num": am.group(1), "title": am.group(2).strip(), "part": part, "lines": []}
            arts.append(cur)
            continue
        if cur is not None:
            cur["lines"].append(ln)
    for a in arts:
        a["text"] = tidy("\n".join(a.pop("lines")))
    return arts


def tidy(t):
    t = re.sub(r"(?m)^\s*-- End of Section --\s*$", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{2,}", "\n", t)
    return t.strip()


def parse_section(num, p0, p1, text, divs):
    rec = {"number": num, "pages": [p0, p1]}
    h = HEAD.search(text)
    if h:
        rec["edition"] = h.group("ed")
        rec["change"] = int(h.group("chg") or 0)
        rec["change_date"] = h.group("chgd") or ""
        rec["preparing_activity"] = h.group("pa")
        rest = h.group("rest")
        rec["status"] = "new" if re.search(r"(?m)^New\s*$", rest) else (
            "superseding without revision" if "without Revision" in rest else ("superseding" if "Superseding" in rest else ""))
        rec["supersedes"] = [f"{a.strip()} ({b})" for a, b in re.findall(r"UFGS-([\d .]+?)\s*\(([A-Za-z]+ \d{4})\)", rest)]
    outline, body = parse_outline(text)
    m = re.search(rf"(?:SECTION|DOCUMENT) {re.escape(num)}\s*\n(.+?)\n(\d{{2}}/\d{{2}}(?:[,;]\s*CHG\s*\d+:\s*\d{{2}}/\d{{2}})?)\s*\n", text, re.S)
    rec["title"] = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    rec["date"] = m.group(2) if m else ""
    rec["division"] = num[:2]
    rec["division_title"] = divs.get(num[:2], "")
    rec["outline"] = outline
    clean = strip_notes(body if body else text)
    arts = articles(clean)
    rec["notes"] = len(STARS.findall(body)) // 2
    refs_art = next((a for a in arts if a["title"].upper().startswith("REFERENCES")), None)
    rec["references"] = []
    if refs_art:
        _, refs = parse_reference_list(refs_art["text"].split("\n"))
        rec["references"] = [{"id": r["id"], "org": r["org"], "date": r["date"]} for r in refs]
    subs = []
    for a in arts:
        if a["title"].upper().startswith("SUBMITTALS") and "SD-" in a["text"]:
            subs += parse_submittals(a["text"])
    rec["submittals"] = subs
    rec["words"] = len(clean.split())
    return rec, arts


def build(args):
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(os.path.join(OUT, "text"), exist_ok=True)
    toc_new, divs = parse_toc(pages_of(args.toc))
    toc_old = parse_toc(pages_of(args.toc_prev))[0] if args.toc_prev else []
    pages = pages_of(args.ufgs)
    secs = split_sections(pages)
    tocmap = {r["number"]: r for r in toc_new}
    records, texts = [], {}
    for num, p0, p1, text in secs:
        if num not in tocmap and not HEAD.search(text):
            continue
        rec, arts = parse_section(num, p0, p1, text, divs)
        t = tocmap.get(num)
        if t:
            rec["title"] = t["title"] or rec["title"]
            rec["date"] = _ed(t)
        records.append(rec)
        if num[:2] in TEXT_DIVISIONS:
            texts.setdefault(num[:2], {})[num] = [{"num": a["num"], "title": a["title"], "part": a["part"], "text": a["text"]}
                                                  for a in arts if a["text"]]
    found = {r["number"] for r in records}
    missing = [r for r in toc_new if r["number"] not in found]
    umrl_orgs, umrl = parse_reference_list([l for t in pages_of(args.umrl)[2:] for l in clean_lines(t)])
    edition = "November 2026"
    meta = {"edition": edition, "umrl_edition": "October 2026", "previous_edition": "August 2026" if toc_old else "",
            "source": "UFGS - Data Set including Table of Contents, " + edition + " (USACE / NAVFAC / AFCEC)",
            "pages": len(pages), "sections": len(records), "toc_sections": len(toc_new), "not_found_in_data_set": missing,
            "divisions": divs, "text_divisions": list(TEXT_DIVISIONS),
            "license": "U.S. government work: Unified Facilities Guide Specifications, approved for public release"}
    with open(os.path.join(OUT, "sections.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "sections": records}, f, separators=(",", ":"))
    with open(os.path.join(OUT, "umrl.json"), "w", encoding="utf-8") as f:
        json.dump({"edition": "October 2026", "license": "U.S. government work: Unified Master Reference List",
                   "orgs": umrl_orgs, "refs": umrl}, f, separators=(",", ":"))
    with open(os.path.join(OUT, "changes.json"), "w", encoding="utf-8") as f:
        json.dump({"from": "August 2026", "to": edition, **toc_changes(toc_new, toc_old)} if toc_old else {}, f, indent=0)
    for div, d in texts.items():
        with gzip.open(os.path.join(OUT, "text", f"{div}.json.gz"), "wt", encoding="utf-8", compresslevel=9) as f:
            json.dump(d, f, separators=(",", ":"))
    return meta, records, umrl


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ufgs", required=True)
    ap.add_argument("--toc", required=True)
    ap.add_argument("--toc-prev")
    ap.add_argument("--umrl", required=True)
    a = ap.parse_args()
    meta, recs, umrl = build(a)
    print(f"{meta['sections']} sections ({meta['toc_sections']} in the TOC), {sum(len(r['submittals']) for r in recs)} submittal items, "
          f"{sum(len(r['references']) for r in recs)} section references, {len(umrl)} UMRL publications")
    if meta["not_found_in_data_set"]:
        print("in TOC but not found:", [r["number"] for r in meta["not_found_in_data_set"]][:20])
