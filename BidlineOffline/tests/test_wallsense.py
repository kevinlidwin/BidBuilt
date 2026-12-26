"""Wall reading: walls against stairs, letters, details, ceiling plans, single-line plans, angled and foundation walls.
Run: python tests/test_wallsense.py"""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf, geometry, wallsense
FT = 18.0


def page(w=1400, h=1000):
    return pymupdf.open().new_page(width=w, height=h)


def wall(p, x0, y0, x1, y1, t=5, **k):
    d = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / d * t / 24 * FT, (x1 - x0) / d * t / 24 * FT
    p.draw_polyline([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], closePath=True, **k)


def plan(p, x=100, y=100):
    """24 x 16 ft with one cross wall: 96 ft of wall, a stair and a door."""
    a = [(0, 0, 24, 0), (0, 16, 24, 16), (0, 0, 0, 16), (24, 0, 24, 16), (12, 0, 12, 16)]
    for x0, y0, x1, y1 in a:
        wall(p, x + x0 * FT, y + y0 * FT, x + x1 * FT, y + y1 * FT)
    for i in range(10):
        p.draw_line((x + (14 + i * 11 / 12) * FT, y + 10 * FT), (x + (14 + i * 11 / 12) * FT, y + 13.5 * FT))


def read(p, ppf=FT):
    return wallsense.read_plan(p.get_drawings(), p.rect, ppf, (), p.get_text("words"))


def feet(walls):
    return sum(w["len_ft"] for w in walls)


def title(p, x, y, name, scale='1/4" = 1\'-0"'):
    p.insert_text((x, y), name, fontsize=12)
    p.insert_text((x, y + 13), scale, fontsize=9)


p = page(); plan(p)
w, _, _ = read(p)
assert 85 <= feet(w) <= 100, feet(w)
assert not any(w_["o"] == "v" and 14 * FT + 90 < w_["c"] < 23.5 * FT + 100 for w_ in w), "stair treads are not walls"

# a floor plan beside its ceiling plan, with a detail at another scale and an elevation below: only the floor plan counts
p = page(1400, 1000); plan(p); plan(p, 750, 100)
title(p, 95, 440, "FIRST FLOOR PLAN"); title(p, 745, 440, "REFLECTED CEILING PLAN")
plan(p, 100, 560); title(p, 95, 900, "PLAN DETAIL", '1 1/2" = 1\'-0"')
plan(p, 750, 560); title(p, 745, 900, "NORTH ELEVATION")
w, notes, ppf = read(p)
assert ppf == FT and 85 <= feet(w) <= 100, (ppf, feet(w), wallsense.views(p.get_text("words")), p.get_text("words"))
assert all((q["c"] if q["o"] == "v" else q["b"]) < 560 for q in w)

# the same plan twice is counted once, two floors are both counted
for names, lo, hi in ((("FLOOR FINISH PLAN", "WALL FINISH PLAN"), 85, 100), (("FIRST FLOOR PLAN", "SECOND FLOOR PLAN"), 170, 200)):
    p = page(); plan(p); plan(p, 750, 100); title(p, 95, 440, names[0]); title(p, 745, 440, names[1])
    w, notes, _ = read(p)
    assert lo <= feet(w) <= hi, (names, feet(w))
    assert bool(notes) == (hi == 100)

# scale notes: 1 1/2" is not 1/2", and the plan's own scale is used even when the details have more notes
assert list(geometry.scale_notes('1 1/2"  = 1\'-0"')) == [(108.0, '1 1/2" = 1\'-0"')]
assert list(geometry.scale_notes('1\n1/2" = 1\'-0"')) == [(36.0, '1/2" = 1\'-0"')]
p = page(); plan(p); title(p, 95, 440, "FLOOR PLAN")
for i in range(3):
    title(p, 95 + 300 * i, 800, "PLAN DETAIL", '3" = 1\'-0"')
assert abs(read(p, 216.0)[2] - FT) < 0.01

# walls at an angle
p = page()
wall(p, 200, 200, 600, 200); wall(p, 200, 200, 300, 560); wall(p, 600, 200, 700, 560); wall(p, 300, 560, 700, 560)
w, _, _ = read(p)
slant = [q for q in w if q["o"] == "x"]
assert len(slant) == 2 and all(abs(q["len_ft"] - math.hypot(100, 360) / FT) < 1.2 for q in slant), w

# one line for each wall, when the legend says so
p = page()
p.draw_rect((100, 100, 820, 500), width=2.8)
blue = dict(width=2, color=(.1, .3, .8))
p.draw_line((460, 100), (460, 500), **blue); p.draw_line((100, 300), (820, 300), **blue)
p.draw_line((900, 300), (940, 300), **blue); p.insert_text((948, 303), "P1 new partition centerline", fontsize=8)
for i in range(12):
    p.draw_line((120 + i * 50, 80), (170 + i * 50, 80), width=.5)
w, notes, _ = read(p)
assert abs(feet(q for q in w if q["code"] != "EXISTING") - (400 + 720) / FT) < 0.1 and "one line" in notes[0]

# foundation walls as two dashed lines: 18 in. thick, 20 x 15 ft outside
p = page(); a, b, t = 20 * FT, 15 * FT, 1.5 * FT
def dash(x0, y0, x1, y1):
    n = int(max(x1 - x0, y1 - y0) // 26)
    for i in range(n + 1):
        f = min(i * 26 / max(x1 - x0, y1 - y0), 1), min((i * 26 + 18) / max(x1 - x0, y1 - y0), 1)
        p.draw_line((x0 + (x1 - x0) * f[0], y0 + (y1 - y0) * f[0]), (x0 + (x1 - x0) * f[1], y0 + (y1 - y0) * f[1]), width=2.2)
for i in (0, t):
    dash(200 + i, 200 + i, 200 + a - i, 200 + i); dash(200 + i, 200 + b - i, 200 + a - i, 200 + b - i)
    dash(200 + i, 200 + i, 200 + i, 200 + b - i); dash(200 + a - i, 200 + i, 200 + a - i, 200 + b - i)
title(p, 195, 540, "FOUNDATION PLAN")
w, notes, _ = read(p)
assert abs(feet(w) - 64) < 3 and all(q["code"] == "EXISTING" for q in w), feet(w)

# outside walls 20 in. thick, listed and not priced
p = page()
for q in ((100, 100, 640, 100), (100, 460, 640, 460), (100, 100, 100, 460), (640, 100, 640, 460)):
    wall(p, *q, t=20)
wall(p, 370, 115, 370, 445)
w, _, _ = read(p)
assert abs(feet(q for q in w if q["code"] == "EXISTING") - 100) < 8 and abs(feet(q for q in w if q["code"] != "EXISTING") - 18.3) < 1, w

# a floor of 12 x 24 in. tiles adds no wall
p = page(); plan(p)
for i in range(1, 16):
    p.draw_line((105, 100 + i * FT), (311, 100 + i * FT), width=.3)
for i in range(1, 6):
    for j in range(16):
        x = 100 + (2 * i + j % 2) * FT
        if x < 311:
            p.draw_line((x, 105 if not j else 100 + j * FT), (x, min(100 + (j + 1) * FT, 383)), width=.3)
assert 85 <= feet(read(p)[0]) <= 104, feet(read(p)[0])

assert wallsense.drawn_scale('SCALE: %6"=1\'-0') == '3/16" = 1\'-0"' and not wallsense.drawn_scale("50% = 1'")

# ---------------- the scale from the printed dimensions
def dimension(p, x0, x1, y, text, **k):
    p.draw_line((x0 - 4, y), (x1 + 4, y), width=0.3)
    for x in (x0, x1):
        p.draw_line((x, y - 8), (x, y + 60), width=0.3)
    p.insert_text(((x0 + x1) / 2 - 11, y - 2), text, fontsize=8)


def sized(ppf, note, n=8):
    p = page()
    x = 100
    for ft in (8, 12, 10, 6, 14, 9, 7, 5)[:n]:
        dimension(p, x, x + ft * ppf, 60, f"{ft}'-0\"")
        x += ft * ppf
    if note:
        p.insert_text((100, 900), note, fontsize=9)
    t = p.get_text()
    return wallsense.scale_by_dimensions(*geometry.detect_scale(t), t, p.get_drawings(), p.get_text("words"))


assert [wallsense.printed_ft(x) for x in ("12'-6\"", "3'-1 1/2\"", "8'-0\"", "4\"", "12'", "A-101", "2x4")] == [12.5, 3.125, 8, 4 / 12, 12, None, None]
assert abs(sized(18, "")[0] - 18) < 0.01 and "No scale note" in sized(18, "")[2]
assert sized(18, "SCALE: 1/4\" = 1'-0\"")[2] == ""
r = sized(9.9, "SCALE: 1/4\" = 1'-0\"")
assert abs(r[0] / 9.9 - 1) < 0.01 and "55% of the size" in r[2], r
assert sized(9.9, "SCALE: 1/4\" = 1'-0\"", 6)[0] == 18, "six dimensions are too few to overrule a note"
assert geometry.detect_scale("FLOOR PLAN\nSCALE 1\n4\" = 1'-0\"\nSHEET:")[0] == 18, "a stacked fraction in two pieces"
assert geometry.detect_scale("SCALE: 4\" = 1'-0\"")[0] is None
assert geometry.detect_scale("SECOND FLOOR PROPOSED\n1\n4\" = 1'-0\"\n7/29/2021")[0] == 18, "a stacked fraction with no word before it, the upper digit alone on its line"
assert geometry.detect_scale("NEW WORK PLANS\nA1.1\n3 8\" = 1'-0\"\nARCHITECT")[0] == 27
assert geometry.detect_scale("PROPOSED ROOF PLAN\n1\n8'' = 1'-0''\n6\nOF 20")[0] == 9
assert geometry.detect_scale("AND SPECIAL PERMIT\n14\" = 1'-0\"\nFIRST")[0] == 18 and geometry.detect_scale("316\" = 1'-0\"")[0] == 13.5, "a fraction that lost its bar"
assert geometry.detect_scale("12\" = 1'-0\"")[0] is None and geometry.detect_scale("1 1/2\" = 1'-0\"")[0] == 108 and geometry.detect_scale("3/4\" = 1'-0\"")[0] == 54
assert geometry.detect_scale("A-1\n4\" = 1'-0\"")[0] is None and geometry.detect_scale("11\n4\" = 1'-0\"")[0] is None, "a sheet number above is no upper digit"

# two strings of dimensions a foot apart are not a wall
p = page(); plan(p, 100, 160)
for y in (100, 118):
    x = 100
    for ft in (8, 12, 4):
        dimension(p, x, x + ft * FT, y, f"{ft}'-0\"")
        x += ft * FT
w, _, _ = read(p)
assert not any(w_["o"] == "h" and w_["c"] < 150 for w_ in w), w

# a double border round notes is not a wall
p = page(); plan(p)
for e in (0, 7):
    p.draw_rect((700 - e, 100 - e, 1000 + e, 400 + e))
for i in range(28):
    p.insert_text((708, 114 + i * 10), "Contractor to verify all sizes on site before work", fontsize=9)
w, _, _ = read(p)
assert not any(w_["o"] != "x" and (w_["c"] > 690 if w_["o"] == "v" else w_["a"] > 690) for w_ in w), w

# without the model the plain rule still works
wallsense._kept.clear(); keep, wallsense.MODEL = wallsense.MODEL, "/nowhere"
wallsense.load.__defaults__ = ("/nowhere",)
p = page(); plan(p)
assert feet(read(p)[0]) > 60

print("wall reading: all checks pass")
