"""Curved walls from pairs of arcs, and straight lines stored as curves (app/curvewalls.py)."""
import math, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
import pymupdf

import curvewalls

FAILS = []
F = 18.0
P = pymupdf.Point


def check(what, ok, got=None):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


def arc(cx, cy, r, a0, a1, pieces=0):
    """One arc as curves of the drawing program, a quarter turn at most each, or as `pieces` short straight lines. Feet and degrees."""
    cx, cy, r = cx * F, cy * F, r * F
    pt = lambda a: P(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
    items = []
    if pieces:
        t = [a0 + (a1 - a0) * i / pieces for i in range(pieces + 1)]
        items = [("l", pt(a), pt(b)) for a, b in zip(t[:-1], t[1:])]
    else:
        n = max(1, math.ceil(abs(a1 - a0) / 90))
        for i in range(n):
            u, v = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
            k = 4 / 3 * math.tan(math.radians(v - u) / 4) * r
            p0, p3 = pt(u), pt(v)
            d0 = (-math.sin(math.radians(u)), math.cos(math.radians(u)))
            d3 = (-math.sin(math.radians(v)), math.cos(math.radians(v)))
            items.append(("c", p0, P(p0.x + k * d0[0], p0.y + k * d0[1]), P(p3.x - k * d3[0], p3.y - k * d3[1]), p3))
    return {"items": items, "color": (0, 0, 0), "fill": None}


line = lambda a, b: {"items": [("l", P(a[0] * F, a[1] * F), P(b[0] * F, b[1] * F))], "color": (0, 0, 0), "fill": None}
feet = lambda w: sum(x["len_ft"] for x in w)

bay = [arc(20, 20, 6, 0, 180), arc(20, 20, 6.5, 0, 180)]
w = curvewalls.read(bay, F)
check("a bow window, two half circles 6 in. apart, is a wall along the middle of them", abs(feet(w) - math.pi * 6.25) < 0.3 and all(x["o"] == "x" and x["arc"] and abs(x["thick_in"] - 6) < 0.2 for x in w), (feet(w), w[:1]))
check("it comes back in short straight pieces that follow the curve", len(w) >= 12 and max(x["len_ft"] for x in w) <= 1.6, len(w))
w = curvewalls.read([arc(20, 20, 6, 0, 90, pieces=14), arc(20, 20, 6.5, 0, 90, pieces=14)], F)
check("arcs drawn as short straight pieces count too", abs(feet(w) - math.pi / 2 * 6.25) < 0.4, feet(w))
check("one arc alone, a door swing, is no wall", curvewalls.read([arc(20, 20, 3, 0, 90), line((20, 20), (23, 20))], F) == [])
check("arcs two feet apart, a counter, are no wall", curvewalls.read([arc(20, 20, 6, 0, 180), arc(20, 20, 8, 0, 180)], F) == [])
check("arcs an inch apart, a rail, are no wall", curvewalls.read([arc(20, 20, 6, 0, 180), arc(20, 20, 6.1, 0, 180)], F) == [])
check("a basin, two small arcs, is no wall", curvewalls.read([arc(20, 20, 0.8, 0, 180), arc(20, 20, 1.2, 0, 180)], F) == [])
check("two whole circles, a north arrow or a column, are no wall", curvewalls.read([arc(20, 20, 4, 0, 360), arc(20, 20, 4.3, 0, 360)], F) == [])
check("arcs round different centres are no wall", curvewalls.read([arc(20, 20, 6, 0, 180), arc(23, 20, 6.5, 0, 180)], F) == [])
w = curvewalls.read([arc(20, 20, 6, 0, 180), arc(20, 20, 6.5, 60, 120)], F)
check("only the part where both arcs run is given", abs(feet(w) - math.radians(60) * 6.25) < 0.3, feet(w))
have = [{"o": "x", "p": x["p"], "thick_in": 6.0, "len_ft": x["len_ft"]} for x in curvewalls.read(bay, F)]
check("a curve that is read already is not given twice", curvewalls.read(bay, F, have) == [])

flat = {"items": [("c", P(0, 0), P(100, 0.2), P(200, 0.2), P(300, 0))], "color": (0, 0, 0), "fill": None}
s = curvewalls.straight([flat, bay[0], line((0, 0), (5, 0))], F)
check("a curve that is really a straight line becomes a line", s[0]["items"] == [("l", P(0, 0), P(300, 0))], s[0]["items"])
check("a real arc and a line stay as they are", s[1] is bay[0] and s[2]["items"][0][0] == "l")
check("the drawings given are not changed", flat["items"][0][0] == "c")

# through the wall reader: a room whose long walls are stored as curves
import engine
c = lambda a, b: {"items": [("c", P(a[0] * F, a[1] * F), P((2 * a[0] + b[0]) / 3 * F, (2 * a[1] + b[1]) / 3 * F), P((a[0] + 2 * b[0]) / 3 * F, (a[1] + 2 * b[1]) / 3 * F), P(b[0] * F, b[1] * F))],
                  "color": (0, 0, 0), "fill": None, "width": 0.5, "rect": pymupdf.Rect(min(a[0], b[0]) * F, min(a[1], b[1]) * F, max(a[0], b[0]) * F, max(a[1], b[1]) * F), "type": "s", "dashes": "[] 0"}
box = lambda x0, y0, x1, y1: [c((x0, y0), (x1, y0)), c((x1, y0), (x1, y1)), c((x1, y1), (x0, y1)), c((x0, y1), (x0, y0))]
D = box(5, 5, 35, 25) + box(5.5, 5.5, 34.5, 24.5)
s = {"title": "FLOOR PLAN", "ppf": F, "notes": [], "schedules": []}
engine.read_walls(s, D, pymupdf.Rect(0, 0, 40 * F, 30 * F), [], keep_scale=True)
got = feet(s["walls"])
check("a room drawn with curves that are straight is read as walls", 85 < got < 105, got)

print()
print("curved walls: all checks pass" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
