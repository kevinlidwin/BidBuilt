"""Turns the walls, glass walls, floors, roofs, stairs, railings, columns, beams, footings, ducts, pipes and trays of an opened model (.rvt or .ifc), with their doors, windows, outlets and rooms, into
the modeler's own objects, so they can be moved, resized, retyped and priced. Everything is measured from the drawn shape, so
it works the same for any file. An object that cannot be described closely enough (a leaning wall, a sloping slab, an odd shape)
stays as it is, with the reason."""
import copy
import hashlib
import math
import re

import numpy as np

import bim
import bimfix
import bimframe
import bimgeom as G
import bimopened
import bimroof
import bimruns
import bimsite
import bimstair
import bimsteps

OFF = .12            # largest difference in volume or face area accepted between a wall in the file and the wall made from it
SNAP = .15           # slack in feet when two walls are joined at a corner
GROUPS = {"Wall": "wall", "Door": "door", "Window": "window"}
PARTS = ("wall", "glass", "floor", "roof", "stair", "railing", "ground") + bimframe.PARTS + bimruns.PARTS + bimfix.PARTS


def _breaks(v, tol=.02):
    """Sorted values with near-equal ones merged."""
    v = np.sort(v)
    keep = np.concatenate([[True], np.diff(v) > tol]) if len(v) else np.zeros(0, bool)
    return v[keep]


def _covered(T, P):
    """Which points P (n, 2) lie in any of the triangles T (m, 3, 2)."""
    hit = np.zeros(len(P), bool)
    for k in range(0, len(T), 64):
        t = T[k:k + 64]
        s = []
        for i in range(3):
            a, b = t[:, i], t[:, (i + 1) % 3]
            s.append((b[:, 0] - a[:, 0])[:, None] * (P[None, :, 1] - a[:, 1][:, None]) - (b[:, 1] - a[:, 1])[:, None] * (P[None, :, 0] - a[:, 0][:, None]))
        s = np.stack(s)
        hit |= ((s >= -1e-9).all(axis=0) | (s <= 1e-9).all(axis=0)).any(axis=0)
    return hit


def _top(T, s):
    """The highest point of the triangles above position s, or None."""
    best = None
    for t in T[(T[:, :, 0].min(axis=1) <= s) & (T[:, :, 0].max(axis=1) >= s)]:
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]
            if min(a[0], b[0]) <= s <= max(a[0], b[0]) and abs(b[0] - a[0]) > 1e-9:
                z = a[1] + (b[1] - a[1]) * (s - a[0]) / (b[0] - a[0])
                best = z if best is None else max(best, z)
    return best


def _holes(s, z, empty):
    """Empty cells of the wall's face as rectangles [s0, s1, z0, z1]."""
    out, live = [], {}
    for i in range(empty.shape[0]):
        runs, j = {}, 0
        while j < empty.shape[1]:
            if empty[i, j]:
                k = j
                while k < empty.shape[1] and empty[i, k]:
                    k += 1
                runs[(j, k)] = None
                j = k
            else:
                j += 1
        now = {}
        for r in runs:
            if r in live:
                live[r][1] = s[i + 1]
                now[r] = live[r]
            else:
                now[r] = [s[i], s[i + 1], z[r[0]], z[r[1]]]
                out.append(now[r])
        live = now
    # an arch or a round window comes apart into many strips: take the box around it
    groups = []
    for r in out:
        near = [g for g in groups if any(r[0] <= q[1] + 1e-6 and r[1] >= q[0] - 1e-6 and r[2] < q[3] - 1e-6 and r[3] > q[2] + 1e-6 for q in g)]
        for g in near:
            groups.remove(g)
        groups.append([r] + [q for g in near for q in g])
    flat = []
    for g in groups:
        flat += g if len(g) <= 4 else [[min(q[0] for q in g), max(q[1] for q in g), min(q[2] for q in g), max(q[3] for q in g)]]
    return [[float(x) for x in r] for r in flat if r[1] - r[0] > .3 and r[3] - r[2] > .3 and (r[1] - r[0]) * (r[3] - r[2]) > .5]


def _less(r, o):
    """A rectangle without another: the strips left beside, under and over it."""
    s0, s1, z0, z1 = max(r[0], o[0]), min(r[1], o[1]), max(r[2], o[2]), min(r[3], o[3])
    if s1 - s0 < .02 or z1 - z0 < .02:
        return [r]
    out = [[r[0], s0, r[2], r[3]], [s1, r[1], r[2], r[3]], [s0, s1, r[2], z0], [s0, s1, z1, r[3]]]
    return [q for q in out if q[1] - q[0] > .3 and q[3] - q[2] > .3]


def _planes(t):
    """The direction across a wall, where its two faces lie, and the triangles of its faces, or a reason it has none."""
    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
    A = np.linalg.norm(nr, axis=1)
    side = (np.abs(nr[:, 2]) < .02 * A) & (A > 1e-6)
    lean = float(A[(np.abs(nr[:, 2]) >= .02 * A) & (np.abs(nr[:, 2]) < .3 * A)].sum())
    if not side.any() or lean > .3 * A.sum():
        return "leans or has no upright faces"
    h, a = nr[side][:, :2], A[side]
    n = np.linalg.eigh((h / a[:, None]).T @ h)[1][:, -1]
    for _ in range(3):
        c = h @ n / a
        ok = np.abs(c) > .995
        if not ok.any():
            return "is curved"
        n = (h[ok] * np.sign(c[ok])[:, None]).sum(axis=0)
        n /= np.linalg.norm(n)
    c = h @ n / a
    ok = np.abs(c) > .995
    F = t[side][ok]
    if a[ok].sum() < .55 * a.sum():
        return "is curved"
    d, w, pos = F.mean(axis=1)[:, :2] @ n, a[ok], c[ok] > 0
    if not pos.any() or pos.all():
        return "is not a closed shape"

    def face(m, out):                  # the outermost plane that carries a fair part of this side (layers can be drawn as separate solids)
        k = np.round(d[m] / .01).astype(int)
        area = {x: float(w[m][k == x].sum()) for x in set(k.tolist())}
        big = [x for x, y in area.items() if y > .3 * max(area.values())]
        x = max(big) if out > 0 else min(big)
        return float(np.average(d[m][k == x], weights=w[m][k == x]))
    d1, d0 = face(pos, 1), face(~pos, -1)
    if not .02 < d1 - d0 < 9.9:
        return "has no steady thickness"
    return n, d0, d1, F


def fit(t, plane=None):
    """A wall's center line, thickness, foot, top profile and openings from its triangles (n, 3, 3), or a reason it has none.
    plane: (direction across the wall, its two faces) when they are known already, as for a glass wall."""
    t = np.asarray(t, float)
    got = _planes(t) if plane is None else plane
    if isinstance(got, str):
        return got
    n, d0, d1, F = got
    if n[0] < -1e-9 or abs(n[0]) <= 1e-9 and n[1] < 0:
        n, d0, d1 = -n, -d1, -d0
    u = np.array([-n[1], n[0]])
    if u[0] < -1e-9:
        u = -u
    S = np.stack([F[:, :, :2] @ u, F[:, :, 2]], axis=2)
    s, z = _breaks(S[:, :, 0].ravel()), _breaks(S[:, :, 1].ravel())
    if len(s) < 2 or len(z) < 2 or len(s) * len(z) > 60000:
        return "has too odd a shape"
    lo = float(z[0])
    prof = []
    for x0, x1 in zip(s, s[1:]):
        e = min(.004, (x1 - x0) / 8)
        for x, at in ((x0 + e, x0), (x1 - e, x1)):
            y = _top(S, x)
            prof.append((float(at), lo if y is None else float(y)))
    ms, mz = (s[1:] + s[:-1]) / 2, (z[1:] + z[:-1]) / 2
    tops = np.array([(prof[2 * i][1] + prof[2 * i + 1][1]) / 2 for i in range(len(ms))])
    P = np.stack(np.meshgrid(ms, mz, indexing="ij"), axis=2).reshape(-1, 2)
    full = _covered(S, P).reshape(len(ms), len(mz))
    empty = ~full & (mz[None, :] < tops[:, None] - .02)
    holes = _holes(s, z, empty)
    # the outline of the top without the points it does not need
    line = []
    for p in prof:
        if line and abs(p[0] - line[-1][0]) < 1e-6:
            if abs(p[1] - line[-1][1]) < .03:
                continue
            p = (p[0] + .01, p[1])
        while len(line) > 1 and abs(line[-2][1] + (p[1] - line[-2][1]) * (line[-1][0] - line[-2][0]) / (p[0] - line[-2][0]) - line[-1][1]) < .02:
            line.pop()
        line.append(p)
    gross = sum((b[0] - a[0]) * ((a[1] + b[1]) / 2 - lo) for a, b in zip(line, line[1:]))
    net = gross - sum((q[1] - q[0]) * (q[3] - q[2]) for q in holes)
    if max(y for _, y in line) - lo < .15 or s[-1] - s[0] < .15:
        return "is only a sliver"
    m = (d0 + d1) / 2
    return {"u": u, "n": n, "m": m, "th": d1 - d0, "s": [float(s[0]), float(s[-1])], "lo": lo, "line": line, "holes": holes, "net": net}


def _bow(t):
    """The circle a curved wall follows: (center, radius of its center line, angle where it starts), or None."""
    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
    A = np.linalg.norm(nr, axis=1)
    up = (np.abs(nr[:, 2]) < .02 * A) & (A > 1e-6)
    if up.sum() < 8:
        return None
    n, w, p = nr[up][:, :2] / A[up][:, None], A[up], t[up].mean(axis=1)[:, :2]
    use = np.ones(len(w), bool)
    for _ in range(6):                      # every face points at the center; the two ends do not, and drop out
        M = np.stack([-n[use][:, 1], n[use][:, 0]], axis=1)
        k = np.sqrt(w[use])
        c, _, rank, _ = np.linalg.lstsq(M * k[:, None], (M * p[use]).sum(axis=1) * k, rcond=None)
        if rank < 2:
            return None
        d = p - c
        r = np.linalg.norm(d, axis=1)
        now = np.abs((d * n).sum(axis=1)) > .99 * np.maximum(r, 1e-9)
        if (now == use).all():
            break
        use = now
        if use.sum() < 6:
            return None
    V = t[up][use][:, :, :2] - c            # corners lie on the true curve, the middles of the faces do not
    r = np.linalg.norm(V, axis=2)
    out = (V.mean(axis=1) * n[use]).sum(axis=1) > 0
    if not out.any() or out.all() or w[use].sum() < .8 * w.sum():
        return None
    r1, r0 = float(np.median(r[out])), float(np.median(r[~out]))
    if max(np.abs(r[out] - r1).max(), np.abs(r[~out] - r0).max()) > max(.03, .004 * r1) or not .02 < r1 - r0 < 9.9 or r1 > 3000:
        return None
    a = np.sort(np.arctan2(V[:, :, 1], V[:, :, 0]).ravel())
    gap = np.diff(np.append(a, a[0] + 2 * math.pi))
    i = int(gap.argmax())
    if gap[i] < math.radians(20):           # all the way around
        return None
    return c, (r0 + r1) / 2, float(a[(i + 1) % len(a)]) % (2 * math.pi)


def _rolled(t, bow):
    """Triangles of a curved wall laid out flat: along it, across it (the center is to the left), and up."""
    c, R, a = bow
    d = t[:, :, :2] - c
    th = (np.arctan2(d[:, :, 1], d[:, :, 0]) - a) % (2 * math.pi)
    th = np.where(th > 2 * math.pi - math.radians(5), th - 2 * math.pi, th)
    return np.stack([th * R, R - np.linalg.norm(d, axis=2), t[:, :, 2]], axis=2)


def _bent(f, s, y=0.0):
    """The place in plan of a point on a measured wall."""
    if "bow" not in f:
        return f["u"] * s + f["n"] * (f["m"] + y)
    c, R, a = f["bow"]
    return c + (R - y) * np.array([math.cos(a + s / R), math.sin(a + s / R)])


def _seen(f, p):
    """How far along a measured wall a point is, and how far off its center line."""
    if "bow" not in f:
        return float(p @ f["u"]), abs(float(p @ f["n"]) - f["m"])
    q = _rolled(np.array([[[*p, 0.0]]]), f["bow"])[0][0]
    return float(q[0]), abs(float(q[1]))


def fit_curved(t):
    """As fit(), for a wall on a circle, measured along its center line, or None."""
    t = np.asarray(t, float)
    bow = _bow(t)
    if not bow:
        return None
    flat = _rolled(t, bow)
    e = np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])
    F = flat[np.abs(e[:, 1]) > .9 * np.maximum(np.linalg.norm(e, axis=1), 1e-12)]
    if not len(F):
        return None
    h = float(np.median(np.abs(F[:, :, 1])))
    f = fit(flat, (np.array([0.0, 1.0]), -h, h, F))
    if isinstance(f, str) or f["s"][1] / bow[1] > math.radians(330):
        return None
    return {**f, "m": 0.0, "bow": bow}


_GLASS = re.compile(r"gla[sz]|\bGG\b|verglas|storefront", re.I)


def _glass_fit(parts):
    """A glass wall from its panels, mullions and doors: [(object, triangles)]. As fit(), with its mullions as "bars":
    ("v", place along the wall, foot, head) or ("h", height, start, end), and "bar", how wide they look from the front."""
    pane = [(e, t) for e, t in parts if e["kind"] == "Panel or plate"]
    door = [(e, t) for e, t in parts if e["kind"] == "Door"]
    rod = [(e, t) for e, t in parts if e["kind"] == "Mullion or member"]
    size = lambda t: float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum()) / 4
    clear = lambda e: _GLASS.search(f"{e['type']} {e.get('mat') or ''}") or e["a"] < .9
    if not pane and not door:
        return "has no panels"
    if sum(size(t) for e, t in pane + door if clear(e)) < .4 * sum(size(t) for _, t in pane + door):
        return "is a frame without glass, such as louvers, framing or a fence"
    t = np.concatenate([x for _, x in (pane or door)])
    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
    A = np.linalg.norm(nr, axis=1)
    big = (A > 1e-6) & (np.abs(nr[:, 2]) < .02 * A)
    if A[big].sum() < .5 * A.sum():
        return "leans or has no upright faces"
    h, a = nr[big][:, :2], A[big]
    n = np.linalg.eigh((h / a[:, None]).T @ h)[1][:, -1]
    if a[np.abs(h @ n / a) > .995].sum() < .7 * a.sum():
        return "is curved"
    u = np.array([-n[1], n[0]])
    d = np.sort(np.concatenate([[x[:, :, :2].reshape(-1, 2).dot(n).mean()] for _, x in (pane or door)]))
    m = float(np.median(d))
    if d[-1] - d[0] > 1.5:
        return "is not in one plane"
    span = lambda x, v: (float((x[:, :, :2] @ v).min()), float((x[:, :, :2] @ v).max()))
    deep = [b - a for a, b in (span(x, n) for _, x in rod)]
    th = min(1.0, max(.1, float(np.median(deep)) if deep else .2))
    if n[0] < -1e-9 or abs(n[0]) <= 1e-9 and n[1] < 0:      # the same direction fit() settles on
        n, m = -n, -m
    u = np.array([-n[1], n[0]])
    if u[0] < -1e-9:
        u = -u
    every = np.concatenate([x for _, x in parts if len(x)])
    nr = np.cross(every[:, 1] - every[:, 0], every[:, 2] - every[:, 0]) / 2
    A = np.linalg.norm(nr, axis=1)
    f = fit(every, (n, m - th / 2, m + th / 2, every[(A > 1e-8) & (np.abs(nr[:, :2] @ n) > .995 * A)]))
    if isinstance(f, str):
        return f
    runs, wide = {}, []
    for _, x in rod:
        s0, s1 = span(x, u)
        z0, z1 = float(x[:, :, 2].min()), float(x[:, :, 2].max())
        up = z1 - z0 > s1 - s0
        a, b, p, w = (z0, z1, (s0 + s1) / 2, s1 - s0) if up else (s0, s1, (z0 + z1) / 2, z1 - z0)
        wide.append(w)
        key = next((k for k in runs if k[0] == ("v" if up else "h") and abs(k[1] - p) < .08), None) or ("v" if up else "h", p)
        runs.setdefault(key, []).append([a, b])
    bars = []
    for (k, p), ab in runs.items():          # lengths end to end become one mullion
        ab.sort()
        cur = ab[0]
        for a, b in ab[1:]:
            if a - cur[1] < .5:
                cur[1] = max(cur[1], b)
            else:
                bars.append((k, p, *cur))
                cur = [a, b]
        bars.append((k, p, *cur))
    return {**f, "bars": bars[:400], "bar": min(.5, max(.04, float(np.median(wide)))) if wide else .1}


def _rings(T):
    """The outlines around flat triangles (n, 3, 2): [(outline counter-clockwise, [openings])], or None when they overlap or
    leave no clean edge."""
    ar = (T[:, 1, 0] - T[:, 0, 0]) * (T[:, 2, 1] - T[:, 0, 1]) - (T[:, 1, 1] - T[:, 0, 1]) * (T[:, 2, 0] - T[:, 0, 0])
    T, ar = T[np.abs(ar) > 1e-7], ar[np.abs(ar) > 1e-7]
    if not len(T) or len(T) > 12000:
        return None
    T = np.where((ar < 0)[:, None, None], T[:, ::-1], T)
    V, ix = np.unique(np.round(T.reshape(-1, 2) / .002).astype(np.int64), axis=0, return_inverse=True)
    ix = ix.reshape(-1, 3)
    V = V * .002
    n = {}
    for i in range(3):
        for a, b in zip(ix[:, i].tolist(), ix[:, (i + 1) % 3].tolist()):
            if a != b:
                n[(a, b)] = n.get((a, b), 0) + 1
    one = {}
    for (a, b), c in n.items():
        c -= n.get((b, a), 0)
        if c > 0:
            one[(a, b)] = c
    # corners that touch the middle of a longer side split it, so both sides of a joint cancel out
    ends = np.array(sorted({x for k in one for x in k}))
    P, net = V[ends], {}
    for (a, b), c in one.items():
        d = V[b] - V[a]
        L = math.hypot(*d)
        s = (P - V[a]) @ d / L
        on = (np.abs((P - V[a]) @ np.array([-d[1], d[0]]) / L) < .004) & (s > .003) & (s < L - .003)
        way = [a, *ends[on][np.argsort(s[on])].tolist(), b]
        for x, y in zip(way, way[1:]):
            net[(x, y)] = net.get((x, y), 0) + c
    out = {}
    for (a, b), c in net.items():
        c -= net.get((b, a), 0)
        if c > 1:
            return None
        if c == 1:
            out.setdefault(a, []).append(b)
    loops = []
    while out:
        a = next(iter(out))
        ring, b = [a], out[a].pop()
        if not out[a]:
            del out[a]
        while b != ring[0]:
            if b not in out or len(ring) > 5000:
                return None
            go = out[b]
            if len(go) > 1:              # two outlines touch at a corner: keep to the sharpest left turn
                w = V[b] - V[ring[-1]]
                go.sort(key=lambda c: math.atan2(w[0] * (V[c] - V[b])[1] - w[1] * (V[c] - V[b])[0], w @ (V[c] - V[b])))
            ring.append(b)
            c = go.pop()
            if not go:
                del out[b]
            b = c
        r = G.straight([tuple(map(float, V[k])) for k in ring], 1e-3)
        if len(r) >= 3 and abs(G.area(r)) > .02:
            loops.append(r)
    parts = [(r, []) for r in loops if G.area(r) > 0]
    for h in loops:
        if G.area(h) < 0:
            home = [p for p in parts if G.inside(((h[0][0] + h[1][0]) / 2, (h[0][1] + h[1][1]) / 2), p[0])]
            if not home:
                return None
            min(home, key=lambda p: G.area(p[0]))[1].append(h[::-1])
    got = sum(G.area(r) - sum(map(G.area, hs)) for r, hs in parts)
    if not parts or abs(got / (np.abs(ar).sum() / 2) - 1) > .02 or any(len(r) > 480 or not G.simple(r) for r, _ in parts):
        return None
    return parts


DEEP = "is a footing or a pile, not a floor"


def _slab_fit(t, volume, deep=False):
    """A level slab from its triangles: its top, thickness and outlines with their openings, or a reason it has none."""
    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
    A = np.linalg.norm(nr, axis=1)
    k = nr[:, 2] / np.maximum(A, 1e-12)
    flat, z = np.abs(k) > .9995, t[:, :, 2].mean(axis=1)
    if A[(k > .3) & ~flat].sum() > .05 * A[k > .3].sum():
        return "slopes"

    def face(m, far):
        q = np.round(z[m] / .01).astype(int)
        big = {x: float(A[m][q == x].sum()) for x in set(q.tolist())}
        top = max(big.values())
        x = far(x for x, y in big.items() if y > .2 * top)
        return float(z[m][q == x].mean()), m & (np.abs(z - x * .01) < .012), max(big.values()) - big[x]
    up, dn = flat & (k > 0), flat & (k < 0)
    if not up.any() or not dn.any():
        return "has no level top"
    z1, top, more = face(up, max)
    z0, _, _ = face(dn, min)
    a = float(A[top].sum())
    if more > .1 * a:
        return "has more than one height"
    th = z1 - z0
    if not .02 < th < 9.9 or th > .45 * math.sqrt(a) and not deep:
        return DEEP
    if volume and abs(a * th / volume - 1) > OFF:
        return "has a shape BidLine would change by more than a tenth"
    parts = _rings(t[top][:, :, :2])
    if not parts:
        return "has an outline BidLine cannot follow"
    if sum(len(h) for _, h in parts) > 50:
        return "has more than 50 openings"
    return {"z": z1, "th": th, "parts": parts}


def _roof_fit(t, said):
    """A roof from its triangles, or a reason it has none: as an outline with sloping sides when that gives the same shape,
    otherwise as the flat faces it is made of. said: the thickness its layers add up to."""
    nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
    A = np.linalg.norm(nr, axis=1)
    vol = abs(float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum())) / 6
    m = (nr[:, 2] > .012 * A) & (A > 1e-6)
    u, k = t[m], nr[m] / A[m][:, None]
    if not len(u) or len(u) > 12000:
        return "has too odd a shape"
    pl = np.stack([-k[:, 0] / k[:, 2], -k[:, 1] / k[:, 2], np.einsum("ij,ij->i", k, u[:, 0]) / k[:, 2]], axis=1)       # z = a x + b y + c
    c = u.mean(axis=1)
    seen = np.ones(len(u), bool)         # layers drawn as separate solids: only what shows from above
    for i in range(len(u)):
        over = np.nonzero(pl @ np.array([c[i, 0], c[i, 1], 1.0]) > c[i, 2] + .02)[0]
        if len(over):
            a = u[over][:, :, :2]
            s = np.stack([(a[:, (j + 1) % 3, 0] - a[:, j, 0]) * (c[i, 1] - a[:, j, 1]) - (a[:, (j + 1) % 3, 1] - a[:, j, 1]) * (c[i, 0] - a[:, j, 0]) for j in range(3)])
            seen[i] = not ((s > 1e-7).all(axis=0) | (s < -1e-7).all(axis=0)).any()
    u, pl, c, a = u[seen], pl[seen], c[seen], A[m][seen]
    area = float(a.sum())
    th = vol / area
    if said and abs(th / said - 1) < .1:
        th = said
    if not .02 < th < 9.9:
        return "has no steady thickness"
    # the planes it is made of
    groups = []
    for i in np.argsort(-a):
        for g in groups:
            if np.abs((g[0] - pl[i]) @ np.array([c[i, 0], c[i, 1], 1.0])) < .02 and np.abs(g[0][:2] - pl[i][:2]).max() < .012:
                g[1].append(i)
                break
        else:
            groups.append((pl[i], [i]))
    low = lambda p: th * math.sqrt(1 + p[0] ** 2 + p[1] ** 2)       # straight down from the top to the underside
    rings = _rings(u[:, :, :2])
    r3 = lambda x: round(float(x), 4)
    if rings and len(rings) == 1 and not rings[0][1]:
        poly = rings[0][0]
        e = {"poly": [[r3(x) for x in p] for p in poly]}
        if len(groups) == 1:
            p = groups[0][0]
            g = math.hypot(p[0], p[1])
            if g > 4:
                return "is steeper than BidLine's roofs"
            z = min(p[0] * x + p[1] * y + p[2] for x, y in poly) - low(p)
            return {"z": z, "th": th, "e": {**e, "shape": "flat"} if g < .001 else {**e, "shape": "slope", "pitch": r3(g * 12), "dir": r3(math.degrees(math.atan2(p[1], p[0])))}}
        if len(groups) <= 40:
            sides = []
            for i in range(len(poly)):
                (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % len(poly)]
                L = math.dist(poly[i], poly[(i + 1) % len(poly)])
                n = (-(y1 - y0) / L, (x1 - x0) / L)
                q = ((x0 + x1) / 2 + n[0] * .05, (y0 + y1) / 2 + n[1] * .05)
                p = next((g[0] for g in groups for j in g[1] if G.inside(q, u[j][:, :2].tolist())), None)
                g = 0 if p is None else math.hypot(p[0], p[1])
                sides.append((g * 12, p[0] * x0 + p[1] * y0 + p[2] - low(p)) if .002 < g < 4 and (p[0] * n[0] + p[1] * n[1]) / g > .999 else None)
            if any(sides):
                z = min(s[1] for s in sides if s)
                e |= {"shape": "hip", "pitch": r3(next(s[0] for s in sides if s)), "edges": [{"on": True, "pitch": r3(s[0]), **({"up": r3(s[1] - z)} if s[1] - z > .004 else {})} if s else {"on": False} for s in sides]}
                try:
                    f = bimroof.surface({**e, "overhang": 0}, {}, z)
                    ours = sum(abs(G.area(x)) * math.sqrt(1 + p[0] ** 2 + p[1] ** 2) for x, p in f.faces)
                    near = all(abs(f.under(x) + low(p) - y) < .08 for x, y, p in zip(c[:, :2].tolist(), c[:, 2].tolist(), pl.tolist()))
                    if near and abs(ours / area - 1) < .02 and not f.notes:
                        return {"z": z, "th": th, "e": e}
                except (ValueError, ZeroDivisionError, RecursionError):
                    pass
        if len(groups) > 12 and len(poly) == 4:      # an arched roof
            under = np.array([z - low(p) for z, p in zip(c[:, 2], pl)])
            for turn in (False, True):
                x = {**e, "shape": "vault", "turn": turn, "rise": r3(max(under) - min(g[0] @ [x, y, 1] - low(g[0]) for g in groups for j in g[1][:200] for x, y in u[j][:, :2]))}
                z = float(max(under)) - x["rise"]
                f = bimroof.surface({**x, "overhang": 0}, {}, z)
                ours = sum(abs(G.area(q)) * math.sqrt(1 + p[0] ** 2 + p[1] ** 2) for q, p in f.faces)
                off = np.abs(np.array([f.under(q) for q in c[:, :2].tolist()]) - under)
                if abs(ours / area - 1) < .02 and a[off > .12].sum() < .08 * area:
                    return {"z": z, "th": th, "e": x}
    # any other shape keeps its own faces
    faces = []
    for p, ii in groups:
        rs = _rings(u[ii][:, :, :2])
        if rs:
            cells = [x for r, hs in rs for x in ([r] if not hs and G.convex(r, 1e-4) else G.triangles(r, hs))]
        else:                            # too thin for clean edges, as at the foot of an arch
            q = np.unique(u[ii][:, :, :2].reshape(-1, 2), axis=0).tolist()
            hull = [q[i] for i in bimroof._hull(q, range(len(q)))]
            cells = [hull] if len(hull) > 2 and abs(G.area(hull)) < 1.05 * float((a[ii] / np.sqrt(1 + (pl[ii][:, :2] ** 2).sum(axis=1))).sum()) + .02 else u[ii][:, :, :2].tolist()
        d = low(p)
        faces += [[[float(x), float(y), float(p[0] * x + p[1] * y + p[2] - d)] for x, y in G.ccw(f)] for f in cells if abs(G.area(f)) > .01]
    if len(faces) > 500:
        return "curves in more than one direction"
    z = min(x[2] for f in faces for x in f)
    if rings:
        poly = max(rings, key=lambda r: G.area(r[0]))[0]
    else:
        q = u[:, :, :2].reshape(-1, 2).tolist()
        poly = [q[i] for i in bimroof._hull(q, range(len(q)))]
    return {"z": z, "th": th, "e": {"poly": [[r3(x) for x in p] for p in poly], "shape": "kept", "faces": [[[r3(p[0]), r3(p[1]), r3(p[2] - z)] for p in f] for f in faces]}}


def _join(W):
    """Carries wall ends to the center lines of the walls they meet, so corners close and tees butt."""
    round_ = [w for w in W if "bow" in w]
    W = [w for w in W if "bow" not in w]
    old = [(w["s"][0], w["s"][1]) for w in W]
    P = lambda w, s: w["u"] * s + w["n"] * w["m"]
    for i, w in enumerate(W):
        for end in (0, 1):
            p, best = P(w, old[i][end]), None
            for j, v in enumerate(W):
                if j == i or v["lo"] > w["hi"] - .5 or v["hi"] < w["lo"] + .5:
                    continue
                cr = w["u"][0] * v["u"][1] - w["u"][1] * v["u"][0]
                if abs(cr) < .34:      # nearly parallel: the same line carried on, or a wall alongside
                    if abs(cr) < .02 and abs(p @ v["n"] - v["m"]) < .1:
                        for q in old[j]:
                            g = abs(float(P(v, q) @ w["u"]) - old[i][end])
                            if g < .1 and best is None:
                                best = (g, (float(P(v, q) @ w["u"]) + old[i][end]) / 2)
                    continue
                r = P(v, 0) - P(w, 0)
                s = (r[0] * v["u"][1] - r[1] * v["u"][0]) / cr
                x = P(w, s)
                along = float(x @ v["u"])
                reach = (v["th"] / 2 + w["th"] / 2 * math.sqrt(max(0, 1 - cr * cr))) / abs(cr) + SNAP
                reach = min(reach, .8 * (v["th"] + w["th"]) + SNAP, .45 * (old[i][1] - old[i][0]) + SNAP)
                if abs(s - old[i][end]) <= reach and old[j][0] - w["th"] / 2 - SNAP <= along <= old[j][1] + w["th"] / 2 + SNAP:
                    g = abs(s - old[i][end])
                    if best is None or g < best[0]:
                        best = (g, float(s))
            if best:
                w["s"][end] = best[1]
        if w["s"][1] - w["s"][0] < .1:
            w["s"] = list(old[i])
    for w in round_:                  # where a curved wall and a straight one meet, both ends go to the crossing of their center lines
        c, R, a = w["bow"]
        for v in W:
            if v["lo"] > w["hi"] - .5 or v["hi"] < w["lo"] + .5:
                continue
            q, d = float(c @ v["u"]), float(c @ v["n"]) - v["m"]
            if abs(d) > R + .3 * v["th"]:
                continue
            k = math.sqrt(max(0.0, R * R - d * d))
            reach = v["th"] + w["th"] + SNAP
            for s in (q - k, q + k):
                x = P(v, s) if k else c - v["n"] * d * R / abs(d)
                along = _seen(w, x)[0]
                if along < w["s"][0] - reach or along > w["s"][1] + reach or s < v["s"][0] - reach or s > v["s"][1] + reach:
                    continue
                for z, now, far in ((v, s, w), (w, along, v)):
                    end = min((0, 1), key=lambda e: abs(z["s"][e] - now))
                    if abs(z["s"][end] - now) <= min(reach, .45 * (z["s"][1] - z["s"][0])):
                        z["s"][end] = now


def _level(line, s):
    return float(np.interp(s, [p[0] for p in line], [p[1] for p in line]))


def _tid(kind, rid, key, th=None):
    return f"RV-{kind[0].upper()}-" + hashlib.md5(f"{rid}|{key}|{th}".encode()).hexdigest()[:10]


def _on_stair(q, h, steps, types, used):
    """The stair and side a measured railing follows, or None."""
    for x, z, rise in steps:
        for side in ("left", "right"):
            if (x["id"], side) in used:
                continue
            line = [(*p[:2], z + p[2]) for p in bimstair.along({"side": side}, x, types[x["type"]], rise)[0]]
            L = bimstair.length(line)
            if not .8 < q["length"] / L < 1.25:
                continue
            seg = [(np.array(a), np.array(b)) for a, b in zip(line, line[1:]) if math.dist(a[:2], b[:2]) > .02]

            def far(p):
                best = 9.0
                for a, b in seg:
                    u = b - a
                    s = min(1, max(0, float((p[:2] - a[:2]) @ u[:2] / (u[:2] @ u[:2]))))
                    c = a + u * s
                    best = min(best, max(math.dist(p[:2], c[:2]) / .8, abs(p[2] - h - c[2]) / 1.3))
                return best
            P = [np.array(p, float) for p in q["path"]]
            if max(far((a * (4 - k) + b * k) / 4) for a, b in zip(P, P[1:]) for k in (1, 2, 3)) < 1:
                return x, side
    return None


def _outside(model, spaces):
    """Marks the converted wall types that stand between the rooms and outdoors, so the doors, decks and lists of the window know them."""
    run, own, T = {}, {t["id"]: t for t in model["types"]}, bim.types_of(model)
    for w in model["els"]:
        t = own.get(w.get("type")) if w["kind"] == "wall" else None
        if not t or t.get("ext"):
            continue
        L = math.dist(w["a"], w["b"])
        if L < 1:
            continue
        u = ((w["b"][0] - w["a"][0]) / L, (w["b"][1] - w["a"][1]) / L)
        far = T[t["id"]]["thick"] / 24 + .4
        near = [s["poly"] for s in spaces if s["level"] == w["level"]]
        for k in range(8):
            d = L * (k + .5) / 8
            sides = sum(any(G.inside((w["a"][0] + u[0] * d - u[1] * far * s, w["a"][1] + u[1] * d + u[0] * far * s), p) for p in near) for s in (1, -1))
            if sides:
                run.setdefault(w["type"], [0, 0])[sides - 1] += L / 8
    for k, (out, between) in run.items():
        if out > 2 * between:
            own[k]["ext"] = True


def adopt(ref, pos, model, move=(0, 0, 0), only=None, picks=None, parts=PARTS):
    """{"model": the model with the walls added, "report": {...}}. pos: the opened model's triangles; move: how far it was moved
    to line up with the others shown; only: positions in ref["els"], or None for all of them; parts: which kinds to take."""
    model = copy.deepcopy(model)
    taken = set((model.get("taken") or {}).get(ref["id"]) or [])
    els = ref["els"]
    pick = lambda part, *kinds: [i for i, e in enumerate(els) if part in parts and e["kind"] in kinds and i not in taken and (only is None or i in only)]
    kids = {}
    for i, e in enumerate(els):
        if "of" in e:
            kids.setdefault(e["of"], []).append(i)
    own = lambda i: els[i]["tn"] and not kids.get(i) and "of" not in els[i]       # some files call a plain wall a curtain wall
    walls = [i for i in pick("wall", "Wall") if els[i]["tn"]] + [i for i in pick("wall", "Curtain wall") if own(i)]
    move = np.array([float(x) for x in move])
    left, W = [], []
    T = lambda e: pos[e["t0"]:e["t0"] + e["tn"]].astype(np.float64) + move

    def leave(i, why):
        left.append({"i": i, "name": els[i]["name"], "kind": els[i]["kind"], "why": why})
    box = lambda e: np.array(e["box"], float) + move
    fills = [i for i, e in enumerate(els) if e["kind"] in ("Door", "Window") and "box" in e and i not in taken]
    for i in walls:
        f = fit(T(els[i]))
        if isinstance(f, str):
            f = fit_curved(T(els[i])) or f
        if isinstance(f, str):
            leave(i, f)
            continue
        said = els[i]["q"].get("width")
        if els[i]["src"] == "file" and said and abs(f["th"] - said) > max(.12, .25 * said) or f["th"] > 1.5 * (f["s"][1] - f["s"][0]):
            leave(i, "has no steady thickness")
            continue
        f |= {"net0": f["net"], "i": i, "hi": max(p[1] for p in f["line"]), "ops": []}
        W.append(f)
    glass = []
    for i in pick("glass", "Curtain wall"):
        ks = kids.get(i, [])
        if own(i) or els[i].get("of") is not None and els[els[i]["of"]]["kind"] == "Curtain wall":
            continue                     # a panel of another glass wall
        glass.append(i)
        f = _glass_fit([(els[k], T(els[k])) for k in ks if els[k]["tn"]]) if ks else "has no panels" if els[i]["tn"] else "has no panels, or was opened by an earlier BidLine: open the file again"
        if isinstance(f, str):
            leave(i, f)
            continue
        f |= {"net0": f["net"], "i": i, "hi": max(p[1] for p in f["line"]), "ops": []}
        W.append(f)

    # doors and windows: the hole each one sits in, or its own size where the file did not cut the wall
    used, seat = set(), []
    for k in fills:
        e, b = els[k], box(els[k])
        c = b.mean(axis=0)
        q = e["q"]
        for f in W:
            s, off = _seen(f, c[:2])
            if e.get("of") != f["i"] and off > f["th"] / 2 + (1.8 if e["kind"] == "Door" else .8) or not f["s"][0] - .2 < s < f["s"][1] + .2 or b[1][2] < f["lo"] + .5 or b[0][2] > f["hi"] - .5:
                continue
            ext = np.abs(b[1][:2] - b[0][:2])
            run = f["u"] if "bow" not in f else (_bent(f, s + .1) - _bent(f, s - .1)) / .2
            w = float(q.get("width") or ext @ np.abs(run))
            h = float(q.get("height") or b[1][2] - b[0][2])
            z0 = float(b[0][2])
            best = None
            for r in f["holes"]:
                over = max(0, min(r[1], s + w / 2) - max(r[0], s - w / 2)) * max(0, min(r[3], z0 + h) - max(r[2], z0))
                iou = over / ((r[1] - r[0]) * (r[3] - r[2]) + w * h - over)
                if iou > .45 and (best is None or iou > best[0]):
                    best = (iou, r)
            if e.get("of") is not None and els[e["of"]]["kind"] == "Curtain wall":
                if e["of"] != f["i"]:
                    continue             # a door that is a panel of a glass wall belongs to that wall
                off = 0
            hall = next((r for r in f["holes"] if r[0] < s < r[1] and r[2] < z0 + h / 2 < r[3]), None)      # a larger hole it shares with others
            seat.append((-(best[0] if best else 0), off, k, f, best and best[1], None if best else hall, [s - w / 2, s + w / 2, max(z0, f["lo"]), min(z0 + h, f["hi"])]))
    full = set()
    cut = {}
    for _, off, k, f, r, hall, own in sorted(seat, key=lambda x: (x[0], x[1])):
        if k in used or r is not None and id(r) in full:
            continue
        if r is None:
            if hall:
                if id(hall) in full:
                    continue
                own = [max(own[0], hall[0]), min(own[1], hall[1]), max(own[2], hall[2]), min(own[3], hall[3])]
            if any(min(own[1], o[0][1]) - max(own[0], o[0][0]) > .1 and min(own[3], o[0][3]) - max(own[2], o[0][2]) > .1 for o in f["ops"]):
                continue
            if hall:
                cut.setdefault(id(hall), []).append(own)
            else:
                f["net"] -= (own[1] - own[0]) * (own[3] - own[2])
        else:
            full.add(id(r))
        used.add(k)
        f["ops"].append((r or own, k))
    good = []
    for f in W:
        e = els[f["i"]]
        for h in f["holes"]:
            rest = [h] if id(h) not in full else []
            for o in cut.get(id(h), []):
                rest = [p for q in rest for p in _less(q, o)]
            f["ops"] += [(q, None) for q in rest]
        want = [] if f.get("bars") is not None else [x for x in (e["q"].get("volume"), e.get("check")) if x]      # some files leave their own openings out of the volume
        if want and min(abs(n * f["th"] / x - 1) for x in want for n in (f["net"], f["net0"])) > OFF and not (e["src"] == "file" and e["q"].get("area") and min(abs(n / e["q"]["area"] - 1) for n in (f["net"], f["net0"])) <= OFF):
            leave(f["i"], "has a shape BidLine would change by more than a tenth")
            used -= {k for _, k in f["ops"]}
        else:
            good.append(f)
    _join(good)

    # levels: the opened model's own when nothing is drawn yet, otherwise the ones already here
    if not model["els"]:
        lv = []
        for l in sorted(ref["levels"], key=lambda l: l["elev"]):
            if not lv or l["elev"] + move[2] - lv[-1]["elev"] >= .5:
                lv.append({"id": f"L{len(lv) + 1}", "name": l["name"], "elev": round(l["elev"] + float(move[2]), 4)})
        model["levels"] = lv
        if len(lv) == 1:
            lv.append({"id": "L2", "name": "Level 2", "elev": round(max([f["hi"] for f in good], default=lv[0]["elev"] + 10), 4)})
            if lv[1]["elev"] - lv[0]["elev"] < .5:
                lv[1]["elev"] = lv[0]["elev"] + 10
    levels = sorted(model["levels"], key=lambda l: l["elev"])
    named = {l["id"]: l["elev"] + float(move[2]) for l in ref["levels"]}

    def level(e, lo):
        z = named.get(e["level"])
        hit = z is not None and next((l for l in levels if abs(l["elev"] - z) < .5), None)
        return hit or next((l for l in reversed(levels) if l["elev"] <= lo + .5), levels[0])
    group, over = {g["key"]: g for g in bim.groups(ref)}, {id(els[n]) for n in bimopened.upper(ref)}
    have = {t["id"] for t in model["types"]}

    def price(e):
        got, p = bimopened.pick(picks, e, id(e) in over)
        p = p if got else group[bimopened.key(e, id(e) in over)]["suggest"]
        return [list(p)] if p and p[1] in bim.MEASURES else []

    def add_type(t):
        if t["id"] not in have:
            have.add(t["id"])
            model["types"].append(bim.clean_type(t))
        return t["id"]
    short = lambda s: re.sub(r"^(?:Basic|Stacked) Wall:", "", s)
    F, R, deep = {}, {}, []
    for i in pick("floor", "Floor or slab"):
        e = els[i]
        if not e["tn"] or e.get("of") is not None and els[e["of"]]["kind"] == "Stair":
            continue
        F[i] = _slab_fit(T(e), e.get("check") or e["q"].get("volume"))
        if "footing" in parts and (F[i] == DEEP or not isinstance(F[i], str) and re.search(r"pile cap|footing", e["type"], re.I)):         # pile caps and piles, which some files keep with the slabs
            deep.append(i)
            del F[i]
    for i in pick("roof", "Roof"):
        if els[i]["tn"]:
            R[i] = _roof_fit(T(els[i]), sum(l["t"] or 0 for l in els[i].get("lay") or []) / 12)
        elif kids.get(i):
            R[i] = "is made of separate parts"
    ids = {e["id"] for e in model["els"]}

    def new_id(k):
        base = f"o{ref['id'][1:]}-{k}"
        n, x = 1, base
        while x in ids:
            n, x = n + 1, f"{base}-{n + 1}"
        ids.add(x)
        return x
    r3 = lambda x: round(float(x), 4)
    made = {"wall": 0, "glass": 0, "floor": 0, "roof": 0, "stair": 0, "railing": 0, "door": 0, "window": 0, "opening": 0, "room": 0}
    mine, new = list(taken), []

    def layers(e, th, name):
        lay = [{"name": l["name"], "t": l["t"]} for l in e.get("lay") or [] if l.get("t") is not None]
        if not lay or any(l["t"] > 119 for l in lay) or abs(sum(l["t"] for l in lay) - th) > .3:
            lay = [{"name": e.get("mat") or name, "t": round(th, 3)}]
        return lay
    for f in good:
        e = els[f["i"]]
        th = f["th"] * 12
        lay = layers(e, th, "Wall")
        if f.get("bars") is not None:
            pane = max((els[k] for k in kids[f["i"]] if els[k]["kind"] == "Panel or plate"), key=lambda k: k["q"].get("area", 0), default=None)
            cost = price(pane) if pane else []
            if pane is None or cost and cost[0][0] == "CURTAIN-WALL" and re.search(r"store ?front", e["type"], re.I):
                cost = [["SF-ALUM" if re.search(r"store ?front", e["type"], re.I) else "CURTAIN-WALL", "area", 1]]
            t = add_type({"id": _tid("wall", ref["id"], e["type"], round(th, 1)), "kind": "wall", "name": re.sub(r"^[^:]*:", "", e["type"]), "color": "#6EA6C8", "layers": [{"name": "Framing and glass", "t": round(th, 3)}], "glass": True, "cost": cost})
        else:
            t = add_type({"id": _tid("wall", ref["id"], e["type"], round(sum(l["t"] for l in lay), 1)), "kind": "wall", "name": short(e["type"]), "color": e["c"], "layers": lay, "cost": price(e)})
        l = level(e, f["lo"])
        s0, s1 = f["s"]
        P = lambda s: [r3(x) for x in _bent(f, s)]
        w = {"id": new_id(f["i"]), "kind": "wall", "type": t, "level": l["id"], "a": P(s0), "b": P(s1), "base": r3(f["lo"] - l["elev"]), "height": r3(f["hi"] - f["lo"])}
        if "bow" in f:
            w["bulge"] = round(math.tan((s1 - s0) / f["bow"][1] / 4), 7)
        if not w["base"]:
            del w["base"]
        stop = next((x["id"] for x in levels if abs(x["elev"] - f["hi"]) < .01 and x["elev"] > l["elev"]), None)
        if stop and max(p[1] for p in f["line"]) - min(p[1] for p in f["line"]) <= .04:      # it ends at a level, so it stays with that level
            w["top"] = stop
            del w["height"]
        if max(p[1] for p in f["line"]) - min(p[1] for p in f["line"]) > .04:
            w["prof"] = [[r3(min(1, max(0, (p[0] - s0) / (s1 - s0)))), r3(p[1] - f["lo"])] for p in f["line"]]
        if f.get("bars") is not None:
            w["grid"] = {"w": r3(f["bar"]), "bars": [[k, r3(p - (s0 if k == "v" else f["lo"])), r3(a - (f["lo"] if k == "v" else s0)), r3(b - (f["lo"] if k == "v" else s0))] for k, p, a, b in f["bars"]]}
            mine += [k for k in kids[f["i"]] if els[k]["kind"] != "Door"]
            made["glass"] += 1
        else:
            made["wall"] += 1
            new.append(w["id"])
        model["els"].append(w)
        mine.append(f["i"])
        for r, k in f["ops"]:
            o = els[k] if k is not None else None
            r = [max(r[0], s0), min(r[1], s1), r[2], min(r[3], max(_level(f["line"], x) for x in (max(r[0], s0) + .01, min(r[1], s1) - .01)))]
            if r[1] - r[0] < .3 or r[3] - r[2] < .3 or o is None and (r[0] < s0 + .02 or r[1] > s1 - .02) and r[1] - r[0] < 1.5:
                used.discard(k)              # a notch at a corner, not an opening
                continue
            width, high, sill = r3(r[1] - r[0]), r3(r[3] - r[2]), r3(r[2] - l["elev"])
            kind = GROUPS[o["kind"]] if o else "door" if r[2] < f["lo"] + .1 else "window"
            if o:
                q = o["q"]
                t = add_type({"id": _tid(kind, ref["id"], o["type"]), "kind": kind, "name": o["type"], "color": o["c"], "w": r3(q.get("width") or width), "h": r3(q.get("height") or high), "sill": max(0, sill), "cost": price(o),
                              **({"glass": True} if kind == "window" or re.search(r"glas|glaz", o["type"], re.I) else {}), **({"leaf": 2 if bim.paired(o["type"], width) else 1} if kind == "door" else {})})
                mine.append(k)
            else:
                t = add_type({"id": "RV-OPEN-" + kind[0].upper(), "kind": kind, "name": "Plain opening", "color": "#B0B5B9", "w": 3, "h": 7 if kind == "door" else 4, "sill": 0 if kind == "door" else 3, "open": True, "leaf": 0, "cost": []})
            model["els"].append({"id": new_id(k if k is not None else f"{f['i']}h{len(ids)}"), "kind": kind, "type": t, "host": w["id"], "at": r3(max(0, (r[0] + r[1]) / 2 - s0)), "w": width, "h": high, "sill": sill})
            made[kind if o else "opening"] += 1

    flat = {"floor": [], "roof": []}
    for i, f in F.items():
        e = els[i]
        if isinstance(f, str):
            leave(i, f)
            continue
        lay = layers(e, f["th"] * 12, "Floor")
        t = add_type({"id": _tid("floor", ref["id"], e["type"], round(sum(l["t"] for l in lay), 1)), "kind": "floor", "name": re.sub(r"^Floor:", "", e["type"]), "color": e["c"], "layers": lay, "cost": price(e)})
        l = level(e, f["z"])
        for n, (poly, holes) in enumerate(f["parts"]):
            x = {"id": new_id(i if not n else f"{i}p{n}"), "kind": "floor", "type": t, "level": l["id"], "poly": [[r3(c) for c in p] for p in poly], "holes": [[[r3(c) for c in p] for p in h] for h in holes]}
            if r3(f["z"] - l["elev"]):
                x["offset"] = r3(f["z"] - l["elev"])
            model["els"].append(x)
            flat["floor"].append(x["id"])
        made["floor"] += 1
        mine.append(i)
    for i, f in R.items():
        e = els[i]
        if isinstance(f, str):
            leave(i, f)
            continue
        lay = layers(e, f["th"] * 12, "Roof")
        t = add_type({"id": _tid("roof", ref["id"], e["type"], round(sum(l["t"] for l in lay), 1)), "kind": "roof", "name": re.sub(r"^Basic Roof:", "", e["type"]), "color": e["c"], "layers": lay, "cost": price(e), "shape": "flat", "pitch": 0})
        l = level(e, f["z"])
        x = {"id": new_id(i), "kind": "roof", "type": t, "level": l["id"], "overhang": 0, **f["e"]}
        if r3(f["z"] - l["elev"]):
            x["offset"] = r3(f["z"] - l["elev"])
        model["els"].append(x)
        flat["roof"].append(x["id"])
        made["roof"] += 1
        mine.append(i)

    types = bim.types_of(model)
    steps, stairs, rails = [], pick("stair", "Stair"), pick("railing", "Railing")
    for i in stairs:
        e = els[i]
        ks = [k for k in kids.get(i, []) if els[k]["kind"] in ("Stair flight", "Floor or slab", "Mullion or member", "Other object")]
        body = [k for k in ([i] if e["tn"] else []) + [k for k in ks if els[k]["kind"] in ("Stair flight", "Floor or slab")] if els[k]["tn"]]
        if not body:
            leave(i, "has no steps in the file")
            continue
        fs = bimsteps.fit_stairs(np.concatenate([T(els[k]) for k in body]))
        if isinstance(fs, str):
            leave(i, fs)
            continue
        name = re.sub(r"^(?:[\w-]+ )*Stair:", "", e["type"])
        for n, f in enumerate(fs):
            build = next(b for rx, b in ((r"concrete|brick|precast|cast.in|beton|massiv", "solid"), (r"middle|mono", "mono"), (r"open riser|spiral|spindel|wendel", "open"), (r"residential|wood|timber|holz", "closed"), (r"", "pan")) if re.search(rx, e["type"], re.I))
            cost = [[c, "flights" if m == "count" else m, x] for c, m, x in price(e)]
            t = add_type({"id": _tid("stair", ref["id"], e["type"]), "kind": "stair", "name": name, "color": e["c"], "build": build, "w": f["e"]["w"], "rmax": round(f["r"] * 12, 3), "tread": f["e"].get("tread") or 11, "waist": 6, "cost": cost})
            l = level(e, f["z"]) if n == 0 else next((x for x in reversed(levels) if x["elev"] <= f["z"] + .5), levels[0])
            x = {"id": new_id(i if not n else f"{i}p{n}"), "kind": "stair", "type": t, "level": l["id"], **f["e"]}
            if abs(f["z"] - l["elev"]) > .02:
                x["offset"] = r3(f["z"] - l["elev"])
            up = next((q["elev"] for q in levels if q["elev"] > l["elev"]), None)
            if up is not None and abs(f["z"] + x["height"] - up) < .02:
                del x["height"]             # it climbs to the next level, and stays with it
            model["els"].append(x)
            steps.append((x, f["z"], f["n"] * f["r"]))
        types = bim.types_of(model)
        made["stair"] += 1
        mine += [i, *ks]
    sides = {(x.get("stair"), x.get("side")) for x in model["els"] if x["kind"] == "railing"}
    for i in rails:
        e = els[i]
        f = bimsteps.fit_rail(T(e)) if e["tn"] else "has no shape in the file"
        if isinstance(f, str):
            leave(i, f)
            continue
        for n, q in enumerate(f["paths"]):
            h, zs = q["h"], [float(p[2]) for p in q["path"]]
            wall = h < 1.7 and not f["posts"]                           # brackets only: a handrail on a wall
            if wall:
                h = 34 / 12
            elif max(zs) - min(zs) < .1:                                # posts can run down the side of a slab
                h = min((zs[0] - x["elev"] for x in levels if 2 < zs[0] - x["elev"] < h + .3), key=lambda v: abs(v - 3.5), default=h)
            h = min(max(h, 1), 6)
            LF = q["length"]
            say = e["type"]
            each = LF / max(1, f["posts"]) * sum(p["length"] for p in f["paths"]) / LF
            how = {"fill": "none", "post_s": 0} if wall else {"fill": "glass", "post_s": 5} if re.search(r"glass|glas\b", say, re.I) else {"fill": "balusters", "gap": round(min(12, max(2, each * 12)), 2), "bal_w": .75, "post_s": 6} if f["posts"] and each < 1.2 else {"fill": "rails", "rails": 1, "post_s": round(min(10, max(3, each)), 2)}
            t = add_type({"id": _tid("railing", ref["id"], say, how["fill"]), "kind": "railing", "name": re.sub(r"^Railing:", "", say), "color": e["c"], "h": r3(h), "rail_w": 1.75, "rail_d": 1.5, "post_w": 1.75, "round": bool(re.search(r"pipe|rohr|handrail|handlauf", say, re.I)), **how, "cost": price(e)})
            types = bim.types_of(model)
            x = {"id": new_id(i if not n else f"{i}p{n}"), "kind": "railing", "type": t, "height": r3(h)}
            on = _on_stair(q, h, steps, types, sides)
            if on:
                x |= {"stair": on[0]["id"], "side": on[1], "level": on[0]["level"]}
                sides.add((on[0]["id"], on[1]))
            else:
                l = level(e, min(zs) - h) if n == 0 else next((x for x in reversed(levels) if x["elev"] <= min(zs) - h + .5), levels[0])
                up = [r3(z - h - l["elev"]) for z in zs]
                x |= {"level": l["id"], "path": [[r3(p[0]), r3(p[1])] for p in q["path"]]}
                if max(up) - min(up) > .03:
                    x["rise"] = up
                elif abs(up[0]) > .02:
                    x["offset"] = up[0]
            model["els"].append(x)
        made["railing"] += 1
        mine.append(i)

    def chosen(e, guess):                       # what the person picked for this kind and type in the opened model's price list
        got, p = bimopened.pick(picks, e, id(e) in over)
        if not got:
            return price(e) if guess else None
        p = [p[0], "surface", p[2]] if p and p[1] == "skin" else p
        return [list(p)] if p and p[1] in bim.MEASURES else []
    # the terrain becomes the ground, and flat site slabs become pads, paving and walks cut into it (bimsite.py)
    site = [i for i in pick("ground", "Site object") if els[i]["tn"] and i not in mine]
    sloped, falls, laid = 0, [], {}
    if site:
        tops = {i: bimsite.slope(T(els[i])) for i in site}
        hard = re.compile(r"pav|asphalt|road|drive|parking|walk|concrete|curb|pad\b", re.I)
        area = lambda i: float(np.prod((box(els[i])[1] - box(els[i])[0])[:2]))
        land = max((i for i in site if tops[i] and tops[i][1] - tops[i][0] > .5 and not hard.search(els[i]["type"])), key=area, default=None)
        for i in site:
            e = els[i]
            if tops[i] is None:
                leave(i, "has no top to measure")
                continue
            if i == land:
                f = bimsite.fit_ground(T(e))
                if isinstance(f, str):
                    leave(i, f)
                    continue
                l = levels[0]
                x = {"kind": "shape", "type": "Z-GROUND", "form": "ground", "poly": [[r3(p[0]), r3(p[1])] for p in f["poly"]], "edge": [r3(z - l["elev"]) for z in f["edge"]],
                     "spots": [[r3(s[0]), r3(s[1]), r3(s[2] - l["elev"])] for s in f["spots"]]}
            else:
                f = bimsite.fit_slab(T(e), _rings)
                if isinstance(f, str):
                    leave(i, f)
                    continue
                ty = "Z-PAVE" if re.search(r"pav|asphalt|road|drive|parking", e["type"], re.I) else "Z-WALK" if re.search(r"walk|concrete", e["type"], re.I) else "Z-LAWN" if re.search(r"lawn|grass|turf|plant", e["type"], re.I) else "Z-PAD"
                h = {"Z-PAVE": .83, "Z-WALK": .33, "Z-LAWN": .33}.get(ty, .5)
                top = f["top"] if f["top"] - f["low"] < .1 else f["mean"]      # a sloping top is drawn level, at its average height
                if f["top"] - f["low"] >= .1:
                    falls.append(i)
                l = next((q for q in reversed(levels) if q["elev"] <= top + .5), levels[0])
                x = {"kind": "shape", "type": ty, "form": "pull", "poly": [[r3(p[0]), r3(p[1])] for p in f["poly"]], "holes": [[[r3(p[0]), r3(p[1])] for p in hole] for hole in f["holes"]], "h": h, "z": r3(top - h - l["elev"])}
            laid[i] = {"id": new_id(i), "level": l["id"], **x}
            model["els"].append(laid[i])
            made["ground"] = made.get("ground", 0) + 1
            mine.append(i)
        g = laid.get(land)
        if g and falls:                          # a slab that slopes with the terrain lies on it; any other is drawn level
            tris = bimsite.surface(g, next(q["elev"] for q in levels if q["id"] == g["level"]))
            for i in falls:
                if laid[i]["type"] != "Z-PAD" and bimsite.follows(T(els[i]), tris):
                    laid[i]["lies"] = True
        sloped = sum(not laid[i].get("lies") for i in falls)

    runs = None
    if set(parts) & set(bimruns.PARTS):
        runs = bimruns.convert(els, T, move, (taken, lambda i: only is None or i in only), set(parts), {t["id"]: t for t in bim.library()["types"]}, chosen, lambda k, key: _tid(k, ref["id"], key))
        for i, why in runs["left"]:
            leave(i, why)
        for t in runs["types"].values():
            add_type(t)
        for i, lo, x in runs["els"]:
            l = level(els[i], lo)
            if x["kind"] == "item":
                x["z"] = r3(x["z"] - l["elev"])
            else:
                x["zs"] = [r3(z - l["elev"]) for z in x["zs"]]
                x["z"] = x["zs"][0]
                if "shut" in x:
                    x["shut"] = [[*p[:2], r3(p[2] - l["elev"])] for p in x["shut"]]
            model["els"].append({"id": new_id(i), "level": l["id"], **x})
        made |= runs["made"]
        mine += runs["taken"]

    fixed = None
    if set(parts) & set(bimfix.PARTS):
        gone = set(mine)
        fixed = bimfix.convert(els, T, lambda i: i not in gone and (only is None or i in only), set(parts), lambda e: chosen(e, False), lambda k, key: _tid(k, ref["id"], key))
        for i, why in fixed["left"]:
            leave(i, why)
        for t in fixed["types"].values():
            add_type(t)
        for i, z, x in fixed["els"]:
            l = level(els[i], z)
            model["els"].append({"id": new_id(i), "level": l["id"], "z": r3(z - l["elev"]), **x})
        made |= fixed["made"]
        mine += fixed["taken"]

    frame = None
    if set(parts) & set(bimframe.PARTS):
        frame = bimframe.convert(els, T, lambda t, v: _slab_fit(t, v, True), deep, lambda i: i not in taken and (only is None or i in only), set(parts), lambda e: chosen(e, True), lambda k, key: _tid(k, ref["id"], key))
        for i, why in frame["left"]:
            leave(i, why)
        for t in frame["types"].values():
            add_type(t)
        for i, z, x in frame["els"]:
            l = level(els[i], z)
            if abs(z - l["elev"]) > .003:
                x["offset"] = r3(z - l["elev"])
            model["els"].append({"id": new_id(i), "level": l["id"], **x})
        made |= frame["made"]
        mine += frame["taken"]

    rooms = {}
    if only is None and good:
        for i, e in enumerate(els):
            if e["kind"] != "Room" or not e["tn"] or i in taken:
                continue
            t = T(e)
            k = int(np.argmin(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2]))     # its largest floor triangle
            c = t[k].mean(axis=0)
            rooms[new_id(i)] = (i, {"kind": "room", "level": level(e, float(t[:, :, 2].min()))["id"], "p": [r3(c[0]), r3(c[1])], "name": e["name"][:60], "number": (e.get("no") or "")[:60]})
    model = bim.clean(model)
    sol = bim.solve({**model, "els": model["els"] + [{"id": x, **r} for x, (_, r) in rooms.items()]}, geometry=False)
    q = sol["els"]
    _outside(model, sol["spaces"])
    for x, (i, r) in rooms.items():      # only the ones the new walls close in, at about the size the file gives
        a = els[i]["q"].get("area")
        if q[x]["q"].get("area") and (not a or .8 < q[x]["q"]["area"] / a < 1.25):
            model["els"].append({"id": x, **r})
            made["room"] += 1
            mine.append(i)
    model.setdefault("taken", {})[ref["id"]] = sorted(set(mine))
    why = {}
    for x in left:
        k = (x["kind"], x["why"])
        why[k] = why.get(k, 0) + 1
    said = lambda ii: round(sum(els[i]["q"].get("area", 0) for i in ii))
    ours = lambda ids: round(sum(q[x]["q"]["area"] for x in ids))
    of = {"wall": [f["i"] for f in good if f.get("bars") is None], "floor": [i for i, f in F.items() if not isinstance(f, str)], "roof": [i for i, f in R.items() if not isinstance(f, str)]}
    return {"model": bim.clean(model), "report": {"walls": len(walls), "glass": len(glass), "floors": len(F), "roofs": len(R), "stairs": len(stairs), "railings": len(rails), "grounds": len(site), "sloped": int(sloped), "lies": len(falls) - int(sloped), "made": made, "left": left[:200], "why": [[k, w, n] for (k, w), n in why.items()],
            "area": {k: [said(ii), ours(new if k == "wall" else flat[k])] for k, ii in of.items() if ii}, "rooms": len(rooms), **({"fix": {"all": fixed["all"], "priced": fixed["priced"], "bare": fixed["bare"], "loose": fixed["loose"]}} if fixed else {}), **({"frame": {"all": frame["all"], "cf": {k: [round(a, 1), round(b, 1)] for k, (a, b) in frame["cf"].items()}}} if frame else {}), **({"runs": {"all": runs["all"], "feet": {k: [round(a), round(b)] for k, (a, b) in runs["feet"].items()}, "fits": runs["fits"], "guess": runs["guess"], "small": runs["small"]}} if runs else {}), "loose": len([k for k in fills if k not in used]), "fills": len(fills)}}
