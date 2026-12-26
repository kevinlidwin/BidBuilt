"""How many of each usual part public buildings had -> app/data/usual_parts.json.

The building trades' calculators start from the floor area (outlets, lights, sprinklers, ducts), but parts that are counted one
by one start at zero, so a bid made from the area alone has no exit signs, no water closets and no sprinkler riser. Here are
the counts of such parts in seventeen published estimates of public buildings. The program turns them into a suggestion for a
building of another size (usualparts.py). Counts only: no price is taken from these estimates here.

A part is a field of a trade's calculator with one of:
  the counts          {job: count}; the suggestion is the count per square foot times the building's area
  ONE                 one for the whole building
  ("CODE", words)     as many as another line of the same bid
Run from anywhere:  python packaging/trades/build_usual_parts.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ONE = 1

# C, T, A ... : the letter the counts below use
JOBS = {
    "C": dict(name="police station", place="Caribou, Maine", sf=12200, types=["safety"], url="https://www.cariboumaine.org/wp-content/uploads/2025/08/2025-03-19-email-attachment-29-013-Caribou-Police-Station-Progress-Estimate-3-19-25-002.pdf"),
    "T": dict(name="public works building", place="Truro, Massachusetts", sf=21040, types=["garage"], url="https://www.truro-ma.gov/DocumentCenter/View/2688"),
    "A": dict(name="public works building", place="Acton, Massachusetts", sf=42530, types=["garage"], url="https://www.actonma.gov/DocumentCenter/View/10552"),
    "W": dict(name="community center gym", place="Madison, Wisconsin", sf=13100, types=["recreation"], url="https://www.cityofmadison.com/Business/PW/contracts/documents/9502%20REF%20DOC%204%20-%20Cost%20estimate.pdf"),
    "B": dict(name="middle school", place="Bristol, Connecticut", sf=134881, types=["school"], url="https://www.bristolct.gov/DocumentCenter/View/44409"),
    "J": dict(name="library", place="Amherst, Massachusetts", sf=62662, types=["school"], url="https://www.amherstindy.org/wp-content/uploads/2022/09/Jones-Library-Cost-Estimate-RLB.pdf"),
    "S": dict(name="middle school", place="Somerset, Massachusetts", sf=124200, types=["school"], url="https://www.somersetschools.org/documents/Building%20Committee/Somerset-Middle-School-60CD-Estimate-2.9.22.pdf"),
    "H": dict(name="elementary school", place="Wellesley, Massachusetts", sf=79039, types=["school"], url="https://www.wellesleyma.gov/DocumentCenter/View/29550"),
    "M": dict(name="elementary school", place="Amherst, Massachusetts", sf=105750, types=["school"], url="https://www.amherstma.gov/DocumentCenter/View/66161"),
    "V": dict(name="town hall", place="Westford, Massachusetts", sf=11728, types=["office"], url="https://westfordma.gov/DocumentCenter/View/903/Town-Hall-Cost-Estimate-PDF?bidId="),
    "O": dict(name="town hall", place="Stow, Massachusetts", sf=5833, types=["office"], url="https://www.stow-ma.gov/DocumentCenter/View/703/Construction-Document-Estimate-August-23-2021-PDF"),
    "K": dict(name="fire headquarters", place="Milton, Massachusetts", sf=19922, types=["safety"], url="https://www.miltonma.gov/DocumentCenter/View/7118/Construction-Phase-Budget-Estimates-20210217pdf"),
    "P": dict(name="public safety building", place="Somerville, Massachusetts", sf=79120, types=["safety"], url="https://s3.amazonaws.com/somervillema-live/s3fs-public/PMC%20SPSB%20SD%20Estimate%2009.08.21.pdf"),
    "L": dict(name="light and public works building", place="Hull, Massachusetts", sf=35653, types=["garage"], url="https://www.town.hull.ma.us/DocumentCenter/View/3006/06262026-Hull-MA-MLP-and-DPW-SD-Estimate"),
    "N": dict(name="senior center", place="Norton, Massachusetts", sf=10825, types=["recreation"], url="https://www.nortonma.gov/DocumentCenter/View/758/Norton-Community-Center-Estimate-PDF"),
    "G": dict(name="medical office building", place="Townshend, Vermont", sf=21120, types=["health"], url="https://gmcboard.vermont.gov/sites/gmcb/files/documents/Binder1.pdf"),
    "R": dict(name="health crisis center", place="Linn County, Oregon", sf=5822, types=["health"], url="https://www.linncountyor.gov/sites/g/files/vyhlif14341/files/media/health-administration/file/41516/2024.11.22_2425.lcw_-_schematic_design_packet_1.pdf"),
}
# types of construction that get suggestions: those of the jobs above, and others whose buildings hold the same parts
TYPES = ["safety", "garage", "recreation", "school", "office", "health", "lab"]

PARTS = {
    "21-fire": {"fp_riser": ONE, "fp_fdc": ONE, "fp_bfp": ONE, "fp_main": dict(A=1200, B=4000), "fp_itc": ONE, "fp_signs": ONE, "fp_spares": ONE, "fp_test": ONE, "fp_flowtest": ONE},
    "22-plumbing": {"pl_wc": dict(C=10, T=10, A=8, W=7, B=35, J=15, S=50, H=28, M=34, V=4, O=5, K=9, P=34, L=10, N=6, G=6, R=6), "pl_urinal": dict(C=0, T=2, A=2, W=0, B=9, J=1, S=10, H=2, M=8, V=0, O=0, K=0, P=2, L=4, N=2, G=0, R=0), "pl_lav": dict(C=10, T=10, A=8, W=7, B=25, J=15, S=51, H=21, M=37, V=4, O=4, K=9, P=32, L=10, N=6, G=6, R=7), "pl_sink": dict(C=2, T=3, A=4, W=1, B=34, J=4, V=2, O=1, K=3, P=12, L=4, N=3),
                    "pl_shower": dict(C=3, T=4, A=3, W=1, B=2, J=0, S=4, H=1, M=0, V=0, O=0, K=8, P=18, L=5, N=0, G=0, R=1), "pl_mop": dict(C=2, T=2, A=1, J=3, S=6, H=2, M=4, V=2, O=1, K=2, P=5, L=5, N=1, G=1, R=1), "pl_df": dict(C=1, T=1, A=1, W=2, B=7, J=3, S=8, H=3, M=4, V=2, O=0, K=2, P=1, L=2, N=0, G=2, R=0),
                    "pl_fd": dict(C=10, T=9, A=23, W=8, S=33, H=10, M=35, O=2, K=12, P=35, L=16, N=2, G=3, R=2), "pl_primer": dict(T=6, A=9, S=9, O=1, P=27, L=8, N=1, R=2), "pl_co": dict(T=1, A=12, W=14, H=25, M=32, K=8, L=24, G=3), "pl_vtr": dict(T=12, A=24, G=1),
                    "pl_hb": dict(C=3, T=9, A=8, W=2, J=10, S=8, H=4, M=10, O=3, K=19, P=15, L=16, N=2, G=4), "pl_wh_comm": ONE, "pl_recirc": ONE, "pl_mixvalve": ONE, "pl_exptank": ONE, "pl_bfp": ONE, "pl_meter": ONE, "pl_test": ONE, "pl_permit": ONE},
    "23-hvac": {"hv_curb": ("HV-RTU", "one for each rooftop unit"), "hv_startup": ("HV-RTU", "one for each rooftop unit"), "hv_ddc": ("HV-RTU", "one for each rooftop unit"), "hv_ef": dict(T=12, A=8, W=3, G=4), "hv_uh": dict(C=2, T=9, A=0, W=2, G=6), "hv_permit": ONE, "hv_closeout": ONE},
    "26-electrical": {"lt_exit": dict(C=18, T=14, W=11, S=81, H=26, M=37, V=8, O=9, G=32, R=8), "lt_em": dict(C=32, T=42, W=17, V=34, O=37, G=0, R=18), "lt_wallpack": dict(C=4, T=18, W=2, S=4, H=9, M=1, G=4), "lt_pole": dict(C=8, T=9, A=7, S=59, M=61, K=8, L=6, G=4), "el_occ": dict(C=52, T=43, W=14, S=333, V=34, R=40), "el_gfci": dict(C=42, T=26, W=10, S=193, H=116, M=91, V=12, O=15, K=27, G=31, R=10),
                      "el_floorbox": dict(C=4, T=8, W=0, S=15, H=9, M=10, V=0, O=4, K=1, G=0, R=0), "el_swbd": dict(C=600, T=1000, A=800, S=3000, H=1200, M=4000, V=800, O=200, K=1000, P=2000), "el_feed200": dict(C=400, T=200, S=6730, H=750, V=220, O=70, K=200), "el_feeder": dict(T=830, S=3530, H=815, V=0, O=70), "el_xfmr": dict(C=0, T=7, A=3, S=12, H=2, G=0), "el_disc": dict(T=35, S=16, G=15),
                      "el_ground": ONE, "el_spd": ONE, "el_testing": ONE, "el_permit": ONE},
    "27-communications": {"com_panel": ("DATA-RACK", "one for each rack"), "com_entrance": ONE, "com_ground": ONE, "com_sleeve": dict(T=10, S=20), "pa_speaker": dict(T=2, W=13), "com_dwg": ONE},
    "28-security": {"fa_panel": ONE, "fa_annun": ONE, "exits": dict(C=6, T=12, W=2, H=12, M=16, V=8, K=9, G=9, R=4), "fa_duct": dict(W=2, S=1, H=5, M=23, K=4, G=3), "fa_design": ONE, "doors_n": dict(C=20, T=13, S=27, H=18, M=16, K=13, G=11, R=23), "cams_n": dict(C=19, T=12, W=5, S=130, H=20, M=35, K=7, G=5), "sec_extcam": dict(C=3, T=8, W=0, S=69, H=7, M=26, K=9),
                    "sec_contact": dict(C=18, T=27, S=96, H=31, M=20, K=12), "sec_head": ONE},
}
# parts that go with one kind of building: the drains and emergency showers of vehicle bays, and the generators of stations and public works yards
_BAYS = {"22-plumbing": {"pl_trenchdr": dict(C=48, T=33, A=200, K=110, P=90, L=360), "pl_emshower": dict(C=1, T=1, A=1, K=0, P=1, L=2)}}
# a school's generator (its emergency lights run from it, so no lights with batteries: the zeros), classroom sinks and low-voltage systems.
# A part named here and above takes the counts from here.
_SCHOOL = {
    "22-plumbing": {"pl_sink": dict(B=34, J=4, S=100, H=55, M=81), "pl_frosthyd": dict(S=11, H=4, M=4), "pl_emshower": dict(S=7, H=0, M=1), "pl_grease": ONE},
    "26-electrical": {"lt_em": dict(S=0, H=0, M=0), "el_gen": dict(S=700, H=400, M=600), "el_ats100": ONE, "el_ats800": ONE, "el_xfmr75": dict(S=5, H=3), "el_xfmr112": dict(S=3, H=1), "el_dimmer": dict(S=247), "el_study": ONE,
                      "el_homerun": dict(S=42, H=40, M=59), "el_cordreel": dict(S=20, H=6), "el_conn_sm": dict(S=57, H=109), "el_conn_md": dict(S=33, H=18)},
    "27-communications": {"pa_headend": ONE, "pa_speaker": dict(H=178, M=81), "com_clock": dict(H=55, M=86), "com_tv": dict(H=113, M=139), "av_voicelift": dict(S=47, H=54, M=55), "av_bigroom": dict(H=3, M=3), "com_intercom": dict(S=8, H=10)},
    "28-security": {"fa_erces": dict(S=124200, H=79039, M=105750), "fa_refuge": ONE, "fa_module": dict(S=50, H=30, M=23), "fa_doorhold": dict(H=20, M=20), "fa_nac": dict(S=1, H=2, M=7),
                    "sec_motion": dict(S=70, H=31, M=48), "sec_intpanel": ONE, "sec_panic": dict(S=11, H=3)},
}
# the many small motors of an office's heating and cooling, each with its own circuit
_OFFICE = {"26-electrical": {"el_conn_sm": dict(V=46, O=53)}, "28-security": {"fa_module": dict(O=6)}}
# a clinic has a sink in each exam room. The Vermont building's generator and main switchboard serve the hospital beside it, so they are not counted.
_HEALTH = {"22-plumbing": {"pl_sink": dict(G=26), "pl_eyewash": dict(G=4), "pl_clinsink": dict(G=2)}, "23-hvac": {"hv_firedamp": dict(G=11), "hv_fsd": dict(G=5)},
           "26-electrical": {"el_conn_sm": dict(G=17), "el_conn_md": dict(G=5)}, "28-security": {"fa_module": dict(R=2)}}
ONLY = {"safety": {"26-electrical": {"el_gen": dict(C=150, K=180, P=750), "el_ats400": ONE}, "28-security": {"fa_module": dict(K=18)}, **_BAYS},
        "garage": {"26-electrical": {"el_gen": dict(T=400, L=350), "el_ats400": ONE}, **_BAYS}, "school": _SCHOOL, "office": _OFFICE, "health": _HEALTH}
# parts along the outside walls and at the outside doors: they grow with the building's outline (the square root of its area)
EDGE = {"doors_n", "cams_n", "sec_extcam", "sec_contact", "lt_wallpack", "lt_pole", "pl_hb"}


def main():
    T = {t["id"]: {d["key"]: d for d in t["form"]["drivers"]} for t in json.load(open(os.path.join(ROOT, "app", "data", "trades.json"), encoding="utf-8"))}
    parts = []
    for tid, rows in PARTS.items():
        own = {key: [ty for ty in TYPES if key in ONLY.get(ty, {}).get(tid, {})] for key in rows}
        for types, more in [(None, rows)] + [([ty], m[tid]) for ty, m in ONLY.items() if tid in m]:
            for key, v in more.items():
                assert key in T[tid] and not T[tid][key]["default"], (tid, key)
                assert not isinstance(v, dict) or set(v) <= set(JOBS), (tid, key)
                only = types or (own[key] and [ty for ty in TYPES if ty not in own[key]])
                parts.append({"trade": tid, "key": key, **({"types": only} if only else {}), **({"edge": True} if key in EDGE else {}),
                              **({"same": v[0], "why": v[1]} if isinstance(v, tuple) else {"counts": v} if isinstance(v, dict) else {"one": True})})
    with open(os.path.join(ROOT, "app", "data", "usual_parts.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"types": TYPES, "jobs": JOBS, "parts": parts}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"{len(parts)} usual parts in {len(PARTS)} trades, from {len(JOBS)} buildings")


if __name__ == "__main__":
    main()
