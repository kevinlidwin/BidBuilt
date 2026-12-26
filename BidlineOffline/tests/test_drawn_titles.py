"""Names of drawings that are plotted as outlines are read from the picture of the sheet (engine.bare_lettering)."""
import os, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())

import pymupdf
import engine, wallsense

FAILS = []


def check(what, ok, got=None):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


def page(titled):
    """A sheet with a plan of 200 short lines, a room name and a title block with a scale note; the plan's own title is text or not."""
    d = pymupdf.open()
    p = d.new_page(width=1224, height=792)
    for i in range(200):
        p.draw_line((100 + 4 * i, 100), (100 + 4 * i, 110 + i % 7))
    p.insert_text((300, 300), "KITCHEN", fontsize=10)
    p.insert_text((60, 750), "DATE: 06.19.17", fontsize=7)
    p.insert_text((60, 760), "SCALE: 1/4\" = 1'-0\"", fontsize=7)
    if titled:
        p.insert_text((100, 600), "PROPOSED FIRST FLOOR PLAN", fontsize=14)
        p.insert_text((100, 615), "SCALE: 1/4\" = 1'-0\"", fontsize=8)
    return p


p = page(False)
check("a sheet with a scale note and no titled drawing has its titles drawn", engine.bare_lettering(p, p.get_text()))
p = page(True)
check("a sheet whose drawing is titled in text does not", not engine.bare_lettering(p, p.get_text()))
d = pymupdf.open()
q = d.new_page(width=612, height=792)
q.insert_text((60, 100), "SCALE: 1/4\" = 1'-0\"", fontsize=8)
check("a page with next to no lines does not", not engine.bare_lettering(q, q.get_text()))
check("a line names a drawing by PLAN, ELEVATION or SECTION, not by a floor in a note", engine.NAMED.search("EXISTING ATTIC FLOOR PLAN") and engine.NAMED.search("Existing Northeast Building Elevation") and not engine.NAMED.search("UP 13R TO 2ND FLOOR") and not engine.NAMED.search("PLANTER"))
# words read from the picture stand in lines of their own
words = [(100, 590, 180, 604, "PROPOSED", 100000, 0, 0), (184, 590, 230, 604, "FIRST", 100000, 0, 1), (234, 590, 280, 604, "FLOOR", 100000, 0, 2), (284, 590, 320, 604, "PLAN", 100000, 0, 3),
         (100, 608, 130, 616, "Scale:", 100001, 0, 0), (134, 608, 160, 616, "1/4\"", 100001, 0, 1), (164, 608, 172, 616, "=", 100001, 0, 2), (176, 608, 210, 616, "1'-0\"", 100001, 0, 3)]
got = wallsense.views(page(False).get_text("words") + words)
check("the title read from the picture names the drawing as a floor plan", any(v["title"] == "PROPOSED FIRST FLOOR PLAN" and v["rank"] == 2 for v in got), got)

print()
print("drawn titles: all checks pass" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
