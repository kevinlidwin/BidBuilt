"""Reads the text on scanned plans. Lines, walls and hatching are lifted off the picture first, because letters that
touch or sit among line work are what the text reader misses. Upright and sideways text are both read."""
import re

import numpy as np
import pymupdf


TALLEST = 12000        # pixels: the text reader takes no picture over 32767, and is slower the taller it is


def letters(gray, tall):
    """Letter-sized marks: (label picture, [(x0, y0, x1, y1, label)]). tall: pixels of the tallest lettering to keep."""
    from scipy import ndimage
    ink = gray < min(200, int(gray.mean()) - 25)
    # long straight strokes go first, so a letter that touches a wall comes loose from it
    long = int(1.6 * tall)
    a = ink.astype(np.uint8)
    for axis in (0, 1):
        run = ndimage.minimum_filter1d(a, long, axis, mode="constant")
        ink &= ndimage.maximum_filter1d(run, long, axis, mode="constant", origin=-1 if long % 2 == 0 else 0) == 0
    lab, n = ndimage.label(ink, np.ones((3, 3), int))
    area = np.bincount(lab.ravel(), minlength=n + 1)
    out = []
    for k, (r, c) in enumerate(ndimage.find_objects(lab), 1):
        h, w = r.stop - r.start, c.stop - c.start
        if h <= 1.1 * tall and w <= 8 * tall and area[k] >= 6 and not (w > 1.6 * h and area[k] < 0.12 * h * w):     # scans run letters together
            out.append((c.start, r.start, c.stop, r.stop, k))
    return lab, out


def lines(marks, low, tall):
    """Marks standing side by side at one height, as lines of text: [[mark, ...]]."""
    B = np.array(marks, float).reshape(-1, 5)
    H, W = B[:, 3] - B[:, 1], B[:, 2] - B[:, 0]
    full = np.nonzero((H >= low) & (H <= tall) & (W <= 8 * H))[0]              # letters or run-together words; the rest may be dots and dashes
    full = full[np.argsort(B[full, 0])]
    root = {int(i): int(i) for i in full}
    def find(i):
        while root[i] != i:
            i = root[i]
        return i
    for p, i in enumerate(full):
        x1, y0, y1, h = B[i, 2], B[i, 1], B[i, 3], H[i]
        for j in full[p + 1:]:
            if B[j, 0] - x1 > 1.0 * h:
                break
            over = min(y1, B[j, 3]) - max(y0, B[j, 1])
            if over >= 0.6 * min(h, H[j]) and 0.55 <= h / H[j] <= 1.8 and B[j, 2] > x1:
                root[find(int(j))] = find(int(i))
    got = {}
    for i in full:
        got.setdefault(find(int(i)), []).append(int(i))
    small = np.nonzero(H < low)[0]
    out = []
    for g in got.values():
        if len(g) < 2 and W[g[0]] < 1.3 * H[g[0]]:
            continue
        x0, y0, x1, y1, h = B[g, 0].min(), B[g, 1].min(), B[g, 2].max(), B[g, 3].max(), np.median(H[g])
        if np.std(H[g]) > 0.35 * h:                                             # hatching and furniture come in odd sizes
            continue
        near = small[(B[small, 0] > x0 - 0.2 * h) & (B[small, 2] < x1 + 0.4 * h) & (B[small, 1] > y0 - 0.3 * h) & (B[small, 3] < y1 + 0.3 * h)]
        out.append([marks[i] for i in g + [int(k) for k in near]])
    return out


def sheet_of_lines(gray, lab, found, size=34):
    """Every line cut out, brought to one letter height and set in rows on a clean page. Returns (page, [(x, y, w, h, line box)])."""
    from PIL import Image
    crops = []
    for g in found:
        x0, y0, x1, y1 = min(m[0] for m in g), min(m[1] for m in g), max(m[2] for m in g), max(m[3] for m in g)
        part = lab[y0:y1, x0:x1]
        cut = np.where(np.isin(part, [m[4] for m in g]), gray[y0:y1, x0:x1], 255).astype(np.uint8)
        k = size / max(np.median([m[3] - m[1] for m in g]), 1)
        crops.append((Image.fromarray(cut).resize((max(1, round((x1 - x0) * k)), max(1, round((y1 - y0) * k))), Image.LANCZOS), (x0, y0, x1, y1)))
    wide = max([1500] + [c.width + 80 for c, _ in crops])
    x, y, row, spots = 40, 40, 0, []
    for c, box in crops:
        if x + c.width + 40 > wide:
            x, y, row = 40, y + row + 40, 0
        spots.append((x, y, c.width, c.height, box))
        x += c.width + 140
        row = max(row, c.height)
    page = Image.new("L", (wide, y + row + 40), 255)
    for (c, _), (x, y, *_r) in zip(crops, spots):
        page.paste(c, (x, y))
    return np.asarray(page), spots


def _ocr(img, td):
    """Words of a gray picture: [(x0, y0, x1, y1, text)] in its pixels."""
    h, w = img.shape
    pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, np.repeat(img[:, :, None], 3, 2).tobytes(), False)     # the text reader wants color
    pix.set_dpi(300, 300)
    doc = pymupdf.open("pdf", pix.pdfocr_tobytes(language="eng", tessdata=td))
    k = w / doc[0].rect.width
    return [(a * k, b * k, c * k, d * k, t) for a, b, c, d, t, *_ in doc[0].get_text("words")]


def _real(t):
    good = sum(ch.isalnum() for ch in t)
    return good >= 1 and good >= 0.5 * len(t)


def _add(words, more):
    """Adds the words that do not sit on one already read."""
    for w in more:
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if not any(v[0] <= cx <= v[2] and v[1] <= cy <= v[3] for v in words):
            words.append(w)
    return words


def _read_lines(gray, td, low, tall, least=2, known=None):
    """known: says whether a line box holds text already read, so it is not read a second time."""
    lab, marks = letters(gray, tall)
    found = [g for g in lines(marks, low, tall) if len(g) >= least or max(m[2] - m[0] for m in g) > 2 * tall / 3] if marks else []
    if known:
        found = [g for g in found if not known(min(m[0] for m in g), min(m[1] for m in g), max(m[2] for m in g), max(m[3] for m in g))]
    if not found:
        return []
    return _read_set(gray, lab, found, td)


def _read_set(gray, lab, found, td):
    """Reads the lines found. A sheet with thousands of labels is read in parts, or the text reader refuses it all."""
    page, spots = sheet_of_lines(gray, lab, found)
    if page.shape[0] > TALLEST and len(found) > 1:
        half = len(found) // 2
        return _read_set(gray, lab, found[:half], td) + _read_set(gray, lab, found[half:], td)
    return _read_page(page, spots, td)


def _read_page(page, spots, td):
    text = [[] for _ in spots]
    for x0, y0, x1, y1, t in _ocr(page, td):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for i, (x, y, w, h, _) in enumerate(spots):
            if x - 20 <= cx <= x + w + 20 and y - 15 <= cy <= y + h + 15:
                text[i].append((x0, t))
                break
    out = []
    for (x, y, w, h, box), ws in zip(spots, text):
        t = " ".join(t for _, t in sorted(ws))
        if _real(t):
            out.append((*box, t))
    return out


def missed(gray, td, tall, have, low=None):
    """Lines of text a plain read left out, upright and sideways: [(x0, y0, x1, y1, text, sideways)] in pixels.
    tall: tallest lettering to look for; have: what is already read, (x0, y0, x1, y1, text)."""
    low = low or max(6, tall // 5)
    have, out = list(have), []
    def new(w):
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        return sum(ch.isalnum() for ch in w[4]) >= 2 and not any(
            # a box far taller than the line is a misread of the line work round it, not the line
            (v[0] <= cx <= v[2] and v[1] <= cy <= v[3] and min(v[2] - v[0], v[3] - v[1]) <= 2 * min(w[2] - w[0], w[3] - w[1])) or (sum(ch.isalnum() for ch in v[4]) >= 3 and w[0] <= (v[0] + v[2]) / 2 <= w[2] and w[1] <= (v[1] + v[3]) / 2 <= w[3]) for v in have)
    had = np.array([v[:4] for v in have], float).reshape(-1, 4)
    def known(x0, y0, x1, y1):      # the same test as the first half of new(), before the reading instead of after it
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return bool(((had[:, 0] <= cx) & (cx <= had[:, 2]) & (had[:, 1] <= cy) & (cy <= had[:, 3])
                     & (np.minimum(had[:, 2] - had[:, 0], had[:, 3] - had[:, 1]) <= 2 * min(x1 - x0, y1 - y0))).any())
    for w in _read_lines(gray, td, low, tall, known=known):
        if new(w):
            out.append((*w, False))
            have.append(w)
    # text that reads bottom to top: turn the picture a quarter turn clockwise, read, and turn the boxes back
    H = gray.shape[0]
    had = np.array([v[:4] for v in have], float).reshape(-1, 4)
    for x0, y0, x1, y1, t in _read_lines(np.rot90(gray, -1).copy(), td, low, tall, 3, lambda x0, y0, x1, y1: known(y0, H - x1, y1, H - x0)):
        w = (y0, H - x1, y1, H - x0, t)
        if new(w):
            out.append((*w, True))
            have.append(w)
    return out


def add_to(page, pix, td, tall_in=0.16):
    """Puts the missed text on the searchable copy of a scanned drawing, unseen, where it stands. Returns how many lines."""
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * pix.n].reshape(pix.height, pix.width, pix.n)
    gray = a[:, :, :3].mean(2).astype(np.uint8)
    k = page.rect.width / pix.width
    have = [(*(v / k for v in w[:4]), w[4]) for w in page.get_text("words")]
    got = missed(gray, td, int(tall_in * 72 / k), have)
    ink = page.new_shape()          # all of it written at once: one page write per line took minutes on a full sheet
    for x0, y0, x1, y1, t, side in got:
        t = t.encode("latin-1", "ignore").decode("latin-1")
        run, h = ((y1 - y0), (x1 - x0)) if side else ((x1 - x0), (y1 - y0))
        size = max(2.0, min(h * k * 1.2, run * k / max(pymupdf.get_text_length(t, fontsize=1), 0.1)))
        ink.insert_text((x1 * k, y1 * k) if side else (x0 * k, y1 * k), t, fontsize=size, rotate=90 if side else 0, render_mode=3)
    if got:
        ink.commit()
    return len(got)

NUMBER = re.compile(r"(?:\d{1,2}-)?[A-Z]{1,3}(?:-?\d{1,3}(?:\.\d{1,2})?|\.\d{2,3})[A-Z]?")
TITLE = re.compile(r"\b(?:PLANS?|ELEVATIONS?|DETAILS?|SCHEDULES?|SECTIONS?|NOTES|INFORMATION|DIAGRAMS?|INDEX|LEGEND|COVER|PROFILES?|LAYOUT|KEYNOTES)\b")


def as_number(t):
    """A sheet number from what was read of it, or "": letters that stand where digits belong are read as the digits they
    look like (AS.1 is A5.1, Fl is F1)."""
    t = t.strip(" _|,'").replace(" ", "")
    if NUMBER.fullmatch(t.upper()):
        return t.upper()
    for k in (1, 2):
        u = t[:k].upper() + t[k:].translate(str.maketrans("OoQlI|iSsBZz", "000111155822"))
        if t[:k].isalpha() and len(t) > k and NUMBER.fullmatch(u):
            return u
    return ""


def corner(page, td, dpi=150):
    """(number, title) of a sheet with no text, from its lower right corner. The number is the largest lettering there,
    too large and too alone in its box for a plain read, so it is cut out and read by itself; the title is the lines of
    one size just above it."""
    from PIL import Image
    from scipy import ndimage
    W, H = page.rect.width, page.rect.height
    pix = page.get_pixmap(dpi=dpi, clip=pymupdf.Rect(0.84 * W, 0.80 * H, W, H), alpha=False, colorspace=pymupdf.csGRAY)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
    lab, _n = ndimage.label(a < 140, np.ones((3, 3), int))
    boxes = [(r.start, c.start, r.stop, c.stop) for r, c in ndimage.find_objects(lab)]
    big = sorted((b for b in boxes if 0.16 * dpi <= b[2] - b[0] <= 0.95 * dpi and b[3] - b[1] <= 1.3 * (b[2] - b[0])), key=lambda b: b[1])
    runs = []
    for b in big:                                       # letters of one height on one line
        h = b[2] - b[0]
        for q in runs:
            z = q[-1]
            if abs(b[2] - z[2]) < 0.12 * h and abs(h - (z[2] - z[0])) < 0.2 * h and -0.2 * h < b[1] - z[3] < 0.9 * h:
                q.append(b)
                break
        else:
            runs.append([b])
    runs = sorted((q for q in runs if len(q) > 1), key=lambda q: -np.median([b[2] - b[0] for b in q]))
    for q in runs[:4]:
        h = int(np.median([b[2] - b[0] for b in q]))
        y0, y1, x0, x1 = max(0, min(b[0] for b in q) - h // 6), max(b[2] for b in q) + h // 6, max(0, min(b[1] for b in q) - h // 4), max(b[3] for b in q) + h // 4
        whole = [k for k, b in enumerate(boxes, 1) if b[0] >= y0 and b[2] <= y1 and b[1] >= x0 and b[3] <= x1]     # the point too, not the box round it
        cut = np.where(np.isin(lab[y0:y1, x0:x1], whole), a[y0:y1, x0:x1], 255).astype(np.uint8)
        k = 44 / h
        im = np.asarray(Image.fromarray(cut).resize((max(1, int(cut.shape[1] * k)), max(1, int(cut.shape[0] * k))), Image.LANCZOS))
        number = as_number("".join(w[4] for w in _ocr(np.pad(im, 40, constant_values=255), td)))
        if number:
            return number, _title_over(a[max(0, y0 - int(0.06 * H / 72 * dpi)):y0, max(0, x0 - int(0.05 * W / 72 * dpi)):], td, h)
    return "", ""


def _title_over(a, td, tall):
    """The lines of one size nearest the bottom of the picture, read as a title."""
    if min(a.shape) < 20:
        return ""
    rows = {}
    for x0, y0, x1, y1, t in _ocr(a, td):
        if _real(t) and y1 - y0 < tall:
            key = next((k for k in rows if abs(k - (y0 + y1) / 2) < 0.6 * (y1 - y0)), (y0 + y1) / 2)
            rows.setdefault(key, []).append((x0, y1 - y0, t))
    out, size, last = [], None, None
    for y in sorted(rows, reverse=True):
        h = float(np.median([w[1] for w in rows[y]]))
        if size and (abs(h - size) > 0.3 * size or last - y > 2.6 * size):
            break
        out.insert(0, " ".join(w[2] for w in sorted(rows[y])))
        size, last = size or h, y
    t = " ".join(out[-3:]).strip(" -_|")
    return t if TITLE.search(t.upper()) else ""
