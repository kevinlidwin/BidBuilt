"""Door, window, finish and fixture schedules read into quantities (schedtable.py, schedpic.py, schedules.py), on sheets this
test draws itself. Run: python tests/test_schedules.py"""
import io, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_schedules_test_")
os.environ["BIDLINE_READ_HERE"] = "1"
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import docintel, engine, geometry, schedpic, schedtable, schedules, server, store  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" and not ok else ""))
    if not ok:
        FAILS.append(label)


def table(pg, x, y, title, widths, head, rows, size=8, rh=18, lines=True, dots=()):
    """A schedule drawn at x, y: returns the y under it. A row that is one string is a heading across the table."""
    pg.insert_text((x, y), title, fontsize=13)
    y += 8
    w = sum(widths)
    for i, r in enumerate([head] + rows):
        if lines:
            pg.draw_line((x, y), (x + w, y), width=.6)
        cx = x
        if isinstance(r, str):
            pg.insert_text((x + 4, y + rh - 5), r, fontsize=size)
        else:
            for c, wd in zip(r, widths):
                if lines:
                    pg.draw_line((cx, y), (cx, y + rh), width=.6)
                if c == "*":
                    pg.draw_circle((cx + wd / 2, y + rh / 2), 3, fill=(0, 0, 0), color=None)
                elif c:
                    pg.insert_text((cx + 4, y + rh - 5), c, fontsize=size)
                cx += wd
        if lines:
            pg.draw_line((x + w, y), (x + w, y + rh), width=.6)
        y += rh
    if lines:
        pg.draw_line((x, y), (x + w, y), width=.6)
    return y


def corner(pg, no, title):
    pg.insert_text((1330, 1000), no, fontsize=30)
    pg.insert_text((1250, 950), title, fontsize=12)


# ---------------------------------------------------------------- sizes
S = schedules.size
check("feet and inches", S("3'-0\" x 6'-8\"") == (1, 36, 80, None), S("3'-0\" x 6'-8\""))
check("a pair with a thickness", S("(2) 3'-0\" X 7'-0\" X 1 3/4\"") == (2, 36, 84, 1.75), S("(2) 3'-0\" X 7'-0\" X 1 3/4\""))
check("two leaves with an at sign", S("2 @ 3'-0\" x 7'-0\"")[:3] == (2, 36, 84))
check("a pair in words", S("PR 3070") == (2, 36, 84, None) and S("PAIR 3'-0\" x 7'-0\"")[0] == 2, S("PR 3070"))
check("two leaves with a dash", S("2-3'-0\" x 7'-0\"") == (2, 36, 84, None), S("2-3'-0\" x 7'-0\""))
check("sizes run together", S("3068") == (1, 36, 80, None) and S("21068") == (1, 34, 80, None), (S("3068"), S("21068")))
check("inches alone", S("36\" x 84\"")[:3] == (1, 36, 84) and S("36 x 84")[:3] == (1, 36, 84))
check("spaces round the dash, and about", S("± 3' - 0 1/2\" x 7' - 0\"")[:3] == (1, 36.5, 84), S("± 3' - 0 1/2\" x 7' - 0\""))
check("what is no size gives none", S("EXISTING")[1:] == (None, None, None) and S("SEE PLAN")[1] is None)
check("inches are written back as feet", schedules.feet(36.5) == "3'-0 1/2\"" and schedules.feet(80) == "6'-8\"")

# ---------------------------------------------------------------- a small set
doc = pymupdf.open()
a1 = doc.new_page(width=1440, height=1040)                  # floor plan at 1/4" = 1'-0": 18 points a foot
corner(a1, "A101", "FIRST FLOOR PLAN")
a1.insert_text((100, 960), "SCALE: 1/4\" = 1'-0\"", fontsize=12)
T = 9                                                       # six inch walls


def wall(x0, y0, x1, y1):
    a1.draw_rect((x0, y0, x1, y1), width=1, fill=(.6, .6, .6))


X, Y = [100, 460, 820, 1180], [100, 460]
wall(X[0] - T, Y[0] - T, X[-1] + T, Y[0]); wall(X[0] - T, Y[1], X[-1] + T, Y[1] + T)
for x in X:
    wall(x - T / 2, Y[0], x + T / 2, Y[1])
for i in range(60):                                         # a dimension line's ticks, so the sheet has as many lines as a real one
    a1.draw_line((100 + 18 * i, 520), (104 + 18 * i, 516), width=.4)
for x, name, no in ((180, "OFFICE", "101"), (540, "BREAK ROOM", "102"), (900, "STORAGE", "103")):
    a1.insert_text((x, 200), name, fontsize=12)
    a1.insert_text((x, 220), no, fontsize=10)
for t, x, y in (("W1", 200, 85), ("W1", 300, 85), ("W1", 560, 85), ("W2", 950, 85)):
    a1.insert_text((x, y), t, fontsize=8)
a6 = doc.new_page(width=1440, height=1040)
corner(a6, "A601", "SCHEDULES")
y = table(a6, 60, 60, "DOOR SCHEDULE", [50, 110, 40, 60, 70, 70, 60, 200],
          ["NO.", "SIZE", "NEW", "EXISTING", "MATERIAL", "FRAME", "RATING", "REMARKS"],
          [["101A", "3'-0\" x 7'-0\"", "*", "", "WD", "HM", "", ""], ["101B", "(2) 3'-0\" x 7'-0\"", "*", "", "HM", "HM", "45 MIN", ""],
           "NORTH SIDE", ["102", "3'-0\" x 7'-0\"", "", "*", "WD", "HM", "", "EXISTING TO REMAIN"], ["103", "3'-0\" x 1'-0\"", "*", "", "WD", "HM", "", ""],
           ["104", "4'-0\" x 7'-0\"", "*", "", "", "", "", "CASED OPENING"], ["105", "", "*", "", "WD", "HM", "", ""]])
y = table(a6, 60, y + 50, "WINDOW SCHEDULE", [50, 110, 90, 200], ["MARK", "SIZE", "TYPE", "REMARKS"],
          [["W1", "3'-0\" x 5'-0\"", "FIXED", ""], ["W2", "2'-0\" x 4'-0\"", "AWNING", ""]])
y = table(a6, 60, y + 50, "ROOM FINISH SCHEDULE", [50, 110, 70, 60, 55, 55, 55, 55, 80, 70],
          ["NO.", "ROOM NAME", "FLOOR", "BASE", "NORTH", "EAST", "SOUTH", "WEST", "CEILING", "REMARKS"],
          [["101", "OFFICE", "CPT-1", "RB-1", "PT-1", "PT-1", "PT-1", "PT-1", "ACT-1", ""], ["102", "BREAK ROOM", "LVT-1", "RB-1", "PT-1", "PT-1", "PT-2", "PT-1", "ACT-1", ""],
           ["103", "STORAGE", "EXISTING", "RB-1", "PT-1", "PT-1", "PT-1", "PT-1", "EXPOSED", ""], ["109", "CLOSET", "LVT-1", "RB-1", "PT-1", "PT-1", "PT-1", "PT-1", "ACT-1", ""]])
table(a6, 780, 60, "FINISH LEGEND", [60, 160, 120], ["CODE", "DESCRIPTION", "MANUFACTURER"],
      [["CPT-1", "CARPET TILE", "ANY"], ["LVT-1", "LUXURY VINYL TILE", "ANY"], ["RB-1", "RUBBER BASE", "ANY"], ["PT-1", "PAINT, EGGSHELL", "ANY"], ["PT-2", "PAINT, ACCENT", "ANY"], ["ACT-1", "ACOUSTICAL TILE", "ANY"]])
p1 = doc.new_page(width=1440, height=1040)
corner(p1, "P101", "PLUMBING FLOOR PLAN")
for t, x, y in (("WC-1", 200, 200), ("WC-1", 300, 200), ("L-1", 400, 200), ("FD-1", 500, 300)):
    p1.insert_text((x, y), t, fontsize=9)
p6 = doc.new_page(width=1440, height=1040)
corner(p6, "P601", "PLUMBING SCHEDULES")
table(p6, 60, 60, "PLUMBING FIXTURE SCHEDULE", [60, 260, 50, 50, 50, 50, 120], ["MARK", "DESCRIPTION", "CW", "HW", "WASTE", "VENT", "MODEL"],
      [["WC-1", "WATER CLOSET, FLOOR MOUNTED", "1\"", "", "4\"", "2\"", "A-1"], ["L-1", "LAVATORY, WALL HUNG", "1/2\"", "1/2\"", "2\"", "1 1/2\"", "B-2"],
       ["FD-1", "FLOOR DRAIN", "", "", "3\"", "2\"", "C-3"], ["MS-1", "MOP SINK", "1/2\"", "1/2\"", "3\"", "2\"", "D-4"]])
e6 = doc.new_page(width=1440, height=1040)
corner(e6, "E601", "LIGHTING SCHEDULE")
table(e6, 60, 60, "LIGHT FIXTURE SCHEDULE", [60, 260, 50, 60, 140, 200], ["TYPE", "DESCRIPTION", "QTY", "WATTS", "MANUFACTURER", "REMARKS"],
      [["A", "2X4 LED TROFFER", "14", "30", "ANY", ""], ["X", "EXIT SIGN", "3", "2", "ANY", ""], ["P", "PENDANT", "2", "20", "ANY", "FURNISHED BY OWNER"]])
e7 = doc.new_page(width=1440, height=1040)                 # the same table once more, on another sheet
corner(e7, "E602", "LIGHTING SCHEDULE")
table(e7, 200, 300, "LIGHT FIXTURE SCHEDULE", [60, 260, 50, 60, 140, 200], ["TYPE", "DESCRIPTION", "QTY", "WATTS", "MANUFACTURER", "REMARKS"],
      [["A", "2X4 LED TROFFER", "14", "30", "ANY", ""], ["X", "EXIT SIGN", "3", "2", "ANY", ""], ["P", "PENDANT", "2", "20", "ANY", "FURNISHED BY OWNER"]])
data = doc.tobytes()


def tables(pg, td=None):
    return schedpic.tables(pg, pg.get_text("words"), pg.get_drawings(), td)


D = pymupdf.open("pdf", data)
got = {t["title"]: t for t in tables(D[1])}
check("four schedules on one sheet", set(got) == {"DOOR SCHEDULE", "WINDOW SCHEDULE", "ROOM FINISH SCHEDULE", "FINISH LEGEND"}, list(got))
t = got["DOOR SCHEDULE"]
R = [r for r in t["rows"] if "cells" in r]
check("a heading inside the table is not a row", len(R) == 6 and [r["group"] for r in t["rows"] if "group" in r] == ["NORTH SIDE"])
check("dots are read in the columns they tick", R[0]["cells"][2] and not R[0]["cells"][3] and R[2]["cells"][3] and not R[2]["cells"][2], R[0]["cells"])
check("a plan with no schedule gives none", tables(D[0]) == [] and not schedtable.may_have("FIRST FLOOR PLAN"))
note = pymupdf.open().new_page()
note.insert_text((50, 100), "SEE DOOR SCHEDULE FOR SIZES", fontsize=10)
check("a note that names a schedule is not one", tables(note) == [])
loose = pymupdf.open().new_page(width=900, height=600)
table(loose, 60, 60, "PLUMBING FIXTURE SCHEDULE", [70, 220, 80, 90], ["MARK", "DESCRIPTION", "WASTE", "MODEL"], [["WC-1", "WATER CLOSET", "4\"", "A1"], ["L-1", "LAVATORY", "2\"", "B2"], ["S-1", "SINK", "2\"", "C3"]], lines=False)
t = tables(loose)
check("a schedule with no lines is read by its columns", len(t) == 1 and [r["cells"][0] for r in t[0]["rows"] if "cells" in r] == ["WC-1", "L-1", "S-1"] and not t[0]["ruled"], t)

fold = pymupdf.open().new_page(width=900, height=600)
table(fold, 60, 60, "TOILET ACCESSORY SCHEDULE", [50, 180, 60, 50, 180, 60], ["MARK", "ITEM", "MOUNT", "MARK", "ITEM", "MOUNT"], [["T1", "GRAB BAR", "33", "T3", "SOAP DISPENSER", "42"], ["T2", "MIRROR", "40", "T4", "NOT USED", ""]])
m = schedules.meaning(tables(fold)[0])
check("a list folded in two is one list, less the marks not used", [e["mark"] for e in m["entries"]] == ["T1", "T2", "T3"], m)
lamp = pymupdf.open().new_page(width=900, height=600)
table(lamp, 60, 100, "LIGHTING FIXTURE SCHEDULE", [60, 180, 60, 60, 100], ["MARK", "DESCRIPTION", "TYPE", "QTY", "MODEL"], [["C1", "RECESSED LINEAR", "T8", "2", "X"], ["C2", "DOWNLIGHT", "LED", "1", "Y"]])
got = tables(lamp)[0]
got["columns"][3]["over"] = ["LAMPS"]
check("lamps in a fixture are not a count of fixtures", all(e["qty"] is None for e in schedules.meaning(got)["entries"]))

# ---------------------------------------------------------------- a schedule that is a picture
td = docintel.tessdata()
if td:
    src = pymupdf.open()
    q = src.new_page(width=560, height=130)
    table(q, 10, 2, " ", [70, 260, 80, 90], ["MARK", "DESCRIPTION", "QTY", "MODEL"], [["WC-1", "WATER CLOSET", "4", "A100"], ["LV-1", "LAVATORY", "6", "B200"], ["FD-1", "FLOOR DRAIN", "2", "C300"]], size=10, rh=24)
    pic = src[0].get_pixmap(dpi=220)
    pg = pymupdf.open().new_page(width=1000, height=700)
    pg.insert_text((62, 100), "PLUMBING FIXTURE SCHEDULE", fontsize=13)
    pg.insert_image((52, 110, 612, 240), stream=pic.tobytes("png"))
    q2 = src.new_page(width=560, height=130)
    t = tables(pg, td)
    m = schedules.meaning(t[0]) if t else None
    check("a schedule pasted as a picture is read", bool(m) and len(m["entries"]) == 3 and m["entries"][1]["qty"] == 6, m or t)
    check("and each of its rows asks to be checked", bool(m) and all(any("picture" in f for f in e["flags"]) for e in m["entries"]))
    check("nothing is read from a picture without the letter reader", tables(pg, None) == [])
else:
    print("SKIP  picture schedules: no Tesseract language file")

# ---------------------------------------------------------------- the whole way: read, count, price
p = C.post("/api/projects", json={"name": "Schedules", "kind": "building", "location": "Trenton, NJ", "labor": "Open shop"}).get_json()
pid = p["id"]
C.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(data), "set.pdf")}, content_type="multipart/form-data")
engine.process(pid)
p = store.load_project(pid)
st = C.get(f"/api/projects/{pid}/schedules").get_json()
row = {(r["kind"], r["mark"]): r for r in st["rows"]}
check("the same schedule on a second sheet is not counted again", [t["repeat_of"] for t in st["tables"] if t["kind"] == "lighting"] == ["", "E601"], st["tables"])
check("a new door counts, an existing one and a cased opening do not", (row["door", "101A"]["counts"], row["door", "102"]["counts"], row["door", "104"]["counts"]) == (True, False, False) and row["door", "104"]["status"] == "opening")
check("a pair is one opening with two leaves", row["door", "101B"]["qty"] == 1 and row["door", "101B"]["leaves"] == 2)
check("an odd size and a missing size are flagged", any("odd size" in f for f in row["door", "103"]["flags"]) and any("size" in f for f in row["door", "105"]["flags"]) and row["door", "101A"]["sure"], row["door", "105"]["flags"])
check("windows listed by type are counted from their tags", (row["window", "W1"]["qty"], row["window", "W2"]["qty"]) == (3, 1), row["window", "W1"])
check("fixtures are counted from the plan", (row["plumbing", "WC-1"]["qty"], row["plumbing", "L-1"]["qty"]) == (2, 1))
check("a fixture with no count adds nothing and says so", row["plumbing", "MS-1"]["qty"] == 0 and not row["plumbing", "MS-1"]["sure"])
check("the schedule's own count is used where it has one", row["lighting", "A"]["qty"] == 14 and row["lighting", "A"]["sure"])
check("an item the owner buys is flagged", any("others" in f.lower() for f in row["lighting", "P"]["flags"]))
n = schedules.counts(p)
check("counts() gives new, unsure and existing", n["door"] == {"new": 4, "unsure": 2, "existing": 1, "sheets": ["A601"]} and n["window"]["new"] == 4, n)
Q = {t["code"]: t["qty"] for t in p["takeoff"] if t["method"] == "schedule"}
check("the takeoff follows", (Q.get("DOOR-WD"), Q.get("DOOR-HM"), Q.get("DOOR-PAIR"), Q.get("PL-WC"), Q.get("PL-LAV"), Q.get("PL-FD"), Q.get("LT-TROFFER"), Q.get("LT-EXIT")) == (3, 1, 1, 2, 1, 1, 14, 3), Q)
check("no mop sink and no owner's pendant is priced", "PL-MOP" not in Q and not any("PENDANT" in t["desc"].upper() for t in p["takeoff"]))

F = {(t["surface"], t["code"]): t for t in st["finishes"]["totals"]}
rm = {r["mark"]: r for r in st["finishes"]["rooms"]}
check("rooms are matched to the plan by number", rm["101"]["sf"] and abs(rm["101"]["sf"] - 390) < 25 and rm["109"]["sf"] is None, {k: v["sf"] for k, v in rm.items()})
check("floor area by finish", abs(F["Floor", "CPT-1"]["qty"] - rm["101"]["sf"]) <= 1 and F["Floor", "LVT-1"]["open"] == ["109 CLOSET"], F.get(("Floor", "LVT-1")))
check("an existing floor and an open ceiling are no work", not any(c in ("EXISTING", "EXPOSED") for _, c in F))
check("walls are split by the side they are on", abs(F["Walls", "PT-2"]["qty"] - rm["102"]["lf"] * 9 / 4) <= 1, F["Walls", "PT-2"])
check("each finish has an item to price it with", (F["Floor", "CPT-1"]["asm"], F["Floor", "LVT-1"]["asm"], F["Base", "RB-1"]["asm"], F["Walls", "PT-1"]["asm"], F["Ceiling", "ACT-1"]["asm"]) == ("FLR-CPT", "FLR-LVT", "BASE-RB", "PNT-WALL", "CLG-ACT"))

# ---------------------------------------------------------------- layouts that were missed on real sheets
odd = pymupdf.open().new_page(width=1200, height=700)
odd.insert_text((40, 40), "WINDOW SCHEDULE", fontsize=16)      # a second row of headings over the first, one of which reads like a title
xs = [40, 90, 130, 200, 270, 400]
for ya, yb, cells in ((50, 68, ["", "COUNT", "WINDOW SCHEDULE", None, "STYLE"]), (68, 88, ["MARK", "", "WIDTH", "HEIGHT", "TYPE"]), (88, 104, ["01", "14", "2'-9\"", "4'-5\"", "DOUBLE HUNG"]), (104, 120, ["02", "6", "2'-8\"", "1'-7\"", "HOPPER"])):
    odd.draw_line((40, ya), (400, ya), width=.6)
    odd.draw_line((40, yb), (400, yb), width=.6)
    for i, c in enumerate(cells):
        if c is not None:
            odd.draw_line((xs[i], ya), (xs[i], yb), width=.6)
            odd.insert_text((xs[i] + 3, yb - 5), c, fontsize=8)
    odd.draw_line((400, ya), (400, yb), width=.6)
y = table(odd, 500, 40, "ELECTRICAL FIXTURE SCHEDULE", [50, 160, 90], ["SYM.", "DESCRIPTION", "MODEL"], [])      # headings set apart from the rows
table(odd, 500, y + 10, "", [50, 160, 90], ["A", "SURFACE CYLINDER DOWNLIGHT", "X-1"], [["B", "LED STRIP", "X-2"]])
table(odd, 500, 300, "WINDOW SIZE SCHEDULE", [60, 160], ["NO", "SIZE (WxH)"], [["001", "2'-2\" X 3'-10\""], ["002", "2'-7\" X 3'-10\""], ["101", "3'-0\" X 5'-5\""]], lines=False)
got = {t["title"]: schedules.meaning(t) for t in tables(odd)}
check("a heading that reads like a title is not one", list(got)[0] == "WINDOW SCHEDULE" and len(got) == 3, list(got))
check("a count headed in the row above is used", [e["qty"] for e in got["WINDOW SCHEDULE"]["entries"]] == [14, 6], got.get("WINDOW SCHEDULE"))
check("headings set apart from their rows", got.get("ELECTRICAL FIXTURE SCHEDULE", {}).get("kind") == "lighting" and [e["mark"] for e in got["ELECTRICAL FIXTURE SCHEDULE"]["entries"]] == ["A", "B"], got.get("ELECTRICAL FIXTURE SCHEDULE"))
check("a list of marks and sizes alone", [(e["mark"], e["w"], e["h"]) for e in got.get("WINDOW SIZE SCHEDULE", {"entries": []})["entries"]] == [("001", 26, 46), ("002", 31, 46), ("101", 36, 65)], got.get("WINDOW SIZE SCHEDULE"))

# ---------------------------------------------------------------- tables no title names, lists with no headings, and marks of one letter
plain = pymupdf.open().new_page(width=1300, height=900)
table(plain, 40, 60, "", [60, 60, 110, 110, 160], ["FINISH TYPE", "MATERIAL #", "MANUFACTURER", "COLOR", "DESCRIPTION"],
      [["FL", "01", "ANY", "IVORY", "TILE"], ["FL", "02", "ANY", "GRAY", "QUARRY TILE"], ["P", "01", "ANY", "WHITE", "PAINT"]])
table(plain, 40, 300, "", [60, 90, 120, 60], ["NO.", "DATE", "DESCRIPTION", "BY"], [["1", "1/2/26", "PERMIT", "AB"], ["2", "2/2/26", "BID", "AB"]])
plain.insert_text((700, 60), "SEE ELEVATIONS &", fontsize=9)
plain.insert_text((700, 71), "FINISH SCHEDULE", fontsize=9)
y = 300
for name, rows_ in (("OFFICE", [("2", "GE-14", "NEW", "DESK CHAIR"), ("12", "GE-16", "EXIST", "BREAK ROOM CHAIR"), ("1", "GE-3", "RELO", "SAFE"), ("3", "GE-36", "NEW", "FILE CABINET")]),
                    ("SALES", [("4", "P-52", "NEW", "BARREL"), ("24", "P-34", "NEW", "DISPLAY BIN"), ("1", "P-10", "EXIST", "CART"), ("2", "P-32", "NEW", "HANGING SCALE"), ("1", "P-51", "NEW", "SAMPLING STAND")])):
    plain.insert_text((716, y), name, fontsize=8)
    for q, c, st_, d in rows_:
        y += 11
        for x, t in ((700, q), (722, c), (790, st_), (840, d)):
            plain.insert_text((x, y), t, fontsize=8)
    y += 24
got = [schedules.meaning(t) for t in tables(plain)]
by = {m["kind"]: m for m in got}
check("a table without a title is known by its headings", sorted(by) == ["item", "material"] and len(got) == 2, [(m["kind"], m["title"]) for m in got])
check("a mark in two columns is put together", [e["mark"] for e in by["material"]["entries"]] == ["FL-01", "FL-02", "P-01"], by["material"]["entries"])
check("and its rows say that no title was read", all(any("no title" in f for f in e["flags"]) for e in by["material"]["entries"]))
check("the end of a note is not a title", not schedtable.titles(schedtable._lines(plain.get_text("words"))))
check("a list without headings gives counts, codes and what stays", [(e["mark"], e["qty"], e["status"]) for e in by["item"]["entries"]][:4] == [("GE-14", 2, "new"), ("GE-16", 12, "existing"), ("GE-3", 1, "existing"), ("GE-36", 3, "new")] and len(by["item"]["entries"]) == 9,
      [(e["mark"], e["qty"], e["status"]) for e in by["item"]["entries"]])
named = pymupdf.open().new_page(width=900, height=400)
table(named, 40, 60, "", [60, 60, 110, 110, 160], ["TYPE", "MATERIAL", "MANUFACTURER", "COLOR", "DESCRIPTION"], [["1", "HM", "ANY", "IVORY", "PANEL"], ["2", "WD", "ANY", "GRAY", "PANEL"]])
over = pymupdf.open().new_page(width=500, height=30)
over.insert_text((60, 22), "CASEWORK SCHEDULE", fontsize=18)
named.insert_image((40, 34, 540, 64), pixmap=over.get_pixmap(dpi=250))
if docintel.tessdata():
    check("a title drawn over a table is read, and can rule it out", not tables(named, docintel.tessdata()), tables(named, docintel.tessdata()))


def tags(letters, extra=()):
    pg = pymupdf.open().new_page(width=1200, height=800)
    for i, t in enumerate(letters):
        pg.insert_text((60 + 50 * (i % 20), 100 + 60 * (i // 20)), t, fontsize=10)
    pg.insert_text((60, 600), "A NEW PANEL IS SET BY THE ELECTRICIAN", fontsize=10)
    pg.insert_text((60, 640), "B", fontsize=22)
    for i, t in enumerate(extra):
        pg.insert_text((60 + 50 * i, 500), t, fontsize=10)
    return dict(schedules._letters(["A", "B", "C", "A1"], pg.get_text("words"), [], None))


check("letters are counted by the size of the tags", tags("AAAAABBBC") == {"A": 5, "B": 3, "C": 1}, tags("AAAAABBBC"))
check("letters that mean other things as well are not", tags("AAAB", "SRSRSR") == {}, tags("AAAB", "SRSRSR"))

# ---------------------------------------------------------------- legends in boxes, headings in the mark column, tables side by side
box = pymupdf.open().new_page(width=1200, height=700)
for x0, y0, x1, y1 in [(60, 40, 420, 64)] + [(a, y, b, y + 40) for y in (64, 104, 144) for a, b in ((60, 120), (120, 210), (210, 420))]:
    box.draw_rect((x0, y0, x1, y1), width=.6)
box.draw_rect((180, 44, 320, 60), fill=(1, 1, 1), color=None)
box.insert_text((185, 57), "FINISH LEGEND", fontsize=12)
for i, (m, d, r) in enumerate([("FRP", "WALL PANEL", "COLOR: WHITE"), ("RF-1", "RESIN FLOOR", "COLOR: GRAY"), ("SC", "SEALED SLAB", "CLEAR")]):
    for x, t in ((66, m), (124, d), (216, r)):
        box.draw_rect((x - 2, 70 + 40 * i, x + 50, 80 + 40 * i), fill=(1, 1, 1), color=None)
        box.insert_text((x, 78 + 40 * i), t, fontsize=8)
box.draw_rect((62, 122, 118, 142), fill=(.7, .7, .7), color=None)
got = [schedules.meaning(t) for t in tables(box)]
check("a legend in boxes with no headings is read", len(got) == 1 and [(e["mark"], e["desc"]) for e in got[0]["entries"]] == [("FRP", "WALL PANEL"), ("RF-1", "RESIN FLOOR"), ("SC", "SEALED SLAB")], got)
side = pymupdf.open().new_page(width=1300, height=500)
table(side, 60, 60, "FINISH MATERIAL SCHEDULE", [70, 160, 110, 90], ["TAG", "DESCRIPTION", "MANUFACTURER", "COLOR"], [["FLOORING", "", "", ""], ["EP-1", "RESIN FLOOR", "ANY", "GRAY"], ["PAINT", "", "", ""], ["PT-1", "WALL PAINT", "ANY", "WHITE"]])
table(side, 700, 60, "LUMINAIRE SCHEDULE", [60, 200, 70, 70], ["TYPE", "DESCRIPTION", "WATTAGE", "VOLTAGE"], [["", "", "0 W", "277 V"], ["F1", "SURFACE STRIP", "40 W", "120 V"]])
table(side, 60, 300, "LOUVER SCHEDULE", [70, 110, 90, 90], ["TAG", "SERVICE", "WIDTH", "HEIGHT"], [["L-1", "INTAKE", "24", "24"], ["L-2", "EXHAUST", "12", "12"]])
got = {m["kind"]: m for m in (schedules.meaning(t) for t in tables(side))}
check("a lone word in the mark column names the rows below it", [(e["mark"], e["group"]) for e in got["material"]["entries"]] == [("EP-1", "FLOORING"), ("PT-1", "PAINT")], got["material"]["entries"])
check("an empty line with only 0 W is not a fixture", [e["mark"] for e in got["lighting"]["entries"]] == ["F1"], got["lighting"]["entries"])
check("louvers are equipment", [e["mark"] for e in got["equipment"]["entries"]] == ["L-1", "L-2"])
near = pymupdf.open().new_page(width=1300, height=500)
near.draw_line((40, 0), (40, 126), width=.6)
near.draw_line((0, 126), (60, 126), width=.6)
table(near, 60, 60, "ROOM FINISH SCHEDULE", [50, 110, 70, 70, 70, 80], ["NO", "ROOM NAME", "FLOOR", "BASE", "WALLS", "CEILING"], [["1", "OFFICE", "CPT", "RB", "PT", "ACT"], ["2", "HALL", "VCT", "RB", "PT", "ACT"]], size=7, rh=22)
table(near, 510, 60, "INTERIOR FINISH LEGEND", [70, 140, 120], ["CODE", "DESCRIPTION", "COLOR"], [["PT-1", "PAINT", "WHITE"], ["RB-1", "BASE", "BLACK"]], rh=26)
got = [(t["kind"], len(t["columns"]), t["ruled"]) for t in tables(near)]
check("two tables that share a line stay two", sorted(got) == [("finish", 6, True), ("material", 3, True)], got)

ids = pymupdf.open().new_page(width=900, height=300)
table(ids, 60, 60, "DOOR SCHEDULE", [80, 130, 70, 70, 70, 90], ["ROOM NUMBER", "ROOM NAME", "DOOR ID", "WIDTH", "HEIGHT", "MATERIAL"], [["12", "STORAGE", "D01", "6'-0\"", "6'-8\"", "HM"], ["12", "STORAGE", "D02", "3'-0\"", "6'-8\"", "HM"]])
check("a door's own mark goes before its room number", [e["mark"] for e in schedules.meaning(tables(ids)[0])["entries"]] == ["D01", "D02"])
if docintel.tessdata():
    art = pymupdf.open().new_page(width=900, height=170)
    table(art, 20, 30, "KITCHEN EQUIPMENT SCHEDULE", [50, 50, 260, 180, 120, 100, 80], ["NO.", "QTY", "DESCRIPTION", "MANUFACTURER", "MODEL", "WEIGHT", "KW"], [["1.0", "2", "WORK TABLE", "ANY MAKER", "AB-12", "90", ""], ["2.0", "1", "REACH IN COOLER", "ANY MAKER", "CD-34", "210", "1.4"], ["3.0", "4", "WIRE SHELF", "ANY MAKER", "EF-56", "40", ""]], size=10, rh=26)
    paste = pymupdf.open().new_page(width=1800, height=1200)
    paste.insert_image((80, 100, 980, 270), pixmap=art.get_pixmap(dpi=250))
    paste.insert_text((1560, 1100), "EQUIPMENT SCHEDULE", fontsize=14)
    got = [schedules.meaning(t) for t in tables(paste, docintel.tessdata())]
    check("a table pasted as a picture is read when only the title block names it", len(got) == 1 and [(e["mark"], e["qty"], e["desc"]) for e in got[0]["entries"]] == [("1.0", 2, "WORK TABLE"), ("2.0", 1, "REACH IN COOLER"), ("3.0", 4, "WIRE SHELF")], got)

# ---------------------------------------------------------------- legends in small boxes, lettering drawn as lines, pictures in strips
small = pymupdf.open().new_page(width=1100, height=600)
for q in [(60, 40, 520, 66), (60, 66, 84, 150), (84, 66, 290, 150), (290, 66, 314, 150), (314, 66, 520, 150), (60, 150, 84, 234), (84, 150, 290, 234), (290, 150, 314, 234), (314, 150, 520, 234)]:
    small.draw_rect(q, width=.6)
small.insert_text((80, 58), "ROOM FINISH LEGEND", fontsize=13)
for x, y, name, rows in [(78, 140, "FLOOR", ["F1 SLAB", "F2 SHEET GOODS"]), (308, 140, "WALLS", ["W1 PLAIN BOARD", "W2 DAMP BOARD"]), (78, 224, "CEILING", ["C1 PLAIN BOARD", "C2 LAY IN TILE"]), (308, 224, "BASE", ["B1 RUBBER", "B2 WOOD"])]:
    small.insert_text((x, y), name, fontsize=11, rotate=90)
    for i, t in enumerate(rows):
        for dx, u in zip((10, 40), t.split(" ", 1)):
            small.insert_text((x + dx, y - 60 + 15 * i), u, fontsize=9)
got = [schedules.meaning(t) for t in tables(small)]
check("a legend in small boxes is one list, named box by box", len(got) == 1 and [(e["mark"], e["group"]) for e in got[0]["entries"]] == [("F1", "FLOOR"), ("F2", "FLOOR"), ("W1", "WALLS"), ("W2", "WALLS"), ("C1", "CEILING"), ("C2", "CEILING"), ("B1", "BASE"), ("B2", "BASE")], got)
E = [{"floor": "Ft", "base": "81", "ceiling": "C2", "walls": ["wi W2", "W3"]}, {"floor": "F2", "base": "B2", "ceiling": "C1", "walls": ["W1", "PT"]}]
schedules._tidy_codes(E)
check("codes misread from a picture are put right beside good ones", (E[0]["floor"], E[0]["base"], E[0]["walls"], E[1]["walls"]) == ("F1", "B1", ["W1 W2", "W3"], ["W1", "PT"]), E)
E = [{"mark": m, "flags": []} for m in ("EF-I04", "ef-l05", "P-2")]
schedules._tidy_marks(E)
check("and so are marks, with a note", [e["mark"] for e in E] == ["EF-104", "EF-105", "P-2"] and E[0]["flags"] and not E[2]["flags"], E)
if docintel.tessdata():
    strokes = pymupdf.open().new_page(width=1600, height=1000)
    table(strokes, 100, 200, "ROOM FINISH SCHEDULE", [170, 90, 90, 90, 200], ["ROOM NAME", "FLOOR", "BASE", "CEILING", "REMARKS"], [["PANTRY", "F1", "B1", "C2", "SEAL FLOOR"], ["OFFICE", "F2", "B2", "C1", "MATCH HALL"], ["STORAGE", "F3", "B1", "C2", ""]], size=9, rh=20)
    got = schedules.read(strokes, [(1300, 900, 1400, 912, "SHEET", 0, 0, 0)], strokes.get_drawings(), docintel.tessdata(), False, True)
    check("a table whose lettering is no text is read by its ruled lines", len(got) == 1 and [(e["room"] or e["mark"], e["floor"], e["base"], e["ceiling"]) for e in got[0]["entries"]] == [("PANTRY", "F1", "B1", "C2"), ("OFFICE", "F2", "B2", "C1"), ("STORAGE", "F3", "B1", "C2")], got)
    strips = pymupdf.open().new_page(width=1800, height=1200)
    whole = art.get_pixmap(dpi=250)
    for i in range(4):
        part = pymupdf.IRect(0, whole.height * i // 4, whole.width, whole.height * (i + 1) // 4)
        tile = pymupdf.Pixmap(whole.colorspace, part)
        tile.copy(whole, part)
        strips.insert_image((80, 100 + 170 * part.y0 / whole.height, 980, 100 + 170 * part.y1 / whole.height), pixmap=tile)
    strips.insert_text((1560, 1100), "EQUIPMENT SCHEDULE", fontsize=14)
    got = [schedules.meaning(t) for t in tables(strips, docintel.tessdata())]
    check("a pasted table stored in strips is read as one", len(got) == 1 and [(e["mark"], e["qty"]) for e in got[0]["entries"]] == [("1.0", 2), ("2.0", 1), ("3.0", 4)], got)

# ---------------------------------------------------------------- habits met on new plan sets
def tidy(pg):
    return [schedules.meaning(t) for t in schedtable.read(schedtable.tidied(pg.get_text("words")), pg.get_drawings(), pg.rect.width, pg.rect.height)]


bold = pymupdf.open().new_page(width=900, height=400)
end = table(bold, 60, 90, "", [60, 70, 70, 130, 160], ["NO.", "WIDTH", "HEIGHT", "MATERIAL", "HARDWARE SET"], [["101", "3'-0\"", "7'-0\"", "WOOD", "2"], ["102", "3'-0\"", "7'-0\"", "WOOD", "4"]])
for i, ch in enumerate("DOOR SCHEDULE"):
    for dx in (0, .3):              # letters set apart, each printed twice to look bold
        if ch != " ":
            bold.insert_text((62 + 17 * i + dx, 84), ch, fontsize=12)
got = tidy(bold)
check("a title set letter by letter is a title", [(m["kind"], [e["mark"] for e in m["entries"]]) for m in got if m] == [("door", ["101", "102"])], got)
turned = pymupdf.open().new_page(width=900, height=500)
table(turned, 60, 60, "EXHAUST FAN SCHEDULE", [150, 90, 90], ["MARK", "EF-1", "EF-2"], [["LOCATION", "ROOF", "ATTIC"], ["CFM", "300", "150"], ["VOLTAGE", "120", "120"], ["MANUFACTURER", "ANY", "ANY"]])
got = tidy(turned)
check("a table with one column for each unit is read", len(got) == 1 and got[0] and [e["mark"] for e in got[0]["entries"]] == ["EF-1", "EF-2"], got)
plain = pymupdf.open().new_page(width=1200, height=700)
plain.insert_text((980, 650), "SCHEDULE SHEET", fontsize=16)
for k, (name, mk) in enumerate([("STEAM BOILER", "B-1"), ("FAN", "EF-1")]):
    y = 60 + 200 * k
    plain.draw_rect((60, y, 660, y + 24), width=.6)
    plain.insert_text((360 - pymupdf.get_text_length(name, fontsize=14) / 2, y + 17), name, fontsize=14)
    table(plain, 60, y + 16, "", [80, 140, 80, 80, 60, 60, 100], ["UNIT NO.", "LOCATION", "CAPACITY", "CFM", "HP", "VOLTS", "MODEL"], [[mk, "CELLAR", "40", "300", "1", "208", "ANY"]])
got = tidy(plain)
check("titles that leave out the word schedule are found on a schedule sheet", [(m["title"], m["entries"][0]["mark"]) for m in got] == [("STEAM BOILER", "B-1"), ("FAN", "EF-1")], got)
sizes = pymupdf.open().new_page(width=900, height=400)
table(sizes, 60, 60, "DOOR SCHEDULE", [90, 130, 110, 130, 160], ["TYPE", "NAME", "MATERIAL", "FRAME", "PHASE CREATED"], [['36" x 84"', "D-01", "WOOD", "HM", "NEW"], ['36" x 84"', "D-02", "WOOD", "HM", "EXISTING"], ['PR 36" x 84"', "D-03", "HM", "HM", "NEW"]])
got = schedules.read(sizes, sizes.get_text("words"), sizes.get_drawings(), None)[0]["entries"]
check("a door's name is its mark where the type is a size, and the phase says what is new", [(e["mark"], e["status"], e["leaves"], e["w"], e["h"]) for e in got] == [("D-01", "new", 1, 36, 84), ("D-02", "existing", 1, 36, 84), ("D-03", "new", 2, 36, 84)], got)
pair = pymupdf.open().new_page(width=900, height=300)
table(pair, 60, 60, "FLOOR DRAIN SCHEDULE", [80, 200, 90, 120], ["MARK", "DESCRIPTION", "SIZE", "MANUFACTURER"], [["FD-1", "ROUND STRAINER", '3"', "ANY"], ["FD-2", "SQUARE STRAINER", '4"', "ANY"]])
table(pair, 60, 200, "LIGHTING CONTROL SCHEDULE", [80, 200, 90, 120], ["TYPE", "DESCRIPTION", "VOLTS", "MANUFACTURER"], [["S1", "SENSOR", "120", "ANY"], ["S2", "SENSOR", "277", "ANY"]])
got = [m for m in tidy(pair) if m]
check("floor drains are plumbing, and light controls are not fixtures", [(m["kind"], len(m["entries"])) for m in got] == [("plumbing", 2)], got)
listed = pymupdf.open().new_page(width=700, height=300)
table(listed, 60, 60, "SCHEDULES", [120, 300], ["NUMBER", "NAME"], [["A-601", "DOOR SCHEDULE"], ["M-601", "FAN SCHEDULE"], ["P-601", "PLUMBING FIXTURE SCHEDULE"]])
check("a list of drawings is no schedule", not [m for m in tidy(listed) if m], tidy(listed))
if docintel.tessdata():
    whole = pymupdf.open().new_page(width=1500, height=900)
    table(whole, 60, 80, "FAN SCHEDULE", [90, 240, 110, 90, 130], ["MARK", "DESCRIPTION", "LOCATION", "CFM", "MODEL"], [["EF-1", "CEILING FAN", "HALL", "300", "AB-12"], ["EF-2", "ROOF FAN", "ROOF", "900", "CD-34"]], size=11, rh=28)
    table(whole, 60, 400, "PLUMBING FIXTURE SCHEDULE", [90, 240, 110, 90, 130], ["MARK", "DESCRIPTION", "WASTE", "VENT", "MODEL"], [["WC-1", "WATER CLOSET", '4"', '2"', "EF-56"], ["LAV-1", "LAVATORY", '2"', '2"', "GH-78"]], size=11, rh=28)
    sheet = pymupdf.open().new_page(width=1800, height=1200)
    sheet.insert_image((40, 60, 1540, 960), pixmap=whole.get_pixmap(dpi=200))
    sheet.insert_text((1580, 1150), "MECHANICAL SCHEDULES", fontsize=13)
    got = [schedules.meaning(t) for t in tables(sheet, docintel.tessdata())]
    check("a sheet that is one big picture gives each of its tables", sorted((m["kind"], tuple(e["mark"] for e in m["entries"])) for m in got) == [("equipment", ("EF-1", "EF-2")), ("plumbing", ("WC-1", "LAV-1"))], got)

# ---------------------------------------------------------------- tables read from their boxes first (schedgrid), and doubts (scheddoubt)
import scheddoubt  # noqa: E402

marks = lambda ms: [(m["title"], [e["mark"] for e in m["entries"]]) for m in ms if m]
U5, FAN5 = [80, 140, 80, 70, 70, 100], ["MARK", "SERVICE", "CFM", "HP", "VOLTS", "MODEL"]
grid = pymupdf.open().new_page(width=1500, height=1000)
grid.insert_text((1300, 960), "MECHANICAL SCHEDULES", fontsize=12)
table(grid, 60, 60, "ENERGY RECOVERY UNIT SCHEDULE", U5, FAN5, [["ERV-1", "ROOF", "3000", "2", "460", "ANY"]])
table(grid, 60, 150, "", U5, ["MARK", "AREA SERVED", "GPM", "HP", "VOLTS", "MODEL"], [["P-1", "BOILER ROOM", "40", "1", "460", "ANY"], ["P-2", "BOILER ROOM", "40", "1", "460", "ANY"]])
grid.insert_text((60, 330), "PUMP SCHEDULE", fontsize=13)          # the title stands under the table
table(grid, 700, 400, "", U5, FAN5, [["EF-1", "TOILETS", "300", "1/4", "120", "ANY"], ["EF-2", "KITCHEN", "900", "1/2", "120", "ANY"]])
x, w = 700, sum(U5)                 # a table whose lines lean a little
for k, y in enumerate((600, 618, 636, 654)):
    grid.draw_line((x, y), (x + w, y + 1.5), width=.6)
for cx in [x + sum(U5[:i]) for i in range(7)]:
    grid.draw_line((cx, 600), (cx + .3, 655.5), width=.6)
for i, r in enumerate([["TAG", "SERVICE", "CFM", "HP", "VOLTS", "MODEL"], ["UH-1", "DOCK", "600", "1/8", "120", "ANY"], ["UH-2", "SHOP", "600", "1/8", "120", "ANY"]]):
    for c, wd, cx in zip(r, U5, [x + sum(U5[:j]) for j in range(6)]):
        grid.insert_text((cx + 4, 613 + 18 * i), c, fontsize=8)
got = [m for m in tidy(grid) if m]
check("a table under a second heading row, one with no title, and one whose lines lean are read",
      sorted((m["title"], [e["mark"] for e in m["entries"]]) for m in got) == [("", ["EF-1", "EF-2"]), ("", ["P-1", "P-2"]), ("", ["UH-1", "UH-2"]), ("ENERGY RECOVERY UNIT SCHEDULE", ["ERV-1"])], marks(got))
side = pymupdf.open().new_page(width=1200, height=700)
side.insert_text((1000, 660), "HEATING SCHEDULES", fontsize=12)
side.insert_text((300, 50), "AIR HANDLING UNIT SCHEDULE", fontsize=13)
SW, SH = [150, 170, 110, 110], 20
heads = [("TAG", ["AHU-1", "AHU-2"]), ("LOCATION", ["ROOF", "ROOF"]), ("SUPPLY FAN", None), ("AIRFLOW (CFM)", ["6000", "15000"]), ("MOTOR HP", ["7.5", "20"]), ("VOLTS / PHASE", ["460 / 3", "460 / 3"]),
         ("HEATING COIL", None), ("TYPE", ["STEAM", "WATER"]), ("CAPACITY (MBH)", ["413", "580"]), ("WEIGHT (LBS)", ["1362", "5064"])]
y = 60
for name, cells in heads:
    if cells is None:
        side.draw_rect((60, y, 60 + sum(SW), y + SH), width=.6)
        side.insert_text((66, y + 14), name, fontsize=8)
    else:
        side.draw_rect((60, y, 60 + SW[0] + SW[1], y + SH), width=.6)
        side.insert_text((66, y + 14), name, fontsize=8)
        for c, wd, cx in zip(cells, SW[2:], [60 + SW[0] + SW[1], 60 + SW[0] + SW[1] + SW[2]]):
            side.draw_rect((cx, y, cx + wd, y + SH), width=.6)
            side.insert_text((cx + 6, y + 14), c, fontsize=8)
    y += SH
got = [m for m in tidy(side) if m]
check("a table on its side, marks along the top and headings down the left, is read with a row for each mark",
      marks(got) == [("AIR HANDLING UNIT SCHEDULE", ["AHU-1", "AHU-2"])] and ["6000" in got[0]["entries"][0]["cells"], "15000" in got[0]["entries"][1]["cells"]] == [True, True] and len(got[0]["columns"]) >= 8, (marks(got), got and got[0]["columns"]))
doubts = pymupdf.open().new_page(width=1200, height=600)
doubts.insert_text((1000, 560), "SCHEDULES", fontsize=12)
table(doubts, 60, 60, "FAN SCHEDULE", U5, ["MARK", "", "", "HP", "", ""], [["EF-1", "HALL", "300", "1/4", "120", "ANY"], ["EF-1", "ROOF", "900", "1/2", "120", "ANY"], ["EF-1", "ROOF", "900", "1/2", "120", "ANY"], ["EF-1", "ROOF", "900", "1/2", "120", "ANY"]])
table(doubts, 60, 300, "BOILER SCHEDULE", U5, FAN5, [["B-1", "CELLAR", "2000", "1", "460", "ANY"]])
got = {m["title"]: scheddoubt.table(m) for m in tidy(doubts) if m}
check("a table with headings missing and the same mark over and over is doubted, and a plain one is not",
      len(got.get("FAN SCHEDULE", [])) == 2 and got.get("BOILER SCHEDULE") == [], got)
missing = pymupdf.open().new_page(width=1200, height=600)
missing.insert_text((1000, 560), "SCHEDULES", fontsize=12)
table(missing, 60, 60, "UNIT HEATER SCHEDULE", U5, FAN5, [["UH-1", "DOCK", "600", "1/8", "120", "ANY"]])
table(missing, 60, 300, "CONDENSING UNIT SCHEDULE", U5, FAN5, [["", "", "", "", "", ""], ["", "", "", "", "", ""], ["", "", "", "", "", ""]])
read = schedtable.read(schedtable.tidied(missing.get_text("words")), missing.get_drawings(), missing.rect.width, missing.rect.height)
left_out = scheddoubt.unread(schedtable.tidied(missing.get_text("words")), missing.get_drawings(), missing.rect.width, missing.rect.height, read)
check("a titled table whose rows could not be read is listed as unread", [(u["title"], u["kind"]) for u in left_out] == [("CONDENSING UNIT SCHEDULE", "equipment")] and [t["title"] for t in read] == ["UNIT HEATER SCHEDULE"], (left_out, [t["title"] for t in read]))

U5, FAN5 = [80, 140, 80, 70, 70, 100], ["MARK", "SERVICE", "CFM", "HP", "VOLTS", "MODEL"]
seen_by = lambda pg, read: scheddoubt.unread(schedtable.tidied(pg.get_text("words")), pg.get_drawings(), pg.rect.width, pg.rect.height, read)
struck = pymupdf.open().new_page(width=1200, height=600)
struck.insert_text((1000, 560), "SCHEDULES", fontsize=12)
table(struck, 60, 60, "UNIT HEATER SCHEDULE", U5, FAN5, [["UH-1", "DOCK", "600", "1/8", "120", "ANY"], ["UH-2", "SHOP", "600", "1/8", "120", "ANY"]])
table(struck, 60, 300, "BOILER SCHEDULE", U5, FAN5, [["B-1", "CELLAR", "2000", "1", "460", "ANY"]])
struck.draw_line((50, 70), (610, 130), width=.8)
struck.draw_line((50, 130), (610, 70), width=.8)
read = [m for m in tidy(struck) if m]
check("a table crossed out on the sheet is named, and the one beside it is not", [(u["title"], u.get("why")) for u in seen_by(struck, read)] == [("UNIT HEATER SCHEDULE", "struck")] and len(read) == 2, (seen_by(struck, read), marks(read)))
blocks = pymupdf.open().new_page(width=1200, height=700)
blocks.insert_text((1000, 660), "SCHEDULES", fontsize=12)
RT = [["RTU-1", "GYM", "6000", "5", "460", "ANY"], ["RTU-2", "HALL", "4000", "3", "460", "ANY"], ["RTU-3", "SHOP", "2000", "2", "460", "ANY"]]
table(blocks, 60, 60, "ROOFTOP UNIT SCHEDULE", U5, FAN5, RT)
table(blocks, 60, 200, "COOLING COIL DATA", U5, ["MARK", "ROWS", "MBH", "EAT", "LAT", "GPM"], [[r[0], "4", "120", "80", "55", "12"] for r in RT])
table(blocks, 60, 400, "WATER CLOSET SCHEDULE", U5, ["MARK", "DESCRIPTION", "WASTE", "VENT", "CW", "MODEL"], [["WC-1", "FLOOR MOUNTED", '4"', '2"', '1"', "ANY"], ["WC-2", "WALL HUNG", '4"', '2"', '1"', "ANY"]])
read = [m for m in tidy(blocks) if m]
check("further columns of a table, set under it mark by mark, are not a second table; a table named for its fixture is read as plumbing",
      marks(read) == [("ROOFTOP UNIT SCHEDULE", ["RTU-1", "RTU-2", "RTU-3"]), ("WATER CLOSET SCHEDULE", ["WC-1", "WC-2"])] and read[1]["kind"] == "plumbing" and seen_by(blocks, read) == [], (marks(read), seen_by(blocks, read)))
both = pymupdf.open().new_page(width=1200, height=600)
both.insert_text((1000, 560), "SCHEDULES", fontsize=12)
table(both, 60, 60, "FAN SCHEDULE", U5, FAN5, [["EF-1", "HALL", "300", "1/4", "120", "ANY"], ["EF-2", "ROOF", "900", "1/2", "120", "ANY"]])
table(both, 60, 200, "PUMP SCHEDULE", U5, ["MARK", "SERVICE", "GPM", "HP", "VOLTS", "MODEL"], [["P-1", "HEATING", "40", "1", "208", "ANY"]])
read = [m for m in tidy(both) if m]
one = [{**read[0], "bbox": [read[0]["bbox"][0], read[0]["bbox"][1], read[0]["bbox"][2], read[1]["bbox"][3] + 30]}]
check("a schedule whose name stands inside a table read under another name is named", len(read) == 2 and [(u["title"], u.get("why")) for u in seen_by(both, one)] == [("PUMP SCHEDULE", "inside")] and seen_by(both, read) == [], (seen_by(both, one), seen_by(both, read)))
twice = pymupdf.open().new_page(width=1200, height=600)
twice.insert_text((1000, 560), "SCHEDULES", fontsize=12)
table(twice, 60, 60, "CONDENSING UNIT SCHEDULE", U5, FAN5, [["CU-1", "ROOF", "600", "1", "208", "ANY"], ["CU-2", "ROOF", "600", "1", "208", "ANY"], ["CU-3", "ROOF", "600", "1", "208", "ANY"], ["CU-3", "ROOF", "600", "1", "208", "ANY"]])
twice.insert_text((700, 80), "UNIT HEATER SCHEDULE", fontsize=11)
for i, t in enumerate(["Unit heaters shall be hung from the structure with rods and isolators as shown on the details of sheet M-501.", "Provide each heater with a wall thermostat and a disconnect switch that is mounted within sight of the unit.", "Heaters over doors shall be set no lower than eight feet above the finished floor unless noted otherwise."]):
    twice.insert_text((700, 100 + 12 * i), t, fontsize=7)
read = [m for m in tidy(twice) if m]
check("a mark that stands on two rows of a small equipment table is doubted, and a paragraph under a heading is not taken for a table left out",
      len(read) == 1 and any("two rows" in d for d in scheddoubt.table(read[0])) and seen_by(twice, read) == [], (read and scheddoubt.table(read[0]), seen_by(twice, read)))

count = pymupdf.open().new_page(width=1200, height=600)
count.insert_text((1000, 560), "SCHEDULES", fontsize=12)
table(count, 60, 60, "EXHAUST FAN SCHEDULE", U5, FAN5, [[f"EF-{i}", "ROOF", "900", "1/2", "120", "ANY"] for i in range(1, 7)])
read = [m for m in tidy(count) if m]
more = [{**read[0], "entries": read[0]["entries"] + [{**read[0]["entries"][-1], "mark": "FIX"}, {**read[0]["entries"][-1], "mark": "FAN COOLING"}]}]
check("the ruled rows of a table are counted again: two rows too many are named, the right count is not",
      seen_by(count, read) == [] and [u.get("why") for u in seen_by(count, more)] == ["rows:6:8"] and any("unlike the others" in d for d in scheddoubt.table(more[0])), (seen_by(count, read), seen_by(count, more), scheddoubt.table(more[0])))


# ---------------------------------------------------------------- door, window and finish sheets of plan sets not seen before
DR, DH = [60, 70, 70, 80, 80, 70, 120], ["MARK", "WIDTH", "HEIGHT", "TYPE", "FRAME", "HDWR", "REMARKS"]
arch = pymupdf.open().new_page(width=1700, height=1000)
table(arch, 60, 60, "DOOR SCHEDULE", DR, DH, [[f"10{i}", "3'-0\"", "7'-0\"", "F", "HM", "2", ""] for i in range(1, 6)])
arch.insert_text((60, 250), "RE: DOOR SCHEDULE", fontsize=11)
arch.insert_text((60, 268), "FOR FRAME TYPES", fontsize=9)
arch.insert_text((60, 282), "AND HARDWARE", fontsize=9)
table(arch, 700, 60, "FINISH TYPES", [70, 200, 160, 160], ["CODE", "DESCRIPTION", "MANUFACTURER", "COLOR"], [["CPT-1", "CARPET TILE", "ANY", "GRAY"], ["PT-1", "PAINT", "ANY", "WHITE"], ["RB-1", "RUBBER BASE", "ANY", "BLACK"]])
table(arch, 700, 300, "DESIGN OPTION DOOR SCHEDULE", DR, DH, [["201", "3'-0\"", "7'-0\"", "F", "HM", "2", ""], ["202", "3'-0\"", "7'-0\"", "F", "HM", "2", ""]])
got = tidy(arch)
check("a note 'RE: DOOR SCHEDULE' is no table, a list named FINISH TYPES is one, and a name with DESIGN in it is not a list of signs",
      sorted((m["title"], m["kind"], len(m["entries"])) for m in got if m) == [("DESIGN OPTION DOOR SCHEDULE", "door", 2), ("DOOR SCHEDULE", "door", 5), ("FINISH TYPES", "material", 3)],
      [(m["title"], m["kind"], len(m["entries"])) for m in got if m])
fin = pymupdf.open().new_page(width=1500, height=900)
FW, FH = [50, 150, 40, 40, 40, 40, 40, 40, 70, 44, 50], ["RM. NO.", "NAME", "FLR", "BASE", "A", "B", "C", "D", "CLG. MATL.", "REMARKS", "REVISION"]
rooms = [[f"A{i:02d}", "CORRIDOR" if i % 2 else "ELEVATOR", "RTF", "RST" if i % 2 else "N/A", "PTD", "PTD", "PTD", "PTD" if i % 2 else "N/A", "APC-1", "", ""] for i in range(1, 9)]
fin.insert_text((60, 40), "WP-1  WALL PROTECTION PANEL", fontsize=8)
y = table(fin, 60, 60, "", FW, ["", "", "", "", "", "", "", "", "", "", ""], rooms, rh=16)
for x, a, b in ((60, "RM.", "NO."), (300, "BAS", "E"), (500, "CLG.", "MATL."), (570, "REMA", "RKS"), (614, "REVISI", "ON")):       # headings broken over two lines, as in narrow columns
    fin.insert_text((x + 3, 75), a, fontsize=6), fin.insert_text((x + 3, 82), b, fontsize=6)
for x, a in ((110, "NAME"), (260, "FLR"), (340, "A"), (380, "B"), (420, "C"), (460, "D")):
    fin.insert_text((x + 3, 82), a, fontsize=6)
table(fin, 900, 60, "FINISH LEGEND", [70, 200, 160], ["CODE", "DESCRIPTION", "COLOR"], [["RTF", "RESILIENT TILE", "GRAY"], ["PTD", "PAINT", "WHITE"]])      # as on the sheet this comes from: other tables are named, this one is not
got = [m for m in tidy(fin) if m and m["kind"] == "finish"]
check("a room finish table with no name over it and its headings broken over two lines is read, and a row of N/A is not taken for headings",
      [(m["kind"], len(m["entries"])) for m in got] == [("finish", 8)], [(m["title"], m["kind"], len(m["entries"])) for m in got])
acc = pymupdf.open().new_page(width=1400, height=700)
acc.draw_rect((60, 60, 720, 80), width=.6)
acc.insert_text((300, 75), "TOILET ACCESSORY LEGEND", fontsize=10)
table(acc, 60, 72, "", [90, 200, 220, 150], ["T.A. NUMBER", "ACCESSORY", "MANUFACTURER / MODEL NUMBER", "REMARKS"], [["TA-1", "PAPER TOWEL DISPENSER", "ANY 100", ""], ["TA-2", "SOAP DISPENSER", "ANY 200", ""], ["TA-3", "GRAB BAR 36", "ANY 300", ""]])
got = [m for m in tidy(acc) if m]
check("a toilet accessory legend is a table to buy from", [(m["kind"], [e["mark"] for e in m["entries"]]) for m in got] == [("accessory", ["TA-1", "TA-2", "TA-3"])], [(m["title"], m["kind"], len(m["entries"])) for m in got])
codes = pymupdf.open().new_page(width=1400, height=700)
codes.insert_text((60, 60), "FINISH MATERIALS", fontsize=16)
codes.insert_text((60, 84), "FLOORS", fontsize=12)
for i, (c, d) in enumerate((("CONC-1", "SEALED CONCRETE"), ("CPT-1", "CARPET TILE"), ("PT-1", "PORCELAIN TILE"), ("RTF-1", "RESILIENT TILE"))):
    codes.insert_text((64, 100 + 11 * i), c, fontsize=7), codes.insert_text((110, 100 + 11 * i), d, fontsize=7)
check("a list of finish codes set out without boxes is named when it was not read", [u["title"] for u in seen_by(codes, [])] == ["FINISH MATERIALS"], seen_by(codes, []))
short = pymupdf.open().new_page(width=1400, height=700)
table(short, 60, 60, "ROOM FINISH SCHEDULE", [60, 160, 70, 70, 70, 70], ["ROOM", "NAME", "FLOOR", "BASE", "WALLS", "CEILING"], [["PAINT"] if i == 3 else [f"10{i}", "OFFICE", "CPT-1", "RB-1", "PT-1", "ACT-1"] for i in range(1, 8)])
full = [m for m in tidy(short) if m]
less = [dict(full[0], entries=full[0]["entries"][:2] + full[0]["entries"][4:])]
check("a finish table read with rows missing is named by the second count of its rows, and a heading across it is not counted as a row",
      seen_by(short, full) == [] and [u.get("why") for u in seen_by(short, less)] == ["rows:6:4"], (seen_by(short, full), seen_by(short, less)))


# ---------------------------------------------------------------- wrong finish tables are named (legends, indexes, garbled codes)
leg = pymupdf.open().new_page(width=1500, height=900)
leg.insert_text((900, 60), "FINISH LEGEND", fontsize=16)
for i, (c, d) in enumerate((("ATC", "ACOUSTIC TILE CEILING"), ("CMU", "CONCRETE UNIT MASONRY"), ("CPT", "CARPET TILE"), ("RB", "RESILIENT BASE"), ("VCT", "VINYL COMPOSITION TILE"))):
    leg.insert_text((904, 90 + 16 * i), c, fontsize=8), leg.insert_text((1000, 90 + 16 * i), d, fontsize=8)
table(leg, 60, 60, "SHEET LIST", [70, 260, 60], ["NUMBER", "NAME", "REV"], [["A005", "PROPOSED STOREFRONT", "03"], ["A006", "FINISH LEGEND", "02"], ["A007", "DOOR SCHEDULE", "01"]], size=9)
leg.insert_text((60, 400), "8. INTERIOR MATERIAL AND COLOR SCHEDULE ENCOMPASSES ALL BUILDINGS", fontsize=9)
leg.insert_text((60, 414), "THROUGHOUT THE PROJECT. COLORS MUST MATCH", fontsize=9)
leg.insert_text((60, 428), "THE BASIS OF DESIGN", fontsize=9)
check("a finish legend that was not read is named, also where its codes carry no number; its line in the list of sheets and a numbered note are not",
      [u["title"] for u in seen_by(leg, [])] == ["FINISH LEGEND"], seen_by(leg, []))
idx = pymupdf.open().new_page(width=1700, height=900)
table(idx, 60, 60, "MATERIAL LEGEND", [100, 240, 150, 170, 150], ["MATERIAL", "DESCRIPTION", "MANUFACTURER", "STYLE NAME / NUMBER", "COLOR"],
      [["ACT-1", "EXPOSED GRID CEILING", "ANY", "FINE FISSURED", "WHITE"], ["VCT-1", "VINYL TILE 12 X 12", "ANY", "IMPERIAL TEXTURE", "GRAY"], ["RB-1", "RUBBER BASE", "ANY", "-", "BLACK"]])
table(idx, 60, 300, "FINISH INDEX", [100, 240, 150, 170], ["CODE", "DESCRIPTION", "MANUFACTURER", "COLOR"], [["CS-1", "CONCRETE SEALED", "ANY", "-"], ["PA-1", "ACRYLIC PAINT", "ANY", "WHITE"], ["PE-1", "EPOXY", "ANY", "WHITE"]])
table(idx, 900, 60, "OWNER_FINISH SCHEDULE (FIRST FLOOR)", [60, 160, 70, 70, 70, 70], ["ROOM NO", "ROOM NAME", "FLOOR", "BASE", "WALLS", "CEILING"], [[f"10{i}", "OFFICE", "VCT-1", "RB-1", "PA-1", "ACT-1"] for i in range(1, 5)])
got = {m["title"]: m for m in tidy(idx) if m}
check("a material legend takes its codes from the first column, not from STYLE NAME / NUMBER; a list called FINISH INDEX is read; a name written OWNER_FINISH SCHEDULE is a finish schedule",
      [e["mark"] for e in got.get("MATERIAL LEGEND", {}).get("entries", ())] == ["ACT-1", "VCT-1", "RB-1"] and got.get("FINISH INDEX", {}).get("kind") == "material" and len(got["FINISH INDEX"]["entries"]) == 3
      and got.get("OWNER_FINISH SCHEDULE (FIRST FLOOR)", {}).get("kind") == "finish", [(t, m["kind"], [e["mark"] for e in m["entries"]]) for t, m in got.items()])
mrow = lambda mark, *c: {"mark": mark, "cells": [mark, *c]}
spelt = {"kind": "material", "title": "INTERIOR COLOR FINISH LEGEND", "columns": ["SYMBOL", "MATERIAL", "COLOR"], "entries": [mrow("A C T 1-", "CEILING TILE", "WHITE"), mrow("C G 1-", "CORNER GUARD", "IVORY"), mrow("C P T 1-", "CARPET", "GRAY"), mrow("GWB", "GYPSUM BOARD", "")]}
named = {"kind": "material", "title": "FINISH INDEX", "columns": ["MATERIALS", "DESCRIPTION", "COLOR"], "entries": [mrow("CONCRETE SEALED", "RE: STRUCT.", "-"), mrow("ACRYLIC/LATEX, EGGSHELL", "ANY", "WHITE"), mrow("EPOXY", "ANY", "WHITE")]}
gaps = {"kind": "door", "title": "DOOR SCHEDULE", "columns": ["DOOR NUMBER", "", "ROOM NAME", "", "SIZE", "", "TYPE", "", "REMARKS"], "entries": [{"mark": m, "cells": [m, "", "OFFICE", "", "900 X 2100", "", "A", "", ""]} for m in ("101A", "102A", "103A")]}
check("finish codes that came out letter by letter are warned of, and so is a material list read without its codes; slivers between doubled lines are not unread headings",
      any("letter by letter" in d for d in scheddoubt.table(spelt)) and any("no finish code" in d for d in scheddoubt.table(named)) and scheddoubt.table(gaps) == [], (scheddoubt.table(spelt), scheddoubt.table(named), scheddoubt.table(gaps)))


# ---------------------------------------------------------------- heating and plumbing sheets
def boxed(pg, x, y, name, widths, head, rows, size=9):
    """A table whose title stands at the left end of a box of its own."""
    pg.draw_rect((x, y, x + sum(widths), y + 24), width=.6)
    pg.insert_text((x + 8, y + 17), name, fontsize=14)
    table(pg, x, y + 16, "", widths, head, rows, size=size)


marks = lambda ms: [(m["title"], [e["mark"] for e in m["entries"]]) for m in ms if m]
U5, FAN5 = [80, 140, 80, 70, 70, 100], ["MARK", "SERVICE", "CFM", "HP", "VOLTS", "MODEL"]
left = pymupdf.open().new_page(width=1500, height=900)
boxed(left, 60, 60, "FANS - EAST WING", U5, FAN5, [["EF-1", "HALL", "300", "1/4", "120", "ANY"], ["EF-2", "ROOF", "900", "1/2", "120", "ANY"]])
boxed(left, 60, 260, "INDOOR HEAT PUMPS", U5, FAN5, [["IH-1", "SHOP", "800", "1/2", "208", "ANY"]])
boxed(left, 600, 260, "OUTDOOR HEAT PUMPS", U5, FAN5, [["OH-1", "ROOF", "2400", "1", "208", "ANY"]])
left.insert_text((1350, 850), "EQUIPMENT SCHEDULES - 2", fontsize=9)
got = tidy(left)
check("titles at the left end of a box are found, and tables side by side under one frame stay apart",
      sorted(marks(got)) == [("FANS - EAST WING", ["EF-1", "EF-2"]), ("INDOOR HEAT PUMPS", ["IH-1"]), ("OUTDOOR HEAT PUMPS", ["OH-1"])], marks(got))
check("their headings do not take in the table above", [m["columns"] for m in got if m and m["title"].startswith("INDOOR")] == [FAN5], got)
over = pymupdf.open().new_page(width=1200, height=500)
over.draw_rect((60, 40, 600, 64), width=.6)
over.insert_text((230, 57), "SPLIT SYSTEM SCHEDULE", fontsize=14)
boxed(over, 60, 64, "INDOOR UNIT", U5, FAN5, [["AC-1", "SHOP", "800", "1/2", "208", "ANY"]])
got = tidy(over)
check("a heading right under a title starts no table of its own", [m["title"] for m in got if m] == ["SPLIT SYSTEM SCHEDULE"], marks(got))
lists = pymupdf.open().new_page(width=1200, height=500)
boxed(lists, 60, 60, "PLUMBING SHEET LIST", [100, 260, 120], ["NUMBER", "NAME", "NOTES"], [["P-101", "FIRST FLOOR", ""], ["P-102", "ROOF", ""]])
lists.insert_text((1000, 480), "SCHEDULES", fontsize=12)
check("a list of sheets is no table of equipment", not marks(tidy(lists)), marks(tidy(lists)))
many = pymupdf.open().new_page(width=1400, height=900)
table(many, 60, 60, "UNIT HEATER SCHEDULE", U5, FAN5, [["UH-1 & UH-2", "SHOP", "300", "1/4", "120", "ANY"], ["UH-3, EF-3", "HALL", "300", "1/4", "120", "ANY"]])
table(many, 60, 200, "DUCT SILENCER SCHEDULE", [60, 180, 80, 90, 110], ["QTY.", "LOCATION", "WIDTH", "AIRFLOW (CFM)", "PRESSURE DROP"], [["2", "HALL", "18", "700", "0.1"], ["1", "SHOP", "12", "300", "0.1"]])
table(many, 60, 340, "HHW CONTROL VALVE SCHEDULE", [90, 130, 80, 80, 80], ["UNIT MARK", "VALVE MARK", "FLOW (GPM)", "SIZE", "NOTES"], [["UH-1", "CV-1", "2", "1/2", ""], ["UH-3", "CV-2", "3", "3/4", ""]])
table(many, 60, 480, "SOUND ATTENUATOR SCHEDULE", [80, 80, 60, *[40] * 8, 70], ["MARK", "CFM", "WIDTH", "63", "125", "250", "500", "1000", "2000", "4000", "8000", "NOTES"], [["SA-1", "900", "24", *"37999977", "1"], ["SA-2", "700", "24", *"37999977", "1"]])
table(many, 700, 60, "WATER COOLED CHILLER SCHEDULE", [80, 130, 90, 90], ["MARK", "MANUFACTURER", "TONS", "MOTORS"], [["CH-1", "ANY", "90", "2"]])
got = {m["title"].split()[0]: m for m in tidy(many) if m}
check("two units of a kind on one line are two, and a unit with its other half is one", [e["mark"] for e in got["UNIT"]["entries"]] == ["UH-1", "UH-2", "UH-3, EF-3"], got.get("UNIT"))
check("a list that starts with how many has counts and no marks", [(e["mark"], e["qty"]) for e in got["DUCT"]["entries"]] == [("", 2), ("", 1)], got.get("DUCT"))
check("a valve goes by its own mark, not by the unit it serves", [e["mark"] for e in got["HHW"]["entries"]] == ["CV-1", "CV-2"], got.get("HHW"))
check("headings that are only figures do not hide a table", [e["mark"] for e in got["SOUND"]["entries"]] == ["SA-1", "SA-2"], got.get("SOUND"))
check("how many motors a machine has is not how many machines", [e["qty"] for e in got["WATER"]["entries"]] == [None], got.get("WATER"))
check("heating and plumbing names have their kind", [schedtable.kind_of(t) for t in ("DRAIN SCHEDULE", "INTERCEPTOR SCHEDULE", "HYDRONIC ACCESSORIES", "TOILET ACCESSORIES", "WALL CAP SCHEDULE", "SOUND POWER SCHEDULE", "COMPUTER ROOM AIR HANDLER TYPE SCHEDULE", "WALL TYPE SCHEDULE")]
      == ["plumbing", "plumbing", "equipment", "accessory", "equipment", "other", "equipment", "other"])
big = pymupdf.open()
full = big.new_page(width=1600, height=1000)
for k in range(4):
    table(full, 60, 60 + 200 * k, "EXHAUST FAN SCHEDULE" if not k else f"PUMP SCHEDULE {k}", [120, 220, 120, 110, 110, 160], FAN5, [[f"{'EF' if not k else 'P'}-{k}{n}", "WAITING ROOM", "300", "1/4", "120", "ANY MODEL"] for n in (1, 2, 3)], size=11, rh=24)
want = sorted(tuple(e["mark"] for e in m["entries"]) for m in schedules.read(full, full.get_text("words"), full.get_drawings()))
for name, size, turn in (("printed at a third of its size", (533, 333), 0), ("lying on its side", (1000, 1600), 90), ("lying on its other side", (1000, 1600), 270)):
    small = pymupdf.open().new_page(width=size[0], height=size[1])
    small.show_pdf_page(small.rect, big, 0, rotate=turn)
    got = schedules.read(small, small.get_text("words"), small.get_drawings())
    check(f"a sheet {name} reads like the full one", len(want) == 4 and sorted(tuple(e["mark"] for e in m["entries"]) for m in got) == want and all(small.rect.contains(pymupdf.Rect(m["bbox"])) for m in got), marks(got))
if docintel.tessdata():
    art = pymupdf.open().new_page(width=900, height=200)
    table(art, 20, 40, "CLEANOUT SCHEDULE", [110, 260, 200, 200], ["SYMBOL", "DESCRIPTION", "COVER", "REMARKS"], [["CO-1", "FLOOR CLEANOUT", "BRONZE", "ROUND"], ["CO-2", "WALL CLEANOUT", "STEEL", "SQUARE"]], size=12, rh=30)
    mixed = pymupdf.open().new_page(width=1600, height=1000)
    table(mixed, 60, 60, "SUMP PUMP SCHEDULE", U5, FAN5, [["SP-1", "PIT", "", "1/2", "120", "ANY"]])
    mixed.insert_image((60, 400, 960, 600), pixmap=art.get_pixmap(dpi=200))
    mixed.insert_text((1420, 950), "PLUMBING SCHEDULES", fontsize=12)
    got = schedules.read(mixed, mixed.get_text("words"), mixed.get_drawings(), docintel.tessdata())
    check("a table pasted in as a picture is read beside one that is lettering", sorted(tuple(e["mark"] for e in m["entries"]) for m in got) == [("CO-1", "CO-2"), ("SP-1",)], marks(got))
    import numpy as np
    from PIL import Image
    px = art.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY, alpha=False)
    pale = np.frombuffer(px.samples, np.uint8).reshape(px.height, px.stride)[:, :px.width].astype(float)
    buf = io.BytesIO()
    Image.fromarray((250 - (255 - pale) * 0.25).clip(0, 255).astype(np.uint8)).save(buf, "PNG")
    worn = pymupdf.open().new_page(width=1600, height=1000)
    worn.insert_image((60, 400, 960, 600), stream=buf.getvalue())
    worn.insert_text((1420, 950), "PLUMBING SCHEDULES", fontsize=12)
    got = schedules.read(worn, worn.get_text("words"), worn.get_drawings(), docintel.tessdata())
    check("a picture table that is a faint copy is read too", [tuple(e["mark"] for e in m["entries"]) for m in got] == [("CO-1", "CO-2")], marks(got))
    art = pymupdf.open().new_page(width=700, height=260)
    W6, x = [90, 200, 45, 45, 45, 160], 20
    art.insert_text((200, 30), "EXHAUST FAN SCHEDULE", fontsize=15)
    for w, h, down in zip(W6, ["TAG", "LOCATION", "VOLTAGE", "PHASE", "AIRFLOW", "NOTES"], [("EF-1", "EF-2"), ("HALL", "ROOF"), ("120", "208"), ("1", "3"), ("300", "900"), ("NONE", "NONE")]):
        art.draw_rect((x, 50, x + w, 140), width=.8)
        if w == 45:
            art.insert_text((x + 28, 134), h, fontsize=12, rotate=90)
        else:
            art.insert_text((x + 6, 100), h, fontsize=12)
        for k, t in enumerate(down):
            art.draw_rect((x, 140 + 30 * k, x + w, 170 + 30 * k), width=.8)
            art.insert_text((x + 6, 160 + 30 * k), t, fontsize=12)
        x += w
    sheet = pymupdf.open().new_page(width=1600, height=1000)
    sheet.insert_image((60, 100, 1060, 471), pixmap=art.get_pixmap(dpi=220))
    sheet.insert_text((1420, 950), "MECHANICAL SCHEDULES", fontsize=12)
    got = schedules.read(sheet, sheet.get_text("words"), sheet.get_drawings(), docintel.tessdata())
    check("headings that stand on end in a picture are read", len(got) == 1 and got[0]["columns"] == ["TAG", "LOCATION", "VOLTAGE", "PHASE", "AIRFLOW", "NOTES"] and marks(got)[0][1] == ["EF-1", "EF-2"], got and (got[0]["columns"], marks(got)))

# ---------------------------------------------------------------- hidden text and headings by other names
hid = pymupdf.open().new_page(width=1200, height=800)
table(hid, 60, 60, "PUMP SCHEDULE", [90, 260, 80, 80], ["SYMBOL", "BASIS OF DESIGN MANUFACTURER AND SERIES NO.", "GPM", "VOLTS"], [["CP-1", "ALPHA 15", "5", "120"], ["CP-2", "ALPHA 20", "8", "120"]])
for i, r in enumerate([["FAN SCHEDULE"], ["MARK", "CFM", "HP", "VOLTS", "RPM"]] + [[f"EF-{k}", "300", "1/4", "120", "1100"] for k in range(1, 17)]):       # left off the sheet, but still in the file as hidden text
    for k, c in enumerate(r):
        hid.insert_text((60 + 90 * k, 400 + 18 * i), c, fontsize=9, render_mode=3)
W = hid.get_text("words")
seen = schedpic.showing(hid, W)
check("hidden text over blank paper is not read", {"EF-1", "FAN"} <= {w[4] for w in W} and not {"EF-1", "FAN"} & {w[4] for w in seen} and "CP-1" in {w[4] for w in seen})
got = schedules.read(hid, seen, hid.get_drawings())
check("the mark is under SYMBOL, not under SERIES NO.", marks(got) == [("PUMP SCHEDULE", ["CP-1", "CP-2"])], marks(got))
gr = pymupdf.open().new_page(width=1200, height=800)
gr.draw_rect((60, 44, 690, 68), width=.6)
gr.insert_text((290, 60), "Grilles, Registers, Diffusers", fontsize=13)
table(gr, 60, 60, "", [90, 160, 110, 90, 90, 90], ["ID Type", "Description", "Manufacturer", "Model", "Type", "Size"], [["SD1", "Supply", "Acme", "S10", "Lay-in", "24x24"], ["RG1", "Return", "Acme", "R10", "Lay-in", "24x24"]])
W = gr.get_text("words")
check("a title without the word schedule lets the sheet be read", schedtable.hints(W) and marks(schedules.read(gr, W, gr.get_drawings())) == [("Grilles, Registers, Diffusers", ["SD1", "RG1"])], marks(schedules.read(gr, W, gr.get_drawings())))

# ---------------------------------------------------------------- settling rows
U = f"/api/projects/{pid}/schedules"
key = row["plumbing", "MS-1"]["key"]
r = C.put(U + "/row", json={"key": key, "qty": 2}).get_json()
check("a typed count reaches the takeoff", next(x for x in store.load_project(pid)["takeoff"] if x["code"] == "PL-MOP")["qty"] == 2 and r["unsure"] == st["unsure"] - 1)
r = C.put(U + "/row", json={"key": row["door", "101A"]["key"], "status": "existing"}).get_json()
check("a door called existing leaves the takeoff", next(x for x in store.load_project(pid)["takeoff"] if x["code"] == "DOOR-WD")["qty"] == 2)
C.put(U + "/row", json={"key": row["door", "101A"]["key"], "back": True})
check("undo goes back to what was read", next(x for x in store.load_project(pid)["takeoff"] if x["code"] == "DOOR-WD")["qty"] == 3)
r = C.put(U + "/row", json={"key": rm["109"]["key"], "sf": 100}).get_json()
f = next(t for t in r["finishes"]["totals"] if t["code"] == "LVT-1")
check("a typed room size counts", not f["open"] and abs(f["qty"] - rm["102"]["sf"] - 100) <= 1 and next(x for x in r["finishes"]["rooms"] if x["mark"] == "109")["lf"] == 40, f)
check("a bad figure is refused", C.put(U + "/row", json={"key": key, "qty": "lots"}).status_code == 400 and C.put(U + "/row", json={"key": "nothing", "qty": 1}).status_code == 400)
pic = C.get(U + "/row.png", query_string={"key": key})
check("the row can be seen as printed", pic.status_code == 200 and pic.data[:4] == b"\x89PNG" and C.get(U + "/row.png?key=x").status_code == 404)
lines = [{"surface": t["surface"], "code": t["code"], "asm": t["asm"]} for t in r["finishes"]["totals"] if t["asm"]]
n = C.put(U + "/finishes", json={"lines": lines}).get_json()
C.put(U + "/finishes", json={"lines": lines})
T = [x for x in store.load_project(pid)["takeoff"] if x.get("trade_form") == schedules.FORM]
check("finishes go in the takeoff once", len(T) == n["saved"] == len({x["code"] for x in T}) and {"FLR-CPT", "FLR-LVT", "BASE-RB", "PNT-WALL", "CLG-ACT"} == {x["code"] for x in T}, [x["code"] for x in T])
check("two paints on one item are one line", next(x for x in T if x["code"] == "PNT-WALL")["qty"] == sum(t["qty"] for t in r["finishes"]["totals"] if t["surface"] == "Walls"))
check("an item priced by another unit is refused", C.put(U + "/finishes", json={"lines": [{"surface": "Base", "code": "RB-1", "asm": "FLR-CPT"}]}).status_code == 400)
C.put(U + "/finishes", json={"lines": []})
check("and taken out again", not any(x.get("trade_form") == schedules.FORM for x in store.load_project(pid)["takeoff"]))
check("the leaf decides a door's kind, not its frame", [bool(__import__("re").search(r"METAL|\bHM\b|STEEL", schedules.IN_FRAME.sub(" ", t), 2)) for t in ("Wood door in metal frame", "WD / HM frame", "HM door, HM frame", "Hollow metal")] == [False, False, True, True])
check("a project with no plans has an empty page", C.get(f"/api/projects/{C.post('/api/projects', json={'name': 'Empty', 'kind': 'building'}).get_json()['id']}/schedules").get_json()["tables"] == [])

# ---------------------------------------------------------------- correcting tables
fx = pymupdf.open()
pg = fx.new_page(width=1584, height=1080)
table(pg, 80, 80, "PLUMBING FIXTURE SCHEDULE", [90, 300, 200], ["MARK", "DESCRIPTION", "MODEL"], [["WC-1", "WATER CLOSET", "A1"], ["L-1", "LAVATORY", "B2"], ["S-9", "STRAY", "C3"]])
table(pg, 80, 300, "THINGS TO BUY", [120, 260, 80], ["WHICH", "WHAT", "HOW MANY"], [["WC-7", "WATER CLOSET WALL HUNG", "3"], ["L-7", "LAVATORY COUNTER", "4"]])          # headings no schedule uses
table(pg, 700, 300, "SPARE LIST", [120, 260], ["AA", "BB"], [["L-8", "LAVATORY"], ["L-9", "LAVATORY"]], lines=False)
corner(pg, "P601", "PLUMBING SCHEDULES")
pl = fx.new_page(width=1584, height=1080)
pl.insert_text((80, 80), "FIRST FLOOR PLUMBING PLAN", fontsize=14)
for i, m in enumerate(["WC-1", "WC-1", "L-1", "L-8", "L-8", "L-8"]):
    pl.insert_text((200 + 90 * i, 300), m, fontsize=9)
corner(pl, "P101", "FIRST FLOOR PLUMBING PLAN")
buf = fx.tobytes()
pid2 = C.post("/api/projects", json={"name": "Corrections", "kind": "building"}).get_json()["id"]
C.post(f"/api/projects/{pid2}/files", data={"files": (io.BytesIO(buf), "fix.pdf")}, content_type="multipart/form-data")
engine.process(pid2)
V = f"/api/projects/{pid2}/schedules"
st2 = C.get(V).get_json()
sid = next(s["id"] for s in st2["sheets"] if s["no"] == "P601")
check("one table is found and two are missed", [t["title"] for t in st2["tables"]] == ["PLUMBING FIXTURE SCHEDULE"] and st2["sheets"][0]["id"] == sid, st2["tables"])
qty = lambda: {t["code"]: t["qty"] for t in store.load_project(pid2)["takeoff"] if t["method"] == "schedule"}
was = qty()
r = C.post(V + "/table", json={"sid": sid, "box": [560, 385, 70, 280], "kind": "plumbing"})
g = r.get_json()
new = next((t for t in g.get("tables", []) if t["id"] == g.get("at")), None)
check("a table is read inside a box drawn round it, from any corner", r.status_code == 200 and [(x["mark"], x["desc"]) for x in new["rows"]] == [("WC-7", "WATER CLOSET WALL HUNG"), ("L-7", "LAVATORY COUNTER")] or (r.status_code == 200 and [x["mark"] for x in new["rows"]] == ["WC-7", "L-7"]), g)
n = C.put(V + "/table", json={"id": g["at"], "sid": sid, "cols": {"desc": 1, "qty": 2}}).get_json()
new = next(t for t in n["tables"] if t["id"] == n["at"])
check("the column of the counts can be pointed out", [(x["desc"], x["qty"]) for x in new["rows"]] == [("WATER CLOSET WALL HUNG", 3), ("LAVATORY COUNTER", 4)], new)
check("and the takeoff follows", (qty()["PL-WC"], qty()["PL-LAV"]) == (was["PL-WC"] + 3, was["PL-LAV"] + 4), (was, qty()))
loose = C.post(V + "/table", json={"sid": sid, "box": [690, 285, 1100, 370], "kind": "plumbing"}).get_json()
check("a table with no lines is read in a box, and its marks counted on the plan", [(x["mark"], x["tags"]) for x in next(t for t in loose["tables"] if t["id"] == loose["at"])["rows"]] == [("L-8", 3), ("L-9", 0)] and qty()["PL-LAV"] == was["PL-LAV"] + 7, loose)
first = next(t for t in loose["tables"] if t["title"] == "PLUMBING FIXTURE SCHEDULE")
r = C.put(V + "/table", json={"id": first["id"], "sid": sid, "rows": [{"n": 1, "mark": "L-8"}, {"n": 2, "gone": True}], "add": [{"mark": "DF-1", "desc": "DRINKING FOUNTAIN", "qty": 2}]}).get_json()
mine = next(t for t in r["tables"] if t["id"] == r["at"])
check("rows are changed, removed and added", [(x["mark"], x["qty"], x["tags"]) for x in mine["rows"]] == [("WC-1", None, 2), ("L-8", None, 3), ("DF-1", 2, 0)] and mine["rows"][1]["typed"] and mine["fixed"], mine)
check("a typed row needs no more checking", all(x["sure"] for x in C.get(V).get_json()["rows"] if x["mark"] == "DF-1"))
check("a count that is no number is refused and nothing is lost", C.put(V + "/table", json={"id": r["at"], "sid": sid, "rows": [{"n": 0, "qty": "some"}]}).status_code == 400 and next(t for t in C.get(f"{V}/sheet/{sid}").get_json()["tables"] if t["id"] == r["at"]) == mine)
before = C.get(f"{V}/sheet/{sid}").get_json()
engine.process(pid2)
check("corrections stay when the drawings are read again", C.get(f"{V}/sheet/{sid}").get_json() == before, C.get(f"{V}/sheet/{sid}").get_json())
C.put(V + "/table", json={"id": r["at"], "sid": sid, "gone": True})
check("a table that is no schedule goes, and can come back", len(C.get(V).get_json()["tables"]) == 2 and next(t for t in C.put(V + "/table", json={"id": r["at"], "sid": sid, "back": True}).get_json()["tables"] if t["id"] == r["at"]) == mine)
b = C.put(V + "/table", json={"id": r["at"], "sid": sid, "back": "all"}).get_json()
check("taking everything back gives what was read", next(t for t in b["tables"] if t["title"] == "PLUMBING FIXTURE SCHEDULE") == first and not first["fixed"], b["tables"])
e = C.post(V + "/table", json={"sid": sid, "box": [700, 600, 900, 700], "kind": "lighting", "empty": True}).get_json()
e = C.put(V + "/table", json={"id": e["at"], "sid": sid, "add": [{"mark": "A", "desc": "LED TROFFER 2X4", "qty": 5}]}).get_json()
check("rows can be typed with no table on the sheet", qty().get("LT-TROFFER") == 5, qty())
door = C.put(V + "/table", json={"id": e["at"], "sid": sid, "kind": "door", "rows": [{"n": 0, "w": "3'-0\"", "h": "7'-0\""}]}).get_json()
x = next(t for t in door["tables"] if t["id"] == door["at"])["rows"][0]
check("a table can be called something else, and a door given its size", (x["w"], x["h"], x["mark"]) == ("3'-0\"", "7'-0\"", "A") and any(k.startswith("DOOR") for k in qty()), (x, qty()))
bad = [C.post(V + "/table", json={"sid": sid, "box": q, "kind": k}).status_code for q, k in (([1, 1, 5, 5], ""), ("x", ""), ([900, 700, 1200, 900], ""), ([70, 280, 560, 385], "pizza"))] + [C.put(V + "/table", json={"id": "gone", "sid": sid, "title": "x"}).status_code, C.post(V + "/table", json={"sid": "9-9", "box": [1, 1, 200, 200]}).status_code]
check("a bad box, kind or table is refused", bad == [400] * 6, bad)
# the sheet is replaced by one that says something else there
q = store.load_project(pid2)
doc = pymupdf.open(stream=buf)
doc[0].insert_text((90, 420), "L-10 ADDED LAVATORY", fontsize=9)
doc[0].insert_text((220, 372), "REVISED", fontsize=7)
new_bytes = doc.tobytes()
with open(store.project_path(pid2, "files", q["files"][0]["stored"]), "wb") as fh:
    fh.write(new_bytes)
engine.process(pid2)
st3 = C.get(V).get_json()
check("a correction is set aside when its sheet has changed", [a["title"] for a in st3["aside"]] == ["THINGS TO BUY"] and "THINGS TO BUY" not in [t["title"] for t in st3["tables"]] and any(t["fixed"] for t in st3["tables"]), (st3["aside"], st3["tables"]))
u = C.put(V + "/table", json={"id": st3["aside"][0]["id"], "use": True}).get_json()
check("and used when you say so", not u["aside"] and "THINGS TO BUY" in [t["title"] for t in u["tables"]])
d = next(t for t in u["tables"] if t["title"] == "THINGS TO BUY")
check("the Schedules page carries each table's doubts and the unread list", "doubt" in d and isinstance(d["doubt"], list) and "unread" in u and "seen" in d, list(d))
u2 = C.put(V + "/table", json={"id": d["id"], "seen": True}).get_json()
d2 = next(t for t in u2["tables"] if t["id"] == d["id"])
u3 = C.put(V + "/table", json={"id": d["id"], "seen": False}).get_json()
check("a table held against the sheet carries no doubt until that is undone", d2["seen"] and d2["doubt"] == [] and not next(t for t in u3["tables"] if t["id"] == d["id"])["seen"], (d2, u3["tables"]))

# section 171: sheets lettered one letter at a time, finish codes listed with no headings, the list of sheets
spelt = []
for r_, line in enumerate(["DOOR SCHEDULE", "MARK WIDTH HEIGHT TYPE", "101A 3'-0\" 7'-0\" HM", "ACT1- GYP P1-L WD"] * 20):
    x_ = 50
    for word in line.split():
        for ch in word:
            spelt.append((x_, 40 + r_ * 12, x_ + 5, 48 + r_ * 12, ch, 0, r_, len(spelt)))
            x_ += 5.2
        x_ += 14
joined = [w[4] for w in schedtable.tidied(spelt)]
check("a sheet lettered one letter at a time is put back into words", joined[:6] == ["DOOR", "SCHEDULE", "MARK", "WIDTH", "HEIGHT", "TYPE"] and "101A" in joined, joined[:12])
check("and a code whose dash came out last is put right", "ACT-1" in joined and "PL-1" in joined, [w for w in joined if "-" in w][:6])
doc171 = pymupdf.open()
pg = doc171.new_page(width=1224, height=792)
table(pg, 60, 60, "DOOR SCHEDULE", [50, 70, 70, 90], ["MARK", "WIDTH", "HEIGHT", "MATERIAL"], [["101", "3'-0\"", "7'-0\"", "HM"], ["102", "3'-0\"", "7'-0\"", "WD"], ["103", "6'-0\"", "7'-0\"", "AL"]])
pg.insert_text((60, 260), "FINISH LEGEND", fontsize=13)
for i_, (c_, d_) in enumerate([("CPT-1", "CARPET TILE"), ("VCT-1", "VINYL COMPOSITION TILE"), ("RB-1", "RUBBER BASE 4 INCH"), ("PT-1", "PAINT, EGGSHELL"), ("ACT-1", "ACOUSTICAL CEILING TILE 2X2")]):
    pg.insert_text((62, 285 + 14 * i_), c_, fontsize=8)
    pg.insert_text((130, 285 + 14 * i_), d_, fontsize=8)
pg.insert_text((500, 60), "MATERIAL LEGEND", fontsize=13)
for i_, (c_, d_) in enumerate([("HM", "HOLLOW METAL"), ("WD", "WOOD"), ("AL", "ALUMINUM")]):
    pg.insert_text((502, 85 + 14 * i_), c_ + "   " + d_, fontsize=8)
table(pg, 500, 300, "MECHANICAL SCHEDULE OF DRAWINGS", [60, 110, 220], ["SHEET NO.", "FILE NO", "TITLE"],
      [["G-001", "JR-G001", "COVER SHEET"], ["S-101", "JR-S101", "FOUNDATION PLAN"], ["A-101", "JR-A101", "FLOOR PLAN"], ["A-601", "JR-A601", "DOOR SCHEDULE AND TYPES"], ["I-601", "JR-I601", "INTERIOR FINISH SCHEDULE"], ["M-601", "JR-M601", "MECHANICAL SCHEDULES"]])
got171 = tables(pg)
leg = next((t for t in got171 if t["title"] == "FINISH LEGEND"), None)
check("finish codes listed with no headings are read as a list", leg is not None and [r["cells"][0] for r in leg["rows"] if "cells" in r] == ["CPT-1", "VCT-1", "RB-1", "PT-1", "ACT-1"] and leg["rows"][1]["cells"][1] == "VINYL COMPOSITION TILE", [t["title"] for t in got171])
check("the list of sheets is not read as a schedule", sorted(t["title"] for t in got171) == ["DOOR SCHEDULE", "FINISH LEGEND"], [t["title"] for t in got171])
read171 = [dict(t, entries=[{"mark": r["cells"][0]} for r in t["rows"] if "cells" in r]) for t in got171]
check("nor named as missed, and neither is a legend that spells out HM and WD", seen_by(pg, read171) == [], seen_by(pg, read171))
check("sheet numbers of one trade are a list of sheets only under a heading that says so", schedtable.sheetlist(["A-101", "A-102", "A-201"], ["SHEET", "TITLE"]) and not schedtable.sheetlist(["A-101", "A-102", "A-201", "A-202"], ["MARK", "WIDTH"]))

# section 178: headings lettered up the sheet, hardware sets, a row whose last boxes are one, a tag drawn in the MARK heading
check("the first column is the mark where a window table starts WINDOW TYPE | LOCATION | ROOM NO.", schedtable._mark([(0, 0, 0, 0, n, []) for n in ("WINDOW TYPE", "LOCATION", "ROOM NO.", "WINDOW SIZE")]) == 0)
check("a tag drawn in the MARK heading does not hide it", schedtable._mark([(0, 0, 0, 0, n, []) for n in ("MARK XXX", "TYPE", "WOOD", "WIDTH")]) == 0)
check("a specialties schedule lists accessories", schedtable.kind_of("SPECIALTIES SCHEDULE") == "accessory", schedtable.kind_of("SPECIALTIES SCHEDULE"))
doc178 = pymupdf.open()
pg = doc178.new_page(width=1400, height=900)
X8, Y8, W8 = 60, 80, [50, 110, 50, 80, 30, 30, 30, 30, 30, 30, 120]
pg.insert_text((X8, Y8 - 12), "DOOR SCHEDULE", fontsize=13)
edge8 = [X8 + sum(W8[:i]) for i in range(len(W8) + 1)]
for y_ in (Y8, Y8 + 16, Y8 + 90, Y8 + 108, Y8 + 126, Y8 + 144, Y8 + 162):
    pg.draw_line((X8 if y_ != Y8 + 16 else edge8[4], y_), (edge8[-1] if y_ != Y8 + 16 else edge8[10], y_), width=.6)
for i_, x_ in enumerate(edge8):
    for a_, b_ in ((Y8, Y8 + 90), (Y8 + 90, Y8 + 126), (Y8 + 126, Y8 + 162)):
        if b_ == Y8 + 162 and 4 < i_ < 11 or a_ == Y8 and i_ in (5, 6, 8, 9):
            continue                    # the last rows have one wide box; DOOR and FRAME stand over their columns
        pg.draw_line((x_, a_), (x_, b_), width=.6)
    if i_ in (5, 6, 8, 9):
        pg.draw_line((x_, Y8 + 16), (x_, Y8 + 126), width=.6)
pg.insert_text((edge8[4] + 30, Y8 + 12), "DOOR", fontsize=8)
pg.insert_text((edge8[7] + 30, Y8 + 12), "FRAME", fontsize=8)
for i_, n_ in enumerate(["DOOR NUMBER", "", "ROOM NUMBER", "", "TYPE", "MATERIAL", "FINISH", "MATERIAL", "FINISH", "HARDWARE", ""]):
    if n_:
        pg.insert_text((edge8[i_] + 12, Y8 + 86), n_, fontsize=7, rotate=90)
for i_, n_ in ((1, "LOCATION"), (3, "DOOR SIZE"), (10, "REMARKS")):
    pg.insert_text((edge8[i_] + 4, Y8 + 86), n_, fontsize=7)
for r_, cells in enumerate([["100", "VESTIBULE", "100", "3'-0\" x 7'-0\"", "AA", "AL", "AN", "AL", "AN", "2", "NOTE 2"], ["108A", "MAIN OFFICE", "108", "3'-0\" x 7'-0\"", "B", "SCW", "WS", "EX", "PT", "1", "NOTE 3"],
                            ["120B", "CAFETERIA", "120", "11'-2\" x 7'-10\"", "REF. SPECIFICATIONS"], ["120C", "CAFETERIA", "120", "11'-1\" x 7'-10\"", "REF. SPECIFICATIONS"]]):
    for i_, c_ in enumerate(cells):
        pg.insert_text((edge8[i_] + 3, Y8 + 103 + 18 * r_), c_, fontsize=7)
pg.insert_text((700, 68), "DOOR HARDWARE", fontsize=13)
ye = table(pg, 700, 70, "", [60, 160, 120, 90], ["Quantity", "Description", "Model Number", "Manufacturer"],
           [["1", "CONTINUOUS HINGE", "224HD", "IVE"], ["1", "PERMANENT CORE", "ICM7", "BES"], ["1", "SURFACE CLOSER", "4040SEL", "LCN"], ["3", "SILENCER", "SR64", "IVE"]])
table(pg, 700, ye, "", [60, 160, 120, 90], ["1", "FRAME HARNESS", "CON-6W", "SCH"], [["1", "DOOR HARNESS", "ALLEGION CONNECT", "SCH"], ["1", "ELECTRIC STRIKE", "6100 SERIES", "VON"], ["1", "DOOR CONTACTS", "679-05", "SCE"], ["1", "POWER TRANSFER", "PS902", "SCE"], ["1", "POWER SUPPLY", "CARD READER", "TBD"]])
got178 = tables(pg)
dr = next((t for t in got178 if t["title"] == "DOOR SCHEDULE"), None)
check("headings lettered up the sheet are read as the columns", dr is not None and [c["name"] for c in dr["columns"]][:5] == ["DOOR NUMBER", "LOCATION", "ROOM NUMBER", "DOOR SIZE", "TYPE"], dr and dr["columns"])
check("a row whose last boxes are one box is still a row", dr is not None and [r["cells"][0] for r in dr["rows"] if "cells" in r] == ["100", "108A", "120B", "120C"], dr and dr["rows"])
check("a hardware set is not read as a schedule", [t["title"] for t in got178] == ["DOOR SCHEDULE"], [t["title"] for t in got178])
read178 = [dict(t, entries=[{"mark": r["cells"][0]} for r in t["rows"] if "cells" in r]) for t in got178]
check("nor named as missed", seen_by(pg, read178) == [], seen_by(pg, read178))
fin8 = {"title": "FINISH SCHEDULE", "kind": "material", "bbox": [0, 0, 10, 10], "columns": [{"name": n, "over": []} for n in ("CODE", "ITEM", "MANUFACTURER")],
        "rows": [{"y0": 10 * i_, "y1": 10 * i_ + 10, "cells": c_, "spill": [], "guessed": False} for i_, c_ in enumerate([["", "FLOORING", ""], ["VT-1", "VINYL", "TARKETT"], ["", "WALLS", ""], ["PT-1", "PAINT (FIELD)", "SHERWIN"]])]}
m8 = schedules.meaning(fin8)
check("FLOORING and WALLS alone on a row of a finish list name the rows below", m8 is not None and [(e["mark"], e["group"]) for e in m8["entries"]] == [("VT-1", "FLOORING"), ("PT-1", "WALLS")], m8)

# section 190: a sheet that holds only an accessory legend, a name set under the code, a line of the sheet list
check("a sheet that names only a toilet accessories legend is looked at", schedtable.may_have("TOILET ACCESSORIES LEGEND") and schedtable.may_have("FINISH INDEX") and not schedtable.may_have("FLOOR PLAN LEGEND"))
doc190 = pymupdf.open()
pg = doc190.new_page(width=1224, height=792)
pg.insert_text((60, 60), "TOILET ACCESSORIES LEGEND", fontsize=13)
pg.insert_text((62, 80), "MARK", fontsize=8)
pg.insert_text((160, 80), "DESCRIPTION", fontsize=8)
for i_, (c_, d_) in enumerate([("MG-1", "MIRROR - FULL WIDTH OF COUNTER"), ("SD-1", "SOAP DISPENSER"), ("TTD-1", "TOILET TISSUE DISPENSER"), ("PTD-1", "PAPER TOWEL DISPENSER"), ("EHD-1", "ELECTRIC HAND DRYER")]):
    pg.insert_text((62, 100 + 16 * i_), c_, fontsize=8)
    pg.insert_text((130, 100 + 16 * i_), d_, fontsize=8)
pg.insert_text((700, 60), "DRAWING LIST", fontsize=13)
pg.insert_text((700, 90), "M5-1 MECHANICAL SCHEDULES AND", fontsize=9)
pg.insert_text((730, 102), "SPECIFICATIONS", fontsize=9)
got190 = tables(pg)
acc = next((t for t in got190 if t["title"] == "TOILET ACCESSORIES LEGEND"), None)
check("an accessory legend with no lines is read, its headings left out", acc is not None and [r["cells"][0] for r in acc["rows"] if "cells" in r] == ["MG-1", "SD-1", "TTD-1", "PTD-1", "EHD-1"], got190)
read190 = [dict(t, entries=[{"mark": r["cells"][0]} for r in t["rows"] if "cells" in r]) for t in got190]
check("a line of the sheet list that begins with its sheet number is not named", seen_by(pg, read190) == [], seen_by(pg, read190))
fin9 = {"title": "FINISH SCHEDULE", "kind": "material", "bbox": [0, 0, 10, 10], "columns": [{"name": n, "over": []} for n in ("TAG", "LOCATION", "MFG.")],
        "rows": [{"y0": 10 * i_, "y1": 10 * i_ + 10, "cells": c_, "spill": [], "guessed": False} for i_, c_ in enumerate([["ACT-1", "ALL AREAS", "ARMSTRONG"], ["C-1 CARPET TILE", "CORRIDORS", ""], ["LVT-1 VINYL TILE", "CLASSROOMS", ""]])]}
m9 = schedules.meaning(fin9)
check("a name set under the code in the same box does not join the mark", m9 is not None and [e["mark"] for e in m9["entries"]] == ["ACT-1", "C-1", "LVT-1"], m9)

# section 194: the first row under headings in boxes, DOOR NOS., finish lists set out as blocks, a legend beside another, the sheet index
check("DOOR NOS. is the mark, not DOOR TYPE beside it", schedtable._mark([(0, 0, 0, 0, n, []) for n in ("DOOR NOS.", "DOOR TYPE", "DOOR", "FRAME")]) == 0)
check("a sheet index is a list of sheets by its name or by SHEET NO. beside SHEET TITLE", schedtable.sheetlist(["1", "2", "3"], ["PAGE NO.", "SHEET NO.", "SHEET TITLE"])
      and schedtable.sheetlist(["1", "2"], ["NO", "NAME"], "SHEET INDEX - PLUMBING AND MECHANICAL") and not schedtable.sheetlist(["1", "2", "3"], ["NO", "NAME"], "DOOR SCHEDULE"))
doc194 = pymupdf.open()
pg = doc194.new_page(width=1500, height=900)
table(pg, 60, 60, "OPENING SCHEDULE", [120, 120, 60, 50, 50, 70, 70, 70], ["FROM ROOM NAME", "TO ROOM NAME", "NUMBER", "WIDTH", "HEIGHT", "PANEL TYPE", "FRAME TYPE", "HDW GROUP"],
      [["PICKUP WINDOW", "HALL", "BR-128", "2'-0\"", "3'-10\"", "NO PANEL", "HMS-BL-1", "HW-4"], ["GENERAL PHARMACY", "HSKP", "BR-127", "3'-0\"", "7'-0\"", "WD-F", "HMS-1", "HW-4"],
       ["GENERAL PHARMACY", "STAFF LOUNGE", "BR-125", "3'-6\"", "7'-0\"", "WD-NV", "HMS-1", "HW-4"], ["RECEIVING", "CORRIDOR", "BR-120A", "6'-0\"", "7'-0\"", "HM-F", "HMS-1", "HW-4"]])
pg.insert_text((700, 60), "MATERIAL SCHEDULE", fontsize=13)
for c_, (x_, blocks_) in enumerate([(700, [("P-1", ["MANUFACTURER: SHERWIN WILLIAMS", "COLOR: WORLDLY GRAY"]), ("P-4 (GYP BD CEILINGS)", ["MANUFACTURER: SHERWIN WILLIAMS", "COLOR: PURE WHITE"]), ("SC-1", ["MANUFACTURER: SHERWIN WILLIAMS", "PRODUCT: EPOXY"])]),
                                    (900, [("MMA-1", ["PRODUCT: FLAKE BLEND", "MANUFACTURER: BASF"]), ("CPT-1", ["PRODUCT: EMBOSSED PLANK", "COLOR: ENGRAVE"]), ("CG - 1", ["PRODUCT: CORNER GUARD", "COLOR: RIVER ROCK"])])]):
    for b_, (code_, said_) in enumerate(blocks_):
        pg.insert_text((x_, 90 + 60 * b_), code_, fontsize=8)
        for l_, t_ in enumerate(said_):
            pg.insert_text((x_, 101 + 60 * b_ + 11 * l_), t_, fontsize=8)
pg.draw_rect(pymupdf.Rect(60, 300, 330, 330), width=.6)
pg.draw_rect(pymupdf.Rect(60, 330, 330, 460), width=.6)
pg.insert_text((64, 320), "ROOM FINISH LEGEND", fontsize=13)
for i_, (c_, d_) in enumerate([("ACT", "ACOUSTICAL CEILING TILE"), ("CPT", "MODULAR CARPET TILE"), ("CT", "CERAMIC TILE"), ("GYP BD", "GYPSUM BOARD"), ("LVT", "LUXURY VINYL TILE"), ("RB", "RESILIENT BASE")]):
    pg.insert_text((66, 346 + 14 * i_), c_, fontsize=8)
    pg.insert_text((130, 346 + 14 * i_), d_, fontsize=8)
for i_, c_ in enumerate(["SYSTEM", "SYSTEM", "ACCESS", "PANEL", "TRACK"]):
    pg.draw_rect(pymupdf.Rect(420, 330 + 26 * i_, 500, 356 + 26 * i_), width=.6)
    pg.draw_rect(pymupdf.Rect(500, 330 + 26 * i_, 640, 356 + 26 * i_), width=.6)
    pg.insert_text((424, 346 + 26 * i_), c_, fontsize=8)
    pg.insert_text((504, 346 + 26 * i_), "LIGHT FIXTURE 2X4", fontsize=8)
got194 = {t["title"]: t for t in tables(pg)}
op = got194.get("OPENING SCHEDULE")
check("the first row under the headings is a row, not a second row of headings", op is not None and [c["name"] for c in op["columns"]][:3] == ["FROM ROOM NAME", "TO ROOM NAME", "NUMBER"]
      and [r["cells"][2] for r in op["rows"] if "cells" in r] == ["BR-128", "BR-127", "BR-125", "BR-120A"], op)
m94 = schedules.meaning(op) if op else None
check("and the opening's number is its mark, not the room it leads from", m94 is not None and [e["mark"] for e in m94["entries"]] == ["BR-128", "BR-127", "BR-125", "BR-120A"], m94)
ms = got194.get("MATERIAL SCHEDULE")
check("a finish list set out as blocks gives one row a code", ms is not None and sorted(r["cells"][0] for r in ms["rows"] if "cells" in r) == ["CG-1", "CPT-1", "MMA-1", "P-1", "P-4", "SC-1"]
      and "WORLDLY GRAY" in next(r["cells"][1] for r in ms["rows"] if r["cells"][0] == "P-1"), ms)
lg = got194.get("ROOM FINISH LEGEND")
check("a legend in a box takes GYP BD and nothing from the box beside it", lg is not None and [r["cells"][0] for r in lg["rows"] if "cells" in r] == ["ACT", "CPT", "CT", "GYP BD", "LVT", "RB"], lg)
pg = doc194.new_page(width=1500, height=900)
table(pg, 60, 60, "SHEET INDEX - GENERAL, ARCHITECTURAL AND EQUIPMENT", [50, 60, 260, 30], ["PAGE NO.", "SHEET NO.", "SHEET TITLE", "ISSUE"],
      [["1", "GI000", "COVER SHEET", "X"], ["2", "GI001", "SHEET INDEX", "X"], ["24", "AE602", "DOOR & FRAME TYPES, SCHEDULE & DETAILS", "X"], ["27", "AF600", "MATERIAL AND ROOM FINISH SCHEDULE", "X"], ["28", "QH100", "EQUIPMENT PLAN", "X"]])
got = tables(pg)
check("a sheet index that names schedule sheets is not read as schedules", got == [], [t["title"] for t in got])
check("nor named as missed", seen_by(pg, []) == [], seen_by(pg, []))

# section 199: a schedule lettered with lines on a sheet whose title block is text, ends of notes, scraps read out of photographs, rooms with no finishes
import engine
doc199 = pymupdf.open()
pg = doc199.new_page(width=1500, height=900)
pg.insert_text((1250, 800), "DOOR SCHEDULE", fontsize=14)
pg.insert_text((1250, 820), "AND DETAILS", fontsize=14)
pg.insert_text((1250, 850), "SCALE: 1/4\" = 1'-0\"", fontsize=8)
for i_ in range(3100):
    pg.draw_line((60 + i_ % 100 * 5, 60 + i_ // 100 * 6), (63 + i_ % 100 * 5, 64 + i_ // 100 * 6), width=.3)
check("a sheet that names a schedule in its title block and is otherwise lettered with lines is read from the picture", engine.lettered_tables(pg, pg.get_text()) and not engine.drawn_lettering(pg, pg.get_text()))
pg = doc199.new_page(width=1500, height=900)
pg.insert_text((100, 100), "HOLLOW METAL DOOR", fontsize=9)
pg.insert_text((100, 111), "AND FRAME - REF", fontsize=9)
pg.insert_text((100, 122), "DOOR SCHEDULE", fontsize=9)
pg.insert_text((100, 300), "Oo DOOR 17a) SCHEDULE rO rm", fontsize=9)
pg.insert_text((100, 400), "SCHEDULE 40 BLACK STEEL WITH MALLEABLE", fontsize=9)
pg.insert_text((100, 500), "FIXTURE SCHEDULES TO REPLACE THE EXISTING FIXTURE(S). LOCATE", fontsize=9)
pg.insert_text((100, 600), "UNIT #15707, APO AP 96258-8707", fontsize=9)
check("the end of a note, scraps read out of a photograph, a pipe by its schedule number and a sentence are not named as missed tables", seen_by(pg, []) == [], seen_by(pg, []))
pg = doc199.new_page(width=1500, height=900)
pg.insert_text((60, 60), "FINISH KEY LEGEND", fontsize=13)
for i_, (c_, d_) in enumerate([("CMU", "CONCRETE MASONRY UNIT"), ("EP", "EPOXY"), ("OTS", "OPEN TO STRUCTURE"), ("PT", "PAINT"), ("RWB", "RESILIENT WALL BASE"), ("SC", "SEALED CONCRETE")]):
    pg.insert_text((62, 80 + 12 * i_), c_, fontsize=8)
    pg.insert_text((130, 80 + 12 * i_), d_, fontsize=8)
pg.insert_text((62, 420), "OF", fontsize=8)
pg.insert_text((130, 420), "2250 VIRGINIA", fontsize=8)
lg = next((t for t in tables(pg) if t["title"] == "FINISH KEY LEGEND"), None)
check("a word far under a list of codes is not its last code", lg is not None and [r["cells"][0] for r in lg["rows"] if "cells" in r] == ["CMU", "EP", "OTS", "PT", "RWB", "SC"], lg)
bare = pymupdf.open().new_page(width=1400, height=700)
table(bare, 60, 60, "ROOM FINISH SCHEDULE", [60, 160, 70, 70, 70, 70, 70], ["ROOM", "NAME", "FLOOR", "BASE", "WALLS", "CEILING", "REMARKS"],
      [[f"10{i}", "PORCH", "-", "-", "-", "-", "-"] if i in (2, 5) else [f"10{i}", "OFFICE", "CPT-1", "RB-1", "PT-1", "ACT-1", "-"] for i in range(1, 8)])
got = [m for m in tidy(bare) if m]
check("rooms with a dash in every box are left out of the reading without a warning that rows are missing",
      got and [e["mark"] for e in got[0]["entries"]] == ["101", "103", "104", "106", "107"] and seen_by(bare, got) == [], (got and [e["mark"] for e in got[0]["entries"]], seen_by(bare, got)))

# sizes: the opening beside its panels, millimeters, a rough opening beside a door size left to a note
def sizes(widths, heads, rows):
    pg = pymupdf.open().new_page(width=1500, height=700)
    table(pg, 60, 60, "DOOR SCHEDULE", widths, heads, rows)
    m = next(x for x in tidy(pg) if x)
    return [(e["mark"], e["w"] and round(e["w"]), e["h"] and round(e["h"]), e["leaves"], [f for f in e["flags"] if "size" in f]) for e in m["entries"]], m
got, m = sizes([60, 110, 80, 80, 100, 100, 80, 90], ["NO.", "ROOM NAME", "WIDTH", "HEIGHT", "PANEL 1 WIDTH", "PANEL 2 WIDTH", "TYPE", "MATERIAL"],
               [["101", "OFFICE", "3' - 0\"", "7' - 0\"", "3' - 0\"", "0' - 0\"", "F", "HM"], ["102", "PUMPS", "6' - 0\"", "7' - 0\"", "3' - 0\"", "3' - 0\"", "F", "HM"], ["103", "SHOP", "3' - 0\"", "7' - 0\"", "3' - 0\"", "-", "F", "HM"]])
check("a door's width is read beside the widths of its panels, and a second panel makes it a pair", got == [("101", 36, 84, 1, []), ("102", 36, 84, 2, []), ("103", 36, 84, 1, [])], got)
got, m = sizes([60, 110, 80, 80, 110, 80], ["NO.", "ROOM NAME", "WIDTH", "HEIGHT", "DOOR LEAF WIDTHS", "TYPE"],
               [["101", "OFFICE", "3'-0\"", "7'-0\"", "3'-0\"", "F"], ["102", "PUMPS", "6'-0\"", "7'-0\"", "3'-0\" / 3'-0\"", "F"], ["103", "SHOP", "3'-0\"", "7'-0\"", "3'-0\"", "F"]])
check("two leaf widths in one box make a pair", [g[:4] for g in got] == [("101", 36, 84, 1), ("102", 36, 84, 2), ("103", 36, 84, 1)], got)
check("a size that lost its foot marks is read", schedules.size('2-6" x 6-8"')[1:3] == (30, 80) and schedules.length('1-3/4"') == 1.75, schedules.size('2-6" x 6-8"'))
got, m = sizes([60, 110, 80, 80, 80, 90], ["NO.", "ROOM NAME", "WIDTH", "HEIGHT", "TYPE", "MATERIAL"],
               [["101", "OFFICE", "900", "2 100", "F", "HM"], ["102", "SHOP", "1 200", "2 100", "F", "HM"], ["103", "BAY", "3 600", "3 000", "OH", "STEEL"], ["104", "STORE", "914", "2134", "F", "HM"]])
check("widths and heights in millimeters are turned into feet and inches", got == [("101", 35, 83, 1, []), ("102", 47, 83, 1, []), ("103", 142, 118, 1, []), ("104", 36, 84, 1, [])], got)
got, m = sizes([60, 110, 80, 80, 80, 90], ["NO.", "ROOM NAME", "WIDTH", "HEIGHT", "TYPE", "MATERIAL"], [["101", "OFFICE", "36", "84", "F", "HM"], ["102", "SHOP", "36", "84", "F", "HM"], ["103", "BAY", "42", "96", "F", "HM"]])
check("widths and heights in plain inches are not taken for millimeters", [g[1:3] for g in got] == [(36, 84), (36, 84), (42, 96)], got)
got, m = sizes([60, 110, 110, 110, 80, 80, 90], ["NO.", "ROOM NAME", "ROUGH OPENING WIDTH", "ROUGH OPENING HEIGHT", "WIDTH", "HEIGHT", "MATERIAL"], [["101", "BAY 1", "4400", "5000", "1)", "1)", "STEEL"], ["102", "BAY 2", "5600", "5600", "1)", "1)", "STEEL"]])
check("a door sized only by its rough opening says so", [g[1:3] for g in got] == [(173, 197), (220, 220)], got)
check("and the note stands on the row", all(any("rough opening" in f for f in g[4]) for g in got), got)
got, m = sizes([60, 110, 80, 80, 80, 90], ["NO.", "ROOM NAME", "WIDTH", "HEIGHT", "TYPE", "MATERIAL"], [["101", "OFFICE", "W-3", "H-7", "F", "HM"], ["102", "SHOP", "W-3", "H-7", "F", "HM"], ["103", "BAY", "W-4", "H-8", "F", "HM"]])
check("a table whose sizes could not be understood is named", any("could not be understood" in d for d in __import__("scheddoubt").table(m)), m)

# section 224: finish lists set out as cards and as pairs of boxes, walls joined in one box, widths per leaf, keys to hatching and lists of sheets
def rows_of(got, name):
    return {r["cells"][0]: r["cells"][-1] for t in got if t["title"] == name for r in t["rows"] if "cells" in r}
pg = pymupdf.open().new_page(width=1500, height=900)
pg.draw_rect(pymupdf.Rect(40, 40, 900, 70), width=.8)
pg.insert_text((410, 60), "FINISH LEGEND", fontsize=13)
for i_, (c_, n_, v_) in enumerate([("CPT-1", "CARPET", ["LARKSPUR MILLS", "OAT"]), ("CPT-2", "CARPET", ["LARKSPUR MILLS", "FERN"]), ("WT-1", "WALL TILE", ["BRIAR TILE", "WHITE"]), ("RB-1", "RUBBER BASE", ["DOVER BASE", "SLATE"]), ("PL-1", "LAMINATE", ["HOLLIS", "ELM"])]):
    y_ = 100 + 60 * i_
    pg.insert_text((60, y_), c_, fontsize=8)
    pg.insert_text((60, y_ + 10), n_, fontsize=8)
    for k_, (a_, b_) in enumerate(zip(("MANUFACTURER:", "COLOR:"), v_)):
        pg.insert_text((180, y_ + 10 * k_), a_, fontsize=8)
        pg.insert_text((290, y_ + 10 * k_), b_, fontsize=8)
got = rows_of(tables(pg), "FINISH LEGEND")
check("a finish legend set out as cards gives every code its name, maker and color", sorted(got) == ["CPT-1", "CPT-2", "PL-1", "RB-1", "WT-1"] and all(w in got["RB-1"] for w in ("RUBBER BASE", "DOVER BASE", "SLATE")) and "OAT" not in got["CPT-2"], got)

pg = pymupdf.open().new_page(width=1500, height=900)
pg.draw_rect(pymupdf.Rect(40, 40, 1000, 70), width=.8)
pg.insert_text((420, 60), "INTERIOR FINISH LEGEND", fontsize=13)
for i_, c_ in enumerate(["ACT-1", "CPT-1", "CPT-2", "PT-1", "PT-2", "PT-3", "RB-1", "WS-1"]):
    x_, y_ = 40 + 240 * (i_ // 3), 90 + 60 * (i_ % 3)
    pg.draw_rect(pymupdf.Rect(x_, y_, x_ + 40, y_ + 60), width=.6)
    pg.draw_rect(pymupdf.Rect(x_ + 40, y_, x_ + 240, y_ + 60), width=.6)
    pg.insert_text((x_ + 5, y_ + 33), c_, fontsize=8)
    pg.draw_rect(pymupdf.Rect(x_ + 4, y_ + 24, x_ + 36, y_ + 36), color=(1, 1, 1), fill=(1, 1, 1), width=.2, overlay=False)
    for k_, t_ in enumerate([f"DESCRIPTION: SURFACE NUMBER {i_}", "MANUF: OR APPROVED EQUAL", "COLOR: TBD", "FINISH: FLAT"]):
        pg.insert_text((x_ + 46, y_ + 13 + 12 * k_), t_, fontsize=8)
got = rows_of(tables(pg), "INTERIOR FINISH LEGEND")
check("a finish legend drawn as pairs of boxes is read across all of its columns", len(got) == 8 and all(f"NUMBER {i_}" in got.get(c_, "") for i_, c_ in enumerate(["ACT-1", "CPT-1", "CPT-2", "PT-1", "PT-2", "PT-3", "RB-1", "WS-1"])), got)

pg = pymupdf.open().new_page(width=1500, height=900)
pg.insert_text((60, 60), "FLOOR FINISH LEGEND", fontsize=13)
for i_, c_ in enumerate(["LVT-1", "LVT-2", "LVT-3", "PT-1", "C-1"]):
    pg.draw_rect(pymupdf.Rect(60, 80 + 26 * i_, 120, 96 + 26 * i_), width=.6)
    pg.insert_text((130, 91 + 26 * i_), c_, fontsize=8)
    pg.insert_text((230, 91 + 13 * i_), c_, fontsize=8)
    pg.insert_text((300, 91 + 13 * i_), f"{700 + 31 * i_} SF", fontsize=8)
check("codes beside patches of hatching and areas are not read as a finish list", tables(pg) == [], [(t["title"], t["rows"]) for t in tables(pg)])

C_ = [{"name": n, "over": o} for n, o in [("NO.", []), ("ROOM NAME", []), *[(m_, ["WALLS", s_]) for s_ in ("NORTH", "EAST", "SOUTH", "WEST") for m_ in ("MATERIAL", "FINISH")]]]
K_ = ["mark", "room"] + ["wall"] * 8
check("the finish of a wall counts once a wall, not what the wall is made of", schedules._wall_boxes(["101", "OFFICE", "GWB", "PT-1", "GWB", "PT-2", "GWB", "PT-1", "CMU", "-"], K_, C_) == ["PT-1", "PT-2", "PT-1", "CMU"],
      schedules._wall_boxes(["101", "OFFICE", "GWB", "PT-1", "GWB", "PT-2", "GWB", "PT-1", "CMU", "-"], K_, C_))
check("four walls whose lines were lost are parted again", schedules._wall_boxes(["W1 W1 W2 W1"], ["wall"], [{"name": "NORTH EAST SOUTH WEST", "over": ["WALLS"]}]) == ["W1", "W1", "W2", "W1"])

pg = pymupdf.open().new_page(width=1500, height=900)
X_ = [60, 110, 230, 300, 360, 420, 480, 540, 600, 670]
pg.insert_text((300, 55), "FINISH SCHEDULE", fontsize=12)
for y_ in (64, 82, 100, 118, 136, 154, 172):
    pg.draw_line((60, y_), (670, y_), width=.6)
for x_ in X_:
    pg.draw_line((x_, 64), (x_, 100), width=.6)
    if x_ not in (420, 480, 540):
        pg.draw_line((x_, 100), (x_, 172), width=.6)
for x_, h_ in zip(X_, ["NO.", "ROOM NAME", "FLOOR", "BASE", "NORTH", "EAST", "SOUTH", "WEST", "CEILING"]):
    pg.insert_text((x_ + 4, 94), h_, fontsize=8)
for i_ in range(4):
    for x_, h_ in zip([*X_[:4], 400, X_[8]], [f"10{i_}", "OFFICE", "CPT-1", "RB-1", "PAINTED GYPSUM WALL BOARD ALL ROUND", "ACT-1"]):
        pg.insert_text((x_ + 4, 113 + 18 * i_), h_, fontsize=8)
m = next((x for x in tidy(pg) if x), None)
check("one box over all four walls is the finish of each of them", m is not None and all(len(e["walls"]) == 4 and set(e["walls"]) == {"PAINTED GYPSUM WALL BOARD ALL ROUND"} for e in m["entries"]), m and [e["walls"] for e in m["entries"]])

got, m = sizes([60, 110, 80, 80, 80, 90], ["NO.", "ROOM NAME", "WIDTH", "HEIGHT", "TYPE", "MATERIAL"],
               [["101", "OFFICE", "3'-0\"", "7'-0\"", "F", "HM"], ["102", "SHOP", "3'-0\" / 3'-0\"", "7'-0\"", "F", "HM"], ["103", "BAY", "6'-0\"", "7'-0\"", "ROLL UP", "STEEL"], ["104", "STORE", "6'-0\"", "7'-0\"", "F", "HM"], ["105", "MECH", "3'-0 1/2\"", "7'-0\"", "F", "HM"]])
check("two widths in the width box, and a swinging door six feet wide, are pairs; a rolling door is not", [g[:4] for g in got] == [("101", 36, 84, 1), ("102", 36, 84, 2), ("103", 72, 84, 1), ("104", 36, 84, 2), ("105", 36, 84, 1)], got)
check("and a pair told by its width alone says so", any("read as a pair" in f for f in m["entries"][3]["flags"]) and not m["entries"][1]["flags"], [e["flags"] for e in m["entries"]])
D_ = {"kind": "door", "title": "DOOR SCHEDULE", "bbox": [0, 0, 9, 9], "ruled": True, "columns": [{"name": n, "over": o} for n, o in [("NUMBER", ["ROOM"]), ("NAME", ["ROOM"]), ("DOOR NO.", []), ("W1", ["WIDTH"]), ("W2", ["WIDTH"]), ("TOTAL WIDTH", ["WIDTH"]), ("HEAD HEIGHT", []), ("PANEL COUNT", []), ("FIRE RATING", []), ("STC RATING", [])]],
      "rows": [{"y0": 1, "y1": 2, "cells": c, "spill": [], "guessed": False} for c in (["128", "NURSE", "128A", "3' - 0\"", "", "", "7' - 0\"", "1", "45 MIN", "50"], ["130", "GROUP", "130", "2' - 6\"", "2' - 6\"", "5' - 0\"", "7' - 0\"", "2", "", "45"])]}
m = schedules.meaning(D_)
check("a door has its own number, not its room's, the widths of its leaves, the height of its head, and no sound rating for a fire rating",
      [(e["mark"], e["w"], e["h"], e["leaves"], e["rating"]) for e in m["entries"]] == [("128A", 36, 84, 1, "45 MIN"), ("130", 30, 84, 2, "")], [(e["mark"], e["w"], e["h"], e["leaves"], e["rating"]) for e in m["entries"]])

pg = pymupdf.open().new_page(width=1500, height=900)
table(pg, 60, 60, "Room Schedule", [60, 160, 90, 90, 90, 90, 90, 90], ["Number", "Name", "Floor Finish", "Base Finish", "N WALL FINISH", "E WALL FINISH", "S WALL FINISH", "Ceiling Finish"], [[f"10{i}", "OFFICE", "SEALED", "RUBBER", "FRP", "FRP", "FRP", "GYP"] for i in range(1, 6)])
m = next((x for x in tidy(pg) if x), None)
check("a room schedule that gives finishes is a finish schedule", m is not None and m["kind"] == "finish" and len(m["entries"]) == 5, m)
pg = pymupdf.open().new_page(width=1500, height=900)
table(pg, 60, 60, "INTERIOR MATERIAL KEY", [60, 160, 160, 200], ["KEY", "MATERIAL CATEGORY", "MANUFACTURER", "STYLE / COLOR"], [["ACT-1", "CEILING", "HOLLIS", "WHITE"], ["CPT-1", "CARPET", "LARKSPUR", "OAT"], ["PT-1", "PAINT", "DOVER", "GRAY"], ["RB-1", "BASE", "DOVER", "SLATE"]])
check("an interior material key is a finish list", schedtable.may_have("INTERIOR MATERIAL KEY") and len(rows_of(tables(pg), "INTERIOR MATERIAL KEY")) == 4, tables(pg))
check("and is named when it was not read", [u["title"] for u in seen_by(pg, [])] == ["INTERIOR MATERIAL KEY"], seen_by(pg, []))
pg = pymupdf.open().new_page(width=1500, height=900)
table(pg, 60, 60, "WALL FINISH TYPES", [60, 120, 160, 120, 90], ["TYPE", "STUD WIDTH", "GYP. BD. EACH SIDE", "INSULATION", "STC RATING"], [["A1", "3 5/8\"", "5/8\" TYPE X", "BATT", "45"], ["A2", "6\"", "5/8\" TYPE X", "BATT", "50"], ["B1", "2 1/2\"", "5/8\"", "NONE", "35"]])
check("wall types are not read as finishes", tables(pg) == [], [t["title"] for t in tables(pg)])
S_ = [f"{p_}{n_}" for p_ in ("FP", "PL", "MD", "EL", "A", "M") for n_ in (101, 102, 103)]
check("sheet numbers of many trades are a list of sheets, door numbers are not", schedtable.sheetlist(S_) and schedtable.sheetlist(["Q-102A"], ["- DRAWING INDEX -/SHEET NUMBER"]) and not schedtable.sheetlist([f"{p_}{n_}" for p_ in "ABC" for n_ in range(101, 107)]))
pg = pymupdf.open().new_page(width=1500, height=900)
for y_, t_ in ((100, "GLAZING LOCATIONS. REFER TO"), (111, "DOOR AND FRAME SCHEDULE"), (150, "HOLLOW METAL FRAME"), (161, "FRAME WIDTH"), (300, "DOOR AND FINISH SCHEDULES")):
    pg.insert_text((100, y_), t_, fontsize=9)
for i_, t_ in enumerate(["DOOR SCHEDULE", "DOOR DETAILS", "FINISH SCHEDULE"]):
    pg.insert_text((104, 318 + 18 * i_), f"A-90{i_ + 1}", fontsize=9)
    pg.insert_text((170, 318 + 18 * i_), t_, fontsize=9)
check("the end of a note and a group in the list of sheets are not named as missed tables", seen_by(pg, []) == [], seen_by(pg, []))
E_ = [{"mark": m_, "cells": [l_, m_, "4", "3'-0\"", "6'-0\""], "flags": []} for l_ in ("GROUND", "FIRST", "SECOND") for m_ in ("E1", "E2", "E3")]
T_ = {"kind": "window", "title": "WINDOW SCHEDULE", "columns": ["LEVEL", "TYPE", "COUNT", "WIDTH", "HEIGHT"], "entries": E_}
check("the same window on every floor is no doubt, on one floor it is", __import__("scheddoubt").table(T_) == [] and any("again and again" in d for d in __import__("scheddoubt").table({**T_, "entries": [{**e, "cells": ["FIRST", *e["cells"][1:]]} for e in E_]})), __import__("scheddoubt").table(T_))
C2_ = {"kind": "material", "title": "FINISH LEGEND", "columns": ["CODE", "DESCRIPTION"], "entries": [{"mark": f"P-{i}", "cells": [f"P-{i}", "MANUFACTURER:"], "flags": []} for i in range(1, 6)]}
check("a list whose codes are not explained is doubted", any("stand for" in d for d in __import__("scheddoubt").table(C2_)))

# ---- section 235: what further unseen plan sets showed
def T235(kind, title, cols, rows, **more):
    return schedules.meaning({"kind": kind, "title": title, "bbox": [0, 0, 9, 9], "ruled": True, "columns": [{"name": c[-1], "over": list(c[:-1])} if isinstance(c, tuple) else {"name": c, "over": []} for c in cols],
                              "rows": [{"y0": i, "y1": i + 1, "cells": list(r), "spill": [], "guessed": False} for i, r in enumerate(rows, 1)], **more})


C_ = [{"name": n, "over": o} for n, o in [("NO.", []), ("ROOM", []), *[(m_, [f"WALL {s_}"]) for s_ in "AB" for m_ in ("MATERIAL", "FINISH")]]]
check("WALL A and WALL B, each with a material and a finish, count once a wall", schedules._wall_boxes(["101", "OFFICE", "GWB", "PT-1", "CMU", "PT-2"], ["mark", "room"] + ["wall"] * 4, C_) == ["PT-1", "PT-2"],
      schedules._wall_boxes(["101", "OFFICE", "GWB", "PT-1", "CMU", "PT-2"], ["mark", "room"] + ["wall"] * 4, C_))
m = T235("door", "DOOR SCHEDULE", ["NO.", "ROOM", "WIDTH", "HEIGHT", "TYPE", "MATERIAL"], [["1", "HALL", "7'-3\"", "9'-2\"", "F", "HM"], ["2", "SHOP", "7'-3\"", "9'-2\"", "ROLL UP", "STEEL"], ["3", "DEN", "3'-0\"", "7'-0\"", "F", "HM"]])
check("a swinging door of any width no leaf has is a pair, a rolling one is not", [(e["leaves"], e["w"]) for e in m["entries"]] == [(2, 43.5), (1, 87), (1, 36)], [(e["leaves"], e["w"]) for e in m["entries"]])
m = T235("door", "DOOR SCHEDULE", ["NO.", "ROOM", "WIDTH", "HEIGHT", "TYPE", "MATERIAL"], [["1", "HALL", "2000", "2100", "F", "HM"], ["2", "SHOP", "900", "2100", "F", "HM"]])
check("and so is one given in millimeters", [e["leaves"] for e in m["entries"]] == [2, 1] and m["entries"][0]["flags"], [(e["leaves"], e["w"], e["flags"]) for e in m["entries"]])
m = T235("finish", "FINISH SCHEDULE", ["ROOM NUMBER & NAME", "FLOOR", "BASE", "WALLS", "CEILING", "REMARKS"], [["104 STUDENT TOILET", "CT-1", "CT-2", "PT-1", "ACT-1", ""], ["105 STORE", "CT-1", "CT-2", "PT-1", "ACT-1", "EXISTING TO REMAIN"]])
check("room number and name in one box are parted", [(e["mark"], e["room"]) for e in m["entries"]] == [("104", "STUDENT TOILET"), ("105", "STORE")], [(e["mark"], e["room"]) for e in m["entries"]])
E_ = [{"mark": k, "room": "OFFICE"} for k in ("lO1", "102", "2I1", "104", "106", "A")]
schedules._tidy_rooms(E_)
check("room numbers read from a picture with letters among the figures", [e["mark"] for e in E_] == ["101", "102", "211", "104", "106", "A"], [e["mark"] for e in E_])
pg = pymupdf.open().new_page(width=1500, height=900)
table(pg, 60, 60, "EXTERIOR FINISH SCHEDULE", [130, 160, 160, 120], ["SURFACES", "MATERIAL", "FINISH", "COLOR"], [["FASCIA", "STEEL", "ENAMEL", "BROWN"], ["SOFFIT", "PLYWOOD", "STAIN", "OAT"], ["DOWNSPOUTS", "STEEL", "ENAMEL", "BROWN"], ["WALLS", "BLOCK", "ELASTOMERIC", "SAND"]])
m = next((x for x in tidy(pg) if x), None)
check("an exterior finish list by surface is read, and raises no doubt over codes", m is not None and len(m["entries"]) == 4 and not any("finish code" in d for d in __import__("scheddoubt").table(m)), m)
MK_ = lambda *n: schedtable._mark([(0, 0, 0, 0, x, []) for x in n])
check("the building or the floor beside a room or door number is not the mark", (MK_("BLDG. #", "DOOR #", "TYPE"), MK_("BUILDING", "ROOM NUMBER", "FLOOR"), MK_("FLOOR", "DOOR NO.", "SIZE"), MK_("DOOR #", "TYPE")) == (1, 1, 1, 0),
      (MK_("BLDG. #", "DOOR #", "TYPE"), MK_("BUILDING", "ROOM NUMBER", "FLOOR"), MK_("FLOOR", "DOOR NO.", "SIZE"), MK_("DOOR #", "TYPE")))
m = T235("door", "DOOR SCHEDULE", ["BLDG. #", "DOOR #", ("DOOR DESCRIPTION", "TYPE"), ("DOOR DESCRIPTION", "SIZE", "#"), ("DOOR DESCRIPTION", "SIZE", "W"), ("DOOR DESCRIPTION", "SIZE", "H"), "REMARKS"],
         [["7", "10A", "N", "2", "3'-6\"", "7'-0\"", ""], ["7", "10B", "F", "1", "3'-0\"", "7'-0\"", ""], ["7", "11", "P", "2", "5'-0\"", "7'-0\"", ""], ["7", "12", "", "1", "", "", "9' x 10' Garage door"]])
got = [(e["mark"], e["leaves"], e["w"], e["h"]) for e in m["entries"]]
check("a # under SIZE counts the leaves, and a size among the remarks fills empty boxes", got == [("10A", 2, 42, 84), ("10B", 1, 36, 84), ("11", 2, 30, 84), ("12", 1, 108, 120)] and "remarks" in " ".join(m["entries"][3]["flags"]), got)
E_ = [{"mark": "7", "cells": ["7", "3'-0\"", "7'-0\""], "flags": []} for _ in range(6)]
check("one mark on every door is doubted", any("again and again" in d for d in __import__("scheddoubt").table({"kind": "door", "title": "DOOR SCHEDULE", "columns": ["BLDG.", "WIDTH", "HEIGHT"], "entries": E_})))
W_ = ["TAG", "DESCRIPTION", ("PROVIDED BY", "OWNER"), ("PROVIDED BY", "CONTRACTOR"), ("INSTALLED BY", "OWNER"), ("INSTALLED BY", "CONTRACTOR")]
m = T235("equipment", "EQUIPMENT SCHEDULE", W_, [["1", "GLOVE BOX", "", "X", "", "X"], ["2", "ICE MAKER", "X", "", "", "X"], ["3", "DESK LAMP", "X", "", "X", ""]])
got = [(e["mark"], e["status"], bool(e.get("others"))) for e in m["entries"]]
check("what the owner furnishes is labor only, and what the owner also sets is left out", got == [("1", "new", False), ("2", "new", True), ("3", "existing", True)], got)
pg = pymupdf.open().new_page(width=1500, height=900)
X_ = [60, 100, 300, 330, 360, 390, 420]
for x0_, tags_ in ((0, (1, 2, 3, 4)), (400, (5, 6, 7, 8))):
    pg.insert_text((x0_ + 180, 55), "EQUIPMENT SCHEDULE", fontsize=11)
    for y_ in (62, 90, 150, *range(168, 241, 18)):
        pg.draw_line((x0_ + (300 if y_ == 90 else 60), y_), (x0_ + 420, y_), width=.6)
    for x_ in X_:
        pg.draw_line((x0_ + x_, 90 if x_ in (330, 390) else 62), (x0_ + x_, 240), width=.6)
    pg.insert_text((x0_ + 64, 146), "Tag", fontsize=8)
    pg.insert_text((x0_ + 150, 146), "Description", fontsize=8)
    for x_, t_ in ((304, "Provided"), (364, "Installed")):
        pg.insert_text((x0_ + x_, 74), t_, fontsize=8)
        pg.insert_text((x0_ + x_ + 12, 85), "By", fontsize=8)
    for x_, t_ in ((318, "Owner"), (348, "Contractor"), (378, "Owner"), (408, "Contractor")):
        pg.insert_text((x0_ + x_, 146), t_, fontsize=8, rotate=90)
    for i_, t_ in enumerate(tags_):
        pg.insert_text((x0_ + 70, 163 + 18 * i_), str(t_), fontsize=8)
        pg.insert_text((x0_ + 104, 163 + 18 * i_), "Cart, supply, on wheels", fontsize=8)
        pg.insert_text((x0_ + (312 if i_ % 2 else 342), 163 + 18 * i_), "X", fontsize=8)
        pg.insert_text((x0_ + 402, 163 + 18 * i_), "X", fontsize=8)
got = [[e["mark"] for e in x["entries"]] for x in tidy(pg) if x]
check("two halves of an equipment list side by side keep their marks", sorted(k for g in got for k in g) == list("12345678"), got)
m = schedules._parted({"kind": "finish", "title": "FINISH SCHEDULE", "bbox": [0, 0, 9, 90], "ruled": True, "columns": [{"name": n, "over": []} for n in ("ROOM NAME", "LEVEL", "WALLS", "FLOOR", "CEILING")],
                       "rows": [{"y0": 10 * i, "y1": 10 * i + 10, "cells": c, "spill": [], "guessed": False} for i, c in enumerate([["Loft", "1", "PT", "WD", "GWB"], ["Shop", "1", "PT", "CONC", "GWB"], ["Hall", "1", "PT", "WD", "GWB"], ["FINISHES", "LOCATION", "MATERIAL", "COLOR", ""],
                                                                                                                                        ["Pantry", "counter", "stone", "gray", ""], ["Pantry", "shelf", "oak", "clear", ""]])]})
check("a second row of headings starts a table of its own", [len(x["rows"]) for x in m] == [3, 2] and [c["name"] for c in m[1]["columns"]] == ["FINISHES", "LOCATION", "MATERIAL", "COLOR"], m)
check("sizes with a lost foot mark, or given for each sash", (schedules.size('6-9 1/2"')[1], schedules.size('2-5" (each)')[1], schedules.size('5-14"')[1]) == (81.5, 29, None), (schedules.size('6-9 1/2"'), schedules.size('2-5" (each)'), schedules.size('5-14"')))
m = T235("door", "DOOR SCHEDULE", ["DOOR ID", "TYPE", ("FRAME SIZE", "WIDTH"), ("FRAME SIZE", "HEIGHT"), "NOTES"], [["E1", "SLIDING PATIO", "5-11 1/4\"", "6-9 1/2\"", ""], ["E2", "INSWING PATIO", "3'-0\"", "6'-9 1/2\"", ""]], picture=True)
check("the size of the frame stands in where no other is given", [(e["w"], e["h"], e["leaves"]) for e in m["entries"]] == [(71.25, 81.5, 1), (36, 81.5, 1)], [(e["w"], e["h"], e["leaves"]) for e in m["entries"]])
m = T235("window", "WINDOW SCHEDULE", ["WINDOW TYPE", "TYPE", "wont EGHT/", "wont EGHT/", "NOTES"], [["1", "Fixed", "2-5\"", "2-1\"", ""], ["2", "Awning, 2-Wide", "2'-5\" (each)", "2'-1\" (each)", ""]], picture=True)
check("two columns of lengths under headings no one can read are a width and a height, with a note", [(e["w"], e["h"]) for e in m["entries"]] == [(29, 25), (29, 25)] and all("could not be read" in e["flags"][0] or "each sash" in e["flags"][0] for e in m["entries"]), [(e["w"], e["h"], e["flags"]) for e in m["entries"]])
pg = pymupdf.open().new_page(width=1500, height=900)
pg.insert_text((100, 100), "CEILING FINISH LEGEND", fontsize=12)
for y_, a_, b_ in ((130, "C1", "2x4 LAY-IN CEILING TILE"), (160, "C2", "OPEN TO STRUCTURE")):
    pg.insert_text((106, y_), a_, fontsize=8)
    pg.insert_text((160, y_), b_, fontsize=7)
pg.insert_text((100, 200), "GENERAL NOTES:", fontsize=9)
for i_ in range(3):
    pg.insert_text((100, 220 + 14 * i_), f"{i_ + 1}.", fontsize=7)
    pg.insert_text((117, 220 + 14 * i_), "CONTRACTOR" if i_ else "THE BUILDER", fontsize=7)
got = [r["cells"] for t in tables(pg) for r in t["rows"] if r.get("cells")]
check("a short legend keeps its descriptions with numbered notes further down", ["C1", "2x4 LAY-IN CEILING TILE"] in got and ["C2", "OPEN TO STRUCTURE"] in got, got)
check("a table pasted under its name is named when nothing came of it", [u["title"] for u in (lambda p_: (p_.insert_text((100, 100), "PLUMBING FIXTURE SCHEDULE", fontsize=11), __import__("scheddoubt").unread(p_.get_text("words"), p_.get_drawings(), 1500, 900, [], [(100, 104, 600, 200)]))[1])(pymupdf.open().new_page(width=1500, height=900))] == ["PLUMBING FIXTURE SCHEDULE"])

# ---- section 254: material lists, charts with dots, halves of a picture, doors that stay
def T254(kind, title, box, words_, lines_=()):
    pg_ = pymupdf.open().new_page(width=1500, height=900)
    pg_.insert_text((box[0], box[1]), title, fontsize=11)
    for x_, y_, t_, *f_ in words_:
        pg_.insert_text((x_, y_), t_, fontsize=f_[0] if f_ else 8, rotate=f_[1] if len(f_) > 1 else 0)
    for a_ in lines_:
        pg_.draw_line(a_[:2], a_[2:], width=.6)
    return pg_


m = T235("door", "DOOR SCHEDULE", ["DOOR NUMBER", ("DOOR", "TYP E"), ("DOOR", "MAT"), ("FRAME", "TYPE"), ("FRAME", "MAT"), "GLAZING TYPE", ("SIZE", "WIDTH"), ("SIZE", "HEIGHT")], [["1", "SP", "WD", "PH", "HM", "G-2", "30\"", "80\""], ["2", "", "ALUM", "PH", "HM", "G-1", "36\"", "80\""]])
check("a heading broken over two lines, MAT for material, and the glass kept out of the type of the door", [(e["type"], e["material"], e["w"]) for e in m["entries"]] == [("SP", "WD", 30), ("", "ALUM", 36)], [(e["type"], e["material"], e["w"]) for e in m["entries"]])
m = T235("door", "DOOR SCHEDULE", ["NO.", "WIDTH", "HEIGHT", "NOTES"], [["1", "3'-0\"", "7'-0\"", "EXISTING DOOR & FRAME TO REMAIN"], ["2", "3'-0\"", "7'-0\"", "EXISTING FRAME TO REMAIN"], ["3", "3'-0\"", "7'-0\"", "NEW DOOR; EXISTING DOOR FRAME TO REMAIN"], ["4", "3'-0\"", "7'-0\"", ""]])
check("a door whose note says it stays is not new, one set in a frame that stays is", [e["status"] for e in m["entries"]] == ["existing", "new", "new", "new"], [e["status"] for e in m["entries"]])
m = T235("window", "WINDOW SCHEDULE", ["TYPE", "R.O. WIDTH", "R.O. HEIGHT"], [["A", "36\"", "51\""]])
check("a window given by its rough opening says so", any("rough opening" in f for f in m["entries"][0]["flags"]), m["entries"][0]["flags"])
m = T235("door", "DOOR SCHEDULE", ["NO.", "WIDTH", "HEIGHT"], [["1", "3-0\"", "T'-0\""], ["2", "3.0\"", "7T'-0\""], ["3", "{2'-0\"", "12'-0\""]], picture=True)
check("slips of the letter reader in a size are undone", [(e["w"], e["h"]) for e in m["entries"]] == [(36, 84), (36, 84), (144, 144)] and schedules._clear('4-41"') == '4-41"', [(e["w"], e["h"]) for e in m["entries"]])
m = T235("material", "FINISH SPECIFICATION SCHEDULE", ["Abbrev.", "Code.", "Material", "Color"], [["PT", "1", "Porcelain tile", "Sand"], ["pt", "2a", "Porcelain base", "Sand"], ["RB", "1", "Rubber base", "Clay"]])
check("the letters and the figure of a finish code in two columns are one code", [e["mark"] for e in m["entries"]] == ["PT-1", "PT-2A", "RB-1"], [e["mark"] for e in m["entries"]])

W_ = [(100, 60, "ABBREVIATION"), (240, 60, "DESCRIPTION"), (100, 80, "RB"), (240, 80, "RUBBER BASE"), (240, 90, "RB-1: COVED, 4 INCHES HIGH"), (240, 100, "COLOR: SLATE"), (100, 130, "PLUMB"), (240, 130, "PLUMBING FIXTURES"),
      (240, 140, "PLUMB-1: MOP SINK"), (240, 160, "PLUMB-2: FLOOR MOUNTED TOILET"), (100, 190, "GYP.BD."), (240, 190, "BOARD"), (240, 200, "GYP.BD-11: FIRE RATED BOARD")]
got = {r["cells"][0]: r["cells"][1] for t in tables(T254("material", "MATERIAL IDENTIFICATION", (180, 40), W_)) for r in t["rows"] if r.get("cells")}
check("a material list with the code run into its line keeps every code, its group and its second line", got == {"RB-1": "RUBBER BASE: COVED, 4 INCHES HIGH COLOR: SLATE", "PLUMB-1": "PLUMBING FIXTURES: MOP SINK", "PLUMB-2": "PLUMBING FIXTURES: FLOOR MOUNTED TOILET", "GYP.BD-11": "FIRE RATED BOARD"}, got)

L_, W_ = [(60, 30, 460, 30), (60, 50, 460, 50), (60, 30, 60, 170), (120, 50, 120, 170), (460, 30, 460, 170)], []
for i_ in range(6):
    L_.append((60, 70 + 20 * i_, 460, 70 + 20 * i_))
    W_ += [(66, 64 + 20 * i_, f"TA-0{i_ + 1}"), (122, 64 + 20 * i_, ["GRAB BAR", "SOAP DISPENSER", "MIRROR", "TOWEL PIN", "SHOWER SEAT", "NOT USED"][i_])] if i_ < 5 else [(66, 64 + 20 * i_, "TA-06"), (122, 64 + 20 * i_, "WASTE BIN")]
got = [r["cells"] for t in tables(T254("accessory", "TOILET ACCESSORIES LEGEND", (180, 44), W_, L_)) for r in t["rows"] if r.get("cells")]
check("a ruled legend of two columns without headings is read box by box", [g[0] for g in got] == [f"TA-0{i}" for i in range(1, 7)] and got[0][1] == "GRAB BAR", got)

pg = pymupdf.open().new_page(width=1500, height=900)
for x0_, name_, rows_ in ((60, "FINISH LEGEND - BASES", [("RUBBER",), ("RB-1", "RUBBER BASE, COVED"), ("TILE",), ("TB-1", "TILE BASE")]), (500, "FINISH LEGEND - WALLS", [("PAINT",), ("PT-1", "WALL PAINT"), ("PT-2", "EPOXY PAINT"), ("TILE",), ("CT-1", "WALL TILE")])):
    pg.insert_text((x0_ + 100, 63), name_, fontsize=9)
    ys_ = [50, 68, 86]
    for y_ in ys_:
        pg.draw_line((x0_, y_), (x0_ + 360, y_), width=.6)
    for x_ in (x0_, x0_ + 360):
        pg.draw_line((x_, 50), (x_, 86), width=.6)
    pg.draw_line((x0_ + 70, 68), (x0_ + 70, 86), width=.6)
    pg.insert_text((x0_ + 20, 81), "MATL", fontsize=9)
    pg.insert_text((x0_ + 180, 81), "DESCRIPTION", fontsize=9)
    y_ = 86
    for r_ in rows_:
        pg.insert_text((x0_ + (4 if len(r_) == 1 else 20), y_ + 13), r_[0], fontsize=9)
        if len(r_) > 1:
            pg.insert_text((x0_ + 74, y_ + 13), r_[1], fontsize=9)
            for x_ in (x0_, x0_ + 70, x0_ + 360):
                pg.draw_line((x_, y_), (x_, y_ + 18), width=.6)
        y_ += 18
        pg.draw_line((x0_, y_), (x0_ + 360, y_), width=.6)
got = {x["title"]: [(e["mark"], e["group"]) for e in x["entries"]] for x in tidy(pg) if x}
check("two finish legends side by side stay apart, and the names of their groups are no codes", got == {"FINISH LEGEND - BASES": [("RB-1", "RUBBER"), ("TB-1", "TILE")], "FINISH LEGEND - WALLS": [("PT-1", "PAINT"), ("PT-2", "PAINT"), ("CT-1", "TILE")]}, got)

pg = pymupdf.open().new_page(width=1500, height=900)
G_ = [("ROOMS", [""]), ("FLOOR", ["OAK", "CERAMIC", "CARPET"]), ("TRIM", ["CASING", "WOOD BASE"]), ("WALLS", ["SHEETROCK", "TILE"]), ("CEILING", ["CEILING HEIGHT", "SHEETROCK"]), ("DOORS", ["WIDTH", "HEIGHT"])]
pg.insert_text((200, 52), "INTERIOR FINISH SCHEDULE", fontsize=11)
x_, at_ = 60, {}
for g_, subs_ in G_:
    wide_ = 110 if g_ == "ROOMS" else 34 * len(subs_)
    pg.insert_text((x_ + 6, 76), g_, fontsize=9)
    pg.draw_line((x_, 62), (x_, 226), width=.6)
    for i_, s_ in enumerate(subs_ if g_ != "ROOMS" else ()):
        if i_:
            pg.draw_line((x_ + 34 * i_, 82), (x_ + 34 * i_, 226), width=.6)
        pg.insert_text((x_ + 34 * i_ + 20, 160), s_, fontsize=7, rotate=90)
        at_[g_, s_] = x_ + 34 * i_ + 17
    x_ += wide_
pg.draw_line((x_, 62), (x_, 226), width=.6)
for y_ in (62, 82, 166, 186, 206, 226):
    pg.draw_line((60, y_), (x_, y_), width=.6)
for i_, (r_, dots_) in enumerate([("KITCHEN", [("FLOOR", "OAK"), ("TRIM", "CASING"), ("TRIM", "WOOD BASE"), ("WALLS", "SHEETROCK"), ("CEILING", "SHEETROCK")]), ("BATH", [("FLOOR", "CERAMIC"), ("WALLS", "SHEETROCK"), ("WALLS", "TILE"), ("CEILING", "SHEETROCK")]), ("BEDROOM", [("FLOOR", "CARPET"), ("WALLS", "SHEETROCK")])]):
    pg.insert_text((66, 180 + 20 * i_), r_, fontsize=8)
    pg.insert_text((at_["CEILING", "CEILING HEIGHT"] - 8, 181 + 20 * i_), "8", fontsize=11)
    pg.insert_text((at_["CEILING", "CEILING HEIGHT"], 176 + 20 * i_), "0", fontsize=6)
    for k_ in dots_:
        pg.draw_circle((at_[k_], 176 + 20 * i_), 3, color=(0, 0, 0), fill=(0, 0, 0))
m = next((x for x in tidy(pg) if x), None)
got = m and [(e["mark"], e["floor"], e["base"], e["walls"], e["ceiling"], e["ceiling_ht"]) for e in m["entries"]]
check("a chart with a dot for every material of a room is read room by room", got == [("KITCHEN", "OAK", "WOOD BASE", ["SHEETROCK"], "SHEETROCK", "8'-0\""), ("BATH", "CERAMIC", "", ["SHEETROCK; TILE"], "SHEETROCK", "8'-0\""), ("BEDROOM", "CARPET", "", ["SHEETROCK"], "", "8'-0\"")], got)
check("and says that its columns for doors were left", m is not None and any("doors were not read" in d for d in __import__("scheddoubt").table(m)), m and __import__("scheddoubt").table(m))
check("a fraction that came apart in a heading is put together", (schedtable._inch('2 1 4" OAK'), schedtable._inch('314" BASE'), schedtable._inch('12" SHEETROCK'), schedtable._inch('12" TILE')) == ('2 1/4" OAK', '3 1/4" BASE', '1/2" SHEETROCK', '12" TILE'))
import schedpic
check("the halves of a table pasted in side by side belong to the title over the place where they meet", schedpic.halves((400, 50, 620, 70), [(100, 72, 500, 600), (504, 80, 900, 590), (900, 700, 1000, 740)]) == ((100, 72, 500, 600), (504, 80, 900, 590))
      and schedpic.under((400, 50, 620, 70), [(100, 72, 500, 600), (504, 80, 900, 590)]) == (100, 72, 900, 600) and schedpic.halves((100, 50, 300, 70), [(100, 72, 500, 600), (504, 80, 900, 590)]) is None)
check("a note that ends SCHEDULE DOOR is not named as a missed table", seen_by(T254("door", "SCHEDULE DOOR", (300, 300), [(300, 330, "SCHEDULE OR EXISTING FRAME"), (300, 350, "STONE THRESHOLD")]), []) == [])

# ---- section 268: names and codes in one box, a finish box for every wall, names under their tables, rows struck out
m = T235("door", "DOOR SCHEDULE", ["NO.", ("DOOR", "MAT."), ("DOOR", "WIDTH"), ("DOOR", "HEIGHT"), ("FRAME", "MAT."), ("FRAME", "HEAD WIDTH"), "REMARKS"], [["1", "WD", "3'-0\"", "7'-0\"", "HM", "4\"", ""], ["2", "HM", "3'-0\"", "7'-0\"", "HM", "2\"", ""]])
check("MAT. under DOOR is the door's material, and the width of the frame's head is no size", [(e["material"], e["w"], e["h"]) for e in m["entries"]] == [("WD", 36, 84), ("HM", 36, 84)], [(e["material"], e["w"], e["h"]) for e in m["entries"]])
m = T235("door", "DOOR SCHEDULE", ["MARK", "CONSTRUCTION TYPE", "TYPE", "MATERIAL", "COMMENTS"], [["1", "Swing", "36\" x 80\"", "Metal", ""], ["2", "Sliding", "72\" x 82\"", "Glass", ""], ["3", "Finished Opening", "36\" x 80\"", "", ""], ["4", "Swing", "Storefront", "Glass", "EXISTING TO REMAIN"]])
got = [(e["type"], e["material"], e["w"], e["h"], e["status"]) for e in m["entries"]]
check("sizes that stand under TYPE are sizes, a finished opening gets no door, and a door that stays is not new", got[:3] == [("Swing", "Metal", 36, 80, "new"), ("Sliding", "Glass", 72, 82, "new"), ("Finished Opening", "", 36, 80, "opening")] and got[3][4] == "existing" and any("could not be read" in f for f in m["entries"][3]["flags"]), got)
m = T235("window", "WINDOW SCHEDULE", ["TYPE MARK", "COUNT", "ROUGH WIDTH", "ROUGH HEIGHT", "TYPE", "COMMENTS"], [["A", "1", "", "", "32\" x 52\"", ""], ["S", "3", "", "", "28\" x 38\"", "Existing to remain"]])
check("empty size columns give way to the sizes under TYPE, and a window that stays is not new", [(e["w"], e["h"], e["qty"], e["status"]) for e in m["entries"]] == [(32, 52, 1, "new"), (28, 38, 3, "existing")], m["entries"])
m = T235("door", "DOOR SCHEDULE", ["NO.", "WIDTH", "HEIGHT", "COMMENTS"], [["1", "4'-0\"", "6'-8\"", "Hinged Door - Double"], ["2", "2'-6\"", "6'-8\"", "Hinged Door - Single"]])
check("Hinged Door - Double is a pair", [e["leaves"] for e in m["entries"]] == [2, 1], [e["leaves"] for e in m["entries"]])
m = T235("finish", "INTERIOR FINISH SCHEDULE", ["ROOM NO", "ROOM NAME", ("FLOOR", "EXST MAT'L"), ("FLOOR", "NEW MAT'L"), ("WALLS", "EXST MAT'L"), ("WALLS", "NEW MAT'L"), ("CEILING", "EXST MAT'L"), ("CEILING", "NEW MAT'L")], [["112", "COURT", "WF", "VT-1", "GLASS/WP", "-/-", "CP", "-"]])
e = m["entries"][0]
check("of the existing and the new material of a room only the new one is a finish to buy", (e["floor"], e["walls"], e["ceiling"]) == ("VT-1", [], ""), (e["floor"], e["walls"], e["ceiling"]))
W4_ = [("WALLS", s_) for s_ in ("NORTH", "EAST", "SOUTH", "WEST")]
m = T235("finish", "ROOM FINISH SCHEDULE", ["ROOM NO.", "ROOM NAME", "FLOOR", *[("BASE", s_) for s_ in ("N", "E", "S", "W")], *W4_, "CEILING"], [["1", "HALL", "VCT", "RB-1", "RB-1", "TB-1", "-", "PT-1", "PT-1", "-", "CT-1", "ACT"], ["2", "ROOM", "VCT", "RB-1", "RB-1", "RB-1", "RB-1", "PT-1", "PT-1", "PT-1", "PT-1", "ACT"]])
a, b = m["entries"]
check("a base for every wall keeps its walls, and a dash is a wall without one", (a["base"], a.get("bases"), a.get("base_sides"), a["walls"], a.get("sides")) == ("RB-1 / TB-1", ["RB-1", "RB-1", "TB-1"], 4, ["PT-1", "PT-1", "CT-1"], 4) and b["base"] == "RB-1" and not b.get("sides") and not b.get("base_sides"), (a, b))
m = T235("plumbing", "PLUMBING FIXTURE SCHEDULE", ["FIXTURE", "WASTE", "VENT", "DESCRIPTION"], [["WATER CLOSET", "4\"", "2\"", "FLOOR MOUNTED"]])
check("the kinds of tables that list things say so by their names", [schedtable.kind_of(t_) for t_ in ("FIRE PROTECTION FIXTURE SCHEDULE", "SIGNAGE SCHEDULE", "LOCKERS AND BENCHES SCHEDULE", "LIGHTING FIXTURE SCHEDULE", "DESIGN CRITERIA")] == ["equipment", "item", "item", "lighting", None], [schedtable.kind_of(t_) for t_ in ("FIRE PROTECTION FIXTURE SCHEDULE", "SIGNAGE SCHEDULE", "LOCKERS AND BENCHES SCHEDULE", "LIGHTING FIXTURE SCHEDULE", "DESIGN CRITERIA")])


def T268(title, at, xs, y0, heads, rows, rh=22, size=8):
    """A ruled table drawn by the test, its name wherever the test puts it. A box is a line, or a list of lines."""
    pg_ = pymupdf.open().new_page(width=1500, height=900)
    if title:
        pg_.insert_text(at, title, fontsize=11)
    for i_, r_ in enumerate([heads, *rows]):
        for x_, t_ in zip(xs, r_):
            for k_, v_ in enumerate(t_ if isinstance(t_, list) else [t_]):
                pg_.insert_text((x_ + 4, y0 + rh * i_ + 10 + 9 * k_), v_, fontsize=size)
    for i_ in range(len(rows) + 2):
        pg_.draw_line((xs[0], y0 + rh * i_), (xs[-1], y0 + rh * i_), width=.6)
    for x_ in xs:
        pg_.draw_line((x_, y0), (x_, y0 + rh * (len(rows) + 1)), width=.6)
    return pg_


pg = T268("PLUMBING FIXTURE SCHEDULE", (200, 44), [60, 180, 240, 300, 360, 600], 60, ["FIXTURE", "WASTE", "VENT", "CW", "DESCRIPTION"], [[["WATER CLOSET", "WC-1"], "4\"", "2\"", "1\"", "FLOOR MOUNTED, ELONGATED"], [["LAVATORY", "L-1"], "2\"", "2\"", "1/2\"", "WALL HUNG"], [["FLOOR DRAIN", "FD-1"], "3\"", "2\"", "", "ROUND TOP"]])
got = [(e["mark"], e["desc"]) for x in tidy(pg) if x for e in x["entries"]]
check("the name of a fixture over its code in one box is one fixture with that code", [g[0] for g in got] == ["WC-1", "L-1", "FD-1"] and got[0][1].upper().startswith("WATER CLOSET"), got)
pg = T268("LOUVER SCHEDULE", (200, 44), [60, 140, 220, 300, 420, 560], 60, ["LOUVER", "WIDTH", "HEIGHT", "MATERIAL", "REMARKS"], [["A", "24\"", "24\"", "ALUM", "FIXED"], ["B", "36\"", "24\"", "ALUM", ""], ["C", "48\"", "30\"", "ALUM", ""]])
got = [[e["mark"] for e in x["entries"]] for x in tidy(pg) if x]
check("LOUVER over the marks of a louver schedule is a heading", got == [["A", "B", "C"]], got)

pg = T268("", None, [60, 130, 260, 300, 420, 540, 660], 60, ["WINDOW", "LOCATION", "QT", "ROUGH OPENING", "FINISH", "NOTES"], [["1", "BEDROOM", "3", "2'-6\" x 3'-0\"", "VINYL", ""], ["2", "BATH", "1", "3'-6\" x 2'-0\"", "VINYL", "FROSTED"]])
pg.insert_text((62, 142), "PROPOSED WINDOW SCHEDULE", fontsize=10)
for i_, r_ in enumerate([["DOOR", "LOCATION", "QT", "ROUGH OPENING", "ACTUAL DIM", "NOTES"], ["A", "BEDROOMS", "2", "2'-8\" x 6'-9\"", "2'-6\" x 6'-8\"", ""], ["B", "BATH", "1", "2'-6\" x 6'-9\"", "2'-4\" x 6'-8\"", ""]]):
    for x_, t_ in zip([60, 130, 260, 300, 420, 540], r_):
        pg.insert_text((x_ + 4, 180 + 22 * i_ + 10), t_, fontsize=8)
for i_ in range(4):
    pg.draw_line((60, 180 + 22 * i_), (660, 180 + 22 * i_), width=.6)
for x_ in [60, 130, 260, 300, 420, 540, 660]:
    pg.draw_line((x_, 180), (x_, 246), width=.6)
pg.insert_text((62, 262), "PROPOSED DOOR SCHEDULE", fontsize=10)
got = {x["kind"]: (x["title"], [(e["mark"], e["qty"], e["w"], e["h"]) for e in x["entries"]]) for x in tidy(pg) if x}
check("names set under their tables go with the tables over them, and the door's own size comes before its opening", got == {"window": ("PROPOSED WINDOW SCHEDULE", [("1", 3, 30, 36), ("2", 1, 42, 24)]), "door": ("PROPOSED DOOR SCHEDULE", [("A", 2, 30, 80), ("B", 1, 28, 80)])}, got)

D_ = [["1", "3'-0\"", "7'-0\"", "WD", "HINGED"], ["2", "2'-4\"", "7'-0\"", "WD", "HINGED"], ["3", "2'-6\"", "7'-0\"", "WD", "POCKET"], ["4", "2'-8\"", "7'-0\"", "WD", "HINGED"]]
pg = T268("DOOR SCHEDULE", (200, 44), [60, 120, 200, 280, 360, 500], 60, ["DOOR NO.", "WIDTH", "HEIGHT", "MATERIAL", "REMARKS"], D_)
pg.draw_line((50, 60 + 22 * 2 + 7.5), (440, 60 + 22 * 2 + 8.5), color=(1, 0, 0), width=1)
pg.insert_text((205, 60 + 22 * 4 + 10), "6'-8\"", fontsize=8)
m = next(x for x in tidy(pg) if x)
got = [[e["mark"], any("line is drawn through" in f for f in e["flags"]), any("over each other" in f for f in e["flags"])] for e in m["entries"]]
check("a row with a line drawn through it says so, and so does one with words printed over each other", got == [["1", False, False], ["2", True, False], ["3", False, False], ["4", False, True]], got)
check("and the table carries both warnings", len([d for d in __import__("scheddoubt").table(m) if d.startswith("1 of its 4 rows has")]) == 2, __import__("scheddoubt").table(m))

pg = T268("EXTERIOR FINISH SCHEDULE", (200, 44), [60, 120, 300, 440, 640], 60, ["MARK", "MATERIAL", "COLOR", "REMARKS"], [["BR-1", "BRICK", "RED BLEND", ""], ["PC-1", "PRECAST", "LIGHT BEIGE", ""], ["MT-1", "METAL PANEL", "BRONZE", ""]])
pg.insert_text((363, 60 + 22 * 2 + 11), "2", fontsize=6)
for a_, b_ in (((365, 95), (356, 118)), ((365, 95), (374, 118)), ((356, 118), (374, 118))):
    pg.draw_line(a_, b_, width=.6)
got = [e["cells"][2] for x in tidy(pg) if x for e in x["entries"]]
check("the number in a revision triangle is no part of the color beside it", got == ["RED BLEND", "LIGHT BEIGE", "BRONZE"], got)
tri_ = [{"items": [("l", pymupdf.Point(20, 100 * k_), pymupdf.Point(11, 100 * k_ + 16)), ("l", pymupdf.Point(20, 100 * k_), pymupdf.Point(29, 100 * k_ + 16))]} for k_ in (1, 2)]
W_ = [(17, 105, 23, 113, "1"), (17, 205, 23, 213, "2"), (60, 105, 90, 113, "ALUM"), (60, 205, 90, 213, "WOOD")]
check("marks drawn in triangles at the left end of their rows stay", schedtable.undelta(W_, tri_) == W_)

W_, y_ = [], 60
for x_, name_, codes_ in ((60, "FLOORS", ["VT-1", "VT-2", "CPT-1"]), (320, "WALLS", ["PT-1", "PT-2", "CT-1"])):
    W_.append((x_, 70, name_))
    for i_, c_ in enumerate(codes_):
        W_ += [(x_, 90 + 40 * i_, c_ + ":"), (x_ + 60, 90 + 40 * i_, "MAKER: NONE NAMED"), (x_ + 60, 100 + 40 * i_, f"COLOR: SHADE {i_ + 1}")]
got = {r["cells"][0]: r["cells"][1] for t in tables(T254("material", "INTERIOR FINISH LEGEND", (120, 44), W_)) for r in t["rows"] if r.get("cells")}
check("a finish legend of codes with a colon, in two columns, keeps every code with the lines beside it", list(got) == ["VT-1", "VT-2", "CPT-1", "PT-1", "PT-2", "CT-1"] and got["PT-2"] == "MAKER: NONE NAMED COLOR: SHADE 2", got)
got = {r["cells"][0] for t in tables(T254("material", "INTERIOR FINISH LEGEND", (120, 44), [*W_, (60, 210, "WO-1"), (120, 210, "MAT"), (60, 230, "FC-1"), (120, 230, "FLOOR COATING")])) for r in t["rows"] if r.get("cells")}
check("codes without the colon in the same column are not left out of the list in silence", not got or {"WO-1", "FC-1"} <= got, got)
check("SCHED. DOOR WIDTH over a dimension is not named as a missed table", seen_by(T254("door", "SCHED. DOOR WIDTH", (300, 300), [(300, 330, "3'-0\""), (300, 350, "TYP. AT ALL DOORS")]), []) == [])

# ---- section 283: names in boxes side by side, spaced headings, status letters, schedules in sentences, small lists
L_ = lambda rows_, xs_, y0_, rh_: [*[(xs_[0], y0_ + rh_ * i_, xs_[-1], y0_ + rh_ * i_) for i_ in range(rows_ + 1)], *[(x_, y0_, x_, y0_ + rh_ * rows_) for x_ in xs_]]
R_ = lambda pg_: [x for x in tidy(pg_) if x]
W_ = [(405, 44, "GAS PRESSURE REGULATOR SCHEDULE", 9)]
for i_, r_ in enumerate([["MARK", "SERVES", "CFH", "SIZE"], ["GR-1", "BOILER", "400", "1\""], ["GR-2", "RANGE", "250", "3/4\""]]):
    W_ += [(x_ + 4, 72 + 20 * i_, t_) for x_, t_ in zip([400, 460, 540, 600], r_)]
for i_, r_ in enumerate([["FIXTURE", "WASTE", "VENT", "CW"], ["WATER CLOSET", "4\"", "2\"", "1\""], ["LAVATORY", "2\"", "2\"", "1/2\""]]):
    W_ += [(x_ + 4, 72 + 20 * i_, t_) for x_, t_ in zip([60, 200, 260, 320], r_)]
got = {x["title"]: [e["mark"] for e in x["entries"]] for x in R_(T254("other", "FIXTURE CONNECTION SCHEDULE", (70, 44), W_, [*L_(3, [60, 200, 260, 320, 400], 60, 20), *L_(3, [400, 460, 540, 600, 680], 60, 20), (60, 30, 680, 30), (60, 30, 60, 60), (400, 30, 400, 60), (680, 30, 680, 60)]))}
check("two tables side by side, each under a name in its own box, are not one table", got.get("GAS PRESSURE REGULATOR SCHEDULE") == ["GR-1", "GR-2"], got)
check("a heading spaced out letter by letter is put together", [w_[4] for w_ in schedtable.tidied([(10 + 9 * i_, 10, 15 + 9 * i_, 20, c_, 0, 0, i_) for i_, c_ in enumerate("FRAME")])] == ["FRAME"], schedtable.tidied([(10 + 9 * i_, 10, 15 + 9 * i_, 20, c_, 0, 0, i_) for i_, c_ in enumerate("FRAME")]))
m = T235("door", "DOOR SCHEDULE", ["MARK", "SIZE", "MATERIAL", ""], [["1", "3'-0\" x 7'-0\"", "WD", "N"], ["2", "3'-0\" x 7'-0\" (2)", "WD", "E"], ["3", "3'-0\" x 7'-0\"", "HM", "R"]])
check("a (2) behind the size of a door is a pair, and the letters N and E beside the doors say which are new", [(e["leaves"], e["w"], e["status"]) for e in m["entries"]][:2] == [(1, 36, "new"), (2, 36, "existing")] and m["entries"][2]["status"] != "new", [(e["leaves"], e["w"], e["status"]) for e in m["entries"]])
m = T235("finish", "ROOM FINISH SCHEDULE", ["ROOM", "FLOOR AREA", "FLOOR", "BASE", "WALLS", "CEILING"], [["KITCHEN", "120 SF", "TILE", "WOOD", "PAINT", "PAINT"], ["DEN", "140 SF", "OAK", "WOOD", "PAINT", "PAINT"]])
check("the area of a room is no part of its floor finish", [e["floor"] for e in m["entries"]] == ["TILE", "OAK"], [e["floor"] for e in m["entries"]])
W_ = [(60, 80, "WINDOW A: 2'-6\"W X 4'-10\"H DOUBLE HUNG"), (60, 100, "WINDOW B: 3'-0\"W X 2'-0\"H AWNING, SILL AT 4'-6\""), (70, 111, "TEMPERED GLASS"), (60, 131, "WINDOW C: 5'-0\"W X 4'-10\"H TWO DOUBLE HUNG")]
got = [(e["mark"], e["w"], e["h"]) for x in R_(T254("window", "WINDOW SCHEDULE", (60, 60), W_)) for e in x["entries"]]
check("a window schedule written out in sentences is read a window to a row", got == [("A", 30, 58), ("B", 36, 24), ("C", 60, 58)], got)
W_ = [(60, 80 + 30 * i_ + 10 * k_, t_) for i_, r_ in enumerate([("VCT-1", "LUXURY VINYL TILE"), ("CPT-1", "CARPET TILE"), ("RB-1", "RUBBER BASE"), ("PT-1", "WALL PAINT"), ("CT-1", "CERAMIC WALL TILE")]) for k_, t_ in enumerate(r_)]
got = [[r["cells"] for r in t["rows"] if r.get("cells")] for t in tables(T254("material", "FLOOR FLOOR FINISH FINISH LEGEND", (60, 60), W_))]
check("a legend with each code over plain words is read, and a name printed twice is said once", got and got[0][:2] == [["VCT-1", "LUXURY VINYL TILE"], ["CPT-1", "CARPET TILE"]] and len(got[0]) == 5 and tables(T254("material", "FLOOR FLOOR FINISH FINISH LEGEND", (60, 60), W_))[0]["title"] == "FLOOR FINISH LEGEND", got)
W_, y_ = [], 80
for g_, r_ in (("FLOOR MATERIAL", [("F10", ["CARPET TILE, GRAY"])]), ("BASE MATERIAL", [("B10", ["RUBBER BASE, 4\" HIGH,", "BLACK"]), ("B20", ["GRANITE TO MATCH"])]), ("WALL MATERIAL", [("W10", ["PAINT, WHITE"])])):
    W_ += [(66, y_, "KEY"), (110, y_, g_)]
    y_ += 14
    for c_, d_ in r_:
        W_ += [(66, y_, c_), *[(112, y_ + 10 * k_, t_) for k_, t_ in enumerate(d_)]]
        y_ += 10 * len(d_) + 4
    y_ += 10
W_ += [(66, y_, "FINISH PLAN KEYNOTES"), (66, y_ + 14, "F1"), (112, y_ + 14, "PROVIDE BLINDS TO MATCH EXISTING")]
pg = T254("finish", "FINISH SCHEDULE", (130, 60), W_, [(60, 48, 330, 48), (60, 64, 330, 64), (60, 48, 60, y_ + 30), (330, 48, 330, y_ + 30), (60, y_ + 30, 330, y_ + 30)])
got = [(x["kind"], [e["cells"] for e in x["entries"]]) for x in R_(pg)]
check("small lists headed KEY and the part of the room, under one name, are one list of finishes without the keynotes", got == [("material", [["F10", "CARPET TILE, GRAY"], ["B10", "RUBBER BASE, 4\" HIGH, BLACK"], ["B20", "GRANITE TO MATCH"], ["W10", "PAINT, WHITE"]])], got)
W_ = [(150, 80 + 40 * i_, t_) for i_, t_ in enumerate(["FT01 - MOSAIC TILE", "FT02 - 24\"x24\" FIELD TILE", "VCT01 - VINYL TILE", "WD01 - WOOD DECK"])]
got = [[e["cells"] for e in x["entries"]] for x in R_(T254("material", "FLOORING LEGEND", (60, 60), W_))]
check("a flooring legend of codes with a dash is read", got == [[["FT01", "MOSAIC TILE"], ["FT02", "24\"x24\" FIELD TILE"], ["VCT01", "VINYL TILE"], ["WD01", "WOOD DECK"]]], got)
got = [(x["kind"], [e["mark"] for e in x["entries"]]) for x in R_(T254("lighting", "LIGHTING FIXTURE TYPES", (60, 60), [(150, 80, "P1 - PENDANT"), (150, 100, "R1 - 4\" RECESSED CAN"), (150, 120, "CM1 - CEILING MOUNTED")]))]
check("and so is a short list of light fixtures", got == [("lighting", ["P1", "R1", "CM1"])], got)
W_ = []
for i_, (c_, v_) in enumerate([("EIFS-01", ["EIFS", "NONE NAMED", "SAND", "PER ELEVATION"]), ("MTL-01", ["METAL PANEL", "NONE NAMED", "ZINC", "7\" FLUSH"])]):
    W_ += [(60, 80 + 70 * i_, c_)] + [(60, 91 + 70 * i_ + 9 * k_, l_) for k_, l_ in enumerate(["TYPE:", "MANUF:", "COLOR:", "SIZE:"])] + [(130, 91 + 70 * i_ + 9 * k_, t_) for k_, t_ in enumerate(v_)]
got = [[e["cells"] for e in x["entries"]] for x in R_(T254("material", "EXTERIOR MATERIALS LEGEND", (60, 60), W_))]
check("a materials legend with TYPE, MANUF and COLOR under each code and their values beside them is read", len(got) == 1 and [c_[0] for c_ in got[0]] == ["EIFS-01", "MTL-01"] and "COLOR: ZINC" in got[0][1][1], got)
X_, H_ = [60, 110, 170, 260, 330, 400, 460, 540], ["REVISION", "DOOR NUMBER", "ROOM NAME", "WIDTH", "HEIGHT", "DOOR TYPE", "LOUVER TYPE"]
W_ = [(230, 92, "DOOR SCHEDULE", 8), *[(x_ + 4, 113, h_, 6) for x_, h_ in zip(X_, H_)]]
for i_, r_ in enumerate([["GROUND LEVEL"], ["-", "100", "LOBBY", "3'-0\"", "7'-0\"", "C1", "3"], ["-", "101", "SHOP", "3'-0\"", "7'-0\"", "A1", "-"], ["UPPER LEVEL"], ["-", "201", "SUITE", "2'-8\"", "7'-0\"", "A1", "3"]]):
    W_ += [(x_ + 4, 133 + 20 * i_, t_) for x_, t_ in zip(X_, r_)]
A_ = [(X_[0], y_, X_[-1], y_) for y_ in (80, 100, 120, 140, 160, 180, 200, 220)] + [(x_, a_, x_, b_) for x_ in X_ for a_, b_ in ((100, 120), (140, 180), (200, 220))] + [(x_, 80, x_, 220) for x_ in (X_[0], X_[-1])]
got = [(x["title"], [(e["mark"], e["type"], e["w"]) for e in x["entries"]]) for x in R_(T254("door", "DOOR SCHEDULE", (60, 64), W_, A_))]
check("a name large over the sheet and again in the first box of its table does not spoil the reading, and floors are no doors", got == [("DOOR SCHEDULE", [("100", "C1", 36), ("101", "A1", 36), ("201", "A1", 32)])], got)
m = T235("door", "DOOR SCHEDULE", ["DOOR", "NAME", "TYPE"], [["1", "STAIR 2'-8\" 7'-0\"", ""], ["2", "LOBBY 3'-0\" 7'-0\"", ""], ["3", "SHOP 3'-0\" 7'-0\"", ""]])
check("doors without sizes whose names hold them carry a warning", any("not for sizes" in d for d in scheddoubt.table(m)), scheddoubt.table(m))
form_ = [(0, 0, 9, 9, t_) for t_ in ("METHOD OF COMPLIANCE:", "U-VALUE OF TOTAL ASSEMBLY", "PRIMARY OCCUPANCY:", "BUILDING CODE SUMMARY")]
check("the building code summary is told from a sheet of schedules", schedtable.codeform(form_) and not schedtable.codeform(form_[:1]))
W_, A_ = [(300, 44, "CONTROL DEVICES", 11)], []
for i_, (g_, m_) in enumerate([("WALL SWITCH SENSORS", "VS"), ("POWER PACKS", "P1"), ("NETWORK SWITCHES", "LD")]):
    W_ += [(250, 74 + 80 * i_, g_)] + [(x_ + 4, 94 + 80 * i_ + 20 * k_, t_) for k_, r_ in enumerate([["TAG", "MANUFACTURER", "DESCRIPTION", "VOLTAGE", "NOTES"], [m_, "NONE NAMED", "SENSOR OR SWITCH", "24", ""]]) for x_, t_ in zip([60, 120, 240, 420, 500], r_)]
    A_ += [(60, 60 + 80 * i_ + 20 * k_, 580, 60 + 80 * i_ + 20 * k_) for k_ in range(4)] + [(x_, 80 + 80 * i_, x_, 120 + 80 * i_) for x_ in (60, 120, 240, 420, 500, 580)]
pg = T254("other", "", (60, 30), W_, A_)
mt_ = {"title": "NETWORK SWITCHES", "kind": "lighting", "ruled": True, "bbox": [60, 220, 580, 280], "columns": ["TAG", "MANUFACTURER", "DESCRIPTION", "VOLTAGE", "NOTES"], "entries": [{"mark": "LD", "cells": ["LD"], "flags": []}]}
got = [(u["title"], round(u["box"][3])) for u in seen_by(pg, [mt_])]
check("a table whose headings come back for every group, read at its last group only, is named for the rest", len(got) == 1 and got[0][1] < 225, got)

# ---- section 298: names cut short, names in two languages, doors in millimeters, single and double types, lists in two columns
check("DR SCHED, PLUMBING FXTR SCHED, BTH ACCS SCHED and RM FIN SCHED are told from their short names", [schedtable.kind_of(t_) for t_ in ("UNIT 3 DR SCHED / UNIT 3 ABACO DELLE PORTE", "PLUMBING FXTR SCHED", "BTH ACCS SCHED", "3BR APT RM FIN SCHED", "FURN SCHED")] == ["door", "plumbing", "accessory", "finish", "item"])
got = schedtable.titles([(10, 10, 300, 22, "UNIT 3 DOOR SCHED / UNIT 3 ABACO DELLE PORTE"), (10, 60, 300, 72, "AIR TO AIR HEAT PUMP SCHEDULE"), (10, 90, 300, 102, "3BR UNIT RM FIN SCHED / 3BR UNI..."), (10, 120, 300, 132, "DOOR SCHEDULE / FRAME SCHEDULE")])
check("a name said twice, in two languages, is said once, and AIR TO AIR makes no sentence of a name", [t_[1] for t_ in got] == ["UNIT 3 DOOR SCHED", "AIR TO AIR HEAT PUMP SCHEDULE", "3BR UNIT RM FIN SCHED", "DOOR SCHEDULE / FRAME SCHEDULE"], got)
X_ = [60, 120, 210, 300, 390, 480, 600]
W_, A_ = [(200, 74, "UNIT DR SCHED / UNIT ABACO DELLE PORTE", 9)], [(60, 60, 600, 60), (60, 80, 600, 80)]
for i_, r_ in enumerate([["DR # / PORTA #", "TYPE / TIPO", "MATL / MATERIALE", "WD / LARGHEZZA", "HGT / ALTEZZA", "COMMENTS / COMMENTI"], ["A1", "SF", "WD", "900", "2100", ""], ["A2", "DF", "WD", "1400", "2100", ""], ["A3", "SOH", "STL", "2500", "2300", ""]]):
    W_ += [(x_ + 3, 94 + 20 * i_, t_, 7) for x_, t_ in zip(X_, r_)]
    A_ += [(60, 100 + 20 * i_, 600, 100 + 20 * i_)]
A_ += [(x_, 80, x_, 160) for x_ in X_] + [(60, 60, 60, 80), (600, 60, 600, 80)]
got = [(x["title"], x["columns"], [(e["mark"], e["leaves"], round(e["w"] * 25.4), round(e["h"] * 25.4)) for e in x["entries"]]) for x in R_(T254("door", "", (60, 30), W_, A_))]
check("a door table with headings in two languages and widths in millimeters is read, DF beside SF as a pair, and the garage door as one", len(got) == 1 and got[0][0] == "UNIT DR SCHED" and got[0][2] == [("A1", 1, 900, 2100), ("A2", 2, 700, 2100), ("A3", 1, 2500, 2300)], got)
X_ = [60, 200, 300, 400, 600]
W_, A_ = [(200, 74, "EXT SIGN SCHED / SCHEDA SEGNALETICA", 9)], [(60, 60, 600, 60), (60, 80, 600, 80), (60, 104, 600, 104)]
for k_, (a_, b_) in enumerate([("BLDG TYPE /", "TIPO EDIFICIO"), ("SIGN TYPE /", "TIPO DI SEGNO"), ("QTY /", "QUANTIT\u00c0"), ("COMMENTS /", "COMMENTI")]):
    W_ += [(X_[k_] + 3, 90, a_, 7), (X_[k_] + 3, 99, b_, 7)]
for i_, l_ in enumerate("ABC"):
    y_ = 104 + 28 * i_
    W_ += [(63, y_ + 11, "ALL BLDGS /", 7), (63, y_ + 21, "TUTTI GLI EDIFICI", 7), (203, y_ + 11, f"TYPE {l_} /", 7), (203, y_ + 21, f"TIPO {l_}", 7), (303, y_ + 11, str(4 + i_), 7), (403, y_ + 11, "AT EACH CORNER", 7)]
    A_ += [(60, y_ + 28, 600, y_ + 28)]
A_ += [(x_, 80, x_, 188) for x_ in X_] + [(60, 60, 60, 80), (600, 60, 600, 80)]
got = [(x["title"], [e["mark"] for e in x["entries"]]) for x in R_(T254("item", "", (60, 30), W_, A_))]
check("signs named TYPE A / TIPO A over two lines are one row each, under their English name", got == [("EXT SIGN SCHED", ["TYPE A", "TYPE B", "TYPE C"])], got)
check("fixtures FA-01, SH-01, SI-01, TB-01, WC-01 with a maker and a model are no list of drawings", not schedtable.sheetlist([f"{a_}-0{i_}" for a_ in ("FA", "SH", "SI", "SP", "TB", "WC") for i_ in (1, 2, 3)], ["CODE", "MODEL", "MFR"], "PLUMBING FXTR SCHED") and schedtable.sheetlist([f"{a_}-0{i_}" for a_ in ("FA", "SH", "SI", "SP", "TB", "WC") for i_ in (1, 2, 3)], ["", ""], ""))
got = [w_[4] for w_ in schedtable.tidied([(10, 10, 24, 20, "N/A", 0, 0, 0), (14, 10, 19, 20, "0", 0, 0, 1), (60, 10, 65, 20, "0", 0, 0, 2)])]
check("a 0 printed under N/A goes, and a 0 by itself stays", got == ["N/A", "0"], got)

# ---- section 306: notes looked up by their numbers, names in two lines, exterior lists, codes without a figure, the ways out
X_ = [60, 120, 200, 280, 400]
W_, A_ = [(180, 74, "DOOR SCHEDULE", 9)], [(60, 60, 400, 60), (60, 80, 400, 80)]
for i_, r_ in enumerate([["DOOR NO.", "WIDTH", "HEIGHT", "REMARKS"], ["1", "8'-0\"", "8'-0\"", "2,4"], ["2", "6'-0\"", "7'-0\"", "1"], ["3", "3'-0\"", "7'-0\"", "3"], ["4", "3'-0\"", "7'-0\"", "5"], ["5", "8'-0\"", "8'-0\"", ""]]):
    W_ += [(x_ + 3, 94 + 20 * i_, t_, 7) for x_, t_ in zip(X_, r_)]
    A_ += [(60, 100 + 20 * i_, 400, 100 + 20 * i_)]
A_ += [(x_, 80, x_, 200) for x_ in X_] + [(60, 60, 60, 80), (400, 60, 400, 80)]
W_ += [(60, 230, "REMARKS:", 8), (60, 242, "1. PROVIDE OVERHEAD DOOR STOP.", 7), (60, 252, "2. INSULATED SECTIONAL", 7), (72, 262, "GARAGE DOOR.", 7), (60, 272, "3. DOOR IS FURNISHED BY COOLER MANUFACTURER.", 7), (60, 282, "4. KEYED ALIKE.", 7), (60, 292, "5. EXISTING TO REMAIN.", 7),
       (460, 230, "GENERAL NOTES", 8), (460, 242, "1. SLIDING DOOR BY OTHERS.", 7), (460, 252, "2. PAINT ALL WALLS.", 7)]
pg = T254("door", "", (60, 30), W_, A_)
got = [(e["mark"], e["leaves"], e["w"], e["status"], any("furnished by someone else" in f for f in e["flags"])) for x in schedules.read(pg, pg.get_text("words"), pg.get_drawings()) for e in x["entries"]]
check("the note behind a number says that a wide door is one sectional door, that a door comes with the cooler and that one stays; a door stop overhead says nothing",
      got == [("1", 1, 96, "new", False), ("2", 2, 36, "new", False), ("3", 1, 36, "new", True), ("4", 1, 36, "existing", False), ("5", 2, 48, "new", False)], got)
got = schedtable.titles([(10, 10, 130, 22, "EXTERIOR FINISHES"), (10, 24, 80, 36, "SCHEDULE:"), (10, 90, 130, 102, "SEE THE DRAWINGS"), (10, 104, 80, 116, "SCHEDULE")])
check("EXTERIOR FINISHES over SCHEDULE is one name", got[0][1:] == ("EXTERIOR FINISHES SCHEDULE", "finish") and all("DRAWINGS" not in t_[1] for t_ in got), got)
W_ = [(60, 60, "EXTERIOR FINISHES", 11), (60, 73, "SCHEDULE:", 11)]
for i_, (a_, b_) in enumerate([("BR-1: FACE BRICK", "COLOR: RED"), ("MP-1: METAL PANEL", "COLOR: GRAY"), ("PT-1: FIELD PAINT", "COLOR: BRONZE"), ("ST-1: STOREFRONT", "FINISH: CLEAR")]):
    W_ += [(60, 96 + 30 * i_, a_, 7), (60, 105 + 30 * i_, b_, 7), (300, 100 + 30 * i_, "BR-1: FACE BRICK AT THE CORNER", 7)]
got = [(x["kind"], [e["mark"] for e in x["entries"]]) for x in R_(T254("finish", "", (60, 30), W_, []))]
check("the list of the outside is read apart from the same codes at the arrows of an elevation", got == [("material", ["BR-1", "MP-1", "PT-1", "ST-1"])], got)
got = schedules.materials({"sheets": [{"id": 1, "kind": "drawing", "schedules": [{"kind": "material", "title": "EXTERIOR FINISH SCHEDULE", "entries": [{"mark": "PT-1", "desc": "BRONZE"}, {"mark": "BR-1", "desc": "BRICK"}]}, {"kind": "material", "title": "FINISH LEGEND", "entries": [{"mark": "PT-1", "desc": "WHITE"}]}]}]})
check("PT-1 of the rooms goes before PT-1 of the outside", got == {"PT-1": "WHITE", "BR-1": "BRICK"}, got)
W_ = [(60, 60, "FINISH LEGEND", 11)]
for i_, (a_, b_, c_) in enumerate([("CPT-X", "CARPET TILE", "MANUF: ONE"), ("RB-X", "RUBBER BASE", "MANUF: TWO"), ("VCT-X", "VINYL TILE", "MANUF: THREE"), ("SC", "SEALED CONCRETE", "SEE THE SPECIFICATIONS")]):
    y_ = 80 + 36 * i_
    W_ += [(60, y_, a_, 7), (60, y_ + 9, b_, 7), (170, y_ + 9 * (a_ == "SC"), c_, 7), (170, y_ + 9 + 9 * (a_ == "SC"), "COLOR: AS PICKED", 7)]
got = [(e["mark"], e["desc"][:11]) for x in R_(T254("finish", "", (60, 30), W_, [])) for e in x["entries"]]
check("codes with an X for the figure, and one with none among them, are read", got == [("CPT-X", "CARPET TILE"), ("RB-X", "RUBBER BASE"), ("VCT-X", "VINYL TILE "), ("SC", "SEALED CONC")], got)
check("a count of the ways out is no door schedule", schedtable.egress(["DOOR EXIT ID", "DOOR WIDTH", "CLEAR WIDTH", "MEANS OF EGRESS CAPACITY FACTOR", "ACTUAL EXIT CAPACITY"]) and not schedtable.egress(["DOOR", "WIDTH", "HEIGHT", "FRAME", "EXIT DEVICE", "OCCUPANCY SENSOR"]) and not schedtable.egress(["DOOR", "WIDTH", "HEIGHT", "TYPE"]))
b_ = [["A", "1, 2, 3"], ["B", "2345"], ["C", "5 2 3 4"], ["D", "6"], ["E", "1, 4"], ["F", "221"]]
schedules._commas(b_, 1)
check("commas lost in a picture are put back among lists of numbers, and only there", [r_[1] for r_ in b_] == ["1, 2, 3", "2, 3, 4, 5", "2, 3, 4, 5", "6", "1, 4", "221"], b_)

# hidden lettering that runs wider than the drawn one: the words are put where they are seen
dh = pymupdf.open()
ph = dh.new_page(width=500, height=300)
for y_ in (60, 80, 100):
    ph.draw_line((60, y_), (440, y_))
for x_ in (60, 200, 440):
    ph.draw_line((x_, 60), (x_, 100))
ph.insert_text((66, 74), "MODEL NUMBER FULL LAST", fontsize=8, morph=(pymupdf.Point(66, 74), pymupdf.Matrix(.95, 1)))
ph.insert_text((66, 74), "MODEL NUMBER FULL LAST", fontsize=9.6, render_mode=3)
for i_ in range(12):
    ph.insert_text((66, 140 + 12 * i_), "A LINE THAT IS WRITTEN TWICE", fontsize=8)
    ph.insert_text((66, 140 + 12 * i_), "A LINE THAT IS WRITTEN TWICE", fontsize=8, render_mode=3)
one_ = [w[4:5] + w[:3] for w in ph.get_text("words") if w[4] == "LAST"]
got = [w for w in schedpic.showing(ph, ph.get_text("words")) if w[4] == "LAST"]
even = [w for w in schedpic.showing(ph, ph.get_text("words")) if w[4] == "TWICE"]
was = [w for w in ph.get_text("words") if w[4] == "TWICE"]
drawn_ = min(w[2] for w in ph.get_text("words") if w[4] == "LAST")
check("the last word of hidden lettering is put where it is drawn, and lettering that agrees stays", len(got) == 2 and all(abs(w[2] - drawn_) < 5 for w in got) and even == was, (one_, got))
W_, A_ = [(70, 74, "FINISH MATERIALS SCHEDULE", 9)], []
def card_(x_, y_, code_, name_):
    """One card: the code in a tall box, its name and three rows of a word and a value beside it."""
    global W_, A_
    A_ += [(x_, y_, x_ + 200, y_), (x_, y_ + 48, x_ + 200, y_ + 48), (x_, y_, x_, y_ + 48), (x_ + 50, y_, x_ + 50, y_ + 48), (x_ + 200, y_, x_ + 200, y_ + 48), (x_ + 110, y_ + 12, x_ + 110, y_ + 48)]
    A_ += [(x_ + 50, y_ + 12 * k_, x_ + 200, y_ + 12 * k_) for k_ in (1, 2, 3)]
    W_ += [(x_ + 6, y_ + 9, code_, 7), (x_ + 54, y_ + 9, name_, 7)] + [(x_ + dx_, y_ + 21 + 12 * k_, t_, 7) for k_, (a_, b_) in enumerate([("MFR.", "ONE"), ("COLOR", "RED"), ("SIZE", "PER PLAN")]) for dx_, t_ in ((54, a_), (114, b_))]
for i_, (c_, n_) in enumerate([("PT-311", "WALL PAINT"), ("PT-500", "TRIM PAINT"), ("WT-1", "ROLLER SHADE"), ("WT-1 ALT", "ROLLER SHADE TWO"), ("SC", "SEALED CONCRETE"), ("T-402", "FLOOR TILE"), ("ACT-2", "CEILING TILE"), ("WB-402", "VINYL BASE")]):
    card_(60 + 260 * (i_ // 4), 92 + 48 * (i_ % 4), c_, n_)
A_ += [(60, 60, 260, 60), (60, 80, 260, 80), (60, 60, 60, 92), (260, 60, 260, 92)]
W_ += [(130, 89, "PAINT", 7)]
got = [[(e["mark"], e["desc"][:14]) for e in x["entries"]] for x in R_(T254("finish", "", (60, 30), W_, A_))]
check("cards of ruled boxes are read down every column of the sheet, a second make of one code as its own", got == [[("PT-311", "WALL PAINT; MF"), ("PT-500", "TRIM PAINT; MF"), ("WT-1", "ROLLER SHADE; "), ("WT-1 ALT", "ROLLER SHADE T"), ("SC", "SEALED CONCRET"), ("T-402", "FLOOR TILE; MF"), ("ACT-2", "CEILING TILE; "), ("WB-402", "VINYL BASE; MF")]], got)
X_ = [60, 140, 190, 240, 310, 370, 440]
W_, A_ = [], [(60, 60, 440, 60), (60, 300, 440, 300), (60, 324, 440, 324), (60, 300, 60, 324), (84, 300, 84, 324), (440, 300, 440, 324)]
for i_, r_ in enumerate([["DOOR TAG", "WIDTH", "HEIGHT", "MATERIAL", "FRAME", "HARDWARE"], ["100", "3'-0\"", "7'-0\"", "WOOD", "PAINT", "01"], ["101", "3'-4\"", "7'-0\"", "WOOD", "PAINT", "02"], ["102", "3'-0\"", "7'-0\"", "STEEL", "PAINT", "03"]]):
    W_ += [(x_ + 3, 73 + 24 * i_, t_, 7) for x_, t_ in zip(X_, r_)] + ([(63, 81 + 24 * i_, ["", "ENTRANCE", "DATA ROOM", "REAR EGRESS"][i_], 7)] if i_ else [])
    A_ += [(60, 84 + 24 * i_, 440, 84 + 24 * i_)]
A_ += [(x_, 60, x_, 156) for x_ in X_]
W_ += [(68, 315, "1", 9), (90, 315, "DOOR SCHEDULE", 9)]
pg = T254("door", "", (60, 30), W_, A_)
got = [(x["title"], [(e["mark"], e["room"], e["w"]) for e in x["entries"]]) for x in schedules.read(pg, pg.get_text("words"), pg.get_drawings())]
check("a table is named by the strip that closes its part of the sheet, and the room name under a door number is no part of the mark", got == [("DOOR SCHEDULE", [("100", "ENTRANCE", 36), ("101", "DATA ROOM", 40), ("102", "REAR EGRESS", 36)])], got)
cs_ = lambda *n_: [{"name": b_, "over": [a_] if a_ else []} for a_, b_ in n_]
got = [schedules.roles(cs_(("", "UNIT NO."), ("COOLING (MBH)", "TOTAL"), ("", "MODEL")), "equipment")[1], schedules.roles(cs_(("", "UNIT NO."), ("", "TOTAL (MBH)"), ("", "MODEL")), "equipment")[1], schedules.roles(cs_(("", "MARK"), ("", "TOTAL"), ("", "MODEL")), "equipment")[1]]
check("how much a unit cools in all is not how many there are", got == [None, None, "qty"], got)
check("zones and controls of the lights are not lights", schedtable.kind_of("LIGHTING ZONE SCHEDULE") == "other" and schedtable.kind_of("LIGHTING FIXTURE SCHEDULE") == "lighting")
got = schedules.meaning({"kind": "lighting", "title": "LUMINAIRE SCHEDULE", "bbox": [0, 0, 1, 1], "ruled": True, "columns": cs_(("", "SYMBOL"), ("", "LABEL"), ("", "QUANTITY"), ("", "DESCRIPTION")),
                         "rows": [{"y0": i_, "y1": i_ + 1, "cells": ["", m_, q_, "WALL PACK"], "spill": [], "guessed": False} for i_, (m_, q_) in enumerate((("A", "3"), ("B", "5")))]})
check("a mark stands under LABEL where the symbol beside it is only drawn", [(e["mark"], e["qty"]) for e in got["entries"]] == [("A", 3), ("B", 5)], got["entries"])

# ---- section 329: slanted headings, lists in plain lines, stars, sheets a copier has read, sizes that lost their foot marks
pg = pymupdf.open().new_page(width=700, height=300)
at_ = 60
for t_, up_ in (("3", 0), ("0", 1), (" x 7", 0), ("0", 1)):
    pg.insert_text((at_, 50 - 3.5 * up_), t_, fontsize=6 if up_ else 10)
    at_ += pymupdf.get_text_length(t_, fontsize=6 if up_ else 10)
got = [w[4] for w in schedtable._raised(pg, pg.get_text("words"))]
check("a small raised figure after a big one is inches", "3'-0\"" in got and "7'-0\"" in got, got)

names_ = ["ALUM", "WOOD", "STEEL", "GLASS", "LOCK", "CLOSER"]
pg = pymupdf.open().new_page(width=900, height=600)
pg.insert_text((60, 60), "DOOR SCHEDULE", fontsize=11)
X_, top_, low_ = [60, 110, 230, 310] + [310 + 22 * k_ for k_ in range(1, 7)], 180, 200
for i_, n_ in enumerate(names_):
    at_ = pymupdf.Point(310 + 22 * i_ + 14, top_ - 5)
    pg.insert_text(at_, n_, fontsize=8, morph=(at_, pymupdf.Matrix(1, 1).prerotate(55)))
for i_ in range(7):
    x_ = 310 + 22 * i_
    pg.draw_line((x_, top_), (x_ + 60, top_ - 60 * 1.428), width=.6)
for x_ in X_:
    pg.draw_line((x_, top_), (x_, low_ + 5 * 20), width=.6)
for y_ in [top_, low_] + [low_ + 20 * k_ for k_ in range(1, 6)]:
    pg.draw_line((60, y_), (X_[-1], y_), width=.6)
for x_, t_ in zip(X_, ["MARK", "ROOM NAME", "SIZE"]):
    pg.insert_text((x_ + 3, low_ - 6), t_, fontsize=8)
for r_, (m_, n_, z_, dots_) in enumerate([("101", "OFFICE", "3'-0\" x 7'-0\"", (1, 4)), ("102", "SHOP", "3'-0\" x 7'-0\"", (2, 5)), ("103", "HALL", "3'-6\" x 7'-0\"", (0, 3)), ("104", "STORE", "2'-8\" x 7'-0\"", (1,)), ("105", "LOBBY", "3'-0\" x 8'-0\"", (0, 5))]):
    for x_, t_ in zip(X_, (m_, n_, z_)):
        pg.insert_text((x_ + 3, low_ + 20 * r_ + 14), t_, fontsize=8)
    for k_ in dots_:
        pg.draw_circle((310 + 22 * k_ + 11, low_ + 20 * r_ + 10), 3, fill=(0, 0, 0), color=None)
got = schedtable._leaning(pg)
check("headings that lean over a table are found as one group", [[q["text"] for q in g] for g in got] == [names_], [[q["text"] for q in g] for g in got])
got = [[(e["mark"], e["w"], e["h"]) for e in x["entries"]] for x in R_(pg)]
check("a door table under slanted headings gives its marks and sizes", got == [[("101", 36, 84), ("102", 36, 84), ("103", 42, 84), ("104", 32, 84), ("105", 36, 96)]], got)

got = [(x["kind"], [(e["mark"], e["w"], e["h"]) for e in x["entries"]]) for x in R_(T254("door", "DOOR SCHEDULE", (60, 60), [(60, 80 + 14 * i_, t_) for i_, t_ in enumerate(["1. 12'0\" x 7'0\" WOOD SLIDING DOOR", "2. 3'0\" x 7'0\" WOOD ENTRY DOOR", "3. 2'8\" x 6'8\" WOOD PANEL DOOR", "4. 2'6\" x 6'8\" WOOD PANEL DOOR"])]))]
check("a door list in plain numbered lines is read", got == [("door", [("1", 144, 84), ("2", 36, 84), ("3", 32, 80), ("4", 30, 80)])], got)
got = [[(e["desc"], e["qty"]) for e in x["entries"]] for x in R_(T254("accessory", "TOILET ACCESSORY SCHEDULE", (60, 60), [(60, 80 + 14 * i_, t_) for i_, t_ in enumerate(["(2) 36\" GRAB BARS", "(1) MIRROR 24\" X 36\"", "(3) SOAP DISPENSERS"])]))]
check("and an accessory list whose lines begin with the count", got == [[("36\" GRAB BARS", 2), ("MIRROR 24\" X 36\"", 1), ("SOAP DISPENSERS", 3)]], got)
t_ = lambda *ls_: [(x[1], x[2]) for x in schedtable.titles([(60, 40 + 12 * i_, 60 + 6 * len(l_), 50 + 12 * i_, l_) for i_, l_ in enumerate(ls_)])]
check("a note behind the name on the same line is no part of the name", t_("DOOR SCHEDULE NOTE: CONTRACTOR TO VERIFY ALL OPENINGS") == [("DOOR SCHEDULE", "door")], t_("DOOR SCHEDULE NOTE: CONTRACTOR TO VERIFY ALL OPENINGS"))
check("a sheet with nothing but numbers and sizes under WINDOW may hold a list", schedtable._just_sizes([(0, 0, 9, 9, "WINDOW NO.")] + [(0, 0, 9, 9, "6'-0\"x7'-0\"")] * 5) and not schedtable._just_sizes([(0, 0, 9, 9, "6'-0\"x7'-0\"")] * 5))

m = T235("finish", "ROOM FINISH SCHEDULE", ["NO.", "ROOM NAME", "FLOOR", "BASE", "CEILING", "REMARKS"], [["001", "ENTRY", "WOC", "RB", "ACT", ""]])
st_ = {"kind": "finish", "title": "ROOM FINISH SCHEDULE", "bbox": [50, 50, 500, 120], "ruled": True, "columns": [{"name": n_, "over": []} for n_ in ("NO.", "ROOM NAME", "FLOOR", "BASE", "CEILING", "REMARKS")],
       "rows": [{"y0": 70, "y1": 90, "cells": ["001", "ENTRY", "WOC", "RB", "APC**", ""], "spill": [], "guessed": False}, {"y0": 90, "y1": 110, "cells": ["002", "HALL", "RT*", "RB*", "APC", ""], "spill": [], "guessed": False}]}
word_ = lambda x_, y_, t_: [(x_ + 6 * sum(len(q_) + 1 for q_ in t_.split()[:i_]), y_, x_ + 6 * sum(len(q_) + 1 for q_ in t_.split()[:i_]) + 6 * len(w_), y_ + 8, w_, 0, 0, i_) for i_, w_ in enumerate(t_.split())]
schedules._by_star(st_, word_(60, 130, "* EXISTING TO REMAIN") + word_(60, 145, "** REWORK THE GRID"))
got = [r_["cells"] for r_ in st_["rows"]]
check("a star under a finish table that says EXISTING TO REMAIN keeps that finish out of the count", got == [["001", "ENTRY", "WOC", "RB", "APC", "** REWORK THE GRID"], ["002", "HALL", "EXISTING RT", "EXISTING RB", "APC", "* EXISTING TO REMAIN"]], got)
m = schedules.meaning(st_)
check("and the room keeps no new floor there", [e["floor"] for e in m["entries"]][0] == "WOC" and not re.search(r"^RT", str([e["floor"] for e in m["entries"]][1])) if (re := __import__("re")) else False, [e["floor"] for e in m["entries"]])

m = T235("door", "DOOR SCHEDULE", ["NO.", "WTH", "HEIGHT", "TYPE", "HARDWARE", "REMARKS"], [["1", "3-0", "7-0", "A", "LK-EX-26D", ""], ["2", "2-8", "7-0", "A", "", "EXISTING DOOR TO REMAIN"]])
check("sizes like 3-0 are feet and inches, and EX inside a catalog number is not existing", [(e["w"], e["h"], e["status"]) for e in m["entries"]] == [(36, 84, "new"), (32, 84, "existing")], [(e["w"], e["h"], e["status"]) for e in m["entries"]])
m = T235("door", "DOOR SCHEDULE", ["NO.", "WIDTH", "HEIGHT", "TYPE"], [["1", "8'-0\"", "16'-0\"", "OVERHEAD GARAGE DOOR"], ["2", "3'-0\"", "7'-0\"", "A"]])
check("a garage door with its height first is turned round and says so", (m["entries"][0]["w"], m["entries"][0]["h"]) == (192, 96) and any("height stands first" in f for f in m["entries"][0]["flags"]), m["entries"][0])
m = T235("window", "WINDOW SCHEDULE", ["#", "CALLOUT", "R.O. WIDTH", "R.O. HEIGHT", "TYPE"], [["1", "2'6\"x3'6\"", "2'6 1/2\"", "3'6 1/2\"", "DBL HUNG"], ["2", "2'4\"x3'6\"", "2'4 1/2\"", "2'0 1/2\"", "DBL HUNG"], ["3", "SKYLIGHT", "3'0\"", "1'6\"", "FIXED"]])
got = [(e["w"], e["h"], any("do not fit" in f for f in e["flags"])) for e in m["entries"]]
check("a window's own size beside its rough opening counts, and one that does not fit the opening says so", got == [(30, 42, False), (28, 42, True), (36, 18, False)], got)

pg = T268("PLUMBING FIXTURE INSTALLATION SCHEDULE", (200, 44), [60, 110, 260, 310, 360, 620, 760], 60, ["TAG", "DESCRIPTION", "WASTE", "VENT", ["BASIS OF DESIGN SPECIFICATIONS REFER TO THE", "SPECIFICATIONS FOR APPROVED EQUALS"], "MOUNTING HEIGHT"], [["L-1", "WALL HUNG LAVATORY", "2\"", "1 1/2\"", "MAKER ONE, MODEL 10", "30\""], ["WC-1", "FLOOR WATER CLOSET", "4\"", "2\"", "MAKER TWO, MODEL 20", "15\""]])
got = [[e["mark"] for e in x["entries"]] for x in R_(pg)]
check("a long heading that sends the reader elsewhere does not hide the table", got == [["L-1", "WC-1"]], got)
xs_ = [60, 110, 230, 290, 500, 700]
pg = T268("", None, xs_, 60, ["003", "WALL PANELS", "FRP-1", "SMOOTH PANEL", "COLOR: GREY"], [["001", "CARPET TILE", "CPT-1", "LOOP PILE 24X24", "BY OWNER"], ["002", "RESILIENT", "RES-1", "SHEET GOODS", "BY OWNER"], ["004", "WALL PAINT", "PT-1", "SATIN ACRYLIC", "BY OWNER"]])
pg.insert_text((300, 50), "MATERIALS LEGEND", fontsize=11)
got = [[(e["mark"], e["desc"]) for e in x["entries"]] for x in R_(pg)]
check("a material list in boxes without headings keeps what each thing is and its color", got and ("CPT-1", "CARPET TILE; LOOP PILE 24X24; BY OWNER") in got[0] and len(got[0]) == 4, got)

rows_ = [{"cells": [t_]} for t_ in ("A", "8", "c", "D", "-", "F", "S", "H", "1", "J", "K", "u")]
schedpic._in_turn(rows_, 0)
check("marks a picture gives wrong are told from the ones above and under them, but not past the end", [r_["cells"][0] for r_ in rows_] == [*"ABCDEFGHIJK", "u"] and rows_[1].get("told") and not rows_[0].get("told"), [r_["cells"][0] for r_ in rows_])
rows_ = [{"cells": [t_]} for t_ in ("101", "104", "A3", "110", "B", "7", "12")]
schedpic._in_turn(rows_, 0)
check("marks that do not run in turn are left alone", [r_["cells"][0] for r_ in rows_] == ["101", "104", "A3", "110", "B", "7", "12"])
got = [w[4] for w in schedpic._spelled((60, 40, 200, 52), [(60, 60, 90, 68, "TYPE", 0, 0, 0), (100, 60, 150, 68, "R.OwtOTH", 0, 0, 1), (160, 60, 200, 68, "HEIGHT", 0, 0, 2), (60, 80, 90, 88, "WLDTH", 0, 0, 3)])]
check("a heading a picture gives with a letter wrong is put right beside another heading, a word in the rows is not", got == ["TYPE", "R.O. WIDTH", "HEIGHT", "WLDTH"], got)
keep_, reads_ = schedpic._strip, {0: ["26\"", "2a\"", "60\"", "24\""], 1: ["70\"", "To\"", "70\"", "ro\""]}
schedpic._strip = lambda page, x0, y0, x1, y1, dpi, td: [(10 * i_, 10 * i_ + 8, 0, t_) for i_, t_ in enumerate(reads_[int(x0 > 50)])]
rows_ = [{"y0": 10 * i_ - 1, "y1": 10 * i_ + 9, "cells": [a_, b_]} for i_, (a_, b_) in enumerate(zip(reads_[0], reads_[1]))]
lost_ = schedpic._foot_marks(None, {"kind": "door", "columns": [{"name": "WIDTH"}, {"name": "HEIGHT"}]}, rows_, [(0, 40), (60, 90)], None)
check("26 by 70 is 2'-6\" by 7'-0\" where the foot marks are lost, and a width that is not sure stays as it was read", lost_ and [r_["cells"] for r_ in rows_] == [["2'-6\"", "7'-0\""], ["2a\"", "7'-0\""], ["6'-0\"", "7'-0\""], ["2'-4\"", "7'-0\""]], [r_["cells"] for r_ in rows_])
reads_ = {0: ["26\"", "30\"", "36\"", "24\""], 1: ["80\"", "80\"", "84\"", "80\""]}
rows_ = [{"y0": 10 * i_ - 1, "y1": 10 * i_ + 9, "cells": [a_, b_]} for i_, (a_, b_) in enumerate(zip(reads_[0], reads_[1]))]
check("a table that is in inches stays in inches", not schedpic._foot_marks(None, {"kind": "door", "columns": [{"name": "WIDTH"}, {"name": "HEIGHT"}]}, rows_, [(0, 40), (60, 90)], None) and rows_[0]["cells"] == ["26\"", "80\""], [r_["cells"] for r_ in rows_])
schedpic._strip = keep_
if docintel.tessdata():
    art = T268("WINDOW SCHEDULE", (200, 44), [60, 140, 260, 380, 620], 60, ["MARK", "WIDTH", "HEIGHT", "DESCRIPTION"], [[m_, "3'-0\"", "4'-0\"", "FIXED WINDOW BY OWNER"] for m_ in ("A", "B", "C", "D", "E")], rh=26, size=11)
    copy_ = pymupdf.open().new_page(width=1500, height=900)
    copy_.insert_image(copy_.rect, pixmap=art.get_pixmap(dpi=200))
    copy_.insert_text((200, 44), "WINDOW SCHEDULE", fontsize=11, render_mode=3)
    for i_ in range(5):
        copy_.insert_text((264, 96 + 26 * i_), "4'-O\"", fontsize=11, render_mode=3)
        copy_.insert_text((384, 96 + 26 * i_), "FIXED WINDOW ElY OUJNER ElARS", fontsize=11, render_mode=3)
    got = [[(e["mark"], e["w"], e["h"], e["remarks"] or e["desc"]) for e in x["entries"]] for x in schedules.read(copy_, copy_.get_text("words"), copy_.get_drawings(), docintel.tessdata())]
    check("a scanned sheet with a poor text layer under it is read from its picture", len(got) == 1 and [g[:3] for g in got[0]] == [(m_, 36, 48) for m_ in "ABCDE"] and "ElY" not in str(got), got)

import scheddoubt  # noqa: E402
pg = T254("material", "NEW FLOOR FINISH LEGEND:", (60, 60), [(120, 90 + 24 * i_, t_) for i_, t_ in enumerate(["VCT FLOORING: TIGER", "VCT FLOORING: WHITE", "CARPET FLOORING: SMOKE", "EXISTING TILE SHALL REMAIN"])])
got = scheddoubt.unread(pg.get_text("words"), pg.get_drawings(), 1500, 900, R_(pg))
check("a floor legend beside patches of hatching, with no codes, is read or named", R_(pg) or [u["title"] for u in got] == ["NEW FLOOR FINISH LEGEND:"] or any("FLOOR FINISH LEGEND" in u["title"] for u in got), got)
pg = T268("ROOM FINISH SCHEDULE", (200, 44), [60, 120, 260, 340, 420, 520, 640], 60, ["NO.", "ROOM NAME", "FLOOR", "BASE", "WALLS", "CEILING"], [["101", "LAB", "", "", "", ""], ["102", "TOILET", "RES-1", "RB-1", "PT-1", "ACT"], ["103", "TITLE", "", "", "", ""], ["152", "MUSIC", "CPT-1", "RB-1", "PT-1", "ACT"]])
got = scheddoubt.unread(pg.get_text("words"), pg.get_drawings(), 1500, 900, R_(pg))
check("rooms with nothing after their name are not reported as missing", not got, got)

print(f"\n{'ALL SCHEDULE CHECKS PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)
