"""The CAD layers left in a PDF, on small plans drawn here.  python tests/test_cadlayers.py"""
import os
import sys
import tempfile

os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import numpy as np                                          # noqa: E402
import pymupdf                                              # noqa: E402
import cadlayers                                            # noqa: E402
import oldwalls                                             # noqa: E402

FAILS = []
P = 18.0            # 1/4 in to the foot


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


# the names, as offices write them
for name, says in (("A-WALL", ""), ("WALLS EXT", ""), ("XREF PLAN|A-WALL-PRTN", ""), ("Partitions", ""), ("A-WALL-EXST", "old"), ("EX_WALL", "old"), ("A-WALL-NEW", "new"), ("Proposed Walls", "new"), ("A-WALL-DEMO", "gone"), ("Xref_Proposed|A-Wall", ""), ("xref- Existing floor plan|A-Wall", "old"),
                   ("A-WALL-PATT", None), ("WALL HATCH", None), ("L-SITE-WALL", None), ("RETAINING WALL", None), ("WALLPAPER", None), ("E-LITE-WALL", None), ("A-DOOR", None), ("DRYWALLERS", None), ("0", None), (None, None)):
    check(f"Layer {name}: {'no walls' if says is None else says or 'walls'}", cadlayers.kind(name) == says, cadlayers.kind(name))

# a house of 30 by 20 ft: rows of x0, y0, x1, y1, thickness, in feet
OUT = [(5, 5, 35, 5), (5, 25, 35, 25), (5, 5, 5, 25), (35, 5, 35, 25)]
IN = [(15, 5, 15, 25), (15, 15, 35, 15)]
SOFA = [(20, 20, 26, 20)]
row = lambda q, t=0.5: tuple(v * P for v in (*q, t))
size = lambda rows: round(float(sum(np.hypot(r[2] - r[0], r[3] - r[1]) for r in rows)) / P, 1)


def sheet(*parts):
    """A page with each (layer, walls) drawn as the two faces of the walls."""
    doc = pymupdf.open()
    g = doc.new_page(width=1224, height=792)
    for layer, walls in parts:
        oc = doc.add_ocg(layer)
        for x0, y0, x1, y1 in walls:
            nx, ny = (0, 0.25) if y0 == y1 else (0.25, 0)
            for k in (-1, 1):
                g.draw_line(((x0 + k * nx) * P, (y0 + k * ny) * P), ((x1 + k * nx) * P, (y1 + k * ny) * P), color=(0, 0, 0), width=1, oc=oc)
    return g


def put(g, *walls):
    return cadlayers.put(np.array([row(q) for q in walls], float), g.get_drawings(), g.rect, P)


g = sheet(("A-WALL", OUT + IN), ("A-FURN", SOFA))
check("The layer names come with the lines", {d.get("layer") for d in g.get_drawings()} == {"A-WALL", "A-FURN"}, {d.get("layer") for d in g.get_drawings()})
got = put(g, *OUT, IN[0], *SOFA)
check("A wall that was missed comes from its layer, and a sofa goes", got and abs(size(got[0]) - 140) < 2 and abs(got[1] - 20) < 1.5 and abs(got[2] - 6) < 0.5, got and (size(got[0]), got[1:]))
got = put(g, *OUT, *IN)
check("Walls that were read right stay as they are", got and got[1] < 1 and got[2] < 1 and abs(size(got[0]) - 140) < 1, got and got[1:])
check("A layer that tells another story is not used", put(g, *[(50, 5 + 4 * i, 64, 5 + 4 * i) for i in range(8)]) is None)
check("A layer with next to nothing on it is not used", put(sheet(("A-WALL", IN[1:]), ("PLAN", OUT)), *OUT, IN[1]) is None)
check("A sheet without wall layers is left alone", put(sheet(("0", OUT + IN)), *OUT) is None)

# the left wall has a wide window drawn on a layer of its own
split = [q for q in OUT if q != (5, 5, 5, 25)] + [(5, 5, 5, 7), (5, 23, 5, 25)] + IN
got = put(sheet(("A-WALL", split), ("A-GLAZ", [(5, 7, 5, 23)])), *OUT, *IN)
check("A wall goes on past a window", got and got[2] < 1, got and got[1:])
got = put(sheet(("A-WALL", split), ("A-FURN", [(5, 7, 5, 23)])), *OUT, *IN)
check("and not along a counter", got and got[2] > 14, got and got[1:])
steps = [(40, 5 + 0.9 * i, 44, 5 + 0.9 * i) for i in range(8)]
check("Treads on a wall layer are no walls", size(cadlayers.pairs(np.array([(x0 * P, y0 * P, x1 * P, y1 * P) for x0, y0, x1, y1 in steps]), P)) == 0)

# old and new
walls = lambda *qs: [{**({"o": "h", "a": q[0] * P, "b": q[2] * P, "c": q[1] * P} if q[1] == q[3] else {"o": "v", "a": q[1] * P, "b": q[3] * P, "c": q[0] * P}), "len_ft": float(abs(q[2] - q[0]) + abs(q[3] - q[1])), "thick_in": 6.0, "code": "WD-WALL-2X4"} for q in qs]
feet = lambda ws, f=lambda w: True: round(sum(w["len_ft"] for w in ws if f(w)))


def marked(*parts):
    g = sheet(*parts)
    s = {"id": "a", "title": "PROPOSED FIRST FLOOR PLAN", "plans": ["PROPOSED FIRST FLOOR PLAN"], "kind": "drawing", "vector": True, "ppf": P, "walls": walls(*OUT, *IN), "notes": []}
    oldwalls.mark(g, s, g.get_drawings(), g.get_text("words"))
    return s


s = marked(("A-WALL-EXST", OUT), ("A-WALL-NEW", IN))
check("Layers for both tell all the walls apart", s.get("told") == "layer" and abs(feet(s["walls"], lambda w: w.get("stays")) - 100) <= 2 and feet(s["walls"]) == 140, (s.get("told"), feet(s["walls"], lambda w: w.get("stays"))))
oldwalls.settle({"info": {}, "sheets": [s]})
check("and the sheet says so", any("a layer of their own" in n for n in s["notes"]), s["notes"])
s = marked(("A-WALL-EXST", OUT), ("A-WALL", IN))
check("With a layer for old walls only, the others wait for other signs", not s.get("told") and feet(s["walls"], lambda w: w.get("laid")) == 100, (s.get("told"), feet(s["walls"], lambda w: w.get("laid"))))
oldwalls.settle({"info": {}, "sheets": [s]})
check("and with no other sign they are new", s.get("told") == "layer" and feet(s["walls"], lambda w: not w.get("stays")) == 40, (s.get("told"), feet(s["walls"], lambda w: not w.get("stays"))))
s = marked(("A-WALL", OUT + IN))
check("One plain layer tells nothing of old and new", not s.get("told") and not any("laid" in w or w.get("stays") for w in s["walls"]))
g = sheet(("A-WALL-EXST", [OUT[0]]), ("A-WALL-NEW", [(5, 25, 35, 25)]))
flags, both = cadlayers.ages([row(OUT[0]), row(OUT[1]), row(IN[0])], g.get_drawings(), g.rect, P)
check("Half a foot at a time", both and all(flags[0]) and not any(flags[1]) and all(flags[2]), (both, flags[2][:3]))

print("CAD layers:", "all checks pass" if not FAILS else f"{len(FAILS)} failed: {FAILS}")
sys.exit(bool(FAILS))
