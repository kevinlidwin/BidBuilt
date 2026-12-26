"""Retaining walls: read civil sheets, wall schedules and the geotechnical report, and propose the inputs for the
retaining-wall estimator (wall rows, scope checklist statuses and notes, open questions).

Sources, best first: a retaining wall schedule table, wall callouts and TW/BW spot elevations on plans and profiles,
wall lines measured from the vector geometry, then the local vision model. Every value keeps its basis."""
import json, math, os, re, time
from collections import defaultdict
import store
import wallenv
import wallstrips

TYPES = ("CIP Cantilever", "SRW / Geogrid (MSE)", "Soldier Pile & Lagging", "Modular Block Gravity", "Soil Nail", "Sheet Pile")
SUB_TYPES = ("Soil Nail", "Sheet Pile")    # priced from a starter price per SF (section 101), not from crews
MAX_WALLS = 8
RANK = {"schedule": 1, "profile": 2, "callout": 3, "said": 3.2, "profile_extent": 3.5, "elevations": 4, "geometry": 5, "vision": 6}
FIELDS = ("type", "location", "length", "avg_ht", "max_ht", "cond", "lagging", "rail", "shoring_lf", "clear_w", "trees", "pave_sf")
GEO_DEFAULTS = {"GEO_Reuse": 0.5, "GEO_Slope": 1.0}        # Takeoff!Q9 and Q8 in the estimating workbook (v1.2 to v1.7)
GT_DEFAULTS = {"GT_G1": 120, "GT_Phi1": 30, "GT_G2": 120, "GT_Phi2": 30, "GT_C2": 0}   # Geotechnical Check soil inputs (v1.6 and later)

# Project locations the estimator can price (v1.3 Locations tab): every U.S. metro area once per state, a statewide average per
# state, and the union CBA markets. Each: {"name", "state", "cba" (market code or ""), "frost" (in)}.
try:
    LOCATIONS = json.load(open(os.path.join(store.DATA_DIR, "walls_locations.json"), encoding="utf-8"))
except (OSError, ValueError):
    LOCATIONS = []
# cities inside each CBA market's area (its own wage library applies there)
CBA_CITIES = {
    "NYC": ["new york", "manhattan", "brooklyn", "queens", "bronx", "staten island", "long island city", "flushing", "jamaica", "astoria"],
    "NNJ": ["newark", "jersey city", "paterson", "elizabeth", "clifton", "passaic", "bayonne", "hoboken", "hackensack", "paramus", "garfield", "fair lawn",
            "union city", "kearny", "east orange", "west orange", "montclair", "wayne", "morristown", "parsippany", "edison", "new brunswick", "woodbridge",
            "perth amboy", "linden", "rahway", "secaucus", "fort lee", "englewood", "teaneck", "ridgewood", "mahwah", "bloomfield", "nutley", "belleville",
            "livingston", "summit", "westfield", "plainfield", "somerville", "bridgewater", "piscataway", "sayreville", "freehold", "lyndhurst", "rutherford",
            "lodi", "little falls", "totowa"],
    "BOS": ["boston", "cambridge", "somerville", "quincy", "newton", "brookline", "medford", "malden", "waltham", "chelsea", "everett", "revere", "watertown",
            "dedham", "braintree", "woburn", "lynn", "framingham", "needham", "arlington", "lexington", "burlington"],
    "CHI": ["chicago", "evanston", "cicero", "skokie", "oak park", "schaumburg", "des plaines", "arlington heights", "palatine", "orland park", "tinley park",
            "oak lawn", "berwyn", "mount prospect", "hoffman estates", "northbrook", "elk grove"],
    "SEA": ["seattle", "bellevue", "kent", "renton", "redmond", "kirkland", "auburn", "federal way", "shoreline", "burien", "sammamish", "issaquah", "tukwila",
            "seatac", "bothell", "kenmore", "mercer island", "des moines", "covington", "maple valley"],
}
STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
          "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
          "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
          "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
          "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
          "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
          "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico"}


def pick_location(state, text):
    """Best estimator location for a project: exact name, a city inside a CBA market, a metro whose name holds the city,
    then the statewide average. Returns the location dict or None."""
    t = (text or "").strip()
    for L in LOCATIONS:
        if t and L["name"].lower() == t.lower():
            return L
    st = store.state_in(t) or (state or "").strip().upper()[:2]      # the state written in the location wins over a leftover one
    if st not in STATES:
        m = re.search(r"(?:,|\s)\s*([A-Z]{2})(?:\s+\d{5}(?:-\d{4})?)?\s*$", t)
        st = m.group(1) if m and m.group(1) in STATES else ""
    if not st:
        for code, name in STATES.items():
            if re.search(r"\b" + name + r"\b", t, re.I):
                st = code
                break
    if not st:
        return None
    city = re.sub(r"\d{5}(-\d{4})?", "", t).split(",")[0]
    city = re.sub(r"\b(" + st + "|" + STATES[st] + r")\b", "", city, flags=re.I).strip().lower()
    in_st = [L for L in LOCATIONS if L["state"] == st]
    if len(city) >= 3:
        for L in in_st:
            if L["cba"] and city in CBA_CITIES.get(L["cba"], []):
                return L
        for L in in_st:
            if not L["cba"] and "statewide" not in L["name"].lower() and city in L["name"].lower():
                return L
    return next((L for L in in_st if "statewide" in L["name"].lower()), None)

HINT = re.compile(r"RETAINING\s+WALL|\bRW[-\s]?\d|SEGMENTAL\s+(?:RETAINING\s+)?WALL|\bMSE\s+WALL|SOLDIER\s+PILE|LAGGING|"
                  r"TOP\s+OF\s+WALL|BOTTOM\s+OF\s+WALL|\bT\.?W\.?\s*(?:=|EL\.?)?\s*\d{2,4}\.\d", re.I)
GEO_HINT = re.compile(r"geotechnical|subsurface|borings?\b|groundwater|bearing\s+(?:pressure|capacity)|auger\s+refusal|"
                      r"standard\s+penetration|soil\s+profile", re.I)
ID_RX = re.compile(r"\b(?:RW|R\.W\.)\s?[-#]?\s?(\d{1,3}[A-Z]?)\b|\bRETAINING\s+WALL\s+(?:NO\.?\s*|#\s*)?(\d{1,3}[A-Z]?|[A-H])\b(?![-'])", re.I)
BY_OTHERS = re.compile(r"BY\s+OTHERS|BY\s+(?:THE\s+)?OWNER|\bN\.?I\.?C\.?\b|NOT\s+IN\s+(?:THIS\s+)?CONTRACT|FURNISHED\s+BY\s+(?:THE\s+)?OWNER", re.I)
STA_RX = re.compile(r"(\d{1,4})\s*\+\s*(\d{2}(?:\.\d+)?)")
NUM = r"(\d{1,4}(?:,\d{3})*(?:\.\d+)?)"
STA_ONLY = re.compile(r"^\s*(?:STA\.?\s*)?(\d{1,4})\s*\+\s*(\d{2}(?:\.\d+)?)\s*$", re.I)
TW_ANY = re.compile(r"\b(?:T\.?W\.?|TOW|TOP\s+OF\s+WALL)\s*(?:=|:|EL\.?|ELEV\.?)?\s*" + NUM + r"(?![\d.])", re.I)
BW_ANY = re.compile(r"\b(?:B\.?W\.?|BOW|BOTTOM\s+OF\s+WALL|FG|F\.G\.)\s*(?:=|:|EL\.?|ELEV\.?)?\s*" + NUM + r"(?![\d.])", re.I)
TREES_RX = re.compile(r"REMOVE\s+(\d{1,3})\s+(?:EXISTING\s+)?TREES", re.I)
PAVE_RX = re.compile(r"REMOVE\s+(?:AND\s+REPLACE\s+)?([\d,]+)\s*(?:SF|S\.F\.|SQ\.?\s*FT\.?)\s+OF\s+(?:\w+\s+)?(?:PAVEMENT|ASPHALT|CONCRETE\s+WALK|SIDEWALK|WALK)", re.I)
CLEAR_RX = re.compile(r"CLEAR(?:ING)?(?:\s+AND\s+GRUB(?:BING)?)?\s+(?:WIDTH|LIMITS?)[^.]{0,40}?(\d{1,3})\s*(?:FT|FEET|')", re.I)
NEG_BEFORE = re.compile(r"\b(?:NO|NOT|NON|WITHOUT)\s+(?:[\w-]+\s+){0,2}$", re.I)
NEG_AFTER = re.compile(r"^[^.;]{0,40}?\bNOT\s+(?:BE\s+)?(?:REQUIRED|PERMITTED|ALLOWED|ANTICIPATED|INCLUDED|NEEDED|USED|ENCOUNTERED|OBSERVED|PART\s+OF)", re.I)


def negated(text, m):
    """True when a matched phrase is written as not required: 'NO TIEBACKS', 'TIEBACKS ARE NOT REQUIRED'."""
    return bool(NEG_BEFORE.search(text[max(0, m.start() - 30):m.start()]) or NEG_AFTER.search(text[m.end():m.end() + 80]))


def sta_txt(ft):
    return f"{int(ft // 100)}+{ft % 100:05.2f}"


def rules():
    return store.load_data("walls_rules.json")


def scope_items():
    return {i["no"]: i for i in store.load_data("walls_scope.json")["items"]}


# ---------------------------------------------------------------- parsing helpers
def norm_id(m):
    x = (m.group(1) or m.group(2) or "").upper()
    return f"RW-{x}" if x else None


def find_ids(text, quoted=False):
    """Walls named in a text: RW-1, RETAINING WALL A, WALL NO. B-2, and WALL 'C' when quoted is set."""
    named = wallenv.ids(text, quoted)
    longer = {i.rsplit("-", 1)[0] for i in named if i.count("-") > 1}         # WALL NO. B-2 is not also wall B
    return list(dict.fromkeys(named + [i for i in (norm_id(m) for m in ID_RX.finditer(text)) if i and i not in longer]))


def height_range(s):
    """A height written as a range or in inches: '30-32"' -> (2.58, 2.67) as (average, most) in feet; None when it is neither."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:['’]|FT\.?)?\s*(?:-|–|TO)\s*(\d+(?:\.\d+)?)\s*(\"|”|IN\.?|['’]|FT\.?)\s*", s or "", re.I)
    one = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:\"|”|IN\.?)\s*", s or "", re.I)
    if one:
        return round(float(one.group(1)) / 12, 2), round(float(one.group(1)) / 12, 2)
    if not m or float(m.group(2)) < float(m.group(1)):
        return None
    k = 12 if m.group(3)[0] in "\"”iI" else 1
    if k == 12 and re.search(r"\d\s*['’]\s*-", s):                             # 2'-6" is one height, not a range
        return None
    a, b = float(m.group(1)) / k, float(m.group(2)) / k
    return round((a + b) / 2, 2), round(b, 2)


def other_system(text):
    """A soil nail or sheet pile wall named in the lettering of a sheet (not an existing or temporary one). They were systems without
    a price until section 101; now they are wall types with a starter price per SF."""
    if re.search(r"(?<!EXISTING )(?<!TEMPORARY )(?:STEEL\s+)?SHEET\s*PILE\s+(?:RETAINING\s+)?WALL", text or "", re.I):
        return "Sheet Pile"
    if re.search(r"(?<!TEMPORARY )SOIL\s*NAIL(?:ED)?\s+(?:RETAINING\s+)?WALL", text or "", re.I) and not crew_type(text):
        return "Soil Nail"
    return None


def feet(s):
    """'12.5' -> 12.5, 12'-6" -> 12.5, 12' -> 12, '420 LF' -> 420."""
    if s is None:
        return None
    s = str(s).replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*'\s*-?\s*(\d+(?:\.\d+)?)\s*\"", s)
    if m:
        return float(m.group(1)) + float(m.group(2)) / 12
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None


def station(s):
    m = STA_RX.search(s or "")
    return int(m.group(1)) * 100 + float(m.group(2)) if m else None


def map_type(text):
    return other_system(text) or crew_type(text)


def crew_type(text):
    """The systems the estimate builds with its own crews."""
    t = (text or "").upper()
    if re.search(r"SOLDIER|LAGGING|\bH-?PILE|\bHP\s?\d", t):
        return "Soldier Pile & Lagging"
    if re.search(r"GEOGRID|\bMSE\b|MECHANICALLY\s+STABILIZED|SEGMENTAL|\bSRW\b|KEYSTONE|ALLAN\s+BLOCK|VERSA-?LOK|ANCHOR\s+DIAMOND", t):
        return "SRW / Geogrid (MSE)"
    if re.search(r"GRAVITY|LARGE\s+(PRECAST\s+)?BLOCK|PRECAST\s+(MODULAR\s+)?BLOCK|MODULAR\s+BLOCK|REDI-?ROCK|ROCKWOOD|STONE\s*STRONG|ULTRA-?BLOCK|LOCK\s*\+?\s*LOAD", t):
        return "Modular Block Gravity"
    if re.search(r"CAST[- ]IN[- ]PLACE|\bCIP\b|C\.I\.P\.|CANTILEVER|REINFORCED\s+CONCRETE|CONCRETE\s+(RETAINING\s+)?WALL", t):
        return "CIP Cantilever"
    return None


def wall_option(text, named):
    """One of the systems a contractor may choose from, on its own sheet ("RETAINING WALL NO. 1 / SOIL NAIL WALL / OPTION #2"): [wall, number, system]."""
    n = re.findall(r"(?im)^\s*OPTION\s*(?:#|NO\.?)?\s*([1-9A-D])\s*$", text)
    if len(set(n)) != 1 or len(named) > 1:
        return None
    anchored = re.search(r"(?im)^\s*ANCHORED\s+(?:RETAINING\s+)?WALL\s*$", text)
    kind = "anchored soldier pile wall" if anchored and map_type(text) == "Soldier Pile & Lagging" else "anchored wall" if anchored else "soil nail wall" if re.search(r"SOIL\s*NAIL\s+(?:RETAINING\s+)?WALL", text, re.I) else (other_system(text) or map_type(text) or "").lower() + " wall"
    return [named[0] if named else "RW-1", n[0], kind] if kind != " wall" else None


def lagging(text):
    t = (text or "").upper()
    if "LAGGING" not in t:
        return None
    if re.search(r"TIMBER|WOOD", t):
        return "Timber + precast face" if re.search(r"PRECAST\s+(?:CONC(?:RETE|\.)\s+)?(?:FACE|FACING|FASCIA)|(?:FACE|FACING|FASCIA)\s+PANELS?", t) else "Timber"
    if re.search(r"PRECAST|CONCRETE\s+(?:PANEL\s+)?LAGGING", t):
        return "Precast"
    return None


def cond(text):
    t = (text or "").upper()
    cut, fill = re.search(r"\bCUT\b", t), re.search(r"\bFILL\b(?!\s+(?:BEHIND|MATERIAL))", t)
    if cut and not fill:
        return "Cut"
    if fill and not cut:
        return "Fill"
    return None


def rail(text):
    return "Yes" if re.search(r"RAIL\s*ROAD|RAILWAY|\bRAIL\s+(?:ROW|LINE|ZONE|CORRIDOR)|ZONE\s+OF\s+INFLUENCE|\bR\.?R\.?\s+ROW", text or "", re.I) else None


def callout_values(text):
    """Values written in a wall callout or a schedule remark."""
    t = text.upper().replace("’", "'").replace("”", '"')
    out = {}
    ty = map_type(t)
    if ty:
        out["type"] = (ty, re.sub(r"\s+", " ", t)[:80])
    m = re.search(r"STA\.?\s*(\d{1,4}\s*\+\s*\d{2}(?:\.\d+)?)\s*(?:TO|-|–|THRU)\s*(?:STA\.?\s*)?(\d{1,4}\s*\+\s*\d{2}(?:\.\d+)?)", t)
    if m:
        a, b = station(m.group(1)), station(m.group(2))
        if a is not None and b is not None and abs(b - a) > 1:
            out["length"] = (round(abs(b - a), 1), f"STA {m.group(1)} to {m.group(2)}")
    if "length" not in out:
        m = re.search(r"\bL(?:ENGTH)?\s*=\s*" + NUM + r"\s*(?:'|FT|LF|L\.F\.)?", t) or re.search(NUM + r"\s*(?:LF|L\.F\.|LIN\.?\s*FT|LINEAR\s+FEET)\b", t)
        if m:
            out["length"] = (feet(m.group(1)), m.group(0).strip())
    m = re.search(r"MAX(?:IMUM)?\.?\s*(?:EXPOSED\s+)?(?:WALL\s+)?(?:HT|HEIGHT|H)\.?\s*(?:=|:)?\s*(\d+(?:\.\d+)?\s*'?\s*(?:-\s*\d+(?:\.\d+)?\")?)", t)
    if m:
        out["max_ht"] = (feet(m.group(1)), m.group(0).strip())
    m = re.search(r"(?:AVG|AVERAGE)\.?\s*(?:EXPOSED\s+)?(?:WALL\s+)?(?:HT|HEIGHT|H)\.?\s*(?:=|:)?\s*(\d+(?:\.\d+)?\s*'?\s*(?:-\s*\d+(?:\.\d+)?\")?)", t)
    if m:
        out["avg_ht"] = (feet(m.group(1)), m.group(0).strip())
    c = cond(t)
    if c:
        out["cond"] = (c, "CUT" if c == "Cut" else "FILL")
    lg = lagging(t)
    if lg:
        out["lagging"] = (lg, f"{lg.upper()} LAGGING")
    if rail(t):
        out["rail"] = ("Yes", "railroad zone")
    return out


# ---------------------------------------------------------------- wall profiles
def _word_lines(page):
    """Text lines with each word's box, so a match inside a line can be located on the sheet."""
    by = defaultdict(list)
    for w in page.get_text("words"):
        by[(w[5], w[6])].append(w)
    out = []
    for (b, _), ws in by.items():
        ws.sort(key=lambda w: (w[0], w[7]))
        text, spans = "", []
        for w in ws:
            if text:
                text += " "
            spans.append((len(text), len(text) + len(w[4]), w[:4]))
            text += w[4]
        out.append({"block": b, "text": text, "spans": spans,
                    "bbox": (min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws))})
    return out


def _wbox(line, a, b):
    bx = [s[2] for s in line["spans"] if s[0] < b and s[1] > a] or [line["bbox"]]
    return (min(x[0] for x in bx), min(x[1] for x in bx), max(x[2] for x in bx), max(x[3] for x in bx))


def read_profiles(page):
    """Wall profiles and elevations: station labels along an axis, TW over BW labels above it, and an 'RW-n PROFILE'
    title. Returns ({wall: {station: (sta, tw, bw, h)}}, boxes of the TW/BW labels used)."""
    stations, tws, bws, titles, anyids = [], [], [], [], []
    for L in _word_lines(page):
        m = STA_ONLY.match(L["text"])
        if m:
            b = L["bbox"]
            stations.append(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, int(m.group(1)) * 100 + float(m.group(2))))
            continue
        for rx, bag in ((TW_ANY, tws), (BW_ANY, bws)):
            for m in rx.finditer(L["text"]):
                b = _wbox(L, m.start(), m.end())
                bag.append(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, feet(m.group(1)), L["block"], b))
        ids = find_ids(L["text"])
        if ids:
            anyids.append((ids[0], L["bbox"]))
            if re.search(r"PROFILE|ELEVATION", L["text"], re.I):
                titles.append((ids[0], L["bbox"]))
    if len(stations) < 2 or not tws:
        return {}, []
    axes = []

    def own_title(ax):
        """The profile title over the start of an axis (left-aligned titles), if there is one."""
        x, y = ax["pts"][0][0], ax["y"]
        c = [t for t in titles if t[1][3] <= y and y - t[1][3] < 800 and x - 260 <= t[1][0] <= x + 20]
        return min(c, key=lambda t: y - t[1][3]) if c else None

    def other_profile_between(ax, x_from, x_to):
        """Another wall's profile title starts between two station labels: profiles drawn side by side, often with
        stationing that runs on from one wall to the next, so the second label belongs to the next profile."""
        own = own_title(ax)
        if not own:
            return False
        y, band = ax["y"], ax["y"] - own[1][3] + 200
        return any(x_from < t[1][0] <= x_to and t[1][3] <= y and y - t[1][3] < band and t[0] != own[0] for t in titles)

    def fits(ax, s):
        last = ax["pts"][-1]
        dx, ds = s[0] - last[0], s[2] - last[2]
        if abs(ax["y"] - s[1]) >= 18 or dx <= 0 or ds <= 0 or dx > 400:
            return False
        if other_profile_between(ax, last[0], s[0]):
            return False
        if len(ax["pts"]) < 2:
            return True
        scale = (last[2] - ax["pts"][0][2]) / (last[0] - ax["pts"][0][0])     # feet of station per point of paper
        return 0.65 * scale <= ds / dx <= 1.5 * scale
    for st in sorted(stations, key=lambda s: s[0]):
        fit = [a for a in axes if fits(a, st)]
        ax = max(fit, key=lambda a: a["pts"][-1][0]) if fit else None   # the nearest axis to the left keeps side-by-side profiles apart
        if ax:
            ax["pts"].append(st)
            ax["y"] = sum(p[1] for p in ax["pts"]) / len(ax["pts"])
        else:
            axes.append({"y": st[1], "pts": [st]})
    axes = [a for a in axes if len(a["pts"]) >= 2]
    for a in axes:
        xs = [p[0] for p in a["pts"]]
        a["x0"], a["x1"] = min(xs), max(xs)
        n, sx, sy = len(xs), sum(xs), sum(p[2] for p in a["pts"])
        den = n * sum(x * x for x in xs) - sx * sx
        a["b"] = (n * sum(p[0] * p[2] for p in a["pts"]) - sx * sy) / den if den else 0
        a["a"] = (sy - a["b"] * sx) / n
        cands = [t for t in titles if t[1][3] <= a["y"] and a["x0"] - 260 <= t[1][0] <= a["x1"]] or \
                [t for t in anyids if t[1][3] <= a["y"] and a["x0"] - 260 <= t[1][0] <= a["x1"]]
        a["wall"] = min(cands, key=lambda t: a["y"] - t[1][3])[0] if cands else None
    out, used, taken = defaultdict(dict), [], set()
    for tx, ty, tw, blk, tb in tws:
        bw = [b for b in bws if id(b) not in taken and (abs(b[0] - tx) < 30 and 0 <= b[1] - ty < 32 or b[3] == blk and abs(b[1] - ty) < 4)]
        if not bw:
            continue
        b = min(bw, key=lambda b: abs(b[0] - tx) + abs(b[1] - ty))
        below = [a for a in axes if a["y"] > ty and a["x0"] - 45 <= tx <= a["x1"] + 45 and a["y"] - ty < 800]
        if not below:
            continue
        dmin = min(a["y"] - ty for a in below)
        a = min((a for a in below if a["y"] - ty < dmin + 30),                # side by side at one height: the axis the label sits over
                key=lambda a: (max(a["x0"] - tx, tx - a["x1"], 0), a["y"] - ty))
        if not a["wall"]:
            continue
        taken.add(id(b))
        s_ = a["a"] + a["b"] * tx
        near = min(a["pts"], key=lambda p: abs(p[0] - tx))
        if abs(near[0] - tx) < 14:
            s_ = near[2]
        h = round(tw - b[2], 2)
        if 0 < h < 60:
            out[a["wall"]][round(s_, 1)] = (round(s_, 1), tw, b[2], h)
            used += [tb, b[4]]
    return dict(out), used


# ---------------------------------------------------------------- drawing sheets
def _lines(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"]).strip()
            if t:
                out.append({"t": t, "bbox": l["bbox"]})
    return _paragraphs(out)


def _paragraphs(lines):
    """Number each line with the paragraph it belongs to: same left edge (within 12 pt), stacked with less than
    a line of gap. Text blocks from the PDF are not used because labels that sit close together get merged."""
    pid = -1
    order = sorted(lines, key=lambda l: (l["bbox"][1], l["bbox"][0]))
    open_ = []                       # paragraphs still collecting: [x0, bottom, height, id]
    for l in order:
        x0, y0, x1, y1 = l["bbox"]
        h = y1 - y0
        hit = next((p for p in open_ if abs(p[0] - x0) < 12 and -1 <= y0 - p[1] < 0.9 * max(h, p[2])), None)
        if hit:
            hit[1], l["block"] = y1, hit[3]
        else:
            pid += 1
            open_.append([x0, y1, h, pid])
            l["block"] = pid
    return order


def _thick_groups(page):
    """Wall lines drawn heavier than the rest of the sheet, joined into connected polylines."""
    paths = [p for p in page.get_drawings() if p.get("color") is not None]
    wl = []
    for p in paths:
        L = 0.0
        for it in p["items"]:
            if it[0] == "l":
                L += math.hypot(it[2].x - it[1].x, it[2].y - it[1].y)
            elif it[0] == "re":
                L += 2 * (it[1].width + it[1].height)
        wl.append((p.get("width") or 0, L))
    total = sum(L for _, L in wl)
    if not total:
        return []
    acc, med = 0.0, 0.0
    for w, L in sorted(wl):
        acc += L
        if acc >= total / 2:
            med = w
            break
    thr = max(1.5, 2.2 * med)
    segs, seen = [], set()
    for p in paths:
        if (p.get("width") or 0) < thr:
            continue
        for it in p["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                key = tuple(sorted([(round(a.x, 1), round(a.y, 1)), (round(b.x, 1), round(b.y, 1))]))
                if math.hypot(b.x - a.x, b.y - a.y) >= 3 and key not in seen:     # a closed path retraces its lines
                    seen.add(key)
                    segs.append((a.x, a.y, b.x, b.y))
    groups = []
    for s in segs:
        hit = [g for g in groups if any(min(math.hypot(s[i] - t[j], s[i + 1] - t[j + 1]) for i in (0, 2) for j in (0, 2)) < 2.5 for t in g)]
        merged = [s]
        for g in hit:
            merged += g
            groups.remove(g)
        groups.append(merged)
    return [g for g in groups if sum(math.hypot(x1 - x0, y1 - y0) for x0, y0, x1, y1 in g) >= 40]


def _runs(page, labels, ppf):
    """Drawn lines, curves too, that pass near a wall's name and are at least 10 ft long: [{id, length, segs}]. Which of them is
    the wall is settled later, by the length its schedule or profile gives."""
    where = {}
    for wid, bb in labels:
        if bb[2] - bb[0] < 160 or bb[3] - bb[1] < 160:
            where.setdefault(wid, []).append(_center(bb))
    paths = [p for p in page.get_drawings() if p.get("color") is not None and p["items"]]
    if not where or not paths or len(paths) > 60000:
        return []
    by = defaultdict(list)
    for p in paths:
        w = round(p.get("width") or 0, 2)
        for it in p["items"]:
            if it[0] == "l":
                by[(w, p.get("dashes"))].append((it[1].x, it[1].y, it[2].x, it[2].y))
            elif it[0] == "c":
                a, b, c, d = it[1:5]
                q = [((1 - t) ** 3 * a.x + 3 * (1 - t) ** 2 * t * b.x + 3 * (1 - t) * t * t * c.x + t ** 3 * d.x,
                      (1 - t) ** 3 * a.y + 3 * (1 - t) ** 2 * t * b.y + 3 * (1 - t) * t * t * c.y + t ** 3 * d.y) for t in (0, 0.25, 0.5, 0.75, 1)]
                by[(w, p.get("dashes"))] += [(*u, *v) for u, v in zip(q, q[1:])]
    size = {k: sum(math.hypot(x1 - x0, y1 - y0) for x0, y0, x1, y1 in v) for k, v in by.items()}
    acc, half, med = 0.0, sum(size.values()) / 2, 0
    for k in sorted(size, key=lambda k: k[0]):
        acc += size[k]
        if acc >= half:
            med = k[0]
            break
    out, first = [], {}
    for (w, _), segs in by.items():
        if w <= med or len(segs) > 40000:                      # walls are drawn heavier than most of the sheet
            continue
        up = list(range(len(segs)))
        def root(i):
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i
        cell = {}
        for i, s in enumerate(segs):
            for x, y in ((s[0], s[1]), (s[2], s[3])):
                cx, cy = int(x // 1.5), int(y // 1.5)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for j, jx, jy in cell.get((cx + dx, cy + dy), ()):
                            if math.hypot(x - jx, y - jy) < 1.5:
                                up[root(i)] = root(j)
                                break
                cell.setdefault((cx, cy), []).append((i, x, y))
        parts = defaultdict(list)
        for i, s in enumerate(segs):
            parts[root(i)].append(s)
        for g in parts.values():
            L = sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in g) / ppf
            if L < 10 or len(g) > 1500:
                continue
            far = {wid: min(_dist(c, s) for c in cs for s in g) for wid, cs in where.items()}
            for wid, d in far.items():
                first[wid] = min(first.get(wid, 1e9), d)
            wid = min(far, key=far.get)
            d = far[wid]
            if d < 100:
                out.append({"id": wid, "length": round(L, 1), "away": round(d), "segs": [[round(v, 1) for v in s] for s in g]})
    return [x for x in out if x["away"] <= first[x["id"]] + 4]       # a line further off than another one is not what the name is on


def wall_lines(rw, wid, length, lengths=None):
    """The drawn line of a wall on one sheet: the thin shape or the run whose length is the wall's own, else the line its label
    points at, unless that one plainly has another length. lengths: every wall's length, so that no shape is given to two walls."""
    if not rw:
        return []
    ends = [x for x in rw.get("between") or [] if x["id"] == wid]
    if ends:                                                        # from its BEGIN label to its END label
        return max(ends, key=lambda x: x["size"])["segs"]
    strip = wallstrips.assign(rw, {**(lengths or {}), wid: length}).get(wid)
    if strip:
        return strip["segs"]
    fit = [x for x in rw.get("near") or [] if x["id"] == wid and length and abs(x["length"] / length - 1) < 0.015]
    if fit:
        return min(fit, key=lambda x: x["away"])["segs"]
    got = [g for x in rw.get("geometry") or [] if x["id"] == wid for g in x.get("segs") or []]
    size = sum(x["length"] for x in rw.get("geometry") or [] if x["id"] == wid)
    return got if got and (not length or 0.5 * length <= size <= 1.15 * length) else []


def _dist(pt, seg):
    x, y = pt
    x0, y0, x1, y1 = seg
    dx, dy = x1 - x0, y1 - y0
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / L))
    return math.hypot(x - (x0 + t * dx), y - (y0 + t * dy))


def _center(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


TW_RX = re.compile(r"^\s*(?:T\.?W\.?|TOW|TOP\s+OF\s+WALL)\s*(?:=|:|EL\.?|ELEV\.?)?\s*" + NUM + r"\s*$", re.I)
BW_RX = re.compile(r"^\s*(?:B\.?W\.?|BOW|BOTTOM\s+OF\s+WALL|FG|F\.G\.)\s*(?:=|:|EL\.?|ELEV\.?)?\s*" + NUM + r"\s*$", re.I)


PAVE_WORD = re.compile(r"\b(?:PAVERS?|PICP)\b", re.I)
PAVE_ID = re.compile(r"^\s*((?:P|PV|PAV|UP)-?\s?\d{1,2}[A-Z]?)\s*$")
_FT = r"(\d{1,4}(?:\.\d+)?)\s*(?:FT|FEET|')"


def read_pavers(text):
    """Paver areas from a paver schedule: a mark on its own line, then that row's words. The size comes from the row
    ("18 @ 16 FT X 14 FT", "3,240 SF") or, for a rectangle, from the four sides dimensioned next to its mark on the plan."""
    m = re.search(r"^\s*PAVERS?\s+(?:SCHEDULE|TYPES?|LEGEND)\s*$", text, re.I | re.M)
    if not m:
        return []
    before, rows, cur = text[:m.start()].split("\n"), [], None
    for ln in text[m.end():].split("\n"):
        ln = ln.strip()
        if re.match(r"(?:GENERAL\s+)?NOTES?\b|SHEET\b|\d{1,2}[.)]\s", ln, re.I):
            break
        h = PAVE_ID.match(ln)
        if h:
            cur = {"id": h.group(1).replace(" ", ""), "words": []}
            rows.append(cur)
        elif cur is not None and ln:
            cur["words"].append(ln)
    out = []
    for r in rows:
        if not r["words"] or any(x["id"] == r["id"] for x in out):
            continue
        t = " | ".join(r["words"])
        q = {"id": r["id"], "desc": r["words"][0].title()[:60], "area": None, "from": ""}
        q["system"] = ("Permeable pavers (PICP)" if re.search(r"PERMEABLE|PICP", t, re.I) else "Clay brick pavers" if re.search(r"CLAY|BRICK", t, re.I)
                       else "Concrete pavers 80 mm" if re.search(r"\b80\s*MM|3-1/8", t, re.I) else "Concrete pavers 60 mm")
        said = next((w for w in r["words"][1:] if re.fullmatch(r"PEDESTRIAN|(?:RESIDENTIAL\s+)?DRIVEWAY|VEHICULAR.{0,16}", w, re.I)), t)      # its traffic column, else all it says
        q["use"] = ("Vehicular / commercial" if re.search(r"VEHICULAR|COMMERCIAL|TRUCK|FIRE\s+LANE", said, re.I) else
                    "Residential driveway" if re.search(r"DRIVEWAY|PARKING|PASSENGER", said, re.I) else "Pedestrian")
        q["pattern"] = ("Herringbone 45" if re.search(r"HERRINGBONE\s*(?:PATTERN\s*)?(?:AT\s*)?45", t, re.I) else "Herringbone 90" if re.search(r"HERRINGBONE", t, re.I)
                        else "Circles & fans" if re.search(r"CIRCLE|\bFANS?\b", t, re.I) else "Random / multi-size" if re.search(r"RANDOM|ASHLAR|MULTI", t, re.I) else "Running bond / stack")
        yn = [w.upper() for w in r["words"] if re.fullmatch(r"YES|NO", w, re.I)]
        q["geotextile"] = yn[0].title() if yn else None          # its own column, or nothing said
        q["seal"] = "Yes" if re.search(r"\bSEAL(?:ER|ED|ANT)?\b", t, re.I) else "No"
        sf = re.search(r"([\d,]+(?:\.\d+)?)\s*(?:SF|S\.F\.|SQ\.?\s*FT)", t, re.I)
        by = re.search(r"(?:(\d{1,3})\s*(?:@|X|EA\.?|EACH)\s*)?" + _FT + r"\s*X\s*" + _FT, t, re.I)
        if sf:
            q["area"], q["from"] = float(sf.group(1).replace(",", "")), f"{sf.group(0).strip()} in the schedule"
        elif by:
            q["area"], q["from"] = int(by.group(1) or 1) * float(by.group(2)) * float(by.group(3)), f"{by.group(0).strip()} in the schedule"
        else:
            i = next((i for i, w in enumerate(before) if w.strip() == r["id"]), None)
            d = []
            while i and re.fullmatch(r"\d{1,4}\s*'(?:\s*-?\s*\d{1,2}(?:\s+\d/\d)?\s*\")?", before[i - 1].strip()):
                i -= 1
                d.insert(0, before[i].strip())
            v = [feet(x) for x in d[-4:]]
            if len(v) == 4 and all(v) and v[0] == v[2] and v[1] == v[3]:
                q["area"], q["from"] = v[0] * v[1], f"{d[-2]} by {d[-1]}, dimensioned on the plan"
        if q["area"]:
            q["area"] = round(q["area"], 1)
        out.append(q)
    return out[:8]


def read_drawing(page, label, ppf=None, geo=False):
    """Wall evidence on one drawing sheet, or None when the sheet shows no retaining walls. geo: the project is walls or site work,
    so WALL 'C' alone names a retaining wall."""
    text = page.get_text()
    hits = len(HINT.findall(text)) or len(wallenv.ids(text, geo))
    pavers = read_pavers(text)
    if hits < 1 and not pavers:
        return None
    lines = _lines(page)
    rw = {"hits": hits, "label": label, "table": [], "callouts": [], "elevations": [], "geometry": [], "notes": [], "vision": None,
          "profiles": [], "stations": [], "said": [], "stated": {}, "pavers": pavers, "paver_words": len(PAVE_WORD.findall(text))}
    # 1. retaining wall schedule tables
    try:
        import geometry
        heads = re.search(r"(?im)^\s*(?:WALL(?:\s*(?:NO\.?|ID|MARK|TAG|NAME|#))?|RETAINING\s+WALL\s*(?:NO\.?|ID|MARK|TAG|NAME|#)|MARK|TAG)\s*$|\bSCHEDULE\b", text)      # the search takes many seconds
        by_station = wallenv.open_stations(page)
        tabs = geometry._find_tables(page, lambda t: re.search(r"WALL|MARK", t, re.I) and re.search(r"LENGTH|HEIGHT|\bHTS?\b|\bL\.?F\b|\bSTA|SYSTEM|\bTYPE", t, re.I)) if heads and not by_station else []
    except Exception:
        tabs, by_station = [], []
    table_boxes = []
    for bb, rows in tabs:
        got = read_wall_table([[(c or "").replace("\n", " ").strip() for c in r] for r in rows])
        if got:
            rw["table"] += got
            table_boxes.append(tuple(bb))
    by_station = by_station or max((wallenv.station_table(rows) for _, rows in tabs), key=len, default=[])
    to_pad = False                                                   # else a table that goes down to the leveling pad, or one pasted in as a picture
    if not by_station:
        by_station = wallenv.open_stations(page, True) or max((wallenv.station_table(rows, True) for _, rows in tabs), key=len, default=[])
        if not by_station and re.search(r"RETAINING\s+WALL", text, re.I) and STA_RX.search(text):
            import docintel
            rows = wallenv.pictured_stations(page, docintel.tessdata())
            by_station = wallenv.station_table(rows)
            to_pad = not by_station
            by_station = by_station or wallenv.station_table(rows, True)
        else:
            to_pad = bool(by_station)
    if not rw["table"]:
        rw["table"] = read_wall_table(wallenv.open_schedule(page))
    inside = lambda b: any(b[0] >= t[0] - 2 and b[1] >= t[1] - 2 and b[2] <= t[2] + 2 and b[3] <= t[3] + 2 for t in table_boxes)
    free = [l for l in lines if not inside(l["bbox"])]
    profiles, used = read_profiles(page)
    rw["profiles"] = [{"id": wid, "points": [list(p) for p in sorted(pts.values())]} for wid, pts in profiles.items()]
    named = find_ids(re.sub(r"\n(?=[A-Z]\s*\n)", "\n|", text), True)      # a letter alone on its line is no wall's name
    envs = wallenv.envelopes(page)
    called = lambda e: e["id"] or (named[0] if len(named) == 1 else None if named else "RW-1")
    shown = [{**e, "id": called(e)} for e in envs if called(e)]
    if by_station and len(envs) <= 1 and len(named) <= 1:         # the table also gives the ground in front of the wall
        envs = [{"id": envs[0]["id"] if envs else None, "points": by_station, "boxes": envs[0]["boxes"] if envs else [], "buried": to_pad, "table": True}]
    for e in envs:
        wid = called(e)
        if wid and wid not in profiles:
            rw["profiles"].append({"id": wid, "points": e["points"], "own": True, "buried": e["buried"], "table": bool(e.get("table"))})
            used += e["boxes"]
            if not named:                                            # the only wall of the sheet, and nothing gives it a name
                v = callout_values(text)
                rw["callouts"].append({"id": wid, **{k: v[k] for k in ("type",) if k in v}})
                if other_system(text) and "type" not in v:
                    rw["said"].append([[wid], other_system(text), "sheet lettering"])
    alone = wallenv.lone(page) if len(named) <= 1 else None
    if alone is not None:                                            # one wall, its ends labeled, no number at the labels
        alone["id"] = named[0] if named else "RW-1"
        v = {k: x for k, x in callout_values(text).items() if k == "type"}
        if v.get("type", ("",))[0] == "Soldier Pile & Lagging" and re.search(r"PRECAST\s+CONC(?:RETE|\.)\s+PANEL", text, re.I):
            v["lagging"] = ("Timber + precast face", "PRECAST CONCRETE PANELS IN FRONT OF TIMBER LAGGING") if re.search(r"TIMBER\s+LAGGING", text, re.I) else ("Precast", "PRECAST CONCRETE PANELS")
        if not any(q["id"] == alone["id"] for q in rw["profiles"]):
            if alone.get("length"):
                v["length"] = (alone["length"], alone["from"])
            if alone.get("height"):
                v["avg_ht"] = v["max_ht"] = (alone["height"], f"EL. {alone['to']}, buried part included")
                rw["to_foot"] = alone["id"]
        if v:
            rw["callouts"].append({"id": alone["id"], **v})
        if other_system(text) and "type" not in v:
            rw["said"].append([[alone["id"]], other_system(text), "sheet lettering"])
    rw["option"] = wall_option(text, named)
    rw["stated"] = wallenv.stated(page)
    for who, words in wallenv.statements(page, True):
        kind = other_system(words) or map_type(words)
        if kind and not re.search(r"\bEXISTING\b", words, re.I):
            rw["said"].append([who, kind, words[:160]])
    on_profile = lambda b: any(not (b[2] < u[0] - 1 or b[0] > u[2] + 1 or b[3] < u[1] - 1 or b[1] > u[3] + 1) for u in used)
    # 2. callouts: text blocks that name a wall
    by_block = defaultdict(list)
    for l in free:
        by_block[l["block"]].append(l)
    labels = []          # (wall id, bbox) for association
    for blk in by_block.values():
        txt = "\n".join(l["t"] for l in blk)
        if re.search(r"^\s*\d{1,2}[.)]\s", txt, re.M) or re.search(r"\bNOTES?\b\s*:", txt, re.I):
            continue                                   # numbered notes are read below
        for l in blk:
            for wid in find_ids(l["t"], True):
                labels.append((wid, l["bbox"]))
        ids = find_ids(txt, True)
        if len(ids) == 1:
            vals = callout_values(txt)
            if vals:
                rw["callouts"].append({"id": ids[0], **{k: v for k, v in vals.items()}})
            st = [station(m.group(0)) for m in STA_RX.finditer(txt)]
            if len(st) == 1 and not re.search(r"TEMPORARY|SHORING|SUPPORT|SHEETING", txt, re.I):
                if re.search(r"\bBEGIN|\bSTART|\bB\.?O\.?W\.?(?=\s|$)", txt, re.I):
                    rw["stations"].append({"id": ids[0], "end": "begin", "sta": st[0]})
                elif re.search(r"\bEND\b|\bE\.?O\.?W\.?(?=\s|$)", txt, re.I):
                    rw["stations"].append({"id": ids[0], "end": "end", "sta": st[0]})
    # 3. TW/BW spot elevations, paired top over bottom
    tws = [l for l in free if TW_RX.match(l["t"]) and not on_profile(l["bbox"])]
    bws = [l for l in free if BW_RX.match(l["t"]) and not on_profile(l["bbox"])]
    pairs = []
    for t in tws:
        tb = t["bbox"]
        best = None
        for b in bws:
            bb = b["bbox"]
            dy, dx = bb[1] - tb[1], abs(bb[0] - tb[0])
            if 0 < dy < 3.5 * (tb[3] - tb[1] + 1) and dx < 40 and (best is None or dy < best[0]):
                best = (dy, b)
        if best:
            h = feet(TW_RX.match(t["t"]).group(1)) - feet(BW_RX.match(best[1]["t"]).group(1))
            if 0.5 <= h <= 45:
                pairs.append({"h": round(h, 2), "c": _center(tb), "text": f"{t['t']} / {best[1]['t']}"})
    # 4. associate labels and spot elevations with wall lines; measure the lines
    groups = _thick_groups(page) if ppf else []
    gid_of_label = {}
    for wid, bb in labels:
        if groups:
            d = [min(_dist(_center(bb), s) for s in g) for g in groups]
            i = min(range(len(groups)), key=d.__getitem__)
            if d[i] < 160:
                gid_of_label.setdefault(i, set()).add(wid)
    wall_of_group = {i: next(iter(ids)) for i, ids in gid_of_label.items() if len(ids) == 1}
    for pr in pairs:
        wid = None
        if wall_of_group:
            d = [(min(_dist(pr["c"], s) for s in groups[i]), i) for i in wall_of_group]
            dd, i = min(d)
            if dd < 120:
                wid = wall_of_group[i]
        if wid is None and labels:
            d = sorted((math.hypot(pr["c"][0] - _center(bb)[0], pr["c"][1] - _center(bb)[1]), w) for w, bb in labels)
            if d[0][0] < 400 and (len(d) == 1 or d[0][0] < 0.75 * d[1][0]):
                wid = d[0][1]
        if wid:
            rw["elevations"].append({"id": wid, "h": pr["h"], "text": pr["text"]})
    for i, wid in wall_of_group.items():
        L = sum(math.hypot(x1 - x0, y1 - y0) for x0, y0, x1, y1 in groups[i]) / ppf
        rw["geometry"].append({"id": wid, "length": round(L, 1), "segs": [[round(v, 1) for v in s] for s in groups[i]]})
    rw["near"] = _runs(page, labels, ppf) if ppf else []
    rw["strips"] = wallstrips.strips(page, labels, ppf)
    rw["faces"] = wallstrips.faces(page, shown)
    rw["between"] = wallstrips.between(page, find_ids, rw["faces"], alone and alone["id"])
    # 5. numbered notes: scope rules and wall-specific facts
    notes = []
    for blk in sorted(by_block.values(), key=lambda b: b[0]["bbox"][1]):
        cur = None
        for l in blk:
            if re.match(r"^\s*\d{1,2}[.)]\s", l["t"]):
                if cur:
                    notes.append(cur)
                cur = l["t"].strip()
            elif cur is not None:
                cur += " " + l["t"].strip()
        if cur:
            notes.append(cur)
    rw["notes"] = [re.sub(r"\s+", " ", n)[:300] for n in notes]
    return rw


def read_wall_table(rows):
    """A ruled retaining wall schedule: one dict per wall."""
    if len(rows) < 2:
        return []
    hi = next((i for i, r in enumerate(rows[:3]) if any(re.fullmatch(r"(?:retaining\s+)?wall(?:\s*(?:no\.?|id|mark|tag|name|#))?|mark|tag", c, re.I) for c in r)
               and any(re.search(r"length|height|\bht\b|sta|type", c, re.I) for c in r)), None)
    if hi is None:
        return []
    head = rows[hi]
    COLS = [("id", r"^(?:retaining\s+)?wall(?:\s*(?:no\.?|id|mark|tag|name|#))?$|^mark$|^tag$"), ("type", r"type|system"),
            ("location", r"locat|descr"), ("begin", r"begin|start|from"), ("end", r"\bend\b|\bto\b"), ("length", r"length|\blf\b|^l$"),
            ("avg_ht", r"av(?:g|e|erage)\b.*(?:\bh\b|\bht\b|height)|(?:\bht\b|height).*av"), ("max_ht", r"max.*(?:\bh\b|\bht\b|height)|(?:\bht\b|height).*max"),
            ("height", r"height|\bht\b|^h$"), ("cond", r"cond|cut|fill"), ("lagging", r"lagging"), ("rail", r"rail"), ("remarks", r"remark|note|comment")]
    col = {}
    for j, c in enumerate(head):
        for k, rx in COLS:
            if k not in col and re.search(rx, c, re.I):
                col[k] = j
                break
    if "id" not in col:
        return []
    out = []
    for r in rows[hi + 1:]:
        g = lambda k: r[col[k]] if k in col and col[k] < len(r) else ""
        ids = find_ids(g("id"))
        lone = re.fullmatch(r"['‘’\"“”]?([A-Z]|\d{1,2})['‘’\"“”]?", g("id").strip(), re.I)
        wid = ids[0] if ids else "RW-" + lone.group(1).upper() if lone else (g("id").upper() if re.fullmatch(r"[A-Z0-9-]{1,8}", g("id").upper()) else None)
        if not wid:
            continue
        w = {"id": wid}
        tt = g("type")
        if map_type(tt):
            w["type"] = (map_type(tt), tt)
        if g("location") and g("location") not in "-—":
            w["location"] = (g("location").title(), g("location"))
        a, b = station(g("begin")), station(g("end"))
        if feet(g("length")):
            w["length"] = (feet(g("length")), f"{g('length')} LF" if re.search(r"\d\s*$", g("length")) else g("length"))
        elif a is not None and b is not None:
            w["length"] = (round(abs(b - a), 1), f"STA {g('begin')} to {g('end')}")
        for k in ("avg_ht", "max_ht"):
            if feet(g(k)):
                w[k] = (feet(g(k)), g(k))
        span = height_range(g("height")) if "height" in col else None
        if span:
            w.setdefault("max_ht", (span[1], g("height")))
            w.setdefault("avg_ht", (span[0], g("height") + " (one height given for the whole wall)"))
        elif "height" in col and feet(g("height")):
            w.setdefault("max_ht", (feet(g("height")), g("height")))
            w.setdefault("avg_ht", (feet(g("height")), g("height") + " (only one height given)"))
        c = cond(g("cond")) or cond(g("remarks"))
        if c:
            w["cond"] = (c, g("cond") or g("remarks"))
        lg = lagging(" ".join([g("lagging"), tt, g("remarks")]) + (" LAGGING" if g("lagging") else ""))
        if lg:
            w["lagging"] = (lg, g("lagging") or tt)
        if rail(" ".join([g("rail") if re.search(r"y", g("rail"), re.I) else "", g("location"), g("remarks")])) or re.fullmatch(r"y(es)?", g("rail"), re.I):
            w["rail"] = ("Yes", g("rail") or g("remarks") or g("location"))
        if g("remarks"):
            w["remarks"] = g("remarks")
        out.append(w)
    return out


# ---------------------------------------------------------------- reports
def _sentences(text):
    t = re.sub(r"-\n(?=[a-z])", "", text)
    t = re.sub(r"\s*\n\s*", " ", t)
    out = []
    for s in re.split(r"(?<=[.;])\s+(?=[A-Z0-9(])", t):
        s = re.sub(r"^(?:\d+(?:\.\d+)*\s+[A-Z][A-Z ,&/-]{3,}(?=\s+\d|\s+[A-Z][a-z]))?\s*(?:\d+(?:\.\d+)+\s+)?", "", s.strip())
        if len(s) > 12:
            out.append(s)
    return out


CONTENTS_RX = re.compile(r"(?:\.[ \t]?){10,}")            # the dotted line of a table of contents: "Groundwater ........ 5"
LEGEND_RX = re.compile(r"^(?:open |solid |shaded )?(?:triangle|circle|square|symbol)s?\s*:", re.I)


def running_lines(pages):
    """The lines a report repeats at the head or foot of its pages (its name, "Page 6 of 25"), with the numbers taken out."""
    seen = defaultdict(int)
    for t in pages:
        L = [_plain(x) for x in t.splitlines() if x.strip()]
        for x in set(L[:6] + L[-6:]):
            seen[x] += 1
    return {x for x, n in seen.items() if n >= 3 and len(x) > 6}


def _plain(line):
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line)).strip()


def _around(s, m, most=260):
    """The part of a long run of text (a table, a figure) that holds the match, cut at whole words."""
    if m.end() <= most - 40:
        return s[:most]
    a = s.rfind(" ", 0, max(1, m.start() - 60)) + 1
    return "... " + s[a:a + most - 4]


def read_report(text, label, running=()):
    """Facts from a geotechnical report page that change a wall bid. running: running_lines() of the report, left out."""
    if running:
        text = "\n".join(x for x in text.splitlines() if _plain(x) not in running)
    if len(GEO_HINT.findall(text)) < 1 or len(CONTENTS_RX.findall(text)) >= 4:      # not a report page, or its table of contents
        return []
    out = []
    for s in _sentences(text):
        if LEGEND_RX.search(s) or len(re.findall(r"(?<![\w.])\d+(?:[-.]\d+)*(?![\w.])", s[:260])) > 12:
            continue                                                 # a boring log's symbol key, or its columns of blow counts
        for r in rules()["geotech"]:
            m = re.search(r["rx"], s, re.I)
            if m and not (r["topic"] == "Global stability" and re.search(r"INFILTRATION|\bin\./hr", s, re.I) and not re.search(r"STABILITY", s, re.I)):
                out.append({"topic": r["topic"], "finding": _around(s, m), "basis": label, "items": r["items"], "status": r.get("status")})
    return out


SOIL = [
    ("groundwater", "Groundwater", r"(?:ground\s?water|perched\s+(?:ground\s?)?water)\s+(?:was\s+|is\s+)?(?:encountered|observed|measured|recorded)\s+at\s+(?:depths?\s+(?:of\s+)?|about\s+|approximately\s+)*(\d+(?:\.\d+)?)(?:\s*(?:to|and|-|–)\s*(\d+(?:\.\d+)?))?\s*(?:feet|ft)"),
    ("rock", "Rock or refusal", r"(?:auger\s+refusal|refusal|bedrock)[^.]{0,90}?\bat\s+(?:a\s+)?(?:depths?\s+(?:of\s+)?|about\s+|approximately\s+)*(\d+(?:\.\d+)?)(?:\s*(?:to|and|-|–)\s*\d+(?:\.\d+)?)?\s*(?:feet|ft)"),
    ("bearing", "Allowable bearing", r"allowable\s+bearing\s+(?:pressure|capacity)\s+(?:of\s+)?(\d{1,2},?\d{3})\s*(?:psf|pounds)"),
    ("phi", "Friction angle", r"friction\s+angle\s+(?:of\s+)?(\d{2})\s*(?:°|degrees)"),
    ("gamma", "Soil unit weight", r"unit\s+weight\s+(?:of\s+)?(\d{3})\s*pcf"),
    ("frost", "Frost depth", r"frost\s+(?:penetration\s+)?depth\s+(?:is|of)\s+(\d+(?:\.\d+)?)\s*(inches|in\.?|feet|ft)"),
    ("frost", "Frost depth", r"(\d+(?:\.\d+)?)\s*(inches|in\.?|feet|ft)\s+below\s+(?:the\s+)?(?:finished\s+|final\s+|lowest\s+adjacent\s+)?grade\s+for\s+frost"),
    ("reuse_no", "Backfill reuse", r"(?:not|un)\s*suitable\s+for\s+(?:re-?use|use)\s+as\s+(?:structural\s+)?(?:wall\s+)?(?:backfill|fill)"),
    ("reuse_yes", "Backfill reuse", r"(?:are|is|be)\s+suitable\s+for\s+(?:re-?use|use)\s+as\s+(?:structural\s+)?(?:wall\s+)?(?:backfill|fill)"),
    ("osha", "OSHA soil type", r"OSHA\s+(?:soil\s+)?Type\s+([ABC])\b"),
    ("site_class", "Seismic site class", r"site\s+class\s+([A-F])\b"),
    # wall design values a report states directly (Geotechnical Check, v1.6)
    ("efp", "Active equivalent fluid pressure", r"active[^.;]{0,80}?equivalent\s+fluid\s+(?:pressure|weight|density|unit\s+weight)\s+(?:of\s+)?(\d{2,3})\s*(?:pcf|psf\s*/\s*f(?:oo)?t|lb/ft3|pounds\s+per\s+cubic\s+foot)"),
    ("efp", "Active equivalent fluid pressure", r"equivalent\s+fluid\s+(?:pressure|weight|density|unit\s+weight)\s+(?:of\s+)?(\d{2,3})\s*(?:pcf|psf\s*/\s*f(?:oo)?t|lb/ft3)\s+(?:for\s+(?:the\s+)?|in\s+the\s+)?active"),
    ("mu", "Base friction coefficient", r"(?:coefficient\s+of\s+(?:base\s+|sliding\s+)?friction|(?:base\s+|sliding\s+)?friction\s+coefficient)\s+(?:of\s+|=\s*|equal\s+to\s+)?(0?\.\d{1,2})"),
    ("coh", "Cohesion", r"(?:cohesion|undrained\s+shear\s+strength)\s+(?:of\s+|=\s*)?(\d{1,2},\d{3}|\d{2,4})\s*psf"),
    # seismic design of the walls (Geotechnical Check, v1.8: Mononobe-Okabe when kh > 0)
    ("kh", "Horizontal seismic coefficient", r"(?:horizontal\s+)?(?:seismic|pseudo-?static)\s+(?:acceleration\s+)?coefficient(?:\s*,?\s*\(?\s*k\s*_?h\s*\)?\s*,?)?\s+(?:of\s+|=\s*|equal\s+to\s+)?(0?\.\d{1,3})\s*g?\b"),
    ("kh", "Horizontal seismic coefficient", r"\bk\s*_?h\s*(?:=|of|equal\s+to)\s*(0?\.\d{1,3})\s*g?\b"),
]


def soil_values(findings):
    """Numbers that change a wall bid, from the soil-report sentences already found: groundwater and rock depths,
    bearing, design soil values, frost depth, backfill reuse and the OSHA soil type."""
    out = {}
    for f in findings:
        text = f["finding"]
        for key, label, rx in SOIL:
            if key in out:
                continue
            m = re.search(rx, text, re.I)
            if not m or (key in ("groundwater", "rock") and negated(text, m)):
                continue
            g = m.groups()
            a = max(text.rfind(". ", 0, m.start()), text.rfind("; ", 0, m.start()))   # the sentence holding the value
            ends = [i for i in (text.find(". ", m.end()), text.find("; ", m.end())) if i >= 0]
            v = {"key": key, "label": label, "quote": text[:220], "basis": f["basis"], "ctx": text[a + 2 if a >= 0 else 0:min(ends) if ends else len(text)]}
            if key == "groundwater":
                lo = float(g[0]); hi = float(g[1]) if g[1] else lo
                v.update(value=[lo, hi], display=(f"{lo:g} to {hi:g} ft below grade" if hi != lo else f"{lo:g} ft below grade")
                         + (" (perched water)" if m.group(0).lower().startswith("perched") else ""))
            elif key == "rock":
                b = re.search(r"\b(B-\d+)\b", text)
                v.update(value=float(g[0]), display=f"{float(g[0]):g} ft" + (f" (boring {b.group(1)})" if b else ""))
            elif key == "bearing":
                x = int(g[0].replace(",", "")); v.update(value=x, display=f"{x:,} psf")
            elif key == "phi":
                v.update(value=int(g[0]), display=f"{int(g[0])} degrees")
            elif key == "gamma":
                v.update(value=int(g[0]), display=f"{int(g[0])} pcf")
            elif key == "frost":
                x = float(g[0]) * (1 if g[1].lower().startswith("in") else 12); v.update(value=x, display=f"{x:g} in")
            elif key == "efp":
                v.update(value=int(g[0]), display=f"{int(g[0])} pcf")
            elif key == "mu":
                x = float(g[0]); v.update(value=x, display=f"{x:.2f}")
            elif key == "kh":
                x = float(g[0]); v.update(value=x, display=f"kh = {x:.2f}")
            elif key == "coh":
                x = int(g[0].replace(",", "")); v.update(value=x, display=f"{x:,} psf", undrained="undrained" in m.group(0).lower())
            elif key in ("osha", "site_class"):
                v.update(value=g[0].upper(), display=("Type " if key == "osha" else "Class ") + g[0].upper())
            else:
                v.update(value=key == "reuse_yes", display="Suitable for reuse as backfill" if key == "reuse_yes" else "Not suitable for reuse as backfill")
            out[key] = v
    return out


def soil_targets(ctx):
    """Which soil a stated value describes: the retained soil / backfill, the foundation soil, or (no wording) both."""
    q = ctx.lower()
    back = any(w in q for w in ("retained", "backfill", "back-fill", "wall fill", "behind the wall", "behind walls"))
    found = any(w in q for w in ("foundation", "bearing", "subgrade", "native", "below the footing", "beneath the footing"))
    return back or not found, found or not back


def gt_inputs(soil):
    """Geotechnical Check inputs (estimating workbook v1.6; kh from v1.8) from the design values a soil report states."""
    out = []

    def add(name, label, value, fmt, s, current=None):
        if current is not None and value == current:
            return
        out.append({"name": name, "label": label, "value": value, "current": current, "format": fmt, "why": f"{s['basis']}: {s['quote']}"})
    for key, (n1, l1), (n2, l2) in (("phi", ("GT_Phi1", "Backfill friction angle (deg)"), ("GT_Phi2", "Foundation soil friction angle (deg)")),
                                    ("gamma", ("GT_G1", "Backfill unit weight (pcf)"), ("GT_G2", "Foundation soil unit weight (pcf)"))):
        if key in soil:
            s = soil[key]
            to1, to2 = soil_targets(s.get("ctx", s["quote"]))
            if to1:
                add(n1, l1, s["value"], "0", s, GT_DEFAULTS[n1])
            if to2:
                add(n2, l2, s["value"], "0", s, GT_DEFAULTS[n2])
    if "bearing" in soil:
        add("GT_Qall", "Allowable bearing pressure (psf)", soil["bearing"]["value"], "#,##0", soil["bearing"])
    if "efp" in soil:
        add("GT_EFP", "Active equivalent fluid pressure (pcf)", soil["efp"]["value"], "0", soil["efp"])
    if "mu" in soil:
        add("GT_Mu", "Base friction coefficient", soil["mu"]["value"], "0.00", soil["mu"])
    if "coh" in soil:
        add("GT_C2", "Foundation soil cohesion (psf)", soil["coh"]["value"], "#,##0", soil["coh"], GT_DEFAULTS["GT_C2"])
        if soil["coh"].get("undrained") and not any(x["name"] == "GT_Phi2" for x in out):
            # an undrained shear strength is a total-stress value: check bearing and sliding with phi = 0 (Das, short-term clay)
            add("GT_Phi2", "Foundation soil friction angle (deg)", 0, "0",
                dict(soil["coh"], quote="Undrained shear strength given, so phi = 0 for the foundation clay. " + soil["coh"]["quote"]), GT_DEFAULTS["GT_Phi2"])
    if "groundwater" in soil:
        add("GT_Dw", "Groundwater depth below grade (ft)", soil["groundwater"]["value"][0], "0.0", soil["groundwater"])
    if "kh" in soil and 0 < soil["kh"]["value"] <= 0.6:
        add("GT_Kh", "Horizontal seismic coefficient kh", soil["kh"]["value"], "0.00", soil["kh"], 0)
    return out


def is_report(text):
    return len(GEO_HINT.findall(text)) >= 2


# ---------------------------------------------------------------- local vision model
def vision_prompt(label, found):
    return f"""You are a senior estimator for a union retaining-wall subcontractor. Image 1 is a civil drawing sheet; the other images are zoomed quarters of it.
Sheet: {label}

Already read EXACTLY from the PDF text (trust these, do not change them):
{found or '(nothing)'}

Find every retaining wall on this sheet. For each wall give its mark (for example RW-1), wall system, length in feet, average and maximum EXPOSED height in feet (top of wall minus finished grade at the face), whether it retains a cut or a fill, the lagging type for soldier pile walls, and whether it is in a railroad zone. Use stations (10+00 to 14+20 = 420 ft), TW/BW elevations, dimensions and schedules. Leave a value null when the sheet does not show it.
Also list notes on this sheet that change the wall contractor's scope (work by others, finishes, fences, railings, anchors, shoring, drainage, backfill, testing).

Reply with JSON only:
{{"sheet":"C-301","title":"Retaining wall plan","walls":[{{"id":"RW-1","system":"cast-in-place cantilever","location":"bus loop","length_ft":420,"avg_exposed_height_ft":12,"max_exposed_height_ft":16,"condition":"cut","lagging":null,"railroad":false,"basis":"STA 10+00 to 14+20; TW/BW labels","confidence":"high|medium|low"}}],"notes":["guardrail at top of RW-1 by others"]}}"""


def summarize_found(rw):
    if not rw:
        return ""
    L = []
    for w in rw["table"]:
        L.append(f"Schedule: {w['id']} " + ", ".join(f"{k} {v[0]}" for k, v in w.items() if isinstance(v, tuple)))
    for w in rw["callouts"]:
        L.append(f"Callout: {w['id']} " + ", ".join(f"{k} {v[0]}" for k, v in w.items() if isinstance(v, tuple)))
    for e in rw["elevations"][:20]:
        L.append(f"{e['id']}: exposed {e['h']} ft from {e['text']}")
    return "\n".join(L)


def vision_walls(r):
    out = []
    for w in (r or {}).get("walls") or []:
        if not isinstance(w, dict):
            continue
        ids = find_ids(str(w.get("id") or ""))
        if not ids:
            continue
        d = {"id": ids[0]}
        ty = map_type(str(w.get("system") or w.get("type") or ""))
        if ty:
            d["type"] = (ty, str(w.get("system") or w.get("type")))
        for k, src in (("length", "length_ft"), ("avg_ht", "avg_exposed_height_ft"), ("max_ht", "max_exposed_height_ft")):
            v = feet(w.get(src)) if w.get(src) is not None else None
            if v:
                d[k] = (v, str(w.get("basis") or "vision")[:80])
        c = cond(str(w.get("condition") or ""))
        if c:
            d["cond"] = (c, "vision")
        lg = lagging(str(w.get("lagging") or "") + " LAGGING") if w.get("lagging") else None
        if lg:
            d["lagging"] = (lg, "vision")
        if w.get("railroad") is True:
            d["rail"] = ("Yes", "vision")
        if w.get("location"):
            d["location"] = (str(w["location"])[:60], "vision")
        d["confidence"] = w.get("confidence") if w.get("confidence") in ("high", "medium", "low") else "low"
        out.append(d)
    return out


# ---------------------------------------------------------------- combine everything into one reading
def _natkey(wid):
    m = re.match(r"RW-(\d+)([A-Z]?)$", wid)
    return (0, int(m.group(1)), m.group(2)) if m else (1, 0, wid)


def reading_complete(R):
    """True when the PDF text gave every wall's system, length, both heights and cut/fill from a schedule, profile or callout
    (confidence 'high'). The vision model ranks last and only fills gaps, so it cannot change such a reading."""
    ws = (R or {}).get("walls") or []
    return bool(ws) and all(w.get("confidence") == "high" and w.get("cond") for w in ws)


def combine(p):
    """One reading for the estimator: walls, scope proposals, soil findings and open questions."""
    R = rules()
    items = scope_items()
    cand = defaultdict(lambda: defaultdict(list))        # wall -> field -> [(rank, value, basis)]
    elev = defaultdict(list)
    sheets_of = defaultdict(set)
    docs, notes_seen, geo = [], set(), []
    tabled = {}                                                     # lengths on the wall schedules: they tell the drawn shapes apart
    for s in p.get("sheets", []):
        for w in (s.get("rw") or {}).get("table") or []:
            if "length" in w:
                tabled.setdefault(w["id"], w["length"][0])
    drawn = defaultdict(list)                                       # wall: [(length of its shape, sheet)]
    for s in p.get("sheets", []):
        lab = s.get("sheet_no") or f"{s['file']} p.{s['page']}"
        rw = s.get("rw")
        if rw:
            for wid, x in (wallstrips.assign(rw, tabled) if tabled else wallstrips.alone(rw)).items():
                drawn[wid].append((x["length"], lab))
            for src, lst in (("schedule", rw["table"]), ("callout", rw["callouts"])):
                for w in lst:
                    sheets_of[w["id"]].add(lab)
                    for k in FIELDS:
                        if k in w:
                            cand[w["id"]][k].append((RANK[src], w[k][0], f"{src} on {lab}: {w[k][1]}"))
            for e in rw["elevations"]:
                elev[e["id"]].append((e["h"], lab, e["text"]))
                sheets_of[e["id"]].add(lab)
            for g in rw["geometry"]:
                known = [x[1] for x in cand[g["id"]]["length"] if x[0] == RANK["schedule"]]
                if known and not wall_lines(rw, g["id"], known[0]):
                    continue                                          # the label points at some other line
                if g["id"] in drawn:
                    continue                                          # its own shape was found and measured
                cand[g["id"]]["length"].append((RANK["geometry"], g["length"], f"wall line measured on {lab}"))
            for w in vision_walls(rw.get("vision")):
                sheets_of[w["id"]].add(lab)
                for k in FIELDS:
                    if k in w:
                        cand[w["id"]][k].append((RANK["vision"], w[k][0], f"vision on {lab} ({w['confidence']}): {w[k][1]}"))
            for n in rw["notes"] + [str(x) for x in ((rw.get("vision") or {}).get("notes") or [])]:
                if n.lower() not in notes_seen:
                    notes_seen.add(n.lower())
                    _note_facts(n, lab, cand)
        for f in s.get("geo") or []:
            geo.append(f)
        if s.get("is_report"):
            docs.append(s["file"])
    prof, prof_labs, begins, ends = defaultdict(dict), defaultdict(set), defaultdict(list), defaultdict(list)
    own, buried, other, stated = {}, set(), {}, {}
    options = defaultdict(dict)                                     # walls the drawings give more than one system for
    ruled = set()                                                   # walls whose heights come from a table of elevations
    for s in p.get("sheets", []):
        lab = s.get("sheet_no") or f"{s['file']} p.{s['page']}"
        for pr in (s.get("rw") or {}).get("profiles") or []:
            if pr["id"] in ruled and not pr.get("table"):
                continue
            if pr.get("table") and pr["id"] not in ruled:
                ruled.add(pr["id"])
                prof[pr["id"]].clear()
                buried.discard(pr["id"])
            for pt in pr["points"]:
                prof[pr["id"]].setdefault(round(pt[0], 1), tuple(pt))
            prof_labs[pr["id"]].add(lab)
            if pr.get("own"):
                own[pr["id"]] = "the table of elevations" if pr.get("table") else "the wall envelope"
            if pr.get("buried"):
                buried.add(pr["id"])
            sheets_of[pr["id"]].add(lab)
        for who, kind, words in (s.get("rw") or {}).get("said") or []:
            for wid in who:
                sheets_of[wid].add(lab)
                if kind in TYPES:
                    cand[wid]["type"].append((RANK["said"], kind, f"{lab}: {words}"))
                else:
                    other.setdefault(wid, (kind, lab))
                    cand[wid]
        pick = (s.get("rw") or {}).get("option")
        if pick:
            options[pick[0]][pick[1]] = (pick[2], lab)
        if (s.get("rw") or {}).get("to_foot"):
            buried.add(s["rw"]["to_foot"])
            prof_labs[s["rw"]["to_foot"]].add(lab)
        for wid, sf in ((s.get("rw") or {}).get("stated") or {}).items():
            stated.setdefault(wid, (sf, lab))
        for e in (s.get("rw") or {}).get("stations") or []:
            (begins if e["end"] == "begin" else ends)[e["id"]].append((e["sta"], lab))
            sheets_of[e["id"]].add(lab)
    for wid, pts in prof.items():
        P = sorted(pts.values())
        labs = ", ".join(sorted(prof_labs[wid]))
        src = f"{len(P)} stations in {own[wid]}, {labs}" if wid in own else f"{len(P)} TW/BW stations on the profile, {labs}"
        if wid in buried:
            src += ", down to the foundation"
        if len(P) >= 2 and P[-1][0] > P[0][0]:
            L = P[-1][0] - P[0][0]
            area = sum((a[3] + b[3]) / 2 * (b[0] - a[0]) for a, b in zip(P, P[1:]))
            cand[wid]["avg_ht"].append((RANK["profile"], round(area / L, 2), f"{src}, weighted by station"))
            cand[wid]["length"].append((RANK["profile" if wid in own else "profile_extent"], round(L, 1), f"profile STA {sta_txt(P[0][0])} to {sta_txt(P[-1][0])}, {labs}"))
        if P:
            cand[wid]["max_ht"].append((RANK["profile"], round(max(x[3] for x in P), 2), src))
    for wid, found in drawn.items():
        L, lab = max(found)                                         # a sheet may show only part of a wall
        cand[wid]["length"].append((RANK["geometry"], L, f"wall measured on {lab}"))
        sheets_of[wid].add(lab)
    for wid in set(begins) & set(ends):
        b, e = min(begins[wid]), max(ends[wid])
        for lab in sorted({x[1] for x in begins[wid]}):                # both ends off one sheet: another may count its stations differently
            on = [x for x in ends[wid] if x[1] == lab]
            if on:
                b, e = min(x for x in begins[wid] if x[1] == lab), max(on)
                break
        if e[0] - b[0] > 1 and not (wid in own and b[1] != e[1]):
            cand[wid]["length"].append((RANK["callout"], round(e[0] - b[0], 1), f"BEGIN STA {sta_txt(b[0])} ({b[1]}) to END STA {sta_txt(e[0])} ({e[1]})"))
            if not cand[wid].get("location") and wid not in own:
                cand[wid]["location"].append((RANK["callout"], f"STA {sta_txt(b[0])} to {sta_txt(e[0])}", f"BEGIN and END labels on {b[1]}"))
    for wid, hs in elev.items():
        vals = [h for h, _, _ in hs]
        src = "; ".join(sorted({lab for _, lab, _ in hs}))
        cand[wid]["avg_ht"].append((RANK["elevations"], round(sum(vals) / len(vals), 1), f"{len(vals)} TW/BW pair(s) on {src}"))
        cand[wid]["max_ht"].append((RANK["elevations"], round(max(vals), 1), f"highest of {len(vals)} TW/BW pair(s) on {src}"))
    walls, questions = [], []
    for wid in sorted(cand, key=_natkey):
        c = cand[wid]
        w = {"id": wid, "sheets": sorted(sheets_of[wid]), "basis": {}, "also": {}}
        for k in FIELDS:
            if c.get(k):
                best = sorted(c[k], key=lambda x: x[0])
                w[k] = best[0][1]
                w["basis"][k] = best[0][2]
                seen_v, others = {best[0][1]}, []
                for _, v, b in best[1:]:
                    if v not in seen_v and k != "location":
                        seen_v.add(v)
                        others.append(f"{v} ({b})")
                if others:
                    w["also"][k] = others[:3]
            else:
                w[k] = None
        if w["type"] != "Soldier Pile & Lagging":
            w["lagging"] = None
        if not w["rail"]:
            w["rail"] = "No"
        pts = sorted(prof.get(wid, {}).values())
        w["profile"] = [list(x) for x in pts]
        if not w["location"] and len(pts) >= 2:
            w["location"] = f"STA {sta_txt(pts[0][0])} to {sta_txt(pts[-1][0])}"
            w["basis"]["location"] = "station range of the wall profile"
        if w["avg_ht"] and w["max_ht"] and w["avg_ht"] > w["max_ht"]:
            w["avg_ht"], w["max_ht"] = w["max_ht"], w["avg_ht"]
        top = min(x[0] for k in ("length", "avg_ht", "type") for x in c.get(k, [(9,)]))
        if wid in other and (not w["type"] or c["type"][0][0] > RANK["callout"] or other[wid][0] == "Sheet pile"):
            w["type"], w["other_system"] = None, other[wid][0]
            w["basis"]["type"] = f"{other[wid][0]} wall on {other[wid][1]}: no price for it here"
        picks = sorted(options.get(wid, {}).items())
        if len(picks) > 1:                                           # the choice is the contractor's
            w["type"], w["other_system"], w["lagging"] = None, None, None
            w["basis"]["type"] = "the drawings leave the choice open: " + ", ".join(f"option {n}, {k} ({lab})" for n, (k, lab) in picks)
        if wid in stated:
            w["stated_sf"] = stated[wid][0]
        w["confidence"] = "high" if top <= RANK["callout"] and all(w[k] for k in ("type", "length", "avg_ht", "max_ht")) else (
            "medium" if top <= RANK["geometry"] else "low")
        miss = [lbl for k, lbl in (("type", "wall system"), ("length", "length"), ("avg_ht", "average exposed height"),
                                   ("max_ht", "maximum exposed height"), ("cond", "cut or fill")) if not w[k]]
        if w["type"] == "Soldier Pile & Lagging" and not w["lagging"]:
            miss.append("lagging type")
        if w.get("other_system"):
            miss = [x for x in miss if x != "wall system"]
            questions.append({"subject": f"{wid}: {w['other_system'].lower()} wall", "question": f"Retaining wall {wid} ({', '.join(w['sheets'])}) is a {w['other_system'].lower()} wall. The estimator has no prices for that system, "
                              "so it is not in the price until you pick the closest system or enter a quote for it.", "sheet": other[wid][1]})
        w["embed_ft"] = None
        if w["type"] in SUB_TYPES:
            lab = ", ".join(w["sheets"]) or "the drawings"
            questions.append({"subject": f"{wid}: {w['type'].lower()} wall starter price", "question": f"Retaining wall {wid} ({lab}) is a {w['type'].lower()} wall. It is priced from a starter price per SF fitted to public highway bids, an assumption: "
                              "please get a specialty subcontractor's quote before bidding." + (" The buried depth of the sheets is taken as 1.5 times the exposed height until you enter the tip elevation or depth from the plans." if w["type"] == "Sheet Pile" else ""), "sheet": lab})
        if len(picks) > 1:
            miss = [x for x in miss if x != "wall system"]
            questions.append({"subject": f"{wid}: which option", "question": f"The drawings give a choice for retaining wall {wid}: " + " or ".join(f"option {n}, {k} ({lab})" for n, (k, lab) in picks)
                              + ". It is not in the price until you pick the system you will bid." + (" A soil nail wall is priced from a starter price per SF, an assumption; get a quote." if any("soil nail" in k for _, (k, _) in picks) else ""), "sheet": ", ".join(lab for _, (_, lab) in picks)})
        if wid in buried:
            questions.append({"subject": f"{wid}: height includes the buried part", "question": f"The elevations for {wid} run down to the leveling pad or footing, not to the ground in front of the wall. "
                              "Please give the ground elevations, or lower the heights by the embedment.", "sheet": ", ".join(sorted(prof_labs[wid]))})
        if wid in stated and w["length"] and w["avg_ht"]:
            face = w["length"] * w["avg_ht"]
            if abs(stated[wid][0] - face) > max(0.1 * face, 10):
                questions.append({"subject": f"{wid}: area on the drawings", "question": f"{stated[wid][1]} lists {stated[wid][0]:,.0f} SF for {wid}; its length and average exposed height give {face:,.0f} SF. "
                                  f"The difference is {abs(stated[wid][0] - face) / w['length']:.1f} ft of height along the whole wall. Please confirm what the listed area includes, such as the buried part or an extension above grade.", "sheet": stated[wid][1]})
        if wid in drawn and w["length"] and wid in tabled:
            L, lab = max(drawn[wid])
            if abs(L - w["length"]) > max(wallstrips.SAME * w["length"], 3):
                questions.append({"subject": f"{wid}: length on the drawings", "question": f"The wall schedule gives {w['length']:,.0f} ft for {wid}, and the wall drawn on {lab} measures {L:,.0f} ft. "
                                  f"The estimate uses the schedule. Please confirm the length.", "sheet": lab})
        if miss:
            questions.append({"subject": f"{wid}: {', '.join(miss)}", "question": f"Retaining wall {wid} ({', '.join(w['sheets'])}): the drawings do not show the {', '.join(miss)}. Please provide {'it' if len(miss) == 1 else 'them'}" + (", or the wall profile." if any(k in miss for k in ("length", "average exposed height", "maximum exposed height")) else "."), "sheet": ", ".join(w["sheets"])})
        walls.append(w)
    alike = defaultdict(list)                                        # the same thing missing on many walls is one question
    for q in questions:
        m = re.match(r"(RW-\S+): (.*)", q["subject"])
        if m and "the drawings do not show" in q["question"]:
            alike[m.group(2)].append((m.group(1), q))
    for what, qs in alike.items():
        if len(qs) > 2:
            for _, q in qs[1:]:
                questions.remove(q)
            names, first = [w for w, _ in qs], qs[0][1]
            sheets = ", ".join(sorted({x.strip() for _, q in qs for x in q["sheet"].split(",")}))
            i = questions.index(first)
            questions[i] = {"subject": f"{len(names)} walls: {what}", "sheet": sheets,
                            "question": f"Retaining walls {', '.join(names)} ({sheets}): the drawings do not show the {what}. Please provide {'it' if ',' not in what else 'them'} for each wall."}
    if len(walls) > MAX_WALLS:
        questions.append({"subject": f"{len(walls)} walls on the drawings", "question": f"The drawings show {len(walls)} retaining walls; the estimator holds {MAX_WALLS}, so walls of one system and nearly one height are priced together on one row. Please confirm the walls that share a row may be bid as one.", "sheet": ""})
    # scope proposals from notes and soil findings
    scope = defaultdict(lambda: {"status": None, "notes": []})
    for s in p.get("sheets", []):
        lab = s.get("sheet_no") or f"{s['file']} p.{s['page']}"
        rw = s.get("rw")
        if not rw:
            continue
        for n in rw["notes"] + [str(x) for x in ((rw.get("vision") or {}).get("notes") or [])]:
            for r in R["scope"]:
                m = re.search(r["rx"], n, re.I)
                if m:
                    it = items.get(r["item"])
                    if not it:
                        continue
                    e = scope[r["item"]]
                    if negated(n, m):
                        e["notes"].append(f"{lab}: {n[:180]} (written as not required: status unchanged)")
                        continue
                    status = r["status"]
                    if BY_OTHERS.search(n) and (it.get("status") or "Included") == "Included":
                        status = "Verify"
                    if status and it["status_input"]:
                        e["status"] = status
                    e["notes"].append(f"{lab}: {n[:180]}")
    topic_rx = {r["topic"]: r["rx"] for r in R["geotech"]}
    for f in geo:
        m = re.search(topic_rx.get(f["topic"], "$^"), f["finding"], re.I)
        neg = bool(m and negated(f["finding"], m))
        for no in f["items"]:
            it = items.get(no)
            if not it:
                continue
            e = scope[no]
            if f.get("status") and it["status_input"] and it.get("status") not in ("Unit price",) and not neg:
                e["status"] = e["status"] or f["status"]
            e["notes"].append(f"{f['basis']}: {f['finding'][:180]}")
    scope_out = []
    for no in sorted(scope):
        it = items[no]
        e = scope[no]
        scope_out.append({"no": no, "item": it["item"], "current": it.get("status"), "status": e["status"], "notes": list(dict.fromkeys(e["notes"]))[:4],
                          "note_input": it["note_input"]})
    # soil-report driven questions
    if not docs and not geo:
        questions.append({"subject": "Geotechnical report", "question": "No geotechnical report was found with the drawings. Please provide it, including boring logs, groundwater observations and wall design parameters.", "sheet": ""})
    ASK = {77: ("Form liner in the base bid", "Please confirm the form liner is part of the base bid, and give the pattern and the faces it covers."),
           78: ("Coated reinforcing", "Please confirm which walls need coated reinforcing; it adds cost and fabrication lead time."),
           102: ("Fence on top of walls", "Please confirm the fence type, height and post embedment, and which contractor furnishes and installs it."),
           46: ("Night or restricted work hours", "Please confirm the hours and the extent of the work affected; the bid excludes shift premiums."),
           61: ("Historic or regulated fill", "Please confirm whether excavated fill must be characterized and disposed of as regulated material, and who pays."),
           94: ("Tiebacks or anchors", "Please confirm whether tiebacks or anchors are required and who designs them.")}
    for x in scope_out:
        if x["no"] in ASK and x["status"] == "Verify" and x["status"] != x["current"] and x["notes"]:
            subj, ask = ASK[x["no"]]
            questions.append({"subject": subj, "question": f"{x['notes'][0]}. {ask}".replace(".. ", ". "), "sheet": x["notes"][0].split(":")[0]})
    pavers, paver_sheets = [], []
    for s in p.get("sheets", []):
        rw, lab = s.get("rw") or {}, s.get("sheet_no") or f"{s['file']} p.{s['page']}"
        if rw.get("paver_words", 0) > 2:
            paver_sheets.append(lab)
        for q in rw.get("pavers") or []:
            if not any(x["id"] == q["id"] for x in pavers):
                pavers.append({**q, "sheet": lab})
    if pavers:
        blank = [q["id"] for q in pavers if not q["area"]]
        questions.append({"subject": "Paver scope", "question": f"The drawings also carry pavers ({', '.join(q['id'] + ' ' + q['desc'].lower() for q in pavers)}; {pavers[0]['sheet']}). "
                          "Please confirm the wall contractor carries them" + (f", and give the area of {', '.join(blank)}." if blank else "."), "sheet": pavers[0]["sheet"]})
    elif paver_sheets:
        questions.append({"subject": "Paver scope", "question": f"The drawings also show pavers ({', '.join(paver_sheets[:4])}), and no paver schedule could be read. They are not in the price until their areas "
                          "are entered on the Pavers report. Please confirm who carries them, and their areas.", "sheet": paver_sheets[0]})
    soil = soil_values(geo)
    inputs = []
    if "reuse_no" in soil:
        inputs.append({"name": "GEO_Reuse", "label": "Excavated soil reusable as backfill", "value": 0, "current": GEO_DEFAULTS["GEO_Reuse"],
                       "format": "0%", "why": f"{soil['reuse_no']['basis']}: {soil['reuse_no']['quote']}"})
    if "osha" in soil:
        slope = {"A": 0.75, "B": 1.0, "C": 1.5}[soil["osha"]["value"]]
        if slope != GEO_DEFAULTS["GEO_Slope"]:
            inputs.append({"name": "GEO_Slope", "label": "Temporary back-cut slope (H:V)", "value": slope, "current": GEO_DEFAULTS["GEO_Slope"],
                           "format": "0.00", "why": f"OSHA soil {soil['osha']['display']} ({soil['osha']['basis']})"})
    inputs += gt_inputs(soil)
    if "groundwater" in soil:
        gw = soil["groundwater"]
        def depth(w):
            h = w.get("max_ht") or 0
            sp = w.get("type") in ("Soldier Pile & Lagging", "Sheet Pile", "Soil Nail")
            return (h if sp else h + 3.5 if h else 0, w["id"], "exposed height" if sp else "exposed height plus footing")
        d = max([depth(w) for w in walls] + [(0, "", "")])
        if d[0] > gw["value"][0]:
            questions.append({"subject": "Groundwater above the wall excavation", "question": f"The geotechnical report puts groundwater at {gw['display']} ({gw['basis']}). Excavation for {d[1]} reaches roughly {d[0]:.0f} ft ({d[2]}). Please confirm who carries dewatering beyond normal sump pumping, and the pay item.", "sheet": gw["basis"]})
    info = p.get("info", {})
    loc = pick_location(info.get("state"), info.get("location"))
    if "frost" in soil and loc and loc.get("frost") is not None and abs(soil["frost"]["value"] - loc["frost"]) >= 6:
        questions.append({"subject": "Frost depth", "question": f"The geotechnical report gives a frost depth of {soil['frost']['display']}; the estimate's location ({loc['name']}) assumes {loc['frost']} in. Please confirm the footing embedment.", "sheet": soil["frost"]["basis"]})
    rock = [f for f in geo if f["topic"] == "Rock"]
    if rock and any(w["type"] == "Soldier Pile & Lagging" for w in walls):
        hard = [f for f in rock if any(not negated(f["finding"], m) for m in re.finditer(
            r"auger\s+refusal|bedrock|rock\s+was\s+encountered|weathered\s+rock|\brock\b", f["finding"], re.I))]
        stones = [f for f in rock if re.search(r"boulders|cobbles", f["finding"], re.I)]
        if hard:
            questions.append({"subject": "Rock at soldier pile wall", "question": "The geotechnical report notes rock or auger refusal. Please confirm the soldier pile embedment and whether rock socketing is required at the soldier pile wall.", "sheet": hard[0]["basis"]})
        elif stones:
            questions.append({"subject": "Cobbles and boulders at soldier pile wall", "question": "The geotechnical report notes cobbles or boulders. Please confirm the drilling method, temporary casing and any obstruction allowance at the soldier pile wall.", "sheet": stones[0]["basis"]})
    return {"source": "Bidline Offline", "read_at": time.strftime("%Y-%m-%d %H:%M"),
            "project": {"name": info.get("name") or "", "location": info.get("location") or "", "market": loc["name"] if loc else "",
                        "start_date": info.get("start_date") or ""},
            "documents": sorted({s["file"] for s in p.get("sheets", [])}),
            "walls": walls, "scope": scope_out, "geotech": geo, "soil": list(soil.values()), "inputs": inputs, "questions": questions, "pavers": pavers}


def _note_facts(n, lab, cand):
    """Wall-specific facts written in numbered notes: shoring length, railroad zone."""
    ids = find_ids(n)
    if len(ids) != 1:
        return
    wid = ids[0]
    if re.search(r"TEMPORARY\s+EXCAVATION\s+SUPPORT|SUPPORT\s+OF\s+EXCAVATION|SHORING|SHEET\s*PIL", n, re.I):
        u = n.upper()
        m = re.search(NUM + r"\s*(?:LF|L\.F\.|LIN\.?\s*FT|LINEAR\s+FEET)\b", u) or re.search(r"(?:FOR|APPROX\.?|APPROXIMATELY|ABOUT)\s*" + NUM + r"\s*(?:FT|FEET|')", u)
        st = [station(x.group(0)) for x in STA_RX.finditer(u)]
        if m:
            cand[wid]["shoring_lf"].append((RANK["callout"], feet(m.group(1)), f"note on {lab}: {n[:90]}"))
        elif len(st) >= 2 and abs(st[1] - st[0]) > 1:
            cand[wid]["shoring_lf"].append((RANK["callout"], round(abs(st[1] - st[0]), 1), f"note on {lab}: STA {sta_txt(min(st[:2]))} to {sta_txt(max(st[:2]))}"))
    for key, rx, conv in (("trees", TREES_RX, int), ("pave_sf", PAVE_RX, lambda x: float(x.replace(",", ""))), ("clear_w", CLEAR_RX, float)):
        m = rx.search(n)
        if m:
            cand[wid][key].append((RANK["callout"], conv(m.group(1)), f"note on {lab}: {n[:90]}"))
    if rail(n):
        cand[wid]["rail"].append((RANK["callout"], "Yes", f"note on {lab}: {n[:90]}"))
