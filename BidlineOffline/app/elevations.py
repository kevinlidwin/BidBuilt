"""Outside elevations: the windows, doors and gables of a building, measured from the lines of the drawings.

A window or door is a rectangle with something drawn in it, or an empty one no siding runs through. A gable is a pair of
roof edges that rise to one point, with wall under them. Siding and brick are priced from the outside walls of the plans;
what is read here is taken out of them and added to them."""
import re
import numpy as np
import geometry, wallsense

SIDES = [("front", r"FRONT|STREET"), ("rear", r"REAR|BACK"), ("left", r"LEFT"), ("right", r"RIGHT"),
         ("north", r"NORTH(?!\s*-?\s*(?:EAST|WEST))"), ("south", r"SOUTH(?!\s*-?\s*(?:EAST|WEST))"), ("east", r"\bEAST"), ("west", r"\bWEST")]
TITLE = re.compile(r"\bELEV(?:ATIONS?\b|\b\.?(?!\W*\d))", re.I)
INSIDE = re.compile(r"INTERIOR|KITCHEN|BATH|CABINET|CASEWORK|VANITY|SHOWER|FIREPLACE|DETAIL|SECTION|STAIR|PANTRY|LAUNDRY|FENCE|SIGN\b", re.I)
WAS = re.compile(r"\bEXIST|\bDEMO|\bAS[- ]?BUILT|\(E\)\s*\w", re.I)
NOTE = "Read from the elevations: "
NEW = re.compile(r"\bPROPOSED\b|\bNEW\b|\([NP]\)\s*\w", re.I)


def titles(words, ppf):
    """The outside elevations a sheet names: [{title, sides, was, option, ppf, box}]."""
    lines, out = wallsense.text_lines(words), []
    for x0, y0, x1, y1, t in lines:
        t = t.strip()
        if not TITLE.search(t) or INSIDE.search(t) or len(t) > 60 or x1 - x0 < 2 * (y1 - y0) or re.search(r"[\\/]\w+\\|\b(?:SEE|REFER|ALONG|FROM|PER|SHOWN|THIS|FOR|AT)\b", t, re.I):
            continue
        sides = [k for k, rx in SIDES if re.search(rx, t, re.I)]
        if not sides:
            continue
        h = max(y1 - y0, 5)
        under = [q for q in lines if -0.6 * h <= q[1] - y1 <= 2.5 * h and q[0] < x1 + 4 * h and q[2] > x0 - 4 * h]
        note = next((n for q in [(x0, y0, x1, y1, t), *under] for n in geometry.scale_notes(q[4])), None)
        option = re.search(r"ELEVATION\W{1,4}([A-H1-9])\b|\b(?:OPTION|SCHEME|TYPE)\s+([A-H1-9])\b", t, re.I)
        out.append({"title": t, "sides": sides, "was": bool(WAS.search(t)) and not NEW.search(t), "option": (option.group(1) or option.group(2)).upper() if option else "",
                    "ppf": note[0] if note else None, "box": (x0, y0, x1, y1)})
    return out


def _lines(drawings, box):
    """Every straight line on the sheet as (x0, y0, x1, y1, its turn in the drawing), the sides of rectangles too, and the
    white patches laid over what was drawn before them: (x0, y0, x1, y1, turn)."""
    out, white = [], []
    for n, d in enumerate(drawings):
        f, z = d.get("fill"), d["rect"]
        if f and min(f) > 0.9 and (d.get("fill_opacity") or 1) > 0.9:
            white.append((z.x0, z.y0, z.x1, z.y1, n))
        if not d.get("color") and f and min(f) > 0.9:       # nothing to see of its edge
            continue
        for it in d["items"]:
            if it[0] == "l":
                out.append((it[1].x, it[1].y, it[2].x, it[2].y, n))
            elif it[0] == "re":
                r = it[1]
                out += [(r.x0, r.y0, r.x1, r.y0, n), (r.x1, r.y0, r.x1, r.y1, n), (r.x1, r.y1, r.x0, r.y1, n), (r.x0, r.y1, r.x0, r.y0, n)]
            elif it[0] == "qu":
                q = it[1]
                p = [q.ul, q.ur, q.lr, q.ll]
                out += [(a.x, a.y, b.x, b.y, n) for a, b in zip(p, p[1:] + p[:1])]
    L = np.array(out, float).reshape(-1, 5)
    return L[(L[:, [0, 2]].min(1) > box[0]) & (L[:, [0, 2]].max(1) < box[2]) & (L[:, [1, 3]].min(1) > box[1]) & (L[:, [1, 3]].max(1) < box[3])], np.array(white, float).reshape(-1, 5)


def _joined(c, a, b, tol, gap):
    """Lines on one level run together: arrays (c, a, b)."""
    if not len(c):
        return np.zeros((0, 3))
    o = np.lexsort((a, np.round(c / tol)))
    out, cur = [], None
    for i in o:
        k = round(c[i] / tol)
        if cur and k == cur[0] and a[i] <= cur[3] + gap:
            cur[3] = max(cur[3], b[i])
        else:
            if cur:
                out.append(cur)
            cur = [k, c[i], a[i], b[i]]
    out.append(cur)
    return np.array(out, float)[:, 1:]


def drawings_of(L, tops, ppf):
    """Which title each line belongs to. The lines that hang together are one drawing, and its title is the one under it."""
    from PIL import Image, ImageDraw
    from scipy import ndimage
    k = 2 / ppf
    flat, size = np.abs(L[:, 1] - L[:, 3]) < 0.02 * ppf, np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1])
    ink = (~flat | (size > 8 * ppf)) & (size < 75 * ppf) & (flat | (size < 45 * ppf))       # no frames round the drawings
    W, H = int(L[:, [0, 2]].max() * k) + 3, int(L[:, [1, 3]].max() * k) + 3
    im = Image.new("L", (W, H), 0)
    pen = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in (L[ink, :4] * k).tolist():
        pen.line([x0, y0, x1, y1], fill=1)
    lab, n = ndimage.label(ndimage.binary_dilation(np.asarray(im) > 0, iterations=3))
    own, cuts = np.zeros(n + 1, int) - 1, {}
    raw = np.asarray(im) > 0
    for i, s in enumerate(ndimage.find_objects(lab), 1):
        y0, y1, x0, x1 = s[0].start / k, s[0].stop / k, s[1].start / k, s[1].stop / k
        best = None
        for j, t in enumerate(tops):
            a0, b0, a1, _ = t["box"]
            if b0 < y0 + 0.5 * (y1 - y0):       # the title is not under it
                continue
            aside = max(0, a0 - x1, x0 - a1)
            d = max(0, b0 - y1) + 2 * aside
            if best is None or d < best[0]:
                best = (d, j)
        if best and best[0] < 60 * ppf:
            own[i] = best[1]
            # drawings that touch each other, with a title under each: they part where the least is drawn between the titles
            row = sorted((t["box"][0], j) for j, t in enumerate(tops) if abs(t["box"][1] - tops[best[1]]["box"][1]) < 4 * ppf and x0 - 2 * ppf < t["box"][0] < x1 - 4 * ppf)
            if len(row) > 1:
                col = (raw & (lab == i)).sum(0)
                at = []
                for (a, _), (b, _) in zip(row, row[1:]):
                    p, q = int((a + 4 * ppf) * k), max(int((a + 4 * ppf) * k) + 1, int(b * k) + 1)
                    q = min(q, W)
                    run = np.convolve(col, np.ones(3), "same")[p:q]
                    at.append((p + len(run) - 1 - int(np.argmin(run[::-1]))) / k if len(run) else b)
                cuts[i] = (np.array(at), np.array([j for _, j in row]))
    mid = (L[:, :2] + L[:, 2:4]) / 2
    cell = (mid * k).astype(int)
    of = lab[cell[:, 1].clip(0, H - 1), cell[:, 0].clip(0, W - 1)]
    got = own[of]
    for i, (at, js) in cuts.items():
        here = of == i
        got[here] = js[np.searchsorted(at, mid[here, 0])]
    return got


def rectangles(L, ppf):
    """Upright boxes the lines close: (x0, y0, x1, y1), from the size of a small window to a garage door."""
    dx, dy = np.abs(L[:, 0] - L[:, 2]), np.abs(L[:, 1] - L[:, 3])
    v, h = L[(dx < 0.03 * ppf) & (dy > 0.05 * ppf)], L[(dy < 0.03 * ppf) & (dx > 0.05 * ppf)]
    tol = 0.04 * ppf
    V = _joined(v[:, [0, 2]].mean(1), v[:, [1, 3]].min(1), v[:, [1, 3]].max(1), tol, tol)
    F = _joined(h[:, [1, 3]].mean(1), h[:, [0, 2]].min(1), h[:, [0, 2]].max(1), tol, tol)
    tall = V[:, 2] - V[:, 1]
    V = V[(tall >= 1 * ppf) & (tall <= 9.5 * ppf)]
    V = V[np.argsort(V[:, 0])]
    e, out = 0.12 * ppf, []
    for i, (x, a, b) in enumerate(V):
        far = V[i + 1:]
        near = far[(far[:, 0] - x >= 1.2 * ppf) & (far[:, 0] - x <= 18.5 * ppf) & (np.abs(far[:, 1] - a) < e) & (np.abs(far[:, 2] - b) < e)]
        for x2, _, _ in near[:40]:
            shut = [((np.abs(F[:, 0] - y) < e) & (F[:, 1] <= x + 0.1 * (x2 - x)) & (F[:, 2] >= x2 - 0.1 * (x2 - x))).any() for y in (a, b)]
            if all(shut):
                out.append((x, a, x2, b))
    return np.unique(np.round(np.array(out).reshape(-1, 4), 1), axis=0), F


def _apart(v, least):
    """How many of the values lie at least this far from the one before."""
    n, last = 0, -np.inf
    for q in np.sort(v):
        if q - last >= least:
            n, last = n + 1, q
    return n


def openings(L, ppf, white=(), words=()):
    """The windows and doors: boxes as (x0, y0, x1, y1)."""
    R, _ = rectangles(L, ppf)
    white = np.array(white, float).reshape(-1, 5)
    dx, dy = np.abs(L[:, 0] - L[:, 2]), np.abs(L[:, 1] - L[:, 3])
    F, U = L[(dy < 0.03 * ppf) & (dx > 0.5 * ppf)], L[(dx < 0.03 * ppf) & (dy > 0.5 * ppf)]
    if not len(R):
        return R
    size = (R[:, 2] - R[:, 0]) * (R[:, 3] - R[:, 1])
    R, size = R[np.argsort(size)], np.sort(size)
    rails = []
    for r in R:
        e = 0.1 * ppf
        U1 = U[(U[:, 0] > r[0] + e) & (U[:, 0] < r[2] - e) & (U[:, [1, 3]].min(1) > r[1] - 2 * e) & (U[:, [1, 3]].max(1) < r[3] + 2 * e) & (np.abs(U[:, 1] - U[:, 3]) > 0.6 * (r[3] - r[1]))]
        w = (r[2] - r[0]) / ppf
        if r[3] - r[1] < 4 * ppf and w > 2.2 and len(np.unique(np.round(U1[:, 0] / e))) >= max(5, w / 0.6):
            rails.append(r)
    good = []           # from the smallest up: a box takes the place of what it frames
    for r, a in zip(R, size):
        w, t = (r[2] - r[0]) / ppf, (r[3] - r[1]) / ppf
        if a < 2.2 * ppf ** 2 or w > 10 and not 6 <= t <= 9 or t > 8.8 or w / t > 6:
            continue
        e = 0.1 * ppf
        over = white[(white[:, 0] < r[0] + 2 * e) & (white[:, 1] < r[1] + 2 * e) & (white[:, 2] > r[2] - 2 * e) & (white[:, 3] > r[3] - 2 * e)]
        seen = over[:, 4].max() if len(over) else -1       # what was drawn before a white patch does not show
        inn = F[(F[:, 4] >= seen) & (F[:, 1] > r[1] + 4.5 * e) & (F[:, 1] < r[3] - 4.5 * e) & (F[:, [0, 2]].min(1) < r[0] + 1.5 * e) & (F[:, [0, 2]].max(1) > r[2] - 1.5 * e)]
        if _apart(inn[:, 1], 0.3 * ppf) >= max(3, (t - 0.9) / 1.05):      # siding or brick runs through it
            continue
        if any(q[0] < r[0] + e and q[2] > r[2] - e and abs(q[1] - r[1]) < 2 * e and abs(q[3] - r[3]) < 2 * e for q in rails):
            continue
        rail = U[(U[:, 4] >= seen) & (U[:, 0] > r[0] + e) & (U[:, 0] < r[2] - e) & (U[:, [1, 3]].min(1) > r[1] - e) & (U[:, [1, 3]].max(1) < r[3] + e) & (np.abs(U[:, 1] - U[:, 3]) > 0.6 * (r[3] - r[1]))]
        if len(np.unique(np.round(rail[:, 0] / e))) >= max(5, w / 0.6):      # a railing, or siding with upright boards
            continue
        held = [g for g in good if g[0] > r[0] - 1 and g[1] > r[1] - 1 and g[2] < r[2] + 1 and g[3] < r[3] + 1]
        full = sum((g[2] - g[0]) * (g[3] - g[1]) for g in held) / a
        if held and full < 0.5 or not held and (w > 6.5 and t < 6 or w * t > 60 and w < 8):
            continue
        if sum(1 for q in words if r[0] < (q[0] + q[2]) / 2 < r[2] and r[1] < (q[1] + q[3]) / 2 < r[3] and len(q[4]) > 1) >= 4:       # a note in a box
            continue
        if any(min(g[2], r[2]) - max(g[0], r[0]) > 0.3 * ppf and min(g[3], r[3]) - max(g[1], r[1]) > 0.3 * ppf for g in good if not any(g is q for q in held)):
            continue
        good = [g for g in good if not any(g is q for q in held)] + [r]
    # the wall between two windows is closed in by their edges: it touches one on each side and is not their size
    e, out = 0.12 * ppf, []
    for r in good:
        w, t = r[2] - r[0], r[3] - r[1]
        level = [g for g in good if g is not r and abs(g[1] - r[1]) < 2 * e and abs(g[3] - r[3]) < 2 * e]
        plumb = [g for g in good if g is not r and min(g[2], r[2]) - max(g[0], r[0]) > 0.7 * w]
        a, b = [[g for g in level if abs(g[2] - r[0]) < 2 * e], [g for g in level if abs(g[0] - r[2]) < 2 * e]]
        c, d = [[g for g in plumb if abs(g[3] - r[1]) < 2 * e], [g for g in plumb if abs(g[1] - r[3]) < 2 * e]]
        if a and b and all(abs((g[2] - g[0]) / w - 1) > 0.2 for g in a + b) or c and d and all(abs((g[3] - g[1]) / t - 1) > 0.05 or t > 3 * ppf for g in c + d):
            continue
        out.append(r)
    return np.array(out).reshape(-1, 4)


def gables(L, ppf):
    """The pointed tops of walls: [{sf, wide, rise, at}], and how many roof ends slope back to a level ridge (a hip roof)."""
    d = L[:, 2:4] - L[:, :2]
    n = np.hypot(d[:, 0], d[:, 1])
    slope = np.abs(d[:, 1]) / np.maximum(np.abs(d[:, 0]), 1e-6)
    S = L[(n > 2.5 * ppf) & (slope > 0.2) & (slope < 2.2)]
    if not len(S):
        return [], 0
    up = S[:, 1] < S[:, 3]                                             # which end is the high one
    top = np.where(up[:, None], S[:, :2], S[:, 2:4])
    low = np.where(up[:, None], S[:, 2:4], S[:, :2])
    run, rise = low[:, 0] - top[:, 0], low[:, 1] - top[:, 1]
    v = L[(np.abs(d[:, 0]) < 0.03 * ppf) & (n > 2 * ppf)]
    vx, vt = v[:, 0], v[:, [1, 3]].min(1)
    found = []
    for i in np.nonzero(run < 0)[0]:
        for j in np.nonzero(run > 0)[0]:
            if np.hypot(*(top[i] - top[j])) > 0.7 * ppf or abs(rise[i] / -run[i] - rise[j] / run[j]) > 0.12 or min(rise[i], rise[j]) < 0.45 * max(rise[i], rise[j]):
                continue
            x, y, m = top[[i, j], 0].mean(), top[[i, j], 1].mean(), rise[i] / -run[i]
            drop = min(rise[i], rise[j])
            sides = []
            for s in (-1, 1):                                          # the wall's corner, under the end of the roof edge
                off = (vx - x) * s
                on = (off > 0.5 * drop / m) & (off < drop / m + 0.3 * ppf) & (np.abs(vt - (y + off * m)) < 0.9 * ppf)
                sides.append(off[on].max() if on.any() else None)
            both = [q for q in sides if q is not None]
            half = min(both) if both else max(drop / m - 1.0 * ppf, 0.8 * drop / m)
            found.append({"at": (x, y), "half": half / ppf, "rise": half * m / ppf, "drop": drop / ppf, "walls": len(both)})
    out = []
    for g in sorted(found, key=lambda g: (-g["walls"], -g["drop"])):
        if g["half"] < 2 or any(abs(g["at"][0] - q["at"][0]) < 1.5 * ppf and abs(g["at"][1] - q["at"][1]) < 2.5 * ppf for q in out):
            continue
        out.append(g)
    from PIL import Image, ImageDraw
    masks = []          # one point in front of another: the wall under both is counted once
    for g in sorted(out, key=lambda g: -g["half"] * g["rise"]):
        im = Image.new("1", (600, 600))
        c = 600 / max(np.ptp(L[:, [0, 2]]), np.ptp(L[:, [1, 3]]), 1)
        (x, y), a, b, x0, y0 = g["at"], g["half"] * ppf, g["rise"] * ppf, L[:, [0, 2]].min(), L[:, [1, 3]].min()
        ImageDraw.Draw(im).polygon([((x - x0) * c, (y - y0) * c), ((x - a - x0) * c, (y + b - y0) * c), ((x + a - x0) * c, (y + b - y0) * c)], fill=1)
        im = np.asarray(im)
        if not any((im & q).sum() > 0.55 * im.sum() for q, _ in masks):
            masks.append((im, g))
    out = [g for _, g in masks]
    F = L[(np.abs(d[:, 1]) < 0.02 * ppf) & (np.abs(d[:, 0]) > 3 * ppf)]
    hips = sum(1 for i in range(len(top)) if n.size and len(F) and rise[i] > 3 * ppf and (((np.abs(F[:, 1] - top[i, 1]) < 0.15 * ppf) & (np.abs(np.where(run[i] < 0, F[:, [0, 2]].min(1), F[:, [0, 2]].max(1)) - top[i, 0]) < 0.3 * ppf)).any()))
    return [{"sf": round(float(g["half"] * g["rise"]), 1), "wide": round(float(2 * g["half"]), 1), "rise": round(float(g["rise"]), 1), "at": [round(float(q), 1) for q in g["at"]]} for g in out], int(hips)


def read(drawings, rect, words, ppf, title=""):
    """The outside elevations of one sheet: [{title, sides, was, option, wide, openings: [[w, h]], boxes, gables, hips}]."""
    if INSIDE.search(title) and not re.search(r"EXTERIOR|BUILDING", title, re.I):
        return []
    tops = titles(words, ppf)
    if not tops or not (ppf or any(t["ppf"] for t in tops)):
        return []
    seen = []           # a title found again in the title block
    for t in tops:
        if t["box"][0] < 0.86 * rect.width:
            seen.append(t)
    tops = seen
    q = ppf or next(t["ppf"] for t in tops if t["ppf"]) if tops else None
    if not tops:
        return []
    L, white = _lines(drawings, (0.02 * rect.width, 0.015 * rect.height, 0.9 * rect.width, 0.985 * rect.height))
    d = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1])
    L = L[(d > 0.05 * q) & (d < 0.8 * max(rect.width, rect.height))]
    if len(L) < 20:
        return []
    own, out = drawings_of(L, tops, q), []
    for j, t in enumerate(tops):
        M = L[own == j]
        if len(M) < 15:
            continue
        k = q if not t["ppf"] or ppf and abs(ppf / t["ppf"] - 1) < 0.03 else t["ppf"]
        up = M[np.abs(M[:, 0] - M[:, 2]) < 0.03 * k]
        if not len(up):
            continue
        box, (peaks, hips) = openings(M, k, white, words), gables(M, k)
        long = up[np.abs(up[:, 1] - up[:, 3]) > 5 * k]
        wide = np.ptp(long[:, 0]) / k if len(long) > 1 else 0
        if wide < 12:
            continue
        # the wall itself: from the first window or gable to the last. Dimension lines and notes beside the drawing are not it
        sides = [z for b in box for z in (b[0], b[2])] + [z for g in peaks for z in (g["at"][0] - g["wide"] / 2 * k, g["at"][0] + g["wide"] / 2 * k)]
        if len(box) + len(peaks) >= 2:
            wide = max(12, min(wide, (max(sides) - min(sides)) / k + 12))
        out.append({**{a: t[a] for a in ("title", "sides", "was", "option")}, "wide": round(float(wide), 1),
                    "openings": [[round(float(b[2] - b[0]) / k, 2), round(float(b[3] - b[1]) / k, 2)] for b in box],
                    "boxes": [[round(float(z), 1) for z in b] for b in box], "gables": peaks, "hips": hips})
    return _hipped(out)


def _hipped(views):
    """The same drawings without the pointed ends of a hip roof. Seen from the side such an end looks like a gable, and the
    front shows what it is: the roof slopes back there at both ends."""
    out = []
    for v in views:
        if any(q is not v and q["hips"] >= 2 and not q["gables"] for q in views):
            v = {**v, "gables": [g for g in v["gables"] if g["wide"] < 0.85 * v["wide"]]}
        out.append(v)
    return out


def chosen(p, widest=None):
    """The elevations that count, one for each side of the building: [(sheet, view)]. A proposed one goes before an existing
    one, and the first option before the others. widest: a drawing wider than this many feet shows more than this building."""
    every = [(s, v) for s in p.get("sheets") or [] if not s.get("superseded_by") for v in s.get("elevations") or [] if not widest or v["wide"] <= widest]
    if any(not v["was"] for _, v in every):
        every = [q for q in every if not q[1]["was"]]
    first = min((v["option"] for _, v in every if v["option"]), default="")
    got, taken = [], set()
    for s, v in sorted(every, key=lambda q: -len(q[1]["sides"]) * 1000 - q[1]["wide"]):
        if v["option"] not in ("", first) or taken & set(v["sides"]):
            continue
        got.append((s, v))
        taken |= set(v["sides"])
    return got


def note(views):
    """What a sheet's elevations gave, in one sentence, or "" when they gave nothing."""
    said = []
    for v in views:
        parts = []
        if v["openings"]:
            parts.append(f"{len(v['openings'])} windows and doors, {sum(a * b for a, b in v['openings']):,.0f} SF")
        if v["gables"]:
            parts.append(f"{len(v['gables'])} gable{'s' if len(v['gables']) > 1 else ''}, {sum(g['sf'] for g in v['gables']):,.0f} SF")
        if parts:
            said.append(f"{v['title'][:1].upper() + v['title'][1:].lower()}: " + " and ".join(parts))
    return NOTE + "; ".join(said) + ". Check the count against the drawing." if said else ""


def totals(p, widest=None):
    """{"open": SF of windows and doors, "count", "gable": SF, "gables", "sides", "sheets"} or None when no elevation was read."""
    use = chosen(p, widest)
    if not use:
        return None
    use = list(zip([s for s, _ in use], _hipped([v for _, v in use])))
    return {"open": round(sum(w * h for _, v in use for w, h in v["openings"]), 1), "count": sum(len(v["openings"]) for _, v in use),
            "gable": round(sum(g["sf"] for _, v in use for g in v["gables"]), 1), "gables": sum(len(v["gables"]) for _, v in use),
            "sides": len(use), "names": [v["sides"][0] for _, v in use], "sheet": use[0][0]["id"], "sheets": sorted({s.get("sheet_no") or s["id"] for s, _ in use})}
