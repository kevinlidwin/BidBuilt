"""Exact measurement from vector PDF drawings: scale, walls, room area tags, repeated symbols, schedules."""
import math, re
from collections import defaultdict

# ---------------- scale ----------------
_FT = r"(?:'|’|ft\.?|FT\.?)"
_IN = r"(?:\"|”|''|in\.?|IN\.?)"
SCALE_PATTERNS = [
    ("mixed", re.compile(r"(?<![\d/])([1-3])[ \t\u00a0-]+1\s*/\s*2\s*" + _IN + r"\s*=\s*1\s*" + _FT)),
    ("frac", re.compile(r"(?<![\d/])(\d{1,2})\s*/\s*(\d{1,2})\s*" + _IN + r"?\s*=\s*1\s*" + _FT)),
    ("whole", re.compile(r"(?<![\d/.])(\d(?:\.\d+)?)\s*" + _IN + r"\s*=\s*1\s*" + _FT)),
    ("eng", re.compile(r"(?<![\d/])1\s*" + _IN + r"\s*=\s*(\d{1,4})\s*" + _FT)),
    ("metric", re.compile(r"\b1\s*:\s*(\d{2,4})\b(?!\s*\(?\s*[HV]\s*:\s*[HV])")),             # 1:14 (H:V) is a slope
]

# a fraction set one digit over the other comes out as two pieces of text, with the space or line between them lost to it
STACKED = re.compile(r"(SCALE\s*[:=]?\s*)([13])\s+(2|4|8|16|32)\s*" + _IN + r"\s*=\s*(?=1\s*" + _FT + ")", re.I)
# the same with no "scale" before it: the upper digit stands alone on the line above, or first on the line
STACKED_BARE = re.compile(r"(^|\n)[ \t]*([13])(?:[ \t]*\n[ \t]*|[ \t]+)(2|4|8|16|32)\s*" + _IN + r"\s*=\s*(?=1\s*" + _FT + ")")
# and with the upper digit last on the line that names the drawing: "First Floor Plan 1", then 8" = 1'-0". Nothing is drawn at four
# inches to the foot or more, so the digit above belongs to the fraction
STACKED_END = re.compile(r"(?<=[ \t\u00a0])([13])[ \t]*\n[ \t]*(4|8|16|32)\s*" + _IN + r"\s*=\s*(?=1\s*" + _FT + ")")

# a scan often loses the foot mark: 1/4" = 1-0". Read as one foot only for a fraction that scales are drawn at
LOST = re.compile(r"(?<![\d/.-])(3/32|1/16|1/8|3/16|1/4|3/8|1/2|3/4)\s*" + _IN + r"\s*=\s*1\s*-\s*0+\s*(?:" + _IN + r")?(?![\d'/])")

# and it takes the equals sign for a dash or a wave, and the zero for a letter: 1/4"~1 '-o'
SMUDGED = re.compile(r"(?<!\d\s)(?<![\d/.'-])(3|1)\s?[/j]\s?(32|16|8|4|2)\s*(?:" + _IN + r"|')\s*[=~:-]{1,3}\s*1\s*['\u2019]\s*-\s*[0oO]+(?![\d/])")

# a fraction in one piece of type comes out with its bar lost: 14" = 1'-0". No drawing is at fourteen inches to the foot
BARLESS = re.compile(r"(?<![\d/.'-])(1|3)(4|8|16|32)\s*" + _IN + r"\s*=\s*(?=1\s*" + _FT + r"\s*-?\s*0)")

def scale_notes(text):
    """The different scale notes on a sheet: {(points per foot, label): times seen}."""
    found = defaultdict(int)
    text = STACKED.sub(lambda m: f'{m.group(1)}{m.group(2)}/{m.group(3)}" = ', text)
    text = STACKED_BARE.sub(lambda m: f'{m.group(1)}{m.group(2)}/{m.group(3)}" = ', text)
    text = STACKED_END.sub(lambda m: f'\n{m.group(1)}/{m.group(2)}" = ', text)
    text = BARLESS.sub(lambda m: f'{m.group(1)}/{m.group(2)}" = ', text)
    text = LOST.sub(lambda m: f"{m.group(1)}\" = 1'-0\"", text)
    text = SMUDGED.sub(lambda m: f"{m.group(1)}/{m.group(2)}\" = 1'-0\"", text)
    mixed = []      # 1 1/2" is read once, not again as 1/2"
    for kind, rx in SCALE_PATTERNS:
        for m in rx.finditer(text):
            if kind == "mixed":
                mixed.append(m.span())
                ppf, label = 72 * (int(m.group(1)) + 0.5), f'{m.group(1)} 1/2" = 1\'-0"'
            elif kind == "frac":
                if any(a <= m.start() < b for a, b in mixed):
                    continue
                a, b = int(m.group(1)), int(m.group(2))
                if not b or a / b > 3:
                    continue
                ppf, label = 72 * a / b, f'{a}/{b}" = 1\'-0"'
            elif kind == "whole":
                x = float(m.group(1))
                if not 0.25 <= x <= 3:
                    continue
                ppf, label = 72 * x, f'{m.group(1)}" = 1\'-0"'
            elif kind == "eng":
                n = int(m.group(1))
                if n <= 0:
                    continue
                ppf, label = 72 / n, f'1" = {n}\''
            else:
                n = int(m.group(1))
                if n < 10:
                    continue
                ppf, label = 304.8 / n * 72 / 25.4, f"1:{n}"
            found[(round(ppf, 4), label)] += 1
    return found

def detect_scale(text):
    """Return (points_per_foot, label) for the most frequent scale note on the sheet, or (None, None)."""
    found = scale_notes(text)
    if not found:
        return None, None
    (ppf, label), _ = max(found.items(), key=lambda kv: kv[1])
    return ppf, label

SCALE_CHOICES = {  # for the manual override drop-down
    '1/16" = 1\'-0"': 4.5, '1/8" = 1\'-0"': 9.0, '3/16" = 1\'-0"': 13.5, '1/4" = 1\'-0"': 18.0,
    '3/8" = 1\'-0"': 27.0, '1/2" = 1\'-0"': 36.0, '1" = 10\'': 7.2, '1" = 20\'': 3.6, "1:50": 304.8 / 50 * 72 / 25.4,
    "1:100": 304.8 / 100 * 72 / 25.4,
}

# ---------------- page frame ----------------
def upright(page):
    """The page with its turn built in, looking the same. A PDF page can be stored sideways with a note to turn it when
    shown; PyMuPDF then gives lines and words in the sideways frame but the page size in the turned one, and every
    position on the sheet is wrong. Returns the page to read from now on. Nothing is written to the file."""
    if not page.rotation:
        return page
    import pymupdf
    box = page.mediabox
    if page.cropbox == box and abs(box.x0) + abs(box.y0) < 0.01 and hasattr(page, "remove_rotation"):
        page.remove_rotation()
        return page
    turn, doc = page.rotation, pymupdf.open()
    new = doc.new_page(width=page.rect.width, height=page.rect.height)
    page.set_rotation(0)
    new.show_pdf_page(new.rect, page.parent, page.number, rotate=-turn)
    new._own_doc = doc          # keeps the copy open for as long as its page is used
    return new

# ---------------- line segments ----------------
def _segments(drawings, page_rect, ppf=None, exclude=(), thin=False):
    """thin: also keep short rectangles as thin as a wall, the pieces between doors."""
    W, H = page_rect.width, page_rect.height
    margin = 0.025 * min(W, H)
    out = []
    def add(a, b, w):
        x0, y0, x1, y1 = a.x, a.y, b.x, b.y
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1e-6:
            return
        # sheet borders and title-block frames
        if (abs(y1 - y0) < 0.02 * L and L > 0.85 * W) or (abs(x1 - x0) < 0.02 * L and L > 0.85 * H):
            return
        if max(x0, x1) < margin or min(x0, x1) > W - margin or max(y0, y1) < margin or min(y0, y1) > H - margin:
            return
        out.append((x0, y0, x1, y1, w or 0.0))
    for d in drawings:
        w = d.get("width") or 0.0
        r = d["rect"]
        if any(b[0] <= r.x0 and r.x1 <= b[2] and b[1] <= r.y0 and r.y1 <= b[3] for b in exclude):
            continue
        for it in d["items"]:
            t = it[0]
            if ppf and t in ("re", "qu"):
                rr = it[1].rect if t == "qu" else it[1]
                piece = thin and 3.5 / 12 * ppf <= min(rr.width, rr.height) <= 14 / 12 * ppf
                if max(rr.width, rr.height) < 8 * ppf and not piece:   # fixtures, devices, table cells: not walls
                    continue
            if t == "l":
                add(it[1], it[2], w)
            elif t == "re":
                r = it[1]
                pts = [r.tl, r.tr, r.br, r.bl]
                for i in range(4):
                    add(pts[i], pts[(i + 1) % 4], w)
            elif t == "qu":
                q = it[1]
                pts = [q.ul, q.ur, q.lr, q.ll]
                for i in range(4):
                    add(pts[i], pts[(i + 1) % 4], w)
    return out

def _orthogonal(segs, min_len):
    hz, vt = [], []
    for x0, y0, x1, y1, w in segs:
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        L = math.hypot(dx, dy)
        if L < min_len:
            continue
        if dy <= 0.02 * L:
            hz.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
        elif dx <= 0.02 * L:
            vt.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))
    return hz, vt

def _pair_walls(lines, tmin, tmax, min_overlap):
    """lines: (c, a, b) with c the constant coordinate. Pair each line with the parallel lines that sit a wall
    thickness away, nearest first. A long face often stands opposite several shorter ones (one per room behind it),
    so every stretch still unpaired goes to the next nearest. Returns wall pieces (center, a, b, thickness)."""
    lines.sort()
    pieces = []
    n = len(lines)
    for i in range(n):
        c, a, b = lines[i]
        near = []
        j = i + 1
        while j < n and lines[j][0] - c <= tmax:
            c2, a2, b2 = lines[j]
            if c2 - c >= tmin and min(b, b2) - max(a, a2) >= min_overlap:
                near.append((c2 - c, max(a, a2), min(b, b2)))
            j += 1
        left = [(a, b)]
        for d, lo, hi in sorted(near):
            rest = []
            for p, q in left:
                u, v = max(p, lo), min(q, hi)
                if v - u < min_overlap:
                    rest.append((p, q))
                    continue
                pieces.append((c + d / 2, u, v, d))
                rest += [r for r in ((p, u), (v, q)) if r[1] - r[0] >= min_overlap]
            left = rest
            if not left:
                break
    return pieces

def _merge(pieces, tol, gap):
    """Union collinear wall pieces so a wall drawn with extra lines is counted once."""
    pieces.sort()
    groups, cur = [], []
    for p in pieces:
        if cur and p[0] - cur[-1][0] > tol:
            groups.append(cur)
            cur = []
        cur.append(p)
    if cur:
        groups.append(cur)
    walls = []
    for g in groups:
        iv = sorted((x[1], x[2], x[3], x[0]) for x in g)
        a, b, ts, cs = iv[0][0], iv[0][1], [iv[0][2]], [iv[0][3]]
        for a2, b2, t2, c2 in iv[1:]:
            if a2 <= b + gap:
                b = max(b, b2); ts.append(t2); cs.append(c2)
            else:
                walls.append((sorted(cs)[len(cs) // 2], a, b, sorted(ts)[len(ts) // 2]))
                a, b, ts, cs = a2, b2, [t2], [c2]
        walls.append((sorted(cs)[len(cs) // 2], a, b, sorted(ts)[len(ts) // 2]))
    return walls

def _drop_grids(walls, ppf):
    """Three or more parallel 'walls' with identical extents are table rows or a title block, not walls."""
    key = defaultdict(list)
    for i, w in enumerate(walls):
        key[(round(w[1] / (0.5 * ppf)), round(w[2] / (0.5 * ppf)))].append(i)
    bad = set()
    for v in key.values():
        v = sorted(v, key=lambda i: walls[i][0])
        run = [v[0]]
        for i in v[1:] + [None]:
            if i is not None and walls[i][0] - walls[run[-1]][0] < 3 * ppf:
                run.append(i)
                continue
            if len(run) >= 3:
                bad.update(run)
            if i is not None:
                run = [i]
    return [w for i, w in enumerate(walls) if i not in bad]

def wall_type(thick_in):
    if 3.5 <= thick_in < 5.75:
        return "PART-362-2S"
    if 5.75 <= thick_in <= 8.0:
        return "PART-600-2S"
    if thick_in > 8.0:
        return "EXISTING"   # masonry / exterior / existing: reported, not priced
    return None

def drop_leaves(segs, swings, ppf):
    """Lines without the open door leaves: a leaf runs along one side of its swing's box, for the whole side."""
    e, out = 0.25 * ppf, []
    for s in segs:
        x0, y0, x1, y1 = min(s[0], s[2]), min(s[1], s[3]), max(s[0], s[2]), max(s[1], s[3])
        leaf = max(x1 - x0, y1 - y0) < 5.5 * ppf and any(
            (x1 - x0 < e and min(abs(x0 - b[0]), abs(x1 - b[2])) < e and abs(y0 - b[1]) < e and abs(y1 - b[3]) < e)
            or (y1 - y0 < e and min(abs(y0 - b[1]), abs(y1 - b[3])) < e and abs(x0 - b[0]) < e and abs(x1 - b[2]) < e) for b in swings)
        if not leaf:
            out.append(s)
    return out

def detect_walls(drawings, page_rect, ppf, exclude=(), min_ft=1.5, max_in=14, swings=()):
    """min_ft: shortest wall kept. The room finder asks for shorter and thicker pieces than the takeoff counts."""
    segs = _segments(drawings, page_rect, ppf, exclude, thin=min_ft < 1)
    if swings:
        segs = drop_leaves(segs, swings, ppf)
    hz, vt = _orthogonal(segs, min_ft * ppf)
    tmin, tmax = 3.5 / 12 * ppf, max_in / 12 * ppf
    walls = []
    for orient, lines in (("h", hz), ("v", vt)):
        pieces = _pair_walls(lines, tmin, tmax, min(1.0, min_ft) * ppf)
        for c, a, b, t in _drop_grids(_merge(pieces, 2 / 12 * ppf, 3 / 12 * ppf), ppf):
            L_ft = (b - a) / ppf
            t_in = t / ppf * 12
            code = wall_type(t_in)
            if code and L_ft >= min_ft:
                walls.append({"o": orient, "c": c, "a": a, "b": b, "len_ft": round(L_ft, 2),
                              "thick_in": round(t_in, 2), "code": code})
    return walls

# ---------------- room / area tags ----------------
AREA_RX = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{2,6})(?:\.\d+)?\s*(?:SF|S\.F\.|SQ\.?\s?FT\.?|sq\.?\s?ft)\b", re.I)

NOT_FLOOR = re.compile(r"\b(?:WALLS?|FACES?|PARTITIONS?|CEILINGS?|GWB|BOARD|PAINT\w*|ROOF\w*|GLASS|GLAZING|LOT|SITE|IMPERVIOUS)\b", re.I)

def area_tags(blocks):
    rooms, gross = [], []
    for b in blocks:
        text = b[4].strip()
        for m in AREA_RX.finditer(text):
            v = float(m.group(1).replace(",", ""))
            label = text[:m.start()].strip().replace("\n", " ")[-40:]
            if NOT_FLOOR.search(label):         # "wall faces gross 4,400 SF" is not the size of the building
                continue
            if re.search(r"gross|total|leasable|tenant area|GLA|building area", text, re.I):
                gross.append(v)
            elif 15 <= v <= 50000:
                rooms.append({"name": label or "Room", "sf": v, "bbox": list(b[:4])})
    return rooms, (max(gross) if gross else None)

# ---------------- repeated symbols ----------------
def symbol_clusters(drawings, ppf, min_count=3):
    """Group identical small closed shapes (fixtures, devices, diffusers) by a scale-independent signature."""
    groups = defaultdict(list)
    for d in drawings:
        r = d["rect"]
        w, h = r.width / ppf, r.height / ppf
        big, small = max(w, h), min(w, h)
        if not (0.3 <= big <= 8.0 and small >= 0.15):
            continue
        types = "".join(it[0] for it in d["items"])
        if types in ("l",) or len(types) > 40:
            continue
        sig = f"{types}|{round(big * 8) / 8:.3f}x{round(small * 8) / 8:.3f}|{'F' if d.get('fill') else 'S'}"
        groups[sig].append([round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)])
    out = []
    for sig, boxes in groups.items():
        # the same path drawn twice (fill + stroke) at one spot is one symbol
        uniq = {tuple(round(v / 2) for v in b): b for b in boxes}
        boxes = list(uniq.values())
        if min_count <= len(boxes) <= 3000:
            dims = sig.split("|")[1]
            shape = sig.split("|")[0]
            kind = "circle" if set(shape) == {"c"} else ("rectangle" if shape in ("re", "llll", "qu") else "symbol")
            out.append({"signature": sig, "count": len(boxes), "dims_ft": dims, "shape": kind, "boxes": boxes})
    out.sort(key=lambda x: -x["count"])
    for i, c in enumerate(out):
        c["id"] = f"S{i + 1}"
    return out[:40]

# ---------------- schedules ----------------
SCHED_KIND = [
    ("door", re.compile(r"door\s+schedule", re.I)),
    ("plumbing", re.compile(r"plumbing\s+fixture|fixture\s+schedule.*plumb", re.I)),
    ("lighting", re.compile(r"(light|lighting|luminaire)\s+(fixture\s+)?schedule", re.I)),
    ("equipment", re.compile(r"(mechanical|hvac|equipment)\s+schedule|diffuser\s+schedule|grille", re.I)),
]

class _TextIndex:
    """Text inside a rectangle, read the way Page.get_textbox reads it (characters that overlap the rectangle, lines joined
    by newlines), from one extraction of the page. get_textbox scans every character of the page on each call, which takes
    minutes on a sheet whose tables have hundreds of cells."""

    def __init__(self, page):
        self.lines = []
        for b in page.get_textpage().extractRAWDICT()["blocks"]:
            if b.get("type", 0) != 0:
                continue
            for ln in b["lines"]:
                chars = [(*ch["bbox"], ch["c"]) for sp in ln["spans"] for ch in sp["chars"]]
                if chars:
                    self.lines.append((min(c[0] for c in chars), min(c[1] for c in chars), max(c[2] for c in chars),
                                       max(c[3] for c in chars), chars))

    def text(self, r):
        ax0, ay0, ax1, ay1 = r[0], r[1], r[2], r[3]
        out, need = [], False
        for lx0, ly0, lx1, ly1, chars in self.lines:
            if ax0 >= lx1 or ay0 >= ly1 or ax1 <= lx0 or ay1 <= ly0:
                continue
            had = False
            for x0, y0, x1, y1, c in chars:
                if not (ax0 >= x1 or ay0 >= y1 or ax1 <= x0 or ay1 <= y0):
                    if need:
                        out.append("\n")
                        need = False
                    out.append(c)
                    had = True
            if had:
                need = True
        return "".join(out)


def _may_name_schedule(text):
    """Whether text holds the words of any SCHED_KIND heading, in whatever order they were lettered."""
    t = text.lower()
    has = lambda *words: any(w in t for w in words)     # noqa: E731
    return has("grille") or has("plumbing") and has("fixture") or has("schedule") and has("door", "plumb", "light", "luminaire", "mechanical", "hvac", "equipment", "diffuser")

def _find_tables(page, worth=None):
    """PyMuPDF's table finder misses tables on large sheets, so search overlapping tiles and map back.
    worth(text): when given, a tile is searched only if its text (and the 40 points above it) passes; the search takes
    seconds on each tile of a busy sheet."""
    import pymupdf
    W, H = page.rect.width, page.rect.height
    tw, th = min(W, 1200), min(H, 900)
    xs = sorted({min(x, W - tw) for x in range(0, int(W), 600)})
    ys = sorted({min(y, H - th) for y in range(0, int(H), 450)})
    src = page.parent
    found = []
    index = _TextIndex(page)
    for x in xs:
        for y in ys:
            clip = pymupdf.Rect(x, y, x + tw, y + th)
            if worth and not worth(index.text((x, y - 45, x + tw, y + th))):
                continue
            tmp = pymupdf.open()
            tp = tmp.new_page(width=tw, height=th)
            tp.show_pdf_page(tp.rect, src, page.number, clip=clip)
            try:
                tabs = tp.find_tables().tables
            except Exception:
                tabs = []
            for t in tabs:
                bb = pymupdf.Rect(t.bbox) + (x, y, x, y)
                rows = []
                for r in t.rows:
                    rows.append([(index.text(pymupdf.Rect(c) + (x, y, x, y)) or "").strip() if c else "" for c in r.cells])
                found.append((bb, rows))
            tmp.close()
    # keep the largest copy of each table
    found.sort(key=lambda f: -f[0].get_area())
    keep = []
    for bb, rows in found:
        if not any(abs(bb & k[0]) > 0.5 * abs(bb) for k in keep):
            keep.append((bb, rows))
    return keep

def read_schedules(page):
    import pymupdf
    out = []
    try:
        tabs = _find_tables(page, _may_name_schedule)
    except Exception:
        return out
    for bb, rows in tabs:
        rows = [[c.replace("\n", " ").strip() for c in r] for r in rows]
        if len(rows) < 2:
            continue
        x0, y0, x1, y1 = bb
        above = page.get_textbox(pymupdf.Rect(x0, max(0, y0 - 40), x1, y0)) or ""
        header_text = above + " " + " ".join(rows[0]) + " " + " ".join(rows[1] if len(rows) > 1 else [])
        kind = next((k for k, rx in SCHED_KIND if rx.search(header_text)), None)
        if not kind:
            continue
        # find header row: first row containing MARK / TYPE / NO / TAG
        hi = next((i for i, r in enumerate(rows[:4]) if any(re.fullmatch(r"(mark|type|no\.?|tag|symbol|door\s*no\.?|number)", c, re.I) for c in r)), 0)
        head = [c.lower() for c in rows[hi]]
        mark_i = next((i for i, c in enumerate(head) if re.search(r"mark|type|tag|no|number|symbol", c)), 0)
        desc_i = next((i for i, c in enumerate(head) if re.search(r"desc|fixture|manufacturer|model|material|remarks", c)), min(1, len(head) - 1))
        qty_i = next((i for i, c in enumerate(head) if re.fullmatch(r"(qty|quantity|count)\.?", c)), None)
        mat_i = next((i for i, c in enumerate(head) if re.search(r"mat|matl|construction", c)), None)
        entries = []
        for r in rows[hi + 1:]:
            if not any(r) or len(r) <= mark_i:
                continue
            mark = r[mark_i].replace("\n", " ").strip()
            if not mark or len(mark) > 12:
                continue
            entries.append({"mark": mark, "desc": " ".join(c.replace("\n", " ") for c in r if c)[:160],
                            "qty": _num(r[qty_i]) if qty_i is not None and qty_i < len(r) else None,
                            "material": r[mat_i] if mat_i is not None and mat_i < len(r) else ""})
        if entries:
            out.append({"kind": kind, "bbox": [x0, y0, x1, y1], "entries": entries})
    return out

def _num(s):
    m = re.search(r"\d+(?:\.\d+)?", s or "")
    return float(m.group()) if m else None

def count_marks(words, marks, exclude_boxes):
    """Count stand-alone occurrences of schedule marks (e.g. 'WC-1', 'A2') on a sheet, outside the schedule tables."""
    want = {m for m in marks if len(m) >= 2}   # single letters are too ambiguous to count from text
    counts = defaultdict(int)
    for w in words:
        x0, y0, x1, y1, tok = w[0], w[1], w[2], w[3], w[4].strip(".,;:()[]")
        if tok in want and not any(b[0] <= x0 <= b[2] and b[1] <= y0 <= b[3] for b in exclude_boxes):
            counts[tok] += 1
    return dict(counts)
