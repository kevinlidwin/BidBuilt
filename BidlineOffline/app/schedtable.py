"""The tables on a drawing: door, window, room finish, plumbing fixture, lighting and equipment schedules, read cell by cell.

A schedule is found by its title. Its columns and rows come from the ruled lines around the words; where a schedule has no
lines, or lines one way only, they come from the way the words stand under the column headings. Nothing here decides what
a row means for the estimate: schedules.py does that."""
import re
from bisect import bisect_left
from collections import Counter, defaultdict

TITLE = re.compile(r"\b(?:SCHEDULES?|SCHED\.?|LEGEND|FINISH(?:ES)? (?:SPECIFICATIONS?|SELECTIONS|LIST|KEY)|^(?:INTERIOR |ROOM )?FINISH MATERIALS?$|^FINISH TYPES$|^MATERIALS? IDENTIFICATIONS?$|^(?:INTERIOR |ROOM )?(?:FINISH(?:ES)?|MATERIALS?)(?: (?:AND|&) (?:FINISH(?:ES)?|MATERIALS?))? INDEX$|^PLUMBING FIXTURES?$|^LIGHT(?:ING)? FIXTURE TYPES?$|^(?:INTERIOR |FINISH )MATERIALS? KEY$)(?=\W|$)", re.I)
# a sentence that names a schedule is not its title
MENTION = re.compile(r"\b(?:see|where|among|between|if|refer|per|as|on|in|by|for|from|to|the|shall|with|of|noted|this|all|provide|indicated|reference|and/or|plans?|details?|elevations?|notes?|abbreviations?)\b", re.I)
KIND = [("lighting", r"^LIGHT(?:ING)? FIXTURE TYPES?$"), ("item", r"\bFOOD ?SERVICE (?:PLUMBING|ELECTRICAL|MECHANICAL)\b.*\bSCHED|\bSIGN(?:S|AGE)?(?: TYPES?)? SCHED|\b(?:LOCKERS?|BENCH(?:ES)?|FURNITURE|FURNISHINGS?)\b.*\bSCHED"), ("equipment", r"\bFIRE (?:PROTECTION|SUPPRESSION|SPRINKLER) (?:[A-Z]+ )?SCHED|\b(?:HANDLERS?|COILS?|FANS?|PUMPS?|HEATERS?) TYPES? SCHED"), ("hardware", r"\bHARDWARE\b(?!.*\bSETS\b)|\bHDWR?\b"), ("other", r"WINDOW (?:FILM|TREATMENT|SHADE)|\bPIPE\b|INSULATION|SYMBOL|ISOMETRIC|MOUNTING|(?<!FINISH )\bTYPES?\b|\bPANEL ?BOARD|\bPANEL\b|SENSOR|ROUGH(?:ING)?[- ]?IN|ROUGHING|\bSIGN(?:S|AGE)?\b|CASEWORK|MILLWORK|\bJAMBS?\b|\bHEADERS?\b|\bLINTELS?\b|(?<!& )(?<!AND )(?<!PLUMBING FIXTURE )\bCONNECTIONS?\b|POINTS? LIST|LIGHT(?:ING)? (?:CONTROL|ZONE)|\bSTORM\b(?! DRAINS? SCHED)|\bACOUSTIC|\bSOUND\b(?! (?:ATTENUAT|TRAP))|^VENTILATION(?: AIR)? SCHED|\bBALANC(?!ING VALVES?\b)"),
        ("material", r"^LEGEND ?[:-] ?(?:(?:FLOOR|WALL|INTERIOR|ROOM|CEILING) )*FINISH(?:ES)?(?: TYPES?| CODES?)?$|^MATERIALS? IDENTIFICATIONS?$|FINISH(?:ES)? (?:TYPES$|INDEX|LEGEND|MATERIALS?|SPECIFICATIONS?|SELECTIONS|KEY|LIST|PRODUCT)|FINISH MATERIAL|MATERIALS? (?:AND|&) COLORS?|COLORS? (?:AND|&) MATERIALS?|COLOR SCHEDULE|PAINT (?:LEGEND|SCHEDULE|FINISH)|MATERIALS? (?:FINISH|LEGEND|SCHEDULE|INDEX)|INTERIOR FINISH(?:ES)? LEGEND|FINISH CODES?|^(?:INTERIOR|FINISH) MATERIALS? KEY$|^(?:FLOOR |WALL )?TILE (?:LEGEND|SCHEDULE)|^FLOORING (?:LEGEND|SCHEDULE|KEY)$"),
        ("door", r"\bDOORS?\b|^OPENINGS? SCHED"), ("window", r"\bWINDOWS?\b|\bGLAZING\b"), ("finish", r"\bFINISH(?:ES)?\b"),
        ("accessory", r"(?<!HYDRONIC )\bACCESSOR(?:Y|IES)\b|\bSPECIALT(?:Y|IES) SCHED"), ("plumbing", r"\bPLUMBING\b|\b(?:GAS )?PRESSURE (?:REGULATOR|REDUCING VALVE)S?\b|\bGAS REGULATORS?\b|\b(?:WATER CLOSETS?|URINALS?|LAVATOR(?:Y|IES)|SHOWERS?|HYDRANTS?|SINKS?|(?:STORM|ROOF) DRAINS?) SCHED|\bFLOOR (?:DRAINS?|SINKS?)\b|\bCLEAN ?OUTS?\b|\b(?:WALL|ROOF) HYDRANTS?\b|\bBACKFLOW\b|\bEYE ?WASH|\bDRAINS? SCHED|\bINTERCEPTORS? SCHED|\bTRAP PRIMERS?\b|\bMIXING VALVES?\b|\bWATER HAMMER\b|\bSHOCK ARREST|\bHOSE BIBB?S?\b|\b(?:GREASE|OIL|SAND|PLUMBING) INTERCEPTORS?\b|\bDOMESTIC (?:WATER|HOT WATER) (?:PUMPS?|VALVES?)\b|\bGREASE (?:TRAPS?|INTERCEPTORS?)\b|\bDISPOS(?:ERS?|ALS?)\b"), ("lighting", r"\bLIGHT(?:ING|S)?\b|\bELECTRICAL FIXTURES?\b|\bLUMINAIRES?\b"), ("fixture", r"\bFIXTURES?\b"),
        ("equipment", r"\bMECHANICAL\b|\bHVAC\b|\bEQUIPMENT\b|\bDIFFUSERS?\b|\bGRILLES?\b|\bREGISTERS?\b|\bAIR DEVICES?\b|\bFANS?\b|\bHEATERS?\b|\bPUMPS?\b|\bUNITS?\b|\bAPPLIANCES?\b|\bLOUVERS?\b|\bFILTRATION\b|\bFILTERS?\b|\bDAMPERS?\b|\bBOILERS?\b|\bCHILLERS?\b|\bFURNACES?\b|\bCONDENSERS?\b|\bVAV\b|\bRTUS?\b|\bVARIABLE AIR VOLUME\b|\bAIR (?:DISTRIBUTION|TERMINALS?|HANDL\w+|COMPRESSORS?|RECEIVERS?|SEPARATORS?)\b|\bHUMIDIFIERS?\b|\bCOOLING TOWERS?\b|\bTANKS?\b|\bSPLIT\b|\bHEAT PUMPS?\b|\b(?:KITCHEN|EXHAUST|RANGE) HOODS?\b|\bAIR ?FLOW MEASURING\b|\bSEPARATORS?\b|\bFEED SYSTEMS?\b|\bENERGY RECOVERY\b|\bBASE ?BOARD\b|\bRADIAT(?:ION|ORS?)\b|\bCONVECTORS?\b|\bAIR CURTAINS?\b|\bHEAT EXCHANGERS?\b|\bCOOLERS?\b|\bCOILS?\b|\bVENTILATORS?\b|\bVRF\b|\bVRV\b|\bCRAC\b|\bAIR CONDITION|\bMAKE-?UP AIR\b|\bEVAPORATORS?\b|\bAIR DRYERS?\b|\bVOLUME CONTROL\b|\bWATER TREATMENT\b|\bSOFTENERS?\b|\bVARIABLE FREQUENCY\b|\bVFDS?\b|\bIONI[ZS](?:ERS?|ATION)\b|\bPENTHOUSES?\b|\bROOF CAPS?\b|\bGRAVITY HOODS?\b|\bROOF HOODS?\b|\bBRANCH (?:SELECTORS?|CONTROLLERS?)\b|\bWALL CAPS?\b|\bATTENUATORS?\b|\bSILENCERS?\b|\bSOUND TRAPS?\b|\bDEHUMIDIFIERS?\b|\bPTACS?\b|\bCONTROL VALVES?\b|\b(?:UTILITY|FLOW|WATER|GAS|ENERGY|BTU) METERS?\b|\bMANIFOLDS?\b|\bHYDRONIC (?:ACCESSORIES|SPECIALTIES)\b")]
KIND = [(k, re.compile(rx, re.I)) for k, rx in KIND]
HEADS = set("""## SURFACE SURFACES MARK NO NO. NOS NUMBER # TAG SYMBOL ID IDENTIFICATION TYPE KEY UNIT DESIGN DESIGNATION ITEM CODE ROOM DOOR DR WINDOW NAME LOCATION SPACE AREA LEVEL FLOOR FLR BASE MATERIALS FINISHES COLORS WALL WALLS NORTH SOUTH EAST WEST N S E W CEILING CLG CLG. WAINSCOT
SIZE WIDTH WTH HEIGHT HGT HGT. HT HT. THICK THICKNESS THK THK. DIMENSION DIMENSIONS W H T MATERIAL MATL MATL. MAT MAT. MTL MTL. FINISH FIN FIN. FRAME GLAZING GLASS HEAD JAMB SILL THRESHOLD SADDLE DETAIL DETAILS HARDWARE HDWR HDWR. HDW SET GROUP RATING FIRE LABEL REMARKS NOTES COMMENTS NOTE
QT QTY QTY. QUANTITY COUNT DESCRIPTION DESC MANUFACTURER MANUF MANUF. MFR MFR. MAKE MODEL CATALOG STYLE SERIES COLOR PATTERN PRODUCT FIXTURE WASTE VENT CW HW C.W. H.W. SAN V TRAP FLOW GPM CFM LAMP LAMPS SOURCE WATTS WATTAGE VOLTS VOLTAGE LUMENS CCT MOUNTING MTG OPERATION TEMPERED U-FACTOR SHGC NEW EXISTING EXIST EXIST. PHASE
SUPPLY INSTALL FURN. INST. BY MOUNT ROUGH OPENING LEAF LEAFS LEAVES SIGN BASIS USE CEILINGS FLOORS COLD HOT INPUT CAPACITY HP RPM SERVICE SERVES PRIMARY REMARK NUMBER. HANDING SWING ELEVATION ELEV PH AMP AMPS KW KVA HZ MCA MOCP FLA MBH BTU BTUH WEIGHT GAS
VOLT HERTZ AIRFLOW TEMP TEMPERATURE PRESSURE STATIC DB WB EAT LAT EWT LWT EER SEER COP TONS MOP REFRIGERANT DRIVE MOTOR BHP ESP EFFICIENCY VELOCITY SERVED CAPACITIES DIAMETER Q'TY TSP LPM CMH WTR WPD APD VEL FILTER SENSIBLE""".split())
FIRST = {"MARK", "##", "SURFACE", "SURFACES", "NO", "NO.", "NUMBER", "#", "TAG", "SYMBOL", "ID", "IDENTIFICATION", "TYPE", "KEY", "DESIGN", "DESIGNATION", "ITEM", "CODE", "ROOM", "DOOR", "DR", "WINDOW", "NAME", "UNIT", "LOCATION", "SPACE", "USE", "FIXTURE", "LEVEL", "SYM", "SYM.", "NUM", "NUM."}


TALL = 240      # the headings of a table are never higher
MARKED = re.compile(r"\b(?:NEW|EXIST\w*|SALV\w*|REUSED?|EERO|EGRESS|CONTROL|TEMP\w*|ALT\w*|DEMO|REMOVE|RELOCATED?|REQ\w*|RATED|ADA|CLOSER)\b", re.I)     # columns ticked with a dot


INDEXED = re.compile(r"(?:MECHANICAL|PLUMBING|ELECTRICAL|HVAC|LIGHTING|ARCHITECTURAL|FIRE PROTECTION)(?: ?(?:AND|&) ?[A-Z]+)? SCHEDULES?", re.I)


# names cut short in the title of a table: DR SCHED, PLUMBING FXTR SCHED, RM FIN SCHED
SHORT = [(re.compile(rf"\b(?:{a})\b\.?", re.I), b) for a, b in (("DRS?", "DOOR"), ("WDOS?|WDWS?", "WINDOW"), ("FXTRS?|FIXTS?", "FIXTURE"), ("ACCS", "ACCESSORIES"), ("FINS?", "FINISH"), ("PLBG|PLMB|PLUMB", "PLUMBING"),
                                                                ("EQPT|EQUIP", "EQUIPMENT"), ("MATLS?|MAT'LS?", "MATERIAL"), ("FURN", "FURNITURE"), ("LTG", "LIGHTING"))]


def kind_of(title):
    title = (title or "").replace("_", " ")        # OWNER_DOOR SCHEDULE, as some drawing programs name their tables
    if re.search(r"\bSCHED|\bLEGEND\b|\bKEY\b", title, re.I):
        title = re.split(r"(?<=\w) / (?=\w)", title)[0] if re.search(r"\bSCHED.* / ", title, re.I) else title       # DR SCHED / ABACO DELLE PORTE: the name, then the name in another language
        for rx, full in SHORT:
            title = rx.sub(full, title)
    return next((k for k, rx in KIND if rx.search(title)), None)


def may_have(text):
    """Whether a page's text names a schedule at all (a quick look before the lines are gathered)."""
    return bool(re.search(r"\bSCHED|\bS\s+C\s+H\s+E\s+D\b|\bFINISH\w* (?:LEGEND|SPEC|SELECT|KEY|LIST|CODE)|\bLIGHTING LEGEND|\bMATERIALS? (?:LEGEND|KEY|IDENTIFICATION)|\bACCESSOR(?:Y|IES) (?:LEGEND|LIST|KEY)|\bFINISH\w* INDEX|\bFLOORING (?:LEGEND|KEY)|\bLEGEND ?[:-] {0,3}(?:\w+ )?FINISH|\bLIGHT(?:ING)? FIXTURE TYPES?\b", text or "", re.I))


def _spelt(words):
    """A sheet whose file holds its lettering letter by letter (most of its words are one letter long), with the letters that touch
    put back together as words. A space between two words is wider than nothing, so letters that abut are one word."""
    if len(words) < 200 or sum(1 for w in words if len(w[4]) == 1) < .5 * len(words):
        return words
    rows, out = defaultdict(list), []
    for w in words:
        if w[3] - w[1] > 1.6 * (w[2] - w[0]) and len(w[4]) > 2:
            out.append(w)           # lettering that runs up the sheet stays as it is
        else:
            rows[round(w[1] / 2), round(w[3] / 2)].append(w)
    for ws in rows.values():
        ws.sort()
        run = []
        for w in [*ws, None]:
            if w and run and w[0] - run[-1][2] < .08 * (w[3] - w[1]):
                run.append(w)
                continue
            if run:
                text = "".join(x[4] for x in run)
                text = re.sub(r"^([A-Z]{1,4})(\d{1,2})-([A-Z]{0,3})$", r"\1\3-\2", text)      # the figure and stroke of ACT-1 stand out of turn in such files
                out.append((run[0][0], run[0][1], run[-1][2], run[0][3], text, *run[0][5:8]))
            run = [w] if w else []
    return out


def tidied(words):
    """The words of a sheet with two habits of drawing programs undone: lettering printed several times over itself to look bold, and
    titles whose letters are set wide apart (D O O R  S C H E D U L E), which come out of the file letter by letter."""
    words = _spelt(words)
    none = [w for w in words if w[4] == "N/A"]
    words = [w for w in words if w[4] != "0" or not any(o[0] - 1 < w[0] and w[2] < o[2] + 1 and abs(o[1] - w[1]) < .3 * (o[3] - o[1]) for o in none)]     # N/A printed over the 0 of the program
    seen, once = defaultdict(list), []
    for w in words:
        k = round(w[0] / 3)
        if any(abs(o[0] - w[0]) < 1 and abs(o[1] - w[1]) < 1 for j in (k - 1, k, k + 1) for o in seen[w[4], j]):
            continue
        seen[w[4], k].append(w)
        once.append(w)
    rows = defaultdict(list)
    for w in once:
        if len(w[4]) == 1 and w[4].isalpha():
            rows[round((w[1] + w[3]) / 2)].append(w)
    gone, made = set(), []
    for ws in rows.values():
        ws.sort()
        run = []
        for w in [*ws, None]:
            if w and (not run or 0 < w[0] - run[-1][2] < 1.6 * (w[3] - w[1])):
                run.append(w)
                continue
            if len(run) >= 6 or 4 <= len(run) <= 5 and "".join(x[4] for x in run) in HEADS:       # D O O R over the columns of the door
                gaps = sorted(b[0] - a[2] for a, b in zip(run, run[1:]))
                usual, cur, parts = gaps[len(gaps) // 2], [run[0]], []
                for a, b in zip(run, run[1:]):
                    if b[0] - a[2] > 1.9 * usual + 1:
                        parts.append(cur)
                        cur = []
                    cur.append(b)
                parts.append(cur)
                if max(map(len, parts)) >= 4 and (len(run) >= 6 or len(parts) == 1):
                    gone |= {id(x) for x in run}
                    made += [(p[0][0], p[0][1], q[0][0] - 2 if q else p[-1][2], p[0][3], "".join(x[4] for x in p), *p[0][5:8]) for p, q in zip(parts, [*parts[1:], None])]     # the words of one title stay together
            run = [w] if w else []
    return [w for w in once if id(w) not in gone] + made if gone else once


def hints(words):
    """Whether the words alone point to a table no title names: a row of headings, or a list with NEW and EXIST down one column."""
    n = Counter(round(w[0] / 6) for w in words if STATE.fullmatch(w[4]))
    lines = _lines(words)
    return bool(max(n.values(), default=0) >= 6 or heads(lines) or _named(lines) or _just_sizes(lines))


def typed(words):
    """Whether a table stands in the words of a sheet under a name of its own: headings right below the name, and lettering below those."""
    for (x0, y0, x1, y1), _, kind in titles(_lines(words)):
        near = [w for w in words if y1 - 2 < w[1] < y1 + 500 and x0 - 400 < w[0] < x1 + 1800]
        if kind != "other" and len(near) >= 40 and sum(1 for w in near if w[1] < y1 + 130 and _headword(w[4])) >= 8:
            return True
    return False


def _named(lines):
    """Whether a line names equipment or fixtures right over a row of headings (GRILLES, REGISTERS, DIFFUSERS over ID TYPE, MODEL, SIZE)."""
    for x0, y0, x1, y1, t in lines:
        if 3 < len(t) < 60 and kind_of(t) in ("equipment", "plumbing") and not MENTION.search(t) and not re.search(r"[:;,.]$|\d{3}", t):
            h = y1 - y0
            if sum(1 for ln in lines if 0 < ln[1] - y1 < 4 * h and x0 - 900 < ln[0] < x1 + 900 and ln[3] - ln[1] < .95 * h and len(ln[4]) < 30 and _headword(ln[4])) >= 5:
                return True
    return False


# ---------------------------------------------------------------- lines
class Rules:
    """The straight level and upright lines of a sheet, joined where they touch, with quick lookups."""

    def __init__(self, segs, box=None, words=()):
        """segs: (x0, y0, x1, y1). box keeps only the lines near the schedules; words leave out the strokes of the lettering
        (some programs draw every letter as lines besides writing it)."""
        hs, vs = defaultdict(list), defaultdict(list)
        for x0, y0, x1, y1 in segs:
            if box and (max(x0, x1) < box[0] or min(x0, x1) > box[2] or max(y0, y1) < box[1] or min(y0, y1) > box[3]):
                continue
            if abs(y1 - y0) <= .6 and abs(x1 - x0) >= 3:
                hs[round((y0 + y1) / 2 * 2)].append((min(x0, x1), max(x0, x1), (y0 + y1) / 2))
            elif abs(x1 - x0) <= .6 and abs(y1 - y0) >= 3:
                vs[round((x0 + x1) / 2 * 2)].append((min(y0, y1), max(y0, y1), (x0 + x1) / 2))
        self.h, self.v = self._join(hs), self._join(vs)
        if words:
            by = defaultdict(list)
            for w in words:
                if len(w[4]) > 1 or w[4].isalnum():
                    for k in range(int(w[1] // 16), int(w[3] // 16) + 1):
                        by[k].append(w)
            self.h = [s for s in self.h if s[2] - s[1] > 60 or not any(w[0] - 1 <= s[1] and s[2] <= w[2] + 1 and w[1] - 1 <= s[0] <= w[3] + 1 and s[2] - s[1] < .8 * (w[2] - w[0]) for w in by.get(int(s[0] // 16), ()))]
            self.v = [s for s in self.v if s[2] - s[1] > 60 or not any(w[0] - 1 <= s[0] <= w[2] + 1 and w[1] - 1 <= s[1] and s[2] <= w[3] + 1 for w in by.get(int((s[1] + s[2]) / 2 // 16), ()))]
        self._hy, self._vx = [s[0] for s in self.h], [s[0] for s in self.v]

    @staticmethod
    def _join(rows):
        """(place, from, to), sorted by place; pieces on one line that touch or nearly touch are one."""
        flat = sorted((p, a, b) for v in rows.values() for a, b, p in v)
        groups, out = [], []
        for p, a, b in flat:
            if groups and p - groups[-1][0] <= .8:
                groups[-1][1].append((a, b, p))
            else:
                groups.append((p, [(a, b, p)]))
        for _, parts in groups:
            parts.sort()
            a0, b0, p0 = parts[0]
            for a, b, p in parts[1:]:
                if a <= b0 + 2.5:
                    b0 = max(b0, b)
                else:
                    out.append((p0, a0, b0))
                    a0, b0, p0 = a, b, p
            out.append((p0, a0, b0))
        out.sort()
        return out

    @staticmethod
    def _near(lines, at, start, cross, step, reach):
        i = bisect_left(at, start) + (-1 if step < 0 else 0)
        while 0 <= i < len(lines) and abs(lines[i][0] - start) <= reach:
            p, a, b = lines[i]
            if a - .8 <= cross <= b + .8:
                return p
            i += step
        return None

    def cell(self, x, y, reach=1500):
        """The box of lines around a point: (x0, y0, x1, y1), a side None where there is no line."""
        return (self._near(self.v, self._vx, x, y, -1, reach), self._near(self.h, self._hy, y, x, -1, reach),
                self._near(self.v, self._vx, x, y, 1, reach), self._near(self.h, self._hy, y, x, 1, reach))

    def level(self, x0, x1, y0, y1, share):
        """Places of the level lines between y0 and y1 that cover at least share of x0..x1."""
        by, out = [], []
        for p, a, b in self.h[bisect_left(self._hy, y0):bisect_left(self._hy, y1 + .01)]:
            c = min(b, x1) - max(a, x0)
            if c <= 0:
                continue
            if by and p - by[-1][0] <= 1.2:
                by[-1][1].append((max(a, x0), min(b, x1)))
            else:
                by.append([p, [(max(a, x0), min(b, x1))]])
        for p, parts in by:
            parts.sort()
            got, end = 0, x0
            for a, b in parts:
                if b > end:
                    got += b - max(a, end)
                    end = b
            if got >= share * (x1 - x0):
                out.append(p)
        return out

    def passes(self, x, y0, y1):
        return any(a - .8 <= y0 and y1 <= b + .8 for p, a, b in self.v[bisect_left(self._vx, x - 1):bisect_left(self._vx, x + 1)])

    def upright(self, x0, x1, y):
        """Places of the upright lines between x0 and x1 that pass y."""
        out = []
        for p, a, b in self.v[bisect_left(self._vx, x0):bisect_left(self._vx, x1 + .01)]:
            if a - .8 <= y <= b + .8 and (not out or p - out[-1] > 1.5):
                out.append(p)
        return out


STATES = ("N", "E", "R", "NEW", "EX", "EXIST", "EXIST.", "EX.")        # what the boxes of a column of its own say of a door
STATE = re.compile(r"NEW|EXIST(?:ING)?\.?|RELO(?:C(?:ATED?)?)?\.?|REMOVED?|REUSED?|FUTURE", re.I)
ITEM = re.compile(r"(?=.*[A-Z])[A-Z0-9][A-Z0-9/.-]{1,11}")


def items(words):
    """Lists of things with neither title nor headings: a count, a code, NEW or EXIST, and what it is, line under line; a line alone
    over a group names it. The four columns are found by the words that say what stays and what is new."""
    rows = defaultdict(list)
    for w in words:
        rows[round((w[1] + w[3]) / 2 / 4)].append(w)
    got = []
    for w in words:
        if not STATE.fullmatch(w[4]):
            continue
        h, cy = w[3] - w[1], (w[1] + w[3]) / 2
        em = max(h, 1.8 * (w[2] - w[0]) / len(w[4]))        # a letter reader gives lines uneven heights
        line = sorted({v for k in range(int((cy - 6) // 4), int((cy + 6) // 4) + 2) for v in rows.get(k, ()) if abs((v[1] + v[3]) / 2 - cy) < .4 * max(h, v[3] - v[1])})
        i = line.index(w)
        left = [v for v in line[:i] if w[0] - v[2] < 14 * em]
        if len(left) < 2 or not ITEM.fullmatch(left[-1][4].upper()) or not re.fullmatch(r"\d{1,3}|[Il|]", left[-2][4]) or left[-1][0] - left[-2][2] > 5 * em:
            continue
        said, end = [], w[2]
        for v in line[i + 1:]:
            if v[0] - end > (8 if not said else 3) * em:
                break
            if v[4] not in "|_":
                said.append(v)
            end = v[2]
        if said:
            got.append((left[-2], left[-1], w, said, em))
    out = []
    while got:                      # one list for each place the codes line up
        x, em = got[0][1][0], got[0][4]
        mine = [g for g in got if abs(g[1][0] - x) < 1.2 * em and abs(g[2][0] - got[0][2][0]) < 1.5 * em]
        got = [g for g in got if g not in mine]
        if len(mine) < 8:
            continue
        mine.sort(key=lambda g: g[1][1])
        body = [{"y0": min(v[1] for v in (n, c, s)), "y1": max(v[3] for v in (n, c, s)), "cells": [n[4] if n[4].isdigit() else "1", c[4], s[4].upper(), _clean(" ".join(v[4] for v in d))], "spill": [], "guessed": False, "phase": "NEW" if s[4].upper() == "NEW" else "EXISTING"} for n, c, s, d, _ in mine]     # moved or removed: nothing is bought
        out.append({"title": "", "kind": "item", "bbox": [round(v, 1) for v in (min(g[0][0] for g in mine), body[0]["y0"], max(g[3][-1][2] for g in mine), body[-1]["y1"])], "top": body[0]["y0"], "ruled": False,
                    "columns": [{"name": n, "over": []} for n in ("QTY", "MARK", "STATUS", "DESCRIPTION")], "rows": body})
    return out


def segments(drawings):
    """The straight pieces of a sheet's line work, and the small filled dots that mark a yes in a column: (lines, dots)."""
    segs, dots = [], []
    for d in drawings:
        r = d.get("rect")
        if r is not None and d.get("fill") and sum(d["fill"]) < 1.5 and 2.2 < r[2] - r[0] < 16 and r[3] - r[1] < 16 and (r[3] - r[1] > 2.2 or r[2] - r[0] > 4 * (r[3] - r[1])) and not any(i[0] == "re" for i in d["items"]):
            dots.append(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))     # a round mark is one shape, or a stack of thin slices
        if r is not None and d.get("type") in ("f", "fs") and d.get("fill") and min(d["fill"]) > .98 and (d["type"] == "f" or d.get("color") and min(d["color"]) > .98) and min(r[2] - r[0], r[3] - r[1]) > 2.2:
            continue                # white patches behind the lettering, white edges and all, are not lines
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                w, h = abs(a[0] - b[0]), abs(a[1] - b[1])
                if w <= .6 or h <= .6:
                    segs.append((a[0], a[1], b[0], b[1]))
                elif h < 4 and w > 250 * h:         # drawn by hand a hair out of level: the two ends do not quite agree
                    segs.append((a[0], (a[1] + b[1]) / 2, b[0], (a[1] + b[1]) / 2))
                elif w < 4 and h > 250 * w:
                    segs.append(((a[0] + b[0]) / 2, a[1], (a[0] + b[0]) / 2, b[1]))
            elif it[0] == "re":
                q = it[1]
                x0, y0, x1, y1 = q[0], q[1], q[2], q[3]
                if y1 - y0 <= 2.2:
                    segs.append((x0, (y0 + y1) / 2, x1, (y0 + y1) / 2))
                elif x1 - x0 <= 2.2:
                    segs.append(((x0 + x1) / 2, y0, (x0 + x1) / 2, y1))
                else:
                    segs += [(x0, y0, x1, y0), (x0, y1, x1, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)]
            elif it[0] == "qu":
                q = it[1]
                c = [q.ul, q.ur, q.lr, q.ll]
                segs += [(a[0], a[1], b[0], b[1]) for a, b in zip(c, c[1:] + c[:1])]
    return segs, dots


# ---------------------------------------------------------------- words
def undelta(words, drawings):
    """The words of a sheet without the numbers in its revision triangles, where one stands behind other lettering: LIGHT BEIGE and a small
    2 in a triangle beside it. Marks drawn in triangles, one under the other at the left end of their rows, stay."""
    digits = [w for w in words if re.fullmatch(r"\d{1,2}", w[4])]
    if not digits or not drawings:
        return words
    down = defaultdict(list)        # the slanted sides, by the point where they meet
    for d in drawings:
        for it in d.get("items") or ():
            for p, q in ([(it[1], it[2])] if it[0] == "l" else ()):
                (px, py), (qx, qy) = sorted((p, q), key=lambda v: v[1])
                if 6 < qy - py < 45 and 1.1 < (qy - py) / max(.1, abs(qx - px)) < 3:
                    down[round(px / 2), round(py / 2)].append((qx - px, px, py, qy))
    tips = []
    for (i, j), v in down.items():
        near = [s for a in (0, 1) for b in (0, 1) for s in down.get((i + a, j + b), ())]
        one, two = next((s for s in near if s[0] < 0), None), next((s for s in near if s[0] > 0), None)
        if one and two and abs(one[3] - two[3]) < 3 and abs(one[0] + two[0]) < 3:
            tips.append((one[1] + one[0], one[2], two[1] + two[0], one[3]))
    if not tips:
        return words
    inside = [w for w in digits if any(t[0] < (w[0] + w[2]) / 2 < t[2] and t[1] < (w[1] + w[3]) / 2 < t[3] + 1 for t in tips)]
    gone = set()
    for w in inside:
        h = w[3] - w[1]
        if any(v is not w and v[2] <= w[0] + 1 and w[0] - v[2] < 5 * h and v[1] < w[3] and v[3] > w[1] and re.search(r"\w", v[4]) for v in words):
            gone.add(id(w))
    return [w for w in words if id(w) not in gone] if gone else words


def _strokes(drawings):
    """The long lines of a sheet that lie level or nearly so: [(top, bottom, left, right)]."""
    return [(min(p[1], q[1]), max(p[1], q[1]), min(p[0], q[0]), max(p[0], q[0])) for d in drawings or () for it in d.get("items") or ()
            for p, q in ([(it[1], it[2])] if it[0] == "l" else [(it[1][:2], it[1][2:4])] if it[0] == "re" and abs(it[1][3] - it[1][1]) < 2.5 else ()) if abs(p[0] - q[0]) > 60 and abs(p[1] - q[1]) < 4]


def _struck(t, words, strokes):
    """Marks the rows of a table that have a line drawn through their lettering, mark and all."""
    b = t["bbox"]
    marks = [m for m in strokes if m[3] - m[2] > .3 * (b[2] - b[0]) and b[1] < m[0] < b[3]]
    if not marks:
        return
    for r in t["rows"]:
        if "cells" not in r or r["y1"] - r["y0"] > 90:
            continue
        ws = [w for w in words if b[0] - 2 < (w[0] + w[2]) / 2 < b[2] + 2 and r["y0"] < (w[1] + w[3]) / 2 < r["y1"]]
        if len(ws) < 2 or len({round((w[1] + w[3]) / 4) for w in ws}) > 3:
            continue
        for y0, y1, x0, x1 in marks:
            hit = [w for w in ws if x0 - 2 < w[0] and w[2] < x1 + 2 and w[1] + .2 * (w[3] - w[1]) < (y0 + y1) / 2 < w[3] - .2 * (w[3] - w[1])]
            if min(ws)[4] in [w[4] for w in hit] and len(hit) >= .6 * len(ws):
                r["struck"] = True


def _lines(words):
    """Words that stand on one line with ordinary spaces between them: [(x0, y0, x1, y1, text)]."""
    rows = []
    for w in sorted((w for w in words if w[3] - w[1] < 3.2 * max(1, w[2] - w[0]) or len(w[4]) < 3), key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        cy, h = (w[1] + w[3]) / 2, w[3] - w[1]
        for r in reversed(rows[-40:]):
            if abs(r[0] - cy) < .35 * min(h, r[1]):
                r[2].append(w)
                break
        else:
            rows.append([cy, h, [w]])
    out = []
    for _, h, ws in rows:
        ws.sort()
        cur = [ws[0]]
        for w in ws[1:]:
            if w[0] - cur[-1][2] > .95 * max(w[3] - w[1], cur[-1][3] - cur[-1][1]):
                out.append(cur)
                cur = [w]
            else:
                cur.append(w)
        out.append(cur)
    return [(ws[0][0], min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws), " ".join(w[4] for w in ws)) for ws in out]


COLON = re.compile(r"([A-Z][A-Z.]{0,7} ?-? ?\d{1,2}[A-Z]?) ?: *(\S.*)")          # PT-1: INTERIOR PAINT, as one line


# words of the lands where a plan carries every name twice, in English and in the language of the builders
TONGUE = re.compile(r"\b(?:ABACO|SCHEDA|TABELLA|ELENCO|LISTA|LISTE|CUADRO|TABLA|TABLEAU|PLANILLA|DELLE|DELLA|DELL|DEI|DI|DEL|DE|DES|DU|LOS|LAS|PORTE|PORTAS?|FINITUR[AE]|PUERTAS?|ACABADOS?|VENTANAS?|T\u00dcREN|T\u00dcRLISTE|FENSTER)\b", re.I)


def _twice(t):
    """DOOR SCHEDULE / ABACO DELLE PORTE, 3BR APT FIN SCHED / 3BR APT ...: whether a title says its name again in another language."""
    a, _, b = t.partition(" / ")
    return bool(b) and bool(TITLE.search(a)) and not TITLE.search(b) and bool(TONGUE.search(b) or len(a.split()) > 2 and a.split()[0].upper() == b.split()[0].upper())


def _one_tongue(rows, m):
    """The rows of a table in two languages: TYPE A / over TIPO A is one row, and TYPE A its mark."""
    out = []
    for r in rows:
        last = out[-1] if out else {}
        if "cells" in r and "cells" in last and last["cells"][m].rstrip().endswith("/") and r["cells"][m].strip():
            last["cells"] = [" ".join(x for x in (a, b) if x) for a, b in zip(last["cells"], r["cells"])]
            last["y1"] = r["y1"]
        else:
            out.append({**r, "cells": list(r["cells"])} if "cells" in r else r)
    for r in out:
        if "cells" in r and re.search(r"\w / \w", r["cells"][m]):
            r["cells"][m] = r["cells"][m].split(" / ")[0]
    return out


def titles(lines):
    """Lines that name a schedule: [(box, text, kind)]."""
    out = []
    for x0, y0, x1, y1, t in lines:
        t = re.sub(r"\b([A-Z])([A-Z]{3,}) \2\b", r"\1\2", re.sub(r"\s*(?:\.\.\.|\u2026)$", "", t))       # a name too long for its box, cut short by the drawing program
        if re.fullmatch(r"\W*SCHEDULE\W*", t, re.I):          # EXTERIOR FINISHES over SCHEDULE: one name set in two lines
            up = next((b for b in lines if (abs(b[0] - x0) < 3 or abs(b[0] + b[2] - x0 - x1) < 6) and -.6 * (y1 - y0) < y0 - b[3] < .6 * (y1 - y0) and b[1] < y0 and .85 < (b[3] - b[1]) / (y1 - y0) < 1.18 and re.fullmatch(r"[A-Z][A-Z &/,-]{3,40}", b[4].strip()) and kind_of(b[4].strip() + " SCHEDULE")), None)
            if up:
                x0, y0, x1, t = min(x0, up[0]), up[1], max(x1, up[2]), f"{up[4].strip()} SCHEDULE"
        m = TITLE.search(t)
        if m and (note := re.search(r"\s+[(*]?NOTES?\s*:", t[m.end():], re.I)):        # DOOR SCHEDULE and, on the same line, NOTE: CONTRACTOR TO VERIFY ALL OPENINGS
            whole, t = len(t), t[:m.end() + note.start()]
            x1 = x0 + (x1 - x0) * len(t) / whole
        if m and _twice(t):
            t = t.split(" / ")[0]                           # DOOR SCHEDULE / ABACO PORTE: the name again in another language
        if not m or len(t) > 90:
            continue
        name = re.sub(r"\([^)]*\)|[\"“”][^\"“”]*[\"“”]", " ", t)
        if re.match(r"\s*(?:RE|REF)\b[:. ]", name, re.I):
            continue                # RE: DOOR SCHEDULE points to a table, it does not name one
        before = name[:m.start()] if m.start() < len(name) else name
        before = re.sub(r"\b(AIR|WATER) TO (AIR|WATER)\b", r"\1 \2", before, flags=re.I)        # an air to air heat pump is no sentence
        if len(before.split()) > 8 or MENTION.search(re.sub(r"\bAND\b|&", " ", before)) or t.rstrip().endswith((",", ";")) or t.strip().endswith(".") and not re.search(r"SCHED\.$", t.strip(), re.I):
            continue
        if re.search(r"\b(?:notes?|abbreviations?|general)\b", name[m.end():], re.I):
            continue
        kind = kind_of(name)
        if re.search(r"\bLEGEND\b", name, re.I) and kind not in ("material", "finish", "lighting", "fixture", "accessory"):
            continue                # what the symbols mean, not a list of what to buy
        if not kind and not re.search(r"SCHED", m[0], re.I):
            continue
        if not re.search(r"SCHED|LEGEND|LIST|KEY|INDEX", name, re.I) and any(abs(b[0] - x0) < 4 and -2 < b[1] - y1 < .8 * (y1 - y0) and COLON.fullmatch(b[4].strip()) for b in lines):
            continue                # PLUMBING FIXTURES right over PLUMB-1: MOP SINK names a few lines of a longer list
        kind = kind or "unsure"     # its headings may still say what it lists
        if kind != "other" and not any(-1.5 * (y1 - y0) < y0 - b[3] < .8 * (y1 - y0) and b[1] < y0 - 1 and .8 < (b[3] - b[1]) / (y1 - y0) < 1.25 and b[0] < x1 and b[2] > x0
                                                and (MENTION.search(b[4]) or b[4].rstrip().endswith(("&", ",", "/")) or re.search(r"\bREF\.?$", b[4].strip(), re.I)) for b in lines):      # SEE ELEVATIONS & / FINISH SCHEDULE: the end of a note
            out.append(((x0, y0, x1, y1), re.sub(r"\b([A-Z]{4,})(?: \1\b)+", r"\1", re.sub(r"\s+", " ", t).strip()), kind))      # printed twice, a little apart, to look bold
    return out


def heads(lines):
    """Rows of lettering that read like the headings of a table: [[line, ...]]. A quick look at the words alone."""
    by, out = defaultdict(list), []
    for ln in lines:
        by[round((ln[1] + ln[3]) / 2 / 3)].append(ln)
    for k in sorted(by):
        run = []
        for ln in [*sorted({*by[k], *by.get(k + 1, ())}), None]:
            if ln is None or run and ln[0] - run[-1][2] > 420:
                named = [x for x in run if len(x[4]) < 40 and ":" not in x[4] and _headword(x[4])]
                if len(named) >= 4 and len(named) >= .7 * len(run) and any(set(re.split(r"[\s/]+", x[4].upper())) & FIRST for x in run[:2]) and not (out and run[0] in out[-1]) and kind_by_heads([x[4] for x in run]):
                    out.append(run)
                run = []
            if ln:
                run.append(ln)
    return out


# words that only the headings of one kind of schedule carry
TELL = {"door": r"\bFRAME\b|HARDWARE|\bHDWR?\b|\bLEAF|THRESHOLD|\bDOOR\b|\bTHICK|\bRATING\b|\bGLAZING\b|\bJAMB\b",
        "window": r"\bWINDOW\b|\bSASH\b|U-FACTOR|\bSHGC\b|EGRESS|\bGLAZING\b|ROUGH OPENING|\bR\.?O\.?\b|\bSILL\b|OPERATION|TEMPERED",
        "finish": r"\bFLOORS?\b|\bFLR\b|\bBASE\b|\bWALLS?\b|\bNORTH\b|\bCEILING\b|\bCLG\b|\bROOM\b|\bRM\b|WAINSCOT",
        "material": r"FINISH TYPE|\bMATERIAL\b|\bCOLOR\b|MANUFACTURER|\bPATTERN\b|\bPRODUCT\b|\bSTYLE\b",
        "lighting": r"\bLAMPS?\b|WATT|VOLT|LUMEN|\bCCT\b|COLOR TEMP|MOUNTING|BALLAST|\bLIGHT SOURCE\b",
        "equipment": r"\bCFM\b|\bGPM\b|\bMBH\b|\bBTUH?\b|\bB?HP\b|\bMCA\b|\bMOC?P\b|\bFLA\b|\bVOLT(?:S|AGE)?\b|AIRFLOW|\bRPM\b|\bE\.?S\.?P\b|\bCAPACITY\b|\bEER\b|\bTONS\b|\bKW\b|\bPSI\b|PRESSURE|\bVELOCITY\b|\bPHASE\b|\bAMP",
        "plumbing": r"\bWASTE\b|\bVENT\b|\bC\.?W\.?\b|\bH\.?W\.?\b|\bCOLD\b|\bHOT\b|\bTRAP\b|\bSAN"}


def kind_by_heads(names):
    """The kind of a table without a title, from what its columns are called; None when that does not settle it."""
    names = [n[:-len(last)] + last.replace(" ", "") if " " in (last := n.split("/")[-1]) and len(last) <= 12 and last.replace(" ", "").upper() in HEADS else n for n in names]      # BAS / E: a heading broken over two lines
    t = " | ".join(names).upper()
    own = names[0].split("/")[-1].upper().strip(" .:") if names else ""
    if own in ("DOOR", "WINDOW") and re.search(r"\bSIZE\b|\bWIDTH\b|ROUGH OPENING|\bDIM", t) and not re.search(r"\bSETS?\b", t.split(" | ")[1] if " | " in t else ""):
        return own.lower()          # WINDOW over the marks says it by itself
    if re.search(r"\bCKT\b|\bCIRCUITS?\b|\bBREAKER|\bBKR\b|\bPOLES?\b", t):
        return None                 # an electrical panel
    n = {k: len(set(re.findall(rx, t if k == "lighting" else t.replace("COLOR TEMP", "")))) for k, rx in TELL.items()}
    if n["lighting"] >= 2:
        n["material"] = n["equipment"] = 0
    best = sorted(n.values())
    k = max(n, key=n.get)
    return k if best[-1] >= 3 and best[-1] > best[-2] or k == "lighting" and best[-1] == 2 > best[-2] else None


OWNER = re.compile(r"\b(?:PROVIDED|FURNISHED|SUPPLIED|INSTALLED) BY\b", re.I)


def _headword(t):
    return [w for w in re.split(r"[\s/]+", re.sub(r"\b([RM]\.?O\.)(?=[WHS])", r"\1 ", t.upper().strip(" :*"))) if w.strip("().,:") in HEADS or w in HEADS]


def _mark(cols):
    """Which column holds the mark."""
    names = [re.sub(r"\s+", " ", re.sub(r"\b(?:X{2,}|0{2,})\b|#{2,}", " ", re.split(r"(?<=\w) / (?=[^\W\d])", c[4])[0].upper())).strip(" .:") for c in cols]      # CODE / CODICE: in two languages; MARK with a tag drawn beside it, XXX in the tag
    own = next((i for i, n in enumerate(names[:4]) if re.fullmatch(r"(?:DOOR|DR|WINDOW|WIN|OPENING|FIXTURE|VALVE)\.? ?(?:MARK|TAG|NOS?|NUMBER|NUM|#|ID)\.?", n)), None)
    if own is not None and any(re.match(r"(?:ROOM|RM|SPACE|UNIT)\b", n) or re.search(r"\b(?:ROOM|SPACE)\b", " ".join(c[5] if len(c) > 5 and c[5] else ()), re.I) for n, c in zip(names[:own], cols)):
        return own                  # ROOM NUMBER | ROOM NAME | DOOR ID: the door has a mark of its own
    if re.fullmatch(r"(?:WINDOW|DOOR|OPENING) (?:TYPE|MARK)", names[0]) and re.search(r"\b(?:ROOM|RM)\b", " ".join(names[1:3])):
        return 0                    # WINDOW TYPE | LOCATION | ROOM NO.: the first column is the mark
    if re.fullmatch(r"(?:BLDG|BUILDING|FLOOR|LEVEL|WING|AREA)\.?(?: ?(?:#|NOS?|NUMBER))?", names[0]) and len(names) > 1 and re.fullmatch(r"(?:ROOM|RM|SPACE|DOOR|WINDOW|OPENING)S?\.? ?(?:MARK|TAG|NOS?|NUMBER|NUM|#|ID)(?!\w).*", names[1]):
        return 1                    # the building, one tall box beside all of its rooms, then the number of each room
    if names[:2] == ["ITEM", "SYMBOL"]:
        return 1                    # what it is, then its code
    if len(names) > 2 and not re.search(r"\w", names[0]) and re.fullmatch(r"(?:R\.?O\.? ?)?(?:WIDTH|SIZE|CALL ?-?OUT|QTY|QUANTITY)", names[1]):
        return 0                    # a # over the marks that was not read, then the sizes
    for rx in (r"(?:.* )?(?:MARK|TAG|NOS?|NUMBER|NUM|#|ID|SYM|CODE|IDENTIFICATION|DESIGNATION(?: TYPE)?)", r"(?:DOOR |WINDOW |FIXTURE |SIGN )?TYPE|SYMBOL|KEY|DESIGN|ITEM|UNIT"):
        for i, n in enumerate(names[:4]):
            if re.fullmatch(rx, n) and not re.search(r"SET|MODEL|CATALOG|PART|KEYNOTE|MANUF|SERIES|BASIS OF|STYLE|COLOU?R|PATTERN|PRODUCT", n):
                return i
    return 0


def _under_name(ws):
    """(name, code) where one box holds the name of a thing and, on the line under it, its code: WATER CLOSET over WC-1, FLOOR CLEANOUT over FCO."""
    ls = [ln[4].strip() for ln in sorted(_lines(ws), key=lambda ln: ln[1])]
    if len(ls) < 2 or len(ls) > 4 or not re.fullmatch(r"[A-Z]{1,5} ?-? ?\d{1,3}[A-Z]?|[A-Z]{2,4}", ls[-1]):
        return None
    name = " ".join(ls[:-1])
    if re.search(r"\d", name) or len(re.sub(r"[^A-Z]", "", name.upper())) < 4 or not re.search(r"[A-Z]{4}", name, re.I) or not re.search(r"\d", ls[-1]) and (len(ls) > 2 or len(name.split()) < 2 or name[:1].upper() != ls[-1][:1]):
        return None
    return name, ls[-1]


def _text(ws):
    """The words of a cell in reading order, one line after another."""
    if not ws:
        return ""
    up = [w for w in ws if len(w[4]) > 2 and w[3] - w[1] > 1.6 * (w[2] - w[0])]
    if len(up) * 2 > len(ws):       # lettering turned to read upward
        ws = sorted(ws, key=lambda w: (round(w[0] / 4), -w[1]))
        return _clean(" ".join(w[4] for w in ws))
    ws, out, row = sorted(ws, key=lambda w: (w[1] + w[3]) / 2), [], []
    for w in ws:
        cy = (w[1] + w[3]) / 2
        if row and cy - row[0] > .45 * (w[3] - w[1]):
            out += sorted(row[1])
            row = []
        if not row:
            row = [cy, []]
        row[1].append(w)
    if row:
        out += sorted(row[1])
    return _clean(" ".join(w[4] for w in out))


def _clean(t):
    """Without the marks some drawing programs leave where a line was broken by hand."""
    return re.sub(r"(?<=\S)!(?=\s|$)|(?<!\S)!(?:\s+|$)", "", t).strip()


# ---------------------------------------------------------------- one table
class _Sheet:
    def __init__(self, words, rules, dots, W, H):
        self.rules, self.dots, self.W, self.H = rules, dots, W, H
        self.words = sorted(words, key=lambda w: (w[1] + w[3]) / 2)
        self._cy = [(w[1] + w[3]) / 2 for w in self.words]
        self.lines = _lines(words)
        self.two = any(" / " in ln[4] and _twice(ln[4]) for ln in self.lines)       # every heading stands there in two languages
        self.titles = [t for t in titles(self.lines) if not self._split_by_line(t[0])]
        self.titles = [t for t in self.titles if not self._heading(t)]
        self.spans = {}             # titles in a box of their own: the box their table keeps to
        self.stops = [ln for ln in self.lines if TITLE.search(ln[4]) and len(ln[4]) < 60 and not MENTION.search(ln[4])]

    def _split_by_line(self, box):
        """Two headings side by side can read like a title (COUNT | WINDOW SCHEDULE): a column line stands between them."""
        x0, y0, x1, y1 = box
        ws = sorted(w for w in self.within(x0 - 1, y0 - 1, x1 + 1, y1 + 1))
        return any(self.rules.passes(x, y0 + 1, y1 - 1) for p, q in zip(ws, ws[1:]) for x in self.rules.upright(p[2] - 1, q[0] + 1, (y0 + y1) / 2))

    def _heading(self, title):
        """WINDOW SCHEDULE in a box of its own over WIDTH and HEIGHT, under the real title, is a heading and not a title."""
        (x0, y0, x1, y1), _, kind = title
        c = self.rules.cell((x0 + x1) / 2, (y0 + y1) / 2)
        if None in c or c[2] - c[0] > 400 or not any(k == kind and 0 < y0 - b[3] < 3 * (b[3] - b[1]) and b[0] < x0 < b[2] + 900 for b, _, k in self.titles):
            return False
        sides = [self.rules.cell(c[0] - 2, (y0 + y1) / 2), self.rules.cell(c[2] + 2, (y0 + y1) / 2)]
        return any(None not in d and abs(d[3] - c[3]) < 2 and self.within(*d) for d in sides)

    def within(self, x0, y0, x1, y1):
        return [w for w in self.words[bisect_left(self._cy, y0):bisect_left(self._cy, y1)] if x0 <= (w[0] + w[2]) / 2 < x1]

    def header(self, title):
        """The row of column headings under (or, rarely, beside) a title, by the lines around it: (cells, bottom) or None."""
        (tx0, ty0, tx1, ty1), _, kind = title
        th = ty1 - ty0
        if title[0] not in self.spans and (own := self._own_box(title)):
            self.spans[title[0]] = own
        low = min([t[0][1] for t in self.titles if t[0][1] > ty1 + 2 and t[0][0] < tx1 + 200 and t[0][2] > tx0 - 200], default=self.H)      # not the headings of the schedule below
        near = self.within(tx0 - 1300, ty0 - 2, tx1 + 1600, min(low, ty1 + max(150, 7 * th)))
        by = defaultdict(dict)
        for w in near:
            if (w[1] + w[3]) / 2 <= ty1 and tx0 - 1 <= (w[0] + w[2]) / 2 <= tx1 + 1:
                continue
            if not _headword(w[4]):
                continue
            c = self.rules.cell((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
            if None in c or c[3] - c[1] > TALL or c[2] - c[0] > 1300:
                continue
            if title[0] in self.spans and not self.spans[title[0]][0] - 3 < (c[0] + c[2]) / 2 < self.spans[title[0]][1] + 3:
                continue            # the table next to it, under one frame
            by[round(c[3] / 2)][tuple(round(v, 1) for v in c)] = 1
        best = None
        for k in sorted(by):
            cells = sorted({**by.get(k, {}), **by.get(k + 1, {})})
            run = []        # cells side by side
            for c in cells:
                if run and c[0] < run[-1][2] - 2:
                    continue
                run.append(c)
            runs, cur = [], [run[0]]
            for c in run[1:]:
                gap = c[0] - cur[-1][2]
                if gap > 2 and not self._joined(cur[-1][2], c[0], c[3]):
                    runs.append(cur)
                    cur = [c]
                else:
                    cur.append(c)
            runs.append(cur)
            for r in runs:
                x0, x1, bottom = r[0][0], r[-1][2], max(c[3] for c in r)
                if x1 < tx0 - 30 or x0 > tx1 + 200 or bottom < ty1:
                    continue
                full = self._columns(x0, x1, bottom, ty1 if title[0] in self.spans else 0)
                if full and title[0] in self.spans:
                    full = [c for c in full if self.spans[title[0]][0] - 3 < (c[0] + c[2]) / 2 < self.spans[title[0]][1] + 3]
                if full:            # BASIS OF DESIGN - REFER TO THE SPECIFICATIONS FOR ...: what a long heading sends the reader to is no part of it
                    full = [(*c[:4], re.sub(r"(?<=\w)[\s,.;:(-]+(?:REFER TO|SEE|AS PER)\b.*", "", c[4], flags=re.I) if len(c[4]) > 40 else c[4], *c[5:]) for c in full]
                if not full or full[0][0] > tx1 + 30:           # FROM and TO at its left end are no words of a heading by themselves
                    continue
                named = [c for c in full if c[4] and (_headword(c[4]) or OWNER.search(" ".join(c[5])))]        # OWNER | CONTRACTOR under PROVIDED BY
                if len(named) < (3 if len(full) > 3 else 2) or len(named) < .5 * sum(1 for c in full if c[4] and not re.fullmatch(r"[\d,.]+(?: ?HZ)?", c[4], re.I)):      # sound by octave: 63, 125, 250
                    continue
                if len({c[4] for c in full}) == 1 and TITLE.search(full[0][4]):
                    continue            # the same name in boxes side by side: a list in several columns, and no headings
                if any(len(c[4]) > 60 for c in full) or sum(1 for c in full if len(c[4]) > 40) > max(1, .2 * len(full)) or not (any(set(re.split(r"[\s/.]+", c[4].upper())) & FIRST for c in full[:4]) or kind in ("equipment", "plumbing", "unsure") and full[0][4] and any(c[4].upper() in ("DESCRIPTION", "SERVICE", "SERVES", "MANUFACTURER") for c in full[1:3])
                                                                                                   or kind == "material" and len(full) == len(named) and re.fullmatch(r"MAT(?:ERIA)?L\.?S?", full[0][4].strip(), re.I)
                                                                                                   or len(named) >= 3 and re.fullmatch(r"[A-Z]{4,}", full[0][4].strip(), re.I) and re.search(r"\b" + full[0][4].strip().rstrip("Ss") + r"S?\b", title[1], re.I)       # LOUVER over the marks of a LOUVER SCHEDULE
                                                                                                   or kind in ("door", "window") and len(named) >= 3 and not full[0][4] and all(any(re.search(rx, c[4], re.I) for c in named) for rx in ("WIDTH", "HEIGHT", "TYPE|MATERIAL|DESC"))      # a # that was not read
                                                                                                   or kind in ("door", "window") and len(named) >= 4 and len(full[0][4]) <= 4 and (full[0][4].isalpha() and named == full[1:] or full[0][4].isdigit() and len(named) > .7 * len(full))):      # its first heading broken off
                    continue
                under = min(full[-1][2], tx1) - max(full[0][0], tx0) > 0        # not the table next door
                score = (under, len(named))
                if best is None or score > best[0]:
                    best = (score, full, bottom)
        return (self._parted(best[1], best[2]), best[2]) if best else self._unheard(title)

    def _own_box(self, title):
        """Two tables drawn side by side, each under a name in a box of its own: how far across the box of this one goes."""
        mid = lambda b: self.rules.cell((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        b = title[0]
        c = mid(b)
        if None in c or c[2] - c[0] < 100 or c[3] - c[1] > 4 * (b[3] - b[1]):
            return None
        for o in self.stops:
            if abs(o[1] - b[1]) > b[3] - b[1] or b[0] - 5 < o[0] < b[2] or not kind_of(o[4]):
                continue
            d = mid(o)
            if None not in d and d[3] - d[1] < 4 * (o[3] - o[1]) and d[2] - d[0] > 100 and (-3 < d[0] - c[2] < 60 or -3 < c[0] - d[2] < 60):
                return c[0], c[2]
        return None

    def _unheard(self, title):
        """Boxes under the box of a name, headed by names of the drawing program that say nothing (FDP PNO, FDP PSIZE): the first column has to hold
        a different code in every row. What all the names begin with is taken off, so that some of them speak (NO, SIZE)."""
        (tx0, ty0, tx1, ty1), text, kind = title
        if kind not in ("item", "equipment", "plumbing", "lighting", "accessory", "door", "window"):
            return None
        tc = self.rules.cell((tx0 + tx1) / 2, (ty0 + ty1) / 2)
        if None in tc or tc[2] - tc[0] < 200 or tc[3] - tc[1] > 5 * (ty1 - ty0):
            return None
        y = tc[3]
        for _ in range(3):          # REFER TO SHEET QF1 may stand between the name and the headings
            c = self.rules.cell(tc[0] + 4, y + 3)
            if None in c or c[3] - y > TALL or abs(c[0] - tc[0]) > 4:
                return None
            if c[2] < tc[2] - 20:
                break
            y = c[3]
        else:
            return None
        cols, x = [], tc[0]
        while x < tc[2] - 3 and len(cols) < 40:
            d = self.rules.cell(x + 3, y + 3)
            if None in d or abs(d[3] - c[3]) > 3 or d[2] - x < 4:
                return None
            cols.append((x, y, d[2], c[3], _text(self.within(x, y, d[2], c[3])), []))
            x = d[2]
        names = [q[4] for q in cols]
        if len(cols) < 4 or not all(names) or any(re.search(r"\d", n) or len(n) > 40 for n in names):
            return None
        lead = {n.split()[0] for n in names}
        if len(lead) == 1 and all(len(n.split()) > 1 for n in names):
            names = [n.split(None, 1)[1] for n in names]
        if len({n[0] for n in names}) == 1 and all(len(n) > 2 for n in names) and sum(1 for n in names if _headword(n[1:])) >= 2:
            names = [n[1:] for n in names]
        cols = [(*q[:4], n, []) for q, n in zip(cols, names)]
        said = [r["cells"][0].strip() for r in self.rows(cols, c[3]) if r.get("cells") and any(r["cells"])]
        if len(said) < 4 or len(set(said)) < .9 * len(said) or sum(1 for m in said if re.fullmatch(r"(?=.*\d)[A-Z]{0,4}[-. ]?\d{1,4}[A-Z]?", m)) < .8 * len(said):
            return None
        return cols, c[3]

    def _parted(self, cols, bottom):
        """MARK, FIXTURE and DESCRIPTION in one wide box with no lines between them are three columns: parted where the fewest words below are cut."""
        out = []
        for c in cols:
            run = sorted(ln for ln in _lines(self.within(c[0], c[1], c[2], c[3])) if ln[3] > c[3] - 2.2 * (ln[3] - ln[1])) if c[2] - c[0] > 200 else []
            gaps = [b[0] - a[2] for a, b in zip(run, run[1:])]
            if len(run) < 2 or min(gaps) < 14 or not all(_headword(ln[4]) and len(ln[4]) < 30 for ln in run) or not set(run[0][4].upper().split()) & FIRST:
                out.append(c)
                continue
            ws, cuts = self.within(c[0], bottom, c[2], bottom + 400), [c[0]]
            for a, b in zip(run, run[1:]):
                lo, hi = (a[0] + a[2]) / 2, (b[0] + b[2]) / 2
                spots = [lo + (hi - lo) * i / 40 for i in range(41)]
                cost = [sum(1 for w in ws if w[0] < x < w[2]) for x in spots]
                low = [x for x, n in zip(spots, cost) if n == min(cost)]
                cuts.append(low[len(low) // 2])
            out += [(p, c[1], q, c[3], ln[4], c[5]) for p, q, ln in zip(cuts, [*cuts[1:], c[2]], run)]
        return out

    def coded(self, cols, rows):
        """A narrow column with no heading and no line in the headings, where every row says N, E or R: cut off the column it was taken with."""
        body = [r for r in rows if "cells" in r and sum(1 for x in r["cells"] if x) >= 3]
        out = []
        for c in cols:
            cut = None
            for x in sorted({round(v, 1) for r in body[:3] for v in self.rules.upright(c[0] + 8, c[2] - 8, (r["y0"] + r["y1"]) / 2)}):
                there = [r for r in body if any(abs(v - x) < 1.5 for v in self.rules.upright(c[0], c[2], (r["y0"] + r["y1"]) / 2))]
                said = [_text(self.within(x, r["y0"], c[2], r["y1"])).strip().upper() for r in body]
                if len(body) >= 3 and len(there) >= .9 * len(body) and sum(1 for t in said if t) >= .8 * len(body) and set(said) <= {"", *STATES}:
                    cut = x
            out += [(*c[:2], cut, *c[3:]), (cut, c[1], c[2], c[3], "", [])] if cut else [c]
        return out

    def _joined(self, x0, x1, bottom):
        return bool(self.rules.level(x0, x1, bottom - 1.6, bottom + 1.6, .9)) and x1 - x0 < 900

    def _belongs(self, c):
        """Whether a cell beside the headings can be one more heading: it is empty, or it reads like one."""
        t = _text(self.within(*c))
        return not t or len(t) <= 60 and not t.rstrip().endswith(":")

    def _columns(self, x0, x1, bottom, ceiling=0):
        """The columns that stand on the line under the headings, out to both edges: [(x0, y0, x1, y1, heading, headings above)]."""
        y = bottom - 2.5
        # a table with no lines at its two sides ends where the line under its headings ends
        under = [s for s in self.rules.h if abs(s[0] - bottom) < 1.6 and s[1] < x1 - 5 and s[2] > x0 + 5]
        ends = (min(s[1] for s in under), max(s[2] for s in under)) if under else (x0, x1)
        near = self.rules.cell((x0 + x1) / 2, y)[1]

        def cell(x):
            c = self.rules.cell(x, y)
            if near is None or not ends[0] < x < ends[1] or c[3] is not None and abs(c[3] - bottom) > 2 or None not in c and c[3] - c[1] <= TALL:
                return c
            return (ends[0] if c[0] is None or c[0] < ends[0] else c[0], near, ends[1] if c[2] is None or c[2] > ends[1] else c[2], bottom)

        # out to the ends of the line under the headings, as far as the upright lines go on; a cell open to the edge of the sheet is margin
        for _ in range(60):
            c = cell(x0 - 2)
            if None in c or abs(c[3] - bottom) > 2 or c[2] - c[0] > 900 or abs(c[2] - x0) > 2.5 or not 0 < c[3] - c[1] <= TALL or c[1] <= 1 or not self._belongs(c):
                break
            x0 = c[0]
        for _ in range(60):
            c = cell(x1 + 2)
            if None in c or abs(c[3] - bottom) > 2 or c[2] - c[0] > 900 or abs(c[0] - x1) > 2.5 or not 0 < c[3] - c[1] <= TALL or c[1] <= 1 or not self._belongs(c):
                break
            x1 = c[2]
        out, x = [], x0
        while x < x1 - 2 and len(out) < 60:
            c = cell(x + 1.8)
            if None in c:
                return None
            if c[2] - x < 1:
                x += 2
                continue
            text = _text(self.within(c[0], c[1], c[2], c[3]))
            above, top = [], c[1]
            for _ in range(4):      # a heading that spans several columns
                if top - 2 < ceiling:
                    break
                mid = (c[0] + c[2]) / 2
                u = self.rules.cell(mid, top - 2)
                if u[0] is None or u[2] is None or u[1] is None or u[2] - u[0] < c[2] - c[0] - 1 or top - u[1] > 120:
                    break
                t = _text(self.within(u[0], u[1], u[2], u[3] or top))
                if TITLE.search(t) and len(t.split()) > 1 or len(t) > 50 or re.match(r"NOTE", t, re.I):
                    break
                if t:
                    above.insert(0, t)
                top = u[1]
            if self.two:            # SIGN TYPE / TIPO DI SEGNO
                text, *above = [t.split(" / ")[0].rstrip(" /") for t in (text, *above)]
            out.append((c[0], c[1], c[2], c[3], text, above))
            x = c[2]
        return out

    # ---- the rows under the headings
    def rows(self, cols, top, stop=None):
        x0, x1 = cols[0][0], cols[-1][2]
        limit = stop or self.H
        for (tx0, ty0, tx1, ty1), _, _ in self.titles:      # the next schedule's title ends this one
            if ty0 > top + 4 and tx0 < x1 and tx1 > x0 and ty0 < limit and not self._inside(tx0, ty0, cols):
                limit = ty0 - 1
        m = cols[_mark(cols)]
        cross = set(self.rules.level(m[0] + 1, m[2] - 1, top + 3, limit, .6))       # a line that stops short of the mark divides one row's own cells
        ys = [top] + [y for y in self.rules.level(x0, x1, top + 3, limit, .55) if any(abs(y - c) < 1.3 for c in cross)]
        uprights = [c[0] for c in cols] + [x1]
        out = []
        if len(cols) == 2 and len(ys) > 3 and not any(any(abs(cols[1][0] - v) < 2 for v in self.rules.upright(x0 - 1.5, x1 + 1.5, (a + b) / 2)) for a, b in zip(ys, ys[1:])):
            bands = [(a, b, _text(self.within(cols[0][0], a, cols[0][2], b)), _text(self.within(cols[1][0], a, x1, b))) for a, b in zip(ys, ys[1:]) if b - a > 3.5]
            bands = [q for q in bands if q[2] or q[3]]
            if len(bands) >= 3 and sum(1 for *_, c, t in bands if CARD.fullmatch(c) and re.search(r"[A-Za-z]{3}", t)) >= .8 * len(bands):       # a code, and beside it line after line about it, a line across under each
                return [{"y0": a, "y1": b, "cells": [c, t[:300]], "spill": [], "guessed": False} for a, b, c, t in bands if c or t]
        for a, b in zip(ys, ys[1:]):
            if b - a < 3.5:
                continue
            mid = (a + b) / 2
            seen = self.rules.upright(x0 - 1.5, x1 + 1.5, mid)
            have = sum(1 for u in uprights[1:-1] if any(abs(u - s) < 2 for s in seen))
            edge = any(abs(uprights[0] - s) < 2 for s in seen) or any(abs(uprights[-1] - s) < 2 for s in seen)
            ws = self.within(x0, a, x1, b)
            if len(uprights) > 2 and have < .5 * (len(uprights) - 2):
                if len(uprights) > 6 and have >= 3 and all(any(abs(u - s) < 2 for s in seen) for u in uprights[1:3]) and self.within(m[0], a, m[2], b) \
                        and sum(1 for c in cols if self.within(c[0], a, c[2], b)) >= 4:
                    out += self._split(cols, a, b)          # a row whose last boxes are merged into one (REF. SPECIFICATIONS): still a row
                    continue
                t = _text(ws)
                if not out and not t and b - a < 60:        # headings set a little apart from their first row
                    continue
                if not edge and not have or b - a > 160:
                    again = next((1 for p, q in zip(ys, ys[1:]) if b - 1 < p < b + 8 and sum(1 for u in uprights[1:-1] if any(abs(u - v) < 2 for v in self.rules.upright(x0 - 1.5, x1 + 1.5, (p + q) / 2))) >= .5 * (len(uprights) - 2)), 0)
                    if not again or not 0 < len(t) < 60 or len({round(w[1] / 4) for w in ws}) > 2 or b - a > 60 or TITLE.search(t):
                        break       # not a name over the next group of rows, with the grid going on under it
                if len(t) > 90 or TITLE.search(t) and len(t.split()) > 1:       # notes under the table, or the next one
                    break
                if t:
                    head = [w for w in ws if _headword(w[4])]
                    out.append({"y0": a, "y1": b, "group": t, "head": len(head) >= 3})
                continue
            more = self._split(cols, a, b)
            if len(more) == 1:
                full = [i for i, t in enumerate(more[0]["cells"]) if t.strip()]
                if full and re.fullmatch(r"(?:(?:TYPICAL|GENERAL|DOORS?|WINDOWS?|ROOM|FINISH|SCHEDULE) )*NOTES?:?", " ".join(more[0]["cells"][i].strip() for i in full), re.I):
                    break           # TYPICAL NOTES in the same grid as the table: the rows end here
                if not any(any(q.get("cells") or ()) for q in out) and len(full) == 1 and 0 < full[0] < 4 and full[0] != _mark(cols) and len(cols) > 6 and re.fullmatch(r"[A-Z][A-Z .'-]{3,}", more[0]["cells"][full[0]].strip()):
                    out.append({"y0": a, "y1": b, "group": more[0]["cells"][full[0]].strip(), "head": False})        # WILCOXSON on a gray line over the doors of that school
                    continue
            out += more
        return out

    def _inside(self, x, y, cols):
        seen = self.rules.upright(cols[0][0] - 1, cols[-1][2] + 1, y)
        return sum(1 for c in cols[1:] if any(abs(c[0] - s) < 2 for s in seen)) >= .6 * max(1, len(cols) - 1)

    def _split(self, cols, a, b):
        """One ruled row, or several where the lines between them were left out: a new row starts at each mark."""
        mi = _mark(cols)
        mark = sorted(self.within(cols[mi][0], a, cols[mi][2], b), key=lambda w: w[1])
        lines = []
        for w in mark:
            if lines and w[1] < lines[-1][1] - .4 * (w[3] - w[1]):
                lines[-1] = (lines[-1][0], max(lines[-1][1], w[3]))
            else:
                lines.append((w[1], w[3]))
        h = min((y1 - y0 for y0, y1 in lines), default=0)
        if len(lines) > 1 and _under_name(mark):
            return [self._row(cols, a, b, False)]       # WATER CLOSET over WC-1 in one box is one fixture
        if len(lines) > 1 and b - a > 3.2 * h:
            others = []
            for i, c in enumerate(cols):
                if i == mi:
                    continue
                n = len({round((w[1] + w[3]) / 2 / max(3, h * .6)) for w in self.within(c[0], a, c[2], b)})
                others.append(n)
            apart = [q[0] - p[1] for p, q in zip(lines, lines[1:])]
            if len(lines) == 2:             # EF over 1 in one tag: the figures beside it stand once, level with the middle of the tag
                mid = (lines[0][1] + lines[1][0]) / 2
                once = [ws for i, c in enumerate(cols) if i != mi and (ws := self.within(c[0], a, c[2], b)) and max(w[3] for w in ws) - min(w[1] for w in ws) < 1.6 * max(w[3] - w[1] for w in ws)]
                two = [_text([w for w in mark if (w[1] + w[3]) / 2 < mid]), _text([w for w in mark if (w[1] + w[3]) / 2 >= mid])]
                if len(once) >= 2 and re.fullmatch(r"[A-Z]{1,5}[#-]?", two[0]) and re.fullmatch(r"[A-Z]{0,3}\d{1,3}[A-Z]?", two[1]) and (two[1][0].isdigit() or len(two[0]) > 1) and sum(1 for ws in once if min(w[1] for w in ws) < mid < max(w[3] for w in ws)) > .7 * len(once):
                    return [self._row(cols, a, b, False)]
            codes = all(len(w[4]) <= 8 for w in mark)
            if codes and (sum(1 for n in others if n >= len(lines)) >= max(1, .4 * len(others)) or min(apart) > 1.2 * h):
                cut = [a] + [(p[1] + q[0]) / 2 if q[0] - p[1] < 1.2 * h else q[0] - .35 * h for p, q in zip(lines, lines[1:])] + [b]
                return [self._row(cols, p, q, True) for p, q in zip(cut, cut[1:])]
        return [self._row(cols, a, b, False)]

    def _row(self, cols, a, b, guessed):
        cells, spill, twice = [], [], False
        ws = [w for w in self.within(cols[0][0], a, cols[-1][2], b) if len(w[4]) < 3 or w[2] - w[0] > .6 * (w[3] - w[1])]      # a name set sideways beside the rows is not in them
        for v in list(ws):          # an older figure left under the new one
            for w in ws:
                if v is not w and v[4] != w[4] and abs(v[1] + v[3] - w[1] - w[3]) < .9 * min(v[3] - v[1], w[3] - w[1]) and min(v[2], w[2]) - max(v[0], w[0]) > .6 * min(v[2] - v[0], w[2] - w[0]) and re.search(r"\w", v[4]) and re.search(r"\w", w[4]):
                    twice = True
        for i, c in enumerate(cols):
            mine = [w for w in ws if c[0] <= (w[0] + w[2]) / 2 < c[2]]
            t = _text(mine)
            if not t and MARKED.search(c[4]) and any(c[0] + 1 < x < c[2] - 1 and a < y < b for x, y in self.dots):
                t = "\u25cf"
            cells.append(t)
            if any(w[0] < c[0] - .3 * (w[3] - w[1]) or w[2] > c[2] + .3 * (w[3] - w[1]) for w in mine) and c[2] - c[0] > 4:
                spill.append(i)
        row = {"y0": a, "y1": b, "cells": cells, "spill": spill, "guessed": guessed}
        if twice:
            row["twice"] = True
        m = cols[_mark(cols)]
        named = _under_name([w for w in ws if m[0] <= (w[0] + w[2]) / 2 < m[2]])
        if named:
            row["named"] = named
        if spill and len(cols) > 3:         # boxes drawn as one in this row: one value for all of them
            seen = self.rules.upright(cols[0][0] - 1, cols[-1][2] + 1, (a + b) / 2)
            open_ = [i for i, c in enumerate(cols[1:], 1) if not any(abs(c[0] - s) < 2 for s in seen)]
            if open_ and len(open_) < .5 * len(cols):
                runs = []
                for i in open_:
                    if runs and runs[-1][1] == i - 1:
                        runs[-1][1] = i
                    else:
                        runs.append([i - 1, i])
                row["joined"] = [(i, j, _text([w for w in ws if cols[i][0] <= (w[0] + w[2]) / 2 < cols[j][2]])) for i, j in runs]
        return row

    # ---- the same table going on in a second set of columns to its right
    def beside(self, cols, top):
        out, w = [], [c[2] - c[0] for c in cols]
        x = cols[-1][2]
        for _ in range(4):
            y = top + 6
            grid = [v for v in self.rules.upright(x - 2, x + sum(w) * 1.15 + 4, y)]
            if len(grid) < len(cols) + 1 or abs(grid[0] - x) > 2.5:
                break
            grid = grid[:len(cols) + 1]
            if any(abs((q - p) - wi) > max(3, .07 * wi) for p, q, wi in zip(grid, grid[1:], w)):
                break
            nc = [(p, 0, q, 0, c[4], c[5]) for p, q, c in zip(grid, grid[1:], cols)]
            up = [p for p in self.rules.level(grid[0], grid[-1], max(0, top - 260), top + 2, .9)]
            y0 = up[0] if up else top
            for p in reversed(up):      # the topmost line these columns still reach
                if len([v for v in self.rules.upright(grid[0] - 1, grid[-1] + 1, p + 3) if any(abs(v - g) < 2 for g in grid)]) >= len(grid) - 1:
                    y0 = p
                else:
                    break
            out.append((nc, y0))
            x = grid[-1]
        return out


def _loose(sh, title):
    """A schedule with no upright lines: columns from the words that stand under each heading."""
    (tx0, ty0, tx1, ty1), _, kind = title
    th = ty1 - ty0
    best = None
    rows = defaultdict(list)
    for ln in sh.lines:
        if ty1 - 1 <= ln[1] <= ty1 + max(130, 7 * th) and tx0 - 500 < ln[2] and ln[0] < tx1 + 1300:
            rows[round((ln[1] + ln[3]) / 2 / 3)].append(ln)
    for k in sorted(rows):
        got = sorted({*rows[k], *rows.get(k + 1, [])})
        run = []
        for ln in got:
            if run and ln[0] - run[-1][2] > 420:
                if run[-1][2] >= tx0:
                    break
                run = []
            run.append(ln)
        heads = [ln for ln in run if _headword(ln[4]) and len(ln[4]) < 40 and ":" not in ln[4]]
        if any(len(ln[4]) > 60 or re.search(r"\bLOAD SERVED\b|\bCKT\b|\bBKR\b", ln[4], re.I) for ln in run):
            continue                # notes, or the electrical panel next door
        short = kind in ("door", "window") and len(run) == len(heads) == 2 and {"SIZE", "TYPE", "DESCRIPTION"} & set(re.split(r"[\s/]+", run[1][4].upper()))      # a mark and a size, nothing else
        if (len(heads) >= 3 or short) and len(heads) >= .6 * len(run) and set(re.split(r"[\s/]+", run[0][4].upper())) & HEADS and run[0][0] < tx1 + 40 and run[-1][2] > tx0 and (best is None or len(heads) > len(best[1])):
            best = (k, heads if len(heads) == len(run) else run)
    if not best:
        return None
    run = best[1]
    top = max(ln[3] for ln in run)
    size = sorted(ln[3] - ln[1] for ln in run)[len(run) // 2]
    x0, x1 = run[0][0] - 1.2 * size, run[-1][2] + 25 * size
    limit = min([t[0][1] - 1 for t in sh.titles if t[0][1] > top + 4 and t[0][0] < x1 and t[0][2] > x0], default=sh.H)
    # where the lettering stops, or a gap much wider than the rows before it
    body = sorted((ln for ln in sh.lines if ln[1] > top - 1 and ln[1] < limit and ln[0] >= x0 - 2 and ln[0] < x1), key=lambda ln: ln[1])
    keep, last = [], top
    for ln in body:
        if ln[1] - last > max(5.5 * size, 30):
            break
        if len(ln[4]) > 100 or re.match(r"(?:GENERAL )?NOTES?\b|\d{1,2}\. [A-Z]", ln[4]) and ln[0] < run[0][0] + 40 * 1 and len(ln[4]) > 25 or re.match(r"(?:\w+ )*NOTES?:?$", ln[4], re.I):
            break
        keep.append(ln)
        last = max(last, ln[3])
    if len(keep) < 2:
        return None
    bottom = max(ln[3] for ln in keep) + 1
    right = max([ln[2] for ln in keep if ln[0] < run[-1][2]] + [run[-1][2]])
    ws = sh.within(x0, top, right + 2, bottom)
    cuts = [x0]
    for a, b in zip(run, run[1:]):
        lo, hi = (a[0] + a[2]) / 2, (b[0] + b[2]) / 2
        spots, n = [], max(8, int((hi - lo) / 1.5))
        for i in range(n + 1):
            x = lo + (hi - lo) * i / n
            spots.append((sum(1 for w in ws if w[0] < x < w[2]) + (3 if a[0] < x < a[2] or b[0] < x < b[2] else 0), x))
        low = min(s[0] for s in spots)
        runs, cur = [], []
        for c, x in spots:
            if c == low:
                cur.append(x)
            elif cur:
                runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
        r = max(runs, key=lambda r: r[-1] - r[0])
        cuts.append(max((r[0] + r[-1]) / 2, r[-1] - 3))
    cuts.append(right + 2)
    cols = [(p, min(ln[1] for ln in run), q, top, ln[4], []) for p, q, ln in zip(cuts, cuts[1:], run)]
    for i, c in enumerate(cols):        # what stands over a heading belongs to it: DOOR over NO., FIRE over RATING
        over = [ln for ln in sh.lines if c[1] - 2.6 * size < ln[1] < c[1] - .3 * size and ln[1] > ty1 - 2 and ln[2] > run[i][0] and ln[0] < run[i][2] and not TITLE.search(ln[4])]
        if over:
            cols[i] = (*c[:5], [ln[4] for ln in sorted(over, key=lambda ln: ln[1])])
    ys = [y for y in sh.rules.level(x0 + 2, right, top - 2, bottom + 12, .55)]
    out = []
    if len(ys) >= .5 * len(keep) / max(1, len(run)) and len(ys) > 2:
        for a, b in zip(ys, ys[1:]):
            if b - a > 3.5:
                out += sh._split(cols, a, b)
    else:
        first = sorted({round(w[1], 1) for w in ws if w[0] < cuts[1]})
        starts = [y for i, y in enumerate(first) if not i or y - first[i - 1] > .6 * size]
        starts = [y - .3 * size for y in starts] + [bottom]
        out = [sh._row(cols, a, b, True) for a, b in zip(starts, starts[1:])]
    return cols, top, out


def _apart(words, rules, chars, names=()):
    """Words that a column line passes through, cut there: tight lettering in neighbouring cells comes out of a PDF as one word."""
    out = []
    for w in words:
        cy = (w[1] + w[3]) / 2
        h = w[3] - w[1]
        at = rules.upright(w[0] + 2, w[2] - 2, cy) if len(w[4]) > 2 and w[2] - w[0] > 1.2 * h else []
        if at and any(b[1] - 1 < cy < b[3] + 1 and b[0] - 1 < w[0] < b[2] for b in names):
            at = []                 # the name of the table, with a line of the table run up through it
        at = [x for x in at if rules.passes(x, cy - .7 * h, cy + .7 * h)]       # a line of the table, not a stroke of the lettering
        mine = [c for c in chars(w) if c[4].strip()] if at else []
        parts, cur = [], []
        if mine and "".join(c[4] for c in mine).isalpha():      # two headings run together: cut where both halves are headings
            for x in at:
                k = min(range(1, len(mine)), key=lambda i: abs(mine[i][0] - x))
                for i in (k, k + 1, k - 1, k + 2, k - 2):
                    a, b = mine[:max(i, 0)], mine[max(i, 0):]
                    if a and b and "".join(c[4] for c in a).upper() in HEADS and "".join(c[4] for c in b).upper() in HEADS and len(a) > 2 and len(b) > 2:
                        parts = [a, b]
                        break
                if parts:
                    break
        if parts:
            for p in parts:
                out.append((p[0][0] + (0 if p is parts[0] else max(0, x - p[0][0] + .5)), min(c[1] for c in p), min(p[-1][2], x - .5) if p is parts[0] else p[-1][2], max(c[3] for c in p), "".join(c[4] for c in p), *w[5:8]))
            continue
        for c in mine:
            if cur and any(cur[-1][2] - .35 * (cur[-1][2] - cur[-1][0]) <= x <= c[0] + .35 * (c[2] - c[0]) for x in at):
                parts.append(cur)
                cur = []
            cur.append(c)
        if parts and cur and "".join(c[4] for c in mine) == re.sub(r"\s", "", w[4]):
            for p in [*parts, cur]:
                out.append((p[0][0], w[1], p[-1][2], w[3], "".join(c[4] for c in p), *w[5:8]))
        else:
            out.append(w)
    return out


class Letters:
    """The single letters of a page, looked up by the word they are in; the page is only read for them when asked."""

    def __init__(self, page):
        self.page, self.rows = page, None

    def __call__(self, w):
        if self.rows is None:
            self.rows = defaultdict(list)
            for b in self.page.get_text("rawdict")["blocks"]:
                for ln in b.get("lines", ()):
                    for sp in ln["spans"]:
                        for ch in sp["chars"]:
                            x0, y0, x1, y1 = ch["bbox"]
                            self.rows[int((y0 + y1) / 2 // 4)].append((x0, y0, x1, y1, ch["c"]))
        got = [c for i in range(int(w[1] // 4), int(w[3] // 4) + 1) for c in self.rows.get(i, ()) if w[1] - .5 <= (c[1] + c[3]) / 2 <= w[3] + .5 and c[1] >= w[1] - 1 and c[3] <= w[3] + 1 and c[0] >= w[0] - .3 and c[2] <= w[2] + .3]
        return sorted(set(got))


CODE = re.compile(r"[A-Z]{1,4}[- ]?\d{1,3}[A-Z]{0,2}(?:-\d{1,2})?|[A-Z]{2,4}|[A-Z]")


UNIT_NO = re.compile(r"(?:MARK|TAG|(?:PLAN|UNIT|EQUIP(?:MENT)?\.?|ITEM|TAG|MARK) ?(?:NO\.?|NUMBER|#|TAG|MARK|ID)|DESIGNATION|SYMBOL|UNIT)", re.I)
UNIT = re.compile(r"[A-Z]{1,5}-?\d{1,3}(?:-\d{1,3})?[A-Z]?")


def _sideways(sh, title=None):
    """A table that stands on its side: MARK EF-1 EF-2 on its first line, and a line for each thing said of them. Returned as if it stood upright."""
    size = lambda ln: ln[3] - ln[1]
    for head in sorted(sh.lines, key=lambda ln: (ln[1], ln[0])):
        if not UNIT_NO.fullmatch(head[4].strip(" :.")) or title and not (title[0][3] - 2 < head[1] < title[0][3] + 60 and title[0][0] - 500 < head[0] < title[0][2]):
            continue
        cy, h = (head[1] + head[3]) / 2, size(head)
        units = sorted(ln for ln in sh.lines if abs((ln[1] + ln[3]) / 2 - cy) < .5 * h and ln[0] > head[2])
        keep = []
        for ln in units:            # code after code, side by side
            if not UNIT.fullmatch(ln[4].strip()) or keep and ln[0] - keep[-1][2] > 400:
                break
            keep.append(ln)
        if not keep or len(keep) < len(units) and units[len(keep)][0] - keep[-1][2] < 60 or keep[0][0] - head[2] > 500 or len({k[4] for k in keep}) < len(keep):
            continue
        right = keep[-1][2] + (keep[-1][2] - keep[-2][2] if len(keep) > 1 else 120)
        below = sorted((ln for ln in sh.lines if ln[1] > cy and head[0] - 6 < ln[0] < right), key=lambda ln: ln[1])
        names, cells, last = [], [], head[3]
        for ln in below:
            if ln[1] - last > 2.6 * h or re.match(r"NOTES?\s*:|(?:GENERAL|SEE) |\d{1,2}\.(?:\s|$)", ln[4]) or len(names) > 60:
                break
            if ln[0] < keep[0][0] - 12 and abs(ln[0] - head[0]) < 6:
                names.append(((ln[1] + ln[3]) / 2, ln[4]))
                cells.append([""] * len(keep))
            last = max(last, ln[3])
        if len(names) < 4:
            continue
        for ln in below:
            y = (ln[1] + ln[3]) / 2
            at = [i for i, (p, _) in enumerate(names) if y > p - .6 * h]
            if ln[1] > last or not at or ln[0] < keep[0][0] - 12 and abs(ln[0] - head[0]) < 6 or ln[0] < head[2] - 5:
                continue
            i = min(range(len(keep)), key=lambda i: min(abs(ln[0] - keep[i][0]), abs((ln[0] + ln[2]) / 2 - (keep[i][0] + keep[i][2]) / 2)))
            c = cells[at[-1]]
            c[i] = f"{c[i]} {ln[4]}".strip()
        if sum(1 for c in cells if any(c)) < .7 * len(cells):
            continue
        cols = [(head[0], head[1], head[2], head[3], "MARK", [])] + [(head[0], head[1], right, head[3], t, []) for _, t in names]
        rows = [{"y0": head[1], "y1": last, "cells": [k[4].strip(), *(c[i] for c in cells)], "spill": [], "guessed": False} for i, k in enumerate(keep)]
        return cols, head[3], rows
    return None


def _lettered(sh, title):
    """A schedule written out as paragraphs, each opening with its mark: BFP-1: REDUCED PRESSURE BACKFLOW PREVENTER, ..."""
    (tx0, ty0, tx1, ty1), _, kind = title
    if kind not in ("plumbing", "equipment", "unsure"):
        return None
    limit = min([t[1] - 1 for t in sh.stops if t[1] > ty1 + 4 and abs(t[0] - tx0) < 250], default=sh.H)
    near = sorted((ln for ln in sh.lines if ty1 < ln[1] < limit and tx0 - 10 < ln[0] < tx0 + 90), key=lambda ln: ln[1])
    rows, last = [], ty1
    for ln in near:
        if ln[1] - last > max(60, 5 * (ln[3] - ln[1])):
            break
        m = re.match(r"([A-Z]{1,5}-(?:[A-Z]-)?\d{1,2}[A-Z]?):\s*(\S.*)", ln[4])
        if m:
            rows.append({"y0": ln[1], "y1": ln[3], "cells": [m[1], m[2]], "spill": [], "guessed": False, "x": ln[0]})
        elif rows and abs(ln[0] - rows[-1]["x"]) < 4 and len(ln[4]) > 8:
            rows[-1]["cells"][1] += " " + ln[4]
            rows[-1]["y1"] = ln[3]
        last = ln[3]
    if not rows:
        return None
    for r in rows:
        r.pop("x")
    right = max(ln[2] for ln in near if ln[1] <= rows[-1]["y1"])
    return [(tx0, ty1, tx0 + 1, rows[0]["y0"], "MARK", []), (tx0, ty1, right, rows[0]["y0"], "DESCRIPTION", [])], rows[0]["y0"] - 2, rows


def _listed(sh, title):
    """A schedule written as a list: a mark at the left and its description to the right, with no headings."""
    (tx0, ty0, tx1, ty1), _, kind = title
    if kind not in ("plumbing", "lighting", "fixture", "material", "accessory", "equipment"):
        return None
    size = ty1 - ty0
    limit = min([t[1] - 1 for t in sh.stops if t[1] > ty1 + 4 and abs(t[0] - tx0) < 250], default=sh.H)
    box = sh.rules.cell((tx0 + tx1) / 2, (ty0 + ty1) / 2)
    if None not in box and 0 < tx0 - box[0] < 250 and box[2] - box[0] < 900:
        tx0 = box[0]                # a title centered over its list
    near = sorted((ln for ln in sh.lines if ty1 < ln[1] < limit and tx0 - 40 <= ln[0] <= tx0 + 60 and CODE.fullmatch(ln[4].strip(" :.")) and re.search(r"\d", ln[4])), key=lambda ln: ln[1])
    if len(near) < 2 or near[0][1] - ty1 > 6 * size + 20:
        return None
    x = near[0][0]
    marks = sorted((ln for ln in sh.lines if near[0][1] <= ln[1] < limit and abs(ln[0] - x) < 8 and CODE.fullmatch(ln[4].strip(" :."))), key=lambda ln: ln[1])
    body = [ln for ln in sh.lines if marks[0][1] - 3 <= ln[1] < limit and max(m[2] for m in marks) < ln[0] < x + 160]
    if len(marks) < 2 or len(body) < len(marks):
        return None
    level = [ln for ln in body if ln[1] < marks[-1][3] + 2]     # not the numbered notes further down the sheet
    if len(level) < len(marks):
        level = body
    left = min(ln[0] for ln in level)
    right = max(ln[2] for ln in level if ln[0] < left + 12) + 1
    cols = [(x - 3, ty1, left - 2, marks[0][1] - 2, "MARK", []), (left - 2, ty1, right, marks[0][1] - 2, "DESCRIPTION", [])]
    rows, last = [], marks[-1][3]
    for ln in sorted(body, key=lambda ln: ln[1]):       # the last description ends at a gap
        if ln[1] > marks[-1][1] - 2:
            if ln[1] - last > 1.6 * (ln[3] - ln[1]):
                break
            last = ln[3]
    for a, b in zip(marks, [m[1] for m in marks[1:]] + [last + 2.5]):
        rows.append(sh._row(cols, a[1] - 2, b - 2, True))
    said = [r["cells"] for r in rows]
    if sum(1 for m, _ in said if not CODE.fullmatch(m.strip(" :."))) * 4 > len(said) or sum(1 for _, d in said if re.search(r"\b(?:PLANS?|SECTIONS?|ELEVATIONS?|DETAILS?|NOTES)\b", d[:60])) * 2 > len(said):
        return None                 # cards side by side, or a list of drawings
    return cols, marks[0][1] - 2, rows


SIZED = re.compile(r"(?:([A-Z]{1,2}-?\d{0,2}|\d{1,3}[A-Z]?)[.:)]?\s+)?((?:\d{1,2}|[gG])['\u2019]\s?-?(?:\d{1,2}|[oO])[\"\u201d]? ?[xX\u00d7] ?\d{1,2}['\u2019]\s?-?\d{1,2}[\"\u201d]?)(?:\s+(.*))?", re.S)
COUNTED = re.compile(r"\((\d{1,3})\)\s+(\S.*[A-Za-z]{3}.*)")


def _lines_said(sh, title):
    """A short schedule with neither boxes nor headings, a line for each thing: 1. 12'0" x 7'0" WOOD SLIDING DOOR for doors and windows, and for
    accessories the count first, (2) 36" GRAB BARS."""
    (tx0, ty0, tx1, ty1), _, kind = title
    rx = SIZED if kind in ("door", "window") else COUNTED if kind == "accessory" else None
    if not rx:
        return None
    by, near = [], sorted((ln for ln in sh.lines if ty1 - 2 < ln[1] < ty1 + 900 and tx0 - 60 < ln[0] < tx0 + 130), key=lambda ln: (round((ln[1] + ln[3]) / 4), ln[0]))
    for ln in near:                 # a mark set apart from its line, and a line that comes in pieces
        if by and abs((ln[1] + ln[3]) / 2 - (by[-1][1] + by[-1][3]) / 2) < .4 * (ln[3] - ln[1]):
            by[-1] = (min(by[-1][0], ln[0]), min(by[-1][1], ln[1]), max(by[-1][2], ln[2]), max(by[-1][3], ln[3]), f"{by[-1][4]} {ln[4]}" if ln[0] > by[-1][0] else f"{ln[4]} {by[-1][4]}")
        else:
            by.append(ln)
    got, last = [], ty1 + 2.5 * (ty1 - ty0)
    for ln in by:
        m = rx.fullmatch(ln[4].strip())
        if ln[1] > last:
            break
        if m:
            got.append((ln, m))
            last = ln[3] + 1.8 * (ln[3] - ln[1])
        elif got:                   # a note under the list, or the rest of a line
            break
    if len(got) < 3 or max(ln[0] for ln, _ in got) - min(ln[0] for ln, _ in got) > 12:
        return None
    x0, x1, top = min(ln[0] for ln, _ in got) - 2, max(ln[2] for ln, _ in got) + 2, got[0][0][1] - 1
    if rx is SIZED and sum(1 for _, m in got if m[1]) < .7 * len(got):
        return None
    figure = lambda t: re.sub(r"(?<=['\u2019])[oO]", "0", re.sub(r"^[gG](?=['\u2019])", "9", t))        # read from a picture: g'o for 9'0
    cells = [[m[1] or "", figure(m[2]), m[3] or ""] if rx is SIZED else [m[1], m[2]] for _, m in got]
    cols = [(x0, ty1, x1, top, n, []) for n in (("MARK", "SIZE", "DESCRIPTION") if rx is SIZED else ("QTY", "DESCRIPTION"))]
    return cols, top, [{"y0": ln[1], "y1": ln[3], "cells": c, "spill": [], "guessed": False} for (ln, _), c in zip(got, cells)]


def _boxed(sh, title):
    """A legend in ruled boxes with no headings: a code, what it is, and its maker and color on each line."""
    (tx0, ty0, tx1, ty1), _, kind = title
    if kind not in ("material", "finish", "plumbing", "lighting", "fixture"):
        return None
    box = sh.rules.cell((tx0 + tx1) / 2, (ty0 + ty1) / 2)
    if None in box or box[2] - box[0] > 900:
        return None
    x0, x1, y, cols, rows = box[0], box[2], box[3], None, []
    while len(rows) < 80:
        end = sh.rules.cell(x1 - 3, y + 3)          # the last cell sets the row: a color patch can stand in the first
        if None in end or end[2] < x1 - 2 or end[2] > x1 + 2 or end[3] - end[1] < 5 or end[3] - end[1] > 200:
            break
        edges, x = [], x0
        while x < x1 - 3 and len(edges) < 6:
            c = sh.rules.cell(x + 2, y + 3)
            if None in c or c[2] <= x:
                return None
            edges.append((x, c[2]))
            x = c[2]
        if not 2 <= len(edges) <= 5 or cols and (len(cols) != len(edges) or any(abs(c[2] - e[1]) > 3 for c, e in zip(cols, edges))):
            break
        cols = cols or [(a, ty1, b, y, n, []) for (a, b), n in zip(edges, ["CODE", "DESCRIPTION", *["REMARKS"] * 3])]
        rows.append(sh._row(cols, y, end[3], False))
        y = end[3]
    marks = [r["cells"][0].strip(" :.") for r in rows]
    if len(rows) < 2 or sum(1 for m in marks if CODE.fullmatch(m)) < .75 * len(marks) or not any(re.search(r"\d", m) for m in marks) or any(len(r["cells"][1]) < 3 for r in rows):
        return None
    return cols, cols[0][3], rows


def _blocks(sh, title):
    """A finish legend set out in small boxes or columns (FLOOR, WALLS, CEILINGS, each with its codes): one list, box by box."""
    (tx0, ty0, tx1, ty1), _, kind = title
    if kind not in ("material", "finish"):
        return None
    top = sh.rules.cell((tx0 + tx1) / 2, (ty0 + ty1) / 2)
    if None in top or top[2] - top[0] > 1300:
        return None
    x0, x1, limit = top[0], top[2], min([t[1] - 1 for t in sh.stops if t[1] > ty1 + 4 and top[0] < t[0] < top[2]], default=sh.H)
    boxes, y = [], top[3]
    for _ in range(12):             # bands of boxes, one under the other, as wide as the title's box
        band, x = [], x0
        while x < x1 - 3 and len(band) < 16:
            c = sh.rules.cell(x + 2, y + 3)
            if None in c or c[2] <= x or c[2] > x1 + 3 or c[3] > limit + 40:
                band = []
                break
            band.append(c)
            x = c[2]
        if not band:
            break
        boxes += [b for b in band if b not in boxes]
        y = min(b[3] for b in band)
        if len(boxes) > 60:
            break
    rows, seen, odd = [], 0, 0
    for i, b in enumerate(boxes):
        ws = [w for w in sh.within(*b) if len(w[4]) < 3 or w[2] - w[0] > .7 * (w[3] - w[1])]       # not the sideways name of the box
        side = [w[4] for w in sh.within(*b) if w not in ws]
        lines = []
        for w in sorted(ws, key=lambda w: (w[1] + w[3]) / 2):
            if lines and (w[1] + w[3]) / 2 - lines[-1][0] < .5 * (w[3] - w[1]):
                lines[-1][1].append(w)
            else:
                lines.append([(w[1] + w[3]) / 2, [w]])
        if side and not lines:
            rows.append({"y0": b[1], "y1": b[3], "group": " ".join(side)})
            continue
        for _, ln in lines:
            ln.sort()
            m = ln[0][4].strip(" :.-")
            y0, y1 = min(w[1] for w in ln) - 1, max(w[3] for w in ln) + 1
            if re.fullmatch(r"[A-Z]{1,3}-?[Ilit|]", m) and len(ln) > 1 and ln[1][0] - ln[0][2] > .8 * (ln[0][3] - ln[0][1]):       # F1 read as FI
                m = m[:-1] + "1"
            if re.fullmatch(r"[A-Z]{1,4}-?\d{1,3}[A-Z]?", m) and len(ln) > 1:
                rows.append({"y0": y0, "y1": y1, "cells": [m, " ".join(w[4] for w in ln[1:])], "spill": [], "guessed": False, "at": ln[1][0]})
                seen += 1
            elif rows and rows[-1].get("cells") and ln[0][0] > rows[-1]["at"] - 6 and rows[-1]["y1"] > y0 - 6:       # the description goes on
                rows[-1]["cells"][1] += " " + " ".join(w[4] for w in ln)
                rows[-1]["y1"] = y1
            elif len(ln) <= 3 and re.fullmatch(r"[A-Z &/:]{3,30}", " ".join(w[4] for w in ln)):
                rows.append({"y0": y0, "y1": y1, "group": " ".join(w[4] for w in ln).strip(" :")})
            else:
                odd += 1
    if seen < 4 or odd > .5 * seen:
        return None
    for r in rows:
        r.pop("at", None)
    return [(x0, ty1, x1, top[3], "CODE", []), (x1 - 1, ty1, x1, top[3], "DESCRIPTION", [])], top[3], rows


def _folded(cols, rows):
    """A table whose headings stand twice side by side (MARK ITEM MARK ITEM) is one list folded in two."""
    names = [c[4].upper() for c in cols]
    n = next((k for k in range(2, len(names) // 2 + 1) if not len(names) % k and names == names[:k] * (len(names) // k) and any(names)), 0)
    if not n:
        return cols, rows
    out = []
    for i in range(0, len(names), n):
        for r in rows:
            if "group" in r:
                if not i:
                    out.append(r)
            elif any(r["cells"][i:i + n]):
                out.append({**r, "cells": r["cells"][i:i + n], "spill": [s - i for s in r["spill"] if i <= s < i + n]})
    return cols[:n], out


def read(words, drawings, W, H, chars=None, hollow=None):
    """Every schedule on a sheet: [{title, kind, bbox, columns: [{name, over}], rows: [{y0, y1, cells, spill, guessed} or {y0, y1, group}], ruled}]."""
    words = undelta(words, drawings)
    if chars:
        words = _raised(chars.page, words)
    lean = _leaning(chars.page) if chars else []
    slopes = [(a[0], a[1], b[0], b[1]) for d in drawings if lean for it in d["items"] if it[0] == "l" for b, a in [sorted((it[1], it[2]), key=lambda v: v[1])] if a[1] - b[1] > 20 and b[0] - a[0] > 8]
    if lean:                        # their words stand across several columns: no line of words is made of them
        on = lambda w, q: w[4] in q["text"] and abs((w[0] + w[2]) / 2 - q["x"] - (q["y"] - (w[1] + w[3]) / 2) * q["run"]) < q["size"] and q["bbox"][1] - 2 < (w[1] + w[3]) / 2 < q["bbox"][3] + 2
        words = [w for w in words if not any(on(w, q) for g in lean for q in g)]
    sh = _Sheet(words, Rules([]), [], W, H)
    loose = heads(sh.lines)
    if not sh.titles and not loose and not _named(sh.lines) and not _just_sizes(sh.lines):
        return []
    import schedgrid        # it is built on what stands above
    segs, dots = segments(drawings)
    more = _captions(sh, segs, words, W, H)     # may also take a title away
    sh.titles += more
    out = _titled(sh, segs, dots, words, W, H, chars, lean and (lean, slopes)) if sh.titles else []
    loose = [r for r in loose if not any(o["bbox"][0] - 5 < r[0][0] < o["bbox"][2] and o["bbox"][1] - 5 < r[0][1] < o["bbox"][3] + 5 for o in out)]
    for t in _untitled(loose, segs, dots, words, W, H) if loose else ():
        b = t["bbox"]
        if not any(min(b[2], o["bbox"][2]) - max(b[0], o["bbox"][0]) > .3 * (b[2] - b[0]) and min(b[3], o["bbox"][3]) - max(b[1], o["bbox"][1]) > .3 * (b[3] - b[1]) for o in out):
            out.append(t)
    out = out + _numbers(sh, Rules(segs, None, words), out)
    out = out + schedgrid.more(words, segs, dots, W, H, out, hollow)
    out += _boxes_beside(sh, Rules(segs, None, words), _codelists(sh, out, Rules(segs, None, words)))
    area = lambda q: max(0, q[2] - q[0]) * max(0, q[3] - q[1])
    for t in sorted(out, key=lambda t: area(t["bbox"])):      # two tables read from the same boxes: the one that takes in less of the sheet goes
        b = t["bbox"]
        if any(o is not t and area(o["bbox"]) > area(b) and area((max(b[0], o["bbox"][0]), max(b[1], o["bbox"][1]), min(b[2], o["bbox"][2]), min(b[3], o["bbox"][3]))) > .3 * area(b)
               and len(o["rows"]) >= 3 for o in out):
            out.remove(t)
    first = lambda t: [r["cells"][0] for r in t["rows"] if r.get("cells")]
    for t in sorted(out, key=lambda t: t["bbox"][1])[1:]:     # further columns of a table, set under it as blocks that begin with the same marks
        if not TITLE.search(t["title"] or "") and schedgrid.again(first(t), [first(o) for o in out if o is not t and o["bbox"][1] < t["bbox"][1] - 5
                and o["bbox"][0] < t["bbox"][2] - 5 and o["bbox"][2] > t["bbox"][0] + 5 and TITLE.search(o["title"] or "")]):
            out.remove(t)
    if codeform(sh.lines):          # its boxes are nobody's schedules
        out = [t for t in out if TITLE.search(t["title"] or "")]
    out = [t for t in out if not sheetlist(first(t), ["/".join([*c["over"], c["name"]]) for c in t["columns"]], t["title"])]
    out = [t for t in out if t["kind"] not in ("finish", "material", None, "unsure") or not walltypes(["/".join([*c["over"], c["name"]]) for c in t["columns"]])]
    out = [t for t in out if t["kind"] != "door" or not egress(["/".join([*c["over"], c["name"]]) for c in t["columns"]])]
    # a few lines that explain something under a name that mentions finishes: no code and no room number stands in them
    coded = lambda t: any(re.fullmatch(r"[A-Z]{0,6}[- ]?\d{1,4}[A-Z]?|[A-Z]{1,5}", (x or "").strip()) for r in t["rows"] if r.get("cells") for x in r["cells"][:2])
    out = [t for t in out if t["kind"] not in ("finish", "material") or len(t["rows"]) > 6 or coded(t)
           or any(re.search(r"FLOOR|FLR|BASE|WALL|CEILING|CLG|FINISH|MATERIAL|COLOU?R|MANUF|DESCRIPTION", " ".join([c["name"], *c["over"]]), re.I) for c in t["columns"])]
    # hardware sets: boxes of counts and parts under no schedule name, the same small counts over and over where marks should stand
    out = [t for t in out if TITLE.search(t["title"] or "") or len(first(t)) < 4 or not all(re.fullmatch(r"\d{1,2}", m.strip()) for m in first(t)) or len(set(first(t))) * 2 > len(first(t))]
    marks = lambda t: {re.sub(r"\W", "", m.upper()) for m in first(t)} - {""}
    for t in [t for t in out if t["kind"] == "plumbing" and re.search(r"\bFIXTURES? CONNECTIONS?\b", t["title"] or "", re.I)]:     # the pipes to each fixture: read only where it is also the list of the fixtures
        others = set().union(*(marks(o) for o in out if o is not t and o["kind"] in ("plumbing", "fixture") and not re.search(r"\bCONNECTIONS?\b", o["title"] or "", re.I)))
        if len(marks(t) & others) >= .4 * len(marks(t)) or sum(1 for m in marks(t) if re.fullmatch(r"[A-Z]{1,5}\d{0,3}[A-Z]?", m)) * 2 < len(marks(t)) or not any(re.search(r"DESCRIPTION|\bFIXTURE\b", c["name"], re.I) for c in t["columns"]):
            out.remove(t)
    strokes = _strokes(drawings) if out else ()
    for t in out:
        _struck(t, words, strokes)
        if not (t["title"] or "").strip():
            t["title"] = _named_below(sh.lines, t["bbox"], t["kind"]) or _strip(sh.lines, segs, t, out) or t["title"]
    # the sheet index names a sheet MECHANICAL SCHEDULES and lists the next sheets under it
    return [t for t in out if len(t["columns"]) > 2 or not INDEXED.fullmatch(re.sub(r"\s+", " ", t["title"] or "").strip())]


def _named_below(lines, box, kind):
    """The name set right under a table instead of over it: DOOR SCHEDULE under the last row of the doors."""
    under = [ln for ln in lines if -2 < ln[1] - box[3] < 4 * (ln[3] - ln[1]) and box[0] - 20 < ln[0] and ln[2] < box[2] + 20 and TITLE.search(ln[4]) and len(ln[4]) < 60 and not MENTION.search(ln[4]) and kind_of(ln[4]) == kind]
    return re.sub(r"\s+", " ", min(under, key=lambda ln: ln[1])[4]).strip() if under else ""


def _strip(lines, segs, table, tables):
    """The name of a table in the numbered strip that closes its part of the sheet, blank paper between them: 1 | DOOR SCHEDULE."""
    box, rules = table["bbox"], None
    for ln in sorted((ln for ln in lines if ln[1] > box[3] - 2 and box[0] - 20 < ln[0] < box[0] + 150 and len(ln[4]) < 60 and TITLE.search(ln[4]) and not MENTION.search(ln[4])), key=lambda ln: ln[1]):
        rules = rules or Rules(segs)
        c = rules.cell((ln[0] + ln[2]) / 2, (ln[1] + ln[3]) / 2)
        c = (*c[:2], box[2], c[3]) if c[2] is None else c       # open at the end of the sheet
        if None in c or c[3] - c[1] > 4 * (ln[3] - ln[1]) or c[2] - c[0] < .6 * (box[2] - box[0]) or abs(c[2] - box[2]) > 20:
            continue
        if not any(re.fullmatch(r"\d{1,2}", q[4].strip()) and box[0] - 20 < q[0] and q[2] < c[0] + 3 and c[1] < (q[1] + q[3]) / 2 < c[3] for q in lines):
            continue
        if kind_of(ln[4]) != table["kind"] or any(o is not table and box[3] - 2 < o["bbox"][1] < ln[1] and o["bbox"][0] < c[2] and o["bbox"][2] > box[0] for o in tables):
            return ""
        return re.sub(r"\s+", " ", ln[4]).strip()
    return ""


def banner(cell, box):
    """Whether a title stands in a long flat box that runs well past it on both sides, over the list it names."""
    return None not in cell and cell[2] - cell[0] > 2.5 * (box[2] - box[0]) and cell[3] - cell[1] < 4 * (box[3] - box[1]) and cell[0] < box[0] - 40 and cell[2] > box[2] + 40


def walltypes(heads):
    """Whether headings are those of a table of wall types (STUD WIDTH, GYP. BD., STC RATING): how walls are built, not what is bought by the piece."""
    said = " / ".join(re.sub(r"\s+", " ", h or "").upper() for h in heads)
    return bool(re.search(r"\bSTUDS?\b", said)) and bool(re.search(r"\bSTC\b|\bGYP|\bUL\b|\bINSUL", said))


def egress(heads):
    """Whether headings are those of a count of the ways out (DOOR WIDTH, CLEAR WIDTH, EXIT CAPACITY): the doors in it are in the door schedule as well."""
    said = " / ".join(re.sub(r"\s+", " ", h or "").upper() for h in heads)
    return bool(re.search(r"CAPACITY|\bOCCUPAN(?:T|CY|TS)\b", said)) and bool(re.search(r"EGRESS|\bEXIT", said)) and not re.search(r"\bFRAME|\bMATERIAL|\bHARDWARE|\bHDW|\bFINISH", said)


def sheetlist(marks, heads=(), title=""):
    """Whether the marks of a table are the numbers of drawing sheets (G-001, S-101, A-601) of several trades, or of one under
    a heading that says sheet, drawing or file: the list of sheets."""
    if re.search(r"\b(?:SHEET|DRAWING)S? (?:INDEX|LIST)\b|\b(?:INDEX|LIST) OF (?:SHEETS|DRAWINGS)\b", title or "", re.I):
        return True                 # SHEET INDEX - ARCHITECTURAL AND EQUIPMENT: the name says it
    if any(re.search(r"\b(?:SHEET|DRAWING)S? (?:INDEX|LIST)\b", h or "", re.I) for h in heads):
        return True                 # DRAWING INDEX over all of its columns
    named = [re.sub(r"\s+", " ", w).upper().strip(" .:") for h in heads for w in (h or "").split("/")]
    if any(re.fullmatch(r"(?:SHEET|SHT|DRAWING|DWG) (?:NO|NUMBER|#)", h) for h in named) and any(re.fullmatch(r"(?:SHEET|DRAWING) (?:TITLE|NAME)", h) for h in named):
        return True                 # SHEET NO. beside SHEET TITLE
    plain = [m.strip() for m in marks if re.fullmatch(r"[A-Z]{1,3}-?\d{2,3}[A-Z]?", (m or "").strip())]
    if not any(re.search(r"\bMODEL\b|\bMFR\b|MANUFACTURER", h) for h in named) and len(plain) >= 12 and len(plain) >= .8 * len(marks) and len({re.match(r"[A-Z]+", m)[0] for m in plain}) >= 5 and sum(1 for m in plain if re.match(r"[A-Z]{2}", m)) >= .3 * len(plain):
        return True                 # FP102, PL101, MD100, EL102A: many trades
    hit = [m for m in marks if re.fullmatch(r"[A-Z]{1,2}-\d{3}[A-Z]?", (m or "").strip())]
    said = any(re.search(r"\b(?:SHT|SHEET|DWG|DRAWING|FILE)\b", h or "", re.I) for h in heads)
    return len(hit) >= (2 if said else 4) and len(hit) >= .6 * len(marks) and (said or len({m.strip()[0] for m in hit}) >= 3)


def codeform(lines):
    """Whether a sheet carries the building code summary a city wants filled in: allowable areas, exits and energy, in ruled boxes that look like schedules."""
    return len({m[0].upper() for ln in lines for m in [re.search(r"METHOD OF COMPLIANCE|U-VALUE OF (?:TOTAL )?ASSEMBLY|BUILDING CODE SUMMARY|OCCUPANCY INFORMATION|ALLOWABLE (?:AREA|HEIGHT)|LIFE SAFETY PLAN SHEET|ENERGY COST BUDGET|LOW-E REQUIRED|SPECIAL OCCUPANCY|PRIMARY OCCUPANCY", ln[4], re.I)] if m}) >= 3


LISTED = re.compile(r"[A-Z]{1,6}(?:-?\d{1,2}[A-Z]?)?")


BLOCK = re.compile(r"([A-Z]{1,6}(?: ?- ?(?:\d{1,2}[A-Z]?|X)|\d{1,2}))(?: \(.{2,40}\))?")


PART = [("ROOM", r"(?:ROOM|SPACE|AREA|LOCATION)S?(?: NAMES?)?"), ("FLOOR", r"FLOOR(?:S|ING)?(?: FINISH(?:ES)?)?"), ("BASE", r"(?:WALL )?BASES?(?: FINISH(?:ES)?)?"), ("TRIM", r"TRIM|MOU?LDINGS?"),
        ("WALLS", r"WALLS?(?: FINISH(?:ES)?)?"), ("CEILING", r"(?:CEILINGS?|CLG\.?)(?: FINISH(?:ES)?)?"), ("DOORS", r"DOORS?"), ("WINDOWS", r"WINDOWS?")]


def _inch(t):
    """A thickness whose fraction came apart, as headings lettered up the sheet often do: 3 4" is 3/4", 2 1 4" and 214" are 2 1/4"."""
    t = re.sub(r"^(\d) ?([1357]) ?([248]|16)\"", r'\1 \2/\3"', t)
    return re.sub(r"^([1357]) ?([248]|16)\"(?= *(?:SHEET|GYP|G\.?W|W\.?R|F\.?C|DRY|PLY|\w*BOARD|CEM|OSB|CDX|\w*ROCK))", r'\1/\2"', t, flags=re.I)


def _upward(ws):
    """The words of a heading lettered up the sheet, in reading order, the short ones and the figures of its fractions with them."""
    if not any(len(w[4]) > 2 and w[3] - w[1] > 1.3 * (w[2] - w[0]) for w in ws):
        return _text(ws)
    lines = []
    for w in sorted(ws, key=lambda w: (w[0] + w[2]) / 2):
        if lines and (w[0] + w[2]) / 2 - lines[-1][0] < .75 * (w[2] - w[0]):
            lines[-1][1].append(w)
        else:
            lines.append([(w[0] + w[2]) / 2, [w]])
    out = []
    for _, row in lines:
        row.sort(key=lambda w: (-w[3], w[0]))
        for i in range(len(row) - 1):
            a, b = row[i], row[i + 1]
            if re.match(r"\d", a[4]) and re.match(r"\d", b[4]) and b[0] < a[0] and min(a[3], b[3]) - max(a[1], b[1]) > 0:
                row[i], row[i + 1] = b, a           # the upper figure of a fraction comes first
        out += [w[4] for w in row]
    return _clean(" ".join(out))


def _matrix(sh, title):
    """A finish schedule drawn as a chart: ROOMS, FLOOR, WALLS and CEILING along the top, a narrow column under each for every material, its name
    lettered up the sheet, and a dot where a room gets it. Given back as one box for the floor, base, walls and ceiling of each room."""
    (tx0, ty0, tx1, ty1), _, kind = title
    what = lambda t: next((k for k, rx in PART if re.fullmatch(rx, t.strip(" :").upper())), None)
    for ln in sorted((ln for ln in sh.lines if 0 < ln[1] - ty1 < 160 and tx0 - 900 < ln[0] < tx1 + 200 and what(ln[4]) == "ROOM"), key=lambda q: q[1]):
        r = sh.rules.cell((ln[0] + ln[2]) / 2, (ln[1] + ln[3]) / 2)
        if None in r or r[2] - r[0] > 500:
            continue
        y, x, parts = (ln[1] + ln[3]) / 2, r[2], []
        while len(parts) < 14:
            c = sh.rules.cell(x + 2, y)
            if None in c or c[2] <= x + 1 or c[2] - c[0] > 700 or not (k := what(_text(sh.within(*c)))):
                break
            parts.append((k, c))
            x = c[2]
        if len({k for k, _ in parts} & {"FLOOR", "WALLS", "CEILING", "BASE"}) < 2:
            continue
        cols, bottom = [], None
        for k, c in parts:
            x = c[0]
            while x < c[2] - 2 and len(cols) < 80:
                s = sh.rules.cell(x + 1.8, c[3] + 4)
                if None in s or s[2] <= x + 1 or s[3] - s[1] > 320 or s[2] > c[2] + 3:
                    break
                cols.append((k, s[0], s[2], _inch(_upward(sh.within(s[0], c[3], s[2], s[3])))))
                bottom, x = max(bottom or 0, s[3]), s[2]
        cols_of = lambda k: [q for q in cols if q[0] == k and q[3]]
        if bottom is None or sum(1 for k in ("FLOOR", "WALLS", "CEILING", "BASE") if len(cols_of(k)) >= 2) < 2:
            continue
        rows, y = [], bottom
        while len(rows) < 80:
            f = sh.rules.cell((r[0] + r[2]) / 2, y + 3)
            if None in f or f[3] <= y + 1 or f[3] - y > 120 or abs(f[0] - r[0]) > 4:
                break
            name, end = _text(sh.within(f[0], y, f[2], f[3])), f[3]
            got = defaultdict(list)
            for k, a, b, said in cols if name else ():
                ws = sorted(sh.within(a, y, b, end), key=lambda w: w[0])
                t = _text(ws)
                if re.search(r"\b(?:HEIGHT|HGT|HT)\b", said, re.I):
                    raised = len(ws) == 2 and all(w[4].isdigit() for w in ws) and ws[1][3] - ws[1][1] < .8 * (ws[0][3] - ws[0][1])
                    t = f"{ws[0][4]}'-{ws[1][4]}\"" if raised else t        # 8 with a small raised 0 is 8'-0"
                    if t and k == "CEILING":
                        got["CEILING HEIGHT"].append(t)
                elif any(a < p < b and y < q < end for p, q in sh.dots) or re.fullmatch(r"[Xx\u2022\u25cf\u2713\u2714]", t):
                    k = "BASE" if k == "TRIM" and re.search(r"\bBASE\b", said, re.I) else k
                    if said and k != "TRIM":
                        got[k].append(said)
            if name:
                rows.append({"y0": y, "y1": end, "cells": [name, *("; ".join(got[k]) for k in ("FLOOR", "BASE", "WALLS", "CEILING", "CEILING HEIGHT"))], "spill": [], "guessed": False})
            y = end
        if sum(1 for q in rows if any(q["cells"][1:5])) < max(2, .4 * len(rows)):
            continue
        return {"cols": [(r[0], r[1], r[2], bottom, "ROOM NAME", [])] + [(r[2], r[1], parts[-1][1][2], bottom, n, []) for n in ("FLOOR", "BASE", "WALLS", "CEILING", "CEILING HEIGHT")],
                "top": bottom, "rows": rows, "box": (r[0], ty0, parts[-1][1][2], y), "left": [k for k in ("DOORS", "WINDOWS") if cols_of(k)]}
    return None


def _raised(page, words):
    """Sizes lettered 3 with a small raised 0 by 7 with a small raised 0 come out of the PDF as 30 x 70. Put back as 3'-0" x 7'-0"."""
    fixed = {}
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", ()):
            sp, hit = ln["spans"], []
            if abs(ln["dir"][1]) > .01 or len(sp) < 3:
                continue
            for a, c in zip(sp, sp[1:]):
                m, n = re.search(r"(?<!\d)(\d{1,2})$", a["text"]), c["text"].strip()
                if m and re.fullmatch(r"\d|1[01]", n) and c["size"] < .82 * a["size"] and a["origin"][1] - c["origin"][1] > .15 * a["size"]:
                    hit.append((m[1], n, a["bbox"], c["bbox"]))
            if len(hit) == 2 and re.search(r"\d\s*[xX\u00d7]\s*\d", "".join(q["text"] for q in sp)):
                for ft, n, a, c in hit:
                    w = next((w for w in words if w[4] == ft + n and w[0] < c[0] + .5 and abs(w[2] - c[2]) < 1.5 and w[1] < (a[1] + a[3]) / 2 < w[3]), None)
                    if w:
                        fixed[id(w)] = (*w[:4], f"{ft}'-{n}\"", *w[5:])
    return [fixed.get(id(w), w) for w in words] if fixed else words


def _leaning(page):
    """Column headings lettered at a slant over a table, in groups that lean the same way from the same height. For each: its words, the middle of the
    lettering where it starts, and how far it goes sideways for each step up."""
    got = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", ()):
            c, s = ln["dir"]
            text = _clean("".join(q["text"] for q in ln["spans"]))
            if s < -.3 and c > .2 and re.search(r"[A-Za-z0-9]", text):
                o, z = ln["spans"][0]["origin"], ln["spans"][0]["size"]
                got.append({"text": text, "x": o[0] + .35 * z * s, "y": o[1] - .35 * z * c, "run": c / -s, "size": z, "bbox": ln["bbox"]})
    out = []
    for q in sorted(got, key=lambda q: q["x"]):
        g = next((g for g in out if abs(g[-1]["y"] - q["y"]) < 14 and abs(g[-1]["run"] - q["run"]) < .06 and q["x"] - g[-1]["x"] < 160), None)
        if g:
            g.append(q)
        else:
            out.append([q])
    return [g for g in out if len(g) >= 4]


def _slanted(sh, title, groups, slopes):
    """A schedule whose headings lean over it: a narrow column under each with a dot where it holds, and the plain columns (number, name, size)
    between them. The dots of a group (DOOR MATERIAL over ALUM, S.C. WOOD) come back as one box that says the words."""
    (tx0, ty0, tx1, ty1), _, kind = title
    cell, best = sh.rules.cell, None
    for g in groups:
        y = max(q["y"] for q in g)
        if ty0 - 5 < y < ty1 + 320 and g[0]["x"] - 700 < tx0 < g[-1]["x"] and (best is None or len(g) > len(best)):
            best = g
    if not best or kind not in ("door", "window", "finish"):
        return None
    run, foot = best[0]["run"], max(q["y"] for q in best)
    ends = [b for q in best if (b := cell(q["x"], q["y"])[3]) and b - q["y"] < 50]
    if not ends:
        return None
    top = max(set(ends), key=ends.count)            # the slanted part ends here, and the row with the plain headings starts
    for q in best:
        q["at"] = q["x"] - (top - q["y"]) * run
    reach = (best[0]["at"] - 700, best[-1]["at"] + 500)
    heads_in = lambda a, b: len({t for w in sh.within(reach[0], a, reach[1], b) if (t := w[4].upper().strip(".:/")) in HEADS and len(t) > 2})
    under_, over_ = cell(best[0]["at"], top + 3)[3], max(cell(best[0]["at"] - 60, top - 3)[1] or 0, top - 24)
    low0, head = top, under_ or top                 # MARK, NAME and SIZE stand in the row under the slanted part, or beside its foot
    if not under_ or under_ - top > 60 or heads_in(top, under_) < max(2, heads_in(over_, top) + 1):
        low0, head = over_, top
    if low0 == top and sum(1 for q in slopes if abs(q[1] - head) < 4 and best[0]["at"] - 100 < q[0] < best[-1]["at"] + 100) > 1:       # the lines lean on through the row under the names
        for q in best:
            q["at"] -= (head - top) * run
    y = head + 3
    lead = cell(best[0]["at"], y)
    x, cols = lead[0], []
    while x is not None and len(cols) < 6 and (c := cell(x - 2, y))[0] is not None and c[2] - c[0] < 600 and c[1] is not None and abs(c[1] - y + 3) < 3:
        cols.insert(0, (c[0], c[2]))
        x = c[0]
    x = lead[0]
    while x is not None and len(cols) < 70 and (c := cell(x + 2, y))[2] is not None and c[2] - c[0] < 700 and c[1] is not None and abs(c[1] - y + 3) < 3:
        cols.append((c[0], c[2]))
        x = c[2]
    for q in best:                  # a line between two columns drawn a hair out of plumb is no line to the rest of the reader
        c = next((c for c in cols if c[0] < q["at"] < c[1]), None)
        two = [o["at"] for o in best if c and c[0] < o["at"] < c[1]]
        if len(two) == 2 and c[1] - c[0] < 80:
            cols[cols.index(c):cols.index(c) + 1] = [(c[0], sum(two) / 2), (sum(two) / 2, c[1])]
    mine = [q for q in slopes if top - 26 < q[1] < head + 5 and cols[0][0] - 5 < q[0] < cols[-1][1] + 5 and abs((q[2] - q[0]) / max(1, q[1] - q[3]) - run) < .06]      # foot and tip of each

    def between(at, lines, a, b):
        """The words of a row of the head that has only slanted lines in it, over the column that comes down at this place."""
        y = (a + b) / 2
        have, x = [q[0] + (q[1] - y) * run for q in lines], at + (head - y) * run
        l, r = max((v for v in have if v < x), default=None), min((v for v in have if v > x), default=None)
        return _text(sh.within(l, a, r, b)) if l is not None and r is not None and r - l < 400 else ""
    tip = min((q[3] for q in mine), default=0)
    short = min((q[3] for q in mine if q[3] > tip + 8), default=None)
    high = [q for q in mine if q[3] < tip + 4] if short and short - tip < 90 else []        # these go on past the names: they part DOOR MATERIAL from FRAME MATERIAL
    long = [q for q in mine if q[1] > head - 4] if head - low0 > 8 and any(q[1] < low0 + 4 for q in mine) else []       # and these part FLOOR from BASE in the row under them
    named = []
    for a, b in cols:
        mid = (a + b) / 2
        over = next((q for q in sorted(best, key=lambda q: abs(q["at"] - mid)) if a - 1 < q["at"] < b + 1), None)
        r = cell(mid, head - 3) if low0 == top else (a, 0, b, 0)
        low = between(mid, long, low0, head) if len(long) > 1 else ""
        low = low or (_text(sh.within(r[0], low0, r[2], head)) if None not in r and r[2] - r[0] < 700 and not (over and r[2] - r[0] > 60 and long) else "")
        if not low and long and b - a > 60:         # beside the slanted lines: from the last of them to the end of the column
            low = _text(sh.within(a + (head - low0) / 2 * run * any(abs(q[0] - a) < 3 for q in long), low0, b, head))
        if b - a > 60 or not over and (low and b - a > 30 or not named or not long):                  # a column that is wide, or has no slanted name, is headed in the row under them
            named.append((a, b, _inch(low) or ("" if named else "#"), None))
        elif not over:
            named.append((a, b, "", None))
        elif len(low) > 2:                          # FLOOR under the names of its materials
            named.append((a, b, over["text"], low))
        else:
            named.append((a, b, over["text"], between(mid, high, tip, short) if len(high) > 1 else ""))
    marked = [c for c in named if c[3] is not None]
    if len(marked) < 4 or len(marked) == len(named):
        return None
    word = lambda q: q.upper().strip(" .:")
    what = {"FLOORS": "FLOOR", "WALL": "WALLS", "CEILINGS": "CEILING", "CLG": "CEILING"}
    order, plan = [], []
    for i, (a, b, name, group) in enumerate(named):
        dot = group is not None
        if dot:
            group = what.get(word(group), word(group)) if kind == "finish" else word(group) or ("HARDWARE" if kind == "door" else "TYPE")
        plan.append((a, b, name, group if dot else None))
        key = group if dot else (i, name)
        if key not in order and (dot or name):
            order.append(key)
    if kind == "finish" and len({k for k in order if k in ("FLOOR", "BASE", "WALLS", "CEILING")}) < 2:
        return None
    rows, yy, x = [], head, (cols[0][0] + cols[0][1]) / 2
    while len(rows) < 120:
        c = cell(x, yy + 3)
        far = cell((cols[-1][0] + cols[-1][1]) / 2, yy + 3)
        if None in c or c[3] <= yy + 1 or c[3] - yy > 90 or abs(c[0] - cols[0][0]) > 4 or None in far or abs(far[0] - cols[-1][0]) > 4 or abs(far[3] - c[3]) > 4:
            break
        end, got = c[3], defaultdict(list)
        for i, (a, b, name, group) in enumerate(plan):
            t = _text(sh.within(a, yy, b, end))
            if group is None:
                got[i, name].append(t)
            elif any(a < p < b and yy < q < end for p, q in sh.dots) or re.fullmatch(r"[Xx\u2022\u25cf\u2713\u2714]", t):
                if name:
                    got[group].append(name)
            elif t and t not in "-":
                got[group].append(f"{name}: {t}" if name else t)
        rows.append({"y0": yy, "y1": end, "cells": ["; ".join(got[k]) for k in order], "spill": [], "guessed": False})
        yy = end
    rows = [r for r in rows if any(r["cells"])]
    if len(rows) < 2 or sum(1 for r in rows if any(r["cells"][i] for i, k in enumerate(order) if isinstance(k, str))) < max(2, .4 * len(rows)):
        return None
    left, right = cols[0][0], cols[-1][1]
    order = [k if isinstance(k, str) else k[1] for k in order]
    if (m := re.fullmatch(r"(#|NO\.?|MARK|NUMBER) ((?:ROOM )?NAME|ROOM|SPACE)", order[0], re.I)) and sum(1 for r in rows if re.match(r"[A-Z]?-?\d+[A-Z]? ", r["cells"][0])) > .7 * len(rows):       # 101 and OFFICE stand in one box
        order[:1] = [m[1], m[2]]
        for r in rows:
            one = re.match(r"([A-Z]?-?\d+[A-Z]?) (.*)", r["cells"][0])
            r["cells"][:1] = [one[1], one[2]] if one else ["", r["cells"][0]]
    return {"cols": [(left, top, right, head, k, []) for k in order], "top": head, "rows": rows, "box": (left, min(ty0, min(q["bbox"][1] for q in best)), right, yy)}


def _codeblocks(near, plain=False):
    """A finish list set out as blocks: a code on a line of its own (P-1), and under it lines that say what it is, each led by a word
    and a colon (MANUFACTURER: ..., COLOR: ...). [(code line, [lines under it])] or [] where the list is not of that kind. plain: the lines
    under the codes are plain words (VCT-1 over LUXURY VINYL TILE), so every code has to be one with a figure and to have them."""
    codes = [ln for ln in near if BLOCK.fullmatch(ln[4].strip())]
    out, told = [], 0
    for c in codes:
        high = c[3] - c[1]
        col = sorted((ln for ln in near if abs(ln[0] - c[0]) < 3 and ln[1] > c[1] + 1), key=lambda q: q[1])
        if not plain and not any(ln[1] - c[3] < 1.2 * high for ln in col):     # ACM-1 in a box, DESC.: and MANUF.: beside it from the same line on
            lead = next((ln for ln in near if 0 < ln[0] - c[2] < 60 and abs(ln[1] - c[1]) < .5 * high and re.fullmatch(r"[A-Z][A-Za-z /.]{2,16}:", ln[4].strip())), None)
            if lead:
                col = sorted((ln for ln in near if abs(ln[0] - lead[0]) < 3 and ln[1] > c[1] - .5 * high), key=lambda q: q[1])
        said, last = [], c[3]
        for ln in col:
            if ln[1] - last > 1.2 * high or any(ln is q for q in codes):
                break
            said.append(ln)
            last = ln[3]
        if len(said) >= 3 and all(re.fullmatch(r"[A-Z][A-Za-z /.]{2,16}:", q[4].strip()) for q in said):      # TYPE:   EIFS, the value in a column of its own
            to = said[-1][3] + 1.6 * high
            value = [ln for ln in near if 0 < ln[0] - max(q[2] for q in said) < 160 and said[0][1] - 3 < ln[1] < to and not any(ln is q for q in codes)]
            at = min((v[0] for v in value), default=0)
            value = sorted((v for v in value if abs(v[0] - at) < 4 and v[1] < min([o[1] for o in codes if o[1] > c[1] + 1 and abs(o[0] - c[0]) < 3], default=1e9) - 2), key=lambda q: q[1])
            pairs = []
            for q, after in zip(said, [*said[1:], None]):
                got = [v for v in value if q[1] - 3 < v[1] < (after[1] - 3 if after else q[1] + 1.6 * high)]
                if got:
                    pairs.append((q[0], q[1], max(v[2] for v in got), max(v[3] for v in got), f"{q[4].strip()} {' '.join(v[4].strip() for v in got)};"))
            if len(pairs) >= 3:
                out.append((c, pairs))
                told += 1
            continue
        if said and (re.match(r"[A-Z][A-Za-z /]{2,16}: ?\S", said[0][4].strip()) or plain and re.match(r"[A-Za-z][A-Za-z ./&-]{4,}", said[0][4].strip()) and len(said) <= 4):
            out.append((c, said))
    return out if len(out) >= (2 if told == len(out) else 4) and len(out) >= (.9 if plain else .6) * len(codes) and (not plain or len({c[4].strip() for c in codes}) == len(codes)) else []


CARD = re.compile(r"[A-Z]{1,6}(?: ?- ?(?:\d{1,2}(?:\.\d)?[A-Z]?|X)|\d{1,2}(?:\.\d{1,2})?)")


def _pairs(sh, rules, cell):
    """The rows of a ruled list of two columns with no headings under the box of its name: a code, and beside it what it is. [(code, text, top, bottom, right)] or []."""
    out, y, x = [], cell[3], cell[0] + 4
    while len(out) < 90:
        a = rules.cell(x, y + 3)
        if None in a or a[3] <= y + 1 or a[3] - y > 90 or a[2] > cell[2] - 20 or abs(a[0] - cell[0]) > 4:
            break
        b = rules.cell(a[2] + 3, (y + a[3]) / 2)
        if None in b or abs(b[2] - cell[2]) > 4 or abs(b[3] - a[3]) > 3:
            break
        out.append((_text(sh.within(a[0], y, a[2], a[3])), _text(sh.within(b[0], y, b[2], b[3])), y, a[3], b[2]))
        y = a[3]
    good = [p for p in out if CARD.fullmatch(p[0]) and re.search(r"[A-Za-z]{3}", p[1])]
    return good if len(good) >= 4 and len(good) >= .8 * len(out) else []


def _colons(near):
    """A finish list whose codes run into their lines (PT-1: INTERIOR PAINT), with a name over each group of them. [(code, text, box of the lines)] or []."""
    out, codes = [], [(ln, m) for ln in near if (m := COLON.fullmatch(ln[4].strip()))]
    ids, name = {id(ln) for ln, _ in codes}, ""
    for ln, m in sorted(codes, key=lambda q: (round(q[0][0] / 6), q[0][1])):
        said, last, right, h = [m[2]], ln[3], ln[2], ln[3] - ln[1]
        over = max((q for q in near if abs(q[0] - ln[0]) < 4 and q[1] < ln[1] - 1), key=lambda q: q[1], default=None)
        if over and id(over) not in ids and ln[1] - over[3] < .6 * h and not any(abs(q[0] - ln[0]) < 4 and -1 < over[1] - q[3] < .6 * h for q in near):
            name = over[4].strip(" :")      # ACOUSTICAL PANEL CEILING over APC-1: 24" X 48"
        elif not out or re.match(r"[A-Z.]+", out[-1][0])[0] != re.match(r"[A-Z.]+", m[1])[0]:
            name = ""
        if name and name.upper() not in m[2].upper():
            said.insert(0, name + ":")
        for q in sorted((q for q in near if -3 < q[0] - ln[0] < 40 and q[1] > ln[1] + 1), key=lambda q: q[1]):
            if id(q) in ids or q[1] - last > .6 * h:
                break
            said.append(q[4].strip())
            last, right = q[3], max(right, q[2])
        out.append((m[1].replace(" ", ""), " ".join(said)[:300], (ln[0], ln[1], right, last)))
    return out if len(out) >= 2 and len({c for c, *_ in out}) == len(out) else []


DASHED = re.compile(r"([A-Z]{1,5} ?-?\d{1,2}[A-Z]?) [-\u2013\u2014] (\S.*)")            # FT02 - 24"X24" FIELD TILE, as one line


def _dashes(near):
    """A short list whose codes and words stand in one line with a dash between them, beside a patch of its hatch or its sign. [(code, text, box)] or []."""
    hit = [(ln, m) for ln in near if (m := DASHED.fullmatch(ln[4].strip())) and re.search(r"[A-Za-z]{3}", m[2])]
    col = max(([h for h in hit if abs(h[0][0] - a[0][0]) < 3] for a in hit), key=len, default=[])
    col.sort(key=lambda q: q[0][1])
    out = []
    for ln, m in col:
        if out and ln[1] - out[-1][2][3] > 8 * (ln[3] - ln[1]):
            break                   # far below the list: something else
        out.append((m[1].replace(" ", ""), m[2].strip(), ln[:4]))
    return out if len(out) >= 3 and len({c for c, *_ in out}) == len(out) else []


def _keyed(near):
    """A finish schedule set out as small lists one under the other, each headed KEY and the part of the room it is for (KEY | FLOOR MATERIAL), with
    no upright lines. The rows of a table, with a row for each name, or []."""
    out, held = [], 0
    for k in sorted((ln for ln in near if re.fullmatch(r"KEY|CODE|MARK|TAG|SYMBOL", ln[4].strip(), re.I)), key=lambda q: (round(q[0] / 6), q[1])):
        name = min((ln for ln in near if 0 < ln[0] - k[2] < 160 and abs(ln[1] - k[1]) < 4 and re.fullmatch(r"(?:FLOOR|BASE|WALL|CEILING|TRIM|MILLWORK|CASEWORK|COUNTER(?:TOP)?|TILE|PAINT)S?(?:ING)?(?: (?:MATERIAL|FINISH)(?:E?S)?)?", ln[4].strip(), re.I)), key=lambda q: q[0], default=None)
        if not name:
            continue
        rows, last = [], k[3]
        for c in sorted((ln for ln in near if abs(ln[0] - k[0]) < 8 and ln[1] > k[1] + 2), key=lambda q: q[1]):
            if not CARD.fullmatch(c[4].strip()) or c[1] - last > 4 * (c[3] - c[1]):
                break               # the next name, or a line of something else
            rows.append(c)
            last = max(c[3], last)
        said = []
        end = min((q[1] for q in near if q[1] > last - 4 and abs(q[0] - k[0]) < 8 and not any(q is c for c in rows)), default=1e9)      # the next list, or a line of something else
        for c, nxt in zip(rows, [*rows[1:], None]):
            ls, down = [], None
            for t in sorted((t for t in near if 0 < t[0] - c[2] < 160 and abs(t[0] - name[0]) < 14 and c[1] - 4 < t[1] < (nxt[1] - 4 if nxt else end - 4)), key=lambda q: q[1]):
                if t[1] - (down if down is not None else c[1]) > .8 * (t[3] - t[1]):
                    break
                ls.append(t)
                down = t[3]
            if ls:
                said.append((c, ls))
        if said:
            held += len(said)
            out.append({"y0": k[1], "y1": k[3], "group": name[4].strip(), "head": False})
            out += [{"y0": c[1], "y1": ls[-1][3], "cells": [c[4].strip().replace(" ", ""), " ".join(t[4].strip() for t in ls)[:300]], "spill": [], "guessed": False, "x": (c[0], max(t[2] for t in ls))} for c, ls in said]
    return out if held >= 4 and sum(1 for o in out if "group" in o) >= 2 else []


SPOKEN = re.compile(r"(?:WINDOWS?|DOORS?|TYPE) ?#? ?([A-Z]{0,2}-?\d{0,3}[A-Z]?) ?[:\u2013\u2014-] ?(\S.*)", re.I)
LENGTH = r"\d{1,2} ?['\u2019] ?-? ?(?:\d{1,2}(?: ?\d/\d{1,2})? ?[\"\u201d])?"
SPOKEN_SIZE = re.compile(rf"({LENGTH}) ?W?(?:IDE)? ?[xX\u00d7] ?({LENGTH}) ?H?(?:IGH)?\b")


def _spoken(sh, title):
    """A window or door schedule written out as sentences: WINDOW B: 2'-6"W X 4'-10"H DOUBLE HUNG, SILL AT 2'-2". [(line, mark, size, text, bottom, right)] or []."""
    (x0, y0, x1, y1), _, kind = title
    word, h = kind.upper(), y1 - y0
    lead = [(ln, m) for ln in sh.lines if ln[1] > y1 - 2 and abs(ln[0] - x0) < 40 and (m := SPOKEN.fullmatch(ln[4].strip())) and m[1] and (ln[4].upper().startswith(word) or ln[4].upper().startswith("TYPE"))]
    out, ids = [], {id(ln) for ln, _ in lead}
    for ln, m in sorted(lead, key=lambda q: q[0][1]):
        if ln[1] - (out[-1][4] if out else y1) > 5 * (ln[3] - ln[1]):
            break
        said, last, right = [m[2]], ln[3], ln[2]
        for q in sorted((q for q in sh.lines if -4 < q[0] - ln[0] < 60 and q[1] > ln[1] + 1), key=lambda q: q[1]):
            if id(q) in ids or q[1] - last > .7 * (ln[3] - ln[1]):
                break
            said.append(q[4].strip())
            last, right = q[3], max(right, q[2])
        text = " ".join(said)
        s = SPOKEN_SIZE.search(text)
        out.append((ln, m[1].upper(), f"{s[1].strip()} x {s[2].strip()}" if s else "", re.sub(r"\s+", " ", text[:s.start()] + text[s.end():]).strip(" ,.") if s else text, last, right))
    return out if len(out) >= 3 and len({o[1] for o in out}) == len(out) and sum(1 for o in out if o[2]) >= .5 * len(out) else []


TAGGED = re.compile(r"([A-Z]{1,6} ?-? ?\d{1,3}[A-Z]?) ?:")


def _tagged(near):
    """A finish list of codes that each end in a colon and stand alone (ACT-1:), the lines about it set in to their right, the names of the
    groups over them, in one column or in several. The rows of a table, with a row for each name, or []."""
    codes = [ln for ln in near if TAGGED.fullmatch(ln[4].strip())]
    xs = []
    for x in sorted(c[0] for c in codes):
        if not xs or x - xs[-1] > 12:
            xs.append(x)
    if sum(1 for ln in near if CARD.fullmatch(ln[4].strip()) and any(abs(ln[0] - x) < 6 for x in xs)) >= 2:
        return []                   # WO-1 and FC-1 without the colon stand in the same column: a list for the other readers
    out, held = [], 0
    for x, nxt in zip(xs, [*xs[1:], 1e9]):
        col = sorted((ln for ln in near if x - 3 < ln[0] < x + 13), key=lambda q: q[1])      # its codes, and the names over them
        first = next(i for i, ln in enumerate(col) if any(ln is c for c in codes))
        if first and col[first][1] - col[first - 1][3] < 2.5 * (col[first][3] - col[first][1]) and col[first - 1][2] < nxt:
            first -= 1
        col = [ln for ln in col[first:] if any(ln is c for c in codes) or ln[2] < nxt and len(ln[4]) < 90]
        last, name = None, []
        for ln, q in zip(col, [*col[1:], None]):
            if last is not None and ln[1] - last > 8 * (ln[3] - ln[1]):
                break               # far below the list: something else
            if not any(ln is c for c in codes):
                name = [*name, ln] if name and ln[1] - name[-1][3] < .6 * (ln[3] - ln[1]) else [ln]
                last = ln[3]
                if q is None or any(q is c for c in codes):
                    out.append({"y0": name[0][1], "y1": ln[3], "group": " ".join(n[4].strip(" :") for n in name), "head": False})
                    name = []
                continue
            said, down = [], ln[1] - 3
            for t in sorted((t for t in near if ln[2] - 2 < t[0] < nxt - 4 and ln[1] - 3 < t[1] < (q[1] - 3 if q else 1e9)), key=lambda t: (round(t[1] / 4), t[0])):
                if said and t[1] - down > 1.2 * (t[3] - t[1]) or not said and abs(t[1] - ln[1]) > .8 * (ln[3] - ln[1]):
                    break
                if said and abs(t[0] - said[0][0]) > 30 and not (abs(t[1] - said[-1][1]) < 4 and t[0] - said[-1][2] < 60):
                    continue            # the figure in a revision triangle, or a drawing beside the list
                said.append(t)
                down = max(down, t[3])
            held += bool(said)
            last = max(ln[3], down)
            out.append({"y0": ln[1], "y1": last, "cells": [TAGGED.fullmatch(ln[4].strip())[1].replace(" ", ""), " ".join(t[4].strip() for t in said)[:300]], "spill": [], "guessed": False,
                        "x": (ln[0], max([ln[2], *(t[2] for t in said)]))})
    rows = [o for o in out if "cells" in o]
    while out and "group" in out[-1]:
        out.pop()
    return out if len(rows) >= 4 and held >= .8 * len(rows) and len({o["cells"][0] for o in rows}) == len(rows) else []


def _codecards(near):
    """A finish list set out as cards: a code, what it is in the line under it, and to its right several lines about it, as plain text or as
    names and values side by side (MANUFACTURER:   SHAW). Of several makers side by side the first is taken. [(code line, text, bottom)] or []."""
    codes = sorted((ln for ln in near if CARD.fullmatch(ln[4].strip())), key=lambda q: q[1])
    if len(codes) >= 3:             # SC over SEALED CONCRETE among CPTT-X, RB-X and VCT-X: a code that needs no figure
        codes = sorted([*codes, *(ln for ln in near if re.fullmatch(r"[A-Z]{2,5}", ln[4].strip()) and sum(1 for c in codes if abs(c[0] - ln[0]) < 1.5) >= 3
                                  and any(abs(q[0] - ln[0]) < 1.5 and -2 < q[1] - ln[3] < 3 and re.fullmatch(r"[A-Z][A-Z]{3,}[A-Z /&-]*", q[4].strip()) for q in near)
                                  and not any(abs(q[0] - ln[0]) < 1.5 and -2 < ln[1] - q[3] < 3 for q in near))], key=lambda q: q[1])
    ids = {id(c) for c in codes}
    out, done, many = [], set(), 0
    for a in codes:
        if id(a) in done:
            continue
        col = [c for c in codes if id(c) not in done and (abs(c[0] - a[0]) < 3 or abs((c[0] + c[2]) - (a[0] + a[2])) < 10)]
        apart = sorted(q[1] - p[1] for p, q in zip(col, col[1:]))
        for k, (p, q) in enumerate(zip(col, col[1:])):
            if q[1] - p[1] > 3 * apart[len(apart) // 2]:
                col = col[:k + 1]           # far below the list: something else
                break
        done |= {id(c) for c in col}
        if len(col) < 2:
            continue
        right = max(c[2] for c in col)
        beside = [ln for ln in near if id(ln) not in ids and 2 < ln[0] - right < 420 and col[0][1] - 60 < ln[1] < col[-1][3] + 160]
        xs = sorted(ln[0] for ln in beside)
        cols = [x for k, x in enumerate(xs) if (not k or x - xs[k - 1] > 3) and sum(1 for v in xs if abs(v - x) < 3) >= len(col)]     # the columns of lettering to its right
        if not cols:
            continue
        parts = []
        for ln in sorted((ln for ln in beside if abs(ln[0] - cols[0]) < 3), key=lambda q: q[1]):
            if parts and ln[1] - parts[-1][-1][3] < .45 * (ln[3] - ln[1]):
                parts[-1].append(ln)
            else:
                parts.append([ln])
        names = sum(1 for q in parts for ln in q if ln[4].strip().endswith(":")) > .7 * sum(len(q) for q in parts)
        own = {id(c): [q for q in parts if q[0][1] - 2 < (c[1] + c[3]) / 2 < q[-1][3] + 2] or [q for q in parts if not re.search(r"\d|-", c[4]) and -2 < q[0][1] - c[3] < 4] for c in col}
        for c in col:
            hit = own[id(c)]
            if not hit or sum(1 for q in own.values() if q and q[0] is hit[0]) > 1:
                continue            # one block of lettering beside several codes belongs to none of them
            under, last = [], c[3]
            for ln in sorted((ln for ln in near if abs(ln[0] - c[0]) < 3 and c[1] + 1 < ln[1]), key=lambda q: q[1]):
                if ln[1] - last > .45 * (c[3] - c[1]) or id(ln) in ids:
                    break
                under.append(ln[4].strip())
                last = ln[3]
            said = []
            for ln in hit[0]:
                value = min((v for v in near if names and v[0] > ln[2] and v[0] - ln[0] < 300 and abs(v[1] - ln[1]) < 4), key=lambda v: v[0], default=None)
                said.append(f"{ln[4].strip()} {value[4].strip()}" if value else ln[4].strip())
            many += len(hit[0]) > 1
            out.append((c, " ".join([*under, "; ".join(said) if names else " ".join(said)])[:300], hit[0][-1][3], hit[0][-1][2]))
    return out if len(out) >= 4 and len(out) >= .7 * len(codes) and many >= .6 * len(out) else []


def _boxcards(sh, rules, box, taken):
    """A finish list drawn as pairs of boxes: a code alone in a small box, and beside it a box with several lines about it, in columns that run
    over the width of the sheet under one name. [(code line, text, bottom, right)] or []."""
    held = []
    for c in sh.words:
        if not CARD.fullmatch(c[4].strip()) or c[1] < box[3] - 2 or any(o[0] - 2 < c[0] < o[2] and o[1] - 2 < c[1] < o[3] for o in taken):
            continue
        a = rules.cell((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
        if None in a or a[2] - a[0] > 160 or a[3] - a[1] > 400 or len(near := sh.within(*a)) > 3 or sum(1 for w in near if CARD.fullmatch(w[4].strip())) > 1:     # a word may run over from the box before
            continue
        b = rules.cell(a[2] + 6, (c[1] + c[3]) / 2)
        if None in b or abs(b[0] - a[2]) > 6 or abs(b[1] - a[1]) > 6 or abs(b[3] - a[3]) > 6 or b[2] - b[0] < 1.5 * (a[2] - a[0]):
            continue
        said = sorted((ln for ln in _lines(sh.within(b[0], b[1], sh.W, b[3])) if ln[0] < b[2]), key=lambda q: q[1])
        if said:
            held.append((c[:5], " ".join(ln[4].strip() for ln in said)[:300], b[3], max(ln[2] for ln in said), a[0], len(said)))
    if len(held) < 6 or sum(1 for h in held if h[5] >= 3) < .6 * len(held):
        return []
    held.sort(key=lambda h: h[4])
    runs = [[held[0]]]
    for h in held[1:]:
        if h[4] - max(q[3] for q in runs[-1]) > 160:
            runs.append([])
        runs[-1].append(h)
    best = next((r for r in runs if r[0][4] - 60 < (box[0] + box[2]) / 2 < max(q[3] for q in r) + 60), [])
    return [h[:4] for h in best] if len(best) >= 6 else []


def _tallcards(sh, rules, box, taken):
    """A finish list drawn as cards of ruled boxes, in columns that run over the whole sheet under one name: a code in a tall box, and beside it
    what it is over rows of a word and its value (MFR. | BENJAMIN MOORE). [(code, text, bottom, right, code line)] or []."""
    held, seen = [], set()
    code_ = r"[A-Z]{1,6} ?-? ?\d{1,3}[A-Z]?(?:\.\d)?|" + CARD.pattern + r"|[A-Z]{2,5}"
    for c in sh.words:
        if not re.fullmatch(code_, c[4].strip()) or c[1] < box[1] - 2 or any(o[0] - 2 < c[0] < o[2] and o[1] - 2 < c[1] < o[3] for o in taken):
            continue
        a = rules.cell((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
        if None in a or a[2] - a[0] > 160 or a[3] - a[1] < 3.5 * (c[3] - c[1]) or (round(a[0]), round(a[1])) in seen:
            continue
        code = re.sub(r" ?- ?", "-", _text(sh.within(*a)).strip())
        if not re.fullmatch(r"(?:" + code_ + r")(?: \(?ALT\.?(?:ERNATE)?\)?)?", code):
            continue
        said, y, right, many = [], a[1], None, 0
        while y < a[3] - 2 and many < 40:
            b = rules.cell(a[2] + 5, y + 3)
            if None in b or abs(b[0] - a[2]) > 3 or b[3] > a[3] + 3 or b[3] <= y + 1:
                break
            right = right or b[2]
            said.append(" ".join(ln[4].strip() for ln in sorted(_lines(sh.within(b[0], b[1], right, b[3])), key=lambda q: (round((q[1] + q[3]) / 6), q[0]))))
            y, many = b[3], many + 1
        said = [t for t in said if t]
        if y > a[3] - 3 and len(said) >= 3 and right - a[2] > a[2] - a[0]:
            seen.add((round(a[0]), round(a[1])))
            held.append((code, "; ".join(said)[:300], a[3], right, (a[0], a[1], a[2], a[3]), a[2] - a[0]))
    wide = sorted(h[5] for h in held)
    held = [h for h in held if abs(h[5] - wide[len(wide) // 2]) < 4]
    first = min((h[4][0] for h in held), default=0)
    return sorted(held, key=lambda h: (h[4][0], h[4][1])) if len(held) >= 6 and first - 60 < (box[0] + box[2]) / 2 else []


def _boxes_beside(sh, rules, lists):
    """A finish legend in ruled boxes that has no headings: 003 | DECORATIVE PANELS | FRP-1 | MAKE AND PRODUCT | COLOR. The code list holds the code
    and the text after it; what the thing is stands in the box before the code, and the color in the ones behind."""
    for t in lists:
        if t["kind"] not in ("finish", "material") or t["ruled"] or [c["name"] for c in t["columns"]] != ["CODE", "DESCRIPTION"] or len(t["rows"]) < 3:
            continue
        found, rows = [], [r for r in t["rows"] if r.get("cells")]
        for r in rows:
            y, row = (r["y0"] + r["y1"]) / 2, []
            at = [w for w in sh.within(t["bbox"][0] - 60, r["y0"] - 1, t["bbox"][2] + 60, r["y1"] + 1) if w[4] == r["cells"][0].split()[0]]
            c = rules.cell((at[0][0] + at[0][2]) / 2, y) if at else (None,)
            if None in c or c[3] - c[1] > 60 or _text(sh.within(*c)) != r["cells"][0]:
                break
            for side in (0, 2):
                e, far = c, []
                while len(far) < 6:
                    n = rules.cell(e[side] + (3 if side else -3), y)
                    if None in n or abs(n[1] - c[1]) > 2 or abs(n[3] - c[3]) > 2:
                        break
                    far.append(_text(sh.within(*n)).strip())
                    e = n
                row.append(far)
            found.append(row)
        if not found or len(found) != len(rows) or sum(1 for a, b in found if a and re.search(r"[A-Z]{4}", a[0], re.I)) < .8 * len(found) or not all(b and b[0] for a, b in found):
            continue
        for r, (a, b) in zip(rows, found):
            r["cells"][1] = "; ".join(x for x in dict.fromkeys([a[0], *b]) if x)[:300]
    return lists


def _codelists(sh, out, rules=None):
    """Finish legends set out as a plain list with no headings: a code, then what it stands for (CMU   CONCRETE UNIT MASONRY), in one
    column or in several side by side. Only under a title that names finish materials and that no table was read under."""
    made = []
    for t in sh.titles:
        if t[2] in ("door", "window") and not any(o["bbox"][0] - 60 < (t[0][0] + t[0][2]) / 2 < o["bbox"][2] + 60 and o["bbox"][1] - 80 < t[0][1] < o["bbox"][3] for o in out) and (told := _spoken(sh, t)):
            made.append({"title": t[1].strip(" :"), "kind": t[2], "bbox": [round(t[0][0] - 2, 1), round(t[0][1] - 2, 1), round(max(o[5] for o in told) + 2, 1), round(told[-1][4] + 2, 1)], "top": told[0][0][1] - 1, "ruled": False, "edges": None,
                         "columns": [{"name": n, "over": []} for n in ("MARK", "SIZE", "REMARKS")], "rows": [{"y0": o[0][1], "y1": o[4], "cells": [o[1], o[2], o[3][:300]], "spill": [], "guessed": False} for o in told]})
    for (x0, y0, x1, y1), text, kind in sh.titles:
        held = [o for o in out if o["bbox"][0] - 60 < (x0 + x1) / 2 < o["bbox"][2] + 60 and o["bbox"][1] - 80 < y0 < o["bbox"][3]]
        if kind in ("finish", "material", "lighting") and all(len(o["columns"]) <= 2 for o in held):
            tc = (rules or sh.rules).cell((x0 + x1) / 2, (y0 + y1) / 2)
            under = min([t[0][1] for t in sh.titles if t[0][1] > y1 + 2 and t[0][0] < x1 + 200 and t[0][2] > x0 - 200], default=sh.H)
            side = (tc[0], tc[2]) if None not in tc and tc[2] - tc[0] < 900 else (x0 - 60, x1 + 300)
            near = [ln for ln in sh.lines if y1 - 2 < ln[1] < under - 2 and side[0] - 4 < ln[0] < side[1]]
            keyed = _keyed(near) if kind != "lighting" and re.search(r"SCHED|LEGEND|KEY", text, re.I) else []
            for o in held if keyed else ():         # taken together with the numbered notes under them
                out.remove(o)
            dashes = [] if keyed or held or kind == "finish" else _dashes([ln for ln in near if ln[1] - y1 < 700])
            for i, (c, d, b) in enumerate(dashes):      # a word of the title block, just over the line at its side
                line = (rules or sh.rules).upright(b[0] + 4, b[2] - 2, (b[1] + b[3]) / 2)
                m = DASHED.fullmatch(" ".join(w[4] for w in sorted(sh.within(b[0] - 1, b[1], line[0] + 1, b[3])))) if line else None
                if m:
                    dashes[i] = (c, m[2].strip(), (b[0], b[1], line[0], b[3]))
            if keyed or dashes and dashes[0][2][1] - y1 < 8 * (y1 - y0):
                rows = keyed or [{"y0": b[1], "y1": b[3], "cells": [c, d[:300]], "spill": [], "guessed": False, "x": (b[0], b[2])} for c, d, b in dashes]
                some = [r for r in rows if "cells" in r]
                made.append({"title": text, "kind": "lighting" if kind == "lighting" else "material", "bbox": [round(min(x0, *(r["x"][0] for r in some)) - 2, 1), round(y0 - 2, 1), round(max(x1, *(r["x"][1] for r in some)) + 2, 1), round(max(r["y1"] for r in some) + 2, 1)],
                             "top": min(r["y0"] for r in rows) - 1, "ruled": False, "edges": None, **({} if kind == "lighting" else {"said": True}), "columns": [{"name": "MARK" if kind == "lighting" else "CODE", "over": []}, {"name": "DESCRIPTION", "over": []}],
                             "rows": [{k: v for k, v in r.items() if k != "x"} for r in rows]})
                continue
        blocks = _codeblocks([ln for ln in sh.lines if y1 - 2 < ln[1] < y1 + 700 and x0 - 60 < ln[0] < x1 + 300]) if kind == "finish" and re.search(r"\bEXTERIOR\b", text, re.I) else []
        own = _colons([ln for ln in sh.lines if y1 - 2 < ln[1] < y1 + 700 and abs(ln[0] - x0) < 15]) if re.search(r"\bEXTERIOR\b", text, re.I) and not held else []
        own = own if len(own) >= 4 else []      # right under its name, apart from the same codes at the arrows of an elevation
        if kind == "finish" and (blocks or own or re.search(r"\bLEGEND$", text.strip(" :"), re.I)):
            kind = "material"       # EXTERIOR FINISH SCHEDULE over codes and what they are, ROOM FINISH SCHEDULE LEGEND: materials, no rooms
        if kind not in ("material", "accessory") or MENTION.search(re.sub(r" [-–:] .*", "", text)) and not TITLE.search(text):
            continue
        if kind == "accessory" and not re.search(r"\bLEGEND\b|\bSCHED", text, re.I):
            continue
        under = any(o["bbox"][0] - 60 < (x0 + x1) / 2 < o["bbox"][2] + 60 and o["bbox"][1] - 80 < y0 < o["bbox"][3] for o in out)
        rules = rules or sh.rules
        tc = rules.cell((x0 + x1) / 2, (y0 + y1) / 2)
        wide = banner(tc, (x0, y0, x1, y1))     # the name in the middle of a long box: the list stands under the whole of it
        left, right = (tc[0], tc[2]) if wide else (x0, x1)
        stop = min([t[0][1] for t in sh.titles if t[0][1] > y1 + 20 and t[0][0] < right + 300 * (not wide) and t[0][2] > left - 300 * (not wide)]
                   + [o["bbox"][1] for o in out if o["bbox"][1] > y1 + 20 and o["bbox"][0] < right + 300 * (not wide) and o["bbox"][2] > left - 300 * (not wide)] + [sh.H if wide else y1 + 800])
        near = [ln for ln in sh.lines if y1 - 2 < ln[1] < stop - 2 and (left - 20 < ln[0] < right if wide else x0 - 120 < ln[0] < x1 + 700)
                and not any(not under and o["bbox"][0] - 2 < ln[0] < o["bbox"][2] + 2 and o["bbox"][1] - 2 < ln[1] < o["bbox"][3] + 2 for o in out)]
        if None not in tc:          # the name stands in a box: what stands in a box further right is another legend
            far = lambda ln: (lambda c: None not in c and c[0] > tc[2] + 8)(rules.cell((ln[0] + ln[2]) / 2, (ln[1] + ln[3]) / 2))
            near = [ln for ln in near if not far(ln)]
        rows = _pairs(sh, rules, tc) if None not in tc and not under else []
        if rows:
            made.append({"title": text, "kind": kind, "bbox": [round(v, 1) for v in (tc[0], tc[1], tc[2], rows[-1][3])], "top": rows[0][2], "ruled": True, "edges": None, **({"said": True} if kind == "material" else {}),
                         "columns": [{"name": "CODE" if kind == "material" else "MARK", "over": []}, {"name": "DESCRIPTION", "over": []}],
                         "rows": [{"y0": a, "y1": b, "cells": [c.replace(" ", ""), d[:300]], "spill": [], "guessed": False} for c, d, a, b, _ in rows]})
            continue
        twin = [t[0] for t in sh.titles if t[1] == text and abs(t[0][1] - y0) < 4 and t[0][0] > x1]      # the list goes on beside it, under the same name
        mine = [ln for ln in near if None in tc or not twin or tc[0] - 4 < ln[0] < tc[2]]
        run = own or (_colons(mine) if kind == "material" and not under else [])
        if run and (len(run) >= 4 or sum(1 for t in sh.titles if t[1] == text) > 1):
            made.append({"title": text, "kind": kind, "bbox": [round(min(x0, *(b[0] for *_, b in run)) - 2, 1), round(y0 - 2, 1), round(max(x1, *(b[2] for *_, b in run)) + 2, 1), round(max(b[3] for *_, b in run) + 2, 1)],
                         "top": min(b[1] for *_, b in run) - 1, "ruled": False, "edges": None, "said": True, "columns": [{"name": "CODE", "over": []}, {"name": "DESCRIPTION", "over": []}],
                         "rows": [{"y0": b[1], "y1": b[3], "cells": [c, d], "spill": [], "guessed": False} for c, d, b in run]})
            continue
        down_ = min([t[0][1] for t in sh.titles if t[0][1] > y1 + 20 and t[0][0] < right + 300 and t[0][2] > left - 300] + [sh.H]) if None not in tc else stop
        tagged = _tagged(near + [ln for ln in sh.lines if stop - 2 <= ln[1] < down_ - 2 and tc[0] - 4 < ln[0] < tc[2]] if None not in tc else near) if kind == "material" else []
        if tagged:
            some = [o for o in tagged if "cells" in o]
            for o in [o for o in out if o["bbox"][0] - 60 < (x0 + x1) / 2 < o["bbox"][2] + 60 and o["bbox"][1] - 80 < y0 < o["bbox"][3]]:
                out.remove(o)
            made.append({"title": text, "kind": kind, "bbox": [round(min(x0, *(o["x"][0] for o in some)) - 2, 1), round(y0 - 2, 1), round(max(x1, *(o["x"][1] for o in some)) + 2, 1), round(max(o["y1"] for o in some) + 2, 1)],
                         "top": min(o["y0"] for o in tagged) - 1, "ruled": False, "edges": None, "said": True, "columns": [{"name": "CODE", "over": []}, {"name": "DESCRIPTION", "over": []}],
                         "rows": [{k: v for k, v in o.items() if k != "x"} for o in tagged]})
            continue
        blocks = _codeblocks(near) or not under and kind == "material" and not _codecards(near) and _codeblocks(near, True)
        if blocks:
            box = [round(min(x0, *(c[0] for c, _ in blocks)) - 2, 1), round(y0 - 2, 1), round(max(x1, *(q[2] for _, d in blocks for q in d)) + 2, 1), round(max(q[3] for _, d in blocks for q in d) + 2, 1)]
            for o in [o for o in out if o["bbox"][0] - 60 < (x0 + x1) / 2 < o["bbox"][2] + 60 and o["bbox"][1] - 80 < y0 < o["bbox"][3]]:
                out.remove(o)
            made.append({"title": text, "kind": kind, "bbox": box, "top": min(c[1] for c, _ in blocks) - 1, "ruled": False, "edges": None, **({"said": True} if kind == "material" else {}),
                         "columns": [{"name": "CODE" if kind == "material" else "MARK", "over": []}, {"name": "DESCRIPTION", "over": []}],
                         "rows": [{"y0": c[1], "y1": d[-1][3], "cells": [BLOCK.fullmatch(c[4].strip())[1].replace(" ", ""), " ".join(q[4].strip() for q in d)[:300]], "spill": [], "guessed": False}
                                  for c, d in sorted(blocks, key=lambda q: (round(q[0][0] / 4), q[0][1]))]})
            continue
        held = [o for o in out if o["bbox"][0] - 60 < (x0 + x1) / 2 < o["bbox"][2] + 60 and o["bbox"][1] - 80 < y0 < o["bbox"][3]]
        cards = _codecards(near) if all(len(o["columns"]) <= 2 for o in held) else []
        boxed = _boxcards(sh, rules, (x0, y0, x1, y1), [o["bbox"] for o in out if o["bbox"][1] > y1 + 20]) if kind == "material" else []
        cards = boxed if len(boxed) > len(cards) else cards
        tall = _tallcards(sh, rules, (x0, y0, x1, y1), [o["bbox"] for o in out if o not in held]) if kind == "material" else []
        if len(tall) > max([len(cards), *(len(o["rows"]) for o in held)]):
            cards = [((b[0], b[1], b[2], b[3], code), said, low, far_) for code, said, low, far_, b, _ in tall]
        else:
            tall = []
        if held and len(cards) <= max(len(o["rows"]) for o in held):
            continue
        for o in held:              # its codes were taken together: two of them in one box
            out.remove(o)
        if cards:
            box = [round(min(x0, *(c[0] for c, *_ in cards)) - 2, 1), round(y0 - 2, 1), round(max(x1, *(q[3] for q in cards)) + 2, 1), round(max(q[2] for q in cards) + 2, 1)]
            made.append({"title": text, "kind": kind, "bbox": box, "top": min(c[1] for c, *_ in cards) - 1, "ruled": False, "edges": None, **({"said": True} if kind == "material" else {}),
                         "columns": [{"name": "CODE" if kind == "material" else "MARK", "over": []}, {"name": "DESCRIPTION", "over": []}],
                         "rows": [{"y0": c[1], "y1": end, "cells": [c[4].strip() if tall else c[4].strip().replace(" ", ""), said], "spill": [], "guessed": False} for c, said, end, _ in cards]})
            continue
        codes = [ln for ln in near if (LISTED.fullmatch(ln[4].strip()) or ln[4].strip() == "N/A") and not re.fullmatch(r"MARK|TAG|CODE|TYPE|ITEM|SYMBOL|ABBR|NOTES?", ln[4].strip())]
        rows, seen = [], set()
        for a in sorted(codes, key=lambda q: (round(q[0] / 4), q[1])):
            col = [c for c in codes if abs(c[0] - a[0]) < 3 or abs((c[0] + c[2]) - (a[0] + a[2])) < 3]
            col.sort(key=lambda q: q[1])
            runs = [[col[0]]]                   # a word far from the list (OF in the seal, CPT in a box of symbols above) is not one of its codes
            for c in col[1:]:
                if c[1] - runs[-1][-1][3] > max(60, 6 * (c[3] - c[1])):
                    runs.append([])
                runs[-1].append(c)
            col = next(r for r in runs if any(c is a for c in r))
            if id(a) in seen or len(col) < 4 or sum(1 for c in col if len(c[4].strip()) >= 2) < 3:
                continue
            col += [ln for ln in near if re.fullmatch(r"[A-Z]{2,4} [A-Z]{2,3}", ln[4].strip()) and abs(ln[0] - a[0]) < 3 and min(c[1] for c in col) < ln[1] < max(c[1] for c in col)
                    and not any(ln is c for c in col)]      # GYP BD among ACT, CPT and CT
            ids = {id(c) for c in col}
            for c in sorted(col, key=lambda q: q[1]):
                said = sorted((ln for ln in near if 0 < ln[0] - c[2] < 420 and abs((ln[1] + ln[3]) - (c[1] + c[3])) < 8 and len(ln[4]) > 3 and id(ln) not in ids and id(ln) not in seen), key=lambda q: q[0])
                seen.add(id(c))
                if not said:        # what it stands for in two lines, the code level with the middle of them
                    mid, h = (c[1] + c[3]) / 2, c[3] - c[1]
                    two = sorted((ln for ln in near if 0 < ln[0] - c[2] < 80 and abs((ln[1] + ln[3]) / 2 - mid) < 1.1 * h and len(ln[4]) > 3 and id(ln) not in ids and id(ln) not in seen), key=lambda q: q[1])
                    if len(two) == 2 and abs(two[0][0] - two[1][0]) < 4 and two[0][1] < mid - .5 * h < two[1][1]:
                        said = [(two[0][0], two[0][1], max(q[2] for q in two), two[1][3], f"{two[0][4]} {two[1][4]}")]
                if said:
                    rows.append((c, said[0]))
            mine = [q for q in rows if id(q[0]) in ids]
            for ln in near if len(mine) >= 3 else ():         # EPOXY fills the place of the code up to the words beside it: one line with them
                ws = sorted(w for w in sh.within(ln[0] - 1, ln[1] - 1, ln[2] + 1, ln[3] + 1))
                if len(ws) > 1 and id(ln) not in ids and id(ln) not in seen and re.fullmatch(r"[A-Z][A-Z0-9-]{1,6}", ws[0][4]) and any(abs(ws[1][0] - d[0]) < 2.5 for _, d in mine) \
                        and (abs(ws[0][0] - a[0]) < 3 or abs(ws[0][0] + ws[0][2] - a[0] - a[2]) < 4) and min(c[1] for c in col) - 60 < ln[1] < max(c[3] for c in col) + 40:
                    rows.append(((*ws[0][:4], ws[0][4]), (ws[1][0], ln[1], ln[2], ln[3], _text(ws[1:]))))
                    seen.add(id(ln))
        if sum(1 for _, d in rows if re.search(r"[A-Za-z]{3}", d[4]) and not LISTED.fullmatch(d[4].strip())) < .5 * len(rows):
            continue                # codes beside patches of hatching, or areas: nothing says what they stand for
        if not 4 <= len(rows) <= 80 or sum(1 for c, _ in rows if re.search(r"\d", c[4]) or len(c[4].strip()) <= 4) < .6 * len(rows):
            continue
        if sum(1 for c, _ in rows if re.search(r"\d", c[4])) < .5 * len(rows) and (kind == "accessory" or not re.search(r"FINISH", text, re.I)):
            continue                # a list of abbreviations or of hatchings
        if sum(1 for c, _ in rows if re.fullmatch(r"[A-Z]\d{1,2}", c[4].strip())) > .5 * len(rows):
            continue                # A1, A2, B1: marks of windows or details
        box = [round(min(x0, *(c[0] for c, _ in rows)) - 2, 1), round(y0 - 2, 1), round(max(x1, *(d[2] for _, d in rows)) + 2, 1), round(max(d[3] for _, d in rows) + 2, 1)]
        made.append({"title": text, "kind": kind, "bbox": box, "top": min(c[1] for c, _ in rows) - 1, "ruled": False, "edges": None, **({"said": True} if kind == "material" else {}),
                     "columns": [{"name": "CODE" if kind == "material" else "MARK", "over": []}, {"name": "DESCRIPTION", "over": []}],
                     "rows": [{"y0": c[1], "y1": c[3], "cells": [c[4].strip(), d[4].strip()], "spill": [], "guessed": False} for c, d in sorted(rows, key=lambda q: (q[0][1], q[0][0]))]})
    return made


def _captions(sh, segs, words, W, H):
    """STEAM BOILER, FANS - MUSEUM: titles that leave out the word schedule. Each stands alone in a long box over a row of headings, in the
    middle of it or, where the name says what is listed and the headings begin with a mark, at its left end."""
    rules, out = Rules(segs, None, words), []
    for x0, y0, x1, y1, t in sh.lines:
        name = re.sub(r" [-–] .*", "", t)       # PTAC - PURCHASED BY THE MECHANICAL CONTRACTOR
        kind = kind_of(name) or "unsure"
        if not 2 < len(t) < 80 or kind not in ("equipment", "plumbing", "unsure") or re.search(r"[:;,.]$|\d{3}", t) or TITLE.search(t) or MENTION.search(name) or re.search(r"\b(?:SHEETS?|DRAWINGS?|INDEX|SYMBOLS?|ABBREV\w*)\b", t, re.I):
            continue
        c = rules.cell((x0 + x1) / 2, (y0 + y1) / 2)
        if None in c or not 250 < c[2] - c[0] < 2600 or c[3] - c[1] > 3 * (y1 - y0) or any(w[2] < x0 - 2 or w[0] > x1 + 2 for w in sh.within(*c)):
            continue
        if any(c[0] - 3 < b[0] and b[2] < c[2] + 900 and b[3] <= c[1] + 3 and c[1] - b[3] < 2 * (y1 - y0) for b, _, _ in sh.titles):
            continue                # INDOOR UNIT right under a title: a heading of that table
        if abs((x0 + x1) - (c[0] + c[2])) > .1 * (c[2] - c[0]):
            deep = [rules.cell(c[0] + 4, c[3] + k * (y1 - y0)) for k in (.4, 1.2)]        # FURNACE may stand over MARK and CFM
            if kind == "unsure" or not any(None not in f and abs(f[0] - c[0]) < 3 and {w[4].upper().strip(".:") for w in sh.within(*f)} & FIRST for f in deep):
                continue
        below = [w for w in sh.within(c[0], c[3], c[2], c[3] + 5 * (y1 - y0)) if _headword(w[4])]
        if len(below) >= 5 and max(w[3] - w[1] for w in below[:5]) < .9 * (y1 - y0):
            out.append(((x0, y0, x1, y1), t.strip(), kind))
            sh.spans[x0, y0, x1, y1] = (c[0], c[2])
    if len(out) > 1:                # EQUIPMENT SCHEDULES - 2 names the sheet when every table on it has a name
        sh.titles = [t for t in sh.titles if not re.fullmatch(r"(?:(?:EQUIPMENT|MECHANICAL|HVAC|PLUMBING) )*SCHEDULES?(?:[ -]*(?:\d{1,2}|[IVX]+|[A-H]))?", t[1].strip(), re.I)]
    return out


HEADED = re.compile(r"(DOOR|WINDOW)S?(?: (?:NO\.?|#|NUMBER|MARK|TAG))?", re.I)
WxH = r"\d{1,2}'[- ]{0,3}\d{1,2}\"?(?: ?\d/\d+\"?)? ?[xX\u00d7] ?\d{1,2}'[- ]{0,3}\d{1,2}\"?(?: ?\d/\d+\"?)?"


def _just_sizes(lines):
    """Whether a sheet lists sizes like 6'-0"x7'-0" one under another and has WINDOW or DOOR alone in a line."""
    return any(HEADED.fullmatch(ln[4].strip()) for ln in lines) and sum(1 for ln in lines if re.search(WxH, ln[4])) >= 5


def _numbers(sh, rules, out):
    """Door and window numbers with nothing but a size beside each, in ruled boxes: WINDOW NO. and FRAME SIZE W x H over 1 | 6'-0"x7'-0". Such a list
    often goes on in a second and a third block to its right, with no headings over them."""
    made, no = [], re.compile(r"\d{1,3}[A-Z]?|[A-Z]\d{0,2}")
    size_ = re.compile(WxH)

    def down(x, y, a, b):
        """The numbers and sizes from here on down."""
        rows = []
        while len(rows) < 120:
            p = rules.cell(x, y + 3)
            if None in p or abs(p[0] - a) > 3 or p[3] - y > 60 or p[3] <= y + 1:
                break
            q = rules.cell(p[2] + 3, y + 3)
            if None in q or abs(q[2] - b) > 4 or abs(q[3] - p[3]) > 3:
                break
            m, z = _text(sh.within(p[0], y, p[2], p[3])).strip(), _text(sh.within(q[0], y, q[2], q[3])).strip()
            if not no.fullmatch(m) or not size_.fullmatch(z):
                break
            rows.append({"y0": y, "y1": p[3], "cells": [m, z], "spill": [], "guessed": False})
            y = p[3]
        return rows, y
    for ln in sh.lines:
        m = HEADED.fullmatch(ln[4].strip())
        c = rules.cell((ln[0] + ln[2]) / 2, (ln[1] + ln[3]) / 2) if m else (None,)
        if None in c or c[2] - c[0] > 220 or any(o["bbox"][0] - 5 < ln[0] < o["bbox"][2] + 5 and o["bbox"][1] - 5 < ln[1] < o["bbox"][3] + 5 for o in out):
            continue
        d = rules.cell(c[2] + 3, (c[1] + c[3]) / 2)
        if None in d or d[2] - d[0] > 300:
            continue
        x, a, b, y, head = (c[0] + c[2]) / 2, c[0], d[2], c[1], ""
        for _ in range(3):          # the headings, in one box or in two over each other
            q = rules.cell(d[0] + 3, y + 3)
            if None in q or no.fullmatch(_text(sh.within(a, y, c[2], q[3])).strip()):
                break
            head, y = f"{head} {_text(sh.within(q[0], y, q[2], q[3]))}".strip(), q[3]
        if not re.search(r"\bSIZE\b|\bW\.? ?X ?H\b", head, re.I):
            continue
        rows, low = down(x, y, a, b)
        parts, far = [(rows, a, c[1], b, low, y)], b
        while rows and len(parts) < 8:              # 18 on top of the next block, where this one ended with 17
            told = re.match(r"\d+", rows[-1]["cells"][0])
            on = next((w for w in sorted(sh.words, key=lambda w: w[0]) if far < w[0] < far + 260 and abs(w[1] - c[1]) < 12 and told and w[4] == str(int(told[0]) + 1)), None)
            g = rules.cell((on[0] + on[2]) / 2, (on[1] + on[3]) / 2) if on else (None,)
            h = rules.cell(g[2] + 3, (on[1] + on[3]) / 2) if None not in g else (None,)
            if None in h:
                break
            more, end = down((g[0] + g[2]) / 2, g[1], g[0], h[2])
            if not more:
                break
            parts.append((more, g[0], g[1], h[2], end, g[1]))
            rows, far = more, h[2]
        if sum(len(p[0]) for p in parts) >= 3:
            kind = m[1].lower()
            made += [{"title": f"{kind.title()} schedule{', continued' if i else ''}", "kind": kind, "bbox": [round(v, 1) for v in (l, t, r_, low_)], "top": top, "ruled": True, "edges": None, "said": True, "chart": True,
                      "columns": [{"name": "MARK", "over": []}, {"name": "SIZE", "over": []}], "rows": got} for i, (got, l, t, r_, low_, top) in enumerate(parts) if got]
    return made


def _untitled(loose, segs, dots, words, W, H):
    """Ruled tables whose title does not say SCHEDULE, or is not in the words of the sheet: found by their headings, which also say what they list."""
    sh, out = _Sheet(words, Rules(segs, None, words), dots, W, H), []
    for run in loose[:8]:
        x0, y0, x1, y1 = run[0][0], min(r[1] for r in run), run[-1][2], max(r[3] for r in run)
        if any(o["bbox"][0] - 5 < x0 < o["bbox"][2] and o["bbox"][1] - 5 < y0 < o["bbox"][3] + 5 for o in out):
            continue
        head = sh.header(((x0, y0 - 14, x1, y0 - 4), "", "untitled"))
        kind = head and kind_by_heads(["/".join([*c[5], c[4]]) for c in head[0]])
        if not kind or not head[0][0][1] - 40 < y0 < head[1]:
            continue
        cols, top = head
        rows = [r for r in sh.rows(cols, top) if "group" in r or any(r["cells"])]
        if sum(1 for r in rows if "cells" in r and sum(1 for c in r["cells"] if c) >= 2) < 2:
            continue
        cols, rows = _folded([(*c[:5], [t for t in c[5] if _headword(t)]) for c in cols], rows)
        over = [ln for ln in sh.lines if cols[0][1] - 70 < ln[1] < cols[0][1] - 4 and cols[0][0] - 20 < ln[0] < cols[-1][2] and 4 < len(ln[4]) < 50 and ln[3] - ln[1] > 1.3 * (y1 - y0) / max(1, round((y1 - y0) / 10))]
        name = max(over, key=lambda ln: ln[3] - ln[1])[4] if over else ""       # PLUMBING FIXTURES, lettered large above it
        named = kind_of(name)
        if named in ("other", "hardware"):
            continue
        out.append({"title": name if named else "", "kind": named or kind, "bbox": [round(v, 1) for v in (cols[0][0], cols[0][1], cols[-1][2], max(r["y1"] for r in rows))], "top": top, "ruled": True,
                    "columns": [{"name": c[4], "over": c[5]} for c in cols], "rows": rows})
    return out


def _titled(sh, segs, dots, words, W, H, chars, lean=()):
    x0, y0 = min(t[0][0] for t in sh.titles), min(t[0][1] for t in sh.titles)
    rules = Rules(segs, (x0 - 1300, y0 - 300, W, H), words)
    if chars:
        words = _apart(words, rules, chars, [t[0] for t in sh.titles])
    given, spans, kept = [t for t in sh.titles if not TITLE.search(t[1])], sh.spans, {t[1] for t in sh.titles}
    sh = _Sheet(words, rules, dots, W, H)
    if len(given) > 1:
        sh.titles = [t for t in sh.titles if t[1] in kept]
    sh.titles += given
    sh.spans = spans
    out = []
    for t in sorted(sh.titles, key=lambda t: (t[0][1], t[0][0])):
        side = _sideways(sh, t)
        head = None if side else sh.header(t)
        if not head and not side and any(o is not t and o[2] == t[2] and o[1].upper() == t[1].upper() and 0 < o[0][1] - t[0][3] < 5 * (t[0][3] - t[0][1]) and o[0][0] < t[0][2] + 200 and o[0][2] > t[0][0] - 60 and sh.header(o) for o in sh.titles):
            continue                # DOOR SCHEDULE large over its part of the sheet, and again in the first box of the table: the second one names it
        ruled = bool(head)
        slant = _slanted(sh, t, *lean) if lean and not side else None
        if slant:
            out.append({"title": t[1], "kind": t[2], "bbox": [round(v, 1) for v in slant["box"]], "top": slant["top"], "ruled": True, "said": True, "chart": True,
                        "columns": [{"name": c[4], "over": c[5]} for c in slant["cols"]], "rows": slant["rows"], "edges": None, "boxed": True})
            continue
        chart = _matrix(sh, t) if t[2] == "finish" and not side else None
        if chart:
            out.append({"title": t[1], "kind": "finish", "bbox": [round(v, 1) for v in chart["box"]], "top": chart["top"], "ruled": True, "said": True, "chart": True, "left": chart["left"],
                        "columns": [{"name": c[4], "over": c[5]} for c in chart["cols"]], "rows": chart["rows"], "edges": None, "boxed": True})
            continue
        if head:
            cols, top = head
            rows = sh.rows(cols, top)
            if t[2] == "door" and len(more := sh.coded(cols, rows)) > len(cols):
                cols, head = more, (more, top)
                rows = sh.rows(cols, top)
            if not any("cells" in r and any(r["cells"]) for r in rows):
                head = None
        if head:
            ends = max((r["y1"] for r in rows), default=top)
            right = cols[-1][2]
            for nc, ny in sh.beside(cols, top) if t[0] not in sh.spans else ():
                more = sh.rows(nc, ny)
                rows += more
                right, ends = nc[-1][2], max([ends] + [r["y1"] for r in more])
            box = (cols[0][0], min(t[0][1], cols[0][1]), right, ends)
        else:
            boxed = None if side else _boxed(sh, t)
            got = side or boxed or t[0] not in sh.spans and (_blocks(sh, t) or _loose(sh, t) or _lettered(sh, t) or _listed(sh, t) or _lines_said(sh, t))
            if not got:
                continue
            ruled = bool(boxed)
            cols, top, rows = got
            box = (cols[0][0], t[0][1], cols[-1][2], max((r["y1"] for r in rows), default=top))
            if any(o is not t and o[2] == t[2] and t[0][3] < o[0][1] < top and box[0] - 5 < o[0][0] < box[2] and sh.header(o) for o in sh.titles):
                continue            # LIGHTING LEGEND over two switches, and further down LIGHT FIXTURE SCHEDULE over this table
        rows = [r for r in rows if "group" in r or any(r["cells"])]
        if sh.two and head:
            rows = _one_tongue(rows, _mark(cols))
        if t in given:
            cols = [(*c[:5], [x for x in c[5] if x != t[1]]) for c in cols]
        cols, rows = _folded(cols, rows)
        said = [r["cells"][0] for r in rows if "cells" in r]
        if sum(1 for m in said if re.fullmatch(r"\d{1,2}-[A-Z]{1,2}-?\d{3}[A-Z]?", m.strip())) * 2 > len(said):
            continue                # a list of drawings, one of them called DOOR SCHEDULE
        if t[2] == "unsure":
            kind = kind_by_heads(["/".join([*c[5], c[4]]) for c in cols])
            if kind not in ("equipment", "plumbing") and not (kind == "finish" and re.search(r"\b(?:ROOM|SPACE|AREA)S?\b", t[1], re.I)):
                continue            # ROOM SCHEDULE over FLOOR FINISH, BASE FINISH and WALL FINISH lists the finishes of the rooms
            t = (t[0], t[1], kind)
        # the same table is not read twice under two titles
        if any(min(box[2], o["bbox"][2]) - max(box[0], o["bbox"][0]) > .5 * (box[2] - box[0]) and min(box[3], o["bbox"][3]) - max(top, o["top"]) > .5 * (box[3] - top) for o in out):
            continue
        own = cols[0][4].upper().strip(" .:")
        if t[2] in ("door", "window") and own in ("DOOR", "WINDOW") and own.lower() != t[2] and kind_of(own.lower()) and kind_by_heads(["/".join([*c[5], c[4]]) for c in cols]) == own.lower():
            t = (t[0], _named_below(sh.lines, box, own.lower()) or f"{own.title()} schedule", own.lower())      # each name stands under its table, so the one above this table belongs to the table before it
        out.append({"title": t[1], "kind": t[2], "bbox": [round(v, 1) for v in box], "top": top, "ruled": ruled,
                    "columns": [{"name": c[4], "over": c[5]} for c in cols], "rows": rows, "edges": [(c[0], c[2]) for c in cols] if head and len(cols) == len(head[0]) else None})
    return out
