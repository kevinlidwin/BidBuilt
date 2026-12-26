"""Windows, doors and gables read from the outside elevations of houses BidLine draws itself, where every one is known.  python tests/test_elevations.py"""
import os, sys, tempfile
import numpy as np
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf  # noqa: E402
import drawgen, drawlearn, drawsheets, elevations, geometry, wallsense  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def views(brief):
    """(what the elevation sheets say, windows and doors in the outside walls as drawn)."""
    m, _ = drawgen.build(drawgen.clean_brief(brief), drawlearn.sizes())
    data, _ = drawsheets.pdf(m, drawlearn.habits(), {"project": "Test", "lines": [], "draft": True}, {})
    out = []
    for i, g in enumerate(pymupdf.open("pdf", data)):
        t = g.get_text()
        ppf = geometry.detect_scale(t)[0]
        v = elevations.read(g.get_drawings(), g.rect, g.get_text("words"), ppf, "") if ppf and "ELEVATION" in t.upper() else []
        if v:
            out.append({"id": str(i), "elevations": v})
    walls = {e["id"] for e in m["els"] if e["kind"] == "wall" and e.get("roof")}
    return elevations.totals({"sheets": out}), sum(e["kind"] in ("door", "window") and e.get("host") in walls for e in m["els"])


got, real = views({"beds": 3, "baths": 2, "garage": 2, "sf": 1600})
check("Every window and door, both gables, four sides", got and (got["count"], got["gables"], got["sides"]) == (real, 2, 4), (got, real))
check("Gable area", got and abs(got["gable"] / 264 - 1) < 0.05, got)
got, real = views({"beds": 3, "baths": 2, "garage": 2, "sf": 1600, "roof": "hip"})
check("A hip roof has no gables", got and got["gables"] == 0 and got["count"] == real, (got, real))

# which drawings count
view = lambda side, was=False, wide=40, n=1: {"title": side, "sides": [side], "was": was, "option": "", "wide": wide, "openings": [[3, 5]] * n, "boxes": [], "gables": [], "hips": 0}
tot = lambda *v, **k: elevations.totals({"sheets": [{"id": "a", "elevations": list(v)}]}, **k)
check("Proposed drawings go before existing ones", tot(view("front", True, n=9), view("front", n=2))["count"] == 2)
check("Each side counts once", tot(view("front"), view("front"), view("rear"))["count"] == 2)
check("A drawing far wider than the building is left out", tot(view("front"), view("rear", wide=200), widest=75)["count"] == 1)

# walls: a counter beside a wall, and dimension lines with end marks
P = 18.0
strip = np.array([[0, 0, 20 * P, 0, 0.4 * P], [0, 1.2 * P, 15 * P, 1.2 * P, 2 * P], [0, 9 * P, 20 * P, 9 * P, 1.6 * P]])
check("A counter along a wall is not a wall; a thick wall by itself is", wallsense._beside(strip, P).tolist() == [False, True, False], wallsense._beside(strip, P))
print("elevations:", "all checks pass" if not FAILS else f"{len(FAILS)} failed: {FAILS}")
sys.exit(bool(FAILS))
