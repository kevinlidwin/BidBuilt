"""A bidding window for every trade: the board, each trade's calculator and items, line names and numbers, and the estimate files.
Run: python tests/test_trade_windows.py"""
import io, json, os, re, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_tradewin_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import openpyxl, pymupdf  # noqa: E402
import engine, publiccost, server, store, tradebid, trades  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" and not ok else ""))
    if not ok:
        FAILS.append(label)


def J(method, url, body=None, code=200):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != code:
        check(f"{method} {url} gives {code}", False, (r.status_code, r.get_data(as_text=True)[:200]))
    return r.get_json()


def data_checks():
    A, T = engine.assemblies(), trades.trades()
    L = store.load_data("labor.json")["assemblies"]
    check("45 trades, each with sections, scope, and what its prices need", len(T) == 45 and all(len(t["form"]["sections"]) >= 2 and t["inclusions"] and t["exclusions"] and t["needs"] for t in T))
    few = {t["id"]: len({x["asm"] for x in t["form"]["lines"]}) for t in T if len({x["asm"] for x in t["form"]["lines"]}) < 12}
    check("no trade has fewer than 12 items of its own", not few, few)
    check("every item and input sits in a section of its window", all({x["section"] for x in [*t["form"]["lines"], *t["form"]["drivers"]]} <= set(t["form"]["sections"]) for t in T))
    check("every trade has sizes to type, not only counts", all(any(not d.get("asm") for d in t["form"]["drivers"]) for t in T))
    num = [a["line"] for a in A.values()]
    check("every item has its own line number, on its MasterFormat section", len(num) == len(set(num)) and all(re.fullmatch(r"\d\d \d\d \d\d(\.\d\d)?\.\d\d-\d{3}", a["line"]) and a["line"].startswith(a["csi"]) for a in A.values()),
          [a["line"] for a in A.values() if not a["line"].startswith(a["csi"])][:3])
    check("every item has a parent description", all(a["parent"] and a["group"] for a in A.values()))
    off = []
    for c, a in A.items():
        h, size = L[c]["hours"], sum(int(x) for x in re.findall(r"\d+", a["crew"] or ""))
        if bool(h) != bool(a["crew"]) or (h and abs(a["daily_output"] * h - 8 * size) > 0.02 * 8 * size):
            off.append(c)
        elif h and {x[:3] for x in a["crew"].split("-")} != {k for k, _ in L[c]["crew"]}:
            off.append(c)
    check("crew size x 8 hours = daily output x labor-hours, for every item", not off, off[:8])
    bad = []
    for t in T:
        for ty in tradebid.TYPE:
            for f in (lambda d: 3 if d.get("asm") else d["default"] or 40, lambda d: 0):        # typical values, and a form with nothing in it
                v = {**{d["key"]: f(d) for d in t["form"]["drivers"]}, **t["form"]["types"].get(ty, {})}
                try:
                    if f({"asm": "", "default": 0}) and not trades.evaluate(t, v, A):
                        bad.append((t["id"], ty, "nothing"))
                except ValueError as e:
                    if f({"asm": "", "default": 0}):
                        bad.append((t["id"], ty, str(e)))
        got = trades.evaluate(t, {}, A)
        if got and t["id"] != "01-general":
            bad.append((t["id"], "lines with nothing typed", [r["asm"] for r in got][:5]))
    check("every calculator works out on all 17 types of construction, and adds nothing until something is typed", not bad, bad[:5])


def calc(p, tid, ty, inputs):
    p["info"]["sub_type"], p["trade_bids"] = ty, []
    b = tradebid.window(p, tid)
    tradebid.apply_form(p, b, inputs)
    return {x["code"]: x["qty"] for x in b["lines"]}


def calculator_checks():
    """Quantities worked by hand."""
    p = {"id": "x", "info": {"name": "n", "kind": "gc", "state": "NJ", "labor": "Open shop"}, "takeoff": []}
    near = lambda q, want: all(abs(q.get(k, 0) - v) < 0.01 for k, v in want.items())
    for label, tid, ty, inp, want in [
        ("block wall 100 x 10 less 84 SF: 916 SF, 3 control joints", "04-masonry", "school", {"cw_lf": 100, "cw_ht": 10, "cw_open": 84}, {"CMU-8": 916, "CMU-BONDBM": 200, "CMU-CJ": 30, "CMU-12": 0}),
        ("10 rooms 12 x 12 x 9: 4,320 SF of wall, 1,440 of ceiling, 480 LF of base", "09-painting", "house", {"room_n": 10}, {"PNT-WALL": 4320, "PNT-CLG": 1440, "PNT-TRIM": 480}),
        ("4 outside corners on 9 ft partitions: 36 LF of bead, and no plaster or handling line until one is typed", "09-drywall", "house", {"corners_n": 4}, {"DRY-BEAD": 36, "PLAS-VEN1": 0, "DRY-STOCK": 0, "DRY-SEPWALL": 0}),
        ("a slate roof typed in squares is priced, and the other book lines stay at zero", "07-roofing", "house", {"roof_slate": 12}, {"ROOF-SLATE": 12, "ROOF-TILE": 0, "ROOF-BUR": 0}),
        ("couplers typed by count are priced, and the other reinforcing lines stay at zero", "03-concrete", "office", {"rebar_cpl_sm": 40}, {"REBAR-CPL-SM": 40, "REBAR-FURN": 0, "WWR-ROLL": 0, "PC-LIFT": 0}),
        ("a septic tank and 120 LF of leaching trench typed in are priced, and the other new utility lines stay at zero", "33-utilities", "house", {"septic_tank": 1, "septic_trench": 120}, {"SEPTIC-TANK": 1, "SEPTIC-TRENCH": 120, "UT-THRUST": 0, "MH-STEP": 0, "UT-SHAFT": 0}),
        ("six poke-through fittings typed in are priced, and the other new electrical lines stay at zero", "26-electrical", "office", {"el_pokethru": 6}, {"EL-POKETHRU": 6, "EL-MVCABLE": 0, "EL-SNOWMELT": 0}),
        ("12 stair risers formed are priced, and the other new forming lines stay at zero", "03-concrete", "office", {"form_stair": 12}, {"FORM-STAIR": 12, "FORM-SHORE": 0, "FORM-COLRND": 0}),
        ("400 SF of thin brick set on backer board is priced, and the other new masonry lines stay at zero", "04-masonry", "office", {"brickthin_thin": 400}, {"BRICKTHIN-THIN": 400, "BRICKTHIN-THICK": 0, "MAS-MORTARNET": 0, "MAS-POULTICE": 0}),
        ("300 SF of 10 in block is priced, and the other new block and repair lines stay at zero", "04-masonry", "office", {"cmu_10": 300}, {"CMU-10": 300, "CMU-4": 0, "CMU-SCREEN": 0, "MAS-RETROTIE": 0, "BRICK-GARDEN": 0}),
        ("500 SF of grid pavers is priced, and the other new paver lines stay at zero", "32-paving", "office", {"paver_grid": 500}, {"PAVER-GRID": 500, "PAVER-GRIDFILL": 0, "PAVER-SLAB": 0, "PAVER-CLEAN": 0}),
        ("800 SF of block facing placed by hand is priced, and the other new facing lines stay at zero", "31-erosion", "site", {"acb_hand": 800}, {"ACB-HAND": 800, "ACB-MAT": 0, "ACB-TRENCH": 0}),
        ("40 LF of block lintel is priced, and the other new block lines stay at zero", "04-masonry", "office", {"cmu_lintel": 40}, {"CMU-LINTEL": 40, "CMU-PILASTER": 0, "MAS-PRISMTEST": 0}),
        ("600 SF of block sound wall is priced, and its door opening stays at zero", "32-walls", "site", {"cmu_soundwall": 600}, {"CMU-SOUNDWALL": 600, "CMU-SOUNDWALL-GAP": 0}),
        ("300 SF of block fence is priced, and the other new block lines stay at zero", "04-masonry", "office", {"cmu_fence": 300}, {"CMU-FENCE": 300, "CMU-SECURITY": 0, "MAS-PT-RETRO": 0}),
        ("3 gas unit heaters are priced, and the other new heating lines stay at zero", "23-hvac", "industrial", {"hv_uh_gas": 3}, {"HV-UH-GAS": 3, "HV-INFRARED": 0, "HV-WSHP": 0}),
        ("one 400 A transfer switch is priced, and the other sizes stay at zero", "26-electrical", "office", {"el_ats400": 1}, {"EL-ATS400": 1, "EL-ATS100": 0, "EL-ATS800": 0}),
        ("400 SF of hollow brick wall is priced, and the other new brick lines stay at zero", "04-masonry", "office", {"brick_hollow": 400}, {"BRICK-HOLLOW": 400, "BRICK-HOLLOW8": 0, "MAS-HEATER": 0}),
        ("5,000 LF of wick drain is priced, and the other ground lines stay at zero", "31-foundations", "office", {"wick_drain": 5000}, {"WICK-DRAIN": 5000, "SOIL-MIX": 0, "VIBRO-COL": 0}),
        ("300 LF of test tubes are priced, and the other new shaft and pile lines stay at zero", "31-foundations", "office", {"shaft_tubes": 300}, {"SHAFT-TUBES": 300, "SHAFT-JACKTEST": 0, "PILE-DISP": 0}),
        ("200 LF of soil boring is priced, and the other soil investigation lines stay at zero", "31-earthwork", "office", {"geo_boring": 200}, {"GEO-BORING": 200, "GEO-CORE": 0, "GEO-REPORT": 0}),
        ("12 pressure and temperature test ports are priced, and the other new heating and cooling lines stay at zero", "23-hvac", "office", {"hv_testport": 12}, {"HV-TESTPORT": 12, "HV-GEOTEST": 0, "HV-FEEDSET": 0}),
        ("500 SY of chip seal is priced, and the other new paving lines stay at zero", "32-paving", "office", {"pave_chip": 500}, {"PAVE-CHIP": 500, "PAVE-FULLDEPTH": 0, "PAVE-MIXDESIGN": 0}),
        ("200 LF of sewage force main is priced, and the other new utility lines stay at zero", "33-utilities", "office", {"san_force": 200}, {"SAN-FORCE": 200, "SAN-OWS": 0, "WATER-ELEVTANK": 0}),
        ("1,000 SF of roof coating is priced, and the other new roofing lines stay at zero", "07-roofing", "office", {"roof_coating": 1000}, {"ROOF-COATING": 1000, "ROOF-SPF": 0, "ROOF-ANCHOR": 0}),
        ("4 tree grates are priced, and the other new planting lines stay at zero", "32-landscape", "office", {"land_treegrate": 4}, {"LAND-TREEGRATE": 4, "LAND-SOILCELL": 0, "IRR-DRIP": 0}),
        ("20 earthquake braces on conduit are priced, and the other new bracing lines stay at zero", "26-electrical", "office", {"el_seisbrace": 20}, {"EL-SEISBRACE": 20, "MEP-SEISDESIGN": 0, "ANCH-SEISEPOXY": 0}),
        ("6 car charging places are made ready, and the other new electrical lines stay at zero", "26-electrical", "office", {"el_evready": 6}, {"EL-EVREADY": 6, "EL-EVFAST": 0, "EL-GENPARA": 0}),
        ("150 LF of shop air pipe is priced, and the other new compressed air lines stay at zero", "22-plumbing", "office", {"air_pipe": 150}, {"AIR-PIPE": 150, "AIR-COMP": 0, "PL-SOLARTANK": 0}),
        ("800 SF of double stud sound wall is priced, and the other new drywall lines stay at zero", "09-drywall", "office", {"dry_dblstud": 800}, {"DRY-DBLSTUD": 800, "CLG-ISOLHUNG": 0, "DRY-DECKSEAL": 0}),
        ("2 truck lifts are priced, and the other new shop lines stay at zero", "11-equipment", "industrial", {"shop_lift2hd": 2}, {"SHOP-LIFT2HD": 2, "CRANE-BRIDGE5": 0, "FUEL-TANKAG": 0}),
        ("44 fire gear lockers are priced, and the other new locker lines stay at zero", "10-specialties", "office", {"lock_gear": 44}, {"LOCK-GEAR": 44, "LOCK-PISTOL": 0, "LIB-RETURN": 0}),
        ("3 lobby lanes are priced, and the other new security lines stay at zero", "28-security", "office", {"sec_lane": 3}, {"SEC-LANE": 3, "SEC-MWLINK": 0, "SEC-CAMPOLE": 0}),
        ("550 SF of garage floor is patched full depth, and the other new repair lines stay at zero", "03-concrete", "parking", {"rep_full": 550}, {"REP-FULL": 550, "REP-PARTIAL": 0, "REP-TENDON": 0}),
        ("6 snow storms are cleared, and the other winter lines stay at zero", "01-general", "office", {"gen_snow": 6}, {"GEN-SNOW": 6, "GEN-SHUTDOWN": 0, "GEN-QCMGR": 0}),
        ("24 dog runs are priced, and the other animal shelter lines stay at zero", "11-equipment", "health", {"ken_run": 24}, {"KEN-RUN": 24, "KEN-CATBANK": 0, "KEN-COOLER": 0}),
        ("8 sprinkler risers get their yearly visit, and the other service lines stay at zero", "21-fire", "office", {"fp_inspyear": 8}, {"FP-INSPYEAR": 8, "FP-PUMPTEST": 0, "FP-DRAINFLOOR": 0}),
        ("12 fender piles are priced, and the other pier lines stay at zero", "35-marine", "marine", {"mar_fendpile": 12}, {"MAR-FENDPILE": 12, "MAR-BOLLARD": 0, "MAR-PIERDECK": 0}),
        ("6 dental chairs get their utilities, and no gas plant comes along", "22-plumbing", "health", {"pl_dentchair": 6}, {"PL-DENTCHAIR": 6, "PL-MEDAIRPLANT": 0, "PL-DENTPLANT": 0}),
        ("8 mooring buoys are priced, and the other mooring and dredging lines stay at zero", "35-marine", "marine", {"moor_buoy": 8}, {"MOOR-BUOY": 8, "MOOR-CHAIN": 0, "DREDGE-BAG": 0, "NAV-LIGHT": 0}),
        ("3 months of a wash trailer, and no other temporary building comes along", "01-general", "office", {"temp_wash": 3}, {"TEMP-WASH": 3, "TEMP-BUNK": 0, "TEMP-MESS": 0}),
        ("2 boilers get their own safety controllers, and no other boiler control comes along", "23-hvac", "office", {"blr_safetyplc": 2}, {"BLR-SAFETYPLC": 2, "BLR-MASTER": 0, "BLR-PANEL": 0}),
        ("4 sluice gates are priced, and no other water gate or dock equipment comes along", "35-marine", "office", {"gate_sluice": 4}, {"GATE-SLUICE": 4, "GATE-STOPLOG": 0, "DOCK-CAPSTAN": 0}),
        ("600 SF of paint bay supply wall, and no exhaust wall comes along", "23-hvac", "office", {"booth_airplenum": 600}, {"BOOTH-AIRPLENUM": 600, "BOOTH-EXHWALL": 0}),
        ("5 pile tops renewed, and no other pier repair comes along", "35-marine", "office", {"pile_newtop": 5}, {"PILE-NEWTOP": 5, "PILE-CROSSBRACE": 0, "SCOUR-STONE": 0}),
        ("20 classrooms get a voice system, and no other sound system comes along", "27-communications", "school", {"av_voicelift": 20}, {"AV-VOICELIFT": 20, "AV-BIGROOM": 0, "PA-HEADEND": 0}),
        ("2 septic tanks are pumped out, and no other tank or sewage plant work comes along", "33-utilities", "office", {"septic_pump": 2}, {"SEPTIC-PUMP": 2, "SEPTIC-MOUND": 0, "WW-DIGESTCLEAN": 0}),
        ("800 LF of landfill gas well, and no other gas or power plant work comes along", "33-utilities", "office", {"lfg_well": 800}, {"LFG-WELL": 800, "LFG-FLARE": 0, "SEPTIC-PUMP": 0}),
        ("400 LF of bridge joint gets a new seal, and no other bridge work comes along", "34-transportation", "office", {"br_jointseal": 400}, {"BR-JOINTSEAL": 400, "BR-JACKSPAN": 0, "BR-DIVE": 0}),
        ("wood walls 100 LF x 9, 30% 2x6", "06-wood", "house", {"wall_lf": 100}, {"WD-WALL-2X4": 630, "WD-WALL-2X6": 270}),
        ("5 columns 18 in x 12 ft: 5 CY", "03-concrete", "office", {"col_n": 5}, {"CONC-COL": 5}),
        ("office of 10,000 SF: 134 drops at 75 SF", "27-communications", "office", {"area_sf": 10000}, {"DATA-DROP": 134, "DATA-WAP": 4, "DATA-RACK": 1}),
        ("the same floor as a warehouse: 4 drops", "27-communications", "industrial", {"area_sf": 10000}, {"DATA-DROP": 4, "DATA-WAP": 2}),
        ("2 baths and a half bath in PEX, no copper", "22-plumbing", "house", {"baths": 2, "half": 1}, {"PL-WC": 3, "PL-LAV": 3, "PL-TUB": 2, "PL-PEX": 320, "PL-DW": 0, "PL-SAN": 120}),
        ("20 windows sealed one side, 16 LF each", "07-sealants", "office", {"win_n": 20}, {"SEAL-WIN": 320, "SEAL-EXT": 0}),
        ("low-slope roof 1,000 SF in PVC with 5% waste, 130 LF parapet", "07-roofing", "office", {"low_sf": 1000, "low_sys": 2, "low_perim": 130}, {"ROOF-PVC": 1050, "ROOF-BASEFL": 130, "COPING": 130, "ROOF-TPO": 0}),
        ("fence around 100 x 50 with one 12 ft gate, chain link 8 ft on a warehouse", "32-fence", "industrial", {"run_l": 100, "run_w": 50, "gate_n": 1}, {"FENCE-CLHI": 288, "GATE-SWING": 1, "FENCE-CL": 0}),
        ("bulkhead 100 LF, 8 ft exposed and 12 ft embedded", "35-marine", "marine", {"bh_lf": 100}, {"BULKHEAD": 2000, "MARINE-MOB": 1}),
        ("riprap 100 x 20 x 2.5 ft at 110 lb/CF: 275 tons", "35-marine", "marine", {"rr_lf": 100}, {"RIPRAP": 275}),
        ("bridge 100 x 40 with 5 concrete beams", "34-transportation", "road", {"br_l": 100}, {"BR-DECK": 4000, "BR-PCBEAM": 500, "BR-BEARING": 10, "BR-PARAPET": 200}),
        ("tilt-up 100 x 30, 25 ft panels: 4 panels", "03-precast", "industrial", {"pan_lf": 100}, {"PC-TILTUP": 3000, "PC-BRACE": 8, "PC-CONN": 16, "PC-CRANE": 1, "PC-PANEL": 0}),
        ("sprinkler heads typed by type replace the ones from the area", "21-fire", "office", {"area_sf": 13000, "fp_pend_qr": 90}, {"FP-PEND-QR": 90, "FP-HEAD": 0}),
        ("duct typed by size replaces the duct per SF", "23-hvac", "office", {"area_sf": 10000, "hv_spiral14": 200}, {"HV-SPIRAL14": 200, "HV-DUCT": 0}),
        ("a kitchen's grease duct is added to it", "23-hvac", "office", {"area_sf": 10000, "duct_psf": 1, "hv_greaseduct": 40}, {"HV-GREASEDUCT": 40, "HV-DUCT": 10000}),
        ("rooftop units typed by size replace the 5 ton ones", "23-hvac", "office", {"area_sf": 10000, "hv_rtu10": 3}, {"HV-RTU10": 3, "HV-RTU": 0}),
        ("coping, gutter and downspout typed by kind replace the plain ones", "07-roofing", "house", {"low_perim": 130, "low_parapet": 100, "eave_lf": 80, "rf_coping12": 130, "rf_gut_k6": 80, "rf_ds_rect": 40}, {"RF-COPING12": 130, "COPING": 0, "GUTTER": 0, "DOWNSPOUT": 0}),
    ]:
        q = calc(p, tid, ty, inp)
        check(label, near(q, want), {k: q.get(k, 0) for k in want})


def window_checks():
    p = J("post", "/api/projects", {"name": "Two Family House", "kind": "gc", "state": "NJ", "sub_type": "house", "labor": "Open shop", "duration_weeks": 30})
    pid = p["id"]
    before = json.dumps([store.load_project(pid).get(k) for k in ("takeoff", "totals", "bom")])
    W = J("get", f"/api/projects/{pid}/tradewindows")
    check("the board lists every trade once, the usual ones for a house first", len(W["trades"]) == 45 and len({t["id"] for t in W["trades"]}) == 45 and W["type"] == "house" and [t["id"] for t in W["trades"] if t["usual"]] == tradebid.TYPE["house"][3]
          and W["trades"][0]["id"] == "06-wood")
    ids = {t["id"]: J("post", f"/api/projects/{pid}/tradewindows/{t['id']}", {})["id"] for t in W["trades"]}
    check("each trade opens in a window of its own", len(set(ids.values())) == 45)
    check("opening it again comes back to the same window", J("post", f"/api/projects/{pid}/tradewindows/06-wood", {})["id"] == ids["06-wood"])
    seen, wrong = {}, []
    for tid, bid in ids.items():
        d = J("get", f"/api/projects/{pid}/tradebids/{bid}")
        seen[tid] = (tuple(d["trade"]["sections"]), d["bid"]["exclusions"])
        if d["trade"]["id"] != tid or any(i["code"] not in d["names"] for i in d["items"]) or not d["bid"]["inclusions"] or d["bid"]["prices"] != "catalog":
            wrong.append(tid)
    check("no two windows share their sections and scope", len(set(seen.values())) == 45 and not wrong, wrong)
    g = J("put", f"/api/projects/{pid}/tradebids/{ids['01-general']}", {"form": {}})
    check("general requirements start from the project's 30 weeks", any(x["code"] == "GEN-SUPER" and x["qty"] == 30 for x in g["bid"]["lines"]))
    d = J("put", f"/api/projects/{pid}/tradebids/{ids['31-earthwork']}", {"form": {"site_sf": 20000, "cut_cy": 500, "earth_mob": 1}})
    b = d["bid"]
    check("material, labor and equipment stand apart and add up on each line", any(x["eq_unit"] for x in b["lines"]) and all(abs(x["mat_unit"] + x["lab_unit"] + x["eq_unit"] - x["bare"]) < 0.006 for x in b["lines"]))
    T = b["totals"]
    check("the tiles add up to the bid", abs(T["material"] + T["labor"] + T["equipment"] - T["direct"]) < 0.03 and abs(T["direct"] + T["tax"] + T["cont"] + T["overhead"] + T["profit"] + T["bond"] - T["computed"]) < 0.03)
    b = J("put", f"/api/projects/{pid}/tradebids/{ids['31-earthwork']}", {"markups": {"tax": 7, "cont": 5, "bond": 1}})["bid"]
    km, kl = tradebid._markup(b)
    check("the O&P column carries the same markups as the bid", abs(sum(x["qty"] * (x["mat_unit"] * km + (x["lab_unit"] + x["eq_unit"]) * kl) for x in b["lines"]) - b["totals"]["computed"]) < 0.1)
    x = next(x for x in b["lines"] if x["eq_unit"])
    y = next(z for z in J("put", f"/api/projects/{pid}/tradebids/{b['id']}", {"lines": [{"id": x["id"], "eq": "9.5"}]})["bid"]["lines"] if z["id"] == x["id"])
    check("your own equipment price replaces only the equipment", y["eq_unit"] == 9.5 and y["lab_unit"] == x["lab_unit"] and y["mat_unit"] == x["mat_unit"])
    p = store.load_project(pid)
    b0 = tradebid.find(p, b["id"])
    z = b0["lines"][0]
    z.pop("eq"), z.update(lab=4.0)
    tradebid.reprice(p, b0)
    check("a labor price typed in an older bid still covers its equipment", z["lab_unit"] == 4.0 and z["eq_unit"] == 0)
    W = J("get", f"/api/projects/{pid}/tradewindows")
    full = store.load_project(pid)
    check("the board's total is the sum of the windows", W["total"] > 0 and abs(W["total"] - sum(b["totals"]["total"] for b in full["trade_bids"])) < 0.02 and W["started"] == 45)
    check("the windows never change the project's own estimate", json.dumps([full.get(k) for k in ("takeoff", "totals", "bom")]) == before)
    check("the windows are not listed as subcontractors' bids", J("get", f"/api/projects/{pid}/tradebids")["bids"] == [])
    W = J("put", f"/api/projects/{pid}/tradewindows", {"type": "marine"})
    check("another type of construction puts other trades first and keeps the windows", W["trades"][0]["id"] == "35-marine" and W["started"] == 45)
    J("put", f"/api/projects/{pid}/tradewindows", {"type": "castle"}, 400)
    d = J("get", f"/api/projects/{pid}/tradebids/{ids['32-fence']}")
    check("a window's starting values follow the type of construction", next(x["default"] for x in d["trade"]["drivers"] if x["key"] == "run_sys") == 1)
    J("post", f"/api/projects/{pid}/tradewindows/99-none", {}, 400)
    bid = ids["31-earthwork"]
    total = J("get", f"/api/projects/{pid}/tradebids/{bid}")["bid"]["totals"]["total"]
    x, f = C.get(f"/api/projects/{pid}/tradebids/{bid}/estimate.xlsx"), C.get(f"/api/projects/{pid}/tradebids/{bid}/estimate.pdf")
    wb = openpyxl.load_workbook(io.BytesIO(x.data))
    cells = " ".join(str(c.value) for ws in wb for r in ws.iter_rows() for c in r if c.value is not None)
    check("the trade's Excel file holds its items", x.status_code == 200 and "Earthwork" in cells and "scraper" in cells)
    with pymupdf.open("pdf", f.data) as doc:
        t = " ".join(pg.get_text() for pg in doc)
    check("the trade's PDF shows the window's bid price", f"{total:,.0f}" in t or f"{total:,.2f}" in t, total)
    J("put", f"/api/projects/{pid}/tradebids/{bid}", {"bidder": {"name": "Own Forces"}})
    J("post", f"/api/projects/{pid}/tradebids/{bid}/submit", {})
    check("a window can go to bid leveling", any(k["bidder"] == "Own Forces" and k["trade"] == "31-earthwork" for k in store.load_project(pid)["bids"]))
    q = J("post", "/api/projects", {"name": "Two at once", "kind": "gc", "state": "NJ", "sub_type": "house"})["id"]
    first = J("post", f"/api/projects/{q}/tradewindows/06-wood", {})["id"]
    rest = [t["id"] for t in trades.trades() if t["id"] != "06-wood"][:12]
    jobs = [threading.Thread(target=lambda t=t: server.app.test_client().post(f"/api/projects/{q}/tradewindows/{t}", json={})) for t in rest]
    jobs += [threading.Thread(target=lambda n=n: server.app.test_client().put(f"/api/projects/{q}/tradebids/{first}", json={"form": {"wall_lf": 100 + n}})) for n in range(6)]
    [j.start() for j in jobs], [j.join() for j in jobs]
    check("windows opened while another is being saved are all kept", len(store.load_project(q)["trade_bids"]) == 13, len(store.load_project(q)["trade_bids"]))
    own = J("post", "/api/projects", {"name": "Sub", "kind": "gc", "state": "NJ", "sub_type": "house", "bid_trade": "26-electrical"})
    J("post", f"/api/projects/{own['id']}/tradewindows/09-painting", {}, 400)


def public_checks():
    data = store.load_data("public_costs.json")["jobs"]
    known = {t["id"] for t in trades.trades()}
    check("public jobs name real types and trades, a source, and no trade twice", len(data) > 15 and all(set(j["types"]) <= set(tradebid.TYPE) and j["url"].startswith("https://") and j["sf"] > 0
          and len(ids := [t for r in j["rows"] for t in r["trades"]]) == len(set(ids)) and set(ids) <= known and all(r["psf"] > 0 for r in j["rows"]) for j in data))
    g, found = publiccost.group_of("safety", "26-electrical")
    check("a station's electrical is compared with data and security, as the estimates give it", g == {"26-electrical", "27-communications", "28-security"} and [v for _, v in found] == [33.12, 35.33, 47.25, 47.33, 75.60], found)
    g, found = publiccost.group_of("school", "27-communications")
    check("an estimate with three amounts joins the ones with a single amount", len(found) == 6 and any(v == round(46.47 + 4.24 + 10.00, 2) for _, v in found), found)
    check("the smallest group that two jobs share is used", publiccost.group_of("school", "09-drywall")[0] == {"09-drywall"} and publiccost.group_of("safety", "07-roofing")[0] == {"07-roofing"})
    check("a type without public jobs shows nothing", publiccost.group_of("marine", "35-marine") is None and publiccost.group_of("safety", "35-marine") is None)
    pid = J("post", "/api/projects", {"name": "Police station", "kind": "gc", "state": "NJ", "sub_type": "safety", "labor": "Open shop"})["id"]
    fire, el = (J("post", f"/api/projects/{pid}/tradewindows/{t}", {})["id"] for t in ("21-fire", "26-electrical"))
    d = J("get", f"/api/projects/{pid}/tradebids/{fire}")
    check("without an area there is no price per SF to compare", d["public"]["ours"] is None and d["public"]["flag"] == "" and len(d["public"]["jobs"]) == 5)
    typed = J("put", f"/api/projects/{pid}/tradebids/{el}", {"form": {"recept_sf": 500}})["bid"]["form"]
    W = J("put", f"/api/projects/{pid}/tradewindows", {"gsf": "12,200"})
    check("the area is saved without touching the type", W["gsf"] == 12200 and W["type"] == "safety" and store.load_project(pid)["info"]["gsf"] == 12200)
    d = J("get", f"/api/projects/{pid}/tradebids/{fire}")
    check("the calculator starts from the building's area", next(x["default"] for x in d["trade"]["drivers"] if x["key"] == "area_sf") == 12200)
    e = J("get", f"/api/projects/{pid}/tradebids/{el}")
    check("a calculator already used keeps its own floor area", typed == {"recept_sf": 500} and next(x["default"] for x in e["trade"]["drivers"] if x["key"] == "area_sf") == 0)
    d = J("put", f"/api/projects/{pid}/tradebids/{fire}", {"form": {}})
    c, total = d["public"], d["bid"]["totals"]["total"]
    check("the window's price per SF is its bid over the area", total > 0 and abs(c["ours"] - total / 12200) < 0.01 and c["low"] == 5.96 and c["high"] == 18.02 and d["bid"]["form"]["area_sf"] == 12200, c["ours"])
    J("put", f"/api/projects/{pid}/tradewindows", {"gsf": 9000})
    check("a new area later does not move a bid that is worked out", J("put", f"/api/projects/{pid}/tradebids/{fire}", {"form": d["bid"]["form"]})["bid"]["totals"]["total"] == total)
    J("put", f"/api/projects/{pid}/tradewindows", {"gsf": 12200})
    low = J("put", f"/api/projects/{pid}/tradebids/{fire}", {"lump": 12200 * 2})
    check("a price far below the public ones is flagged", low["public"]["flag"] == "low" and any("$2.00 a square foot" in x and "$5.96 to $18.02" in x for x in low["checks"]), low["checks"])
    high = J("put", f"/api/projects/{pid}/tradebids/{fire}", {"lump": 12200 * 40})
    check("one far above them too, and one in between is not", high["public"]["flag"] == "high" and not any("a square foot" in x for x in J("put", f"/api/projects/{pid}/tradebids/{fire}", {"lump": 12200 * 9})["checks"]))
    d = J("put", f"/api/projects/{pid}/tradebids/{el}", {"lump": 12200 * 3})
    check("a group with windows not started yet is shown but not flagged", d["public"]["ours"] == 3.0 and d["public"]["flag"] == "" and [w["started"] for w in d["public"]["with"]] == [False, False])
    for t in ("27-communications", "28-security"):
        J("put", f"/api/projects/{pid}/tradebids/{J('post', f'/api/projects/{pid}/tradewindows/{t}', {})['id']}", {"lump": 12200})
    row = next(t for t in J("get", f"/api/projects/{pid}/tradewindows")["trades"] if t["id"] == "26-electrical")
    check("once they are, the group is added up", row["public"]["ours"] == 5.0 and row["public"]["flag"] == "low", row["public"])
    sub = J("post", f"/api/projects/{pid}/tradebids", {"trade": "26-electrical", "bidder": {"name": "Volt"}})["bid"]["id"]
    d = J("put", f"/api/projects/{pid}/tradebids/{sub}", {"lump": 122000})
    check("a subcontractor's bid is never added to the estimator's windows", d["public"]["ours"] == 10.0 and d["public"]["flag"] == "")
    J("put", f"/api/projects/{pid}/tradewindows", {"gsf": "a lot"})
    check("an area that is no number clears it", J("get", f"/api/projects/{pid}/tradewindows")["gsf"] == 0)


def usual_checks():
    data, T = store.load_data("usual_parts.json"), {t["id"]: {d["key"]: d for d in t["form"]["drivers"]} for t in trades.trades()}
    check("usual parts name real fields that start at zero, and buildings with a source", all(r["key"] in T[r["trade"]] and not T[r["trade"]][r["key"]]["default"] and set(r.get("counts", {})) <= set(data["jobs"]) for r in data["parts"])
          and all(j["sf"] > 0 and j["url"].startswith("https://") for j in data["jobs"].values()) and set(data["types"]) <= set(tradebid.TYPE))
    pid = J("post", "/api/projects", {"name": "Station", "kind": "gc", "state": "NJ", "sub_type": "safety", "labor": "Open shop"})["id"]
    W = {t: J("post", f"/api/projects/{pid}/tradewindows/{t}", {})["id"] for t in ("21-fire", "22-plumbing", "23-hvac", "26-electrical", "28-security", "09-drywall")}
    get = lambda t: J("get", f"/api/projects/{pid}/tradebids/{W[t]}")
    put = lambda t, body: J("put", f"/api/projects/{pid}/tradebids/{W[t]}", body)
    check("nothing is suggested before the area is known", get("22-plumbing")["usual"] == [])
    J("put", f"/api/projects/{pid}/tradewindows", {"gsf": 12200})
    n = lambda t: {x["key"]: x["qty"] for x in get(t)["usual"]}
    pl, el = n("22-plumbing"), n("26-electrical")
    check("a station gets the middle of the two stations near its size", (pl["pl_wc"], pl["pl_lav"], pl["pl_fd"], pl["pl_trenchdr"], pl["pl_test"]) == (8, 8, 9, 60, 1), pl)
    check("a count of zero is not suggested", "pl_urinal" not in pl)
    check("a station gets a generator by its size and the service of the station", (el["el_gen"], el["el_ats400"], el["el_swbd"], el["lt_exit"]) == (130, 1, 600, 18), el)
    check("trades without counts get no list", get("09-drywall")["usual"] == [])
    check("the bid stays empty until they are added", get("22-plumbing")["bid"]["lines"] == [] and get("22-plumbing")["bid"]["totals"]["total"] == 0)
    d = put("22-plumbing", {"form": {**pl, "pl_wc": 4}})
    check("what is added goes into the bid and off the list, a changed count too", d["usual"] == [] and next(x["qty"] for x in d["bid"]["lines"] if x["code"] == T["22-plumbing"]["pl_wc"]["asm"]) == 4 and d["bid"]["totals"]["total"] > 50000, d["usual"])
    d = put("23-hvac", {"form": {}})
    rtu, u = sum(x["qty"] for x in d["bid"]["lines"] if x["code"] == "HV-RTU"), {x["key"]: x["qty"] for x in d["usual"]}
    check("each rooftop unit gets a curb, a start-up and controls", rtu > 1 and u["hv_curb"] == u["hv_startup"] == u["hv_ddc"] == rtu, (rtu, u))
    code = T["26-electrical"]["lt_exit"]["asm"]
    d = put("26-electrical", {"add": {"code": code, "qty": 3}})
    check("a part added by hand is not suggested again", "lt_exit" not in {x["key"] for x in d["usual"]})
    line = next(x for x in d["bid"]["lines"] if x["code"] == code)
    check("one switched off in the bid is", "lt_exit" in {x["key"] for x in put("26-electrical", {"lines": [{"id": line["id"], "on": False}]})["usual"]})
    J("put", f"/api/projects/{pid}/tradewindows", {"gsf": 48800})
    sec, el = n("28-security"), n("26-electrical")
    check("parts along the outside walls grow slower than the area, and the generator with it", sec["doors_n"] == 30 and sec["sec_extcam"] == 10 and el["lt_pole"] == 15 and el["lt_exit"] == 72 and el["el_gen"] == 470, (sec, el))
    J("put", f"/api/projects/{pid}/tradewindows", {"type": "office"})
    pl = n("26-electrical")
    check("an office gets no generator, and the service of the building nearest in size", "el_gen150" not in pl and pl["el_swbd"] == 900, pl)
    J("put", f"/api/projects/{pid}/tradewindows", {"type": "house"})
    check("a house gets no list", get("21-fire")["usual"] == [])
    pid = J("post", "/api/projects", {"name": "School", "kind": "gc", "state": "NJ", "sub_type": "office", "labor": "Open shop"})["id"]
    W = {t: J("post", f"/api/projects/{pid}/tradewindows/{t}", {})["id"] for t in ("22-plumbing", "26-electrical", "27-communications", "28-security")}
    J("put", f"/api/projects/{pid}/tradewindows", {"gsf": 79039})
    pl, el = n("22-plumbing"), n("26-electrical")
    check("an office keeps its battery lights and gets no classroom sinks", el["lt_em"] > 100 and pl["pl_sink"] < 20 and "el_gen" not in el, (pl, el))
    J("put", f"/api/projects/{pid}/tradewindows", {"type": "school"})
    pl, el, com, sec = (n(t) for t in W)
    check("a school gets its generator and no battery lights, its classroom sinks, sound, clocks and refuge calls",
          el["el_gen"] == 450 and "lt_em" not in el and (pl["pl_sink"], com["av_voicelift"], com["pa_headend"], com["com_clock"], sec["fa_refuge"]) == (55, 41, 1, 60, 1), (pl, el, com, sec))
    J("put", f"/api/projects/{pid}/tradewindows", {"type": "health", "gsf": 21120})
    pl, el, com, sec = (n(t) for t in W)
    check("a clinic gets the exam room sinks of the clinic its size, and no generator", (pl["pl_sink"], pl["pl_eyewash"], pl["pl_clinsink"], el["lt_exit"]) == (26, 4, 2, 31) and "el_gen" not in el, (pl, el))


def heating_checks():
    data, form = store.load_data("hvac_systems.json"), trades.trade("23-hvac")["form"]
    D = {d["key"]: d for d in form["drivers"]}
    check("the systems' parts are real fields that start at zero, with sources", all(k in D and not D[k]["default"] and set(r.get("counts", {})) <= set(data["jobs"]) for s in data["systems"] for r in s["parts"] for k in r.get("sizes", [r["key"]]))
          and all(j["sf"] > 0 and j["url"].startswith("https://") for j in data["jobs"].values()) and set(data["types"]) <= set(tradebid.TYPE))
    pid = J("post", "/api/projects", {"name": "School", "kind": "gc", "state": "NJ", "sub_type": "school", "labor": "Open shop"})["id"]
    u = f"/api/projects/{pid}/tradebids/" + J("post", f"/api/projects/{pid}/tradewindows/23-hvac", {})["id"]
    check("no choice of system before the area is known", J("get", u)["heating"] is None and "area" in J("get", u + "/heating", code=400)["error"])
    J("put", f"/api/projects/{pid}/tradewindows", {"gsf": 79039})
    check("the window starts with rooftop units", J("get", u)["heating"] == {"current": "Rooftop units"})
    h = J("get", u + "/heating")
    S = {s["id"]: s for s in h["systems"]}
    qty = lambda i: {x["key"]: x["qty"] for x in S[i]["parts"]}
    check("a building the size of the counted one gets its counts", (qty("vrf")["hv_vrf"], qty("vrf")["hv_refrig"], qty("vrf")["hv_doas"]) == (110, 11880, 20000), qty("vrf"))
    check("boilers come two or more of one size", {k: v for k, v in qty("boiler").items() if "boiler" in k} == {"hv_boiler1000": 3}, qty("boiler"))
    check("looking at the systems changes nothing", J("get", u)["bid"]["lines"] == [] and h["current"] == "rooftop")
    use = lambda form, i: {**{k: v for k, v in form.items() if k not in h["held"] + [h["share"]]}, **qty(i), **({h["share"]: S[i]["share"]} if S[i]["share"] else {})}
    d = J("put", u, {"form": {"hv_ef": 3}})
    first, code = d["bid"]["totals"]["total"], lambda d: {x["code"]: x["qty"] for x in d["bid"]["lines"]}
    check("rooftop units are what the calculator made before", code(d).get("HV-RTU") == 46 and "HV-SPLIT" not in code(d), code(d))
    d = J("put", u, {"form": use(d["bid"]["form"], "vrf")})
    check("another system takes the rooftop units out and keeps the ducts and what was typed", "HV-RTU" not in code(d) and code(d)["HV-VRF"] == 110 and code(d)["HV-EF"] == 3 and code(d)["HV-DUCT"] > 0, code(d))
    check("the price shown for a system is what the bid comes to", abs(d["bid"]["totals"]["total"] - S["vrf"]["total"] - (first - S["rooftop"]["total"])) < 0.005 * S["vrf"]["total"], (d["bid"]["totals"]["total"], S["vrf"]["total"]))
    h = J("get", u + "/heating")
    S = {s["id"]: s for s in h["systems"]}
    check("the window knows its system, with the bid's own price", h["current"] == "vrf" and d["heating"]["current"] == "Variable refrigerant system" and S["vrf"]["total"] == d["bid"]["totals"]["total"])
    d = J("put", u, {"form": use(d["bid"]["form"], "boiler")})
    check("changing the system leaves nothing of the last one", "HV-VRF" not in code(d) and code(d)["HV-CHILLER"] > 0 and code(d)["HV-VAVRH"] > 0 and J("get", u + "/heating")["current"] == "boiler", code(d))
    h = J("get", u + "/heating")
    S = {s["id"]: s for s in h["systems"]}
    d = J("put", u, {"form": use(d["bid"]["form"], "rooftop")})
    check("and going back gives the first bid again", d["bid"]["totals"]["total"] == first and d["heating"]["current"] == "Rooftop units", (first, d["bid"]["totals"]["total"]))
    d = J("put", u, {"form": use(d["bid"]["form"], "reheat")})
    check("boilers and VAV boxes are added to the rooftop units, which stay", code(d)["HV-RTU"] == 46 and code(d)["HV-VAVRH"] == code(d)["HV-COILHOOK"] == 101 and d["heating"]["current"] == S["reheat"]["label"], code(d))
    d = J("put", u, {"form": use(d["bid"]["form"], "rooftop")})
    check("and going back from them gives the first bid too", d["bid"]["totals"]["total"] == first and d["heating"]["current"] == "Rooftop units")
    tons = lambda per: next(x["qty"] for s in J("get", u + "/heating")["systems"] if s["id"] == "vrf" for x in s["parts"] if x["key"] == "hv_vrf")
    J("put", u, {"form": {**d["bid"]["form"], "sf_per_ton": 175}})
    check("half the area per ton asks for twice the tons", tons(175) == 220, tons(175))
    J("put", f"/api/projects/{pid}/tradewindows", {"type": "house"})
    check("a house gets no such choice", J("get", u)["heating"] is None)


if __name__ == "__main__":
    data_checks()
    calculator_checks()
    window_checks()
    public_checks()
    usual_checks()
    heating_checks()
    print(f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS) if FAILS else "\nall passed")
    sys.exit(bool(FAILS))
