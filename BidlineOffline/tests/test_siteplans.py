"""A site plan is not priced as a floor of the house (woodwalls.land), and a handful of walls is not called steady (surety)."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())

import surety, woodwalls

FAILS = []


def check(what, ok, got=None):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


sheet = lambda i, title, ft, n=12, **k: {"id": i, "title": title, "kind": "drawing", "ppf": 18.0, "walls": [{"code": "WD-WALL-2X4", "len_ft": ft / n, "o": "h", "a": 0, "b": 18.0 * ft / n, "c": 40.0 * j, "thick_in": 4.5} for j in range(n)], **k}
pick = lambda *q: woodwalls.counted({"sheets": list(q)})
land = lambda title, **k: woodwalls.land({"title": title, **k})
check("site, plot, planting and grading plans show the lot", all(land(t) for t in ("PROPOSED SITE PLAN", "Plot Plan", "LANDSCAPE PLAN", "PLANTING PLAN", "GRADING AND DRAINAGE PLAN", "SURVEY")))
check("a floor plan is not one, also when the site is drawn beside it", not any(land(t) for t in ("FIRST FLOOR PLAN", "FIRST FLOOR / SITE PLAN", "FLOOR PLANS", "PROPOSED PLANS", "BASEMENT PLAN", "UNIT 2 LAYOUT")))
check("a floor named under a drawing of a site sheet keeps it", not land("SITE PLAN", plans=["FIRST FLOOR PLAN"]))
check("a landscape sheet by its number, when its title names no plan", land("", sheet_no="L6.2") and land("DETAILS", sheet_no="C-501") and not land("FIRST FLOOR PLAN", sheet_no="L1") and not land("", sheet_no="A1.1"))
check("a site plan is never the house, even when it is the only sheet with walls", pick(sheet("a", "PROPOSED SITE PLAN", 375)) == [] and pick(sheet("a", "PROPOSED SITE PLAN", 375), sheet("b", "DETAILS", 80, sheet_no="L6.2")) == [])
check("beside a floor plan the floor plan is priced", pick(sheet("a", "SITE PLAN", 400), sheet("b", "FIRST FLOOR PLAN", 150)) == ["b"])
check("a sheet with no title still counts as one floor", pick(sheet("a", "", 100, sheet_no="A1")) == ["a"])

proj = lambda n: {"info": {"name": "t", "kind": "gc"}, "takeoff": [{"method": "geometry", "trace": [{"sid": "a"}]}], "sheets": [sheet("a", "FLOOR PLAN", 70, n)]}
few = lambda n: [w["what"] for w in (surety.judge(proj(n)) or {}).get("why", []) if w["what"].startswith("Only ")]
check("five walls on the priced sheet are told as too few", len(few(5)) == 1 and "Only 5 walls" in few(5)[0] and surety.judge(proj(5))["level"] != "steady", (few(5), (surety.judge(proj(5)) or {}).get("level")))
check("a floor with a dozen walls gets no such line", few(12) == [])

print()
print("site plans: all checks pass" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
