"""Checks of the walls against what else is printed on the sheet: where the printed dimensions start and end, how large they
say the plan is, whether each named room has walls round it, and the floor areas the drawings give. The results are kept on
the sheet as s["proof"]; app/surety.py turns them into words."""
import re

import numpy as np

import wallsense

ROOM = re.compile(r"\b(?:BED\s?ROOM|BED\s*\d|BED\s?RM|B\.?R\.?\s?\d|BATH(?:ROOM)?|POWDER|TOILET|KITCHEN|KIT\.?|DINING|LIVING|FAMILY\s*(?:ROOM|RM)|GREAT\s*(?:ROOM|RM)|OFFICE|STUDY|DEN|LIBRARY|LAUNDRY|"
                  r"LNDRY|PANTRY|MUD\s*(?:ROOM|RM)|CLOSET|W\.?I\.?C\.?|FOYER|ENTRY|HALL|STORAGE|UTILITY|MECH(?:ANICAL)?|GARAGE|PLAY\s*ROOM|STUDIO|ENSUITE|SUITE|LOFT|SUN\s*ROOM|"
                  r"(?:GUEST|SITTING|MEDIA|GAME|BONUS|REC(?:REATION)?)\s*(?:ROOM|RM)|BUNK|EXERCISE|SAUNA|BREAKFAST|WORKSHOP)\b", re.I)
OPEN = re.compile(r"\b(?:DECK|PATIO|PORCH|TERRACE|BALCONY|CRAWL\s*SPACE|DRIVEWAY|YARD|PORTICO|CARPORT|PERGOLA|(?:LOWER|FLAT|EXISTING)?\s*ROOF(?!\s*(?:DECK|ED|ING))(?:\s+BELOW)?)\b", re.I)
AREA = re.compile(r"(\d{1,2},\d{3}|\d{3,4})(?:\.\d+)?\s*(?:G\.?\s?)?(?:S\.?\s?F\.?\b|SQ\.?\s*(?:FT\.?|FEET)|SQUARE\s+FEET)", re.I)
WHOLE = re.compile(r"FLOOR|LEVEL|FOOTPRINT|BASEMENT|TOTAL|LIVING\s+AREA|GROSS|GFA|HOUSE", re.I)


def _boxes(s):
    """(x0, y0, x1, y1) of each wall with its thickness, in points, and whether it is slanted."""
    out = []
    for w in s.get("walls") or []:
        t = w["thick_in"] / 24 * s["ppf"]
        if w["o"] == "x":
            (a, b), (c, d) = w["p"]
            out.append((min(a, c), min(b, d), max(a, c), max(b, d), 1))
        elif w["o"] == "h":
            out.append((min(w["a"], w["b"]), w["c"] - t, max(w["a"], w["b"]), w["c"] + t, 0))
        else:
            out.append((w["c"] - t, min(w["a"], w["b"]), w["c"] + t, max(w["a"], w["b"]), 0))
    return np.array(out, float).reshape(-1, 5)


def dimensions(drawings, words, ppf):
    """[(axis, start, end, across, feet)] for each printed dimension whose line has marks as far apart as its number says."""
    said = [(*q[:4], wallsense.printed_ft(q[4]), q[2] - q[0] < q[3] - q[1]) for q in wallsense.text_lines(words)]
    said = [q for q in said if q[4] and q[4] >= 2]
    S = [(p.x, p.y, q.x, q.y) for d in drawings if d.get("type") != "f" for it in d["items"] if it[0] == "l" for p, q in [it[1:3]]]
    S += [(it[1].x0, it[1].y0, it[1].x1, it[1].y1) for d in drawings for it in d["items"] if it[0] == "re" and min(it[1].width, it[1].height) < 1 < max(it[1].width, it[1].height)]
    S = np.array(S, float).reshape(-1, 4)
    if not said or not len(S):
        return []
    d = np.abs(S[:, 2:] - S[:, :2])
    L = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    out = []
    for x0, y0, x1, y1, ft, down in said:
        k = 1 if down else 0
        tall = (x1 - x0) if down else (y1 - y0)
        mid, m = ((y0 + y1) / 2, (x0 + x1) / 2) if down else ((x0 + x1) / 2, (y0 + y1) / 2)
        want = ft * ppf
        lo, hi = np.minimum(S[:, k], S[:, k + 2]), np.maximum(S[:, k], S[:, k + 2])
        flat = (d[:, 1 - k] <= 0.02 * L) & (np.abs(S[:, 1 - k] - m) < 1.6 * tall) & (L > tall) & (lo < mid + want) & (hi > mid - want)
        best = None
        for c in np.unique(np.round(S[flat, 1 - k], 1)):
            a, b = np.minimum(S[:, 1 - k], S[:, 3 - k]), np.maximum(S[:, 1 - k], S[:, 3 - k])
            x = np.unique(np.round(((S[:, k] + S[:, k + 2]) / 2)[(d[:, 1 - k] > 0.3 * L) & (a <= c + 0.5) & (b >= c - 0.5)], 1))
            x = x[np.abs(x - mid) < want + 2 * tall]
            if len(x) < 2:
                continue
            gap = x[None, :] - x[:, None]
            i, j = np.nonzero(np.abs(gap - want) < max(0.008 * want, 1.2))
            for u, v in zip(x[i], x[j]):
                off = abs((u + v) / 2 - mid)
                if u - tall < mid < v + tall and (best is None or off < best[0]):
                    best = (off, float(u), float(v), float(c))
        if best and best[0] < 0.5 * want + 2 * tall:
            out.append((k, best[1], best[2], best[3], ft))
    return out


def printed_scale(drawings, words):
    """(points to a foot, dimensions that agree, dimensions looked at) from the printed dimensions alone: each says how many
    feet lie between two marks on its line. A sheet printed smaller than its scale note says is found out by it."""
    said = [(*q[:4], wallsense.printed_ft(q[4]), q[2] - q[0] < q[3] - q[1]) for q in wallsense.text_lines(words)]
    said = [q for q in said if q[4] and 3 <= q[4] <= 120][:400]
    S = [(p.x, p.y, q.x, q.y) for d in drawings if d.get("type") != "f" for it in d["items"] if it[0] == "l" for p, q in [it[1:3]]]
    S += [(it[1].x0, it[1].y0, it[1].x1, it[1].y1) for d in drawings for it in d["items"] if it[0] == "re" and min(it[1].width, it[1].height) < 1 < max(it[1].width, it[1].height)]
    S = np.array(S, float).reshape(-1, 4)
    if len(said) < 4 or not len(S):
        return None
    d = np.abs(S[:, 2:] - S[:, :2])
    L = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    lo, hi = np.minimum(S[:, :2], S[:, 2:]), np.maximum(S[:, :2], S[:, 2:])
    votes = []
    for x0, y0, x1, y1, ft, down in said:
        k, tall = int(down), (x1 - x0) if down else (y1 - y0)
        mid, m = ((y0 + y1) / 2, (x0 + x1) / 2) if down else ((x0 + x1) / 2, (y0 + y1) / 2)
        flat = (d[:, 1 - k] <= 0.02 * L) & (np.abs(S[:, 1 - k] - m) < 1.6 * tall) & (L > tall) & (lo[:, k] < mid + 40 * ft) & (hi[:, k] > mid - 40 * ft)
        got = set()
        for c in np.unique(np.round(S[flat, 1 - k], 1))[:12]:
            x = np.unique(np.round(((S[:, k] + S[:, k + 2]) / 2)[(d[:, 1 - k] > 0.3 * L) & (lo[:, 1 - k] <= c + 0.5) & (hi[:, 1 - k] >= c - 0.5)], 1))
            left, right = x[x < mid][-6:], x[x > mid][:6]          # the marks on either side, the number about midway
            for a in left:
                for b in right:
                    if abs((a + b) / 2 - mid) < max(1.5 * tall, 0.06 * (b - a)) and 2 < (b - a) / ft < 80:
                        got.add(round(float(b - a) / ft, 3))
        votes.append(got)
    all_ = np.array(sorted({v for g in votes for v in g}))
    if not len(all_):
        return None
    agree = lambda v: [g for g in votes if any(abs(q / v - 1) < 0.012 for q in g)]
    count = {v: len(agree(v)) for v in all_.tolist()}
    best = max(v for v in count if count[v] >= 0.85 * max(count.values()))          # the treads of a stair agree too, on a small scale
    near = [min(g, key=lambda q: abs(q - best)) for g in agree(best)]
    return round(float(np.median(near)), 3), len(near), len(said)


def dimension_ends(s, dims):
    """[(axis, place, has a wall)]: the ends of the dimensions that stand beside or in the plan, each place once."""
    B = _boxes(s)
    if not len(B):
        return []
    ppf, got = s["ppf"], {}
    near = 0.75 * ppf
    lo, hi = B[:, :2].min(0), B[:, 2:4].max(0)
    for k, a, b, across, _ in dims:
        if not lo[1 - k] - 12 * ppf < across < hi[1 - k] + 12 * ppf:
            continue
        if min(b, hi[k]) - max(a, lo[k]) < 0.5 * (b - a):           # it belongs to another drawing on the sheet
            continue
        run = (B[:, 1 - k + 2] - B[:, 1 - k] > B[:, k + 2] - B[:, k]) | (B[:, 4] > 0)           # walls that stand across the dimension
        for x in (a, b):
            key = (k, round(x / ppf * 2))
            hit = bool((run & (B[:, k] - near <= x) & (B[:, k + 2] + near >= x)).any())
            got[key] = got.get(key, False) or hit
    return [(k, x / 2, h) for (k, x), h in got.items()]


def sides(s, x, y, only=None):
    """On how many of its four sides a place on the plan has a wall, looking out along nine lines a side. only: a choice of walls."""
    B = _boxes({**s, "walls": [w for w in s["walls"] if only is None or only(w)]})
    if not len(B):
        return 0
    c, ppf, n = (x, y), s["ppf"], 0
    for k in (0, 1):
        for way in (-1, 1):
            hit = 0
            for off in np.linspace(-3, 3, 9) * ppf:
                at = c[1 - k] + off
                far = ((B[:, k] + B[:, k + 2]) / 2 - c[k]) * way
                hit += bool(((B[:, 1 - k] <= at) & (B[:, 3 - k] >= at) & (far > 0.5 * ppf) & (far < 24 * ppf)).any())
            n += hit >= 3
    return n


def rooms(s, words):
    """[(name, x, y, sides with a wall, open)] for each room name on the plan. open: a deck, a patio or a crawl space."""
    B = _boxes(s)
    if not len(B):
        return []
    ppf, out = s["ppf"], []
    lo, hi = B[:, :2].min(0) - 3 * ppf, B[:, 2:4].max(0) + 3 * ppf
    for x0, y0, x1, y1, t in wallsense.text_lines(words):
        kind = "open" if OPEN.search(t) else "room" if ROOM.search(t) else ""
        if not kind or len(t) > 28 or re.search(r"\b(?:PLAN|SCALE|NEW|REMOVE|SEE|TYP|DOOR|WALLS?|LIGHT|ABOVE|BELOW|PEAK|MINIMUMS?|FLOOR(?!\w))\b", t, re.I):
            continue
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        if lo[0] <= x <= hi[0] and lo[1] <= y <= hi[1]:
            out.append((t.strip(), round(float(x), 1), round(float(y), 1), sides(s, x, y), kind == "open"))
    return out


def areas(words):
    """The areas in square feet that the sheet prints for a whole floor, not for one room."""
    out = []
    lines = wallsense.text_lines(words)
    for q in lines:
        for m in AREA.finditer(q[4]):
            v = float(m.group(1).replace(",", ""))
            near = " ".join(r[4] for r in lines if abs(r[0] - q[0]) < 120 and abs(r[1] - q[1]) < 2.2 * max(q[3] - q[1], 6))
            if v >= 300 and WHOLE.search(near):
                out.append((v, near[:80]))
    return out[:12]


def strings(dims, ppf, least=8):
    """The dimensions that follow each other on one line, joined: a string of them starts and ends at the outside of the
    building or of a room, where the single ones often stop at the middle of a window. Those of least feet and over."""
    out = []
    for k, a, b, c, _ in sorted(dims, key=lambda t: (t[0], round(t[3]), t[1])):
        if out and out[-1][0] == k and abs(out[-1][3] - c) < 2 and a - out[-1][2] < 0.3 * ppf:
            out[-1][2] = max(out[-1][2], b)
        else:
            out.append([k, a, b, c, 0])
    return [q for q in out if q[2] - q[1] >= least * ppf]


def footprint(s):
    """Square feet inside the walls of the sheet, doors and windows closed."""
    from PIL import Image, ImageDraw
    from scipy import ndimage
    B = _boxes(s)
    if not len(B):
        return 0
    k = s["ppf"] / 2            # half a foot to a dot
    lo, hi = B[:, :2].min(0) / k - 12, B[:, 2:4].max(0) / k + 12
    if max(hi - lo) > 2000:
        return 0
    im = Image.new("L", tuple(int(v) + 1 for v in hi - lo), 0)
    pen = ImageDraw.Draw(im)
    for w, (x0, y0, x1, y1, slant) in zip(s["walls"], B):
        if slant:
            pen.line([v / k - lo[n % 2] for n, v in enumerate((*w["p"][0], *w["p"][1]))], fill=1)
        else:
            pen.rectangle([x0 / k - lo[0], y0 / k - lo[1], x1 / k - lo[0], y1 / k - lo[1]], fill=1)
    on = np.asarray(im) > 0
    n = 9
    shut = ndimage.binary_closing(np.pad(on, n), structure=np.ones((1, 2 * n + 1))) | ndimage.binary_closing(np.pad(on, n), structure=np.ones((2 * n + 1, 1)))
    full = ndimage.binary_opening(ndimage.binary_fill_holes(shut), iterations=4)
    return float(full.sum()) / 4


def patches(s):
    """(feet, all) of the new walls: how many are short pieces in line with a wall that stands there already. A window in an
    old wall can look like that."""
    import woodwalls as W
    ppf, walls = s.get("ppf") or 1, s.get("walls") or []
    old = [w for w in walls if w.get("stays") and w["o"] != "x"]
    new = [w for w in walls if w["code"] in W.WALLS]
    part = sum(w["len_ft"] for w in new if w["o"] != "x" and any(q["o"] == w["o"] and abs(q["c"] - w["c"]) < 0.5 * ppf and min(abs(q["a"] - w["b"]), abs(q["b"] - w["a"])) < 4 * ppf for q in old))
    return part, sum(w["len_ft"] for w in new)


def beside(s):
    """Feet of new outside wall with another wall close along its inner side. Eaves, a roof below and the rail of a deck look
    like that."""
    import woodwalls as W
    ppf, walls, out = s.get("ppf") or 1, [w for w in s.get("walls") or [] if w["o"] != "x"], 0
    for w in walls:
        if w.get("outside") and w["code"] in W.WALLS:
            near = sorted((max(q["a"], w["a"]), min(q["b"], w["b"])) for q in walls if q["o"] == w["o"] and 0.75 * ppf < abs(q["c"] - w["c"]) < 3.2 * ppf)
            got, end = 0, w["a"]
            for a, b in near:
                got, end = got + max(0, b - max(a, end)), max(end, b)
            if got > 0.45 * (w["b"] - w["a"]):
                out += w["len_ft"]
    return out


def read(s, drawings, words):
    """Everything there is to hold the walls of one sheet against."""
    if not s.get("walls") or not s.get("ppf"):
        return None
    ends = dimension_ends(s, strings(dimensions(drawings, words, s["ppf"]), s["ppf"]))
    named = rooms(s, words)
    return {"ends": len(ends), "ends_ok": sum(h for _, _, h in ends), "rooms": sum(not q[4] for q in named),
            "rooms_ok": sum(not q[4] and q[3] >= 3 for q in named), "open": [[q[0], q[1], q[2]] for q in named if q[4] and q[3] == 4],
            "areas": [[a, t] for a, t in areas(words)], "footprint": round(footprint(s))}
