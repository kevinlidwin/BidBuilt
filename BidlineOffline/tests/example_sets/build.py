"""Build the example drawing sets and geotechnical reports.  usage: build.py OUTDIR [KEY ...]"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pymupdf
import pd_draw as G
import pd_site as S, pd_geo as GEO, pd_walls as WD, pd_notes as N, pd_sheets as SH, pd_pp as PP, pd_sec as SEC_, pd_det as DET, pd_land as LAND, pd_report as REP

SEC = {"CIP": "S-301", "SRW": "S-302", "SP": "S-303", "MB": "S-304"}
SEC_TITLE = {"CIP": "CAST-IN-PLACE CANTILEVER WALLS - TYPICAL SECTION AND DESIGN TABLE",
             "SRW": "SEGMENTAL RETAINING WALLS - TYPICAL SECTION AND GEOGRID BID LAYOUT",
             "SP": "SOLDIER PILE AND LAGGING WALL - SECTIONS, DETAILS AND PILE SCHEDULE",
             "MB": "MODULAR BLOCK GRAVITY WALLS - TYPICAL SECTION AND UNIT SCHEDULE"}


def pp_groups(P):
    """Plan-and-profile sheets: long walls alone, short walls in pairs."""
    groups, cur = [], []
    for w in P["walls"]:
        if w["e"] - w["b"] >= 300:
            groups.append([w])
        else:
            cur.append(w)
            if len(cur) == 2:
                groups.append(cur)
                cur = []
    if cur:
        groups.append(cur)
    return groups


def sheet_list(P):
    sheets = [("G-001", "COVER SHEET AND SHEET INDEX"), ("G-002", "GENERAL NOTES, DESIGN CRITERIA, LEGEND AND ABBREVIATIONS"),
              ("C-101", "OVERALL RETAINING WALL PLAN")]
    for i, g in enumerate(pp_groups(P)):
        no = f"C-{201 + i}"
        for w in g:
            w["pp_sheet"] = no
        sheets.append((no, " AND ".join(w["id"] for w in g) + " PLAN AND PROFILE"))
    sheets.append(("C-501", "RETAINING WALL SCHEDULE AND CONSTRUCTION NOTES"))
    for t in ("CIP", "SRW", "SP", "MB"):
        if any(w["sys"] == t for w in P["walls"]):
            sheets.append((SEC[t], SEC_TITLE[t]))
    for w in P["walls"]:
        w["sec_ref"] = SEC[w["sys"]]
    sheets.append(("S-501", "RETAINING WALL DETAILS"))
    if P["pavers"]:
        sheets += [("L-101", "HARDSCAPE PLAN AND PAVER SCHEDULE"), ("L-501", "PAVER SECTIONS AND DETAILS")]
    return sheets


def build_set(P, outdir, only=None):
    out_d = WD.wall_design(P)
    DET.detail_keys(P)
    GEO.setup(P)
    notes = N.project_notes(P)
    sheets = sheet_list(P)
    total = len(sheets)
    doc = pymupdf.open()
    idx = {n: i + 1 for i, (n, _) in enumerate(sheets)}
    SH.cover(doc, P, sheets, idx["G-001"], total)
    SH.general_notes(doc, P, notes, idx["G-002"], total)
    SH.overall_plan(doc, P, notes, P["borings"], idx["C-101"], total)
    for i, g in enumerate(pp_groups(P)):
        no = f"C-{201 + i}"
        PP.pp_sheet(doc, P, g, no, idx[no], total)
    SH.schedule(doc, P, notes, idx["C-501"], total)
    if "S-301" in idx:
        SEC_.s301(doc, P, out_d, idx["S-301"], total)
    if "S-302" in idx:
        SEC_.s302(doc, P, idx["S-302"], total)
    if "S-303" in idx:
        SEC_.s303(doc, P, idx["S-303"], total)
    if "S-304" in idx:
        SEC_.s304(doc, P, idx["S-304"], total)
    DET.s501(doc, P, idx["S-501"], total)
    if P["pavers"]:
        LAND.detail_numbers(P)
        LAND.l101(doc, P, idx["L-101"], total)
        LAND.l501(doc, P, idx["L-501"], total)
    out = os.path.join(outdir, P["file"])
    doc.set_metadata({"title": " - ".join(P["proj"][:2]).title(), "author": "Example plan set (fictional)", "subject": "Retaining walls"})
    doc.subset_fonts()
    G.fix_tounicode(doc)
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out


BIDLINE = {"HV": dict(location="Kearny, NJ", state="NJ"), "R23": dict(location="Wayne, NJ", state="NJ"),
           "LV": dict(location="Naperville, IL", state="IL"), "RV": dict(location="Seattle, WA", state="WA")}


def _clean(v):
    if isinstance(v, float):
        return round(v, 3)
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def export(P):
    """What the drawings and the report show, for the answer key and Bidline's reader test."""
    walls = []
    for w in P["walls"]:
        d = w["dsg"]
        x = dict(id=w["id"], sys=w["sys"], type=w["type"].title(), begin=w["b"], end=w["e"], length=round(w["e"] - w["b"], 2),
                 max_h=round(w["hmax"], 2), avg_h=round(w["havg"], 2), cut_fill=w["cf"].title(), remarks=w["rem"], location=w["loc"],
                 pp_sheet=w["pp_sheet"], section=w["sec_ref"], q=_clean(d["q"]),
                 profile=[list(p) for p in w["pts"]])
        if w["sys"] == "CIP":
            x["panels"] = [dict(no=p["i"], s0=round(p["s0"], 2), s1=round(p["s1"], 2), design_h=p["row"]["Ht"], B=p["row"]["B"],
                                bof=p["bof"], tof=p["tof"], joint="EJ" if p["ej"] else "CJ") for p in d["panels"]]
        if w["sys"] == "SP":
            x["piles"] = [dict(no=p["no"], sta=round(p["sta"], 2), top=round(p["top"], 2), exc=round(p["bw"], 2), H=round(p["H"], 2),
                               emb=p["emb"], tip=round(p["tip"], 2), length=round(p["length"], 2)) for p in d["piles"]]
            x["section_shape"], x["spacing"], x["shaft_in"] = d["section"][0], round(d["s"], 3), d["d"] * 12
        if w["sys"] in ("SRW", "MB"):
            x["zones"] = [dict(s0=round(z["s0"], 2), s1=round(z["s1"], 2), pad=round(z["pad"], 3), courses=z["courses"]) for z in d["zones"]]
        walls.append(x)
    pavers = []
    for pv in P["pavers"]:
        pavers.append(dict(id=pv["id"], desc=pv["desc"], system=pv["system"], use=pv["use"], pattern=pv["pattern"], cuts=pv["cuts"],
                           site=pv["site"], gtx=pv["gtx"], seal=pv["seal"], soil=pv["soil"], count=pv["count"], sf=pv["sf"], edge=pv["edge"],
                           ud=pv.get("ud", 0), sub_override=pv.get("sub_override"), section=pv.get("sec")))
    F = REP.facts(P)
    rock = {"HV": "auger refusal at 22 ft (B-4)", "R23": "gneiss at 18 to 24 ft (B-7 to B-9)"}.get(P["key"], "not encountered")
    report = dict(groundwater=list(F["gw"]), perched=P["key"] == "LV", rock=rock, efp_active=F["efp_a"], efp_at_rest=F["efp_0"],
                  efp_passive=F["efp_p"], osha={"HV": "C", "R23": "B", "LV": "B", "RV": "C"}[P["key"]],
                  site_class={"HV": "D", "R23": "C", "LV": "D", "RV": "D"}[P["key"]], reuse="not suitable as wall backfill",
                  infiltration=[dict(t, at=None) for t in F["infil"]])
    return dict(key=P["key"], file=P["file"], report=P["report"], folder=P["folder"], project=" - ".join(P["proj"]),
                bidline=BIDLINE[P["key"]], walls={w["id"]: w for w in walls}, pavers=pavers, total_lf=round(sum(w["length"] for w in walls)),
                soil=_clean(P["soil"]), report_values=_clean(report), borings=len(P["borings"]),
                sheets=[list(x) for x in sheet_list(P)])


def prepare_only(P):
    """The same design and layout steps as build_set, without drawing (for example_sets.json alone)."""
    WD.wall_design(P)
    DET.detail_keys(P)
    GEO.setup(P)
    sheet_list(P)
    if P["pavers"]:
        LAND.detail_numbers(P)
        LAND.prepare(P)


if __name__ == "__main__":
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    json_only = "--json-only" in sys.argv
    keys = [k for k in sys.argv[2:] if not k.startswith("--")]
    data = {}
    for P in S.PROJECTS:
        if keys and P["key"] not in keys:
            continue
        if json_only:
            prepare_only(P)
        else:
            print("wrote", build_set(P, outdir))
            print("wrote", REP.build_report(P, outdir))
        data[P["file"]] = export(P)
    if not keys:
        json.dump(data, open(os.path.join(outdir, "example_sets.json"), "w"), indent=1)
        exp = {f: dict(project=d["project"], folder=d["folder"], report=d["report"], bidline=d["bidline"], total_lf=d["total_lf"],
                       walls={wid: dict(type=w["type"], length=w["length"], max_h=w["max_h"], avg_h=w["avg_h"], cut_fill=w["cut_fill"])
                              for wid, w in d["walls"].items()}) for f, d in data.items()}
        json.dump(exp, open(os.path.join(outdir, "example_plans_expected.json"), "w"), indent=1)
        print("wrote example_sets.json and example_plans_expected.json")
