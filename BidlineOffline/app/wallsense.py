"""Tell walls from the other double lines on a floor plan.

Any two parallel lines a wall thickness apart are a possible wall: so are stair treads, casework, dimension lines and floor
patterns. Every candidate gets measurements of itself and of the lines round it (how the ends are closed, what crosses it,
what repeats beside it, what it meets), and boosted trees learned from labeled plans say how likely it is a wall. A second
set of trees looks again with the first answers of the neighbors in view. The best candidates are kept, each strip of the
sheet once, so a wall drawn with extra lines is one wall.

data/wallsense/walls.npz is learned from FloorPlanCAD, whose labels are for noncommercial use. Delete it and walls are read
by the plain rule in geometry.detect_walls."""
import os
import re

import numpy as np

try:
    import cadlayers
    import geometry
    import symbolsense
except ImportError:
    from app import cadlayers, geometry, symbolsense

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "wallsense", "walls.npz")
THIN, THICK = 3.4, 27.0     # inches, face to face
SHORT = 0.75                # feet, shortest stretch looked at
MAX_FACES, MAX_PAIRS = 9000, 20000
_kept = {}


SPELLED = re.compile(r"[A-Z]{2,}[.,:]?$|[A-Z]?[a-z]{2,}[.,:]?$|[A-Z]+/[A-Z]+$|[\d'\"/.-]{3,}$")
SCANS = MODEL.replace("walls.npz", "scans.npz")        # the same reader, taught on drawings that were printed and scanned


def load(path=MODEL):
    if path not in _kept:
        if not os.path.exists(path):
            return None
        with np.load(path) as z:
            _kept[path] = {k: z[k] for k in z.files}
    return _kept[path]


# ---------------- candidates ----------------
def directions(segs):
    """[(unit vector, rows)]: the lines sorted by direction, square to the sheet first."""
    d = segs[:, 2:4] - segs[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    deg = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    out = []
    h, v = np.abs(d[:, 1]) <= 0.02 * L, np.abs(d[:, 0]) <= 0.02 * L
    for m, u in ((h, (1.0, 0.0)), (v, (0.0, 1.0))):
        if m.any():
            out.append((np.array(u), np.nonzero(m)[0]))
    rest = np.nonzero(~h & ~v)[0]
    rest = rest[np.argsort(deg[rest])]
    start = 0
    for i in range(1, len(rest) + 1):
        if i == len(rest) or deg[rest[i]] - deg[rest[i - 1]] > 0.35 or deg[rest[i]] - deg[rest[start]] > 1.5:
            g = rest[start:i]
            if len(g) > 1:
                t = np.radians(np.average(deg[g], weights=L[g]))
                out.append((np.array([np.cos(t), np.sin(t)]), g))
            start = i
    return out


def faces(segs, u, ppf):
    """Lines of one direction as (offset, from, to), with the pieces of one straight line joined."""
    n = np.array([-u[1], u[0]])
    c = (segs[:, :2] @ n + segs[:, 2:4] @ n) / 2
    a, b = segs[:, :2] @ u, segs[:, 2:4] @ u
    a, b = np.minimum(a, b), np.maximum(a, b)
    o = np.argsort(c)
    c, a, b, tol, gap = c[o], a[o], b[o], 0.03 * ppf, 0.05 * ppf
    out, i = [], 0
    while i < len(c):
        j = i + 1
        while j < len(c) and c[j] - c[i] <= tol:
            j += 1
        k = i + np.argsort(a[i:j])
        lo, hi, cs, w = a[k[0]], b[k[0]], c[k[0]] * (b[k[0]] - a[k[0]]), b[k[0]] - a[k[0]]
        for q in k[1:]:
            if a[q] <= hi + gap:
                hi = max(hi, b[q])
                cs += c[q] * (b[q] - a[q])
                w += b[q] - a[q]
            else:
                out.append((cs / max(w, 1e-9), lo, hi))
                lo, hi, cs, w = a[q], b[q], c[q] * (b[q] - a[q]), b[q] - a[q]
        out.append((cs / max(w, 1e-9), lo, hi))
        i = j
    out = np.array(out)
    return out[np.argsort(out[:, 0])]


def candidates(segs, ppf):
    """[(u, faces, pairs)]; a pair is (face i, face j, from, to)."""
    out, total = [], 0
    for u, g in directions(segs):
        F = faces(segs[g], u, ppf)
        F = F[F[:, 2] - F[:, 1] >= 0.4 * ppf]
        if len(F) < 2 or len(F) > MAX_FACES:
            continue
        P = []
        lo, hi = np.searchsorted(F[:, 0], F[:, 0] + THIN / 12 * ppf), np.searchsorted(F[:, 0], F[:, 0] + THICK / 12 * ppf, "right")
        for i in range(len(F)):
            j = np.arange(lo[i], hi[i])
            if not len(j):
                continue
            a, b = np.maximum(F[i, 1], F[j, 1]), np.minimum(F[i, 2], F[j, 2])
            ok = b - a >= SHORT * ppf
            P += [(i, q, x, y) for q, x, y in zip(j[ok], a[ok], b[ok])]
        if P:
            P = np.array(P, float)
            if len(P) > MAX_PAIRS:
                P = P[np.argsort(P[:, 2] - P[:, 3])[:MAX_PAIRS]]
            out.append((u, F, P[np.argsort(F[P[:, 0].astype(int), 0])]))
            total += len(P)
    return out


NAMES = ["len", "thick", "over_min", "over_max", "inner", "out_near", "out_far", "beside", "same_ends", "even", "cross", "inside", "slant",
         "caps", "end_a", "end_b", "stub", "tee", "alike", "faces_ft", "square"]


def features(segs, cand, ppf):
    """One row per candidate, all groups end to end."""
    rows, ft = [], ppf
    lens = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    big = segs[lens >= 0.15 * ft]
    allT = np.concatenate([F[P[:, 1].astype(int), 0] - F[P[:, 0].astype(int), 0] for _, F, P in cand]) / ft * 12
    allL = np.concatenate([P[:, 3] - P[:, 2] for _, _, P in cand]) / ft
    order = np.argsort(allT)
    cum = np.r_[0, np.cumsum(np.minimum(allL, 20)[order])]
    alike = (cum[np.searchsorted(allT[order], allT + 0.3, "right")] - cum[np.searchsorted(allT[order], allT - 0.3)])
    at = 0
    for u, F, P in cand:
        n = np.array([-u[1], u[0]])
        i, j = P[:, 0].astype(int), P[:, 1].astype(int)
        c0, c1, a, b = F[i, 0], F[j, 0], P[:, 2], P[:, 3]
        L, T = b - a, c1 - c0
        o0, o1 = L / (F[i, 2] - F[i, 1]), L / (F[j, 2] - F[j, 1])
        X = np.zeros((len(P), len(NAMES)))
        X[:, 0], X[:, 1], X[:, 2], X[:, 3] = L / ft, T / ft * 12, np.minimum(o0, o1), np.maximum(o0, o1)
        sa, sb = big[:, :2] @ u, big[:, 2:4] @ u
        ca, cb = big[:, :2] @ n, big[:, 2:4] @ n
        par = np.abs(cb - ca) < 0.05 * np.hypot(sb - sa, cb - ca)
        s0, s1, k0, k1 = [v[~par] for v in (sa, sb, ca, cb)]
        flip = k0 > k1
        s0[flip], s1[flip], k0[flip], k1[flip] = s1[flip], s0[flip], k1[flip], k0[flip]     # k0 <= k1
        so = np.argsort(k0)
        s0, s1, k0, k1 = s0[so], s1[so], k0[so], k1[so]
        e = 0.08 * ft
        for q in range(0, len(P), 48):
            r = slice(q, min(q + 48, len(P)))
            A, B, C0, C1, l, t = [v[r][:, None] for v in (a, b, c0, c1, L, T)]
            # parallel lines beside and between
            f0, f1 = np.searchsorted(F[:, 0], C0.min() - 4 * ft), np.searchsorted(F[:, 0], C1.max() + 4 * ft, "right")
            G = F[f0:f1]
            ov = (np.minimum(B, G[:, 2]) - np.maximum(A, G[:, 1])) / l
            near = ov >= 0.5
            up, dn = G[:, 0] - C1, C0 - G[:, 0]
            X[r, 4] = np.minimum((near & (up < -0.02 * ft) & (dn < -0.02 * ft)).sum(1), 6)
            gu = np.where(near & (up > 0.02 * ft), up, 4 * ft).min(1) / ft
            gd = np.where(near & (dn > 0.02 * ft), dn, 4 * ft).min(1) / ft
            X[r, 5], X[r, 6] = np.minimum(gu, gd), np.maximum(gu, gd)
            side = near & ((up > 0.02 * ft) & (up < 4 * ft) | (dn > 0.02 * ft) & (dn < 4 * ft))
            X[r, 7] = np.minimum(side.sum(1), 15)
            X[r, 8] = np.minimum((side & (np.abs(G[:, 1] - F[i[r], 1][:, None]) < 0.25 * ft) & (np.abs(G[:, 2] - F[i[r], 2][:, None]) < 0.25 * ft)).sum(1), 15)
            X[r, 9] = np.minimum(np.abs(np.c_[gu, gd] * ft / t - 1), 2).min(1)
            # lines of other directions
            z = np.searchsorted(k0, C1.max() + 0.5 * ft, "right")
            m = np.nonzero(k1[:z] >= C0.min() - 0.5 * ft)[0]
            S0, S1, K0, K1 = s0[m], s1[m], k0[m], k1[m]
            dk = np.maximum(K1 - K0, 1e-9)
            at0 = S0 + (S1 - S0) * np.clip((C0 - K0) / dk, 0, 1)
            at1 = S0 + (S1 - S0) * np.clip((C1 - K0) / dk, 0, 1)
            mid = (at0 + at1) / 2
            hit = (K1 >= C0 - e) & (K0 <= C1 + e)
            within = hit & (mid > A + 2 * e) & (mid < B - 2 * e)
            through = within & (K0 < C0 - 2 * e) & (K1 > C1 + 2 * e)
            only = within & (K0 >= C0 - e) & (K1 <= C1 + e)
            X[r, 10] = np.minimum(through.sum(1) / (l[:, 0] / ft), 6)
            X[r, 11] = np.minimum(only.sum(1) / (l[:, 0] / ft), 12)
            X[r, 12] = np.minimum((within & (np.abs(S1 - S0) > 0.3 * dk)).sum(1) / (l[:, 0] / ft), 12)
            cap = (K0 <= C0 + e) & (K1 >= C1 - e)
            ca_, cb_ = (cap & (np.abs(mid - A) < 1.5 * e)).any(1), (cap & (np.abs(mid - B) < 1.5 * e)).any(1)
            X[r, 13] = ca_ * 1.0 + cb_
            tidy = cap & (K0 >= C0 - e) & (K1 <= C1 + e)
            X[r, 16] = (tidy & (np.abs(mid - A) < 1.5 * e)).any(1) * 1.0 + (tidy & (np.abs(mid - B) < 1.5 * e)).any(1)
            touch = np.minimum((hit & (np.abs(mid - A) < 1.5 * e)).sum(1), 4), np.minimum((hit & (np.abs(mid - B) < 1.5 * e)).sum(1), 4)
            X[r, 14], X[r, 15] = np.minimum(*touch), np.maximum(*touch)
            tee = within & ((np.abs(K1 - C0) < e) & (K0 < C0 - 0.5 * ft) | (np.abs(K0 - C1) < e) & (K1 > C1 + 0.5 * ft))
            X[r, 17] = np.minimum(tee.sum(1) / (l[:, 0] / ft), 4)
        k = slice(at, at + len(P))
        X[:, 18] = alike[k] / max(alike.max(), 1e-9)
        X[:, 19] = np.minimum(np.maximum(F[i, 2] - F[i, 1], F[j, 2] - F[j, 1]) / ft, 80)
        X[:, 20] = min(abs(u[0]), abs(u[1])) < 1e-6
        rows.append(X)
        at += len(P)
    return np.concatenate(rows).astype(np.float32)


def ends(cand):
    """Centerlines on the sheet, (x0, y0, x1, y1, thickness, group), all groups end to end."""
    out = []
    for g, (u, F, P) in enumerate(cand):
        n = np.array([-u[1], u[0]])
        c0, c1 = F[P[:, 0].astype(int), 0], F[P[:, 1].astype(int), 0]
        m = (c0 + c1)[:, None] / 2 * n
        out.append(np.c_[m + P[:, 2:3] * u, m + P[:, 3:4] * u, c1 - c0, np.full(len(P), g)])
    return np.concatenate(out)


def context(X, p, E, ppf):
    """The measurements again, with what the first look says of the candidates it meets, runs on from and lies over."""
    N, more = len(E), []
    d = E[:, 2:4] - E[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    u = d / L[:, None]
    strong = np.nonzero(p > 0.15)[0]
    if len(strong) > 6000:
        strong = strong[np.argsort(-p[strong])[:6000]]
    S, su, sL, sp = E[strong], u[strong], L[strong], p[strong]
    w = np.minimum(L / ppf, 20) * p
    o = np.argsort(E[:, 4])
    cum = np.r_[0, np.cumsum(w[o])]
    tk, e = E[:, 4][o], 0.3 / 12 * ppf
    like = (cum[np.searchsorted(tk, E[:, 4] + e, "right")] - cum[np.searchsorted(tk, E[:, 4] - e)])
    like = like / max(like.max(), 1e-9)
    Z = np.zeros((N, 9))
    for q in range(0, N, 256):
        r = slice(q, min(q + 256, N))
        if len(strong):
            cosn = np.abs(u[r] @ su.T)
            for k, (P, col) in enumerate(((E[r, :2], 0), (E[r, 2:4], 1))):
                v = P[:, None] - S[None, :, :2]
                t = (v * su).sum(2)
                off = np.abs(v[..., 0] * su[:, 1] - v[..., 1] * su[:, 0])
                reach = S[:, 4] / 2 + 0.6 * ppf
                meet = (cosn < 0.95) & (t > -reach) & (t < sL + reach) & (off < reach)
                Z[r, col] = np.where(meet, sp, 0).max(1)
            v = S[None, :, :2] - E[r, None, :2]
            t0 = (v * u[r][:, None]).sum(2)
            off = np.abs(v[..., 0] * u[r][:, 1:2] - v[..., 1] * u[r][:, :1])
            t1 = t0 + np.where((u[r] @ su.T) >= 0, 1, -1) * sL
            lo, hi = np.minimum(t0, t1), np.maximum(t0, t1)
            l = L[r][:, None]
            same = cosn > 0.999
            gap = np.maximum(lo - l, -hi)
            me = np.arange(q, min(q + 256, N))[:, None] == strong
            line = same & ~me & (off < 0.15 * ppf) & (gap > -0.2 * ppf) & (gap < 8 * ppf)
            Z[r, 2] = np.where(line, sp, 0).max(1)
            over = same & ~me & (off < (S[:, 4] + E[r, 4:5]) / 2 - 0.05 * ppf) & (np.minimum(hi, l) - np.maximum(lo, 0) > 0.4 * np.minimum(l, sL))
            Z[r, 3] = np.where(over, sp, 0).max(1)
            Z[r, 4] = np.where(over & (S[:, 4] < E[r, 4:5]), sp, 0).max(1)
            tee = (cosn < 0.95)
            for a, b in ((0, 1), (2, 3)):
                vx, vy = S[:, a] - E[r, 0:1], S[:, b] - E[r, 1:2]
                t = vx * u[r][:, :1] + vy * u[r][:, 1:2]
                f = np.abs(vx * u[r][:, 1:2] - vy * u[r][:, :1])
                hit = tee & (t > 0) & (t < l) & (f < E[r, 4:5] / 2 + 0.6 * ppf)
                Z[r, 5] += np.minimum(np.where(hit, sp, 0).sum(1), 6)
            nb = same & ~me & (off > (S[:, 4] + E[r, 4:5]) / 2 - 0.05 * ppf) & (off < 3 * ppf) & (np.minimum(hi, l) - np.maximum(lo, 0) > 0.4 * np.minimum(l, sL))
            Z[r, 6] = np.minimum(np.where(nb, sp, 0).sum(1), 6)
    Z[:, 7], Z[:, 8] = like, p
    return np.c_[X, Z].astype(np.float32)


def _yes(X, m, part):
    return symbolsense.predict(X, {k.split("/")[1]: v for k, v in m.items() if k.startswith(part + "/")})[:, 1]


def pick(E, p, X, least, ppf):
    """The likeliest candidates, each strip of the sheet used once: [(row, from, to)] along the candidate's centerline."""
    d = E[:, 2:4] - E[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    u = d / L[:, None]
    # a block about as long as it is thick is a column, a jamb or the space across a door
    k = np.nonzero((p >= least) & ((E[:, 4] <= ppf) | (L >= 1.5 * E[:, 4])))[0]
    k = k[np.argsort(-(p[k] + 0.02 * np.minimum(L[k] / ppf, 10)))]
    got, out = [], []
    for i in k:
        left = [(0.0, L[i])]
        if got:
            G = np.array(got)
            same = (np.abs(G[:, 2] * u[i, 0] + G[:, 3] * u[i, 1]) > 0.999)
            v = G[:, :2] - E[i, :2]
            off = np.abs(v[:, 0] * u[i, 1] - v[:, 1] * u[i, 0])
            for t in np.nonzero(same & (off < (G[:, 5] + E[i, 4]) / 2 - 0.04 * ppf))[0]:
                a = v[t] @ u[i]
                b = a + G[t, 4] * (1 if G[t, 2:4] @ u[i] >= 0 else -1)
                a, b = min(a, b), max(a, b)
                left = [r for x, y in left for r in ((x, min(y, a)), (max(x, b), y)) if r[1] - r[0] >= 0.5 * ppf]
        for a, b in left:
            got.append((*(E[i, :2] + u[i] * a), *u[i], b - a, E[i, 4]))
            out.append((i, a, b))
    return out


def join(got, E, ppf, gap=0.25, step=0.17):
    """Runs of one wall end to end, and the layers of one wall side by side, as single walls: rows of
    (x0, y0, x1, y1, thickness)."""
    by = {}
    for i, a, b in got:
        by.setdefault(int(E[i, 5]), []).append((i, a, b))
    out = []
    for rows in by.values():
        i0 = rows[0][0]
        u = (E[i0, 2:4] - E[i0, :2]) / np.hypot(*(E[i0, 2:4] - E[i0, :2]))
        n = np.array([-u[1], u[0]])
        W = sorted([float(E[i, :2] @ n), float(E[i, :2] @ u) + a, float(E[i, :2] @ u) + b, float(E[i, 4])] for i, a, b in rows)
        done = False
        while not done:         # layers: they share a face, run side by side and together are still one wall
            done = True
            for x in range(len(W)):
                for y in range(x + 1, len(W)):
                    p, q = W[x], W[y]
                    if q[0] - p[0] > 2.3 * ppf:
                        break
                    if abs(q[0] - p[0] - (p[3] + q[3]) / 2) > 0.06 * ppf or p[3] + q[3] > 16 / 12 * ppf:
                        continue
                    both = min(p[2], q[2]) - max(p[1], q[1])
                    if both < 0.6 * min(p[2] - p[1], q[2] - q[1]):
                        continue
                    lo, hi = (p, q) if p[2] - p[1] >= q[2] - q[1] else (q, p)
                    face = (min(p[0] - p[3] / 2, q[0] - q[3] / 2), max(p[0] + p[3] / 2, q[0] + q[3] / 2))
                    new = [[sum(face) / 2, max(p[1], q[1]), min(p[2], q[2]), face[1] - face[0]]]
                    for w in (p, q):
                        new += [[w[0], a, b, w[3]] for a, b in ((w[1], new[0][1]), (new[0][2], w[2])) if b - a >= 0.5 * ppf]
                    W = sorted([w for z, w in enumerate(W) if z not in (x, y)] + new)
                    done = False
                    break
                if not done:
                    break
        used = [False] * len(W)
        for x in sorted(range(len(W)), key=lambda z: W[z][1]):
            if used[x]:
                continue
            used[x] = True
            c, a, b, t = W[x]
            parts = [(b - a, c, t)]
            for y in sorted(range(len(W)), key=lambda z: W[z][1]):
                if not used[y] and abs(W[y][0] - c) <= step * ppf and W[y][1] >= a and W[y][1] <= b + gap * ppf and abs(W[y][3] - t) < 0.17 * ppf:
                    used[y] = True
                    b = max(b, W[y][2])
                    parts.append((W[y][2] - W[y][1], W[y][0], W[y][3]))
            w = sum(q[0] for q in parts)
            c, t = sum(q[0] * q[1] for q in parts) / w, sum(q[0] * q[2] for q in parts) / w
            out.append((*(n * c + u * a), *(n * c + u * b), t))
    return np.array(out).reshape(-1, 5)


def filled(E, fills):
    """Share of each candidate that a long thin filled shape covers: walls are often shaded, casework and stairs are not."""
    out = np.zeros(len(E))
    if not len(fills):
        return out
    d = E[:, 2:4] - E[:, :2]
    for q in range(0, len(E), 512):
        r = slice(q, q + 512)
        hit = 0
        for t in (0.1, 0.3, 0.5, 0.7, 0.9):
            m = E[r, :2] + d[r] * t
            hit = hit + ((m[:, None] > fills[:, :2]) & (m[:, None] < fills[:, 2:])).all(2).any(1)
        out[r] = hit / 5
    return out


def fill_boxes(drawings, ppf):
    """Shaded shapes as thin as a wall, as boxes."""
    out = []
    for d in drawings:
        f = d.get("fill")
        if not f or min(f) > 0.97:
            continue
        r = d["rect"]
        if 3 / 12 * ppf <= min(r.width, r.height) <= 20 / 12 * ppf and max(r.width, r.height) >= 1.5 * ppf:
            out.append((r.x0, r.y0, r.x1, r.y1))
    return np.array(out, float).reshape(-1, 4)




def look(X, E, ppf, m, shade, one, two):
    """How likely each candidate is a wall, by one trained pair of models."""
    p = _yes(X, m, one)
    # a long pair with nothing beside it, in it or across it can hardly be anything else on a clean drawing
    col = lambda k: X[:, NAMES.index(k)]
    clear = (col("len") >= 6) & (col("over_min") > 0.85) & (col("beside") + col("inner") + col("inside") + col("cross") < 0.3) & (col("thick") <= 12.5)
    p = np.where(shade & (p > 0.05), np.maximum(p, 0.8), p)
    p = np.where(clear, np.maximum(p, 0.5), p)
    q = _yes(context(X, p, E, ppf), m, two)
    p = np.where(shade & (q > 0.05), np.maximum(q, 0.6), q)
    return np.where(clear & (p > (0.02 if len(X) > 150 else 0)), np.maximum(p, 0.4), p)


def between(E, p, shade, ppf):
    """Wide candidates with a thinner wall along each long side: the space between two walls, a closet or a shaft. Where
    the walls are drawn solid, one solid wall along one side is enough: the strip beside it is shelving or a counter."""
    out = np.zeros(len(E), bool)
    d = E[:, 2:4] - E[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    u = d / L[:, None]
    thin = np.nonzero((p >= 0.25) & (E[:, 4] < ppf))[0]
    for i in np.nonzero((p >= 0.2) & (E[:, 4] > ppf))[0]:
        v = E[thin, :2] - E[i, :2]
        t0, t1 = v @ u[i], (E[thin, 2:4] - E[i, :2]) @ u[i]
        off = v[:, 0] * u[i, 1] - v[:, 1] * u[i, 0]
        end = E[thin, 2:4] - E[i, :2]
        off2 = end[:, 0] * u[i, 1] - end[:, 1] * u[i, 0]
        side = (np.abs(off - off2) < 0.1 * ppf) & (np.minimum(np.maximum(t0, t1), L[i]) - np.maximum(np.minimum(t0, t1), 0) > 0.6 * L[i])
        gap = np.abs(np.abs(off) - (E[i, 4] + E[thin, 4]) / 2) < 0.15 * ppf
        one, two = (side & gap & (off > 0)).any(), (side & gap & (off < 0)).any()
        out[i] = (one and two) or (not shade[i] and (side & gap & shade[thin]).any())
    return out


def read(segs, ppf, m=None, least=None, fills=()):
    """Wall centerlines (x0, y0, x1, y1, thickness) in sheet points, or None when there is no model."""
    m = m or load()
    if not m:
        return None
    segs = np.array([s[:4] for s in segs], float).reshape(-1, 4)
    cand = candidates(segs, ppf) if len(segs) else []
    if not cand:
        return np.zeros((0, 5))
    X, E = features(segs, cand, ppf), ends(cand)
    shade = (filled(E, fills) >= 0.8) & (X[:, NAMES.index("over_min")] > 0.5)
    p = look(X, E, ppf, m, shade, "first", "second")
    # walls up to 16 in. are judged by both trained pairs of models, the wider ones by the pair that has seen thick walls
    slim = X[:, NAMES.index("thick")] <= 16
    if "thin1/base" in m and slim.any():
        q = look(X[slim], E[slim], ppf, m, shade[slim], "thin1", "thin2")
        p[slim] = (p[slim] + q) / 2
    p = np.where(between(E, p, shade, ppf), 0, p)
    return join(pick(E, p, X, float(m["least"]) if least is None else least, ppf), E, ppf)


def by_pen(segs, ppf, m, have):
    """Walls to add from the heavy lines alone. Many sets draw walls with a heavier pen than everything else; on a sheet
    crowded with hatching and thin lines they show up better by themselves. segs: x0, y0, x1, y1, pen width."""
    none = np.zeros((0, 5))
    pen = np.round(segs[:, 4], 2)
    L = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1]) / ppf
    if not len(segs) or pen.max() <= 0:
        return none
    order = np.argsort(pen)
    usual = pen[order][np.searchsorted(np.cumsum(L[order]), L.sum() / 2)]
    best = none
    tried = 0
    for w in sorted(set(pen[(pen >= 1.4 * usual) & (pen > 0)].tolist()), reverse=True):
        k = pen >= w - 0.01
        if L[k].sum() < 60:
            continue
        got = read(segs[k, :4], ppf, m)
        got = got[got[:, 4] <= 1.25 * ppf]           # by themselves two walls with a closet between them look like one thick wall
        if len(got) and np.hypot(got[:, 2] - got[:, 0], got[:, 3] - got[:, 1]).sum() > np.hypot(best[:, 2] - best[:, 0], best[:, 3] - best[:, 1]).sum():
            best = got
        tried += 1
        if tried == 3:
            break
    return _missing(best, have, ppf)


def _is_gray(d):
    c = d.get("color")
    return d.get("type") != "f" and c and max(c) - min(c) < 0.05 and 0.3 < c[0] < 0.85


def by_gray(drawings, rect, ppf, m, have, edge, exclude=()):
    """Walls to add from the gray lines alone: what stands already is often drawn in a thin gray pen beside heavy black new
    work, and next to that it goes unseen."""
    none = np.zeros((0, 5))
    gray = [d for d in drawings if _is_gray(d)]
    if len(gray) < 12 or len(gray) > 0.97 * len(drawings):
        return none
    segs = np.array(geometry._segments(gray, rect, ppf, exclude), float).reshape(-1, 5)
    segs = segs[(segs[:, 0] + segs[:, 2]) / 2 < edge]
    if not len(segs) or np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1]).sum() < 60 * ppf:
        return none
    got = read(segs[:, :4], ppf, m)
    got = got[(got[:, 4] <= 1.25 * ppf) & (got[:, 4] >= 0.28 * ppf)]
    return _missing(got, have, ppf)


def gray_pen(walls, drawings, rect, ppf):
    """Marks the walls whose faces are drawn in gray ("gray": True)."""
    gray = [d for d in drawings if _is_gray(d)]
    if len(gray) < 12 or not walls:
        return
    dark = [d for d in drawings if d.get("type") != "f" and d.get("color") and max(d["color"]) < 0.3]
    G, K = (np.array(geometry._segments(q, rect, ppf, ()), float).reshape(-1, 5) for q in (gray, dark))
    for w in walls:
        a, b = (np.array(w["p"][0], float), np.array(w["p"][1], float)) if w["o"] == "x" else (np.array([w["a"], w["c"]]), np.array([w["b"], w["c"]])) if w["o"] == "h" else (np.array([w["c"], w["a"]]), np.array([w["c"], w["b"]]))
        L = max(np.hypot(*(b - a)), 1e-6)
        u = (b - a) / L
        half = w["thick_in"] / 24 * ppf
        ft = []
        for S in (G, K):
            if not len(S):
                ft.append(0)
                continue
            p, q = S[:, :2] - a, S[:, 2:4] - a
            o, o2 = np.abs(p[:, 0] * u[1] - p[:, 1] * u[0]), np.abs(q[:, 0] * u[1] - q[:, 1] * u[0])
            t, t2 = p @ u, q @ u
            on = (np.abs(o - half) < 0.12 * ppf) & (np.abs(o2 - half) < 0.12 * ppf)
            ft.append((np.minimum(np.maximum(t, t2), L) - np.maximum(np.minimum(t, t2), 0)).clip(0)[on].sum())
        if ft[0] > 0.5 * L and ft[0] > 2 * ft[1]:
            w["gray"] = True


def _missing(more, have, ppf):
    """The parts of the walls in more that no wall in have covers."""
    out = []
    for x0, y0, x1, y1, t in np.asarray(more, float).reshape(-1, 5).tolist():
        d = np.array([x1 - x0, y1 - y0])
        n = np.hypot(*d)
        u, left = d / n, [(0.0, n)]
        for a0, b0, a1, b1, q in have:
            v, e = np.array([a0 - x0, b0 - y0]), np.array([a1 - a0, b1 - b0])
            if abs(u @ e) < 0.99 * np.hypot(*e) or abs(v[0] * u[1] - v[1] * u[0]) > (t + q) / 2 - 0.04 * ppf:
                continue
            a, b = sorted((v @ u, (v + e) @ u))
            left = [r for x, y in left for r in ((x, min(y, a)), (max(x, b), y)) if r[1] - r[0] >= ppf]
        out += [(x0 + u[0] * a, y0 + u[1] * a, x0 + u[0] * b, y0 + u[1] * b, t) for a, b in left]
    return np.array(out).reshape(-1, 5)


def _solid(have, boxes, segs, ppf):
    """On a scan whose walls are drawn solid, every solid strip is a wall, and so is the window between two of them in line."""
    B = np.array([(a, (b + d) / 2, c, (b + d) / 2, d - b) if c - a > d - b else ((a + c) / 2, b, (a + c) / 2, d, c - a) for a, b, c, d in boxes]).reshape(-1, 5)
    B = B[B[:, 4] <= 1.35 * ppf]
    ft = np.hypot(B[:, 2] - B[:, 0], B[:, 3] - B[:, 1]).sum() / ppf
    if ft < 40 and len(have):               # a few, such as the new walls of a remodel: those that meet the other walls, and not a scale bar
        lo, hi = np.minimum(B[:, :2], B[:, 2:4]), np.maximum(B[:, :2], B[:, 2:4])
        lo2, hi2 = np.minimum(have[:, :2], have[:, 2:4]), np.maximum(have[:, :2], have[:, 2:4])
        meets = lambda a, b, c, d, by: ((a[:, None] < d + by * ppf) & (b[:, None] > c - by * ppf)).all(2)
        on = meets(lo, hi, lo2, hi2, 1.5).any(1)
        for _ in range(4):
            on = on | (meets(lo, hi, lo, hi, 1.5) & on[None]).any(1)
        B = B[on]
    if ft < 5 or not len(B):
        return have
    have = np.concatenate([have, _missing(B, have, ppf)])
    up = np.abs(B[:, 0] - B[:, 2]) < np.abs(B[:, 1] - B[:, 3])
    gaps = []
    for k in (0, 1):
        R = B[up == bool(k)]
        c, a, b = R[:, 0 if k else 1], R[:, 1 if k else 0], R[:, 3 if k else 2]
        for i in range(len(R)):
            j = [q for q in np.nonzero((np.abs(c - c[i]) < 0.25 * ppf) & (a > b[i] + 0.8 * ppf) & (a < b[i] + 9 * ppf) & (np.abs(R[:, 4] - R[i, 4]) < 0.25 * ppf))[0]]
            if j:
                end, t = a[min(j, key=lambda q: a[q])], R[i, 4]
                on = np.abs(segs[:, 1 if k == 0 else 0] - segs[:, 3 if k == 0 else 2]) < 0.05 * ppf           # the glass and the sills: three lines or more
                lo, hi = np.minimum(segs[:, k], segs[:, k + 2]), np.maximum(segs[:, k], segs[:, k + 2])
                on &= (np.abs(segs[:, 1 if k == 0 else 0] - c[i]) < t / 2 + 0.1 * ppf) & (np.minimum(hi, end) - np.maximum(lo, b[i]) > 0.7 * (end - b[i]))
                if len(set(np.round(segs[on][:, 1 if k == 0 else 0] / (0.08 * ppf)).tolist())) >= 3:
                    gaps.append((c[i], b[i], c[i], end, t) if k else (b[i], c[i], end, c[i], t))
    return np.concatenate([have, _missing(np.array(gaps, float).reshape(-1, 5), have, ppf)])


def by_pairs(segs, ppf, have):
    """Pairs of heavy lines a wall's thickness apart, on a sheet where most of the walls already found are drawn that way.
    segs: x0, y0, x1, y1, pen width."""
    none = np.zeros((0, 5))
    d = segs[:, 2:4] - segs[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    pen = np.round(segs[:, 4], 2)
    if not len(have) or L.sum() <= 0 or pen.max() <= 0:
        return none
    order = np.argsort(pen)
    usual = pen[order][np.searchsorted(np.cumsum(L[order]), L.sum() / 2)]
    k = (pen >= 1.4 * usual) & (pen > 0) & (L > 0.5 * ppf)
    if not 60 * ppf < L[k].sum() < 0.35 * L.sum() or k.sum() > 1500:
        return none
    S, n = segs[k, :4], L[k]
    back = np.where(np.abs(S[:, 0] - S[:, 2]) > np.abs(S[:, 1] - S[:, 3]), S[:, 0] > S[:, 2], S[:, 1] > S[:, 3])
    S = np.where(back[:, None], S[:, [2, 3, 0, 1]], S)             # all drawn the same way round
    u = (S[:, 2:] - S[:, :2]) / n[:, None]
    got = []
    for i in range(len(S)):
        v0 = S - np.tile(S[i, :2], 2)
        off, off2 = v0[:, 0] * u[i, 1] - v0[:, 1] * u[i, 0], v0[:, 2] * u[i, 1] - v0[:, 3] * u[i, 0]
        a, b = v0[:, :2] @ u[i], v0[:, 2:] @ u[i]
        lo, hi = np.minimum(a, b).clip(0, n[i]), np.maximum(a, b).clip(0, n[i])
        level = np.abs(off - off2) < 0.05 * ppf
        for j in np.nonzero(level & (off > 3.4 / 12 * ppf) & (off < 9.5 / 12 * ppf) & (hi - lo > 0.8 * ppf))[0]:
            mid = level & (off > 0.02 * ppf) & (off < off[j] - 0.02 * ppf) & (np.minimum(hi, hi[j]) - np.maximum(lo, lo[j]) > 0.5 * (hi[j] - lo[j]))
            if not mid.any():
                m = S[i, :2] + np.array([u[i, 1], -u[i, 0]]) * off[j] / 2
                got.append((*(m + u[i] * lo[j]), *(m + u[i] * hi[j]), off[j]))
    if not got:
        return none
    got = np.array(got)
    size = lambda w: np.hypot(w[:, 2] - w[:, 0], w[:, 3] - w[:, 1])
    slim = have[have[:, 4] < 10 / 12 * ppf]
    if not len(slim) or size(_missing(slim, got, ppf)).sum() > 0.45 * size(slim).sum():
        return none
    t = np.round(got[:, 4] / ppf * 12)
    usual_t = [v for v in np.unique(t) if size(got)[np.abs(t - v) <= 0.5].sum() >= 0.15 * size(got).sum()]
    return got[np.abs(t[:, None] - np.array(usual_t)).min(1) <= 1] if usual_t else none


def _strips(c, ppf):
    """The wall pieces inside a closed outline: pairs of its edges that face each other a wall's thickness apart."""
    c = np.vstack([c, c[:1]]) if np.hypot(*(c[-1] - c[0])) > 1e-6 else c
    a, b = c[:-1], c[1:]
    n = np.hypot(*(b - a).T)
    keep = n > 0.4 * ppf
    a, b, n, out = a[keep], b[keep], n[keep], []
    area = float((c[:-1, 0] * c[1:, 1] - c[1:, 0] * c[:-1, 1]).sum())
    if len(a) < 2 or abs(area) < 1e-6:
        return out
    u = (b - a) / n[:, None]
    inward = np.c_[-u[:, 1], u[:, 0]] * np.sign(area)
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            if u[i] @ u[j] > -0.999:
                continue
            t = (a[j] - a[i]) @ inward[i]
            if not 3.4 / 12 * ppf <= t <= 14 / 12 * ppf:
                continue
            x, y = sorted(((a[j] - a[i]) @ u[i], (b[j] - a[i]) @ u[i]))
            x, y = max(x, 0), min(y, n[i])
            if y - x >= 0.5 * ppf:
                m = a[i] + inward[i] * t / 2
                out.append((*(m + u[i] * x), *(m + u[i] * y), t))
    return out


def by_box(drawings, ppf):
    """Walls drawn piece by piece, each piece a closed box in a heavy pen, with the windows as lighter boxes of the same
    thickness between them. Returns their centerlines, with the windows that carry a wall on."""
    none = np.zeros((0, 5))
    pens, boxes = [], []
    for d in drawings:
        w = d.get("width") or 0
        if d.get("type") == "f" or not d["items"] or d.get("dashes") not in (None, "", "[] 0"):
            continue
        r = d["rect"]
        pens.append((w, r.width + r.height))
        pts = None
        it = d["items"]
        if len(it) == 1 and it[0][0] == "re":
            q = it[0][1]
            pts = [(q.x0, q.y0), (q.x1, q.y0), (q.x1, q.y1), (q.x0, q.y1)]
        elif len(it) == 1 and it[0][0] == "qu":
            q = it[0][1]
            pts = [(z.x, z.y) for z in (q.ul, q.ur, q.lr, q.ll)]
        elif len(it) in (3, 4) and all(z[0] == "l" for z in it):
            c = [(z[1].x, z[1].y) for z in it] + [(it[-1][2].x, it[-1][2].y)]
            if len(it) == 3 and (d.get("closePath") or d.get("fill")) or len(it) == 4 and np.hypot(c[4][0] - c[0][0], c[4][1] - c[0][1]) < 0.5:
                pts = c[:4]
        elif 5 <= len(it) <= 80 and all(z[0] == "l" for z in it):       # a closed outline round a run of wall that turns
            c = np.array([(z[1].x, z[1].y) for z in it] + [(it[-1][2].x, it[-1][2].y)])
            if np.hypot(*(c[-1] - c[0])) < 0.5 or d.get("closePath"):
                boxes += [(*b, w, float(np.hypot(b[2] - b[0], b[3] - b[1]))) for b in _strips(c, ppf)]
        if not pts:
            continue
        P = np.array(pts, float)
        a, b = np.hypot(*(P[1] - P[0])), np.hypot(*(P[2] - P[1]))
        if abs(np.hypot(*(P[3] - P[2])) - a) > 0.1 * ppf or abs(np.dot(P[1] - P[0], P[2] - P[1])) > 0.05 * a * b + 1e-6:
            continue
        if a < b:
            P, a, b = np.roll(P, -1, 0), b, a
        if 3.4 / 12 * ppf <= b <= 14 / 12 * ppf and a >= 0.5 * ppf:
            boxes.append((*((P[0] + P[3]) / 2), *((P[1] + P[2]) / 2), b, w, a))
    if len(boxes) < 6:
        return none
    pens = np.array(sorted(pens))
    usual = pens[np.searchsorted(np.cumsum(pens[:, 1]), pens[:, 1].sum() / 2).clip(0, len(pens) - 1), 0]
    B = np.array(sorted(set(tuple(round(v, 2) for v in b) for b in boxes)))
    heavy = (B[:, 5] >= 1.4 * usual) & (B[:, 5] > 0) & (B[:, 6] >= 1.3 * B[:, 4])
    if heavy.sum() < 6 or B[heavy, 6].sum() < 25 * ppf:
        return none
    # one thickness or two, again and again: a wall. Boxes of every size are furniture
    t = np.round(B[heavy, 4] / ppf * 12)
    usual_t = [v for v in np.unique(t) if B[heavy, 6][np.abs(t - v) <= 0.5].sum() >= 0.08 * B[heavy, 6].sum()]
    if not usual_t:
        return none
    good = heavy & (np.abs(np.round(B[:, 4] / ppf * 12)[:, None] - np.array(usual_t)).min(1) <= 1)
    for _ in range(3):              # a window that carries on from a wall, and the next window along
        for i in np.nonzero(~good)[0]:
            for j in np.nonzero(good)[0]:
                if abs(B[i, 4] - B[j, 4]) > 0.1 * ppf:
                    continue
                u = (B[j, 2:4] - B[j, :2]) / B[j, 6]
                n = np.array([-u[1], u[0]])
                if max(abs((B[i, :2] - B[j, :2]) @ n), abs((B[i, 2:4] - B[j, :2]) @ n)) > 0.1 * ppf:
                    continue
                if min(np.hypot(*(B[i, a:a + 2] - B[j, b:b + 2])) for a in (0, 2) for b in (0, 2)) < 0.3 * ppf:
                    good[i] = True
                    break
    return B[good][:, :5]


def _beside(w, ppf):
    """Strips that are no walls: counters, cabinets and the space to a dimension line, all a foot and a half or thicker, with a
    wall of ordinary thickness along most of one side."""
    out = np.zeros(len(w), bool)
    d = w[:, 2:4] - w[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    slim = np.nonzero(w[:, 4] <= 10 / 12 * ppf)[0]
    for i in np.nonzero(w[:, 4] >= 18 / 12 * ppf)[0]:
        u = d[i] / L[i]
        n = np.array([-u[1], u[0]])
        a, b = (w[slim, :2] - w[i, :2]), (w[slim, 2:4] - w[i, :2])
        o, o2 = a @ n, b @ n
        lo, hi = np.minimum(a @ u, b @ u).clip(0, L[i]), np.maximum(a @ u, b @ u).clip(0, L[i])
        for s in (-1, 1):
            on = (np.abs(o - o2) < 0.1 * ppf) & (np.abs(o * s - (w[i, 4] + w[slim, 4]) / 2) < 0.2 * ppf)
            if (hi - lo)[on].sum() >= 0.6 * L[i]:
                out[i] = True
    return out


def ticked(segs, ppf):
    """The lines that are dimension lines by their slanted end marks, with or without a number that can be read, and the
    thin lines that run out to them."""
    d = segs[:, 2:4] - segs[:, :2]
    L = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    lean = np.minimum(np.abs(d[:, 0]), np.abs(d[:, 1])) / np.maximum(np.maximum(np.abs(d[:, 0]), np.abs(d[:, 1])), 1e-9)
    drop = np.zeros(len(segs), bool)
    tick = np.nonzero((lean > 0.55) & (L > 2) & (L < min(1.6 * ppf, 24)))[0]
    if not 4 <= len(tick) <= 4000:
        return drop
    M = (segs[tick, :2] + segs[tick, 2:4]) / 2
    same = np.round(L[tick] * 2)                # end marks are all of one size
    v, n = np.unique(same, return_counts=True)
    M = M[np.isin(same, v[n >= 4])]
    marks = []
    for k in (0, 1):
        flat = np.nonzero((np.abs(d[:, 1 - k]) < 0.01 * L) & (L > 1.0 * ppf))[0]
        for i in flat:
            c, a, b = segs[i, 1 - k], min(segs[i, k], segs[i, k + 2]), max(segs[i, k], segs[i, k + 2])
            on = M[(np.abs(M[:, 1 - k] - c) < 0.6) & (M[:, k] > a - 1) & (M[:, k] < b + 1)]
            if len(on) > 1 and np.ptp(on[:, k]) > 0.6 * (b - a) and min(on[:, k]) - a < 1.5 * ppf and b - max(on[:, k]) < 1.5 * ppf:
                drop[i] = True
                marks += [(k, c, q[k]) for q in on]
    for k in (0, 1):                            # out to a dimension line: it crosses the line at a mark and ends just past it
        here = np.array([(c, at) for kk, c, at in marks if kk == k]).reshape(-1, 2)
        if not len(here):
            continue
        for i in np.nonzero((np.abs(d[:, k]) < 0.01 * L) & (L > 0.3 * ppf) & ~drop)[0]:
            x, a, b = segs[i, k], min(segs[i, 1 - k], segs[i, 3 - k]), max(segs[i, 1 - k], segs[i, 3 - k])
            hit = (np.abs(here[:, 1] - x) < 0.6) & (here[:, 0] > a - 1) & (here[:, 0] < b + 1)
            if (hit & (np.minimum(here[:, 0] - a, b - here[:, 0]) < 1.0 * ppf)).any():
                drop[i] = True
    return drop


# ---------------- the drawings on one sheet ----------------
NOT_PLAN = re.compile(r"ELEVATION|SECTION|DETAIL|DIAGRAM|ISOMETRIC|AXONOMETRIC|PERSPECTIVE|KEY\s*PLAN|KEYPLAN|VICINITY|LOCATION\s+(MAP|PLAN)|SCHEDULE|LEGEND|PROFILE", re.I)
SIDE_PLAN = re.compile(r"VEGETATI|DEFENSIBLE|CEILING|\bRCP\b|ROOF|\bSITE\b|GRADING|UTILIT|LANDSCAPE|PAVING|DRAINAGE|EROSION|SURVEY", re.I)
FLOOR = re.compile(r"\bPLAN\b|\bBSMT\b|\bPLANS\b|\bFLOOR\b|\bLEVEL\b|\bUNIT\b|\bBASEMENT\b|\bATTIC\b", re.I)
STORY = re.compile(r"\b(BASEMENT|BSMT|TOP|CELLAR|GROUND|FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|MEZZANINE|ATTIC|MAIN|UPPER|LOWER|1ST|2ND|3RD|[4-9]TH|LEVEL\s*\w+|UNIT\s*\w+|TYPE\s*\w+)\b", re.I)


WAS = re.compile(r"\bEXIST|\bEX\.|DEMO|\bAS[- ]?BUILT|\(E\)\s*\w", re.I)       # a plan of what is there now
NOW = re.compile(r"\bNEW\b|PROPOSED|\([NP]\)\s*\w", re.I)
# a drawing titled with the floor's name alone ("FIRST", "EXISTING 1ST FL") is a floor plan as well
BARE_FLOOR = re.compile(r"\b(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|1ST|2ND|3RD|[4-9]TH)(?:\s+FLR?\b\.?)?\W*$|\b(?:BSMT|GROUND|MAIN|UPPER|LOWER)\s+FLR?\b\.?\W*$", re.I)


def text_lines(words):
    """[(x0, y0, x1, y1, text)], one row for each written line."""
    by = {}
    for w in words:
        by.setdefault((w[5], w[6]) if len(w) > 6 else (len(by), 0), []).append(w)
    out = []
    for ws in by.values():
        ws = sorted(ws, key=lambda w: w[0])
        out.append((min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws), " ".join(w[4] for w in ws)))
    return out


BUBBLE = re.compile(r"[A-Z]?\d{1,2}|[A-Z]")
TELLS = re.compile(r"\bPLANS?\b|PROPOSED|EXISTING|\bNEW\b", re.I)


def _unbubbled(words):
    """text_lines without the number in the circle beside a title, which is lettered larger and hangs lower than the title."""
    by = {}
    for w in words:
        by.setdefault((w[5], w[6]) if len(w) > 6 else (len(by), 0), []).append(w)
    out = []
    for ws in by.values():
        ws = sorted(ws, key=lambda w: w[0])
        tall, low = max((w[3] - w[1] for w in ws[1:]), default=0), max((w[3] for w in ws[1:]), default=0)
        if len(ws) > 2 and BUBBLE.fullmatch(ws[0][4]) and (ws[0][3] - ws[0][1] > 1.25 * tall or ws[0][3] > low + 0.3 * tall):
            ws = ws[1:]
        out += ws
    return text_lines(out)


IN_DEPTH = re.compile(r"\bAXON(?:OMETRIC)?S?\b|\bISOMETRIC\b|\bPERSPECTIVE\b|\b3-?D\s+VIEW", re.I)
NOTED = re.compile(r"\bTO\s+BE\b|\bDEMOLISHED|\bREMOVED|\bTO\s+REMAIN|\bLINE\s+OF\b|\bPORTION", re.I)


def _titled(lines, out):
    """Floor plans whose titles have no scale note: large lettering that names a floor. A title in the title block counts
    only when nothing under the drawings names one."""
    tall = sorted(min(q[3] - q[1], q[2] - q[0]) for q in lines)
    if not tall or any(v["rank"] == 0 for v in out):
        return []
    usual, right = tall[len(tall) // 2], max(q[2] for q in lines)
    can, taken = [], set()
    for x0, y0, x1, y1, t in sorted(lines, key=lambda q: q[1]):
        if (x0, y0) in taken:
            continue
        one = y1 - y0
        more = [q for q in lines if one > 1.25 * usual and FLOOR.search(t + " " + q[4]) and re.search(r"\bPLAN|\bUNIT\b|\bFLOOR", q[4], re.I) and len(q[4]) < 30 and abs(q[3] - q[1] - one) < 0.1 * one
                and 0.5 * one < q[1] - y0 < 1.6 * one and (abs(q[0] - x0) < one or abs((q[0] + q[2]) / 2 - (x0 + x1) / 2) < one)]
        if more and STORY.search(t) and not STORY.search(re.sub(r"\bUNIT.*", "", more[0][4], flags=re.I)):         # a title on two lines
            q = more[0]
            taken.add((q[0], q[1]))
            t, x0, x1 = f"{t} {q[4]}", min(x0, q[0]), max(x1, q[2])
            y0, y1 = q[1], q[3]
        h, plain = y1 - y0, re.sub(r"[\d,. ]+\s*(?:SF|SQ\.?\s*FT\.?|S\.F\.)\s*$", "", t, flags=re.I).strip()
        if h > x1 - x0 or not STORY.search(plain) or not FLOOR.search(plain) or len(plain) > 48 or len(plain.split()) > 7 or sum(c.isalnum() or c == " " for c in plain) < 0.85 * len(plain) \
                or re.search(r"\bSEE\b|\bREFER\b|FLOORING|NOTES|\bAREA\b", plain, re.I):
            continue
        if not FLOOR.search(re.sub(r"\bUNIT\s*\w+", "", plain, flags=re.I)):       # "UNIT 2" alone is a label
            continue
        if NOT_PLAN.search(plain) or SIDE_PLAN.search(plain) or IN_DEPTH.search(plain) or h < (1.25 if TELLS.search(plain) else 2) * usual:
            continue
        if any(NOTED.search(q[4]) and -0.6 * h <= y0 - q[3] < 0.8 * h and abs(q[3] - q[1] - h) < 0.25 * h and q[0] < x1 and q[2] > x0 for q in lines):
            continue            # the last line of a note: "line of existing building to be demolished, ground level"
        can.append((h, x0, y0, x1, y1, plain))
    if any(re.search(r"ELEVATION|SECTION", q[4], re.I) and q[3] - q[1] >= 1.25 * usual and len(q[4]) < 48 for q in lines):
        return []               # large floor names on elevations and sections mark heights
    said = lambda t: (frozenset(k.upper() for k in STORY.findall(t)), bool(WAS.search(t)) and not NOW.search(t))
    known = [v for v in out if v["rank"] == 2 and STORY.search(v["title"])]         # "FLOOR PLANS" with the sheet's scale in the title block is no drawing's title
    if known:                   # beside plans that have a scale note, only titles lettered like theirs
        like = [q[3] - q[1] for q in lines for v in known if q[4] and q[4] in v["title"] and abs(q[0] - v["x"]) < 40]
        can = [q for q in can if any(abs(q[0] / h - 1) < 0.15 for h in like)]
    have, new = {said(v["title"]) for v in known}, []
    for h, x0, y0, x1, y1, t in sorted(can, key=lambda q: (q[1] > 0.8 * right, -q[0])):
        if any(t.upper() in v["title"].upper() and abs(x0 - v["x"]) < 3 * h and abs(y1 - v["y"]) < 3 * h for v in known):      # the second line of "existing / first floor plan"
            continue
        if said(t) in have or x0 > 0.8 * right and said(t)[0] <= set().union(*[k for k, _ in have]):
            continue
        have.add(said(t))
        new.append({"x": x0, "y": y1, "title": t, "ppf": None, "label": "", "rank": 2, "loose": True})
    return new


MISREAD = {"EIRST": "FIRST", "ELOOR": "FLOOR"}          # slanted lettering read from a picture: the foot of an F looks like an E


def views(words):
    """The drawings on the sheet, from their titles: a scale note with the title over it. [{x, y, title, ppf, rank}] with
    rank 2 for a floor plan, 1 for another plan or a title that says nothing, 0 for elevations, sections and details.
    A floor plan titled without a scale note has loose set and no ppf: it is drawn at the scale of the sheet."""
    words = [(*w[:4], MISREAD.get(w[4].upper(), w[4]), *w[5:]) for w in words]
    lines, out = _unbubbled(words), []
    for x0, y0, x1, y1, t in lines:
        notes = geometry.scale_notes(t) or geometry.scale_notes(drawn_scale(t))
        if len(notes) != 1 or len(t) > 60 or y1 - y0 > 1.5 * (x1 - x0):      # sideways titles say nothing about what lies over them
            continue
        h = max(y1 - y0, 5)
        over = [q for q in lines if q[4] != t and -0.6 * h <= y0 - q[3] <= 2.2 * h and abs(q[0] - x0) < 8 * min(h, 1.5 * max(q[3] - q[1], 5)) and re.search("[A-Za-z]{3}", q[4])
                and not re.match(r"\s*\d+\s*['\u2019\u2032]\s*-?\s*\d", q[4])]          # a dimension is no title
        title, end = max(over, key=lambda q: (q[3], q[3] - q[1])) if over else None, None
        names = lambda q: bool(NOT_PLAN.search(q[4]) or SIDE_PLAN.search(q[4]) or FLOOR.search(q[4]))
        if not title or not names(title):       # the title starts at the left end of a rule and its scale stands at the right end
            left = [q for q in lines if -0.6 * h <= y0 - q[3] <= 2.2 * h and q[0] < x0 and x0 - q[0] < 80 * h and q[3] - q[1] > 0.9 * h and names(q)]
            if title:           # what stands over the scale says nothing: only a floor's name right beside the note beats it
                left = [q for q in left if STORY.search(q[4]) and q[2] > x0 - 6 * h]
                if not left:    # or a floor's name in a banner of much larger letters that runs along the foot of the sheet up to the note, the only scale note there is
                    left = [] if sum(len(q[4]) <= 60 and len(geometry.scale_notes(q[4])) == 1 for q in lines) > 1 else [q for q in lines if q[1] < y1 and q[3] > y0 and x0 - 25 * h < q[2] < x0 and q[3] - q[1] >= 1.8 * h and STORY.search(q[4]) and names(q)]
            if left:
                title = max(left, key=lambda q: q[0])
                x0, end = title[0], x1
        name = title[4] if title else ""
        if title:       # a title on two lines
            th = title[3] - title[1]
            more = [q for q in lines if 0 <= title[1] - q[3] + 0.4 * th <= 0.9 * th and abs(q[0] - title[0]) < th and abs(q[3] - q[1] - th) < 0.15 * th]
            name = " ".join([q[4] for q in more[:1]] + [name])
        rest = re.sub(r"SCALE.*|[\d/ ]*[\"\u201d].*", "", t, flags=re.I).strip()
        name = name or rest
        if re.fullmatch(r"\W*(?:GRAPHIC|BAR|DRAWING)?\s*(?:SCALE)?\W*", name, re.I) and name.strip():      # a scale bar
            continue
        rank = 0 if NOT_PLAN.search(name) else 1 if SIDE_PLAN.search(name) or not (FLOOR.search(name) or len(name) < 40 and BARE_FLOOR.search(name)) else 2
        out.append({"x": x0, "y": y0, "title": name.strip(), "ppf": next(iter(notes))[0], "label": next(iter(notes))[1], "rank": rank, **({"end": end} if end else {})})
    # key plans and drawings that are not to scale have a title too
    for x0, y0, x1, y1, t in lines:
        if re.fullmatch(r"\W*KEY\s*PLAN\b.{0,30}", t.strip(), re.I) and not any(abs(v["x"] - x0) < 40 and abs(v["y"] - y1) < 40 for v in out):
            out.append({"x": x0, "y": y1, "title": t.strip(), "ppf": None, "label": "", "rank": 0})
    right = max((q[2] for q in lines), default=0)
    floors = lambda v: {k.upper() for k in STORY.findall(v["title"])}
    shown = set().union(*[floors(v) for v in out if v["rank"] == 2 and v["x"] < 0.8 * right])       # the sheet's own title in the title block is under no drawing
    out = [v for v in out if v["rank"] != 2 or v["x"] < 0.85 * right or not floors(v) or not floors(v) <= shown]
    loose = _titled(lines, out)
    if loose:                   # then a scale note that is under no title, in the title block, stands for nothing
        low = 0.9 * max(q[3] for q in lines)
        out = [v for v in out if v["rank"] != 1 or SIDE_PLAN.search(v["title"]) or FLOOR.search(v["title"])]
        out = [v for v in out if v["rank"] != 2 or STORY.search(v["title"]) or not (v["y"] > low or v["x"] > 0.8 * right)]      # nor does the sheet's own name there, such as "FLOOR PLANS"
    # so do pictures of the building in depth, whose floors are named like plans
    for x0, y0, x1, y1, t in lines:
        if len(t) <= 48 and IN_DEPTH.search(t) and not any(abs(v["x"] - x0) < 40 and abs(v["y"] - y1) < 40 for v in out + loose):
            loose.append({"x": x0, "y": y1, "title": t.strip(), "ppf": None, "label": "", "rank": 0})
    return _roofs(out + loose, lines)


ROOFING = re.compile(r"\bROOFING\b|\bSKY\s*LIGHT|\b\d{1,2}\s*(?::|/|IN)\s*12\b.{0,3}\s*(?:SLOPE|PITCH)|\bSLOPE\b", re.I)


def _roofs(vs, lines):
    """Two plans with the same title side by side, one with roofing, slopes or skylights lettered on it: that one is the roof."""
    twice = [v for v in vs if v["rank"] == 2 and sum(q["rank"] == 2 and q["title"].upper() == v["title"].upper() for q in vs) == 2]
    if twice:
        on = [q for q in lines if ROOFING.search(q[4]) and len(q[4]) <= 60]
        at = view_of(vs, np.array([(q[0] + q[2]) / 2 for q in on]), np.array([(q[1] + q[3]) / 2 for q in on])) if on else []
        said = [sum(vs[i] is v for i in at if i >= 0) for v in twice]
        other = [next(i for i, q in enumerate(twice) if q is not v and q["title"].upper() == v["title"].upper()) for v in twice]
        for v, n, k in zip(twice, said, other):
            if n >= 2 and not said[k]:
                v["rank"], v["title"] = 1, v["title"] + " (ROOF)"
    return vs


def scale_label(words, ppf):
    return next((v["label"] for v in views(words) if v["ppf"] and abs(v["ppf"] / ppf - 1) < 0.01), "")


def drawn_scale(text):
    """The scale note in lettering read from a picture, put into plain form, or "". A small stacked fraction often comes
    out as a percent sign: %6 is 3/16, %2 is 3/32."""
    if geometry.scale_notes(text):
        return " "
    m = re.search(r"SCALE\W{0,3}%\s?([62])\s*[\"\u201d]?\s*=\s*1\s*['\u2019\u2018]", text, re.I)
    return f"3/{'16' if m.group(1) == '6' else '32'}\" = 1'-0\"" if m else ""


def view_of(vs, x, y, slack=60):
    """Which drawing the points belong to: the title below them, the nearest row of titles, the last one to their left."""
    at = np.zeros(len(x), int) - 1
    if not vs:
        return at
    vx, vy = np.array([v["x"] for v in vs]), np.array([v["y"] for v in vs])
    end = np.array([v.get("end") or np.inf for v in vs])        # where the rule under the title stops, when that is known
    row = np.zeros(len(vs), int)        # titles within an inch and a half of each other in height are one row
    o = np.argsort(vy)
    for a, b in zip(o[:-1], o[1:]):
        row[b] = row[a] + (vy[b] - vy[a] > 108)
    for i in range(len(x)):
        below = np.nonzero(vy > y[i] - 5)[0]
        if not len(below):
            continue
        for r in sorted(set(row[below])):
            k = below[row[below] == r]
            left = k[(vx[k] <= x[i] + slack) & (x[i] - slack <= end[k])]
            if len(left):
                at[i] = left[np.argmax(vx[left])]
                break
        else:
            k = below[row[below] == min(row[below])]
            at[i] = k[np.argmin(np.abs(vx[k] - x[i]))]
    return at


def view_of_groups(vs, w, ppf, slack=60):
    """view_of for walls, taking the drawing as a whole: a title right under one drawing and no other is its title, on
    whichever side of the drawing it stands."""
    at = view_of(vs, (w[:, 0] + w[:, 2]) / 2, (w[:, 1] + w[:, 3]) / 2, slack)
    if len(vs) < 2 or not len(w):
        return at
    g = _groups(w, ppf)
    lo, hi = np.minimum(w[:, :2], w[:, 2:4]), np.maximum(w[:, :2], w[:, 2:4])
    box = {k: [*lo[g == k].min(0), *hi[g == k].max(0)] for k in set(g.tolist())}
    joined = True
    while joined:                   # groups that lie over each other are one drawing
        joined = False
        for a in list(box):
            for b in list(box):
                if a != b and a in box and b in box:
                    A, B = box[a], box[b]
                    if min(A[2], B[2]) - max(A[0], B[0]) > 0 and min(A[3], B[3]) - max(A[1], B[1]) > 0:
                        box[a] = [min(A[0], B[0]), min(A[1], B[1]), max(A[2], B[2]), max(A[3], B[3])]
                        g[g == b] = a
                        del box[b]
                        joined = True
    for k, (x0, y0, x1, y1) in box.items():
        if x1 - x0 < 8 * ppf:
            continue
        under = [i for i, v in enumerate(vs) if x0 - slack / 2 < v["x"] < x1 and v["y"] > y1 - 5]
        if not under:
            continue
        near = min(vs[i]["y"] for i in under)
        under = [i for i in under if vs[i]["y"] < near + 60]
        if len(under) == 1 and vs[under[0]]["y"] - y1 < 15 * ppf + 60:
            at[g == k] = under[0]
    return at


def title_block(segs, rect):
    """Left edge of the title block down the right side of the sheet, or the sheet's own edge."""
    W, H = rect.width, rect.height
    if W < 1500 or not len(segs):
        return W
    tall = (np.abs(segs[:, 0] - segs[:, 2]) < 1) & (np.abs(segs[:, 1] - segs[:, 3]) > 0.7 * H) & (segs[:, 0] > 0.78 * W) & (segs[:, 0] < 0.96 * W)
    return float(segs[tall, 0].min()) if tall.any() else 0.94 * W


def _on_words(w, words):
    """Walls with writing inside them: ruled boxes round a tag or a note."""
    if not len(w) or not len(words):
        return np.zeros(len(w), bool)
    B = np.array([q[:4] for q in words], float)
    mid, tall = (B[:, :2] + B[:, 2:]) / 2, np.minimum(B[:, 3] - B[:, 1], B[:, 2] - B[:, 0])
    out = np.zeros(len(w), bool)
    for i, (x0, y0, x1, y1, t) in enumerate(w):
        d = np.array([x1 - x0, y1 - y0])
        L = np.hypot(*d)
        v = mid - (x0, y0)
        s, off = v @ d / L, np.abs(v[:, 0] * d[1] - v[:, 1] * d[0]) / L
        inside = (s > 0) & (s < L) & (off < 0.35 * t) & (tall > 0.45 * t)
        run = (B[inside, 2] - B[inside, 0]).sum()
        # a column of small tags or numbers: wider than a wall's label, and all the way along
        many = (s > 0) & (s < L) & (off < 0.45 * t)
        k = 0 if abs(d[0]) > abs(d[1]) else 1
        out[i] = run > 0.25 * L or many.sum() >= 5 and (B[many, k + 2] - B[many, k]).sum() > 0.2 * L
    return out


DIM = re.compile(r"^\D{0,2}(?:(\d{1,3})\s*['\u2019\u2032]\s*-?\s*)?(?:(\d{1,2})(?:\s*-?\s*(\d{1,2})\s*/\s*(\d{1,2}))?\s*(?:\"|''|[\u201d\u2033]))?\D{0,3}$")


def printed_ft(text):
    """The length a dimension gives, in feet, or None."""
    m = DIM.match(text.replace("\u00bd", " 1/2").replace("\u00bc", " 1/4").replace("\u00be", " 3/4").strip())
    if not m or not (m.group(1) or m.group(2)):
        return None
    part = int(m.group(3)) / int(m.group(4)) if m.group(3) and int(m.group(4)) else 0
    return int(m.group(1) or 0) + (int(m.group(2) or 0) + part) / 12


def no_dimensions(segs, words, ppf):
    """The lines without the dimension lines. A dimension line runs along its number, and lines cross it as far apart as
    the number says, half on each side; the rest of a string of dimensions goes with it."""
    said = []
    for x0, y0, x1, y1, t in text_lines(words):
        v = printed_ft(t)
        if v and v >= 0.5:
            said.append((x0, y0, x1, y1, v * ppf, x1 - x0 < y1 - y0))
    if not said or not len(segs):
        return segs
    d = np.abs(segs[:, 2:4] - segs[:, :2])
    L = np.hypot(d[:, 0], d[:, 1])
    drop = np.zeros(len(segs), bool)
    for down in (False, True):
        k = 1 if down else 0                        # along the line: x, or y for one that runs down the sheet
        flat = np.nonzero(d[:, 1 - k] <= 0.02 * L)[0]
        cross = np.nonzero(d[:, 1 - k] > 0.3 * L)[0]
        lo, hi = np.minimum(segs[:, k], segs[:, k + 2]), np.maximum(segs[:, k], segs[:, k + 2])
        off = (segs[:, 1 - k] + segs[:, 3 - k]) / 2
        c0, c1 = np.minimum(segs[cross, 1 - k], segs[cross, 3 - k]), np.maximum(segs[cross, 1 - k], segs[cross, 3 - k])
        at = (segs[cross, k] + segs[cross, k + 2]) / 2
        rows = []
        for b in said:
            tall = min(b[2] - b[0], b[3] - b[1])
            if b[5] != down and b[4] > 2.5 * tall:      # short dimensions may stand across their line
                continue
            mid, m, half = (b[k] + b[k + 2]) / 2, (b[1 - k] + b[3 - k]) / 2, b[4] / 2
            near = flat[(np.abs(off[flat] - m) < 1.4 * tall) & (lo[flat] < mid + half) & (hi[flat] > mid - half)]
            for c in np.unique(np.round(off[near], 1)):
                hit = at[(c0 <= c + 0.5) & (c1 >= c - 0.5)]
                if not len(hit):
                    continue
                shift = 0.15 * b[4] + 2                 # the number need not stand quite in the middle
                a = hit[np.abs(hit - (mid - half)) < shift]
                if len(a) and (np.abs(a[:, None] + b[4] - hit).min(1) < max(0.012 * b[4], 1.2)).any():
                    rows.append((c, mid - half, mid + half))
        for c, a, b in rows:
            drop[flat[(np.abs(off[flat] - c) < 0.3) & (lo[flat] < b + 1) & (hi[flat] > a - 1)]] = True
    return segs[~drop]


def dimension_scale(drawings, words, least=5, share=0.4):
    """Points per foot worked out from the dimensions printed on the sheet, or None. share: how many of them have to agree. Every dimension whose number stands in
    the middle between two marks on its line gives one answer."""
    said = [(x0, y0, x1, y1, printed_ft(t), x1 - x0 < y1 - y0) for x0, y0, x1, y1, t in text_lines(words)]
    said = [q for q in said if q[4] and q[4] >= 3]
    if len(said) < least:
        return None
    S = np.array([(p.x, p.y, q.x, q.y) for d in drawings if d.get("type") != "f" for it in d["items"] if it[0] == "l" for p, q in [it[1:3]]]
                 + [(*p, *q) for d in drawings for it in d["items"] if it[0] == "re" and max(it[1].width, it[1].height) > 12 and min(it[1].width, it[1].height) < 1
                    for p, q in [((it[1].x0, it[1].y0), (it[1].x1, it[1].y1))]], float).reshape(-1, 4)
    if not len(S):
        return None
    d = np.abs(S[:, 2:4] - S[:, :2])
    L = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    got = []
    for x0, y0, x1, y1, ft, down in said:
        k = 1 if down else 0
        tall = (x1 - x0) if down else (y1 - y0)
        mid, m = ((y0 + y1) / 2, (x0 + x1) / 2) if down else ((x0 + x1) / 2, (y0 + y1) / 2)
        wide = ((y1 - y0) if down else (x1 - x0)) / 2
        flat = (d[:, 1 - k] <= 0.02 * L) & (np.abs(S[:, 1 - k] - m) < 1.5 * tall) & (L > 1.5 * tall)
        lo, hi = np.minimum(S[:, k], S[:, k + 2]), np.maximum(S[:, k], S[:, k + 2])
        flat &= (lo < mid + 1.5 * wide) & (hi > mid - 1.5 * wide)
        can = []
        for c in np.unique(np.round(S[flat, 1 - k], 1)):
            a, b = np.minimum(S[:, 1 - k], S[:, 3 - k]), np.maximum(S[:, 1 - k], S[:, 3 - k])
            x = np.unique(np.round(((S[:, k] + S[:, k + 2]) / 2)[(d[:, 1 - k] > 0.3 * L) & (a <= c + 0.3) & (b >= c - 0.3)], 1))
            u, v = mid - x[x < mid - 0.4 * wide][::-1][:12], x[x > mid + 0.4 * wide][:12] - mid
            if len(u) and len(v):
                off, both = np.abs(u[:, None] - v), u[:, None] + v
                fit = off <= 0.04 * both + 0.5
                fit[0, 0] |= off[0, 0] <= 0.12 * both[0, 0] + 1
                can += (both[fit] / ft).tolist()
        if can:
            got.append(np.array(can))
    if len(got) < least:
        return None
    every = np.concatenate(got)
    votes = [sum((np.abs(g / x - 1) < 0.02).any() for g in got) for x in every]
    i = int(np.argmax(votes))
    if votes[i] < max(least, share * len(got)):
        return None
    return float(np.median(every[np.abs(every / every[i] - 1) < 0.02]))


def scale_by_dimensions(ppf, label, text, drawings, words):
    """(points per foot, label, note) once the scale note has been held against the dimensions printed on the sheet. They
    settle the scale of a sheet that has no note, and of one printed smaller or larger than it was drawn."""
    real = dimension_scale(drawings, words)
    if not real or ppf and abs(real / ppf - 1) < 0.035:
        return ppf, label, ""
    known = next(((v, k) for k, v in geometry.SCALE_CHOICES.items() if abs(real / v - 1) < 0.012), None)
    if not ppf:
        if not 2 <= real <= 80:
            return ppf, label, ""
        real, says = known or (real, f"{real:.4g} points to the foot")
        return real, says, f"No scale note was found. The printed dimensions give the scale: {says}."
    # a note is overruled only by dimensions that nearly all agree, and only for a smaller print: a table of standard
    # details at its own scale must not change the scale of the drawings above it
    sure = dimension_scale(drawings, words, 8, 0.6)
    if not sure or not 0.2 <= sure / ppf <= 1:
        return ppf, label, ""
    real = sure
    said = [p for p, _ in geometry.scale_notes(text)]
    if any(abs(real / p - 1) < 0.035 for p in said):        # the scale of another drawing on the sheet
        return ppf, label, ""
    if len({round(p, 2) for p in said}) > 1:
        return ppf, label, "The printed dimensions do not fit any of the scale notes on this sheet. Check one dimension before measuring on it."
    return real, f"{label} printed at {real / said[0]:.0%}" if said else label, (f"The printed dimensions do not fit the scale note {label}: this sheet is printed at {real / said[0]:.0%} of the size it was drawn. "
            "The scale was corrected to fit the dimensions.") if said else ""


def _lot_lines(w, ppf):
    """Long lines at an angle outside everything built square: the edge of the lot, a street or a fence."""
    d = np.abs(w[:, 2:4] - w[:, :2])
    L = np.hypot(d[:, 0], d[:, 1])
    square = d.min(1) <= 0.02 * L
    out = np.zeros(len(w), bool)
    if square.sum() < 4 or L[square].sum() < 0.5 * L.sum():
        return out
    q = w[square]
    lo, hi = np.minimum(q[:, :2], q[:, 2:4]).min(0), np.maximum(q[:, :2], q[:, 2:4]).max(0)
    m = (w[:, :2] + w[:, 2:4]) / 2
    return ~square & (L > 20 * ppf) & ((m < lo + ppf) | (m > hi - ppf)).any(1)


def _hatched(w, ppf):
    """Slanted strips side by side with nothing square to them: the hatching that marks an addition, not walls."""
    out = np.zeros(len(w), bool)
    d = w[:, 2:4] - w[:, :2]
    size = np.hypot(d[:, 0], d[:, 1])
    turn = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    slant = np.nonzero((np.abs((turn + 45) % 90 - 45) > 8) & (size > 0))[0]
    apart = lambda a, b: abs((a - b + 90) % 180 - 90)
    for i in slant:
        u = d[i] / size[i]
        near = 0
        for j in slant:
            if j == i:
                continue
            a, b = w[j, :2] - w[i, :2], w[j, 2:4] - w[i, :2]
            if apart(turn[i], turn[j]) < 3:
                lo, hi = sorted((a @ u, b @ u))
                off = abs(((a + b) / 2) @ np.array([-u[1], u[0]]))
                near += min(hi, size[i]) - max(lo, 0) > 0.25 * min(size[i], size[j]) and 0.2 * ppf < off < 5 * ppf
            elif apart(turn[i], turn[j]) > 80 and min(np.hypot(*(p - e)) for p in (a, b) for e in (0 * u, d[i])) < 1.5 * ppf:
                near = -99      # a corner of a wing that stands at an angle
        out[i] = near >= 2
    return out


def _alone(w, ppf, least=8.0):
    """Walls in little groups that touch nothing else: symbols, details and furniture."""
    L, r = np.hypot(w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]), _groups(w, ppf)
    return np.bincount(r, weights=L, minlength=len(w))[r] < least * ppf


def _note_boxes(w, words):
    """Double borders round notes and tables: two strips facing each other with nothing but writing between them, and the
    strips along the same border."""
    out = np.zeros(len(w), bool)
    if len(w) < 2 or not len(words):
        return out
    B = np.array([q[:4] for q in words], float)
    mid, ink = (B[:, :2] + B[:, 2:]) / 2, (B[:, 2] - B[:, 0]) * (B[:, 3] - B[:, 1])
    lo, hi = np.minimum(w[:, :2], w[:, 2:4]), np.maximum(w[:, :2], w[:, 2:4])
    for k in (0, 1):                # strips along x, then along y
        run = np.nonzero(hi[:, 1 - k] - lo[:, 1 - k] < 1)[0]
        for n, i in enumerate(run):
            for j in run[n + 1:]:
                L = min(hi[i, k] - lo[i, k], hi[j, k] - lo[j, k])
                if min(hi[i, k], hi[j, k]) - max(lo[i, k], lo[j, k]) < 0.8 * max(hi[i, k] - lo[i, k], hi[j, k] - lo[j, k]) or abs(lo[i, 1 - k] - lo[j, 1 - k]) < 0.1 * L:
                    continue
                a, b = np.minimum(lo[i], lo[j]), np.maximum(hi[i], hi[j])
                inside = ((mid > a) & (mid < b)).all(1)
                if inside.sum() >= 25 and ink[inside].sum() > 0.12 * np.prod(b - a):
                    e = 2 * w[i, 4]
                    near = ((lo > a - e) & (hi < b + e)).all(1)
                    edge = (np.abs(lo - a) < e) & (np.abs(hi - a) < e) | (np.abs(lo - b) < e) & (np.abs(hi - b) < e)
                    out |= near & edge.any(1)
    return out


def _groups(w, ppf):
    """The number of the group each wall belongs to: walls that meet at a corner, or face each other across a door."""
    n = len(w)
    d = w[:, 2:4] - w[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    u = d / L[:, None]
    group = np.arange(n)
    def root(i):
        while group[i] != i:
            i = group[i]
        return i
    for i in range(n):
        for a in (w[i, :2], w[i, 2:4]):
            v = a - w[:, :2]
            t = (v * u).sum(1)
            off = np.abs(v[:, 0] * u[:, 1] - v[:, 1] * u[:, 0])
            reach = np.where(off < 0.3 * ppf, 8 * ppf, 1.5 * ppf)       # across a door, or at a corner
            for j in np.nonzero((off < w[:, 4] / 2 + 1.2 * ppf) & (t > -reach) & (t < L + reach))[0]:
                a_, b_ = root(i), root(j)
                if a_ != b_:
                    group[a_] = b_
    return np.array([root(i) for i in range(n)], int)


def _again(one, two, ppf):
    """Whether the second plan is the first one drawn again beside or below it."""
    def table(w):
        d = np.abs(w[:, 2:4] - w[:, :2])
        return np.c_[(w[:, :2] + w[:, 2:4]) / 2, d]
    a, b = table(one), table(two)
    a, b = a[np.hypot(a[:, 2], a[:, 3]) > 3 * ppf], b[np.hypot(b[:, 2], b[:, 3]) > 3 * ppf]
    if min(len(a), len(b)) < 5:
        return False
    i, j = np.nonzero(np.abs(a[:, None, 2:] - b[None, :, 2:]).max(2) < 0.5 * ppf)
    if not len(i):
        return False
    shift = np.round((b[j, :2] - a[i, :2]) / ppf)
    _, n = np.unique(shift, axis=0, return_counts=True)
    best = np.unique(shift, axis=0)[n.argmax()]
    hit = np.abs(shift - best).max(1) <= 1
    if len(set(i[hit])) < 4:
        return False
    A, B = np.hypot(a[:, 2], a[:, 3]), np.hypot(b[:, 2], b[:, 3])
    return max(A[list(set(i[hit]))].sum() / A.sum(), B[list(set(j[hit]))].sum() / B.sum()) >= 0.45


def corners(w, ppf):
    """Two walls that end at the same corner run on to where their centerlines cross: faces alone stop short of it."""
    w = np.array(w, float).reshape(-1, 5)
    if len(w) < 2 or len(w) > 4000:
        return w
    d = w[:, 2:4] - w[:, :2]
    L = np.hypot(d[:, 0], d[:, 1])
    u, out = d / L[:, None], w.copy()
    E = np.concatenate([w[:, :2], w[:, 2:4]])
    n = len(w)
    for i in range(n):
        for side in (0, 1):
            e = E[i + side * n]
            near = np.nonzero(np.hypot(*(E - e).T) < (w[i, 4] + np.r_[w[:, 4], w[:, 4]]) * 0.75 + 0.1 * ppf)[0]
            for j in near:
                k = j % n
                x = u[i, 0] * u[k, 1] - u[i, 1] * u[k, 0]
                if k == i or abs(x) < 0.3:
                    continue
                v = w[k, :2] - e
                t = (v[0] * u[k, 1] - v[1] * u[k, 0]) / x * (1 if side else -1)       # how far past its end the lines cross
                if 0 < t <= w[k, 4] / abs(x) * 0.5 + 0.1 * ppf:
                    out[i, 2 * side:2 * side + 2] = e + u[i] * t * (1 if side else -1)
                    break
    return out


# ---------------- walls drawn another way ----------------
def _style(d):
    c = d.get("color")
    return (round(d.get("width") or 0, 1), tuple(round(v, 1) for v in c) if c else None, d.get("dashes") or "[] 0")


def single_lines(drawings, words, ppf):
    """Walls drawn as one line each. The sheet has to say so: a short sample of the line beside the words "partition" or
    "wall" in its legend. Every solid line of the same pen is then a wall. [(x0, y0, x1, y1, code)]"""
    keys = [q for q in text_lines(words) if re.search(r"\b(PARTITIONS?|WALLS?|CENTER\s?LINE)\b", q[4], re.I) and len(q[4]) < 60]
    if not keys:
        return []
    ones = [(d, d["items"][0]) for d in drawings if d.get("type") == "s" and len(d["items"]) == 1 and d["items"][0][0] == "l"]
    styles = {}
    flat = [(min(it[1].x, it[2].x), max(it[1].x, it[2].x), it[1].y) for d in drawings for it in d["items"] if it[0] == "l" and abs(it[1].y - it[2].y) < 0.5]
    flat += [(it[1].x0, it[1].x1, y) for d in drawings for it in d["items"] if it[0] == "re" for y in (it[1].y0, it[1].y1)]
    flat = np.array(flat, float).reshape(-1, 3)
    for d, it in ones:
        a, b = it[1], it[2]
        L = abs(b.x - a.x)
        if abs(b.y - a.y) > 0.5 or not 12 <= L <= 90 or (d.get("dashes") or "[] 0") != "[] 0":
            continue
        for x0, y0, x1, y1, t in keys:
            if 0 < x0 - max(a.x, b.x) < 40 and y0 - 2 <= a.y <= y1 + 2:
                x, X = min(a.x, b.x), max(a.x, b.x)
                mates = (np.abs(flat[:, 2] - a.y) > 0.5) & (np.abs(flat[:, 2] - a.y) < 14) & (np.minimum(flat[:, 1], X) - np.maximum(flat[:, 0], x) > 0.5 * (X - x))
                dash = (np.abs(flat[:, 2] - a.y) <= 0.5) & (np.maximum(flat[:, 0] - X, x - flat[:, 1]) > 0) & (np.maximum(flat[:, 0] - X, x - flat[:, 1]) < 30)
                if mates.any() or dash.any():         # one dash of several, or the edge of a box or of a double line
                    continue
                styles[_style(d)] = ("EXISTING" if re.search(r"EXIST|REMAIN|\bEX\b", t, re.I) and not re.search(r"\bNEW\b", t, re.I)
                                     else None if re.search(r"DEMO|REMOVE", t, re.I) else "PART-362-2S", d)
    out = []
    if not styles:
        return out
    # a sample in a legend stands by itself; a line that joins another one is the arrow from a note
    tips = np.array([(p.x, p.y) for d in drawings for it in d["items"] if it[0] == "l" for p in it[1:3]], float).reshape(-1, 2)
    def free(d):
        return all((np.hypot(*(tips - (p.x, p.y)).T) < 1.5).sum() <= 1 for p in d["items"][0][1:3])
    styles = {k: v for k, v in styles.items() if free(v[1])}
    for st, (code, sample) in styles.items():
        got = [it for d, it in ones if d is not sample and _style(d) == st and np.hypot(it[2].x - it[1].x, it[2].y - it[1].y) >= 1.5 * ppf]
        usual = [(d.get("width") or 0) for d, _ in ones]
        # the pen has to be heavier than most lines, or a color of its own, to be told from the rest
        color = st[1] and max(st[1]) - min(st[1]) > 0.2
        if code and got and (color or st[0] >= 1.5 * np.median(usual)):
            out += [(it[1].x, it[1].y, it[2].x, it[2].y, code) for it in got]
    return out


def undash(segs, ppf):
    """Dashed lines drawn dash by dash, each run as one line: (rows, whether each row was a run of dashes)."""
    out = []
    for u, g in directions(segs):
        n = np.array([-u[1], u[0]])
        q = segs[g]
        c, a, b = q[:, :2] @ n, q[:, :2] @ u, q[:, 2:4] @ u
        a, b = np.minimum(a, b), np.maximum(a, b)
        key = np.round(c / (0.06 * ppf))
        for k in np.unique(key):
            i = np.nonzero(key == k)[0]
            i = i[np.argsort(a[i])]
            run = [i[0]]
            for j in list(i[1:]) + [None]:
                if j is not None:
                    gap = a[j] - b[run[-1]]
                    if 0.05 * ppf < gap < 1.2 * max(b[run[-1]] - a[run[-1]], b[j] - a[j]) and gap < 1.5 * ppf:
                        run.append(j)
                        continue
                if len(run) >= 4:
                    m = np.mean(c[run])
                    out.append((*(n * m + u * a[run[0]]), *(n * m + u * b[run[-1]])))
                if j is not None:
                    run = [j]
    return np.array(out, float).reshape(-1, 4)


def foundation(segs, ppf):
    """Foundation walls under a slab are drawn as two dashed lines of a heavy pen: rows of centerlines, up to 3 ft thick.
    segs: x0, y0, x1, y1, pen width."""
    pen, L = np.round(segs[:, 4], 1), np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    runs = np.zeros((0, 4))
    for w in sorted(set(pen.tolist()), reverse=True):
        r = undash(segs[(pen == w) & (L < 4 * ppf), :4], ppf)
        if (np.hypot(r[:, 2] - r[:, 0], r[:, 3] - r[:, 1]) > 5 * ppf).sum() >= 4:
            runs = r
            break
    out = []
    for u, g in directions(runs) if len(runs) else []:
        n = np.array([-u[1], u[0]])
        F = faces(runs[g], u, ppf)
        for c, a, b, t in geometry._pair_walls([tuple(f) for f in F], 6 / 12 * ppf, 3 * ppf, 2 * ppf):
            out.append((*(n * c + u * a), *(n * c + u * b), t))
    return corners(out, ppf)


def as_walls(w, ppf, min_ft=1.5, code=None):
    """Rows of centerlines as the walls the takeoff keeps. Walls at an angle have o "x" and their two ends in p."""
    out = []
    for x0, y0, x1, y1, t in np.asarray(w).tolist():
        ft, t_in = float(np.hypot(x1 - x0, y1 - y0)) / ppf, t / ppf * 12
        c = code or geometry.wall_type(max(t_in, 3.5))
        if ft < min_ft or not c:
            continue
        r = {"len_ft": round(ft, 2), "thick_in": round(t_in, 2), "code": c}
        if abs(y1 - y0) <= 0.02 * ft * ppf:
            r = {"o": "h", "c": (y0 + y1) / 2, "a": min(x0, x1), "b": max(x0, x1), **r}
        elif abs(x1 - x0) <= 0.02 * ft * ppf:
            r = {"o": "v", "c": (x0 + x1) / 2, "a": min(y0, y1), "b": max(y0, y1), **r}
        else:
            r = {"o": "x", "p": [[round(x0, 2), round(y0, 2)], [round(x1, 2), round(y1, 2)]], **r}
        out.append(r)
    return out


def read_plan(drawings, page_rect, ppf, exclude=(), words=(), printed=1.0, before=None, scan=False):
    """The walls of a sheet and what to say about them: (walls, notes, points per foot of the plan). Each drawing on the
    sheet is measured at the scale under its own title; elevations, sections, details, key plans, the title block and a
    plan drawn a second time are left out. printed: the size of the print against the size it was drawn at. before: a list
    that takes the walls of a plan of the same floor as it is now, drawn beside the new one. scan: the lines come from a
    picture (app/scanlines.py)."""
    notes = []
    m = scan and load(SCANS) or load()
    if not m:
        return geometry.detect_walls(drawings, page_rect, ppf, exclude), notes, ppf
    # a scan reader can take a whole drawing for one huge letter
    words = [w for w in words if min(w[2] - w[0], w[3] - w[1]) <= 48]
    whole = drawings
    said = words
    if scan:                    # what a scan reader makes of windows, stairs and hatching is not writing, and would hide them
        words = [w for w in words if SPELLED.match(w[4]) and sum(c.isalnum() for c in w[4]) >= 0.7 * len(w[4])]
    if words:
        kept = _roomsense().without_letters(drawings, words)
        if scan:                # a line longer than any letter stays
            held = {id(d) for d in kept}
            kept = [d for d in drawings if id(d) in held or max(d["rect"].width, d["rect"].height) > 2.5 * ppf]
        drawings = kept
    vs = [{**v, "ppf": ppf if v.get("loose") else v["ppf"] and v["ppf"] * printed} for v in views(said)]
    top = max([v["rank"] for v in vs], default=1)
    scales = sorted({v["ppf"] for v in vs if v["rank"] == top and v["ppf"] and top}) or [ppf]
    if not vs or not any(abs(q / ppf - 1) < 0.01 for v in vs for q in [v["ppf"] or 0]):
        vs, scales = [], [ppf]          # a scale set by hand, or notes that are not under titles: the whole sheet is one drawing
    if vs and top == 0:
        return [], ["No walls measured: the drawings on this sheet are elevations, sections or details."], ppf
    edge = None
    got = []
    for q in scales:
        segs = np.array(geometry._segments(drawings, page_rect, q, exclude), float).reshape(-1, 5)
        if not len(segs):
            continue
        if edge is None:
            edge = title_block(segs, page_rect)
        mid = (segs[:, :2] + segs[:, 2:4]) / 2
        segs = segs[mid[:, 0] < edge]
        segs = no_dimensions(segs[~ticked(segs, q)], words, q)
        w = read(segs, q, m, fills=fill_boxes(drawings, q))
        w = np.concatenate([w, by_pen(segs, q, m, w)])
        box = by_box(drawings, q)
        w = np.concatenate([w, _missing(box[box[:, 0] < edge], w[w[:, 4] < q], q)])
        w = np.concatenate([w, _missing(by_pairs(segs, q, w), w[w[:, 4] < q], q)])
        if scan:
            w = _solid(w, fill_boxes([d for d in drawings if d["rect"].x0 < edge], q), segs, q)
        w = w[~_beside(w, q)]
        w = np.concatenate([w, by_gray(drawings, page_rect, q, m, w, edge, exclude)])
        layered = None if scan else cadlayers.put(w, drawings, page_rect, q, edge, exclude)
        if layered:
            w = layered[0]
            if max(layered[1:]) >= 5 and not any(n.startswith("Wall layers") for n in notes):
                notes.append(f"Wall layers: the file still says which lines were drawn as walls. That added {layered[1]:,.0f} ft of wall and left out {layered[2]:,.0f} ft of lines drawn as something else.")
        at = view_of_groups(vs, w, q)
        keep = ~_on_words(w, words)
        if vs:
            good = np.array([v["rank"] == top and v["ppf"] is not None and abs(v["ppf"] / q - 1) < 0.01 for v in vs] + [top > 0 and (len(vs) == 1 or all(v.get("loose") for v in vs if v["rank"] == top))])          # a title can stand over its drawing
            keep &= good[at]
            if len(vs) == 1 and (keep & (at == 0)).sum() > (0.5 * keep.sum() if vs[0].get("loose") else 0):       # walls over the one title: what lies under it is notes
                keep &= at == 0
        w, at = w[keep], at[keep]
        lone = _hatched(w, q) | _alone(w, q, 14.0 if scan else 8.0) | _lot_lines(w, q) | _note_boxes(w, words)
        w, at = w[~lone], at[~lone]
        if len(w):                      # frames down the right edge, beside the drawing
            size, g = np.hypot(w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]), _groups(w, q)
            aside = np.minimum(w[:, 0], w[:, 2]) > 0.86 * page_rect.width
            under = np.minimum(w[:, 1], w[:, 3]) > 0.855 * page_rect.height        # and along the bottom
            off = np.array([aside[g == k].all() or under[g == k].all() for k in g])
            if size[off].sum() < 0.45 * size.sum():
                w, at = w[~off], at[~off]
        got += [(k, q, w[at == k]) for k in sorted(set(at.tolist()))]
    size = {k: np.hypot(w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]).sum() / q for k, q, w in got}
    title = {k: vs[k]["title"] if vs and k >= 0 else "" for k in size}
    was = {k for k in size if WAS.search(title[k]) and not NOW.search(title[k])}
    for k in sorted(was):           # what was there before, drawn beside the plan of the same floor as it will be
        floor = lambda t: set(map(str.upper, STORY.findall(t)))
        new = [j for j in size if j not in was and title[j] and floor(title[j]) == floor(title[k]) and size[j] > 0.3 * size[k] and size[j] > 0]
        if new:
            if before is not None:
                before += [x for g in got if g[0] == k for x in as_walls(corners(g[2], g[1]), g[1], min_ft=1.0)]
            got = [g for g in got if g[0] != k]
            notes.append(f"{title[k]} is not measured, because {title[new[0]]} beside it shows the same floor as it will be.")
    kept = []
    for k, q, w in sorted(got, key=lambda g: -np.hypot(g[2][:, 2] - g[2][:, 0], g[2][:, 3] - g[2][:, 1]).sum() / g[1]):
        name = vs[k]["title"] if vs and k >= 0 else ""
        twin = next((p for p in kept if p[0] >= 0 and k >= 0 and abs(p[1] / q - 1) < 0.01 and _again(p[2], w, q)
                     and not (set(map(str.upper, STORY.findall(name))) ^ set(map(str.upper, STORY.findall(vs[p[0]]["title"]))))), None)
        if twin:
            notes.append(f"{name or 'One drawing'} shows the same walls as {vs[twin[0]]['title'] or 'the other plan'}, so they are counted once.")
        else:
            kept.append((k, q, w))
    walls = [x for _, q, w in kept for x in as_walls(corners(w, q), q, min_ft=1.0)]
    main = kept[0][1] if kept else scales[0]
    lone = single_lines(drawings, words, main)
    if sum(np.hypot(q[2] - q[0], q[3] - q[1]) for q in lone) / main > 2 * sum(w["len_ft"] for w in walls if w["code"] != "EXISTING"):
        walls = [w for w in walls if w["code"] == "EXISTING"]
        for x0, y0, x1, y1, code in lone:
            walls += as_walls([(x0, y0, x1, y1, 4.875 / 12 * main)], main, code=code)
        notes.append("This plan draws each wall as one line, as its legend says. They were measured along that line and taken as 4 7/8 in. partitions, because the drawing gives no thickness.")
    plain = any(k >= 0 and vs and not re.search("FOUNDATION", vs[k]["title"], re.I) for k, _, _ in kept)       # another plan on the sheet has the walls
    if not plain and any(v["rank"] == top and re.search("FOUNDATION", v["title"], re.I) for v in vs):
        segs = np.array(geometry._segments(whole, page_rect, main, exclude), float).reshape(-1, 5)
        w = foundation(segs, main)
        if len(w):
            at = view_of(vs, (w[:, 0] + w[:, 2]) / 2, (w[:, 1] + w[:, 3]) / 2)
            w = w[[k >= 0 and vs[k]["rank"] == top and w_[0] < title_block(segs, page_rect) for k, w_ in zip(at, w)]]
        if len(w):
            walls = as_walls(w, main, code="EXISTING")
            notes.append("The dashed lines on this foundation plan were measured as foundation walls. They are listed with the walls that are not priced.")
    gray_pen(walls, drawings, page_rect, main)
    return walls, notes, main


def _roomsense():
    try:
        import roomsense
    except ImportError:
        from app import roomsense
    return roomsense


def once(walls, ppf):
    """Drawings often hold the same line several times over. One wall in one place is counted once."""
    out, near = [], 0.1 * ppf
    at = lambda w: [v for q in w["p"] for v in q] if w["o"] == "x" else [w["c"], w["a"], w["b"]]
    for w in walls:
        if not any(q["o"] == w["o"] and all(abs(u - v) < near for u, v in zip(at(q), at(w))) for q in out):
            out.append(w)
    return out
