"""New walls checked against the lines of the existing plan itself, on small plans drawn here.  python tests/test_underlay.py"""
import copy, os, sys, tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf  # noqa: E402
import oldwalls, underlay  # noqa: E402

FAILS = []
P = 18.0            # 1/4 in to the foot


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def wall(x0, y0, x1, y1, thick=6.0, **k):
    w = {"o": "h", "a": x0 * P, "b": x1 * P, "c": y0 * P} if y0 == y1 else {"o": "v", "a": y0 * P, "b": y1 * P, "c": x0 * P}
    return {**w, "len_ft": abs(x1 - x0) + abs(y1 - y0), "thick_in": thick, "code": "PART-600-2S", **k}


HOUSE = [(5, 5, 35, 5), (35, 5, 35, 25), (5, 25, 35, 25), (5, 5, 5, 25), (20, 5, 20, 25), (20, 15, 35, 15)]
WING = [(35, 8, 50, 8), (50, 8, 50, 22), (35, 22, 50, 22)]
new = lambda s: round(sum(w["len_ft"] for w in s["walls"] if not w.get("stays")))


def page(walls, dx=0.0, dy=0.0, boards=None, picture=False):
    """The walls drawn as two thin faces, moved by dx, dy feet."""
    doc = pymupdf.open()
    g = doc.new_page(width=1224, height=792)
    for x0, y0, x1, y1 in walls:
        g.draw_rect(pymupdf.Rect((min(x0, x1) + dx - .25) * P, (min(y0, y1) + dy - .25) * P, (max(x0, x1) + dx + .25) * P, (max(y0, y1) + dy + .25) * P), color=(0, 0, 0), width=0.7)
    if boards:
        x0, y0, x1, y1 = (v * P for v in boards)
        y = y0
        while y <= y1:
            g.draw_line((x0, y), (x1, y), color=(0, 0, 0), width=0.4)
            y += P / 2
    if picture:                     # the same sheet as a scan: no lines in the file
        px = g.get_pixmap(dpi=150)
        flat = pymupdf.open().new_page(width=1224, height=792)
        flat.insert_image(flat.rect, pixmap=px)
        return flat
    return g


def sheets(old_page, read, dx=0.0, dy=0.0, walls=HOUSE + WING):
    """An existing plan of which only some walls were read, and the proposed plan of the same floor."""
    move = lambda q: (q[0] + dx, q[1] + dy, q[2] + dx, q[3] + dy)
    was = {"id": "1-1", "kind": "drawing", "title": "EXISTING FIRST FLOOR PLAN", "ppf": P, "walls": [wall(*move(q)) for q in read], "notes": []}
    now = {"id": "1-2", "kind": "drawing", "title": "PROPOSED FIRST FLOOR PLAN", "ppf": P, "walls": [wall(*q) for q in walls], "notes": []}
    underlay.keep(old_page, was)
    return was, now


# half of the old walls were not read, and the drawing stands elsewhere on its sheet
part = [HOUSE[0], HOUSE[1], HOUSE[2], HOUSE[3]]
was, now = sheets(page(HOUSE, 3, 7), part, 3, 7)
check("the lines of an existing plan are kept", len(was.get("under") or []) == 1 and was["under"][0]["floors"] == ["first"], was.get("under"))
check("and take little room", len(was["under"][0]["bits"]) < 5000, len(was["under"][0]["bits"]))
check("a proposed plan keeps none", (underlay.keep(page(HOUSE), now), "under" not in now)[1])
check("walls on the old lines stand there already", underlay.tell(now, [was, now]) and new(now) == 44, new(now))
check("no wall is lost", round(sum(w["len_ft"] for w in now["walls"])) == round(sum(wall(*q)["len_ft"] for q in HOUSE + WING)))

was, now = sheets(page(HOUSE, 3, 7, picture=True), part, 3, 7)
check("the same when the existing plan is a picture", underlay.tell(now, [was, now]) and new(now) == 44, new(now))

# a small house inside a much larger new one: under a third of the walls stand on old lines, and at no other place do nearly as many
BIG = [(35, 25, 35, 42), (5, 42, 61, 42), (61, 5, 61, 42), (35, 5, 61, 5), (43, 5, 43, 11), (5, 25, 5, 42), (9, 25, 9, 38), (16, 29, 16, 42), (27, 25, 27, 33), (35, 11, 54, 11), (43, 33, 61, 33), (54, 11, 54, 28), (9, 29, 24, 29), (47, 19, 61, 19), (24, 33, 24, 42), (40, 28, 40, 42), (35, 16, 47, 16), (24, 38, 35, 38), (47, 28, 57, 28), (57, 19, 57, 33)]
was, now = sheets(page(HOUSE, 3, 7), part, 3, 7, walls=HOUSE + [(*q, 12.0) for q in BIG])
top, rest, *_ = underlay._lay(now["walls"], P, underlay._open(was["under"][0]))
check("a poorer fit counts where no other place comes near it", underlay.LOW <= top < underlay.FIT and top >= underlay.PLAIN * rest and underlay.tell(now, [was, now]) and abs(new(now) - sum(wall(*q)["len_ft"] for q in BIG)) <= 4, (round(top, 2), round(rest, 2), new(now)))

# much more new wall, and the fit falls under what counts by itself: it still does where both sheets lie corner on corner
MORE = HOUSE + [(*q, 12.0) for q in BIG] + [(a + 30, b + 40, c + 30, d + 40, 12.0) for a, b, c, d in BIG]
got = {}
for dx, dy in ((0, 0), (3, 7)):
    was, now = sheets(page(HOUSE, dx, dy), part, dx, dy, walls=MORE)
    for q in (was, now):
        q.update(w=1224, h=792)
    top, rest, *_ = underlay._lay(now["walls"], P, underlay._open(was["under"][0]))
    got[dx] = (round(top, 2), round(rest, 2), underlay.tell(now, [was, now]))
check("a low share counts when both plans stand in the same place on their sheets, and not elsewhere", got[0][0] < underlay.LOW and got[0][2] and not got[3][2], got)

# a longer wall is cut where the new work begins
was, now = sheets(page(HOUSE), part, walls=[(5, 5, 50, 5), *HOUSE[1:]])
underlay.tell(now, [was, now])
check("a wall that runs on is cut there", abs(new(now) - 15) <= 1, new(now))

# a different house
other = [(5, 5, 17, 5), (17, 5, 17, 50), (5, 50, 17, 50), (5, 5, 5, 50), (5, 13, 17, 13), (5, 32, 17, 32)]
was, now = sheets(page(other), other)
before = copy.deepcopy(now["walls"])
check("the plan of another house tells nothing", not underlay.tell(now, [was, now]) and now["walls"] == before, new(now))

# another floor
was, now = sheets(page(HOUSE), part)
now["title"] = "PROPOSED SECOND FLOOR PLAN"
check("nor does another floor", not underlay.tell(now, [was, now]))

# roof boards beside the old house are not faces of a wall
was, now = sheets(page(HOUSE, boards=(36, 5, 52, 25)), part, walls=HOUSE + [(37, 10, 50, 10), (37, 20, 50, 20)])
underlay.tell(now, [was, now])
check("a new wall over old roof boards is new", new(now) == 26, new(now))

# a stud wall against the inside of an old foundation, where the old plan has the edge of the floor
thick = dict(thick=12.0, stays=True)
was, now = sheets(page(HOUSE + [(6, 6, 34, 6)]), part, walls=[])
now["walls"] = [wall(*q, **thick) for q in HOUSE[:4]] + [wall(*q) for q in HOUSE[4:]] + [wall(6, 6, 34, 6, thick=4.5)]
got = underlay.tell(now, [was, now])
check("a stud wall that lines an old wall is new", got and new(now) == 28, (got, new(now)))

# through the whole set, with a wall that was told old before
was, now = sheets(page(HOUSE, 3, 7), part, 3, 7)
p = {"info": {"name": "House"}, "files": [], "sheets": [was, now], "totals": {}}
oldwalls.settle(p)
check("the set takes it in", now.get("told") == "plan" and new(now) == 44, (now.get("told"), new(now)))
check("and says so on the sheet", any("existing plan" in n for n in now["notes"]), now["notes"])
once = copy.deepcopy(now["walls"])
oldwalls.settle(p)
check("a second time changes nothing", now["walls"] == once)

bare = {"id": "1-1", "title": "EXISTING FIRST FLOOR PLAN", "ppf": P, "walls": [], "under": 1}
underlay.keep(page(HOUSE), bare)
check("a sheet without walls keeps nothing", "under" not in bare)

print("\nFAILED: " + ", ".join(FAILS) if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
