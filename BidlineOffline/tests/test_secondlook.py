"""The second look for missed walls (app/secondlook.py): it only marks places, it can be taken out, and the guided check uses it."""
import os, sys, tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf  # noqa: E402

import secondlook  # noqa: E402

FAILS = []


def check(what, ok, got=None):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


P = 18.0


def wall(x0, y0, x1, y1):
    w = {"o": "h", "a": x0 * P, "b": x1 * P, "c": y0 * P} if y0 == y1 else {"o": "v", "a": y0 * P, "b": y1 * P, "c": x0 * P}
    return {**w, "len_ft": abs(x1 - x0) + abs(y1 - y0), "thick_in": 6, "code": "PART-358-2S"}


def house():
    """A house 40 x 26 ft with rooms, walls drawn solid 6 in. thick; the sheet knows every wall but one inside wall."""
    doc = pymupdf.open()
    page = doc.new_page(width=1000, height=800)
    all_ = [wall(5, 5, 45, 5), wall(5, 31, 45, 31), wall(5, 5, 5, 31), wall(45, 5, 45, 31), wall(5, 18, 30, 18), wall(30, 5, 30, 31), wall(18, 18, 18, 31), wall(30, 14, 45, 14), wall(38, 14, 38, 31)]
    for w in all_:
        r = pymupdf.Rect(w["a"], w["c"] - 4.5, w["b"], w["c"] + 4.5) if w["o"] == "h" else pymupdf.Rect(w["c"] - 4.5, w["a"], w["c"] + 4.5, w["b"])
        page.draw_rect(r, color=(0, 0, 0), fill=(0, 0, 0))
    return page, all_


page, walls = house()
gone = walls[5]                 # the long inside wall, 26 ft
s = {"id": "1-1", "ppf": P, "walls": [w for w in walls if w is not gone]}

import numpy as np  # noqa: E402


def seen(img):
    """Stands in for the model: every dark dot of the picture is wall. BidLine's part is what is tested here."""
    return (img[:, :, :3].sum(2) < 200).astype(np.float32)


real, on = secondlook.wall_dots, secondlook.ready
if secondlook.ready():          # the model itself: it runs, and gives a likelihood for every dot
    d = real(np.full((300, 512, 3), 255, np.uint8))
    check("the model runs and gives a likelihood for every dot", d.shape == (300, 512) and 0 <= float(d.min()) and float(d.max()) <= 1, (d.shape, d.min(), d.max()))
else:
    check("without the model or its library the second look is off and nothing fails", secondlook.look(page, s) is None)
secondlook.wall_dots, secondlook.ready = seen, lambda: True
more = secondlook.look(page, s)
hit = [q for q in more if q["box"][0] < gone["c"] < q["box"][2] and q["ft"] >= 8]
check("a wall the sheet does not have is boxed", bool(hit), more)
check("and nothing else is", [q for q in more if q not in hit and q["box"][0] < gone["c"] < q["box"][2]] == more[len(hit):] and sum(q["ft"] for q in more if not q["box"][0] < gone["c"] < q["box"][2]) == 0, more)
full = secondlook.look(page, {"id": "1-1", "ppf": P, "walls": walls})
check("a sheet that has every wall gets nothing", full == [], full)
before = [dict(w) for w in s["walls"]]
secondlook.look(page, s)
check("looking changes no wall", s["walls"] == before)
s["more"] = more
check("the open places are those of the sheet", secondlook.left(s) == more)
s["walls"].append({**gone, "hand": True})
check("a place is closed once a wall is drawn there by hand", secondlook.left(s) == [], secondlook.left(s))
s["walls"].pop()
secondlook.ready = on
keep = secondlook.MODEL
secondlook.MODEL = keep + ".gone"
check("with the model file deleted the second look is off", secondlook.ready() is False and secondlook.look(page, s) is None)
secondlook.MODEL = keep
secondlook.ready = lambda: True
check("a sheet with few walls is not looked at", secondlook.look(page, {"id": "1-1", "ppf": P, "walls": walls[:3]}) is None)
check("places without a second look are none", secondlook.left({"walls": walls}) == [])
note = os.path.join(os.path.dirname(secondlook.MODEL), "README.txt")
check("the model's folder says whose it is and that it is noncommercial", os.path.exists(note) and "NONCOMMERCIAL" in open(note).read() and "CubiCasa5K" in open(note).read())

print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(bool(FAILS))
