"""Retaining walls drawn as thin closed shapes on a plan (the outline of a wide line, filled or not), and the names that point at them.

  strips(page, labels, ppf)   [{length, width, segs, names}]: every such shape that wall names stand near or point at
  assign(rw, lengths)         {wall: its shape} on one sheet

A CAD plot turns a wall drawn as a wide line into one closed shape around it, bends and end returns included. Such a shape has one
length and one width, so it is followed end to end here: its middle line is the wall. Sidewalks and roads are shapes like that too,
which is why only shapes a wall can be as thick as are kept.
"""
import math
import re

import numpy as np

import wallenv

THICK = (0.4, 4.5)      # ft: a curb wall to a large block; a sidewalk is wider
SAME = 0.05             # a shape this close to the length on the schedule is the wall
ABOUT = 0.20            # up to this far off it is still the wall when the name points at it, and the difference is asked about


def _flat(items):
    """The points around one drawn path when it is a single line without a break, else None."""
    if len(items) == 1 and items[0][0] in ("re", "qu"):                # a straight wall is one box
        b = items[0][1]
        c = [b.tl, b.tr, b.br, b.bl, b.tl] if items[0][0] == "re" else [b.ul, b.ur, b.lr, b.ll, b.ul]
        return [(p.x, p.y) for p in c]
    P = []
    for it in items:
        if it[0] == "l":
            q = [(it[1].x, it[1].y), (it[2].x, it[2].y)]
        elif it[0] == "c":
            a, b, c, d = it[1:5]
            q = [((1 - t) ** 3 * a.x + 3 * (1 - t) ** 2 * t * b.x + 3 * (1 - t) * t * t * c.x + t ** 3 * d.x,
                  (1 - t) ** 3 * a.y + 3 * (1 - t) ** 2 * t * b.y + 3 * (1 - t) * t * t * c.y + t ** 3 * d.y) for t in (0, 0.2, 0.4, 0.6, 0.8, 1)]
        else:
            return None
        if P and math.hypot(P[-1][0] - q[0][0], P[-1][1] - q[0][1]) > 1.5:
            return None
        P += q if not P else q[1:]
    return P


def middle(P, ppf=0):
    """(middle line, width, length) of a closed shape that is one long strip, else None. The two ends of a strip are the points from which
    walking both ways around the outline keeps the walkers one width apart. With a scale, shapes no wall can be are dropped at once."""
    P = np.array(P, float)
    if len(P) < 5 or math.hypot(*(P[0] - P[-1])) > 1.5:
        return None
    step = np.hypot(*np.diff(P, axis=0).T)
    around = float(step.sum())
    x, y = P[:-1].T
    x1, y1 = P[1:].T
    area = abs(float((x * y1 - x1 * y).sum())) / 2
    d = around * around / 4 - 4 * area
    if around < 20 or area <= 0 or d <= 0:
        return None
    wide = (around / 2 - math.sqrt(d)) / 2
    long = around / 2 - wide
    if long < 8 * wide or ppf and (long < 8 * ppf or not THICK[0] <= wide / ppf <= THICK[1]):
        return None
    n = 2 * max(60, min(300, int(around / 2 / max(wide, 1))))
    at = np.concatenate([[0], np.cumsum(step)])
    s = np.arange(n) * around / n
    Q = np.stack([np.interp(s, at, P[:, 0]), np.interp(s, at, P[:, 1])], 1)
    k = np.arange(1, n // 2)
    i = np.arange(n // 2)[:, None]
    apart = np.hypot(*(Q[(i + k) % n] - Q[(i - k) % n]).transpose(2, 0, 1))
    b = int(apart.mean(1).argmin())
    if apart[b].mean() > 1.9 * wide or np.quantile(apart[b], 0.9) > 3.3 * wide:      # a bend sets one walker back; sides that wander off are no strip
        return None
    mid = (Q[(b + k) % n] + Q[(b - k) % n]) / 2
    ends = [Q[b]], [Q[(b + n // 2) % n]]
    return np.concatenate([ends[0], mid, ends[1]]), wide, long


def _gap(b, Q):
    """How far a box is from the nearest of some points."""
    dx = np.maximum(np.maximum(b[0] - Q[:, 0], Q[:, 0] - b[2]), 0)
    dy = np.maximum(np.maximum(b[1] - Q[:, 1], Q[:, 1] - b[3]), 0)
    return float(np.hypot(dx, dy).min())


def _leaders(paths, labels):
    """[(where, wall)]: the far ends of the short lines that start at a wall's name."""
    ends = []
    for q in paths:
        if len(q["items"]) > 6 or q.get("color") is None:
            continue
        P = _flat(q["items"])
        if P and math.hypot(P[0][0] - P[-1][0], P[0][1] - P[-1][1]) > 2:
            ends.append((P[0], P[-1]))
    if not ends or len(ends) > 80000:
        return []
    A = np.array(ends, float)
    out = []
    for wid, bb in labels:
        tall = min(bb[2] - bb[0], bb[3] - bb[1])
        pad = max(3.0, 0.9 * tall)
        box = (bb[0] - pad, bb[1] - 0.2 * tall, bb[2] + pad, bb[3] + 0.2 * tall)
        inside = (A[:, :, 0] >= box[0]) & (A[:, :, 0] <= box[2]) & (A[:, :, 1] >= box[1]) & (A[:, :, 1] <= box[3])
        for i in np.flatnonzero(inside[:, 0] ^ inside[:, 1])[:12]:
            tip, used, near = A[i, 0 if inside[i, 1] else 1], {int(i)}, []
            for _ in range(4):                                  # a leader may be a short straight piece and then a curve
                g = np.hypot(A[:, :, 0] - tip[0], A[:, :, 1] - tip[1])
                on = [j for j in np.flatnonzero(g.min(1) < 1.0) if int(j) not in used]
                near.append(tuple(tip))
                far = [(math.hypot(*(A[j, int(g[j, 0] < g[j, 1])] - tip)), int(j)) for j in on]
                far = [x for x in far if x[0] > 1.5 * tall]
                if len(far) != 1:                                    # the arrowhead, or a crossing: the line ends here
                    break
                j = far[0][1]
                used.add(j)
                tip = A[j, int(g[j, 0] < g[j, 1])]
            out += [(t, wid) for t in {near[-1], tuple(float(v) for v in tip)}]
    return out


def strips(page, labels, ppf):
    """Shapes a wall can be, each with the wall whose name points at it (how "leader") or stands nearest to it (how "beside")."""
    labels = [(w, b) for w, b in labels if min(b[2] - b[0], b[3] - b[1]) < 60]
    if not labels or not ppf:
        return []
    paths = page.get_drawings()
    if len(paths) > 120000:
        return []
    found = []
    for q in paths:
        r = q["rect"]
        if len(q["items"]) < 4 and q["items"][0][0] not in ("re", "qu") or len(q["items"]) > 1500 or max(r.width, r.height) < 8 * ppf / 1.5:
            continue
        P = _flat(q["items"])
        m = middle(P, ppf) if P else None
        if m is None:
            continue
        line, wide, L = m
        if any(abs(L - x["L"]) < 0.02 * L and np.abs(line.mean(0) - x["line"].mean(0)).max() < 2 * wide for x in found):       # drawn twice
            continue
        found.append({"L": L, "wide": wide, "line": line})
    if not found:
        return []
    tips = _leaders(paths, labels)
    for x in found:
        line = x["line"]
        # points close enough together that a gap to them is a gap to the line
        fine = np.concatenate([np.linspace(a, b, 5)[:-1] for a, b in zip(line, line[1:])] + [line[-1:]])
        at = {}
        for (tx, ty), wid in tips:
            g = float(np.hypot(fine[:, 0] - tx, fine[:, 1] - ty).min())
            if g < x["wide"] + 2.5:
                at[wid] = min(at.get(wid, 1e9), g)
        x["at"] = at
        x["by"] = {}
        for wid, b in labels:
            x["by"][wid] = min(x["by"].get(wid, 1e9), _gap(b, fine))
    out = []
    for x in found:
        names = {w: ["beside", round(g, 1)] for w, g in x["by"].items() if g <= 60}
        names.update({w: ["leader", 0] for w in x["at"]})
        if names:
            out.append({"names": names, "length": round(x["L"] / ppf, 1), "width": round(x["wide"] / ppf, 2),
                        "segs": [[round(float(v), 1) for v in (*a, *b)] for a, b in zip(x["line"], x["line"][1:])]})
    return out


def assign(rw, lengths):
    """{wall: shape} for one sheet, each shape given once. First the shapes that have a wall's own length, the name that points at one
    before the name beside it; then a shape of about the right length that a name still without one points at or touches."""
    S = (rw or {}).get("strips") or []
    got, used = {}, set()
    for limit, touch in ((SAME, 60), (ABOUT, 15)):
        pairs = sorted((how != "leader", away, abs(x["length"] / lengths[w] - 1), w, i) for i, x in enumerate(S) if i not in used
                       for w, (how, away) in x["names"].items() if w not in got and lengths.get(w) and away <= touch and abs(x["length"] / lengths[w] - 1) <= limit)
        for _, _, _, w, i in pairs:
            if w not in got and i not in used:
                got[w] = S[i]
                used.add(i)
    return got


def alone(rw):
    """{wall: shape} on a sheet whose walls have no length anywhere: only where one name and one shape go together both ways."""
    S = (rw or {}).get("strips") or []
    best = {}
    for i, x in enumerate(S):
        near = [w for w, (how, away) in x["names"].items() if how == "leader"] or [w for w, (how, away) in x["names"].items() if away < 15]
        if len(near) == 1:
            best.setdefault(near[0], []).append(i)
    return {w: S[i[0]] for w, i in best.items() if len(i) == 1}


# ---------------- walls between a BEGIN and an END label, and wall faces drawn by station and elevation ----------------

def _strokes(paths, solid=False):
    """[(width, points)] of the drawn lines, a path with breaks as several."""
    out = []
    for q in paths:
        if q.get("color") is None or len(q["items"]) > 400 or solid and (q.get("dashes") or "[] 0") != "[] 0":
            continue
        cur = []
        for it in q["items"]:
            P = _flat([it])
            if P is None:
                cur = []
                continue
            if cur and math.hypot(cur[-1][0] - P[0][0], cur[-1][1] - P[0][1]) < 0.5:
                cur += P[1:]
            else:
                cur = list(P)
                out.append((round(q.get("width") or 0, 2), cur))
    return out


def _heavier(strokes):
    """The line weight that half of the drawn length is at or under."""
    size = {}
    for w, P in strokes:
        size[w] = size.get(w, 0) + sum(map(math.dist, P, P[1:]))
    half, acc = sum(size.values()) / 2, 0
    for w in sorted(size):
        acc += size[w]
        if acc >= half:
            return w
    return 0


def _route(lines, a, b):
    """The way along heavy lines from one point to another, when it is not a long detour: [(x, y)]."""
    import heapq
    node = {}

    def key(p):
        cx, cy = round(p[0] / 2), round(p[1] / 2)
        for dx in (0, -1, 1):
            for dy in (0, -1, 1):
                k = node.get((cx + dx, cy + dy))
                if k and math.dist(k, p) < 2:
                    return k
        node[(cx, cy)] = p
        return p
    way = {}
    for P in lines:
        u, v = key(P[0]), key(P[-1])
        L = sum(map(math.dist, P, P[1:]))
        if u != v:
            way.setdefault(u, []).append((v, L, P))
            way.setdefault(v, []).append((u, L, P[::-1]))
    near = lambda p: sorted((math.dist(k, p), k) for k in way if math.dist(k, p) < 9)[:3]
    ends = {k for _, k in near(b)}
    straight = math.dist(a, b)
    heap, seen = [(d, k, ()) for d, k in near(a)], set()
    heapq.heapify(heap)
    while heap:
        d, k, trail = heapq.heappop(heap)
        if k in seen:
            continue
        seen.add(k)
        if k in ends and trail:
            out = []
            for P in trail:
                out += P if not out else P[1:]
            return out
        for v, L, P in way.get(k, ()):
            if v not in seen and d + L <= 1.6 * straight + 20:
                heapq.heappush(heap, (d + L, v, trail + (P,)))
    return []


def _turned(page, dx, dy):
    """Lettering written along one direction, seen with that direction level: [(box, text)], and the function that turns a point the same way."""
    turn = lambda p: (p[0] * dx + p[1] * dy, p[1] * dx - p[0] * dy)
    words = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            if l["dir"][0] * dx + l["dir"][1] * dy < 0.9998 or not l["spans"]:
                continue
            x0, y0, x1, y1 = l["bbox"]
            h = max(s["size"] for s in l["spans"])
            long = x1 - x0 if abs(dy) < 0.02 else (x1 - x0 - h * abs(dy)) / abs(dx)
            x, y = turn(l["spans"][0]["origin"])
            words.append(((x0, y0, x1, y1) if abs(dy) < 0.02 else (x, y - 0.8 * h, x + long, y + 0.2 * h), "".join(s["text"] for s in l["spans"])))
    return words, (turn if abs(dy) >= 0.02 else lambda p: p)


def _row(heavy, u, v):
    """The wall drawn as a row of panels between two points: heavy lines the same way, one after another, that together cover most of the way."""
    L = math.dist(u, v)
    ux, uy = (v[0] - u[0]) / L, (v[1] - u[1]) / L
    rows = {}
    for P in heavy:
        for p, q in zip(P, P[1:]):
            a, b = sorted(((r[0] - u[0]) * ux + (r[1] - u[1]) * uy for r in (p, q)))
            off = [(r[1] - u[1]) * ux - (r[0] - u[0]) * uy for r in (p, q)]
            if b - a > 0.05 * L and abs(off[0] - off[1]) < 1 and abs(off[0]) < 0.06 * L and a > -0.05 * L and b < 1.05 * L:
                rows.setdefault(round(off[0]), []).append((a, b))
    for off in sorted(rows, key=abs):
        far = done = 0
        for a, b in sorted(rows[off]):
            done += max(0, min(b, L) - max(a, far))
            far = max(far, b)
        if done > 0.8 * L:
            return [(p[0] - uy * off, p[1] + ux * off) for p in (u, v)]
    return []


def between(page, find_ids, drawn=(), only=None):
    """Walls whose two ends are labeled: [{id, segs}]. The label (BEGIN WALL NO. 2, END WALL NO. 2) stands on a line that leads to the
    end of the wall, and the wall is the heavy line from one end to the other. Works on a drawing that has no scale, and on slanted labels.
    drawn: the faces found on the sheet; their outline is not the wall's line on the plan.
    only: the id of the sheet's one wall, for labels that give the wall no number (BEGIN PROPOSED RETAINING WALL)."""
    ways = {}
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"])
            if abs(l["dir"][0]) > 0.1 and _end_of(t, find_ids, only):
                ways.setdefault((round(l["dir"][0], 2), round(l["dir"][1], 2)), l["dir"])
    if not ways or len(ways) > 6:
        return []
    strokes, tips = _strokes(page.get_drawings()), {}
    for dx, dy in ways.values():
        words, turn = _turned(page, dx, dy)
        rises = [b for b, t in words if wallenv.ELEV.match(t)]          # an elevation under the label: that is the wall seen from the front
        front = lambda b: any(-2 < e[1] - b[1] < 4 * (b[3] - b[1]) and min(b[2], e[2]) - max(b[0], e[0]) > 0 for e in rises)
        named = [(i, *e) for i, (b, t) in enumerate(words) for e in [_end_of(t, find_ids, only)] if e and not front(b)]
        upright = [P for _, P in strokes if len(P) == 2 and math.dist(*P) > 15]
        for _, P in strokes:
            if not 2 <= len(P) <= 4:
                continue
            for Q in (P, P[::-1]):
                (x0, y0), (x1, y1) = turn(Q[0]), turn(Q[1])
                if abs(y1 - y0) > 1 or abs(x1 - x0) < 40 or len(P) > 2 and abs(turn(Q[-1])[1] - y0) < 5:
                    continue
                lo, hi, floor = min(x0, x1), max(x0, x1), y0
                found = []
                for _ in range(5):                                   # the lines of lettering standing on it, one above another
                    on = [(i, b) for i, (b, t) in enumerate(words) if -5 < floor - b[3] < 0.8 * (b[3] - b[1]) and min(hi, b[2]) - max(lo, b[0]) > 0.6 * (b[2] - b[0])]
                    if not on:
                        break
                    found += [(wid, kind) for i, kind, wid in named if any(i == j for j, _ in on)]
                    floor = min(b[1] for _, b in on)
                if not found:
                    continue
                tip = Q[-1]
                if len(P) == 2:                                      # the line stops at one that runs down to the end of the wall
                    down = [R[k] for R in upright for k in (0, 1) if abs(turn(R[0])[0] - turn(R[1])[0]) < 1 and abs(turn(R[0])[0] - x1) < 1.5
                            and min(turn(R[0])[1], turn(R[1])[1]) - 1 <= y1 <= max(turn(R[0])[1], turn(R[1])[1]) + 1 and abs(turn(R[k])[1] - y1) > 15]
                    if not down:
                        continue
                    tip = max(down, key=lambda p: abs(turn(p)[1] - y1))
                for f in found:
                    tips.setdefault(f, []).append(tip)
    if not tips:
        return []
    med = _heavier(strokes)
    heavy = [P for w, P in strokes if w > med]
    if len(heavy) > 20000:
        return []
    out = []
    held = [(min(x for x, _ in f["points"]) - 6, min(y for _, y in f["points"]) - 6, max(x for x, _ in f["points"]) + 6, max(y for _, y in f["points"]) + 6) for f in drawn]
    free = lambda t: not any(b[0] < t[0] < b[2] and b[1] < t[1] < b[3] for b in held)
    for wid in sorted({w for w, _ in tips}):
        a, b = ([t for t in dict.fromkeys(tips.get((wid, k), [])) if free(t)] for k in ("begin", "end"))
        if len(a) == 2 and not b:                                     # both ends called BEGIN: it happens
            a, b = a[:1], a[1:]
        for u in a:
            v = min(b, key=lambda t: math.dist(u, t), default=None)
            way = (_route(heavy, u, v) or _row(heavy, u, v)) if v and math.dist(u, v) > 4 else []
            if way:
                out.append({"id": wid, "size": round(sum(map(math.dist, way, way[1:])), 1), "segs": [[round(c, 1) for c in (*p, *q)] for p, q in zip(way, way[1:])]})
    return out


def _end_of(t, find_ids, only=None):
    """('begin' or 'end', wall) when a line of lettering marks the end of a wall; None when it does not."""
    m = re.search(r"\b(BEGIN|START|END)\b", t, re.I)
    if not m or re.search(r"\bEX(?:IST(?:ING)?)?\b\.?", t, re.I):
        return None
    found = find_ids(t, True)
    line = re.search(r"\b(?:BEGIN|START|END)\s+R?W(?:ALL)?\s*-?([A-Z]?\d{1,2}[A-Z]?)\s?-", t, re.I)
    if not found and line:                                            # -BEGIN WALL1- Sta. 14+20: the wall's own alignment
        found = ["RW-" + line.group(1).upper()]
    if not found and only and wallenv.PLAIN_END.match(t.strip()):
        found = [only]
    return ("end" if m.group(1).upper() == "END" else "begin", found[0]) if len(found) == 1 else None


def faces(page, envs):
    """Where the wall envelopes read from this sheet are drawn: [{id, points, sf, buried}]. A place counts only when nearly every station
    and elevation that was read, and the lines between them, fall on drawn lines, at one scale across and one scale up."""
    envs = [e for e in envs if len(e["points"]) >= 3]
    if not envs:
        return []
    strokes = _strokes(page.get_drawings(), True)
    med = _heavier(strokes)
    W, H = page.rect.width, page.rect.height
    out = []
    for e in envs:
        P = e["points"]
        xs = [(b[0] + b[2]) / 2 for b in e["boxes"]]
        ys = [(b[1] + b[3]) / 2 for b in e["boxes"]]
        pad = 0.06 * W
        box = (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
        grid, V = np.zeros((int(H) + 8, int(W) + 8), bool), set()
        for w, Q in strokes:
            for u, v in zip(Q, Q[1:]) if w >= med else ():
                L = math.dist(u, v)
                if L < 8 or not (box[0] < u[0] < box[2] and box[1] < u[1] < box[3] and box[0] < v[0] < box[2] and box[1] < v[1] < box[3]):
                    continue                                       # lettering is drawn in short strokes
                V |= {(round(u[0], 1), round(u[1], 1)), (round(v[0], 1), round(v[1], 1))}
                t = np.linspace(0, 1, int(L) + 2)
                gx, gy = (u[0] + t * (v[0] - u[0])).astype(int), (u[1] + t * (v[1] - u[1])).astype(int)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        grid[np.clip(gy + dy, 0, H + 7).astype(int), np.clip(gx + dx, 0, W + 7).astype(int)] = True
        if not 4 <= len(V) <= 6000:
            continue
        V = np.array(sorted(V))
        turn = np.zeros_like(grid)
        for x, y in V.astype(int):
            turn[max(0, y - 2):y + 3, max(0, x - 2):x + 3] = True
        n = len(P)
        T, B_ = np.array([(q[0], q[1]) for q in P]), np.array([(q[0], q[2]) for q in P])
        cut = lambda K, t: K[:-1] + (K[1:] - K[:-1]) * t
        M = np.concatenate([T, B_] + [cut(K, t) for K in (T, B_) for t in (0.25, 0.5, 0.75)])        # corners, then points between them
        # two far corners of the wall are tried on every pair of drawn corners, a few choices of the two: one corner may be drawn off
        spread, tall = max(xs) - min(xs), np.ptp(M[:, 1])
        best = (0, None)
        for i, j in ((0, 2 * n - 1), (0, n - 1), (n, n - 1), (n, 2 * n - 1), (0, 2 * n - 2), (n, n - 2)):
            if abs(M[i, 1] - M[j, 1]) < 0.12 * tall or best[0] > 0.97:
                continue
            for a in V[V[:, 0] < min(xs) + 0.25 * spread + 20]:
                B = V[V[:, 0] > a[0] + 0.5 * spread]
                sx = (B[:, 0] - a[0]) / (M[j, 0] - M[i, 0])
                sy = (B[:, 1] - a[1]) / (M[j, 1] - M[i, 1])
                ok = (sx > 0) & (sy < 0) & (-sy > 0.3 * sx) & (-sy < 15 * sx)
                if not ok.any():
                    continue
                sx, sy = sx[ok], sy[ok]
                X = a[0] + sx[:, None] * (M[:, 0] - M[i, 0])
                Y = a[1] + sy[:, None] * (M[:, 1] - M[i, 1])
                iy, ix = np.clip(Y, 0, H + 7).astype(int), np.clip(X, 0, W + 7).astype(int)
                hit = (grid[iy, ix].mean(1) + turn[iy[:, :2 * n], ix[:, :2 * n]].mean(1)) / 2
                k = int(hit.argmax())
                if hit[k] > best[0]:
                    best = (float(hit[k]), (X[k], Y[k]))
        if best[0] < 0.6:
            continue
        X, Y = best[1]
        room = 0.45 * float(np.median(Y[n:2 * n] - Y[:n]))
        at = [(round(float(x), 1), round(float(y), 1)) for x, y in zip(X[:2 * n], Y[:2 * n])]
        rows = (at[:n], at[n:])
        def inked(p, q):
            return sum(bool(grid[int(p[1] + t * (q[1] - p[1])), int(p[0] + t * (q[0] - p[0]))]) for t in (0, 0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 1)) / 9
        near = [[[r[k]] + [tuple(float(v) for v in c) for c in V if abs(c[0] - r[k][0]) < 4 and 0 < abs(c[1] - r[k][1]) <= max(room, 4)] for k in range(n)] for r in rows]
        for _ in range(3):                                            # an envelope is often not quite to scale: go to the corners the lines are drawn to
            for r, some, other in ((rows[0], near[0], rows[1]), (rows[1], near[1], rows[0])):
                for k in range(n):
                    beside = [r[m] for m in (k - 1, k + 1) if 0 <= m < n]
                    y0 = at[k if r is rows[0] else k + n][1]
                    r[k] = max((c for c in some[k] if P[k][3] < 0.01 or math.dist(c, other[k]) > 3 or c == r[k]),
                               key=lambda c: (round(sum(inked(c, q) for q in beside), 2), bool(turn[int(c[1]), int(c[0])]), -abs(c[1] - y0)))
        if sum(inked(p, q) for r in rows for p, q in zip(r, r[1:])) < 0.93 * (2 * n - 2):
            continue
        ring = rows[0] + rows[1][::-1]
        sf = sum((p[3] + q[3]) / 2 * (q[0] - p[0]) for p, q in zip(P, P[1:]))
        out.append({"id": e["id"], "points": ring, "sf": round(sf), "buried": bool(e.get("buried"))})
    return out
