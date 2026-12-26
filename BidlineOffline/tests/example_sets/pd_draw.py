"""Drawing toolkit for the example construction sets: an ARCH-D sheet with a title block, and the pieces civil and structural
sheets are made of (line weights, dimensions, leaders, hatching, tables, north arrow, scale bars, section and detail marks).

All coordinates are PDF points (72 per inch), origin top-left. Line widths stay below 1.5 pt except the wall lines on plan
sheets, so Bidline's reader measures only the walls.
"""
import math, os
import pymupdf

W, H = 2592, 1728                       # ARCH-D landscape, 36 x 24 in
TB_X = 2196                             # title block left edge
BLACK, GREY, LGREY, FILLG = (0, 0, 0), (0.5, 0.5, 0.5), (0.72, 0.72, 0.72), (0.93, 0.93, 0.93)
THIN, MED, HEAVY, WALL = 0.35, 0.7, 1.3, 2.6

_FDIR = "/usr/share/fonts/truetype/liberation"
FONTS = {"n": "LiberationSansNarrow-Regular.ttf", "nb": "LiberationSansNarrow-Bold.ttf", "ni": "LiberationSansNarrow-Italic.ttf",
         "s": "LiberationSans-Regular.ttf", "sb": "LiberationSans-Bold.ttf", "si": "LiberationSans-Italic.ttf"}
FALLBACK = {"n": "helv", "nb": "hebo", "ni": "heit", "s": "helv", "sb": "hebo", "si": "heit"}
HAVE_TTF = all(os.path.exists(os.path.join(_FDIR, f)) for f in FONTS.values())
_FONT_OBJ = {}


def fix_tounicode(doc):
    """The Liberation fonts give the space, hyphen and semicolon glyphs a second code point (no-break space, soft hyphen,
    Greek question mark), and the text map PyMuPDF writes picks that one, so copied or extracted text would read 'RW\xad1'.
    Map those glyphs back to the ASCII characters. Call before saving."""
    import re
    fixes = {"00a0": "0020", "00ad": "002d", "037e": "003b"}
    rx = re.compile(r"(<[0-9a-fA-F]{4}>\s*)<(00a0|00ad|037e)>", re.I)
    done = set()
    for x in range(1, doc.xref_length()):
        try:
            t = doc.xref_get_key(x, "ToUnicode")
        except Exception:
            continue
        if t[0] != "xref":
            continue
        tx = int(t[1].split()[0])
        if tx in done:
            continue
        done.add(tx)
        s = doc.xref_stream(tx).decode("latin-1")
        new = rx.sub(lambda m: m.group(1) + "<" + fixes[m.group(2).lower()] + ">", s)
        if new != s:
            doc.update_stream(tx, new.encode("latin-1"))


def font(k):
    if k not in _FONT_OBJ:
        _FONT_OBJ[k] = pymupdf.Font(fontfile=os.path.join(_FDIR, FONTS[k])) if HAVE_TTF else pymupdf.Font(FALLBACK[k])
    return _FONT_OBJ[k]


def fix(t):
    """Greek letters need the TrueType fonts; spell them out with the built-in ones."""
    if HAVE_TTF:
        return t
    return t.replace("φ", "phi").replace("γ", "gamma").replace("δ", "delta").replace("β", "beta").replace("≥", ">=").replace("≤", "<=")


def tw(t, size, f="n"):
    return font(f).text_length(fix(t), fontsize=size)


class Sheet:
    """One page with registered fonts and helpers."""

    def __init__(self, doc, width=W, height=H):
        self.doc = doc
        self.page = doc.new_page(width=width, height=height)
        self.w, self.h = width, height
        self._fonts = set()           # fonts are added to a page when it first uses them, so unused ones are not embedded

    # ---------------------------------------------------------------- text
    def fname(self, f):
        if not HAVE_TTF:
            return FALLBACK[f]
        if f not in self._fonts:
            self.page.insert_font(fontname="F" + f, fontfile=os.path.join(_FDIR, FONTS[f]))
            self._fonts.add(f)
        return "F" + f

    def text(self, x, y, t, size=9, f="n", color=BLACK, align="l", rotate=0):
        """Baseline text. align l/c/r. rotate in degrees (any angle)."""
        t = fix(str(t))
        if not t:
            return
        wdt = tw(t, size, f)
        if rotate == 0:
            dx = {"l": 0, "c": -wdt / 2, "r": -wdt}[align]
            self.page.insert_text((x + dx, y), t, fontsize=size, fontname=self.fname(f), color=color)
        else:
            a = math.radians(rotate)
            dx = {"l": 0, "c": -wdt / 2, "r": -wdt}[align]
            p = pymupdf.Point(x + dx * math.cos(a), y - dx * math.sin(a))
            m = pymupdf.Matrix(1, 0, 0, 1, 0, 0).prerotate(rotate)
            self.page.insert_text(p, t, fontsize=size, fontname=self.fname(f), color=color, morph=(p, m))

    def lines(self, x, y, rows, size=9, f="n", lead=1.35, color=BLACK):
        """Several baseline lines; returns y after the last."""
        for r in rows:
            if isinstance(r, tuple):
                self.text(x, y, r[0], size=r[1] if len(r) > 1 else size, f=r[2] if len(r) > 2 else f, color=color)
            else:
                self.text(x, y, r, size=size, f=f, color=color)
            y += size * lead
        return y

    def wrap(self, t, width, size=9, f="n"):
        words, out, cur = fix(t).split(), [], ""
        for wd in words:
            cand = (cur + " " + wd).strip()
            if tw(cand, size, f) <= width or not cur:
                cur = cand
            else:
                out.append(cur)
                cur = wd
        if cur:
            out.append(cur)
        return out

    def para(self, x, y, t, width, size=9, f="n", lead=1.3, indent=0, color=BLACK):
        """Wrapped paragraph; a hanging indent keeps numbered notes readable. Returns y after the last line."""
        first = True
        for ln in self.wrap(t, width - (0 if first else indent), size, f):
            self.text(x + (0 if first else indent), y, ln, size=size, f=f, color=color)
            first = False
            y += size * lead
        return y

    def note_list(self, x, y, notes, width, size=9, f="n", gap=4, lead=1.3):
        """Numbered notes with a hanging indent: '1. TEXT'. Each note is one text block for the reader."""
        for n in notes:
            num, _, body = n.partition(" ")
            ind = tw(num + " ", size, f) + 2
            lines_ = self.wrap(body, width - ind, size, f)
            self.text(x, y, num, size=size, f=f)
            for i, ln in enumerate(lines_):
                self.text(x + ind, y + i * size * lead, ln, size=size, f=f)
            y += len(lines_) * size * lead + gap
        return y

    # ---------------------------------------------------------------- lines
    def shape(self):
        return self.page.new_shape()

    def line(self, a, b, w=MED, color=BLACK, dashes=None, cap=0):
        s = self.page.new_shape()
        s.draw_line(a, b)
        s.finish(width=w, color=color, dashes=dashes, lineCap=cap)
        s.commit()

    def poly(self, pts, w=MED, color=BLACK, fill=None, close=False, dashes=None, join=0):
        if len(pts) < 2:
            return
        s = self.page.new_shape()
        s.draw_polyline(pts)
        s.finish(width=w, color=color, fill=fill, closePath=close, dashes=dashes, lineJoin=join)
        s.commit()

    def rect(self, x0, y0, x1, y1, w=MED, color=BLACK, fill=None, dashes=None):
        s = self.page.new_shape()
        s.draw_rect(pymupdf.Rect(x0, y0, x1, y1))
        s.finish(width=w, color=color, fill=fill, dashes=dashes)
        s.commit()

    def circle(self, c, r, w=MED, color=BLACK, fill=None, dashes=None):
        s = self.page.new_shape()
        s.draw_circle(c, r)
        s.finish(width=w, color=color, fill=fill, dashes=dashes)
        s.commit()

    def arc(self, c, r, a0, a1, w=MED, color=BLACK, n=24):
        pts = [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c[1] - r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
               for i in range(n + 1)]
        self.poly(pts, w=w, color=color)

    def arrow(self, tip, frm, size=7, color=BLACK):
        """Filled arrowhead at tip, pointing away from frm."""
        dx, dy = tip[0] - frm[0], tip[1] - frm[1]
        L = math.hypot(dx, dy) or 1
        ux, uy = dx / L, dy / L
        b = (tip[0] - ux * size, tip[1] - uy * size)
        p1 = (b[0] - uy * size * 0.32, b[1] + ux * size * 0.32)
        p2 = (b[0] + uy * size * 0.32, b[1] - ux * size * 0.32)
        self.poly([tip, p1, p2], w=0.3, color=color, fill=color, close=True)

    def tick(self, p, ang=45, size=5, w=0.9):
        a = math.radians(ang)
        self.line((p[0] - size * math.cos(a), p[1] + size * math.sin(a)), (p[0] + size * math.cos(a), p[1] - size * math.sin(a)), w=w)

    # ---------------------------------------------------------------- dimensions and leaders
    def dim_h(self, x0, x1, y, txt, off=0, size=8, ext_from=None, below=False, arrows=True):
        """Horizontal dimension at y; extension lines from ext_from (y of the object) when given."""
        if ext_from is not None:
            for x in (x0, x1):
                self.line((x, ext_from + (3 if ext_from < y else -3)), (x, y + (4 if ext_from < y else -4)), w=THIN)
        self.line((x0, y), (x1, y), w=THIN)
        if arrows:
            self.arrow((x0, y), (x1, y), size=6)
            self.arrow((x1, y), (x0, y), size=6)
        else:
            self.tick((x0, y)); self.tick((x1, y))
        tl = tw(txt, size)
        xm = (x0 + x1) / 2
        if tl + 8 > abs(x1 - x0):          # text outside when it does not fit
            xm = max(x0, x1) + tl / 2 + 8
        self.text(xm, y + (size + 3 if below else -3), txt, size=size, align="c")

    def dim_v(self, x, y0, y1, txt, size=8, ext_from=None, side="l"):
        """Vertical dimension at x; text rotated, reading upward, on the left of the line (side l) or right."""
        if ext_from is not None:
            for y in (y0, y1):
                self.line((ext_from + (-3 if ext_from > x else 3), y), (x + (-4 if ext_from > x else 4), y), w=THIN)
        self.line((x, y0), (x, y1), w=THIN)
        self.arrow((x, y0), (x, y1), size=6)
        self.arrow((x, y1), (x, y0), size=6)
        ym = (y0 + y1) / 2
        tl = tw(txt, size)
        if tl + 8 > abs(y1 - y0):
            self.text(x + (4 if side == "r" else -4), max(y0, y1) + size + 4, txt, size=size, align="r" if side == "l" else "l")
        else:
            self.text(x - 3 if side == "l" else x + size + 1, ym, txt, size=size, align="c", rotate=90)

    def leader(self, frm, to, txt_lines, size=8, f="n", align=None, gap=3):
        """Leader with an arrow at 'to' and text starting at 'frm' (text to the right when frm is right of to)."""
        right = frm[0] >= to[0] if align is None else align == "l"
        self.line(frm, to, w=THIN)
        self.arrow(to, frm, size=6)
        x = frm[0] + (gap if right else -gap)
        n = len(txt_lines)
        y = frm[1] - (n - 1) * size * 1.25 / 2 + size * 0.35
        for t in txt_lines:
            self.text(x, y, t, size=size, f=f, align="l" if right else "r")
            y += size * 1.25

    # ---------------------------------------------------------------- hatching
    def hatch(self, poly, spacing=6, ang=45, w=THIN, color=GREY, dashes=None):
        """Parallel lines clipped to a polygon (even-odd)."""
        a = math.radians(ang)
        ux, uy = math.cos(a), -math.sin(a)          # line direction (page y down)
        nx, ny = -uy, ux                            # normal
        ds = [p[0] * nx + p[1] * ny for p in poly]
        lo, hi = min(ds), max(ds)
        s = self.page.new_shape()
        k = math.floor(lo / spacing) + 1
        edges = list(zip(poly, poly[1:] + poly[:1]))
        drew = False
        while k * spacing < hi:
            d = k * spacing
            ts = []
            for p, q in edges:
                dp, dq = p[0] * nx + p[1] * ny - d, q[0] * nx + q[1] * ny - d
                if (dp < 0) != (dq < 0):
                    t = dp / (dp - dq)
                    x, y = p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])
                    ts.append((x * ux + y * uy, x, y))
            ts.sort()
            for i in range(0, len(ts) - 1, 2):
                s.draw_line((ts[i][1], ts[i][2]), (ts[i + 1][1], ts[i + 1][2]))
                drew = True
            k += 1
        if drew:
            s.finish(width=w, color=color, dashes=dashes)
            s.commit()

    def stipple(self, poly, step=9, r=0.55, color=GREY, seed=1, tri=True):
        """Concrete: dots and small triangles scattered inside a polygon."""
        import random
        rnd = random.Random(seed)
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        s = self.page.new_shape()
        y = min(ys) + step / 2
        drew = False
        while y < max(ys):
            x = min(xs) + rnd.uniform(0, step)
            while x < max(xs):
                px, py = x + rnd.uniform(-step * 0.3, step * 0.3), y + rnd.uniform(-step * 0.3, step * 0.3)
                if inside((px, py), poly) and _clear((px, py), poly, 2.2):
                    if tri and rnd.random() < 0.18:
                        a = rnd.uniform(0, 6.28)
                        pts = [(px + 2.2 * math.cos(a + i * 2.09), py + 2.2 * math.sin(a + i * 2.09)) for i in range(3)]
                        s.draw_polyline(pts + [pts[0]])
                    else:
                        s.draw_rect(pymupdf.Rect(px - r, py - r, px + r, py + r))
                    drew = True
                x += step * rnd.uniform(0.8, 1.4)
            y += step * 0.8
        if drew:
            s.finish(width=0.3, color=color, fill=color)
            s.commit()

    def gravel(self, poly, step=7, color=GREY, seed=2):
        """Crushed stone: small open circles."""
        import random
        rnd = random.Random(seed)
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        s = self.page.new_shape()
        y = min(ys) + step / 2
        drew = False
        while y < max(ys):
            x = min(xs) + rnd.uniform(0, step)
            while x < max(xs):
                px, py = x + rnd.uniform(-1.5, 1.5), y + rnd.uniform(-1.5, 1.5)
                rr = rnd.uniform(1.1, 2.0)
                if inside((px, py), poly) and _clear((px, py), poly, rr + 0.8):
                    s.draw_circle((px, py), rr)
                    drew = True
                x += step * rnd.uniform(0.9, 1.3)
            y += step * 0.85
        if drew:
            s.finish(width=0.35, color=color)
            s.commit()

    def earth(self, x0, x1, y, w=MED, depth=7):
        """Ground line with earth hatch below it (sections)."""
        self.line((x0, y), (x1, y), w=w)
        x = x0 + 4
        s = self.page.new_shape()
        while x < x1 - 4:
            s.draw_line((x, y), (x - depth * 0.7, y + depth))
            x += 9
        s.finish(width=THIN, color=BLACK)
        s.commit()

    # ---------------------------------------------------------------- symbols
    def north(self, x, y, r=26):
        self.circle((x, y), r, w=MED)
        self.poly([(x, y - r + 3), (x - r * 0.35, y + r * 0.45), (x, y + r * 0.15)], w=0.5, fill=BLACK, close=True)
        self.poly([(x, y - r + 3), (x + r * 0.35, y + r * 0.45), (x, y + r * 0.15)], w=0.5, close=True)
        self.text(x, y - r - 6, "N", size=14, f="nb", align="c")

    def scale_bar(self, x, y, ppf, feet_step, n=4, label=None):
        """Alternating bar: n divisions of feet_step feet."""
        L = feet_step * ppf
        for i in range(n):
            self.rect(x + i * L, y, x + (i + 1) * L, y + 6, w=0.5, fill=BLACK if i % 2 == 0 else None)
            self.text(x + i * L, y + 17, f"{i * feet_step}", size=7, align="c")
        self.text(x + n * L, y + 17, f"{n * feet_step} FT", size=7, align="c")
        if label:
            self.text(x, y - 6, label, size=8, f="nb")

    def bubble(self, x, y, top, bottom, r=20):
        """Section / detail mark: circle split by a line, number above, sheet below."""
        self.circle((x, y), r, w=MED)
        self.line((x - r, y), (x + r, y), w=THIN)
        self.text(x, y - 5, top, size=11, f="nb", align="c")
        self.text(x, y + 13, bottom, size=8, align="c")

    def title_mark(self, x, y, num, title, scale, sheet_ref=None, width=None):
        """Drawing title under a view: bubble, title underlined, scale below."""
        self.bubble(x + 22, y, num, sheet_ref or "", r=21)
        self.text(x + 52, y + 2, title, size=13, f="nb")
        tl = tw(title, 13, "nb")
        self.line((x + 52, y + 7), (x + 52 + max(tl, width or 0), y + 7), w=HEAVY)
        self.text(x + 52, y + 21, scale, size=8)

    def section_cut(self, a, b, num, sheet_ref):
        """Section cut line with bubbles at both ends."""
        self.line(a, b, w=HEAVY, dashes="[18 4 4 4] 0")
        for p, q in ((a, b), (b, a)):
            self.bubble(p[0], p[1], num, sheet_ref, r=15)

    def table(self, x0, y0, header, rows, colw, rh=19, size=8, head_size=8, align=None, title=None, bold_rows=(), fill_head=True,
              head_h=None):
        """Ruled table. header: list of str (may contain '\n'); align: per column l/c/r. Returns the bottom y."""
        if title:
            self.text(x0, y0 - 8, title, size=11, f="nb")
        align = align or ["l"] * len(colw)
        nl = max(len(h.split("\n")) for h in header)
        hh = head_h or max(rh, nl * (head_size + 2) + 8)
        x = x0
        tot = sum(colw)
        if fill_head:
            self.rect(x0, y0, x0 + tot, y0 + hh, w=0, fill=FILLG)
        for j, h in enumerate(header):
            parts = h.split("\n")
            yy = y0 + (hh - len(parts) * (head_size + 2)) / 2 + head_size
            for p in parts:
                self.text(x + colw[j] / 2, yy, p, size=head_size, f="nb", align="c")
                yy += head_size + 2
            x += colw[j]
        y = y0 + hh
        for i, r in enumerate(rows):
            x = x0
            for j, c in enumerate(r):
                a = align[j]
                tx = x + 4 if a == "l" else (x + colw[j] - 4 if a == "r" else x + colw[j] / 2)
                self.text(tx, y + rh / 2 + size * 0.35, c, size=size, f="nb" if i in bold_rows else "n", align=a)
                x += colw[j]
            y += rh
        s = self.page.new_shape()
        s.draw_rect(pymupdf.Rect(x0, y0, x0 + tot, y))
        s.draw_line((x0, y0 + hh), (x0 + tot, y0 + hh))
        for i in range(1, len(rows)):
            s.draw_line((x0, y0 + hh + i * rh), (x0 + tot, y0 + hh + i * rh))
        x = x0
        for c in colw[:-1]:
            x += c
            s.draw_line((x, y0), (x, y))
        s.finish(width=0.6, color=BLACK)
        s.commit()
        return y


def inside(pt, poly):
    x, y = pt
    c = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


def _clear(pt, poly, d):
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = x1 - x0, y1 - y0
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((pt[0] - x0) * dx + (pt[1] - y0) * dy) / L))
        if math.hypot(pt[0] - (x0 + t * dx), pt[1] - (y0 + t * dy)) < d:
            return False
    return True


def area(poly):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))) / 2


def perim(poly, closed=True):
    pts = poly + poly[:1] if closed else poly
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def ft_in(v, inch_round=1):
    """12.5 -> 12'-6\" ; rounds to the nearest inch (or half inch)."""
    neg = v < 0
    v = abs(v)
    tot = round(v * 12 / inch_round) * inch_round
    f, i = divmod(tot, 12)
    i_txt = (f"{i:g}" if inch_round < 1 else f"{int(i)}")
    return ("-" if neg else "") + f"{int(f)}'-{i_txt}\""


def sta(ft):
    return f"{int(ft // 100)}+{ft % 100:05.2f}"
