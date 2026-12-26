"""Wood-framed buildings: tells from the drawings that the walls are wood studs, and prices them that way.

The drawings' own words decide. A set that names wood studs, and hardly ever metal ones, is wood framed: its walls become
2x4 or 2x6 stud walls with gypsum board, and its outside walls also get sheathing, building wrap, insulation and the siding,
brick or stucco the drawings name most. A set that names both kinds stays as metal studs, with a note on its sheets.
"""
import re
import numpy as np

WOOD = re.compile(r"\b2\s*X\s*[468]\b['\"\s]*(?:(?:WOOD|WD\.?|DF|SPF|P\.?T\.?)\s*)?(?:STUD|WALL|PARTITION|PLATE|FRAM|@\s*\d|AT\s+(?:16|24))"
                  r"|\bWOOD\s+(?:STUD|FRAMED|WALL|2\s*X\s*[468])|\bWD\.?\s+STUD", re.I)
METAL = re.compile(r"\b(?:METAL|MTL\.?|MET\.?)\s+(?:STUD|FRAM|PARTITION)|\b(?:STEEL|STL\.?)\s+(?:STUD|PARTITION|FRAM(?:ED|ING)\s+(?:WALL|PARTITION))|\bCOLD[- ]FORMED|\bGA(?:UGE|\.)?\s+(?:(?:METAL|MTL\.?|STEEL)\s+)?STUD", re.I)
CEILING = re.compile(r"(?<!ATTIC )(?<!BASEMENT )(?<!CELLAR )(?<!GARAGE )\b(?:CLG|CEILING)\.?\s*(?:HT\.?|HEIGHT)?\s*(?::|AT|@|=)?\s*(\d{1,2})\s*['\u2019]\s*-?\s*(\d{1,2})?", re.I)
HOME = re.compile(r"\b(?:ACCESSORY\s+(?:DWELLING|APARTMENT)|(?:SINGLE|ONE|TWO|THREE|1|2|3)[- ]FAMILY|RESIDENCE|(?:TWO|THREE|2|3)[- ]UNIT\s+(?:BUILDING|HOUSE|HOME|DWELLING|RESIDEN\w+)|CARRIAGE\s+HOUSE|(?:STAFF|EMPLOYEE|WORKFORCE|FACULTY|SEASONAL)\s+HOUSING|A\.?D\.?U\b)", re.I)
FLATS = re.compile(r"\bMULTI[- ]?FAMILY|\bAPARTMENTS\b|\bAPARTMENT\s+BUILDING|\bHOTEL\b|\bDORMITOR|\bTYPE\s+(?:I|II)[- ]?[AB]\b", re.I)
NO_FLOOR = re.compile(r"FOUNDATION|FOOTING|ROOF|FRAMING|\b3-?D\b|\bVIEWS\b|\bRENDERINGS?\b|\bPERSPECTIVES?\b", re.I)
STAYS = re.compile(r"\bEXIST(?:ING|'?G)?\.?\s+(?:EXTERIOR\s+|INTERIOR\s+)?(?:WALLS?|PARTITIONS?)\b|\bEXISTING\s+TO\s+REMAIN", re.I)
STORIES = [("basement", r"BASEMENT|\bBSMT|CELLAR|LOWER\s+(?:LEVEL|FLOOR)|GARDEN\s+LEVEL"), ("first", r"FIRST|1ST|GROUND|MAIN\s+(?:LEVEL|FLOOR)|(?:LEVEL|FLOOR)[\s-]*(?:0?1|ONE)\b"),
           ("second", r"SECOND|2ND|UPPER\s+(?:LEVEL|FLOOR)|(?:LEVEL|FLOOR)[\s-]*(?:0?2|TWO)\b"), ("third", r"THIRD|3RD|(?:LEVEL|FLOOR)[\s-]*(?:0?3|THREE)\b"),
           ("fourth", r"FOURTH|4TH|(?:LEVEL|FLOOR)[\s-]*(?:0?4|FOUR)\b"), ("attic", r"ATTIC|LOFT|TOP\s+(?:LEVEL|FLOOR)")]
LEVELS = re.compile(r"\b(?:LEVELS|FLOORS)\s*(\d)\s*(-|\u2013|TO|THRU|THROUGH|&|AND|,|\+)\s*(\d)\b|\b(?:LEVEL|FLOOR)\s*([5-9])\b", re.I)
TRADE = re.compile(r"ELECTRIC|\bELEC\b|\bMECH\b|LIGHTING|POWER|PLUMB|MECHANIC|HVAC|CEILING|\bRCP\b|FIRE|FINISH(?!ED)|FLOORING|FURNITURE|DIMENSION|LIFE\s+SAF|EGRESS|OCCUPAN|\bF\.?A\.?R\b|KEY\s*PLAN|\bGFA\b|FLOOR\s+AREA|AVERAGE\s+(?:GRADE|HEIGHT)|OPEN\s+SPACE|AREA\s+(?:PLAN|DIAGRAM)|ZONING|\b(?:SITE|PLOT|LOT|LANDSCAPE)\s+PLAN", re.I)
PARTIAL = re.compile(r"\bENLARGED?\b|\bPARTIAL\b|\bPART\s+PLAN|\bTOILET|\bREST\s*ROOM", re.I)        # a piece of the floor drawn again, larger
SUMS = re.compile(r"\bZONING\b|\bSURVEY\b|\bAREA\s+CALC|\bAREA\s+(?:ANALYSIS|DIAGRAM|PLANS?\b)|\b(?:EXISTING|PROPOSED)\s+AREA\b|\bFAR\s+(?:CALC|DIAGRAM|PLAN)|(?:GROSS|NET)\s+FLOOR\s+AREA", re.I)      # small plans shaded to add up areas
BUILDING = re.compile(r"\b(FRONT|REAR|BACK)\s+(?:UNIT|HOUSE|BUILDING|BLDG)\b", re.I)          # two houses on one lot, drawn on sheets of their own
GARAGE = re.compile(r"\W*(?:(?:PROPOSED|NEW|\(N\))\s+)?GARAGE\s+(?:FLOOR\s+)?PLANS?\W*", re.I)
SMALL = re.compile(r"\bA\.?D\.?U\b|\bACCESSORY\s+DWELLING|\b(?:GUEST|POOL|CARRIAGE)\s*HOUSE\b|\bIN-?LAW\s+(?:HOUSE|COTTAGE)|\bDETACHED\b", re.I)         # a second, smaller building on the lot
LETTERED = re.compile(r"\b(?:BUILDING|BLDG\.?)\s+(?:NO\.?\s*|#\s*)?([A-H]|\d{1,2})\b(?!\s*(?:SF|SQ|STOR|UNIT|LEVEL|FLOOR))", re.I)         # "building A" and "building B" of one job
JOISTS_OF = re.compile(r"(?:[/&+]|\bAND\b)\s*[A-Z0-9 ]{0,30}\bFRAMING\b(?:\s+PLAN)?", re.I)      # "first floor plan / second floor framing" shows the joists of the second floor, not its walls
RAISED = re.compile(r"\bNEW\s+(?:BUILDING|HOUSE|STRUCTURE|DWELLING)\b", re.I)
OTHER_SHEET = re.compile(r"(?:[EPMSCGLFD]|AS)[- ]?\d")        # the engineers' and the demolition sheets repeat the architect's walls
AS_IS = re.compile(r"\s*(A[EXD]|XA|D)[- ]?\d")        # sheets lettered like this show the house as it is or what is taken down, when the set says so of one of them
BEFORE = re.compile(r"\bEXIST|\bEX\.|DEMO|\bAS[- ]?BUILT|\(E\)\s*\w", re.I)
NOW = re.compile(r"\bNEW\b|PROPOSED|\([NP]\)\s*\w", re.I)          # "(E) MAIN FLOOR PLAN" beside "(N) MAIN FLOOR PLAN"
# what covers the outside walls: the item and how drawings write it. The first kind that fits a phrase takes it.
CLAD = [("FC-SIDING", "fiber-cement siding", r"(?:FIB(?:ER|RE)[-\s]*CEMENT|CEMENT\s+(?:BOARD|BD\.?)|CEMENTITIOUS)\s+(?:\w+\s+)?(?:SIDING|CLAPBOARDS?|PLANKS?|SHINGLES?)|HARDIE?[-\s]*(?:PLANK|SIDING|SHINGLE|LAP|BOARD\s+(?:LAP\s+)?SIDING)|HARDI[-\s]?PLANK"),
        ("VINYL-SIDING", "vinyl siding", r"VINYL\s+(?:\w+\s+)?(?:SIDING|CLAPBOARDS?|SHINGLES?)"),
        ("BRICK-VEN", "brick veneer", r"(?:FACE|MODULAR|VENEER)\s+BRICK|BRICK\s+(?:VENEER|VNR|FACING|CLADDING)(?!\s+RETAINING)"),
        ("STUCCO", "stucco", r"(?<!PARGE COAT )(?<!PARGE COAT\n)\bSTUCCO\b"),
        ("WD-SIDING", "wood siding", r"(?:WOOD|CEDAR|REDWOOD|PINE|SPRUCE|ENGINEERED\s+WOOD)\s+(?:\w+\s+)?(?:SIDING|CLAPBOARDS?|SHINGLES?)|\bCLAPBOARDS?\b|\bT\s?1-11\b")]
TRIM = re.compile(r"\s*,?\s*(?:AT|@|ON|OVER|TO)\s+(?:THE\s+|(?:NEW|EXISTING|EXIST\.?)\s+)*(?:BASE\b|FOUNDATION|WATER\s*TABLE|CHIMNEY|STOOP|STEPS?\b|STAIRS?\b|PIERS?\b|PORCH|COLUMNS?\b|POSTS?\b)", re.I)     # a part of the outside, not its walls
CLADDING = re.compile("|".join(f"(?P<k{i}>{c[2]})" for i, c in enumerate(CLAD)), re.I)
NAMES = {c[0]: c[1] for c in CLAD}
OPEN_AIR = re.compile(r"\b(?:PORCH|DECK|PATIO|BALCONY|TERRACE|LANAI|VERANDA|DRIVEWAY|AREAWAY|YARD|CARPORT|STOOP|COURT(?:YARD)?)\b", re.I)
NOTE = "Wood framing: "
LEFT_IN = "Siding: "
WALLS = ("WD-WALL-2X4", "WD-WALL-2X6")


def cladding_of(text):
    """{item: times named} for the siding, brick and stucco one sheet calls for. What is taken off does not count."""
    got = {}
    for m in CLADDING.finditer(text):
        if re.search(r"\b(?:REMOV\w*|DEMO\w*|STRIP)\b[^.;:]{0,25}$", text[max(0, m.start() - 40):m.start()], re.I) or re.match(r"\s*(?:TO\s+BE\s+REMOV|ROOF)", text[m.end():m.end() + 20], re.I):
            continue
        if TRIM.match(text[m.end():m.end() + 40]):
            continue
        code = CLAD[int(m.lastgroup[1:])][0]
        got[code] = got.get(code, 0) + 1
    return got


def cladding(p):
    """(the item that covers the outside walls or None, the other kinds the drawings also name)."""
    total = {}
    for s in _live(p):
        for code, n in ((s.get("framing") or {}).get("clad") or {}).items():
            total[code] = total.get(code, 0) + n
    order = sorted(total, key=lambda c: -total[c])
    return (order[0], order[1:]) if order else (None, [])


HOMEY = re.compile(r"\bDORMER|\bPORCH|\bATTIC|\bGABLE|\bBED\s?ROOM|\bDWELLING|\bRESIDEN\w+|\b(?:SINGLE|ONE|TWO|THREE|MULTI)[- ]FAMILY|\bCLAPBOARD|\bSHINGLE|\bMUDROOM|\bPANTRY|\bLIVING\s+ROOM|\bDINING\s+ROOM|\bKITCHEN", re.I)
SHOP = re.compile(r"\bRETAIL|\bOFFICE\b|\bRESTAURANT|\bCAFE\b|\bSTOREFRONT|\bCOMMERCIAL|\bTENANT|\bLOBBY|\bELEVATOR|\bCORRIDOR|\bSUITE\b|\bCLASSROOM", re.I)
ADDRESS = re.compile(r"\b(?:STREET|ST|AVENUE|AVE|ROAD|RD|SQUARE|SQ|DRIVE|DR|WAY|PLACE|PL|BOULEVARD|BLVD|HIGHWAY|HWY|LANE|LN)\b\.?[\s,|]*SUITE\b", re.I)       # the architect's own door, on every sheet
HOME_KINDS = 6      # different words of a house a set must use to be taken for one when no stud is named anywhere
HOME_TIMES = 3      # and how many times more often than the words of a shop or an office


def house_words(text):
    """The words of a house and of a shop or office on one sheet: {"homey": {word: times}, "shop": times}."""
    homey = {}
    for m in HOMEY.findall(text):
        k = re.sub(r"\s+", " ", m.upper())
        homey[k] = homey.get(k, 0) + 1
    return {"homey": homey, "shop": len(SHOP.findall(ADDRESS.sub(" ", text)))}


def reads_as_house(said):
    """Whether the lettering of the whole set is that of a house: many different house words, few of a shop."""
    homey, shop = {}, 0
    for q in said:
        shop += q.get("shop", 0)
        for k, n in (q.get("homey") or {}).items():
            homey[k] = homey.get(k, 0) + n
    return len(homey) >= HOME_KINDS and sum(homey.values()) >= HOME_TIMES * max(shop, 1)


def unlisted(text):
    """The text of a sheet without its list of abbreviations: "FC BRK FACE BRICK" or "CFMF" over "COLD-FORMED METAL FRAMING" names
    nothing that is in this building. Only a sheet with twenty short forms or more over their words has such a list."""
    lines = [q.strip() for q in text.split("\n")]
    under = [False] * len(lines)
    for i, q in enumerate(lines[1:], 1):        # the words under their short form: longer, in capitals, with the same first letter
        up = lines[i - 1]
        under[i] = not under[i - 1] and bool(re.fullmatch(r"[A-Z][A-Z./&]{1,6}", up)) and len(q) > len(up) and q[0] == up[0] and q == q.upper()
    if sum(under) < 20:
        return text
    def entry(q):           # short form and words on one line
        w = q.split()
        return q == q.upper() and 1 < len(w) < 8 and len(w[0]) < 7 and w[0].isalpha() and bool(re.search(r"\b" + ".*".join(w[0]), " ".join(w[1:])))      # its letters come in the words in that order
    return "\n".join(q for q, gone in zip(lines, under) if not gone and not entry(q))


LEVEL = re.compile(r"\b(FIRST|1ST|MAIN|SECOND|2ND|UPPER|THIRD|3RD|FOURTH|4TH)\s+(?:(?:FIN(?:ISH(?:ED)?)?\.?|SUB)[-\s]*)?(?:FLOOR|FLR\b\.?|FL\b\.?|LEVEL)\s*(?:(?:LEVEL|SUB\s?FLOOR|F\.?F\.?E?\b\.?|EL(?:EV)?\b\.?|[:=+])\s*)*"
                   r"(\d{1,3})\s*'\s*-?\s*(\d{1,2})(?:\s+(\d)\s*/\s*(\d{1,2}))?\s*(?:\"|\u201d|'')", re.I)
STOREY = {"FIRST": 1, "1ST": 1, "MAIN": 1, "SECOND": 2, "2ND": 2, "UPPER": 2, "THIRD": 3, "3RD": 3, "FOURTH": 4, "4TH": 4}
JOISTS = 1.0        # what floor joists, subfloor and board take of the height from floor to floor, in feet


def levels(text):
    """The heights of the floors above the ground, as elevations and sections mark them: [[which floor, feet]]."""
    got = {}
    for name, ft, inch, a, b in LEVEL.findall(" ".join(text.split())):
        got.setdefault(STOREY[name.upper()], set()).add(round(int(ft) + (int(inch) + (int(a) / int(b) if a and int(b) else 0)) / 12, 3))
    return [[k, *v] for k, v in sorted(got.items()) if len(v) == 1]        # two heights for one floor: one of them is something else


def words_of(text):
    """What one sheet says: {"wood": times named, "metal": times named, "clg": [ceiling heights in feet], "clad": {item: times named}}."""
    built = unlisted(text)
    return {**house_words(text), "home": bool(HOME.search(text)) and not FLATS.search(text), "flats": bool(FLATS.search(text)), "clad": cladding_of(built), "stays": len(STAYS.findall(text)), "wood": len(WOOD.findall(built)), "metal": len(METAL.findall(built)),
            "clg": [int(a) + int(b or 0) / 12 for a, b in CEILING.findall(text) if 7 <= int(a) <= 14 and int(b or 0) < 12], "levels": levels(text), "garage": bool(re.search(r"\bGARAGE\b(?!\s+(?:FLOOR\s+)?PLAN)", text, re.I))}


def _live(p):
    return [s for s in p.get("sheets") or [] if not s.get("superseded_by")]


def framing(p):
    """"wood", "metal" or "both" (the drawings name both and do not settle it)."""
    if (p.get("info") or {}).get("studs") in ("wood", "metal"):         # you said so
        return p["info"]["studs"]
    said = [s.get("framing") or {} for s in _live(p)]
    wood, metal = sum(q.get("wood", 0) for q in said), sum(q.get("metal", 0) for q in said)
    if wood >= 2 and wood > 3 * metal:
        return "wood"
    # house plans often leave the studs unsaid: the rooms of a home, siding, a pitched roof or one mention of wood, and never a metal stud
    home = sum(2 if re.search(r"\bBED(?:\s?(?:ROOM|RM))?\b|\bBEDROOM|\bBR\b|\bBDRM", r.get("name") or "", re.I) else bool(re.search(r"BATH|KITCHEN|LIVING|DINING|CLOSET|\bW\.?I\.?C|FAMILY|LAUNDRY|GARAGE", r.get("name") or "", re.I)) for s in _live(p) for r in (s.get("spaces") or {}).get("rooms", []))
    named = any(q.get("home") for q in said) and not any(q.get("flats") for q in said)      # "single family", "accessory dwelling"
    sign = wood or any((q.get("clad") or {}).get(c) for q in said for c in ("WD-SIDING", "FC-SIDING", "VINYL-SIDING")) or any(v["gables"] for s in _live(p) for v in s.get("elevations") or [])
    if (home >= 4 or named) and wood and metal <= 2 and wood >= metal:      # one metal stud in a list of abbreviations
        return "wood"
    if not metal and (home >= 4 and (sign or named) or named and sign):
        return "wood"
    if named and (not metal or metal == 1 and home >= 4):       # the set calls itself a one-, two- or three-family house or a residence
        return "wood"
    if not metal and (home >= 4 or named) and any(q.get("pictured") or q.get("text_method") == "ocr" for q in _live(p)):     # less of a scan's lettering comes through
        return "wood"
    if not metal and reads_as_house(said):          # no stud named anywhere, and the set speaks of dormers, porches, bedrooms and an attic
        return "wood"
    return "both" if wood >= 2 and metal else "metal"


def ceiling(p):
    """The ceiling height nearly every room note gives, or None."""
    h = [round(x, 2) for s in _live(p) for x in (s.get("framing") or {}).get("clg", [])]
    if len(h) < 3:
        return None
    top = max(set(h), key=h.count)
    return top if h.count(top) >= 0.7 * len(h) else None


def storey(p):
    """The height of the walls by the floor levels on the elevations and sections, or None: from floor to floor, less the joists."""
    up = []
    for s in _live(p):
        if re.search(r"ELEV|SECTION", titles(s), re.I):
            at = dict((s.get("framing") or {}).get("levels") or [])
            up += [at[k + 1] - at[k] for k in at if k + 1 in at]
    up = sorted(h for h in up if 7.5 <= h <= 13)
    return round((up[len(up) // 2] - JOISTS) * 12) / 12 if up else None


def indoors(walls, rooms, ppf):
    """(grid, cells per point, x and y of its corner): 0 outside the building, 1 inside it, 2 on a wall. Openings up to the
    width of a garage door are closed first. Porches, decks and patios count as outside."""
    from PIL import Image, ImageDraw
    from scipy import ndimage
    P = np.array([(*w["p"][0], *w["p"][1], w["thick_in"]) if w["o"] == "x" else (w["a"], w["c"], w["b"], w["c"], w["thick_in"]) if w["o"] == "h"
                  else (w["c"], w["a"], w["c"], w["b"], w["thick_in"]) for w in walls], float)
    lo, hi = np.minimum(P[:, :2], P[:, 2:4]).min(0) - 6 * ppf, np.maximum(P[:, :2], P[:, 2:4]).max(0) + 6 * ppf
    k = min(4 / ppf, 2000 / max(hi - lo))
    W, H = (np.ceil((hi - lo) * k).astype(int) + 1).tolist()
    img = Image.new("L", (W, H), 0)
    pen = ImageDraw.Draw(img)
    for x0, y0, x1, y1, t in P:
        pen.line([tuple((np.array([x0, y0]) - lo) * k), tuple((np.array([x1, y1]) - lo) * k)], fill=2, width=max(1, int(round(t / 12 * ppf * k))))
    wall = np.asarray(img) > 0
    ends = np.concatenate([P[:, :2], P[:, 2:4]])
    def free(i, e):         # the wall just stops here: no other wall meets its end
        a, b = P[:, :2], P[:, 2:4] - P[:, :2]
        t = (((e - a) * b).sum(1) / np.maximum((b * b).sum(1), 1e-9)).clip(0, 1)
        d = np.hypot(*(a + b * t[:, None] - e).T)
        d[i] = np.inf
        return d.min() > 0.9 * ppf
    loose = [(i, s, ends[i + s * len(P)]) for i in range(len(P)) for s in (0, 1) if free(i, ends[i + s * len(P)])]
    open_end = {(i, s) for i, s, _ in loose}
    gaps = []
    for n, (i, s, e) in enumerate(loose):       # two walls that both stop at the same line: a wall of glass between them
        for j, r, f in loose[n + 1:]:
            u = P[i, 2:4] - P[i, :2]
            v = P[j, 2:4] - P[j, :2]
            u, v, g = (u if s else -u) / max(np.hypot(*u), 1e-9), (v if r else -v) / max(np.hypot(*v), 1e-9), f - e
            D = np.hypot(*g)
            if u @ v > 0.99 and abs(g @ u) < 1.0 * ppf and 2 * ppf < D < 18 * ppf:
                gaps.append((D if D < 8 * ppf else 9 * ppf, tuple((e - lo) * k), tuple((f - lo) * k)))
    for n, (x0, y0, x1, y1, _) in enumerate(P):     # straight on from the end of a wall to the next one
        for s, a, b in ((1, np.array([x0, y0]), np.array([x1, y1])), (0, np.array([x1, y1]), np.array([x0, y0]))):
            u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
            t = np.arange(int(1.5 * k * ppf), int(18 * ppf * k))[:, None] / k
            q = ((b + u * t - lo) * k).astype(int)
            q = q[(q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < W) & (q[:, 1] < H)]
            hit = np.nonzero(wall[q[:, 1], q[:, 0]])[0]
            if len(hit) and (float(t[hit[0], 0]) < 8 * ppf or (n, s) in open_end):
                gaps.append((float(t[hit[0], 0]), tuple((b - lo) * k), tuple(q[hit[0]].astype(float))))
    def shut_to(ft):
        im = Image.fromarray(wall.astype(np.uint8))
        for g, a, b in gaps:
            if g <= ft * ppf:
                ImageDraw.Draw(im).line([a, b], fill=1, width=2)
        s = np.asarray(im) > 0
        s = ndimage.binary_closing(np.pad(s, 8), iterations=max(1, int(0.75 * ppf * k)))[8:-8, 8:-8] | s
        lab, _ = ndimage.label(~s)
        return lab == lab[0, 0]
    out, most = shut_to(8), shut_to(18)
    # what only the wide openings close in is a garage or a big room when it has a name or real size, a recess or porch if not
    lab, n = ndimage.label(out & ~most)
    names = [((r["bbox"][0] + r["bbox"][2]) / 2, (r["bbox"][1] + r["bbox"][3]) / 2) for r in rooms if r.get("name") and not OPEN_AIR.search(r["name"])]
    held = {int(lab[int((y - lo[1]) * k), int((x - lo[0]) * k)]) for x, y in names if 0 <= (y - lo[1]) * k < H and 0 <= (x - lo[0]) * k < W}
    size = np.bincount(lab.ravel(), minlength=n + 1) / (ppf * k) ** 2
    for i in range(1, n + 1):
        if i in held or size[i] > 150:
            out &= lab != i
    open_air = Image.new("L", (W, H), 0)
    for r in rooms:
        if OPEN_AIR.search(r.get("name") or "") and len(r.get("ring") or []) > 2:
            ImageDraw.Draw(open_air).polygon([tuple((np.array(q) - lo) * k) for q in r["ring"]], fill=1)
    out |= (np.asarray(open_air) > 0) & ~wall
    return np.where(wall, 2, np.where(out, 0, 1)), k, lo


def mark_outside(walls, rooms, ppf):
    """Sets outside on each wall with the building on one side and the open air on the other."""
    for w in walls:
        w.pop("outside", None)
    if len(walls) < 4:
        return
    G, k, lo = indoors(walls, rooms, ppf)
    H, W = G.shape
    for w in walls:
        (ax, ay), (bx, by) = w["p"] if w["o"] == "x" else ((w["a"], w["c"]), (w["b"], w["c"])) if w["o"] == "h" else ((w["c"], w["a"]), (w["c"], w["b"]))
        L = max(np.hypot(bx - ax, by - ay), 1e-9)
        u = np.array([bx - ax, by - ay]) / L
        n = np.array([-u[1], u[0]])
        mid = np.array([ax, ay]) + u * (np.linspace(0.08, 0.92, 15) * L)[:, None]
        seen = []
        for side in (-1, 1):
            got = np.full(len(mid), 2)
            for far in (0.4, 0.8, 1.3):         # the first clear spot beside the wall
                q = ((mid + n * side * (w["thick_in"] / 24 + far) * ppf - lo) * k).astype(int)
                v = G[np.clip(q[:, 1], 0, H - 1), np.clip(q[:, 0], 0, W - 1)]
                got = np.where(got == 2, v, got)
            seen.append(got)
        a, b = seen
        if max(((a == 0) & (b == 1)).mean(), ((b == 0) & (a == 1)).mean()) >= 0.6:
            w["outside"] = True
    _facing(walls, ppf)


def _facing(walls, ppf):
    """Where a gap let the open air in and much of the outline was lost: a wall that sees no other wall on one side, all the
    way out, and does on the other side is an outside wall."""
    import surety
    s = {"ppf": ppf, "walls": walls}
    got, least = surety.outline(s, all_plans=True)
    if not least or got >= 0.8 * least:
        return
    ends = []
    for w in walls:
        ends.append((*w["p"][0], *w["p"][1]) if w["o"] == "x" else (w["a"], w["c"], w["b"], w["c"]) if w["o"] == "h" else (w["c"], w["a"], w["c"], w["b"]))
    P = np.array(ends, float)
    long = np.hypot(P[:, 2] - P[:, 0], P[:, 3] - P[:, 1]) > 2.5 * ppf
    A, D = P[:, :2], P[:, 2:] - P[:, :2]
    add = []
    for i, w in enumerate(walls):
        if w.get("outside") or not long[i]:
            continue
        u = D[i] / np.hypot(*D[i])
        n = np.array([-u[1], u[0]])
        sees = []
        for side in (-1, 1):
            hit = 0
            for t in (0.12, 0.3, 0.5, 0.7, 0.88):
                o = A[i] + D[i] * t + n * side * (w["thick_in"] / 24 + 0.3) * ppf
                r = n * side
                den = r[0] * D[:, 1] - r[1] * D[:, 0]
                with np.errstate(divide="ignore", invalid="ignore"):
                    q = A - o
                    far = (q[:, 0] * D[:, 1] - q[:, 1] * D[:, 0]) / den
                    at = (q[:, 0] * r[1] - q[:, 1] * r[0]) / den
                hit += bool(((np.abs(den) > 1e-6) & (far > 0) & (far < 60 * ppf) & (at > -0.02) & (at < 1.02) & long).any())
            sees.append(hit)
        if min(sees) <= 1 and max(sees) >= 4:
            add.append(w)
    for w in add:
        w["outside"] = True
    now, _ = surety.outline(s, all_plans=True)
    if now > 1.2 * least:           # too much: the walls are not one plan
        for w in add:
            w.pop("outside", None)


def titles(s):
    """A sheet's title and the titles under its plans."""
    return " ".join([s.get("title") or "", *(s.get("plans") or [])])


PAPERS = re.compile(r"\bORDINANCE\b|\bAPPLICATION\b|\bBY-?LAWS?\b", re.I)


def lettered(live):
    """Marks the plain titled plans among the sheets whose number says they show the house as it is: AE2.1 "lower level floor plan"
    beside AE2.2 "upper level demo floor plan". And where the old plans and the new ones name one floor differently ("lower level"
    on the old, "first floor" on the new), notes on the old sheet that it is that floor too."""
    plain = {re.sub(r"\W", "", s.get("sheet_no") or "") for s in live}
    for s in live:
        s.pop("as_is", None), s.pop("also", None)
    if any(was(s) for s in live):
        for s in live:
            twin = re.sub(r"\W", "", re.sub(r"^\s*(?:A[EXD]|XA|D)", "A", s.get("sheet_no") or ""))
            if AS_IS.match(s.get("sheet_no") or "") and twin in plain and not was(s) and not NOW.search(titles(s)) and not re.search(r"\bWORK\b", titles(s), re.I):
                s["as_is"] = True
    plans = [(s, {f for f in stories(s) if f in LADDER}) for s in live if s.get("walls") and s.get("plans") and not TRADE.search(titles(s)) and not re.search(r"DIAGRAM", titles(s), re.I)]
    old = set().union(*[f for s, f in plans if was(s)])
    new = set().union(*[f for s, f in plans if not was(s)])
    a, b = old - new, new - old
    if len(a) == len(b) == 1 and len(old) > 1 and abs(LADDER.index(min(a)) - LADDER.index(min(b))) == 1:
        for s, f in plans:
            if was(s) and a & f:
                s["also"] = [min(a), min(b)]


LADDER = ["basement", "first", "second", "third", "fourth"]


def was(s):
    """Whether a sheet shows the house as it is now, or what is taken down. The titles under its plans say more than the title block."""
    if PAPERS.search(s.get("title") or "") and not s.get("walls"):      # "Demolition Delay Ordinance" is a page of town papers and says nothing of the house
        return False
    heads = [q for q in s.get("plans") or [] if re.search(r"PLAN|FLOOR|LEVEL", q, re.I)]
    now = NOW.search
    if heads and all(BEFORE.search(q) and not now(q) for q in heads):
        return True
    t = titles(s)
    if s.get("as_is") and not now(t):
        return True
    if re.match(r"\s*E[XC]-?\d", s.get("sheet_no") or "") and not now(t):       # sheets numbered EX-1 or EC-1 hold the existing conditions
        return True
    if any(BEFORE.search(q) for q in heads) and any(not BEFORE.search(q) for q in heads) and not BEFORE.search(s.get("title") or ""):
        return False            # a floor plan with its demolition plan beside it is the new floor
    return bool(BEFORE.search(t)) and not now(t)


LAND = re.compile(r"\bVEGETATI(?:ON|VE)\b|\bDEFENSIBLE\s+SPACE|\bFUEL\s+(?:MODIFICATION|MANAGEMENT|REDUCTION)|\b(?:SITE|PLOT|LOT|LANDSCAPE|PLANTING|GRADING|DRAINAGE|UTILITY|SURVEY|SETBACKS?|OPEN\s+SPACE|PARKING\s+(?:SPACES?|LOT|LAYOUT|PLAN)|LAYOUT\s+AND\s+MATERIALS)\b", re.I)


WORKING = 13                    # points to the foot: 3/16 in and up is a plan to build from
SURVEYED = re.compile(r"PLAN\s+OF\s+LAND|\bSURVEYORS?\b|\bPLOT\s+PLAN|\b[NS]\s?\d{1,2}\s?[°\"*]\s?\d{1,2}\s?['’]", re.I)


def on_the_lot(views, ppf=None, text=""):
    """Whether what a sheet draws to scale is the lot, by the titles under its drawings, whatever its title block says. A surveyor's
    plan has no title under it, but it is drawn at so many tens of feet to the inch and speaks of land, bearings or square feet of lot."""
    if ppf and not any(v["rank"] == 2 for v in views) and any(abs(720 / k / ppf - 1) < 0.01 for k in (100, 200, 300, 400, 500)) and SURVEYED.search(text):
        return True
    return not any(v["rank"] == 2 for v in views) and any(v["ppf"] and v["rank"] == 1 and LAND.search(v["title"]) for v in views)


def land(s):
    """Whether a sheet shows the lot and not a floor of the house: a site, plot, planting or grading plan with no floor named on it."""
    t = " ".join([s.get("title") or "", *(s.get("plans") or [])])
    return bool(s.get("lot") or LAND.search(s.get("title") or "") or re.match(r"\s*(?:L|C|SP|EC)-?\d", s.get("sheet_no") or "") and not re.search(r"PLAN", s.get("title") or "", re.I)) and not re.search(r"FLOOR|LEVEL|STOR(?:E)?Y|BASEMENT|BSMT|ATTIC|UNIT", t, re.I) and not stories(s)


def no_floor(s):
    """Whether a sheet shows framing, foundations or roofs and no floor plan with its walls."""
    heads = [q for q in s.get("plans") or [] if re.search(r"PLAN|FLOOR|LEVEL", q, re.I)] or [s.get("title") or ""]
    return all(NO_FLOOR.search(q) and (re.search(r"FOUNDATION|FOOTING|FRAMING", q, re.I) or not stories({"title": q})) for q in heads)


STREET = re.compile(r"\b(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|1ST|2ND|3RD|[4-9]TH)\s+(?:STREET|ST\b\.?|AVENUE|AVE\b\.?)(?!\s*(?:FLOOR|FLR?\b|LEVEL|STORY))", re.I)


def stories(s):
    """The floors one sheet shows, from its title and the titles under its plans, and the units it names. "Third Street" in
    the title block is an address: it is left out, and where the titles under the plans name floors the title block is not asked."""
    t = JOISTS_OF.sub(" ", STREET.sub(" ", titles(s)))
    heads = JOISTS_OF.sub(" ", " ".join(s.get("plans") or []))
    if heads and any(re.search(rx, heads, re.I) for _, rx in STORIES) and not re.search(r"FLOOR|\bPLANS?\b|LEVEL|BASEMENT|ATTIC|STORY", s.get("title") or "", re.I):
        t = STREET.sub(" ", heads)
    many = {str(n) for a, how, b, c in LEVELS.findall(t) for n in ([int(c)] if c else range(int(a), int(b) + 1) if how.upper() not in ("&", "AND", ",", "+") else (int(a), int(b)))}
    many = {{"1": "first", "2": "second", "3": "third", "4": "fourth"}.get(n, "level " + n) for n in many}
    named = many | {k for k, rx in STORIES if re.search(rx, t, re.I)}
    if s.get("also") and s["also"][0] in named:         # the new plans call this floor by another name
        named = named | {s["also"][1]}
    return named | {m.upper() for m in re.findall(r"\bUNIT\s+(?:TYPE\s+)?[A-Z0-9]{1,2}\b", t, re.I)}


def _whole(q, s, show):
    """Whether sheet q draws a whole floor that sheet s draws small, and not an enlarged part of it: by the length of its walls
    against the walls of one floor on s."""
    ft = lambda x: sum(w["len_ft"] for w in x.get("walls") or [])
    return ft(q) >= 0.4 * ft(s) / max(1, len(show))


def _unread(s):
    """Whether a sheet is named as the new floor plan and no wall was read on it, mostly for want of its scale."""
    t = titles(s)
    return bool(s.get("vector")) and s.get("kind", "drawing") == "drawing" and not s.get("walls") and not was(s) and not land(s) \
        and bool(NOW.search(t) and re.search(r"PLANS?\b", t, re.I)) and not (TRADE.search(t) or SUMS.search(t) or NO_FLOOR.search(t))


def counted(p):
    """The sheets whose walls are priced: one for each floor of the house. The same walls are drawn again on the electrical,
    ceiling and demolition plans, and an existing plan shows what was there before."""
    import planfix
    if planfix.picked(p):
        return planfix.picked(p)
    can, wood = [], framing(p) == "wood"
    for i, s in enumerate(_live(p)):
        ft = sum(w["len_ft"] for w in s.get("walls") or [] if w.get("code") in WALLS or w.get("left") or not wood and w.get("code"))
        if ft and not land(s):         # the walls and edges on a site plan are not the house's
            t = " ".join([s.get("title") or "", *(s.get("plans") or [])])
            old = was(s)
            heads = [q for q in s.get("plans") or [] if re.search(r"PLAN|FLOOR|LEVEL", q, re.I)]        # what stands under the drawings says more than the title block
            other = (2 * sum(bool(TRADE.search(q)) for q in heads) > len(heads) if heads else TRADE.search(t)) or s.get("elevations")
            lettered = bool(OTHER_SHEET.match(s.get("sheet_no") or ""))        # an engineer's sheet by its number: that alone only breaks a tie, because numbers are misread
            other = other or lettered and not (stories(s) and re.search(r"FLOOR|PLAN|LEVEL|BASEMENT", t, re.I))
            size, show = s.get("ppf") or 0, stories(s)
            larger = [stories(q) & show for q in _live(p) if q is not s and (q.get("ppf") or 0) >= 1.9 * size and q.get("walls") and stories(q) & show and _whole(q, s, show) and not was(q) and not no_floor(q) and not TRADE.search(titles(q))]
            other = other or no_floor(s) or bool(SUMS.search(s.get("title") or "")) or bool(larger) and (size < WORKING or show <= set().union(*larger))    # a small plan for the zoning figures; a plan at a working scale stays unless every floor on it is drawn larger
            part = not wood and bool(heads or t) and all(PARTIAL.search(q) for q in heads or [t])
            can.append(((old, bool(other), part, not re.search(r"PLAN|FLOOR", t, re.I), lettered, -ft, i), s["id"], stories(s), old))
    # one drawing shows one floor: where its own title and the title block name different floors, the one another sheet shows alone is not this one
    alone = lambda k, but: any(f == {k} and not o and not a[1] and i != but for a, i, f, o in can)
    for n, (a, i, f, o) in enumerate(can):
        s = next(q for q in _live(p) if q["id"] == i)
        heads = s.get("plans") or []
        if len(f) == 2 and len(heads) == 1 and not o:
            said, block = (stories({"title": t}) for t in (heads[0], s.get("title") or ""))
            if len(said) == 1 and len(block) == 1 and said != block:
                gone = said if alone(min(said), i) and not alone(min(block), i) else block if alone(min(block), i) and not alone(min(said), i) else set()
                if gone:
                    can[n] = (a, i, f - gone, o)
    # a ground level under a first level is a floor of its own
    by = {s["id"]: s for s in _live(p)}
    title = {i: " ".join([s.get("title") or "", *(s.get("plans") or [])]) for i, s in by.items()}
    low = {q[1] for q in can if re.search(r"\bGROUND\s+(?:LEVEL|FLOOR)", title[q[1]], re.I) and not re.search(r"FIRST|1ST", title[q[1]], re.I)}
    if low and any(re.search(r"FIRST|1ST", title[q[1]], re.I) for q in can if q[1] not in low):
        can = [(a, i, (f - {"first"}) | {"ground"} if i in low else f, o) for a, i, f, o in can]
    # the front house and the rear house each have a first floor
    of = {q[1]: {m.upper() for m in BUILDING.findall(title[q[1]]) or LETTERED.findall(title[q[1]])} for q in can}
    house = {i: min(b) for i, b in of.items() if len(b) == 1} if len({min(b) for i, b in of.items() if len(b) == 1 for q in can if q[1] == i and not q[3]}) > 1 else {}
    # so does a small house behind the main one, whether or not the main one's plans say which house they show
    if not house:
        own = {q[1]: hs for q in can if not q[3] and (not q[0][1] or by[q[1]].get("elevations")) and (hs := [h for h in by[q[1]].get("plans") or [] if re.search(r"FLOOR|PLAN|LEVEL", h, re.I) and not NO_FLOOR.search(h) and not LAND.search(h)])}
        small = {i for i, hs in own.items() if all(SMALL.search(h) for h in hs)}
        if not any((by[i].get("framing") or {}).get("garage", True) for i in own if by[i].get("plans") and not all(GARAGE.fullmatch(h) for h in own[i])):
            small |= {i for i, hs in own.items() if all(GARAGE.fullmatch(h) for h in hs)}      # no plan of the house has a garage on it: this one stands by itself
        if small and any(f and not o and i in own and i not in small for a, i, f, o in can):
            house = {i: ("GARAGE" if GARAGE.fullmatch(own[i][0]) else "SMALL") if i in small else "MAIN" for i in own}
            can = [(a, i, f or {"first"} if i in small else f, o) for a, i, f, o in can]
    # so do the new building on the lot and the house beside it that is altered, shown as it is and as it will be
    raised = {q[1] for q in can if not q[3] and (hs := [h for h in by[q[1]].get("plans") or [] if stories({"title": h})]) and all(RAISED.search(h) for h in hs)}
    altered = {q[1] for q in can if not q[3] and q[1] not in raised and any(BEFORE.search(h) for h in by[q[1]].get("plans") or []) and any(not BEFORE.search(h) and stories({"title": h}) for h in by[q[1]].get("plans") or [])}
    if not house and raised and altered:
        house = {**{i: "NEW" for i in raised}, **{i: "ALTERED" for i in altered}}
    # so do two units; one unit drawn floor by floor is one house
    lone = lambda q: [k for k in q[2] if k.startswith("UNIT ")]
    if not house and any(len(q[2]) > len(lone(q)) for q in can):
        house = {q[1]: lone(q)[0] for q in can if len(lone(q)) == 1 and len(q[2]) > 1}
        can = [(a, i, {k for k in f if not k.startswith("UNIT ")} if i in house else f, o) for a, i, f, o in can]
    got, seen = [], set()
    named = any(q[2] and not q[3] for q in can)
    if can and all(q[3] for q in can) and any(_unread(s) for s in _live(p)):       # only the house as it is could be read: its walls are not the work
        return []
    for key, sid, floors, old in sorted(can, key=lambda q: q[0]):
        if not got:
            got, seen = [sid], {(house.get(sid), k) for k in floors or {"one"}}
            first_named = bool(floors)
        elif old or named and not floors or not floors and first_named or any(k in floors and (at == house.get(sid) or not at or sid not in house) for at, k in seen) or (not floors and any(k == "one" for _, k in seen)):
            continue
        else:
            got.append(sid)
            seen |= {(house.get(sid), k) for k in floors}
    # small plans of all floors, drawn to add up areas, are better than a price for one floor of the house
    import oldwalls
    def read(sid):          # the floors on a sheet whose walls were read
        s = next(q for q in _live(p) if q["id"] == sid)
        return set().union(*(f for _, f, _, i in oldwalls.drawings_of(s) if len(i) > 3))
    small = [q for q in can if not q[3] and not house and first_named and len(seen) == 1 and {k for _, k in seen} < q[2] and len(read(q[1])) > 2 and not no_floor(next(s for s in _live(p) if s["id"] == q[1]))] if got else []
    if small and not any(q[3] for q in can if q[1] in got):
        return [min(small, key=lambda q: (-len(q[2]), q[0]))[1]]
    return got


def floor_plans(p):
    """For a building without wood framing: the floor plans to price, one for each floor, when the set names them; else an empty set
    and the sheet with the most of each wall counts. A plan drawn in areas (AREA A, AREA B) or that names no floor plan is left to that rule."""
    S = {s["id"]: s for s in _live(p)}
    got = [S[i] for i in counted(p)]
    named = lambda s: any(re.search(r"\bFLOOR\s+PLAN|\bPLAN\b.*\b(?:LEVEL|FLOOR)\b|\bLEVEL\b.*\bPLAN\b", q, re.I) and not TRADE.search(q) and not PARTIAL.search(q) for q in s.get("plans") or [s.get("title") or ""])
    if not got or not all(named(s) and not was(s) and not no_floor(s) for s in got) or any(re.search(r"\b(?:AREA|ZONE|SECTOR|SEGMENT|WING|QUAD(?:RANT)?)\s*['\"]?[A-H1-9]\b", titles(s), re.I) for s in S.values() if s.get("walls")):
        return set()
    return {s["id"] for s in got}


def outer(walls, named):
    """How thick the outside walls of a floor with named rooms are drawn, when that is more than 8 in and nearly all of them agree,
    or None. A wall just as thick that the outline of the house did not take in is one of them, not a wall of brick."""
    out = [w for w in walls if w.get("outside") and 8 < w["thick_in"] <= 14 and not w.get("stays")]
    ft = sum(w["len_ft"] for w in out)
    if named < 3 or ft < 40:
        return None
    t = max(out, key=lambda w: sum(q["len_ft"] for q in out if abs(q["thick_in"] - w["thick_in"]) < 0.6))["thick_in"]
    return t if sum(q["len_ft"] for q in out if abs(q["thick_in"] - t) < 0.6) >= 0.8 * ft else None


def apply(p):
    """Gives each wall the item it is priced as. Runs before every takeoff, so a changed scale or set is taken in."""
    import cellar as basement, geometry, oldwalls, openair, planfix
    oldwalls.settle(p)
    kind, (clad, other) = framing(p), cladding(p)
    low = kind == "wood" and ceiling(p) is None and storey(p) is None
    chosen = planfix.picked(p) or []
    said = kind == "wood" and sum((s.get("framing") or {}).get("wood", 0) for s in _live(p)) > 0
    for s in _live(p):
        s["notes"] = [n for n in s.get("notes") or [] if not n.startswith(NOTE)]
        walls = []
        for w in s.get("walls") or []:
            if w.get("air") and w.get("code") == "EXISTING":        # taken out the last time: judged again below, also when the studs are now another kind
                w["code"] = w.pop("air")
            if oldwalls.there(w, p):
                w["code"], w["left"] = "EXISTING", True
                continue
            if w.pop("left", None):
                w["code"] = geometry.wall_type(w["thick_in"])
            if w.get("base"):           # a side you traced as a foundation wall
                w["code"] = "EXISTING"
                w.pop("wood", None)
                continue
            if w.get("hand"):           # a wall you traced, drew or marked as new is a wall to build, however thick it looks
                w["code"] = "PART-362-2S" if w["thick_in"] < 5.75 else "PART-600-2S"
            if w["code"] != "EXISTING" or w.get("outside") or w.get("wood") or kind == "wood" and 8 < w["thick_in"] <= 14:
                walls.append(w)
        if kind != "wood":
            for w in walls:
                if w.pop("wood", None):
                    w["code"] = geometry.wall_type(w["thick_in"]) if not w.get("hand") else "PART-362-2S" if w["thick_in"] < 5.75 else "PART-600-2S"
            openair.mark_others(s)
            if kind == "both" and any(w["code"] != "EXISTING" for w in walls):
                s["notes"].append(NOTE + "these drawings name both wood and metal studs. The partitions are priced as metal studs: change them on the Takeoff page if they are wood.")
            continue
        s["cladding"] = clad
        cellar = stories(s) == {"basement"}         # its outside walls are the foundation, but for the framed ones
        low_ones = {id(w) for w in s.get("walls") or []} if cellar else {id(s["walls"][i]) for _, f, _, at in oldwalls.drawings_of(s) if f == {"basement"} for i in at} if "basement" in stories(s) and s.get("ppf") else set()
        if low_ones:                                # it can be drawn beside the other floors
            basement.sort({**s, "walls": [w for w in s["walls"] if id(w) in low_ones]})
        for w in walls:
            if id(w) in low_ones:
                continue
            w.pop("frame", None), w.pop("lining", None), w.pop("found", None), w.pop("well", None)
        named = sum(bool(r.get("name")) for r in (s.get("spaces") or {}).get("rooms", []))
        bare = no_floor(s) and s["id"] not in chosen
        floors = stories(s)
        if not s.get("remodel") and floors and "basement" not in floors:        # a new house whose rooms carry no names: above the ground its thick outside walls are framed too
            named = max(named, 3)
        skin = outer([w for w in walls if id(w) not in low_ones], named)
        for w in walls:
            t = w["thick_in"]
            if not w.get("hand") and (bare or id(w) in low_ones and (w.get("well") or w.get("outside") and not w.get("frame") or w.get("found")) or (t > 8 and not (w.get("outside") and t <= 14 and named >= 3) and not (skin and abs(t - skin) < 0.6 and id(w) not in low_ones))):
                w["code"] = "EXISTING"
            else:
                w["code"] = WALLS[0] if t < 5.75 else WALLS[1]
            w["wood"] = True
        openair.mark(s)             # edges of decks and porches and lines outside the house are not walls to build
        if any(w["code"] in WALLS for w in walls):
            says = NOTE + ("the drawings call for wood studs, so the walls are" if said else "this is a house and the drawings do not say what its studs are, so the walls are") + " priced as wood studs with gypsum board."
            if any(w.get("outside") and w["code"] in WALLS for w in walls):
                says += " Outside walls also get sheathing and insulation."
                if clad:
                    says += (f" They are covered with {NAMES[clad]}, which the drawings name" + (" most; they also name " + " and ".join(NAMES[c] for c in other) + ", so check which walls get which" if other else "")
                             + ".")
                else:
                    says += " The drawings do not say what covers them, so siding, brick or other cladding is not priced: add it on the Takeoff page."
            ft, line = (sum(w["len_ft"] for w in walls if w.get(k) and w["code"] in WALLS) for k in ("frame", "lining"))
            if ft or line:
                says += " " + " and ".join(q for q in (f"{ft:,.0f} ft of the basement's outside walls" if ft else "", f"{line:,.0f} ft of walls along the foundation" if line else "") if q) + " are drawn like framed walls and are priced as studs; the rest of the outside is taken for the foundation."
            if (s.get("framing") or {}).get("stays") and not s.get("told"):
                says += " This sheet also shows existing walls. They are measured and priced like the new ones: take them out on the Takeoff page."
            if low:
                says += " No ceiling height was read from the drawings: check the wall height on the Overview page."
            s["notes"].append(says)
    if kind == "wood":
        use = counted(p)
        for s in _live(p):
            if any(w["code"] in WALLS for w in s.get("walls") or []) and s["id"] not in use:
                s["notes"] = [n for n in s["notes"] if not n.startswith(NOTE)] + [NOTE + "the walls on this sheet are not priced, because another sheet shows the same floor."]


def run_through(s, outside=True, every=False):
    """Feet of outside (or inside) wall on one sheet with the gaps at doors and wide openings closed: siding is measured straight past an
    opening, and the opening is taken out afterwards. every: also the walls that are there already; "all": also foundations and
    other walls that are not priced here."""
    ppf = s.get("ppf") or 0
    out = [w for w in s.get("walls") or [] if (every == "all" or w["code"] in WALLS or every and w.get("left")) and bool(w.get("outside")) == outside]
    ft = sum(w["len_ft"] for w in out)
    if not ppf:
        return ft
    solid = [w for w in s["walls"] if w["o"] != "x"]
    for o in "hv":
        rows = sorted((w for w in out if w["o"] == o), key=lambda w: w["a"])
        turns = [(w["c"], w["a"], w["b"]) for w in solid if w["o"] != o]
        for i, w in enumerate(rows):
            after = [q for q in rows if abs(q["c"] - w["c"]) < 0.4 * ppf and q["b"] > w["b"]]
            if not after:
                continue
            q = min(after, key=lambda q: q["a"])
            gap = q["a"] - w["b"]
            if not 0.3 * ppf < gap <= 17 * ppf:
                continue
            # a wall that turns away at either end makes it a recess, not an opening
            if any(min(abs(c - w["b"]), abs(c - q["a"])) < 0.8 * ppf and b > w["c"] - 0.8 * ppf and a < w["c"] + 0.8 * ppf for c, a, b in turns):
                continue
            ft += gap / ppf
    return ft


def widest(p):
    """The longer side of the building in feet, from the walls that are priced, with room for porches and steps."""
    big = 0
    for s in _live(p):
        if s["id"] in counted(p) and s.get("ppf"):
            w = s["walls"]
            xs = [x for q in w for x in ([p_[0] for p_ in q["p"]] if q["o"] == "x" else [q["a"], q["b"]] if q["o"] == "h" else [q["c"]])]
            ys = [y for q in w for y in ([p_[1] for p_ in q["p"]] if q["o"] == "x" else [q["a"], q["b"]] if q["o"] == "v" else [q["c"]])]
            if xs and ys:
                big = max(big, (max(xs) - min(xs)) / s["ppf"], (max(ys) - min(ys)) / s["ppf"])
    return 1.5 * big + 15 if big else None


def from_elevations(p, h):
    """{sheet id: [(code, SF, how)]}: what the elevations add to the siding and wall sheathing and take out of the siding."""
    import elevations
    use = [s for s in _live(p) if s["id"] in counted(p)]
    clad = next((s.get("cladding") for s in use if s.get("cladding")), None)
    got = elevations.totals(p, widest(p))
    gross = sum(run_through(s) for s in use) * h
    for s in use:
        s["notes"] = [n for n in s["notes"] if not n.startswith(LEFT_IN)]
    if not gross:
        return {}
    whole = sum(run_through(s, every=True) for s in use) * h       # in a remodel the elevations also show the walls that are there
    share = min(1.0, gross / whole) if whole else 1.0
    if not got or got["open"] > 0.5 * max(whole, gross):
        if clad and use:
            use[0]["notes"].append(LEFT_IN + ("the elevations show more window and door area than fits these walls, so nothing was taken out of the siding or brick, and gables were not added."
                                              if got else "no elevation could be read, so windows and doors are not taken out of the siding or brick, and gables above the ceiling line are not in it."))
        return {}
    where, out = "elevations on " + ", ".join(got["sheets"]), []
    part = ""
    if share < 0.95:            # which openings are in the new walls is not known: the new walls' share of them
        got = {**got, "gable": got["gable"] * share, "open": got["open"] * share}
        part = f"{share:.0%} (the new walls' share) of "
    if got["gable"]:
        out += [(c, got["gable"], f"{part}{got['gables']} gable{'s' if got['gables'] > 1 else ''} on the {where}, {got['gable']:,.0f} SF") for c in ("WD-SHEATH-WALL", *(("WRB", clad) if clad else ()))]
    if got["open"] and clad:
        out.append((clad, -got["open"], f"less {part}{got['count']} windows and doors on the {where}, {got['open']:,.0f} SF"))
    if clad and got["sides"] < 4 and use:
        use[0]["notes"].append(LEFT_IN + f"only the {', '.join(got['names'])} elevation{'s' if got['sides'] > 1 else ''} could be read. Windows, doors and gables on the other sides still need to be taken off.")
    return {got["sheet"]: out}


def lines(s, h):
    """The items that go with the wood walls of one sheet: [(code, SF, how it was worked out)]. The studs are priced by the
    length of each wall item, like any partition."""
    wood = [w for w in s.get("walls") or [] if w["code"] in WALLS]
    out = sum(w["len_ft"] for w in wood if w.get("outside"))
    inn = sum(w["len_ft"] for w in wood) - out
    line = sum(w["len_ft"] for w in wood if w.get("lining") and not w.get("outside"))      # board on the room side only
    if not wood:
        return []
    run = run_through(s) if out else 0
    got = [("DRY-WOOD", (2 * inn - line + out) * h, f"board on both sides of {inn - line:,.0f} LF" + (f" and one side of {line:,.0f} LF along the foundation" if line else "") + (f" and one side of {out:,.0f} LF of outside wall" if out else "") + f" x {h:g} ft")]
    if out:
        got += [("WD-SHEATH-WALL", run * h, f"{run:,.0f} LF of outside wall x {h:g} ft"), ("INS-BATT", out * h, f"{out:,.0f} LF of outside wall x {h:g} ft")]
        if s.get("cladding"):
            got += [(c, run * h, f"{run:,.0f} LF of outside wall x {h:g} ft") for c in ("WRB", s["cladding"])]
    return got


def door(entry, house=False):
    """The door that fits a row of a wood-framed building's door schedule. house: a glass door is a patio door there, not a storefront entrance."""
    t = f"{entry.get('desc', '')} {entry.get('material', '')}"
    if re.search(r"\b(?:GARAGE|OVERHEAD|SECTIONAL)\s+DOOR", t, re.I):
        return "DOOR-GARAGE"
    if re.search(r"SLIDING\s+GLASS|PATIO|SLIDING\s+DOOR", t, re.I):
        return "DOOR-PATIO"
    if house and re.search(r"ALUMINUM|GLASS\s+DOOR", t, re.I) and not re.search(r"STORM|SCREEN|INSULATED", t, re.I):
        return "DOOR-PATIO"
    if re.search(r"ALUMINUM|ENTRANCE", t, re.I) and not house:
        return "DOOR-ALUM"
    if re.search(r"ENTRY|ENTRANCE|EXTERIOR|INSULATED|OUTSIDE", t, re.I):
        return "DOOR-RES-EXT"
    if re.search(r"\bHM\b|HOLLOW\s+METAL", t, re.I):
        return "DOOR-HM"
    return "DOOR-RES"
