"""The layers a CAD program left in a PDF. Many offices plot straight from their drawing program and every line still carries
the name of the layer it was drawn on: A-WALL, WALLS EXT, A-WALL-EXST. A line on such a layer is known to be part of a wall,
not guessed from how it looks, and some offices also keep new and existing walls on layers of their own.

Nothing here is learned. The names are read, the two faces of each wall are paired, and when the layer and the wall reader
tell the same story for most of a sheet the layer fills in what the reader missed and drops what stands on other layers."""
import re

import numpy as np

WALL = re.compile(r"(?:^|[^A-Z])(?:WALLS?|WL|PARTITIONS?|PRTN)(?![A-Z])", re.I)
# layers that are about a wall and do not hold its faces: what is over it, its filling, its lettering, and walls of another kind
ASIDE = re.compile(r"ABOV|OVHD|OVERHEAD|BELOW|HIDD|PATT|PCHE|POCH|HATCH|FILL|SOLID|POWR|^E-|OPEN|HEAD|HDR|TAG|IDEN|TEXT|TXT|ANNO|DIMS?\b|NOTE|SYMB|RETAIN|\bRET\b|SITE|LAND|GARDEN|FURN|CURB|FTG|FOOT|"
                   r"RAIL|LIGHT|LAMP|CASEW|TILE|PAPER|ACCESS|COMP\b|TRIM|\bLOW\b|HALF|PRHT|KNEE|RATED|CNTR|CENTER|TYPE", re.I)
OLD = re.compile(r"EXIS|EXST|(?:^|[^A-Z])(?:EX|XP?)(?=[-_ ]|$)", re.I)
NEW = re.compile(r"(?:^|[^A-Z])(?:NEW|PROP(?:OSED)?)(?![A-Z])", re.I)
GONE = re.compile(r"DEMO|REMOV|(?:^|[^A-Z])(?:RMV|DEM|DP)(?=[-_ ]|$)", re.I)
GLASS = re.compile(r"WINDOW|GLAZ|GLASS|(?:^|[^A-Z])WDWS?(?![A-Z])|STOREFRONT|CURTAIN", re.I)     # a wall goes on where a window sits in it
THIN, FAT = 3.3, 14.0           # inches: the thickness of a wall
LEAST = 40.0                    # feet of wall a layer must hold before a word of it is believed
AGREE = 0.5                     # share of the walls read from the look of the lines that must stand on the layer
SURE = 0.75                     # and the share from which on what stands on other layers is no wall


def kind(layer):
    """None for a layer that holds no walls, or "old", "new", "gone" or "" (it does not say) for one that does. The name of the
    drawing a layer comes from can say that it is the house as it is; a drawing called "proposed" holds old walls as well."""
    own = (layer or "").split("|")[-1].replace("_", " ").strip()
    if not WALL.search(own) or ASIDE.search(own):
        return None
    return "gone" if GONE.search(layer) else "new" if NEW.search(own) else "old" if OLD.search(layer) else ""


def lines(drawings, rect, ppf, exclude=(), sort=kind):
    """{kind: rows of x0, y0, x1, y1} of the lines on wall layers. One look at the names is enough: a sheet has few of them."""
    try:
        import geometry
    except ImportError:
        from app import geometry
    says = {n: sort(n) for n in {d.get("layer") for d in drawings}}
    out = {}
    for k in {v for v in says.values() if v is not None}:
        s = np.array(geometry._segments([d for d in drawings if says[d.get("layer")] == k], rect, ppf, exclude, True), float).reshape(-1, 5)[:, :4]
        if len(s):
            out[k] = s
    return out


def _straight(s, up, ppf):
    """The level (up 0) or upright (up 1) lines, those in line joined: rows of where, from, to."""
    s = s[np.abs(s[:, 1 - up] - s[:, 3 - up]) < 0.02 * ppf]
    c, a, b = (s[:, 1 - up] + s[:, 3 - up]) / 2, np.minimum(s[:, up], s[:, up + 2]), np.maximum(s[:, up], s[:, up + 2])
    k = b - a > 0.02 * ppf
    c, a, b, out = c[k], a[k], b[k], []
    for i in np.lexsort((a, np.round(c / (0.03 * ppf)))):
        hit = next((q for q in out[-6:] if abs(q[0] - c[i]) < 0.03 * ppf and a[i] <= q[2] + 0.05 * ppf), None)
        if hit:
            hit[2] = max(hit[2], b[i])
        else:
            out.append([c[i], a[i], b[i]])
    return np.array(out, float).reshape(-1, 3)


def pairs(s, ppf):
    """The walls between level and upright faces: rows of x0, y0, x1, y1, thickness. Lines of sheathing or board inside one
    wall belong to it, and treads or boards side by side are not walls."""
    got = []
    for up in (0, 1):
        L, rows = _straight(s, up, ppf), []
        for i in range(len(L)):
            gap = L[:, 0] - L[i, 0]
            for j in np.nonzero((gap > THIN / 12 * ppf) & (gap < FAT / 12 * ppf))[0]:
                a, b = max(L[i, 1], L[j, 1]), min(L[i, 2], L[j, 2])
                if b - a >= 0.3 * ppf:
                    rows.append((L[i, 0], L[j, 0], a, b))
        cuts, live = sorted({v for r in rows for v in r[2:]}), []
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b - a < 1e-3:
                continue
            one, new = [], []
            here = sorted((r[0], r[1]) for r in rows if r[2] <= a + 1e-6 and r[3] >= b - 1e-6)
            run = 1
            for n, (lo, hi) in enumerate(here):         # one step after another, all alike: a stair
                run = run + 1 if n and abs(lo - here[n - 1][1]) < 0.03 * ppf else 1
                if run >= 4:
                    here = []
                    break
            for lo, hi in here:
                if one and lo < one[-1][1] - 0.02 * ppf:
                    if hi - one[-1][0] < FAT / 12 * ppf:
                        one[-1][1] = max(hi, one[-1][1])
                else:
                    one.append([lo, hi])
            for lo, hi in one:
                q = next((q for q in live if abs(q[0] - lo) < 0.05 * ppf and abs(q[1] - hi) < 0.05 * ppf and q[3] >= a - 1e-3), None)
                if q:
                    q[3] = b
                new.append(q or [lo, hi, a, b])
            got += [(up, *q) for q in live if not any(q is n for n in new)]
            live = new
        got += [(up, *q) for q in live]
    out = [((lo + hi) / 2, a, (lo + hi) / 2, b, hi - lo) if up else (a, (lo + hi) / 2, b, (lo + hi) / 2, hi - lo) for up, lo, hi, a, b in got if b - a > 0.6 * (hi - lo) and b - a > 0.3 * ppf]
    return np.array(out, float).reshape(-1, 5)


def faces(walls, s, ppf):
    """Along each wall (x0, y0, x1, y1, thickness), every half foot: whether one of the lines runs along one of its faces."""
    d = s[:, 2:4] - s[:, :2]
    n = np.hypot(d[:, 0], d[:, 1])
    k = n > 0.05 * ppf
    s, u, out = s[k], d[k] / n[k][:, None], []
    for x0, y0, x1, y1, t in walls:
        a, e = np.array([x0, y0]), np.array([x1 - x0, y1 - y0])
        long = max(float(np.hypot(*e)), 1e-9)
        v = e / long
        m = np.array([-v[1], v[0]])
        cnt = max(1, int(round(long / ppf * 2)))
        q = (np.arange(cnt) + 0.5) / cnt * long
        r = s[np.abs(u @ v) > 0.995]
        r0, r1 = r[:, :2] - a, r[:, 2:4] - a
        lo, hi, off = np.minimum(r0 @ v, r1 @ v), np.maximum(r0 @ v, r1 @ v), np.abs(r0 @ m + r1 @ m) / 2
        out.append(((q[:, None] > lo - 0.1 * ppf) & (q[:, None] < hi + 0.1 * ppf) & (np.abs(off - t / 2) < 0.12 * ppf + 0.1 * t)).any(1))
    return out


def _runs(w, on, ppf):
    """The stretches of one wall that stand on the layer, gaps up to a window's width closed."""
    out, n = [], len(on)
    hit = np.nonzero(on)[0]
    if not len(hit):
        return out
    cut = np.nonzero(np.diff(hit) > 13)[0]
    a, e = np.array(w[:2]), np.array([w[2] - w[0], w[3] - w[1]])
    for i, j in zip([hit[0], *hit[cut + 1]], [*hit[cut], hit[-1]]):
        p, q = a + e * i / n, a + e * (j + 1) / n
        if np.hypot(*(q - p)) >= 0.5 * ppf:
            out.append((*p, *q, w[4]))
    return out


def put(w, drawings, rect, ppf, edge=np.inf, exclude=()):
    """The walls that were read (rows of x0, y0, x1, y1, thickness), put right by the sheet's wall layers: (walls, feet added,
    feet dropped), or None when the layers hold too little or tell another story."""
    try:
        import wallsense
    except ImportError:
        from app import wallsense
    at = lines(drawings, rect, ppf, exclude)
    if not at:
        return None
    size = lambda q: np.hypot(q[:, 2] - q[:, 0], q[:, 3] - q[:, 1]) / ppf if len(q) else np.zeros(0)
    stay = np.concatenate([s for k, s in at.items() if k != "gone"] or [np.zeros((0, 4))])
    here = pairs(stay, ppf)
    here = here[(here[:, 0] + here[:, 2]) / 2 < edge]
    if size(here).sum() < LEAST:
        return None
    have = np.asarray(w, float).reshape(-1, 5)
    on = faces(have, np.concatenate(list(at.values())), ppf)
    share = np.array([v.mean() for v in on])
    whole = size(have).sum()
    if whole and (share * size(have)).sum() < AGREE * whole:
        return None
    more = wallsense._missing(here, have, ppf)
    drop = 0.0
    if whole and (share * size(have)).sum() >= SURE * whole and size(here).sum() >= 0.6 * whole:
        glass = lines(drawings, rect, ppf, exclude, lambda n: "glass" if GLASS.search(n or "") and kind(n) is None else None)
        if glass:
            on = [a | b for a, b in zip(on, faces(have, glass["glass"], ppf))]
        kept = [r for q, v in zip(have.tolist(), on) for r in _runs(q, v, ppf)]
        kept = np.array(kept, float).reshape(-1, 5)
        drop, have = float(whole - size(kept).sum()), kept
    return np.concatenate([have, more]), float(size(more).sum()), drop


def ages(walls, drawings, rect, ppf):
    """For a sheet whose layers say which walls are there already: for each wall (x0, y0, x1, y1, thickness) a list with True
    for each half foot that is old, or None for a wall on neither layer, and whether new work has a layer of its own as well.
    None when no wall layer is named for existing work, or when all the walls are of one kind."""
    at = lines(drawings, rect, ppf)
    if "old" not in at or not len(walls):
        return None
    on = {k: faces(walls, s, ppf) for k, s in at.items()}
    none = [np.zeros(len(v), bool) for v in on["old"]]
    old = [a | b for a, b in zip(on["old"], on.get("gone", none))]
    new = on.get("new", none) if "new" in at else on.get("", none)
    if sum(v.sum() for v in old) / 2 < 10 or sum((n & ~o).sum() for n, o in zip(new, old)) / 2 < 5:
        return None
    out = []
    for o, n in zip(old, new):
        known = np.nonzero(o | n)[0]
        if len(known) < 0.2 * len(o):           # on neither: old where new work has a layer of its own, and not known where it has none
            out.append([True] * len(o) if "new" in at else None)
        else:                                   # what lies between, such as a window, goes with what is nearest
            near = known[np.abs(np.arange(len(o))[:, None] - known[None]).argmin(1)]
            out.append((o & ~n)[near].tolist())
    return out, "new" in at
