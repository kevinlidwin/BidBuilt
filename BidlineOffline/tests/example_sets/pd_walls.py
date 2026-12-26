"""Wall-by-wall design for the drawings: CIP panels with stepped footings from the design table, soldier piles with their
embedments, segmental-wall geogrid layers and block courses, and the quantities a takeoff from the drawings gives."""
import math
import pd_design as D
from pd_site import interp

SP_SECTIONS = [("HP12X53", 66.7, 53), ("HP14X73", 107, 73), ("HP14X89", 131, 89), ("HP14X102", 150, 102), ("HP14X117", 172, 117),
               ("W24X84", 196, 84), ("W24X94", 222, 94), ("W24X104", 258, 104), ("W24X117", 291, 117), ("W27X129", 345, 129),
               ("W30X132", 380, 132)]          # name, Sx (in3), weight (lb/ft)
SP_SPEC = {"HV": dict(d=2.5, s=6.0, lag="PRECAST"), "R23": dict(d=2.0, s=7.0, lag="PRECAST"), "RV": dict(d=3.0, s=6.0, lag="PRECAST")}
SRW_SPEC = {   # course height (in), courses between grid layers, rule, minimum length, unit face (sq ft), unit name
    "HV": dict(course=8.0, every=2, rule=0.7, Lmin=4.0, unit="SEGMENTAL UNIT, 18 IN. X 8 IN. FACE", face_sf=1.0, pad="CRUSHED STONE, 6 IN. X 2 FT"),
    "R23": dict(course=8.0, every=2, rule=0.7, Lmin=8.0, unit="SEGMENTAL UNIT, 18 IN. X 8 IN. FACE (NJDOT APPROVED)", face_sf=1.0,
                pad="UNREINFORCED CONCRETE, 6 IN. X 2 FT"),
    "LV": dict(course=7.625, every=2, rule=0.6, Lmin=4.0, unit="ALLAN BLOCK CLASSIC (OR EQUAL), 18 IN. X 7-5/8 IN. FACE", face_sf=0.96,
               pad="CRUSHED STONE, 6 IN. X 2 FT"),
    "RV": dict(course=8.0, every=2, rule=0.7, Lmin=4.0, unit="SEGMENTAL UNIT, 18 IN. X 8 IN. FACE", face_sf=1.0, pad="CRUSHED STONE, 6 IN. X 2 FT"),
}
MB_LEN = 46.125 / 12           # large block unit length, ft (a 46-1/8 in. unit)


def frange(a, b, step):
    out, x = [], a
    while x <= b + 1e-9:
        out.append(round(x, 6))
        x += step
    return out


def ht_at(w, s):
    return interp(w["pts"], s, 1) - interp(w["pts"], s, 2)


def wall_design(P):
    soil = P["soil"]
    out = {}
    cip_walls = [w for w in P["walls"] if w["sys"] == "CIP"]
    if cip_walls:
        q = max(w["q"] for w in cip_walls)
        top = max(w["hmax"] for w in cip_walls) + soil["D"] + 1.0
        out["cip_table"] = D.cip_table(top, soil, q, soil["D"])
        out["cip_q"] = q
    for w in P["walls"]:
        f = {"CIP": cip_wall, "SP": sp_wall, "SRW": srw_wall, "MB": mb_wall}[w["sys"]]
        w["dsg"] = f(P, w, out)
    return out


# ------------------------------------------------------------------ CIP: 30 ft panels, expansion joints every 90 ft
def cip_wall(P, w, out):
    soil, table = P["soil"], out["cip_table"]
    L = w["e"] - w["b"]
    n = max(1, round(L / 30))
    plen = L / n
    panels = []
    for i in range(n):
        s0, s1 = w["b"] + i * plen, w["b"] + (i + 1) * plen
        ss = frange(s0, s1, (s1 - s0) / 12)
        tw_max = max(interp(w["pts"], s, 1) for s in ss)
        bw_min = min(interp(w["pts"], s, 2) for s in ss)
        bof = math.floor((bw_min - soil["D"]) * 2) / 2               # bottom of footing, stepped in half feet
        need = tw_max - bof
        row = next((r for r in table if r["Ht"] >= need - 1e-6), table[-1])
        tof = bof + row["tf"]
        hs_avg = sum(interp(w["pts"], s, 1) - tof for s in ss) / len(ss)
        tb = row["tb"]
        tavg = (1.0 + tb) / 2 if hs_avg > 0 else 1.0
        stem_cy = plen * hs_avg * (1.0 + (tb - 1.0) * hs_avg / (row["Ht"] - row["tf"]) / 2) / 27
        ftg_cy = plen * row["B"] * row["tf"] / 27
        panels.append(dict(i=i + 1, s0=s0, s1=s1, L=plen, bof=bof, tof=tof, need=need, row=row, hs_avg=hs_avg, tw_max=tw_max,
                           stem_cy=stem_cy, ftg_cy=ftg_cy, ej=(i + 1) % 3 == 0 and i + 1 < n))
    # reinforcing weight (approximate bar list): V1 back face, #4 @ 12 front face and horizontals, footing transverse and longitudinal
    lb = 0.0
    for p in panels:
        r = p["row"]
        b1, s1 = r["V1"][0], r["V1"][1]
        hs = p["hs_avg"]
        lb += p["L"] * 12 / s1 * (hs + r["tf"] + 1.5) * D.BAR_W[b1]                       # V1 with the footing hook
        lb += hs * 2 * p["L"] * D.BAR_W[4]                                               # horizontals #4 @ 12, both faces
        lb += p["L"] * 12 / 12 * hs * D.BAR_W[4]                                           # front face verticals #4 @ 12
        lb += p["L"] * 12 / r["F1"][1] * (r["B"] - 0.5) * D.BAR_W[r["F1"][0]]
        lb += p["L"] * 12 / r["F2"][1] * (r["B"] - 0.5) * D.BAR_W[r["F2"][0]]
        lb += (r["B"] / 1.0) * 2 * p["L"] * D.BAR_W[5]                                     # footing longitudinals #5 @ 12, top and bottom
    face = sum(p["L"] * (sum(ht_at(w, s) for s in frange(p["s0"], p["s1"], p["L"] / 12)) / 13) for p in panels)
    q = dict(panels=len(panels), stem_cy=sum(p["stem_cy"] for p in panels), ftg_cy=sum(p["ftg_cy"] for p in panels), rebar_lb=lb,
             ej=sum(1 for p in panels if p["ej"]), cj=len(panels) - 1 - sum(1 for p in panels if p["ej"]), drain_lf=w["e"] - w["b"],
             weeps=int((w["e"] - w["b"]) // 10) + 1, face_sf=face, forms_sf=sum(2 * p["L"] * p["hs_avg"] + 2 * p["L"] * p["row"]["tf"] for p in panels))
    return dict(panels=panels, q=q)


# ------------------------------------------------------------------ soldier piles
def pick_section(M_ftlb, fb=30.0):
    sx = M_ftlb * 12 / 1000 / fb
    return next((s for s in SP_SECTIONS if s[1] >= sx), SP_SECTIONS[-1])


def sp_wall(P, w, out):
    soil, spec = P["soil"], SP_SPEC[P["key"]]
    s, d = spec["s"], spec["d"]
    L = w["e"] - w["b"]
    n = int(round(L / s)) + 1
    s = L / (n - 1)
    piles = []
    for i in range(n):
        st = w["b"] + i * s
        tw, bw = interp(w["pts"], st, 1), interp(w["pts"], st, 2)
        H = tw - bw
        Dreq, Dcalc = D.sp_embedment(H, soil, d, s, q=w["q"])
        emb = max(10.0, math.ceil(Dreq * 2) / 2)
        top = tw - (0.5 if w.get("capbeam") else 0.0)
        piles.append(dict(no=i + 1, sta=st, tw=tw, bw=bw, H=H, emb=emb, Dcalc=Dcalc, tip=bw - emb, length=top - (bw - emb), top=top))
    Hmax = max(p["H"] for p in piles)
    sec = pick_section(D.sp_moment(Hmax, soil, s, w["q"]))
    lag_sf = sum((p["H"] + q["H"]) / 2 * s for p, q in zip(piles, piles[1:]))
    q = dict(piles=n, section=sec[0], wt=sec[2], pile_lf=sum(p["length"] for p in piles), pile_tons=sum(p["length"] for p in piles) * sec[2] / 2000,
             shaft_cy=sum(math.pi * d * d / 4 * p["emb"] for p in piles) / 27,
             lean_cy=sum(math.pi * d * d / 4 * p["H"] for p in piles) / 27, lagging_sf=lag_sf,
             cap_cy=(L + 2) * 3.0 * 2.5 / 27 if w.get("capbeam") else 0.0, drain_sf=lag_sf, face_sf=lag_sf)
    return dict(piles=piles, s=s, d=d, section=sec, q=q, lag=spec["lag"])


# ------------------------------------------------------------------ segmental walls with geogrid
def srw_wall(P, w, out):
    spec = SRW_SPEC[P["key"]]
    c = spec["course"] / 12
    soil = P["soil"]
    emb_min = max(0.5, 0.1 * w["hmax"])
    zones = []
    L = w["e"] - w["b"]
    nseg = max(1, round(L / 20))
    seg = L / nseg
    for i in range(nseg):
        s0, s1 = w["b"] + i * seg, w["b"] + (i + 1) * seg
        ss = frange(s0, s1, seg / 8)
        tw_max = max(interp(w["pts"], s, 1) for s in ss)
        bw_min = min(interp(w["pts"], s, 2) for s in ss)
        emb = max(emb_min, 0.1 * max(ht_at(w, s) for s in ss))
        pad = bw_min - emb
        pad = math.floor(pad / c) * c                      # leveling pad steps one course at a time
        n = math.ceil((tw_max - pad) / c - 1e-6)
        zones.append(dict(s0=s0, s1=s1, pad=pad, courses=n, Hd=n * c, tw=pad + n * c))
    designs = {}
    for z in zones:
        if z["courses"] not in designs:
            designs[z["courses"]] = D.srw_layout(z["Hd"], spec["course"], spec["every"], spec["rule"], spec["Lmin"], phi_r=34,
                                                 g_r=125, q=w["q"])
        z["dsg"] = designs[z["courses"]]
    face = sum((z["s1"] - z["s0"]) * (sum(interp(w["pts"], s, 1) for s in frange(z["s0"], z["s1"], (z["s1"] - z["s0"]) / 6)) / 7 - z["pad"])
               for z in zones)
    grid_sy = sum((z["s1"] - z["s0"]) * z["dsg"]["L"] * len(z["dsg"]["layers"]) for z in zones) / 9
    by_type = {}
    for z in zones:
        for l in z["dsg"]["layers"]:
            by_type[l["type"]] = by_type.get(l["type"], 0) + (z["s1"] - z["s0"]) * z["dsg"]["L"] / 9
    q = dict(face_sf=face, units=face / spec["face_sf"], cap_lf=L, grid_sy=grid_sy, grid_by_type=by_type, pad_lf=L,
             drain_cy=sum((z["s1"] - z["s0"]) * 1.0 * z["Hd"] for z in zones) / 27,
             rfill_cy=sum((z["s1"] - z["s0"]) * z["dsg"]["L"] * z["Hd"] for z in zones) / 27, drain_lf=L)
    return dict(zones=zones, designs=designs, spec=spec, q=q)


# ------------------------------------------------------------------ large precast block gravity walls
def mb_wall(P, w, out):
    soil = dict(P["soil"])
    if soil.get("efp"):                       # the units retain imported select granular backfill (drawing note), not the site clay
        soil = dict(soil, efp=None, phi1=32, g1=125)
    c = 1.5
    L = w["e"] - w["b"]
    nseg = max(1, round(L / (MB_LEN * 4)))
    seg = L / nseg
    zones = []
    for i in range(nseg):
        s0, s1 = w["b"] + i * seg, w["b"] + (i + 1) * seg
        ss = frange(s0, s1, seg / 8)
        tw_max = max(interp(w["pts"], s, 1) for s in ss)
        bw_min = min(interp(w["pts"], s, 2) for s in ss)
        pad = math.floor((bw_min - c) / c + 1e-9) * c         # at least one course buried; the pad steps a full course (18 in.)
        n = max(2, math.ceil((tw_max - pad) / c - 1e-6))
        zones.append(dict(s0=s0, s1=s1, pad=pad, courses=n, tw=pad + n * c))
    designs = {}
    for z in zones:
        if z["courses"] not in designs:
            designs[z["courses"]] = D.block_design(z["courses"] * c, soil, q=w["q"])
        z["dsg"] = designs[z["courses"]]
    counts = {}
    for z in zones:
        per = (z["s1"] - z["s0"]) / MB_LEN
        for k, dpt in enumerate(z["dsg"]["depths"]):
            name = f"{dpt} IN. {'TOP' if k == len(z['dsg']['depths']) - 1 else 'MIDDLE' if k else 'BASE'}"
            counts[name] = counts.get(name, 0) + per
    face = sum((z["s1"] - z["s0"]) * z["courses"] * c for z in zones)
    q = dict(face_sf=face, blocks=counts, block_total=sum(counts.values()), pad_lf=L, drain_lf=L,
             drain_cy=sum((z["s1"] - z["s0"]) * 1.0 * z["courses"] * c for z in zones) / 27)
    return dict(zones=zones, designs=designs, q=q)
