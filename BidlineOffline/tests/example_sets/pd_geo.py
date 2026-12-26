"""Subsurface data for the four example projects: borings with their strata, SPT samples, groundwater and rock; laboratory
results; infiltration tests. Generated deterministically from the strata so the logs, tables, profile and report agree.
All invented for practice."""
import math, random
from pd_site import interp

# unit: (USCS, description, kind, N range, moisture range, color)
UNITS = {
    "HV": {
        "TS": ("OL", "TOPSOIL: dark brown silt with roots", "c", (3, 6), (25, 35)),
        "FILL": ("SM", "HISTORIC FILL: brown to black fine to coarse SAND, some gravel, trace silt; brick, ash and cinders", "g", (6, 16), (10, 18)),
        "OL": ("OL", "Dark gray ORGANIC SILT, trace fine sand, wood fibers; strong organic odor", "c", (2, 6), (48, 78)),
        "SM": ("SM", "Brown to reddish-brown silty fine to medium SAND, some gravel", "g", (16, 38), (8, 15)),
        "TILL": ("SM", "Reddish-brown silty SAND with gravel and cobbles (GLACIAL TILL)", "g", (42, 100), (6, 10)),
    },
    "R23": {
        "FILL": ("SM", "EMBANKMENT FILL: brown silty SAND and GRAVEL, trace cobbles", "g", (10, 24), (7, 13)),
        "TILL": ("SM", "Gray-brown silty SAND with gravel, cobbles and boulders (GLACIAL TILL)", "g", (38, 100), (5, 9)),
        "ROCK": ("ROCK", "GNEISS: gray, hard, slightly weathered, moderately fractured", "r", (100, 100), (0, 0)),
    },
    "LV": {
        "TS": ("OL", "TOPSOIL: black silty clay with roots", "c", (3, 5), (28, 36)),
        "CL": ("CL", "Brown to gray lean CLAY, trace sand and gravel; mottled", "c", (9, 22), (17, 25)),
    },
    "RV": {
        "FILL": ("SM", "FILL: brown silty SAND with gravel, asphalt fragments", "g", (8, 18), (9, 16)),
        "AL": ("SM", "Gray silty fine to medium SAND with gravel (ALLUVIUM)", "g", (6, 24), (16, 28)),
        "TILL": ("SM", "Gray silty SAND with gravel and cobbles (GLACIAL TILL)", "g", (55, 100), (7, 11)),
    },
}


def density(kind, N):
    if kind == "g":
        return "very loose" if N < 4 else "loose" if N < 10 else "medium dense" if N < 30 else "dense" if N < 50 else "very dense"
    return "very soft" if N < 2 else "soft" if N < 4 else "medium stiff" if N < 8 else "stiff" if N < 15 else "very stiff" if N < 30 else "hard"


# borings: wall, station, offset (ft, + left of stationing / - right), termination depth, strata [(bottom depth, unit)],
# groundwater depth, perched water, refusal or rock coring, test notes
BORINGS = {
    "HV": [
        dict(id="B-1", wall="RW-1", sta=1100, off=12, depth=30, strata=[(0.5, "TS"), (12, "SM"), (30, "TILL")], gw=9.0),
        dict(id="B-2", wall="RW-1", sta=1300, off=12, depth=35, strata=[(5.5, "FILL"), (16, "SM"), (35, "TILL")], gw=8.0),
        dict(id="B-3", wall="RW-1", sta=1500, off=12, depth=25, strata=[(0.5, "TS"), (10, "SM"), (25, "TILL")], gw=10.0),
        dict(id="B-4", wall="RW-3", sta=4130, off=14, depth=22, strata=[(12, "SM"), (22, "TILL")], gw=6.5, refusal=22.0, el=106.0),
        dict(id="B-5", wall="RW-2", sta=2100, off=10, depth=30, strata=[(4, "FILL"), (14, "SM"), (30, "TILL")], gw=6.0),
        dict(id="B-6", wall="RW-2", sta=2300, off=10, depth=30, strata=[(7, "FILL"), (10, "OL"), (20, "SM"), (30, "TILL")], gw=7.0),
        dict(id="B-7", wall="RW-4", sta=3090, off=-8, depth=30, strata=[(3, "SM"), (9, "OL"), (20, "SM"), (30, "TILL")], gw=6.5),
        dict(id="B-8", wall="RW-5", sta=5050, off=-12, depth=25, strata=[(14, "SM"), (25, "TILL")], gw=10.0),
    ],
    "R23": [
        dict(id="B-1", wall="RW-11", sta=11080, off=14, depth=30, strata=[(4, "FILL"), (30, "TILL")], gw=14.0),
        dict(id="B-2", wall="RW-11", sta=11260, off=14, depth=35, strata=[(7, "FILL"), (35, "TILL")], gw=13.0),
        dict(id="B-3", wall="RW-11", sta=11440, off=14, depth=35, strata=[(9, "FILL"), (35, "TILL")], gw=12.5),
        dict(id="B-4", wall="RW-11", sta=11600, off=14, depth=30, strata=[(6, "FILL"), (30, "TILL")], gw=13.5),
        dict(id="B-5", wall="RW-12", sta=12080, off=-12, depth=25, strata=[(3, "FILL"), (25, "TILL")], gw=15.0),
        dict(id="B-6", wall="RW-12", sta=12340, off=-12, depth=30, strata=[(5, "FILL"), (30, "TILL")], gw=14.0),
        dict(id="B-7", wall="RW-13", sta=13020, off=-10, depth=28, strata=[(4, "FILL"), (18, "TILL"), (28, "ROCK")], gw=12.0,
             core=(18, 28, [(18, 23, 92, 64), (23, 28, 100, 78)])),
        dict(id="B-8", wall="RW-13", sta=13090, off=-10, depth=31, strata=[(5, "FILL"), (21, "TILL"), (31, "ROCK")], gw=12.5,
             core=(21, 31, [(21, 26, 88, 58), (26, 31, 97, 74)])),
        dict(id="B-9", wall="RW-13", sta=13160, off=-10, depth=34, strata=[(6, "FILL"), (24, "TILL"), (34, "ROCK")], gw=13.0,
             core=(24, 34, [(24, 29, 90, 61), (29, 34, 100, 82)])),
        dict(id="B-10", wall="RW-14", sta=14060, off=10, depth=20, strata=[(8, "FILL"), (20, "TILL")], gw=None),
        dict(id="B-11", wall="RW-14", sta=14190, off=10, depth=20, strata=[(6, "FILL"), (20, "TILL")], gw=None),
        dict(id="B-12", wall="RW-11", sta=11350, off=40, depth=40, strata=[(9, "FILL"), (40, "TILL")], gw=13.0),
    ],
    "LV": [
        dict(id="B-1", wall="RW-1", sta=1080, off=-12, depth=15, strata=[(0.8, "TS"), (15, "CL")], gw=None),
        dict(id="B-2", wall="RW-1", sta=1200, off=-12, depth=20, strata=[(1.0, "TS"), (20, "CL")], gw=4.0, perched=True),
        dict(id="B-3", wall="RW-1", sta=1330, off=-12, depth=15, strata=[(0.7, "TS"), (15, "CL")], gw=None),
        dict(id="B-4", wall="RW-2", sta=2100, off=10, depth=20, strata=[(0.9, "TS"), (20, "CL")], gw=None),
        dict(id="B-5", wall="RW-3", sta=3070, off=-10, depth=15, strata=[(1.0, "TS"), (15, "CL")], gw=6.0, perched=True),
        dict(id="B-6", wall="RW-3", sta=3000, off=60, depth=15, strata=[(0.8, "TS"), (15, "CL")], gw=None, xy=(530, 316), el=703.5),
    ],
    "RV": [
        dict(id="B-1", wall="RW-21", sta=2150, off=-10, depth=40, strata=[(3, "FILL"), (13, "AL"), (40, "TILL")], gw=6.0),
        dict(id="B-2", wall="RW-21", sta=2250, off=-10, depth=45, strata=[(2, "FILL"), (15, "AL"), (45, "TILL")], gw=5.5),
        dict(id="B-3", wall="RW-21", sta=2350, off=-10, depth=40, strata=[(3, "FILL"), (12, "AL"), (40, "TILL")], gw=6.0),
        dict(id="B-4", wall="RW-22", sta=2560, off=12, depth=35, strata=[(10, "AL"), (35, "TILL")], gw=7.5),
        dict(id="B-5", wall="RW-22", sta=2720, off=12, depth=50, strata=[(12, "AL"), (50, "TILL")], gw=8.0),
        dict(id="B-6", wall="RW-23", sta=3160, off=12, depth=30, strata=[(2, "FILL"), (11, "AL"), (30, "TILL")], gw=5.0, petroleum=True),
        dict(id="B-7", wall="RW-23", sta=3300, off=12, depth=30, strata=[(3, "FILL"), (9, "AL"), (30, "TILL")], gw=5.0, petroleum=True),
        dict(id="B-8", wall="RW-22", sta=2900, off=12, depth=35, strata=[(9, "AL"), (35, "TILL")], gw=7.0),
        dict(id="B-9", wall="RW-24", sta=3600, off=12, depth=30, strata=[(8, "AL"), (30, "TILL")], gw=6.5),
        dict(id="B-10", wall="RW-23", sta=3300, off=200, depth=30, strata=[(2, "FILL"), (10, "AL"), (30, "TILL")], gw=6.0, xy=(960, 610),
             el=36.5),
    ],
}

DRILL = {"HV": ("10/12/2026", "10/16/2026"), "R23": ("9/28/2026", "10/9/2026"), "LV": ("10/5/2026", "10/6/2026"), "RV": ("10/19/2026", "10/23/2026")}
DRILLER = {"HV": "Garden State Drilling (fictional)", "R23": "Ramapo Test Borings (fictional)", "LV": "Fox Valley Drilling (fictional)",
           "RV": "Cascade Subsurface (fictional)"}


def ground_el(P, b):
    if "el" in b:
        return b["el"]
    w = next(x for x in P["walls"] if x["id"] == b["wall"])
    tw, bw = interp(w["pts"], b["sta"], 1), interp(w["pts"], b["sta"], 2)
    behind = (b["off"] > 0) == (w["face"] == "right")           # on the retained side
    if w["cf"] == "CUT":
        g = tw - 0.5 if behind else (tw + bw) / 2 + 1.0
    else:
        g = bw + 0.5 if not behind else bw + 1.0
    if abs(b["off"]) >= 30:
        g = (tw + bw) / 2
    return round(g * 2) / 2


def samples(P, b):
    """SPT samples: 0, 2.5, 5, 7.5, 10 ft then every 5 ft, to the termination, refusal or top of rock."""
    rnd = random.Random(f"{P['key']}-{b['id']}")
    U = UNITS[P["key"]]
    top_rock = next((t for (bt, u), t in zip(b["strata"], [0] + [s[0] for s in b["strata"]]) if u == "ROCK"), None)
    stop = b.get("refusal") or top_rock or b["depth"]
    depths = [0, 2.5, 5, 7.5, 10]
    d = 15
    while d < stop:
        depths.append(d)
        d += 5
    out = []
    for i, d0 in enumerate(depths):
        if d0 >= stop - 0.4:
            break
        top = 0
        unit = None
        for bt, u in b["strata"]:
            if d0 < bt:
                unit = u
                break
            top = bt
        uscs, desc, kind, (n0, n1), (w0, w1) = U[unit]
        bt = next(x for x, u in b["strata"] if u == unit)
        frac = (d0 - top) / max(bt - top, 0.1)
        N = round(n0 + (n1 - n0) * (0.25 + 0.6 * frac) + rnd.uniform(-0.15, 0.15) * (n1 - n0))
        N = max(n0, min(n1, N))
        if b.get("refusal") and d0 + 2 >= b["refusal"]:
            N = 100
        if N >= 100 or (unit == "TILL" and N > 80 and rnd.random() < 0.5):
            a = rnd.randint(18, 32)
            inc = (a, "50/4\"") if rnd.random() < 0.6 else (a, rnd.randint(35, 45), "50/3\"")
            blows = "-".join(str(x) for x in inc)
            Ntxt = "50/4\"" if len(inc) == 2 else "100+"
            N = 100
            rec = rnd.randint(6, 12)
            length = 1.3 if len(inc) == 2 else 1.75
        else:
            a = max(1, round(N * rnd.uniform(0.25, 0.45)))
            b2 = max(1, round(N * rnd.uniform(0.38, 0.55)))
            c = max(1, N - b2)
            dd = max(1, round(c * rnd.uniform(0.95, 1.3)))
            blows = f"{a}-{b2}-{c}-{dd}"
            Ntxt = str(b2 + c)
            N = b2 + c
            rec = rnd.randint(10, 22)
            length = 2.0
        wc = round(rnd.uniform(w0, w1), 1)
        wet = b.get("gw") is not None and d0 >= b["gw"] - 0.5
        out.append(dict(no=f"S-{i + 1}", d0=d0, d1=round(d0 + length, 2), blows=blows, N=N, Ntxt=Ntxt, rec=rec, unit=unit, uscs=uscs,
                        desc=desc, kind=kind, dens=density(kind, N), w=wc, wet=wet))
    return out


def lab_results(P):
    """Laboratory testing on selected samples: moisture, fines, Atterberg limits, organic content, unconfined compression,
    gradation (for the curves) and corrosion series."""
    rnd = random.Random("lab-" + P["key"])
    rows, grad = [], []
    U = UNITS[P["key"]]
    for b in P["borings"]:
        for s in b["samples"]:
            pick = (s["d0"] in (2.5, 7.5, 15) and s["unit"] not in ("TS", "ROCK")) or (s["unit"] == "OL" and s["d0"] >= 5)
            if not pick or len(rows) > 26:
                continue
            r = dict(boring=b["id"], sample=s["no"], depth=f"{s['d0']:g}-{s['d1']:g}", unit=s["unit"], uscs=s["uscs"], w=s["w"])
            if s["kind"] == "g":
                fines = {"FILL": (14, 24), "SM": (18, 34), "TILL": (22, 36), "AL": (16, 30)}.get(s["unit"], (15, 30))
                r["fines"] = round(rnd.uniform(*fines))
                if len(grad) < 4 and rnd.random() < 0.6:
                    grad.append(dict(label=f"{b['id']} {s['no']}", unit=s["unit"], fines=r["fines"], gravel=round(rnd.uniform(8, 28))))
            else:
                if s["unit"] == "OL":
                    r["LL"], r["PL"] = round(rnd.uniform(55, 72)), round(rnd.uniform(34, 42))
                    r["OC"] = round(rnd.uniform(8, 15), 1)
                    r["fines"] = round(rnd.uniform(78, 92))
                else:
                    r["LL"], r["PL"] = round(rnd.uniform(32, 44)), round(rnd.uniform(16, 21))
                    r["fines"] = round(rnd.uniform(82, 96))
                    r["qu"] = round(rnd.uniform(3100, 4600), -1)
            rows.append(r)
    if not grad:
        for r in rows[:3]:
            grad.append(dict(label=f"{r['boring']} {r['sample']}", unit=r["unit"], fines=r["fines"], gravel=round(rnd.uniform(0, 6))))
    corr = {"HV": dict(pH=5.0, res=1500, so4=420, cl=180), "R23": dict(pH=6.8, res=4500, so4=60, cl=35),
            "LV": dict(pH=7.6, res=2900, so4=110, cl=40), "RV": dict(pH=6.1, res=2600, so4=150, cl=95)}[P["key"]]
    return dict(rows=rows, grad=grad, corr=corr)


INFIL = {"LV": [dict(id="I-1", near="B-6", at=(505, 304), depth=2.5, rate=0.05, area="P-4 guest parking",
                     method="double-ring infiltrometer (ASTM D3385)")],
         "RV": [dict(id="I-1", near="B-10", at=(935, 640), depth=3.0, rate=0.40, area="P-1 employee plaza",
                     method="small-scale pilot infiltration test")],
         "HV": [dict(id="I-1", near="B-7", at=(870, 690), depth=2.0, rate=0.10, area="P-3 break patio",
                     method="double-ring infiltrometer (ASTM D3385)")]}


def setup(P):
    P["borings"] = [dict(b) for b in BORINGS[P["key"]]]
    for b in P["borings"]:
        b["el"] = ground_el(P, b)
        b["samples"] = samples(P, b)
    P["lab"] = lab_results(P)
    P["infil"] = INFIL.get(P["key"], [])
    return P
