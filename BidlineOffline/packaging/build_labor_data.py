"""Builds app/data/labor.json and app/data/prevailing_wages.json.

labor.json holds the open-shop reference wage for each craft and, for every assembly, the crew that installs it and
the labor hours per unit. Hours come from the productivity table (the wall estimator's Productivity tab, already in
the knowledge library as construction_productivity) where one of its activities is the same work in the same kind of
unit. For the other assemblies the hours are worked back from the assembly's reference labor $/unit at the reference
crew rate, so an open-shop estimate prices exactly as it did before, and the hours can then be priced at any wage.

prevailing_wages.json is the starter set of union / prevailing rates: the 40 wage + fringe rows of the wall
estimator's Labor Rates tab (knowledge table construction_cost_rates, ids LR-*). More determinations are imported
in the program from the text of a SAM.gov wage determination.

Run from the BidlineOffline folder:  python packaging/build_labor_data.py
"""
import json, os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "trades"))
import asm_table, trade_catalog, trade_windows   # noqa: E402  the trade estimators' starter assemblies and their crafts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "app", "data")
HOURS_PER_YEAR = 2080
HOURS_PER_DAY = 8
OPEN_SHOP_BURDEN = 0.33

BLS = "U.S. Bureau of Labor Statistics, Occupational Outlook Handbook, median pay May 2025"
# craft: name, BLS occupation, median annual pay (May 2025), proxy note
CRAFTS = {
    "LAB": ("Laborers", "Construction Laborers and Helpers", 46680, ""),
    "CAR": ("Carpenters", "Carpenters", 60580, ""),
    "DRY": ("Drywall and ceiling installers", "Drywall Installers, Ceiling Tile Installers, and Tapers", 59780, ""),
    "CEM": ("Cement masons", "Masonry Workers", 58270, "BLS reports cement masons within Masonry Workers"),
    "BRK": ("Bricklayers", "Masonry Workers", 58270, ""),
    "IRW": ("Reinforcing ironworkers", "Ironworkers", 61910, ""),
    "IRS": ("Structural ironworkers", "Ironworkers", 61910, ""),
    "OPE": ("Operating engineers", "Construction Equipment Operators", 59600, ""),
    "OPC": ("Crane operators", "Construction Equipment Operators", 59600,
            "No construction crane figure in the handbook; the construction equipment operators median is used"),
    "PDR": ("Pile drivers", "Construction Equipment Operators", 59600,
            "BLS counts pile driver operators within Construction Equipment Operators"),
    "TMS": ("Truck drivers", "Heavy and Tractor-trailer Truck Drivers", 58640, ""),
    "ELE": ("Electricians", "Electricians", 63190, ""),
    "PLU": ("Plumbers and pipefitters", "Plumbers, Pipefitters, and Steamfitters", 63800,
            "Sprinkler fitters are counted here"),
    "SHM": ("Sheet metal workers", "Sheet Metal Workers", 61800, ""),
    "PNT": ("Painters", "Painters, Construction and Maintenance", 49400, ""),
    "GLZ": ("Glaziers", "Glaziers", 57080, ""),
    "FLR": ("Flooring and tile setters", "Flooring Installers and Tile and Stone Setters", 54390, ""),
    "ROF": ("Roofers", "Roofers", 55440, ""),
    "INS": ("Insulation workers", "Insulation Workers", 51330, ""),
}
CRAFTS.update({k: v[:4] for k, v in trade_catalog.NEW_CRAFTS.items()})
STAFF = {k for k, v in trade_catalog.NEW_CRAFTS.items() if v[4]}     # salaried staff: never priced from a wage determination
TRADE = {r["code"]: r for r in asm_table.rows() + trade_windows.rows()}   # starter crews and hours, written per assembly

# assembly: (crew as [(craft, share of the crew's hours)], productivity row or None, equipment share of the reference $)
# A productivity row with no equipment share gives both the crew and the hours; the reference $ beyond the crew's wages is
# then carried as equipment and other cost. A row with an equipment share (an assembly that is more than that one
# activity) gives only the crew mix, and the hours are worked back from the reference $.
CREWS = {
    "DEMO-INT": ([("LAB", 1)], None, 0),
    "PART-362-2S": ([("DRY", 1)], None, 0), "PART-600-2S": ([("DRY", 1)], None, 0), "PART-362-1S": ([("DRY", 1)], None, 0),
    "CLG-GWB": ([("DRY", 1)], None, 0), "CLG-ACT": ([("DRY", 1)], None, 0),
    "FLR-LVT": ([("FLR", 1)], None, 0), "FLR-PT": ([("FLR", 1)], None, 0), "FLR-CPT": ([("FLR", 1)], None, 0),
    "FLR-SEAL": ([("CEM", .5), ("LAB", .5)], None, 0), "BASE-RB": ([("FLR", 1)], None, 0),
    "PNT-WALL": ([("PNT", 1)], None, 0), "WT-CER": ([("FLR", 1)], None, 0), "FRP": ([("CAR", 1)], None, 0),
    "DOOR-HM": ([("CAR", 1)], None, 0), "DOOR-WD": ([("CAR", 1)], None, 0), "SF-ALUM": ([("GLZ", 1)], None, 0),
    "CW-PLAM": ([("CAR", 1)], None, 0), "CW-CTOP": ([("CAR", 1)], None, 0), "MISC-BLOCK": ([("CAR", 1)], None, 0),
    "MISC-SEAL": ([("PNT", 1)], None, 0), "SP-FE": ([("CAR", 1)], None, 0), "SP-TA": ([("CAR", 1)], None, 0),
    "LT-TROFFER": ([("ELE", 1)], None, 0), "LT-DOWN": ([("ELE", 1)], None, 0), "LT-TRACK": ([("ELE", 1)], None, 0),
    "LT-EXIT": ([("ELE", 1)], None, 0), "LT-EM": ([("ELE", 1)], None, 0), "EL-RECEP": ([("ELE", 1)], None, 0),
    "EL-PANEL": ([("ELE", 1)], None, 0), "EL-XFMR": ([("ELE", 1)], None, 0), "DATA-DROP": ([("ELE", 1)], None, 0),
    "HV-DIFF": ([("SHM", 1)], None, 0), "HV-DUCT": ([("SHM", 1)], None, 0),
    "HV-RTU": ([("SHM", .7), ("ELE", .3)], None, 0), "HV-EF": ([("SHM", .7), ("ELE", .3)], None, 0),
    "PL-WC": ([("PLU", 1)], None, 0), "PL-LAV": ([("PLU", 1)], None, 0), "PL-MOP": ([("PLU", 1)], None, 0),
    "PL-WH": ([("PLU", 1)], None, 0), "PL-DW": ([("PLU", 1)], None, 0), "PL-SAN": ([("PLU", 1)], None, 0),
    "FP-HEAD": ([("PLU", 1)], None, 0), "FA-DEV": ([("ELE", 1)], None, 0),
    "SITE-CLEAR": ([("OPE", .5), ("LAB", .5)], None, .5),
    "DEMO-PAVE": ([("LAB", .5), ("OPE", .5)], None, .4),
    "EXC-BULK": ([("OPE", .7), ("LAB", .3)], None, .6),
    "EXC-STRUC": (None, "WALLS-EX-01", None),
    "FILL-ONSITE": (None, "WALLS-BF-01", None),
    "FILL-SELECT": (None, "WALLS-BF-01", None),
    "EXPORT": ([("TMS", .7), ("OPE", .3)], None, .7),
    "UNDERCUT": ([("OPE", .5), ("LAB", .3), ("TMS", .2)], None, .5),
    "TRENCH-UTIL": ([("LAB", .5), ("OPE", .5)], None, .4),
    "DEWATER": ([("LAB", .5), ("OPE", .5)], None, .6),
    "ESC-SILT": ([("LAB", 1)], None, 0),
    "GEOTEX": (None, "WALLS-DR-04", None),
    "CONC-FTG": ([("CAR", .4), ("LAB", .3), ("CEM", .1), ("IRW", .2)], None, 0),
    "CONC-WALL": ([("CAR", .5), ("LAB", .25), ("CEM", .05), ("IRW", .2)], None, 0),
    "CONC-SOG": ([("CEM", .4), ("LAB", .4), ("CAR", .1), ("IRW", .1)], None, 0),
    "CONC-LEAN": (None, "WALLS-CP-03", None),
    "CONC-WALK": ([("CEM", .5), ("LAB", .3), ("CAR", .2)], None, 0),
    "CONC-CURB": ([("CAR", .4), ("CEM", .4), ("LAB", .2)], None, 0),
    "REBAR": (None, "WALLS-RB-02", None), "REBAR-EPOXY": (None, "WALLS-RB-02", None),
    "FORM-LINER": ([("CAR", 1)], None, 0),
    "WATERSTOP": (None, "WALLS-JT-01", None),
    "CMU-8": ([("BRK", .6), ("LAB", .4)], None, 0), "CMU-12": ([("BRK", .6), ("LAB", .4)], None, 0),
    "BRICK-VEN": ([("BRK", .6), ("LAB", .4)], None, 0),
    "STL-STRUCT": ([("IRS", .8), ("OPC", .2)], None, .25),
    "STL-MISC": ([("IRS", 1)], None, 0), "STL-GALV": ([], None, 0), "STL-DECK": ([("IRS", 1)], None, 0),
    "RAIL-PIPE": ([("IRS", 1)], None, 0),
    "PILE-H": ([("PDR", .6), ("OPE", .4)], None, .5),
    "SRW-WALL": (None, "WALLS-SR-02", .15), "SRW-CAP": (None, "WALLS-SR-04", None),
    "PAVE-HMA": ([("OPE", .5), ("LAB", .5)], None, .4),
    "FENCE-CL": ([("LAB", 1)], None, 0),
    "STORM-12": ([("LAB", .5), ("OPE", .5)], None, .3),
    "UNDERDRAIN-6": (None, "WALLS-DR-02", .2),
    "STRUCT-INLET": ([("LAB", .5), ("OPE", .5)], None, .3),
    "TOPSOIL-SEED": ([("LAB", .5), ("OPE", .5)], None, .3),
}
# units the productivity table counts in, per assembly unit
REVISED = json.load(open(os.path.join(DATA, "labor_revisions.json"), encoding="utf-8"))["items"]   # hours changed, with the old ones
for _c, _x in json.load(open(os.path.join(DATA, "price_revisions.json"), encoding="utf-8"))["items"].items():   # and with the starter prices changed later
    if "hours" in _x:
        REVISED.setdefault(_c, {"old": _x["old_hours"], "new": _x["hours"], "tasks": _x["tasks"]})
UNIT_PER = {("TON", "LB"): 2000, ("SY", "SF"): 9}
WALLS_CRAFT = {"OPX": "OPE"}


def wage(c):
    return round(CRAFTS[c][2] / HOURS_PER_YEAR, 4)   # the program prices with this stored wage, so hours use it too


def ref_rate(c):
    return wage(c) * (1 + OPEN_SHOP_BURDEN)


def main():
    asm = json.load(open(os.path.join(DATA, "assemblies.json"), encoding="utf-8"))
    seed = json.load(open(os.path.join(DATA, "knowledge", "seed.json"), encoding="utf-8"))["tables"]
    prod = {r["productivity_id"]: r for r in seed["construction_productivity"]}
    out = {}
    for a in asm:
        if a["code"] in TRADE:
            assert a["code"] not in REVISED or abs(TRADE[a["code"]]["hours"] - REVISED[a["code"]]["new"]) < 1e-9, a["code"]
            r = TRADE[a["code"]]
            out[a["code"]] = {"crew": [[c, s] for c, s in r["crew"]], "hours": r["hours"], "other": r["other"], "starter": True,
                              "basis": ("Starter crew and hours per unit (assumption)" if r["crew"] else "No site labor in this item")
                                       + (f"; equipment and other ${r['other']:,.2f} per {a['unit']}" if r["other"] else "")
                                       + ". Replace with your own productivity."}
            continue
        crew, pid, equip = CREWS[a["code"]]
        if a["code"] in REVISED:    # hours set for the task; the reference $ follows them
            x = REVISED[a["code"]]
            hours, other = x["new"], x.get("other", 0.0)
            a["labor"] = round(hours * sum(s * ref_rate(c) for c, s in crew) + other, 4)
            out[a["code"]] = {"crew": [[c, s] for c, s in crew], "hours": hours, "other": other,
                              "basis": f"Hours per unit built up by task (assumption){': ' + x['tasks'] if x.get('tasks') else ''}. Before Dec 23 2026: {x['old']:.4g}"
                                       + (f"; equipment ${other:,.2f} (assumption)" if other else "")}
            continue
        ref = float(a["labor"])
        if pid:
            r = prod[pid]
            parts = [(WALLS_CRAFT.get(c, c), int(n)) for n, c in re.findall(r"(\d+)\s+([A-Z]{3})\b", r["crew"].split(":", 1)[1])]
            size = sum(n for _, n in parts)
        if pid and equip is not None:
            crew = [(c, n / size) for c, n in parts]
            hours = ref * (1 - equip) / sum(s * ref_rate(c) for c, s in crew)
            out[a["code"]] = {"crew": [[c, round(s, 6)] for c, s in crew], "hours": hours, "other": ref * equip,
                              "basis": f"Crew mix from productivity table {pid} ({r['crew'].split(':', 1)[1].strip()}); hours worked back "
                                       f"from the reference labor $/unit because the item is more than that one activity; "
                                       f"{equip:.0%} of the reference $ is taken as equipment (assumption)"}
        elif pid:
            u_out = r["unit"].split()[0]
            per = UNIT_PER.get((u_out, a["unit"]), 1)
            assert per != 1 or u_out == a["unit"], (a["code"], u_out, a["unit"])
            hours = 8 * size / (float(r["output"]) * per)
            crew = [(c, n / size) for c, n in parts]
            wages = hours * sum(s * ref_rate(c) for c, s in crew)
            other = ref - wages
            assert other >= 0, (a["code"], ref, wages)
            out[a["code"]] = {"crew": [[c, round(s, 6)] for c, s in crew], "hours": hours, "other": other,
                              "basis": f"Productivity table {pid}: {r['activity']}, {r['output']:g} {r['unit']}, crew "
                                       f"{r['crew'].split(':', 1)[1].strip()}; the reference $ beyond the crew's wages is carried "
                                       f"as equipment and other cost"}
        elif not crew:
            out[a["code"]] = {"crew": [], "hours": 0.0, "other": ref, "basis": "No site labor in this item"}
        else:
            rate = sum(s * ref_rate(c) for c, s in crew)
            hours = ref * (1 - equip) / rate
            out[a["code"]] = {"crew": [[c, s] for c, s in crew], "hours": hours, "other": ref * equip,
                              "basis": "Hours worked back from the reference labor $/unit at the open-shop crew rate"
                                       + (f"; {equip:.0%} of the reference $ is taken as equipment (assumption)" if equip else "")}
    # what the trade windows show for each item: a whole crew, what it puts in place in a day, and hours and equipment per unit
    for a in asm:
        x = out[a["code"]]
        a["crew"], size = trade_windows.crew_of(x["crew"], x["hours"])
        a["daily_output"] = round(HOURS_PER_DAY * size / x["hours"], 4) if size else None
        a["lab_hours"], a["equipment"] = round(x["hours"], 5), round(x["other"], 4)
    with open(os.path.join(DATA, "assemblies.json"), "w", encoding="utf-8") as f:
        json.dump(asm, f, indent=1)
    labor = {
        "_note": "Crews and labor hours per unit for each assembly, and the open-shop reference wage for each craft. "
                 "Built by packaging/build_labor_data.py. Wages and burdens can be changed in the program (Labor rates).",
        "hours_per_year": HOURS_PER_YEAR,
        "open_shop_burden": OPEN_SHOP_BURDEN,
        "open_shop_burden_note": "Payroll taxes, insurance and benefits on an open-shop base wage, as a share of the wage. "
                                 "An assumption: set your own from your payroll (see the labor burden record KNW-FIN-000040).",
        "statutory_burden": 0.18,
        "statutory_burden_note": "Payroll taxes, workers' compensation and liability insurance on a prevailing-wage base rate. "
                                 "The fringe on the determination covers benefits. An assumption: set your own.",
        "reference": {"source": BLS, "url": "https://www.bls.gov/ooh/construction-and-extraction/home.htm",
                      "license": "U.S. government work: public domain in the United States",
                      "basis": "Median annual pay / 2080 hours = base wage; national, open shop; not a prevailing rate"},
        "crafts": {k: {"name": n, "bls": b, "annual": a, "wage": wage(k), "note": note, **({"staff": True} if k in STAFF else {})}
                   for k, (n, b, a, note) in CRAFTS.items()},
        "assemblies": out,
    }
    with open(os.path.join(DATA, "labor.json"), "w", encoding="utf-8") as f:
        json.dump(labor, f, indent=1)

    # starter prevailing rates from the wall estimator's Labor Rates tab
    RATE_NOTES = {
        "NYC": " All eight rates are cited to the NYC Comptroller's schedule for July 2026 to June 2027.",
        "NNJ": " Seven of the eight rates are from the unions' 2026 wage sheets; the cement mason rate is the January 2026 federal one.",
        "BOS": " From the state schedule issued in July 2026, at the steps in force in December 2026. The federal ironworker rate is higher.",
        "CHI": " From the Illinois Department of Labor's Cook County list of November 18, 2026. Federal rates for laborers and ironworkers are lower.",
        "SEA": " From the December 2026 federal rates for King County and the 2026 union and contractors' association wage sheets."}
    region = {"NYC": ("NY", ["New York", "Kings", "Queens", "Bronx", "Richmond"]), "NNJ": ("NJ", []),
              "BOS": ("MA", []), "CHI": ("IL", ["Cook"]), "SEA": ("WA", ["King"])}
    craft = {"LAB": ["LAB"], "OPX": ["OPE"], "OPC": ["OPC"], "CAR": ["CAR"], "CEM": ["CEM"], "IRW": ["IRW"], "PDR": ["PDR"], "TMS": ["TMS"]}
    wds = {}
    for r in seed["construction_cost_rates"]:
        m = re.match(r"LR-([A-Z]{3})-([A-Z]{3})$", r.get("rate_id", ""))
        if not m:
            continue
        reg, cc = m.groups()
        w = re.search(r"wage \$([\d.]+) \+ fringe \$([\d.]+)", r["description"])
        conf = re.search(r"\((\w+) confidence", r["description"])
        name = r["description"].split(": wage")[0]
        crafts = list(craft[cc])
        if reg == "CHI" and cc == "IRW":
            crafts.append("IRS")   # the Chicago row covers structural and reinforcing ironworkers
        wid = f"BL-WALLS-{reg}"
        st, counties = region[reg]
        d = wds.setdefault(wid, {"id": wid, "title": f"{r['region']}: union rates from the wall estimator", "state": st,
                                 "counties": counties, "types": ["Heavy", "Highway"], "effective": r["effective"],
                                 "source": f"{r['source']} (knowledge records LR-{reg}-*)", "origin": "starter",
                                 "note": "Union journeyworker wage + fringe for the wall estimator's trades, with the workbook's "
                                         "confidence on each row. Unverified: check against the current determination or CBA."
                                         + ("" if counties else " Counties are not set: add them, or pick this set on the project.")
                                         + RATE_NOTES.get(reg, ""),
                                 "classes": []})
        d["classes"].append({"name": name, "base": float(w.group(1)), "fringe": float(w.group(2)),
                             "crafts": crafts, "confidence": conf.group(1) if conf else "", "ref": r["rate_id"]})
    # North New Jersey building trades (Dec 25 2026): the wall sets above list no electrician, plumber or sheet metal worker, so a
    # union job priced them at the open-shop wage x 1.3. Rates as read from copies of the federal determinations published Jan 30 2026.
    wds["BL-BLDG-NNJ"] = {
        "id": "BL-BLDG-NNJ", "title": "North New Jersey: building trades", "state": "NJ",
        "counties": ["Bergen", "Essex", "Hudson", "Passaic", "Morris", "Union"], "types": ["Building"], "effective": "2026-01-30",
        "source": "Federal wage determinations NJ20260002 and NJ20260035, published January 30 2026, read from a copy", "origin": "starter",
        "note": "Journeyworker wage + fringe for the building trades. Unverified. The glazier rate is from a New Jersey state sheet for Union County, effective May 2024, and may be a step behind. The electrician rate is the Bergen, Essex and Hudson "
                "group's; the plumber and sheet metal rates are from the Mercer County sheet. Check against your own union sheets, and "
                "edit the counties to suit. Other trades are priced as before. To price a project without these rates, switch "
                "prevailing-wage rates off on the project.",
        "classes": [
            {"name": "Electrician", "base": 62.90, "fringe": 62.50, "crafts": ["ELE"], "confidence": "Medium", "ref": "NJ20260002"},
            {"name": "Plumber and pipefitter", "base": 59.57, "fringe": 46.45, "crafts": ["PLU"], "confidence": "Low", "ref": "NJ20260035"},
            {"name": "Sheet metal worker", "base": 59.08, "fringe": 47.06, "crafts": ["SHM"], "confidence": "Low", "ref": "NJ20260035"}]}
    # the other building trades (Dec 25 2026, second round): the seven rates of the North Jersey wall set, which a building job did
    # not use, and eight more as read from copies of the federal determinations of January and May 2026. A glazier rate was added in the third round.
    wds["BL-BLDG-NNJ"]["classes"] += [dict(c) for c in wds["BL-WALLS-NNJ"]["classes"] if c["crafts"][0] in ("LAB", "OPE", "OPC", "CAR", "CEM", "IRW", "TMS")]
    wds["BL-BLDG-NNJ"]["classes"] += [
        {"name": "Carpenter: drywall hanging and acoustical ceilings", "base": 58.52, "fringe": 35.25, "crafts": ["DRY"], "confidence": "Medium", "ref": "LR-NNJ-CAR"},
        {"name": "Bricklayer", "base": 49.60, "fringe": 37.96, "crafts": ["BRK"], "confidence": "Low", "ref": "NJ20260002"},
        {"name": "Painter", "base": 45.55, "fringe": 29.86, "crafts": ["PNT"], "confidence": "Low", "ref": "NJ20260002"},
        {"name": "Ironworker, structural", "base": 52.24, "fringe": 50.32, "crafts": ["IRS"], "confidence": "Low", "ref": "NJ20260036"},
        {"name": "Soft floor layer", "base": 57.42, "fringe": 34.02, "crafts": ["FLR"], "confidence": "Low", "ref": "NJ20260031"},
        {"name": "Roofer", "base": 44.52, "fringe": 32.25, "crafts": ["ROF"], "confidence": "Low", "ref": "NJ20260036"},
        {"name": "Insulator, mechanical systems", "base": 51.74, "fringe": 46.20, "crafts": ["INS"], "confidence": "Low", "ref": "NJ20260036"},
        {"name": "Elevator mechanic", "base": 71.85, "fringe": 38.43, "crafts": ["ELV"], "confidence": "Low", "ref": "NJ20260035"},
        # glaziers (Dec 25 2026, third round): New Jersey state rate sheet for Union County, January 2025 copy, rate effective May 2024
        {"name": "Glazier", "base": 51.43, "fringe": 31.74, "crafts": ["GLZ"], "confidence": "Low", "ref": "NJ-STATE-UNION-2025"}]
    with open(os.path.join(DATA, "prevailing_wages.json"), "w", encoding="utf-8") as f:
        json.dump({"_note": "Starter union / prevailing rates. Import current determinations in the program (Labor rates).",
                   "determinations": list(wds.values())}, f, indent=1)
    print(len(out), "assembly crews,", sum(1 for v in out.values() if v["basis"].startswith("Productivity table")), "with hours from the productivity table,",
          sum(1 for v in out.values() if v["basis"].startswith("Crew mix")), "more with its crew mix;", len(wds), "starter rate sets")


if __name__ == "__main__":
    main()
