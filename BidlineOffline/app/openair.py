"""Lines that are not walls of the house because the open air is on both sides of them: the edges and railings of decks,
porches and patios, and roof and overhang lines drawn outside the outside walls.

The wall reader takes any pair of lines a wall thickness apart for a wall, and a deck edge is drawn just so. woodwalls.indoors
already tells inside from outside; here the spaces a plan names as a deck, porch, patio, terrace or balcony are counted as
outside too, and every priced wall with outside on both sides is taken out of the price (it stays on the sheet, switched off). Nothing is taken out when that would be
much of the sheet, or when the space named so also holds a named room. The rule is BidLine's own."""
import re

import numpy as np

import proof
import woodwalls

NAMES = re.compile(r"\b(?:DECK|PATIO|PORCH|TERRACE|BALCONY|VERANDA|LANAI|STOOP|PERGOLA|PORTICO)\b", re.I)
SHUT = re.compile(r"\b(?:ENCLOSED|SUN|THREE|3|FOUR|4|SEASONS?|HEATED|SLEEPING)\b", re.I)          # a porch that is a room
WELL = re.compile(r"\b(?:WINDOW|EGRESS|LIGHT|AREA)\W*WELLS?\b|\bAREAWAY\b|\bPLANTING\s+BEDS?\b|\bPLANTERS?\b", re.I)
OTHERS = re.compile(r"\W*(?:(?:AREA|SPACE|LEVEL)\W+)?(?:N\.?\s?I\.?\s?C\.?|NOT\s+IN\s+(?:THIS\s+|THE\s+)?(?:CONTRACT|SCOPE)|NO\s+WORK)(?:\W+(?:NOT\s+IN\s+CONTRACT|AREA|SPACE|N\.?I\.?C\.?))?\W*$", re.I)
WHOLE = 60                      # SF: a smaller space marked "not in contract" is a cabinet or a machine
PIT = 90                        # SF: a larger space is no window well or planting bed
BIG = 700                       # SF: a larger space is no deck
MOST = 0.35                     # of the sheet's walls: more than this is not taken out
NEAR = 20                       # ft from a named room that the walls do not shut in: nothing is taken there
LOOSE = 0.25                    # of its edge: a shape without a named room that has no line along more than this is not shut in
FACING = 0.4                    # and when less than this of its edge looks outside, the house stands round it
CLOSE = 14                      # ft from a room's name: a wall that stands alone and is this near, with nothing between, is that room's
FULL = 0.7                      # of the feet of wall are filled in: then an open pair of lines that touches none of them is a sofa, a rail or a box
LITTLE = 26                     # ft, all the open lines that hang together: more than this is a part of the building
NOTE = "Open air: "
ALONE, FAR, MANY = 12, 2.5, 3            # ft: a line this long that no wall comes this near is a roof edge or the edge of a deck


def _ends(w):
    return (w["p"][0], w["p"][1]) if w["o"] == "x" else ((w["a"], w["c"]), (w["b"], w["c"])) if w["o"] == "h" else ((w["c"], w["a"]), (w["c"], w["b"]))


def spaces(s, words):
    """([(x, y)] of the names of decks and porches on the plan, [(x, y)] of the names of its rooms)."""
    out, rooms = [], []
    for t, x, y, _, open_ in proof.rooms(s, words):
        if NAMES.search(t) and not SHUT.search(t):
            out.append((x, y))
        elif not open_ and not t.rstrip().endswith(":"):       # "LIVING: 2030 S.F." is a line of a table
            rooms.append((x, y))
    return out, rooms


def wells(words):
    """[(x, y)] of the names of window wells, areaways and planting beds: open to the sky, and their sides are not framed.
    The name often stands on two or three lines, one word on each."""
    import wallsense
    lines, out = wallsense.text_lines(words), []
    for i, (x0, y0, x1, y1, t) in enumerate(lines):
        if len(t) > 28:
            continue
        said, top, h, x = t, y0, max(y1 - y0, 1), (x0 + x1) / 2
        for _ in range(2):          # the words over it
            up = [q for q in lines if len(q[4]) < 20 and abs((q[0] + q[2]) / 2 - x) < 2.5 * h and 0 < top - q[1] < 1.9 * h]
            if WELL.search(said) or not up or not re.search(r"^\W*(?:WINDOW\s+)?(?:WELL|BED)S?\b", said, re.I):
                break
            q = max(up, key=lambda q: q[1])
            said, top = q[4] + " " + said, q[1]
        if WELL.search(said):
            out.append((round(float(x), 1), round(float((top + y1) / 2), 1)))
    return out


def not_ours(words):
    """[(x, y)] of the notes that say a part of the plan is not in the contract, on a line of their own."""
    import wallsense
    return [(round(float(x0 + x1) / 2, 1), round(float(y0 + y1) / 2, 1)) for x0, y0, x1, y1, t in wallsense.text_lines(words) if OTHERS.match(t)]


def around(walls, rooms, ppf, spots, named, metal=False):
    """The places in walls of those round a part of the plan that is not in the contract: that part on one side, and it again or the
    open air on the other. A wall between that part and the rest of the plan stays, and so does a space that has a room's name."""
    from scipy import ndimage
    if len(walls) < 6:
        return []
    G, k, lo = woodwalls.indoors(walls, rooms, ppf)
    H, W = G.shape
    at = lambda x, y: (int(np.clip((y - lo[1]) * k, 0, H - 1)), int(np.clip((x - lo[0]) * k, 0, W - 1)))
    r = max(1, int(round(2 * ppf * k)))         # shut at its doors
    shut = ndimage.binary_closing(np.pad(G == 2, r), iterations=r)[r:-r, r:-r]
    lab, _ = ndimage.label((G == 1) & ~shut)
    G = G.copy()
    for i in {int(lab[at(x, y)]) for x, y in spots} - {0}:
        part = lab == i
        if part.sum() / (ppf * k) ** 2 >= WHOLE and not any(part[at(a, b)] for a, b in named):
            G[ndimage.binary_dilation(part, iterations=r, mask=G == 1)] = 3
    out = []
    for i, w in enumerate(walls):
        if (G == 3).any() and not (w.get("hand") or w.get("seen") or w.get("stays")) and (w.get("code") not in (None, "EXISTING") if metal else w.get("code") in woodwalls.WALLS):
            a, b = _sides(w, G, k, lo, ppf)
            if (((a == 3) & (b != 1)) | ((b == 3) & (a != 1))).mean() >= 0.7:
                out.append(i)
    return out


def _sides(w, G, k, lo, ppf):
    """What lies on each side of a wall in 15 places: the first clear spot beside it, as woodwalls.mark_outside looks."""
    H, W = G.shape
    (ax, ay), (bx, by) = _ends(w)
    L = max(np.hypot(bx - ax, by - ay), 1e-9)
    u = np.array([bx - ax, by - ay]) / L
    n = np.array([-u[1], u[0]])
    mid = np.array([ax, ay]) + u * (np.linspace(0.08, 0.92, 15) * L)[:, None]
    seen = []
    for side in (-1, 1):
        got = np.full(len(mid), 2)
        for far in (0.4, 0.8, 1.3):
            q = ((mid + n * side * (w["thick_in"] / 24 + far) * ppf - lo) * k).astype(int)
            got = np.where(got == 2, G[np.clip(q[:, 1], 0, H - 1), np.clip(q[:, 0], 0, W - 1)], got)
        seen.append(got)
    return seen


def alone(walls, ppf):
    """The places in walls of the priced ones ALONE feet long or more that no other wall comes within FAR feet of."""
    S = np.array([(*_ends(w)[0], *_ends(w)[1]) for w in walls], float).reshape(-1, 4)
    out = []
    for i, w in enumerate(walls):
        if w["len_ft"] < ALONE or w.get("hand") or w.get("seen") or w.get("stays") or w.get("code") not in woodwalls.WALLS:
            continue
        P = S[i, :2] + np.linspace(0, 1, 25)[:, None] * (S[i, 2:] - S[i, :2])
        near = False
        for j in range(len(walls)):
            if j == i:
                continue
            a, d = S[j, :2], S[j, 2:] - S[j, :2]
            t = np.clip((P - a) @ d / max(d @ d, 1e-9), 0, 1)
            if np.hypot(*(P - (a + t[:, None] * d)).T).min() < FAR * ppf:
                near = True
                break
        if not near:
            out.append(i)
    return out


def apart(walls, ppf):
    """The places in walls of the open pairs of lines that touch no filled wall, on a plan whose walls are filled in: sofas and
    chairs, sinks, stair rails, the rule under a title, the samples of a color key."""
    ink = [float(np.mean(w["ink"])) if w.get("ink") else None for w in walls]
    ft = sum(w["len_ft"] for w in walls)
    if len(walls) < 8 or sum(w["len_ft"] for w, k in zip(walls, ink) if k is None or k > 0.15) < FULL * ft or all(k is None for k in ink):
        return []
    E = np.array([(*_ends(w)[0], *_ends(w)[1]) for w in walls], float)
    A, D = E[:, :2], E[:, 2:] - E[:, :2]
    LL = np.maximum((D * D).sum(1), 1e-9)
    along = A[:, None] + np.linspace(0, 1, 12)[None, :, None] * D[:, None]
    def gap(i, j):          # from wall i to the line of wall j
        v = along[i] - A[j]
        return np.hypot(*(v - ((v @ D[j]) / LL[j]).clip(0, 1)[:, None] * D[j]).T).min()
    loose = [i for i, k in enumerate(ink) if k is not None and k < 0.05]
    of = {i: i for i in loose}
    def root(i):
        while of[i] != i:
            i = of[i]
        return i
    held = set()
    for i in loose:
        for j in range(len(walls)):
            if j != i and min(gap(i, j), gap(j, i)) < (0.35 + (walls[i]["thick_in"] + walls[j]["thick_in"]) / 48) * ppf:
                if j in of:
                    of[root(i)] = root(j)
                else:
                    held.add(i)
    held = {root(i) for i in held}
    size = {}
    for i in loose:
        size[root(i)] = size.get(root(i), 0) + walls[i]["len_ft"]
    return [i for i in loose if root(i) not in held and size[root(i)] <= LITTLE]


def title_block(walls, ppf, wide):
    """The places in walls of the lines in the title block: all that lies in the right fifth of the sheet, apart from the plan. wide: the sheet."""
    if not wide:
        return []
    lo, hi = np.array([(min(a[0], b[0]), max(a[0], b[0])) for a, b in map(_ends, walls)], float).T
    on = lo > 0.8 * wide
    if not on.any() or on.all() or lo[on].min() - hi[~on].max() < 4 * ppf:
        return []
    ft = np.array([w["len_ft"] for w in walls])
    return np.nonzero(on)[0].tolist() if ft[on].sum() < 0.35 * ft.sum() else []


def boards(walls, ppf):
    """The places in walls of stair treads, deck boards and tiles taken for walls: four or more priced lines side by side,
    from the same start to the same end, none more than 2.2 ft from the next. No room is that narrow four times over."""
    out = set()
    for o in "hv":
        q = sorted((w["c"], w["a"], w["b"], i) for i, w in enumerate(walls) if w["o"] == o and 1.3 <= w["len_ft"] <= 6 and w["thick_in"] < 9
                   and w.get("code") in woodwalls.WALLS and not (w.get("hand") or w.get("seen") or w.get("stays")))
        for n, (at, a, b, i) in enumerate(q):
            run = [i]
            for c, a2, b2, j in q[n + 1:]:
                if c - at > 2.2 * ppf:
                    break
                if c - at > 0.4 * ppf and abs(a2 - a) < 0.5 * ppf and abs(b2 - b) < 0.5 * ppf:
                    run.append(j)
                    at = c
            if len(run) >= 4:
                out |= set(run)
    return sorted(out)


def outside_both(walls, rooms, ppf, decks=(), named=(), wells=()):
    """The places in walls of those with the open air on both sides."""
    from scipy import ndimage
    if len(walls) < 6:
        return []
    G, k, lo = woodwalls.indoors(walls, rooms, ppf)
    G = G.copy()
    H, W = G.shape
    at = lambda x, y: (int(np.clip((y - lo[1]) * k, 0, H - 1)), int(np.clip((x - lo[0]) * k, 0, W - 1)))
    lost = np.array([(x, y) for x, y in named if G[at(x, y)] == 0], float)       # named rooms the walls do not shut in: the house is open there
    # the space a deck's name stands in, shut at its doors, is outside; so is a window well, too small to shut more than its window
    pit = np.zeros(G.shape, bool)
    for spots, most, gap in ((decks, BIG, 2), (wells, PIT, 0.5)):
        if not spots:
            continue
        r = max(1, int(round(gap * ppf * k)))
        shut = ndimage.binary_closing(np.pad(G == 2, r), iterations=r)[r:-r, r:-r]
        lab, _ = ndimage.label((G == 1) & ~shut)
        for x, y in spots:
            i = lab[at(x, y)]
            if not i:
                continue
            part = lab == i
            if part.sum() / (ppf * k) ** 2 > most or any(part[at(a, b)] for a, b in named):
                continue
            part = ndimage.binary_dilation(part, iterations=r, mask=G == 1)
            G[part] = 0
            if spots is wells:
                pit |= part
    if pit.any():       # the small corners between a well and the house, which count as inside when gaps are shut
        lab, n = ndimage.label(G == 1)
        size = np.bincount(lab.ravel(), minlength=n + 1) / (ppf * k) ** 2
        near = np.unique(lab[ndimage.binary_dilation(pit, iterations=max(1, int(round(1.5 * ppf * k))))])
        G[np.isin(lab, [i for i in near if i and size[i] < 3])] = 0
    if named:           # a shut shape that holds no named room and does not lie against one is no part of the house: a planting bed, a walk
        lab, n = ndimage.label(G == 1)
        has = {int(lab[at(x, y)]) for x, y in named} - {0}
        if has:
            sky = G == 0
            open_air = ndimage.binary_dilation(sky, iterations=max(1, int(round(1.1 * ppf * k))))
            for i, box in enumerate(ndimage.find_objects(lab), 1):          # shut only because gaps are taken for doors: steps and planters on a patio
                if i in has or box is None:
                    continue
                part = lab == i
                edge = ndimage.binary_dilation(part) & ~part
                free = int((edge & sky).sum())
                own = int((edge & (G == 2) & open_air).sum())           # the sides that do not lie against the house
                if free > LOOSE * (free + own) and free + own > FACING * int(edge.sum()):
                    G[part] = 0
            lab, n = ndimage.label(G == 1)
            has = {int(lab[at(x, y)]) for x, y in named} - {0}
        if has:
            r = max(1, int(round(1.2 * ppf * k)))
            by = set(np.unique(lab[ndimage.binary_dilation(np.isin(lab, list(has)), iterations=r)]).tolist())
            first = G.copy()
            for i, box in enumerate(ndimage.find_objects(lab), 1):
                if i in by or box is None:
                    continue
                box = tuple(slice(max(0, q.start - r - 1), q.stop + r + 1) for q in box)
                part = lab[box] == i
                ring = ndimage.binary_dilation(part, iterations=r) & ~part & (first[box] != 2)
                if ring.any() and (first[box][ring] == 0).mean() < 0.5:        # shut in by the house on most sides: a stair or a shaft
                    continue
                G[box][part] = 0
    out = []
    S = np.array([(*_ends(w)[0], *_ends(w)[1]) for w in walls], float)
    for i, w in enumerate(walls):
        if w.get("hand") or w.get("seen") or w.get("stays") or w.get("code") not in woodwalls.WALLS:       # only what would be priced
            continue
        (ax, ay), (bx, by) = _ends(w)
        L = max(np.hypot(bx - ax, by - ay), 1e-9)
        u = np.array([bx - ax, by - ay]) / L
        n = np.array([-u[1], u[0]])
        mid = np.array([ax, ay]) + u * (np.linspace(0.08, 0.92, 15) * L)[:, None]
        seen, well = [], False
        for side in (-1, 1):
            got = np.full(len(mid), 2)
            q = ((mid + n * side * (w["thick_in"] / 24 + 0.8) * ppf - lo) * k).astype(int)
            well |= pit[np.clip(q[:, 1], 0, H - 1), np.clip(q[:, 0], 0, W - 1)].mean() >= 0.5
            for far in (0.4, 0.8, 1.3):         # the first clear spot beside the wall, as woodwalls.mark_outside looks
                q = ((mid + n * side * (w["thick_in"] / 24 + far) * ppf - lo) * k).astype(int)
                v = G[np.clip(q[:, 1], 0, H - 1), np.clip(q[:, 0], 0, W - 1)]
                got = np.where(got == 2, v, got)
            seen.append(got)
        if not well and len(lost) and np.hypot(*(lost - mid[7]).T).min() < NEAR * ppf:       # too near a room that reads as outside to be sure
            continue
        if ((seen[0] == 0) & (seen[1] == 0)).mean() >= 0.7 and (well or not _in_sight(i, S, named, ppf)):
            out.append(i)
    return out


def _in_sight(i, S, named, ppf, reach=30):
    """Whether a named room looks straight onto wall i: nothing stands between the room's name and the wall's middle or thirds.
    Where the reader found too few walls to shut the house, this keeps the walls of its rooms."""
    a, b = S[i, :2], S[i, 2:]
    A, D = S[:, :2], S[:, 2:] - S[:, :2]
    for x, y in named:
        for t in (0.5, 0.2, 0.8):
            m = a + (b - a) * t
            v = np.array([x, y]) - m
            if np.hypot(*v) > reach * ppf:
                continue
            den = D[:, 0] * v[1] - D[:, 1] * v[0]           # where the line of sight crosses each wall
            den = np.where(np.abs(den) < 1e-9, 1e-9, den)
            w = m - A
            s = (w[:, 0] * v[1] - w[:, 1] * v[0]) / den     # along the wall
            u = (w[:, 0] * D[:, 1] - w[:, 1] * D[:, 0]) / den   # along the sight line
            more = 4 * ppf / np.maximum(np.hypot(D[:, 0], D[:, 1]), 1e-9)          # a wall goes on across its doors
            cut = (s > -more) & (s < 1 + more) & (u > 0.02) & (u < 1)
            cut[i] = False
            if not cut.any():
                return True
    return False


def read(s, words):
    """Keeps where the names of the sheet's decks and rooms stand, for mark(). Called when the sheet is read."""
    decks, named = spaces(s, words) if s.get("walls") and s.get("ppf") else ([], [])
    s["air"] = {"decks": decks, "named": named, "wells": wells(words) if named else [], "others": not_ours(words) if s.get("walls") and s.get("ppf") else []}


def mark(s):
    """Takes the priced walls with open air on both sides, and stair treads and boards, out of the price: their item becomes EXISTING and they carry "air".
    Called by woodwalls.apply once the items are given. Returns the feet taken out."""
    walls, ppf, air = s.get("walls") or [], s.get("ppf"), s.get("air") or {}
    s["notes"] = [n for n in s.get("notes") or [] if not n.startswith(NOTE)]
    for w in walls:
        was = w.pop("air", None)
        if was and w.get("code") == "EXISTING":         # what it was priced as before it was taken out
            w["code"] = was
    if len(walls) < 6 or not ppf:
        return 0
    block = title_block(walls, ppf, s.get("w"))
    far = [i for i in alone(walls, ppf) if i not in block]
    if far and air.get("named"):        # the long side of a garage stands alone too, but the garage's name looks straight onto it
        S = np.array([(*_ends(w)[0], *_ends(w)[1]) for w in walls], float)
        far = [i for i in far if not _in_sight(i, S, air["named"], ppf, CLOSE)]
    if len(far) > MANY:         # a roof has two eaves and a deck three edges: more lines that stand alone are not understood
        far = []
    step = boards(walls, ppf) + block + _apart(s)
    far = far + [i for i in step if i not in far]
    if air.get("others"):
        far = far + [i for i in around(walls, (s.get("spaces") or {}).get("rooms") or [], ppf, air["others"], air.get("named") or []) if i not in far]
    if len(air.get("named") or []) < 2:        # without room names inside and outside are not sure enough
        return _out(s, [walls[i] for i in far])
    key = f"{len(walls)}:{sum(w['len_ft'] for w in walls):.1f}:{sum(bool(w.get('hand') or w.get('seen')) for w in walls)}:{sum(w.get('code') in woodwalls.WALLS and not w.get('stays') for w in walls)}"
    if air.get("key") != key:
        air["key"], air["at"] = key, outside_both(walls, (s.get("spaces") or {}).get("rooms") or [], ppf, air.get("decks") or [], air["named"], air.get("wells") or [])
    gone = [walls[i] for i in air["at"] if i < len(walls)]
    if sum(w["len_ft"] for w in gone) > MOST * sum(w["len_ft"] for w in walls):
        gone = []
    return _out(s, gone + [walls[i] for i in far if not any(walls[i] is q for q in gone)])


def _apart(s, metal=False):
    """apart() for the priced walls of a sheet. On a plan where an open pair can mean a wall that is there already, nothing."""
    if s.get("told"):
        return []
    return [i for i, w in ((i, s["walls"][i]) for i in apart(s["walls"], s["ppf"])) if not (w.get("hand") or w.get("seen") or w.get("stays"))
            and (w.get("code") not in (None, "EXISTING") if metal else w.get("code") in woodwalls.WALLS)]


def mark_others(s):
    """The same for a job in metal studs, where only the walls round a part that is not in the contract are taken out."""
    walls, ppf, air = s.get("walls") or [], s.get("ppf"), s.get("air") or {}
    s["notes"] = [n for n in s.get("notes") or [] if not n.startswith(NOTE)]
    for w in walls:
        was = w.pop("air", None)
        if was and w.get("code") == "EXISTING" and was not in woodwalls.WALLS:
            w["code"] = was
    if not ppf:
        return 0
    at = _apart(s, True)
    if not air.get("others"):
        return _out(s, [walls[i] for i in at])
    return _out(s, [walls[i] for i in at] + [walls[i] for i in around(walls, (s.get("spaces") or {}).get("rooms") or [], ppf, air["others"], air.get("named") or [], True) if i not in at])


def _out(s, gone):
    ft = sum(w["len_ft"] for w in gone)
    if not gone:
        return 0
    for w in gone:
        w["air"], w["code"] = w["code"], "EXISTING"
    s["notes"].append(NOTE + f"{ft:,.0f} ft of lines with the open air on both sides (edges of a deck or porch, a window well, or lines outside the house or in the title block), open lines apart from the filled walls (furniture, a rail), side by side like stair treads or boards, or round a part marked not in contract are not priced as walls. Mark them as new on the Fix the walls page if they are walls.")
    return ft
