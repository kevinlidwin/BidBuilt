"""Retaining walls the way highway and site engineers often draw them: a wall "envelope" with a station and an elevation written at
every break of the top and of the bottom line, a table of elevations by station, a schedule set out without ruled lines, and
statements such as "WALLS A, B AND B-2 ARE SOLDIER PILE WALLS". walls.py reads the other ways and puts everything together.

Lettering may run along any side of the sheet, so nothing here depends on which way is up: of two elevations at one station the
higher is the top of the wall."""
import math
import re
from collections import defaultdict

N = r"(\d{1,3}[A-Z]?|[A-Z])(-?\d{1,2})?"
NAMED = re.compile(r"(?<!WING )\bWALLS?\s+NO(?:S?\.\s*|S?\s+)" + N + r"\b(?!\.\d)", re.I)
QUOTED = re.compile(r"\bWALLS?\s*['‘’\"“”]([A-Z]\d?|\d{1,2})['‘’\"“”]", re.I)
MORE = re.compile(r"\s*(?:,|/|&|\bAND\b)+\s*(?:AND\s+)?(?:NO\.?\s*" + N + r"\b|['‘’\"“”]([A-Z]\d?|\d{1,2})['‘’\"“”])", re.I)
STA = re.compile(r"(?:-\s?([A-Z]{1,4}\d{0,3}[A-Z]?)\s?-)?\s*(?:STA\.?)?\s*(\d{1,4})\s*\+\s*(\d{2}(?:\.\d+)?)", re.I)
ELEV = re.compile(r"^\W*(?:EL|ELEV)\b\.?\s*[=:]?\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,5}(?:\.\d+)?)\s*(?:'|’|FT\.?)?\s*$", re.I)
WALL_LINE = re.compile(r"^(?:RW|RET|WALL|W)\w*$", re.I)              # an alignment that follows the wall itself, not the road
PLAIN_END = re.compile(r"(?:BEGIN|START|END)\s+(?:OF\s+)?(?:PROP(?:OSED|\.)?\s*|NEW\s+)?(?:[A-Z]+\s+){0,3}RETAINING\s+WALL$", re.I)      # a sheet's one wall needs no number
SF = re.compile(r"^[\s*]*(\d{1,3}(?:,\d{3})*|\d+)\s*(?:SF|S\.F\.|SQ\.?\s*FT\.?|SQUARE\s+FEET)[\s*]*$", re.I)


def ids(text, quoted=False):
    """Walls named by number or letter ("WALL NO. B-2", "WALLS NO. A, NO. B AND NO. C"), and in quotes when asked."""
    out = []
    for rx in (NAMED, QUOTED) if quoted else (NAMED,):
        for m in rx.finditer(text or ""):
            out.append("RW-" + "".join(g or "" for g in m.groups()).upper())
            at = m.end()
            while True:
                k = MORE.match(text, at)
                if not k:
                    break
                out.append("RW-" + ((k.group(1) or "") + (k.group(2) or "") or k.group(3)).upper())
                at = k.end()
    return list(dict.fromkeys(out))


def _lines(page):
    """Straight lines of lettering, measured along the way they are written: (down the lines, start, end, height, way, text, box)."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"]).strip()
            dx, dy = l["dir"]
            if not t or max(abs(dx), abs(dy)) < 0.985:
                continue
            x0, y0, x1, y1 = l["bbox"]
            if abs(dx) > abs(dy):
                way, down, a, z, h = ("E", y0, x0, x1, y1 - y0) if dx > 0 else ("W", -y1, -x1, -x0, y1 - y0)
            else:
                way, down, a, z, h = ("S", -x1, y0, y1, x1 - x0) if dy > 0 else ("N", x0, -y1, -y0, x1 - x0)
            out.append({"down": down, "a": a, "z": z, "h": h, "way": way, "t": t, "box": (x0, y0, x1, y1)})
    return out


def _stacks(lines):
    """Labels of several lines: written the same way, one close under the other."""
    out = []
    for l in sorted(lines, key=lambda l: (l["way"], l["down"], l["a"])):
        best = None
        for s in out:
            e = s[-1]
            if e["way"] != l["way"]:
                continue
            gap = l["down"] - e["down"] - e["h"]
            over = min(e["z"], l["z"]) - max(e["a"], l["a"])
            if -0.35 * l["h"] <= gap <= 0.95 * max(l["h"], e["h"]) and l["down"] > e["down"] and over > 0.3 * min(e["z"] - e["a"], l["z"] - l["a"]):
                if best is None or gap < best[0]:
                    best = (gap, s)
        if best:
            best[1].append(l)
        else:
            out.append([l])
    return out


def _mid(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def _at(line, s):
    """Height of a broken line at a station."""
    for (s0, e0), (s1, e1) in zip(line, line[1:]):
        if s0 <= s <= s1:
            return e0 + (e1 - e0) * ((s - s0) / (s1 - s0) if s1 > s0 else 0)
    return None


def _pairs(points):
    """Top and bottom of a wall at every station, from labels that each give one elevation: [(station, top, bottom)]."""
    by = []
    for s, e in sorted(points):
        if by and s - by[-1][0] < 1.0:                       # the two ends of one end line, labelled a few inches apart
            if all(abs(e - x) > 0.02 for x in by[-1][1]):
                by[-1][1].append(e)
        else:
            by.append([s, [e]])
    two = [(s, max(v), min(v)) for s, v in by if len(v) >= 2]
    if not two or len(by) < 2:
        return []
    top, bot = [(s, t) for s, t, _ in two], [(s, b) for s, _, b in two]
    ends = (by[0][0], by[-1][0])
    for s, v in by:                                          # the wall runs out where the end carries one elevation
        if len(v) == 1 and s in ends:
            top.append((s, v[0]))
            bot.append((s, v[0]))
    top.sort()
    bot.sort()
    for s, v in by:                                          # one label only between the ends: it belongs to the nearer line
        if len(v) == 1 and s not in ends:
            t, b = _at(top, s), _at(bot, s)
            if t is not None and b is not None:
                (top if abs(v[0] - t) <= abs(v[0] - b) else bot).append((s, v[0]))
    top.sort()
    bot.sort()
    return [(round(s, 2), round(_at(top, s), 2), round(_at(bot, s), 2)) for s, _ in by]


def envelopes(page):
    """Walls drawn as an envelope. [{id or None, line, points: [[station, top, bottom, height]], boxes}]; id None = the sheet names no wall."""
    lines = _lines(page)
    if sum(1 for l in lines if ELEV.match(l["t"])) < 3:
        return []
    pts, names = defaultdict(list), defaultdict(list)
    for st in _stacks(lines):
        els = [(i, float(m.group(1).replace(",", ""))) for i, l in enumerate(st) for m in [ELEV.match(l["t"])] if m]
        sts = []
        for i, l in enumerate(st):
            for m in STA.finditer(l["t"]):
                sts.append((i, (m.group(1) or "").upper(), int(m.group(2)) * 100 + float(m.group(3))))
        for w in ids(" ".join(l["t"] for l in st)):
            for _, al, _ in sts:
                if WALL_LINE.match(al):
                    names[al].append(w)
        for i, e in els:
            c = [s for s in sts if WALL_LINE.match(s[1])] or sts
            if c:
                s = min(c, key=lambda s: abs(s[0] - i))
                pts[s[1]].append((s[2], e, st[i]["box"]))
    titles = [(w, _mid(l["box"])) for l in lines if re.search(r"ENVELOPE|PROFILE|ELEVATION", l["t"], re.I) for w in ids(l["t"])[:1]]
    out = []
    for al, P in pts.items():
        parts = {None: P}
        if not WALL_LINE.match(al) and len({w for w, _ in titles}) > 1:            # several walls on the road's stationing: by the nearest title
            parts = defaultdict(list)
            for x in P:
                c = _mid(x[2])
                parts[min(titles, key=lambda t: (t[1][0] - c[0]) ** 2 + (t[1][1] - c[1]) ** 2)[0]].append(x)
        for wid, Q in parts.items():
            pr = _pairs([(s, e) for s, e, _ in Q])
            if len(pr) < 2 or not any(t - b > 0.5 for _, t, b in pr) or any(t - b > 90 for _, t, b in pr):
                continue
            if wid is None and names.get(al):
                wid = max(set(names[al]), key=names[al].count)
            if wid is None and titles:
                n = len(Q)
                c = (sum(_mid(x[2])[0] for x in Q) / n, sum(_mid(x[2])[1] for x in Q) / n)
                wid = min(titles, key=lambda t: (t[1][0] - c[0]) ** 2 + (t[1][1] - c[1]) ** 2)[0]
            out.append({"id": wid, "line": al, "points": [[s, t, b, round(t - b, 2)] for s, t, b in pr], "boxes": [x[2] for x in Q]})
    pad = any(re.search(r"TOP\s+OF\s+(?:LEVELING\s+PAD|FOOTING)", l["t"], re.I) for l in lines) and not any(re.search(r"BOTTOM\s+OF\s+WALL", l["t"], re.I) for l in lines)
    ground = any(re.search(r"FINISH\w*\s+GRADE", l["t"], re.I) for l in lines)
    deeper = [float(m.group(1).replace(",", "")) for l in lines for m in [re.match(r"^ELEVATION\s*=\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,5}(?:\.\d+)?)\s*['’]?$", l["t"], re.I)] if m]
    for e in out:                                                                 # the lower line is the foundation, not the ground, unless the foundation has its own elevation under it
        own = ground and any(0.5 < e["points"][i][2] - v < 6 for v in deeper for i in (0, -1))
        e["buried"] = pad and not own
    return out


def station_table(rows, pad=False):
    """A ruled table with a station on every line, the top of the wall and the ground in front of it: [[station, top, ground, height]].
    pad: the table gives the foundation (TOP OF LEVELING PAD) instead of the ground, so the height includes the buried part."""
    def cell(c):
        return re.sub(r"\s+", " ", c or "").strip()
    at = next((i for i, r in enumerate(rows) if len(r) >= 3 and re.fullmatch(r"\d{1,4}\s*\+\s*\d{2}(?:\.\d+)?", cell(r[0]))), None)
    if not at:
        return []
    head = [" ".join(cell(r[j]) for r in rows[:at] if j < len(r)) for j in range(len(rows[at]))]
    top = next((j for j, h in enumerate(head) if re.search(r"TOP\s+OF\s+(?:RETAINING\s+)?WALL|\bT\.?O?\.?W\b", h, re.I) and not re.search(r"NAIL", h, re.I)), None)
    ground = r"TOP\s+OF\s+(?:LEVELING\s*PAD|FOOTING)" if pad else r"FINISH\w*\s+GRADE|BOTTOM\s+OF\s+WALL|\bB\.?O?\.?W\b|GRADE\s+(?:AT|IN)\s+FRONT"
    low = next((j for j, h in enumerate(head) if re.search(ground, h, re.I)), None)
    if top is None or low is None:
        return []
    out = []
    for r in rows[at:]:
        m = re.fullmatch(r"(\d{1,4})\s*\+\s*(\d{2}(?:\.\d+)?)", cell(r[0]))
        try:
            t, b = (float(cell(r[j]).replace(",", "").rstrip("'")) for j in (top, low))
        except (ValueError, IndexError):
            continue
        if m and -0.01 <= t - b < 90:
            out.append([int(m.group(1)) * 100 + float(m.group(2)), t, b, round(t - b, 2)])
    return sorted(out) if len(out) >= 2 else []


def pictured_stations(page, td):
    """The rows of a table of elevations by station that was pasted in as a picture, read by the letter reader cell by cell; [] when there is none."""
    import numpy as np
    import pymupdf
    import schedpic
    W, H, spots = page.rect.width, page.rect.height, []
    for i in sorted(page.get_image_info(), key=lambda i: (round(i["bbox"][0]), i["bbox"][1]))[:60]:
        b = pymupdf.Rect(i["bbox"]) & page.rect
        if b.is_empty:
            continue
        if spots and abs(spots[-1].y1 - b.y0) < 1.5 and abs(spots[-1].x0 - b.x0) < 3 and abs(spots[-1].x1 - b.x1) < 3:      # stored in strips
            spots[-1] |= b
        else:
            spots.append(b)
    for b in sorted((b for b in spots if 0.12 * W < b.width < 0.9 * W and b.height > 0.06 * H), key=lambda b: -b.width * b.height)[:3]:
        if not td or len(page.get_text("words", clip=b)) > 15:
            continue
        dpi = max(100, min(250, int((20e6 * 72 * 72 / (b.width * b.height)) ** 0.5)))
        k, pix = 72 / dpi, page.get_pixmap(dpi=dpi, clip=b, colorspace=pymupdf.csGRAY, alpha=False)
        g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()
        level, up = schedpic._rules(g < 150, int(0.3 * g.shape[1])), schedpic._rules((g < 150).T, int(0.3 * g.shape[0]))
        merge = lambda v: [x for i, x in enumerate(v) if not i or x - v[i - 1] > 6]
        ys, xs = merge(sorted(y for y, *_ in level)), merge(sorted(x for x, *_ in up))
        if len(ys) < 4 or not 3 <= len(xs) <= 16:
            continue
        words = schedpic._wiped(g.copy(), level, up, tuple(b), b, k, dpi, td)
        rows = [[""] * (len(xs) - 1) for _ in ys[1:]]
        place = lambda v, at: next((i for i in range(len(at) - 1) if at[i] <= v < at[i + 1]), None)
        for w in sorted(words, key=lambda w: (round(w[1]), w[0])):
            r, c = place(((w[1] + w[3]) / 2 - b.y0) / k, ys), place(((w[0] + w[2]) / 2 - b.x0) / k, xs)
            if r is not None and c is not None:
                rows[r][c] = (rows[r][c] + " " + w[4]).strip()
        first = next((i for i, r in enumerate(rows) if re.fullmatch(r"\d{1,4}\s*\+\s*\d{2}(?:\.\d+)?", r[0])), None)
        if not first:
            continue
        for c in range(len(xs) - 1):                                               # headings of two lines in a tight cell: each on its own, with room around it
            cell = g[int(ys[first - 1]) + 4:int(ys[first]) - 3, int(xs[c]) + 4:int(xs[c + 1]) - 3]
            if min(cell.shape) < 12:
                continue
            cell = np.ascontiguousarray(np.pad(cell, 40, constant_values=255))
            clean = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(pymupdf.csGRAY, cell.shape[1], cell.shape[0], cell.tobytes(), False))
            clean.set_dpi(dpi, dpi)
            rows[first - 1][c] = re.sub(r"\s+", " ", pymupdf.open("pdf", clean.pdfocr_tobytes(language="eng", tessdata=td))[0].get_text()).strip()
        return rows[first - 1:]
    return []


def lone(page):
    """The one wall of a sheet that gives it no number: its ends are labeled BEGIN and END RETAINING WALL. {length, from, height, to}, or None.
    The length is the dimension written between the labels, else the stations under them. The height is from the one elevation of its
    top (coping, wall) down to the one elevation of its bottom (panel, leveling pad)."""
    lines, ends = _lines(page), {}
    both = [(l, t) for l in _slanted(page) for t in [l["t"].strip()] if PLAIN_END.match(t) and not re.search(r"\bEX(?:IST(?:ING)?)?\b", t, re.I)]
    for l, t in both:
        ends.setdefault("end" if t[:3].upper() == "END" else "begin", []).append(l)
    if sorted(ends) != ["begin", "end"] or any(len(v) > 1 for v in ends.values()):
        return None
    out, sta = {}, {}
    for kind, (l,) in ends.items():
        near = sorted((math.dist(l["at"], q["at"]), m) for q in _slanted(page) for m in [STA.search(q["t"])] if m and abs(q["at"][0] - l["at"][0]) < 6 * l["h"] + 20 and 0 < q["at"][1] - l["at"][1] < 6 * l["h"] + 6)
        if near:
            sta[kind] = int(near[0][1].group(2)) * 100 + float(near[0][1].group(3))
    a, b = ends["begin"][0]["at"], ends["end"][0]["at"]
    for q in lines:
        m = re.fullmatch(r"(?:\d+\s*(?:SPA\.?|SPACES?)\s*(?:@|AT)[^=]*=\s*)?(\d+)\s*'\s*-?\s*(?:(\d+(?:\.\d+)?)\s*\")?", q["t"].replace("’", "'").replace("”", '"'), re.I)
        x = (q["box"][0] + q["box"][2]) / 2
        if m and min(a[0], b[0]) < x < max(a[0], b[0]) and abs(a[1] - b[1]) < q["h"] and abs(q["box"][3] - a[1]) < 1.2 * q["h"]:
            out.update(length=int(m.group(1)) + float(m.group(2) or 0) / 12, **{"from": q["t"]})
    if "length" not in out and len(sta) == 2 and 3 < abs(sta["end"] - sta["begin"]) < 5000:
        out.update(length=round(abs(sta["end"] - sta["begin"]), 2), **{"from": "stations at its two ends"})
    tops, lows = set(), set()
    for st in _stacks(lines):
        t = re.sub(r"\s+", " ", " ".join(l["t"] for l in st))
        for m in re.finditer(r"\b(TOP|BOT(?:TOM|\.)?)\s+OF\s+((?:[A-Z.]+\s+){1,4}?)EL(?:EV)?\.?\s*[=:]?\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,5}\.\d+)", t, re.I):
            what, e = m.group(2).upper(), float(m.group(3).replace(",", ""))
            if m.group(1).upper() == "TOP" and re.search(r"COPING|WALL", what):
                tops.add(e)
            elif re.search(r"LEVELING PAD|FOOTING", what) and m.group(1).upper() == "TOP" or re.search(r"PANEL|WALL", what) and m.group(1).upper() != "TOP":
                lows.add(e)
    if len(tops) == 1 and len(lows) == 1 and 0.5 < min(tops) - min(lows) < 60:
        out.update(height=round(min(tops) - min(lows), 2), to=f"{min(tops):,.2f} to {min(lows):,.2f}")
    return out


def _slanted(page):
    """Every line of lettering whatever way it runs, with where it starts."""
    return [{"t": "".join(s["text"] for s in l["spans"]), "at": l["spans"][0]["origin"], "h": max(s["size"] for s in l["spans"])}
            for b in page.get_text("dict")["blocks"] for l in b.get("lines", []) if l["spans"]]


def open_stations(page, pad=False):
    """The same table read from the lettering alone: rows that start with a station, their figures under the headings above."""
    one = re.compile(r"(\d{1,4})\s*\+\s*(\d{2}(?:\.\d+)?)")
    lines, best = _lines(page), []
    for way in {l["way"] for l in lines}:
        L = [l for l in lines if l["way"] == way]
        first = [l for l in L if one.fullmatch(l["t"])]
        col = max(([m for m in first if abs((m["a"] + m["z"]) / 2 - (l["a"] + l["z"]) / 2) < 12] for l in first), key=len, default=[])
        if len(col) < 3:
            continue
        col.sort(key=lambda l: l["down"])
        top = col[0]
        rows = []
        for l in col:
            r = sorted((q for q in L if abs(q["down"] - l["down"]) < 0.6 * l["h"] and q["a"] > l["a"]), key=lambda q: q["a"])
            rows.append([l["t"]] + [q["t"] for q in r if re.fullmatch(r"[\d,]*\.?\d+\s*(?:[xX]\s*H|'|%)?", q["t"])])
        k = max(set(map(len, rows)), key=[len(r) for r in rows].count)
        if k < 4:
            continue
        cells = next(sorted((q for q in L if abs(q["down"] - l["down"]) < 0.6 * l["h"] and q["a"] > l["a"]), key=lambda q: q["a"]) for l, r in zip(col, rows) if len(r) == k)[:k - 1]
        mids = [(top["a"] + top["z"]) / 2] + [(q["a"] + q["z"]) / 2 for q in cells]
        head = [""] * k
        for q in sorted((q for q in L if 0 < top["down"] - q["down"] < 7 * top["h"]), key=lambda q: q["down"]):
            c = (q["a"] + q["z"]) / 2
            j = min(range(k), key=lambda i: abs(mids[i] - c))
            if abs(mids[j] - c) < 0.6 * min(abs(a - b) for a, b in zip(mids, mids[1:])):
                head[j] = (head[j] + " " + q["t"]).strip()
        near = 0.5 * min(abs(a - b) for a, b in zip(mids, mids[1:]))
        full = []
        for l in col:
            row = [l["t"]] + [""] * (k - 1)
            for q in L:
                if q["a"] > l["a"] and abs(q["down"] - l["down"]) < 0.6 * l["h"]:
                    j = min(range(1, k), key=lambda i: abs(mids[i] - (q["a"] + q["z"]) / 2))
                    if abs(mids[j] - (q["a"] + q["z"]) / 2) < near:
                        row[j] = (row[j] + " " + q["t"]).strip()
            full.append(row)
        got = station_table([head] + full, pad)
        best = max(best, got, key=len)
    return best


def open_schedule(page):
    """A wall schedule written in columns with no ruled lines, as rows of cells with the headings first."""
    lines = [l for l in _lines(page)]
    for t in lines:
        if not re.fullmatch(r"(?:RETAINING\s+|SITE\s+)?WALL\s+(?:SCHEDULE|TABLE|DATA)", t["t"], re.I):
            continue
        same = sorted((l for l in lines if t["a"] - 60 * t["h"] < l["a"] < t["z"] + 120 * t["h"] and l["way"] == t["way"] and l["down"] > t["down"] and l["down"] - t["down"] < 40 * t["h"]), key=lambda l: l["down"])
        rows = []
        for l in same:
            if rows and abs(rows[-1][0]["down"] - l["down"]) < 0.5 * l["h"]:
                rows[-1].append(l)
            else:
                rows.append([l])
        head = None
        for r in rows[:4]:
            near = [l for l in sorted(r, key=lambda l: l["a"]) if abs(l["a"] - t["a"]) < 60 * t["h"]]
            if any(re.fullmatch(r"(?:RETAINING\s+)?WALL(?:\s*(?:NO\.?|ID|MARK|#))?", l["t"], re.I) for l in near) and any(re.search(r"LENGTH|HEIGHT", l["t"], re.I) for l in near):
                head = near
                break
        if not head:
            continue
        rows = [[l for l in r if head[0]["a"] - 2 * l["h"] <= l["a"] < head[-1]["z"] + 60 * t["h"]] for r in rows]
        rows = [r for r in rows if r]
        last, out = head[0]["down"], [[l["t"] for l in head]]
        for r in rows:
            if r[0]["down"] <= last:
                continue
            cells, end = [""] * len(head), 0
            for l in sorted(r, key=lambda l: l["a"]):
                j = max((i for i, h in enumerate(head) if h["a"] <= l["a"] + 1.5 * l["h"]), default=None)
                if j is not None and not (j == len(head) - 1 and cells[j] and l["a"] - end > 2 * l["h"]):     # beyond the last column: another note
                    cells[j], end = (cells[j] + " " + l["t"]).strip(), l["z"]
            if r[0]["down"] - last > 5 * t["h"]:
                break
            if not re.fullmatch(r"['‘’\"“”]?[A-Z0-9-]{1,5}['‘’\"“”]?", cells[0], re.I) or not any(cells[1:]):
                if len(out) > 1:
                    break
                continue
            out.append([cells[0].strip("'‘’\"“”")] + cells[1:])
            last = r[0]["down"]
        if len(out) > 1:
            return out
    return []


def stated(page):
    """Wall areas printed on the sheet ("RETAINING WALL NO. 1 890 SF"): {wall: square feet}, to compare with what the elevations give."""
    lines, out = _lines(page), {}
    heads = [l for l in lines if re.fullmatch(r"(?:RETAINING\s+)?WALL\s+NO\.?", l["t"], re.I)]
    for q in lines:
        m = SF.match(q["t"])
        if not m:
            continue
        row = [l for l in lines if l["way"] == q["way"] and abs(l["down"] - q["down"]) < 0.5 * q["h"] and l["z"] <= q["a"]]
        if not row:
            continue
        l = max(row, key=lambda l: l["z"])
        if re.fullmatch(r"-\s?\w+\s?-", l["t"]):                      # the wall's alignment stands between its name, on two lines, and the area
            l = max((n for n in lines if n["way"] == q["way"] and abs(n["down"] - q["down"]) < 1.2 * q["h"] and n["z"] <= l["a"] and ids(n["t"])), key=lambda n: n["z"], default=l)
        w = ids(l["t"])
        k = re.fullmatch(N, l["t"], re.I)
        if not w and k and any(h["way"] == l["way"] and h["down"] < l["down"] and h["a"] <= (l["a"] + l["z"]) / 2 <= h["z"] for h in heads):
            w = ["RW-" + "".join(g or "" for g in k.groups()).upper()]
        if len(w) == 1:
            out[w[0]] = float(m.group(1).replace(",", ""))
    return out


def statements(page, quoted=False):
    """What a sheet says about named walls in titles and notes: [(walls, words)]."""
    out = []
    for st in _stacks([l for l in _lines(page)]):
        t = re.sub(r"\s+", " ", " ".join(l["t"] for l in st))
        cuts = re.split(r"(?<=[a-zA-Z0-9)])\.\s+(?=[A-Z][A-Z]{2,})", t) if len(t) > 200 else [t]
        for c in cuts:
            w = ids(c, quoted)
            if w and len(c) < 420:
                out.append((w, c))
    return out
