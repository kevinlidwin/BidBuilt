"""Sections and elevations: a line on the plan becomes a view of the building looked at straight on. What the line goes through
is drawn cut, what stands behind it is drawn as it is seen from there, and lines hidden behind something nearer are left out.

A view's line lives in model["cuts"]: {"id", "name", "a": [x, y], "b": [x, y], "title", "depth", "jogs"}. "jogs" makes the cut
step sideways: [[feet from a, feet away from the eye], ...], each from there on to the next one or to b. The eye looks to the left of
the way from a to b, so a is on the left of the drawing. The view is as wide as its line, and as deep as "depth" feet if given.
Across the drawing is u, up is the elevation, both in feet."""
import base64
import io
import math
import re

import numpy as np

import bimgeom as G

_ID = re.compile(r"^[\w.:-]{1,60}$")
MOST = 60
MAX_LINES = 60000


def clean(rows, num, point, wrong):
    """The lines with every field checked. num and point are bim.py's checks."""
    out, ids = [], set()
    for r in rows[:MOST] if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        i = str(r.get("id") or "")
        if not _ID.match(i) or i in ids:
            raise wrong("A section line repeats an id.")
        ids.add(i)
        o = {"id": i, "name": str(r.get("name") or "A")[:4], "a": point(r.get("a"), "A section line"), "b": point(r.get("b"), "A section line")}
        if math.dist(o["a"], o["b"]) < 1:
            raise wrong("A section line is at least a foot long.")
        if r.get("title"):
            o["title"] = str(r["title"])[:60]
        if r.get("depth"):
            o["depth"] = num(r["depth"], "How far a section sees", .5, 1e5)
        jogs = _jogs(r.get("jogs"), num, math.dist(o["a"], o["b"]))
        if jogs:
            o["jogs"] = jogs
        out.append(o)
    return out


def _jogs(rows, num, L):
    """The steps in order, without those that lie past the line's ends or do not step."""
    v = sorted(([num(q[0], "A step in a section", -1e5, 1e6), num(q[1], "A step in a section", -1e5, 1e5)] for q in rows[:20] if isinstance(q, (list, tuple)) and len(q) == 2), key=lambda q: q[0]) if isinstance(rows, list) else []
    out, w = [], 0.0
    for u, d in v:
        if .1 <= u <= L - .1 and abs(d - w) > .01 and (not out or u - out[-1][0] > .05):
            out.append([round(u, 3), round(d, 3)])
            w = d
    return out


def strips(line):
    """[(from, to, feet away from the eye)]: the parts of the cut, across the drawing."""
    W, out, u, w = math.dist(line["a"], line["b"]), [], 0.0, 0.0
    for v, d in line.get("jogs") or []:
        out.append((u, v, w))
        u, w = v, d
    return out + [(u, W, w)]


def way(line):
    """The corners of the cut on the plan, from a's end to b's."""
    a, b = line["a"], line["b"]
    W = math.dist(a, b)
    r = ((b[0] - a[0]) / W, (b[1] - a[1]) / W)
    at = lambda u, w: [a[0] + r[0] * u - r[1] * w, a[1] + r[1] * u + r[0] * w]
    return [at(*q) for u, v, w in strips(line) for q in ((u, w), (v, w))]


class Body:
    """One object as the view needs it: triangles (n, 3, 3), its edge lines (m, 2, 3), a color for each triangle."""
    __slots__ = ("key", "kind", "tri", "seg", "col")

    def __init__(self, key, kind, tri, seg, col):
        self.key, self.kind, self.tri, self.seg, self.col = key, kind, tri, seg, col


def rgb(c):
    return tuple(int(c[j:j + 2], 16) for j in (1, 3, 5))


def own(sol, skip=()):
    """The bodies of BidLine's own model, from bim.solve() with its geometry."""
    out = []
    arr = lambda s, n: np.frombuffer(base64.b64decode(s), "<f4").reshape(-1, n, 3).astype(np.float64)
    for i, r in sol["els"].items():
        if not r.get("parts") or i in skip or r.get("ph") == "demo":       # sections show the building as it will stand
            continue
        tri = [arr(p["m"], 3) for p in r["parts"]]
        col = np.concatenate([np.repeat([[*rgb(p["c"]), n]], len(t), axis=0) for n, (p, t) in enumerate(zip(r["parts"], tri))])
        out.append(Body(i, r["kind"], np.concatenate(tri), arr(r["edges"], 2), col))
    return out


def opened(ref, pos, lin, move=(0, 0, 0), skip=(), hide=(), drop=None):
    """The bodies of an opened building. skip: objects that are editable now; hide: kinds not to show; drop: a pattern of types
    that only clutter a view."""
    out, skip, move = [], set(skip), np.asarray(move, float)
    for n, e in enumerate(ref["els"]):
        if n in skip or not e["tn"] or e["kind"] in hide or e["kind"] == "Room" or e.get("cls") == "IFCSITE" or drop and drop.search(e["type"]):
            continue
        tri = np.asarray(pos[e["t0"]:e["t0"] + e["tn"]], np.float64) + move
        seg = np.asarray(lin[e["l0"]:e["l0"] + e["ln"]], np.float64) + move
        out.append(Body((ref["id"], n), e["kind"], tri, seg, np.repeat([[*rgb(e["c"]), 0]], len(tri), axis=0)))
    return out


# ---------------------------------------------------------------- what the line cuts
def _slice(t):
    """The lines (n, 2, 2) where w = 0 passes through triangles given as (u, z, w), and the triangle each came from."""
    d = np.where(np.abs(t[..., 2]) < 1e-5, 1e-5, t[..., 2])
    up = d > 0
    n = up.sum(axis=1)
    k = np.nonzero((n == 1) | (n == 2))[0]
    if not len(k):
        return np.zeros((0, 2, 2)), k
    q, d, up = t[k], d[k], up[k]
    lone = np.where(n[k] == 1, up.argmax(axis=1), (~up).argmax(axis=1))
    r = np.arange(len(k))
    out = []
    for s in (1, 2):
        j = (lone + s) % 3
        f = (d[r, lone] / (d[r, lone] - d[r, j]))[:, None]
        out.append((q[r, lone] + (q[r, j] - q[r, lone]) * f)[:, :2])
    return np.stack(out, axis=1), k


def rings(seg, near=.004):
    """Closed outlines from the loose lines of a cut, and the lines that do not close. A line that is there twice is where two
    solids of one object touch, and is left out."""
    pts, once = {}, {}

    def key(p):       # one place for points that are the same but for the last digits, also where the grid's cells meet
        x, y = p[0] / near, p[1] / near
        i = (round(x), round(y))
        if i in pts:
            return i
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                q = pts.get((i[0] + dx, i[1] + dy))
                if q and abs(q[0] / near - x) < .1 and abs(q[1] / near - y) < .1:
                    return i[0] + dx, i[1] + dy
        pts[i] = p
        return i

    for a, b in seg.tolist():
        i, j = key(a), key(b)
        if i == j:
            continue
        e = (i, j) if i < j else (j, i)
        once[e] = not once.get(e, False)
    at = {}
    for (i, j), on in once.items():
        if on:
            at.setdefault(i, set()).add(j)
            at.setdefault(j, set()).add(i)
    closed, loose = [], []
    for start in sorted(at, key=lambda i: len(at[i]) % 2 == 0):      # an end of a loose line first
        while at[start]:
            way, here = [start], start
            while at[here]:
                nxt = min(at[here])             # never the order of a set: it is not the same on every computer
                at[here].discard(nxt)
                at[nxt].discard(here)
                if nxt != start and nxt in way:             # two outlines that touch at a corner are two, not one crossed over itself
                    k = way.index(nxt)
                    if len(way) - k > 2:
                        closed.append([pts[i] for i in way[k:] + [nxt]])
                    way = way[:k]
                way.append(nxt)
                here = nxt
                if here == start:
                    break
            p = [pts[i] for i in way]
            (closed if way[0] == way[-1] and len(way) > 3 or len(way) > 3 and math.dist(p[0], p[-1]) < .03 else loose).append(p)
    return [q for q in (_plain(p[:-1] if math.dist(p[0], p[-1]) < 1e-9 else p) for p in closed) if len(q) > 2], loose


def _plain(p):
    """A ring without the points that lie on a straight side."""
    out = []
    for i, q in enumerate(p):
        a, b = p[i - 1], p[(i + 1) % len(p)]
        if abs((q[0] - a[0]) * (b[1] - a[1]) - (q[1] - a[1]) * (b[0] - a[0])) > 1e-4 * max(math.dist(a, b), .05) or (q[0] - a[0]) * (b[0] - q[0]) + (q[1] - a[1]) * (b[1] - q[1]) < 0:
            out.append(q)
    return out


# ---------------------------------------------------------------- what is behind it
class Picture:
    """The nearest thing at every point of the view. parts: strips() with how deep each one sees."""
    def __init__(self, lo, hi, parts, most=1500):
        self.lo = np.asarray(lo, float)
        self.res = max(.04, max(hi[0] - lo[0], hi[1] - lo[1]) / most)
        self.w, self.h = (max(1, int(math.ceil((hi[k] - lo[k]) / self.res))) for k in (0, 1))
        x = self.lo[0] + (np.arange(self.w) + .5) * self.res
        n = np.clip(np.searchsorted([p[1] for p in parts], x, "right"), 0, len(parts) - 1)
        self.near, self.far = np.array([p[2] for p in parts])[n], np.array([p[3] for p in parts])[n]      # by column
        self.z = np.full(self.w * self.h, np.inf)
        self.who = np.full(self.w * self.h, -1, np.int64)

    def add(self, T, ids):
        """Puts triangles in the picture, the large ones first, so that most of what stands behind them never has to be drawn."""
        q = T.copy()
        q[..., :2] = (q[..., :2] - self.lo) / self.res
        lo, hi = np.ceil(q[..., :2].min(axis=1) - .5).astype(int), np.floor(q[..., :2].max(axis=1) - .5).astype(int) + 1     # the points it can cover
        lo, hi = np.maximum(lo, 0), np.minimum(hi, (self.w, self.h))
        a = (q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1])
        k = np.nonzero((np.abs(a) > 1e-6) & (hi > lo).all(axis=1))[0]
        near = q[k, :, 2].min(axis=1)
        k = k[np.argsort(near, kind="stable")]
        q, a, lo, hi, ids = q[k], a[k], lo[k], hi[k], ids[k]
        near, big = q[:, :, 2].min(axis=1), (hi - lo).max(axis=1)
        order = np.nonzero(big > 64)[0]
        for part in np.array_split(order, max(1, len(order) // 400)):
            for i in part[self._open(lo[part], hi[part], near[part])]:
                X, Y = np.meshgrid(np.arange(lo[i, 0], hi[i, 0]), np.arange(lo[i, 1], hi[i, 1]))
                self._put(X.ravel(), Y.ravel(), q[i][None], a[i], ids[i])
        s = 64
        while s:                                # the rest many at a time, by size
            k = np.nonzero((big <= s) & (big > s // 2))[0]
            step = max(1, 2_000_000 // (s * s))
            for i in range(0, len(k), step):
                n = k[i:i + step]
                n = n[self._open(lo[n], hi[n], near[n])]
                if len(n):
                    self._many(q[n], a[n], lo[n], s, ids[n])
            s //= 2

    TILE = 8

    def _open(self, lo, hi, near):
        """Which triangles can still show: not those behind everything that is already drawn where they stand."""
        t = self.TILE
        H, W = -(-self.h // t), -(-self.w // t)
        z = np.full((H * t, W * t), -np.inf)
        z[:self.h, :self.w] = self.z.reshape(self.h, self.w)
        far = z.reshape(H, t, W, t).max(axis=(1, 3))
        a, b = lo // t, (hi - 1) // t
        out = np.ones(len(lo), bool)
        small = ((b - a) <= 1).all(axis=1)
        out[small] = near[small] < np.maximum.reduce([far[y[small], x[small]] for y in (a[:, 1], b[:, 1]) for x in (a[:, 0], b[:, 0])])
        for i in np.nonzero(~small)[0]:
            out[i] = near[i] < far[a[i, 1]:b[i, 1] + 1, a[i, 0]:b[i, 0] + 1].max()
        return out

    def _many(self, q, a, lo, s, ids):
        n = len(q)
        oy, ox = np.divmod(np.arange(s * s), s)
        X, Y = (lo[:, :1] + ox[None]).ravel(), (lo[:, 1:2] + oy[None]).ravel()
        r = np.repeat(np.arange(n), s * s)
        self._put(X, Y, q[r], a[r], ids[r])

    def _put(self, X, Y, q, a, ids):
        x, y = X + .5, Y + .5
        with np.errstate(all="ignore"):
            w1 = ((x - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (y - q[:, 0, 1])) / a
            w2 = ((q[:, 1, 0] - q[:, 0, 0]) * (y - q[:, 0, 1]) - (x - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1])) / a
        d = q[:, 0, 2] + w1 * (q[:, 1, 2] - q[:, 0, 2]) + w2 * (q[:, 2, 2] - q[:, 0, 2])
        c = np.clip(X, 0, self.w - 1)
        k = (w1 >= -1e-6) & (w2 >= -1e-6) & (w1 + w2 <= 1 + 1e-6) & (d > self.near[c]) & (d < self.far[c]) & (X >= 0) & (Y >= 0) & (X < self.w) & (Y < self.h)
        if not k.any():
            return
        at, d = Y[k] * self.w + X[k], d[k]
        ids = ids[k] if np.ndim(ids) else np.full(len(d), ids)
        n = d < self.z[at] - 1e-6
        at, d, ids = at[n], d[n], ids[n]
        o = np.argsort(-d, kind="stable")       # the nearest is written last
        self.z[at[o]] = d[o]
        self.who[at[o]] = ids[o]

    def seen(self, S, own, tol=.12):
        """The visible stretches of lines (n, 2, 3) as (line numbers, start, end), start and end from 0 to 1."""
        L = np.hypot(S[:, 1, 0] - S[:, 0, 0], S[:, 1, 1] - S[:, 0, 1])
        n = np.clip((L / self.res).astype(int), 2, 4000)
        first = np.concatenate([[0], np.cumsum(n)])
        r = np.repeat(np.arange(len(S)), n)
        j = np.arange(first[-1]) - first[r]
        t = (j + .5) / n[r]
        P = S[r, 0] + (S[r, 1] - S[r, 0]) * t[:, None]
        x, y = np.floor((P[:, 0] - self.lo[0]) / self.res).astype(int), np.floor((P[:, 1] - self.lo[1]) / self.res).astype(int)
        vis = np.zeros(len(P), bool)
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            vis |= P[:, 2] <= self.z[np.clip(y + dy, 0, self.h - 1) * self.w + np.clip(x + dx, 0, self.w - 1)] + tol
        a = np.nonzero(vis & ((j == 0) | ~np.concatenate([[False], vis[:-1]])))[0]
        b = np.nonzero(vis & ((j == n[r] - 1) | ~np.concatenate([vis[1:], [False]])))[0]
        keep = (b - a > 0) | (n[r[a]] <= 3)
        a, b = a[keep], b[keep]
        return r[a], j[a] / n[r[a]], (j[b] + 1) / n[r[b]]


def _png(img):
    from PIL import Image
    f = io.BytesIO()
    Image.fromarray(img).save(f, "PNG", compress_level=3)
    return base64.b64encode(f.getvalue()).decode("ascii")


def view(bodies, line, levels=(), grids=(), rooms=(), picture=True):
    """One section or elevation. rooms: [{"name", "sub", "poly", "z": floor elevation, "h": height}].
    {"wide", "box": [u0, z0, u1, z1], "cut": [{"n", "c", "rings"}], "loose": [[n, u, z, u, z]], "lines": [[n, u, z, u, z]],
     "els": [[key, kind]], "levels", "grids", "rooms", "sees": True if anything is cut, "img", "ids", "ibox", "jogs": [u]}; n
    counts in els. An outline's side along one of "jogs" is not an edge of anything, and is not drawn."""
    a, b = line["a"], line["b"]
    W = math.dist(a, b)
    r = np.array([(b[0] - a[0]) / W, (b[1] - a[1]) / W])
    M = np.array([[r[0], r[1], 0], [0, 0, 1], [-r[1], r[0], 0]]).T       # across, up, away from the eye
    o = np.array([a[0], a[1], 0.0])
    parts = [(u, v, w, w + float(line.get("depth") or np.inf)) for u, v, w in strips(line)]
    first, far = min(p[2] for p in parts), max(p[3] for p in parts)
    f = lambda P: (P - o) @ M
    els, cut, loose, tris, cols, owner, segs, sown = [], [], [], [], [], [], [], []
    for q in bodies:
        t = f(q.tri)
        lo, hi = t.min(axis=(0, 1)), t.max(axis=(0, 1))
        if hi[2] <= first + 1e-3 or lo[2] >= far or hi[0] <= 0 or lo[0] >= W:
            continue
        n = len(els)
        els.append([q.key, q.kind])
        for u0, u1, w, _ in parts:
            if not (lo[2] < w - 1e-3 and hi[2] > w + 1e-3 and hi[0] > u0 and lo[0] < u1):
                continue
            part = q.col[:, 3]
            for p in np.unique(part):
                k = part == p
                s, _ = _slice(t[k] - np.array([0, 0, w]))
                if not len(s):
                    continue
                shut, rest = rings(s)
                shut = [c for c in ([list(x) for x in G.clip(G.clip(c, lambda v: v[0] - u0), lambda v: u1 - v[0])] for c in shut) if len(c) > 2 and _size(c) > 1e-5]
                if shut:
                    cut.append({"n": n, "c": "#%02X%02X%02X" % tuple(int(v) for v in q.col[k][0, :3]), "rings": shut})
                for z in rest:
                    loose += [(n, *x) for x in _within(np.array([[u, v] for u, v in zip(z, z[1:])]), u0, u1)]
        k = (t[..., 2].max(axis=1) > first) & (t[..., 2].min(axis=1) < far)
        tris.append(t[k])
        cols.append(q.col[k, :3])
        owner.append(np.full(k.sum(), n))
        if len(q.seg):
            s = f(q.seg)
            segs.append(s)
            sown.append(np.full(len(s), n))
    out = {"wide": round(W, 3), "els": els, "cut": cut, "loose": [[n, *(round(float(v), 3) for v in x)] for n, *x in loose], "lines": [], "sees": bool(cut)}
    T = np.concatenate(tris) if tris else np.zeros((0, 3, 3))
    zs = [v[1] for c in cut for p in c["rings"] for v in p]
    if len(T):
        on = T[(T[..., 0].max(axis=1) > 0) & (T[..., 0].min(axis=1) < W)]
        zs += [on[..., 1].min(), on[..., 1].max()] if len(on) else []
    z0, z1 = (min(zs), max(zs)) if zs else (0.0, 10.0)
    if len(parts) > 1:
        out["jogs"] = [round(p[0], 3) for p in parts[1:]]
    out["box"] = [0, round(float(z0), 3), round(W, 3), round(float(z1), 3)]
    if len(T):
        C, O = np.concatenate(cols), np.concatenate(owner)
        pic = Picture((0, z0 - .05), (W, z1 + .05), parts)
        pic.add(T, np.arange(len(T)))
        if segs:
            S, N = np.concatenate(segs), np.concatenate(sown)
            S, N = (np.concatenate(x) for x in zip(*(_trim(S, N, *p) for p in parts)))
            if len(S):
                i, p, q = pic.seen(S, N)
                A, B = S[i, 0, :2] + (S[i, 1, :2] - S[i, 0, :2]) * p[:, None], S[i, 0, :2] + (S[i, 1, :2] - S[i, 0, :2]) * q[:, None]
                L = np.hypot(*(B - A).T)
                k = np.nonzero(L > .02)[0]
                if len(k) > MAX_LINES:
                    k = np.sort(k[np.argsort(-L[k])[:MAX_LINES]])
                k = k[np.argsort(S[i[k], :, 2].mean(axis=1), kind="stable")]      # where lines fall on one another, the nearest is kept
                out["lines"] = _joined(N[i[k]], A[k], B[k])
        if picture:
            who = pic.who.reshape(pic.h, pic.w)[::-1]
            hit = who >= 0
            nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)[:, None]
            nrm *= np.where(nrm[:, 2] > 0, -1, 1)[:, None]                  # toward the eye
            light = np.clip(.60 + .40 * (nrm @ np.array([-.35, .55, -.76])), .35, 1)
            img = np.zeros((*who.shape, 4), np.uint8)
            img[hit, :3] = (C[who[hit]] * light[who[hit]][:, None]).astype(np.uint8)
            img[hit, 3] = 255
            ids = np.zeros((*who.shape, 3), np.uint8)
            n = O[who[hit]] + 1
            ids[hit] = np.stack([n & 255, n >> 8 & 255, n >> 16 & 255], -1)
            out |= {"img": _png(img), "ids": _png(ids), "ibox": [0, float(pic.lo[1]), pic.w * pic.res, float(pic.lo[1]) + pic.h * pic.res]}
    for c in cut:
        c["rings"] = [[[round(float(x), 3) for x in p] for p in q] for q in c["rings"]]
    out["levels"] = [{"id": l.get("id"), "name": l["name"], "z": round(l["elev"], 3)} for l in levels if z0 - 6 < l["elev"] < z1 + 12]
    out["grids"] = []
    for g in grids:
        p, q = f(np.array([[*g["a"], 0.0], [*g["b"], 0.0]]))
        for n, (u0, u1, w, _) in enumerate(parts):
            if (p[2] > w) == (q[2] > w):
                continue
            u = p[0] + (q[0] - p[0]) * (p[2] - w) / (p[2] - q[2])           # a grid line the section crosses
            if u0 - (n == 0) <= u <= u1 + (n == len(parts) - 1):
                out["grids"].append({"id": g.get("id"), "name": g["name"], "u": round(float(u), 3)})
                break
    out["rooms"] = [x for x in (_room(q, f, parts) for q in rooms) if x]
    return out


def _size(p):
    return abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))) / 2


def _within(s, lo, hi):
    """Flat lines (n, 2, 2) cut off at the sides of the view, as (u, z, u, z)."""
    out = []
    for p, q in s:
        d = q - p
        t0, t1 = 0.0, 1.0
        if abs(d[0]) < 1e-9:
            if not lo <= p[0] <= hi:
                continue
        else:
            u, v = sorted(((lo - p[0]) / d[0], (hi - p[0]) / d[0]))
            t0, t1 = max(t0, u), min(t1, v)
        if t1 > t0:
            out.append((*(p + d * t0), *(p + d * t1)))
    return out


def _trim(S, N, u0, u1, near, far):
    """Lines cut off at the section, at the sides and at the depth of the view."""
    t0, t1 = np.zeros(len(S)), np.ones(len(S))
    for k, lo, hi in ((0, u0, u1), (2, near, far)):
        p, d = S[:, 0, k], S[:, 1, k] - S[:, 0, k]
        flat = np.abs(d) < 1e-9
        with np.errstate(all="ignore"):
            u, v = (lo - p) / d, (hi - p) / d
        a, b = np.where(flat, np.where((p >= lo - 1e-6) & (p <= hi), 0, 2), np.minimum(u, v)), np.where(flat, 1, np.maximum(u, v))
        t0, t1 = np.maximum(t0, a), np.minimum(t1, b)
    k = t1 - t0 > 1e-6
    S, t0, t1 = S[k], t0[k][:, None], t1[k][:, None]
    return np.stack([S[:, 0] + (S[:, 1] - S[:, 0]) * t0, S[:, 0] + (S[:, 1] - S[:, 0]) * t1], axis=1), N[k]


def _joined(N, A, B):
    """Lines as rows, each once: edges that lie on one another in the view, such as the near and the far one of a slab, are one."""
    out, had = [], set()
    for n, (u, z), (v, w) in zip(N.tolist(), np.round(A, 3).tolist(), np.round(B, 3).tolist()):
        if (u, z) > (v, w):
            u, z, v, w = v, w, u, z
        k = (round(u, 2), round(z, 2), round(v, 2), round(w, 2))
        if k not in had:
            had.add(k)
            out.append([n, u, z, v, w])
    return out


def _room(q, f, parts):
    """Where a room is in the view: the middle of the longest stretch of it that is cut."""
    P = f(np.array([[*p, 0.0] for p in q["poly"]]))
    best = (0, 0, 0)
    for u0, u1, w, _ in parts:
        at = sorted(float(a[0] + (b[0] - a[0]) * (a[2] - w) / (a[2] - b[2])) for a, b in zip(P, np.roll(P, -1, axis=0)) if (a[2] > w) != (b[2] > w))
        best = max([best] + [(min(v, u1) - max(u, u0), max(u, u0), min(v, u1)) for u, v in zip(at[::2], at[1::2])])
    if best[0] < 2:
        return None
    return {"name": q["name"], "sub": q.get("sub") or "", "u": round((best[1] + best[2]) / 2, 3), "w": round(best[0], 2), "z": round(q["z"] + min(q.get("h") or 8, 9) * .5, 3)}


def name_next(cuts):
    """A, B, ... Z, AA, the first that is not taken."""
    had = {c["name"] for c in cuts}
    n = 0
    while True:
        t, k = "", n
        while k >= 0:
            t, k = chr(65 + k % 26) + t, k // 26 - 1
        if t not in had:
            return t
        n += 1


def title(c, v):
    return c.get("title") or f"{'Section' if v['sees'] else 'Elevation'} {c['name']}"
