"""Door, window, room finish, plumbing and lighting schedules turned into quantities.

schedtable.py and schedpic.py read a schedule cell by cell; this file says what each row means: its mark, how many, its
size, what it is made of, and whether it is new work. A row BidLine is not sure of keeps its best reading and carries the
reason in plain words, and nothing is added for what the plans leave open. The estimator settles rows on the Schedules
page; what they type is kept in the project and used from then on."""
import re
from collections import Counter, defaultdict

import pymupdf

import schedpic
import schedtable

KINDS = {"door": "Doors", "window": "Windows", "finish": "Room finishes", "plumbing": "Plumbing fixtures", "lighting": "Light fixtures",
         "accessory": "Toilet accessories", "equipment": "Equipment", "material": "Finish materials", "item": "Listed items (not priced)"}
COUNTED = ("door", "window", "plumbing", "lighting", "accessory", "equipment", "item")

# what a heading, with the headings above it, says its column holds; the first that fits
ROLE = [("status_new", r"^NEW$"), ("status_old", r"^EXIST(?:ING|\.)?$|^EX\.?$"), ("status_salv", r"^SALV\w*\.?$|^RE-?USED?$"),
        ("frame_mat", r"FRAME.*\b(?:MATERIAL|MAT'?L\.?|MATL|MTL|MAT)\b"), ("frame_mat", r"\bFR MAT"), ("frame", r"FRAME|\bFR (?:TYPE|FIN)"), ("hardware", r"HARDWARE?|HDWR?|\bHDW\b"), ("stc", r"^(?!.*FIRE).*\bSTC\b"), ("rating", r"RATING|RATED|RAT'?G|RESISTANCE|\bFIRE\b|\bLABEL\b|^ERATING$"),
        ("qty", r"^(?:.*/)?(?:QTY?\.?|QUANTITY|COUNT|NO\. REQ'?D?\.?|# REQ'?D?\.?|TOTAL(?: QTY\.?)?)(?: \(.*\))?$"), ("leaves", r"\bSG?L?/ ?(?:PR|DBL|DB)\b|\bSINGLE/(?:PAIR|DOUBLE)\b|\bLEAF|\bLEAVES|\bPANELS?\b.*(?:#|NO)|\bNO\.? OF PANELS\b|\b(?:PANEL|LEAF|DOOR) COUNT\b"),
        ("detail", r"DETAIL|\bDET\b|\b(?:HEAD|JAMB|SILL|THRESHOLD|SADDLE)\b"), ("thick", r"THICK|\bTHK"), ("width", r"\bWIDTH\b|\bWDT?H?\b\.?|\bWTH\b\.?|(?:^|/)W\.?$"), ("height", r"\bHEIGHT\b|\bHGT\b|(?:^|/)(?:H\.?|HT\.?)$"),
        ("desc", r"DESCRIPTION"), ("size", r"\bSIZE\b|DIMENSION|\bDIM\b|ROUGH OPENING"), ("material", r"\bMATERIAL\b|\bMAT'?L\b|\bMATL\b|\bMTL\b|\bCORE\b|CONSTRUCTION"),
        ("desc", r"\bFIXTURE\b(?!.*(?:TYPE|NO|MARK|#))|^EQUIPMENT$|^ITEM$|TYPE/OPERATION|OPERATION|^(?:.*/)?NAME$"), ("maker", r"MANUF|\bMFR|\bMAKE\b|BASIS OF DESIGN|VENDOR"), ("model", r"MODEL|CATALOG|PRODUCT"),
        ("room", r"LOCATION|\bROOM\b|\bSPACE\b"), ("by", r"FURN|\bBY\b|SUPPL(?:Y|IED) BY"), ("remarks", r"REMARK|COMMENT|NOTE|SPECIAL"), ("finish", r"FINISH|COLOR"), ("type", r"\bTYPE\b|STYLE|\bFAMILY\b|^ELEV(?:ATION)?\.?$")]
ROLE = [(k, re.compile(rx, re.I)) for k, rx in ROLE]
EXIST = re.compile(r"\bEXIST(?:ING|G|\.)?\b|\bEXT'?G\b|(?<!-)\bEX(?=\.|\b(?!T))\.?|\bEX(?=\.|\b(?![T-]))\.?|\(E\)|\bETR\b|TO REMAIN|\bRELOCATED?\b", re.I)
NEWER = re.compile(r"\bNEW\b|\bREPLACE(?:MENT|D)?\b", re.I)
STAYS = re.compile(r"\b(?:EXIST(?:ING|G|\.)?|EXT'?G|\(E\)) DOORS?(?:[ ,&/+]|\bAND\b|\bFRAMES?\b|\bHARDWARE\b|\bHDWR?\b|\bARE\b|\bIS\b)* ?TO REMAIN\b", re.I)        # not EXISTING FRAME TO REMAIN, which takes a new door
REMAINS = re.compile(r"\W*(?:EXIST(?:ING|G|\.)?|EXT'?G|\(E\)),? ?(?:TO |SHALL )?REMAINS?\W*", re.I)      # all that a remark says
SALV = re.compile(r"SALVAGE|\bRE-?USED?\b|RELOCATE", re.I)
NO_DOOR = re.compile(r"\b(?:CASED|FRAMED|TRIMMED|FINISHED)\s+OPENING|\bOPENING ONLY\b|\bNO DOOR\b", re.I)
IN_FRAME = re.compile(r"\b(?:IN|WITH|W/)?\s*(?:AN?\s+)?(?:HOLLOW METAL|H\.?M\.?|METAL|STEEL)\s+FRAMES?\b", re.I)
OTHERS = re.compile(r"\bBY (?:OWNER|OTHERS|TENANT|LANDLORD)\b|\bN\.?I\.?C\.?\b|NOT IN CONTRACT|OWNER[- ]FURNISHED", re.I)
BLANK = re.compile(r"[-–—.\s_*]*(?:/[-–—.\s_*]*)?|N\.?/?A\.?|NONE|N\.A\.?", re.I)
DOT = "\u25cf"
NOT_HUNG = re.compile(r"SLID|ROLL|OVERHEAD|\bO\.?H\.?D?\b|COIL|FOLD|GRILLE|SECTIONAL|BY-?PASS|POCKET|GATE|BARN|SHUTTER|GARAGE|ELEVATOR|CURTAIN|SIDE ?LI[GT]|OPENING|EXIST|\(E\)|\bSINGLE\b(?!.? ?(?:PANEL|LITE|LIGHT|GLAZ))|\bVERIFY\b", re.I)

FEET = r"(\d{1,2})\s*'\s*(?:-?\s*(\d{1,2}(?:\.\d+)?)?\s*[- ]?\s*(\d{1,2}/\d{1,2})?\s*(?:\"|''|”)?)?"
INCH = r"(\d{1,3}(?:\.\d+)?)\s*[- ]?\s*(\d{1,2}/\d{1,2})?\s*(?:\"|''|”)"


def _frac(t):
    if not t:
        return 0.0
    a, b = t.split("/")
    return float(a) / float(b) if float(b) else 0.0


def length(t):
    """Inches in 3'-0", 7' - 6 1/2", 36" or 36 (a door is never 36 ft); None when it reads as none of them."""
    t = (t or "").replace("’", "'").replace("”", '"').replace("″", '"').replace("′", "'").strip(" ±+/-~")
    m = re.fullmatch(FEET, t)
    if m:
        return int(m[1]) * 12 + float(m[2] or 0) + _frac(m[3])
    m = re.fullmatch(INCH, t)
    if m:
        return float(m[1]) + _frac(m[2])
    m = re.fullmatch(r"(\d{1,2})-(\d{1,2})(?: (\d{1,2}/\d{1,2}))?\"", t)
    if m and int(m[1]) and int(m[2]) < 12:       # 6-8" and 6-9 1/2": the foot mark was lost
        return int(m[1]) * 12.0 + int(m[2]) + _frac(m[3])
    m = re.fullmatch(r"\d{2,3}", t)
    return float(t) if m and 12 <= float(t) <= 144 else None


def size(t):
    """(leaves, width, height, thickness) from one cell, lengths in inches: 2 @ 3'-0" x 7'-0", (2) 3'-0" X 6'-8" X 1 3/4", 3068, PR 3070."""
    t = re.sub(r"\s+", " ", (t or "").replace("×", "x").replace("’", "'").replace("”", '"')).strip(" ±")
    t = re.sub(r"\s*\((?:EACH|EA\.?)\)?$", "", t, flags=re.I)        # 2'-5" (each), for a unit of several sashes
    n = 1
    if m := re.search(r"(?<=['\"]) ?\((?:([2-4])|PR\.?|PAIR)\)$", t, re.I):
        n, t = int(m[1] or 2), t[:m.start()]            # 3'-0" x 7'-0" (2)
    m = re.match(r"(?:\(\s*(\d)\s*\)|\[\s*(\d)\s*\]|(\d)\s*(?:@|-(?=\s*\d\s*'))|(PR\.?|PAIR|DBL\.?)(?: OF)?(?=\s|\d))\s*[-x]?\s*", t, re.I)
    if m:
        n, t = int(m[1] or m[2] or m[3] or 2), t[m.end():]
    elif re.search(r"\b(?:PR|PAIR)\.?$", t, re.I):
        n, t = 2, re.sub(r"\s*\b(?:PR|PAIR)\.?$", "", t, flags=re.I)
    m = re.fullmatch(r"(\d)(\d{1,2})(\d)(\d{1,2})", t)
    if m and len(t) in (4, 5, 6):
        for cut in (2, 3):
            w, h = t[:cut], t[cut:]
            if len(h) in (2, 3) and int(w[1:]) < 12 and int(h[1:]) < 12:
                return n, int(w[0]) * 12.0 + int(w[1:]), int(h[0]) * 12.0 + int(h[1:]), None
    parts = [length(re.sub(r"\b[WH]\b\.?", "", p, flags=re.I).strip()) for p in re.split(r"\s*[xX]\s*", t)]
    if len(parts) >= 2 and parts[0] and parts[1]:
        return n, parts[0], parts[1], parts[2] if len(parts) > 2 else None
    return (n, parts[0], None, None) if len(parts) == 1 and parts[0] else (n, None, None, None)


def pair(t):
    """The widths of both leaves where one box gives them: 3'-0" / 3'-0", 3'-0" & 1'-6". None for anything else (3'-0 1/2")."""
    t = (t or "").replace("’", "'").replace("”", '"')
    for m in re.finditer(r"/|&|\+|,|\bAND\b", t, re.I):
        v = [length(x.strip()) for x in (t[:m.start()], t[m.end():])]
        if all(x and 10 <= x <= 60 for x in v):
            return v
    return None


def metric(t):
    """The same as size() from a cell in millimeters, lengths in inches: 900, 2 100, 1,200 MM, 900 x 2100, (2) 900 x 2100."""
    t = re.sub(r"\s+\d\)$", "", re.sub(r"\s+", " ", (t or "").replace("×", "x")).strip(" ±"))        # 4400 1): a note about it
    n = 1
    m = re.match(r"\((\d)\)\s*|(\d)\s*@\s*", t)
    if m:
        n, t = int(m[1] or m[2]), t[m.end():]
    parts = [re.fullmatch(r"(?:[WH]\.? ?)?(\d{1,3}(?:[ ,]\d{3})+|\d{2,5})(?: ?MM\.?)?(?: ?[WH]\.?)?", x.strip(), re.I) for x in re.split(r"\s*x\s*", t, flags=re.I)]
    v = [int(re.sub(r"\D", "", m[1])) / 25.4 if m else None for m in parts]
    if len(v) > 3 or not v[0] or v[0] < 10:
        return n, None, None, None
    return (n, *(v + [None, None])[:3])


def feet(inches):
    """36.5 -> 3'-0 1/2"."""
    if inches is None:
        return ""
    s = round(inches * 16)
    f, s = divmod(s, 192)
    i, s = divmod(s, 16)
    k = 16
    while s and not s % 2:
        s, k = s // 2, k // 2
    return f"{f}'-{i}{f' {s}/{k}' if s else ''}\""


def _blank(t):
    return not t or bool(BLANK.fullmatch(t.strip()))


def _number(t):
    t = (t or "").replace(",", "").strip(" .")
    m = re.fullmatch(r"\(?(\d{1,4})\)?(?:\s*(?:EA\.?|EACH|TOTAL))?", t, re.I)
    return int(m[1]) if m else None


# ---------------------------------------------------------------- one table
def roles(columns, kind):
    """What each column holds: ["mark", "width", ...], None where it does not matter."""
    names = [re.sub(r"\s+", " ", "/".join([*c["over"], c["name"]])).upper().strip(" :") for c in columns]
    mi = schedtable._mark([(0, 0, 0, 0, c["name"], c["over"]) for c in columns])
    out = []
    old = re.compile(r"(?:EXIST(?:ING)?|EXI?ST|EX|EXT'?G)\.? ?(?:MAT(?:ERIA|')?L?S?|FINISH(?:ES)?)?\.?")
    fresh = {tuple(c["over"]) for c in columns if c["over"] and re.match(r"NEW\b", c["name"].upper().strip())}
    for i, n in enumerate(names):
        own = re.sub(r"\s+", " ", columns[i]["name"]).upper().strip(" :")
        if kind == "finish" and i != mi and tuple(columns[i]["over"]) in fresh and old.fullmatch(own):
            out.append(None)            # FLOOR over EXST MAT'L and NEW MAT'L: what is there already is not bought
            continue
        if " " in own and len(own) <= 9 and own.replace(" ", "") in schedtable.HEADS and any(w not in schedtable.HEADS for w in own.split()):
            n = n[:len(n) - len(own)] + own.replace(" ", "") if n.endswith(own) else n
            own = own.replace(" ", "")      # TYP / E: a heading broken over two lines
        if i == mi and re.fullmatch(r"COUNT|QTY\.?|Q'?TY\.?|QUANTITY", own):
            out.append("qty")           # a list that starts with how many, and gives no marks
        elif i == mi:
            out.append("mark")
        elif not own and re.fullmatch(r"COUNT|QTY\.?|QUANTITY|NO\. REQ'?D", n.strip("/")):
            out.append("qty")           # the heading stands in the row above, over an empty box
        elif kind == "finish":
            out.append(_finish_role(n, own))
        elif kind == "door" and own in ("#", "NO", "NO.") and re.search(r"\bSIZE/[^/]*$", n):
            out.append("leaves")        # DOOR DESCRIPTION over SIZE over #, W, H: how many leaves
        elif kind == "door" and re.search(r"\bGLA(?:ZING|SS)\b|\bVISION\b|\bLOUVERS?\b|\bLITES?\b", n) and re.search(r"\bTYPE\b", own) and any(re.search(r"\bTYP ?E$", m) and not re.search(r"GLA(?:ZING|SS)|FRAME|RATING|VISION|LOUVER|\bLITE", m) for k, m in enumerate(names) if k != i):
            out.append(None)            # the kind of glass or louver in the door, beside the type of the door itself
        elif kind == "door" and own == "CONSTRUCTION TYPE" and any(re.fullmatch(r"(?:DOOR )?MATERIAL", m) for m in names):
            out.append("type")          # Swing, Sliding, Overhead, beside a MATERIAL column
        elif kind == "door" and re.fullmatch(r"(?:DOOR )?MAT\.?", own) and not re.search(r"^FRAME", n):
            out.append("material")
        elif kind == "door" and "FRAME" in n and re.search(r"\b(?:HEAD|JAMB|SILL|THRESHOLD|DEPTH|DETAILS?)\b", own):
            out.append("detail")        # FRAME over HEAD, JAMB and SILL, or FRAME HEAD WIDTH: where to look, not what kind of frame
        elif re.match(r"TOTAL\b", own) and re.search(r"\bMBH\b|\bBTU|\bK?W\b|\bTONS?\b|\bCFM\b|\bGPM\b|\bLBS?\b|\bS\.?F\b|COOL|HEAT|CAPACITY|EVAPORATOR|COIL|LOAD|PRESSURE|\bAIR\b|\bWEIGHT", n):
            out.append(None)            # COOLING (MBH) over TOTAL and SENSIBLE: how much it cools, not how many there are
        elif re.fullmatch(r"WD\.?", own) and "SIZE" in n:
            out.append("width")         # WD is wood anywhere else
        elif re.search(r"\b(?:LAMPS?|LAMPING|BALLASTS?|DRIVERS?|BULBS?|MOTORS?|COMPRESSORS?|NOZZLES?|FILTERS?)\b(?!.*UNIT)", " ".join(columns[i]["over"]), re.I):
            out.append(None)            # how many lamps, not how many fixtures
        else:
            out.append(next((k for k, rx in ROLE if rx.search(own)), None) if not re.search(r"^(?:FRAME|DETAIL)", n) or kind == "window" and n.startswith("FRAME SIZE") else next((k for k, rx in ROLE if rx.search(n)), None))
    return out


def _finish_role(n, own):
    if re.fullmatch(r"(?:(?:FLOOR|ROOM|WALL|CEILING|NET|GROSS|CLG\.?) )?(?:AREA|S\.?F\.?|SQ\.? ?FT\.?|PERIMETER)(?: \(.*\))?", own):
        return None                 # Floor Area beside Floor Finish
    if re.search(r"REMARK|NOTE|COMMENT", n):
        return "remarks"
    if re.search(r"\bBASE\b", n) and not re.search(r"\bHT\b|HEIGHT|HGT|\bH$", own):
        return "base"
    if re.search(r"WAINSCOT", n):
        return "wainscot" if not re.search(r"\bHT\b|HEIGHT", own) else None
    if re.search(r"CEILING|\bCLG\b", n):
        return "ceiling_ht" if re.search(r"\bHT\b|HEIGHT|HGT|ELEV", own) else "ceiling"
    if re.search(r"FLOOR", n) and not re.search(r"LEVEL|\bNO\b", n):
        return "floor"
    if re.search(r"\bWALLS?\b|^(?:NORTH|SOUTH|EAST|WEST|[NSEW]\.?)$|^FINIS", n) and not re.search(r"\bHT\b|HEIGHT", own):
        return "wall"
    if re.search(r"NAME|ROOM|SPACE|LOCATION", own):
        return "room"
    return None


def _join(cells, cols, *want):
    return " ".join(cells[i] for i, r in enumerate(cols) if r in want and not _blank(cells[i]) and cells[i] != DOT)


def _in_mm(table, body, cols):
    """True when the sizes of a door or window schedule are millimeters: 900 and 2 100, where feet and inches would read 3'-0" or 36."""
    at = {k: [x for r in body for i, x in enumerate(r) if cols[i] == k and not _blank(x)] for k in ("width", "height", "size")}
    said = [x for v in at.values() for x in v]
    if not said or any(re.search(r"['\"’”″′]", x) for x in said):
        return False
    w, h = [m[1] for x in at["width"] if (m := metric(x))[1]], [m[1] for x in at["height"] if (m := metric(x))[1]]
    for x in at["size"]:
        m = metric(x)
        if m[1] and m[2]:
            w, h = w + [m[1]], h + [m[2]]
    if not w or not h or min(len(w), len(h)) < .6 * max(len(at["width"]), len(at["height"]), len(at["size"])) / max(1, max(cols.count(k) for k in at)):
        return False
    if any(re.search(r"\d ?MM\b", x, re.I) for x in said) or re.search(r"\(MM\)|\bMM\b|MILLIMET", " ".join([table["title"], *("/".join([*c["over"], c["name"]]) for c in table["columns"])]), re.I):
        return True
    w, h = sorted(w)[len(w) // 2] * 25.4, sorted(h)[len(h) // 2] * 25.4
    return w >= 500 and h >= 1500 if table["kind"] == "door" else w >= 450 and h >= 450 and max(w, h) >= 1200


def _commas(body, i):
    """2, 3, 4, 5 read out of a picture as 2345 or 5 2 3 4: the commas are put back where the other rows show such lists."""
    lists = sum(1 for c in body if re.fullmatch(r"\d{1,2}(?: ?[,.] ?\d{1,2})+", c[i].strip()))
    if lists < 2:
        return
    for c in body:
        said = c[i].strip()
        n = list(said) if re.fullmatch(r"[1-9]{2,7}", said) else said.split() if re.fullmatch(r"\d{1,2}(?: \d{1,2})+", said) else []
        if len(n) >= 3 and len(set(n)) == len(n) and (" " in said or sorted(n) == n) or len(n) == 2 and " " in said:
            c[i] = ", ".join(sorted(n, key=int))


def meaning(table):
    """One schedule as the program keeps it: {kind, title, bbox, picture, columns, entries}, or None when it lists nothing."""
    kind = table["kind"]
    names = [c["name"].upper() for c in table["columns"]]
    if kind == "finish" and not table.get("said") and not any(re.search(r"\bROOM|\bRM\b|SPACE|\bNAME\b|LOCATION", n) for n in names):
        kind = "material"
    if kind == "finish" and not table.get("said") and sum(1 for n in ("/".join([*c["over"], c["name"]]).upper() for c in table["columns"]) if re.search(r"FLOOR|\bFLR\b|BASE|WALL|CEILING|\bCLG\b|NORTH", n + " " + n.replace(" ", ""))) < 2:        # BAS / E: broken over two lines
        kind = "material"
    if kind == "fixture":
        said = " ".join(names) + " " + " ".join(c for r in table["rows"] for c in r.get("cells", ()))
        light = len(re.findall(r"\b(?:LED|LAMPS?|WATTS?|LUMENS?|CCT|RECESSED|TROFFER|SCONCE|DOWNLIGHT)\b", said, re.I))
        kind = "lighting" if light > len(re.findall(r"\b(?:WASTE|VENT|CW|HW|FAUCET|LAVATORY|SINK|CLOSET|URINAL|DRAIN|FLUSH)\b", said, re.I)) else "plumbing"
    if kind == "hardware":
        return None
    cols = roles(table["columns"], kind)
    for k, i in (table.get("set") or {}).items():       # the estimator said which column holds the marks
        cols = [None if c == k else c for c in cols]
        if i is not None:
            cols[i] = k
    if kind == "door":
        table["doubles"] = _doubles(table)
    if kind in ("finish",) and cols.count("room") and "mark" in cols and re.search(r"NAME|LEVEL", names[cols.index("mark")]) and not re.search(r"\bNO|#|NUMBER|\bRM\b", names[cols.index("mark")]):
        cols[cols.index("mark")] = None if "LEVEL" in names[cols.index("mark")] else "room"
    if kind in COUNTED and "mark" in cols and "desc" in cols and re.fullmatch(r"(?:FLOOR|LEVEL|STORY)\.?", names[cols.index("mark")].strip()):
        cols[cols.index("mark")] = None     # the floor it stands on is no mark, and none is given
    body = [r["cells"] for r in table["rows"] if "cells" in r and any(r["cells"])]
    if table.get("picture") and "remarks" in cols:
        _commas(body, cols.index("remarks"))
    if kind in ("door", "window") and "mark" in cols and body:
        mi, ni = cols.index("mark"), next((i for i, n in enumerate(names) if re.fullmatch(r"(?:(?:TYPE )?NAME|TYPE MARK)", n.strip())), None)
        if ni is not None and ni != mi and sum(1 for c in body if size(c[mi])[1]) > .6 * len(body) and sum(1 for c in body if re.fullmatch(r"(?=.*\d)[A-Z]{0,3}-?\d{0,3}[A-Z]?", c[ni].strip())) > .6 * len(body):
            cols[mi], cols[ni] = None if "size" in cols else "size", "mark"         # NAME holds D-04 and TYPE holds 36" x 80"
    if kind == "door":              # WIDTH over LEAF 1 and LEAF 2
        two = [i for i, c in enumerate(table["columns"]) if re.fullmatch(r"(?:(?:LEAF|PANEL|DOOR) ?[12AB]|W ?[12])", c["name"].upper().strip()) and re.search(r"WIDTH", " ".join(c["over"]), re.I)]
        for i, r in enumerate(cols):
            if len(two) > 1 and r == "width" and i not in two and re.search(r"\b(?:TOTAL|OVERALL|OPENING)\b", names[i]):
                cols[i] = None      # W1 | W2 | TOTAL WIDTH: the leaves say it all, and the total is given for pairs only
        if two and "width" not in cols:
            cols[two[0]] = "width"
            for i in two[1:]:
                cols[i] = "second"
        leaf = [i for i, c in enumerate(table["columns"]) if cols[i] == "width" and re.fullmatch(r"(?:LEAF|PANEL|DOOR) ?[12AB] WIDTH", re.sub(r"\s+", " ", c["name"].upper()).strip(" :."))]
        if leaf:                    # the opening has a width of its own, or the first leaf stands for it
            whole = cols.count("width") > len(leaf)
            for k, i in enumerate(leaf):
                cols[i] = ("leaf" if whole else "second") if k else (None if whole else "width")
    if kind == "door" and "height" not in cols and "size" not in cols and (tall := [i for i, n in enumerate(names) if re.fullmatch(r"(?:DOOR )?HEAD (?:HEIGHT|HGT|HT)\.?", re.sub(r"\s+", " ", n).strip())]):
        cols[tall[0]] = "height"    # the only height given: where the head of the door is
    if kind in ("door", "window") and "width" in cols and "height" not in cols and "size" not in cols:
        i = cols.index("width") + 1     # the heading of the heights was not read: the next column under the same SIZE holds lengths too
        over = table["columns"][i - 1]["over"]
        if i < len(cols) and cols[i] is None and over and table["columns"][i]["over"] == over and not names[i].strip():
            said = [r[i] for r in body if not _blank(r[i])]
            if said and sum(1 for x in said if size(x)[1]) > .6 * len(said):
                cols[i] = "height"
        elif i < len(cols) and cols[i] is None and table.get("picture") and not re.search(r"DEPTH|SILL|HEAD|RAIL", names[i]):
            said = [x for r in body if not _blank(x := re.sub(r"^[|_\s]+|[|_\s]+$", "", r[i]))]
            if said and sum(1 for x in said if re.search(r"['\"]", x) and size(x)[1]) > .6 * len(said):
                cols[i] = "height"      # H EIGHT came out of the picture as eat
    if kind in ("door", "window") and not {"width", "height", "size"} & set(cols):
        both = ["/".join([*c["over"], c["name"]]).upper() for c in table["columns"]]
        for k in ("WIDTH", "HEIGHT"):       # FRAME SIZE over WIDTH and HEIGHT, and no other size: that of the unit as it is bought
            i = next((i for i, n in enumerate(both) if re.search(r"FRAME SIZE.*\b" + k, n)), None)
            if i is not None:
                cols[i] = k.lower()
        far = lambda i: [x for r in body if not _blank(x := re.sub(r"^[|_\s]+|[|_\s]+$", "", r[i]))]
        long_ = lambda i: len(v := far(i)) >= max(2, .6 * len(body)) and sum(1 for x in v if re.search(r"['\"]", x) and size(x)[1]) >= .7 * len(v)
        two = [i for i in range(len(cols) - 1) if cols[i] != "mark" and cols[i + 1] != "mark" and not schedtable._headword(names[i]) and long_(i) and long_(i + 1)] if "width" not in cols else []
        if len(two) == 1:           # headings that were not made out over two columns of lengths: how wide, then how high
            cols[two[0]], cols[two[0] + 1], table["sized"] = "width", "height", True
    if kind in ("door", "window") and body and not any(read_ for r in body for i, k in enumerate(cols) if k in ("width", "height", "size") for read_ in [size(r[i])[1]] if read_):
        for i, k in enumerate(cols):        # 36" x 80" stands under TYPE, and the columns for the size, if any, are empty
            said = [r[i] for r in body if not _blank(r[i])]
            if k in ("type", "desc", None) and len(said) >= .5 * len(body) and sum(1 for x in said if size(x)[2] and re.search(r"['\"]", x)) >= .6 * len(said):
                cols = [None if r in ("width", "height", "size") else r for r in cols]
                cols[i] = "size"
                break
    if kind in ("door", "window") and body and "size" not in cols and "width" in cols and re.search(r"ROUGH|\bR\.? ?O\b", "/".join([*table["columns"][cols.index("width")]["over"], names[cols.index("width")]]), re.I):
        for i, k in enumerate(cols):        # CALLOUT 2'6"x3'6" beside the rough opening: the window itself
            said = [r[i] for r in body if not _blank(r[i])] if k in ("type", "desc", None) else []
            if len(said) >= .6 * len(body) and sum(1 for x in said if size(x)[2] and re.search(r"['\"]", x)) >= .6 * len(said):
                cols[i], table["nominal"] = "size", True
                break
    table["gives"] = {i: ("sets" if re.search(r"INSTALL", " ".join(c["over"]), re.I) else "gives") for i, c in enumerate(table["columns"])
                      if schedtable.OWNER.search(" ".join(c["over"])) and re.fullmatch(r"(?:OWNER|TENANT|LANDLORD|GOV(?:ERNMEN)?'?T\.?|OTHERS)", names[i].strip(" .:"))}
    if table.get("picture"):        # what is left of a column line is no lettering
        for r in table["rows"]:
            if "cells" in r:
                r["cells"] = [re.sub(r"^[|_\s]+|[|_\s]+$", "", x) for x in r["cells"]]
    if "mark" in cols:
        mi, own = cols.index("mark"), [r["cells"] for r in table["rows"] if "cells" in r and not _blank(r["cells"][cols.index("mark")])]
        if mi and cols[mi - 1] is None and not names[mi - 1].strip() and len(own) >= 3:       # W- | 1.0: the letters every mark starts with, in a narrow column of their own
            lead = {c[mi - 1].strip() for c in own}
            if len(lead) == 1 and re.fullmatch(r"[A-Z]{1,4} ?-", next(iter(lead))) and not any(re.match(r"[A-Z]{1,4} ?-", c[mi].strip()) for c in own):
                for c in own:
                    c[mi], c[mi - 1] = c[mi - 1].strip().replace(" ", "") + c[mi].strip().replace(" ", ""), ""
        _whole_marks([r["cells"] for r in table["rows"] if "cells" in r], cols.index("mark"), names)
    if kind != "finish" and "mark" in cols:         # a symbol drawn beside its letter leaves the SYMBOL column empty: LABEL or TYPE after it holds the mark
        mi = cols.index("mark")
        if re.match(r"SYMBOL", names[mi].strip()) and mi + 1 < len(names) and re.fullmatch(r"LABEL|TAG|MARK|TYPE|ID|CALLOUT|DESIGNATION", names[mi + 1].strip(" .:")) and body \
                and all(_blank(c[mi]) for c in body) and sum(1 for c in body if re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,7}", c[mi + 1].strip())) >= .8 * len(body):
            cols[mi], cols[mi + 1] = None, "mark"
    if kind in ("door", "window") and "mark" in cols and "room" not in cols:       # 104 over EQUIPMENT ROOM in one box: the number is the mark, the name says where
        mi, two = cols.index("mark"), re.compile(r"((?=\S*\d)[A-Z]{0,2}-?\d{1,4}(?:[.-]?[A-Z0-9]{1,2})?) ((?=.*[A-Z]{3})[A-Z(][^'\"]*)", re.I)
        got = [(c, m) for c in body for m in [two.fullmatch(c[mi].strip())] if m]
        if len(got) >= max(2, .7 * len(body)):
            for c, m in got:
                c[mi] = m[1]
                c.append(m[2])
            for c in (r["cells"] for r in table["rows"] if "cells" in r):
                c += [""] * (len(cols) + 1 - len(c))
            cols.append("room")
            names.append("ROOM NAME")
            table["columns"].append({"name": "ROOM NAME", "over": []})
    table["mm"] = kind in ("door", "window") and _in_mm(table, body, cols)
    if kind == "door":              # N, E and R under no heading: new, existing, relocated; the first such column is that of the door
        for i, k in enumerate(cols):
            said = [r[i].strip().upper() for r in body if r[i].strip()]
            if k is None and not names[i].strip() and len(said) >= max(3, .8 * len(body)) and set(said) <= set(schedtable.STATES) and any(x[0] == "E" for x in said) and len(set(said)) > 1:
                cols[i] = "status_code"
                break
    entries, group = [], ""
    for r in table["rows"]:
        if "group" in r:
            group = "" if re.search(r"TOTAL|NOTES?\b", r["group"], re.I) else r["group"][:60]
            m = re.search(r"\bGRAND TOTAL:?\s*(\d+)", r["group"], re.I)
            if m:
                table["total"] = int(m[1])
            continue
        if kind != "finish" and _heads_rows(r["cells"], cols, table["rows"]):
            group = _join(r["cells"], cols, "mark")[:60]
            continue
        filled = [x for x in r["cells"] if not _blank(x)]
        if not entries and len(filled) >= 2 and all(w in schedtable.HEADS for x in filled for w in x.upper().split()):
            continue                # the headings once more, under a title of their own
        if kind in ("equipment", "plumbing") and len(filled) == 1 and not re.search(r"\d", filled[0]) and schedtable.kind_of(filled[0]) == kind:
            group = filled[0][:60]
            continue                # INDOOR UNITS across the table: a name for the rows below
        if kind == "material" and len(cols) == 2 and len(filled) == 1 and re.fullmatch(r"(?:FLOORS?|WALLS?|BASES?|WALL BASE|CEILINGS?|MILLWORK|PAINT|DOORS?)(?: FINISH(?:ES)?)?", filled[0].strip(" :"), re.I):
            group = filled[0][:60]
            continue
        if kind == "material" and len(cols) > 2 and "mark" in cols and len(filled) == 1 and _blank(r["cells"][cols.index("mark")]) and not re.search(r"\d", filled[0]) and len(filled[0].split()) <= 3:
            group = filled[0][:60]
            continue                # FLOORING, WALLS, WALL BASE alone on a row of a finish list: a name for the rows below
        if kind == "finish":        # N, E, S and W drawn as one box: the finish is that of all four walls
            for i, j, said in r.get("joined") or ():
                run = range(i, j + 1)
                if said and all(cols[k] == "wall" for k in run):
                    r["cells"] = [said if k in run else x for k, x in enumerate(r["cells"])]
                    r["spill"] = [k for k in r["spill"] if k not in run]
        e = _entry(r, cols, kind, table)
        if e:
            e["group"] = group
            entries += _several(e) if kind in ("equipment", "plumbing") else [e]
    if not entries:
        return None
    if table.get("picture"):
        _tidy_marks(entries, table["title"])
        if kind == "finish":
            _tidy_rooms(entries)
            _tidy_codes(entries)
    out = {"kind": kind, "title": table["title"], "bbox": table["bbox"], "picture": bool(table.get("picture")), "entries": entries,
           "columns": ["/".join([*c["over"], c["name"]]) for c in table["columns"]], "has_qty": "qty" in cols}
    if table.get("total"):
        out["total"] = table["total"]
    if table.get("chart"):
        out["chart"] = True
    if table.get("left"):
        out["left"] = table["left"]
    return out


def _several(e):
    """UH-1 & UH-2 on one line are two units; AHU-1, HP-1 are the two halves of one. What a tag drawn in the mark box says besides its mark goes."""
    m = re.fullmatch(r"([A-Z]{1,5}-?\d{1,3}[A-Z]?) (?:CFM(?: SIZE)?|SIZE|NOTES?:?|\d+ ?[xX] ?\d+)", e["mark"])
    if m:
        e["mark"] = m[1]
    said = re.findall(r"([A-Z]{1,5})(-?\d{1,3}[A-Z]?)\b", e["mark"])
    if len(said) < 2 or e["qty"] is not None or len({a for a, _ in said}) > 1 or len(set(said)) < len(said) or re.sub(r"[A-Z]{1,5}-?\d{1,3}[A-Z]?\b|AND|[\s,&/]", "", e["mark"]):
        return [e]
    return [{**e, "mark": a + b, "flags": list(e["flags"])} for a, b in said]


def _heads_rows(c, cols, rows):
    """A plain word alone in the mark column, over rows that are filled in, names the rows below it: FLOORING, PAINT."""
    if [i for i, x in enumerate(c) if not _blank(x)] != [cols.index("mark") if "mark" in cols else -1]:
        return False
    if not re.fullmatch(r"[A-Z][A-Z &/]{3,}", _join(c, cols, "mark").strip(" :"), re.I):
        return False
    return sum(1 for r in rows if sum(1 for x in r.get("cells", ()) if not _blank(x)) >= 3) >= 2


def _whole_marks(cells, i, names):
    """Marks printed in two columns are put together: FL | 01 is FL-01, and W- | 01 under one heading is W-01."""
    if len(cells) < 2:
        return
    one, nxt, before = [c[i].strip() for c in cells], [c[i + 1].strip() if i + 1 < len(c) else "" for c in cells], [c[i - 1].strip() if i else "" for c in cells]
    if i and re.fullmatch(r"ABB?REV\w*", names[i - 1].strip(" .:")):         # ABBREV. | CODE: PT | 2a is PT-2A; a letter or two may be off in a picture
        if sum(1 for b, m in zip(before, one) if re.fullmatch(r"[A-Z]{1,4}", b, re.I) and re.fullmatch(r"\d{1,3}[A-Z]?", m, re.I)) >= .7 * len(cells):
            for c, b, m in zip(cells, before, one):
                b, m = re.sub(r"\W", "", b).upper(), m.split(" ")[0].upper()
                if re.fullmatch(r"[A-Z]{1,4}", b) and re.fullmatch(r"\d{1,3}[A-Z]?", m):
                    c[i] = f"{b}-{m}"
    elif i + 1 < len(names) and re.search(r"#|\bNO\b|\bNUMBER\b", names[i + 1]) and not re.search(r"MODEL|CATALOG|PART", names[i + 1]) and all(re.fullmatch(r"[A-Z]{1,4}", m) for m in one if m) \
            and sum(1 for n in nxt if re.fullmatch(r"\d{1,3}[A-Z]?", n)) >= .9 * len(nxt):
        for c in cells:
            if c[i].strip() and re.fullmatch(r"\d{1,3}[A-Z]?", c[i + 1].strip()):
                c[i] = f"{c[i].strip()}-{c[i + 1].strip()}"
    elif i and (not names[i - 1].strip(" /") and len(set(before)) == 1 or re.search(r"\bTYPE\b|\bCODE\b|\bGROUP\b", names[i - 1])) and all(re.fullmatch(r"[A-Z]{1,4}-?", b) for b in before) and all(re.fullmatch(r"\d{1,3}[A-Z]?", m) for m in one if m):
        for c, b in zip(cells, before):
            if c[i].strip():
                c[i] = f"{b.rstrip('-')}-{c[i].strip()}"


def _tidy_marks(entries, title=""):
    """P1 read as PI beside P2 and P3: the letter is put back to the figure it looks like, and the row says so."""
    for e in entries:               # EF-I04 is EF-104
        m = re.fullmatch(r"([A-Za-z]{1,4}-)([\dIlioO]{2,4})", e["mark"])
        if m and re.search(r"\d", m[2]):
            t = m[1].upper() + re.sub(r"[Ili]", "1", re.sub(r"[oO]", "0", m[2]))
            if t != e["mark"]:
                e["flags"].append(f"The mark was read as {e['mark']} and taken as {t}.")
                e["mark"] = t
    short = next(iter(re.findall(r"\(([A-Z]{2,5})\)", title)), "")
    for e in entries:               # ELECTRIC UNIT HEATER (EUH) SCHEDULE: EWH-1 is EUH-1
        m = re.fullmatch(r"([A-Z]{1,6})(-\d{1,3}[A-Z]?)", e["mark"])
        if m and short and m[1] != short and len(short) > 2 and _one_off(m[1], short):
            e["flags"].append(f"The mark was read as {e['mark']} and taken as {short + m[2]}.")
            e["mark"] = short + m[2]
    for e in entries:               # CH2 below CH-1 is CH-2
        m = re.fullmatch(r"([A-Z]{2,5})(\d{1,3}[A-Z]?)", e["mark"])
        if m and sum(1 for o in entries if re.fullmatch(m[1] + r"-\d{1,3}[A-Z]?", o["mark"])) >= 1 and not any(o["mark"] == f"{m[1]}-{m[2]}" for o in entries):
            e["mark"] = f"{m[1]}-{m[2]}"
    good = [e["mark"] for e in entries if re.fullmatch(r"[A-Z]{1,3}-?\d{1,2}[A-Z]?", e["mark"])]
    stems = Counter(m[1] for m in (re.fullmatch(r"([A-Z]{1,5}-)\d{1,3}[A-Z]?", e["mark"]) for e in entries) if m)
    for e in entries:               # EWH-3 between EUH-2 and EUH-4 is EUH-3, and We-1 is WC-1
        m = re.fullmatch(r"([A-Za-z]{1,6}-)(\d{1,3}[A-Z]?)", e["mark"])
        if not m:
            continue
        near = [k for k, n in stems.items() if n >= 3 and n >= .5 * len(entries) and k != m[1] and k + m[2] not in good and _one_off(k, m[1].upper())]
        t = near[0] + m[2] if near and stems[m[1]] < 2 else re.sub(r"(?<=[A-Z])e(?=-)", "C", e["mark"]).upper()
        if t != e["mark"]:
            e["flags"].append(f"The mark was read as {e['mark']} and taken as {t}.")
            e["mark"] = t
    for e in entries:               # AG beside A3 and A4 is A6
        m = re.fullmatch(r"([A-Z])([GSBZ])([A-Z]?)", e["mark"])
        if m and sum(1 for g in good if re.fullmatch(m[1] + r"\d" + ("[A-Z]" if m[3] else ""), g)) >= 2 and not any(re.fullmatch(m[1] + "[A-Z]", o["mark"]) for o in entries if o["mark"][:2] != e["mark"][:2]):
            t = m[1] + m[2].translate(str.maketrans("GSBZ", "6582")) + m[3]
            e["flags"].append(f"The mark was read as {e['mark']} and taken as {t}.")
            e["mark"] = t
    for e in entries:
        m = re.fullmatch(r"([A-Z]{1,3}?)(-?)([IlOoSB])", e["mark"])
        if m and good:
            t = m[1] + m[2] + m[3].translate(str.maketrans("IlOoSB", "110058"))
            if t not in good and sum(1 for g in good if g.startswith(m[1] + m[2])) >= 1:
                e["flags"].append(f"The mark was read as {e['mark']} and taken as {t}.")
                e["mark"] = t


def _one_off(a, b):
    """Whether two short words differ by one letter: changed, added or left out."""
    if len(a) == len(b):
        return sum(1 for x, y in zip(a, b) if x != y) == 1
    a, b = sorted((a, b), key=len)
    return len(b) - len(a) == 1 and any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def _tidy_rooms(entries):
    """Room numbers in a table read from a picture: lO1 and 2I1 among 104, 106 and 303 are 101 and 211."""
    said = [e["mark"] for e in entries]
    sure = [m for m in said if re.fullmatch(r"\d{2,4}[A-Z]?", m)]
    if len(sure) < .5 * len(said):
        return
    long_ = Counter(len(m) for m in sure).most_common(1)[0][0]
    for e in entries:
        m = re.sub(r"[lI|]", "1", re.sub(r"[oO]", "0", e["mark"]))
        if m != e["mark"] and m.isdigit() and len(m) == long_ and m not in said:
            e["mark"] = m


def _tidy_codes(entries):
    """Finish codes in a table read from a picture: wi and FI beside W1 and F2 are W1 and F1."""
    said = [t for e in entries for x in (e["floor"], e["base"], e["ceiling"], *e["walls"]) for t in re.split(r"[\s/,]+", x) if t]
    if sum(1 for t in said if re.fullmatch(r"[A-Za-z]{1,2}-?\d{1,2}", t)) < .4 * len(said):
        return

    def fix(t):
        m = re.fullmatch(r"([A-Za-z]{1,2}|8)(-?)([\diltI|]{1,2})", t)
        return ("B" if m[1] == "8" else m[1].upper()) + m[2] + re.sub(r"[iltI|]", "1", m[3]) if m else t

    for e in entries:
        for k in ("floor", "base", "ceiling"):
            e[k] = re.sub(r"[^\s/,]+", lambda m: fix(m[0]), e[k])
        for k in ("walls", "bases"):
            if e.get(k):
                e[k] = [re.sub(r"[^\s/,]+", lambda m: fix(m[0]), x) for x in e[k]]


SIDES = r"(?:NORTH|SOUTH|EAST|WEST|N|S|E|W)\.?"


def _wall_boxes(c, cols, columns):
    """What each wall of a room gets, one entry to a wall, so that every wall counts for the same."""
    out, done = [], set()
    for i, x in enumerate(cols):
        if x != "wall" or i in done:
            continue
        over, own = columns[i]["over"], columns[i]["name"].upper().strip(" .:")
        run = [k for k, r in enumerate(cols) if r == "wall" and columns[k]["over"] == over] if over else [i]
        if len(run) == 2 and re.fullmatch(SIDES + r"|(?:(?:NORTH|SOUTH|EAST|WEST) )?WALL ?#?[A-Z0-9]?", over[-1].upper().strip()) and len({columns[k]["name"].upper().strip() for k in run}) == 2:
            done |= set(run)            # NORTH over MATERIAL and FINISH: what the wall is made of, and what goes on it
            said = [c[k] for k in run if not _blank(c[k])]
            on = [c[k] for k in run if not _blank(c[k]) and re.search(r"FIN", columns[k]["name"], re.I)]
            if on and re.search(r"\d", on[0]) or len(set(said)) < 2:
                said = on or said[:1]
            out += [" ".join(said)] if said else []
            continue
        if _blank(c[i]):
            continue
        many = c[i].split()
        if len(many) > 1 and len(many) == len(own.split()) and all(re.fullmatch(SIDES, w) for w in own.split()):
            out += [w for w in many if not _blank(w)]       # four walls whose lines were lost: NORTH EAST SOUTH WEST over W1 W1 W2 W1
            continue
        out.append(c[i])
    return out


def _entry(r, cols, kind, table):
    c = r["cells"]
    g = lambda *w: _join(c, cols, *w)
    mark = g("mark").strip(" :.,;_|'\"")
    raw = " ".join(x for x in c if not _blank(x) and x != DOT)
    if not raw or len(raw) < 2 or (schedtable.TITLE.search(mark) and kind != "finish"):
        return None
    if re.search(r"\bNOT USED\b|^\W*(?:OMIT(?:TED)?|DELETED|VOID|SPARE)\W*$", " ".join(x for i, x in enumerate(c) if cols[i] != "mark"), re.I):
        return None
    if not mark and kind != "finish" and not re.search(r"[A-Z]{3}", raw, re.I):       # an empty line that shows only 0 W and 277 V
        return None
    flags = []
    m = re.fullmatch(r"([A-Z]{1,4}-?\d{1,2}[A-Z]?)\s+[A-Z][A-Z /&-]{3,}", mark) if kind == "material" else None
    if m:                           # the name set under the code in the same box (C-1 over CARPET TILE): the code is the mark
        mark = m[1]
    called = ""
    if r.get("named") and kind in ("plumbing", "lighting", "accessory", "equipment"):      # WATER CLOSET over WC-1: the code is the mark, the name goes before the description
        called, mark = r["named"]
    e = {"mark": mark[:24], "cells": c, "at": [round(r["y0"], 1), round(r["y1"], 1)]}
    if kind == "finish":
        e.update({k: g(k) for k in ("room", "floor", "base", "wainscot", "ceiling", "ceiling_ht", "remarks")})
        own = table["columns"][cols.index("mark")]["name"].upper() if "mark" in cols else ""
        if not e["room"] and re.search(r"\bNAME\b", own) and re.search(r"\b(?:NOS?|NUMBER|NUM)\b|#", own):       # ROOM NUMBER & NAME over one box: 104 STUDENT TOILET
            m = re.match(r"([\w|.-]*\d[\w|.-]*)\s+(\S.*)" if not table.get("picture") else r"([\dlI|oOSTB.,-]{2,6})\s+(\S.*)", mark)
            if m:
                mark, e["room"] = m[1].strip(".,-"), m[2]
                e["mark"] = mark
        e["walls"] = _wall_boxes(c, cols, table["columns"])
        for role, k, n in (("wall", "walls", "sides"), ("base", "bases", "base_sides")):       # a box for each wall: a dash is a wall that gets none
            at = [i for i, x in enumerate(cols) if x == role]
            if len(at) < 3 or not all(re.fullmatch(SIDES + r"(?: ?(?:WALL|BASE))?", table["columns"][i]["name"].upper().strip(" :")) for i in at):
                continue
            if role == "base":
                e["bases"] = [c[i] for i in at if not _blank(c[i])]
                e["base"] = " / ".join(dict.fromkeys(e["bases"]))
            many = sum(1 for i in at if c[i].strip())
            if many > len(e[k]) > 0:
                e[n] = many
        if not (e["room"] or mark) or not (e["floor"] or e["base"] or e["walls"] or e["ceiling"]):
            return None
        e["desc"], e["qty"], e["material"] = e["room"], None, ""
    else:
        desc = g("desc") or g("material" if kind == "material" else "type") if kind != "door" else " ".join(x for x in (g("room"), g("type"), g("remarks")) if x)
        if called and not (desc or "").upper().startswith(called.upper()):
            desc = f"{called}: {desc}" if desc else called
        e.update(desc=(desc or raw)[:200] if kind != "door" else raw[:200], material=g("material"), qty=None, room=g("room"), remarks=g("remarks")[:300], maker=g("maker")[:80], model=g("model")[:80])
        if kind == "door":
            e.update(type=g("type"), frame=g("frame", "frame_mat"), frame_mat=g("frame_mat"), rating=g("rating"), hardware=g("hardware"))
        if not mark:
            flags.append("The row has no mark that could be read.")
        q = g("qty")
        if q:
            e["qty"] = _number(q)
            if e["qty"] is None:
                flags.append(f"The count reads \"{q[:30]}\", which is not one number.")
    if kind in ("door", "window"):
        _sized(e, c, cols, kind, flags, table)
    if kind != "material":
        e["status"] = _status(c, cols, kind, raw, r.get("phase", ""))
        if e["status"] == "salvaged":
            flags.append("The row speaks of a salvaged or reused item, so it is left out. Pick New if it is bought.")
    if kind == "door" and NO_DOOR.search(raw):
        e["status"] = "opening"
    if kind == "door" and e["status"] == "new" and GIVEN.search(g("remarks")):
        flags.append("Its remarks say that the door is furnished by someone else: check whether it is yours.")
    if kind in ("plumbing", "lighting", "accessory", "equipment") and (OTHERS.search(raw) or re.fullmatch(r"OWNER|TENANT|LANDLORD|SB|OWN\.?", g("by").split(" ")[0] if g("by") else "", re.I)):
        e["others"] = True
        flags.append("Furnished by others: only the labor may be yours.")
    ticked = {k for i, k in (table.get("gives") or {}).items() if not _blank(c[i])}
    if "gives" in ticked and kind != "material" and not e.get("others"):
        e["others"] = True
        if "sets" in ticked and e.get("status") == "new":
            e["status"] = "existing"
            flags.append("The owner furnishes it and sets it, so it is left out. Pick New if it is yours.")
        else:
            flags.append("Furnished by the owner: only the labor may be yours.")
    if table.get("untitled") and kind != "item":
        flags.append(f"The table has no title that could be read. Its headings read like {KINDS[kind].lower()}.")
    if r["spill"] and not table.get("picture"):
        where = [table["columns"][i]["name"] for i in r["spill"] if cols[i] in ("mark", "qty", "width", "height", "size", "floor", "base", "wall", "ceiling")]
        if where:
            flags.append(f"Lettering runs over the line at {', '.join(where[:3]).title()}.")
    if r.get("struck") and not table.get("picture"):
        flags.append("A line is drawn through this row on the sheet, so it may be struck out: check whether it still counts.")
    if r.get("twice") and not table.get("picture"):
        flags.append("Words are printed over each other in this row, so an old figure may stand under the new one: check it against the sheet.")
    if r.get("unsure"):
        flags.append("The mark is hard to make out: it was read differently each time.")
    if r.get("told"):
        flags.append("Its mark could not be read and was told from the marks above and under it.")
    if table.get("footless") and e.get("w"):
        flags.append("The foot marks are lost in this picture: 26 was read as 2'-6\", so check the size.")
    if table.get("picture"):
        flags.append("Read from a picture: check it against the sheet.")
    elif r["guessed"] and table["ruled"]:
        flags.append("No line parts this row from the next, so they were parted by their marks.")
    e["flags"] = flags
    return e


def _clear(t):
    """A size read from a picture with its usual slips undone: T'-0" is 7'-0", and 3-0" or 3.0" has lost its foot mark."""
    t = re.sub(r"^\W*7?[T?](?='? ?-? ?\d)", "7", t.strip())
    t = re.sub(r"^[{\[(|](?=\d'? ?-)", "1", t)
    return re.sub(r"^(\d{1,2}) ?[-.] ?(1[01]|\d)(?= ?\"$)", r"\1'-\2", t)


def _sized(e, c, cols, kind, flags, table):
    if table.get("picture") and not table.get("mm"):
        c = [_clear(x) if r in ("width", "height") else x for x, r in zip(c, cols)]
    if not table.get("mm"):         # 3-0 by 7-0, with no foot and inch marks at all
        dash = lambda x: re.sub(r"(?<![\d'-])(\d{1,2})-(1[01]|\d)(?=$| ?[xX] ?\d)", r"\1'-\2" + '"', x.strip())
        c = [dash(x) if r in ("width", "height") or r == "size" and re.fullmatch(r"\d{1,2}-\d{1,2} ?[xX] ?\d{1,2}-\d{1,2}(?: ?[xX].*)?", x.strip()) else x for x, r in zip(c, cols)]
    read = metric if table.get("mm") else size
    name = lambda i: "/".join([*table["columns"][i]["over"], table["columns"][i]["name"]])
    rough = lambda i: bool(re.search(r"ROUGH|\bR\.?O\b|MASONRY|\bM\.?O\b", name(i), re.I))
    g = lambda *w: _join(c, cols, *w)
    said = {k: g(k) for k in ("size", "width", "height")}
    for k in said:
        if cols.count(k) > 1:       # the door and its rough opening, say: the first that reads as a size
            i = next((i for i in sorted((i for i, r in enumerate(cols) if r == k), key=rough) if read(c[i])[1]), None)
            if i is not None:
                said[k] = c[i]
                if rough(i) and k != "height":
                    flags.append(f"Only the rough opening gives a size, so the {kind} itself is smaller.")
    raw, wide, high = said["size"], said["width"], said["height"]
    if table.get("nominal") and read(raw)[2]:
        off = [(a, b) for a, b in ((read(raw)[1], read(wide)[1]), (read(raw)[2], read(high)[1])) if a and b and abs(a - b) > 6]
        if off:
            flags.append(f"Its size and its rough opening do not fit each other ({feet(off[0][0])} and {feet(off[0][1])}): check the sheet.")
        wide = high = ""            # its own size is given, so the rough opening beside it is not needed
    if wide and cols.count("width") == 1 and "size" not in cols and rough(cols.index("width")):
        flags.append(f"Only the rough opening gives a size, so the {kind} itself is smaller.")
    n = 1
    w = h = t = None
    if raw:
        n, w, h, t = read(raw)
    if wide:
        both = None if table.get("mm") or kind != "door" else pair(wide)
        k, w2, h2, t2 = read(wide) if not both else (2, sum(both) / 2, None, None)
        if both and abs(both[0] - both[1]) > .5:
            flags.append(f"Two leaves of different widths: {feet(both[0])} and {feet(both[1])}.")
        n, w, h = max(n, k), w2 or w, h2 or h
    if high:
        h = read(high)[1] or h
    m = 2 if re.match(r"(?:DBL|DOUBLE|PR|PAIR)\b", g("leaves"), re.I) else _number(g("leaves"))
    n = max(n, m if m and m <= 8 else 1)
    w2 = read(g("second"))[1]
    if w2 and n == 1:               # a second leaf with a width of its own
        n = 2
        if w and abs(w2 - w) > .5:
            flags.append(f"Two leaves of different widths: {feet(w)} and {feet(w2)}.")
            w = (w + w2) / 2
    if w and n == 1 and kind == "door" and any(r in ("width", "leaves") and len(v := [read(x)[1] for x in c[i].split("/")]) == 2 and all(v) and abs(sum(v) - w) < 1 for i, r in enumerate(cols)):
        n = 2                       # 3'-0" / 3'-0" beside a width of 6'-0"
    if read(g("leaf"))[1]:          # the second leaf of a pair whose whole width is given
        n = max(n, 2)
    if g("thick"):
        t = (read(g("thick"))[1] if table.get("mm") else length(g("thick"))) or t
    if kind == "door" and n == 1 and re.search(r"\b(?:PAIR|DOUBLE DOORS?|DOORS? ?[-–,] ?DOUBLE|PR\.)", " ".join(c), re.I):
        n = 2
        flags.append("Read as a pair of doors from its notes.")
    if kind == "door" and n == 1 and w and 44 <= w <= 97 and g("type").strip().upper() in table.get("doubles", ()) and not NOT_HUNG.search(" ".join(c)) and not (m == 1 and g("leaves")):
        n = 2
        w = w / 2 if w < 60 else w
        flags.append(f"Read as a pair: type {g('type').strip()} is the double of type {table['doubles'][g('type').strip().upper()]}.")
    if kind == "door" and n == 1 and w and h and 78 <= h < 120 and 59 <= w <= 97 and not NOT_HUNG.search(" ".join(c)) and not (m == 1 and g("leaves")):
        n = 2
        flags.append(f"A door {feet(w)} wide was read as a pair: no single leaf is that wide.")
    if kind == "door" and w and h and h >= 144 and w <= 120 and h > 1.5 * w and re.search(r"GARAGE|OVERHEAD|ROLL|SECTIONAL", " ".join(c), re.I):
        w, h = h, w
        flags.append(f"Its height stands first on the sheet: read as {feet(w)} wide by {feet(h)} high.")
    if kind == "door" and n == 2 and w and 60 <= w <= 96:       # no leaf is that wide: the width of the pair was given
        w = w / 2
    if kind == "door" and not (w or h) and not said["size"] and not said["width"] and not said["height"] and any(x in cols for x in ("size", "width", "height")):
        two = [x for x in re.findall(r"\d{1,2}'(?: ?-? ?\d{1,2}\")? ?[xX] ?\d{1,2}'(?: ?-? ?\d{1,2}\")?", g("remarks")) if size(x)[2]]
        if len(two) == 1:           # 9' x 10' GARAGE DOOR among the remarks, and the boxes for the size left empty
            _, w, h, _ = read(two[0]) if not table.get("mm") else size(two[0])
            flags.append(f"Its size, {feet(w)} x {feet(h)}, was taken from the remarks.")
    if w and re.search(r"\(EA(?:CH|\.)?\)?\s*$", wide or raw, re.I):
        flags.append(f"The size given, {feet(w)} wide, is that of each sash and not of the whole unit.")
    if w and table.get("sized"):
        flags.append("The headings over its size could not be read; the first length was taken for the width.")
    e.update(leaves=n, w=w, h=h, thick=t)
    said = " ".join(x for x in (raw, wide, high) if x)
    old = bool(EXIST.search(said)) or bool(re.search(r"SEE|VERIFY|V\.?I\.?F|MATCH|VARIES", said, re.I))
    if any(x in cols for x in ("size", "width", "height")):
        if not (w and h):
            if not old or not EXIST.search(said):
                flags.append(f"The size could not be read{f' from {said[:40]!r}' if said else ': the cell is empty'}.")
        elif kind == "door" and (not 18 <= w <= 240 or not 60 <= h <= 240):
            flags.append(f"{feet(w)} x {feet(h)} is an odd size for a door: check it.")
        elif kind == "window" and (not 10 <= w <= 360 or not 8 <= h <= 240):
            flags.append(f"{feet(w)} x {feet(h)} is an odd size for a window: check it.")


def _status(c, cols, kind, raw, phase=""):
    """new, existing or salvaged."""
    at = {r: c[i] for i, r in enumerate(cols) if r in ("status_new", "status_old", "status_salv")}
    if at:
        tick = {k: not _blank(v) for k, v in at.items()}
        if sum(tick.values()) == 1:
            return {"status_new": "new", "status_old": "existing", "status_salv": "salvaged"}[next(k for k, v in tick.items() if v)]
    if "status_code" in cols and (code := c[cols.index("status_code")].strip().upper()[:1]):
        return {"N": "new", "E": "existing", "R": "salvaged"}.get(code, "new")
    if phase:
        return "existing" if EXIST.search(phase) and not NEWER.search(phase) else "new"
    if kind == "door":
        core = [c[i] for i, r in enumerate(cols) if r in ("type", "material", "size", "width", "height") and not _blank(c[i])]
        note = " ".join(c[i] for i, r in enumerate(cols) if r == "remarks")
        if (STAYS.search(note) or REMAINS.fullmatch(note)) and not NEWER.search(raw):
            return "existing"
        if any(EXIST.search(x) for x in core):
            return "salvaged" if SALV.search(raw) else "existing"
        return "new"
    if kind == "finish":
        return "new"
    head = " ".join(c[i] for i, r in enumerate(cols) if r in ("desc", "type", "maker", "model", "material"))
    own = c[cols.index("mark")] if "mark" in cols else ""
    if REMAINS.fullmatch(" ".join(c[i] for i, r in enumerate(cols) if r == "remarks")) and not NEWER.search(raw):
        return "existing"
    if EXIST.search(own) or EXIST.search(head) and not NEWER.search(raw):
        return "salvaged" if SALV.search(raw) else "existing"
    return "new"


def read(page, words, drawings, td=None, scanned=False, drawn=False):
    """Every schedule on a sheet, with what its rows mean."""
    stood = None if scanned or drawn else _restood(page, words)
    if stood:
        page, words, drawings, back = stood
        out = read(page, words, drawings, td)
        for m in out:
            at = m["bbox"]
            m["bbox"] = back(at)
            for e in m["entries"]:
                b = back([at[0], e["at"][0], at[2], e["at"][1]])
                e["at"] = [b[1], b[3]]
        return out
    out = []
    for t in [p for t in schedpic.tables(page, words, drawings, td, scanned, drawn) for p in _parted(t)]:
        names = [c["name"].upper().strip() for c in t["columns"]]
        phase = next((i for i, n in enumerate(names) if n in ("PHASE", "PHASE CREATED")), None)
        for r in t["rows"]:                 # a phase column says new or existing in words
            if "cells" in r and phase is not None:
                r["phase"] = r["cells"][phase]
        if t["kind"] == "door":
            _by_drawing(t, words)
            _by_note(t, words)
        if t["kind"] == "finish":
            _by_star(t, words)
        m = meaning(t)
        if m:
            out.append(m)
    return out


def _doubles(t):
    """Door types that come in ones and twos: DF beside SF (double and single flush), DV beside V. {the double: its single}"""
    cols = roles(t["columns"], "door")
    if "type" not in cols:
        return {}
    has = {r["cells"][cols.index("type")].strip().upper() for r in t["rows"] if r.get("cells")}
    codes = [x for x in has if re.fullmatch(r"D[A-Z]{1,2}", x)]
    sure = {x: y for x in codes for y in (x[1:], "S" + x[1:]) if y in has}
    return {x: sure.get(x, "S" + x[1:]) for x in codes} if any(y[0] == "S" for y in sure.values()) else sure


def _by_drawing(t, words):
    """The drawings of the door types say what a letter stands for: E over a door drawn in sections, SECTIONAL DOOR under it. Put with the letter of
    each wide door, so that a door that rolls or lifts isn't taken for a pair."""
    cols = roles(t["columns"], "door")
    if "type" not in cols:
        return
    i, b, known = cols.index("type"), t["bbox"], {}
    free = [w for w in words if not (b[0] < w[0] < b[2] and b[1] < w[1] < b[3])]
    lifts = [w for w in free if re.fullmatch(r"SECTIONAL|OVERHEAD|COILING|ROLL(?:ING|-?UP)", w[4], re.I) and any(re.fullmatch(r"DOORS?", o[4], re.I) and abs(o[0] - w[0]) < 90 and abs(o[1] - w[1]) < 1.8 * (w[3] - w[1]) for o in free)]
    for w in lifts:
        mid, high = (w[0] + w[2]) / 2, w[3] - w[1]
        over = [o for o in free if re.fullmatch(r"[A-Z]{1,2}-?\d{0,2}|\d{1,2}", o[4]) and abs((o[0] + o[2]) / 2 - mid) < 8 * high and 2 * high < w[1] - o[3] < 30 * high and o[3] - o[1] > .9 * high]
        if over:
            known[max(over, key=lambda o: o[3])[4]] = w[4].upper()       # the letter nearest above the words
    for r in t["rows"]:
        c = r.get("cells")
        if c and c[i].strip() in known and (m := re.search(r"\b(\d{1,2}) ?['\u2019]", " ".join(x for x, q in zip(c, cols) if q in ("size", "width")))) and int(m[1]) >= 6 and not NOT_HUNG.search(" ".join(c)):
            c[i] = f"{c[i].strip()} {known[c[i].strip()]}"


NUMBERS = re.compile(r"\(?\d{1,2}\)?(?:\s*[,;&/ ]\s*\(?\d{1,2}\)?)*(?:\s*\(\d EA\.?\))?\.?")
OPENS = re.compile(r"\b(?:SECTIONAL|OVERHEAD|COILING|ROLL(?:ING|-?UP)|SLIDING|POCKET|BI-?FOLD(?:ING)?|FOLDING|BI-?PARTING|BY-?PASS|BARN|GARAGE)\b(?: [A-Z&/-]+){0,3}? (?:DOOR|GRILLE|SHUTTER)S?\b(?! (?:STOP|HOLD|CLOSER|OPERATOR|TRACK|HARDWARE))|\bPAIR OF (?:[A-Z]+ ){0,3}DOORS\b", re.I)
GIVEN = re.compile(r"\bDOORS?(?:,? (?:AND|&) (?:DOOR )?FRAMES?)?(?: (?:IS|ARE|TO BE|SHALL BE))? (?:PROVIDED|FURNISHED|SUPPLIED)(?: (?:AND|&) INSTALLED)? BY (?!(?:THE )?(?:DOOR|GENERAL|G\.?C\b|CONTRACTOR))|\bDOORS?(?: (?:AND|&) FRAMES?)? BY (?:OWNER|OTHERS|TENANT|LANDLORD)\b", re.I)


def _notes(b, name, words, most):
    """The numbered notes that the numbers in a table's last column point to: {3: INSULATED SECTIONAL GARAGE DOOR}. They stand outside the table (b is its
    box) under a heading of their own, REMARKS or DOOR NOTES; the list that has all the numbers and stands nearest is taken."""
    lines = [ln for ln in schedtable._lines(words) if not (b[0] < (ln[0] + ln[2]) / 2 < b[2] and b[1] < (ln[1] + ln[3]) / 2 < b[3])]
    lists = []
    for h in lines:
        if not re.fullmatch(r"(?:(?:DOORS?|FRAMES?|WINDOWS?|OPENINGS?|HARDWARE|SCHEDULE|KEY(?:ED)?|AND|&) ?)*(?:REMARKS?|(?:KEY)?NOTES?|COMMENTS?) ?:?(?: ?[-:] ?(?:DOORS?|DOOR SCHEDULE) ?:?)?", h[4].strip(), re.I):
            continue
        tall, got, last, at = h[3] - h[1], {}, h[3], None
        for ln in sorted((q for q in lines if q[1] > h[3] - 2 and q[0] < h[2] + 60 and q[2] > h[0] - 60), key=lambda q: (round(q[1] / 3), q[0])):
            if ln[1] - last > 4 * tall:
                break
            m = re.fullmatch(r"\(?0?(\d{1,2})(?:[.):]+|(?= {0,3}$))\s*(.*)", ln[4].strip())
            if m and int(m[1]) == len(got) + 1 and (at is None or abs(ln[0] - at) < 12):
                got[int(m[1])], at = m[2], ln[0]
            elif got and at - 2 < ln[0] < at + 90 and not m:
                got[len(got)] = f"{got[len(got)]} {ln[4].strip()}".strip()
            else:
                continue
            last = ln[3]
        if len(got) >= most >= 1:
            away = max(0, h[1] - b[3], b[1] - h[1]) + max(0, h[0] - b[2], b[0] - h[2])
            lists.append((not re.search(r"\bDOOR", h[4], re.I), name.split("/")[-1].strip().upper().rstrip("S") not in h[4].upper(), away, got))
    return min(lists, key=lambda q: q[:3])[3] if lists else {}


def _by_note(t, words):
    """3, 13, 23 under REMARKS: what a note says of the door itself is put with the number, so that INSULATED SECTIONAL GARAGE DOOR isn't taken for a pair."""
    cols = roles(t["columns"], "door")
    i = next((i for i in reversed(range(len(cols))) if cols[i] == "remarks"), None)
    rows = [r for r in t["rows"] if r.get("cells")]
    if i is None or not (told := {k: [int(x) for x in re.findall(r"\d{1,2}", re.sub(r"\(\d EA\.?\)", "", r["cells"][i]))] for k, r in enumerate(rows) if NUMBERS.fullmatch(r["cells"][i].strip())}):
        return
    notes = _notes(t["bbox"], t["columns"][i]["name"], words, max(n for v in told.values() for n in v))
    notes = {n: re.sub(r"\s+", " ", x).strip(" .")[:120] for n, x in notes.items()}
    for k, v in told.items():
        said = [f"{n} = {notes[n]}" for n in filter(None, (next((n for n in v if x.search(notes.get(n, ""))), None) for x in (OPENS, GIVEN, STAYS)))]
        if said:
            rows[k]["cells"][i] += f" ({'; '.join(said)})"
        if not rows[k].get("phase") and any(REMAINS.fullmatch(notes.get(n, "")) for n in v) and not NEWER.search(" ".join(rows[k]["cells"])):
            rows[k]["phase"] = "EXISTING"


def _by_star(t, words):
    """RT* in a finish schedule with * EXISTING TO REMAIN under it: that finish stays, and is not bought. What any other star says goes to the remarks."""
    code = re.compile(r"([A-Z][A-Z0-9 ./-]{0,9}?) ?(\*{1,3})")
    rows = [r for r in t["rows"] if r.get("cells")]
    used = {m[2] for r in rows for x in r["cells"] if (m := code.fullmatch(x.strip()))}
    if not used:
        return
    x0, y0, x1, y1 = t["bbox"]
    low = max((r["y1"] for r in rows if any(code.fullmatch(x.strip()) for x in r["cells"])), default=y1)
    under = [ln for ln in schedtable._lines(words) if low - 2 < ln[1] < y1 + 220 and x0 - 20 < ln[0] < x1]
    stars = [(ln, re.match(r"(\*{1,3})(?: ?[-=:])? ?(.*)", ln[4].strip())) for ln in under if re.match(r"\*{1,3}(?!\*)(?:$|[ =:-]|[A-Z])", ln[4].strip())]
    notes, mid = {m[1]: [(ln[1], m[2])] if m[2] else [] for ln, m in stars}, lambda ln: (ln[1] + ln[3]) / 2
    for ln in under:                # the words beside a star, over and under it where they take two lines
        near = min((s for s in stars if not s[1][2] and 0 < ln[0] - s[0][2] < 260 and abs(mid(ln) - mid(s[0])) < 1.3 * (ln[3] - ln[1])), key=lambda s: abs(mid(ln) - mid(s[0])), default=None)
        if near:
            notes[near[1][1]].append((ln[1], ln[4].strip()))
    notes = {k: " ".join(x for _, x in sorted(v)) for k, v in notes.items()}
    stay = {k for k in used if re.search(r"\b(?:EXIST\w*\.?|\(E\)) ?(?:FINISH(?:ES)? )?(?:TO |SHALL )?REMAIN", notes.get(k, ""), re.I)}
    last = next((i for i, c in enumerate(t["columns"]) if re.search(r"REMARK|NOTE|COMMENT", c["name"], re.I)), None)
    for r in rows:
        said = []
        for i, x in enumerate(r["cells"]):
            m = code.fullmatch(x.strip())
            if m and notes.get(m[2]):
                r["cells"][i] = f"EXISTING {m[1]}" if m[2] in stay else m[1]
                if m[2] not in said:
                    said.append(m[2])
        if said and last is not None:
            r["cells"][last] = "; ".join(filter(None, [r["cells"][last].strip(), *(f"{k} {notes[k][:110]}" for k in said)]))


def _parted(t):
    """A table read on into the next one, which stands under it with headings of its own: [the table, the next one]."""
    names = {re.sub(r"\W+", " ", c["name"]).strip().upper() for c in t["columns"]}
    for k, r in enumerate(t["rows"]):
        said = [x.strip() for x in r.get("cells") or () if not _blank(x)]
        if k < 2 or len(t["rows"]) - k < 3 or len(said) < 3 or any(re.search(r"\d", x) for x in said) or not all(w.strip(".,:()") in schedtable.HEADS for x in said for w in x.upper().split()) \
                or sum(1 for x in said if re.sub(r"\W+", " ", x).strip().upper() in names) > .5 * len(said):
            continue
        heads = [re.sub(r"^[|_\s]+|[|_\s]+$", "", x) for x in r["cells"]]
        live = [i for i, x in enumerate(heads) if x or any(q.get("cells") and not _blank(q["cells"][i]) for q in t["rows"][k + 1:])]
        kind = schedtable.kind_by_heads([heads[i] for i in live]) or "material"
        b, cut = t["bbox"], r["y0"]
        under = {**t, "title": "", "kind": kind, "bbox": [b[0], cut, b[2], b[3]], "top": r["y1"], "columns": [{"name": heads[i], "over": []} for i in live], "edges": None,
                 "rows": [{**q, "cells": [q["cells"][i] for i in live], "spill": [], "joined": []} if q.get("cells") else q for q in t["rows"][k + 1:]]}
        return [{**t, "rows": t["rows"][:k], "bbox": [b[0], b[1], b[2], cut]}, under]
    return [t]


def _restood(page, words):
    """A sheet printed far below its size, or whose lettering all lies on its side, set up again at full size and level: (page, words, drawings,
    and what takes a box back to the sheet as it is); None for a sheet that needs neither."""
    long = [w for w in words if len(w[4]) > 3]
    if len(long) < 60:
        return None
    side = [w for w in long if w[3] - w[1] > 1.5 * (w[2] - w[0])]
    across = sorted((w[0] + w[2]) / 2 for w in side)
    lies = len(side) > .7 * len(long) and across[int(.9 * len(side))] - across[len(side) // 10] > .3 * page.rect.width     # not only the title block
    high = sorted((w[2] - w[0] if lies else w[3] - w[1]) for w in (side if lies else long))[len(side if lies else long) // 2]
    f = 1.0 if high >= 5 else min(4.0, 8 / max(high, 1))
    if f == 1 and not lies:
        return None
    W, H = page.rect.width, page.rect.height
    turn = 0
    if lies:                        # up the sheet or down it: by the order of the letters in a line
        up = down = 0
        for a, b in zip(words, words[1:]):
            if a[5:7] == b[5:7]:
                up, down = up + (b[1] < a[1]), down + (b[1] > a[1])
        turn = 90 if up >= down else 270
    doc = pymupdf.open()
    new = doc.new_page(width=(H if lies else W) * f, height=(W if lies else H) * f)
    new.show_pdf_page(new.rect, page.parent, page.number, rotate=-turn)
    new._own_doc = doc
    if turn == 90:                  # it read upward
        to = lambda x, y: (H - y, x)
        fro = lambda x, y: (y, H - x)
    elif turn == 270:
        to = lambda x, y: (y, W - x)
        fro = lambda x, y: (W - y, x)
    else:
        to = fro = lambda x, y: (x, y)

    def box(b, how, k):
        p, q = how(b[0], b[1]), how(b[2], b[3])
        return [round(v * k, 2) for v in (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]))]
    return new, [(*box(w, to, f), *w[4:]) for w in words], new.get_drawings(), lambda b: box([v / f for v in b], fro, 1)


# ---------------------------------------------------------------- the whole set
def live(p):
    return [s for s in p.get("sheets") or [] if s.get("kind") == "drawing" and not s.get("superseded_by")]


VIEW = re.compile(r"\b(?:PLANS?|ELEVATIONS?|DETAILS?|SECTIONS?|DIAGRAMS?|RISERS?|ISOMETRICS?|SCHEMATICS?|LAYOUT)\b")
FLOW = re.compile(r"\b(?:DIAGRAMS?|RISERS?|ISOMETRICS?|SCHEMATICS?)\b")


def _risers(s, words):
    """A test of whether a point is on a riser or a diagram, by the title under each view of the sheet; None when no view is titled so."""
    lines = schedtable._lines(words)
    if not lines or not s.get("w"):
        return None
    common = sorted(ln[3] - ln[1] for ln in lines)[len(lines) // 2]
    named = [ln for ln in lines if ln[3] - ln[1] > 1.35 * common and len(ln[4]) < 70 and ln[2] < .88 * s["w"] and VIEW.search(ln[4].upper()) and not re.search(r"\bNOTES?\b|:\s*$|LEGEND", ln[4], re.I)]
    if not any(FLOW.search(ln[4].upper()) for ln in named):
        return None

    def on(x, y):
        below = [(ln[1] - y + .6 * max(0, ln[0] - x, x - ln[2]), ln) for ln in named if ln[1] > y - 2]
        return bool(below) and bool(FLOW.search(min(below)[1][4].upper()))
    return on


def _tags(marks, words, boxes, on_riser):
    """How often each mark stands on a sheet by itself, outside the schedules and the risers. One letter is too common to count."""
    want, out = {m for m in marks if len(m) >= 2}, Counter()
    for w in words if want else ():
        t = w[4].strip(".,;:()[]")
        if t in want and not any(b[0] <= w[0] <= b[2] and b[1] <= w[1] <= b[3] for b in boxes) and not (on_riser and on_riser((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)):
            out[t] += 1
    return out


def _letters(marks, words, boxes, on_riser):
    """{mark: how many} for marks of one letter on a plan of the trade itself. The tags of a plan are lettered in one size, so only letters of
    that size count: the size of the schedule's longer marks where they are on the sheet, else the size most of the letters have. Nothing when
    letters that are no marks are as common in that size, for then they mean something else."""
    ones = {m for m in marks if len(m) == 1 and m.isalpha()}
    if not ones:
        return Counter()
    high = lambda w: max(w[2] - w[0], w[3] - w[1]) if len(w[4]) == 1 else min(w[2] - w[0], w[3] - w[1])
    free = lambda w: not any(b[0] <= w[0] <= b[2] and b[1] <= w[1] <= b[3] for b in boxes) and not (on_riser and on_riser((w[0] + w[2]) / 2, (w[1] + w[3]) / 2))
    rows = defaultdict(list)
    for w in words:
        rows[int((w[1] + w[3]) / 2 // 8)].append(w)

    def in_text(w):             # A in A NEW DOOR, or T in a title set wide
        cy, h = (w[1] + w[3]) / 2, w[3] - w[1]
        return any(v is not w and (len(v[4]) > 2 and v[4].isalpha() or len(v[4]) == 1 and v[4].isalpha() and abs(v[0] - w[0]) < 1.6 * h) and abs((v[1] + v[3]) / 2 - cy) < .3 * h and max(v[0] - w[2], w[0] - v[2]) < .7 * h
                   and abs((v[3] - v[1]) - h) < .15 * h for k in (-1, 0, 1) for v in rows.get(int(cy // 8) + k, ()))
    single = [w for w in words if len(w[4]) == 1 and w[4].isalpha() and w[4].isupper() and free(w) and not in_text(w)]
    longer = Counter(round(high(w) * 2) for w in words if len(w[4]) > 1 and w[4] in marks and free(w))
    sizes = Counter(round(high(w) * 2) for w in single if w[4] in ones)
    if not sizes:
        return Counter()
    size, n = (longer or sizes).most_common(1)[0]
    if n < 3:
        size = sizes.most_common(1)[0][0]
    mine = [w[4] for w in single if abs(high(w) * 2 - size) <= 1.2]
    out = Counter(t for t in mine if t in ones)
    if sum(out.values()) < .75 * len(mine) or len(out) < 2 and not longer and sum(out.values()) < 5:
        return Counter()
    return out


def settle(sheets, words_by_sheet):
    """After every sheet is read: the marks counted on the plans, schedules printed twice, and marks used twice."""
    use = [s for s in sheets if s.get("kind") == "drawing"]
    for s in use:
        for sch in s["schedules"]:
            sch.pop("repeat_of", None)
    words_by_sheet = {k: schedtable.tidied(v) for k, v in words_by_sheet.items()}       # a tag printed twice to look bold is one tag
    risers = {s["id"]: _risers(s, words_by_sheet.get(s["id"], ())) for s in use}
    sorts = {s["id"]: _sort(s, () if risers[s["id"]] else words_by_sheet.get(s["id"], ())) for s in use}
    for s in use:
        for sch in s["schedules"]:
            marks = [e["mark"] for e in sch["entries"] if e["mark"]]
            tot, seen = Counter(), defaultdict(list)
            if sch["kind"] in COUNTED:
                for s2 in use:
                    at = words_by_sheet.get(s2["id"], ()), [x["bbox"] for x in s2["schedules"]], risers[s2["id"]]
                    own = sch["kind"] == "lighting" and sorts[s2["id"]].startswith("ceiling plan") or sch["kind"] == "plumbing" and "plan" in sorts[s2["id"]] and _own(s2, "plumbing")
                    for k, v in {**_tags(marks, *at), **(_letters(marks, *at) if own else {})}.items():
                        tot[k] += v
                        seen[k].append((s2.get("sheet_no") or s2["id"], v, sorts[s2["id"]]))
            for e in sch["entries"]:
                e["count_on_plans"] = tot.get(e["mark"], 0)
                e["seen_on"] = seen.get(e["mark"], [])
    done = []
    for s in use:
        for sch in s["schedules"]:
            marks = {(e["mark"], e.get("desc", "")[:20]) for e in sch["entries"]}
            for lab, kind, old in done:
                if kind == sch["kind"] and len(marks & old) >= .8 * len(marks):
                    sch["repeat_of"] = lab
                    break
            else:
                done.append((s.get("sheet_no") or s["id"], sch["kind"], marks))


def _tag(e):
    """The number a room of the finish schedule goes by on the plans: its own, or the one its name ends with (OFFICE 209)."""
    if re.search(r"\d", e["mark"]):
        return e["mark"].upper()
    m = re.search(r"(?:^|\s|#)([A-Z]?\d+(?:\.\d+)?[A-Z]?)$", (e.get("room") or "").upper().strip())
    return m[1] if m else ""


def _said(name, tag=""):
    return [w for w in re.sub(r"[^A-Z0-9. ]", " ", (name or "").upper()).split() if w != tag and len(w) > 1]


def number_rooms(sheets, words_by_sheet):
    """Gives each measured room the number of the finish schedule printed inside it. A door tag can carry the same number, so where
    a room holds several, the one beside the room's name is taken."""
    from roomsense import _inside
    want = defaultdict(list)
    for s in sheets:
        for sch in s.get("schedules") or []:
            for e in sch["entries"] if sch["kind"] == "finish" else ():
                if _tag(e):
                    want[_tag(e)].append(set(_said(e.get("room"), _tag(e))))
    for s in sheets if want else ():
        rooms = (s.get("spaces") or {}).get("rooms") or []
        if not rooms:
            continue
        boxes = [x["bbox"] for x in s["schedules"]]
        W = [((w[0] + w[2]) / 2, (w[1] + w[3]) / 2, w[4].strip(".,:;()[]#").upper(), w[3] - w[1]) for w in words_by_sheet.get(s["id"], ())]
        at = [a for a in W if a[2] in want and not any(b[0] <= a[0] <= b[2] and b[1] <= a[1] <= b[3] for b in boxes)]
        for r in rooms:
            got = {}
            for x, y, t, h in at:
                if _inside(r["ring"], x, y):
                    by = {w for a, b, w, _ in W if abs(a - x) < 9 * h and abs(b - y) < 4.5 * h}
                    got[t] = max(got.get(t, 0), max((len(n & by) / len(n) for n in want[t] if n), default=0))
            best = max(got.values(), default=0)
            top = [t for t, v in got.items() if v == best]
            if len(top) == 1 and (best >= .5 or len(got) == 1):
                r["number"] = top[0]


def _sort(s, words):
    """What a sheet shows, as far as counting tags goes: a floor or ceiling plan first of all."""
    t = f"{s.get('title') or ''} {' '.join(s.get('plans') or [])}".upper()
    for k, rx in (("demolition", r"DEMO"), ("enlarged", r"ENLARGED|LARGE SCALE|PARTIAL"), ("ceiling plan", r"CEILING|\bRCP\b|LIGHTING.*PLAN"), ("roof plan", r"ROOF.*PLAN"), ("plan", r"\bPLANS?\b"),
                  ("elevation", r"ELEVATION"), ("detail", r"DETAIL|SECTION|SCHEDULE|NOTES|LEGEND|SPECIFICATION|INDEX|COVER|SYMBOL"), ("riser", r"RISER|DIAGRAM|ISOMETRIC")):
        if re.search(rx, t):
            break
    else:
        k = "sheet"
    if k != "riser" and any(w[4].upper().strip(".,:") in ("RISER", "RISERS", "ISOMETRIC", "SCHEMATIC", "DIAGRAM") for w in words):
        k += " with a riser"
    return k


HOME = {"plumbing": r"P|MP|PL", "lighting": r"E|EL|L|LT", "equipment": r"M|H|E|P|MP|ME|Q|FS|K", "door": r"A|AD|I|ID", "window": r"A|AD|I|ID", "accessory": r"A|AD|I|ID|P", "item": r"[A-Z]+"}
OWN_PLAN = {"plumbing": "plumbing plan", "lighting": "lighting or ceiling plan", "equipment": "plan of its own trade", "door": "floor plan", "window": "floor plan", "accessory": "floor plan", "item": "floor plan"}


def _own(s, kind):
    m = re.match(r"(?:\d+-)?([A-Z]+)", s.get("sheet_no") or "")
    return bool(m and re.fullmatch(HOME[kind], m[1]))


def _plans(seen, kind, mark=""):
    """(count, reason to doubt it): how often a mark stands on the plans. The same item is drawn on several kinds of sheet (the architect's
    plan, the plumber's plan, an enlarged plan, a riser), so the kinds are counted apart and the largest is taken, plans before the rest."""
    by, riser = defaultdict(int), defaultdict(int)
    for lab, n, sort in seen:
        k = ((re.match(r"(?:\d+-)?([A-Z]+)", lab) or ["", lab])[1], sort.replace(" with a riser", ""))
        by[k] += n
        if sort.endswith("riser") and n > 1:
            riser[k] += n
    if not by:
        return 0, ""
    # a D1 on the architect's plan is a door type, on the lighting plan a fixture: the trade's own sheets come first
    own = {k: v for k, v in by.items() if re.fullmatch(HOME[kind], k[0]) or kind == "lighting" and k[1] == "ceiling plan"}
    plans = {k: v for k, v in (own or by).items() if k[1].endswith("plan")} or ({k: v for k, v in own.items() if k[1] == "sheet"})
    use = plans or own or by
    k = max(use, key=lambda q: (use[q], not riser[q]))
    if riser[k]:
        return use[k], "The tags are on a sheet that also has a riser diagram, so some may be counted twice."
    if kind == "lighting" and own and not re.fullmatch(HOME[kind], k[0]) and len(mark) < 3:
        return use[k], f"The tags were found on the architect's ceiling plans, where {mark} may mean something else."
    return use[k], "" if own and plans else f"The tags were found on {', '.join(dict.fromkeys(x[0] for x in seen if x[0]))[:60]}, not on a {OWN_PLAN[kind]}: check the count."


def rows(p):
    """Every schedule row of the project with its quantity settled: [{key, kind, sheet, sid, mark, desc, qty, unit, how, sure, flags, ...}]."""
    said = p.get("schedule_says") or {}
    out = []
    for s in live(p):
        lab = s.get("sheet_no") or s["id"]
        for si, sch in enumerate(s.get("schedules") or []):
            kind = sch["kind"]
            if kind not in COUNTED or sch.get("repeat_of") or not sch.get("entries"):
                continue
            E = sch["entries"]
            twice = Counter(e["mark"] for e in E if e["mark"])
            tags = [_plans(e.get("seen_on") or [], kind, e["mark"]) for e in E]
            on = [t[0] for t in tags]
            types = kind in ("door", "window") and _types(E, on, sch)
            found = sum(1 for n in on if n) >= .6 * len(E) and len(E) > 2
            nth = Counter()
            for e, (n, doubt) in zip(E, tags):
                nth[e["mark"]] += 1
                key = f"{lab}|{kind}|{e['mark']}|{nth[e['mark']]}"
                flags = list(e.get("flags") or [])
                if e.get("qty") is not None:
                    q, how = e["qty"], "the schedule's own count"
                elif kind in ("door", "window") and not types:
                    q, how = 1, "one for each row"
                    if found and not n and len(e["mark"]) > 1:
                        flags.append(f"{e['mark']} was not found on the plans.")
                elif n and nth[e["mark"]] > 1:
                    q, how = 0, f"its {n} tags are counted on the first {e['mark']} row"
                elif n:
                    q, how = n, f"{n} tag{'s' if n != 1 else ''} on the plans"
                    if doubt:
                        flags.append(doubt)
                    if len(e["mark"]) == 1:
                        flags.append(f"{e['mark']} is a single letter, counted by the size of its lettering: check the count.")
                    if n > 60:
                        flags.append("So many tags may be other lettering: check the count.")
                else:
                    q, how = 0, "no count found"
                    flags.append("The schedule gives no count and the mark was not found on the plans." if len(e["mark"]) != 1 else f"The schedule gives no count, and the letter {e['mark']} could not be told from other lettering on the plans.")
                if e["mark"] and twice[e["mark"]] > 1 and not (kind == "door" and e.get("qty") is not None):
                    flags.append(f"{e['mark']} is on the schedule {twice[e['mark']]} times.")
                if e.get("qty") is not None and n and found and kind not in ("door",) and abs(n - e["qty"]) > max(1, .2 * e["qty"]) and len(e["mark"]) > 1:
                    flags.append(f"The schedule says {e['qty']}, but {n} tags were found on the plans.")
                if e.get("status") in ("existing", "opening"):         # nothing is bought for it, so there is nothing to settle
                    flags = []
                r = {"key": key, "kind": kind, "sheet": lab, "sid": s["id"], "page": s.get("page"), "schedule": si, "mark": e["mark"], "desc": e["desc"], "qty": q, "unit": "EA", "how": how,
                     "status": e.get("status") or "new", "flags": flags, "sure": not flags, "cells": e.get("cells") or [], "columns": sch.get("columns") or []}
                for k in ("w", "h", "leaves", "thick", "material", "type", "frame", "frame_mat", "rating", "hardware", "remarks", "room", "maker", "model", "others"):
                    if e.get(k) not in (None, ""):
                        r[k] = e[k]
                mine = said.get(key)
                if mine:
                    if mine.get("qty") is not None:
                        r.update(qty=mine["qty"], read=q, how="typed by you")
                    if mine.get("status"):
                        r["status"] = mine["status"]
                    r["sure"], r["checked"] = True, True
                r["counts"] = r["status"] == "new" and bool(r["qty"])
                out.append(r)
    return out


def _types(E, on, sch):
    """Whether the rows of a door or window schedule are kinds (A, B, C) and not single openings (101, 102)."""
    marks = [e["mark"] for e in E if e["mark"]]
    if sch.get("total") and sch["total"] == len(E):
        return False
    if not marks:
        return False
    roomy = sum(1 for m in marks if re.fullmatch(r"[A-Z]?-?\d{2,4}(?:[-.]?[A-Z0-9]{1,2})?|[A-Z]\d{2,3}[A-Z]?|S\d{1,2}", m))
    if roomy >= .5 * len(marks):
        return False
    return sch["kind"] == "window" or sum(1 for n in on if n > 1) >= .4 * len(marks) or all(re.fullmatch(r"[A-Z]{1,2}\d?", m) for m in marks)


def groups(p, R=None):
    """Quantities gathered from the rows: doors by size, material and frame; fixtures by mark. New work only."""
    R = rows(p) if R is None else R
    by = {}
    for r in R:
        if not r["counts"]:
            continue
        if r["kind"] in ("door", "window"):
            label = " x ".join(x for x in (feet(r.get("w")), feet(r.get("h"))) if x) or "size not read"
            what = [f"{r['leaves']} leaves" if r.get("leaves", 1) > 1 else "", (r.get("material") or r.get("type") or "")[:40].upper(), f"{r['frame_mat'].upper()[:20]} frame" if r.get("frame_mat") else "",
                    f"{r['rating']} rated" if not _blank(r.get("rating") or "") else ""]
            k = (r["kind"], label, ", ".join(x for x in what if x))
        else:
            k = (r["kind"], r["mark"], r["desc"][:120])
        g = by.setdefault(k, {"kind": k[0], "name": k[1], "desc": k[2], "qty": 0, "unit": "EA", "unsure": 0, "marks": [], "sheets": []})
        g["qty"] += r["qty"]
        g["unsure"] += 0 if r["sure"] else r["qty"]
        g["marks"].append(r["mark"])
        if r["sheet"] not in g["sheets"]:
            g["sheets"].append(r["sheet"])
    return sorted(by.values(), key=lambda g: (list(KINDS).index(g["kind"]), -g["qty"] if g["kind"] in ("door", "window") else 0))


def counts(p):
    """{"door"|"window"|"plumbing"|"lighting"|"accessory"|"equipment": {"new", "unsure", "existing", "sheets"}} from the schedules, kinds with
    a schedule only. new counts every new item, unsure says how many of them carry a flag nobody has settled yet."""
    out = {}
    for r in rows(p):
        g = out.setdefault(r["kind"], {"new": 0, "unsure": 0, "existing": 0, "sheets": []})
        if r["counts"]:
            g["new"] += r["qty"]
            g["unsure"] += 0 if r["sure"] else r["qty"]
        elif r["status"] == "existing":
            g["existing"] += r["qty"]
        if r["sheet"] not in g["sheets"]:
            g["sheets"].append(r["sheet"])
    return out


# ---------------------------------------------------------------- room finishes
LEFT_AS_IS = re.compile(r"(?:ALL )?(?:EXIST(?:ING|\.)?(?: FINISH(?:ES)?)?(?: TO REMAIN)?|E\.?T\.?R\.?|NO (?:NEW )?(?:WORK|FINISH(?:ES)?)|NOT IN (?:CONTRACT|SCOPE)|N\.?I\.?C\.?)\.?", re.I)
NOT_WORK = re.compile(r"(?:EXI\w*ING|EXIST\w*|EX\.?|E\.?T\.?R\.?|UNFIN\w*|EXST\.?|NONE|N/?A|N\.A\.|OPEN(?: TO .*)?|EXPOSED.*|\(E\).*|[-–—.\s]*|EXISTING .*|NO WORK|MATCH EXIST\w*)", re.I)
SURFACE = {"floor": ("Floor", "SF"), "base": ("Base", "LF"), "wall": ("Walls", "SF"), "wainscot": ("Wainscot", "LF"), "ceiling": ("Ceiling", "SF")}
WALL_FT = 9.0


def materials(p):
    """{code: what it is} from the finish legends."""
    out = {}
    for sch in sorted((x for s in live(p) for x in s.get("schedules") or [] if x["kind"] == "material"), key=lambda x: "EXTERIOR" in (x.get("title") or "").upper()):
        for e in sch["entries"]:    # PT-1 on the brick outside comes after PT-1 in the rooms
            m = e["mark"].upper().replace(" ", "")
            if m and re.search(r"[A-Z]", m):
                out.setdefault(m, e["desc"][:90])
    return out


def _codes(t):
    return [x for x in (y.strip(" .") for y in re.split(r"\s*(?:/|,|&|;|\+|\bAND\b|\bOR\b)\s*", t.upper())) if x]


def _measured(p):
    """The rooms measured on the plans: [(sheet, id, words of the name, number, SF, perimeter)]."""
    out = []
    for s in live(p):
        for r in (s.get("spaces") or {}).get("rooms") or []:
            n = (r.get("name") or "").upper()
            if (n or r.get("number")) and not r.get("repeat_of"):
                out.append({"sheet": s.get("sheet_no") or s["id"], "id": f"{s['id']}:{r['id']}", "name": n, "sf": float(r["sf"]), "lf": float(r.get("perimeter_ft") or 0), "number": str(r.get("number") or "").upper()})
    return out


def _room(e, plan, taken):
    """The measured room of a finish row: by its number, else by a name only one room has."""
    num, name = _tag(e), _said(e.get("room"), _tag(e))
    if num:
        hit = [r for r in plan if r["number"] == num or re.search(rf"(?<![A-Z0-9]){re.escape(num)}(?![A-Z0-9])", r["name"])]
        if len(hit) > 1 and name:
            hit = [r for r in hit if set(name) & set(_said(r["name"]))] or hit
        if hit:         # the same room on several sheets: the first
            return hit[0], ""
    if name:
        hit = [r for r in plan if _said(r["name"]) == name and r["id"] not in taken]
        if len(hit) == 1:
            return hit[0], ""
        if len(hit) > 1:
            return None, "several rooms on the plans have this name"
    return None, "its size was not measured on the plans"


def finishes(p):
    """{"rooms": [...], "totals": [{surface, code, desc, unit, qty, rooms, open, flags}]}: every finish by its code, from the rooms measured
    on the plans. A room with no measured size is listed under the code as open and adds nothing."""
    said = p.get("schedule_says") or {}
    plan, legend = _measured(p), materials(p)
    rooms, tot, taken = [], {}, set()
    for s in live(p):
        lab = s.get("sheet_no") or s["id"]
        for sch in s.get("schedules") or []:
            if sch["kind"] != "finish" or sch.get("repeat_of"):
                continue
            named = Counter(e.get("room", "").upper() for e in sch["entries"])
            nth = Counter()
            for e in sch["entries"]:
                nm = e["mark"] or e.get("room", "")
                nth[nm] += 1
                key = f"{lab}|finish|{nm}|{nth[nm]}"
                mine = said.get(key) or {}
                hit, why = (None, "") if mine.get("sf") is not None else _room(e, plan, taken)
                if hit and not _tag(e) and named[e.get("room", "").upper()] > 1:
                    hit, why = None, "several rows have this name"
                if hit:
                    taken.add(hit["id"])
                sf = mine.get("sf") if mine.get("sf") is not None else hit["sf"] if hit else None
                lf = mine.get("lf") if mine.get("lf") is not None else hit["lf"] if hit else (4 * sf ** .5 if sf else None)
                ht = length(re.sub(r"[^\d'\" /.-]", "", e.get("ceiling_ht") or ""))
                ht = ht / 12 if ht and 84 <= ht <= 480 else None
                flags = list(e.get("flags") or [])
                if why:
                    flags.append(why[0].upper() + why[1:] + ".")
                name = " ".join(x for x in (e["mark"], e.get("room", "")) if x)
                rooms.append({"key": key, "sheet": lab, "sid": s["id"], "mark": e["mark"], "room": e.get("room", ""), "floor": e["floor"], "base": e["base"], "walls": e["walls"], "wainscot": e.get("wainscot", ""), "ceiling": e["ceiling"],
                              "remarks": e.get("remarks", ""), "sf": round(sf, 1) if sf is not None else None, "lf": round(lf, 1) if lf is not None else None, "height": ht, "cells": e.get("cells") or [], "columns": sch.get("columns") or [], "from": "typed by you" if mine.get("sf") is not None else f"measured on {hit['sheet']}" if hit else "",
                              "flags": [] if mine.get("ok") or mine.get("sf") is not None else flags, "sure": bool(mine.get("ok") or mine.get("sf") is not None or not flags)})
                parts = [("floor", e["floor"], sf, 1), *([("base", b, lf, 1 / max(len(e["bases"]), e.get("base_sides", 0))) for b in e["bases"]] if e.get("bases") else [("base", e["base"], lf, 1)]), ("wainscot", e.get("wainscot", ""), lf, 1), ("ceiling", e["ceiling"], sf, 1)]
                if LEFT_AS_IS.fullmatch(e.get("remarks", "").strip()):
                    continue                # the whole room stays as it is
                W = e["walls"]
                parts += [("wall", w, lf * (ht or WALL_FT) if lf else None, 1 / max(len(W), e.get("sides", 0))) for w in W]
                for what, code, q, share in parts:
                    code = re.sub(r"\s+", " ", code or "").strip()
                    if not code or NOT_WORK.fullmatch(code):
                        continue
                    C = _codes(code)
                    known = [x for x in C if x.replace(" ", "") in legend]
                    if known and all(re.search(r"\bEXIST(?:ING|\.)?\b", legend[x.replace(" ", "")], re.I) for x in known):
                        continue            # the legend calls it existing: nothing new is laid there
                    k = (what, code.upper())
                    t = tot.setdefault(k, {"surface": SURFACE[what][0], "code": code.upper(), "unit": SURFACE[what][1], "qty": 0.0, "rooms": [], "open": [], "flags": [],
                                           "desc": "; ".join(legend[x.replace(" ", "")] for x in known)})
                    bucket = t["rooms"] if q is not None else t["open"]
                    if name not in bucket:
                        bucket.append(name)
                    t["qty"] += (q or 0) * share
                    say = []
                    if len(C) > 1:
                        say.append("Two finishes share these rooms: how much of each is not on the schedule.")
                    if legend and not known and re.search(r"\d", code):
                        say.append(f"{code.upper()} is not in the finish legend.")
                    if what == "wall" and not ht and q:
                        say.append(f"No ceiling height on the schedule: {WALL_FT:g} ft walls were used.")
                    t["flags"] += [x for x in say if x not in t["flags"]]
    order = ["Floor", "Base", "Walls", "Wainscot", "Ceiling"]
    T = sorted(tot.values(), key=lambda t: (order.index(t["surface"]), -t["qty"]))
    for t in T:
        t["qty"] = round(t["qty"])
        if t["open"]:
            t["flags"].insert(0, f"{len(t['open'])} of {len(t['open']) + len(t['rooms'])} rooms have no measured size and add nothing.")
    return {"rooms": rooms, "totals": T}


# ---------------------------------------------------------------- to the takeoff
FIXTURE = [("plumbing", [("PL-EMSHOWER", r"EYE ?WASH|EMERGENCY SHOWER"), ("PL-CLINSINK", r"CLINICAL SINK"), ("PL-WASHFTN", r"WASH FOUNTAIN"), ("PL-MOP", r"MOP (?:SINK|BASIN|RECEPTOR)|SERVICE SINK|JANITOR"),
                         ("PL-DF", r"DRINKING FOUNTAIN|WATER COOLER|BOTTLE FILL|HYDRATION"), ("PL-URINAL", r"\bURINAL"), ("PL-WC", r"WATER CLOSET|\bTOILET\b(?!.*(?:PAPER|SEAT))"), ("PL-FLRSINK", r"FLOOR SINK"), ("PL-AREADR", r"AREA DRAIN"),
                         ("PL-RD", r"ROOF DRAIN"), ("PL-FD", r"FLOOR DRAIN"), ("PL-LAUNDRY", r"LAUNDRY (?:TUB|SINK)"), ("PL-SINK2", r"(?:TWO|DOUBLE|2)[- ]COMP\w*.*SINK"), ("PL-LAV", r"LAVATORY|\bLAV\b|HAND (?:WASH(?:ING)? )?SINK"),
                         ("PL-TUB", r"BATH ?TUB"), ("PL-SHOWER", r"\bSHOWER\b(?!.*(?:CURTAIN|SEAT))"), ("PL-SINK", r"\bSINK\b"), ("PL-TANKLESS", r"TANKLESS|INSTANTANEOUS"), ("PL-WH", r"WATER HEATER"), ("PL-PRIMER", r"TRAP PRIMER")]),
           ("lighting", [("LT-EXIT", r"\bEXIT\b"), ("LT-EM", r"EMERGENCY (?:LIGHT|WALL PACK|EGRESS|BATTERY UNIT|LED SCONCE)|\bBUG ?EYE"), ("LT-TROFFER", r"TROFFER|2\s*'?\s*X\s*[24]\s*'?.*(?:RECESSED|LAY-?IN|GRID)|RECESSED.*2\s*'?\s*X\s*[24]\b"), ("LT-HIGHBAY", r"HIGH[- ]?BAY"),
                         ("LT-WALLPACK", r"WALL ?PACK|EXTERIOR.*(?:WALL|SCONCE)"), ("LT-BOLLARD", r"BOLLARD"), ("LT-POLE", r"\bPOLE\b.*LIGHT|SITE LIGHT"), ("LT-VAPOR", r"VAPOR ?TIGHT"), ("LT-STRIP", r"\bSTRIP\b|\bWRAP\b"),
                         ("LT-DOWN", r"DOWN ?LIGHT|RECESSED (?:CAN|LIGHT)|\bCAN\b.*LED|GIMBAL")]),
           ("accessory", [("SP-GRAB", r"GRAB BAR"), ("SP-DRYER", r"HAND DRYER"), ("SP-BABY", r"BABY|CHANGING STATION"), ("SP-MIRROR", r"\bMIRROR"), ("SP-DISP", r"DISPENSER|DISPOSAL")])]
FIXTURE = {k: [(c, re.compile(rx, re.I)) for c, rx in v] for k, v in FIXTURE}


def assembly(r, A):
    """The assembly a fixture row is priced with, or None: nothing is priced as something it is not."""
    t = r["desc"]
    head = re.split(r"[:;,(]", t)[0]
    for part in (head, t[:120]):
        for code, rx in FIXTURE.get(r["kind"], ()):
            if code in A and rx.search(part):
                return code
    return None


def takeoff(p, A, wood=False, match=None, house=False):
    """The schedule lines of the takeoff: [(sid, code, qty, desc, basis, confidence)]. match: the older reader's way to an assembly, by likeness, for equipment.
    house: a glass door is a patio door there, not a storefront entrance."""
    import woodwalls
    out = []
    for r in rows(p):
        if not r["counts"]:
            continue
        conf = "high" if r["sure"] else "medium"
        if r["kind"] == "door":
            said = {"desc": r["desc"], "material": r.get("material", "")}
            if wood:
                code = woodwalls.door(said, house)
                conf = "medium"
            else:
                m = IN_FRAME.sub(" ", r.get("material") or r["desc"])       # the leaf decides, not the frame it hangs in
                hm = re.search(r"\bHM\b|\bH\.M\.|METAL|STEEL", m, re.I)
                code = "DOOR-HM" if hm or not re.search(r"\bWD\b|WOOD|\bSCW?\b|SOLID CORE", f"{m} {r['desc']}", re.I) else "DOOR-WD"
            out.append((r["sid"], code, r["qty"], A[code]["desc"], f"door schedule on {r['sheet']}", conf))
            if r.get("leaves", 1) > 1 and not wood and "DOOR-PAIR" in A:
                out.append((r["sid"], "DOOR-PAIR", r["qty"] * (r["leaves"] - 1), A["DOOR-PAIR"]["desc"], f"pairs on the door schedule on {r['sheet']}", conf))
        elif r["kind"] in ("plumbing", "lighting", "accessory", "equipment"):
            code = assembly(r, A) or (match(r["desc"], .4) if match and r["kind"] == "equipment" else None)
            if code and not (r.get("others") and not r.get("checked")):
                out.append((r["sid"], code, r["qty"], r["desc"][:80], f"{r['kind']} schedule mark {r['mark']}: {r['how']}", conf))
    return out


FORM = "schedule-finishes"
LAID = {"Floor": [("FLR-VCT", r"\bVCT\b|VINYL COMP"), ("FLR-LVT", r"\bLVT\b|\bLVP\b|LUXURY VINYL"), ("FLR-CPT", r"CARPET|\bCPT\b"), ("FLR-RUBBER", r"RUBBER"), ("FLR-EPOXY", r"EPOXY|RESIN"), ("FLR-TERRAZZO", r"TERRAZZO"),
                  ("FLR-POLISH", r"POLISH"), ("FLR-SEAL", r"SEAL|CONC"), ("FLR-LAM", r"LAMINATE"), ("FLR-PT", r"TILE|\b(?:PT|CT|CFT|TL)-?\d"), ("PNT-FLOOR", r"PAINT|COATING")],
        "Base": [("BASE-TILE", r"TILE|\bCCB|CERAMIC|PORCELAIN"), ("FLR-COVE", r"EPOXY|RESIN BASE|FLASH COVE"), ("BASE-RB", r"RUBBER|\bRB\b|\bRB-|VINYL|RESILIENT|COVE"), ("WD-BASE", r"WOOD|\bWB\b|\bWD\b|MDF|PAINTED")],
        "Walls": [("WALLCOVER", r"WALL ?COVER|VINYL WALL|WALLPAPER"), ("FRP", r"\bFRP\b|FIBERGLASS"), ("WT-CER", r"TILE|\bCWT|\bWT\b"), ("PNT-WALL", r"PAINT|\bPT?\b-?\d|\bPT\b|\bPNT")],
        "Ceiling": [("CLG-VINYL", r"VINYL.*(?:TILE|ACT)|WASHABLE"), ("CLG-ACT", r"ACOUST|\bACT\b|\bACB\b|\bAC?T-?\d|LAY-?IN"), ("PNT-DRYFALL", r"DRY ?FALL|EXPOSED"), ("PNT-CLG", r"PAINT|\bPT?\b-?\d|\bPT\b|GYP|GWB|GCB")]}
LAID = {k: [(c, re.compile(rx, re.I)) for c, rx in v] for k, v in LAID.items()}


def laid(t, A):
    """The assembly that fits a finish, or "" when none plainly does. Two finishes in one cell are left to the estimator."""
    if any("share" in f for f in t["flags"]):
        return ""
    for said in (t["desc"], t["code"]):
        hit = next((c for c, rx in LAID.get(t["surface"], ()) if c in A and said and rx.search(said)), "")
        if hit:
            return hit
    return ""


def price_finishes(p, picks, A):
    """Puts the picked finishes in the takeoff, replacing the ones this page put there before. picks: [{surface, code, asm, qty}]."""
    known = {(t["surface"], t["code"]): t for t in finishes(p)["totals"]}
    by = {}
    for x in picks or []:
        t, a = known.get((x.get("surface"), x.get("code"))), A.get(x.get("asm") or "")
        if not t or not a:
            continue
        if a["unit"] != t["unit"]:
            raise ValueError(f"{a['desc']} is priced by the {a['unit']}, but {t['code']} is measured in {t['unit']}. Pick another item.")
        try:
            q = float(str(x.get("qty") if x.get("qty") not in (None, "") else t["qty"]).replace(",", ""))
        except ValueError:
            raise ValueError("Type a number.") from None
        if not 0 <= q <= 1e6:
            raise ValueError("Type a quantity of zero or more.")
        if q:
            by.setdefault(a["code"], []).append((t, q))
    new = []
    for code, got in by.items():
        a, q = A[code], round(sum(q for _, q in got), 1)
        rooms = len({r for t, _ in got for r in t["rooms"]})
        new.append({"id": f"SF-{code}", "code": code, "desc": a["desc"], "unit": a["unit"], "qty": q, "raw_qty": q, "method": "manual",
                    "basis": f"Room finish schedule: {', '.join(t['code'] for t, _ in got)} in {rooms} measured room{'s' if rooms != 1 else ''}"[:240],
                    "confidence": "medium" if any(t["flags"] for t, _ in got) else "high", "corr_factor": 1.0, "corr_n": 0, "alt": [], "mat_unit": 0.0, "lab_unit": 0.0, "trade_form": FORM})
    p["takeoff"] = [x for x in p.get("takeoff") or [] if x.get("trade_form") != FORM] + new
    return new


def state(p, A=None):
    """Everything the Schedules page shows."""
    import scheddoubt
    import schedfix
    seen = set(p.get("schedules_seen") or [])
    R = rows(p)
    F = finishes(p)
    tables = [{"sheet": s.get("sheet_no") or s["id"], "sid": s["id"], "kind": x["kind"], "name": KINDS.get(x["kind"], x["kind"]), "title": x.get("title", ""), "rows": len(x["entries"]), "picture": bool(x.get("picture")), "repeat_of": x.get("repeat_of", ""), "id": schedfix.tid(s, x), "fixed": bool(x.get("fix")), "doubt": [] if x.get("repeat_of") or schedfix.tid(s, x) in seen else scheddoubt.table(x), "seen": schedfix.tid(s, x) in seen}
              for s in live(p) for x in s.get("schedules") or []]
    nth = [i for s in live(p) for i, _ in enumerate(s.get("schedules") or [])]
    for t in F["totals"] if A else ():
        t["asm"] = laid(t, A)
        t["choices"] = [[c, A[c]["desc"]] for c, _ in LAID.get(t["surface"], ()) if c in A and A[c]["unit"] == t["unit"]]
    for r in R if A else ():
        r["asm"] = (assembly(r, A) or "") if r["kind"] not in ("door", "window") else ""
        r["asm_desc"] = A[r["asm"]]["desc"] if r["asm"] else ""
    for t, i in zip(tables, nth):
        t["unsure"] = sum(1 for r in R if r["sid"] == t["sid"] and r["schedule"] == i and not r["sure"]) + (sum(1 for r in F["rooms"] if r["sid"] == t["sid"] and not r["sure"]) if t["kind"] == "finish" else 0)
    return {"kinds": KINDS, "tables": tables, "sheets": schedfix.sheets(p), "aside": schedfix.aside(p), "unread": schedfix.unread(p), "rows": R, "groups": groups(p, R), "finishes": F, "counts": counts(p), "put": sorted(x["code"] for x in p.get("takeoff") or [] if x.get("trade_form") == FORM),
            "unsure": sum(1 for r in R if not r["sure"]) + sum(1 for r in F["rooms"] if not r["sure"])}


def where(p, key):
    """(sheet, box on the page) of the row with this key, for its picture; None when it is gone."""
    lab, kind, mark, n = (key.split("|") + ["", "", "", ""])[:4]
    for s in live(p):
        if (s.get("sheet_no") or s["id"]) != lab:
            continue
        for sch in s.get("schedules") or []:
            if sch["kind"] != kind or sch.get("repeat_of"):
                continue
            k = 0
            for e in sch["entries"]:
                if (e["mark"] or (e.get("room", "") if kind == "finish" else "")) == mark:
                    k += 1
                    if str(k) == n and e.get("at"):
                        return s, (sch["bbox"][0], e["at"][0], sch["bbox"][2], e["at"][1])
    return None


def say(p, key, what):
    """Keeps what the estimator settled for a row; None puts it back to what was read. Raises ValueError on a bad figure."""
    all_ = {r["key"] for r in rows(p)} | {r["key"] for r in finishes(p)["rooms"]}
    if key not in all_:
        raise ValueError("That row is not on the schedules any more.")
    S = p.setdefault("schedule_says", {})
    if what is None:
        S.pop(key, None)
        return
    keep = {"ok": True}
    for k in ("qty", "sf", "lf"):
        if what.get(k) not in (None, ""):
            try:
                v = float(str(what[k]).replace(",", ""))
            except ValueError:
                raise ValueError("Type a number.") from None
            if not 0 <= v <= (1e5 if k == "qty" else 1e6):
                raise ValueError("Type a number of zero or more.")
            keep[k] = int(v) if v == int(v) else v
    if what.get("status") in ("new", "existing", "salvaged", "opening"):
        keep["status"] = what["status"]
    S[key] = {**S.get(key, {}), **keep}
