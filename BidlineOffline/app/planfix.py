"""Your corrections on a plan: the outside walls you traced, the walls you marked as there already, new or not a wall, and the
walls you drew. They are kept on the sheet as a list, s["fix"], beside what was read, s["read"], and worked in again each time
the takeoff is built, so any of them can be taken back and a new scale or a new read does not lose them."""
import copy
import math

import numpy as np

STEP = 0.25          # feet between the places looked at along a wall
CLOSE = 1.4          # feet from a traced side within which a parallel wall is that same wall
THICK = 6.6          # inches: a thicker wall in a box of new walls is left to the usual rules, so a foundation does not turn into studs
SHORT = 0.75         # feet: a shorter piece is left out


def ends(w):
    return tuple(map(tuple, w["p"])) if w["o"] == "x" else ((w["a"], w["c"]), (w["b"], w["c"])) if w["o"] == "h" else ((w["c"], w["a"]), (w["c"], w["b"]))


def made(a, b, ppf, thick, **k):
    """A wall between two places on the sheet, in points."""
    a, b = (float(a[0]), float(a[1])), (float(b[0]), float(b[1]))
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    if dy <= 0.012 * dx:
        w = {"o": "h", "c": (a[1] + b[1]) / 2, "a": min(a[0], b[0]), "b": max(a[0], b[0])}
    elif dx <= 0.012 * dy:
        w = {"o": "v", "c": (a[0] + b[0]) / 2, "a": min(a[1], b[1]), "b": max(a[1], b[1])}
    else:
        w = {"o": "x", "p": [list(a), list(b)]}
    return {**w, "len_ft": round(math.hypot(dx, dy) / ppf, 2), "thick_in": round(thick, 2), "code": "EXISTING", **k}


def part(w, t0, t1, ppf):
    """The part of a wall between two shares of its length, with all that is known about the wall."""
    if t0 <= 1e-6 and t1 >= 1 - 1e-6:
        return w
    (x0, y0), (x1, y1) = ends(w)
    at = lambda t: (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    q = made(at(t0), at(t1), ppf, w["thick_in"])
    keep = {k: v for k, v in w.items() if k not in ("o", "a", "b", "c", "p", "len_ft")}
    return {**{k: v for k, v in q.items() if k in ("o", "a", "b", "c", "p", "len_ft")}, **keep}


def along(w, ppf):
    """The places looked at along a wall, and how many there are."""
    (x0, y0), (x1, y1) = ends(w)
    n = max(2, int(math.hypot(x1 - x0, y1 - y0) / ppf / STEP))
    t = (np.arange(n) + 0.5) / n
    return np.stack([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t], 1), n


def runs(flags):
    """[(value, first, one past the last)] of the stretches of equal values."""
    out, at = [], 0
    for i in range(1, len(flags) + 1):
        if i == len(flags) or flags[i] != flags[at]:
            out.append((flags[at], at, i))
            at = i
    return out


def inside(P, ring):
    """Whether each place lies inside a traced ring."""
    ring = np.array(ring, float)
    x, y, got = P[:, 0], P[:, 1], np.zeros(len(P), bool)
    for (x0, y0), (x1, y1) in zip(ring, np.roll(ring, -1, 0)):
        if y0 != y1:
            got ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return got


def area(ring):
    a = np.array(ring, float)
    b = np.roll(a, -1, 0)
    return abs(float((a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1]).sum())) / 2


def trace(walls, rings, ppf):
    """The walls with the traced rings as the outside: what was read along a side gives that side its thickness and says
    whether it is there already; what was read inside the rings stays; what lies outside of them goes."""
    sides = [{"a": np.array(a, float), "b": np.array(b, float), "base": bool(op.get("base")), "as": op.get("as"), "seen": []}
             for op in rings for a, b in zip(op["pts"], op["pts"][1:] + op["pts"][:1]) if math.dist(a, b) > 0.3 * ppf]
    for q in sides:
        q["long"] = float(np.hypot(*(q["b"] - q["a"])))
        q["u"] = (q["b"] - q["a"]) / q["long"]
    out = []
    for w in walls:
        P, n = along(w, ppf)
        u = np.subtract(*reversed([np.array(e, float) for e in ends(w)]))
        u = u / max(np.hypot(*u), 1e-9)
        same, within = np.zeros(n, bool), np.any([inside(P, op["pts"]) for op in rings], 0)
        for q in sides:
            if abs(u @ q["u"]) < 0.96:
                continue
            t = (P - q["a"]) @ q["u"]
            off = np.abs((P - q["a"]) @ np.array([-q["u"][1], q["u"][0]]))
            on = (off < CLOSE * ppf) & (t > -0.5 * ppf) & (t < q["long"] + 0.5 * ppf)
            if q["base"] and w["thick_in"] < 6.6:           # a stud wall standing inside the foundation is a wall of its own
                on &= ~(within & (off > 0.45 * ppf))
            if on.any():
                same |= on
                q["seen"].append((t[on].min(), t[on].max(), bool(w.get("stays")), w["thick_in"], off[on].mean()))
        flags = within & ~same
        for yes, i, j in runs(flags.tolist()):
            if yes and (j - i) * STEP >= SHORT:
                out.append({**part(w, i / n, j / n, ppf), "outside": False})
    for q in sides:
        n = max(1, int(q["long"] / ppf / STEP))
        flags = [None] * n
        for t0, t1, stays, thick, off in sorted(q["seen"], key=lambda e: -e[4]):          # the nearest wall says it last
            for i in range(max(0, int(t0 / q["long"] * n)), min(n, int(math.ceil(t1 / q["long"] * n)))):
                flags[i] = stays
        known = [i for i in range(n) if flags[i] is not None]
        flags = [flags[min(known, key=lambda k: abs(k - i))] for i in range(n)] if known else [False] * n
        if q["as"]:
            flags = [q["as"] == "old"] * n
        bits = runs(flags)
        while len(bits) > 1:                # a side changes from old to new at a corner of the addition, not every few feet
            i = min(range(len(bits)), key=lambda i: bits[i][2] - bits[i][1])
            if (bits[i][2] - bits[i][1]) * STEP >= 3:
                break
            for k in range(bits[i][1], bits[i][2]):
                flags[k] = not flags[k]
            bits = runs(flags)
        thick = [e[3] for e in q["seen"] if e[3] <= 14]
        thick = float(np.median(thick)) if thick else 6.0
        whole = made(q["a"], q["b"], ppf, thick, outside=True, hand=True)
        turned = whole["o"] != "x" and (q["b"] - q["a"])[0 if whole["o"] == "h" else 1] < 0
        for stays, i, j in bits:
            t0, t1 = (1 - j / n, 1 - i / n) if turned else (i / n, j / n)
            out.append({**part(whole, t0, t1, ppf), "stays": stays, **({"base": True} if q["base"] else {})})
    return out


def mark(walls, op, ppf):
    """A box says it of all in it, and cuts the walls that run out of it; a place says it of the nearest wall."""
    as_ = op["as"]
    if as_ == "right":              # a whole floor said to be right as it is
        return mark(mark(walls, {**op, "as": "new", "one": True}, ppf) if op["lines"] else walls, {"as": "old", "lines": op["old"]}, ppf) if op["old"] else mark(walls, {**op, "as": "new", "one": True}, ppf)
    say = lambda w: {**w, "stays": as_ == "old", "hand": True}
    if op.get("lines"):             # the walls of one question, each given by its two ends
        out, left = [], []
        ends_ = [np.array([v for e in ends(w) for v in e]) for w in walls]
        whole = set()
        for q in op["lines"]:           # that very wall, or after a new read what lies along it
            i = next((i for i, e in enumerate(ends_) if i not in whole and np.abs(e - q).max() < 0.1), None)
            whole.add(i) if i is not None else left.append(q)
        for i, w in enumerate(walls):
            P, n = along(w, ppf)
            on = np.ones(n, bool) if i in whole else np.any([over(P, w, q, ppf) for q in left], 0) if left else np.zeros(n, bool)
            if not on.any():
                out.append(w)
                continue
            for yes, i, j in runs(on.tolist()):
                if yes and as_ == "none":
                    continue
                q = part(w, i / n, j / n, ppf)
                thick = yes and as_ == "new" and not op.get("one") and not q.get("hand") and q["thick_in"] > THICK
                out.append({**q, "stays": False, "seen": True} if thick else say(q) if yes else q)
        return out
    if op.get("box"):
        x0, y0, x1, y1 = op["box"]
        out = []
        for w in walls:
            P, n = along(w, ppf)
            on = (P[:, 0] >= min(x0, x1)) & (P[:, 0] <= max(x0, x1)) & (P[:, 1] >= min(y0, y1)) & (P[:, 1] <= max(y0, y1))
            for yes, i, j in runs(on.tolist()):
                if yes and as_ == "none":
                    continue
                q = part(w, i / n, j / n, ppf)
                if yes and as_ == "new" and not q.get("hand") and q["thick_in"] > THICK:         
                    q = {**q, "stays": False}
                elif yes:
                    q = say(q)
                out.append(q)
        return out
    i = nearest(walls, op["at"], ppf)
    if i is None:
        return walls
    return [say(w) if k == i else w for k, w in enumerate(walls) if not (k == i and as_ == "none")]


def over(P, w, line, ppf):
    """Which of the places along a wall lie on a line that runs the same way."""
    a, b = np.array(line[:2], float), np.array(line[2:4], float)
    long = max(float(np.hypot(*(b - a))), 1e-9)
    u = (b - a) / long
    e = np.subtract(*map(np.array, reversed(ends(w))))
    if abs(e @ u) < 0.98 * np.hypot(*e):
        return np.zeros(len(P), bool)
    t, off = (P - a) @ u, np.abs((P - a) @ np.array([-u[1], u[0]]))
    return (off < 0.2 * ppf) & (t > -0.1 * ppf) & (t < long + 0.1 * ppf)


def nearest(walls, at, ppf, reach=2.0):
    """The wall under a click, or None."""
    p, best = np.array(at, float), (reach * ppf, None)
    for i, w in enumerate(walls):
        a, b = (np.array(e, float) for e in ends(w))
        t = np.clip((p - a) @ (b - a) / max((b - a) @ (b - a), 1e-9), 0, 1)
        d = float(np.hypot(*(p - a - t * (b - a)))) - w["thick_in"] / 24 * ppf
        if d < best[0]:
            best = (d, i)
    return best[1]


def worked(s):
    """The sheet's walls with every correction in it, from what was read."""
    ppf, was = s["ppf"], s["read"].get("ppf") or s["ppf"]
    walls = []
    for w in copy.deepcopy(s["read"]["walls"]):
        if abs(was / ppf - 1) > 1e-6:
            w["len_ft"], w["thick_in"] = round(math.dist(*ends(w)) / ppf, 2), round(w["thick_in"] * was / ppf, 2)
        walls.append(w)
    rings = [op for op in s["fix"] if op["do"] == "outline"]
    if rings:
        walls = trace(walls, rings, ppf)
    for op in s["fix"]:
        if op["do"] == "mark":
            walls = mark(walls, op, ppf)
        elif op["do"] == "wall":
            walls += [made(a, b, ppf, 4.5 if not op.get("outside") else 6.0, hand=True, outside=bool(op.get("outside")), stays=op.get("as") == "old")
                      for a, b in zip(op["pts"], op["pts"][1:]) if math.dist(a, b) > 0.3 * ppf]
    return walls


def run(p):
    """Works the corrections in on every sheet that has any. oldwalls.settle calls it, after it has told old walls from new on
    the sheets as they were read."""
    for s in p.get("sheets") or []:
        if not s.get("fix"):
            if s.get("read"):           # all corrections were taken back
                s["walls"], s["told"] = s["read"]["walls"], s["read"].get("told")
                s.pop("read")
                if s["told"] is None:
                    s.pop("told")
            continue
        if not s.get("ppf"):
            continue
        if not s.get("read"):
            s["read"] = {"walls": copy.deepcopy(s.get("walls") or []), "told": s.get("told"), "ppf": s["ppf"]}
            for w in s["read"]["walls"]:            # what the basement was sorted into is worked out again with the corrections in it
                if w.pop("lining", None) == "out":
                    w["outside"] = True
                for k in ("frame", "found", "well"):
                    w.pop(k, None)
        s["walls"] = worked(s)
        told = "you" if any(op["do"] == "mark" and op["as"] != "none" or op["do"] == "outline" and op.get("as") for op in s["fix"]) else s["read"].get("told")
        s["told"] = told
        if told is None:
            s.pop("told")
        if s.get("proof") and traced(s):
            s["proof"]["footprint"] = round(sum(area(op["pts"]) for op in s["fix"] if op["do"] == "outline") / s["ppf"] ** 2)


def traced(s):
    return any(op["do"] == "outline" for op in s.get("fix") or [])


def scanned(s):
    """Whether the sheet is a picture: next to no walls could be read on it."""
    return bool(s.get("read")) and sum(w["len_ft"] for w in s["read"]["walls"]) < 25


def picked(p):
    """The sheets you chose to price the walls from, or None when Bidline chooses."""
    ids = (p.get("info") or {}).get("house_sheets")
    live = {s["id"] for s in p.get("sheets") or [] if not s.get("superseded_by")}
    return [i for i in ids if i in live] if ids else None


def keep(p):
    """What to carry over when the drawings are read again."""
    key = lambda s: (s.get("file"), s.get("page"))
    on = set(picked(p) or [])
    return {key(s): {"fix": s.get("fix"), "scale": (s["ppf"], s["scale"]) if s.get("scale_ok") and s.get("ppf") else None, "on": s["id"] in on}
            for s in p.get("sheets") or [] if s.get("fix") or s.get("scale_ok") or s["id"] in on}


def restore(p, kept, again):
    """Puts them back on the same pages. again(s): measures the walls of a sheet at its scale."""
    ids = []
    for s in p["sheets"]:
        q = kept.get((s.get("file"), s.get("page")))
        if not q:
            continue
        if q["on"]:
            ids.append(s["id"])
        if q["scale"]:
            old, (s["ppf"], s["scale"]), s["scale_ok"] = s.get("ppf"), q["scale"], True
            if old != s["ppf"]:
                again(s)
        if q["fix"]:
            s["fix"] = q["fix"]
    if "house_sheets" in p["info"]:
        p["info"]["house_sheets"] = ids or None
