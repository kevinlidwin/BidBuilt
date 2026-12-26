"""Fixtures, equipment, lights and furniture of an opened model: what each one is, by the words in its type name, the starter
price that fits, and the same things as BidLine items with their own size, turn and simplified shape."""
import base64
import math
import re

import numpy as np

import bimgeom as G

PARTS = ("plumbing", "machine", "electric", "light", "furnish", "other")
KINDS = {"Fixture or outlet": "plumbing", "Plumbing fixture": "plumbing", "Equipment": "machine", "Fan or pump": "machine", "Air terminal box": "machine", "Elevator or lift": "machine",
         "Electrical panel": "electric", "Light fixture": "light", "Furniture": "furnish", "Systemfurnitureelement": "furnish", "Other object": "other", "Site object": "other"}
SYS = {"plumbing": "Plumbing", "machine": "HVAC", "electric": "Electrical", "light": "Electrical", "furnish": "Furnishings", "other": ""}
MOST = 240          # triangles kept of one type's shape

LEAVE = ((r"void|wall ?sweep|slab ?edge|reveal|\böffnung|öffnung|abzugsk|liftschacht|opening|scarf", "is a cut or an edge, not a thing to place"),
         (r"\brpc (fe)?male|\brpc beetle|\bperson\b|\bpeople\b|\bvehicle|\bcar\b|mercedes|k(ä|ae?)fer|automobil|\bentourage", "is a person or a car, shown for scale"),
         (r"model text|logo|north ?arrow|nordpfeil", "is lettering or a symbol"), (r"umgebung|nachbargeb|neighbou?r", "is a building next door"))


def _last(rx, s):
    got = re.findall(rx, s, re.I)
    return float(str(got[-1]).replace(",", "")) if got else None


def _tons(s):
    t = _last(r"(\d+(?:\.\d+)?)[\s-]*tons?\b", s)
    k = _last(r"(\d+(?:\.\d+)?)\s*kw\b", s)
    b = _last(r"([\d,]+(?:\.\d+)?)\s*mbh\b", s)
    return t or (k / 3.517 if k else None) or (b / 12 if b else None)


def _step(x, rows, other=None):
    """The first code whose size is enough, or none when it is larger than all of them."""
    return other if x is None else next((c for top, c in rows if x <= top), None)


def _each(c, n=1.0):
    return [[c, "count", round(n, 4)]] if c else []


_RTU = lambda s: _each(_step(_tons(s), ((3.2, "HV-RTU3"), (5.4, "HV-RTU"), (10.7, "HV-RTU10"), (27, "HV-RTU25")), "HV-RTU"))
_PANEL = lambda s: _each(_step(_last(r"(\d+)\s*(?:A|amps?)\b", s), ((100, "EL-PANEL100"), (225, "EL-PANEL"), (400, "EL-PANEL400")), "EL-PANEL"))
_XFMR = lambda s: _each(_step(_last(r"(\d+(?:\.\d+)?)\s*kva\b", s), ((15, "EL-XFMR15"), (45, "EL-XFMR"), (75, "EL-XFMR75"), (112.5, "EL-XFMR112")), "EL-XFMR"))
_PER = lambda code, size: lambda s: _each(code, size(s)) if size(s) else []          # priced by its size, so not without one
_KW = lambda s: _last(r"(\d+(?:\.\d+)?)\s*kw\b", s)
_CFM = lambda s: _last(r"([\d,]+)\s*cfm\b", s) or (_last(r"([\d,]+(?:\.\d+)?)\s*(?:lps|l/s)\b", s) or 0) * 2.119
_BOIL = lambda s: _last(r"([\d,]+(?:\.\d+)?)\s*mbh\b", s) or (_KW(s) or 0) * 3.412

# part, words in the family or type name, and a starter price: a code, a rule that reads the size, or None for no price
RULES = [(p, re.compile(rx, re.I), c) for p, rx, c in (
    # site
    ("other", r"\btree\b|\bbaum\b", "TREE-PLANT"), ("other", r"shrub|strauch|hedge", "SHRUB"), ("other", r"parking (space|stall)|parkplatz", "STRIPE-STALL"), ("other", r"bi(ke|cycle) rack|fahrradst(ä|ae?)nder", "BIKE-RACK"), ("other", r"site bench|park bench", "SITE-BENCH"),
    ("other", r"wind power|wind turbine", None), ("other", r"chimney|kamin\b", None), ("other", r"\bbollard\b(?!.*light)", "STL-BOLLARD"),
    # washroom pieces named after a fixture come before the fixture
    ("furnish", r"grab ?bar|haltegriff", "SP-GRAB"), ("furnish", r"urinal (screen|partition)", "URINAL-SCREEN"), ("furnish", r"(toilet|wc|restroom|shower) (partition|stall|compartment|cubicle)", "TOILET-PART"), ("furnish", r"hand ?dryer", "SP-DRYER"),
    ("furnish", r"(paper|towel|tissue|soap|napkin).*(holder|dispenser)|dispenser", "SP-DISP"), ("furnish", r"baby chang|changing station", "SP-BABY"), ("furnish", r"\bmirror|spiegel(?!schrank)", "SP-MIRROR"), ("furnish", r"(shower|bath|cubicle) curtain|cubicle track", None),
    ("furnish", r"(fire )?extinguisher|feuerl(ö|oe?)scher", "SP-FE"), ("furnish", r"\blockers?\b", "LOCKER"), ("furnish", r"marker ?board|white ?board|tack ?board|bulletin board", "MARKERBOARD"), ("furnish", r"mail ?box|briefkasten|breifkasten", "MAILBOX"),
    ("furnish", r"(upper|wall|tall|storage)[ -]*cabinet", "tall"), ("furnish", r"counter ?top|worktop|arbeitsplatte", "top"), ("furnish", r"(base|vanity|sink|counter|corner)[ -]*cabinet", "case"),
    # plumbing
    ("plumbing", r"urinal", "PL-URINAL"), ("plumbing", r"(wall|wand)[- ]?(hung|mount|based|h(ä|ae?)ngend).*(toilet|water closet|\bwc\b)|(toilet|water closet|\bwc\b|bowl).*\bwall[- ]?(hung|mount)|hung bowl", "PL-WC-WALL"),
    ("plumbing", r"(toilet|water closet|\bwc\b).*(\btank\b|sp(ü|ue?)lkasten)", "PL-WC-TANK"), ("plumbing", r"toilet|water closet|\bwc\b|klosett", "PL-WC"),
    ("plumbing", r"wash ?fountain", "PL-WASHFTN"), ("plumbing", r"drinking fountain|water cooler|bottle fill", "PL-DF"), ("plumbing", r"mop (sink|basin)|service sink|janitor", "PL-MOP"), ("plumbing", r"floor sink", "PL-FLRSINK"), ("plumbing", r"clinic(al)? sink", "PL-CLINSINK"),
    ("plumbing", r"eye ?wash", "PL-EYEWASH"), ("plumbing", r"roof drain", "PL-RD"), ("plumbing", r"floor drain|bodenablauf", "PL-FD"), ("plumbing", r"faucet|armatur\b|shower (head|door|enclosure)", None),
    ("plumbing", r"laundry (tub|sink)", "PL-LAUNDRY"), ("plumbing", r"(double|two|2)[- ]?(bowl|compartment).*sink|sink.*(double|two|2)[- ]?(bowl|compartment)", "PL-SINK2"), ("plumbing", r"lavator|waschbecken|waschtisch|(wash|hand) ?basin|vessel sink|pedestal sink", "PL-LAV"), ("plumbing", r"\bsinks?\b|sp(ü|ue?)le\b|ausguss", "PL-SINK"),
    ("plumbing", r"bath ?tub|\btub\b|badewanne|whirlpool", "PL-TUB"), ("plumbing", r"shower|dusch", "PL-SHOWER"),
    ("plumbing", r"(tankless|instant).*water heater|water heater.*(tankless|instant)|durchlauferhitzer", "PL-TANKLESS"), ("plumbing", r"heat pump water heater|water heater.*heat pump", "PL-HPWH"), ("plumbing", r"water heater|boiler.*domestic|warmwasserspeicher", "PL-WH"),
    ("plumbing", r"sump|ejector", "PL-SUMP"), ("plumbing", r"water softener", "PL-SOFTENER"), ("plumbing", r"\b(water|storage|rain) ?tank|tankworks|cistern", None),
    # heating, cooling and lifts
    ("machine", r"rooftop unit|roof ?top.*(unit|heat|cool)|\brtu\b", _RTU), ("machine", r"energy recovery|\berv\b", "HV-ERV"), ("machine", r"mini[- ]?split|ductless", "HV-MINISPLIT"), ("machine", r"\bwshp\b|water[- ]source heat pump|ground[- ]source|geothermal", "HV-GSHP"), ("machine", r"heat ?pump|w(ä|ae?)rmepumpe", "HV-HEATPUMP"),
    ("machine", r"fan coil|\bfcu\b", "HV-FCU"), ("machine", r"fan[- ]powered.*(box|terminal|vav)|(box|vav).*fan[- ]powered", "HV-FPVAV"), ("machine", r"vav.*(reheat|hot water)|reheat.*vav", "HV-VAVRH"), ("machine", r"\bvav\b|variable air", "HV-VAV"), ("machine", r"air handl|\bahu\b|l(ü|ue?)ftungsger", _PER("HV-AHU", _CFM)),
    ("machine", r"cooling tower|k(ü|ue?)hlturm", _PER("HV-TOWER", _tons)), ("machine", r"chiller|k(ä|ae?)ltemaschine", _PER("HV-CHILLER", _tons)), ("machine", r"split (system|a\W?c)|condensing unit|\bcondenser\b", _PER("HV-SPLIT", _tons)), ("machine", r"\bboiler\b|heizkessel", _PER("HV-BOILER", _BOIL)),
    ("machine", r"furnace", "HV-FURNACE"), ("machine", r"unit heater", "HV-UH"), ("machine", r"radiator|heizk(ö|oe?)rper|convector", None), ("machine", r"wood ?stove", "HV-WOODSTOVE"), ("machine", r"fire ?place|\bkaminofen", "SP-FIREPLACE"),
    ("machine", r"\bceiling fan\b|deckenventilator", "EL-CEILFAN"), ("machine", r"(ceiling|bath(room)?) exhaust fan", "HV-EF-CEIL"), ("machine", r"in-?line fan", "HV-EF-INLINE"), ("machine", r"utility (set|fan)", "HV-EF-UTIL"), ("machine", r"\bfans?\b|ventilator\b", "HV-EF"),
    ("machine", r"diffuser|\bair terminal\b(?! ?(unit|box))|luftauslass", "HV-DIFF"), ("machine", r"\bgrilles?\b|l(ü|ue?)ftungsgitter", "HV-GRILLE"),
    ("machine", r"fire pump", "FP-PUMP"), ("machine", r"\bpumps?\b|\bpumpe\b", "HV-PUMP"), ("machine", r"elevator|\blift\b|aufzug", "ELEV-HYD"),
    # power, controls and alarms
    ("electric", r"photovolt|solar panel|\bpv\b|sunmodule", None), ("electric", r"\bfire alarm (control )?panel|\bfacp\b", "FA-PANEL"), ("electric", r"smoke|horn|strobe|pull station|heat detector|fire alarm|rauchmelder", "FA-DEV"),
    ("electric", r"switch ?(board|gear)", _PER("EL-SWBD", lambda s: _last(r"(\d+)\s*(?:A|amps?)\b", s))), ("electric", r"panel ?board|load center|electrical panel|verteiler", _PANEL), ("electric", r"transformer|transformator", _XFMR),
    ("electric", r"transfer switch", _PER("EL-ATS", lambda s: _last(r"(\d+)\s*(?:A|amps?)\b", s))), ("electric", r"generator", _PER("EL-GEN", _KW)), ("electric", r"disconnect|safety switch", "EL-DISC"),
    ("electric", r"occupancy|motion sens|pr(ä|ae?)senzmelder", "EL-OCC"), ("electric", r"\bgf(c)?i\b|weather ?proof.*recept", "EL-GFCI"), ("electric", r"floor box", "EL-FLOORBOX"), ("electric", r"dimmer", "EL-DIMMER"),
    ("electric", r"(data|telephone|communication|network).*(outlet|jack|device|port)|\bcat ?6", "DATA-DROP"), ("electric", r"receptacle|steckdose|power outlet|duplex outlet", "EL-RECEP"), ("electric", r"light(ing)? switch|switches|\bswitch\b|lichtschalter", "EL-SWITCH"),
    ("electric", r"thermostat", "HV-TSTAT"), ("electric", r"(paging|ceiling|wall) speaker|loudspeaker", "PA-SPEAKER"), ("electric", r"(security|cctv|\bip\b|surveillance).*camera", "CCTV-CAM"), ("electric", r"card reader", "ACCESS-DOOR"), ("electric", r"projector(?! screen)", "AV-PROJ"),
    # lights
    ("light", r"\b(table|desk|floor|standing) ?lamp|collection.*\bfloor\b|stehleuchte|tischleuchte", None), ("light", r"\bexit\b.*(sign|light)|exit sign|notausgang", "LT-EXIT"), ("light", r"emergency (light|batter)|notleuchte", "LT-EM"), ("light", r"high[- ]?bay", "LT-HIGHBAY"), ("light", r"wall ?pack", "LT-WALLPACK"),
    ("light", r"light(ed|ing)? bollard|bollard light", "LT-BOLLARD"), ("light", r"(pole|street|parking lot|site) light|light pole", "LT-POLE"), ("light", r"troffer|parabolic|recessed (lighting fixture|2)|600 ?x ?(600|1200)|2 ?x ?[24]\b", "LT-TROFFER"),
    ("light", r"vapor ?tight", "LT-VAPOR"), ("light", r"absorber|acoustic modul", None), ("light", r"down ?light|recessed can|sconce|wall light|track|spot ?light|chandelier", "LT-DOWN"), ("light", r"linear|strip light|8[_ ]?foot|\bbatten\b", "LT-STRIP"), ("light", r"pendant|\blum(in)?aire|leuchte|(light|lighting) fixture", "LT-DOWN"),
    # kitchens, appliances and furniture
    ("furnish", r"dish ?washer|geschirrsp(ü|ue?)ler|refrigerator|fridge|freezer|k(ü|ue?)hlschrank|\boven\b|cooktop|range ?hood|hood enclosure|\bstove\b|microwave|mikrowelle|washing machine|waschmaschine|\b(tumble|clothes) ?dryer|kaffeemaschine|kaffeemachine", None),
    ("furnish", r"wardrobe|(wand|einbau)schrank|einbaum(ö|oe?)bel|built-?in (shel|storage)", "tall"), ("furnish", r"kitchen|k(ü|ue?)che\b|base cabinet|casework|\bcabinets?\b|\bcounter\b|vanity|reception desk|empfang", "case"),
    ("furnish", r"fixed (audience|auditorium) seat|auditorium seat", "FIXED-SEAT"), ("furnish", r"room sign|\bsignage\b", "SIGN-ROOM"))]


def what(e):
    """(part, code, size rule or None, whether a rule knew it) of one opened object."""
    name = e["type"].replace("_", " ")
    k = KINDS[e["kind"]]
    for p, rx, c in RULES:
        if k == "light" and p != "light" or k == "furnish" and p in ("light", "machine", "plumbing", "other") or k == "plumbing" and p == "light":
            continue                    # the file says what kind of thing it is, so only words for that kind count
        if rx.search(name):
            return p, c, True
    return k, {"light": "LT-DOWN", "electric": "EL-PANEL"}.get(k) if k != "other" else None, False


def costs(e, w=0.0, d=0.0, h=0.0, fill=1.0):
    """Its part and its starter price lines. w, d, h in feet and the share of its outline it fills, where they are known."""
    p, c, sure = what(e)
    if callable(c):
        c = c(e["type"].replace("_", " "))
    elif c in ("case", "tall", "top"):
        if not w:
            return p, [], sure
        run = (w + d - 2) / w if d > 3.2 and fill < .85 else 1        # an L is measured along both legs
        c = [["CW-CTOP", "width", round(run, 3)]] if c == "top" else [["CW-PLAM", "width", round(run, 3)]] + ([["CW-CTOP", "width", round(run, 3)]] if c == "case" and 2.2 < h < 4.6 else [])
    elif c == "LT-STRIP":
        c = _each(c, max(1, round(w / 4)) if w else 1)
    elif c == "ELEV-HYD" and w and min(w, d) < 2.5:
        c = []                                                       # only its doors
    else:
        c = _each(c)
    return p, c, sure


def suggest(kind, name):
    """One price line for the opened model's own price list, as [code, measure, factor], or None."""
    e = {"kind": kind, "type": name}
    c = costs(e)[1] if not leave(name) else []
    return c[0] if c else None


def leave(name):
    return next((why for rx, why in LEAVE if re.search(rx, name.replace("_", " "), re.I)), None)


# ---------------------------------------------------------------- shape
def _hull(P):
    pts = sorted({(round(float(x), 4), round(float(y), 4)) for x, y in P})
    if len(pts) < 3:
        return pts
    out = []
    for run in (pts, pts[::-1]):
        h = []
        for p in run:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 1e-9:
                h.pop()
            h.append(p)
        out += h[:-1]
    return out


def box(t):
    """A body as a block turned with its sides, its longer side as the width: (center, w, d, turn in degrees, foot, height, share filled)."""
    P = t.reshape(-1, 3)
    k = np.unique(np.round(P[:, :2] / .01).astype(int), axis=0) * .01
    a = np.radians(np.arange(0, 180, 5.0))
    for u in (np.stack([np.cos(a), np.sin(a)]),):                 # only points near the outside can be on the hull
        s = k @ u
        k = k[((s > s.max(0) - np.ptp(s, axis=0) * .1) | (s < s.min(0) + np.ptp(s, axis=0) * .1)).any(axis=1)]
    H = np.array(_hull(k))
    if len(H) < 3:
        H = np.array(G.rect(*P[:, :2].mean(axis=0), max(.05, np.ptp(P[:, 0])), max(.05, np.ptp(P[:, 1]))))
    best = None
    for q in np.roll(H, -1, axis=0) - H:
        L = math.hypot(*q)
        if L < 1e-6:
            continue
        r = math.atan2(q[1], q[0]) % (math.pi / 2)
        c, s = math.cos(r), math.sin(r)
        x, y = H[:, 0] * c + H[:, 1] * s, H[:, 1] * c - H[:, 0] * s
        A = float(np.ptp(x) * np.ptp(y))
        if best is None or A < best[0] - 1e-4 * max(1, best[0]) or A < best[0] + 1e-4 * max(1, best[0]) and min(r, math.pi / 2 - r) < min(best[1], math.pi / 2 - best[1]):
            best = (A, r, x, y, c, s)
    A, r, x, y, c, s = best
    w, d, mx, my = float(np.ptp(x)), float(np.ptp(y)), (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
    if d > w + .01:
        w, d, r = d, w, r + math.pi / 2
    hull = abs(G.area([tuple(p) for p in H]))
    return [float(mx * c - my * s), float(mx * s + my * c)], w, d, round(math.degrees(r), 2) % 360, float(P[:, 2].min()), float(np.ptp(P[:, 2])), hull / A if A > 1e-6 else 1.0


def local(t, b):
    """The body in its own block: across -.5 to .5 both ways, and 0 to 1 up."""
    (cx, cy), w, d, r, z, h, _ = b
    c, s = math.cos(math.radians(r)), math.sin(math.radians(r))
    x, y = t[..., 0] - cx, t[..., 1] - cy
    return np.stack([(x * c + y * s) / max(w, 1e-6), (y * c - x * s) / max(d, 1e-6), (t[..., 2] - z) / max(h, 1e-6)], axis=-1)


def _bodies(P):
    """Which separate body each triangle belongs to. P: triangles as whole-number corners."""
    _, at = np.unique(P.reshape(-1, 3), axis=0, return_inverse=True)
    at = at.reshape(-1, 3)
    who = np.arange(at.max() + 1)
    while True:                                 # every corner takes the lowest number it is joined to
        low = who[at].min(axis=1)
        new = who.copy()
        np.minimum.at(new, at.reshape(-1), np.repeat(low, 3))
        new = new[new]
        if (new == who).all():
            return np.unique(who[at[:, 0]], return_inverse=True)[1]
        who = new


def _rod(P):
    """A slim body as a straight bar with square sides: (its triangles, its two smaller sizes, its length)."""
    m = P.mean(axis=0)
    U = np.linalg.svd(np.unique(np.round(P - m, 4), axis=0), full_matrices=False)[2]
    if len(U) < 3:
        return None
    S = (P - m) @ U.T
    lo, hi = S.min(axis=0), S.max(axis=0)
    c = np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)]) @ U + m
    F = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
    T = np.array([[c[x] for x in t] for f in F for t in ((f[0], f[1], f[2]), (f[0], f[2], f[3]))])
    return T, sorted(hi[1:] - lo[1:])[::-1], hi[0] - lo[0]


def look(t, b):
    """Its shape in at most MOST triangles, as text: corners on a grid of 256 steps each way. Slim parts such as legs and cords become
    straight bars, small ones are left out, and the rest is drawn on a coarser grid. None where a plain block says as much."""
    if len(t) <= 12:
        return None
    size = np.array([max(b[1], .01), max(b[2], .01), max(b[5], .01)])
    L = np.clip(local(t, b) + [.5, .5, 0], 0, 1) * size            # in feet, in its own block
    if len(L) > MOST:
        who = _bodies(np.round(L / .004).astype(int))
        order = np.argsort(who, kind="stable")
        bodies = np.split(L[order], np.flatnonzero(np.diff(who[order])) + 1)
        if len(bodies) > 3000:
            return None
        rods = [_rod(p.reshape(-1, 3)) if len(p) > 1 else None for p in bodies]
    best = None
    for n in (0, 64, 40, 28, 20, 14, 10, 8, 6, 5, 4, 3):
        if not n:
            if len(L) > MOST:
                continue
            best = L
            break
        step, got, room = size.max() / n, [], 0
        for p, r in zip(bodies, rods):
            far = np.ptp(p.reshape(-1, 3), axis=0)
            if far.max() < step * .8:
                continue
            if r and r[1][0] < step * 1.3:
                if len(p) > 12:
                    p = np.clip(r[0], 0, size)
            else:
                N = np.maximum(1, np.round(size / step))
                q = np.round(p / size * N).astype(int)
                q = q[~((q[:, 0] == q[:, 1]).all(1) | (q[:, 1] == q[:, 2]).all(1) | (q[:, 0] == q[:, 2]).all(1))]
                if not len(q):
                    continue
                k = q[:, :, 0] * 70000 + q[:, :, 1] * 260 + q[:, :, 2]
                p = q[np.sort(np.unique(np.sort(k, axis=1), axis=0, return_index=True)[1])] / N * size
            got.append(p)
            room += len(p)
        if got and room <= MOST:
            best = np.concatenate(got)
            break
    if best is None:
        return None
    for j in range(3):                                             # an end that was left out comes back as a block of its own
        for up in (False, True):
            edge = best[:, :, j].max() if up else best[:, :, j].min()
            far = size[j] - edge if up else edge
            if far > max(.08, .02 * size[j]):
                p = L[(L[:, :, j] > edge + far * .1).any(axis=1) if up else (L[:, :, j] < edge - far * .1).any(axis=1)].reshape(-1, 3)
                lo, hi = p.min(axis=0), p.max(axis=0)
                m, _ = G.prism([(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])], lo[2], hi[2])
                best = np.concatenate([best, np.array(m, float).reshape(-1, 3, 3)])
    return base64.b64encode(np.round(best / size * 255).astype(np.uint8).tobytes()).decode("ascii")


def _plant(tree):
    """BidLine's own simple tree or shrub, for the ones a file holds only as a block: rings of eight corners, wide in the middle."""
    rows = [(0, .04), (.28, .03), (.24, .3), (.45, .5), (.7, .42), (.9, .2), (1, 0)] if tree else [(0, .3), (.35, .5), (.75, .38), (1, 0)]
    R = [[(.5 + r * math.cos(math.pi * (k + .5) / 4), .5 + r * math.sin(math.pi * (k + .5) / 4), z) for k in range(8)] for z, r in rows]
    T = []
    for a, b in zip(R, R[1:]):
        for k in range(8):
            j = (k + 1) % 8
            T += [(a[k], a[j], b[j]), (a[k], b[j], b[k])]
    return base64.b64encode(np.round(np.clip(np.array(T), 0, 1) * 255).astype(np.uint8).tobytes()).decode("ascii")


def unpack(s):
    a = np.frombuffer(base64.b64decode(s, validate=True), np.uint8)
    if not len(a) or len(a) % 9 or len(a) > 9 * 400:
        raise ValueError
    return a.reshape(-1, 3, 3) / 255.0


def place(s, p, w, d, h, rot, z):
    """(triangles as a flat list, the outline on the plan) of a kept shape at its place."""
    L = unpack(s)
    c, sn = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    x, y = (L[..., 0] - .5) * w, (L[..., 1] - .5) * d
    W = np.stack([p[0] + x * c - y * sn, p[1] + x * sn + y * c, z + L[..., 2] * h], axis=-1)
    return W.reshape(-1).tolist(), [list(q) for q in _hull(W.reshape(-1, 3)[:, :2])]


def turned(a, b):
    """How far b is a turned about the vertical, and moved, as (degrees, middle of a, middle of b), or None when it is another shape."""
    A, B = a.reshape(-1, 3), b.reshape(-1, 3)
    if len(A) != len(B):
        return None
    ma, mb = A.mean(axis=0), B.mean(axis=0)
    p, q = A - ma, B - mb
    t = math.atan2(float((p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]).sum()), float((p[:, 0] * q[:, 0] + p[:, 1] * q[:, 1]).sum()))
    c, s = math.cos(t), math.sin(t)
    off = np.stack([p[:, 0] * c - p[:, 1] * s, p[:, 0] * s + p[:, 1] * c, p[:, 2]], axis=1) - q
    return (math.degrees(t), ma, mb) if np.abs(off).max() < .03 else None


# ---------------------------------------------------------------- into the model
def convert(els, T, free, want, chosen, tid):
    """T: an object's triangles; free: whether one can be taken; chosen: what the person picked in the opened model's price list, or None;
    tid: a type id. Heights in the objects are absolute."""
    out = {"types": {}, "els": [], "taken": set(), "left": [], "all": {p: 0 for p in PARTS}, "made": {p: 0 for p in PARTS}, "priced": {p: 0 for p in PARTS}, "bare": {}, "loose": 0}
    first, names = {}, {}
    for i, e in enumerate(els):
        if e["kind"] not in KINDS or not e["tn"] or "of" in e or not free(i):
            continue
        part = what(e)[0]
        out["all"][part] += 1
        if part not in want:
            continue
        why = leave(e["type"])
        if why:
            out["left"].append((i, why))
            continue
        t = T(e)
        hit = None
        for f in first.get((e["kind"], e["type"]), ()):
            got = turned(f["t"], t)
            if got:
                hit = f, got
                break
        if hit:
            f, (deg, ma, mb) = hit
            b = f["b"]
            c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            x, y = b[0][0] - ma[0], b[0][1] - ma[1]
            p, rot, z = [mb[0] + x * c - y * s, mb[1] + x * s + y * c], b[3] + deg, b[4] + mb[2] - ma[2]
        else:
            b = box(t)
            if part != "other" and max(b[1], b[5]) > 60 or b[1] > 100:
                out["left"].append((i, "is larger than anything BidLine places as one item"))
                continue
            w, d, h = (max(.05, round(x, 3)) for x in (b[1], b[2], b[5]))
            _, cost, _ = costs(e, w, d, h, b[6])
            mine = chosen(e)
            kept = look(t, b)
            plant = {"TREE-PLANT": True, "SHRUB": False}.get(what(e)[1])
            if plant is not None and not kept:
                kept = _plant(plant)
            twin = None if kept else next((f for f in first.get((e["kind"], e["type"]), ()) if not f["look"] and max(abs(f["size"][j] - x) for j, x in enumerate((w, d, h))) < .02), None)
            n = len(first.setdefault((e["kind"], e["type"]), []))
            key = tid("item", (e["kind"], e["type"], w, d, h, n))
            f = {"t": t, "b": b, "id": twin["id"] if twin else key, "look": kept, "size": (w, d, h), "cost": cost if mine is None else mine}
            first[(e["kind"], e["type"])].append(f)
            p, rot, z = b[0], b[3], b[4]
        if f["id"] not in out["types"]:
            fam, _, ty = e["type"].partition(":")
            name = (fam if ty.strip() in ("", fam.strip()) or ty.strip() in fam else f"{fam}: {ty.strip()}").strip()[:90]
            names.setdefault(name, []).append((f["id"], f"{round(w * 12)} x {round(d * 12)} x {round(h * 12)} in"))
            out["types"][f["id"]] = {"id": f["id"], "kind": "item", "name": name, "color": "#6F9A5B" if f["cost"] and f["cost"][0][0] in ("TREE-PLANT", "SHRUB") else e["c"], "w": w, "d": d, "h": h, "z": 0, "sys": SYS[part], "cost": f["cost"], **({"look": f["look"]} if f["look"] else {})}
        rot = round(rot % 360, 2) % 360
        out["els"].append((i, z, {"kind": "item", "type": f["id"], "p": [round(float(p[0]), 4), round(float(p[1]), 4)], **({"rot": rot} if rot else {})}))
        out["taken"].add(i)
        out["made"][part] += 1
        if f["cost"]:
            out["priced"][part] += 1
        elif part in ("furnish", "other"):
            out["loose"] += 1
        else:
            out["bare"][f["id"]] = out["bare"].get(f["id"], 0) + 1
    for n, ids in names.items():                 # one family drawn in several sizes, or two that are mirrored
        if len(ids) > 1:
            for k, (t, size) in enumerate(ids):
                out["types"][t]["name"] = f"{n}, {size}" + (f" ({k + 1})" if [x[1] for x in ids].count(size) > 1 else "")
    out["bare"] = sorted(([out["types"][t]["name"], n] for t, n in out["bare"].items()), key=lambda x: -x[1])
    return out
