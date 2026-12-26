"""Wheelchair access, a first look: doors, halls and toilet rooms of a building model that look too tight, and ramps drawn
with the ramp tool that are too steep, too long in one run, too narrow or without railings.

The measurements come from the 2010 ADA Standards for Accessible Design, a U.S. government publication
(access-board.gov/ada), by section number. Only what a plan shows is looked at. This is a list of things to check,
not a code review: heights, hardware, floor slopes, thresholds, grab bars, signs and the space beside a door's latch are
not looked at, and state or local rules can ask for more."""
import math
import re

import bimgeom as G

DOOR = 32 / 12          # 404.2.3: clear width of a door opening
LOST = 2 / 12           # what an open leaf and its stop take from the leaf width: BidLine's round figure, not from the Standards
ROUTE = 36 / 12         # 403.5.1: clear width of a walking surface
PASS = 60 / 12          # 403.5.3: a route narrower than this needs a passing space
PASS_EVERY = 200.0      # 403.5.3: at most this far apart
SLOPE = 1 / 12          # 405.2: the steepest a ramp may run
RAMP = 36 / 12          # 405.5: clear width of a ramp between its handrails
RISE = 30 / 12          # 405.6: the most one ramp run may rise before a landing
RAILS = 6 / 12          # 405.8: a ramp run that rises more than this needs handrails on both sides
TURN = 60 / 12          # 304.3.1: a turning circle; 603.2.1 asks for a turning space in a toilet room
WC_WIDE, WC_DEEP = 60 / 12, 56 / 12             # 604.3.1: the clearance around a toilet, from its side wall and from its rear wall
HALLS = re.compile(r"\b(hall|hallway|corridor|passage|vestibule|foyer|entry)\b", re.I)
TOILETS = re.compile(r"\b(toilet|restroom|rest room|bath|bathroom|wc|powder|lavatory|washroom|men|women|unisex)\b", re.I)
NOT_FOR_PEOPLE = re.compile(r"overhead|garage|coiling|dock", re.I)
STALLS = ((25, 1), (50, 2), (75, 3), (100, 4), (150, 5), (200, 6), (300, 7), (400, 8), (500, 9))       # stalls in a lot, accessible ones among them (208.2)
SOURCE = "2010 ADA Standards for Accessible Design"


def inches(ft):
    n = round(ft * 12 * 2) / 2
    return f"{n:g} in"


def narrowest(poly):
    """The least width of a room between two facing sides."""
    best = None
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.dist(a, b)
        if L < .25:
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        for j in range(i + 1, n):
            c, d = poly[j], poly[(j + 1) % n]
            M = math.dist(c, d)
            if M < .25 or abs(u[0] * (d[1] - c[1]) - u[1] * (d[0] - c[0])) > .05 * M:
                continue                        # not parallel
            s0, s1 = sorted(((p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]) for p in (c, d))
            lo, hi = max(0.0, s0), min(L, s1)
            if hi - lo < .5:
                continue                        # they do not face each other
            off = (c[0] - a[0]) * -u[1] + (c[1] - a[1]) * u[0]
            mid = (lo + hi) / 2
            p = (a[0] + u[0] * mid - u[1] * off / 2, a[1] + u[1] * mid + u[0] * off / 2)
            if abs(off) > .05 and G.inside(p, poly) and (best is None or abs(off) < best):
                best = abs(off)
    return best


def _to_edge(p, poly):
    out = 1e9
    for a, b in zip(poly, poly[1:] + poly[:1]):
        L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        t = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
        out = min(out, math.dist(p, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)))
    return out


def circle(poly):
    """The diameter of the largest circle that fits inside a room, to about a quarter inch."""
    x0, y0, x1, y1 = min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)
    best, at, step = 0.0, None, max(x1 - x0, y1 - y0) / 24
    for i in range(25):
        for j in range(25):
            p = (x0 + (x1 - x0) * i / 24, y0 + (y1 - y0) * j / 24)
            if G.inside(p, poly):
                r = _to_edge(p, poly)
                if r > best:
                    best, at = r, p
    while at and step > .01:
        step /= 2
        for dx in (-step, 0, step):
            for dy in (-step, 0, step):
                p = (at[0] + dx, at[1] + dy)
                if G.inside(p, poly):
                    r = _to_edge(p, poly)
                    if r > best:
                        best, at = r, p
    return best * 2


def sides(poly):
    """Width and length of the box around a room, turned the way its longest side runs."""
    a, b = max(zip(poly, poly[1:] + poly[:1]), key=lambda s: math.dist(*s))
    L = math.dist(a, b)
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    s = [p[0] * u[0] + p[1] * u[1] for p in poly]
    t = [-p[0] * u[1] + p[1] * u[0] for p in poly]
    return tuple(sorted((max(s) - min(s), max(t) - min(t))))


def _feet(x):
    n = round(x * 12)
    return f"{n // 12} ft {n % 12} in" if n % 12 else f"{n // 12} ft"


def _beside(rail, ramp):
    """Whether a sloping railing runs along this ramp: one sloping leg of it has both ends within a foot of the ramp's outline."""
    P = [tuple(p) for p in ramp.get("poly") or []]
    Q, H = rail.get("path") or [], rail.get("rise") or []          # a railing may run on over landings and more runs
    return any(abs(H[i + 1] - H[i]) > .01 and _to_edge(tuple(Q[i]), P) < 1 and _to_edge(tuple(Q[i + 1]), P) < 1 for i in range(len(Q) - 1) if i + 1 < len(H))


def check(m, sol, T):
    """{"rows": [{"ids", "level", "text", "rule"}], "looked": {"doors", "halls", "toilets"}, "house"}: what looks too tight for a
    wheelchair, and how much was looked at. Objects that come out in a remodel are left out."""
    E = {e["id"]: e for e in m["els"]}
    rows, looked = [], {"doors": 0, "halls": 0, "toilets": 0, "ramps": 0}
    tight = {}
    for i, r in sol["els"].items():
        if r["kind"] != "door" or r.get("ph") == "demo":
            continue
        t, w = T[r["type"]], r["q"]["width"]
        leaves = t.get("leaf") or 0
        if NOT_FOR_PEOPLE.search(t["name"]) or not leaves and w > 8.01:
            continue
        looked["doors"] += 1
        clear = w if t.get("open") or r["type"] == "D-LIFT" else (w / leaves if leaves else w / 2) - LOST      # a pair is judged by one leaf (404.2.2), a sliding door by its open half
        if clear < DOOR - .004:
            host = E.get(E[i].get("host")) or {}
            tight.setdefault((r["type"], round(w, 3), host.get("level")), []).append((i, clear))
    for (ty, w, level), hits in tight.items():
        n, clear = len(hits), hits[0][1]
        what = T[ty]["name"] if abs(w - T[ty]["w"]) < .01 else f"{T[ty]['name'].split(',')[0]}, {inches(w)} wide"
        rows.append({"ids": [i for i, _ in hits], "level": level, "rule": "404.2.3",
                     "text": f"{n} doors: {what}. Each opens" if n > 1 else f"{what}. It opens", "tail": f" about {inches(clear)} clear. An accessible door needs 32 in."})
    for x in rows:
        x["text"] += x.pop("tail")
    for i, r in sol["els"].items():
        if r["kind"] != "room" or not r.get("plan", {}).get("poly"):
            continue
        name, poly = str(E[i].get("name") or ""), r["plan"]["poly"]
        if TOILETS.search(name):
            looked["toilets"] += 1
            d, (short, long) = circle(poly), sides(poly)
            said = []
            if short < WC_DEEP - .01 or long < WC_WIDE - .01:
                said.append(f"is {inches(short)} by {inches(long)}, less than the 60 by 56 in to keep clear at an accessible toilet (604.3.1)")
            if d < TURN - .02:
                said.append(f"fits a turning circle of {inches(d)} at most, not 60 in (603.2.1). A T-shaped space may still fit" if not said else "has no room for a 60 in turning circle (603.2.1)")
            if said:
                rows.append({"ids": [i], "level": r["level"], "rule": "603.2.1" if len(said) == 1 and d < TURN - .02 else "604.3.1", "text": f"{name} " + " and ".join(said) + "."})
        elif HALLS.search(name):
            looked["halls"] += 1
            w = narrowest(poly)
            if w is None:
                continue
            if w < ROUTE - .01:
                rows.append({"ids": [i], "level": r["level"], "rule": "403.5.1", "text": f"{name} is {inches(w)} wide at its narrowest. An accessible route needs 36 in."})
            elif w < PASS - .01 and sides(poly)[1] > PASS_EVERY:
                rows.append({"ids": [i], "level": r["level"], "rule": "403.5.3", "text": f"{name} is {inches(w)} wide and over 200 ft long. A route under 60 in wide needs a place to pass every 200 ft."})
    for i, r in sol["els"].items():
        q = r.get("q") or {}
        if r["kind"] != "shape" or not E[i].get("ramp") or r.get("ph") == "demo" or not q.get("run"):
            continue
        looked["ramps"] += 1
        run, rise, w = q["run"], q["rise"], q["across"]
        said = []
        if rise / run > SLOPE + 1e-4:
            said.append(f"slopes 1 in {run / rise:.1f}, steeper than 1 in 12 (405.2). At 1 in 12 it would be {_feet(rise / SLOPE)} long")
        if rise > RISE + .004:
            said.append(f"rises {inches(rise)} in one run. A run may rise 30 in before a level landing (405.6)")
        if w < RAMP - .004:
            said.append(f"is {inches(w)} wide. A ramp needs 36 in clear between its handrails (405.5)")
        if rise > RAILS + .004 and sum(1 for x in m["els"] if x["kind"] == "railing" and x.get("level") == E[i].get("level") and x.get("rise") and _beside(x, E[i])) < 2:
            said.append("rises more than 6 in and has no sloping railing along both sides (405.8)")
        if said:
            rule = next(k for k in ("405.2", "405.6", "405.5", "405.8") if any(k in s for s in said))
            rows.append({"ids": [i], "level": r["level"], "rule": rule, "text": "This ramp " + ". It ".join(said) + "."})
    stalls = [(i, r) for i, r in sol["els"].items() if r["kind"] == "item" and T[r["type"]].get("draw") == "stall" and r.get("ph") != "demo"]
    if stalls:
        every = round(sum(r["q"].get("count", 1) for _, r in stalls))
        wide = round(sum(r["q"].get("count", 1) for _, r in stalls if T[r["type"]].get("aisle")))
        need = next((n for top, n in STALLS if every <= top), None) or (math.ceil(every * .02) if every <= 1000 else 20 + math.ceil((every - 1000) / 100))
        looked["stalls"] = every
        if wide < need:
            rows.append({"ids": [i for i, _ in stalls], "level": stalls[0][1]["level"], "rule": "208.2", "text": f"The lot has {every:,} parking stall{'s' if every != 1 else ''} and {wide or 'no'} accessible {'one' if wide == 1 else 'ones'}. That many need at least {need}, and one of every six of them wide enough for a van."})
    return {"rows": rows, "looked": looked, "house": m.get("use") == "house", "source": SOURCE}
