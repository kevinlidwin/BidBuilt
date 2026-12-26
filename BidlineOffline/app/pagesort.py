"""Which pages of a bid set are drawings and which are specifications, bid forms or contract papers.

A page is first read by itself (its size, its linework, its heading). Then each file is read in order, because most
pages of a specification carry no heading: they follow the page that opened the section, until the section ends.

Section numbers are read in both forms: six digits (SECTION 03 30 00) and the older five (SECTION 03300).
"""
from __future__ import annotations

import re

import geometry

SIX = re.compile(r"(?m)^\s*SECTION\s+(\d{2})\s?(\d{2})\s?(\d{2})(?:\.(\d{2}(?:[ \t]\d{2}(?![\d.]))?))?\b[ \t]*[-–—:]?[ \t]*([^\n]*)")
FIVE = re.compile(r"(?m)^\s*SECTION\s+(\d{5})([A-Z]?)\b(?![ \t]*[,.(])[ \t]*[-–—:]?[ \t]*([^\n]*)")
END = re.compile(r"\bEND\s+OF\s+SECTION\b", re.I)
PART = re.compile(r"(?m)^\s*PART\s+(?:[123]|I{1,3})\b", re.I)
SMALL = 800000      # square points: a page smaller than 11 x 17


class Head:
    """One section heading: number as printed, title, where it starts and ends in the text."""

    def __init__(self, number, title, start, end):
        self.number, self.title, self._start, self._end = number, title, start, end

    def start(self):
        return self._start

    def end(self):
        return self._end


def section_heads(text):
    """The section headings on a page, in order."""
    out = []
    for m in SIX.finditer(text):
        num = f"{m.group(1)} {m.group(2)} {m.group(3)}" + (f".{m.group(4)}" if m.group(4) else "")
        out.append(Head(num, m.group(5), m.start(), m.end()))
    for m in FIVE.finditer(text):
        out.append(Head(m.group(1) + m.group(2), m.group(3), m.start(), m.end()))
    return sorted(out, key=lambda h: h.start())


# five-digit numbers sorted by what the section is about, because the old Divisions 2, 15 and 16 were split up in 2004
OLD_BY_TITLE = [
    ("02", r"DEMOLI|ABANDON|TEST PIT|ASBESTOS|REMOVAL OF EXIST"),
    ("33", r"SEWER|MANHOLE|WATER (?:LINE|MAIN|DISTRIB|SERVICE)|VALVE|HYDRANT|TAPPING|DUCTILE|PVC|COPPER PIPE|GRAVITY LINE|STORM|DRAIN|CULVERT|RESTRAINT|UTILIT|METER"),
    ("32", r"PAV|SIDEWALK|CURB|SEED|SOD|TOPSOIL|PLANT|LANDSCAP|FENC|IRRIGAT|STRIPING|RESTORATION"),
    ("31", r"EXCAV|TRENCH|BACKFILL|GRAD|EARTH|ROCK|SOIL|DEWATER|SHOR|PILE|EROSION|EMBED|MATERIAL|COMPACT"),
]


def modern_number(num, title=""):
    """A five-digit number's place in today's divisions, as '33 00 00'. A six-digit number is returned as it is."""
    m = re.match(r"(\d{2})(\d{3})[A-Z]?$", num or "")
    if not m:
        return num
    div, rest, t = m.group(1), int(m.group(2)), (title or "").upper()
    if div == "02":
        div = next((d for d, rx in OLD_BY_TITLE if re.search(rx, t)), "31")
    elif div == "13" and 800 <= rest < 900:
        div = "28"
    elif div == "13" and 900 <= rest:
        div = "21"
    elif div == "15":
        div = "21" if re.search(r"SPRINKLER|FIRE (?:PROT|SUPP|PUMP)|STANDPIPE", t) or 300 <= rest < 400 else \
              "22" if re.search(r"PLUMB|DOMESTIC|SANITARY|FIXTURE|WATER HEATER", t) or 400 <= rest < 500 else "23"
    elif div == "16":
        div = "28" if re.search(r"FIRE ALARM|SECURITY|DETECTION", t) else "27" if 700 <= rest < 800 else "26"
    return f"{div} 00 00"


DRAWN = re.compile(r"\b(?:FLOOR|ROOF|BASEMENT|FOUNDATION|FRAMING|SITE)\s+PLANS?\b|\b(?:ELEVATIONS?|ELEV|SECTIONS?)\b", re.I)


def drawn_upright(page, text):
    """Whether a letter-size upright page is a drawing: a line on it names one and says its scale, it is full of lines, and it
    says little else. Small offices print a house one drawing to a page."""
    if len(text.split()) > 250 or not any(DRAWN.search(l) for l in text.splitlines()) or not geometry.scale_notes(text) or section_heads(text):
        return False
    try:
        return len(page.get_drawings()) >= 150
    except Exception:  # noqa: BLE001 - a page whose linework cannot be read is taken for text
        return False


def is_drawing(page, text, W, H):
    """Whether a PDF page is a drawing. Large pages are. A small sideways page is one only when it is drawn on: bid
    tables and wage tables are printed sideways too, and their only lines are the ruling of the table."""
    if W * H > SMALL:
        return True
    if H >= W and drawn_upright(page, text):
        return True
    if H >= W or len(text) >= 6000:
        return False
    if len(text.split()) < 60:
        return True
    if section_heads(text) or re.search(r"\bITEM\b[\s\S]{0,400}\b(?:UNIT|QTY|QUANTITY)\b", text[:3000], re.I) and re.search(r"\b(?:PRICE|AMOUNT|COST|BID)\b", text, re.I):
        return False
    if re.search(r"SCALE\s*[:=]?\s*(?:\d|N\.?T\.?S|AS\s+(?:NOTED|SHOWN))|NOT TO SCALE|\d\s*\"\s*=\s*\d", text, re.I):
        return True
    slanted = 0
    try:
        for d in page.get_drawings():
            for it in d["items"]:
                if it[0] == "c" or (it[0] == "l" and abs(it[1].x - it[2].x) > 1 and abs(it[1].y - it[2].y) > 1):
                    slanted += 1
                    if slanted >= 25:
                        return True
        rect = page.rect
        for info in page.get_image_info():
            b = info["bbox"]
            if (b[2] - b[0]) * (b[3] - b[1]) > 0.5 * rect.width * rect.height:
                return True
    except Exception:  # noqa: BLE001 - a page whose linework cannot be read keeps the answer its text gives
        pass
    return False


BID = re.compile(r"ADVERTISEMENT FOR BIDS?|INVITATION (?:TO|FOR) BID|(?:INFORMATION|INSTRUCTIONS?) (?:FOR|TO) BIDDERS|NOTICE TO BIDDERS|BID FORM|PROPOSAL FORM|FORM OF (?:BID|PROPOSAL)|BID SCHEDULE|"
                 r"SCHEDULE OF (?:BID|UNIT) PRICES|BID BOND|NON-?\s?COLLUSI|BIDDER.?S (?:CERTIFICATION|QUALIFICATION)|STATEMENT OF BIDDERS")
CONTRACT = re.compile(r"(?:GOODS AND SERVICES|OWNER[\s\S]{0,20}CONTRACTOR|FORM OF|STANDARD FORM OF) AGREEMENT|PERFORMANCE BOND|PAYMENT BOND|NOTICE OF AWARD|NOTICE TO PROCEED|GENERAL CONDITIONS|"
                      r"SUPPLEMENTARY CONDITIONS|SPECIAL CONDITIONS|WAGE (?:RATE|SCHEDULE|DETERMINATION)|PREVAILING (?:WAGE|RATE)|RELEASE OF (?:RETAINAGE|LIEN)")
LETTERED = re.compile(r"^([A-Z])\s?-\s?(\d{1,3})\s?-?$")
NUMBERED = re.compile(r"^(\d{5}[A-Z]?|\d{2}\s?\d{2}\s?\d{2}(?:\.\d{2})?)\s*[-–—]\s*(?:PAGE\s*)?\d{1,3}$", re.I)


def _lines(text):
    return [re.sub(r"\s+", " ", l).strip() for l in text.splitlines() if l.strip()]


def page_label(lines):
    """The page number printed in the header or footer: ('letter', 'C') for C-5, ('section', '02641') for 02641-3."""
    for l in lines[:6] + lines[-3:]:
        m = NUMBERED.match(l)
        if m:
            return "section", re.sub(r"\s", "", m.group(1)).upper()
        m = LETTERED.match(l)
        if m:
            return "letter", m.group(1)
    return "", ""


def _outline(text):
    """How many lines are numbered the way a specification numbers its paragraphs: 1.2, 3.1.4., A., PART 2."""
    return len(re.findall(r"(?m)^\s*(?:\d{1,2}\.\d{1,2}(?:\.\d{1,2})*\.?|[A-Z]\.|PART\s+[123I])(?=\s|$)", text))


def _spec_front(lines):
    """A specification's own title page, table of contents or division divider."""
    top = " ".join(lines[:3]).upper()
    if re.match(r"(?:TECHNICAL |PROJECT )?SPECIFICATIONS?\b(?! FOR BID)", top) and (len(lines) <= 6 or "TABLE OF CONTENTS" in top or "INDEX" in top):
        return True
    if re.search(r"TABLE OF CONTENTS\W+DIVISIONS?\s+\d", " ".join(lines[:6]).upper()):
        return True
    return len(lines) <= 6 and bool(re.match(r"DIVISION\s+\d{1,2}\b", top))


def _soil_pages(pages):
    """Pages that belong to a soil report. A specification or a contract that only mentions borings and groundwater reads
    like one for a page or two: a report is a run of pages, or carries its own title, and never prints a section number."""
    real, run = set(), []

    def close():
        titled = any(re.search(r"GEOTECHNICAL (?:ENGINEERING |INVESTIGATION |DESIGN )?(?:REPORT|STUDY|EVALUATION|INVESTIGATION)|SUBSURFACE (?:EXPLORATION|INVESTIGATION) REPORT|BORING LOG|LOG OF (?:TEST )?BORING",
                               " ".join(_lines(pages[k]["text"])[:12]).upper()) for k in run)
        if titled or len(run) > 3 or len(run) >= 0.3 * len(pages):
            real.update(run)
    for i, p in enumerate(pages):
        lines = _lines(p["text"])
        if p["type"] == "report" and page_label(lines)[0] != "section" and not section_heads(p["text"]):
            run.append(i)
        elif run:
            close()
            run = []
    if run:
        close()
    return real


def sort_file(pages):
    """pages: [{'type': the page's own type, 'kind': 'drawing' or 'text', 'text': str}] of one file, in page order.
    Returns the settled types. Drawings and soil reports stay as they are."""
    out, state, section, last_top, letter, ended = [], "", "", "", "", False
    real = _soil_pages(pages)
    for i, p in enumerate(pages):
        text, own = p["text"], p["type"]
        if own == "report" and i not in real:
            own = "document"
        if p["kind"] == "drawing" or own in ("drawing", "report"):
            out.append(own)
            state = ""
            continue
        lines = _lines(text)
        head = " ".join(lines[:6]).upper()[:400]
        heads, (lab, val) = section_heads(text), page_label(lines)
        front = lab == "section" and val.startswith("00") or bool(heads) and heads[0].number.startswith("00")
        starts = bool(heads) and (PART.search(text) or END.search(text) or lab == "section" or _outline(text) >= 3)
        if state and (not lines or (len(text) < 200 and re.search(r"PAGE (?:IS )?(?:INTENTIONALLY )?(?:LEFT )?BLANK", head))):
            out.append(state)                   # a blank back page belongs to the part it is bound in
            continue
        kind = ""
        if own == "addendum":
            kind = "addendum"
        elif front:
            t = heads[0].number + " " + heads[0].title.upper() if heads else head
            kind = "bid document" if BID.search(t) or re.match(r"00\s?[1-4]", val or t) else "document"
        elif own == "spec" or starts or (lab == "section" and _outline(text) >= 1) or _spec_front(lines):
            kind = "spec"
        elif state == "spec" and not ended and not BID.search(head) and not CONTRACT.search(head):
            # inside a section: the running head repeats, or the paragraphs go on being numbered, or the section ends here
            if (last_top and last_top in {l.upper() for l in lines[:4]}) or _outline(text) >= 2 or END.search(text) or not lines:
                kind = "spec"
        if not kind and re.search(r"\bTABLE OF CONTENTS\b", head):
            kind = "document"
        if not kind and state == "bid document" and lab == "letter" and val == letter:
            kind = "bid document"               # B-4 follows B-3: the same part of the book
        if not kind:
            b, c = BID.search(head), CONTRACT.search(head)
            if b and (not c or b.start() <= c.start()):
                kind = "bid document"
            elif c:
                kind = "document"
            elif state == "bid document" and lab == "letter" and letter and val != letter and val > letter and not re.search(r"\bBID", text.upper()):
                kind = "document"               # the next lettered part of the book, with nothing about the bid in it
            elif state in ("bid document", "addendum"):
                kind = state                    # these run on until another part of the book opens
            else:
                kind = own if own != "spec" else "document"
        if state == "addendum" and kind == "bid document" and re.search(r"NOTICE TO BIDDERS", head) and not re.search(r"BID FORM|\bITEM\b", text.upper()):
            kind = "addendum"
        out.append(kind)
        state, ended = kind, kind == "spec" and bool(END.search(text)) and not (heads and heads[-1].start() > [m.start() for m in END.finditer(text)][-1])
        if kind == "spec":
            section = heads[-1].number if heads else section
            tops = [l.upper() for l in lines[:4] if len(l) > 5 and not re.search(r"\d", l)]
            last_top = tops[0] if tops else ""
        if lab == "letter":
            letter = val
    return out


def settle(sheets, text_of):
    """Settle doc_type over whole files. sheets carry file, page, kind and doc_type; text_of(sheet) gives a page's text."""
    files = {}
    for s in sheets:
        files.setdefault(s["file"], []).append(s)
    changed = []
    for group in files.values():
        group.sort(key=lambda s: s["page"])
        types = sort_file([{"type": "report" if s.get("is_report") and s["kind"] != "drawing" else s.get("doc_type", ""), "kind": s["kind"], "text": text_of(s)} for s in group])
        for s, t in zip(group, types):
            if t != s.get("doc_type"):
                s["doc_type"] = t
                changed.append(s)
    return changed
