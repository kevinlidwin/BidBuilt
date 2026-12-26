"""Schedules that are a picture on the sheet: a table pasted from another program, lettering drawn as lines, or a scan.

The part of the sheet under the schedule's title is drawn as a picture. Its ruled lines are found and wiped out, since a
letter reader stumbles over them, and what is left is read. The words and lines go back to schedtable.py in the sheet's
own coordinates."""
import re
from collections import Counter, defaultdict

import numpy as np
import pymupdf

import schedtable

WANTED = ("door", "window", "finish", "material", "plumbing", "lighting", "fixture", "accessory", "equipment")


CUTS = {}


def _cut(page, g=None):
    """The gray under which a dot is ink (scanlines.cut): 150 on most sheets, lighter on a faint copy. g: the piece of the page being read;
    a faint picture can sit on a sheet drawn in black, so each piece is judged by itself. Without g, what the last piece of this page gave."""
    key = (id(page.parent), page.number)
    if g is not None:
        import scanlines
        if len(CUTS) > 400:
            CUTS.clear()
        CUTS[key] = scanlines.cut(g)
    return CUTS.get(key, 150)


def _runs(dark, least):
    """Straight level runs of ink at least this long: [(row, from, to)]. Gaps of a pixel or two are passed over."""
    out = []
    a = dark.astype(np.int8)
    a[:, 1:-1] |= (dark[:, :-2] & dark[:, 2:]).astype(np.int8)
    a[:, [0, -1]] = 0
    d = np.diff(a, axis=1)
    for y in np.flatnonzero(a.sum(1) >= least):
        s, e = np.flatnonzero(d[y] == 1) + 1, np.flatnonzero(d[y] == -1) + 1
        for i in np.flatnonzero(e - s >= least):
            out.append((int(y), int(s[i]), int(e[i])))
    return out


def _rules(dark, least):
    """Runs one above the other are one line of some thickness: [(place, from, to, thickness)]; solid patches are left out."""
    groups, open_ = [], []
    for y, a, b in _runs(dark, least):
        for g in open_:
            if y - g[1] <= 1 and min(b, g[3]) - max(a, g[2]) > .5 * min(b - a, g[3] - g[2]):
                g[1], g[2], g[3] = y, min(a, g[2]), max(b, g[3])
                break
        else:
            g = [y, y, a, b]
            groups.append(g)
            open_.append(g)
        open_ = [g for g in open_ if y - g[1] <= 1]
    return [((g[0] + g[1] + 1) / 2, g[2], g[3], g[1] - g[0] + 1) for g in groups if g[1] - g[0] < 9]


def _frame(title, level, up):
    """The box of the table under a title: the level lines under it, one after another, as far as they go on."""
    x0, y0, x1, y1 = title
    got = sorted((s for s in level if s[3] > y0 - 40 and s[0] < x1 + 30 and s[2] > x0 - 30), key=lambda s: s[1])
    keep, last = [], y1
    for s in got:
        if s[1] - last > 520:
            break
        keep.append(s)
        last = max(last, s[1])
    if len(keep) < 3:
        return None
    left, right = min(s[0] for s in keep), max(s[2] for s in keep)
    ends = [s[3] for s in up if left - 3 < s[0] < right + 3 and s[1] < last + 3 < s[3]]        # a tall last row: down to where its sides stop
    last = max([last] + [s[1] for s in got if any(abs(s[1] - e) < 6 for e in ends)])
    if sum(1 for s in up if left - 3 < s[0] < right + 3 and y1 < s[3] and s[1] < last) < 2:
        return None
    return left - 4, min(y0, keep[0][1]) - 3, right + 4, last + 4


def _faint(g, level, up):
    """Level lines carried on over the columns where they are drawn too faint to be seen as ink: a row line black in one column and pale gray in
    the others. A box beside the end of a line is taken in when most of its width is a shade darker there than just above and below."""
    out = []
    for y, a, b, t in level:
        r = int(y)
        if r < 12 or r + 12 >= g.shape[0]:
            out.append((y, a, b, t))
            continue
        at = sorted({int(x) for x, p, q, _ in up if p - 6 < y < q + 6})
        line, near = g[r - 2:r + 3].min(0).astype(int), np.sort(np.stack([g[r - 9], g[r - 7], g[r + 7], g[r + 9]]), 0)[2].astype(int)
        pale = lambda p, q: q - p > 12 and np.mean((near[p + 4:q - 4] - line[p + 4:q - 4]) >= 7) > .5
        for x in reversed([x for x in at if x < a - 8]):
            if not pale(x, a):
                break
            a = x
        for x in [x for x in at if x > b + 8]:
            if not pale(b, x):
                break
            b = x
        out.append((y, a, b, t))
    return out


BROKEN = re.compile(r"[A-Z][a-z]{1,2}[A-Z]|[A-Za-z]\d[A-Za-z]|[~!;|\\_^]")       # words no draftsman wrote


def look(page, title, td, words=(), dpi=250, clip=None, whole=False, pasted=False):
    """(words like page.get_text("words"), ruled lines) of the table under a title, read from the picture of the sheet.
    whole: everything in clip is wanted, whether it looks like a table or not. pasted: clip is the picture of the table and nothing else."""
    x0, y0, x1, y1 = title
    clip = (clip or pymupdf.Rect(x0 - 500, y0 - 40, x1 + 1300, y1 + 1100)) & page.rect
    if clip.is_empty or not td:
        return [], []
    dpi = max(150, min(dpi, int((40e6 * 72 * 72 / (clip.width * clip.height)) ** .5)))
    pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csGRAY, alpha=False)
    g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()
    k = 72 / dpi
    dark = g < _cut(page, g)
    least = int(.45 * dpi)
    level, up = _rules(dark, least), _rules(dark.T, int(.16 * dpi))
    ends = np.array(sorted(y for y, *_ in level) or [-99.0])
    near = lambda v: np.abs(ends - v).min() < 5
    up = [u for u in up if u[2] - u[1] >= least or near(u[1]) and near(u[2])]      # the short ones must join two level lines
    if pasted:
        level = _faint(g, level, up)
    lines = [(a * k + clip.x0, y * k + clip.y0, b * k + clip.x0, y * k + clip.y0) for y, a, b, _ in level]
    sides = [(x * k + clip.x0, a * k + clip.y0, x * k + clip.x0, b * k + clip.y0) for x, a, b, _ in up]
    box = tuple(clip) if whole else _frame(title, lines, sides)
    held = [w for w in words if box and box[0] < w[0] and w[2] < box[2] and y1 + 2 < w[1] and w[3] < box[3]]
    copied = bool(box and held) and any(abs(pymupdf.Rect(i["bbox"]) & pymupdf.Rect(box)) > .95 * abs(pymupdf.Rect(box)) for i in page.get_image_info())
    if copied and not pasted:       # a scanned sheet that a copier has read once: its words are kept, and what it left out is read
        ours = _wiped(g, level, up, box, clip, k, dpi, td)
        poor = lambda ws: sum(1 for w in ws if len(w[4]) > 2 and BROKEN.search(w[4])) / max(1, sum(1 for w in ws if len(w[4]) > 2))
        best, other = (ours, held) if poor(held) > max(.1, 2 * poor(ours)) and len(ours) > .6 * len(held) else (held, ours)       # ElY OUJNER for BY OWNER: the copier read it badly
        kept = lambda w: any(h[0] - 1 < (w[0] + w[2]) / 2 < h[2] + 1 and h[1] - 1 < (w[1] + w[3]) / 2 < h[3] + 1 or h[0] < w[2] - 1 and w[0] < h[2] - 1 and abs(h[1] + h[3] - w[1] - w[3]) < h[3] - h[1] for h in best)
        return best + [w for w in other if not kept(w)], lines + sides
    if not box or len(held) > 15 and not (pasted and sum((w[2] - w[0]) * (w[3] - w[1]) for w in held) < .03 * (box[2] - box[0]) * (box[3] - box[1])):       # a few rows typed over a large picture
        return [], []               # its lettering is text, so the picture has nothing to add
    return _wiped(g, level, up, box, clip, k, dpi, td), lines + sides


def _wiped(g, level, up, box, clip, k, dpi, td):
    """The words in a box of a picture, read after its ruled lines are wiped out."""
    for y, a, b, t in level:
        g[max(0, int(y - t / 2 - 1)):int(y + t / 2 + 2), a:b] = 255
    for x, a, b, t in up:
        g[a:b, max(0, int(x - t / 2 - 1)):int(x + t / 2 + 2)] = 255
    a, b = max(0, int((box[0] - clip.x0) / k)), min(g.shape[1], int((box[2] - clip.x0) / k))
    c, d = max(0, int((box[1] - clip.y0) / k)), min(g.shape[0], int((box[3] - clip.y0) / k))
    g = np.ascontiguousarray(g[c:d, a:b])
    if min(g.shape) < 40:
        return []
    left, top = clip.x0 + a * k, clip.y0 + c * k
    clean = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(pymupdf.csGRAY, g.shape[1], g.shape[0], g.tobytes(), False))    # the letter reader takes no gray pictures
    clean.set_dpi(dpi, dpi)
    doc = pymupdf.open("pdf", clean.pdfocr_tobytes(language="eng", tessdata=td))
    f = g.shape[1] * k / doc[0].rect.width
    by = defaultdict(list)
    for w in doc[0].get_text("words"):
        if any(ch.isalnum() for ch in w[4]) or w[4] in "-—–":
            by[w[5:7]].append(w)
    words = []
    for ws in by.values():          # the words of one line stand at one height
        mid = float(np.median([(w[1] + w[3]) / 2 for w in ws]))
        half = float(np.median([w[3] - w[1] for w in ws])) / 2
        for w in ws:
            y = mid if abs((w[1] + w[3]) / 2 - mid) < half else (w[1] + w[3]) / 2
            words.append((w[0] * f + left, (y - half) * f + top, w[2] * f + left, (y + half) * f + top, w[4].replace("\u201d", '"').replace("\u2019", "'").replace("\u2014", "-"), *w[5:8]))
    return words


def _grids(drawings, W, H):
    """Boxes of the ruled tables on a sheet: four level lines or more of one length, one under the other, with upright lines between them."""
    segs, _ = schedtable.segments(drawings)
    by = defaultdict(set)
    for x0, y0, x1, y1 in segs:
        if abs(y1 - y0) <= .6 and abs(x1 - x0) > .06 * W:
            by[round(min(x0, x1) / 3), round(max(x0, x1) / 3)].add(round(y0, 1))
    ups = [((s[0] + s[2]) / 2, min(s[1], s[3]), max(s[1], s[3])) for s in segs if abs(s[0] - s[2]) <= .6 and abs(s[1] - s[3]) > 5]
    out = []
    for (a, b), ys in by.items():
        run = []
        for y in [*sorted(ys), None]:
            if y is None or run and y - run[-1] > 90:
                if len(run) >= 4 and run[-1] - run[0] > 25:
                    inside = {round(x / 3) for x, u, v in ups if a * 3 + 6 < x < b * 3 - 6 and u < run[-1] - 2 and v > run[0] + 2}
                    if len(inside) >= 2:
                        out.append((a * 3 - 2, run[0], b * 3 + 5, run[-1] + 3))
                run = []
            if y is not None:
                run.append(y)
    out.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    keep = []
    for b in out:
        if (b[2] - b[0]) * (b[3] - b[1]) < .5 * W * H and not any(min(b[2], o[2]) - max(b[0], o[0]) > .5 * (b[2] - b[0]) and min(b[3], o[3]) - max(b[1], o[1]) > .5 * (b[3] - b[1]) for o in keep):
            keep.append(b)
    return keep


def _sharper(page, words, drawings, td, most=8):
    """Words of a sheet lettered with lines, with its ruled tables and the lists under its schedule titles read again, larger and without their lines."""
    W, H = page.rect.width, page.rect.height

    def again(clip, words):
        clip = clip & page.rect
        if clip.width < 40 or clip.height < 20:
            return words
        got = []
        for dpi, small in ((int(max(150, min(300, (40e6 * 72 * 72 / (clip.width * clip.height)) ** .5))), True), (100, False)):     # large thin letters are only made out in a smaller picture
            pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csGRAY, alpha=False)
            g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()
            dark = g < max(_cut(page, g), 150 if small else 215)
            ws = _wiped(g, _rules(dark, int(.45 * dpi)), _rules(dark.T, int(.16 * dpi) if small else int(.45 * dpi)), clip, clip, 72 / dpi, dpi, td)
            if not small:           # only titles are taken from it
                big = [t[0] for t in schedtable.titles(schedtable._lines(ws)) if t[0][3] - t[0][1] > 9]
                on = lambda w, b: b[0] - 2 < (w[0] + w[2]) / 2 < b[2] + 2 and b[1] - 2 < (w[1] + w[3]) / 2 < b[3] + 2
                got, ws = [w for w in got if not any(on(w, b) for b in big)], [w for w in ws if any(on(w, b) for b in big)]
            got += ws
        if len(got) < 4:
            return words
        old = [t[0] for t in schedtable.titles(schedtable._lines(words)) if t[0][3] - t[0][1] > 9]          # a title made out the first time and not this time stays
        meet = lambda a, b: min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])
        for b in old:
            if clip.y0 - 5 < b[1] < clip.y1 and clip.x0 - 5 < b[0] < clip.x1 and not any(meet(b, t[0]) for t in schedtable.titles(schedtable._lines(got))):
                got = [w for w in got if not meet(b, w)] + [w for w in words if b[0] - 1 <= w[0] and w[2] <= b[2] + 1 and b[1] - 1 <= w[1] and w[3] <= b[3] + 1]
        return [w for w in words if not (clip.x0 <= (w[0] + w[2]) / 2 <= clip.x1 and clip.y0 <= (w[1] + w[3]) / 2 <= clip.y1)] + got

    grids = _grids(drawings, W, H)[:most]
    for b in grids:
        words = again(pymupdf.Rect(b[0], b[1] - 70, b[2], b[3]), words)
    words = _once(words)
    rules, n = schedtable.Rules([g for g in schedtable.segments(drawings)[0] if abs(g[2] - g[0]) + abs(g[3] - g[1]) > 24], None, words), 0       # not the strokes of the letters
    for (x0, y0, x1, y1), _, kind in schedtable.titles(schedtable._lines(words)):
        if kind in WANTED and n < 5 and not any(b[0] - 5 < x0 < b[2] and b[1] - 75 < y0 < b[1] + 20 for b in grids):
            c = rules.cell((x0 + x1) / 2, y1 + 1.2 * (y1 - y0) + 6)
            boxed = None not in c and c[2] - c[0] < .5 * W and c[3] - c[1] < .6 * H and c[0] < x0 + 5
            words, n = again(pymupdf.Rect(c[0], y0 - 8, c[2], c[3]) if boxed else pymupdf.Rect(x0 - 60, y0 - 8, x1 + 400, y1 + 420), words), n + 1
    return _once(words)


def _squeezed(page, words, g):
    """The words of hidden lettering that runs wider than the drawn one, each put where it is seen: its last words would stand in the next box.
    How far a line really goes is measured on the picture of the sheet."""
    by, moved = defaultdict(list), {}
    for w in words:
        by[int((w[1] + w[3]) / 2 // 8)].append(w)
    for s in page.get_texttrace():
        if s["type"] != 3 or abs(s["dir"][1]) > .01 or s["dir"][0] < .99 or len(s["chars"]) < 6:
            continue
        ch = s["chars"]
        said, x0, x1, base, size = "".join(chr(c[0]) for c in ch), ch[0][2][0], ch[-1][3][2], ch[0][2][1], s["size"]
        if "   " in said or x1 - x0 < 3 * size:
            continue
        a, b, l, r = round(base - .7 * size), round(base), max(0, round(x0 - 1)), min(g.shape[1], round(x1 + 2))
        if b - a < 3 or a < size or b + size > g.shape[0] or r - l < 10:
            continue
        band, tall = g[a:b, l:r].astype(np.int16), g[round(a - .6 * size):round(b + .6 * size), l:r].astype(np.int16)
        paper = int(np.median(band))
        ink, line = (np.abs(band - paper) > 50).any(axis=0), (np.abs(tall - paper) > 50).all(axis=0)
        end = last = None
        for i in range(r - l):
            if line[i] and i > size:
                break               # a line of the table
            if ink[i]:
                if last is not None and i - last > 1.1 * size:
                    break
                last = i
            if last is None and i > .8 * size:
                break
        if last is None:
            continue
        end = l + last + 1
        f = (end - x0) / (x1 - x0)
        if not .7 < f < .965:
            continue
        mid = base - .35 * size
        starts, ends = [(c[3][0], chr(c[0])) for c in ch], [c[3][2] for c in ch]        # only its own words: the drawn ones may be in the sheet as words too
        for w in (w for k in (-1, 0, 1) for w in by[int(mid // 8) + k]):
            if id(w) not in moved and w[1] < mid < w[3] and w[4] in said and any(abs(a - w[0]) < .3 and t == w[4][0] for a, t in starts) and any(abs(a - w[2]) < .3 for a in ends):
                moved[id(w)] = (x0 + (w[0] - x0) * f, w[1], x0 + (w[2] - x0) * f, *w[3:])
    return [moved.get(id(w), w) for w in words] if moved else words


def showing(page, words):
    """The words that can be seen on a sheet. Some drawing programs write their lettering twice, drawn and as hidden text, and the hidden text
    also holds tables that were left off the sheet. A hidden line of text over blank paper is one of those."""
    if sum(len(s["chars"]) for s in page.get_texttrace() if s["type"] == 3) < 200:
        return words
    px = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False)
    g = np.frombuffer(px.samples, np.uint8).reshape(px.height, px.stride)[:, :px.width]

    words = _squeezed(page, words, g)

    def bare(w):
        r = g[max(0, round(w[1])):max(0, round(w[3]) + 1), max(0, round(w[0])):max(0, round(w[2]) + 1)]
        return not r.size or int(r.max()) - int(r.min()) < 16
    off = {id(w) for w in words if bare(w)}
    if len(off) < 20:
        return words
    rows = {}
    for w in words:                 # a line that lies partly over other lettering goes as a whole
        rows.setdefault(tuple(w[5:7]), []).append(w)
    # the hidden text often runs a little wider than the drawn one, so the last word alone may stand on blank paper
    last = lambda ws: len(ws) >= 3 and [v for v in ws if id(v) in off] == [max(ws, key=lambda v: v[2])]
    gone = {k for k, ws in rows.items() if sum(1 for v in ws if id(v) in off) >= .25 * len(ws) and not last(ws)}
    return [w for w in words if tuple(w[5:7]) not in gone]


def _once(words):
    """Words read twice in one place, kept once."""
    out, by = [], defaultdict(list)
    for w in words:
        k = int((w[1] + w[3]) / 2 // 12)
        if any(min(w[2], o[2]) - max(w[0], o[0]) > .5 * min(w[2] - w[0], o[2] - o[0]) and min(w[3], o[3]) - max(w[1], o[1]) > .5 * min(w[3] - w[1], o[3] - o[1]) for j in (k - 1, k, k + 1) for o in by[j]):
            continue
        by[k].append(w)
        out.append(w)
    return out


def _over(page, box, td):
    """The title drawn over a table, when it is not among the words: [(text, kind)] as far as the letter reader makes one out."""
    clip = pymupdf.Rect(box[0], box[1] - 60, box[2], box[1] + 2) & page.rect
    if clip.is_empty or not td:
        return []
    pix = page.get_pixmap(dpi=200, clip=clip, colorspace=pymupdf.csRGB, alpha=False)
    pix.set_dpi(200, 200)
    doc = pymupdf.open("pdf", pix.pdfocr_tobytes(language="eng", tessdata=td))
    return [(t, schedtable.kind_of(t)) for *_, t in schedtable._lines(doc[0].get_text("words")) if schedtable.TITLE.search(t) and len(t) < 60]


def _name(page, t, td):
    """A table found by its headings gets the title drawn over it, or says that it has none; None when the title says it is something else."""
    got = _over(page, t["bbox"], td) if t["kind"] != "item" else []
    if got:
        text, kind = got[-1]
        if kind == "other" or kind == "hardware" or not kind and t["kind"] != "equipment":
            return None
        kind = kind or t["kind"]
        return {**t, "title": text, "kind": kind}
    return {**t, "untitled": True}


CODE = re.compile(r"[A-Z]{1,5}-?\d{1,3}(?:-\d{1,3})?[A-Z]?")


def _strip(page, x0, y0, x1, y1, dpi, td):
    """The lettering of one column of a table, read by itself: [(top, bottom, left, text)]. Short codes come out far better than in the whole table."""
    clip = pymupdf.Rect(x0 + 1.2, y0, x1 - 1.2, y1) & page.rect
    if clip.width < 5 or clip.height < 5:
        return []
    pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csGRAY, alpha=False)
    g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()
    for y, a, b, t in _rules(g < _cut(page), max(8, int(.8 * g.shape[1]))):
        g[max(0, int(y - t / 2 - 1)):int(y + t / 2 + 2), :] = 255
    if (g < _cut(page)).sum() < 8:
        return []
    m = int(.4 * dpi)
    g = np.ascontiguousarray(np.pad(g, m, constant_values=255))
    clean = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(pymupdf.csGRAY, g.shape[1], g.shape[0], g.tobytes(), False))
    clean.set_dpi(dpi, dpi)
    doc = pymupdf.open("pdf", clean.pdfocr_tobytes(language="eng", tessdata=td))
    f, out = g.shape[1] / doc[0].rect.width, []
    for w in doc[0].get_text("words"):
        t = w[4].replace("\u201d", '"').replace("\u2019", "'").replace("\u2014", "-").replace("\u2013", "-").strip("|_")
        if t:
            out.append(((w[1] * f - m) * 72 / dpi + clip.y0, (w[3] * f - m) * 72 / dpi + clip.y0, w[0], t))
    return out


def _voted(page, t, td):
    """A table read from a picture, read again column by column at other sizes. A cell keeps what most of the readings agree on; a row in which
    the readings find two marks, one under the other, becomes two."""
    rows = [r for r in t["rows"] if "cells" in r]
    edges = t.get("edges")
    if not edges or not rows or len(rows) > 70 or len(edges) > 30 or any(len(r["cells"]) != len(edges) for r in rows):
        return t
    y0, y1 = min(r["y0"] for r in rows), max(r["y1"] for r in rows)
    mi = schedtable._mark([(0, 0, 0, 0, c["name"], c["over"]) for c in t["columns"]])
    mark = [_strip(page, *edges[mi][:1], y0, edges[mi][1], y1, dpi, td) for dpi in (200, 300, 400)]
    cell = lambda got, a, b: " ".join(w[3] for w in _reading([w for w in got if a <= (w[0] + w[1]) / 2 < b]))
    tidy = lambda s: "" if not re.search(r"\w|-", s) else re.sub(r"(?<=[A-Z]-)[|Il](?=\d)", "1", re.sub(r"(?<=[A-Z])[=~](?=\d)", "-", s.strip(" |_.,;:'\\")))
    new = []
    for p, q in zip(list(rows), rows[1:]):          # a row the first reading saw nothing in
        if q["y0"] - p["y1"] > 6 and sum(1 for got in mark if any(p["y1"] < (w[0] + w[1]) / 2 < q["y0"] and CODE.fullmatch(tidy(w[3]).upper()) for w in got)) >= 2:
            rows.append({"y0": p["y1"], "y1": q["y0"], "cells": [""] * len(edges), "spill": [], "guessed": False})
    for r in sorted(rows, key=lambda r: r["y0"]):
        twice = []
        for got in mark:
            lines = [w for w in got if r["y0"] <= (w[0] + w[1]) / 2 < r["y1"] and CODE.fullmatch(tidy(w[3]).upper())]
            lines.sort()
            lines = [w for i, w in enumerate(lines) if not i or w[0] + w[1] > lines[i - 1][0] + lines[i - 1][1] + 1.2 * (w[1] - w[0])]
            if len(lines) > 1:
                twice.append(lines)
        if len(twice) >= 2 and len(twice[0]) == len(twice[1]):
            cut = [r["y0"]] + [(p[1] + q[0]) / 2 for p, q in zip(twice[0], twice[0][1:])] + [r["y1"]]
            new += [{**r, "y0": a, "y1": b, "cells": [""] * len(edges), "apart": True} for a, b in zip(cut, cut[1:])]
        else:
            new.append({**r, "cells": list(r["cells"])})
    for i, (a, b) in enumerate(edges):
        reads = mark if i == mi else [_strip(page, a, y0, b, y1, dpi, td) for dpi in (200, 300)]
        for r in new:
            said = [tidy(cell(got, r["y0"], r["y1"])) for got in reads]
            old = tidy(r["cells"][i])
            votes = defaultdict(float)
            for k, s in enumerate([*said, old]):
                if s:
                    votes[s] += 1 + .1 * (k == 1) + (.45 if i == mi and CODE.fullmatch(s) else 0)
            if not votes:
                continue
            best = max(votes, key=votes.get)
            if i == mi:
                best = re.sub(r"^\(?([A-Z]|\d{1,3})\)$", r"\1", best)       # the circle around a mark
                best = re.sub(r"^([A-Z]{1,5}-?\d{1,3}[A-Z]?)\s+(?:\W{1,3}|[a-z]{1,2})$", r"\1", best)
            if best != old and re.fullmatch(r"[A-Z]{1,5}-?\d{1,3}[A-Z]?", old) and not re.search(r"[A-Z].*\d", best):
                continue            # a code is not given up for something that is none
            agree = sum(1 for s in [*said, old] if s == best or i == mi and s.startswith(best + " "))
            if agree >= 2 or not old:
                if i == mi and old and best != old:
                    r["reread"] = old
                r["cells"][i] = best
            if i == mi and agree < 2 and len(best) > 1:
                r["unsure"] = True
    _in_turn(new, mi)
    feet = _foot_marks(page, t, new, edges, td)
    at = iter(new)
    out = []
    for r in t["rows"]:             # the groups stay where they stood
        if "cells" not in r:
            out.append(r)
    out += list(at)
    out.sort(key=lambda r: r["y0"])
    return {**t, "rows": out, **({"footless": True} if feet else {})}


SLIPS = str.maketrans("OoQDlI|TrZzAaeGSsB", "000011177224466558")


def _in_turn(rows, mi):
    """Marks that run A, B, C or 1, 2, 3 down a table: one the picture gives as something else is told from the marks above and under it."""
    said = [r["cells"][mi].strip(" .") for r in rows]
    for letters in (True, False):
        at = [(ord(x.upper()) - 64 if letters else int(x)) if re.fullmatch(r"[A-Za-z]" if letters else r"\d{1,3}", x) else None for x in said]
        turn = Counter(a - i for i, a in enumerate(at) if a)
        if len(rows) < 5 or not turn or turn.most_common(1)[0][1] < .55 * len(rows):
            continue
        firm = [bool(a) and (a - i == turn.most_common(1)[0][0] or i > 0 and at[i - 1] == a - 1 or i + 1 < len(at) and at[i + 1] == a + 1) for i, a in enumerate(at)]
        for i, r in enumerate(rows):
            if firm[i]:
                r["cells"][mi] = said[i].upper()
                r.pop("unsure", None)
                continue
            up, down = next((j for j in range(i - 1, -1, -1) if firm[j]), None), next((j for j in range(i + 1, len(rows)) if firm[j]), None)
            if None in (up, down) or at[down] - at[up] != down - up:
                continue            # past the end of the run nothing tells it: P, Q may be followed by U
            n = at[up] + i - up
            if 0 < n <= (26 if letters else 999):
                r["reread"], r["cells"][mi], r["told"] = said[i], chr(64 + n) if letters else str(n), True
        return


def _foot_marks(page, t, rows, edges, td):
    """A small scan often loses the foot marks: 2'6" by 7'0" comes out as 26" by 70". Where the heights of a door table show it (nobody makes a
    door 70 inches high), its widths and heights are read at one more size, put to the vote as figures and given their foot marks back. True if so."""
    names = [c["name"].upper().strip(" .:") for c in t["columns"]]
    cols = [i for i, n in enumerate(names) if n in ("WIDTH", "HEIGHT", "W", "H")]
    if t["kind"] != "door" or len(cols) != 2 or len(rows) < 3:
        return False
    y0, y1 = min(r["y0"] for r in rows), max(r["y1"] for r in rows)

    def figure(s):
        """(its figures alone, how surely they were read)"""
        s = re.sub(r"^[^\w]*(?:[1Iltj!|\[{(}\]]{1,2}\s+)?", "", s.strip())
        plain = re.fullmatch(r"(\d{1,2}) ?['’:.`°-]{0,2} ?-? ?(\d{1,2})? ?\W*", s)
        if plain:
            return plain[1] + (plain[2] or ""), 1.0
        m = re.fullmatch(r"([\dA-Za-z|]{1,4})\W*", s)
        d = m[1].translate(SLIPS) if m else ""
        return (d, .5) if d.isdigit() else ("", 0)

    votes, clean = {}, set()
    for i in cols:
        reads = [_strip(page, edges[i][0], y0, edges[i][1], y1, dpi, td) for dpi in (200, 300, 400)]
        for r in rows:
            v = votes[id(r), i] = defaultdict(float)
            for s in [" ".join(w[3] for w in _reading([w for w in got if r["y0"] <= (w[0] + w[1]) / 2 < r["y1"]])) for got in reads] + [r["cells"][i]]:
                d, sure = figure(s)
                if len(d) > 1:
                    clean |= {(id(r), i, d)} if sure == 1 else set()
                    v[d] += sure * (1.5 if re.search(r"\d['’]", s) else 1)
    high = [max(v, key=v.get) for r in rows if (v := votes[id(r), cols[names[cols[0]][0] == "W"]])]
    if sum(1 for d in high if re.fullmatch(r"6[068]|7[0]", d)) < .6 * max(3, len(high)):
        return False
    usual = max(set(high), key=high.count)
    for (_, i), v, r in [(k, v, next(r for r in rows if id(r) == k[0])) for k, v in votes.items()]:
        best = max(v, key=v.get, default="")
        if not (best == usual and names[i][0] == "H") and (not best or v[best] < 1.5 or (id(r), i, best) not in clean or len(v) > 1 and sorted(v.values())[-2] > .7 * v[best]):
            continue                # not sure enough: the box stays as it was and carries its warning
        cut = len(best) - 2 if len(best) > 2 and (best[-2:] in ("10", "11") or len(best) == 4) else len(best) - 1
        if int(best[cut:]) < 12:
            r["cells"][i] = f"{best[:cut]}'-{best[cut:]}\""
    return True


def _reading(ws):
    """Words in reading order: line by line, left to right."""
    ws, out = sorted(ws), []
    for w in ws:
        if out and (w[0] + w[1]) / 2 - (out[-1][0][0] + out[-1][0][1]) / 2 < .5 * (w[1] - w[0]):
            out[-1].append(w)
        else:
            out.append([w])
    return [w for ln in out for w in sorted(ln, key=lambda w: w[2])]


def _drawn_titles(page, words, td):
    """Title words that are drawn shapes or part of a picture, on a sheet whose other words are text: read from a small picture of the sheet with
    the words it already has painted over. Returned like page.get_text("words")."""
    pix = page.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY, alpha=False)
    k = 100 / 72
    g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()
    for w in words:
        a, b, c, d = (max(0, int(v * k)) for v in w[:4])
        g[b:d + 1, a:c + 1] = 255
    W, H = page.rect.width, page.rect.height
    full = pymupdf.Rect(0, 0, W, H)
    got = _wiped(g, _rules(g < 200, 45), _rules((g < 200).T, 45), full, full, 1 / k, 100, td)
    lines = [ln for ln in schedtable._lines(got) if re.search(r"\w\W+SCHED|FIXTURES$", ln[4]) and len(ln[4]) < 70 and ln[3] - ln[1] > 7]
    return [w for w in got if any(ln[0] - 1 <= w[0] and w[2] <= ln[2] + 1 and ln[1] - 1 <= (w[1] + w[3]) / 2 <= ln[3] + 1 for ln in lines)]


def tables(page, words, drawings, td=None, scanned=False, drawn=False):
    """Every schedule on a sheet, with the ones read from a picture read twice over (_voted)."""
    return [_voted(page, t, td) if td and t.get("picture") and t.get("ruled") else t for t in _tables(page, words, drawings, td, scanned, drawn)]


def halves(title, pics):
    """The two pictures of a table pasted in as halves side by side, with its title over the place where they meet. None where it is not so."""
    x0, y0, x1, y1 = title
    tall = [tuple(b) for b in pics if b[3] - b[1] > 4 * (y1 - y0) and b[2] - b[0] > .5 * (x1 - x0)]
    for a in tall:
        for b in tall:
            wide = a[2] - a[0], b[2] - b[0]
            if abs(a[2] - b[0]) < .04 * sum(wide) and abs(a[1] - b[1]) < 40 and -10 < min(a[1], b[1]) - y1 < 3 * (y1 - y0) and min(wide) > .7 * max(wide) and a[0] < x0 < a[2] and b[0] < x1 < b[2]:
                return a, b
    return None


def under(title, pics):
    """The picture that stands right under a title and starts where it starts: its table, pasted in. None where there is none."""
    x0, y0, x1, y1 = title
    if two := halves(title, pics):
        a, b = two
        return a[0], min(a[1], b[1]), b[2], max(a[3], b[3])
    near = [b for b in pics if -4 < b[1] - y1 < 3 * (y1 - y0) and (abs(b[0] - x0) < 40 or abs(b[0] + b[2] - x0 - x1) < 40) and b[2] - b[0] > .8 * (x1 - x0) and b[3] - b[1] > 1.5 * (y1 - y0)]
    return min(near, key=lambda b: b[1]) if near else None


def _tables(page, words, drawings, td=None, scanned=False, drawn=False, most=6):
    """Every schedule on a sheet (schedtable.read), with the ones that are pictures or drawn lettering read from the picture.
    scanned: the words themselves came from a picture. drawn: so did they, but the lines of the tables are real."""
    W, H, early = page.rect.width, page.rect.height, None
    if scanned or drawn:
        words = _once(words)
    if drawn and td:
        words = _sharper(page, words, drawings, td)
    hollow = []
    out = [] if scanned or drawn else schedtable.read(words, drawings, W, H, schedtable.Letters(page), hollow)
    if hollow and td:
        out += _filled(page, words, drawings, hollow[:most], td)
    if td and not (scanned or drawn):
        for t in [t for t in out if t["ruled"] and _blind(t)][:2]:      # the marks were drawn while the notes beside them are words
            full = _filled(page, words, drawings, [((*t["bbox"][:2], t["bbox"][2] + 2, t["bbox"][3] + 2), t["title"], t["kind"])], td)
            if full and not _blind(full[0]) and len(full[0]["rows"]) >= .8 * len(t["rows"]):
                out[next(i for i, o in enumerate(out) if o is t)] = full[0]
    named = schedtable.titles(schedtable._lines(words))
    promised = any(re.fullmatch(r"SCHEDULES?", w[4].upper()) and w[1] > .4 * H and w[0] > .8 * W for w in words)
    if not (scanned or drawn or out or named) and td and promised:
        # the title block promises schedules and none is named in the words
        early = _pasted(page, words, td)
        whole = any((pymupdf.Rect(i["bbox"]) & page.rect).get_area() > .35 * W * H for i in page.get_image_info())
        more = _drawn_titles(page, words, td) if whole or not early else []
        if more:
            words = [*words, *more]
            named, most = schedtable.titles(schedtable._lines(words)), 16
            out = schedtable.read(words, drawings, W, H, schedtable.Letters(page))
    out = [x for x in (t if t["title"] else _name(page, t, td) for t in out) if x]
    if not td:
        return out + _lists(out, words)
    held = lambda b: any(o["bbox"][0] - 30 < (b[0] + b[2]) / 2 < o["bbox"][2] + 30 and o["bbox"][1] - 60 < (b[1] + b[3]) / 2 < o["bbox"][3] for o in out)
    if drawn:           # the lines are real, so the table is first tried from them
        out = [{**t, "picture": True} for t in schedtable.read(words, drawings, W, H) if t["title"] and t["ruled"]]
    tried, pics = 0, [tuple(pymupdf.Rect(i["bbox"]) & page.rect) for i in page.get_image_info()][:400]
    for box, text, kind in sorted(named, key=lambda t: (t[0][1], t[0][0])):
        if kind not in WANTED and not (kind == "unsure" and most > 6) or held(box) or tried >= most:
            continue
        two = None if scanned or drawn else halves(box, pics)
        for a in two or ():         # each half is read by itself, under the same title
            at = (a[0] + 8, box[1], a[0] + 8 + box[2] - box[0], box[3])
            got, segs = look(page, at, td, words, clip=pymupdf.Rect(a[0] - 3, box[1] - 4, a[2] + 3, a[3] + 6), pasted=True)
            got = [(w[0] + at[0] - box[0], w[1], w[2] + at[0] - box[0], *w[3:]) for w in words if box[0] - 1 <= w[0] <= box[2] and box[1] - 1 <= (w[1] + w[3]) / 2 <= box[3] + 1] + [w for w in got if (w[1] + w[3]) / 2 > box[3] + 2]
            out += [{**t, "picture": True} for t in _tabled(page, at, got, segs, td, W, H)] if segs else []
        if held(box) or two and any(held((a[0], box[1] + 10, a[2], box[3] + 10)) for a in two):
            tried += 1
            continue
        at = None if scanned or drawn else under(box, pics)
        got, segs = look(page, box, td, words, clip=pymupdf.Rect(min(box[0], at[0]) - 6, box[1] - 4, max(box[2], at[2]) + 6, at[3] + 6), pasted=True) if at else ([], [])     # its picture alone, not the ones around it
        if not got:
            got, segs = look(page, box, td, () if scanned or drawn else words)
        if not got:
            continue
        tried += 1
        own = [w for w in words if box[0] - 1 <= w[0] <= box[2] and box[1] - 1 <= (w[1] + w[3]) / 2 <= box[3] + 1]
        got = own + [w for w in got if not (box[1] - 2 < (w[1] + w[3]) / 2 < box[3] + 2 and box[0] - 6 < (w[0] + w[2]) / 2 < box[2] + 6)]
        for t in _tabled(page, box, got, segs, td, W, H):
            if not held(((t["bbox"][0] + t["bbox"][2]) / 2, t["bbox"][1] + 5) * 2):
                out.append({**t, "picture": True})
    if not (scanned or drawn) and tried < most and td and (early or promised or any(k in WANTED and not held(b) for b, _, k in named)):
        out += [t for t in (_pasted(page, words, td) if early is None else early) if not held(((t["bbox"][0] + t["bbox"][2]) / 2, t["bbox"][1] + 5) * 2)]
    if drawn:           # what the picture did not give, from the words already read and the lines as drawn
        out += [{**t, "picture": True} for t in schedtable.read(words, drawings, W, H) if not held((t["bbox"][0], t["bbox"][1], t["bbox"][2], t["bbox"][1] + 10))]
        out = [x for x in (t if t["title"] else _name(page, t, td) for t in out) if x]
    if scanned or drawn:
        words = _closer(page, words, td)
    return out + [{**t, "picture": bool(scanned or drawn)} for t in _lists(out, words)]


def _blind(t):
    """Whether a ruled table shows no mark at all in the column of its marks, though its rows hold other lettering."""
    rows = [r["cells"] for r in t["rows"] if r.get("cells") and any(r["cells"])]
    i = schedtable._mark([(0, 0, 0, 0, c["name"], c["over"]) for c in t["columns"]]) if t["columns"] else 0
    return t["kind"] in ("door", "window", "finish", "equipment", "plumbing", "lighting") and len(rows) >= 3 and not any(r[i].strip() for r in rows)


def _filled(page, words, drawings, hollow, td):
    """The tables whose headings are words while the rows under them were drawn, stroke by stroke: the rows are read from the picture of the sheet,
    the headings and the ruled lines stay as they are."""
    out, W, H = [], page.rect.width, page.rect.height
    for box, _, _ in hollow:
        own = [w for w in words if box[0] < (w[0] + w[2]) / 2 < box[2] and box[1] < (w[1] + w[3]) / 2 < box[3]]
        seen, _ = look(page, box, td, clip=pymupdf.Rect(box), whole=True)
        got = own + [w for w in seen if not any(min(w[2], o[2]) - max(w[0], o[0]) > 0 and min(w[3], o[3]) - max(w[1], o[1]) > 0 for o in own)]
        if len(got) > len(own):
            out += [{**t, "picture": True} for t in schedtable.read(got, drawings, W, H) if t["bbox"][1] > box[1] - 40 and t["bbox"][3] < box[3] + 40]
    return out


def _pasted(page, words, td, most=8):
    """Tables pasted in as a picture with their title inside it, on a sheet that names a schedule somewhere else, such as in its title block."""
    W, H, out = page.rect.width, page.rect.height, []
    pics = [[pymupdf.Rect(i["bbox"]) & page.rect, i["width"]] for i in page.get_image_info()][:400]
    pics = sorted((q for q in pics if not q[0].is_empty), key=lambda q: (round(q[0].y0), q[0].x0))
    for _ in range(3):              # one picture is often stored as strips or tiles that touch
        keep = []
        for b, w in pics:
            for q in keep:
                o = q[0]
                if abs(o.y1 - b.y0) < 1.5 and abs(o.x0 - b.x0) < 3 and abs(o.x1 - b.x1) < 3 or abs(o.x1 - b.x0) < 1.5 and abs(o.y0 - b.y0) < 3 and abs(o.y1 - b.y1) < 3:
                    q[0], q[1] = o | b, max(q[1], w)
                    break
            else:
                keep.append([b, w])
        pics = keep
    pics = sorted((b for b, w in pics if w >= 400 or b.width > .3 * W), key=lambda b: -b.width * b.height)
    for b in [b for b in pics if b.width > .2 * W and b.height > .04 * H and b.width * b.height < .8 * W * H][:most]:
        if sum(1 for w in words if b.x0 < w[0] and w[2] < b.x1 and b.y0 < w[1] and w[3] < b.y1) > 15:
            continue
        top = pymupdf.Rect(b.x0, b.y0, b.x1, b.y0 + min(b.height, max(80, .2 * b.height)))
        pix = page.get_pixmap(dpi=150, clip=top, colorspace=pymupdf.csRGB, alpha=False)
        pix.set_dpi(150, 150)
        doc = pymupdf.open("pdf", pix.pdfocr_tobytes(language="eng", tessdata=td))
        f = top.width / doc[0].rect.width
        ws = [(w[0] * f + top.x0, w[1] * f + top.y0, w[2] * f + top.x0, w[3] * f + top.y0, *w[4:8]) for w in doc[0].get_text("words")]
        for box, _, kind in [t for t in schedtable.titles(schedtable._lines(ws)) if t[2] in WANTED][:1]:
            got, segs = look(page, box, td, clip=b + (-6, -6, 6, 6))
            own = [w for w in ws if box[0] - 1 <= w[0] <= box[2] and box[1] - 1 <= (w[1] + w[3]) / 2 <= box[3] + 1]
            got = own + [w for w in got if not (box[1] - 2 < (w[1] + w[3]) / 2 < box[3] + 2)]
            out += [{**t, "picture": True} for t in _tabled(page, box, got, segs, td, W, H)]
    return out


COMMON = ("WIDTH", "HEIGHT", "MATERIAL", "FINISH", "FRAME", "GLAZING", "REMARKS", "HARDWARE", "QUANTITY", "DESCRIPTION", "MANUFACTURER", "MODEL", "THICKNESS", "LOCATION", "CEILING", "NUMBER", "SYMBOL")


def _spelled(box, words):
    """Headings a picture gives with a letter or two wrong (R.O.wtOTH), put right where another heading stands beside them."""
    top = [w for w in words if box[3] < (w[1] + w[3]) / 2 < box[3] + 8 * (box[3] - box[1])]
    sure = [w for w in top if len(w[4]) > 3 and schedtable._headword(re.sub(r"^R\.?O\.?", "", w[4]))]
    fixed = {}
    for w in top:
        m = re.fullmatch(r"(R\.?O\.?)?([A-Za-z0-9]{5,12})([.:]?)", w[4])
        if not m or schedtable._headword(m[2]) or not any(v is not w and abs(v[1] + v[3] - w[1] - w[3]) < w[3] - w[1] for v in sure):
            continue
        t = m[2].upper()
        near = [c for c in COMMON if len(c) == len(t) and (c[0] == t[0] or c[-2:] == t[-2:]) and 0 < sum(a != b for a, b in zip(c, t)) <= max(1, .4 * len(c))]
        if len(near) == 1:
            fixed[id(w)] = f"{'R.O. ' if m[1] else ''}{near[0]}"
        elif m[1] and t in COMMON:
            fixed[id(w)] = f"R.O. {t}"
    return [(*w[:4], fixed[id(w)], *w[5:]) if id(w) in fixed else w for w in words]


def _tabled(page, box, got, segs, td, W, H):
    """The table in what look() gave. When its headings are not understood, those that stand on end to save width are read as well."""
    lines, got = [{"rect": None, "items": [("l", s[:2], s[2:]) for s in segs]}], _spelled(box, got)
    out = schedtable.read(got, lines, W, H)
    turned = _on_end(page, box, got, segs, td) if got and segs else got
    if turned is got:
        return out
    more = schedtable.read(turned, lines, W, H)
    known = lambda ts: sum(1 for t in ts for c in t["columns"] if schedtable._headword(c["name"]))
    return more if known(more) > known(out) else out


def _on_end(page, box, words, segs, td):
    """The words of a picture table with the lettering of its tall narrow cells read again, turned level."""
    rules = schedtable.Rules(segs)
    x0, x1 = min(s[0] for s in segs), max(s[2] for s in segs)
    cells = {}
    level = sorted({round(s[1], 1) for s in segs if s[1] == s[3] and box[1] < s[1] < box[3] + 400})
    for y in [(a + b) / 2 for a, b in zip(level, level[1:]) if b - a > 12][:20]:
        x = x0 + 3
        while x < x1 - 3:
            c = rules.cell(x, y)
            if None in c or c[2] <= x:
                x += 6
                continue
            if c[3] - c[1] > 1.05 * (c[2] - c[0]) and c[3] - c[1] < 300 and c[2] - c[0] > 8 and c[1] > box[1]:
                cells[tuple(round(v) for v in c)] = c
            x = c[2] + 3
    for c in list(cells.values())[:40]:
        held = [w[4] for w in words if c[0] < (w[0] + w[2]) / 2 < c[2] and c[1] < (w[1] + w[3]) / 2 < c[3]]
        said = " ".join(held)
        if any(schedtable._headword(t) for t in held if len(t) > 1) or re.fullmatch(r"[\d.,/' \"-]+", said) or CODE.fullmatch(said) or re.search(r"[A-Z]{4}", said):
            continue
        clip = pymupdf.Rect(c[0] + 3, c[1] + 3, c[2] - 3, c[3] - 3)
        dpi = 250
        g = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csGRAY, alpha=False)
        a = np.frombuffer(g.samples, np.uint8).reshape(g.height, g.stride)[:, :g.width]
        ink = np.argwhere(a < _cut(page))
        if len(ink) < 20:
            continue
        (r0, c0), (r1, c1) = ink.min(0), ink.max(0)
        if r1 - r0 < c1 - c0:       # level after all
            continue
        a = np.ascontiguousarray(np.pad(np.rot90(a[r0:r1 + 1, c0:c1 + 1], -1), 60, constant_values=255))         # it reads upward: turned a quarter to the right
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(pymupdf.csGRAY, a.shape[1], a.shape[0], a.tobytes(), False))
        pix.set_dpi(dpi, dpi)
        doc = pymupdf.open("pdf", pix.pdfocr_tobytes(language="eng", tessdata=td))
        said = schedtable._text(doc[0].get_text("words"))
        if not schedtable._headword(re.sub(r"[^\w\s/.#&%()-]", "", said)):
            continue
        words = [w for w in words if not (c[0] < (w[0] + w[2]) / 2 < c[2] and c[1] < (w[1] + w[3]) / 2 < c[3])]
        n, h = len(said.split()), min(9.0, (c[2] - c[0]) * .6)
        for i, t in enumerate(said.split()):        # set level, a word to a line, where the cell stands
            y = c[1] + (i + .5) * (c[3] - c[1]) / n
            words.append((c[0] + 1, y - h / 2, c[2] - 1, y + h / 2, t, 900 + i, i, 0))
    return words


def _closer(page, words, td):
    """The words with every column that says NEW and EXIST read again from a larger picture: such lists are lettered small, and the first look at the sheet misses most rows."""
    by = defaultdict(list)
    for w in words:
        if schedtable.STATE.fullmatch(w[4]):
            by[round(w[0] / 12)].append(w)
    done = []
    for k in sorted(by, key=lambda k: -len(by[k])):
        ws = by[k] + by.get(k + 1, []) + by.get(k - 1, [])
        x = min(w[0] for w in ws)
        if len(ws) < 6 or any(abs(x - v) < 60 for v in done) or len(done) > 3:
            continue
        done.append(x)
        h = sorted(w[3] - w[1] for w in ws)[len(ws) // 2]
        clip = pymupdf.Rect(x - 20 * h, min(w[1] for w in ws) - 60 * h, x + 48 * h, max(w[3] for w in ws) + 60 * h) & page.rect
        far = [v[0] for v in words if x + 14 * h < v[0] < clip.x1 and re.fullmatch(r"\d{1,3}", v[4]) and sum(1 for u in words if abs(u[2] - v[2]) < h and re.fullmatch(r"\d{1,3}", u[4])) > 5]
        if far:                     # the next list starts here
            clip.x1 = min(far) - h
        dpi = int(max(200, min(72 * 34 / h, 700, (60e6 * 72 * 72 / (clip.width * clip.height)) ** .5)))       # letters about 25 dots high
        pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csRGB, alpha=False)
        pix.set_dpi(300, 300)
        doc = pymupdf.open("pdf", pix.pdfocr_tobytes(language="eng", tessdata=td))
        f = clip.width / doc[0].rect.width
        got = [(w[0] * f + clip.x0, w[1] * f + clip.y0, w[2] * f + clip.x0, w[3] * f + clip.y0, w[4], *w[5:8]) for w in doc[0].get_text("words")]
        words = [w for w in words if not (clip.x0 <= (w[0] + w[2]) / 2 <= clip.x1 and clip.y0 <= (w[1] + w[3]) / 2 <= clip.y1)] + got
    return words


def _lists(out, words):
    """The untitled item lists that are not part of a table already read."""
    return [{**t, "untitled": True} for t in schedtable.items(words) if not any(o["bbox"][0] < t["bbox"][2] and o["bbox"][2] > t["bbox"][0] and o["bbox"][1] < t["bbox"][3] and o["bbox"][3] > t["bbox"][1] for o in out)]
