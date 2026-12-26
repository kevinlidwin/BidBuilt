"""Which schedules the estimator should hold against the sheet: tables whose reading looks wrong, and tables that can be seen on a sheet and were
not read. Nothing is changed here. Every reason is one plain sentence, because it stands on the Schedules page as it is."""
import re

import schedpic
import schedtable
from schedtable import _headword, kind_by_heads, kind_of

BOUGHT = ("equipment", "plumbing", "lighting", "accessory", "door", "window")


def _garbled(t):
    """Whether lettering read from a picture came out as nonsense."""
    odd = len(re.findall(r"[^A-Za-z0-9 .,/&()'\"#:%+*°@-]", t))
    parts = re.findall(r"[A-Za-z]+", t)
    mixed = sum(1 for w in parts if len(w) > 2 and re.search(r"[a-z][A-Z]", w))
    return odd >= 2 or bool(parts) and mixed > .4 * len(parts)


def _mark(m):
    """Whether a mark looks like one: E.F. #1, WC-2, RTU-1 & 2, SD1. A word is not a mark."""
    m = m.replace(".", "").strip(" :()\"'*")
    parts = [w for w in re.split(r"[ ,&/-]+", m) if w]
    if re.search(r"\d", m) and " " not in m and len(m) < 16 and all(len(w) < 8 for w in parts):
        return True             # PHHWP-A1, CHILLER-9
    return 0 < len(parts) < 6 and all(re.search(r"\d", w) and len(w) < 9 or len(w) < 5 for w in parts) and (len(parts) < 4 or any(re.search(r"\d", w) for w in parts))


def table(sch):
    """What speaks against a table that was read: [sentence]. Empty for one that hangs together, and for one the estimator corrected."""
    if sch.get("fix") or sch.get("checked"):
        return []
    E, cols, kind, out = sch.get("entries") or [], sch.get("columns") or [], sch["kind"], []
    n = len(E)
    if not n:
        return []
    own = [c.rsplit("/", 1)[-1].strip() for c in cols]
    known = sum(1 for c in cols if _headword(c))
    cells = [e.get("cells") or [] for e in E]
    marks = [e.get("mark") or "" for e in E]
    if cells and all(len(c) == len(cols) for c in cells):
        live = [i for i in range(len(cols)) if own[i] or any(str(c[i] or "").strip() for c in cells)]      # doubled lines between columns leave slivers with nothing in them
        if len(live) >= 3:
            cols, own = [cols[i] for i in live], [own[i] for i in live]
            known = sum(1 for c in cols if _headword(c))
    if sch.get("picture"):
        out.append("It was read from a picture, where letters are easily mistaken.")
        if _garbled(sch.get("title") or "") or sum(1 for c in own if _garbled(c)) >= 2:
            out.append("Some of its headings came out garbled.")
    if sch.get("left"):
        out.append(f"Its columns for {' and '.join(sch['left']).lower()} were not read, only the finishes: count those from the sheet.")
    for sign, words in (("A line is drawn through", "a line drawn through"), ("Words are printed over", "words printed over each other")):
        hit = sum(1 for e in E if any(f.startswith(sign) for f in e.get("flags") or []))
        if hit:
            out.append(f"{hit} of its {n} rows {'has' if hit == 1 else 'have'} {words}{'' if words.endswith('other') else ' it' if hit == 1 else ' them'}: check {'it' if hit == 1 else 'them'} against the sheet.")
    if kind in ("door", "window") and any("w" in e for e in E) and not any(e.get("w") or e.get("h") for e in E) and sum(1 for c in cells if any(re.search(r"\d['\u2019] ?-? ?\d", str(x or "")) for x in c)) >= max(1, .5 * n) and not any(f.startswith("The size could not") for e in E for f in e.get("flags") or []):
        out.append("Sizes stand in its rows, but none was read as a width or a height.")
    if not (sch.get("title") or "").strip():
        out.append("No title was found over it.")
    elif _headword(sch["title"]) and not kind_of(sch["title"]) and not schedtable.TITLE.search(sch["title"]):
        out.append("The name over it reads like a heading, so the top of the table may have been missed.")
    if kind in ("door", "window") and re.search(r"\bUNITS?\b|\bAIR ?COND|\bA/?C\b|\bHEAT|\bFANS?\b|\bPUMPS?\b|\bCOIL|\bHARDWARE\b", sch.get("title") or "", re.I) and kind_by_heads(cols) not in ("door", "window"):
        out.append("Its name says doors or windows, but it reads like a list of equipment.")
    empty = sum(1 for c in own if not c)
    if len(cols) >= 4 and (empty > .25 * len(cols) or known < .4 * len(cols)):
        out.append("Several of its headings could not be read, so a column may be taken for another.")
    if n >= 3 and sum(1 for m in marks if re.match(r"(?:\S ){2,}\S", m)) >= .3 * n:
        out.append("Its marks came out letter by letter, so they may not match the marks on the plans.")
    if kind == "material" and n >= 2 and not (cols and re.search(r"SURFACE", str(cols[0]), re.I)) and sum(1 for m in marks if not m or len(m) > 12 and " " in m) >= .5 * n:
        out.append("Most of its rows carry no finish code, so another column may have been taken for the codes.")
    if kind == "material" and n >= 3 and sum(1 for c in cells if len(c) == 2 and str(c[1] or "").strip().endswith(":")) >= .5 * n:
        out.append("What most of its codes stand for could not be read.")
    if kind in BOUGHT and not (kind == "accessory" and cols and str(cols[0]).upper().startswith("DESCR")):       # (2) 36" GRAB BARS: a count and words, no marks
        none = sum(1 for m in marks if not m)
        words = sum(1 for m in marks if m and not _mark(m))
        if none + words and none + words >= max(1, .25 * n):
            out.append(f"{none + words} of its {n} rows have no mark, or one that does not look like a mark." if n > 1 else "Its row has no mark, or one that does not look like a mark.")
        elif n >= 5 and words and sum(1 for m in marks if m and _mark(m) and re.search(r"\d", m)) >= .7 * n and any(" " in m.strip() and not re.search(r"\d", m) or len(m) > 16 for m in marks if m and not _mark(m)):
            out.append(f"{words} of its {n} rows {'has' if words == 1 else 'have'} a mark unlike the others, so a line that is no row may have been counted.")
        spans = sum(1 for m in marks if re.fullmatch(r"[\d,.]+ ?(?:-|TO|THRU) ?[\d,.]{3,}", m.strip(), re.I))
        if spans >= max(2, .5 * n) and kind != "door":
            out.append("Its marks are ranges of figures, so it may be a table to choose from and not a list of things to buy.")
        many = sum(1 for m in marks if m) - len({m.upper() for m in marks if m})
        level = next((i for i, c in enumerate(own) if re.fullmatch(r"LEVEL|FLOOR|STORY", c.strip().upper())), None)
        if many and level is not None and all(level < len(c) for c in cells) and len({(str(c[level]).upper(), m.upper()) for c, m in zip(cells, marks)}) == n:
            many = 0                # E1 on the ground floor, E1 on the first floor: a count for every level
        if n > 3 and many >= (.4 if kind != "door" else .8) * n:
            out.append("The same marks come back again and again.")
        elif kind in ("equipment", "plumbing") and many and not re.search(r"GRILLE|DIFFUS|REGISTER|LOUVER|DAMPER|VALVE|DRAIN|FIXTURE|TERMINAL|VAV|BOX", sch.get("title") or "", re.I) and all(_mark(m) for m in marks if m):
            out.append("A mark stands on two rows, so one of them may have been misread.")
        heads = sum(1 for c in cells if len(q := [x for x in c if x]) >= 4 and not re.search(r"\d", " ".join(q)) and sum(1 for x in q if all(w.strip(".,:()") in schedtable.HEADS for w in x.upper().split())) >= .75 * len(q) and kind_by_heads(q))
        if heads:
            out.append("A row in it reads like headings, so two tables may have been taken for one.")
        thin = sum(1 for c in cells if len(c) > 5 and sum(1 for x in c if x) <= .25 * len(c))
        if thin >= max(1, .5 * n):
            out.append("Most of its boxes came out empty.")
        # rows run together: a mark box that holds several marks beside figures that also stand several to a box
        close = sum(1 for m, c in zip(marks, cells) if re.search(r"\b[A-Z]{1,4}-\d{1,3}[A-Z]? +[A-Z]{1,4}-\d{1,3}[A-Z]?\b", m) or sum(1 for x in c if re.fullmatch(r"[\d.,]+(?: [\d.,]+){2,}", x or "")) >= 3)
        if close and close >= .05 * n:
            out.append("Some boxes hold several figures, so rows may have run together.")
        lost = sum(1 for e in E if any(f.startswith("The size could not be read from") for f in e.get("flags") or []))
        if kind in ("door", "window") and lost >= max(2, .5 * n):
            out.append(f"The sizes of {lost} of its {n} rows are written there but could not be understood.")
        else:                       # 3' - 0" 7' - 0" among the words of another column
            astray = sum(1 for e, c in zip(E, cells) if not e.get("w") and any(len(re.findall(r"\d ?['\u2019] ?-? ?\d{1,2}(?: \d/\d{1,2})? ?[\"\u201d]", str(x or ""))) >= 2 for x in c))
            if kind in ("door", "window") and astray >= max(2, .5 * n):
                out.append(f"{astray} of its {n} rows have a size in a column that is not for sizes, so its columns may have been taken for one another.")
    return out


def _frame(sh, box):
    """The ruled box under a title: (x0, y0, x1, y1), or None where no lines stand there."""
    x0, y0, x1, y1 = box
    mid, h = (x0 + x1) / 2, y1 - y0
    near = [s for s in sh.rules.h if y0 - 2 * h < s[0] < y1 + 8 * h and s[1] < mid < s[2] and 80 < s[2] - s[1] < .8 * sh.W]
    if not near:
        return None
    top = min((s for s in near if s[0] > y1 - 2), default=near[-1], key=lambda s: s[0])
    a, b, last, many = top[1], top[2], top[0], 1
    for y, p, q in sh.rules.h:
        if y > last + 1 and min(q, b) - max(p, a) > .6 * (b - a):
            if y - last > 130:
                break
            last, many = y, many + 1
    ups = {round(v / 3) for y in (top[0] + 6, (top[0] + last) / 2, last - 5) for v in sh.rules.upright(a - 2, b + 2, y)}
    return (a, min(y0, top[0]), b, last) if many >= 3 and len(ups) >= 4 and last - top[0] > 15 else None


def _apart(b, out):
    """Whether no table that was read stands at a box."""
    return not any(min(b[2], o[2]) - max(b[0], o[0]) > .25 * min(b[2] - b[0], o[2] - o[0]) and min(b[3], o[3]) - max(b[1], o[1]) > .25 * min(b[3] - b[1], o[3] - o[1]) for o in out)


SKIP = re.compile(r"\bWIRING\b|\bFLOOR PLAN\b|\bDIAGRAMS?\b|\bPIPING\b|\bREF\b|\bSEE\b|\bKEY\b|\bDIMENSIONS?\b|\bSIZING\b|\bRESPONSIB|\bLEGEND\b|\bSYMBOLS?\b|\bABBREV|\bINDEX\b|\bSHEET|\bNOTES?\b|\bREMARKS\W*$|\bKEY ?NOTES?\b|\bREVISIONS?\b|\bCODE\b|\bCALCULATION|\bLOADS?\b|\bSEQUENCE|\bCONTROL POINTS?\b|\bPOINTS LIST|\bDETAILS?\b|\bFLEX(?:IBLE)? DUCT\b|[&,]$", re.I)
BUY = ("equipment", "plumbing", "lighting", "accessory", "door", "window", "fixture")


def _same(a, b):
    """Whether two titles are one, small differences of reading aside."""
    a, b = (re.sub(r"[^A-Z0-9]+", " ", s.upper()).strip() for s in (a, b))
    return bool(a) and (a == b or len(a) > 8 and len(b) > 8 and (a.startswith(b) or b.startswith(a)))


def _under(lines, box, deep=130):
    """The lines of lettering that stand right under a title."""
    return [ln for ln in lines if box[3] - 2 < ln[1] < box[3] + deep and ln[0] < box[2] + 250 and ln[2] > box[0] - 60]


def _codes(lines, box):
    """How many short codes stand in one column under a title, each with what it means beside it (CMU   CONCRETE UNIT MASONRY)."""
    under = [ln for ln in lines if box[3] - 2 < ln[1] < box[3] + 700 and box[0] - 80 < ln[0] < box[2] + 40 and re.fullmatch(r"[A-Z]{2,6}(?:-?\d{1,2})?", ln[4].strip())]
    best = 0
    for a in under:
        col = [ln for ln in under if abs(ln[0] - a[0]) < 3]
        best = max(best, sum(1 for c in col if any(0 < ln[0] - c[2] < 400 and abs(ln[1] - c[1]) < 4 and len(ln[4]) > 5 for ln in lines)))
    return best


SAID = re.compile(r"\b(?:AS|IF|WHERE|UNLESS) (?:OTHERWISE )?(?:NOTED|SHOWN|INDICATED)\b", re.I)
FLOORS = re.compile(r"VCT|LVT|CARPET|VINYL|RUBBER|TILE|FLOORING|TERRAZZO|EPOXY|CONCRETE|^EXISTING", re.I)


def unread(words, drawings, W, H, read, pics=()):
    """The schedules that can be seen on a sheet and were not read, and the read ones that seem to go on below their last row: [{title, kind, box}].
    read: the tables that were. This is a second count, made without the reader: every line that names a schedule, every row of ruled headings and
    every table on its side has to be met by a table that was read, or it is named here."""
    words = schedtable.undelta(words, drawings)
    lines = schedtable._lines(words)
    form = schedtable.codeform(lines)
    named = [t for t in schedtable.titles(lines) if t[2] not in ("other", "hardware")]
    if not named and not read and not schedtable.heads(lines) and not schedtable._named(lines):
        return []
    import schedgrid
    segs, dots = schedtable.segments(drawings)
    sh = schedtable._Sheet(words, schedtable.Rules(segs, None, words), dots, W, H)
    have, out = [t["bbox"] for t in read], []
    sheet = sum(1 for t in read if t.get("kind") in BUY) + sum(1 for t in named if t[2] in BUY) >= 2       # a sheet of schedules: its tables are held to more

    def put(title, kind, box, part=False, why=""):
        box = [round(v, 1) for v in box]
        if (part or why or _apart(box, have)) and (why == "struck" or why.startswith("rows") or _apart(box, [o["box"] for o in out])):
            out.append({"title": re.sub(r"\b(SCHEDULE)(?: \1)+\b", r"\1", re.sub(r"\s+", " ", title))[:80], "kind": kind, "box": box, **({"part": True} if part else {}), **({"why": why} if why else {})})
    said = lambda names: {re.sub(r"[^A-Z]", "", (n["name"] if isinstance(n, dict) else n.rsplit("/", 1)[-1]).upper()) for n in names} - {""}
    more = {}                       # the same headings again and again down one table: the parts of it that were not read
    for h in schedgrid.rows_of_heads(sh):
        kind = kind_of(h["title"])
        own = said(c[4] for c in h["cols"])
        twin = next((t for t in read if t.get("ruled", True) and t.get("kind") in BUY and len(own) >= 4 and abs(t["bbox"][0] - h["x0"]) < 5 and abs(t["bbox"][2] - h["x1"]) < 5 and len(own & said(t.get("columns") or ())) >= .8 * len(own)
                     and not t["bbox"][1] - 5 < h["bottom"] < t["bbox"][3] + 5), None)
        if twin:
            more.setdefault(id(twin), (twin, []))[1].append(h)
        heads = kind_by_heads(["/".join([*c[5], c[4]]) for c in h["cols"]])
        if kind in ("other", "hardware") and not schedtable.TITLE.search(h["title"]) and heads in ("finish", "material", "door", "window"):
            kind = None             # a line of a list above, taken for the name: the headings say what the table is
        kind = kind or heads
        if kind in ("finish", "material", "unsure", None) and schedtable.walltypes(["/".join([*c[5], c[4]]) for c in h["cols"]]):
            continue                # wall types: how the walls are built
        if kind == "door" and schedtable.egress(["/".join([*c[5], c[4]]) for c in h["cols"]]):
            continue                # the ways out and how many people they serve
        if kind in ("other", "hardware") or SKIP.search(re.sub(r"\b(?:LEGEND|INDEX|KEY)\b", "", h["title"], flags=re.I) if kind in ("material", "finish", "accessory") else h["title"]) or not kind and not sheet:       # a finish legend is a list to buy from
            continue
        if not h["title"] and any(re.search(r"\bINSULATION\b", c[4], re.I) for c in h["cols"]):
            continue                # what the pipes and ducts are wrapped with: its name stands over a block of notes
        cols = [c[:6] for c in h["cols"]]
        rows = [r for r in sh.rows(cols, h["bottom"]) if "cells" in r]
        full = [r for r in rows if sum(1 for c in r["cells"] if c) >= min(3, len(cols) - 1)]
        if not schedtable.TITLE.search(h["title"] or "") and len(rows) >= 4 and all(re.fullmatch(r"\d{1,2}", r["cells"][0].strip()) for r in rows) and len({r["cells"][0] for r in rows}) * 2 <= len(rows):
            continue                # a hardware set: counts and parts
        if ((h["title"] or "").count(",") >= 2 or re.search(r"\b\d{5}-\d{4}\b", h["title"] or "")) and not schedtable.TITLE.search(h["title"]):
            continue                # a sentence over a box of explanations or a line of an address, not the name of a table
        if SAID.search(h["title"] or "") and not schedtable.TITLE.search(h["title"]):
            continue                # what a symbol stands for: MOTOR AND EQUIPMENT SERVED AS NOTED ON PLANS
        if form and not schedtable.TITLE.search(h["title"] or ""):
            continue                # the building code summary: areas, exits and insulation, nothing to buy
        if schedtable.sheetlist([r["cells"][0] for r in rows if r["cells"]], ["/".join([*c[5], c[4]]) for c in cols], h["title"]):
            continue                # the list of sheets
        if schedgrid.again([r["cells"][0] for r in rows if r["cells"]], [[e.get("mark") or "" for e in t.get("entries") or ()] for t in read]):
            continue                # further columns of a table that was read, set out as a block of their own
        if rows and (kind or len(full) >= 2 and len(cols) >= 4):
            put(h["title"], "" if kind in (None, "unsure") else kind, (h["x0"] - 2, h["over"] - 2, h["x1"] + 2, max(r["y1"] for r in rows) + 2))
    for t, hs in more.values():
        if len(hs) >= 2:            # two and more, or it is a table of its own with the same headings
            low = max(h["bottom"] for h in hs)
            end = t["bbox"][1] - 2 if t["bbox"][1] > low else max([low + 20, *(r["y1"] for h in hs if h["bottom"] == low for r in sh.rows([c[:6] for c in h["cols"]], low))])
            put(next((h["title"] for h in hs if h["title"]), t.get("title") or ""), t["kind"], (hs[0]["x0"] - 2, min(h["over"] for h in hs) - 2, hs[0]["x1"] + 2, end))
    for s in schedgrid.on_side(sh):
        kind = kind_of(s["title"]) if s["title"] else None
        if kind not in ("other", "hardware") and not SKIP.search(s["title"] or "") and (kind or sheet):
            put(s["title"], "" if kind in (None, "unsure") else kind, (s["box"][0] - 2, s["over"] - 2, s["box"][2] + 2, s["box"][3] + 2))
    for box, text, kind in named:
        mid = (box[0] + box[2]) / 2
        tc = sh.rules.cell(mid, (box[1] + box[3]) / 2)
        long_ = schedtable.banner(tc, box)
        if any(b[0] - 40 < mid < b[2] + 40 and b[1] - 60 < box[1] < b[1] + 30 for b in have) or any(_same(r.get("title") or "", text) for r in read) or box[0] > .84 * W and box[1] > .5 * H:
            continue
        if re.search(r"\bSCHEDULE \d{2,3}\b", text) or (m := re.search(r"\bSCHEDULES?\s+((?:\S+\s+){3,}\S+)", text)) and schedtable.MENTION.search(m[1]):
            continue                # SCHEDULE 40 BLACK STEEL is a pipe; SCHEDULES TO REPLACE THE EXISTING FIXTURES is a sentence
        if re.search(r"\b[A-Z]{5,}\b", text) and sum(1 for w in text.split() if re.search(r"[a-z]", w) or re.search(r"\d\w*\)", w)) >= 2:
            continue                # capitals among scraps of small letters: lettering read out of a photograph or a map
        if any(len(r.get("title") or "") > 8 and re.sub(r"\W+", " ", r["title"]).strip().upper() in re.sub(r"\W+", " ", text).upper() for r in read):
            continue                # a line that holds the name of a table that was read: a note or a heading in it
        if schedtable.INDEXED.fullmatch(text.strip()) or SKIP.search(re.sub(r"\b(?:LEGEND|INDEX|KEY)\b", "", text, flags=re.I) if kind in ("material", "finish", "accessory") else text) or re.fullmatch(r"\W*SCHED(?:ULES?)?\W*", text, re.I):
            continue                # the name of the sheet, a list of something else, or the one word, which is a heading in some table
        if kind == "material" and re.search(r"\b(?:LEGEND|KEY)\b", text, re.I) and not re.search(r"FINISH|COLOU?R|PAINT|INTERIOR", text, re.I) \
                and sum(1 for ln in _under(lines, box, 300) if re.match(r"[A-Z]{1,5}-?\d{1,2}[A-Z]?(?:\s+[A-Z]|$)", ln[4].strip())) < 3:
            continue                # MATERIAL LEGEND beside a door schedule: HM, WD and AL spelt out, nothing to buy from
        if re.search(r"\bSCHEDULE OF (?:DRAWINGS|SHEETS)\b|\b(?:DRAWING|SHEET) (?:SCHEDULE|LIST)\b", text, re.I) or re.match(r"\s*\d{1,2}[.)]\s", text) or re.search(r"\bGLA(?:ZING|SS) SCHEDULE\b|\bGLASS TYPES?\b", text, re.I):
            continue                # a numbered note that speaks of a schedule; a list of kinds of glass, which is not counted
        if any(re.fullmatch(r"[A-Z]{1,2}[-.]?\d{1,2}[-.]?\d{1,2}[A-Z]?", ln[4].strip()) and abs(ln[1] - box[1]) < 4 and 0 < box[0] - ln[2] < 150 for ln in lines) \
                or re.match(r"\s*[A-Z]{1,2}\d{0,2}[-.]\d{1,3}[A-Z]?\s+[A-Z]", text) and re.search(r"\b(?:AND|&)\s*$|\bSCHEDULES\b", text) \
                or any(re.fullmatch(r"[A-Z]{1,2}-\d{3}[A-Z]?", ln[4].strip()) and abs(ln[1] - box[1]) < 4 and 0 < box[0] - ln[2] < 400 for ln in lines):
            continue                # a line in the list of sheets: A006 | FINISH LEGEND
        if kind == "material" and re.search(r"\bPLUMBING\b|\bPIPING\b|\bDUCT", text, re.I) and any(re.search(r"\bPIPES?\b|\bPIPING\b|\bFITTINGS\b", ln[4], re.I) for ln in _under(lines, box, 400)):
            continue                # which pipe goes where: PIPE, FITTINGS and JOINTS along the top
        if any(re.search(r"\b(?:REFER TO|SEE|PER|IN|ON|TO|THE|AND|WITH|BY)$", ln[4].strip(), re.I) and abs(ln[0] - box[0]) < 3 and -2 < box[1] - ln[3] < .6 * (box[3] - box[1]) for ln in lines):
            continue                # the end of a sentence: REFER TO | DOOR AND FRAME SCHEDULE
        if sum(1 for ln in lines if re.fullmatch(r"[A-Z]{1,2}-?\d{1,3}(?:\.\d{1,2})?[A-Z]?", ln[4].strip()) and 0 < ln[1] - box[3] < 5 * (box[3] - box[1]) and abs(ln[0] - box[0]) < 60
               and any(0 < q[0] - ln[2] < 150 and abs(q[1] - ln[1]) < 3 and re.search(r"\b(?:DETAILS?|PLANS?|SCHEDULES?|ELEVATIONS?|SECTIONS?|NOTES)\b", q[4], re.I) for q in lines)) >= 2:
            continue                # a group in the list of sheets: DOOR AND FINISH SCHEDULES over A-901 | DOOR SCHEDULE
        if kind == "door" and schedtable.egress([ln[4] for ln in _under(lines, box, 60)] + [text]):
            continue                # EXIT DOOR SCHEDULE on the life safety sheet
        if any(re.match(r"(?:NOT TO SCALE|N\.?T\.?S\.?\b|SCALE\b)", ln[4].strip(), re.I) and 0 <= ln[1] - box[3] < 2.5 * (box[3] - box[1]) and ln[0] < box[2] and ln[2] > box[0] - 30 for ln in lines):
            continue                # the name under a detail
        # its place was taken by a table that carries another name on this sheet: rows of this one may stand under that name
        took = next((r for r in read if r["bbox"][0] < mid < r["bbox"][2] and r["bbox"][1] + 20 < box[1] < r["bbox"][3] - 20 and kind in BUY and re.search(r"SCHED", text, re.I)
                     and not set(re.findall(r"[A-Z]+", text.upper())) <= set(re.findall(r"[A-Z]+", (r.get("title") or "").upper()))        # TYPICAL UNIT SCHEDULE on a row of TYPICAL UNIT ROOM FINISH SCHEDULE
                     and any(_same(r.get("title") or "", o[1]) for o in named if o[0] is not box)), None)
        if took:
            put(text, kind, (took["bbox"][0], box[1] - 2, took["bbox"][2], took["bbox"][3]), why="inside")
            continue
        if re.fullmatch(r"SCHED(?:ULED?)?\.? (?:DOOR |FRAME |WINDOW |CLEAR |ROUGH )*(?:OPENING |OPNG\.? )?(?:WIDTH|HEIGHT|OPENING|SIZE)", text.strip(" ."), re.I):
            continue                # SCHED. DOOR WIDTH over a dimension line: as wide as the schedule says
        f = _frame(sh, box)
        if not f and kind in ("finish", "material") and re.search(r"FLOOR.*\b(?:LEGEND|KEY)\b", text, re.I):
            # patches of hatching and beside each the floor it stands for, without a code. Lettering beside hatching often comes out in pieces
            floors = [ln for ln in lines if 0 < ln[1] - box[3] < 25 * (box[3] - box[1]) and box[0] - 40 < ln[0] < box[0] + 260 and FLOORS.search(re.sub(r"\W+", "", ln[4]))]
            if len(floors) >= 3:
                put(text, kind, (box[0] - 2, box[1] - 2, max(ln[2] for ln in floors) + 2, max(ln[3] for ln in floors) + 2))
                continue
        if not f and re.fullmatch(r"SCHEDULED? (?!OF\b)[A-Z]+", text.strip(), re.I):
            continue                # SCHEDULE DOOR at the end of an arrow: a door as scheduled
        below = _under(lines, box)
        first = sorted(len(ln[4]) for ln in sorted(below, key=lambda q: q[1])[:9])
        if kind in (*BUY, "finish", "material") and re.search(r"SCHED", text, re.I) and (at := schedpic.under(box, pics)):
            put(text, kind, (min(at[0], box[0]) - 2, box[1] - 2, max(at[2], box[2]) + 2, at[3] + 2))
            continue                # pasted in as a picture, and nothing came of it
        noted = f and any(re.match(r"NOTES?\b", ln[4].strip(), re.I) for ln in below[:2]) and sum(1 for ln in lines if f[0] < ln[0] < f[2] and box[3] < ln[1] < f[3] and _headword(ln[4])) >= 3      # the notes stand first, the table under them
        if not first or first[len(first) // 2] > 45 and not noted:
            continue                # a paragraph under a heading, not the boxes of a table
        if f:                       # no further down than the next table that was read
            stop = min((b[1] - 2 for b in have if b[1] > box[3] + 10 and b[0] < f[2] and b[2] > f[0]), default=f[3])
            f = (f[0], f[1], f[2], min(f[3], stop)) if min(f[3], stop) - box[3] > 15 else None
        if f:
            inside = [ln for ln in lines if f[0] < ln[0] < f[2] and box[3] < ln[1] < f[3]]
            if kind == "unsure" and kind_by_heads([ln[4] for ln in inside if _headword(ln[4])]) not in ("equipment", "plumbing", "lighting") and not sheet:
                continue            # a list of something else, such as electrical panels
            if kind != "unsure" or sum(1 for ln in inside if _headword(ln[4])) >= 2:
                put(text, "" if kind == "unsure" else kind, (min(f[0], box[0]) - 2, box[1] - 2, max(f[2], box[2]) + 2, f[3] + 2))
        elif long_ and kind in ("material", "finish") and (many := [ln for ln in lines if tc[0] < ln[0] < tc[2] and ln[1] > box[3] and schedtable.CARD.fullmatch(ln[4].strip())]) and len(many) >= 4:
            put(text, kind, (tc[0], box[1] - 2, tc[2], max(ln[3] for ln in many) + 2))
        elif len(below) >= 2 and (kind in BUY and (re.search(r"SCHED", text, re.I) or sum(1 for ln in below if _headword(ln[4])) >= 2)
                                  or kind in ("material", "finish") and (sum(1 for ln in below if re.match(r"[A-Z]{1,5}-?\d{1,2}[A-Z]?:?(?:\s+[A-Z]|$)", ln[4].strip())) >= 3 or _codes(lines, box) >= 4)):       # or a list of finish codes set out without boxes
            put(text, kind, (min(box[0], min(ln[0] for ln in below)) - 2, box[1] - 2, max(box[2], max(ln[2] for ln in below)) + 2, max(ln[3] for ln in below) + 2))
    for t in read:                  # a table whose ruled rows run on under the last row that was read
        b = t.get("bbox")
        if not b or t.get("kind") not in BUY or t.get("picture") or t.get("fix"):
            continue
        last, y, more, own, new = b[3], b[3], 0, {re.sub(r"\W+", "", e.get("mark") or "").upper() for e in t.get("entries") or ()}, 0
        while more < 40:
            c = sh.rules.cell(b[0] + 4, y + 3)
            if None in c or c[3] <= y + 1 or c[3] - c[1] > 60 or abs(c[0] - b[0]) > 6 or any(o is not b and o[1] - 3 < c[3] and o[3] > y + 2 and o[0] < b[2] and o[2] > b[0] for o in have):
                break
            said = schedgrid._text(sh.within(c[0], y, c[2], c[3]))
            if re.match(r"(?:GENERAL |SCHEDULE )?(?:NOTES?|REMARKS?|COMMENTS?)\b|\d{1,2}[.)] |[*(]", said, re.I) or len(said) > 40:
                break
            more += bool(said and _mark(said))
            new += bool(said and _mark(said) and re.search(r"\d", said) and (re.search(r"[A-Z]", said, re.I) or not any(re.search(r"[A-Z]", m) for m in own)) and re.sub(r"\W+", "", said).upper() not in own)
            y = c[3]
        if more >= 2 and new and y > last + 8:  # the same marks again are further figures for the rows that were read
            put(t.get("title") or "", t["kind"], (b[0], last, b[2], y + 2), True)
    for t in read:                  # the ruled rows counted again, without the reader
        b, E = t.get("bbox"), [e for e in t.get("entries") or () if e.get("at") and e.get("mark")]
        if not b or len(E) < 2 or t.get("kind") not in (*BUY, "finish", "material") or t.get("picture") or t.get("fix") or t.get("chart") or len({tuple(e["at"]) for e in E}) == 1:      # a table on its side: every mark in the one line
            continue
        top, end = min(e["at"][0] for e in E) - 1, max(e["at"][1] for e in E)
        xs = sorted(min(ws) for e in E if (ws := [w[0] for w in sh.within(b[0], e["at"][0] - 2, b[2], e["at"][1] + 2) if w[4] == e["mark"].split()[0]]))
        if len(xs) < .5 * len(E) or xs[int(.9 * (len(xs) - 1))] - xs[int(.1 * (len(xs) - 1))] > .25 * (b[2] - b[0]):   # none found, or set out in halves side by side
            continue
        x, y, boxes, bad = xs[len(xs) // 2] + 1, top, [], False
        while y < end and len(boxes) < 400:
            c = sh.rules.cell(x, y + 2)
            if None in c or c[3] <= y + 1:
                bad = True
                break
            boxes.append((c[1], c[3], schedgrid._text(sh.within(c[0], max(c[1], y - 1), c[2], c[3]))))
            y = c[3]
        known = {re.sub(r"\W+", "", e["mark"]).upper() for e in E}
        mid = sorted(q[1] - q[0] for q in boxes)[len(boxes) // 2] if boxes else 0
        full = [q for q in boxes if q[2] and _mark(q[2]) and (re.search(r"\d", q[2]) or re.sub(r"\W+", "", q[2]).upper() in known)     # not the name of a group of rows,
                and (q[1] - q[0] <= 4 * mid or re.sub(r"\W+", "", q[2]).upper() in known)]      # nor the open space under the table with a revision number in it
        if t.get("kind") == "finish":       # a room with a dash in every box has no finishes and is rightly not in the reading
            bare = lambda q: (lambda ws: sum(1 for w in ws if re.fullmatch(r"[-–—.]+", w[4])) >= 4 and sum(1 for w in ws if re.search(r"\w", w[4])) <= 5)(sh.within(b[0], q[0] + 1, b[2], q[1] - 1))
            def empty(q):           # nor has a room with nothing at all after its number and name
                a = sh.rules.cell(x, (q[0] + q[1]) / 2)
                n = sh.rules.cell(a[2] + 3, (q[0] + q[1]) / 2) if a[2] is not None else (None,)
                return None not in n and n[2] < b[2] - 60 and not sh.within(n[2], q[0] + 1, b[2], q[1] - 1)
            full = [q for q in full if re.sub(r"\W+", "", q[2]).upper() in known or not bare(q) and not empty(q)]
        if len(full) > len(E):              # a mark kept free on purpose: A-02 | NOT USED
            idle = lambda q: re.search(r"\bNOT USED\b|\bNOT IN USE\b", " ".join(w[4] for w in sorted(sh.within(b[0], q[0] + 1, b[2], q[1] - 1), key=lambda w: (round(w[1] / 4), w[0]))), re.I)
            full = [q for q in full if re.sub(r"\W+", "", q[2]).upper() in known or not idle(q)]
        if bad or len(full) < 2 or any(q[1] - q[0] > 260 for q in boxes):
            continue
        if abs(len(full) - len(E)) >= max(1, .1 * len(full)) and len(full) % len(E):     # a whole multiple: each mark stands in two boxes
            put(t.get("title") or "", t["kind"], (b[0], full[0][0], b[2], full[-1][1]), why=f"rows:{len(full)}:{len(E)}")
    slant = [(p, q) for d in drawings or () for it in d.get("items") or () if it[0] == "l" for p, q in [sorted((it[1], it[2]), key=lambda v: v.x)] if q.x - p.x > 60 and abs(q.y - p.y) > 12]
    for t in read if slant else ():  # crossed out: two long strokes through it that lean against each other
        b = t.get("bbox")
        if not b or not t.get("entries") or t.get("fix"):
            continue
        w = b[2] - b[0]
        on = [(p, q) for p, q in slant if q.x - p.x > .6 * w and p.x > b[0] - .15 * w and q.x < b[2] + .15 * w and b[1] - 12 < (p.y + q.y) / 2 < b[3] + 12 and min(p.y, q.y) > b[1] - 40 and max(p.y, q.y) < b[3] + 40]
        if any(q.y > p.y for p, q in on) and any(q.y < p.y for p, q in on):
            put(t.get("title") or "", t.get("kind") or "", (b[0], max(b[1], min(min(p.y, q.y) for p, q in on)), b[2], min(b[3], max(max(p.y, q.y) for p, q in on))), why="struck")
    return out[:16]
