"""Deck edges and lines outside the house are not priced as walls (app/openair.py), and a floor left out is told (app/surety.py)."""
import copy, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())

import openair, planfix, woodwalls

FAILS = []
F = 18.0            # points per foot


def check(what, ok, got=None):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


def wall(a, b, thick=4.5, **k):
    return {**planfix.made((a[0] * F, a[1] * F), (b[0] * F, b[1] * F), F, thick), "code": "WD-WALL-2X4", **k}


def house(deck=True, bed=True):
    """A house 30 by 20 ft with one partition, a deck 12 by 8 ft behind it and a planting bed in the yard."""
    w = [wall((0, 0), (30, 0), 6), wall((30, 0), (30, 20), 6), wall((30, 20), (0, 20), 6), wall((0, 20), (0, 0), 6), wall((14, 0), (14, 20))]
    if deck:
        w += [wall((8, 20), (8, 28)), wall((8, 28), (20, 28)), wall((20, 28), (20, 20))]
    if bed:
        w += [wall((40, 2), (46, 2)), wall((46, 2), (46, 6)), wall((46, 6), (40, 6)), wall((40, 6), (40, 2))]
    return w


pt = lambda x, y: (x * F, y * F)
ROOMS = [pt(7, 10), pt(22, 10)]
W = house()
got = openair.outside_both(W, [], F, [pt(14, 24)], ROOMS)
check("the three edges of a deck are open air on both sides", {5, 6, 7} <= set(got), got)
check("so is a planting bed out in the yard", {8, 9, 10, 11} <= set(got), got)
check("no wall of the house is taken", not set(got) & {0, 1, 2, 3, 4}, got)
got = openair.outside_both(W, [], F, [], ROOMS)
check("a shape against the house with no name in it goes too, the house stays", not set(got) & {0, 1, 2, 3, 4}, got)
W2 = house()
got = openair.outside_both(W2, [], F, [], ROOMS + [pt(14, 24)])
check("a named room in that shape keeps its walls", not set(got) & {0, 1, 2, 3, 4, 5, 6, 7}, got)
W3 = [{**w, "stays": True} if i in (5, 6, 7) else w for i, w in enumerate(house())]
check("walls that are there already are left as they are", not set(openair.outside_both(W3, [], F, [pt(14, 24)], ROOMS)) & {5, 6, 7})
W4 = [{**w, "hand": True} if i == 6 else w for i, w in enumerate(house())]
check("a line you marked as a wall is never taken", 6 not in openair.outside_both(W4, [], F, [pt(14, 24)], ROOMS))

s = {"id": "a", "walls": house(), "ppf": F, "air": {"decks": [pt(14, 24)], "named": ROOMS}, "notes": []}
ft = openair.mark(s)
off = [i for i, w in enumerate(s["walls"]) if w.get("air")]
check("the sheet's deck and bed are switched off and their feet told", abs(ft - 48) < 1 and all(s["walls"][i]["code"] == "EXISTING" for i in off) and any(n.startswith(openair.NOTE) and "48 ft" in n for n in s["notes"]), (ft, off, s["notes"]))
check("the house's own walls keep their item", all(s["walls"][i]["code"] == "WD-WALL-2X4" for i in range(5)))
ft2 = openair.mark(s)
check("a second pass says the same and writes the note once", abs(ft2 - ft) < 0.01 and sum(n.startswith(openair.NOTE) for n in s["notes"]) == 1, (ft2, s["notes"]))
s["walls"][6] = {**s["walls"][6], "hand": True, "code": "PART-362-2S"}
s["walls"][6].pop("air", None)
ft3 = openair.mark(s)
check("a deck edge you mark as new comes back into the price", s["walls"][6]["code"] == "PART-362-2S" and not s["walls"][6].get("air") and abs(ft3 - 36) < 1, (ft3, s["walls"][6]))
s = {"id": "a", "walls": house(), "ppf": F, "air": {"decks": [pt(14, 24)], "named": ROOMS[:1]}, "notes": []}
check("with fewer than two named rooms nothing is taken", openair.mark(s) == 0 and not any(w.get("air") for w in s["walls"]))
s = {"id": "a", "walls": house()[:5] + [wall((40 + 8 * i, 0), (40 + 8 * i, 20)) for i in range(6)], "ppf": F, "air": {"decks": [], "named": ROOMS}, "notes": []}
check("when it would be much of the sheet nothing is taken", openair.mark(s) == 0 and not any(w.get("air") for w in s["walls"]))
check("a sun porch or three-season porch is a room", not openair.NAMES.search("LIVING") and openair.NAMES.search("REAR DECK") and openair.SHUT.search("3 SEASON PORCH") and openair.SHUT.search("ENCLOSED PORCH") and not openair.SHUT.search("FRONT PORCH"))

# a floor that is named only under its drawing, on a sheet called "Proposed Plans"
import surety
mk = lambda i, no, title, plans, ft: {"id": i, "sheet_no": no, "title": title, "plans": plans, "kind": "drawing", "ppf": F, "framing": {"wood": 3, "metal": 0},
                                      "walls": [{**w, "len_ft": ft / 5} for w in house(False, False)] if ft else []}
p = {"info": {"name": "t", "kind": "gc"}, "takeoff": [{"method": "geometry", "trace": [{"sid": "a"}]}],
     "sheets": [mk("a", "A1.1", "Proposed Plans", ["FIRST FLOOR", "SECOND FLOOR"], 200), mk("b", "A1.2", "Proposed Plans", ["PROPOSED THIRD FLOOR"], 0)]}
j = surety.judge(p)
told = [w["what"] for w in (j or {}).get("why", []) if "walls are not in the price" in w["what"]]
check("a third floor named only under its drawing, with no walls read, is told as left out", len(told) == 1 and "third" in told[0] and "A1.2" in told[0], (told, j and j.get("level")))
p["sheets"][1] = mk("b", "A1.2", "Proposed Plans", ["PROPOSED THIRD FLOOR"], 150)
j = surety.judge(p)
check("with its walls read there is no such warning", not [w for w in (j or {}).get("why", []) if "walls are not in the price" in w["what"]])
p["sheets"][1] = mk("b", "E1", "Electrical Plans", ["THIRD FLOOR POWER"], 0)
j = surety.judge(p)
check("an electrician's sheet is no left-out floor", not [w for w in (j or {}).get("why", []) if "walls are not in the price" in w["what"]])

# a long line that no wall comes near: a roof edge drawn outside the walls, the far edge of a deck
E = house(deck=False, bed=False) + [wall((-2, -4), (32, -4)), wall((2, 22.2), (9, 22.2)), wall((33, 0), (33, 20))]
got = openair.alone(E, F)
check("a roof edge 4 ft outside the wall stands alone", got == [5, 7], got)
check("a short line does not, and a line a foot from a wall does not", 6 not in got and not openair.alone(house(deck=False, bed=False) + [wall((0, 21), (30, 21))], F))
check("the walls of the house never stand alone", not openair.alone(house(), F))
E2 = [dict(w) for w in E]
E2[5]["hand"] = True
E2[7]["stays"] = True
check("a line you marked and a wall that is there already are left", not openair.alone(E2, F))
s = {"id": "1-1", "ppf": F, "walls": [dict(w) for w in E], "notes": [], "air": {"decks": [], "named": []}}
ft = openair.mark(s)
check("it is taken out of the price with no room names on the sheet", round(ft) == 54 and s["walls"][5]["code"] == "EXISTING" and s["walls"][5]["air"] == "WD-WALL-2X4" and any(n.startswith(openair.NOTE) for n in s["notes"]), (ft, s["notes"]))
check("marking again gives the same", round(openair.mark(s)) == 54 and sum(n.startswith(openair.NOTE) for n in s["notes"]) == 1)
lone = {"id": "1-1", "ppf": F, "walls": [wall((0, 40 * i), (30, 40 * i)) for i in range(8)], "notes": [], "air": {"decks": [], "named": []}}
check("a sheet with many lines that stand alone is left as it is", openair.mark(lone) == 0 and all(w["code"] == "WD-WALL-2X4" for w in lone["walls"]))

# a window well against the house, named on three lines
N = house(deck=False, bed=False) + [wall((30, 8), (33, 8)), wall((33, 8), (33, 12)), wall((33, 12), (30, 12))]
def word(text, x, y, n):
    return (x * F - 12, y * F - 4, x * F + 12, y * F + 4, text, n, 0, 0)
NAME = [word("EGRESS", 31.5, 9.3, 0), word("WINDOW", 31.5, 9.9, 1), word("WELL", 31.5, 10.5, 2)]
spot = openair.wells(NAME)
check("a window well named on three lines is found once", len(spot) == 1 and abs(spot[0][0] / F - 31.5) < 0.2 and abs(spot[0][1] / F - 10) < 0.7, spot)
check("a wall, a well room or a bedroom is no window well", not openair.wells([word("WELL", 5, 5, 0), word("ROOM", 5, 8, 1), word("BEDROOM", 9, 9, 2)]))
check("a planting bed is found too", len(openair.wells([(0, 0, 60, 8, "PLANTING", 0, 0, 0), (64, 0, 90, 8, "BED", 0, 0, 1)])) == 1)
got = openair.outside_both(N, [], F, [], ROOMS, spot)
check("the sides of the window well go, the house stays", set(got) == {5, 6, 7}, got)
got = openair.outside_both(N, [], F, [], ROOMS, [pt(7, 10)])
check("the name standing in a room takes nothing of that room", not set(got) & {0, 1, 2, 3, 4}, got)

# stair treads and porch boards
T = house(deck=False, bed=False) + [wall((1 + 0.9 * i, 1), (1 + 0.9 * i, 4)) for i in range(5)]
check("five treads side by side are no walls", openair.boards(T, F) == [5, 6, 7, 8, 9], openair.boards(T, F))
check("three walls of a chase or a closet are left", not openair.boards(house() + [wall((1 + 1.2 * i, 1), (1 + 1.2 * i, 4)) for i in range(3)], F))
check("so are partitions of four stalls 3 ft apart", not openair.boards(house() + [wall((1 + 3 * i, 1), (1 + 3 * i, 5)) for i in range(5)], F))
s = {"id": "1-1", "ppf": F, "walls": [dict(w) for w in T], "notes": [], "air": {"decks": [], "named": []}}
check("they leave the price, and the note says so", round(openair.mark(s)) == 15 and any("stair treads" in n for n in s["notes"]) and [w["code"] for w in s["walls"][:5]] == ["WD-WALL-2X4"] * 5, s["notes"])
check("marking again gives the same", round(openair.mark(s)) == 15 and len(s["notes"]) == 1)

# ---- the title block at the right of the sheet (section 226)
B = house(False, False) + [wall((60, 2 + 9 * i), (72, 2 + 9 * i)) for i in range(3)]
check("lines in the title block are found", openair.title_block(B, F, 74 * F) == [5, 6, 7], openair.title_block(B, F, 74 * F))
check("not on a sheet where the plan itself runs that far, nor without the sheet's size", not openair.title_block(B + [wall((30, 0), (58, 0))], F, 74 * F) and not openair.title_block(B, F, None))
check("nor where most of the walls stand there", not openair.title_block([wall((0, 0), (5, 0)), *[wall((60, 2 + 9 * i), (72, 2 + 9 * i)) for i in range(3)]], F, 74 * F))
s = {"id": "1-1", "ppf": F, "w": 74 * F, "walls": [dict(w) for w in B], "notes": [], "air": {"decks": [], "named": []}}
check("they leave the price", round(openair.mark(s)) == 36 and any("title block" in n for n in s["notes"]), s["notes"])

# ---- loose shapes on a patio, and shafts (section 282)
Y = house(False, False) + [wall((30, 4), (38, 4)), wall((38, 9), (38, 11)), wall((30, 16), (38, 16))]
got = openair.outside_both(Y, [], F, [], ROOMS)
check("a shape in the yard that is shut only because its gaps are taken for doors is open air", {5, 6, 7} <= set(got) and not set(got) & {0, 1, 2, 3, 4}, got)
X = house(False, False) + [wall((14, 8), (19, 8)), wall((19, 8), (19, 13)), wall((19, 13), (14, 13))]
got = openair.outside_both(X, [], F, [], ROOMS)
check("a shaft inside the house stays", not got, got)

# ---- the long side of a garage whose doors leave its corners open (section 292)
G1 = house(False, False) + [wall((60, 0), (60, 21))]
s = lambda *names: {"id": "1-1", "ppf": F, "walls": [dict(w) for w in G1], "notes": [], "air": {"decks": [], "named": ROOMS + list(names)}}
check("a line that stands alone in the yard goes", round(openair.mark(s())) == 21)
check("with a room's name beside it, and nothing between, it is that room's wall", openair.mark(s(pt(51, 10))) == 0)
check("a name further off does not hold it", round(openair.mark(s(pt(42, 10)))) == 21)
walls_ = {"id": "1-1", "ppf": F, "walls": house()}
said = lambda t: len(openair.spaces(walls_, [(100, 100, 160, 108, t, 0, 0, 0)])[1])
check("a line of a table of areas is no room name", said("LIVING:") == 0 and said("LIVING") == 1)
check("guest and sitting rooms are rooms", [len(openair.spaces(walls_, [(100, 100, 130, 108, a, 0, 0, 0), (133, 100, 160, 108, "ROOM", 0, 0, 1)])[1]) for a in ("GUEST", "SITTING")] == [1, 1])

# ---- a sofa and a stair rail on a plan whose walls are filled in (section 292)
fill = lambda ws, v: [{**w, "ink": [v] * 10} for w in ws]
seat = [wall((3, 3), (3, 9)), wall((3, 3), (5.5, 3)), wall((3, 9), (5.5, 9))]
SOLID = fill(house(False, False) + [wall((14, 12), (30, 12)), wall((22, 12), (22, 20))], 0.9)
got = openair.apart(SOLID + fill(seat, 0.0), F)
check("an open shape that touches no filled wall is furniture", got == [7, 8, 9], got)
check("one that touches a wall may be a wall drawn thinner, and stays", not openair.apart(SOLID + fill([wall((0, 6), (8, 6)), wall((8, 6), (8, 10))], 0.0), F))
check("so does everything on a plan that is not filled in", not openair.apart(fill(house(False, False) + seat + [wall((14, 12), (30, 12))], 0.0), F) and not openair.apart(house(False, False) + seat, F))
check("and open lines too long for furniture", not openair.apart(SOLID + fill([wall((3, 3), (3, 18)), wall((3, 3), (12, 3)), wall((12, 3), (12, 18))], 0.0), F))
s = {"id": "1-1", "ppf": F, "walls": SOLID + fill(seat, 0.0), "notes": [], "air": {"decks": [], "named": ROOMS}}
check("it leaves the price, and the note says so", round(openair.mark(copy.deepcopy(s))) == 11 and openair.mark(copy.deepcopy({**s, "told": "by the key"})) == 0)
s["walls"] = [{**w, "code": "PART-362-2S"} for w in s["walls"]]
check("on a job in metal studs too", round(openair.mark_others(s)) == 11 and round(openair.mark_others(s)) == 11)

# ---- a part of the plan that is not in the contract
line = lambda text, x, y, n=0: (x * F - 12, y * F - 4, x * F + 12, y * F + 4, text, n, 0, 0)
check("the note is found on a line of its own", [len(openair.not_ours([line(t, 5, 5)])) for t in ("N.I.C.", "NIC", "NOT IN CONTRACT", "NOT IN SCOPE", "N.I.C - not in contract")] == [1] * 5)
check("a machine that is not in the contract and other words are not", not any(openair.not_ours([line(t, 5, 5)]) for t in ("REFRIGERATOR N.I.C.", "NICHE", "CLINIC", "NEW WORK")))
V = house(False, False) + [wall((30, 0), (50, 0)), wall((50, 0), (50, 20)), wall((50, 20), (30, 20))]
got = openair.around(V, [], F, [pt(40, 10)], ROOMS)
check("its outside walls go, the wall between it and the house stays", got == [5, 6, 7], got)
check("nothing goes when the part has a room's name", not openair.around(V, [], F, [pt(40, 10)], ROOMS + [pt(42, 6)]))
check("nor for a small space such as a cabinet", not openair.around(house(False, False) + [wall((30, 5), (35, 5)), wall((35, 5), (35, 10)), wall((35, 10), (30, 10))], [], F, [pt(32.5, 7.5)], ROOMS))
steel = [{**w, "code": "PART-362-2S"} for w in V]
s = {"id": "1-1", "ppf": F, "walls": steel, "notes": [], "air": {"decks": [], "named": [], "others": [pt(40, 10)]}}
check("on a job in metal studs too, and the note says why", round(openair.mark_others(s)) == 60 and [w["code"] for w in s["walls"]] == ["PART-362-2S"] * 5 + ["EXISTING"] * 3 and any("not in contract" in n for n in s["notes"]), s["notes"])
check("a second pass gives the same", round(openair.mark_others(s)) == 60 and len(s["notes"]) == 1)
s["air"]["others"] = []
check("without the note they come back as they were", openair.mark_others(s) == 0 and all(w["code"] == "PART-362-2S" and "air" not in w for w in s["walls"]) and not s["notes"])

print()
print("open air: all checks pass" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
