"""Ducts and pipes that would run through each other in a building BidLine lays out, and the bends that take one past the other.

clashes() finds them. settle() gives a straight length a jog, over, under or to the side, where that ends more of them than it
starts. A pipe bends before a duct does and a small duct before a large one; a drain keeps its slope, so it never bends. The jog is
part of the object in the building model, so its extra length is in the estimate. What is left has no room for a jog.

Lengths are feet. A piece is one straight length of a run at its true height."""
import math

import bimlayout as L
import bimmep

GAP = .04                       # room between two runs that pass
KEEPS = ("Sanitary",)          # drains keep their slope


def pieces(k, e):
    """The straight lengths of a run: [(a, b, low, high, half its width, place in the path)]."""
    s, z, H = bimmep.part(e, k.T[e["type"]]), k.z[e["level"]], bimmep.heights(e)
    up = s["d"] / 2
    out = []
    for i, (p, q, x, y) in enumerate(zip(e["path"], e["path"][1:], H, H[1:])):
        n = math.dist(p, q)
        half, cuts = s["w"] / 2 if n > .05 else math.sqrt(s["w"] * s["d"]) / 2, max(1, math.ceil(n / 3)) if n > .05 and abs(x - y) > .05 else 1
        at = lambda t: ((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t), z + x + (y - x) * t)
        for j in range(cuts):                                         # a drain falls as it goes, so each few feet have their own height
            (c, u), (d, v) = at(j / cuts), at((j + 1) / cuts)
            out.append((c, d, min(u, v) - up, max(u, v) + up, half, i))
    return out


def solids(k):
    """Beams and columns, as pieces."""
    out = []
    for r in k.sol["els"].values():
        if r["kind"] == "beam":
            out.append((tuple(r["plan"]["a"][:2]), tuple(r["plan"]["b"][:2]), *r["z"], .2, 0))
        elif r["kind"] == "column":
            p = r["plan"]["poly"]
            c = (sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p))
            out.append((c, c, *r["z"], .15, 0))
    return out


def _box(x):
    """The place a piece takes in plan: no longer than it is, and as wide. None for a slanted one."""
    a, b, _, _, w, _ = x
    i, j = abs(a[0] - b[0]), abs(a[1] - b[1])
    if min(i, j) > .02:
        return None
    u, v = (w, w) if max(i, j) < .05 else (0, w) if i > j else (w, 0)
    return min(a[0], b[0]) - u, min(a[1], b[1]) - v, max(a[0], b[0]) + u, max(a[1], b[1]) + v


def meet(x, y):
    """Whether two pieces run into each other."""
    (a, b, lo, hi, w, _), (p, q, l, h, v, _) = x, y
    if lo >= h - .02 or hi <= l + .02:
        return False
    A, B = _box(x), _box(y)
    if A and B:
        return A[0] < B[2] - .02 and B[0] < A[2] - .02 and A[1] < B[3] - .02 and B[1] < A[3] - .02
    return L._apart(a, b, p, q) < w + v - .02


class Runs:
    """Every duct and pipe of the model, with what each of them may not touch."""
    def __init__(self, k):
        k.again(False)
        self.k = k
        self.E = {e["id"]: e for e in k.c["els"] if e["kind"] in ("duct", "pipe")}
        self.P = {i: pieces(k, e) for i, e in self.E.items()}
        self.sys = {i: k.T[e["type"]].get("sys") for i, e in self.E.items()}
        self.duct = {i for i, e in self.E.items() if e["kind"] == "duct"}
        self.flex = {i for i, e in self.E.items() if k.T[e["type"]].get("flex")}
        self.solid = solids(k)

    def against(self, i, j):
        """Whether run i has to stay clear of run j: a duct from pipes and the other air; a pipe from ducts."""
        return i != j and i not in self.flex and j not in self.flex and (i in self.duct or j in self.duct) and self.sys[i] != self.sys[j]

    def clashes(self):
        out = []
        for i in sorted(self.duct - self.flex):
            for j, Q in self.P.items():
                if self.against(i, j) and (j not in self.duct or i < j) and any(meet(x, y) for x in self.P[i] for y in Q):
                    out.append((i, j))
        return out

    def cost(self, i, P):
        """What a run of these pieces would touch: ducts, beams and columns, and other pipes at a tenth."""
        n = 0.0
        for j, Q in self.P.items():
            if j == i or j in self.flex:
                continue
            w = 1.0 if self.against(i, j) else .1 if self.sys[i] != self.sys[j] else 0
            if w:
                n += w * any(meet(x, y) for x in P for y in Q)
        return n + (3.0 * sum(any(meet(x, y) for x in P) for y in self.solid) if i in self.duct or self.k.below else 0)


def _room(k, e, z):
    """The lowest and highest place for a run near this height: under a floor, over a ceiling or in a floor."""
    top = k.main[-1]
    plate = k.z[k.lv[-1]["id"]] - k.z[top]
    if not k.house:
        return (9.2, 13.6) if z > 9 else None
    if k.below and -4 < z < .1:
        return -3.4, -.1
    if z > k.z[top] + plate - .3:
        return k.z[top] + plate, k.z[top] + plate + 3.4
    if len(k.main) > 1 and 7.9 < z < k.z[top]:
        return 8.05, k.z[top] - .05
    return None


def _joints(R, i, a, b, z):
    """Places along a length where other runs of its system join it, as feet from a."""
    n = math.dist(a, b)
    u = ((b[0] - a[0]) / n, (b[1] - a[1]) / n)
    out = []
    for j, e in R.E.items():
        if j != i and R.sys[j] == R.sys[i] and (j in R.duct) == (i in R.duct):
            for p, h in zip(e["path"], bimmep.heights(e)):
                t, d = (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1], abs(-(p[0] - a[0]) * u[1] + (p[1] - a[1]) * u[0])
                if d < .15 and abs(R.k.z[e["level"]] + h - z) < .15 and -.1 < t < n + .1:
                    out.append(t)
    return out


def _around(R, i, piece, other):
    """A pipe that goes up or down steps to the side of a duct and back."""
    k, e = R.k, R.E[i]
    a, _, lo, hi, w, at = piece
    p, q, l, h, v, _ = other
    H, z0 = bimmep.heights(e), k.z[e["level"]]
    if abs(p[0] - q[0]) > .05 and abs(p[1] - q[1]) > .05:
        return []
    s = 1 if H[at + 1] > H[at] else -1
    z1, z2 = (l - w - .08 - z0, h + w + .08 - z0)[::s]
    if (z1 - H[at]) * s < .06 or (H[at + 1] - z2) * s < .06:
        return []
    out = []
    r = w + v + GAP
    for c in ((min(p[0], q[0]) - r, a[1]), (max(p[0], q[0]) + r, a[1]), (a[0], min(p[1], q[1]) - r), (a[0], max(p[1], q[1]) + r)):
        d = math.dist(a, c)
        if d < 2.2 and k.box[0] + .3 < c[0] < k.box[2] - .3 and k.box[1] + .3 < c[1] < k.box[3] - .3:
            new, zs = [list(a), [round(c[0], 3), round(c[1], 3)]], [round(z1, 3), round(z2, 3)]
            out.append((1.2 + d, [list(x) for x in e["path"][:at + 1]] + [new[0], new[1], new[1], new[0]] + [list(x) for x in e["path"][at + 1:]], H[:at + 1] + [zs[0], zs[0], zs[1], zs[1]] + H[at + 1:]))
    return out


def jogs(R, i, piece, other):
    """Ways to take one straight length of run i past another piece: [(price, path, heights)]."""
    k, e = R.k, R.E[i]
    a, b, lo, hi, w, at = piece
    p, q, l, h, v, _ = other
    H, z0 = bimmep.heights(e), k.z[e["level"]]
    n = math.dist(a, b)
    if n < .05:
        return _around(R, i, piece, other) if i not in R.duct else []
    if n < 1 or abs(H[at] - H[at + 1]) > .03:
        return []
    u = ((b[0] - a[0]) / n, (b[1] - a[1]) / n)
    S = [((c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1], -(c[0] - a[0]) * u[1] + (c[1] - a[1]) * u[0]) for c in (p, q)]
    if abs(S[0][1] - S[1][1]) > .05 and abs(S[0][0] - S[1][0]) > .05:
        return []                                                     # neither along it nor across it
    s0, s1 = min(S[0][0], S[1][0]) - v - .1, max(S[0][0], S[1][0]) + v + .1
    z = z0 + H[at]
    tall, out = (hi - lo) / 2, []
    size = (w * tall * 4) ** .5
    joints = _joints(R, i, a, b, z)

    def add(price, m0, m1, step, shift):
        """step: feet the change takes at each end; shift(d) puts a point at d feet along in its new place."""
        if m0 - step < .12 or m1 + step > n - .12 or any(m0 - step - w - .1 < t < m1 + step + w + .1 for t in joints):
            return
        on = lambda d: (round(a[0] + u[0] * d, 3), round(a[1] + u[1] * d, 3))
        new = [(on(m0 - step), H[at]), shift(m0), shift(m1), (on(m1 + step), H[at])]
        path = [list(x) for x in e["path"][:at + 1]] + [list(x[0]) for x in new] + [list(x) for x in e["path"][at + 1:]]
        zs = H[:at + 1] + [round(x[1], 3) for x in new] + H[at + 1:]
        out.append((price * (1 + size) + .02 * (m1 - m0), path, zs))
    room = _room(k, e, z)
    if room:
        for c, pr in ((h + tall + GAP, 1.0), (l - tall - GAP, 1.1))[:1 if R.sys[i] == "Vent" else 2]:      # a low spot would hold water
            if room[0] <= c - tall and c + tall <= room[1]:
                for step in (.5, .25) if abs(c - z) < .7 else (.7, .4):
                    add(pr + abs(c - z), s0, s1, step, lambda d, c=c: ((round(a[0] + u[0] * d, 3), round(a[1] + u[1] * d, 3)), c - z0))
    lat = (min(S[0][1], S[1][1]), max(S[0][1], S[1][1]))
    for off in (lat[1] + v + w + GAP, lat[0] - v - w - GAP):
        for m0, m1 in ((0, 0), (1.6, 0), (0, 1.6), (1.6, 1.6)) if abs(off) < 2.6 else ():      # a longer one may pass two at once
            add(1.3 + abs(off), s0 - w - m0, s1 + w + m1, 0.0, lambda d, off=off: ((round(a[0] + u[0] * d - u[1] * off, 3), round(a[1] + u[1] * d + u[0] * off, 3)), H[at]))
    x0, y0, x1, y1 = k.box
    return [o for o in out if all(x0 + .3 < c[0] < x1 - .3 and y0 + .3 < c[1] < y1 - .3 for c in o[1][at + 1:at + 5])]


def _put(R, i, path, zs):
    """The run as it goes now, in the model and here."""
    P, Z = [path[0]], [zs[0]]
    for p, z in zip(path[1:], zs[1:]):
        if math.dist((*P[-1], Z[-1]), (*p, z)) > .01:
            P.append(p)
            Z.append(z)
    for e in (R.E[i], next(x for x in R.k.m["els"] if x.get("id") == i)):
        e["path"], e["zs"], e["z"] = [list(p) for p in P], list(Z), Z[0]
    R.P[i] = pieces(R.k, R.E[i])


def settle(k, rounds=4):
    """Bends runs past each other where there is room. Returns the pairs that still meet."""
    R = Runs(k)
    left = R.clashes()
    for _ in range(rounds):
        done = False
        for i, j in left:
            best = None
            for x, y in ((i, j), (j, i)):
                if R.sys[x] in KEEPS:
                    continue
                was = R.cost(x, R.P[x])
                for piece in R.P[x]:
                    for other in R.P[y]:
                        if not meet(piece, other):
                            continue
                        for price, path, zs in jogs(R, x, piece, other):
                            n = R.cost(x, pieces(k, {**R.E[x], "path": path, "zs": zs})) - was
                            if n < -.5 and (best is None or (round(n), price) < best[0]):
                                best = ((round(n), price), x, path, zs)
            if best:
                _put(R, *best[1:])
                done = True
        left = R.clashes()
        if not done or not left:
            break
    k.again(False)
    return left
