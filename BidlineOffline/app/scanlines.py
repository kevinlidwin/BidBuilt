"""The straight lines of a scanned plan. A scan is one picture, with no lines in it to measure. This finds them again:
the page is made black and white against the paper around each spot, turned until its lines are level, and every long
level, upright or 45 degree run of ink becomes a line. Solid black strips become filled boxes. What comes out has the
form of page.get_drawings(), so the walls are read from it like from any other sheet. Letters, arcs and shading are not kept."""
import numpy as np

ZOOM = 3            # dots to the point
LEAST = 9.0         # the shortest line kept, in points; 0.75 ft where the drawing is small
FAT = 2.6           # ink thicker than this, in points, is a solid strip and not a line


def own(gap):
    """How much darker than the paper a sheet's own lines are, 0 to 1: the darkness that nine in ten of its inked dots stay under.
    A faint copy has faint lines everywhere, so its lines are told from its paper by this, and not by one darkness for every sheet."""
    strong = gap[gap > 0.06]
    return float(np.percentile(strong, 90)) if strong.size >= 200 else 1.0


def cut(gray):
    """The gray under which a dot of a picture is ink: 150 on a sheet drawn in black, and lighter on a faint copy, where hardly anything is that dark."""
    paper = float(np.percentile(gray, 90))
    if paper < 60:
        return 150
    gap = 1 - gray / paper
    strong = gap[gap > 0.06]
    if strong.size < 200 or np.percentile(strong, 75) > 0.45:       # a good part of its ink is dark: an ordinary sheet
        return 150
    return int(min(max(150, paper * (1 - 0.4 * own(gap))), 0.93 * paper))


def ink(gray):
    """Where there is ink: clearly darker than the paper near it, by the measure of the sheet's own lines."""
    from scipy.ndimage import uniform_filter
    H, W = gray.shape
    k = 24
    h, w = H // k, W // k
    if h < 2 or w < 2:
        return gray < 140
    paper = np.percentile(gray[:h * k, :w * k].reshape(h, k, w, k).transpose(0, 2, 1, 3).reshape(h, w, k * k), 90, axis=2)
    paper = np.maximum(uniform_filter(paper, 5), 0.6 * np.percentile(paper, 90))      # inside a black strip the paper is what lies around it
    big = np.repeat(np.repeat(paper, k, 0), k, 1)
    big = np.pad(big, ((0, H - big.shape[0]), (0, W - big.shape[1])), mode="edge")
    gap = 1 - gray / np.maximum(big, 1)
    return gap > min(0.28, max(0.07, 0.4 * own(gap)))


def tilt(mask):
    """How many degrees the drawing is turned, from -2 to 2: at the right angle its level lines pile up on a few rows."""
    y, x = np.nonzero(mask[::2, ::2])
    if len(y) < 500:
        return 0.0
    if len(y) > 300000:
        pick = np.random.default_rng(0).choice(len(y), 300000, replace=False)
        y, x = y[pick], x[pick]
    def sharp(deg):
        t = np.radians(deg)
        n = 0.0
        for v in (y * np.cos(t) - x * np.sin(t), x * np.cos(t) + y * np.sin(t)):
            c = np.bincount((v - v.min()).astype(int)).astype(float)
            n += (c * c).sum()
        return n
    best = max(np.arange(-2, 2.01, 0.2), key=sharp)
    best = max(np.arange(best - 0.2, best + 0.21, 0.05), key=sharp)
    return float(best) if sharp(best) > 1.03 * sharp(0) else 0.0


def _level(mask, least):
    """The level lines of a black and white picture: [(x0, x1, y, thickness)] in dots."""
    from scipy.ndimage import find_objects, label, maximum_filter1d, minimum_filter1d
    m = mask.astype(np.uint8)
    wide = np.maximum(m, np.maximum(np.roll(m, 1, 0), np.roll(m, -1, 0)))            # a line may step one dot up or down
    wide = minimum_filter1d(maximum_filter1d(wide, 5, axis=1), 5, axis=1)            # and miss a dot or two
    n = int(least) | 1
    runs = maximum_filter1d(minimum_filter1d(wide, n, axis=1, mode="constant"), n, axis=1, mode="constant")
    got, count = label(runs, structure=np.ones((3, 3)))
    out = []
    for i, box in enumerate(find_objects(got), 1):
        part = (got[box] == i) & (m[box] > 0)
        tall = part.sum(0)
        rows, x0 = part.sum(1), box[1].start
        L = box[1].stop - x0
        if L < least or not tall.any():
            continue
        thick = float(np.median(tall[tall > 0]))
        if part.shape[0] <= 1.8 * thick + 4:         # one line
            out.append((x0, x0 + L, box[0].start + float((rows * np.arange(len(rows))).sum() / rows.sum()) + 0.5, thick))
            continue
        # several lines that touch: each row that is inked for long enough, by itself
        full = part.astype(np.uint8)
        full = minimum_filter1d(maximum_filter1d(full, 5, axis=1), 5, axis=1)
        long = maximum_filter1d(minimum_filter1d(full, n, axis=1, mode="constant"), n, axis=1, mode="constant")
        sub, k = label(long)
        for j, b in enumerate(find_objects(sub), 1):
            q = sub[b] == j
            t = q.sum(0)
            if q.shape[1] >= least and t.any():
                r = q.sum(1)
                out.append((x0 + b[1].start, x0 + b[1].stop, box[0].start + b[0].start + float((r * np.arange(len(r))).sum() / r.sum()) + 0.5, float(np.median(t[t > 0]))))
    return out


def _solid(mask, z, ppf):
    """Walls drawn solid: (level strips, upright strips, the picture without them). A strip is longer than any wall is thick,
    so walls that meet come apart."""
    from scipy.ndimage import maximum_filter, maximum_filter1d, minimum_filter, minimum_filter1d
    k = int(FAT * z) | 1
    m = mask.astype(np.uint8)
    fat = maximum_filter(minimum_filter(m, k, mode="constant"), k, mode="constant")
    if fat.mean() < 1e-4:
        return [], [], mask
    n = int(1.6 * ppf * z) | 1
    got, used = [], np.zeros_like(fat)
    for q, turn in ((fat, False), (fat.T, True)):
        q = maximum_filter1d(minimum_filter1d(q, n, axis=1, mode="constant"), n, axis=1, mode="constant")
        got.append([g for g in _level(q > 0, n) if g[3] >= 0.8 * FAT * z and g[1] - g[0] > 1.5 * g[3]] if q.any() else [])
        used |= q.T if turn else q
    return got[0], got[1], mask & (maximum_filter(used, 5) == 0)


def _turned(mask, deg):
    """The picture turned about its middle, and the way back for a spot on it."""
    from PIL import Image
    im = Image.fromarray(mask.astype(np.uint8) * 255)
    turn = im.rotate(deg, resample=Image.BILINEAR, expand=True)
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    mid, mid2 = np.array(im.size) / 2, np.array(turn.size) / 2
    def back(x, y):
        x, y = x - mid2[0], y - mid2[1]
        return x * c - y * s + mid[0], x * s + y * c + mid[1]
    return np.asarray(turn) > 110, back


def _boards(got, ppf):
    """Deck boards, stair treads and hatching: five or more level lines one after another at the same distance, over the same
    stretch. The two at the edges stay, since one of them can be the face of a wall."""
    n = len(got)
    if n < 5:
        return got
    A = np.array(got, float)            # x0, x1, y, thickness
    order = np.argsort(A[:, 2])
    A = A[order]
    most = 1.05 * ppf
    after = [[] for _ in range(n)]
    for i in range(n):
        j = i + 1
        while j < n and A[j, 2] - A[i, 2] <= most:
            both = min(A[i, 1], A[j, 1]) - max(A[i, 0], A[j, 0])
            if A[j, 2] - A[i, 2] > 0.8 and both > 0.6 * max(A[i, 1] - A[i, 0], A[j, 1] - A[j, 0]):
                after[i].append(j)
            j += 1
    drop = np.zeros(n, bool)
    for i in range(n):
        for j in after[i][:3]:
            run, gap = [i, j], A[j, 2] - A[i, 2]
            while True:
                nxt = [k for k in after[run[-1]] if abs(A[k, 2] - A[run[-1], 2] - gap) < 0.12 * gap + 0.35]
                if not nxt:
                    break
                run.append(min(nxt, key=lambda k: abs(A[k, 2] - A[run[-1], 2] - gap)))
            if len(run) >= 5:
                drop[run[1:-1]] = True
    return [got[order[i]] for i in range(n) if not drop[i]]


def shadows(gray):
    """The dots of the shadows that a drawing program throws beside the walls, or None. They all have one gray, and black lines
    stand along one side of them; a wall filled in with gray has lines on both sides or none."""
    n = np.bincount(gray.ravel(), minlength=256).astype(float)
    n[:95] = n[176:] = 0
    t = int(n.argmax())
    near = np.abs(np.arange(256) - t) <= 6
    if n[near].sum() < 0.008 * gray.size or n[near].sum() < n[~near].sum() or n[t] < 0.4 * n[near].sum():
        return None
    from scipy import ndimage
    tone = ndimage.binary_opening(np.abs(gray.astype(int) - t) <= 6, np.ones((4, 4)))
    edge = tone & ~ndimage.binary_erosion(tone)
    black = ndimage.binary_dilation(gray < 60, iterations=3)
    share = (edge & black).sum() / max(edge.sum(), 1)
    return ndimage.binary_dilation(tone, iterations=2) & (gray > t - 14) if 0.2 < share < 0.75 else None


def lines(gray, z=ZOOM, ppf=None):
    """[((x0, y0), (x1, y1), thickness)] in points for a page in gray, z dots to the point."""
    m = ink(gray)
    least = max(6.0, min(LEAST, 0.75 * ppf)) if ppf else LEAST
    if not 0.0005 < m.mean() < 0.35:
        return []
    deg = tilt(m)
    if abs(deg) >= 0.05:
        from PIL import Image
        m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).rotate(deg, resample=Image.BILINEAR)) > 110
    wide, tall, m = _solid(m, z, ppf or 18.0)
    level, up = ([tuple(v / z for v in g) for g in _level(q, least * z)] for q in (m, m.T))
    if ppf:
        level, up = _boards(level, ppf), _boards(up, ppf)
    out = [((a, y), (b, y), t) for a, b, y, t in level] + [((y, a), (y, b), t) for a, b, y, t in up]
    out += [((a / z, y / z), (b / z, y / z), t / z) for a, b, y, t in wide] + [((y / z, a / z), (y / z, b / z), t / z) for a, b, y, t in tall]
    # the sides of a bay
    q, back = _turned(m, 45)
    for pic, turn in ((q, False), (q.T, True)):
        got = [g for g in _level(pic, 1.3 * LEAST * z) if g[3] / z < FAT]
        for a, b, y, t in got:          # two lines side by side make a wall; one alone is a door's arc, a cross or part of a letter
            if any(2 * z < abs(y - v) < 18 * z and min(b, d) - max(a, c) > 0.6 * min(b - a, d - c) for c, d, v, _ in got):
                p = [back(*((y, x) if turn else (x, y))) for x in (a, b)]
                out.append((*(tuple(float(v) / z for v in e) for e in p), t / z))
    if abs(deg) < 0.05:
        return out
    # back to where they stand on the picture: each line is moved, not turned, so walls stay level and square
    mid, t = np.array(gray.shape[::-1]) / 2 / z, np.radians(deg)
    turn = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    placed = []
    for a, b, w in out:
        c = (np.array(a) + b) / 2 - mid
        by = turn @ c - c
        placed.append((tuple(float(v) for v in a + by), tuple(float(v) for v in b + by), w))
    return placed


def drawings(page, ppf=None):
    """The lines of a scanned page, as page.get_drawings() would give them."""
    import oldwalls, pymupdf
    out = []
    def add(items, width, box, fill=None):
        out.append({"items": items, "type": "f" if fill else "s", "width": None if fill else width, "color": None if fill else (0.0, 0.0, 0.0), "fill": fill,
                    "rect": box, "dashes": "[] 0", "closePath": False, "even_odd": False, "seqno": len(out), "layer": "", "stroke_opacity": 1.0, "fill_opacity": 1.0, "lineCap": (0, 0, 0), "lineJoin": 0})
    def line(a, b, width):
        a, b = pymupdf.Point(*a), pymupdf.Point(*b)
        add([("l", a, b)], width, pymupdf.Rect(min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)))
    for a, b, t in lines(oldwalls.picture(page), ppf=ppf):
        if t < FAT:
            line(a, b, round(max(0.25, t) * 4) / 4)
        else:
            up = abs(a[0] - b[0]) < abs(a[1] - b[1])
            h = t / 2
            box = pymupdf.Rect(a[0] - h, a[1], a[0] + h, b[1]) if up else pymupdf.Rect(a[0], a[1] - h, b[0], a[1] + h)
            if max(box.width, box.height) > 1.5 * t:
                add([("re", box, 1)], 0, box, fill=(0.0, 0.0, 0.0))
    return out
