"""Old walls told from new floor by floor, on small plans made up here.  python tests/test_old_floors.py"""
import copy
import os
import sys
import tempfile

os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf                                              # noqa: E402
import cellar                                               # noqa: E402
import oldwalls                                             # noqa: E402
import surety                                               # noqa: E402
import woodwalls                                            # noqa: E402

FAILS = []
P = 18.0


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def wall(x0, y0, x1, y1, thick=6.0, **k):
    """A wall from corner to corner, in feet."""
    w = {"o": "h", "a": x0 * P, "b": x1 * P, "c": y0 * P} if y0 == y1 else {"o": "v", "a": y0 * P, "b": y1 * P, "c": x0 * P}
    return {**w, "len_ft": abs(x1 - x0) + abs(y1 - y0), "thick_in": thick, "code": "PART-600-2S", **k}


def box(x, y, w, h, *more, thick=6.0, **k):
    return [wall(x, y, x + w, y, thick, **k), wall(x + w, y, x + w, y + h, thick, **k), wall(x, y + h, x + w, y + h, thick, **k), wall(x, y, x, y + h, thick, **k), *more]


def plan(sid, title, walls, plans=(), **k):
    """A sheet. plans: (title, x, y) in feet."""
    return {"id": sid, "sheet_no": sid, "title": title, "kind": "drawing", "vector": True, "ppf": P, "scale": "1/4\" = 1'-0\"", "scale_ok": True, "walls": copy.deepcopy(walls), "notes": [], "schedules": [],
            "plans": [q[0] for q in plans], "plan_at": [[q[1] * P, q[2] * P] for q in plans], "framing": {"home": True, "wood": 3}, "spaces": {"rooms": []}, **k}


project = lambda *s: {"id": "t", "info": {"studs": "wood", "wall_height": 9}, "sheets": list(s), "files": [], "takeoff": [{"method": "geometry"}]}
ft = lambda ws, on=lambda w: True: round(sum(w["len_ft"] for w in ws if on(w)))
stays = lambda ws: ft(ws, lambda w: w.get("stays"))

# three floors as they are on one sheet, two of them as they will be on another
first, second = lambda x, y, *m: box(x, y, 30, 20, wall(x + 12, y, x + 12, y + 20), *m), lambda x, y, *m: box(x, y, 26, 20, wall(x, y + 8, x + 26, y + 8), *m)
was = plan("A1", "EXISTING FLOOR PLANS", box(5, 5, 30, 20) + first(45, 5) + second(85, 5), [("EXISTING BASEMENT PLAN", 6, 30), ("EXISTING FIRST FLOOR PLAN", 46, 30), ("EXISTING SECOND FLOOR PLAN", 86, 30)])
new = plan("A2", "FLOOR PLANS", first(5, 5, wall(23, 5, 23, 25)) + second(50, 5, wall(66, 5, 66, 13)), [("FIRST FLOOR PLAN", 6, 30), ("SECOND FLOOR PLAN", 51, 30)])
p = project(was, new)
woodwalls.apply(p)
got = got_plan = p["sheets"][1]
check("Each new floor is held against the same floor as it is", got.get("told") == "plan" and abs(ft(got["walls"]) - stays(got["walls"]) - 28) <= 2, (got.get("told"), ft(got["walls"]), stays(got["walls"])))
again = copy.deepcopy(got["walls"])
woodwalls.apply(p)
check("Pricing it again changes nothing", got["walls"] == again)

# a floor that is only shown as it is, beside the one that changes
mixed = plan("A1", "EXISTING AND PROPOSED FLOOR PLANS", second(5, 5, wall(21, 5, 21, 13)) + first(85, 5), [("PROPOSED 3RD FLOOR", 6, 30), ("EXISTING 3RD FLOOR", 46, 30), ("EXISTING 2ND FLOOR", 86, 30)], before=second(45, 5))
p = project(mixed)
woodwalls.apply(p)
check("A floor shown only as it is holds no new wall", abs(ft(mixed["walls"]) - stays(mixed["walls"]) - 8) <= 2, (ft(mixed["walls"]), stays(mixed["walls"])))

# a new window in an old outside wall
gap = [wall(5, 5, 15, 5), wall(23, 5, 35, 5), *box(5, 5, 30, 20)[1:]]
p = project(plan("A1", "EXISTING FIRST FLOOR PLAN", gap), plan("A2", "PROPOSED FIRST FLOOR PLAN", box(5, 5, 30, 20, wall(20, 5, 20, 25))))
woodwalls.apply(p)
check("An opening in an old outside wall is part of that wall", abs(ft(p["sheets"][1]["walls"]) - stays(p["sheets"][1]["walls"]) - 20) <= 2, stays(p["sheets"][1]["walls"]))

# a key against the plan as it is
WHITE, GRAY = [0.0, 0.0, 0.0], [0.0, 1.0, 0.4]
key = {"old": [GRAY], "new": [WHITE]}


def keyed(look_was, look_now, says):
    """The same rooms before and after, all in the same place; says: which walls the key calls old."""
    a = plan("A1", "EXISTING FIRST FLOOR PLAN", [dict(w, look=look_was) for w in first(5, 5)])
    b = plan("A2", "PROPOSED FIRST FLOOR PLAN", [dict(w, look=look_now, stays=i in says) for i, w in enumerate(first(5, 5))], told="key", key=key)
    p = project(a, b)
    woodwalls.apply(p)
    return ft(b["walls"]), stays(b["walls"])


all_, old = keyed(WHITE, WHITE, {0})
check("A key the existing plan does not follow gives way to that plan", old == all_, (all_, old))
all_, old = keyed(GRAY, WHITE, {0})
check("A key the existing plan follows is believed: walls rebuilt in place are new", old == 30, (all_, old))
all_, old = keyed(WHITE, GRAY, {0, 1, 2})
check("So is a key the walls that stay were drawn over to fit", old == 80, (all_, old))

rooms = [wall(5, 5, 13, 5), wall(13, 5, 19, 5), wall(19, 5, 35, 5), *box(5, 5, 30, 20)[1:], wall(23, 5, 23, 11), wall(23, 11, 23, 25)]
a = plan("A1", "EXISTING FIRST FLOOR PLAN", [dict(w, look=GRAY) for w in rooms])
b = plan("A2", "PROPOSED FIRST FLOOR PLAN", [dict(w, look=WHITE if i in (1, 6) else GRAY, stays=i not in (1, 6)) for i, w in enumerate(rooms)], told="key", key=key)
woodwalls.apply(project(a, b))
new = [w for w in b["walls"] if not w.get("stays")]
check("A short new wall indoors stays new, a window in an old outside wall does not", len(new) == 1 and new[0]["o"] == "v" and new[0]["len_ft"] == 6, [(w["o"], w["len_ft"]) for w in new])


# what is a key
def samples(*lines, boxes=()):
    g = pymupdf.open().new_page(width=1224, height=792)
    for x, y, t in lines:
        g.insert_text((x, y), t, fontsize=9)
    for x, y, how in boxes:
        g.draw_rect(pymupdf.Rect(x, y, x + 50, y + 9), color=(0, 0, 0), fill=how, width=1)
    return oldwalls.key(oldwalls.picture(g), g.get_drawings(), g.get_text("words"))


dark = (0.5, 0.5, 0.5)
got = samples((165, 609, "NEW 2x4 WALL W/ GWB"), boxes=[(100, 600, dark)])
check("A note beside a small box is not a key", not got["old"] and not got["new"], got)
got = samples((100, 580, "WALL LEGEND"), (165, 609, "NEW WALL"), boxes=[(100, 600, dark)])
check("Half a key under its heading is one", len(got["new"]) == 1, got)
got = samples((100, 580, "WALL KEY"), (165, 609, "EXISTING"), (165, 634, "PROPOSED"), boxes=[(100, 600, None), (100, 625, dark)])
check("Existing over proposed, with nothing said of walls", len(got["old"]) == len(got["new"]) == 1, got)
got = samples((100, 580, "PLAN KEY"), (165, 609, "NEW CONSTRUCTION"), (165, 634, "EXISTING TO REMAIN"), boxes=[(100, 600, None), (100, 625, dark), (25, 620, None)])
check("A mark further off beside a sample is not taken with it", len(got["old"]) == len(got["new"]) == 1 and got["at"]["old"][0][0] > 95, got)
got = samples((100, 580, "GRAPHIC LEGEND"), (165, 609, "NEW PARTITION OR WALL"), boxes=[(100, 600, None)])
check("An open sample for a new wall in a house that is all new tells nothing apart", not got["old"] and not got["new"], got)
got = samples((100, 580, "LEGEND"), (165, 609, "NEW WALL"), (400, 300, "EXISTING STAIR TO REMAIN"), boxes=[(100, 600, None)])
check("With something there already on the plan it does", len(got["new"]) == 1, got)
got = samples((100, 580, "SYMBOLS"), (165, 609, "(N) 2X4 STUD WALL"), (165, 634, "(E) STUD WALL"), boxes=[(100, 600, dark), (100, 625, None)])
check("(N) and (E) stand for new and existing", len(got["old"]) == len(got["new"]) == 1 and got["new"][0][1] > 0.5 > got["old"][0][1], got)
row = lambda y, n, *w: [(100 + 40 * k, y, 135 + 40 * k, y + 8, t, n, 0, k) for k, t in enumerate(w)]
got = [q[4] for q in oldwalls._lines(row(100, 0, "LAA", "(N)", "2X6", "STUD", "WALL") + row(120, 1, "(\u20ac)", "STUD", "WALL") + row(140, 2, "(E)", "WINDOW"))]
check("What was read out of the sample goes, a euro sign is an E, a window stays as written", got == ["NEW 2X6 STUD WALL", "EXISTING STUD WALL", "(E) WINDOW"], got)

# "no new work at the upper floor"
note = row(200, 0, "NOTE:", "THERE", "IS", "NO", "NEW") + row(212, 1, "WORK", "AT", "THE", "UPPER") + row(224, 2, "FLOOR")
check("A note over three lines that no work is done on a floor", len(oldwalls.idle(note)) >= 1, oldwalls.idle(note))
check("Notes on other matters are not that", not any(oldwalls.idle(row(200, 0, *t.split())) for t in ("NO WORK SHALL START ON THE FLOOR", "NO CHANGE IN FLOOR LEVEL", "NO WORK IN THIS AREA", "NEW FLOOR", "NO CHANGE TO FLOOR FINISH")))
two = {"id": "1-1", "title": "FLOOR PLANS", "ppf": 18.0, "plans": ["UPPER FLOOR PLAN", "LOWER FLOOR PLAN"], "plan_at": [[200, 700], [1000, 700]], "idle": [[250, 400]],
       "walls": box(5, 5, 20, 24) + box(50, 5, 20, 24)}
oldwalls.by_idle(two)
check("The floor that carries the note stands already, the floor beside it does not", [bool(w.get("stays")) for w in two["walls"]] == [True] * 4 + [False] * 4 and two["told"] == "idle", [w.get("stays") for w in two["walls"]])

# a basement drawn beside the first floor
low = box(5, 5, 40, 24, wall(20, 5, 20, 29, 4.0), thick=12.0)
well = [wall(10, 29, 10, 32), wall(10, 32, 15, 32), wall(15, 29, 15, 32)]
s = plan("A1", "FLOOR PLANS", low + well + first(60, 5), [("BASEMENT", 6, 38), ("FIRST FLOOR", 61, 38)])
woodwalls.mark_outside(s["walls"], [], P)
p = project(s)
woodwalls.apply(p)
priced = [w for w in s["walls"] if w["code"] in woodwalls.WALLS]
check("A basement beside another floor: its foundation and window wells are not studs", ft(priced) == 24 + ft(first(60, 5)), (ft(priced), 24 + ft(first(60, 5))))
check("A window well is found by its shape", len(cellar._wells([dict(w, outside=True) for w in low + well], P)) == 3)
check("A plain box is no window well", not cellar._wells([dict(w, outside=True) for w in low], P))

# what BidLine says about it
p = project(was, got_plan)
woodwalls.apply(p)
q = surety.judge(p)
check("A remodel nobody has looked at is not called sure", q["level"] == "unsure" and any("by itself" in x["what"] for x in q["why"]), q)

# ---- notes plotted as strokes on a sheet whose titles are text (section 292)
import engine                                               # noqa: E402


def sheet(notes, drawn):
    """A plan with its title as text, and notes put down as text or as strokes."""
    doc = pymupdf.open()
    page = doc.new_page(width=1200, height=800)
    page.insert_text((100, 780), "FIRST FLOOR PLAN", fontsize=14)
    if drawn:
        other = pymupdf.open()
        q = other.new_page(width=1200, height=800)
        for i in range(notes):
            q.insert_text((800, 40 + 14 * i), "REPLACE THE FLOOR IN THIS ROOM", fontsize=9)
        page.insert_image(page.rect, stream=q.get_pixmap(matrix=pymupdf.Matrix(3, 3)).tobytes("png"))
    else:
        for i in range(notes):
            page.insert_text((800, 40 + 14 * i), "REPLACE THE FLOOR IN THIS ROOM", fontsize=9)
    return page


got = [engine.plotted_lines(q, q.get_text("words")) for q in (sheet(50, True), sheet(50, False), sheet(3, True))]
check("Notes drawn as strokes are seen in the picture, notes written as text are not counted", got[0] >= 40 and got[1] < 5 and got[2] < 40, got)
row = lambda text, x, y, n: [(x + 30 * i, y, x + 30 * i + 6 * len(t), y + 10, t, n, 0, i) for i, t in enumerate(text.split())]
read = [w for r in (row("SOLID WALLS ARE EXISTING WALLS TO REMAIN", 100, 100, 1), row("OPEN WALLS ARE NEW", 100, 114, 2), row("PAINT ALL TRIM", 100, 400, 3)) for w in r]
got = [" ".join(w[4] for w in r) for r in engine.new_or_old(read)]
check("Of what the picture says, only the lines on new and old are taken over", len(got) == 2 and not any("TRIM" in x for x in got), got)

two = {"id": "1-1", "title": "FLOOR PLANS", "ppf": 18.0, "plans": ["PROPOSED UPPER FLOOR PLAN - NO CHANGE", "PROPOSED LOWER FLOOR PLAN"], "plan_at": [[200, 700], [1000, 700]],
       "walls": [wall(5 + d, 5, 20 + d, 5) for d in (0, 45)] + [wall(5 + d, 5, 5 + d, 30) for d in (0, 45)]}
oldwalls.by_idle(two)
check("A floor whose title says NO CHANGE stands already", [bool(w.get("stays")) for w in two["walls"]] == [True, False, True, False], [w.get("stays") for w in two["walls"]])

# rooms called existing, on a set with no key and no plan of the house as it is
put = lambda text, x, y, n: [(x * P + 40 * i, y * P, x * P + 40 * i + 6 * len(t), y * P + 9, t, n, 0, i) for i, t in enumerate(text.split())]
said = oldwalls.names(put("EXISTING KITCHEN", 8, 10, 1) + put("(E) BEDROOM", 8, 18, 2) + put("EXISTING", 20, 9.3, 3) + put("BATHROOM", 20, 10, 4) + put("NEW BEDROOM", 48, 12, 5) + put("EXISTING FIRST FLOOR PLAN", 8, 40, 6))
check("Which rooms a plan calls existing", [q[2] for q in said] == [True, True, True, False], said)
from oldwalls import _ends                                  # noqa: E402
old, more = box(5, 5, 30, 20, wall(18, 5, 18, 25)), [wall(35.5, 5, 60, 5), wall(60, 5, 60, 25), wall(35.5, 25, 60, 25)]
rooms = [[10 * P, 10 * P, True], [10 * P, 20 * P, True], [26 * P, 15 * P, True], [48 * P, 15 * P, False]]
fill = lambda ws: [{"tone": 60, "ft": 69, "walls": [[*(float(v) for e in _ends(w) for v in e), 9.0] for w in ws]}]
s = plan("A1", "FIRST FLOOR PLAN", old + more, [("FIRST FLOOR PLAN", 6, 30)], names=rooms, fills=fill(more))
oldwalls.settle(project(s))
check("One fill round the rooms not called existing is the new work", s.get("told") == "names" and abs(ft(s["walls"]) - stays(s["walls"]) - 69) <= 3, (s.get("told"), ft(s["walls"]), stays(s["walls"])))
s = plan("A1", "FIRST FLOOR PLAN", old + more, [("FIRST FLOOR PLAN", 6, 30)], names=rooms, fills=fill(old + more))
oldwalls.settle(project(s))
check("One fill round all of them says nothing", not s.get("told") and not stays(s["walls"]), s.get("told"))

print("old floors:", "all checks pass" if not FAILS else f"{len(FAILS)} failed: {FAILS}")
sys.exit(bool(FAILS))
