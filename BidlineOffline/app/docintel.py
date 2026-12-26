"""Document intelligence for a construction document set.

Per page (during the read, docintel.page_meta): the text (from the PDF, or OCR for scans), document type, discipline, sheet
number and title, revision from the title block.  Across the set (docintel.analyze): the document register and page index,
sheet and detail references and whether each one resolves, specification sections with their requirements, revision
history by sheet, addendum comparisons (text, numbers and changed areas of the drawing), and conflicts between documents.
Everything here is rule-based and runs offline; the local AI (Ollama) only adds plain-language interpretations on request.
"""
import datetime as dt
import difflib
import glob
import os
import re
from collections import defaultdict

import biditems
import geometry
import pagesort
import store
import ufgs

# ---------------------------------------------------------------- page text and OCR
def text_path(pid, sid):
    return store.project_path(pid, "sheets", f"{sid}.txt")

def page_text(pid, sid):
    try:
        with open(text_path(pid, sid), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""

def save_text(pid, sid, text):
    with open(text_path(pid, sid), "w", encoding="utf-8") as f:
        f.write(text or "")

def tessdata():
    """Folder holding eng.traineddata: Bidline's own copy, then TESSDATA_PREFIX, then a Tesseract install."""
    cands = [os.path.join(store.DATA_DIR, "tessdata"), os.environ.get("TESSDATA_PREFIX") or ""]
    cands += [r"C:\Program Files\Tesseract-OCR\tessdata", r"C:\Program Files (x86)\Tesseract-OCR\tessdata"]
    cands += glob.glob("/usr/share/tesseract-ocr/*/tessdata") + ["/usr/share/tessdata", "/usr/local/share/tessdata"]
    for c in cands:
        if c and os.path.exists(os.path.join(c, "eng.traineddata")):
            return c
    return None

def ocr_page(page, dpi=300):
    """OCR a scanned page with the Tesseract engine built into PyMuPDF. Returns (textpage, text) or (None, '')."""
    td = tessdata()
    if not td:
        return None, ""
    try:
        tp = page.get_textpage_ocr(dpi=dpi, full=True, tessdata=td)
        return tp, page.get_text(textpage=tp)
    except Exception:
        return None, ""

def ocr_status():
    td = tessdata()
    return {"ok": bool(td), "tessdata": td or "", "engine": "Tesseract (built into PyMuPDF)"}

# ---------------------------------------------------------------- per-page classification
DISCIPLINES = [("FP", "Fire protection"), ("GT", "Geotechnical"), ("SV", "Survey"), ("CS", "Civil"), ("CG", "Civil"), ("CU", "Civil"),
               ("LS", "Landscape"), ("AD", "Architectural"), ("ID", "Interiors"), ("G", "General"), ("C", "Civil"), ("L", "Landscape"),
               ("S", "Structural"), ("A", "Architectural"), ("I", "Interiors"), ("M", "Mechanical"), ("P", "Plumbing"), ("E", "Electrical"),
               ("T", "Telecom"), ("V", "Survey"), ("D", "Demolition"), ("F", "Fire protection")]
DISC_WORDS = [("Geotechnical", r"\bGEOTECHNICAL|BORING LOG|SUBSURFACE"), ("Survey", r"\bSURVEY|TOPOGRAPHIC"), ("Structural", r"\bSTRUCTURAL|REINFORC|FOOTING"),
              ("Civil", r"\bGRADING|DRAINAGE|UTILITY|SITE PLAN|RETAINING WALL|EROSION"), ("Landscape", r"\bLANDSCAP|PLANTING"),
              ("Architectural", r"\bFLOOR PLAN|ELEVATIONS?\b|REFLECTED CEILING"), ("Mechanical", r"\b(?:HVAC|MECHANICAL(?!\s+JOINT)|DUCT(?!ILE))"),
              ("Plumbing", r"\bPLUMBING|SANITARY"), ("Electrical", r"\bELECTRICAL|LIGHTING|POWER PLAN")]

# a design firm's own name or a license line says who drew the sheet, not what is on it
FIRM_LINE = re.compile(r"\b(?:P\.?\s?C\.?|P\.?\s?L\.?\s?L\.?\s?C\.?|L\.?\s?L\.?\s?C\.?|L\.?\s?L\.?\s?P\.?|INC\.?|CORP\.?|LTD\.?)\s*$"
                       r"|\b(?:ENGINEER(?:S|ING)?|ARCHITECTS?|PLANNERS?)\s*(?:,|&|AND|\+)\s*(?:LAND\s+)?SURVEY(?:ORS?|ING)\b"
                       r"|\bSURVEYORS?\b", re.I)

# sheet numbers: discipline letters, optional separator, number (S-501, C5.1, A101, G-001, L-101A)
SHEET_PAT = r"(?:FP|FA|FX|FD|GT|SV|CS|CG|CU|LS|AD|ID|G|C|L|S|A|I|M|P|E|T|V|D)[-.]?\d{1,3}(?:\.\d{1,2})?[A-Z]?"
SHEET_FULL = re.compile(rf"^(?:\d{{1,2}}-(?=[A-Z]{{1,2}}-?\d{{3}}))?{SHEET_PAT}$")     # 1-FP-101: a building or volume number may lead

def norm_sheet(x):
    return re.sub(r"[\s.\-]", "", (x or "").upper())

_DISC = None


def _disciplines():
    """The designators from the knowledge library's drawing conventions (the same list, kept there so every model reads one
    set); this module's own list when the library is missing or lists other prefixes than SHEET_PAT reads."""
    global _DISC
    if _DISC is None:
        try:
            import knowledge
            lib = knowledge.disciplines()
        except Exception:   # noqa: BLE001
            lib = None
        _DISC = lib if lib and {p for p, _ in lib} == {p for p, _ in DISCIPLINES} else DISCIPLINES
    return _DISC


def discipline(sheet_no, title, text):
    sn = re.sub(r"^\d{1,2}-(?=[A-Z])", "", (sheet_no or "").upper())
    if re.match(r"F[ADPX]?[-.]?\d", sn) and (re.search(r"FIRE|SPRINKLER|ALARM", title.upper()) or re.search(r"FIRE (?:PROTECTION|SPRINKLER|ALARM)|SPRINKLER", text.upper())):
        return "Fire protection"                # F alone is as often a fixture or furniture plan
    for pre, name in _disciplines():
        if re.match(rf"^{pre}[-.]?\d", sn):
            return name
    demo = re.match(r"([AEMPS])D[-.]?\d", sn)       # ED1.1: the electrical demolition sheets
    if demo:
        return {"A": "Architectural", "E": "Electrical", "M": "Mechanical", "P": "Plumbing", "S": "Structural"}[demo.group(1)]
    body = "\n".join(ln for ln in text[:3000].split("\n") if not FIRM_LINE.search(ln))
    hay = f"{title} {body}".upper()
    for name, rx in DISC_WORDS:
        if re.search(rx, hay):
            return name
    # A plan whose lettering is drawn as lines leaves little text: ground elevations along a profile, or the call-before-you-dig mark
    if len(re.findall(r"(?m)^\s*\d{2,4}\.\d{1,2}\s*$", text)) >= 20 or re.search(r"SAFE DIGGING|CALL BEFORE YOU DIG", text.upper()):
        return "Civil"
    return ""

SECTION_HEAD = pagesort.SIX       # six-digit headings; pagesort.section_heads also reads the older five-digit ones

def doc_type(s, text):
    t = text[:4000].upper()
    if s.get("is_report"):
        return "report"
    if re.search(r"\bADDENDUM\s+(?:NO\.?|NUMBER|#)\s*\d", t[:1500]) and s["kind"] != "drawing":
        return "addendum"
    if pagesort.section_heads(text) and re.search(r"\bPART\s+[123]\b|END OF SECTION", text.upper()):
        return "spec"
    if s["kind"] == "drawing":
        return "drawing"
    if re.search(r"GEOTECHNICAL|SUBSURFACE (?:EXPLORATION|INVESTIGATION)|BORING LOG", t):
        return "report"
    if re.search(r"\bBID FORM|PROPOSAL FORM|INSTRUCTIONS TO BIDDERS|INVITATION TO BID", t):
        return "bid document"
    return "document"

def _spans(page, textpage=None):
    out = []
    try:
        d = page.get_text("dict", textpage=textpage) if textpage else page.get_text("dict")
    except Exception:
        return out
    for b in d.get("blocks", []):
        for l in b.get("lines", []):
            for sp in l.get("spans", []):
                t = sp["text"].strip()
                if t:
                    out.append((sp["size"], sp["bbox"], t))
    return out

def sheet_no_from(spans):
    best = (0, "")
    for size, _bb, t in spans:
        if SHEET_FULL.match(t.upper()) and re.search(r"\d", t) and size > best[0]:
            best = (size, t.upper())
    return best[1]

DATE_RX = r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"

def _date(s):
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%m.%d.%Y", "%m-%d-%y"):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return ""

def title_block(spans, W, H, sheet_no):
    """Sheet title from the title block: the text under a SHEET/DRAWING TITLE label, else the largest text in the
    lower-right corner that is not the sheet number."""
    lab = [(bb, size) for size, bb, t in spans if re.fullmatch(r"(SHEET|DRAWING|DWG\.?)\s+TITLE:?|TITLE:?", t.upper())]
    if lab:
        (x0, y0, x1, y1), _ = lab[0]
        below = sorted([(bb[1], t, size) for size, bb, t in spans if bb[1] > y1 - 1 and bb[1] < y1 + 90 and abs(bb[0] - x0) < 60
                        and not re.search(r"SHEET\s+(NUMBER|NO)|^SHEET \d+ OF", t.upper()) and t.upper() != sheet_no])
        lines = []
        for y, t, size in below:
            if re.search(r"(SHEET|DRAWING|DWG\.?)\s+(NUMBER|NO\b|ID\b)", t.upper()):
                break
            lines.append(t)
        while lines and re.fullmatch(r"(?:SHEET|DRAWING|DWG\.?)\s*(?:ID|NO\.?|NUMBER|#):?", lines[-1].upper()):
            lines.pop()                         # the label of the next box
        if lines:
            found = " ".join(lines[:3])[:90]
            return named_title(spans, W, H, found) if CONTACT.search(found) and not DRAWING_NAME.search(found) else found
    corner = [(size, bb, t) for size, bb, t in spans if bb[0] > 0.70 * W and bb[1] > 0.55 * H and t.upper() != sheet_no
              and not SHEET_FULL.match(t.upper()) and not re.search(r"^SHEET \d+ OF|^SCALE|^\d|^DATE|^NO\.?$|PROJECT|DRAWN|CHECKED", t.upper())]
    if not corner:
        return ""
    top = max(c[0] for c in corner)
    big = sorted([c for c in corner if c[0] >= top - 0.5], key=lambda c: (c[1][1], c[1][0]))
    found = " ".join(c[2] for c in big[:3])[:90] if top >= 9 else ""
    return found if DRAWING_NAME.search(found) and not CONTACT.search(found) else named_title(spans, W, H, found)


DRAWING_NAME = re.compile(r"\b(?:PLANS?|ELEVATIONS?|DETAILS?|SCHEDULES?|SECTIONS?|NOTES|COVER|INDEX|LEGEND|DIAGRAMS?|PROFILES?|LAYOUT|SURVEY|CALCULATIONS?|(?:BASEMENT|FIRST|SECOND|THIRD|FOURTH|ATTIC|GROUND|MAIN|UPPER|LOWER)(?:\s+(?:FLOOR|LEVEL))?)\b", re.I)
CONTACT = re.compile(r"@|WWW\.|\.COM\b|\(?\b\d{3}\)?[-. ]\s?\d{3}[-. ]\d{4}\b|\b(?:LLC|LLP|INC|P\.?C)\b\.?|ARCHITECTS?\b|\bSUITE\b|\b\d+\s+(?:[\w.]+\s+){1,3}(?:STREET|AVENUE)\b|\b[A-Z]{2}\s+\d{5}\b", re.I)


def named_title(spans, W, H, found):
    """The title when the largest lettering in the corner is a name, a phone number or a north arrow: the largest line in the
    title block that names a drawing. Titles run up the side of the sheet too. Without one, what was found stands unless it is an address."""
    can = []
    for size, bb, t in spans:
        up = bb[3] - bb[1] > 1.5 * (bb[2] - bb[0])
        there = bb[0] > 0.85 * W and up or not up and (bb[0] + bb[2]) / 2 > 0.70 * W and bb[1] > (0.55 if bb[0] > 0.85 * W else 0.85) * H
        if there and size >= 6 and len(t) <= 80 and DRAWING_NAME.search(t) and not CONTACT.search(t) and not re.match(r"\W*(?:SEE|REFER|\d+\.)", t, re.I) and len(t.split()) <= 10 \
                and not re.search(r"LEGEND", t, re.I) and not re.fullmatch(r"\W*(?:PLAN|ELEVATION|SECTION|DETAIL|SCHEDULE|NOTES|BASEMENT|ATTIC|MAIN|UPPER|LOWER|GROUND|FIRST|SECOND|THIRD|FOURTH)\W*", t, re.I):
            can.append((size, t.strip(), bb))
    if can:
        size, t, bb = max(can, key=lambda c: c[0])
        if bb[3] - bb[1] <= 1.5 * (bb[2] - bb[0]):          # a title on two lines
            tall, mid = bb[3] - bb[1], (bb[0] + bb[2]) / 2
            more = [q for s2, b2, q in spans if abs(s2 - size) < 0.3 and 0.4 * tall < b2[1] - bb[1] < 1.8 * tall and (abs((b2[0] + b2[2]) / 2 - mid) < tall or abs(b2[0] - bb[0]) < 3)
                    and re.search(r"[A-Za-z]{3}", q) and not CONTACT.search(q) and not re.match(r"SCALE|DATE", q, re.I)]
            t = " ".join([t, *more[:1]])
        return t[:90]
    return "" if CONTACT.search(found) or len(re.sub(r"[^A-Za-z]", "", found)) < 3 else found

def revision_block(text):
    """Latest row of the title-block revision table: (rev, date, description)."""
    rows = re.findall(rf"(?m)^\s*([0-9]{{1,2}}|[A-Z])\s*\n\s*({DATE_RX})\s*\n\s*([^\n]{{3,70}})", text)
    rows += re.findall(rf"(?m)^\s*(?:REV\.?|REVISION)\s*([0-9]{{1,2}}|[A-Z])\b[ \t]*[-:]?[ \t]*({DATE_RX})[ \t]*([^\n]{{0,60}})", text)
    best = None
    for rev, d, desc in rows:
        iso = _date(d)
        if not iso:
            continue
        key = (iso, rev)
        if best is None or key > best[0]:
            best = (key, rev, iso, desc.strip())
    if not best:
        return "", "", ""
    return best[1], best[2], best[3]

def text_title(s, text):
    """The title of a page that is not a drawing: its section heading, else its first line of words."""
    if s["doc_type"] == "spec":
        h = next(iter(pagesort.section_heads(text)), None)
        if h:
            t = h.title.strip(" -–—:")
            if not t:
                t = next((l.strip() for l in text[h.end():].splitlines() if l.strip()), "")
                t = "" if re.match(r"PART\s+\d", t, re.I) else t
            return f"Section {h.number} {'' if re.fullmatch(r'Page +[0-9]+', t, re.I) else t.title()}".strip()[:120]
    if s["kind"] == "drawing":
        return ""
    return next((l.strip() for l in text.splitlines() if len(l.strip()) > 6), "")[:90]


def settle_pages(pid, sheets):
    """Read every file in order once its pages are known one by one: most pages of a specification have no heading."""
    texts = {s["id"]: page_text(pid, s["id"]) for s in sheets}
    changed = pagesort.settle(sheets, lambda s: texts[s["id"]])
    for s in changed:
        if s["kind"] == "drawing":
            continue
        s["title"] = text_title(s, texts[s["id"]])
        if s["doc_type"] in ("spec", "bid document"):
            s["is_report"] = False         # it names borings or groundwater, but it is not the soil report
        s["discipline"] = {"spec": "Specifications", "report": "Geotechnical", "addendum": "Addenda"}.get(s["doc_type"], "")
    return changed


def page_meta(page, s, text, textpage=None):
    """Fill the page's register fields: sheet number, title, discipline, document type, revision."""
    spans = _spans(page, textpage)
    W, H = page.rect.width, page.rect.height
    if s["kind"] == "drawing" and not s.get("sheet_no"):
        s["sheet_no"] = sheet_no_from(spans)
    s["title"] = s.get("title") or (title_block(spans, W, H, s.get("sheet_no", "")) if s["kind"] == "drawing" else "")
    s["doc_type"] = doc_type(s, text)
    if not s["title"]:
        s["title"] = text_title(s, text)
    s["discipline"] = discipline(s.get("sheet_no"), s.get("title", ""), text) if s["doc_type"] in ("drawing",) else \
        {"spec": "Specifications", "report": "Geotechnical", "addendum": "Addenda"}.get(s["doc_type"], "")
    s["rev"], s["rev_date"], s["rev_desc"] = revision_block(text) if s["kind"] == "drawing" else ("", "", "")
    s["words"] = len(text.split())
    return s

# ---------------------------------------------------------------- document sets (bid set, addenda, revisions)
def set_seq(label):
    """Bid set 0, Addendum n / Revision n / Bulletin n = n (in upload order within a label)."""
    m = re.search(r"(\d+)", label or "")
    if re.search(r"addend|revis|bulletin|rev\b|asi|sketch", label or "", re.I):
        return int(m.group(1)) if m else 1
    return 0

def guess_set(name):
    m = re.search(r"(?:addendum|addenda|add)[\s_\-#.]*(?:no\.?\s*)?(\d{1,2})", name, re.I)
    if m:
        return f"Addendum {int(m.group(1))}"
    m = re.search(r"(?:rev(?:ision)?|bulletin)[\s_\-#.]*(\d{1,2})", name, re.I)
    if m:
        return f"Revision {int(m.group(1))}"
    return "Bid set"

# ---------------------------------------------------------------- references
REF_RXS = [
    ("detail", re.compile(rf"\b(DETAIL|DET\.?|SECTION|SECT\.?|ELEVATION|ELEV\.?|PROFILE|TYPICAL SECTION)\s+([A-Z]?\d{{1,2}}[A-Z]?|[A-Z])\s*(?:,|/|ON|OF)\s*(?:SHEET|SHT\.?|DWG\.?)?\s*({SHEET_PAT})\b")),
    ("detail", re.compile(rf"(?<![\w/.-])(\d{{1,2}}|[A-Z])\s*/\s*({SHEET_PAT})\b")),
    ("sheet", re.compile(rf"\b(?:SEE|REFER TO|REF\.?|PER|ON)\s+(?:SHEETS?|SHTS?\.?|DWGS?\.?|DRAWINGS?)\s+({SHEET_PAT}(?:\s*(?:,|AND|&|THRU|THROUGH|TO)\s*{SHEET_PAT})*)")),
    ("sheet", re.compile(rf"\(\s*(?:SEE\s+)?({SHEET_PAT})\s*\)")),
    ("sheet", re.compile(rf"\bSEE\s+({SHEET_PAT})\b")),
    ("spec", re.compile(r"\b(?:SECTION|SPEC(?:IFICATION)?\.?\s+SECTION)\s+(\d{2})\s?(\d{2})\s?(\d{2})\b")),
]
STACKED = re.compile(rf"(?m)^\s*(\d{{1,2}}|[A-Z])\s*\n\s*({SHEET_PAT})\s*$")

def find_refs(text, own_sheet):
    """Sheet, detail and spec-section references written on a page."""
    out, seen = [], set()
    up = text.upper()
    legend = re.search(r"WHERE DRAWN|DETAIL NUMBER|SECTION OR DETAIL|SYMBOL LEGEND", up)
    def add(kind, detail, target, ctx):
        key = (kind, detail, norm_sheet(target))
        if key in seen or (kind != "spec" and norm_sheet(target) == norm_sheet(own_sheet) and not detail):
            return
        seen.add(key)
        out.append({"kind": kind, "detail": detail, "target": target, "text": re.sub(r"\s+", " ", ctx).strip()[:140]})
    for kind, rx in REF_RXS:
        for m in rx.finditer(up):
            ctx = up[max(0, m.start() - 60): m.end() + 40]
            if kind == "spec":
                add("spec", "", f"{m.group(1)} {m.group(2)} {m.group(3)}", ctx)
            elif kind == "sheet":
                explicit = re.search(r"SHEETS?|SHTS?\.?|DWGS?\.?|DRAWINGS?", m.group(0))
                for t in re.findall(SHEET_PAT, m.group(1)):
                    if explicit or len(re.findall(r"\d", t)) >= 2:
                        add("sheet", "", t, ctx)
            elif len(m.groups()) == 3:
                add("detail", m.group(2), m.group(3), ctx)
            else:
                add("detail", m.group(1), m.group(2), ctx)
    for m in STACKED.finditer(up):
        ctx = up[max(0, m.start() - 40): m.end() + 60]
        if legend and abs(legend.start() - m.start()) < 200:
            continue
        add("detail", m.group(1), m.group(2), ctx)
    return out

def _detail_on(text, detail):
    up = text.upper()
    d = re.escape(detail)
    return bool(re.search(rf"(?:DETAIL|SECTION|SECT\.?|ELEVATION)\s+{d}\b|^\s*{d}\s*$", up, re.M))

# ---------------------------------------------------------------- specifications
ARTICLE = re.compile(r"(?m)^\s*([123]\.\d{1,2})\s+([A-Z][A-Z0-9 ,&/()\-]{2,60})\s*$")
STD_RX = re.compile(r"\b(ASTM\s+[A-F]\s?\d{1,4}(?:/[A-Z]?\d{1,4}M?)?|ACI\s+\d{3}(?:\.\d)?R?|AASHTO\s+[MT]\s?\d{1,3}|AWS\s+D\d\.\d|"
                    r"AWWA\s+C\d{3}|CRSI|NCMA|OSHA\s*(?:29\s*CFR\s*)?1926(?:\.\d+)?|PCI\s+MNL\s*\d+)", re.I)
REQ_VERB = re.compile(r"\b(shall|must|provide|furnish|submit|install|comply|conform|do not|will not be permitted|is required|are required)\b", re.I)

def _sentences(text):
    t = re.sub(r"[ \t]+", " ", text)
    t = re.sub(r"(?<![.:;])\n(?![A-Z0-9]\.|\s*[A-Z]\.\s|\s*\d+\.\s|\s*[123]\.\d)", " ", t)
    parts = re.split(r"(?<=[.;:])\s+(?=[A-Z0-9])|\n+", t)
    return [p.strip() for p in parts if len(p.strip()) > 12]

def _req_kind(article, part, sent):
    a = (article or "").upper()
    s = sent.lower()
    if "SUBMITTAL" in a or re.search(r"\bsubmit", s):
        return "submittal"
    if re.search(r"QUALITY|QUALIF|TESTING|INSPECTION|FIELD QUALITY", a) or re.search(r"\btest|inspect", s):
        return "testing"
    if re.search(r"WARRANT", a):
        return "warranty"
    if part == "2":
        return "product"
    if part == "3":
        return "execution"
    return "general"

def parse_specs(pages):
    """pages: [(sid, text)] of specification pages in book order. Returns the sections with their requirements."""
    secs, cur = [], None
    for sid, text in pages:
        pos = 0
        heads = pagesort.section_heads(text)
        chunks = []
        if not heads:
            chunks.append((None, text))
        else:
            lead = text[:heads[0].start()]
            if len(lead.split()) > 25:                 # less than that is the new page's own running head
                chunks.append((None, lead))
            for i, h in enumerate(heads):
                end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
                chunks.append((h, text[h.start():end]))
        for h, chunk in chunks:
            if h:
                num = h.number
                title = h.title.strip(" -–—:")
                if re.fullmatch(r"Page\s+\d+", title, re.I):     # a UFGS-style page footer, not the section's title
                    title = ""
                if not title:
                    nxt = chunk[h.end() - h.start():].strip().splitlines()
                    title = nxt[0].strip() if nxt else ""
                if cur and cur["section"] == num:
                    cur["text"] += "\n" + chunk
                    cur["pages"].append(sid) if sid not in cur["pages"] else None
                    continue
                csi = pagesort.modern_number(num, title)      # an old five-digit number's place in today's divisions
                cur = {"section": num, "csi": csi, "title": title.title()[:80], "division": csi[:2], "pages": [sid], "text": chunk}
                secs.append(cur)
            elif cur:
                cur["text"] += "\n" + chunk
                if sid not in cur["pages"]:
                    cur["pages"].append(sid)
            pos += len(chunk)
    for sec in secs:
        text = sec.pop("text")
        sec["text_len"] = len(text)
        part, article = "1", ""
        reqs, subs = [], []
        lines = text.splitlines()
        body = []
        for ln in lines:
            pm = re.match(r"\s*PART\s+([123])\b", ln, re.I)
            am = ARTICLE.match(ln)
            if pm:
                body.append(("PART", pm.group(1)))
                continue
            if am:
                body.append(("ART", am.group(2).strip()))
                continue
            body.append(("TXT", ln))
        buf = []
        def flush():
            if not buf:
                return
            for sent in _sentences("\n".join(buf)):
                if REQ_VERB.search(sent) or STD_RX.search(sent) or re.search(r"\d\s*(psi|percent|%)", sent, re.I):
                    k = _req_kind(article, part, sent)
                    reqs.append({"kind": k, "part": part, "article": article.title(), "text": sent[:300]})
                    if k == "submittal" or "SUBMITTAL" in article.upper():
                        subs.append(re.sub(r"^[A-Z0-9]\.\s*", "", sent)[:160])
            buf.clear()
        for kind, val in body:
            if kind == "TXT":
                buf.append(val)
            else:
                flush()
                if kind == "PART":
                    part, article = val, ""
                else:
                    article = val
        flush()
        sec["requirements"] = reqs[:120]
        sec["submittals"] = list(dict.fromkeys(subs))[:30]
        sec["standards"] = sorted({re.sub(r"\s+", " ", m.group(0).upper()) for m in STD_RX.finditer(text)})
        sec["related"] = sorted({f"{a} {b} {c}" for a, b, c in re.findall(r"\bSECTION\s+(\d{2})\s?(\d{2})\s?(\d{2})\b", text.upper())} - {sec["section"][:8]})
        sec["facts"] = facts(text, f"Spec {sec['section']}", "spec", hint=sec["title"])
        sec["counts"] = {k: sum(1 for r in reqs if r["kind"] == k) for k in ("product", "execution", "submittal", "testing", "general", "warranty")}
        try:
            ufgs.enrich_spec(sec, text)      # UFGS match, SD submittal list, UMRL standards and reference dates
        except Exception as e:              # the library is an aid: a failure here must not stop the read
            sec["ufgs_error"] = str(e)[:200]
    return secs

# ---------------------------------------------------------------- facts used to find conflicts
def _cls_concrete(ctx):
    c = ctx.upper()
    if re.search(r"LEAN|FLOWABLE|CLSM|MUD ?MAT|FILL CONCRETE", c):
        return "lean / fill concrete"
    if re.search(r"LAGGING", c):
        return "precast lagging"
    if re.search(r"UNITS|BLOCK|WET-CAST|WET CAST", c):
        return "precast wall units"
    if re.search(r"PRECAST|PANEL", c):
        return "precast"
    if re.search(r"SHAFT|PILE|CAISSON", c):
        return "drilled shaft concrete"
    if re.search(r"SIDEWALK|CURB|PAVEMENT|FLATWORK", c):
        return "site concrete"
    return "structural concrete"

def _cls_compaction(ctx):
    c = ctx.upper()
    for key, rx in (("subgrade", r"SUBGRADE"), ("paver / pavement base", r"PAVER|PAVEMENT|BASE COURSE|AGGREGATE BASE|BEDDING"),
                    ("reinforced zone", r"REINFORCED ZONE|SELECT GRANULAR"), ("utility trench", r"TRENCH|PIPE"),
                    ("wall backfill", r"BACKFILL|STRUCTURAL FILL|WALL")):
        if re.search(rx, c):
            return key
    return "fill"

def _line_ctx(up, pos, before=1):
    a = up.rfind("\n", 0, pos)
    for _ in range(before):
        a = up.rfind("\n", 0, max(0, a))
    e = up.find("\n", pos)
    return up[max(0, a): e if e != -1 else len(up)]

def facts(text, source, origin, sid=None, hint=""):
    """Comparable values: concrete strength, reinforcing grade and coating, compaction, concrete cover."""
    up = re.sub(r"[ \t]+", " ", text.upper())
    hint = (hint or "").upper()
    out = []
    def add(topic, cls, value, m):
        out.append({"topic": topic, "cls": cls, "value": value, "source": source, "origin": origin, "sid": sid,
                    "text": re.sub(r"\s+", " ", up[max(0, m.start() - 70): m.end() + 30]).strip()[:170]})
    for m in re.finditer(r"(\d,?\d{3})\s*PSI", up):
        v = int(m.group(1).replace(",", ""))
        ctx = _line_ctx(up, m.start())
        if 2000 <= v <= 10000 and re.search(r"CONCRETE|CLASS [A-D]\b|F'C|COMPRESSIVE", ctx):
            cls = _cls_concrete(ctx)
            if cls == "structural concrete" and re.search(r"PILE|SHAFT|CAISSON", hint):
                cls = "drilled shaft concrete"
            add("concrete strength", cls, f"{v:,} psi", m)
    for m in re.finditer(r"A615[^\n]{0,25}?GRADE\s*(\d{2})|GRADE\s*(\d{2})[^\n]{0,15}?(?:REINFORC|BARS)", up):
        add("reinforcing grade", "reinforcing bars", f"Grade {m.group(1) or m.group(2)}", m)
    for m in re.finditer(r"(EPOXY[- ]COATED|GALVANIZED|UNCOATED)[^\n]{0,30}?(?:REINFORC|BARS|STEEL)|(?:REINFORC\w*|BARS)[^\n]{0,30}?(EPOXY[- ]COATED|GALVANIZED|UNCOATED)", up):
        word = (m.group(1) or m.group(2)).replace("-", " ").title()
        add("reinforcing coating", "reinforcing bars", word, m)
    for m in re.finditer(r"(\d{2})\s*(?:PERCENT|%)[^\n()]{0,60}?\(?\s*(?:ASTM\s*)?(D\s?1557|D\s?698)", up):
        ctx = up[max(0, m.start() - 120): m.start() + 20]
        std = m.group(2).replace(" ", "")
        add("compaction", _cls_compaction(ctx), f"{m.group(1)}% ({'modified' if std == 'D1557' else 'standard'} Proctor, ASTM {std})", m)
    for m in re.finditer(r"COVER\s*(\d(?:\.\d)?|\d \d/\d)\s*IN\.?\s*(?:FOR\s*)?(?:CONCRETE\s*)?CAST AGAINST (?:AND PERMANENTLY EXPOSED TO )?EARTH", up):
        add("concrete cover", "cast against earth", f"{m.group(1)} in", m)
    return out

def conflicts_from_facts(all_facts):
    """Same topic and class, different values: drawings vs specifications, and between drawings."""
    by = defaultdict(list)
    for f in all_facts:
        by[(f["topic"], f["cls"])].append(f)
    out = []
    for (topic, cls), lst in by.items():
        vals = defaultdict(list)
        for f in lst:
            vals[f["value"]].append(f)
        if len(vals) < 2:
            continue
        key_topic = cls in ("structural concrete", "reinforcing bars") or topic == "compaction"
        spec_vals = {v for v, fs in vals.items() if any(f["origin"] == "spec" for f in fs)}
        dwg_vals = {v for v, fs in vals.items() if any(f["origin"] != "spec" for f in fs)}
        if spec_vals and dwg_vals and spec_vals != dwg_vals:
            kind = "Drawings and specifications disagree"
        elif len(dwg_vals) > 1 and not spec_vals:
            kind = "Drawings disagree with each other"
        elif len(spec_vals) > 1:
            kind = "Specification sections disagree"
        else:
            continue
        ex = [{"value": v, "where": sorted({f["source"] for f in fs})[:6], "text": fs[0]["text"], "sid": fs[0]["sid"]} for v, fs in vals.items()]
        if not key_topic and "specifications" not in kind:
            continue                # e.g. different precast products on different sheets: not a conflict
        out.append({"type": "value", "severity": "high" if "specifications" in kind else "medium", "topic": f"{topic.capitalize()} ({cls})",
                    "summary": f"{kind}: {topic} for {cls} is " + " vs ".join(f"{e['value']} ({', '.join(e['where'][:3])})" for e in ex),
                    "values": ex})
    return out

# ---------------------------------------------------------------- comparing two versions of a sheet
def _lines(text):
    out = []
    for l in text.splitlines():
        l = re.sub(r"\s+", " ", l).strip()
        if l:
            out.append(l)
    return out

NUM = re.compile(r"\d+(?:[,.]\d+)*(?:'-\d+(?:\s?\d/\d)?\")?|\d+\+\d+(?:\.\d+)?")

def text_changes(old, new, limit=60):
    a, b = _lines(old), _lines(new)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        olds, news = a[i1:i2], b[j1:j2]
        if op == "replace":
            for k in range(max(len(olds), len(news))):
                o = olds[k] if k < len(olds) else ""
                n = news[k] if k < len(news) else ""
                on, nn = NUM.findall(o), NUM.findall(n)
                kind = "number changed" if o and n and on != nn and re.sub(NUM, "#", o) == re.sub(NUM, "#", n) else ("revised" if o and n else ("added" if n else "deleted"))
                out.append({"kind": kind, "old": o[:200], "new": n[:200]})
        elif op == "insert":
            out += [{"kind": "added", "old": "", "new": n[:200]} for n in news]
        else:
            out += [{"kind": "deleted", "old": o[:200], "new": ""} for o in olds]
        if len(out) >= limit:
            break
    return _pair_numbers(out)[:limit]

TB_LINE = re.compile(rf"^(?:{DATE_RX}|[0-9A-Z]|ADDENDUM\s*(?:NO\.?\s*)?\d+|ISSUED FOR .*|REV(?:ISION)?\.?\s*\d+|BULLETIN\s*\d+)$", re.I)
NUMONLY = re.compile(r"^(?:\d+(?:[,.]\d+)*|\d+\+\d+(?:\.\d+)?|\d+'-\d+(?:\s?\d/\d)?\")$")

def _pair_numbers(items):
    """Text layers often split a revised number off its label: pair a deleted value with an added one of the same form."""
    dels = [i for i, c in enumerate(items) if c["kind"] == "deleted" and NUMONLY.match(c["old"])]
    adds = [i for i, c in enumerate(items) if c["kind"] == "added" and NUMONLY.match(c["new"]) and not TB_LINE.match(c["new"])]
    used = set()
    for di in dels:
        old = items[di]["old"]
        shape = re.sub(r"\d", "9", old)
        for ai in adds:
            if ai not in used and re.sub(r"\d", "9", items[ai]["new"]) == shape:
                items[di] = {"kind": "number changed", "old": old, "new": items[ai]["new"]}
                used.add(ai)
                break
    out = [c for i, c in enumerate(items) if i not in used]
    for c in out:
        if c["kind"] == "added" and TB_LINE.match(c["new"]):
            c["kind"] = "revision block"
    return out

def image_changes(old_png, new_png, page_w, max_boxes=12):
    """Areas of the sheet that changed between two renders, in PDF points (x0, y0, x1, y1)."""
    try:
        import numpy as np
        from PIL import Image
        A = Image.open(old_png).convert("L")
        B = Image.open(new_png).convert("L")
    except Exception:
        return []
    if A.size != B.size:
        B = B.resize(A.size)
    a = np.asarray(A, dtype=np.int16)
    b = np.asarray(B, dtype=np.int16)
    diff = np.abs(a - b) > 70
    cell = 12
    H, W = diff.shape
    gh, gw = H // cell, W // cell
    if not gh or not gw:
        return []
    g = diff[:gh * cell, :gw * cell].reshape(gh, cell, gw, cell).sum(axis=(1, 3)) >= 3
    # grow by one cell so nearby changes merge into one area, then label connected areas
    grown = g.copy()
    grown[1:, :] |= g[:-1, :]; grown[:-1, :] |= g[1:, :]; grown[:, 1:] |= g[:, :-1]; grown[:, :-1] |= g[:, 1:]
    seen = np.zeros_like(grown)
    boxes = []
    for y in range(gh):
        for x in range(gw):
            if grown[y, x] and not seen[y, x]:
                stack, cells = [(y, x)], []
                seen[y, x] = True
                while stack:
                    cy, cx = stack.pop()
                    cells.append((cy, cx))
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= ny < gh and 0 <= nx < gw and grown[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
                n_real = sum(1 for cy, cx in cells if g[cy, cx])
                if n_real < 2:
                    continue
                ys = [c[0] for c in cells]; xs = [c[1] for c in cells]
                boxes.append((n_real, min(xs) * cell, min(ys) * cell, (max(xs) + 1) * cell, (max(ys) + 1) * cell))
    k = page_w / W
    boxes.sort(reverse=True)
    return [[round(x0 * k, 1), round(y0 * k, 1), round(x1 * k, 1), round(y1 * k, 1)] for _, x0, y0, x1, y1 in boxes[:max_boxes]]

def _in_title_block(box, w, h):
    return box[0] > 0.84 * w and box[1] > 0.45 * h

# ---------------------------------------------------------------- the whole set
def _version_key(s, files_seq):
    rev = s.get("rev") or ""
    rn = int(rev) if rev.isdigit() else (ord(rev) - 64 if len(rev) == 1 and rev.isalpha() else -1)
    return (s.get("set_seq", 0), rn, s.get("rev_date") or "", files_seq.get(s["file"], 0))

# ---------------------------------------------------------------- the project's own legend and abbreviation list
# Read from the drawings (usually the G-series sheets): each abbreviation with the meaning the project gives it, and each legend
# symbol as drawn there (its vector paths, kept as a small SVG) with its meaning. The project's legend governs over Bidline's
# generic conventions in the knowledge library; where the two differ, Bidline says so and uses the project's meaning.
HEAD_ABBR = re.compile(r"^(?:LIST\s+OF\s+|DRAWING\s+|GENERAL\s+)?ABBREVIATIONS?(?:\s+AND\s+ACRONYMS)?\s*:?$", re.I)
HEAD_LEG = re.compile(r"^(?:SYMBOLS?\s+LEGEND|LEGEND(?:\s+OF\s+SYMBOLS)?|(?:GRAPHIC\s+|DRAWING\s+)?SYMBOLS?|LEGEND\s+AND\s+SYMBOLS|"
                      r"SYMBOLS?\s+AND\s+LEGEND|[A-Z ]{3,30}\s+LEGEND)\s*:?$", re.I)
_TOKEN = re.compile(r"^[A-Z0-9][A-Z0-9./&()\-#]{0,9}$")
_ONE_LINE = re.compile(r"^([A-Z0-9][A-Z0-9./&()\-#]{0,9})\s*(?:=|:|–|—|-{1,2}|\s{2,})\s*([A-Za-z(].{2,})$")


def _layout_lines(page):
    out = []
    for b in page.get_text("dict").get("blocks", []):
        for l in b.get("lines", []):
            spans = [x for x in l.get("spans", []) if x.get("text", "").strip()]
            if not spans:
                continue
            x0, y0, x1, y1 = l["bbox"]
            out.append({"t": re.sub(r"\s+", " ", "".join(x["text"] for x in l["spans"])).strip(), "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                        "size": max(x["size"] for x in spans)})
    return out


def _is_heading(lines, h):
    """A heading stands on its own: not the second line of a title such as 'GENERAL NOTES, LEGEND AND / ABBREVIATIONS'."""
    ht = h["y1"] - h["y0"]
    return not any(l is not h and abs(l["x0"] - h["x0"]) < 40 and 0 <= h["y0"] - l["y1"] < 1.2 * ht and re.search(r"(?:\bAND|&|,|\bOF)\s*$", l["t"], re.I)
                   for l in lines)


def _heads(lines, rx):
    return [l for l in lines if rx.match(l["t"]) and _is_heading(lines, l)]


def _block_end(lines, h, heads):
    below = [o["y0"] for o in heads if o is not h and o["y0"] > h["y1"] - 1 and abs(o["x0"] - h["x0"]) < 60]
    big = [l["y0"] for l in lines if l is not h and l["y0"] > h["y1"] + 2 and abs(l["x0"] - h["x0"]) < 60 and l["size"] >= h["size"] * 0.95
           and l["t"].isupper() and len(l["t"]) > 3]
    return min(below + big + [1e9])


def _row(a, b):
    tol = max(2.5, 0.35 * min(a["y1"] - a["y0"], b["y1"] - b["y0"]))
    return abs((a["y0"] + a["y1"]) / 2 - (b["y0"] + b["y1"]) / 2) <= tol


def _abbreviations(lines, heads, all_heads):
    out = []
    for h in heads:
        end = _block_end(lines, h, all_heads)
        reg = [l for l in lines if l is not h and h["y1"] - 1 < l["y0"] < end and l["x0"] >= h["x0"] - 12]
        pairs = []
        for a in sorted((l for l in reg if abs(l["x0"] - h["x0"]) <= 8), key=lambda l: l["y0"]):
            right = sorted((l for l in reg if l is not a and l["x0"] > a["x1"] - 1 and _row(a, l)), key=lambda l: l["x0"])
            if _TOKEN.match(a["t"]) and right and right[0]["x0"] - a["x1"] < 260:
                pairs.append((a, right[0]))
            elif _ONE_LINE.match(a["t"]):
                pairs.append((a, None))
        if not pairs:
            continue
        dxs = [b["x0"] - a["x0"] for a, b in pairs if b]
        dx = sorted(dxs)[len(dxs) // 2] if dxs else None
        ys = sorted(a["y0"] for a, _ in pairs)
        steps = sorted(b - a for a, b in zip(ys, ys[1:]))
        pitch = steps[len(steps) // 2] if steps else 15
        rows, last = [], h["y1"]
        for a, b in sorted(pairs, key=lambda q: q[0]["y0"]):
            if a["y0"] - last > max(3.5 * pitch, 40):
                break                                     # a gap: the list ended
            if b is not None and dx is not None and abs((b["x0"] - a["x0"]) - dx) > 12:
                continue
            if b is not None:
                rows.append((a["t"], b["t"]))
            else:
                m = _ONE_LINE.match(a["t"])
                rows.append((m.group(1), m.group(2)))
            last = a["y0"]
        if dx is not None and rows:                       # more columns laid out the same way
            lo, hi = h["y1"] - 1, last + 1.5 * pitch
            used = []
            for cx in sorted({round(l["x0"]) for l in reg if l["x0"] > h["x0"] + dx + 20 and _TOKEN.match(l["t"]) and lo < l["y0"] < hi}):
                if any(abs(cx - u) <= 8 for u in used):
                    continue
                col = []
                for a in (l for l in reg if abs(l["x0"] - cx) <= 6 and _TOKEN.match(l["t"]) and lo < l["y0"] < hi):
                    b = next((l for l in reg if abs((l["x0"] - a["x0"]) - dx) <= 8 and _row(a, l)), None)
                    if b:
                        col.append((a["t"], b["t"]))
                if len(col) >= 3:
                    used.append(cx)
                    rows += col
        for ab, mean in rows:
            out.append({"abbr": ab.strip(), "meaning": re.sub(r"\s+", " ", mean).strip(" .;")})
    seen, res = set(), []
    for r in out:
        if (r["abbr"], r["meaning"]) not in seen:
            seen.add((r["abbr"], r["meaning"]))
            res.append(r)
    return res


def _xml(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _glyph_svg(paths, texts, box):
    """The legend symbol as drawn on the sheet: its vector paths (and any letters in it) as a small SVG."""
    x0, y0, x1, y1 = box
    rgb = lambda c: "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in c[:3])
    parts = []
    for p in paths:
        d = []
        for it in p["items"]:
            op = it[0]
            if op == "l":
                d.append(f"M{it[1].x - x0:.1f} {it[1].y - y0:.1f}L{it[2].x - x0:.1f} {it[2].y - y0:.1f}")
            elif op == "c":
                a, c1, c2, b = it[1], it[2], it[3], it[4]
                d.append(f"M{a.x - x0:.1f} {a.y - y0:.1f}C{c1.x - x0:.1f} {c1.y - y0:.1f} {c2.x - x0:.1f} {c2.y - y0:.1f} {b.x - x0:.1f} {b.y - y0:.1f}")
            elif op == "re":
                r = it[1]
                d.append(f"M{r.x0 - x0:.1f} {r.y0 - y0:.1f}h{r.width:.1f}v{r.height:.1f}h{-r.width:.1f}Z")
            elif op == "qu":
                q = it[1]
                d.append(f"M{q.ul.x - x0:.1f} {q.ul.y - y0:.1f}L{q.ur.x - x0:.1f} {q.ur.y - y0:.1f}L{q.lr.x - x0:.1f} {q.lr.y - y0:.1f}"
                         f"L{q.ll.x - x0:.1f} {q.ll.y - y0:.1f}Z")
        if not d:
            continue
        m = re.match(r"\[\s*([\d.\s]+)\]", p.get("dashes") or "")
        da = f' stroke-dasharray="{m.group(1).strip()}"' if m and m.group(1).strip() else ""
        fill = rgb(p["fill"]) if p.get("fill") else "none"
        stroke = rgb(p["color"]) if p.get("color") else "none"
        parts.append(f'<path d="{"".join(d)}" fill="{fill}" stroke="{stroke}" stroke-width="{(p.get("width") or 0.6):.2f}"{da}/>')
    for t in texts:
        parts.append(f'<text x="{t["x0"] - x0:.1f}" y="{t["y1"] - y0 - 0.22 * t["size"]:.1f}" font-size="{t["size"]:.1f}" '
                     f'font-family="Arial,Helvetica,sans-serif">{_xml(t["t"])}</text>')
    w, h = max(1.0, x1 - x0) + 4, max(1.0, y1 - y0) + 4
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 {w:.1f} {h:.1f}" width="{w:.0f}" height="{h:.0f}">' + "".join(parts) + "</svg>"


def _symbols(lines, heads, all_heads, drawings):
    out = []
    for h in heads:
        end = _block_end(lines, h, all_heads)
        reg = [l for l in lines if l is not h and h["y1"] - 1 < l["y0"] < end and l["x0"] >= h["x0"] - 12]
        drs = [p for p in drawings if p["rect"].y0 >= h["y1"] - 1 and p["rect"].y1 <= end + 1 and p["rect"].x0 >= h["x0"] - 12]
        if not reg or not drs:
            continue

        def glyph_left(l):   # a drawn glyph just left of the line, on its row
            return any(l["x0"] - 150 <= p["rect"].x1 <= l["x0"] + 2 and not (p["rect"].y1 < l["y0"] - 8 or p["rect"].y0 > l["y1"] + 8) for p in drs)
        xs = [round(l["x0"] / 4) * 4 for l in reg if l["x0"] < h["x0"] + 400 and glyph_left(l)]
        if not xs:
            continue
        col = max(set(xs), key=lambda x: (xs.count(x), -x))
        descs = sorted((l for l in reg if abs(l["x0"] - col) <= 6), key=lambda l: l["y0"])
        for i, l in enumerate(descs):
            top = (descs[i - 1]["y1"] + l["y0"]) / 2 if i else h["y1"]
            bot = (l["y1"] + descs[i + 1]["y0"]) / 2 if i + 1 < len(descs) else min(end, l["y1"] + 30)
            g = [p for p in drs if p["rect"].x1 <= col + 2 and p["rect"].x0 >= col - 160 and p["rect"].y0 >= top - 1 and p["rect"].y1 <= bot + 1]
            gt = [t for t in reg if t["x1"] <= col - 2 and t["x0"] >= col - 160 and t["y0"] >= top - 1 and t["y1"] <= bot + 1]
            if not g:
                continue
            box = (min([p["rect"].x0 for p in g] + [t["x0"] for t in gt]), min([p["rect"].y0 for p in g] + [t["y0"] for t in gt]),
                   max([p["rect"].x1 for p in g] + [t["x1"] for t in gt]), max([p["rect"].y1 for p in g] + [t["y1"] for t in gt]))
            out.append({"text": l["t"], "svg": _glyph_svg(g, gt, box)})
    return out


def read_legend(page, text_page=None):
    """The legend symbols and abbreviations on one drawing page, or {} when it has none. text_page: the OCR copy of a scan."""
    lines = _layout_lines(text_page or page)
    ha, hl = _heads(lines, HEAD_ABBR), _heads(lines, HEAD_LEG)
    res = {}
    if ha:
        ab = _abbreviations(lines, ha, ha + hl)
        if ab:
            res["abbrevs"] = ab[:300]
    if hl:
        try:
            drawings = page.get_drawings()
        except Exception:   # noqa: BLE001 - a page without vector drawings has no legend glyphs to keep
            drawings = []
        sy = _symbols(lines, hl, ha + hl, drawings)
        if sy:
            res["symbols"] = sy[:120]
    return res


def _ensure_legends(p, pid, sheets):
    """Projects read before Bidline kept legends: read them now from the stored files (once)."""
    todo = [s for s in sheets if s.get("doc_type") == "drawing" and "legend" not in s]
    if not todo:
        return
    import pymupdf
    stored = {f["name"]: f.get("stored") for f in p.get("files", [])}
    by_file = defaultdict(list)
    for s in todo:
        by_file[s["file"]].append(s)
    for name, lst in by_file.items():
        try:
            doc = pymupdf.open(store.project_path(pid, "files", stored.get(name) or name))
        except Exception:   # noqa: BLE001 - the file is gone: nothing to read
            for s in lst:
                s["legend"] = {}
            continue
        try:
            for s in lst:
                try:
                    s["legend"] = read_legend(geometry.upright(doc[s["page"] - 1]))
                except Exception:   # noqa: BLE001
                    s["legend"] = {}
        finally:
            doc.close()


def project_legend(sheets):
    """The legend and abbreviations of the current drawings, each abbreviation beside the library's generic meaning, and the
    conflicts: one abbreviation defined two ways in the set."""
    abbr, syms, where = {}, {}, []
    for s in sorted(sheets, key=lambda s: _sheet_order(s.get("sheet_no") or "")):
        lg = s.get("legend") or {}
        if s.get("superseded_by") or not (lg.get("abbrevs") or lg.get("symbols")):
            continue
        sheet = s.get("sheet_no") or f"{s['file']} p.{s['page']}"
        where.append({"sheet": sheet, "sid": s["id"], "abbrevs": len(lg.get("abbrevs") or []), "symbols": len(lg.get("symbols") or [])})
        for a in lg.get("abbrevs") or []:
            abbr.setdefault(re.sub(r"[\s.]", "", a["abbr"].upper()), []).append({**a, "sheet": sheet, "sid": s["id"]})
        for y in lg.get("symbols") or []:
            k = re.sub(r"\s+", " ", y["text"].upper())
            if k in syms:
                syms[k]["sheets"].append(sheet)
            else:
                syms[k] = {**y, "sheet": sheet, "sid": s["id"], "sheets": [sheet]}
    rows, conflicts = [], []
    for key, defs in abbr.items():
        first = defs[0]
        other = []
        for d in defs[1:]:
            if re.sub(r"\W+", " ", d["meaning"].upper()).strip() != re.sub(r"\W+", " ", first["meaning"].upper()).strip() and d["meaning"] not in other:
                other.append(d)
        rows.append({"abbr": first["abbr"], "meaning": first["meaning"], "sheet": first["sheet"], "sid": first["sid"],
                     "sheets": sorted({d["sheet"] for d in defs}), "also": [{"meaning": d["meaning"], "sheet": d["sheet"]} for d in other]})
        if other:
            conflicts.append({"type": "legend", "severity": "medium", "topic": f"Abbreviation {first['abbr']}",
                              "summary": f"{first['abbr']} means {first['meaning']} on {first['sheet']} but "
                                         + "; ".join(f"{d['meaning']} on {d['sheet']}" for d in other) + ". Ask which one governs.",
                              "values": [{"value": d["meaning"], "where": [d["sheet"]], "text": f"{d['abbr']} = {d['meaning']}", "sid": d["sid"]}
                                         for d in [first] + other]})
    try:   # beside the library's generic meanings
        import knowledge
        knowledge.compare_abbrevs(rows)
    except Exception:   # noqa: BLE001 - the list still stands without the comparison
        for r in rows:
            r.setdefault("status", "")
            r.setdefault("library", [])
    rows.sort(key=lambda r: re.sub(r"[\s.]", "", r["abbr"].upper()))
    return {"abbrevs": rows, "symbols": list(syms.values()), "sheets": where}, conflicts


_PLAIN = {"PLAN", "PLANS", "FLOOR", "FLOORS", "LEVEL", "PROPOSED", "EXISTING", "NEW", "SCALE", "NOTED", "DATE", "TIME", "PRINTING", "SHEET", "TITLE", "THE", "AND", "FOR", "DRAWING", "DRAWINGS", "CAMBRIDGE", "STREET"}


def _names(s):
    """The words that say what a sheet shows, without the ones every title block carries."""
    t = " ".join([s.get("title") or "", *(s.get("plans") or [])]).upper()
    return {w for w in re.findall(r"[A-Z0-9]{3,}", t) if w not in _PLAIN and not w.isdigit()}


def _other_floor(s, cur):
    """Two pages of one file with one sheet number are not always an older and a newer issue. The number may have been read
    short ("A1" for A1.1 and A1.2) or wrong, and then the two show different things: different floors, the house as it is
    and as proposed, or a floor plan and an elevation. Such a page stays a sheet of its own."""
    if s.get("file") != cur.get("file"):
        return False
    import woodwalls
    a, b = woodwalls.stories(s), woodwalls.stories(cur)
    if woodwalls.was(s) != woodwalls.was(cur) and (a or b):          # the plan as it is and the proposed plan of one floor, numbered alike
        return True
    if a and b and a != b:
        return True
    x, y = _names(s), _names(cur)
    return bool(a and x and y and not x & y)         # a floor plan under the number of a sheet that shows something else altogether


def analyze(p, pid):
    """Register, references, specifications, revisions, addendum comparisons and conflicts for the project."""
    sheets = p.get("sheets") or []
    files_seq = {f["name"]: i for i, f in enumerate(p.get("files", []))}
    texts = {s["id"]: page_text(pid, s["id"]) for s in sheets}

    # --- revisions: group by sheet number, newest version is current
    groups = defaultdict(list)
    for s in sheets:
        s.pop("superseded_by", None)
        if s.get("doc_type") == "drawing" and s.get("sheet_no"):
            groups[norm_sheet(s["sheet_no"])].append(s)
    revisions = []
    for key, lst in groups.items():
        lst.sort(key=lambda s: _version_key(s, files_seq))
        cur = lst[-1]
        for s in lst[:-1]:
            if not s.get("kept") and not _other_floor(s, cur):      # kept: you chose it as a floor plan on the Fix the walls page
                s["superseded_by"] = cur["id"]
        revisions.append({"sheet_no": cur["sheet_no"], "title": cur.get("title", ""), "current": cur["id"],
                          "versions": [{"sid": s["id"], "set": s.get("set", "Bid set"), "rev": s.get("rev", ""), "date": s.get("rev_date", ""),
                                        "desc": s.get("rev_desc", ""), "file": s["file"], "page": s["page"], "current": s is cur} for s in lst]})
    revisions.sort(key=lambda r: _sheet_order(r["sheet_no"]))

    # --- references (current sheets only resolve; superseded sheets keep their own list)
    by_no = {}
    for s in sheets:
        if s.get("doc_type") == "drawing" and s.get("sheet_no") and not s.get("superseded_by"):
            by_no[norm_sheet(s["sheet_no"])] = s
    refs = []
    for s in sheets:
        if s.get("superseded_by") or s.get("doc_type") not in ("drawing", "spec", "addendum", "document"):
            continue
        for r in find_refs(texts[s["id"]], s.get("sheet_no", "")):
            if r["kind"] == "spec":
                continue
            tgt = by_no.get(norm_sheet(r["target"]))
            if tgt:
                status = "ok" if not r["detail"] or _detail_on(texts[tgt["id"]], r["detail"]) else "detail not found on sheet"
            else:
                status = "sheet not in set"
            refs.append({**r, "from_sid": s["id"], "from": s.get("sheet_no") or f"{s['file']} p.{s['page']}", "target_sid": tgt["id"] if tgt else None,
                         "status": status})
    incoming = defaultdict(int)
    for r in refs:
        if r["target_sid"]:
            incoming[r["target_sid"]] += 1

    # --- specifications (current version of each section)
    spec_pages = [(s["id"], texts[s["id"]]) for s in sorted(sheets, key=lambda s: (s.get("set_seq", 0), files_seq.get(s["file"], 0), s["page"]))
                  if s.get("doc_type") == "spec"]
    sections = parse_specs(spec_pages)
    sid_set = {s["id"]: s.get("set", "Bid set") for s in sheets}
    sec_versions = defaultdict(list)
    for sec in sections:
        sec["set"] = sid_set.get(sec["pages"][0], "Bid set")
        sec_versions[sec["section"]].append(sec)
    specs, spec_changes = [], []
    for num, lst in sec_versions.items():
        cur = lst[-1]
        cur["versions"] = [x["set"] for x in lst]
        specs.append(cur)
        if len(lst) > 1:
            old = lst[-2]
            olds = {r["text"] for r in old["requirements"]}
            news = {r["text"] for r in cur["requirements"]}
            ch = [{"kind": "added", "old": "", "new": t} for t in cur and [r["text"] for r in cur["requirements"] if r["text"] not in olds]]
            ch += [{"kind": "deleted", "old": t, "new": ""} for t in [r["text"] for r in old["requirements"] if r["text"] not in news]]
            spec_changes.append({"kind": "spec", "item": f"Section {num} {cur['title']}", "from": old["set"], "to": cur["set"],
                                 "sid": cur["pages"][0], "old_sid": old["pages"][0], "text": ch[:40], "boxes": []})
    specs.sort(key=lambda x: x["section"])
    spec_nums = {x["section"][:8] for x in specs}

    # --- addendum comparisons for drawings
    changes = []
    for rv in revisions:
        vs = rv["versions"]
        if len(vs) < 2:
            continue
        a, b = vs[-2], vs[-1]
        sa = next(s for s in sheets if s["id"] == a["sid"])
        sb = next(s for s in sheets if s["id"] == b["sid"])
        tch = text_changes(texts[a["sid"]], texts[b["sid"]])
        boxes = image_changes(store.project_path(pid, "sheets", f"{a['sid']}.png"), store.project_path(pid, "sheets", f"{b['sid']}.png"), sb["w"])
        body = [bx for bx in boxes if not _in_title_block(bx, sb["w"], sb["h"])]
        changes.append({"kind": "sheet", "item": f"{rv['sheet_no']} {rv['title']}".strip(), "sheet_no": rv["sheet_no"], "from": a["set"], "to": b["set"],
                        "from_rev": a["rev"], "to_rev": b["rev"], "sid": b["sid"], "old_sid": a["sid"], "text": tch, "boxes": body,
                        "title_block_only": not body and all(c["kind"] == "revision block" for c in tch),
                        "summary": _change_summary(tch, body)})
    # sheets first issued in a later set
    for rv in revisions:
        first = rv["versions"][0]
        if first["set"] != "Bid set" and set_seq(first["set"]) > 0 and len(rv["versions"]) == 1:
            changes.append({"kind": "new sheet", "item": f"{rv['sheet_no']} {rv['title']}".strip(), "sheet_no": rv["sheet_no"], "from": "", "to": first["set"],
                            "sid": first["sid"], "old_sid": None, "text": [], "boxes": [], "summary": "New sheet added in " + first["set"]})
    changes += spec_changes

    # --- narrative addenda: items and the sheets/sections they say were revised
    addenda = []
    for s in sheets:
        if s.get("doc_type") != "addendum":
            continue
        t = texts[s["id"]]
        items = re.findall(r"(?ms)^\s*(?:ITEM\s+(?:NO\.?\s*)?)?(\d{1,2})[.)]\s+(.{8,400}?)(?=^\s*(?:ITEM\s+(?:NO\.?\s*)?)?\d{1,2}[.)]\s|\Z)", t)
        named = sorted({x for x in re.findall(SHEET_PAT, t.upper()) if re.search(r"\d", x)})
        addenda.append({"sid": s["id"], "file": s["file"], "set": s.get("set"), "title": s.get("title", ""),
                        "items": [{"no": n, "text": re.sub(r"\s+", " ", x).strip()[:300]} for n, x in items[:40]], "sheets_named": named})

    # --- conflicts
    all_facts = []
    for s in sheets:
        if s.get("superseded_by") or s.get("doc_type") in ("spec",):
            continue
        if s.get("doc_type") in ("drawing", "document"):
            all_facts += facts(texts[s["id"]], s.get("sheet_no") or f"{s['file']} p.{s['page']}", "drawing", s["id"], s.get("title", ""))
    for sec in specs:
        for f in sec.get("facts", []):
            f["sid"] = sec["pages"][0]
        all_facts += sec.get("facts", [])
    conflicts = conflicts_from_facts(all_facts)
    for r in refs:
        if r["status"] == "sheet not in set":
            conflicts.append({"type": "reference", "severity": "medium", "topic": f"Reference to {r['target']}",
                              "summary": f"{r['from']} refers to {('detail ' + r['detail'] + ' on ') if r['detail'] else ''}sheet {r['target']}, which is not in the documents received.",
                              "values": [{"value": r["text"], "where": [r["from"]], "text": r["text"], "sid": r["from_sid"]}]})
        elif r["status"] == "detail not found on sheet":
            conflicts.append({"type": "reference", "severity": "low", "topic": f"Detail {r['detail']}/{r['target']}",
                              "summary": f"{r['from']} refers to detail {r['detail']} on {r['target']}, but no detail {r['detail']} was found on that sheet.",
                              "values": [{"value": r["text"], "where": [r["from"]], "text": r["text"], "sid": r["from_sid"]}]})
    # spec sections cited on drawings or in other sections but missing from the project manual
    if specs:
        cited = defaultdict(set)
        for s in sheets:
            if s.get("superseded_by"):
                continue
            for r in find_refs(texts[s["id"]], s.get("sheet_no", "")):
                if r["kind"] == "spec" and r["target"][:8] not in spec_nums:
                    cited[r["target"][:8]].add(s.get("sheet_no") or f"{s['file']} p.{s['page']}")
        for num, where in sorted(cited.items()):
            conflicts.append({"type": "missing section", "severity": "medium", "topic": f"Section {num}",
                              "summary": f"Section {num} is referenced ({', '.join(sorted(where)[:4])}) but is not in the specifications received.",
                              "values": []})
    # duplicate sheet numbers in one set with different titles
    for key, lst in groups.items():
        sets = defaultdict(list)
        for s in lst:
            sets[s.get("set")].append(s)
        for st, ss in sets.items():
            if len(ss) > 1 and len({x.get("rev") for x in ss}) == 1 and len({x.get("title") for x in ss}) > 1:
                conflicts.append({"type": "duplicate", "severity": "medium", "topic": f"Sheet {ss[0]['sheet_no']}",
                                  "summary": f"Sheet number {ss[0]['sheet_no']} is used for {len(ss)} different sheets in the {st} ({'; '.join(x.get('title','') for x in ss)[:120]}).",
                                  "values": []})
    # drawing sheets without a scale (measured takeoff needs one)
    for s in sheets:
        if s.get("doc_type") == "drawing" and not s.get("superseded_by") and not s.get("scale") and re.search(r"PLAN|PROFILE", (s.get("title") or "").upper()):
            conflicts.append({"type": "scale", "severity": "low", "topic": f"Scale on {s.get('sheet_no') or s['id']}",
                              "summary": f"{s.get('sheet_no') or s['id']} ({s.get('title')}) has no scale note. Set the scale before measuring on it, or confirm it is not to scale.",
                              "values": []})
    # pages with no usable text: nothing on them reaches the search, the questions, the scope sheets or the checks
    unread = 0
    for s in sheets:
        if s.get("superseded_by") or len(texts[s["id"]].strip()) >= 25:
            continue
        unread += 1
        where = s.get("sheet_no") or f"{s['file']} p.{s['page']}"
        blank = _blank_page(pid, s["id"])
        if blank:
            summary = f"{where} looks blank. Check that no page is missing from the set."
        elif not ocr_status()["ok"]:
            summary = (f"{where} is a scan or an image and Bidline has no OCR data to read it, so none of its text is searched or "
                       "checked. Add the OCR data (Local AI setup page) and press Re-index, or read the page by eye.")
        else:
            summary = (f"OCR found no words on {where} (a photo, a drawing without text, or a poor scan), so nothing on it is "
                       "searched or checked. Read it by eye.")
        conflicts.append({"type": "unreadable page", "severity": "low" if blank else "medium", "topic": f"No readable text on {where}",
                          "summary": summary, "values": [{"value": "", "where": [where], "text": "", "sid": s["id"]}]})
    # the project's own legend and abbreviations (read from the drawings; they govern over the generic library)
    _ensure_legends(p, pid, sheets)
    legend, lconf = project_legend(sheets)
    conflicts += lconf
    sev = {"high": 0, "medium": 1, "low": 2}
    for i, c in enumerate(conflicts):
        c["id"] = f"K{i + 1:03d}"
    conflicts.sort(key=lambda c: (sev[c["severity"]], c["type"]))

    # --- register
    register = []
    for s in sorted(sheets, key=lambda s: (_doc_rank(s), _sheet_order(s.get("sheet_no") or ""), files_seq.get(s["file"], 0), s["page"])):
        register.append({"sid": s["id"], "doc_type": s.get("doc_type", ""), "discipline": s.get("discipline", ""), "sheet_no": s.get("sheet_no", ""),
                         "title": s.get("title", ""), "set": s.get("set", "Bid set"), "rev": s.get("rev", ""), "rev_date": s.get("rev_date", ""),
                         "file": s["file"], "page": s["page"], "scale": s.get("scale") or "",
                         "text_method": s.get("text_method", "pdf") if len(texts[s["id"]].strip()) >= 25 else "none",
                         "words": s.get("words", 0), "refs_out": sum(1 for r in refs if r["from_sid"] == s["id"]), "refs_in": incoming.get(s["id"], 0),
                         "status": "superseded" if s.get("superseded_by") else "current",
                         "sections": [x["section"] for x in specs if s["id"] in x["pages"]][:6]})
    # --- allowances and alternates the bid documents call for (biditems.py)
    bid_items = biditems.extract(biditems.pages_for(p, texts, specs))
    p["docs"] = {"built": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "register": register, "refs": refs, "specs": specs,
                 "revisions": revisions, "changes": changes, "addenda": addenda, "conflicts": conflicts,
                 "facts": all_facts[:400], "ocr": ocr_status(), "legend": legend, "bid_items": bid_items,
                 "counts": {"pages": len(sheets), "drawings": sum(1 for s in sheets if s.get("doc_type") == "drawing"),
                            "spec_sections": len(specs), "reports": sum(1 for s in sheets if s.get("doc_type") == "report"),
                            "ocr_pages": sum(1 for s in sheets if s.get("text_method") == "ocr"), "unreadable": unread,
                            "refs": len(refs), "refs_broken": sum(1 for r in refs if r["status"] != "ok"),
                            "changed_sheets": sum(1 for c in changes if c["kind"] == "sheet" and not c.get("title_block_only")),
                            "abbrevs": len(legend["abbrevs"]), "abbrevs_differ": sum(1 for a in legend["abbrevs"] if a.get("status") == "differs"),
                            "legend_symbols": len(legend["symbols"]),
                            "allowances": len(bid_items["allowances"]), "alternates": len(bid_items["alternates"]),
                            "conflicts": len(conflicts)}}
    return p["docs"]

def _blank_page(pid, sid):
    """True when the page's thumbnail is almost all white."""
    try:
        from PIL import Image
        im = Image.open(store.project_path(pid, "sheets", f"{sid}_t.png")).convert("L")
        hist = im.histogram()
        dark = sum(hist[:200])
        return dark / max(1, im.width * im.height) < 0.002
    except Exception:
        return False

def _change_summary(tch, boxes):
    n = defaultdict(int)
    for c in tch:
        if c["kind"] != "revision block":
            n[c["kind"]] += 1
    parts = [f"{v} {k}" for k, v in n.items()]
    if boxes:
        parts.append(f"{len(boxes)} changed area{'s' if len(boxes) != 1 else ''} on the drawing")
    return ", ".join(parts) or "No differences found"

def _doc_rank(s):
    return {"drawing": 0, "spec": 1, "addendum": 2, "report": 3}.get(s.get("doc_type"), 4)

def _sheet_order(sn):
    order = "G GI C CS CG CU V SV GT L LS D S A AD I M P FP F E T".split()
    m = re.match(r"([A-Z]+)[-.]?(\d+)(?:\.(\d+))?", (sn or "").upper())
    if not m:
        return (99, 0, 0, sn)
    pre = m.group(1)
    return (order.index(pre) if pre in order else 50, int(m.group(2)), int(m.group(3) or 0), sn)

# ---------------------------------------------------------------- search
def search(p, pid, q, limit=60):
    q = (q or "").strip()
    if len(q) < 2:
        return []
    rx = re.compile(re.escape(q), re.I)
    out = []
    for s in p.get("sheets", []):
        t = page_text(pid, s["id"])
        hits = list(rx.finditer(t))
        if not hits:
            continue
        snips = []
        for m in hits[:3]:
            snips.append(re.sub(r"\s+", " ", t[max(0, m.start() - 70): m.end() + 70]).strip())
        out.append({"sid": s["id"], "sheet_no": s.get("sheet_no", ""), "title": s.get("title", ""), "file": s["file"], "page": s["page"],
                    "doc_type": s.get("doc_type", ""), "hits": len(hits), "snippets": snips, "superseded": bool(s.get("superseded_by"))})
    out.sort(key=lambda r: (r["superseded"], -r["hits"]))
    return out[:limit]

# ---------------------------------------------------------------- local AI interpretation (optional)
def ai_interpret(p, pid, target):
    """Plain-language reading of one spec section or one sheet by the local model. target: 'spec:03 30 00' or 'sheet:<sid>'."""
    import vision
    st = store.get_settings()
    if not vision.status(st["ollama_url"])["ok"]:
        raise RuntimeError("The local AI (Ollama) is not running. Start it on the Local AI setup page.")
    kind, _, key = target.partition(":")
    if kind == "spec":
        sec = next((x for x in (p.get("docs") or {}).get("specs", []) if x["section"] == key), None)
        if not sec:
            raise RuntimeError("Section not found")
        body = "\n".join(page_text(pid, sid) for sid in sec["pages"])[:14000]
        prompt = (f"You are a construction estimator reading specification Section {sec['section']} {sec['title']}.\n{body}\n\n"
                  "Return JSON: {\"summary\": \"3-5 sentences on what this section requires the contractor to furnish and do\", "
                  "\"cost_drivers\": [\"items that drive cost or schedule\"], \"submittals\": [\"...\"], \"testing\": [\"...\"], "
                  "\"watch_outs\": [\"unusual or easily missed requirements\"]}. Use only what the text says.")
        r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, timeout=st["vision_timeout_s"])
    else:
        s = next((x for x in p["sheets"] if x["id"] == key), None)
        if not s:
            raise RuntimeError("Sheet not found")
        import io
        from PIL import Image
        im = Image.open(store.project_path(pid, "sheets", f"{s['id']}.png")).convert("RGB")
        im.thumbnail((1600, 1600))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        img = buf.getvalue()
        prompt = (f"You are a construction estimator. This is sheet {s.get('sheet_no')} {s.get('title')}. Its text layer reads:\n"
                  f"{page_text(pid, s['id'])[:6000]}\n\nReturn JSON: {{\"summary\": \"what this sheet shows\", \"scope\": [\"work items a contractor must price\"], "
                  "\"quantities_shown\": [\"quantities or dimensions stated\"], \"watch_outs\": [\"notes, conflicts or missing information\"]}.")
        r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, images=[img], timeout=st["vision_timeout_s"])
    r["target"] = target
    r["at"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    p.setdefault("ai_notes", {})[target] = r
    return r
