"""Ducts, pipes, trays, conduit and their outlets of an opened building, read back as BidLine's own runs.

An opened file holds straight pieces and separate fittings. Each straight piece is measured from its shape: its center line and
its round or rectangular size. A fitting becomes the point where the center lines of what it connects meet, so the pieces reach
each other there and BidLine works the fitting out again itself. Pieces of one size that follow each other become one run."""
import math
import re

import numpy as np

PIECES = {"Duct": "duct", "Pipe": "pipe", "Cable tray": "tray", "Duct or pipe run": None}
OUTLETS = ("Air outlet", "Sprinkler")
PARTS = ("duct", "pipe", "tray", "outlet")
SAME = .02              # ft: sizes and corners closer than this are the same
CLOSE = .17             # fittings with centers this close are one place
REACH = 6.0             # a fitting whose center would lie farther than this from a piece's end is not followed
_AIR = re.compile(r"duct|\bair\b|luft|kanal|vav", re.I)
_PIPE = re.compile(r"pipe|rohr|water|wasser|sanit|sprink", re.I)

# outside diameter in inches: nominal size (steel and plastic, then copper tube)
_OD = {.84: "1/2", 1.05: "3/4", 1.315: "1", 1.66: "1-1/4", 1.9: "1-1/2", 2.375: "2", 2.875: "2-1/2", 3.5: "3", 4.5: "4", 5.563: "5", 6.625: "6", 8.625: "8", 10.75: "10", 12.75: "12",
       .625: "1/2", .875: "3/4", 1.125: "1", 1.375: "1-1/4", 1.625: "1-1/2", 2.125: "2", 2.625: "2-1/2", 3.125: "3", 4.125: "4"}
_NOM = {"1/2": .5, "3/4": .75, "1": 1, "1-1/4": 1.25, "1-1/2": 1.5, "2": 2, "2-1/2": 2.5, "3": 3, "3-1/2": 3.5, "4": 4, "5": 5, "6": 6, "8": 8, "10": 10, "12": 12}


# ---------------------------------------------------------------- one straight piece
def _frame(u):
    h = np.array([-u[1], u[0], 0.0])
    n = np.linalg.norm(h)
    h = h / n if n > .02 else np.array([1.0, 0, 0])
    return h, np.cross(u, h)


def _axis(P, T, ends, said):
    """The two ends of the center line."""
    mid = (P.min(axis=0) + P.max(axis=0)) / 2
    if len(ends) > 1:
        best = min(((float(np.linalg.norm((a + b) / 2 - mid)), i, j) for i, a in enumerate(ends) for j, b in enumerate(ends[:i]) if np.linalg.norm(a - b) > SAME), default=None)
        if best and best[0] < max(.05, .05 * said):
            return ends[best[2]], ends[best[1]]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    A = np.linalg.norm(n, axis=1)
    n = n[A > 1e-9] / A[A > 1e-9][:, None]
    n = np.where((n[:, 0:1] < -1e-6) | (np.abs(n[:, 0:1]) < 1e-6) & (n[:, 1:2] < -1e-6) | (np.abs(n[:, 0:1]) < 1e-6) & (np.abs(n[:, 1:2]) < 1e-6) & (n[:, 2:3] < 0), -n, n)
    way = np.unique(np.round(n, 3), axis=0)
    C = P - P.mean(axis=0)
    way = np.vstack([way, np.linalg.eigh(C.T @ C)[1][:, -1]])
    s = way @ P.T
    ext = s.max(axis=1) - s.min(axis=1)
    k = int(np.argmin(np.abs(ext - said))) if said else int(np.argmax(ext))
    u = way[k] / np.linalg.norm(way[k])
    s = P @ u
    c = mid - u * float(mid @ u)
    return c + u * float(s.min()), c + u * float(s.max())


def fit(T, ends=(), said=0.0, tray=False):
    """{"path", "round", "w", "d", "bent"} of a duct, pipe or tray, in feet, or a text that says why not."""
    P = np.unique(np.round(T.reshape(-1, 3), 4), axis=0)
    if len(P) < 6:
        return "has no shape in the file"
    a, b = _axis(P, T, [np.asarray(e, float) for e in ends], said)
    L = float(np.linalg.norm(b - a))
    if L < SAME:
        return "has no length"
    u = (b - a) / L
    s = (P - a) @ u
    h, v = _frame(u)
    x, y = (P - a) @ h, (P - a) @ v
    r = np.hypot(x, y)
    if not tray and (s.min() < -.06 - .02 * L or s.max() > 1.02 * L + .06 or said and said > 1.03 * L + .05):
        return _bent(T, P, *(a, b) if len(ends) != 2 else map(lambda e: np.asarray(e, float), ends), said)
    V = abs(float(np.einsum("ij,ij->i", T[:, 0] - a, np.cross(T[:, 1] - a, T[:, 2] - a)).sum() / 6))
    if len(P) >= 16 and r.min() > .97 * r.max():
        return {"path": [a, b], "round": True, "w": 2 * float(r.max()), "d": 2 * float(r.max()), "bent": False}
    if abs(u[2]) > .98:          # a riser: its sides give its directions
        best = min(((float(np.ptp(x * math.cos(t) + y * math.sin(t))) * float(np.ptp(y * math.cos(t) - x * math.sin(t))), t) for t in np.radians(np.arange(0, 90, 1.0))))[1]
        x, y = x * math.cos(best) + y * math.sin(best), y * math.cos(best) - x * math.sin(best)
    w, d = float(np.ptp(x)), float(np.ptp(y))
    if min(w, d) < .01:
        return "has no thickness"
    if not tray and abs(V / (w * d * L) - 1) > .08:
        if len(P) >= 16 and abs(V / (math.pi * max(w, d) ** 2 / 4 * L) - 1) < .08 and abs(w / d - 1) < .05:
            return {"path": [a, b], "round": True, "w": max(w, d), "d": max(w, d), "bent": False}
        return _bent(T, P, *(a, b) if len(ends) != 2 else map(lambda e: np.asarray(e, float), ends), said) if len(P) > 60 else "is neither round nor rectangular"
    off = h * float(x.max() + x.min()) / 2 + v * float(y.max() + y.min()) / 2 if abs(u[2]) <= .98 else 0
    return {"path": [a + off, b + off], "round": False, "w": w, "d": d, "bent": False}


def _bent(T, P, a, b, said):
    """A flexible duct or a bent conduit: its diameter from volume and skin, its center line from slices between its ends."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    S = float(np.linalg.norm(n, axis=1).sum() / 2)
    V = abs(float(np.einsum("ij,ij->i", T[:, 0] - a, np.cross(T[:, 1] - a, T[:, 2] - a)).sum() / 6))
    if V < 1e-6:
        return "is not a closed shape"
    r = 2 * V / S
    for _ in range(20):                 # skin = 2 pi r L + two ends
        L = V / (math.pi * r * r)
        r *= (2 * math.pi * r * L + 2 * math.pi * r * r) / S
    L = V / (math.pi * r * r)
    D = float(np.linalg.norm(b - a))
    if not .02 < r < 4 or D < .4 * L or L < 2 * r:
        return "bends too much to follow"
    # rings of the swept shape: walk from one end, each step to the center of the points about one diameter on
    k = max(2, min(8, int(L / max(.8, 2 * r))))
    path, u = [a], None
    left = P
    for i in range(1, k):
        c = path[-1]
        dist = np.linalg.norm(left - c, axis=1)
        step = L / k
        near = left[(dist > step * .6) & (dist < math.hypot(step, r) * 1.25)]
        if u is not None and len(near):
            near = near[(near - c) @ u > 0]
        if len(near) < 6:
            break
        q = near.mean(axis=0)
        if u is None or float((q - c) @ u) > .2 * step:
            if np.linalg.norm(q - b) < step * .5:
                break
            u = (q - c) / max(1e-9, np.linalg.norm(q - c))
            path.append(q)
    path.append(b)
    got = sum(float(np.linalg.norm(q - p)) for p, q in zip(path, path[1:]))
    if abs(got / L - 1) > .2:
        path = [a, b] if abs(D / L - 1) < .2 else None
    return {"path": path, "round": True, "w": 2 * r, "d": 2 * r, "bent": True} if path else "bends too much to follow"


# ---------------------------------------------------------------- where pieces meet
def _foot(p, a, u):
    return a + u * float((p - a) @ u)


def _closest(a, u, b, v):
    """The points of two lines nearest each other, or None when they run side by side."""
    w, B = a - b, float(u @ v)
    k = 1 - B * B
    if k < .01:
        return None
    D, E = float(u @ w), float(v @ w)
    return a + u * ((B * E - D) / k), b + v * ((E - B * D) / k)


def _line(f, k):
    """The point and direction a piece leaves its end k with."""
    p = f["path"]
    a, b = (p[0], p[1]) if k == 0 else (p[-1], p[-2])
    return a, (a - b) / max(1e-9, float(np.linalg.norm(a - b)))


def _center(ports, ends, through):
    """Where a fitting's center lines meet. ports: its connection points; ends: [(point, direction)] of pieces that stop at it;
    through: [(point, direction)] of pieces that run past."""
    mid = np.mean(ports, axis=0)
    wide = max(float(np.linalg.norm(p - q)) for p in ports for q in ports) + .3
    if through:
        a, u = through[0]
        hit = next((c for c in (_closest(a, u, b, v) for b, v in ends) if c), None)
        return hit[0] if hit else _foot(ends[0][0] if ends else mid, a, u)
    if len(ends) > 1:
        i, j = min(((abs(float(ends[i][1] @ ends[j][1])), i, j) for i in range(len(ends)) for j in range(i)), key=lambda x: x[0])[1:]
        hit = _closest(*ends[i], *ends[j])
        if hit and max(float(np.linalg.norm(h - mid)) for h in hit) < min(REACH, wide):
            return (hit[0] + hit[1]) / 2
        return _foot(mid, *ends[0])
    if ends:
        far = [p for p in ports if np.linalg.norm(p - ends[0][0]) > .05]
        return _foot(np.mean(far, axis=0), *ends[0]) if far else ends[0][0]
    return mid


def _touching(els, F, move):
    """For a file that does not say what connects to what: the same "ends" lists, from which pieces end at or run through each fitting."""
    els = [dict(e) for e in els]
    fits = [i for i, e in enumerate(els) if "fitting" in e["kind"].lower() and "box" in e]
    if not fits:
        return els
    lo, hi = (np.array([els[i]["box"][k] for i in fits], float) + move for k in (0, 1))
    link = lambda i, p, j: els[i].setdefault("ends", []).append([*(float(c) for c in p - move), j])
    arms = {i: 0 for i in fits}
    for i, f in F.items():
        for p in (f["path"][0], f["path"][-1]):
            d = np.maximum(np.maximum(lo - p, p - hi), 0).max(axis=1)
            n = int(np.argmin(d))
            if d[n] < .06:
                link(i, p, fits[n])
                link(fits[n], p, i)
                arms[fits[n]] += 1
            else:
                link(i, p, None)
    for n, i in enumerate(fits):
        near = np.maximum(np.maximum(lo - hi[n], lo[n] - hi), 0).max(axis=1) < .02
        for m in np.flatnonzero(near):
            j = fits[m]
            if j > i and min(arms[i], arms[j]) < 2:
                p = (np.maximum(lo[n], lo[m]) + np.minimum(hi[n], hi[m])) / 2
                link(i, p, j)
                link(j, p, i)
    mid = (lo + hi) / 2
    for i, f in F.items():                       # a tap on the side of a duct
        a, b = f["path"][0], f["path"][-1]
        L2 = float((b - a) @ (b - a))
        t = ((mid - a) @ (b - a)) / L2
        foot = a + (b - a) * t[:, None]
        gap = np.maximum(np.maximum(lo - foot, foot - hi), 0)
        for n in np.flatnonzero((t > .02) & (t < .98) & (np.linalg.norm(gap, axis=1) < max(f["w"], f["d"]) / 2 + .06)):
            j = fits[n]
            if arms[j] == 1 and els[j]["kind"].split()[0] in (els[i]["kind"].split()[0], "Duct or pipe"):
                link(i, foot[n], j)
                link(j, foot[n], i)
                arms[j] += 1
    return els


def network(els, F, move=(0, 0, 0), want=None, before=()):
    """els: the opened objects; F: {position: fit() with a "key" that is equal for pieces of one type and size}; want: the pieces
    to make runs of, or None for all; before: objects made editable earlier. Returns the runs [{"path", "of": the piece whose
    size and system it has, "pieces", "shut": ends that meet a cap, a fixture or a machine}] and the fittings these runs replace. A fitting is replaced once every piece on it is."""
    want = set(F) if want is None else want
    move = np.asarray(move, float)
    ends = {i: [(np.asarray(x[:3], float) + move, x[3]) for x in e.get("ends") or []] for i, e in enumerate(els)}
    fits = {i for i, e in enumerate(els) if "fitting" in e["kind"].lower()}

    def tip(f, p):                               # which end of a piece a connection is at, None along its side
        d, k = min((float(np.linalg.norm(f["path"][k] - p)), k) for k in (0, -1))
        return k if d < .12 else None
    arms = {i: [] for i in fits}                 # fitting: [(piece, end or None when it runs past, connection point)]
    for i, f in F.items():
        for p, j in ends[i]:
            if j in fits:
                arms[j].append((i, tip(f, p), p))
    for i in fits:                               # some files list the connection only on the fitting's side
        for p, j in ends[i]:
            if j in F and all(a[0] != j or np.linalg.norm(a[2] - p) > .12 for a in arms[i]):
                arms[i].append((j, tip(F[j], p), p))
    C = {}
    for i in fits:
        ports = [p for p, _ in ends[i]] or [a[2] for a in arms[i]]
        if arms[i]:
            C[i] = _center(ports, [_line(F[j], k) for j, k, _ in arms[i] if k is not None and not F[j]["bent"]], [_line(F[j], 0) for j, k, _ in arms[i] if k is None])
        elif ports:
            C[i] = np.mean(ports, axis=0)
    whole = {i for i in fits if i not in before and arms[i] and all(j in want or j in before for j, _, _ in arms[i])}
    chain = [i for i in fits if i not in before and not arms[i] and ends[i]]
    while True:                                  # fittings that touch only other fittings go with those
        more = [i for i in chain if i not in whole and any(j in whole for _, j in ends[i]) and all(j in whole or j in before or j not in fits or j in chain for _, j in ends[i])]
        if not more:
            break
        whole |= set(more)
    E = []                                       # [path, of, pieces, node at start, node at end]
    reach = {}
    for j, a in arms.items():
        for piece, k, _ in a:
            if piece in want and k is not None:
                reach.setdefault(piece, []).append((j, k, len(a)))
    for i, f in F.items():
        if i not in want:
            continue
        path, node = [np.array(p) for p in f["path"]], [("p", i, 0), ("p", i, 1)]
        for j, k, n in reach.get(i, ()):
            c, (q, u) = C[j], _line(f, k)
            if float(np.linalg.norm(c - q)) > REACH or max(n, len(ends[j])) < 2:      # a cap ends the run where it is
                continue
            off = float(np.linalg.norm(c - _foot(c, q, u)))
            long = float(np.linalg.norm(path[0] - path[-1]))
            if off < min(.25, .06 * max(long, .5)) and not f["bent"] and -float((c - q) @ u) < .8 * long:
                path[k] = c
            else:
                path = [c] + path if k == 0 else path + [c]
            node[k] = ("f", j)
        E.append([path, i, [i], node[0], node[1]])

    one = {}
    rank = lambda i: (len(ends[i]), len(arms[i]), -i)
    for i in fits:                               # a tee with a reducer straight on it is one place: BidLine's runs meet within TOL
        for _, j in ends[i]:
            if j in fits and i in C and j in C and np.linalg.norm(C[i] - C[j]) <= CLOSE:
                a, b = _root(one, i), _root(one, j)
                if a != b:
                    a, b = sorted((a, b), key=rank)
                    one[a] = b

    def size_of(i, j):                           # the piece nearest a fitting that touches only fittings and equipment
        seen, line = {i, j}, [i, j]
        while line:
            n = line.pop(0)
            for piece, k, _ in sorted(arms.get(n, ()), key=lambda a: (a[1] is None, F[a[0]]["w"])):
                return piece
            for _, m in ends[n]:
                if m in fits and m not in seen:
                    seen.add(m)
                    line.append(m)
        return None
    for i in sorted(whole):
        for p, j in ends[i]:
            if i not in C or j is None or j in F:
                continue
            if j in fits:
                if (j > i or j not in whole) and j in C and _root(one, i) != _root(one, j):
                    s = size_of(i, j)
                    if s is not None and np.linalg.norm(C[i] - C[j]) < REACH:
                        E.append([[C[i], C[j]], s, [], ("f", i), ("f", j)])
            elif .1 < np.linalg.norm(C[i] - p) < REACH:       # a fitting straight on a fan, a unit or an outlet
                s = size_of(i, i)
                if s is not None:
                    E.append([[C[i], p], s, [], ("f", i), ("e", i, j)])
    busy = {_root(one, j) for j, a in arms.items() if any(k is None for _, k, _ in a)}
    same = lambda a, b: F[a]["key"] == F[b]["key"]
    at = {}
    for n, e in enumerate(E):
        for k in (3, 4):
            if e[k][0] == "f":
                e[k] = ("f", _root(one, e[k][1]))
                at.setdefault(e[k][1], []).append((n, k))
                e[0][0 if k == 3 else -1] = C[e[k][1]]
    up = list(range(len(E)))                     # merged runs lead to the one that holds them

    def head(n):
        while up[n] != n:
            n = up[n]
        return n
    for j, tips in sorted(at.items()):
        tips = [(head(n), k) for n, k in tips]
        now = [(n, k) for n, k in dict.fromkeys((n, k) for n, _ in tips for k in (3, 4) if E[n][k] == ("f", j))]
        best = None
        for x in range(len(now)):
            for y in range(x):
                (n, a), (m, b) = now[x], now[y]
                if n == m or not same(E[n][1], E[m][1]):
                    continue
                u, v = (_line({"path": E[q][0]}, 0 if k == 3 else -1)[1] for q, k in ((n, a), (m, b)))
                bend = float(u @ v)              # -1: straight on
                if (len(now) == 2 and j not in busy or bend < -.98) and (best is None or bend < best[0]):
                    best = (bend, n, a, m, b)
        if not best:
            continue
        bend, n, a, m, b = best
        P, Q = E[n][0] if a == 4 else E[n][0][::-1], E[m][0] if b == 3 else E[m][0][::-1]
        E[n] = [P + Q[1:], E[n][1] if E[n][2] else E[m][1], E[n][2] + E[m][2], E[n][3 if a == 4 else 4], E[m][4 if b == 3 else 3]]
        up[m] = n
    served = {_root(one, i) for i in whole if any(o is not None and o not in fits and o not in F for _, o in ends[i])}       # straight on a machine or a fixture
    out = []
    for n, e in enumerate(E):
        if up[n] != n:
            continue
        P = [e[0][0]]
        for p in e[0][1:]:
            if np.linalg.norm(p - P[-1]) > SAME:
                P.append(p)
        k = 1
        while k < len(P) - 1:                    # corners on a straight line say nothing
            u, v = P[k] - P[k - 1], P[k + 1] - P[k]
            if float(u @ v) / float(np.linalg.norm(u) * np.linalg.norm(v)) > .9998 and not F[e[1]]["bent"]:
                P.pop(k)
            else:
                k += 1
        z = [float(p[2]) for p in P]
        if e[2] and max(z) - min(z) < .07 and all(abs(p[2] - F[i]["path"][0][2]) < .005 for i in e[2] for p in F[i]["path"]):
            P = [np.array([p[0], p[1], F[e[2][0]]["path"][0][2]]) for p in P]          # level pieces stay level where a branch meets a main a hair off its center
        if len(P) > 1:
            out.append({"path": P, "of": e[1], "pieces": e[2], "shut": [q for q, x in ((P[0], e[3]), (P[-1], e[4])) if x[0] == "e" or x[0] == "f" and x[1] in served or x[0] == "p" and any(o is not None and np.linalg.norm(p - q) < .12 for p, o in ends[x[1]])]})
    return out, whole


def _root(one, i):
    while i in one:
        i = one[i]
    return i


# ---------------------------------------------------------------- systems, sizes and prices
def systems(els, idx):
    """{piece: the words that say which system it is in}. A piece without one takes it from what it connects to."""
    say = {}
    for i, e in enumerate(els):
        s = e.get("sys")
        if s and i in idx or s and "fitting" in e["kind"].lower():
            say[i] = f"{s.get('kind', '')} {s.get('type', '')} {s.get('name', '')}".strip()
    for i, e in enumerate(els):                  # an outlet's own name says what it carries
        if e["kind"] == "Air outlet":
            w = re.search(r"supply|return|exhaust|extract|zuluft|abluft|fortluft", e["type"], re.I)
            if w:
                for x in e.get("ends") or []:
                    if x[3] is not None and x[3] not in say:
                        say[x[3]] = w.group(0) + " air"
    line = list(say)
    while line:
        i = line.pop(0)
        for x in els[i].get("ends") or []:
            j = x[3]
            if j is not None and j not in say and (els[j]["kind"] in PIECES or "fitting" in els[j]["kind"].lower()):
                say[j] = say[i]
                line.append(j)
    return say


def base(part, words, name, round_):
    """(BidLine type to take the system and prices from, name for the new type, True when the file named the system)."""
    w = f"{words} {name}".lower()
    has = lambda rx: re.search(rx, w)
    if part == "tray":
        return ("E-EMT-E", "Conduit", True) if round_ or has("conduit|leerrohr") else ("E-TRAY-L", "Cable tray", True)
    if part == "duct":
        t, n = ("M-DUCT-RA", "Return duct") if has(r"return|umluft") else ("M-DUCT-EA", "Exhaust duct") if has(r"exhaust|extract|abluft|fortluft") else ("M-DUCT-OA", "Outside air duct") if has(r"outside|outdoor|fresh|au(ß|ss)enluft") else ("M-DUCT-2414", "Supply duct")
        return t, f"Flexible {n.lower()}" if has("flex") else f"{n}, {'round' if round_ else 'rectangular'}", bool(words)
    for rx, t, n in ((r"fire|sprink|l(ö|oe)sch", "P-SPR", "Sprinkler pipe"), (r"domestichot|hot water|warmwasser", "P-CU-HW", "Hot water pipe"), (r"domesticcold|cold water|kaltwasser|potable|domestic|trinkwasser", "P-CU-CW", "Cold water pipe"),
                     (r"\bvent", "P-VENT-PVC", "Vent pipe"), (r"storm|rain|regen", "P-STORM", "Storm drain pipe"), (r"sewage|sanit|waste|soil|dwv|abwasser|drain(?!.*condens)", "P-SAN-PVC", "Sanitary pipe"), (r"\bgas", "P-GAS", "Gas pipe"),
                     (r"condens|kondens", "P-COND", "Condensate drain"), (r"refrig|k(ä|ae)ltemittel", "P-REFRIG", "Refrigerant line"), (r"(hydronic|heating|chill|cooling|heizung|k(ü|ue)hl).*(return|r(ü|ue)cklauf)|r(ü|ue)cklauf", "P-HWR", "Hydronic return pipe"),
                     (r"hydronic|heating|chill|cooling|heizung|k(ü|ue)hl|vorlauf|steam", "P-HWS", "Hydronic supply pipe")):
        if has(rx):
            if t == "P-SAN-PVC" and has(r"cast.?iron|\bci\b|guss|sml"):
                t, n = "P-SAN-CI", "Sanitary pipe, cast iron"
            return t, n, True
    return None, "Pipe", False


def _nominal(inch, how):
    table = _OD.items() if how == "outside" else ((v, n) for n, v in _NOM.items())
    return next((n for v, n in table if abs(inch - v) < .012 * v + .004), None)


def label(inch, pipe=None):
    """A size as a person names it: nominal for pipe, whole inches or millimeters otherwise. pipe: "outside" or "nominal", what
    the file draws pipe at, or None for a duct or tray."""
    if pipe:
        n = _nominal(inch, pipe) or _nominal(inch, "outside" if pipe == "nominal" else "nominal")
        if n:
            return f"{n} in"
    mm = inch * 25.4
    if abs(inch * 8 - round(inch * 8)) < .06:
        return f"{round(inch * 8) / 8:g} in"
    return f"{round(mm)} mm" if abs(mm - 5 * round(mm / 5)) < .4 else f"{round(inch, 2):g} in"


def head_type(name):
    for rx, t in ((r"sidewall|wandspr", "I-HEAD-S"), (r"conceal", "I-HEAD-C"), (r"upright|stehend", "I-HEAD-U"), (r"dry", "I-HEAD-D"), (r"extend", "I-HEAD-X"), (r"resid", "I-HEAD-R")):
        if re.search(rx, name, re.I):
            return t
    return "I-HEAD-P"


def block(P):
    """An outlet as a block turned with its sides: center, width, depth, turn in degrees, bottom, height."""
    best = min(((float(np.ptp(P[:, 0] * math.cos(t) + P[:, 1] * math.sin(t)) * np.ptp(P[:, 1] * math.cos(t) - P[:, 0] * math.sin(t))) + 1e-6 * k, t) for k, t in enumerate(np.radians(np.arange(0, 90, 1.0)))))[1]
    c, s = math.cos(best), math.sin(best)
    x, y = P[:, 0] * c + P[:, 1] * s, P[:, 1] * c - P[:, 0] * s
    mx, my = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
    return [float(mx * c - my * s), float(mx * s + my * c)], float(np.ptp(x)), float(np.ptp(y)), round(math.degrees(best), 1), float(P[:, 2].min()), float(np.ptp(P[:, 2]))


# ---------------------------------------------------------------- into the model
def _near(sizes, inch, name):
    """The library size to price this one at: the same or the next one up, or the largest there is. Also whether that one is much smaller."""
    v = _NOM.get(name[:-3], inch)
    of = lambda z: _NOM.get(z["n"][:-3], z.get("dia") or z.get("w") or 0)
    up = min((z for z in sizes if of(z) >= v * .97), key=of, default=None)
    big = up or max(sizes, key=of)
    return big, up is None and of(big) < v * .9


def convert(els, T, move, taken, want, lib, price, tid):
    """The wanted runs and outlets of an opened building in BidLine's terms.
    T(e): an object's triangles; lib: {id: BidLine's own types}; price(e, guess): the costs a person chose for its kind and type, None
    where they chose nothing, or BidLine's own guess for that type; tid(kind, key): an id for a new type.
    Returns {"types", "els": [(position, first level hint, element without level)], "taken", "left": [(position, why)], "count", "feet", "fits"}."""
    out = {"types": {}, "els": [], "taken": set(), "left": [], "all": {p: 0 for p in PARTS}, "made": {p: 0 for p in PARTS}, "feet": {}, "fits": 0, "guess": 0, "small": []}
    F, bad = {}, {}
    move = np.asarray(move, float)
    for i, e in enumerate(els):
        if e["kind"] in PIECES and e["tn"] and (want & {"duct", "pipe", "tray"}):
            f = fit(T(e), [np.asarray(x[:3], float) + move for x in e.get("ends") or []], e["q"].get("length", 0) if e["src"] == "file" else 0, e["kind"] == "Cable tray")
            if isinstance(f, str):
                bad[i] = f
            else:
                F[i] = f
    if F and not any(e.get("ends") for e in els):
        els = _touching(els, F, move)
    words = systems(els, F)
    part = {}
    for i, e in enumerate(els):
        if i in F or i in bad:
            hay = f"{words.get(i, '')} {e['type']}"
            part[i] = PIECES[e["kind"]] or ("tray" if re.search(r"tray|conduit|trasse|leerrohr", hay, re.I) else "duct" if _AIR.search(hay) else "pipe" if _PIPE.search(hay) or i in F and F[i]["round"] else "duct")
    votes = {}                                   # some files draw a 4 in pipe 4.5 in across, some 4 in
    for i, f in F.items():
        if part[i] != "duct" and f["round"]:
            a, b = _nominal(f["w"] * 12, "outside"), _nominal(f["w"] * 12, "nominal")
            votes[els[i]["type"]] = votes.get(els[i]["type"], 0) + bool(a) - bool(b)
    drawn = {t: "outside" if v >= 0 else "nominal" for t, v in votes.items()}
    for i, f in F.items():
        e, p = els[i], part[i]
        drawn.setdefault(e["type"], "outside")
        b, name, sure = base(p, words.get(i, ""), e["type"], f["round"])
        own = lib.get(b) or {}
        kind = "pipe" if p == "pipe" or b == "E-EMT-E" else "duct"
        if p == "tray" and b == "E-EMT-E":
            f["round"] = True
        size = label(f["w"] * 12, drawn[e["type"]] if kind == "pipe" else None)
        f["key"] = (tid(kind, (e["type"], b, f["round"])), f"{size} x {label(f['d'] * 12)}" if kind == "duct" and not f["round"] and p != "tray" else size)
        f |= {"kind": kind, "base": own, "name": name, "sure": sure}
    todo = {i for i in F if part[i] in want and i not in taken[0] and taken[1](i)}
    for i in part:
        if part[i] in want and i not in taken[0] and taken[1](i):
            out["all"][part[i]] += 1
            if i in bad:
                out["left"].append((i, bad[i]))
    runs, whole = network(els, F, move, todo, taken[0]) if todo else ([], set())
    fixed = {}
    for i in sorted({r["of"] for r in runs}):
        f, e = F[i], els[i]
        t, size = f["key"]
        own = f["base"]
        chosen = price(e, not own)
        n = re.sub(r"^[^:]*:\s*", "", e["type"]) or f["name"]
        x = out["types"].setdefault(t, {"id": t, "kind": f["kind"], "name": f"{f['name']}: {n}"[:80], "color": own.get("color") or e["c"], "sys": own.get("sys", ""), "cost": chosen if chosen is not None else own.get("cost") or [], **({"tray": True} if own.get("tray") else {}), **({"flex": True} if "lexible" in f["name"] else {})})
        if any(y["n"] == size for y in x.get("sizes") or ()):
            continue
        if f["kind"] == "duct" and not f["round"] and not own.get("tray"):
            x.setdefault("w", round(f["w"] * 12, 2))
            x.setdefault("d", round(f["d"] * 12, 2))
            continue
        cost = chosen
        if cost is None:
            src = own
            if f["kind"] == "duct" and f["round"]:
                src = lib["M-FLEX"] if "lexible" in f["name"] else lib["M-SPIRAL-SA"]
            cost = src.get("cost") or []
            if src.get("sizes"):
                near, small = _near(src["sizes"], f["w"] * 12, size)
                cost = near.get("cost") or cost
                if small:
                    out["small"].append(f"{size} {f['name'][0].lower() + f['name'][1:]} as {near['n']}")
            if f["round"] and f["kind"] == "duct" and "lexible" not in f["name"] and not any("INS" in c[0] for c in own.get("cost") or []):
                cost = [c for c in cost if "INS" not in c[0]]
        z = {"n": size, "cost": cost, **({"dia": round(f["w"] * 12, 3)} if f["round"] else {"w": round(f["w"] * 12, 2), "d": round(f["d"] * 12, 2)})}
        have = x.setdefault("sizes", [])
        have.append(z)
        have.sort(key=lambda y: y.get("dia") or y["w"])
        x["size"], x["cost"] = have[0]["n"], have[0]["cost"]
    for r in runs:
        i = r["of"]
        f = F[i]
        x = {"kind": f["kind"], "type": f["key"][0], "path": [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in r["path"]], "zs": [float(p[2]) for p in r["path"]]}
        if out["types"][x["type"]].get("sizes"):
            x["size"] = f["key"][1]
        else:
            x |= {"w": round(f["w"], 4), "d": round(f["d"], 4)}
        if r["shut"]:
            x["shut"] = [[round(float(c), 4) for c in p] for p in r["shut"]]
        out["els"].append((i, float(r["path"][0][2]), x))
        L = sum(float(np.linalg.norm(b - a)) for a, b in zip(r["path"], r["path"][1:]))
        fixed[part[i]] = fixed.get(part[i], 0) + L
    out["taken"] |= todo | whole
    out["fits"] = len(whole)
    out["guess"] = sum(not F[i]["sure"] for i in todo)
    for i in todo:
        out["made"][part[i]] += 1
        g = out["feet"].setdefault(part[i], [0.0, 0.0])
        L = els[i]["q"].get("length")
        g[0] += L or sum(float(np.linalg.norm(b - a)) for a, b in zip(F[i]["path"], F[i]["path"][1:]))
    for p, L in fixed.items():
        out["feet"].setdefault(p, [0.0, 0.0])[1] = L
    if "outlet" in want:
        names = {}
        for i, e in enumerate(els):
            if e["kind"] not in OUTLETS or i in taken[0] or not taken[1](i) or not e["tn"]:
                continue
            out["all"]["outlet"] += 1
            c, w, d, rot, z0, h = block(T(e).reshape(-1, 3))
            if d > w + .01:
                w, d, rot = d, w, rot + 90
            head = e["kind"] == "Sprinkler"
            chosen = price(e, False)
            b = lib[head_type(e["type"])] if head else lib.get("I-GRILLE" if re.search(r"return|exhaust|extract|abluft|fortluft", e["type"], re.I) and "I-GRILLE" in lib else "I-DIFF")
            t = tid("item", (e["type"], round(w, 1), round(d, 1), round(h, 1)))
            names.setdefault(e["type"], {}).setdefault(t, f"{round(w * 12)} x {round(d * 12)} x {round(h * 12)} in")
            out["types"].setdefault(t, {"id": t, "kind": "item", "name": e["type"][:80], "color": b["color"], "w": round(max(w, .1), 3), "d": round(max(d, .1), 3), "h": round(max(h, .1), 3), "sys": b.get("sys", ""), "cost": chosen if chosen is not None else b["cost"],
                                          **({k: b[k] for k in ("head", "cover", "space") if k in b} if head else {})})
            out["els"].append((i, z0, {"kind": "item", "type": t, "p": [round(c[0], 4), round(c[1], 4)], "z": z0, **({"rot": rot} if rot else {})}))
            out["taken"].add(i)
            out["made"]["outlet"] += 1
        for n, ids in names.items():             # one family drawn in several sizes
            if len(ids) > 1:
                for t, size in ids.items():
                    out["types"][t]["name"] = f"{n[:60]}, {size}"
    return out
