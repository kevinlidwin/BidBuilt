"""The plan of the house as it is, kept as a tracing. oldwalls lays the walls read from one plan over the walls read from the
other. Where the existing plan is a picture, or its walls were read only in part, too few of them are there to meet. So the
long lines of that drawing are kept as well, and a wall on the new plan stands there already when both of its faces fall on
a line of the old one."""
import base64
import zlib

import numpy as np

K = 8                   # dots to the foot
AROUND = 6              # feet kept around the walls that were read
FIT, CLEAR = 0.35, 1.25  # share of all walls that must fall on lines, and how much better than in the next best place
LOW, PLAIN = 0.25, 1.6    # a poorer fit counts where no other place comes near it
SURE = 0.8              # with this share there the next best place does not matter: a hatch can repeat the same lines a foot away
HERE, OFF = 0.15, 1.3   # a poor fit counts too where it is best with both plans in the same place on their sheets
LEAST = 30              # feet of wall below which a fit can be chance


def _lines(page, box, ppf):
    """The lines 0.8 ft or longer that run across and up inside the box: two pictures of 0 and 1, K dots to the foot."""
    import pymupdf
    from scipy import ndimage
    f = min(4, max(1, round(2 * ppf / (2 * K))))        # about two dots to the point, so that a thin line stays dark
    z = 2 * K * f / ppf
    x = page.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=box, colorspace=pymupdf.csGRAY, alpha=False)
    h, w = x.height // f, x.width // f
    px = np.frombuffer(x.samples, np.uint8).reshape(x.height, x.stride)[:h * f, :w * f].reshape(h, f, w, f).min((1, 3))
    dark = (px < 150).view(np.uint8)
    n, out = int(1.6 * K), []
    for run, across in (((1, n), (5, 1)), ((n, 1), (1, 5))):
        m = ndimage.maximum_filter(ndimage.minimum_filter(dark, size=run), size=run)
        m = m & (1 - ndimage.minimum_filter(m, size=across))        # of a filled wall only the two faces
        h, w = m.shape[0] // 2, m.shape[1] // 2
        m = m[:h * 2, :w * 2].reshape(h, 2, w, 2).max((1, 3))
        out.append(m & ~_boards(m, len(out)))
    return out


def _boards(m, axis):
    """Where five or more lines lie side by side within 2.5 ft: siding, roofing, decking or stairs, not the faces of walls."""
    first = m.copy()
    first[(slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))] &= 1 - (m[:-1] if axis == 0 else m[:, :-1])
    n = int(2.5 * K)
    c = np.concatenate([np.zeros_like(first.take([0], axis), int), first.cumsum(axis, dtype=int)], axis)
    at, last = np.arange(m.shape[axis]), m.shape[axis]
    span = lambda a, b: c.take(np.clip(at + b, 0, last), axis) - c.take(np.clip(at + a, 0, last), axis)
    return (span(-n, 1) >= 5) | (span(-1, n) >= 5)


def keep(page, s):
    """Keeps the lines of every drawing on the sheet that shows a floor of the house as it is. Runs when the sheet is read."""
    import oldwalls
    import pymupdf
    import woodwalls
    s.pop("under", None)
    got = []
    for _, floors, walls, ppf, beside in oldwalls._as_it_is([{**s, "as_is": True} if woodwalls.AS_IS.match(s.get("sheet_no") or "") else s]):
        P = np.concatenate([np.array(oldwalls._ends(w)) for w in walls])
        box = pymupdf.Rect(*(P.min(0) - AROUND * ppf), *(P.max(0) + AROUND * ppf)) & page.rect
        if box.is_empty or max(box.width, box.height) > 400 * ppf:
            continue
        a, b = _lines(page, box, ppf)
        bits = zlib.compress(np.packbits(np.stack([a, b])).tobytes(), 9)
        got.append({"floors": sorted(floors), "size": list(a.shape), "at": [round(box.x0, 1), round(box.y0, 1), round(ppf, 3)], "bits": base64.b64encode(bits).decode()})
    if got:
        s["under"] = got


def _open(u):
    h, w = u["size"]
    return np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(u["bits"])), np.uint8))[:2 * h * w].reshape(2, h, w)


def _lay(walls, ppf, lines):
    """The walls slid over the lines to where most of them have both faces on one: (share there, share in the next best place,
    {wall: [True for each foot that is there]}, how far they were slid in dots), or None with too little wall."""
    from scipy import ndimage
    from scipy.fft import next_fast_len
    import oldwalls
    Q, at = [], []
    for i, w in enumerate(walls):
        if w["o"] not in "hv":
            continue
        a, b = oldwalls._ends(w)
        n = max(1, int(round(w["len_ft"])))
        for t in np.linspace(0, 1, 3 * n + 1)[:-1] + 0.5 / (3 * n):
            Q.append((i, "hv".index(w["o"]), int(round(w["thick_in"] / 24 * K))))
            at.append((a + (b - a) * t) / ppf * K)
    if len(Q) < 3 * LEAST:
        return None
    Q, P = np.array(Q), np.array(at)
    low = P.min(0)
    P = np.round(P - low).astype(int)
    H, W = lines.shape[1:]
    size = [next_fast_len(int(H + P[:, 1].max() + 1), real=True), next_fast_len(int(W + P[:, 0].max() + 1), real=True)]
    if max(size) > 6000:
        return None
    ft = [(Q[:, 1] == o).sum() for o in (0, 1)]
    if min(ft) < 3 * LEAST / 4:         # all walls run one way: they could be slid along
        return None
    sums, both = [0, 0], {}
    for o, t in {(int(q[1]), int(q[2])) for q in Q}:
        F = ndimage.maximum_filter(lines[o], size=3)
        g = np.zeros_like(F)
        if 2 * t < F.shape[o]:
            if o == 0:
                g[t:H - t] = F[2 * t:] & F[:H - 2 * t]
            else:
                g[:, t:W - t] = F[:, 2 * t:] & F[:, :W - 2 * t]
        both[o, t] = g
        X = np.zeros(size)
        mine = (Q[:, 1] == o) & (Q[:, 2] == t)
        np.add.at(X, (P[mine, 1], P[mine, 0]), 1)
        sums[o] = sums[o] + np.fft.rfft2(g, s=size) * np.conj(np.fft.rfft2(X))
    # walls that run across and walls that run up must both fit: along one long wall alone a plan could slide
    c = np.sqrt(np.prod([np.clip(np.fft.irfft2(q, s=size) / n, 0, None) for q, n in zip(sums, ft)], axis=0))
    y, x = (int(v) for v in np.unravel_index(int(c.argmax()), c.shape))
    top, r = c[y, x], int(1.5 * K)
    c[np.ix_(np.arange(y - r, y + r + 1) % size[0], np.arange(x - r, x + r + 1) % size[1])] = 0
    y, x = y - size[0] if y > H else y, x - size[1] if x > W else x
    hit = np.zeros(len(Q), bool)
    for n, ((_, o, t), (px, py)) in enumerate(zip(Q.tolist(), (P + [x, y]).tolist())):
        hit[n] = 0 <= py < H and 0 <= px < W and both[o, t][py, px]
    feet = {i: (hit[Q[:, 0] == i].reshape(-1, 3).sum(1) >= 2).tolist() for i in set(Q[:, 0].tolist())}
    return float(top), float(c.max()), feet, (x - low[0], y - low[1])


def _lines_an_old_one(w, walls, ppf):
    """A stud wall set close against a thicker wall that stays: new, though its faces can fall on lines beside the old wall."""
    for v in walls:
        if v.get("stays") and v["o"] == w["o"] and v["thick_in"] >= 1.3 * w["thick_in"] and 0.25 < abs(v["c"] - w["c"]) / ppf < 1.8:
            if min(v["b"], w["b"]) - max(v["a"], w["a"]) > 0.6 * (w["b"] - w["a"]):
                return True
    return False


def _same_place(got, u, s, q):
    """Whether the best place is the one where both sheets lie on each other, corner on corner: they were plotted from one file."""
    if not u.get("at") or abs(u["at"][2] - s["ppf"]) > 0.02 * s["ppf"] or any(abs((s.get(k) or 0) - (q.get(k) or 0)) > 2 for k in ("w", "h")):
        return False
    off = [got[3][k] + u["at"][k] / s["ppf"] * K for k in (0, 1)]
    return max(map(abs, off)) <= K and got[0] >= HERE and got[0] >= OFF * got[1]


def tell(s, live):
    """Marks the walls of a sheet that stand on the kept lines of the same floor. True when a drawing fitted."""
    import oldwalls
    import woodwalls
    out, fitted = [], False
    for _, floors, old, places in oldwalls.drawings_of(s):
        walls, best = [s["walls"][i] for i in places], None
        if floors and not old:
            for q in live:
                for u in q.get("under") or [] if woodwalls.was(q) or q.get("before") else []:
                    named = set(u["floors"]) | ({q["also"][1]} if (q.get("also") or [""])[0] in u["floors"] else set())
                    got = _lay(walls, s["ppf"], _open(u)) if floors <= named and (floors == set(u["floors"]) or q.get("also")) else None
                    if got and (_same_place(got, u, s, q) or got[0] >= SURE or got[0] >= FIT and got[0] >= CLEAR * got[1] or got[0] >= LOW and got[0] >= PLAIN * got[1]) and (not best or got[0] > best[0]):
                        best = got
        if best:
            fitted = True
            for i, w in enumerate(walls):
                if any(best[2].get(i) or []) and _lines_an_old_one(w, walls, s["ppf"]):
                    best[2][i] = []
            walls = [x for i, w in enumerate(walls) for x in ([w] if w.get("stays") or w.get("code") == "EXISTING" or not any(best[2].get(i) or []) else oldwalls._split(w, best[2][i], s["ppf"]))]
        out += walls
    if fitted:
        s["walls"] = out
    return fitted
