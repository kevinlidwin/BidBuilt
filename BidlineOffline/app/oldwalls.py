"""Which walls of a remodel are there already. A plan for a remodel or an addition shows the whole house, and only the new
walls are built. Three signs tell them apart, tried in this order:

  the key on the sheet     "existing walls to remain" and "new walls", each beside a small sample of how it is drawn
  the plan as it is now    a wall that stands on the existing plan in the same place is not new
  a gray pen               what is there already is often drawn in gray and the new work in black

A wall that is there gets "stays": it is measured and shown, and it is not priced unless you ask for that."""
import re
import numpy as np

import cadlayers
import newfill
import underlay

OLD = re.compile(r"^\W*(?:(?:DENOTES|INDICATES|SHOWS|DESIGNATES|REPRESENTS)\s+)?(?:AN?\s+)?EXIST(?:ING|'?G)?\.?\s+(?:INTERIOR\s+|EXTERIOR\s+|WOOD\s+|STUD\s+|FRAMED?\s+|2X[46]\s+)*(?:WALLS?|PARTITIONS?|CONSTRUCTION|TO\s+REMAIN)\b", re.I)
NEW = re.compile(r"^\W*(?:(?:DENOTES|INDICATES|SHOWS|DESIGNATES|REPRESENTS)\s+)?(?:AN?\s+)?(?:(?:NEW|PROPOSED)\W*$|(?:NEW|PROPOSED)\s+(?:NEW\s+|INTERIOR\s+|EXTERIOR\s+|WOOD\s+|STUD\s+|2X[46]\s+)*(?:WALLS?|PARTITIONS?|CONSTRUCTION|WORK\W*$)(?![A-Z]))", re.I)
BARE_OLD = re.compile(r"\W*EXIST(?:ING|'?G)?\.?\W*$", re.I)
HEAD = re.compile(r"\b(?:LEGEND|KEY)\b(?!\s*PLAN)", re.I)
BARE = re.compile(r"\W*(?:NEW|PROPOSED)\W*$", re.I)
NOT_WALL = re.compile(r"REMOV|DEMO|WINDOW|DOOR|RECEPT|SWITCH|FIXTURE|LIGHT|CONCRETE|FURRING|SEAL|\bSHALL\b|\bARE\b", re.I)
REMODEL = re.compile(r"\bADDITION|\bRENOVAT|\bALTERATION|\bREMODEL|\bCONVERSION", re.I)
TELLS = re.compile(r"\bEXIST|\bPROPOSED|\bNEW\b|\bADDITION|\bRENOVAT|\bALTERATION|\bREMODEL|\bDEMO", re.I)
RUN_ON = re.compile(r"\b(NEW|PROPOSED|EXISTING)(WALLS?|PARTITIONS?|CONSTRUCTION)\b", re.I)
SHORT = re.compile(r"\(([NE\u20ac\u00a3])\)$")          # "(N)" and "(E)" for new and existing, as many offices in the west write; OCR reads the E as a euro sign
IDLE = re.compile(r"\bNO\s+(?:NEW\s+)?(?:WORK|CHANGES?)\b(?!\s+(?:SHALL|MAY|CAN|IS\s+TO)\b).{0,40}\b(?:FLOOR|(?<!FLOOR )LEVEL|STOR(?:E?Y))\b(?!\s+(?:LEVEL|HEIGHT|ELEV|AREA|FINISH|JOIST|SYSTEM|STRUCT|FRAM))|\b(?:FLOOR|LEVEL)\b.{0,25}\bNO\s+(?:NEW\s+)?(?:WORK|CHANGES?)\W*$", re.I)
NOTE = "Existing walls: "
ZOOM = 3
SOLID = 0.5                     # the same for a wall filled with one gray: the lines of a window give less
FILLED = 0.2                    # share of ink inside a wall that is hatched or filled in; an open wall has almost none


def picture(page, clip=None, shaded=False):
    """The page in gray, as an array, 3 dots to the point. Shadows that a drawing program threw beside the walls are taken out,
    unless shaded."""
    import pymupdf, scanlines
    x = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), colorspace=pymupdf.csGRAY, alpha=False, clip=clip)
    gray = np.frombuffer(x.samples, np.uint8).reshape(x.height, x.stride)[:, :x.width]
    shade = scanlines.shadows(gray) if clip is None and not shaded else None
    return gray if shade is None else np.where(shade, np.uint8(255), gray)


def look(px):
    """How a piece of wall is filled: the share of black dots, the share of gray dots and how dark the gray is."""
    if not px.size:
        return np.zeros(3)
    black, gray = px < 90, (px >= 90) & (px < 246)
    return np.array([black.mean(), gray.mean(), float((255 - px[gray].astype(float)).mean() / 255 * gray.mean() * 2) if gray.any() else 0])


def key(img, drawings, words):
    """The samples in the sheet's key: {"old": [looks], "new": [looks]}, empty when it has none."""
    out = {"old": [], "new": [], "tone": {"old": [], "new": []}, "at": {"old": [], "new": []}}
    lines = _lines(words)
    said = []
    for x0, y0, x1, y1, t in lines:
        if len(t) > 60 or NOT_WALL.search(t) or y1 - y0 > 30:
            continue
        kind = "old" if OLD.search(t) else "new" if NEW.search(t) else None
        # the second line of "demolition of / existing wall"
        if kind and not any(abs(q[0] - x0) < 6 and 0 < y0 - q[1] < 1.9 * (y1 - y0) and re.search(r"DEMO|REMOV", q[4], re.I) and not re.search(r"REMOVED\W*$", q[4], re.I) for q in lines):
            said.append((kind, x0, y0, x1, y1, t))
    for x0, y0, x1, y1, t in lines:         # "existing" over or under "new", with the samples beside them
        if BARE_OLD.match(t) and any(q[0] == "new" and abs(q[1] - x0) < 6 and abs(q[2] - y0) < 6 * (y1 - y0) for q in said):
            said.append(("old", x0, y0, x1, y1, t))
    # "NEW" on its own is a key only on a plan that speaks of an existing building, not in "PROPOSED NEW RESIDENCE" read in pieces
    if not said or not any(q[0] == "old" for q in said) and not any(re.search(r"\bEXIST|" + REMODEL.pattern + r"|\bDEMO|\b(?:NEW|PROPOSED)\b.*\b(?:WALL|PARTITION|CONSTRUCTION)", q[4], re.I) for q in lines):
        return out
    full = [q for q in said if q[0] == "new" and not BARE.match(q[5])]
    said = [q for q in said if q[0] == "old" or not full or not BARE.match(q[5])]       # "NEW" at the head of a note beside a real key
    box = np.array([[d["rect"].x0, d["rect"].y0, d["rect"].x1, d["rect"].y1] for d in drawings], float).reshape(-1, 4)
    box = box[(box[:, 2] - box[:, 0] < 130) & (box[:, 3] - box[:, 1] < 30)]
    for kind, x0, y0, x1, y1, _ in said:
        mid, tall = (y0 + y1) / 2, y1 - y0
        for a, b in ((x0 - 140, x0 - 1), (x1 + 1, x1 + 140)):
            near = box[(box[:, 0] > a) & (box[:, 2] < b) & (np.abs((box[:, 1] + box[:, 3]) / 2 - mid) < 0.8 * tall + 2) & (box[:, 1] > mid - 1.6 * tall - 4) & (box[:, 3] < mid + 1.6 * tall + 4)]
            if not len(near):
                continue
            wide = near[near[:, 2] - near[:, 0] >= 14]
            if not len(wide):
                continue
            one = wide[np.argmin(np.maximum(x0 - wide[:, 2], wide[:, 0] - x1))]        # the sample is what stands next to the words: a mark further off is something else
            wide = wide[(wide[:, 2] > one[0] + 1) & (wide[:, 0] < one[2] - 1)]
            u = (wide[:, 0].min(), wide[:, 1].min(), wide[:, 2].max(), wide[:, 3].max())
            w, h = u[2] - u[0], u[3] - u[1]
            if not (14 <= w <= 130 and 2.5 <= h <= 26 and w >= 1.25 * h):
                continue
            q = img[int((u[1] + 0.28 * h) * ZOOM):int((u[3] - 0.28 * h) * ZOOM) + 1, int((u[0] + 0.12 * w) * ZOOM):int((u[2] - 0.12 * w) * ZOOM)]
            out[kind].append(look(q).tolist())
            out["tone"][kind].append(newfill.tone(q))
            out["at"][kind].append([float(v) for v in u])
            break
    # an open sample for "new wall" in the legend of a house that is all new: nothing there tells old from new
    if out["new"] and not out["old"] and max(q[0] + q[1] for q in out["new"]) < 0.05 and not any(re.search(r"\bEXIST|\bDEMO|\bREMOV|\bREMAIN|" + REMODEL.pattern, q[4], re.I) for q in lines):
        return {"old": [], "new": []}
    if bool(out["old"]) != bool(out["new"]) and len({q[0] for q in said}) < 2:      # a note beside a small box is not a key
        one = next(q for q in said)
        if not any(HEAD.search(t) and len(t) < 40 and abs(x0 - one[1]) < 250 and 0 < one[2] - y0 < 250 for x0, y0, x1, y1, t in lines):
            return {"old": [], "new": []}
    return out


def painted(page, img, at):
    """The picture with everything drawn in the color of the key's new walls in solid black and all else no darker than gray;
    None when that sample has no color of its own. New walls are often hatched in red or blue, and in gray that is no fill."""
    import pymupdf
    from scipy import ndimage as N

    def rgb(clip=None):
        x = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False, clip=clip)
        return np.frombuffer(x.samples, np.uint8).reshape(x.height, x.stride)[:, :x.width * 3].reshape(x.height, x.width, 3)

    def pure(c):                # how strong the color is, and the color without its white
        lo = c.min(-1, keepdims=True)
        strong = c.max(-1, keepdims=True) - lo
        return strong[..., 0] > 60, (c - lo) / np.maximum(strong, 1).astype(np.float32)

    of = {k: [pure(rgb(pymupdf.Rect(q) + (1, 1, -1, -1))) for q in at[k]] for k in ("old", "new")}
    got = [np.median(c[on], 0) for on, c in of["new"] if on.mean() > 0.3]
    if len(got) != 1 or any(on.mean() > 0.1 and np.abs(np.median(c[on], 0) - got[0]).max() < 0.5 for on, c in of["old"]):
        return None
    page_ = rgb()
    m = np.zeros(img.shape, bool)
    for y in range(0, len(m), 512):             # a sheet at a time takes too much memory
        on, c = pure(page_[y:y + 512])
        m[y:y + 512] = on & (np.abs(c - got[0]).max(-1) < 0.35)
    out = np.maximum(img, 80)
    out[N.binary_closing(m, np.ones((3, 3)), iterations=2) & (m | (img > 90))] = 0
    return out


def _ends(w):
    return (np.array(w["p"][0], float), np.array(w["p"][1], float)) if w["o"] == "x" else (np.array([w["a"], w["c"]], float), np.array([w["b"], w["c"]], float)) if w["o"] == "h" \
        else (np.array([w["c"], w["a"]], float), np.array([w["c"], w["b"]], float))


def _piece(w, t0, t1, ppf):
    """The part of a wall between two shares of its length."""
    a, b = _ends(w)
    q = dict(w)
    if w["o"] == "x":
        q["p"] = [[round(float(v), 1) for v in a + (b - a) * t] for t in (t0, t1)]
    else:
        q["a"], q["b"] = round(w["a"] + (w["b"] - w["a"]) * t0, 1), round(w["a"] + (w["b"] - w["a"]) * t1, 1)
    q["len_ft"] = round(w["len_ft"] * (t1 - t0), 2)
    return q


def _laid(walls, ages, both, ppf):
    """The walls cut as their layers say. With a layer for existing work alone, what stands on it is old, but the plain layer
    can hold either: many offices move only a part of the old house. Those are left to the other signs."""
    out = []
    for w, f in zip(walls, ages):
        for x in _split(w, f, ppf) if f else [w]:
            if f and not both and x.pop("stays"):
                x["laid"] = True
            out.append(x)
    return out


def _split(w, flags, ppf):
    """The wall cut where new work meets old. flags: True for each foot or so that is there already. A short stretch between
    two alike is a window or a door in that wall."""
    n = len(flags)
    f = [bool(q) for q in flags]
    runs = []
    for q in f:
        if runs and runs[-1][0] == q:
            runs[-1][1] += 1
        else:
            runs.append([q, 1])
    foot = w["len_ft"] / n
    while len(runs) > 1:
        i = min(range(len(runs)), key=lambda i: runs[i][1])
        inner = 0 < i < len(runs) - 1
        if runs[i][1] * foot >= (7 if inner else 2.5):
            break
        j = i - 1 if i and (i == len(runs) - 1 or runs[i - 1][1] >= runs[i + 1][1]) else i + 1
        runs[i][0] = runs[j][0]
        flat = []
        for q in runs:
            if flat and flat[-1][0] == q[0]:
                flat[-1][1] += q[1]
            else:
                flat.append(list(q))
        runs = flat
    out, at = [], 0
    for q, k in runs:
        x = _piece(w, at / n, (at + k) / n, ppf)
        x["stays"] = q
        out.append(x)
        at += k
    return out


def by_key(img, walls, samples, ppf):
    """The walls told apart by the sheet's key, or None when the key does not settle it."""
    old, new = np.array(samples["old"]).reshape(-1, 3), np.array(samples["new"]).reshape(-1, 3)
    if not len(old) and not len(new):
        return None
    if not len(old) and new.sum(1).min() > 0.3:         # only the new walls have a sample, filled in or hatched: the others are open
        old = np.zeros((1, 3))
    if len(old) and len(new) and min(np.abs(a - b).sum() for a in old for b in new) < 0.12:
        return None
    H, W = img.shape
    out = []
    for w in walls:
        a, b = _ends(w)
        n = max(1, int(round(w["len_ft"])))
        u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
        v = np.array([-u[1], u[0]])
        half = w["thick_in"] / 24 * ppf * 0.5
        flags, off = [], []
        for i in range(n):
            t = np.linspace(i / n, (i + 1) / n, max(4, int(np.hypot(*(b - a)) / n * ZOOM)))
            s = np.linspace(-half, half, max(3, int(2 * half * ZOOM)))
            q = (a + (b - a) * t[:, None])[:, None] + v * s[None, :, None]
            x, y = (q[..., 0] * ZOOM).astype(int).clip(0, W - 1), (q[..., 1] * ZOOM).astype(int).clip(0, H - 1)
            f = look(img[y, x])
            d_old = min((np.abs(f - z).sum() for z in old), default=None)
            d_new = min((np.abs(f - z).sum() for z in new), default=None)
            if d_new is not None and len(old):
                off.append(d_new)
            flags.append(d_old < d_new if d_old is not None and d_new is not None else d_old < 0.2 if d_old is not None else d_new > 0.2)
        out += _split({**w, "_off": float(np.mean(off))} if off else w, flags, ppf)
    return _windows(out, ppf)


def _windows(walls, ppf):
    """A window in an old wall is drawn open, much like a new wall, but with lines inside. A short piece like that in line
    with an old wall is part of it, and so is one that goes round a bay from it."""
    met = lambda w, q: any(np.hypot(*(a - b)) < 0.9 * ppf for a in _ends(w) for b in _ends(q))
    turned = True
    while turned:
        turned = False
        old = [w for w in walls if w["stays"]]
        for w in walls:
            if not w["stays"] and w.get("_off", 0) >= 0.06 and w["len_ft"] <= 8 and any(q["o"] == w["o"] != "x" and abs(q["c"] - w["c"]) < 0.4 * ppf and met(w, q) or "x" in (q["o"], w["o"]) and met(w, q) for q in old):
                w["stays"] = turned = True
    for w in walls:
        w.pop("_off", None)
    return walls


def _mask(walls, ppf, lo, size, k, fat=0.0):
    from PIL import Image, ImageDraw
    im = Image.new("L", size, 0)
    pen = ImageDraw.Draw(im)
    for w in walls:
        a, b = _ends(w)
        pen.line([tuple((a - lo) / ppf * k), tuple((b - lo) / ppf * k)], fill=1, width=max(1, int(round((w["thick_in"] / 12 + fat) * k))))
    return np.asarray(im)


def _openings(walls, ppf):
    """The windows, doors and unread stretches in the outside walls of a plan, as pieces of wall between the parts in line."""
    import woodwalls
    walls = [dict(w) for w in walls]
    woodwalls.mark_outside(walls, [], ppf)
    out = []
    for o in "hv":
        line = [w for w in walls if w["o"] == o]
        for w in line:
            after = [q for q in line if abs(q["c"] - w["c"]) < 0.4 * ppf and q["a"] > w["b"] - 0.2 * ppf and q is not w]
            q = min(after, key=lambda q: q["a"], default=None)
            if q and (w.get("outside") or q.get("outside")) and 0.3 * ppf < q["a"] - w["b"] < 12 * ppf:
                out.append({**w, "a": w["b"], "b": q["a"], "c": (w["c"] + q["c"]) / 2, "len_ft": (q["a"] - w["b"]) / ppf})
    return out


def by_plan(walls, ppf, before, before_ppf):
    """The walls told apart by the plan of the house as it is: laid over each other where most walls meet. None when the two
    do not fit each other."""
    if len(walls) < 4 or len(before) < 4:
        return None
    def span(ws, q):
        P = np.array([z for w in ws for z in _ends(w)]) / q
        return P.min(0), P.max(0)
    # both in feet
    a0, a1 = span(walls, ppf)
    b0, b1 = span(before, before_ppf)
    k = 3
    size = tuple(int(v) for v in np.ceil((np.maximum(a1 - a0, b1 - b0) * 2 + 8) * k))
    if max(size) > 4000:
        return None
    A = _mask(walls, ppf, (a0 - 1) * ppf, size, k).astype(float)
    B = _mask(before, before_ppf, (b0 - 1) * before_ppf, size, k).astype(float)
    corr = np.fft.irfft2(np.fft.rfft2(A) * np.conj(np.fft.rfft2(B)), s=A.shape)
    y, x = np.unravel_index(int(np.argmax(corr)), corr.shape)
    y, x = (y - A.shape[0] if y > A.shape[0] / 2 else y), (x - A.shape[1] if x > A.shape[1] / 2 else x)
    if corr.max() < 0.3 * min(A.sum(), B.sum()):
        return None
    lo = (b0 - 1) + np.array([-x, -y]) / k          # where the sheet's corner falls on the existing plan, in feet
    fat = _mask(before + _openings(before, before_ppf), before_ppf, lo * before_ppf, tuple(v * 2 for v in size), 2 * k, fat=0.7) > 0
    H, W = fat.shape
    out = []
    for w in walls:
        a, b = (z / ppf - (a0 - 1) for z in _ends(w))
        n = max(1, int(round(w["len_ft"])))
        flags = []
        for i in range(n):
            q = ((a + (b - a) * np.linspace(i / n, (i + 1) / n, 6)[:, None]) * 2 * k).astype(int)
            flags.append(fat[q[:, 1].clip(0, H - 1), q[:, 0].clip(0, W - 1)].mean() > 0.5)
        out += _split(w, flags, ppf)
    _lining(out, [tuple(z / before_ppf - lo for z in _ends(w)) for w in before], lambda z: z / ppf - (a0 - 1))
    return out


def _lining(walls, before, place):
    """A new stud wall set close against an old one falls on that old wall too. Of two walls side by side only the one that
    fits the old wall best is it. before: the old walls and place: a spot on the sheet, both in feet on the same grid."""
    def beside(p, q):
        """(feet between two parallel walls, feet they run side by side), or None"""
        u = p[1] - p[0]
        L = np.hypot(*u)
        u = u / max(L, 1e-9)
        v = q[1] - q[0]
        if abs(u @ v) < 0.98 * np.hypot(*v):
            return None
        t = sorted(((q[0] - p[0]) @ u, (q[1] - p[0]) @ u))
        return abs(((q[0] + q[1]) / 2 - p[0]) @ np.array([-u[1], u[0]])), min(L, t[1]) - max(0, t[0])
    P = [tuple(place(z) for z in _ends(w)) for w in walls]
    def off(i):
        got = [d for d, run in (g for g in (beside(P[i], q) for q in before) if g) if run > 0.4 * walls[i]["len_ft"]]
        return min(got, default=None)
    heart = np.mean([z for p in P for z in p], 0) if P else None
    def outer(i, j):        # on the outer side of the old wall it runs along: the line of its siding
        u = P[j][1] - P[j][0]
        n = np.array([-u[1], u[0]])
        return ((P[i][0] - P[j][0]) @ n) * ((heart - P[j][0]) @ n) < 0
    for i, w in enumerate(walls):
        if not w["stays"] or w["thick_in"] > 6:
            continue
        for j, v in enumerate(walls):
            g = i != j and v["stays"] and v["thick_in"] >= 1.3 * w["thick_in"] and beside(P[i], P[j])
            if g and 0.25 < g[0] < 1.6 and g[1] > 0.6 * w["len_ft"] and not outer(i, j):
                a, b = off(i), off(j)
                if a is not None and b is not None and a > b + 0.15:
                    w["stays"] = False
                    break




def by_fill(walls, before):
    """The walls told apart where the new ones are drawn solid black and the old ones open. That the old ones are open is
    seen on the plan of the house as it is. before: the walls of those plans. None when it is not drawn like that."""
    solid = lambda w: w["look"][0] > 0.75
    clear = lambda w: w["look"][0] < 0.25
    ft = lambda ws, on: sum(w["len_ft"] for w in ws if on(w))
    was, now = [w for w in before if w.get("look")], [w for w in walls if w.get("look")]
    if ft(was, bool) < 40 or ft(was, clear) < 0.8 * ft(was, bool) or not now:
        return None
    total = ft(now, bool)
    if ft(now, solid) < max(6, 0.04 * total) or ft(now, clear) < 0.2 * total or ft(now, solid) + ft(now, clear) < 0.75 * total:
        return None
    out = [{**w, "stays": not (w.get("look") and w["look"][0] >= 0.5)} for w in walls]
    return _with_windows(out)


def _with_windows(out):
    """A window between two new walls in line goes with them."""
    new = [w for w in out if not w["stays"]]
    for w in out:
        if w["stays"] and w["len_ft"] <= 8 and w["o"] != "x" and all(any(q["o"] == w["o"] and abs(q["c"] - w["c"]) < 0.05 * abs(w["b"] - w["a"]) + 3 and min(abs(q["a"] - e), abs(q["b"] - e)) < 6 for q in new) for e in (w["a"], w["b"])):
            w["stays"] = False
    return out


_FILL = r"(?:CROSS\s*-?\s*)?(?:HATCH(?:ED|ING)?|SHADED|SHADING|FILLED(?:\s+IN)?|POCH[EÉ]D?|SOLID\s+(?:BLACK|FILL|GR[AE]Y)|GR[AE]Y|BLACK)"
_WALL = r"(?:(?!INFILL)\w+\s+){0,4}(?:WALLS?|PARTITIONS?|CONSTRUCTION)(?:\s+TO\s+REMAIN)?"
_SHOWN = r"(?:\s+(?:ARE|IS|SHOWN|INDICATED|DRAWN|DENOTED|NOTED|AS|BY|IN|WITH|A)){1,4}\s+"
SHADED = re.compile(r"\bSHAD(?:ED|ING)\b.{0,30}\b(?:DENOTES?|INDICATES?|SHOWS?|REPRESENTS?|ARE|IS)\b.{0,20}\b(?:NEW|ADDITIONS?)\b|\b(?:NEW|ADDITIONS?)\b.{0,30}\bSHADED\b", re.I)       # a set that says so of its new parts
SAID = {k: re.compile(rf"\b{v}\s+{_WALL}{_SHOWN}{_FILL}\b|\b{_FILL}(?:\s+(?:AREAS?|WALLS?|PARTITIONS?))?\s+(?:INDICATES?|DENOTES?|SHOWS?|REPRESENTS?|ARE|IS)\s+(?:AN?\s+)?{v}\s+{_WALL}", re.I)
        for k, v in (("new", r"(?:NEW|PROPOSED)"), ("old", r"EXIST(?:ING|'?G)?\.?"))}


def said(words):
    """What a note on the sheet says about the walls drawn filled in or hatched: "new", "old", or None."""
    t = " ".join(w[4] for w in words)
    got = [k for k, x in SAID.items() if x.search(t)]
    return got[0] if len(got) == 1 else None


def ink(img, walls, ppf):
    """Gives each wall "ink": for each foot or so of it, the share of its inside, away from its two faces, that is not white."""
    H, W = img.shape
    for w in walls:
        a, b = _ends(w)
        d = b - a
        n = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-9) * w["thick_in"] / 12 * ppf
        m = max(1, int(round(w["len_ft"])))
        t, k = (np.arange(m * 14) + 0.5) / (m * 14), np.linspace(-0.27, 0.27, 7)
        q = ((a + d * t[:, None, None] + n * k[None, :, None]) * ZOOM).astype(int)
        dark = img[q[..., 1].clip(0, H - 1), q[..., 0].clip(0, W - 1)] < 235
        w["ink"] = [round(float(v), 2) for v in dark.reshape(m, -1).mean(1)]


def by_pen_and_fill(s):
    """A sheet that draws the old walls open with a gray pen and fills in the new ones says foot by foot which is which: a wall
    in a black pen can be part old and part new. Splits the walls of such a sheet that the pen called new."""
    if not all("ink" in w for w in s["walls"]):
        return
    feet = {g: np.array([v for w in s["walls"] if bool(w["stays"]) == g and w["thick_in"] < 12 for v in w["ink"]]) for g in (True, False)}
    if min(map(len, feet.values())) < 20 or (feet[True] < SOLID).mean() < 0.95 or (feet[False] >= SOLID).sum() < max(15, 0.3 * len(feet[False])):
        return
    s["walls"] = [x for w in s["walls"] for x in ([w] if w["stays"] else _split(w, [v < SOLID for v in w["ink"]], s["ppf"]))]
    _with_windows(s["walls"])
    s["told"] = "gray"


def by_note(live):
    """A note that says how the new walls, or the old ones, are drawn holds for every plan of the set."""
    kinds = {s["said"] for s in live if s.get("said")}
    if len(kinds) != 1:
        return
    kind = kinds.pop()
    import woodwalls as W
    use = [s for s in live if s.get("walls") and s.get("ppf") and not s.get("read") and not s.get("against") and not W.was(s) and s.get("told") in (None, "plan", "pen") and all("ink" in w for w in s["walls"])]
    feet = lambda on: sum(w["len_ft"] / len(w["ink"]) for s in use for w in s["walls"] if w["thick_in"] < 12 for v in w["ink"] if on(v))
    drawn = sum(np.hypot(r[2] - r[0], r[3] - r[1]) / s["ppf"] for s in use for r in s.get("hatch") or []) if kind == "new" else 0
    if min(max(drawn, feet(lambda v: v >= FILLED)), feet(lambda v: v < FILLED / 2)) < 10:        # all drawn alike: the note is about something else
        return
    for s in use:
        s["walls"] = [x for w in s["walls"] for x in _split(w, [(v >= FILLED) == (kind == "old") for v in w["ink"]], s["ppf"])]
        for w in s["walls"]:
            w.pop("ink")
        if kind == "new":
            _with_windows(s["walls"])
            if s.get("hatch"):
                s["walls"] = newfill.put(s["walls"], s["hatch"], s["ppf"], None)
        s["told"] = "note"


def _hatch(img, s, words):
    """The hatched strips as thick as a wall on the sheet's plan, as newfill.look gives them, or []."""
    im = newfill.hatched(img, words, s["walls"], s["ppf"])
    if (im == 0).sum() < (s["ppf"] * ZOOM) ** 2:            # not three feet of a 4 in wall
        return []
    got = newfill.look(im, s["walls"], s["ppf"], 0)
    return got[0]["walls"] if got else []


def mark(page, s, drawings, words):
    """Right after a sheet's walls are measured: by the key, when the sheet has one. What is left is settled in settle()."""
    s.pop("told", None)
    s.pop("fills", None)
    s.pop("said", None)
    s.pop("idle", None)
    s.pop("hatch", None)
    if not s.get("walls"):
        return
    if idle(words):
        s["idle"] = idle(words)
    s.pop("shaded", None)
    s.pop("names", None)
    if any(q[2] for q in names(words)):
        s["names"] = names(words)
    if SHADED.search(" ".join(w[4] for w in words)):
        s["shaded"] = True
    if said(words):
        s["said"] = said(words)
    keyed = any(OLD.search(q[4]) or NEW.search(q[4]) for q in _lines(words))
    if not keyed and len(s["walls"]) < 4:
        return
    img = picture(page)
    ink(img, s["walls"], s["ppf"])
    ages = cadlayers.ages([[*np.concatenate(_ends(w)), w["thick_in"] / 12 * s["ppf"]] for w in s["walls"]], drawings, page.rect, s["ppf"])
    if ages:                    # the file keeps new and existing walls apart: that is no guess
        s["walls"] = _laid(s["walls"], *ages, s["ppf"])
        if ages[1]:
            s["told"] = "layer"
            return
    fills = newfill.look(img, s["walls"], s["ppf"])
    more = newfill.alike(s["walls"], fills, s["ppf"])
    if more:
        ink(img, more, s["ppf"])
        s["walls"] += more
    if not keyed:
        s["fills"] = fills
        rows = _hatch(img, s, words)
        if rows:                # used when a note on one of the sheets says that new walls are drawn like that
            s["hatch"] = rows
        return
    samples = key(img, drawings, words)
    if samples["new"] and None in samples["tone"]["new"]:       # a shadow has the gray of a sample: then that gray fills walls
        raw = picture(page, shaded=True)
        again = key(raw, drawings, words)
        if any(t is not None for t in again["tone"]["new"]) and (raw != img).any():
            img, samples = raw, again
            ink(img, s["walls"], s["ppf"])
    got = by_key(img, s["walls"], samples, s["ppf"])
    if got and samples["old"] and samples["new"]:
        s["key"] = samples
    if got and any(w["stays"] for w in got):
        s["walls"], s["told"] = got, "key"
    tones = samples.get("tone") or {"old": [], "new": []}
    new = {t for t in tones["new"] if t is not None and not any(o is not None and newfill.same(o, t) for o in tones["old"])}
    if len(new) == 1:           # the key says which fill is new
        s["fills"] = [{**f, "key": True} for f in newfill.look(img, s["walls"], s["ppf"], new.pop())]
        if s["fills"]:
            s["walls"] = newfill.put(s["walls"], s["fills"][0]["walls"], s["ppf"], True if tones["old"] and not s.get("told") else None)
            s["told"] = "key"
        return
    color = painted(page, img, samples["at"]) if (samples.get("at") or {}).get("new") else None
    s["fills"] = [{**f, "key": True} for f in newfill.look(color, s["walls"], s["ppf"], 0)] if color is not None else []
    if s["fills"]:
        s["walls"] = newfill.put(s["walls"], s["fills"][0]["walls"], s["ppf"], True)
        s["told"] = "key"
        return
    s["fills"] = newfill.look(img, s["walls"], s["ppf"])
    lined = lambda q, tone: tone is None and 0.1 < q[0] + q[1] < 0.8
    if s.get("told") == "key" and samples["new"] and all(map(lined, samples["new"], tones["new"])) and not any(map(lined, samples["old"], tones["old"])):
        rows = _hatch(img, s, words)
        if rows:                # the key says that new walls are hatched: those that the lines alone did not give are added
            s["walls"] = newfill.put(s["walls"], rows, s["ppf"], None)
    elif not s.get("told"):     # words such as "existing wall" stand on the plan and nothing there is a key: a note can still say it
        rows = _hatch(img, s, words)
        if rows:
            s["hatch"] = rows


def _lines(words):
    """The written lines. On a scan the hatching of a sample is read as a sign or two behind the words, and the words run together."""
    import wallsense
    return [(*q[:4], RUN_ON.sub(r"\1 \2", q[4])) for q in wallsense.text_lines(_in_full([w for w in words if re.search(r"[A-Za-z0-9]|\(\u20ac\)|\(\u00a3\)", w[4])]))]


def _in_full(words):
    """"(N) 2x4 STUD WALL" and "(E) WALL" written out as NEW and EXISTING. What the reader made of the sample in front of them goes."""
    rows = {}
    for i, w in enumerate(words):
        if len(w) > 6:
            rows.setdefault((w[5], w[6]), []).append(i)
    out, gone = list(words), set()
    for at in rows.values():
        at.sort(key=lambda i: words[i][0])
        n = next((n for n, i in enumerate(at) if SHORT.search(words[i][4])), None)
        if n is None or n > 2 or not re.search(r"\b(?:WALLS?|PARTITIONS?|CONSTRUCTION)\b", " ".join(words[i][4] for i in at[n + 1:]), re.I):
            continue
        w = words[at[n]]
        out[at[n]] = (*w[:4], "NEW" if SHORT.search(w[4])[1] == "N" else "EXISTING", *w[5:])
        gone |= set(at[:n])
    return [w for i, w in enumerate(out) if i not in gone]


def idle(words):
    """[(x, y)] of the notes that say no work is done on the floor they stand on. Such a note can run over three lines."""
    import wallsense
    lines, out = wallsense.text_lines(words), []
    for x0, y0, x1, y1, t in lines:
        if not re.search(r"\bNO\b|\bFLOOR\b|\bLEVEL\b", t, re.I) or len(t) > 70:
            continue
        said, foot, h = t, y1, max(y1 - y0, 1)
        for _ in range(2):
            if IDLE.search(said):
                break
            under = [q for q in lines if abs(q[0] - x0) < 3 * h and 0 < q[3] - foot < 2 * h and q[1] > foot - 0.6 * h and 0.6 * h < q[3] - q[1] < 1.6 * h]
            if not under:
                break
            q = min(under, key=lambda q: q[3])
            said, foot = said + " " + q[4], q[3]
        if IDLE.search(said):
            out.append([round(float(x0 + x1) / 2, 1), round(float(y0 + foot) / 2, 1)])
    return out


def by_idle(s):
    """The walls of a drawing that carries the note "no new work at this floor", or says so in its title, are there already."""
    for title, _, _, at in drawings_of(s):
        if not at:
            continue
        box = np.array([np.concatenate(_ends(s["walls"][i])) for i in at], float)
        x, y = box[:, [0, 2]], box[:, [1, 3]]
        if IDLE.search(title or "") or any(x.min() < a < x.max() and y.min() < b < y.max() for a, b in s.get("idle") or []):
            for i in at:
                s["walls"][i]["stays"] = True
            s["told"] = s.get("told") or "idle"


def names(words):
    """[(x, y, whether it says "existing")] of the rooms named on a plan: "EXISTING FAMILY ROOM", "(E) CLOSET", or EXISTING on
    the line above the name."""
    import proof, wallsense
    lines = [q for q in wallsense.text_lines(words) if len(q[4]) <= 40]
    alone = [q for q in lines if BARE_OLD.fullmatch(q[4])]
    out = []
    for x0, y0, x1, y1, t in lines:
        if not proof.ROOM.search(t) or re.search(r"\bPLANS?\b|\bSCALE\b|\bWALLS?\b|\bFLOOR\b", t, re.I):
            continue
        x, h = (x0 + x1) / 2, max(y1 - y0, 1)
        old = bool(re.search(r"\bEXIST|\bEX\.|\(E\)", t, re.I)) or any(abs((q[0] + q[2]) / 2 - x) < 3 * h and 0 < y0 - q[1] < 2.5 * h for q in alone)
        out.append([round(float(x), 1), round(float(y0 + y1) / 2, 1), old])
    return out


def _by_a_room(rows, rooms, ppf):
    """[(feet, whether the room nearest to it is called existing)] for lines cut in pieces of about a foot."""
    at, old = np.array([r[:2] for r in rooms], float), [bool(r[2]) for r in rooms]
    out = []
    for x0, y0, x1, y1 in rows:
        ft = float(np.hypot(x1 - x0, y1 - y0)) / ppf
        n = max(1, int(round(ft)))
        for i in range(n):
            t = (i + 0.5) / n
            d = np.hypot(at[:, 0] - x0 - (x1 - x0) * t, at[:, 1] - y0 - (y1 - y0) * t)
            if d.min() < 20 * ppf:
                out.append((ft / n, old[int(d.argmin())]))
    return out


def by_names(live):
    """Rooms called existing next to rooms that are not: when one fill goes round the others and next to none of it round the
    existing ones, that fill is new work on every plan of the set. For a set with no key and no plan of the house as it is."""
    import woodwalls as W
    use = [s for s in live if s.get("walls") and s.get("ppf") and not s.get("read") and not s.get("against") and not W.was(s)]
    if any(W.was(s) and s.get("walls") and W.stories(s) for s in live) or any(s.get("told") for s in use if W.stories(s)):
        return
    tone = None
    for s in use:
        rooms = s.get("names") or []
        if sum(r[2] for r in rooms) < 3 or all(r[2] for r in rooms):
            continue
        for f in s.get("fills") or []:
            rest = [w for w in newfill.put(s["walls"], f["walls"], s["ppf"]) if not w.get("filled") and w["thick_in"] < 12]
            new, old = (_by_a_room(rows, rooms, s["ppf"]) for rows in ([r[:4] for r in f["walls"]], [np.concatenate(_ends(w)) for w in rest]))
            share = lambda got: sum(ft for ft, o in got if o) / max(sum(ft for ft, _ in got), 1e-9)
            if min(sum(ft for ft, _ in q) for q in (new, old)) >= 20 and share(new) <= 0.35 and share(old) >= 0.75:
                tone = f["tone"]
    if tone is None:
        return
    for s in use:
        for f in s.get("fills") or []:
            if newfill.same(f["tone"], tone) and W.stories(s):
                s["walls"] = newfill.put(s["walls"], f["walls"], s["ppf"], True)
                s["told"] = "names"
                break


def drawings_of(s, walls=None):
    """A sheet's walls drawing by drawing: [(title, the floors it shows, whether it shows the house as it is now, places in walls)]."""
    import wallsense, woodwalls as W
    walls = s.get("walls") or [] if walls is None else walls
    heads, at = s.get("plans") or [], s.get("plan_at") or []
    floors = lambda t: {k for k in W.stories({"title": t, "also": s.get("also")}) if not k.startswith("UNIT")}
    if not walls:
        return []
    if len(heads) < 2 or len(at) != len(heads):
        return [(W.titles(s), floors(W.titles(s)), W.was(s), list(range(len(walls))))]
    box = np.array([[*z, w["thick_in"]] for w in walls for z in [np.concatenate(_ends(w))]], float)
    of = wallsense.view_of_groups([{"x": x, "y": y} for x, y in at], box, s["ppf"])
    out = []
    for k in sorted(set(of.tolist())):
        t = heads[k] if k >= 0 else ""
        says = W.was({"title": t}) or not W.NOW.search(t) and W.was(s)
        out.append((t, floors(t), says, np.nonzero(of == k)[0].tolist()))
    return out


def _as_it_is(live):
    """Every drawing in the set that shows a floor as it is now: [(sheet, floors, walls, points per foot, beside the new one)]."""
    out = []
    for q in live:
        if not q.get("ppf"):
            continue
        for ws, beside in ((q.get("walls") or [], False), (q.get("before") or [], True)):
            for _, floors, old, i in drawings_of(q, ws):
                if floors and (old or beside) and len(i) > 3:
                    out.append((q, floors, [ws[j] for j in i], q["ppf"], beside))
    return out


def _proven(s, was):
    """Whether the sheet's key can be trusted: the walls of the house as it is look like the key's old walls, or were drawn
    over to look like them on the new plan. Some drawings have a key and do not follow it."""
    if not s.get("key"):
        return False
    old, new = (np.array(s["key"][k]).reshape(-1, 3) for k in ("old", "new"))
    ft = lambda ws: sum(w["len_ft"] for w in ws)
    like = lambda ws: ft(w for w in ws if w.get("look") and np.abs(old - w["look"]).sum(1).min() < np.abs(new - w["look"]).sum(1).min()) / max(ft(ws), 1e-9)
    floors = set().union(*[f for _, f, _, _ in drawings_of(s)])
    here = ft(w for w in s["walls"] if w.get("stays")) / max(ft(s["walls"]), 1e-9)
    return any(q >= 0.6 or here > q + 0.25 for q in (like(ws) for _, f, ws, _, _ in was if f & floors and any(w.get("look") for w in ws)))


def by_plans(s, was):
    """The sheet's walls told apart floor by floor, each drawing against the drawings of that floor as it is now. was: from
    _as_it_is. None when no drawing fits. A drawing that itself shows the house as it is holds no new wall."""
    ft = lambda ws: sum(w["len_ft"] for w in ws)
    out, any_ = [], False
    for _, floors, old, i in drawings_of(s):
        ws, best = [s["walls"][j] for j in i], None
        if old:
            best = [{**w, "stays": True} for w in ws]
        elif floors:
            for q, f, before, ppf, beside in was:
                if f != floors:
                    continue
                if beside and q is s and ft(before) < 0.25 * ft(ws):      # nothing much stands there now, such as an open attic
                    best = [{**w, "stays": False} for w in ws]
                    break
                got = by_plan(ws, s["ppf"], before, ppf)
                if got and any(w["stays"] for w in got) and (not best or ft(w for w in got if w["stays"]) > ft(w for w in best if w["stays"])):
                    best = got
        any_ |= best is not None
        out += best or ws
    return out if any_ else None


def settle(p):
    """For the whole set: compares each plan with the plan of the same floor as it is now, and takes a gray pen for what is
    there when the set is a remodel. Writes one note on each sheet it settled."""
    import planfix, woodwalls as W
    live = W._live(p)
    was = W.was
    W.lettered(live)
    house = lambda q: was(q) and not (q.get("lot") or not W.stories(q) and re.search(r"\bSITE\b|\bPLOT\b|\bSURVEY", W.titles(q), re.I))       # its walls, not the lines of the lot
    remodel = any(was(s) or (s.get("framing") or {}).get("stays") or s.get("before") or s.get("told") == "key" and any(w.get("stays") for w in s["walls"]) or REMODEL.search(W.titles(s)) for s in live)
    now = _as_it_is(live)
    fresh = {s["id"] for s in live if s.get("walls") and s.get("ppf") and not s.get("read") and not s.get("against") and not was(s)}
    for s in live:
        if s["id"] in fresh:
            got = None if s.get("told") else by_fill(s["walls"], [w for q in live if q is not s and house(q) for w in q.get("walls") or []])
            if got:
                s["walls"], s["told"] = got, "fill"
            gray = sum(w["len_ft"] for w in s["walls"] if w.get("gray"))
            pen = not s.get("told") and remodel and 0.05 < gray / max(sum(w["len_ft"] for w in s["walls"]), 1e-9) < 0.97
            if s.get("told") not in ("fill", "layer"):
                sure = _proven(s, now)
                said = s.get("told") or sure and "key"
                got = by_plans({**s, "walls": [{**w, "_said": w.get("stays")} for w in s["walls"]]}, now)
                if said == "key" and not s.get("key") and not any(f.get("key") for f in s.get("fills") or []):      # a note beside a small box can pass for one half of a key
                    ft = sum(w["len_ft"] for w in s["walls"] if not w.get("stays"))
                    if ft < 0.05 * sum(w["len_ft"] for w in s["walls"]):
                        said = s["told"] = None
                        for w in [*s["walls"], *(got or [])]:
                            w["_said"] = None
                        for w in s["walls"]:
                            w["stays"] = False
                if got:
                    if sure:
                        edge = [dict(w) for w in got]
                        W.mark_outside(edge, [], s["ppf"])
                        for w, q in zip(got, edge):
                            w["_edge"] = q.get("outside")
                    for w in got:           # what the key calls old stays old; a window in an old outside wall can look new to it
                        w["stays"] = bool(w["_said"] or w.get("stays") and (not sure or w["_said"] is not None and w["len_ft"] <= 8 and w["_edge"]))
                        w.pop("_edge", None)
                    s["walls"], s["told"] = got, said or "plan"
                elif pen:
                    for w in s["walls"]:
                        w["stays"] = bool(w.get("gray"))
                    s["told"] = "pen"
                    by_pen_and_fill(s)
                for w in s["walls"]:
                    w.pop("_said", None)
                if s.get("told") in (None, "plan") and underlay.tell(s, live):       # the lines of the existing plan itself
                    s["told"] = "plan"
            fill = None if s.get("told") == "fill" else newfill.proven(s, [q for q in live if q is not s and house(q)], [q for q in live if q is not s and not was(q) and not re.search(r"DIAGRAM", W.titles(q), re.I)]) if remodel and not any(f.get("key") for f in s.get("fills") or []) else None
            if fill and s.get("told") == "plan" and any(q.get("shaded") for q in live) and newfill.agrees(s["walls"], fill, s["ppf"]):
                for w in s["walls"]:        # two signs say the same: what stands on the old plan is open and the filled walls stand where there was none
                    w["stays"] = True
            elif fill and s.get("told"):    # other signs have told old from new here already, and they are surer
                fill = None
            if fill:            # drawn filled in here and nowhere on the plans of the house as it is
                s["walls"] = newfill.put(s["walls"], fill["walls"], s["ppf"], None if s.get("told") else True)
                s["told"] = s.get("told") or "gray"
            for w in s["walls"]:
                if w.get("filled"):
                    w["stays"] = False
    by_note([s for s in live if s["id"] in fresh])
    by_names(live)
    for s in live:
        if s["id"] in fresh:
            if any(w.get("laid") for w in s["walls"]):      # the layers are surer than any of it
                for w in s["walls"]:
                    if w.get("laid"):
                        w["stays"] = True
                s["told"] = s.get("told") or "layer"
            if s.get("idle") or any(IDLE.search(h) for h in s.get("plans") or []):
                by_idle(s)
            s["against"] = True
    planfix.run(p)              # what you traced and marked yourself goes over all of it
    keep = p["info"].get("price_existing")
    for s in live:
        s["notes"] = [n for n in s.get("notes") or [] if not n.startswith(NOTE)]
        if s.get("told") and s.get("walls"):
            ft = sum(w["len_ft"] for w in s["walls"] if w.get("stays"))
            all_ = sum(w["len_ft"] for w in s["walls"])
            how = {"layer": "the file keeps them on a layer of their own", "key": "the key on this sheet shows how they are drawn", "fill": "the new walls are drawn solid black and these are not", "gray": "the new walls are filled in and these are not", "note": "a note on the plans says how the new walls are drawn", "plan": "they stand in the same place on the existing plan", "pen": "they are drawn in gray and the new work in black", "names": "the new walls are filled in round the rooms that are not called existing", "idle": "the plan says no new work is done on that floor", "you": "as you marked them"}[s["told"]]
            s["notes"].append(NOTE + f"{ft:,.0f} of {all_:,.0f} ft of wall on this sheet are there already ({how}). " + ("You chose to price them too." if keep else "They are not priced."))
        s["remodel"] = remodel


def there(w, p):
    """Whether this wall is left out of the price because it stands already."""
    return bool(w.get("stays")) and not p["info"].get("price_existing")
