"""Your own way of pricing a block wall: rates, crew schedule, markups and terms read from your quote workbook.

BidLine ships with none of these numbers. A workbook is read on this computer and becomes a set of rates in the user folder
(wall_rates.json) that you can edit. Nothing in a set is used until you start a wall quote with it on a project.

  read(file)          a quote workbook -> a set of rates, the quote's own walls, and things to check in the workbook
  start(p, set)       a wall quote on a project: the walls of the workbook, or new walls sized from the set
  compute(q)          cost and price of each wall, and the price of each activity
  proposal_html(p)    the proposal, laid out by wall with your notes and numbered terms

How a wall is priced: material quantity x price, plus the crew schedule (days x hours x people x burdened rate), plus
equipment and other charges, then contingency, overhead and profit, each a percent of cost. The activity hours only share
the crew's cost out between the activities; they never change the price."""
import copy
import datetime as dt
import json
import math
import os
import re
import threading
import uuid

import store

PATH = os.path.join(store.USER_DIR, "wall_rates.json")
_lock = threading.Lock()
BY_LENGTH = re.compile(r"pipe|cap\b|adhesive|sealant|base layer|river|sleeve", re.I)
BIG = 1e9


class NotAQuote(ValueError):
    pass


def num(v, d=0.0, lo=0.0, hi=BIG):
    if isinstance(v, bool):
        return d
    try:
        x = float(str(v).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return d
    return min(hi, max(lo, x)) if math.isfinite(x) else d


def text(v, n=300):
    return re.sub(r"[\x00-\x08\x0b-\x1f]", " ", str(v if v is not None else "")).strip()[:n]


# ------------------------------------------------------------------ the sets kept on this computer
def sets():
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (FileNotFoundError, ValueError):
        return []


def _save(rows):
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)
    os.replace(tmp, PATH)


def find(sid):
    for s in sets():
        if s["id"] == sid:
            return s
    raise KeyError("That set of rates is no longer here.")


def put(s):
    with _lock:
        rows = [x for x in sets() if x["id"] != s["id"]]
        _save([s] + rows)
    return s


def delete(sid):
    with _lock:
        _save([x for x in sets() if x["id"] != sid])


# ------------------------------------------------------------------ reading a workbook
class Sheet:
    """A worksheet as values, with the few lookups the reader needs. Labels are found by their words, not their cell."""

    def __init__(self, ws):
        self.name = ws.title
        self.v = {(c.row, c.column): c.value for r in ws.iter_rows(max_row=400, max_col=40) for c in r if c.value is not None}
        self.rows = max([r for r, _ in self.v] or [0])

    def get(self, r, c):
        return self.v.get((r, c))

    def label(self, rx, after=0, col=None):
        for (r, c) in sorted(self.v):
            if r > after and (col is None or c == col) and isinstance(self.v[(r, c)], str) and re.match(rx, self.v[(r, c)].strip().rstrip(": "), re.I):
                return r, c
        return None

    def right(self, rx, after=0, kind=(int, float, str), reach=3, col=None):
        at = self.label(rx, after, col)
        if at:
            for c in range(at[1] + 1, at[1] + 1 + reach):
                x = self.get(at[0], c)
                if x is not None and isinstance(x, kind) and not isinstance(x, bool):
                    return x
        return None


def _table(sh, head, after):
    """The rows under a heading row that holds these column names, down to its sub-total. head: {key: pattern}"""
    for r in range(after + 1, sh.rows + 1):
        at = {}
        for k, rx in head.items():
            for c in range(1, 14):
                x = sh.get(r, c)
                if isinstance(x, str) and c not in at.values() and re.match(rx, x.strip(), re.I):
                    at[k] = c
                    break
        if len(at) == len(head):
            out = []
            for i in range(r + 1, sh.rows + 1):
                said = [x.strip() for x in (sh.get(i, c) for c in range(1, 13)) if isinstance(x, str)]
                if any(re.match(r"(sub-?\s?)?total\b", x, re.I) for x in said) or "Unit Cost" in said or said and re.fullmatch(r"[IVX]+\.?", said[0]):
                    break
                out.append({"row": i, "scope": text(sh.get(i, 2), 80), **{k: sh.get(i, c) for k, c in at.items()}})
            return r, out
    return after, []


def _wall_sheet(sh):
    top, mats = _table(sh, {"desc": r"material description", "spec": "specification", "qty": "quantity$", "unit": "unit$", "price": "unit cost", "cost": "cost$"}, 0)
    mid, labor = _table(sh, {"desc": "labor type", "men": r"no\.? of manpower", "hours": "duration", "price": "unit cost", "cost": "cost$"}, top)
    if not mats or not labor:
        return None
    low, equip = _table(sh, {"desc": "equipment$", "n": r"no\.? of equipment", "months": "duration", "price": "unit cost", "cost": "cost$"}, mid)
    _, other = _table(sh, {"desc": "description$", "qty": "quantity$", "price": "unit cost", "cost": "cost$"}, low)
    lf = sh.label("total linear")
    w = {"sheet": sh.name, "name": sh.name, "sf": num(sh.right("quantity$", kind=(int, float))), "unit": text(sh.right("unit$", kind=str), 12),
         "lf": num(sh.get(lf[0] + 1, lf[1])) if lf else 0.0}
    w["lines"] = [{"scope": x["scope"], "desc": text(x["desc"], 90) if len(text(x["desc"], 400)) < 90 else x["scope"] + " (supplies)", "spec": text(x["spec"], 80), "unit": text(x["unit"], 12) or "EA",
                   "qty": num(x["qty"]), "price": num(x["price"]), "lab": 0.0} for x in mats if x["scope"] and num(x["qty"]) and num(x["price"])]
    w["activities"] = [{"scope": x["scope"], "hours": num(x["men"]) * num(x["hours"])} for x in labor if x["scope"] and num(x["men"]) * num(x["hours"])]
    w["labor_cost"] = sum(num(x["cost"]) for x in labor if x["scope"])     # the sub-total under the list has no name
    w["equip"] = [{"scope": x["scope"], "desc": text(x["desc"], 90), "n": num(x["n"]), "months": num(x["months"]), "price": num(x["price"])}
                  for x in equip if x["scope"] and num(x["n"]) and num(x["months"])]
    w["other"] = [{"desc": x["scope"], "amount": round(num(x["qty"]) * num(x["price"]), 2)} for x in other if x["scope"] and num(x["qty"]) and num(x["price"])]
    # the crew: a wage column for the journeyman and one for the foreman, then the schedule
    wg = sh.label("taxable wages")
    crew, classes = [], []
    if wg:
        cols = [c for c in range(wg[1] + 1, wg[1] + 6) if isinstance(sh.get(wg[0], c), (int, float))]
        def pick(rx, c):
            at = sh.label(rx, wg[0], wg[1])
            return num(sh.get(at[0], c)) if at and at[0] < wg[0] + 8 else 0.0
        rate = lambda rx: sum(num(sh.get(r, cols[0] - 1)) for r in range(wg[0] + 1, wg[0] + 8) if isinstance(sh.get(r, wg[1]), str) and re.match(rx, sh.get(r, wg[1]).strip(), re.I)) if cols else 0
        for i, c in enumerate(cols[:2]):
            classes.append({"name": ("Journeyman", "Foreman")[i], "wage": num(sh.get(wg[0], c)), "fringe": pick("(fringe )?benefits|fringe", c), "wc": round(100 * rate(r"wc\b|workers"), 4),
                            "tax": round(100 * rate(r"fica|unemployment|employer payroll|tax\b"), 4)})
        sc = sh.label("activity$", wg[0], wg[1])
        if sc:
            hd = {sh.get(sc[0], c).strip().lower(): c for c in range(sc[1], sc[1] + 9) if isinstance(sh.get(sc[0], c), str)}
            col = lambda rx: next((c for h, c in hd.items() if re.match(rx, h)), None)
            d, who, men = col(r"no\.? of days"), col("manpower type"), col(r"no\.? of manpower")
            for r in range(sc[0] + 1, sc[0] + 25):
                ph = sh.get(r, sc[1])
                if not isinstance(ph, str) or not (d and who and men):
                    break
                cls = "Foreman" if "foreman" in text(sh.get(r, who)).lower() else "Journeyman"
                row = next((x for x in crew if x["phase"] == text(ph, 40)), None)
                if not row:
                    crew.append(row := {"phase": text(ph, 40), "days": num(sh.get(r, d)), "Foreman": 0.0, "Journeyman": 0.0})
                row[cls] += num(sh.get(r, men))
    w["crew"], w["classes"] = crew, classes
    pct = lambda rx: sh.right(rx, kind=(int, float), reach=2, col=5)
    w["markups"] = {k: round(100 * num(v), 4) for k, v in (("cont", pct(r"contingen\w+")), ("overhead", pct("overhead")), ("profit", pct("profit"))) if v is not None}
    w["sf2"] = [num(x) for (r, c), x in sh.v.items() if r == 1 and c > 12 and isinstance(x, (int, float)) and w["sf"] and 0.7 < x / w["sf"] < 1.4 and abs(x - w["sf"]) > 1]
    return w


PRIVATE = [(re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email]"), (re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b"), "[phone]"), (re.compile(r"https?://\S+"), "[link]")]


def _cover(sh):
    """Terms and notes, with the names in them turned into blanks that each project fills in."""
    at = sh.label(r"terms\s*(and|&)\s*condition")
    if not at:
        return [], [], {}, []
    addr, cust, block = text(sh.right("project address", kind=str)), "", []
    who = sh.label("customer$")
    if who:
        block = [text(sh.get(r, who[1])) for r in range(who[0] + 1, who[0] + 8) if isinstance(sh.get(r, who[1]), str)]
        cust = next((x for x in block if re.search(r"\b(inc|llc|company|corp|co)\b", x, re.I)), "")
    comp = next((text(x) for (r, c), x in sorted(sh.v.items()) if r < (who[0] if who else 14) and isinstance(x, str) and re.search(r"\b(LLC|Inc|Corp|Co)\b\.?$", x.strip())), "")
    short = re.sub(r",?\s*(LLC|Inc|Corp|Co)\.?$", "", comp).strip()
    def blank(s):
        s = s.replace("\u2019", "'")
        for a, b in ((addr, "{address}"), (comp, "{company}"), (short, "{company}"), (cust, "{customer}"), *((x, "[left out]") for x in block)):
            if len(a) > 5 and not a.endswith(":"):
                s = s.replace(a, b)
        for rx, b in PRIVATE:
            s = rx.sub(b, s)
        return re.sub(r"[ \t]+", " ", s).strip()[:4000]
    end = sh.label(r"signature", at[0]) or (sh.rows + 1, 0)
    head = sh.label(r"item$") or (0, 0)
    items = {r for (r, c), x in sh.v.items() if head[0] < r < at[0] and c == head[1] and re.fullmatch(r"\d+\.?|[IVX]+\.?", str(x).strip())
             and any(isinstance(y, (int, float)) and y > 100 for (q, _), y in sh.v.items() if q == r)}     # the numbered rows that carry a price
    col = lambda a, b: [sh.get(r, c) for (r, c) in sorted(sh.v) if a < r < b and r not in items and isinstance(sh.get(r, c), str) and len(sh.get(r, c)) > 60]
    terms = [re.sub(r"^\s*\d+\.(?=\s)\s*", "", blank(x)) for x in col(at[0], end[0])]
    info = {"valid": text(sh.right("validity")), "date": sh.right("date$", kind=(dt.datetime, dt.date))}
    said = [max((x for (r, c), x in sh.v.items() if r == i and isinstance(x, str)), key=len, default="") for i in sorted(items) if i > head[0]]
    return terms, [blank(x) for x in col(head[0], at[0])], info, [text(blank(x), 300) for x in said if len(x) > 20]


JOB = re.compile(r"project labor|\bPLA\b|\bState\b|New Jersey|New York|Allan Block|rigid inclusion|\bCAP\b|weeks?\b|design manual|Form ST|N\.J\.|Section \d", re.I)


def _checks(walls, notes, info):
    """Things in the workbook that look like a slip. Each is for a person to look at: BidLine changes nothing."""
    out = []
    for w in walls:
        have, used = sum(a["hours"] for a in w["activities"]), hours(w)
        cost = sum(rate(c) * x["days"] * 8 * x[c["name"]] for x in w["crew"] for c in w["classes"])
        big = used > 200
        if used and big and abs(have / used - 1) > 0.05:
            up = 1 + sum(w["markups"].values()) / 100
            out.append(f"{w['name']}: the activity list adds up to {have:,.0f} hours, and the price uses the crew schedule, {used:,.0f} hours. The difference is worth about ${abs(have - used) * cost / used * up:,.0f} with markup.")
        for x in w["sf2"]:
            out.append(f"{w['name']}: it is priced at {w['sf']:,.1f} SF, and another total at the top of the sheet says {x:,.1f} SF.")
        b = next((x for x in w["lines"] if "base layer" in x["scope"].lower()), None)
        if b and w["lf"] and b["unit"].lower().startswith("ton") and big:
            six = w["lf"] * 2.5 * 0.5 * 0.051
            out.append(f"{w['name']}: base stone is {b['qty']:,.0f} tons. A base {w['lf']:,.0f} LF long, 2.5 ft wide and 6 in thick needs about {six:,.0f}. Check the length and thickness in its formula.")
        short = lambda t: re.sub(r"^(.{25,40}) .*", r"\1", t)
        free = [f"{short(x['desc'])} for {x['scope'].lower()}" for x in w["equip"] if not x["price"]]
        if free:
            out.append(f"{w['name']}: equipment with a duration and no price: {'; '.join(free)}.")
    if walls and not walls[0]["markups"].get("profit"):
        out.append("Profit is 0%.")
    d = info.get("date")
    m = re.match(r"(\d+)\s*day", info.get("valid") or "", re.I)
    if d and m:
        end = (d.date() if isinstance(d, dt.datetime) else d) + dt.timedelta(days=int(m.group(1)))
        if end < dt.date.today():
            out.append(f"The quote was valid until {end.strftime('%B')} {end.day}, {end.year}.")
    if any("excludes" in n and "sales tax" in n for n in notes):
        out.append("The notes say sales tax is excluded. Check that no supplier price already includes it.")
    return out


def _crew_setup(w):
    """How a wall of about this size was staffed: its crew, equipment and other charges. The longest stretch of days grows with the wall."""
    peak = max(w["crew"], key=lambda x: x["days"])
    return {"name": w["name"], "work": w["work"], "sf": w["sf"], "sf_day": round(w["sf"] / peak["days"], 2) if peak["days"] else 0.0, "crew": w["crew"], "activities": w["activities"],
            "equip": [{**x, "months": round(x["months"], 4)} for x in w["equip"] if x["price"]], "other": w["other"]}


def read(f, name="Quote workbook"):
    import openpyxl
    try:
        wb = openpyxl.load_workbook(f, data_only=True, read_only=False)
    except Exception:
        raise NotAQuote("BidLine could not open that file. Save it from Excel as .xlsx and try again.")
    pages = [Sheet(ws) for ws in wb.worksheets if ws.sheet_state == "visible"]
    found = [w for w in map(_wall_sheet, pages) if w]
    # a sheet whose labor lines are what its crew schedule costs is a wall; the others (fence sleeves) add lines to the first wall
    is_wall = lambda w: w["crew"] and w["sf"] and abs(crew_cost(w) - w["labor_cost"]) < 1 + 0.001 * w["labor_cost"]
    walls, adds = [w for w in found if is_wall(w)], [w for w in found if not is_wall(w)]
    if not walls:
        raise NotAQuote("BidLine did not find a wall sheet with materials, labor and a crew schedule in that workbook. If it was not saved by Excel, open it there, save it and try again.")
    for a in adds:
        n = a["sf"] or 1
        for i, x in enumerate(a["lines"]):
            x["lab"] = round(a["labor_cost"] / x["qty"], 4) if i == 0 else 0.0
            x["desc"] = x["desc"] or a["name"]
            walls[0]["lines"].append(x)
    for w in walls:
        for x in w["lines"]:
            x["desc"] = x["desc"] or x["spec"] or x["scope"]
    terms, notes, info, said = next((c for c in map(_cover, pages) if c[0]), ([], [], {}, []))
    for i, w in enumerate(walls):
        w["work"] = said[i] if len(said) >= len(walls) else ", ".join(dict.fromkeys(a["scope"] for a in w["activities"]))[:300]
    m = walls[0]
    by = lambda x: "LS" if x["unit"].upper() in ("LS", "L.S", "L.S.") else "LF" if m["lf"] and BY_LENGTH.search(x["scope"] + " " + x["desc"]) else "SF"
    size = {"LS": 1, "LF": m["lf"], "SF": m["sf"]}
    s = {"id": uuid.uuid4().hex[:10], "name": text(re.sub(r"\.xls[xm]?$", "", name), 80), "added": dt.date.today().isoformat(),
         "materials": [{**{k: x[k] for k in ("scope", "desc", "spec", "unit", "price", "lab")}, "by": by(x), "per": round(x["qty"] / size[by(x)], 6)} for x in m["lines"]],
         "classes": m["classes"], "crews": [_crew_setup(w) for w in walls], "markups": {"cont": 0, "overhead": 0, "profit": 0, **m["markups"]}, "terms": terms, "notes": notes}
    s["quote"] = [{k: copy.deepcopy(w[k]) for k in ("name", "work", "sf", "lf", "lines", "crew", "activities", "other")} | {"equip": [x for x in w["equip"] if x["price"]]} for w in walls]
    odd = [m.group(1) for t in number(terms) if JOB.search(t) and (m := re.match(r"(\d+(?:\.[a-z])?)", t))]
    more = [f"Terms {', '.join(odd)} may be specific to this job (its state, schedule, labor agreement or soil work). Read them before you use them on another job."] if odd else []
    return {"set": s, "checks": _checks(walls, notes, info) + more, "total": round(compute({"walls": s["quote"], "classes": s["classes"], "markups": s["markups"]})["price"], 2)}


# ------------------------------------------------------------------ pricing
def rate(c):
    """What an hour costs: wage, fringe, and workers' compensation and payroll tax on the wage."""
    return num(c["wage"]) * (1 + (num(c["wc"]) + num(c["tax"])) / 100) + num(c["fringe"])


def hours(w):
    return sum(num(x["days"]) * 8 * (num(x["Foreman"]) + num(x["Journeyman"])) for x in w["crew"])


def crew_cost(w, classes=None):
    r = {c["name"]: rate(c) for c in classes or w["classes"]}
    return sum(num(x["days"]) * 8 * num(x[n]) * r.get(n, 0.0) for x in w["crew"] for n in ("Foreman", "Journeyman"))


def compute(q):
    up = 1 + sum(num(q["markups"].get(k)) for k in ("cont", "overhead", "profit")) / 100
    out, cost = [], 0.0
    for w in q["walls"]:
        mat = sum(num(x["qty"]) * num(x["price"]) for x in w["lines"])
        extra = sum(num(x["qty"]) * num(x["lab"]) for x in w["lines"])
        lab, eq, oth = crew_cost(w, q["classes"]), sum(num(x["n"]) * num(x["months"]) * num(x["price"]) for x in w["equip"]), sum(num(x["amount"]) for x in w["other"])
        act, total = {}, sum(num(a["hours"]) for a in w["activities"])
        def add(k, i, v):
            act.setdefault(k or "Other", [0.0, 0.0, 0.0])[i] += v
        for x in w["lines"]:
            add(x["scope"], 0, num(x["qty"]) * num(x["price"])); add(x["scope"], 1, num(x["qty"]) * num(x["lab"]))
        for a in w["activities"]:
            add(a["scope"], 1, lab * num(a["hours"]) / total if total else 0)
        if not total and lab:
            add("Labor", 1, lab)
        for x in w["equip"]:
            add(x["scope"], 2, num(x["n"]) * num(x["months"]) * num(x["price"]))
        for x in w["other"]:
            add(x["desc"], 0, num(x["amount"]))
        c = mat + extra + lab + eq + oth
        cost += c
        out.append({"name": w["name"], "sf": num(w["sf"]), "lf": num(w["lf"]), "material": mat, "labor": lab + extra, "equipment": eq, "other": oth, "cost": c, "price": round(c * up, 2), "hours": hours(w),
                    "per_sf": c * up / num(w["sf"]) if num(w["sf"]) else 0, "activities": [{"scope": k, "material": v[0], "labor": v[1], "equipment": v[2], "price": sum(v) * up} for k, v in act.items() if sum(v)]})
    return {"walls": out, "cost": cost, "price": round(sum(x["price"] for x in out), 2), "markup": {k: cost * num(q["markups"].get(k)) / 100 for k in ("cont", "overhead", "profit")}, "hours": sum(x["hours"] for x in out)}


def size_wall(s, w):
    """A new wall from the set: each material by its amount per SF or LF, and the crew setup nearest in size,
    with its main stretch of days (and the equipment months) scaled to the wall."""
    base, whole = {"LS": 1, "LF": w["lf"], "SF": w["sf"]}, lambda x: math.ceil(round(x, 6))
    c = min((x for x in s["crews"] if num(x["sf"])), key=lambda x: abs(math.log(w["sf"] / x["sf"])), default=None)
    out = {"name": w["name"], "work": c["work"] if c else "", "sf": w["sf"], "lf": w["lf"], "crew": [], "activities": [], "equip": [], "other": [],
           "lines": [{**{k: x[k] for k in ("scope", "desc", "spec", "unit", "price", "lab")}, "qty": whole(num(x["per"]) * base[x["by"]])} for x in s["materials"]]}
    if c:
        old = max(num(x["days"]) for x in c["crew"]) if c["crew"] else 0
        new = max(1, whole(w["sf"] / c["sf_day"])) if c["sf_day"] else old
        total, main = sum(num(x["days"]) for x in c["crew"]), False
        for x in c["crew"]:
            grows = not main and num(x["days"]) == old
            main = main or grows
            out["crew"].append({**x, "days": new if grows else x["days"]})
        k = (total - old + new) / total if total else 1
        out.update(activities=copy.deepcopy(c["activities"]), other=copy.deepcopy(c["other"]), equip=[{**x, "months": round(num(x["months"]) * k, 2)} for x in c["equip"]])
    return out


# ------------------------------------------------------------------ what may be saved from the page
def _rows(v, spec, cap=80):
    out = []
    for x in (v if isinstance(v, list) else [])[:cap]:
        if isinstance(x, dict):
            out.append({k: (num(x.get(k)) if t == "n" else x.get(k) if isinstance(t, tuple) and x.get(k) in t else t[0] if isinstance(t, tuple) else text(x.get(k), t)) for k, t in spec.items()})
    return out


LINE = {"scope": 80, "desc": 90, "spec": 80, "unit": 12, "price": "n", "lab": "n"}
SPEC = {"classes": {"name": ("Journeyman", "Foreman"), "wage": "n", "fringe": "n", "wc": "n", "tax": "n"}, "crew": {"phase": 40, "days": "n", "Foreman": "n", "Journeyman": "n"},
        "activities": {"scope": 80, "hours": "n"}, "equip": {"scope": 80, "desc": 90, "n": "n", "months": "n", "price": "n"}, "other": {"desc": 90, "amount": "n"},
        "materials": {**LINE, "by": ("SF", "LF", "LS"), "per": "n"}, "lines": {**LINE, "qty": "n"}}


def _common(old, d):
    if isinstance(d.get("markups"), dict):
        old["markups"] = {k: num(d["markups"].get(k), hi=200) for k in ("cont", "overhead", "profit")}
    if "classes" in d:
        old["classes"] = _rows(d["classes"], SPEC["classes"], 2)
    for k in ("terms", "notes"):
        if isinstance(d.get(k), list):
            old[k] = [t for t in (text(x, 4000) for x in d[k][:80]) if t]


def edit_set(sid, d):
    s = find(sid)
    s["name"] = text(d.get("name", s["name"]), 80) or s["name"]
    if "materials" in d:
        s["materials"] = _rows(d["materials"], SPEC["materials"])
    if isinstance(d.get("crews"), list):
        s["crews"] = [{"name": text(c.get("name"), 60) or f"Crew {i + 1}", "work": text(c.get("work")), "sf": num(c.get("sf")), "sf_day": num(c.get("sf_day")), **{k: _rows(c.get(k), SPEC[k]) for k in ("crew", "activities", "equip", "other")}}
                      for i, c in enumerate(d["crews"][:20]) if isinstance(c, dict)]
    _common(s, d)
    return put(s)


def start(p, sid, mode="new", walls=None):
    s = find(sid)
    if mode == "quote":
        rows = copy.deepcopy(s["quote"])
    else:
        rows = []
        for i, w in enumerate((walls or [])[:30]):
            w = {"name": text(w.get("name"), 60) or f"Retaining Wall {i + 1}", "sf": num(w.get("sf")), "lf": num(w.get("lf"))}
            if not w["sf"] or not w["lf"]:
                raise ValueError(f"{w['name']} needs both its face area and its length.")
            rows.append(size_wall(s, w))
        if not rows:
            raise ValueError("Add at least one wall with its face area and length.")
    p["wall_quote"] = {"set": s["name"], "walls": rows, **{k: copy.deepcopy(s[k]) for k in ("classes", "markups", "terms", "notes")}, "use": False}
    return p["wall_quote"]


def edit(p, d):
    q = p.get("wall_quote")
    if not q:
        raise KeyError("This project has no wall quote yet.")
    if isinstance(d.get("walls"), list):
        q["walls"] = [{"name": text(w.get("name"), 60) or f"Retaining Wall {i + 1}", "work": text(w.get("work")), "sf": num(w.get("sf")), "lf": num(w.get("lf")), **{k: _rows(w.get(k), SPEC[k]) for k in ("lines", "crew", "activities", "equip", "other")}}
                      for i, w in enumerate(d["walls"][:30]) if isinstance(w, dict)]
    _common(q, d)
    if "use" in d:
        q["use"] = bool(d["use"])
    return q


# ------------------------------------------------------------------ the project's proposal and billing
def in_use(p):
    q = p.get("wall_quote")
    return q if q and q.get("use") and q.get("walls") else None


def basis(p):
    r = compute(in_use(p))
    total = r["price"]
    sf = sum(w["sf"] for w in r["walls"])
    return {"estimator": "Wall quote with your own rates", "total": total, "saved": "", "lines": [{"code": f"{i + 1:02d}", "desc": f"{w['name']} ({w['sf']:,.0f} SF)", "amount": w["price"]} for i, w in enumerate(r["walls"])],
            "metrics": [("Price", f"${total:,.0f}"), ("Wall face", f"{sf:,.0f} SF"), ("Price per SF", f"${total / sf:,.2f}" if sf else "\u2014"), ("Crew hours", f"{r['hours']:,.0f}")],
            "scope": "Segmental block retaining walls: " + "; ".join(f"{w['name']}, {w['sf']:,.0f} SF and {w['lf']:,.0f} LF" for w in r["walls"]) + "."}


def fill(s, p):
    import billing
    co, cl, i = store.get_company(), billing.billing(p)["client"], p["info"]
    s = re.sub(r"\{(company|customer)\}'(?!s)", r"{\1}'s", s)      # the name that was there may have ended in s
    for k, v in (("{company}", co.get("name") or "Contractor"), ("{customer}", cl.get("name") or "Client"), ("{address}", i.get("location") or "the project address")):
        s = s.replace(k, v)
    return s


def proposal_html(p):
    import billing as B
    q, b, co, info = in_use(p), B.billing(p), store.get_company(), p["info"]
    D, pr, e = B.estimate_basis(p), b["proposal"], B.e
    day = B._date(pr.get("date"), dt.date.today())
    rows = []
    for i, (w, x) in enumerate(zip(q["walls"], D["lines"])):
        rows.append([str(i + 1), f"<b>{e(w['name'])}</b><br/>{num(w['sf']):,.1f} SF, {num(w['lf']):,.0f} LF", e(w.get("work") or "Labor, material and equipment"), "1 LS", B.money(x["amount"])])
    body = [B._letterhead(co, "QUOTE", f"No. {pr.get('number')} \u00b7 {B._fmt_long(day)} \u00b7 Valid {int(B._num(pr.get('valid_days'), 30))} days"),
            f'<table class="kv"><tr><td width="50%" style="border:none"><b>Customer</b><br/>{B._client_block(b["client"])}</td><td width="50%" style="border:none"><b>Project</b><br/>{e(info.get("name"))}<br/>{e(info.get("location") or "")}</td></tr></table>']
    if (pr.get("scope") or "").strip():
        body.append(f"<p>{e(pr['scope'])}</p>")
    body += [B._table(["Item", "Scope of work", "Description", "Quantity", "Total cost"], rows, num_cols=(4,), widths=["7%", "25%", "41%", "10%", "17%"], total=["", "", "", "Total", B.money(D["total"])])]
    body += [f'<p class="small" style="margin-top:8pt">{e(fill(n, p))}</p>' for n in q["notes"]]
    if q["terms"]:
        body += ["<h2>Terms and conditions</h2>"] + [f'<p class="small">{e(fill(t, p))}</p>' for t in number(q["terms"])]
    body += ['<table class="sig"><tr>' + "".join(f'<td width="50%"><b>{e(n)}</b><br/><br/>Signature: ________________________<br/>Name: ___________________________<br/>Date: ____________________________</td>'
             for n in (co.get("name") or "Contractor", b["client"].get("name") or "Client")) + "</tr></table>"]
    return "".join(body), f"{co.get('name') or 'Quote'} \u00b7 {pr.get('number')} \u00b7 {info.get('name')}"


def number(terms):
    """1, 2, 3 for each term. A term that starts with its own letter (8.a.) keeps it and holds its number's place."""
    out, n = [], 0
    for t in terms:
        m = re.match(r"(\d+)\.[a-z]\.?\s", t)
        n = int(m.group(1)) if m else n + 1
        out.append(t if m else f"{n}. {t}")
    return out
