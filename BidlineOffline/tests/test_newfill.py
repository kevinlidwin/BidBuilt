"""New walls of a remodel that are filled in (newfill.py), on small plans drawn here.  python tests/test_newfill.py"""
import copy, os, sys, tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import numpy as np, pymupdf  # noqa: E402
import newfill, oldwalls  # noqa: E402

FAILS = []
P = 18.0            # 1/4 in to the foot


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def wall(x0, y0, x1, y1, thick=5.0):
    w = {"o": "h", "a": x0 * P, "b": x1 * P, "c": y0 * P} if y0 == y1 else {"o": "v", "a": y0 * P, "b": y1 * P, "c": x0 * P}
    return {**w, "len_ft": round(abs(x1 - x0) + abs(y1 - y0), 2), "thick_in": thick, "code": "PART-358-2S"}


OLD = [wall(5, 5, 35, 5, 6), wall(5, 25, 35, 25, 6), wall(5, 5, 5, 25, 6), wall(35, 5, 35, 25, 6), wall(18, 5, 18, 25)]
NEW = [wall(18, 14, 26, 14), wall(26, 14, 26, 19), wall(28, 14, 34.8, 14), wall(8, 8, 8, 10.5)]
read = lambda s: [w for w in s["walls"] if not w.get("stays")]
feet = lambda ws: round(sum(w["len_ft"] for w in ws), 1)


def draw(gray=0.75, key=True, new=NEW, window=False, chimney=False, title="PROPOSED FIRST FLOOR PLAN"):
    """A sheet with open old walls and filled new ones, of which only the old ones were read."""
    g = pymupdf.open().new_page(width=1224, height=792)
    def box(w, fill):
        t = w["thick_in"] / 24 * P
        g.draw_rect(pymupdf.Rect(w["a"], w["c"] - t, w["b"], w["c"] + t) if w["o"] == "h" else pymupdf.Rect(w["c"] - t, w["a"], w["c"] + t, w["b"]), color=(0, 0, 0), fill=fill, width=1)
    walls = copy.deepcopy(OLD)
    for w in OLD:
        box(w, (1, 1, 1))
    for w in new:
        box(w, (gray,) * 3)
    if chimney:
        g.draw_rect(pymupdf.Rect(29 * P, 20 * P, 31.5 * P, 22.5 * P), color=(0, 0, 0), fill=(gray,) * 3, width=1)
        g.draw_rect(pymupdf.Rect(29.5 * P, 20.5 * P, 31 * P, 22 * P), color=(0, 0, 0), fill=(1, 1, 1), width=1)
    if window:              # in the top wall: two new pieces with a window between them
        for a, b in ((8, 10), (14, 16)):
            box(wall(a, 5, b, 5, 6), (gray,) * 3)
        for dy in (-3.5, 0, 3.5):
            g.draw_line((10 * P, 5 * P + dy), (14 * P, 5 * P + dy), color=(0.4,) * 3, width=0.6)
    if key:
        for i, (fill, t) in enumerate((((1, 1, 1), "EXISTING WALLS TO REMAIN"), ((gray,) * 3, "NEW WORK"))):
            g.draw_rect(pymupdf.Rect(100, 600 + 25 * i, 150, 609 + 25 * i), color=(0, 0, 0), fill=fill, width=1)
            g.insert_text((165, 609 + 25 * i), t, fontsize=9)
    s = {"id": "a", "title": title, "plans": [title], "kind": "drawing", "vector": True, "ppf": P, "walls": walls, "notes": []}
    oldwalls.mark(g, s, g.get_drawings(), g.get_text("words"))
    return s


s = draw()
check("the filled walls that were not read are found", abs(feet(read(s)) - feet(NEW)) < 1.5, (feet(read(s)), feet(NEW)))
check("the open ones are there already", abs(feet([w for w in s["walls"] if w.get("stays")]) - feet(OLD)) < 1.5, [(w["len_ft"], w.get("stays")) for w in s["walls"]])
check("their thickness is measured to the outside of the lines", all(4.2 < w["thick_in"] < 6 for w in read(s)), [w["thick_in"] for w in read(s)])
check("the samples in the key are not walls", all(max(e[1] for e in oldwalls._ends(w)) < 500 for w in s["walls"]))
check("light gray and dark gray work as well", all(abs(feet(read(draw(gray=q))) - feet(NEW)) < 1.5 for q in (0.35, 0.87)))
w = read(draw(window=True))
top = [q for q in w if q["o"] == "h" and abs(q["c"] - 5 * P) < 3]
check("a window between two new pieces goes with them, the old wall beside them does not", abs(feet(top) - 8) < 1, [(q["a"] / P, q["b"] / P) for q in top])
check("a filled chimney by itself is left out", abs(feet(read(draw(chimney=True))) - feet(NEW)) < 1.5, feet(read(draw(chimney=True))))

# ---- no key: only the plan of the house as it is can say that the fill means new
s = draw(key=False)
check("without a key nothing is decided from one sheet", not s.get("told") and s["fills"], s.get("fills"))
was = draw(key=False, new=[], title="EXISTING FIRST FLOOR PLAN")
check("a fill the existing plan does not have means new", newfill.proven(s, [was]) is not None)
check("one it has as well does not", newfill.proven(s, [draw(key=False, title="EXISTING FIRST FLOOR PLAN")]) is None)
check("and without an existing plan it stays open", newfill.proven(s, []) is None)
q = newfill.put(s["walls"], newfill.proven(s, [was])["walls"], P, True)
check("then its walls are new and the others are not", abs(feet([w for w in q if not w["stays"]]) - feet(NEW)) < 1.5, feet([w for w in q if not w["stays"]]))
fill = newfill.proven(s, [was])
both = [{k: v for k, v in w.items() if k != "filled"} | {"new": not w["stays"]} for w in q]        # all walls as if read from the start
say = lambda old: newfill.agrees([{**w, "stays": old(w)} for w in both], fill, P)
check("the fill and the old plan agree when the open walls stand on the old plan and the filled ones do not", say(lambda w: not w["new"]) and not say(lambda w: True) and not say(lambda w: False), len(both))
says = lambda t: bool(oldwalls.SHADED.search(t))
check("a note that shading means new", [says(t) for t in ("SHADED AREAS DENOTE NEW ADDITIONS", "NEW 2X6 WALLS SHOWN SHADED", "SHADED AREA IS EXISTING", "NEW LAMP SHADES")] == [True, True, False, False])
def pair(note):
    a, b = draw(key=False, new=[], title="EXISTING FIRST FLOOR PLAN"), draw(key=False, new=NEW + [wall(22, 17, 25, 17)])
    a["id"], b["walls"] = "w", b["walls"] + [dict(wall(8, 20, 14, 20))]        # a sofa: open, and not on the old plan
    if note:
        b["shaded"] = True
    oldwalls.settle({"info": {}, "sheets": [a, b]})
    return feet([w for w in b["walls"] if not w.get("stays") and w["o"] == "h" and abs(w["c"] - 20 * P) < 2])
check("with that note what is open is not new, without it that stays open", (pair(True), pair(False)) == (0, 6), (pair(True), pair(False)))
check("the gray of a sample", newfill.tone(np.full((20, 50), 191, np.uint8)) == 191 or abs(newfill.tone(np.full((20, 50), 191, np.uint8)) - 191) <= 4)
check("an open sample has none", newfill.tone(np.full((20, 50), 255, np.uint8)) is None)
wide = np.full((20, 150), 255, np.uint8); wide[:, :50] = 159
check("a sample cut too wide still gives its gray", newfill.tone(wide) is not None and abs(newfill.tone(wide) - 159) <= 4, newfill.tone(wide))
lined = np.full((20, 150), 255, np.uint8); lined[:, ::6] = 0
check("a hatched sample has none", newfill.tone(lined) is None, newfill.tone(lined))

# ---- a plan whose walls all have one gray: what was missed is found by it
def alike(tone, read, *also):
    g = pymupdf.open().new_page(width=1224, height=792)
    for w in OLD + NEW + list(also):
        t = w["thick_in"] / 24 * P
        g.draw_rect(pymupdf.Rect(w["a"], w["c"] - t, w["b"], w["c"] + t) if w["o"] == "h" else pymupdf.Rect(w["c"] - t, w["a"], w["c"] + t, w["b"]), color=(0, 0, 0), fill=(tone,) * 3, width=1)
    s = {"id": "a", "title": "FIRST FLOOR PLAN", "plans": ["FIRST FLOOR PLAN"], "kind": "drawing", "vector": True, "ppf": P, "walls": copy.deepcopy(read), "notes": []}
    oldwalls.mark(g, s, g.get_drawings(), g.get_text("words"))
    return s


s = alike(0.8, OLD)
check("walls missed on a plan filled with one gray are found", abs(feet(s["walls"]) - feet(OLD + NEW)) < 2 and not s.get("told"), (feet(s["walls"]), feet(OLD + NEW)))
check("they are plain walls, not new ones", not any("filled" in w or "stays" in w for w in s["walls"]))
check("black is left out, for letters are black too", feet(alike(0.0, OLD)["walls"]) == feet(OLD))
check("a gray most of the walls do not have says nothing", feet(alike(0.8, [wall(40, 5 + 3 * i, 60, 5 + 3 * i) for i in range(6)] + OLD[:1])["walls"]) == 150)
pavers = [wall(40 + 2 * i, 3, 40 + 2 * i, 27) for i in range(8)]
got = alike(0.8, OLD, *pavers)["walls"]
check("rows of pavers with that gray are no walls", not any(max(e[0] for e in oldwalls._ends(w)) > 38 * P for w in got), feet(got))

print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(bool(FAILS))
