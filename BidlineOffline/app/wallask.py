"""The guided check of the Fix the walls page: what to look at first, by the money that hangs on it.

  ask(p, scales)    {"list": [question, ...], "seen": share of the priced walls somebody has looked at, "sheets": {id: dollars}}

A question is about a group of walls on one sheet, its scale, or the choice of floor plans. One answer settles a whole group:
right as it is, all existing, all new, or none of them walls. Single walls in it are changed by a click each."""
import copy

import numpy as np

import doorscale
import planfix
import secondlook
import woodwalls as W

# How often each kind of group was wrong on the houses that were corrected by hand: the share of its feet
DOUBT = {"apart": (0.9, 0.9), "outside": (0.05, 0.4), "inside": (0.12, 0.2), "old": (0, 0.05)}           # (new building, remodel)
USUAL = (110.0, 150.0)          # dollars to a foot of inside and outside wall, where there is too little of it to tell
MISSED = (0.03, 0.15)           # the money in new walls that were not found, against what is priced on the sheet (new building, remodel)
LEAST = 150             # dollars: a question worth less is not asked
_RATE = {}


def _touch(P, by):
    """A number for each wall, the same for walls that come within by of each other. P: x0, y0, x1, y1."""
    lo, hi = np.minimum(P[:, :2], P[:, 2:]) - by / 2, np.maximum(P[:, :2], P[:, 2:]) + by / 2
    near = ((lo[:, None] <= hi[None]) & (lo[None] <= hi[:, None])).all(2)
    of = np.arange(len(P))
    while True:
        new = np.where(near, of[None], len(P)).min(1)
        if (new == of).all():
            return of
        of = new


def lines(s):
    return np.array([[v for e in planfix.ends(w) for v in e] for w in s.get("walls") or []], float).reshape(-1, 4)


def apart(s):
    """For each wall whether it stands well away from the plans on the sheet, in a small group of its own."""
    walls = s.get("walls") or []
    if not walls:
        return []
    of = _touch(lines(s), 5 * s["ppf"])
    ft = np.array([w["len_ft"] for w in walls])
    size = {k: ft[of == k].sum() for k in set(of.tolist())}
    return [bool(size[k] < 0.12 * ft.sum()) for k in of.tolist()]


def runs(s):
    """A number for each wall, the same for the pieces of one wall that go on past a door or a window."""
    walls, ppf = s.get("walls") or [], s.get("ppf") or 1
    out = list(range(len(walls)))
    how = lambda w: (w["o"], w["code"] in W.WALLS, bool(w.get("stays")), bool(w.get("outside")))
    for o in "hv":
        row = sorted((i for i, w in enumerate(walls) if w["o"] == o), key=lambda i: walls[i]["a"])
        for n, i in enumerate(row):
            for j in row[n + 1:]:
                a, b = walls[i], walls[j]
                if b["a"] - a["b"] > 4 * ppf:
                    break
                if abs(a["c"] - b["c"]) < 0.3 * ppf and how(a) == how(b) and b["a"] > a["b"] - 0.3 * ppf:
                    out[j] = out[i]
    return out


def rate(p, price):
    """Dollars to a foot of inside and of outside wall in this house, found by pricing it without them. price(p): its total."""
    info = p["info"]
    use = set(W.counted(p))
    live = [s for s in W._live(p) if s["id"] in use]
    ft = [sum(w["len_ft"] for s in live for w in s["walls"] if w["code"] in W.WALLS and bool(w.get("outside")) == o) for o in (False, True)]
    key = (p["id"], info.get("studs"), info.get("wall_height"), len(use), ft[0] >= 40, ft[1] >= 40)
    if key not in _RATE and price is None:
        return USUAL
    if key not in _RATE:
        base, got = (p.get("totals") or {}).get("total") or 0, [None, None]
        for o in (False, True):
            if ft[o] < 40:
                continue
            q = copy.deepcopy({k: v for k, v in p.items() if k not in ("forecast", "history")})
            for s in q["sheets"]:
                if s["id"] in use:
                    on = [w for w in s["walls"] if w["code"] in W.WALLS and bool(w.get("outside")) == o]
                    if on and s.get("ppf"):
                        s.setdefault("fix", []).append({"do": "mark", "as": "none", "lines": [[v for e in planfix.ends(w) for v in e] for w in on]})
            got[o] = max(0.0, (base - price(q)) / ft[o])
        if len(_RATE) > 200:
            _RATE.clear()
        _RATE[key] = tuple(v if v else u for v, u in zip(got, USUAL))
    return _RATE[key]


METAL = "This looks like a home"            # surety.py again: nothing on the drawings says its studs are wood
FLOORS = ("The drawings show a", "An upper floor is priced", "The walls come from")            # what surety.py says when the choice of sheets may be wrong


def _studs(p, why):
    """Whether a home is priced with metal studs that the drawings hardly name, and nobody has said so."""
    if (p.get("info") or {}).get("studs") or W.framing(p) == "wood":
        return False
    said = [s.get("framing") or {} for s in W._live(p)]
    return any(x["what"].startswith(METAL) for x in why) or any(q.get("home") for q in said) and sum(q.get("metal", 0) for q in said) <= 2


PLAN_FT = 40        # ft of wall read on a sheet for it to be shown as a plan you could price


def plans(p):
    """The sheets that could be a floor of the house: drawings with walls read on them or a floor in their name, that are no plan of the lot.
    [sheet id], the ones priced now first, then by length of wall."""
    use = W.counted(p)
    can = [s for s in W._live(p) if s.get("kind", "drawing") == "drawing" and (s["id"] in use or (sum(w["len_ft"] for w in s.get("walls") or []) >= PLAN_FT or W.stories(s) and s.get("ppf")) and not W.land(s))]
    return [s["id"] for s in sorted(can, key=lambda s: (s["id"] not in use, -sum(w["len_ft"] for w in s.get("walls") or [])))]


def older(p):
    """Sheets set aside as an older issue of another sheet that still could be a floor of the house, because the walls on the two differ
    by more than a tenth. A true second copy reads the same and is not offered. [sheet id], six at most."""
    by = {s["id"]: s for s in p.get("sheets") or []}
    ft = lambda s: sum(w["len_ft"] for w in (s or {}).get("walls") or [])
    out = []
    for s in p.get("sheets") or []:
        if s.get("superseded_by") and s.get("kind", "drawing") == "drawing" and not W.land(s) and (ft(s) >= PLAN_FT or W.stories(s) and s.get("ppf")):
            if abs(ft(s) - ft(by.get(s["superseded_by"]))) > 0.1 * max(ft(s), PLAN_FT):
                out.append(s)
    return [s["id"] for s in sorted(out, key=lambda s: -ft(s))[:6]]


def _pick(p, why=()):
    """The question that comes before all others: are these the floor plans? Not asked once you chose them, or with nothing to choose."""
    import planfix
    use, can, old = W.counted(p), plans(p), older(p)
    if planfix.picked(p) and not (p.get("info") or {}).get("house_asking") or len(can) + len(old) < 2 or not (old or any(i not in use for i in can)):
        return None
    doubts = [x["what"] for x in why if x.get("bad") and x["what"].startswith(FLOORS)]
    return {"kind": "floors", "sheet": (use or can)[0], "what": doubts[0] if doubts else "", "plans": can[:16], "older": old, "dollars": round((p.get("totals") or {}).get("total") or 0), "at": 1.0}


def ask(p, price, scales=None, why=()):
    """scales: {sheet id: (points to a foot by its printed dimensions, how many agree, how many were looked at) or None}"""
    use = W.counted(p)
    live = [s for s in W._live(p) if s["id"] in use and s.get("walls")]
    if _studs(p, why):          # until that is settled no other question can be put in dollars
        s = max(W._live(p), key=lambda s: (s["id"] in use, sum(w["len_ft"] for w in s.get("walls") or [])), default=None)
        if s:
            return {"list": [{"kind": "studs", "sheet": s["id"], "dollars": round((p.get("totals") or {}).get("total") or 0)}], "seen": 0, "sheets": {}}
    if not live or W.framing(p) == "none":
        first = _pick(p, why) if W.framing(p) != "none" else None
        return {"list": [first] if first else [], "seen": 0 if first else 1, "sheets": {}}
    r = rate(p, price)
    worth = lambda ws: sum(w["len_ft"] * r[bool(w.get("outside"))] for w in ws)
    remodel = any(s.get("remodel") for s in live)
    out, all_, seen, by = [], 0.0, 0.0, {}
    for s in live:
        priced = [w for w in s["walls"] if w["code"] in W.WALLS]
        by[s["id"]] = total = worth(priced)
        all_ += total
        seen += worth([w for w in priced if w.get("seen") or w.get("hand")])
        fits = (scales or {}).get(s["id"])
        if s.get("ppf") and not s.get("scale_ok") and total:
            how = agrees(s, fits)
            if how == "off":
                out.append({"kind": "scale", "sheet": s["id"], "how": "off", "dollars": total * abs(s["ppf"] / fits[0] - 1), "at": 1.0, "dims": list(fits)})
            elif how is None:
                doors = s.get("doors") or {}
                if doors.get("fits") is False:          # the doors come out far too wide or too narrow at this scale
                    out.append({"kind": "scale", "sheet": s["id"], "how": "doors", "dollars": total * abs(s["ppf"] / doors["ppf"] - 1), "at": 0.8, "doors": [doors["n"], doors["ft"], doors["ppf"], doorscale.label(doors), bool(doors.get("usual", True))]})
                elif not doors.get("fits"):             # doors of the usual width back the scale up, and nothing is asked
                    out.append({"kind": "scale", "sheet": s["id"], "how": "alone", "dollars": total, "at": 0.12})
        loose, of = apart(s), runs(s)
        groups = {}
        for i, w in enumerate(s["walls"]):
            if w.get("seen") or w.get("hand"):
                continue
            kind = "apart" if w["code"] in W.WALLS and loose[i] else ("outside" if w.get("outside") else "inside") if w["code"] in W.WALLS else "old" if w.get("stays") and remodel and not loose[i] else None
            if kind:
                groups.setdefault(kind, []).append(i)
        for kind, on in groups.items():
            ws = [s["walls"][i] for i in on]
            d = worth(ws)
            doubt = DOUBT[kind][remodel]
            if d >= LEAST and d * doubt >= 0.004 * (p.get("totals") or {}).get("total", 0):
                L = lines({"walls": ws})
                sums = {}
                for i in on:
                    sums.setdefault(of[i], []).append(s["walls"][i])
                big = sorted(((worth(g), max(g, key=lambda w: w["len_ft"])) for g in sums.values()), key=lambda t: -t[0])[:8]
                out.append({"kind": kind, "sheet": s["id"], "ft": round(sum(w["len_ft"] for w in ws)), "dollars": d, "at": doubt, "walls": on, "big": [[*(round(sum(v) / 2, 1) for v in zip(*planfix.ends(w))), round(v)] for v, w in big if v >= max(LEAST, 0.03 * d)],
                            "box": [round(float(v), 1) for v in (*np.minimum(L[:, :2], L[:, 2:]).min(0), *np.maximum(L[:, :2], L[:, 2:]).max(0))], "remodel": remodel})
        if not s.get("whole"):
            more = secondlook.left(s)               # places where the second look sees wall and the sheet has none
            feet = sum(q["ft"] for q in more)
            out.append({"kind": "missing", "sheet": s["id"], "dollars": max(LEAST, total * MISSED[remodel], feet * r[False] * (0.5 if remodel else 1)), "at": 1.0 if remodel or feet >= 8 else 0.5, "remodel": remodel,
                        "more": [len(more), round(feet)]})
    first = _pick(p, why)           # the choice of sheets comes before every question about what is on them
    if first:
        out.append(first)
    for q in out:                   # a wrong scale makes every other answer on that sheet worth little, so it comes before them
        q["order"] = float("inf") if q is first else q["dollars"] * q["at"]
        if q["kind"] == "scale":
            q["order"] = max([q["order"]] + [g["dollars"] * g["at"] + 1 for g in out if g["sheet"] == q["sheet"] and "walls" in g])
    out.sort(key=lambda q: -q.pop("order"))
    for q in out:
        q["dollars"] = round(q["dollars"])
        q["rest"] = sum("walls" in g and g["sheet"] == q["sheet"] for g in out)         # questions one "all of it is right" would answer
    return {"list": out, "seen": round(seen / all_, 3) if all_ else 1, "sheets": {k: round(v) for k, v in by.items()}, "rate": [round(v, 2) for v in r]}


def agrees(s, fits):
    """Whether the printed dimensions back up the scale: "ok", "off", or None when too few of them could be read."""
    if not fits or fits[1] < 5 or fits[1] < 0.5 * fits[2] or not s.get("ppf"):
        return None
    k = s["ppf"] / fits[0]
    return "ok" if 0.94 < k < 1.06 else "off"


def answer(p, s, kind, as_):
    """The correction that an answer about one group of walls comes to."""
    left = [q for q in ask(p, None)["list"] if q["sheet"] == s["id"] and "walls" in q]
    L = lines(s)
    said = lambda on: [[round(float(v), 2) for v in L[i]] for i in on]
    if kind == "all" and as_ == "right" and left:
        return {"do": "mark", "as": "right", "lines": said([i for q in left if q["kind"] != "old" for i in q["walls"]]), "old": said([i for q in left if q["kind"] == "old" for i in q["walls"]])}
    q = next((q for q in left if q["kind"] == kind), None)
    if not q:
        raise ValueError("Those walls were answered already.")
    if as_ not in (("right", "new") if kind == "old" else ("right", "old", "none")):
        raise ValueError("Bidline does not know that answer.")
    if as_ == "right":              # said out loud: priced ones are new, the others existing
        as_ = "old" if kind == "old" else "new"
    return {"do": "mark", "as": as_, "one": kind != "old", "lines": said(q["walls"])}


def swap(p, s, box, kind=None):
    """A box over walls that are not as the question about them says: priced ones become not priced, or the other way round."""
    x0, y0, x1, y1 = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
    ft = {True: 0.0, False: 0.0}
    for w in s.get("walls") or []:
        P, n = planfix.along(w, s["ppf"])
        ft[w["code"] in W.WALLS] += w["len_ft"] / n * float(((P[:, 0] >= x0) & (P[:, 0] <= x1) & (P[:, 1] >= y0) & (P[:, 1] <= y1)).sum())
    if not sum(ft.values()):
        raise ValueError("No wall is in that box.")
    priced = kind != "old" if kind else ft[True] >= ft[False]
    return {"do": "mark", "as": "new" if not priced else "old" if any(q.get("remodel") for q in p["sheets"]) else "none", "box": [x0, y0, x1, y1]}


def flip(p, s, at):
    """One click on a wall: priced becomes not priced and back, along the whole wall past its doors and windows."""
    i = planfix.nearest(s.get("walls") or [], at, s["ppf"])
    if i is None:
        raise ValueError("No wall is close to that place.")
    of, L, w = runs(s), lines(s), s["walls"][i]
    remodel = any(q.get("remodel") for q in p["sheets"])
    as_ = "new" if w["code"] not in W.WALLS else "old" if remodel else "none"
    return {"do": "mark", "as": as_, "one": True, "lines": [[round(float(v), 2) for v in L[k]] for k in range(len(of)) if of[k] == of[i]]}
