"""Doors, windows and cased openings of a wood-framed house, taken out of the wall board and the wall paint.

The wall reader measures a wall straight past its openings. Board is bought for a small opening all the same, since the piece cut
out is waste, so only openings over BIG square feet come out of the board. Paint is not: every opening comes out of the painted
wall. The rule and the sizes used where a schedule gives none are BidLine's own, as assumptions."""
import re

import elevations
import woodwalls

BIG = 30                                                                # SF
WINDOW = 15                                                             # SF: a window is priced as 3 x 5 ft
SIZE = re.compile(r"(\d{1,2})\s*'\s*-?\s*(\d{1,2})?\s*\"?\s*[xX×]\s*(\d{1,2})\s*'\s*-?\s*(\d{1,2})?")
USUAL = {"DOOR-GARAGE": 63, "DOOR-PATIO": 40, "DOOR-ALUM": 21, "DOOR-RES-EXT": 20, "DOOR-RES": 17, "": 25}   # "" is a cased opening
OUTSIDE = ("DOOR-GARAGE", "DOOR-PATIO", "DOOR-ALUM", "DOOR-RES-EXT")


def scheduled(p):
    """[(item or "" for a cased opening, SF, description)] from the fullest door schedule of the set."""
    best = []
    for s in woodwalls._live(p):
        got = []
        for sch in s.get("schedules") or []:
            for e in sch["entries"] if sch.get("kind") == "door" else []:
                if e.get("status") in ("existing", "salvaged"):              # there already, or left out by the estimator
                    continue
                d = e.get("desc") or ""
                code = "" if e.get("status") == "opening" or re.search(r"CASED|OPENING ONLY|NO DOOR", d, re.I) else woodwalls.door(e, True)
                m = SIZE.search(d)
                sf = e["w"] * e["h"] / 144 * (e.get("leaves") or 1) if e.get("w") and e.get("h") else (int(m[1]) + int(m[2] or 0) / 12) * (int(m[3]) + int(m[4] or 0) / 12) if m else 0
                got += [(code, sf if 6 <= sf <= 200 else USUAL.get(code, 20), d)] * max(1, min(99, int(e.get("qty") or 1)))
        best = max(best, got, key=len)
    return best


def _between(code, d):
    """True where a door to the garage is inside the house: it has board on both sides."""
    return code == "DOOR-RES-EXT" and re.search(r"GARAGE\s*/|/\s*GARAGE", d, re.I) is not None


def from_board(p, h):
    """(sheet id, SF, how): openings over 30 SF, less the gaps the wall reader left at them already. None when there are none."""
    use = [s for s in woodwalls._live(p) if s["id"] in woodwalls.counted(p)]
    use = [s for s in use if any(w["code"] in woodwalls.WALLS for w in s.get("walls") or [])]
    if not use:
        return None
    doors = scheduled(p)
    inn = [2 * sf for c, sf, d in doors if sf > BIG and c not in OUTSIDE]
    seen = [w * t for _, v in elevations.chosen(p, woodwalls.widest(p)) or [] for w, t in v["openings"]]
    gross = sum(woodwalls.run_through(s) for s in use) * h
    out = [sf for sf in seen if sf > BIG] if seen and sum(seen) <= .5 * gross else [sf for c, sf, d in doors if sf > BIG and c in OUTSIDE]
    ft = lambda s, o: sum(w["len_ft"] for w in s["walls"] if w["code"] in woodwalls.WALLS and bool(w.get("outside")) == o)
    gap = lambda o: sum(woodwalls.run_through(s, o) - ft(s, o) for s in use) * h
    sf = max(0.0, sum(inn) - 2 * gap(False)) + max(0.0, sum(out) - gap(True))
    n = len(inn) + len(out)
    return (use[0]["id"], round(sf, 1), f"less {n} opening{'s' if n > 1 else ''} over {BIG} SF, {sf:,.0f} SF") if sf >= 1 else None


def from_paint(p, f):
    """SF of openings in the walls that are painted: both faces inside the house, one of an outside wall, none in the garage."""
    doors = scheduled(p)
    inside = [sf for c, sf, d in doors if c and c not in OUTSIDE]
    each = sum(inside) / len(inside) if inside else USUAL["DOOR-RES"]
    sf = 2 * each * (f.get("inside_doors") or 0) + WINDOW * (f.get("windows") or 0)
    for c, a, d in doors:
        if not c:
            sf += 2 * a
        elif c in OUTSIDE and c != "DOOR-GARAGE" and (_between(c, d) or not re.search(r"GARAGE", d, re.I)):
            sf += a
    return sf
