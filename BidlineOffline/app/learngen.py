"""Practice sets for the AI learning page: data and documents at three levels, each with its answer key.

Two tracks teach the machine-learning models (price history, supplier lead times); three give the document readers
something to read (supplier quotes, subcontractor proposals, specification sections). Everything is synthetic: built
around Bidline's own catalog with regional factors, escalation, quantity breaks, lead-time trends and noise, and
written the way suppliers and subcontractors write. Company names are invented. Practice data, not market prices.

  generate(track, level, seed) -> {"files": [(name, bytes)], "key": {...}}   key holds the truth the run is scored on
"""
import csv, datetime as dt, html, io, json, math, random, re
import store

LEVELS = ("easy", "medium", "hard")
TRACKS = {
    "prices": {"label": "Price history", "kind": "ml", "reads": "The unit-price model and the description matcher",
               "levels": {"easy": "Clean records with the catalog key on each row, one state",
                          "medium": "Supplier quotes in their own wording across twelve states",
                          "hard": "An invoice export: other units, decimal slips, typos, duplicates, items not in the catalog"}},
    "leads": {"label": "Lead times", "kind": "ml", "reads": "The lead-time models (p50 and p90) and the matcher",
              "levels": {"easy": "Clean weeks with the catalog key on each row",
                         "medium": "Supplier wording; electrical gear stretching, winter site materials",
                         "hard": "A quote log: ranges, STOCK, TBD, days, typos"}},
    "quotes": {"label": "Supplier quotes", "kind": "ai", "reads": "The quote reader: vendor, date, state and every priced line",
               "levels": {"easy": "One clean table per quote, catalog wording",
                          "medium": "Supplier wording and headings, freight lines, written dates",
                          "hard": "Other units, lump sums, tax and freight, wrapped lines, items not in the catalog"}},
    "proposals": {"label": "Sub proposals", "kind": "ai", "reads": "The proposal reader: bidder, base bid, alternates, exclusions",
                  "levels": {"easy": "Labelled proposal forms",
                             "medium": "Letters: the price in words and figures, alternates in sentences",
                             "hard": "Split prices, bond deducts, unit prices that are not the bid, exclusions buried in clarifications"}},
    "specs": {"label": "Specifications", "kind": "ai", "reads": "The specification reader: standards, strengths, compaction, tests, submittals",
              "levels": {"easy": "Clean CSI sections with labelled values",
                         "medium": "Values in running text, mixed wording",
                         "hard": "Metric and US values, ranges, values in notes, cross-references and page furniture"}},
}
NOTE = "Synthetic practice data from Bidline's AI learning page. Company names are invented; prices are not market prices."


def _cat():
    return {m["key"]: m for m in store.load_data("materials.json")}


def _reg():
    return store.load_data("regions.json")["states"]


# ------------------------------------------------------------------ supplier wording (shared with the quote documents)
VENDOR = {
    "stud_362": ['3-5/8" 20GA MTL STUD', "362S125-33 STUD 10'", "STUD 3 5/8 20 GA EQ"],
    "stud_600": ['6" 20GA MTL STUD', "600S125-33 STUD 10'", "STUD 6IN 20GA EQ"],
    "track_362": ['3-5/8" 20GA TRACK', "362T125-33 TRACK 10'"],
    "track_600": ['6" 20GA TRACK', "600T125-33 TRACK"],
    "hat_channel": ['7/8" HAT CHANNEL 25GA', "FURRING CHANNEL 7/8"],
    "gwb_58x": ['5/8" TYPE X GYP BD 4X12', "SHEETROCK FIRECODE X 5/8", "5/8 FC GWB 4x10"],
    "gwb_58mr": ['5/8" MR GYP BD', "MOLD TOUGH 5/8 TYPE X", "GREENBOARD 5/8"],
    "gwb_screw": ['1-1/4" FINE THREAD DRYWALL SCREW', "DW SCREW 1 1/4 FT"],
    "joint_comp": ["ALL PURPOSE JOINT COMPOUND", "JT COMPOUND LIGHTWEIGHT 4.5 GAL"],
    "joint_tape": ["PAPER DRYWALL TAPE 500'", "JOINT TAPE PAPER"],
    "corner_bead": ["METAL CORNER BEAD 8'", "CORNERBEAD GALV"],
    "batt_ins": ['3-1/2" SOUND ATTEN BATT', "SAFB 3.5 IN MINERAL WOOL", "ACOUSTIC BATT INSUL 3 1/2"],
    "act_tile": ["2X2 ACOUSTICAL CEILING TILE", "ACT 24X24 FINE FISSURED", "CEILING TILE 2x2 SQ EDGE"],
    "act_grid": ["CEILING GRID MAINS/TEES 15/16", "T-BAR GRID SYSTEM"],
    "lvt": ["LVT PLANK 20 MIL", "LUX VINYL PLANK 7X48", "RESILIENT VINYL PLANK"],
    "porcelain": ["PORCELAIN TILE 12X24 MATTE", "PORC FLOOR TILE 12x24"],
    "wall_tile": ["CERAMIC WALL TILE 3X6", "GLAZED WALL TILE"],
    "thinset": ["MODIFIED THINSET 50LB", "THIN-SET MORTAR POLYMER MOD"],
    "carpet_tile": ["CARPET TILE 24X24 BROADLOOM", "MODULAR CARPET 24x24"],
    "rubber_base": ['4" RUBBER COVE BASE', "VINYL/RUBBER BASE 4 IN"],
    "paint": ["INTERIOR LATEX EGGSHELL 5 GAL", "PAINT INT EGGSHELL"],
    "primer": ["INTERIOR PRIMER PVA", "DRYWALL PRIMER 5 GAL"],
    "hm_frame": ["HM FRAME 3070 16GA KD", "HOLLOW METAL FRAME 3'-0x7'-0"],
    "hm_door": ["HM DOOR 3070 18GA", "HOLLOW METAL DOOR 3x7 FLUSH"],
    "wd_door": ["SCWD DOOR 3070 BIRCH", "SOLID CORE WOOD DOOR 3x7"],
    "hardware": ["DOOR HARDWARE SET - LOCKSET/HINGES/CLOSER", "HDW SET OFFICE FUNCTION"],
    "storefront": ["ALUM STOREFRONT 4-1/2 X 1-3/4 GLAZED", "STOREFRONT SYSTEM W/ 1in IGU"],
    "troffer": ["2X4 LED TROFFER 4000K", "LED FLAT PANEL 2x4", "LAY-IN LED FIXTURE 2X4"],
    "downlight": ['6" LED DOWNLIGHT', "RECESSED CAN LED 6 IN"],
    "exit_sign": ["LED EXIT SIGN W/ BATTERY", "EXIT SIGN LED RED"],
    "em_light": ["EMERGENCY LIGHT TWIN HEAD", "EM BUG EYE UNIT"],
    "receptacle": ["DUPLEX RECEPT 20A W/ PLATE", "20A DUPLEX DEVICE + COVER"],
    "mc_cable": ["MC CABLE 12/2 AL ARMOR 250'", "12-2 MC CABLE"],
    "panel_225": ["225A 42 CKT PANELBOARD MLO", "PANELBOARD 225 AMP 3PH 42 SP"],
    "transformer": ["45KVA DRY TYPE XFMR 480-208/120", "TRANSFORMER 45 KVA"],
    "data_cable": ["CAT6 CABLE PLENUM 1000'", "CAT 6 UTP PLENUM"],
    "diffuser": ["24X24 SUPPLY DIFFUSER", "CEILING DIFFUSER 4-WAY"],
    "flex_duct": ['8" INSULATED FLEX DUCT R6', "FLEX DUCT 8IN 25'"],
    "duct_galv": ["GALV SHEET METAL DUCTWORK", "SHEET METAL DUCT FAB"],
    "rtu_5t": ["5 TON PACKAGED RTU GAS/ELEC", "ROOFTOP UNIT 5T"],
    "exh_fan": ["INLINE EXHAUST FAN 200 CFM", "EXH FAN INLINE"],
    "wc": ["ADA WATER CLOSET FLUSHOMETER", "TOILET FLOOR MOUNT FLUSH VALVE ADA"],
    "lav": ["WALL HUNG LAVATORY", "LAV SINK WALL MOUNT"],
    "copper": ['3/4" TYPE L COPPER W/ FITTINGS', "CU TUBE L 3/4"],
    "pvc_dwv": ['3" PVC DWV PIPE SCH40', "PVC DWV 3 IN"],
    "spr_head": ["PENDENT SPRINKLER HEAD QR", "SPRINKLER HD PENDENT"],
    "conc_4000": ["4000 PSI READY MIX", "READYMIX 4K CONCRETE", "CONC 4000# MIX"],
    "conc_3000": ["3000 PSI READY MIX", "READYMIX 3K"],
    "rebar": ["#5 REBAR GR60 FAB", "REINF STEEL GR 60 CUT/BENT", "REBAR FABRICATED"],
    "wwf": ["6X6 W2.9 WWF SHEETS", "WELDED WIRE MESH 6x6"],
    "cmu_8": ['8" CMU STANDARD', "8IN CONC BLOCK", "CMU 8X8X16"],
    "cmu_12": ['12" CMU STANDARD', "CMU 12X8X16"],
    "mortar_s": ["TYPE S MORTAR 80LB", "MORTAR MIX S 80#"],
    "brick": ["MODULAR FACE BRICK", "FACE BRICK STD MODULAR"],
    "steel_w": ["STRUCT STEEL W-SHAPES FAB & PRIMED", "WIDE FLANGE STEEL FABRICATED"],
    "steel_deck": ['1.5" B DECK 20GA', "ROOF DECK 1-1/2 TYPE B 20 GA"],
    "stone_57": ["#57 STONE DELIVERED", "CRUSHED STONE NO 57"],
    "dga": ["DGA BASE DELIVERED", "DENSE GRADED AGG"],
    "fill_select": ["SELECT FILL DELIVERED", "GRANULAR SELECT BACKFILL"],
    "geotextile": ["8OZ NONWOVEN GEOTEXTILE", "FILTER FABRIC NW 8 OZ"],
    "geogrid": ["UNIAXIAL GEOGRID UX1500", "GEOGRID UNIAXIAL"],
    "hma": ["HMA SURFACE COURSE", "HOT MIX ASPHALT 9.5MM"],
    "srw_unit": ["SRW BLOCK 1 SF FACE", "SEGMENTAL WALL BLOCK"],
    "pipe_hdpe12": ['12" HDPE N-12 STORM', "HDPE PIPE 12 IN DUAL WALL"],
    "pipe_perf6": ['6" PERF UNDERDRAIN', "PERFORATED PIPE 6IN W/ SOCK"],
    "inlet_precast": ["PRECAST INLET TYPE C W/ GRATE", "CATCH BASIN PRECAST"],
    "topsoil": ["SCREENED TOPSOIL DELIVERED", "TOP SOIL SCREENED"],
}
NOT_IN_CATALOG = ["TPO ROOF MEMBRANE 60 MIL", "ELEVATOR CAB INTERIOR ALLOWANCE", "SKYLIGHT 4X4 CURB MOUNT",
                  "TEMP FENCE RENTAL 6FT / MO", "PORTABLE TOILET RENTAL / MO", "WINDOW FILM DECORATIVE",
                  "OPERABLE PARTITION ALLOWANCE", "IRRIGATION ZONE VALVE"]
# units suppliers quote in that the catalog does not: quoted unit, catalog units per quoted unit
UNIT_TRAPS = {"gwb_58x": ("MSF", 1000), "rebar": ("TON", 2000), "stud_362": ("PC", 10)}
EPOCH = dt.date(2025, 1, 1)
STATES12 = ["NJ", "NY", "PA", "CT", "MA", "MD", "VA", "IL", "TX", "FL", "CA", "GA"]
STATES20 = STATES12 + ["DE", "DC", "OH", "MI", "NC", "WA", "CO", "AZ"]


def _months(d):
    return (d.year - EPOCH.year) * 12 + d.month - EPOCH.month


def typical_qty(m):
    base = {"SF": 4000, "LF": 1200, "EA": 40, "CY": 80, "TON": 120, "LB": 6000, "GAL": 30, "SY": 900, "BAG": 120}.get(m["unit"], 50)
    return 2 if m["unit_cost"] > 1000 else base


def true_price(m, state, qty, d):
    """The practice world's price, before noise: reference x region x escalation (4.5 %/yr, 9 % for electrical gear and
    steel) x quantity break."""
    fac = _reg().get(state, [1.0, 1.0])[0]
    rate = 0.09 if m["group"] in ("distribution", "structural steel") else 0.045
    return m["unit_cost"] * fac * (1 + rate) ** (_months(d) / 12) * (max(qty, 1) / typical_qty(m)) ** -0.035


def true_lead(m, d, qty):
    """The practice world's median lead in weeks: the catalog's p50, electrical gear and HVAC stretching about 2.5 % a
    month, site materials 25 % longer in winter, bigger orders a little longer."""
    p50 = m.get("lead_p50") or 1
    trend = 1 + (0.025 * _months(d) if m["group"] in ("distribution", "hvac equipment") else 0)
    winter = 1.25 if d.month in (12, 1, 2) and m["group"] in ("aggregates", "concrete", "site utilities") else 1.0
    return p50 * trend * winter * (1 + 0.08 * math.log10(max(qty, 1)))


LEAD_SIGMA = {"easy": 0.10, "medium": 0.25, "hard": 0.30}


class _G:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.cat = _cat()

    def date(self, lo=dt.date(2025, 1, 6), hi=dt.date(2026, 11, 27)):
        return lo + dt.timedelta(days=self.r.randrange((hi - lo).days))

    def qty(self, m):
        return max(1, round(typical_qty(m) * math.exp(self.r.gauss(0, 0.9))))

    def typo(self, s):
        if len(s) < 6:
            return s
        i = self.r.randrange(1, len(s) - 2)
        return s[:i] + s[i + 1] + s[i] + s[i + 2:]


def _money(v):
    return round(v, 3 if v < 1 else 2)


# ------------------------------------------------------------------ files
def _csv(rows):
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return f.getvalue().encode("utf-8")


def _xlsx(rows, title, note=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    r0 = 1
    if title:
        ws.cell(1, 1, title).font = Font(name="Arial", bold=True, size=12)
        ws.cell(2, 1, note or NOTE).font = Font(name="Arial", italic=True, size=9, color="555555")
        r0 = 4
    heads = list(rows[0])
    for j, h in enumerate(heads, 1):
        c = ws.cell(r0, j, h)
        c.font = Font(name="Arial", bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1E3A5F")
        ws.column_dimensions[c.column_letter].width = max(12, min(44, len(h) + 6))
    for i, row in enumerate(rows, r0 + 1):
        for j, h in enumerate(heads, 1):
            ws.cell(i, j, row[h]).font = Font(name="Arial")
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _pdf(body, footer):
    import billing
    return billing._render(body, footer)


def _e(s):
    return html.escape(str(s if s is not None else ""))


def _usd(v, dec=2):
    return f"${v:,.{dec}f}"


# ------------------------------------------------------------------ price history
def gen_prices(level, seed):
    g = _G(seed)
    cat, r = g.cat, g.r
    keys_all = [k for k in VENDOR if k in cat]
    rows, truth = [], []
    if level == "easy":
        keys = r.sample(keys_all, 12)
        for k in keys:
            m = cat[k]
            for i in range(10):
                d = dt.date(2025, 1, 15) + dt.timedelta(days=round(i * 680 / 9))
                q = g.qty(m)
                c = true_price(m, "NJ", q, d) * math.exp(r.gauss(0, 0.03))
                rows.append({"Description": m["desc"], "Material Key": k, "Unit": m["unit"], "Unit Cost": _money(c), "Qty": q, "State": "NJ", "Date": d.isoformat()})
                truth.append({"line": len(rows), "key": k, "cost": _money(c), "state": "NJ", "date": d.isoformat(), "qty": q})
        files = [("Price history - easy.csv", _csv(rows))]
    elif level == "medium":
        for _ in range(400):
            k = r.choice(keys_all); m = cat[k]; st = r.choice(STATES12); d = g.date(); q = g.qty(m)
            c = true_price(m, st, q, d) * math.exp(r.gauss(0, 0.06))
            rows.append({"Vendor Item": r.choice(VENDOR[k]), "UOM": m["unit"], "Unit Price": _usd(c, 3 if c < 1 else 2), "Quantity": q,
                         "Ship To State": st, "Quote Date": d.isoformat(), "Vendor": r.choice(["Supplier A", "Supplier B", "Supplier C", "Supplier D"])})
            truth.append({"line": len(rows), "key": k, "cost": _money(c), "state": st, "date": d.isoformat(), "qty": q})
        files = [("Price history - medium (supplier quotes).xlsx", _xlsx(rows, "Supplier quotes, price history"))]
    else:
        n = 0
        for _ in range(460):
            k = r.choice(keys_all); m = cat[k]; st = r.choice(STATES20); d = g.date(); q = g.qty(m)
            c = true_price(m, st, q, d) * math.exp(r.gauss(0, 0.09))
            desc, unit, out, date_s, state_s, trap = r.choice(VENDOR[k]), m["unit"], c, d.isoformat(), st, ""
            x = r.random()
            if k in UNIT_TRAPS and r.random() < 0.35:
                u, mult = UNIT_TRAPS[k]; out, unit, trap = c * mult, u, "unit"
            elif x < 0.10:
                desc, trap = g.typo(desc), "typo"
            elif x < 0.20:
                date_s, trap = d.strftime("%m/%d/%Y"), "us date"
            elif x < 0.24:
                out, trap = c * r.choice([10, 0.1]), "decimal"
            elif x < 0.27:
                out, trap = None, "no price"
            elif x < 0.30:
                state_s, trap = "", "no state"
            n += 1
            rows.append({"Line": n, "Item Description": desc, "UOM": unit, "Net Unit $": "" if out is None else _money(out), "Qty Ordered": q,
                         "Job State": state_s, "Invoice Date": date_s, "PO #": f"PO-{r.randrange(10000, 99999)}"})
            truth.append({"line": n, "key": k, "cost": _money(c), "state": st, "date": d.isoformat(), "qty": q, "trap": trap,
                          "quoted_unit": unit if trap == "unit" else "", "factor": UNIT_TRAPS[k][1] if trap == "unit" else 1})
        for desc in NOT_IN_CATALOG:
            for _ in range(2):
                n += 1; d = g.date()
                rows.append({"Line": n, "Item Description": desc, "UOM": "EA", "Net Unit $": _money(r.uniform(40, 4000)), "Qty Ordered": r.randrange(1, 20),
                             "Job State": r.choice(STATES20), "Invoice Date": d.isoformat(), "PO #": f"PO-{r.randrange(10000, 99999)}"})
                truth.append({"line": n, "key": None, "trap": "not in catalog"})
        for _ in range(20):
            i = r.randrange(0, 460)
            src = dict(rows[i]); n += 1; src["Line"] = n
            rows.append(src)
            truth.append(dict(truth[i], line=n, trap="duplicate", dup_of=i + 1))
        files = [("Price history - hard (invoice export).xlsx", _xlsx(rows, "Invoice export, price lines", "Exported from an accounting system: check it before you import it. " + NOTE))]
    return {"files": files, "key": {"kind": "price", "rows": truth, "default_state": "NJ" if level == "easy" else "US"}, "rows": rows}


# ------------------------------------------------------------------ lead times
def gen_leads(level, seed):
    g = _G(seed)
    cat, r = g.cat, g.r
    keys_all = [k for k in VENDOR if k in cat]
    sig = LEAD_SIGMA[level]
    rows, truth = [], []
    if level == "easy":
        for k in r.sample(keys_all, 12):
            m = cat[k]
            for i in range(5):
                d = dt.date(2025, 2, 10) + dt.timedelta(days=round(i * 640 / 4)); q = g.qty(m)
                w = true_lead(m, d, q) * math.exp(r.gauss(0, sig))
                rows.append({"Description": m["desc"], "Material Key": k, "Lead Weeks": round(w, 1), "Qty": q, "Date": d.isoformat()})
                truth.append({"line": len(rows), "key": k, "weeks": round(w, 1), "date": d.isoformat(), "qty": q})
        files = [("Lead times - easy.csv", _csv(rows))]
    elif level == "medium":
        for _ in range(200):
            k = r.choice(keys_all); m = cat[k]; d = g.date(); q = g.qty(m)
            w = true_lead(m, d, q) * math.exp(r.gauss(0, sig))
            rows.append({"Vendor Item": r.choice(VENDOR[k]), "Lead Time (weeks)": round(w, 1), "Quantity": q, "Quote Date": d.isoformat()})
            truth.append({"line": len(rows), "key": k, "weeks": round(w, 1), "date": d.isoformat(), "qty": q})
        files = [("Lead times - medium (supplier quotes).xlsx", _xlsx(rows, "Supplier lead times"))]
    else:
        for i in range(250):
            k = r.choice(keys_all); m = cat[k]; d = g.date(); q = g.qty(m)
            w = true_lead(m, d, q) * math.exp(r.gauss(0, sig))
            out, trap, wk = f"{w:.1f}", "", round(w, 1)
            x = r.random()
            if x < 0.10:
                lo = max(0, math.floor(w - 1)); out = f"{lo}-{lo + 2} wks"; wk = lo + 1; trap = "range"
            elif x < 0.15:
                out, wk, trap = "STOCK", 0.0, "stock"
            elif x < 0.19:
                out, wk, trap = "TBD", None, "tbd"
            elif x < 0.24:
                days = round(w * 7); out = f"{days} days"; wk = round(days / 7, 1); trap = "days"
            desc = r.choice(VENDOR[k])
            if r.random() < 0.08:
                desc, trap = g.typo(desc), trap or "typo"
            rows.append({"Line": i + 1, "Item Description": desc, "Lead": out, "Qty": q, "Quote Date": d.isoformat(),
                         "Vendor": r.choice(["Supplier A", "Supplier B", "Supplier C", "Distributor E"])})
            truth.append({"line": i + 1, "key": k, "weeks": wk, "date": d.isoformat(), "qty": q, "trap": trap})
        files = [("Lead times - hard (quote log).xlsx", _xlsx(rows, "Quote log, lead times", "Copied from a purchasing log: ranges, stock and days as the suppliers wrote them. " + NOTE))]
    return {"files": files, "key": {"kind": "lead", "rows": truth, "sigma": sig}, "rows": rows}


# ------------------------------------------------------------------ supplier quotes (documents)
SUPPLIERS = [("Atlantic Wallboard Supply", "Paterson, NJ"), ("Keystone Building Products", "Allentown, PA"), ("Ridgeline Electrical Supply", "Albany, NY"),
             ("Harborview Concrete & Block", "Bridgeport, CT"), ("Bluewater Plumbing Supply", "Baltimore, MD"), ("Summit Site Materials", "Edison, NJ"),
             ("Granite State Lumber & Drywall", "Manchester, NH"), ("Old Dominion Distributors", "Richmond, VA"), ("Prairie Line Supply", "Joliet, IL"),
             ("Lone Oak Building Supply", "Austin, TX")]
TRADE_KEYS = {
    "drywall": ["stud_362", "stud_600", "track_362", "track_600", "gwb_58x", "gwb_58mr", "gwb_screw", "joint_comp", "joint_tape", "corner_bead", "batt_ins", "hat_channel"],
    "electrical": ["troffer", "downlight", "exit_sign", "em_light", "receptacle", "mc_cable", "panel_225", "transformer", "data_cable"],
    "site": ["conc_4000", "conc_3000", "rebar", "wwf", "stone_57", "dga", "fill_select", "geotextile", "geogrid", "pipe_hdpe12", "pipe_perf6", "srw_unit"],
    "finishes": ["act_tile", "act_grid", "lvt", "porcelain", "wall_tile", "thinset", "carpet_tile", "rubber_base", "paint", "primer"],
    "masonry": ["cmu_8", "cmu_12", "mortar_s", "brick", "rebar", "wwf"],
}


def _date_words(d, r):
    return r.choice([d.strftime("%B %d, %Y").replace(" 0", " "), d.strftime("%m/%d/%Y"), d.strftime("%d-%b-%Y").upper()])


def gen_quotes(level, seed):
    g = _G(seed)
    cat, r = g.cat, g.r
    n_docs = {"easy": 6, "medium": 8, "hard": 10}[level]
    files, docs = [], []
    for i in range(n_docs):
        vendor, vcity = r.choice(SUPPLIERS)
        trade = r.choice(list(TRADE_KEYS))
        keys = [k for k in TRADE_KEYS[trade] if k in cat]
        st = r.choice(STATES12)
        d = g.date(dt.date(2026, 1, 5), dt.date(2026, 11, 20))
        valid = r.choice([15, 30, 30, 45, 60])
        qno = f"Q{r.randrange(100000, 999999)}"
        job = r.choice(["Riverside Commons", "Cedar Hollow Park-and-Ride", "Harbor Point Medical Office", "Route 23 Interchange", "Maple Avenue Lofts"])
        city = {"NJ": "Paramus", "NY": "White Plains", "PA": "King of Prussia", "CT": "Stamford", "MA": "Worcester", "MD": "Columbia",
                "VA": "Herndon", "IL": "Naperville", "TX": "Round Rock", "FL": "Tampa", "CA": "Irvine", "GA": "Alpharetta"}[st]
        lines = []
        for k in r.sample(keys, min(len(keys), r.randrange(4, 9))):
            m = cat[k]
            q = g.qty(m)
            c = true_price(m, st, q, d) * math.exp(r.gauss(0, 0.05))
            desc, unit, qty_out, price_out, trap = (m["desc"] if level == "easy" else r.choice(VENDOR[k])), m["unit"], q, c, ""
            if level == "hard" and k in UNIT_TRAPS and r.random() < 0.6:
                u, mult = UNIT_TRAPS[k]
                unit, price_out, qty_out = u, c * mult, round(q / mult, 2) if u != "PC" else max(1, round(q / mult)); trap = "unit"
            if level == "hard" and r.random() < 0.12:
                desc, trap = g.typo(desc), trap or "typo"
            lines.append({"desc": desc, "key": k, "qty": qty_out, "unit": unit, "unit_price": round(price_out, 4 if price_out < 1 else 2),
                          "ext": round(qty_out * round(price_out, 4 if price_out < 1 else 2), 2), "kind": "material", "trap": trap,
                          "catalog_unit_price": round(c, 4), "catalog_unit": m["unit"]})
        if level == "hard":
            if r.random() < 0.7:
                ni = r.choice(NOT_IN_CATALOG)
                p = round(r.uniform(120, 2400), 2)
                lines.insert(r.randrange(0, len(lines)), {"desc": ni, "key": None, "qty": 1, "unit": "LS", "unit_price": p, "ext": p, "kind": "not in catalog", "trap": "not in catalog"})
        extras = []
        if level in ("medium", "hard"):
            fr = round(r.uniform(85, 450), 2)
            extras.append({"desc": r.choice(["FREIGHT", "DELIVERY CHARGE", "FUEL SURCHARGE"]), "key": None, "qty": 1, "unit": "LS", "unit_price": fr, "ext": fr, "kind": "freight"})
        sub = round(sum(x["ext"] for x in lines + extras), 2)
        tax = round(sub * 0.06625, 2) if level == "hard" else 0.0
        total = round(sub + tax, 2)
        key = {"vendor": vendor, "quote_no": qno, "date": d.isoformat(), "valid_days": valid, "state": st, "total": total,
               "lines": [x for x in lines + extras]}
        heads_easy = ["Item", "Description", "Qty", "Unit", "Unit Price", "Extended"]
        heads_med = r.choice([["Ln", "Product", "Qty Ord", "UOM", "Net Price", "Ext Price"], ["#", "Item / Description", "Quantity", "U/M", "Price Each", "Amount"]])
        heads = heads_easy if level == "easy" else heads_med
        body = []
        body.append(f'<table><tr><td width="60%" style="border:none;padding:0"><div style="font-size:15pt;font-weight:bold">{_e(vendor)}</div>'
                    f'<div class="lh">{_e(vcity)} · Sales desk (555) 01{r.randrange(10, 99)}-{r.randrange(1000, 9999)}</div></td>'
                    f'<td width="40%" style="border:none;padding:0;text-align:right"><div style="font-size:13pt;font-weight:bold">QUOTATION</div>'
                    f'<div class="lh">{"Quote No." if level == "easy" else r.choice(["Quote #", "Quotation No.", "Ref"])} {qno}</div></td></tr></table>')
        date_s = d.isoformat() if level == "easy" else _date_words(d, r)
        valid_s = f"Valid for {valid} days" if level != "hard" else r.choice([f"Prices firm for {valid} days", f"Quote expires {(d + dt.timedelta(days=valid)).strftime('%m/%d/%Y')}"])
        body.append(f'<p><b>{"Date" if level != "hard" else r.choice(["Date", "Quote Date", "Issued"])}:</b> {_e(date_s)}<br/>'
                    f'<b>Ship to:</b> {_e(job)}, {_e(city)}, {st}<br/><b>{_e(valid_s)}</b></p>')
        trs = []
        for j, x in enumerate(lines + extras, 1):
            desc_html = _e(x["desc"])
            if level == "hard" and len(x["desc"]) > 18 and r.random() < 0.3:
                cut = x["desc"].rfind(" ", 0, len(x["desc"]) // 2 + 4)
                desc_html = _e(x["desc"][:cut]) + "<br/>" + _e(x["desc"][cut + 1:]) if cut > 0 else desc_html
            up = x["unit_price"]
            up_s = (f"{up:,.4f}" if up < 1 else f"{up:,.2f}") if level == "easy" else (_usd(up, 4) if up < 1 else _usd(up))
            trs.append([str(j), desc_html, f"{x['qty']:g}", _e(x["unit"]), up_s, _usd(x["ext"])])
        th = "".join(f'<th class="{"n" if k_ >= 2 and k_ != 3 else ""}">{_e(h)}</th>' for k_, h in enumerate(heads))
        tb = "".join("<tr>" + "".join(f'<td class="{"n" if k_ >= 2 and k_ != 3 else ""}">{c}</td>' for k_, c in enumerate(row)) + "</tr>" for row in trs)
        body.append(f"<table><tr>{th}</tr>{tb}</table>")
        tot = [("Subtotal", sub)] + ([("Sales tax 6.625%", tax)] if tax else []) + [("TOTAL", total)]
        body.append("<table class='kv' style='width:45%;margin-left:55%'>" + "".join(f"<tr><td>{_e(a)}</td><td class='n'>{_usd(b)}</td></tr>" for a, b in tot) + "</table>")
        body.append(f'<p class="small muted">Prices FOB {_e(vcity)} unless noted. {_e(NOTE)}</p>')
        name = f"Quote {i + 1:02d} - {vendor}.pdf"
        files.append((name, _pdf("".join(body), f"{vendor} · {qno}")))
        docs.append({"id": f"q{i + 1:02d}", "file": name, "key": key})
    return {"files": files, "key": {"kind": "quotes", "docs": docs}}


# ------------------------------------------------------------------ subcontractor proposals (documents)
BIDDERS = {
    "drywall": ["Pinecrest Drywall LLC", "Summit Interiors Inc", "Garden Walls & Ceilings Co"],
    "electrical": ["Ironbound Electric LLC", "Brightwell Electric Co", "Northgate Power Systems Inc"],
    "concrete": ["Harbor Concrete Co", "Bedrock Foundations LLC", "Riverbend Concrete Corp"],
    "masonry": ["Bluestone Masonry Corp", "Red Clay Masonry LLC", "Keystone Block & Brick Inc"],
    "site": ["Granite Ridge Excavating", "Northfield Site Works LLC", "Meadowlands Earthwork Inc"],
    "painting": ["Crestview Painting LLC", "Union Square Coatings Inc", "Fairlawn Finishes Co"],
}
TRADE_NAME = {"drywall": "Drywall and acoustical ceilings", "electrical": "Electrical", "concrete": "Cast-in-place concrete",
              "masonry": "Masonry", "site": "Sitework and excavation", "painting": "Painting"}
EXCL = {
    "drywall": ["GWB ceilings and soffits", "Overtime or night work", "Fire caulking at penetrations", "Bonds", "Temporary heat",
                "Patching after other trades", "Level 5 finish", "Lead-lined board"],
    "electrical": ["Fire alarm system", "Utility company charges", "Low-voltage cabling", "Trenching and backfill", "Temporary power after substantial completion",
                   "Permit fees", "Generator", "Core drilling"],
    "concrete": ["Rebar supply", "Testing and inspection", "Winter protection", "Vapor barrier", "Dewatering", "Saw cutting of joints", "Hot weather admixtures"],
    "masonry": ["Rebar and grout in walls over 8 ft", "Cold weather protection", "Scaffold over 20 ft", "Flashing", "Masonry cleaning", "Testing"],
    "site": ["Rock excavation", "Removal of contaminated soil", "Dewatering", "Survey and layout", "Erosion control maintenance", "Utility relocation", "Trees"],
    "painting": ["Exterior painting", "Wallcovering", "Floor coatings", "Caulking", "Painting of mechanical piping", "Touch-up after punch list"],
}
ALTS = {
    "drywall": [("Upgrade to abuse-resistant board in corridors", 1), ("Add sound batts at all partitions", 1), ("Delete corridor ceiling soffit", -1)],
    "electrical": [("LED fixture package upgrade", 1), ("Add occupancy sensors in offices", 1), ("Delete site lighting poles", -1)],
    "concrete": [("Add colored sealer at plaza", 1), ("Fiber mesh in lieu of welded wire", -1), ("Heated enclosure for winter pours", 1)],
    "masonry": [("Architectural block at north elevation", 1), ("Delete masonry screen wall", -1), ("Integral water repellent", 1)],
    "site": [("Porous pavement at parking stalls", 1), ("Delete temporary access road", -1), ("Add underdrain at retaining wall", 1)],
    "painting": [("Epoxy paint in restrooms", 1), ("Third coat at corridors", 1), ("Delete stair painting", -1)],
}
_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen",
         "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def words(n):
    n = int(round(n))
    def h(x):
        out = []
        if x >= 100:
            out.append(_ONES[x // 100] + " Hundred"); x %= 100
        if x >= 20:
            out.append(_TENS[x // 10] + ("-" + _ONES[x % 10] if x % 10 else ""))
        elif x:
            out.append(_ONES[x])
        return " ".join(out)
    parts = []
    for div, name in ((1_000_000, "Million"), (1_000, "Thousand"), (1, "")):
        if n >= div:
            parts.append((h(n // div) + (" " + name if name else "")).strip()); n %= div
    return " ".join(parts) or "Zero"


def gen_proposals(level, seed):
    g = _G(seed)
    r = g.r
    n_docs = {"easy": 6, "medium": 8, "hard": 10}[level]
    files, docs = [], []
    for i in range(n_docs):
        trade = r.choice(list(BIDDERS))
        bidder = r.choice(BIDDERS[trade])
        amount = round(r.uniform(18000, 640000), -2) + (0 if level == "easy" else r.choice([0, 0, 50, 75]))
        valid = r.choice([30, 45, 60, 90])
        alts = []
        for desc, sign in r.sample(ALTS[trade], r.randrange(1 if level == "easy" else 0, 3)):
            alts.append({"desc": desc, "amount": sign * round(r.uniform(1200, 0.12 * amount), -1)})
        excl = r.sample(EXCL[trade], r.randrange(3, 6))
        job = r.choice(["Riverside Commons", "Cedar Hollow Park-and-Ride", "Harbor Point Medical Office", "Maple Avenue Lofts", "Route 23 Interchange"])
        to = r.choice(["Hudson Valley Builders", "Meridian Construction Group", "Tri-State General Contracting"])
        d = g.date(dt.date(2026, 1, 5), dt.date(2026, 11, 20))
        phone = f"(201) 555-{r.randrange(1000, 9999)}"
        body = [f'<div style="font-size:15pt;font-weight:bold">{_e(bidder)}</div><div class="lh">{_e(phone)} · License {r.randrange(10000, 99999)}</div>'
                f'<div style="border-bottom:1.4pt solid #1B3A4B;margin:4pt 0 10pt 0"></div>']
        extra_key = {}
        if level == "easy":
            body.append(f"<h1>PROPOSAL</h1><table class='kv'>"
                        f"<tr><td>Bidder</td><td><b>{_e(bidder)}</b></td></tr><tr><td>To</td><td>{_e(to)}</td></tr>"
                        f"<tr><td>Project</td><td>{_e(job)}</td></tr><tr><td>Trade</td><td>{_e(TRADE_NAME[trade])}</td></tr>"
                        f"<tr><td>Date</td><td>{d.isoformat()}</td></tr><tr><td>Base Bid</td><td><b>{_usd(amount)}</b></td></tr></table>")
            if alts:
                body.append("<h2>Alternates</h2><ul>" + "".join(
                    f"<li>Alternate {j}: {_e(a['desc'])}: {'Add' if a['amount'] > 0 else 'Deduct'} {_usd(abs(a['amount']))}</li>" for j, a in enumerate(alts, 1)) + "</ul>")
            body.append("<h2>Exclusions</h2><ul>" + "".join(f"<li>{_e(x)}</li>" for x in excl) + "</ul>")
            body.append(f"<p>Proposal valid for {valid} days.</p>")
        elif level == "medium":
            price_phrase = r.choice([f"for the lump sum of {words(amount)} Dollars ({_usd(amount)})",
                                     f"for the sum of {words(amount)} Dollars ({_usd(amount)})",
                                     f"and our price for this work is {_usd(amount)}"])
            body.append(f"<p>{d.strftime('%B %d, %Y').replace(' 0', ' ')}</p><p>{_e(to)}<br/>Attn: Estimating Department</p>"
                        f"<p><b>Re: {_e(job)} — {_e(TRADE_NAME[trade])}</b></p>"
                        f"<p>We are pleased to submit our proposal to furnish all labor, material and equipment for the {_e(TRADE_NAME[trade].lower())} work "
                        f"per the plans and specifications, addenda 1 and 2, {price_phrase}.</p>")
            for a in alts:
                body.append(f"<p>Should the owner elect to {'include' if a['amount'] > 0 else 'remove'} {_e(a['desc'].lower())}, "
                            f"{'add' if a['amount'] > 0 else 'deduct'} {_usd(abs(a['amount']))}.</p>")
            body.append("<p>The following are not included in our price:</p><ul>" + "".join(f"<li>{_e(x)}</li>" for x in excl) + "</ul>")
            body.append(f"<p>This proposal may be withdrawn if not accepted within {valid} days.</p><p>Sincerely,<br/>{_e(bidder)}</p>")
        else:
            labor = round(amount * r.uniform(0.45, 0.62), -1)
            mat = round(amount - labor, 2)
            bond = round(amount * 0.012, 0)
            up = round(r.uniform(8, 95), 2)
            body.append(f"<p>Date: {d.strftime('%m/%d/%y')} &nbsp;&nbsp; Our ref. {r.randrange(2000, 9999)}-{r.randrange(10, 99)}</p>"
                        f"<p>To: {_e(to)} — {_e(job)}</p><h2>Scope: {_e(TRADE_NAME[trade])}</h2>"
                        f"<table><tr><th>Item</th><th class='n'>Amount</th></tr><tr><td>Labor</td><td class='n'>{_usd(labor)}</td></tr>"
                        f"<tr><td>Material</td><td class='n'>{_usd(mat)}</td></tr><tr class='tot'><td>Total Base Bid</td><td class='n'>{_usd(amount)}</td></tr></table>"
                        f"<p>Price includes performance and payment bond. If no bond is required, deduct {_usd(bond)}.</p>"
                        f"<p>Unit price for added work, if ordered: {_usd(up)} per unit installed.</p>")
            for j, a in enumerate(alts, 1):
                word = r.choice(["Option", "Alt.", "Voluntary alternate"])
                body.append(f"<p>{word} {j} — {_e(a['desc'])}: {'ADD' if a['amount'] > 0 else 'DEDUCT'} {_usd(abs(a['amount']))}</p>")
            cl = r.sample(excl, len(excl))
            body.append("<h2>Clarifications</h2><p>" + " ".join(
                r.choice([f"{x} by others.", f"{x} is N.I.C.", f"We exclude {x.lower()}.", f"{x}: not included."]) for x in cl) +
                f" Pricing assumes normal working hours and one mobilization.</p>")
            body.append(f"<p>Quotation good for {valid} days from the date above.</p><p>{_e(bidder)} · {_e(phone)}</p>")
            extra_key = {"not_the_bid": [labor, mat, bond, up]}
        key = {"bidder": bidder, "trade": trade, "amount": amount, "alternates": alts, "exclusions": excl, "valid_days": valid, **extra_key}
        name = f"Proposal {i + 1:02d} - {bidder}.pdf"
        files.append((name, _pdf("".join(body), f"{bidder} · {job}")))
        docs.append({"id": f"p{i + 1:02d}", "file": name, "key": key})
    return {"files": files, "key": {"kind": "proposals", "docs": docs}}


# ------------------------------------------------------------------ specification sections (documents)
def _spec_concrete(r, level):
    psi = r.choice([3000, 3500, 4000, 4500, 5000])
    wc = r.choice([0.40, 0.45, 0.50])
    slump = r.choice([3, 4, 5])
    air = r.choice([5.0, 6.0, 6.5])
    grade = 60
    cy = r.choice([50, 75, 100])
    stds = ["ACI 301", "ACI 318", "ASTM C33", "ASTM C150", "ASTM C94", "ASTM C39", "ASTM A615"]
    subs = ["Product data for admixtures", "Mix designs", "Reinforcing shop drawings", "Testing agency reports"]
    mpa = round(psi * 0.0068948, 1)
    if level == "easy":
        p2 = (f"2.1 CONCRETE MIX\nA. Compressive strength: {psi:,} psi at 28 days.\nB. Maximum water-cement ratio: {wc:.2f}.\n"
              f"C. Slump: {slump} inches.\nD. Air content: {air:g} percent for exterior exposed concrete.\n"
              f"2.2 REINFORCEMENT\nA. Reinforcing bars: ASTM A615, Grade {grade}, deformed.")
    elif level == "medium":
        p2 = (f"2.1 CONCRETE MIXTURES\nA. Proportion normal-weight concrete per ACI 301 to provide a minimum 28-day compressive strength of {psi:,} psi, "
              f"a water-cementitious materials ratio not to exceed {wc:.2f}, and a slump of {slump} inches at the point of placement.\n"
              f"B. Air entrainment: provide {air:g} percent total air content, plus or minus 1.5 percent, for concrete exposed to freezing.\n"
              f"2.2 STEEL REINFORCEMENT\nA. Deformed bars shall conform to ASTM A615 Grade {grade}.")
    else:
        p2 = (f"2.1 MIXES\nA. Class A concrete: f'c = {psi:,} psi ({mpa} MPa) at 28 days; w/cm max {wc:.2f}.\n"
              f"B. Slump {slump} in. +/- 1 in. (before high-range water reducer).\n"
              f"C. Air: {air:g}% +/- 1.5% where exposed to weather (see Section 03 05 00).\n"
              f"NOTE: Lean concrete for mud mats may be 2,000 psi.\n"
              f"2.2 REINF.\nA. Bars: ASTM A615, Grade {grade} (420), uncoated.")
    p1 = ("1.1 REFERENCES\nA. ACI 301 Specifications for Structural Concrete.\nB. ACI 318 Building Code Requirements for Structural Concrete.\n"
          "C. ASTM C33 Concrete Aggregates. D. ASTM C150 Portland Cement. E. ASTM C94 Ready-Mixed Concrete.\n"
          "1.2 SUBMITTALS\n" + "\n".join(f"{chr(65 + j)}. {s}." for j, s in enumerate(subs)))
    p3 = (f"3.1 FIELD QUALITY CONTROL\nA. Testing agency shall cast one set of four cylinders for each {cy} cubic yards or fraction thereof placed each day, "
          f"tested per ASTM C39.\n3.2 CURING\nA. Keep concrete continuously moist for not less than 7 days.")
    facts = {"concrete_psi": psi, "wc_ratio": wc, "slump_in": slump, "air_pct": air, "rebar_grade": grade, "cylinder_cy": cy}
    return "03 30 00", "CAST-IN-PLACE CONCRETE", p1, p2, p3, facts, stds, subs


def _spec_earthwork(r, level):
    pct = r.choice([92, 95, 98])
    std = r.choice(["D1557", "D698"])
    lift = r.choice([6, 8, 12])
    test_sf = r.choice([2500, 5000, 10000])
    stds = ["ASTM D1557" if std == "D1557" else "ASTM D698", "ASTM D2487", "ASTM D6938", "OSHA 1926"]
    subs = ["Material test reports for borrow", "Compaction test reports", "Excavation support plan"]
    if level == "easy":
        p3 = (f"3.3 COMPACTION\nA. Compact structural fill to {pct} percent of maximum dry density per ASTM {std}.\n"
              f"B. Place fill in lifts not exceeding {lift} inches loose thickness.\n"
              f"3.4 FIELD QUALITY CONTROL\nA. Perform one density test per {test_sf:,} square feet of each lift, ASTM D6938.")
    elif level == "medium":
        p3 = (f"3.3 PLACING AND COMPACTING\nA. Place backfill and fill materials in layers of {lift} inches maximum loose depth, and compact each layer "
              f"at optimum moisture content to not less than {pct} percent of the maximum dry unit weight (ASTM {std}).\n"
              f"3.4 FIELD QUALITY CONTROL\nA. Testing agency: one in-place density test for every {test_sf:,} sq. ft. of fill, each lift (ASTM D6938).")
    else:
        p3 = (f"3.3 COMPACTION SCHEDULE\nA. Under footings and slabs: {pct}% (ASTM {std[0]} {std[1:]}). Lawn areas: 85%.\n"
              f"B. Max. lift: {lift}\" loose ({round(lift * 25.4)} mm).\n"
              f"3.4 TESTING\nA. Frequency: 1 test / {test_sf:,} SF / lift; see Section 01 45 00 for agency.")
    p1 = ("1.1 REFERENCES\nA. ASTM D2487 Classification of Soils for Engineering Purposes.\nB. ASTM D6938 In-Place Density by Nuclear Methods.\n"
          "C. OSHA 29 CFR 1926 Subpart P, Excavations.\n1.2 SUBMITTALS\n" + "\n".join(f"{chr(65 + j)}. {s}." for j, s in enumerate(subs)))
    p2 = "2.1 SOIL MATERIALS\nA. Structural fill: well-graded sand and gravel, GW or SW per ASTM D2487, free of organics."
    facts = {"compaction_pct": pct, "compaction_std": std, "lift_in": lift, "test_sf": test_sf}
    return "31 23 00", "EXCAVATION AND FILL", p1, p2, p3, facts, stds, subs


def _spec_srw(r, level):
    unit_psi = r.choice([3000, 4000, 5000])
    pct = r.choice([95, 98])
    grid = r.choice(["uniaxial HDPE", "polyester"])
    warranty = r.choice([1, 2, 5])
    stds = ["ASTM C1372", "ASTM C140", "ASTM D1557", "NCMA", "ASTM D6637"]
    subs = ["Wall design calculations sealed by a professional engineer", "Product data for units and geogrid", "Installer qualifications"]
    if level == "easy":
        p2 = (f"2.1 SEGMENTAL UNITS\nA. Units: ASTM C1372, minimum compressive strength {unit_psi:,} psi, tested per ASTM C140.\n"
              f"2.2 GEOGRID\nA. Geogrid: {grid}, tested per ASTM D6637.")
        p3 = f"3.2 BACKFILL\nA. Compact reinforced fill to {pct} percent of maximum dry density, ASTM D1557."
    elif level == "medium":
        p2 = (f"2.1 MASONRY UNITS\nA. Dry-cast segmental units conforming to ASTM C1372 with a net compressive strength of not less than {unit_psi:,} psi.\n"
              f"2.2 SOIL REINFORCEMENT\nA. {grid.capitalize()} geogrid, long-term design strength per NCMA design manual.")
        p3 = f"3.2 REINFORCED ZONE\nA. Place reinforced fill in 8-inch lifts and compact to {pct} percent of modified Proctor density (ASTM D1557)."
    else:
        p2 = (f"2.1 UNITS\nA. Per ASTM C1372; f'm net >= {unit_psi:,} psi (ASTM C140), absorption max 8 pcf.\n"
              f"2.2 GEOSYNTHETICS\nA. {grid} grid per ASTM D6637; LTDS per wall designer.")
        p3 = f"3.2 FILL\nA. Reinforced zone {pct}% mod. Proctor (D1557); within 3 ft of wall face use hand-operated compactors only."
    p1 = ("1.1 SUMMARY\nA. Segmental retaining wall system, design-build by the wall installer's engineer.\n1.2 SUBMITTALS\n" +
          "\n".join(f"{chr(65 + j)}. {s}." for j, s in enumerate(subs)) + f"\n1.3 WARRANTY\nA. Installer warrants the wall for {warranty} years from substantial completion.")
    facts = {"unit_psi": unit_psi, "compaction_pct": pct, "compaction_std": "D1557", "warranty_years": warranty}
    return "32 32 23", "SEGMENTAL RETAINING WALLS", p1, p2, p3, facts, stds, subs


def _spec_gwb(r, level):
    spacing = r.choice([12, 16])
    warranty = r.choice([1, 2])
    stds = ["ASTM C1396", "ASTM C840", "ASTM C754", "ASTM C1002", "ASTM E84"]
    subs = ["Product data for each board type", "Samples of trim accessories"]
    if level == "easy":
        p2 = "2.1 GYPSUM BOARD\nA. Gypsum board: ASTM C1396, 5/8 inch Type X where fire-rated.\n2.2 FASTENERS\nA. Steel drill screws: ASTM C1002."
        p3 = f"3.1 INSTALLATION\nA. Install per ASTM C840. Space screws {spacing} inches on center on walls."
    elif level == "medium":
        p2 = "2.1 PANELS\nA. Provide 5/8-inch Type X gypsum wallboard complying with ASTM C1396 at rated assemblies; surface burning per ASTM E84."
        p3 = f"3.1 APPLYING PANELS\nA. Comply with ASTM C840; fasten at {spacing} inches o.c. maximum in the field of the board."
    else:
        p2 = "2.1 BOARD\nA. 5/8\" Type X (ASTM C1396). Mold-resistant at wet areas.\n2.2 ACCESSORIES\nA. Screws ASTM C1002; framing ASTM C754."
        p3 = f"3.1 INSTALL\nA. Screws @ {spacing}\" o.c. walls, 12\" o.c. ceilings (ASTM C840 Sect. 16)."
    p1 = ("1.1 SUBMITTALS\n" + "\n".join(f"{chr(65 + j)}. {s}." for j, s in enumerate(subs)) +
          f"\n1.2 WARRANTY\nA. Provide manufacturer's standard {warranty}-year warranty against defects.")
    facts = {"screw_spacing_in": spacing, "warranty_years": warranty}
    return "09 21 16", "GYPSUM BOARD ASSEMBLIES", p1, p2, p3, facts, stds, subs


SPECS = [_spec_concrete, _spec_earthwork, _spec_srw, _spec_gwb]


def gen_specs(level, seed):
    g = _G(seed)
    r = g.r
    n_docs = {"easy": 4, "medium": 6, "hard": 8}[level]
    files, docs = [], []
    for i in range(n_docs):
        fn = SPECS[i % len(SPECS)]
        num, title, p1, p2, p3, facts, stds, subs = fn(r, level)
        proj = r.choice(["Riverside Commons", "Cedar Hollow Park-and-Ride", "Harbor Point Medical Office", "Route 23 Interchange"])
        text = f"SECTION {num} - {title}\n\nPART 1 GENERAL\n{p1}\n\nPART 2 PRODUCTS\n{p2}\n\nPART 3 EXECUTION\n{p3}\n\nEND OF SECTION {num}"
        if level == "hard":
            text = text.replace("PART 2 PRODUCTS", f"{proj.upper()} — ISSUED FOR BID — {num}-{r.randrange(2, 6)}\nPART 2 PRODUCTS")
        body = "".join(f"<p>{_e(ln)}</p>" if not re.match(r"^(SECTION|PART|END OF)", ln) else
                       (f"<h1>{_e(ln)}</h1>" if ln.startswith("SECTION") else f"<h2>{_e(ln)}</h2>") for ln in text.splitlines() if ln.strip())
        name = f"Spec {i + 1:02d} - {num} {title.title()}.pdf"
        files.append((name, _pdf(body, f"{proj} · Section {num}")))
        # the standards the section cites, however it writes them ("ASTM D1557", "ASTM D 1557", or just "(D1557)")
        cited = []
        for sname in sorted(set(stds) | set(re.findall(r"\b(?:ASTM [A-F]\d{2,4}|ACI \d{3}|NCMA|AISI S\d{3})\b", text))):
            org, _, des = sname.partition(" ")
            if not des and sname in text:
                cited.append(sname)
            elif des and re.search(r"(?<![\w])" + re.escape(des[0]) + r"\s?" + re.escape(des[1:]) + r"(?![\w])", text):
                cited.append(sname)
            elif org == "OSHA" and "1926" in text:
                cited.append(sname)
        docs.append({"id": f"s{i + 1:02d}", "file": name, "key": {"section": num, "title": title, "standards": cited, "facts": facts, "submittals": subs}})
    return {"files": files, "key": {"kind": "specs", "docs": docs}}


GEN = {"prices": gen_prices, "leads": gen_leads, "quotes": gen_quotes, "proposals": gen_proposals, "specs": gen_specs}


def generate(track, level, seed):
    if track not in GEN or level not in LEVELS:
        raise ValueError("Unknown practice track or level")
    out = GEN[track](level, seed)
    out["files"].append(("Answer key.json", json.dumps(out["key"], indent=1, default=str).encode("utf-8")))
    return out
