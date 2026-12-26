"""What the types of an opened building are most likely priced as, where the type's name alone does not say it.

A concrete floor type can lie on the ground in one place and span over a story in another, so its objects are put in two groups. Pile
caps, piles and stair landings often arrive as slabs. German type and material names are read as well as English ones."""
import hashlib
import re

STORY = 6.5             # ft of open height under a slab that make it a floor above another
CONCRETE = r"slab|concrete|beton|\bstb\b|generic"
NOT_A_FLOOR = r"\bpile|\bpad:|landing|fundament(?!platte)|footing|umgebung|gel(?:ä|ae)nde|topo|asphalt|rasen|\bsite\b|lawn|paving"
OTHER = r"\bdeck|hollow|plank|precast|timber|wood|joist|grade|foundation|fundament"         # says itself what it is
STANDS = r"\bbestand\b|\bexisting\b"


def key(e, up=False):
    """The key of an object's group in the price list. up: the object is a slab above the ground (upper)."""
    return hashlib.md5(f"{e['kind']}|{e['type']}{'|up' if up else ''}".encode()).hexdigest()[:10]


def pick(picks, e, up=False):
    """(whether the person picked a price for this object's group, the pick). A pick made before slabs were told apart by where they
    lie holds for both groups until one of them gets its own."""
    for k in (key(e, up), key(e)):
        if k in (picks or {}):
            return True, picks[k]
    return False, None


def _hay(e):
    return f"{e['type']} {e.get('mat') or ''}".lower()


def upper(ref):
    """The positions of the concrete slabs of an opened model that lie over a story below, not on the ground."""
    slabs, below = [], {}
    for n, e in enumerate(ref["els"]):
        if not e.get("box") or e["kind"] not in ("Floor or slab", "Room"):
            continue
        hay, (lo, hi) = _hay(e), e["box"]
        if e["kind"] == "Floor or slab" and re.search(NOT_A_FLOOR, hay):
            continue
        below.setdefault(e.get("level"), []).append((lo, hi, lo[2] if e["kind"] == "Room" else hi[2]))
        if e["kind"] == "Floor or slab" and re.search(CONCRETE, hay) and not re.search(OTHER, hay):
            slabs.append((n, lo, hi))
    out = set()
    for n, lo, hi in slabs:
        size = max((hi[0] - lo[0]) * (hi[1] - lo[1]), 1e-6)
        for rows in below.values():
            over = sum(max(0, min(hi[0], b[0]) - max(lo[0], a[0])) * max(0, min(hi[1], b[1]) - max(lo[1], a[1])) for a, b, top in rows if top < lo[2] - STORY)
            if over > .5 * size:
                out.add(n)
                break
    return out


def _wall(hay, thick):
    if re.search(r"lamell|d(?:ä|ae)mmung|insulation only|beschichtung", hay):
        return False
    if re.search(r"trockenbau|gipsplatte|gipskarton", hay):
        return ["PART-FURR" if thick and thick < 3 else "PART-362-2S", "area", 1]
    if re.search(r"klinker|verblend", hay):
        return ["BRICK-VEN", "area", 1]
    if re.search(r"mauerwerk|kalksandstein|porenbeton", hay):                    # clay or lime block, laid like concrete block of its thickness
        return [next(c for c, t in (("CMU-4", 5), ("CMU-6", 7.2), ("CMU-8", 9.2), ("CMU-10", 11), ("CMU-12", 1e9)) if (thick or 8) < t), "area", 1]
    if re.search(r"metallfassade|metallpanel", hay):
        return ["MTL-PANEL", "area", 1]
    return None


def _floor(hay, up, stair):
    if stair is not None:                       # the landing of a stair: a concrete stair is priced by its volume, the others by their risers
        return ["CONC-PLACE", "volume", 1 / 27] if stair and re.search(r"concrete|beton|cast", hay) else False
    if re.search(r"pile cap|pfahlkopf|footing|fundament(?!platte)", hay):
        return ["CONC-FTG", "volume", 1 / 27]
    if re.search(r"\bpile\b|[_-]pile|pfahl", hay):
        return False
    if re.search(r"umgebung|gel(?:ä|ae)nde|abdichtung|dichtbahn", hay):
        return False
    if re.search(r"gitterrost|\bgrating", hay):
        return ["STL-GRATING", "area", 1]
    if re.search(r"bodenbelag|fu(?:ß|ss)boden|fliesen|teppich", hay):           # a floor finish drawn as a floor of its own
        return next(([c, "area", 1] for rx, c in ((r"fliesen", "FLR-PT"), (r"teppich", "FLR-CPT"), (r"dielen|parkett", "FLR-WOOD"), (r"epoxid", "FLR-EPOXY")) if re.search(rx, hay)), False)
    if up:
        return ["CONC-ELEV", "volume", 1 / 27] if re.search(r"concrete|beton|\bstb\b", hay) else False
    return None


def suggest(kind, hay, q, up=False, stair=None):
    """[price code, measure, factor], False where nothing fits, or None to go on by the type's name (bim._RULES). hay: the names of the
    type and its materials in small letters. q: the group's measures. stair: for a landing, whether its stair is of concrete."""
    if kind in ("Wall", "Floor or slab", "Panel or plate") and re.search(STANDS, hay):
        return False
    if kind == "Wall":
        got = _wall(hay, 12 * q["volume"] / q["area"] if q.get("volume") and q.get("area") else 0)
    elif kind == "Floor or slab":
        got = _floor(hay, up, stair)
    elif kind == "Panel or plate":
        got = ["CURTAIN-WALL", "area", 1] if re.search(r"\bglas\b", hay) else ["MTL-PANEL", "area", 1] if re.search(r"metallpanel|metal panel", hay) else None
    else:
        return None
    return got if not got or q.get(got[1]) else False
