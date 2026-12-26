"""Retaining walls drawn as envelopes, in open schedules and in tables of elevations (invented walls and figures)."""
import os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_wallenv_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import engine, geometry, planchecks, wallenv, walls  # noqa: E402

FAILS = []


def check(what, ok, got=""):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


def combine(*sheets):
    return walls.combine({"sheets": [{"file": "a.pdf", "page": i + 1, "sheet_no": f"W-{i + 1}", "rw": r} for i, r in enumerate(sheets)], "info": {}})


TOP, BOT = [(1000, 50.0), (1050, 52.0), (1100, 51.0)], [(1000, 48.0), (1050, 44.0), (1100, 45.0)]        # (2 + 8) / 2 * 50 + (8 + 6) / 2 * 50 = 600 SF


def sta(s):
    return f"{int(s) // 100}+{s % 100:05.2f}"


def envelope(rotate, name="B-2", line="RWB2", ends=True):
    """One wall drawn as an envelope; its labels may be written up the sheet."""
    d = pymupdf.open()
    p = d.new_page(width=1000, height=700)
    for pts, y in ((TOP, 200), (BOT, 460)):
        for i, (s, e) in enumerate(pts):
            x = 200 + 180 * i
            for k, t in enumerate(([f"BEGIN WALL NO. {name}"] if ends and i == 0 and y == 200 else []) + [f"-{line}- {sta(s)}", f"EL. = {e:.2f}'"]):
                p.insert_text((x + 12 * k, y) if rotate else (x, y + 12 * k), t, fontsize=9, rotate=rotate)
    p.insert_text((330, 600), f"ENVELOPE FOR WALL NO. {name}", fontsize=14)
    return d, p


for r in (0, 90):
    d, p = envelope(r)
    e = wallenv.envelopes(p)
    check(f"an envelope lettered at {r} degrees gives the top and the bottom at every station",
          len(e) == 1 and e[0]["id"] == "RW-B-2" and [q[1:3] for q in e[0]["points"]] == [[50, 48], [52, 44], [51, 45]], e)
rw = walls.read_drawing(p, "W-1")
w = combine(rw)["walls"][0]
check("its length and heights reach the estimate", (w["id"], w["length"], w["avg_ht"], w["max_ht"]) == ("RW-B-2", 100, 6, 8), w)

pr = wallenv._pairs([(1000, 10), (1000, 8), (1050, 12), (1050, 6), (1080, 12.4), (1100, 9)])
check("a wall that runs out to one elevation ends at nothing", pr[-1][1] == pr[-1][2] == 9, pr)
check("a lone label between two stations belongs to the nearer line", len(pr) == 4 and pr[2][1] == 12.4 and 6 < pr[2][2] < 9, pr)

check("walls named together are all found", wallenv.ids("FOR RETAINING WALL NO. A, NO. B AND NO. B-2.") == ["RW-A", "RW-B", "RW-B-2"], wallenv.ids("FOR RETAINING WALL NO. A, NO. B AND NO. B-2."))
check("a bridge's wing wall and a wall that is not named are left out", not wallenv.ids("BRIDGE WING WALL NO. 2") and not wallenv.ids("WALL NOT TO SCALE, WALL NORTH OF ROAD"))
check("a wall in quotes counts only when asked", not walls.find_ids("WALL 'C'") and walls.find_ids("WALLS 'C', 'D' and 'E'", True) == ["RW-C", "RW-D", "RW-E"])
check("RW-1 and RETAINING WALL A read as before", walls.find_ids("RW-1 AND RETAINING WALL A") == ["RW-1", "RW-A"], walls.find_ids("RW-1 AND RETAINING WALL A"))

p.insert_text((100, 640), "USE A SOLDIER PILE RETAINING WALL FOR RETAINING WALL NO. B-2.", fontsize=8)
p.insert_text((700, 300), "SOLDIER PILE WALL NO. B-2", fontsize=9)
p.insert_text((900, 300), "800 SF", fontsize=9)
R = combine(walls.read_drawing(p, "W-1"))
check("a sentence about a wall gives its system", R["walls"][0]["type"] == "Soldier Pile & Lagging", R["walls"][0])
check("a printed area that differs is asked about", R["walls"][0].get("stated_sf") == 800 and any("lists 800 SF" in q["question"] and "600 SF" in q["question"] for q in R["questions"]), R["questions"])

d, p = envelope(0, "1", "RW1")
p.insert_text((100, 640), "SHEET PILE RETAINING WALL NO. 1", fontsize=9)
R = combine(walls.read_drawing(p, "W-1"))
check("a sheet pile wall is priced from its starter price and asks for a quote", R["walls"][0]["type"] == "Sheet Pile" and not R["walls"][0].get("other_system") and any("starter price" in q["subject"] and "1.5 times" in q["question"] for q in R["questions"]), (R["walls"][0], R["questions"]))

d = pymupdf.open()
p = d.new_page(width=1224, height=792)
p.insert_text((80, 90), "WALL SCHEDULE", fontsize=6)
for x, t in ((80, "WALL"), (120, "NOMINAL HEIGHT"), (190, "NOMINAL LENGTH"), (260, "NOTES")):
    p.insert_text((x, 100), t, fontsize=6)
for i, (n, h, L) in enumerate((("'A'", '30-36"', "50'"), ("'B'", '12-18"', "120'"), ("'C'", "4'", "33'"))):
    for x, t in ((80, n), (135, h), (208, L), (260, "Match the walk")):
        p.insert_text((x, 116 + 8 * i), t, fontsize=6)
p.insert_text((30, 124), "D", fontsize=12)                              # a letter of the sheet's border grid
p.insert_text((700, 118), "REMOVE EXISTING WALK", fontsize=6)
p.insert_text((80, 170), "GRAVITY RETAINING WALL (TYP)", fontsize=6)
p.insert_text((80, 177), "WALLS 'A', 'B' and 'C'", fontsize=6)
pts = [(400 + 5 * i, 400 + 0.3 * (i % 2)) for i in range(13)]                 # 60 pt long: 50 ft at 1 in = 60 ft
p.draw_polyline(pts, width=1.4)
for y in range(300, 600, 8):
    p.draw_line((350, y), (1100, y), width=0.3)
p.insert_text((420, 390), "WALL 'A'", fontsize=8)
p.draw_line((380, 420), (900, 420), width=3)                            # a heavy line that is not the wall
for i, v in enumerate((0, 30, 60, 90, 120)):
    p.insert_text((900 + 36 * i - 1.67 * len(str(v)), 734), str(v), fontsize=6)
ppf, label, note = planchecks.bar_scale(p)
check("a sheet without a scale note is measured by its scale bar", ppf and abs(ppf - 1.2) < 0.001 and "60 ft" in label and "scale bar" in note, (ppf, label))
rw = walls.read_drawing(p, "L-6", 1.2, True)
R = combine(rw)
got = {w["id"]: (w["type"], w["length"], w["avg_ht"], w["max_ht"]) for w in R["walls"]}
check("a schedule with no ruled lines is read, heights in inches too", got == {"RW-A": ("Modular Block Gravity", 50, 2.75, 3), "RW-B": ("Modular Block Gravity", 120, 1.25, 1.5), "RW-C": ("Modular Block Gravity", 33, 4, 4)}, got)
check("the same thing missing on several walls is one question", sum("cut or fill" in q["subject"] for q in R["questions"]) == 1 and any(q["subject"] == "3 walls: cut or fill" for q in R["questions"]), [q["subject"] for q in R["questions"]])
segs = walls.wall_lines(rw, "RW-A", 50)
check("the line as long as the schedule says is the one marked", segs and len(segs) == 12 and all(399 <= y <= 402 for s in segs for y in (s[1], s[3])), segs)
check("a wall whose line is not found stays unmarked", walls.wall_lines(rw, "RW-B", 120) == [])

p.draw_polyline([(430 + 5 * i, 440 + (i % 2)) for i in range(29)], width=1.4)                  # as long as wall B, near its name, but another line is nearer
p.draw_line((430, 418), (500, 418), width=1.4)
p.insert_text((440, 412), "WALL 'B'", fontsize=8)
check("a line of the right length that another line stands in front of is not marked", walls.wall_lines(walls.read_drawing(p, "L-6", 1.2, True), "RW-B", 120) == [])

import clientpack, store  # noqa: E402
import server  # noqa: E402
job = store.load_project(server.app.test_client().post("/api/projects", json={"name": "Low walls", "kind": "walls", "state": "NC", "location": "Raleigh, NC"}).get_json()["id"])
job["walls"] = R
job["walls_state"] = {"bid": 100000, "overrides": [], "summary": {"face SF": 420, "sov": [{"desc": "General conditions", "value": 45000}, {"desc": "Wall RW-A - ", "value": 55000}]}}
said = clientpack.data(job)
check("a wall with no location is not followed by a loose dash", [x["desc"] for x in said["sections"]] == ["General conditions", "Wall RW-A"], said["sections"])
check("no soil report, so the scope does not cite one", "geotechnical" not in str(said.get("scope")), said.get("scope"))
check("a price that is mostly general conditions is pointed out", any("45% of the price" in t for _, t in clientpack.checks(job)), clientpack.checks(job))

d = pymupdf.open()
p = d.new_page(width=1000, height=700)
rows = [("10+00.00", "20.50", "18.00", "16.00"), ("10+50.00", "21.00", "15.00", "12.00"), ("11+00.00", "20.00", "17.00", "15.00"), ("11+50.00", "19.00", "18.50", "17.00")]
for x, a, b in ((100, "STA", ""), (180, "TOP OF", "WALL"), (260, "FINISHED", "GRADE"), (340, "TOP OF", "FOOTING")):
    p.insert_text((x, 100), a, fontsize=8)
    p.insert_text((x, 110), b, fontsize=8)
for i, r in enumerate(rows):
    for x, t in zip((100, 180, 260, 340), r):
        p.insert_text((x, 126 + 14 * i), t, fontsize=8)
T = wallenv.open_stations(p)
check("a table of elevations gives the height above the ground in front", [q[3] for q in T] == [2.5, 6, 3, 0.5], T)
check("a slope of 1:14 (H:V) is not a scale", geometry.detect_scale("1:14 (H:V) EXCAVATION") == (None, None) and geometry.detect_scale("SCALE 1:100")[0])
p.insert_text((900, 650), "SHEET", fontsize=6)
p.insert_text((904, 657), "NO.", fontsize=6)
p.insert_text((903, 672), "W-3", fontsize=7)
p.insert_text((500, 300), "A-101", fontsize=20)
check("the number under SHEET NO. names the sheet", engine.guess_sheet_no(p) == "W-3", engine.guess_sheet_no(p))

print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(1 if FAILS else 0)
