"""Labor pricing: crews, hours per unit and wage rates.

Every assembly's labor is its hours per unit (data/labor.json: the crew and the hours, taken from the productivity table
where an activity is the same work, otherwise worked back from the reference $/unit) times the crew's hourly cost:

* Open shop: the craft's reference wage (BLS median) x (1 + the open-shop burden) x the state's labor factor.
* Union / prevailing wage, with a wage determination for the project (picked, or found by state and county):
  base x (1 + the statutory burden) + fringe, for each craft the determination lists. A craft it does not list is
  priced at the open-shop reference x the state factor x the union multiplier, and the estimate says so.
* Union with no determination: the open-shop reference x the state factor x the union multiplier, as before.

The part of an assembly's reference $ that is not crew wages (equipment and other cost) is priced x the state factor.
A productivity factor on the project scales the crew time (1.10 = 10% slower than the reference).

Determinations: the starter rates shipped in data/prevailing_wages.json plus the ones imported here from the text of a
SAM.gov wage determination (saved in the user folder). Edits to either (counties, which classification a craft uses)
are kept in the user's labor settings.
"""
import datetime as dt
import json, os, re, threading

import hourfix, store

_lock = threading.RLock()
SETTINGS_PATH = os.path.join(store.USER_DIR, "labor_settings.json")
USER_WD_PATH = os.path.join(store.USER_DIR, "prevailing_wages.json")
GEO_KINDS = ("walls", "shoring", "foundations", "slopes", "earthwork")

STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
          "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
          "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
          "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
          "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
          "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
          "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
          "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "GU": "Guam", "VI": "Virgin Islands"}
STATE_CODE = {v.upper(): k for k, v in STATES.items()}

# which BidLine crafts a wage determination classification covers (one classification can cover several)
CRAFT_RX = [
    ("LAB", r"\bLABORER|\bLABOURER"),
    ("CAR", r"\bCARPENTER(?!.*PILE)|\bMILLWRIGHT"),
    ("DRY", r"DRY ?WALL|ACOUSTICAL|\bLATHER|\bTAPER|CEILING"),
    ("CEM", r"CEMENT MASON|CONCRETE FINISHER"),
    ("BRK", r"BRICK|BLOCK ?LAYER|STONE ?MASON|\bMASON\b(?!.*CEMENT)"),
    ("IRW", r"IRONWORKER(?!.*(STRUCTURAL|ORNAMENTAL))|REINFORC|\bRODMAN|RODBUSTER"),
    ("IRS", r"IRONWORKER(?!.*(REINFORC|RODMAN))|STRUCTURAL (STEEL|IRON)"),
    ("OPE", r"POWER EQUIPMENT OPERATOR|OPERATING ENGINEER|EQUIPMENT OPERATOR|OPERATOR:? (BACKHOE|EXCAVATOR|LOADER|BULLDOZER|GRADER|ROLLER)|\bIUOE\b"),
    ("OPC", r"\bCRANE"),
    ("PDR", r"PILE ?DRIVER|PILEDRIVER|DOCK ?BUILDER"),
    ("TMS", r"TRUCK ?DRIVER|TEAMSTER|DUMP TRUCK"),
    ("ELE", r"ELECTRICIAN|ELECTRICAL WORKER|INSIDE WIREMAN"),
    ("PLU", r"PLUMBER|PIPE ?FITTER|STEAM ?FITTER|SPRINKLER FITTER"),
    ("SHM", r"SHEET ?METAL"),
    ("PNT", r"PAINTER"),
    ("GLZ", r"GLAZIER"),
    ("FLR", r"FLOOR ?LAYER|RESILIENT|CARPET|TILE (SETTER|LAYER|FINISHER)|TERRAZZO"),
    ("ROF", r"ROOFER"),
    ("INS", r"INSULATOR|ASBESTOS WORKER|HEAT ?& ?FROST"),
    ("ELV", r"ELEVATOR"),
    ("HAZ", r"HAZARDOUS (MATERIAL|WASTE)|ABATEMENT"),
]


# ---------------------------------------------------------------- stored data
def data():
    return store.load_data("labor.json")


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def _write(path, obj):
    with _lock:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1)
        os.replace(tmp, path)


def settings():
    d = data()
    s = {"open_shop_burden": d["open_shop_burden"], "statutory_burden": d["statutory_burden"], "wages": {}, "wd_edits": {}}
    s.update(_read(SETTINGS_PATH, {}))
    return s


def put_settings(upd):
    """Change the burdens or a craft's open-shop wage. Values are checked; a wage of null puts the reference back."""
    d, s = data(), settings()
    for k in ("open_shop_burden", "statutory_burden"):
        if k in upd:
            v = float(upd[k])
            if not 0 <= v <= 2:
                raise ValueError(f"{k.replace('_', ' ')} must be between 0 and 2 (0% to 200%)")
            s[k] = v
    for c, v in (upd.get("wages") or {}).items():
        if c not in d["crafts"]:
            raise ValueError(f"Unknown craft {c}")
        if v in (None, ""):
            s["wages"].pop(c, None)
        else:
            v = float(v)
            if not 1 <= v <= 500:
                raise ValueError(f"The wage for {d['crafts'][c]['name']} must be between $1 and $500 an hour")
            s["wages"][c] = v
    _write(SETTINGS_PATH, s)
    return s


def wage(c, s=None, d=None):
    s, d = s or settings(), d or data()
    return float(s["wages"].get(c) or d["crafts"][c]["wage"])


def ref_rate(c, s=None, d=None):
    """Open-shop cost of an hour of the craft before the state factor: wage x (1 + burden)."""
    s = s or settings()
    return wage(c, s, d) * (1 + float(s["open_shop_burden"]))


def crafts():
    d, s = data(), settings()
    return [{"craft": k, **v, "wage": wage(k, s, d), "reference_wage": v["wage"], "edited": k in s["wages"],
             "rate": round(ref_rate(k, s, d), 4)} for k, v in d["crafts"].items()]


# ---------------------------------------------------------------- determinations
def _norm_county(c):
    c = re.sub(r"\b(county|counties|parish|borough)\b", "", str(c), flags=re.I)
    return re.sub(r"\s+", " ", c).strip().lower()


def determinations():
    s = settings()
    out = []
    for w in store.load_data("prevailing_wages.json")["determinations"] + _read(USER_WD_PATH, []):
        w = json.loads(json.dumps(w))
        e = s["wd_edits"].get(w["id"]) or {}
        if "counties" in e:
            w["counties"] = e["counties"]
        w["picks"] = e.get("picks") or {}
        w["crafts"] = sorted({c for k in w["classes"] for c in k["crafts"]})
        out.append(w)
    return out


def get_wd(wid):
    return next((w for w in determinations() if w["id"] == wid), None)


def class_for(w, craft, county=""):
    """The classification a determination uses for a craft: the one picked for it, else one that names the project's
    county, else the first that covers the craft."""
    idx = [i for i, k in enumerate(w["classes"]) if craft in k["crafts"]]
    if not idx:
        return None
    p = w.get("picks", {}).get(craft)
    if p is not None and int(p) in range(len(w["classes"])):
        return w["classes"][int(p)]
    cn = _norm_county(county)
    if cn:
        named = [i for i in idx if re.search(r"\b" + re.escape(cn) + r"\b", w["classes"][i]["name"].lower())]
        if named:
            return w["classes"][named[0]]
    return w["classes"][idx[0]]


def matches(state, county, kind=""):
    """Determinations that cover the project's state and county, best first: the construction type that fits the
    project (heavy / highway for the geotechnical types, building otherwise), then the latest."""
    st, cn = (state or "").upper()[:2], _norm_county(county)
    if not cn:
        return []
    want = ("heavy", "highway") if kind in GEO_KINDS else ("building",)
    hits = [w for w in determinations() if w.get("state") == st
            and ("*" in w.get("counties", []) or cn in {_norm_county(c) for c in w.get("counties", [])})]
    return sorted(hits, key=lambda w: (any(t.lower() in want for t in w.get("types", [])), w.get("effective") or ""), reverse=True)


def resolve(info):
    """Which way the project's labor is priced: ('open' | 'prevailing' | 'union-factor', determination or None, note)."""
    if "union" not in str(info.get("labor", "")).lower():
        return "open", None, ""
    pick = str(info.get("wd") or "")
    if pick == "none":
        return "union-factor", None, "Prevailing-wage rates are switched off for this project."
    if pick:
        w = get_wd(pick)
        if w:
            return "prevailing", w, ""
        return "union-factor", None, f"The wage determination {pick} picked for this project is no longer in the program."
    hits = matches(info.get("state"), info.get("county"), info.get("kind", ""))
    if hits:
        return "prevailing", hits[0], ""
    if not str(info.get("county") or "").strip():
        return "union-factor", None, "Set the project's county (or pick a wage determination) to price labor at prevailing-wage rates."
    return "union-factor", None, (f"No wage determination in the program covers {info.get('county')} County, "
                                  f"{(info.get('state') or '').upper()}. Import one on the Labor rates page.")


def edit_wd(wid, counties=None, picks=None):
    w = get_wd(wid)
    if not w:
        raise KeyError(wid)
    s = settings()
    e = s["wd_edits"].setdefault(wid, {})
    if counties is not None:
        if isinstance(counties, str):
            counties = [c for c in re.split(r"[,;\n]+", counties)]
        e["counties"] = [re.sub(r"\s+", " ", c).strip() for c in counties if str(c).strip()]
    if picks is not None:
        for c, i in picks.items():
            if i in (None, ""):
                e.setdefault("picks", {}).pop(c, None)
                continue
            i = int(i)
            if not (0 <= i < len(w["classes"])):
                raise ValueError(f"No classification {i} in {wid}")
            e.setdefault("picks", {})[c] = i
    _write(SETTINGS_PATH, s)
    return get_wd(wid)


def delete_wd(wid):
    user = _read(USER_WD_PATH, [])
    keep = [w for w in user if w["id"] != wid]
    if len(keep) == len(user):
        raise KeyError(wid)
    _write(USER_WD_PATH, keep)
    s = settings()
    s["wd_edits"].pop(wid, None)
    _write(SETTINGS_PATH, s)


def import_wd(text, counties=None):
    """Parse the text of a wage determination and keep it. A determination with the same number replaces the old one."""
    w = parse_wd(text)
    if counties:
        w["counties"] = [c.strip() for c in re.split(r"[,;\n]+", counties) if c.strip()] if isinstance(counties, str) else counties
    user = [x for x in _read(USER_WD_PATH, []) if x["id"] != w["id"]]
    user.append(w)
    _write(USER_WD_PATH, user)
    return get_wd(w["id"])


# ---------------------------------------------------------------- reading a SAM.gov wage determination
_RATE = re.compile(r"^(?P<ind>\s*)(?P<label>.*?)(?:\.{2,}|\s{2,}|:)\s*\$\s*(?P<base>\d[\d,]*\.\d{2})\s*(?P<fringe>.*)$")
_BLOCK = re.compile(r"^\s*(?P<code>[A-Z]{4}\d{4}-\d{3}|SU[A-Z]{2}\d{4}-\d{3}|UAVG-[A-Z]{2}-\d{4}-\d{3})\s+(?P<date>\d{2}/\d{2}/\d{4})")


def _iso(mdy):
    try:
        return dt.datetime.strptime(mdy, "%m/%d/%Y").date().isoformat()
    except ValueError:
        return ""


def _fringe(text, base):
    t = text.replace("*", " ")
    pct = sum(float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*%", t))
    t = re.sub(r"\d+(?:\.\d+)?\s*%", " ", t)
    amt = sum(float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.\d+|\b\d+\b", t))
    notes = re.findall(r"(?<![A-Za-z])([a-z])(?![A-Za-z])", t)
    return round(amt + base * pct / 100, 4), pct, notes


def crafts_for(name):
    u = name.upper()
    return [c for c, rx in CRAFT_RX if re.search(rx, u)]


def parse_wd(text):
    text = str(text or "").replace("\r", "")
    m = re.search(r"General Decision Number:?\s*([A-Z]{2}\d{8})(?:\s+(\d{2}/\d{2}/\d{4}))?", text)
    if not m:
        raise ValueError("This does not look like a wage determination: there is no 'General Decision Number' line. "
                         "Paste the whole determination as SAM.gov shows it.")
    wid, pub = m.group(1), m.group(2) or ""
    st = re.search(r"^\s*State:\s*(.+)$", text, re.M)
    state_name = st.group(1).strip().upper() if st else ""
    state = STATE_CODE.get(state_name, wid[:2])
    ct = re.search(r"^\s*Construction Types?:\s*(.+)$", text, re.M)
    types = [t.strip().title() for t in re.split(r",|\band\b", ct.group(1)) if t.strip()] if ct else []
    cm = re.search(r"^\s*Count(?:y|ies):\s*(.+?)(?:\n\s*\n|\Z)", text, re.M | re.S)
    counties = []
    if cm:
        ctext = re.sub(r"\s+", " ", cm.group(1))
        if re.search(r"statewide", ctext, re.I):
            counties = ["*"]
        else:
            ctext = re.sub(r"\b(Counties|County|Parishes|Parish|Boroughs?)\b\s*(in|,)?\s*(" + "|".join(map(re.escape, STATES.values())) + r")?\.?",
                           ",", ctext, flags=re.I)
            ctext = re.sub(r"\(.*?\)", "", ctext)
            counties = [c.strip(" .") for c in re.split(r",|\band\b", ctext) if c.strip(" .")]
    mods = re.findall(r"^\s*(\d{1,3})\s+(\d{2}/\d{2}/\d{4})\s*$", text, re.M)
    eff = _iso(max(mods, key=lambda x: int(x[0]))[1]) if mods else _iso(pub)
    mod_no = max((int(x[0]) for x in mods), default=0)

    classes, buf, heading, group = [], [], "", ""
    for raw in text.split("\n"):
        line = raw.rstrip()
        if "|" in line or re.match(r"^\s*-{5,}|^\s*_{5,}", line):
            buf, heading = [], ""
            continue
        b = _BLOCK.match(line)
        if b:
            group, buf, heading = f"{b.group('code')} {b.group('date')}", [], ""
            continue
        if re.match(r"^\s*Rates\s+Fringes\s*$", line):
            buf, heading = [], ""
            continue
        r = _RATE.match(line) if "$" in line else None
        if r and group:
            label = re.sub(r"\s+", " ", r.group("label")).strip(" .:")
            base = float(r.group("base").replace(",", ""))
            fringe, pct, notes = _fringe(r.group("fringe"), base)
            if r.group("ind").__len__() >= 2:
                heads = [t for ind, t in buf if not ind]
                cont = [t for ind, t in buf if ind]
                if heads:
                    heading = " ".join(heads)
                label = " ".join(cont + [label]).strip()
                name = f"{heading}: {label}" if heading and label else (heading or label)
            else:
                name = " ".join([t for _, t in buf] + [label]).strip()
                heading = ""
            buf = []
            name = re.sub(r"\s+", " ", name).strip(" .:")
            if not name:
                continue
            classes.append({"name": name, "base": base, "fringe": fringe, "fringe_pct": pct, "notes": notes,
                            "group": group, "crafts": crafts_for(name)})
            continue
        t = line.strip()
        if not t:
            continue
        if group:
            buf.append((len(line) - len(line.lstrip()) >= 2, t))
            buf = buf[-3:]
    if not classes:
        raise ValueError(f"No wage rates were found in {wid}. Paste the whole determination, including the rate tables.")
    return {"id": wid, "title": f"{wid} {STATES.get(state, state)}: {', '.join(types) or 'construction'}", "state": state,
            "counties": counties, "types": types, "effective": eff, "modification": mod_no, "published": _iso(pub),
            "source": f"Wage determination {wid}, modification {mod_no}, imported from pasted text", "origin": "imported",
            "imported": dt.date.today().isoformat(), "classes": classes,
            "note": "Rates as pasted. Check the modification number against SAM.gov before bidding."}


# ---------------------------------------------------------------- pricing
class Pricer:
    """Prices assembly labor for one project and keeps the hours by craft for the estimate."""

    def __init__(self, info, lab_f, union_mult):
        self.d, self.s = data(), settings()
        self.info, self.lab_f, self.union = info, float(lab_f), float(union_mult)
        self.mode, self.wd, self.note = resolve(info)
        try:
            self.pf = float(info.get("productivity_factor") or 1.0)
        except (TypeError, ValueError):
            self.pf = 1.0
        if not 0.2 <= self.pf <= 5:
            self.pf = 1.0
        self.county = str(info.get("county") or "")
        self.rates = {c: self._rate(c) for c in self.d["crafts"]}
        self.hours, self.cost, self.other, self.manual, self.nocrew = {}, {}, 0.0, 0.0, 0.0
        self.asm = hourfix.crews(self.d["assemblies"], info)    # the project's choice of old or new hours

    def _rate(self, c):
        ref = ref_rate(c, self.s, self.d)
        st = (self.info.get("state") or "").upper()[:2]
        if self.d["crafts"][c].get("staff"):    # salaried staff: a wage determination does not cover them
            return {"rate": ref * self.lab_f, "basis": "staff",
                    "source": f"Salaried staff: reference ${wage(c, self.s, self.d):.2f}/h + {self.s['open_shop_burden']:.0%} burden x {st} labor factor {self.lab_f:g}"}
        if self.mode == "open":
            return {"rate": ref * self.lab_f, "basis": "open shop",
                    "source": f"Reference ${wage(c, self.s, self.d):.2f}/h + {self.s['open_shop_burden']:.0%} burden x {st} labor factor {self.lab_f:g}"}
        if self.mode == "prevailing":
            k = class_for(self.wd, c, self.county)
            if k:
                stat = float(self.s["statutory_burden"])
                return {"rate": k["base"] * (1 + stat) + k["fringe"], "basis": "prevailing", "cls": k["name"],
                        "source": f"{self.wd['id']} {k.get('group', '')} {k['name']}: ${k['base']:.2f} + {stat:.0%} payroll burden + ${k['fringe']:.2f} fringe".replace("  ", " ")}
        return {"rate": ref * self.lab_f * self.union, "basis": "union factor",
                "source": (f"No {self.d['crafts'][c]['name'].lower()} rate in {self.wd['id']}: " if self.mode == "prevailing" else "")
                          + f"reference ${ref:.2f}/h x {st} labor factor {self.lab_f:g} x union multiplier {self.union:g}"}

    def unit(self, code, ref_labor):
        """Labor $ per unit of an assembly."""
        a = self.asm.get(code)
        if not a:   # an assembly with no crew on file: the reference $ as before
            return float(ref_labor) * self.lab_f * self.union_no_crew()
        wages = sum(s * self.rates[c]["rate"] for c, s in a["crew"]) * a["hours"]
        return self.pf * (wages + a["other"] * self.lab_f * self.union_for_other(a))

    def equipment(self, code):
        """The equipment part of unit(): what an assembly's labor price carries beyond its crew's wages."""
        a = self.asm.get(code)
        return self.pf * a["other"] * self.lab_f * self.union_for_other(a) if a else 0.0

    def union_for_other(self, a=None):
        if a and a["crew"] and all(self.d["crafts"][c].get("staff") for c, _ in a["crew"]):
            return 1.0      # a salaried staff line's vehicle, phone and office costs are not union labor
        return self.union if self.mode == "union-factor" else 1.0

    def union_no_crew(self):
        return 1.0 if self.mode == "open" else self.union

    def add(self, code, qty, ref_labor):
        """Count a takeoff line's crew hours and cost by craft."""
        a = self.asm.get(code)
        q = float(qty)
        if not a:
            self.nocrew += q * float(ref_labor) * self.lab_f * self.union_no_crew()
            return
        for c, s in a["crew"]:
            h = q * a["hours"] * s * self.pf
            self.hours[c] = self.hours.get(c, 0) + h
            self.cost[c] = self.cost.get(c, 0) + h * self.rates[c]["rate"]
        self.other += q * self.pf * a["other"] * self.lab_f * self.union_for_other(a)

    def add_manual(self, qty, lab_unit):
        """A line priced by hand or from the Takeoff Workbench: its labor is not split by craft."""
        self.manual += float(qty) * float(lab_unit)

    def line_hours(self, code):
        a = self.asm.get(code)
        return a["hours"] * self.pf if a and a["crew"] else 0.0

    def summary(self):
        st = (self.info.get("state") or "").upper()[:2]
        rows, warn, missing = [], [], []
        for c in sorted(self.hours, key=lambda c: -self.cost[c]):
            r = self.rates[c]
            rows.append({"craft": c, "name": self.d["crafts"][c]["name"], "hours": round(self.hours[c], 1),
                         "rate": round(r["rate"], 2), "cost": round(self.cost[c], 2), "basis": r["basis"], "source": r["source"]})
            if self.mode == "prevailing" and r["basis"] not in ("prevailing", "staff") and self.hours[c] > 0:
                missing.append(self.d["crafts"][c]["name"].lower())
        if missing:
            warn.append(f"{self.wd['id']} has no rate for {', '.join(missing)}. Those hours are priced at the open-shop "
                        f"reference x {st} labor factor x union multiplier {self.union:g}.")
        if self.note:
            warn.append(self.note)
        if self.wd and self.wd.get("origin") == "starter":
            warn.append(f"{self.wd['title']} is the starter set from the wall estimator (unverified). Import the current "
                        "determination for this county to bid with it.")
        label = {"open": f"Open shop: national reference wages x {st} labor factor {self.lab_f:g}",
                 "prevailing": f"Prevailing wage: {self.wd['title']}" if self.wd else "",
                 "union-factor": f"Union: national reference x {st} labor factor {self.lab_f:g} x union multiplier {self.union:g}"}[self.mode]
        wd = {k: self.wd.get(k) for k in ("id", "title", "effective", "source", "origin", "modification")} if self.wd else None
        cands = [{"id": w["id"], "title": w["title"]} for w in determinations() if w.get("state") == st]
        return {"basis": self.mode, "label": label, "wd": wd, "county": self.county, "productivity_factor": self.pf,
                "crafts": rows, "hours": round(sum(self.hours.values()), 1), "crew_cost": round(sum(self.cost.values()), 2),
                "other": round(self.other, 2), "no_crew": round(self.nocrew, 2), "manual": round(self.manual, 2),
                "warnings": warn, "candidates": cands,
                "burdens": {"open_shop": self.s["open_shop_burden"], "statutory": self.s["statutory_burden"]}}
