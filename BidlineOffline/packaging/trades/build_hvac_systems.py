"""What other heating and cooling systems than rooftop units are made of -> app/data/hvac_systems.json.

The HVAC calculator starts every building with packaged rooftop units. Schools, stations and libraries often get boilers and
a chiller, variable refrigerant or ground source heat pumps instead. Here are the counts of the main parts of such systems in
published estimates of public buildings. The program scales them to the building's area (hvacsystem.py). Counts only: no price
is taken from these estimates here.

A part is a field of the HVAC calculator with one of:
  {job: count}                 the suggestion is the count per square foot times the building's area
  a number                     the same in a building of any size
  (field, n, words)            one for every n of another part of the same system
  (None, sf, words)            one for every so many SF of floor
  SIZES                        "hv_boiler": boilers of one size, two or more, for the heat the counts ask for
A system with "keep" leaves the calculator's rooftop units in and only adds to them; the others take them out.
LOAD lists the parts that follow the cooling load: they also grow when the window's area per ton of cooling is smaller.
Run from anywhere:  python packaging/trades/build_hvac_systems.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JOBS = {
    "S": dict(name="middle school", place="Somerset, Massachusetts", sf=124200, types=["school"], url="https://www.somersetschools.org/documents/Building%20Committee/Somerset-Middle-School-60CD-Estimate-2.9.22.pdf"),
    "I": dict(name="elementary school", place="Ipswich, Massachusetts", sf=127958, types=["school"], url="https://ipswichma.gov/DocumentCenter/View/10325/IPSWICH--ELEM-SCHOOL-SCHEM-2-15-18?bidId="),
    "W": dict(name="elementary school", place="Wellesley, Massachusetts", sf=79039, types=["school"], url="https://www.wellesleyma.gov/DocumentCenter/View/29550"),
    "H": dict(name="elementary school", place="Amherst, Massachusetts", sf=105750, types=["school"], url="https://www.amherstma.gov/DocumentCenter/View/66161"),
    "T": dict(name="public works building", place="Truro, Massachusetts", sf=21040, types=["garage"], url="https://www.truro-ma.gov/DocumentCenter/View/2688"),
    "A": dict(name="public works building", place="Acton, Massachusetts", sf=42530, types=["garage"], url="https://www.actonma.gov/DocumentCenter/View/10552"),
    "G": dict(name="medical office building", place="Townshend, Vermont", sf=21120, types=["health"], url="https://gmcboard.vermont.gov/sites/gmcb/files/documents/Binder1.pdf"),
}
TYPES = ["school", "office", "health", "lab", "safety", "recreation", "garage", "hotel"]
LOAD = {"hv_boiler", "hv_chiller", "hv_ahu", "hv_vrf", "hv_wshp", "hv_gloop"}
OWNER = "one for each unit, its controls not in the controls contractor's bid"
# the calculator's boilers by size in MBH; one price per MBH does not fit small and large ones
SIZES = {"hv_boiler": {"hv_boiler200": 200, "hv_boiler500": 500, "hv_boiler1000": 1000, "hv_boiler2000": 2000}}
FLUSH = (None, 10000, "one for every 10,000 SF")

SYSTEMS = [
    dict(id="rooftop", label="Rooftop units", what="Packaged units with gas heat and cooling. The calculator's own starting point.", mark=[], parts={}),
    dict(id="reheat", label="Rooftop units, boilers and VAV boxes", what="The rooftop units stay, with a box for each room or two that sets its air, and boilers whose hot water warms the air at the box.",
         mark=["hv_vavrh", "hv_coilhook"], keep=True,
         parts={"hv_boiler": dict(G=1950), "hv_vavrh": dict(G=27), "hv_pump": 5, "hv_coilhook": ("hv_vavrh", 1, "one for each box"), "hv_cu1": dict(G=1340), "hv_stl2": dict(G=630), "hv_stl4": dict(G=220),
                "hv_pipeins": dict(G=1970), "hv_pipeins4": dict(G=220), "hv_uh": dict(G=6), "hv_minisplit": dict(G=3), "hv_airsep": 1, "hv_exptank35": 1, "hv_flush": FLUSH,
                "hv_ddc": dict(G=32), "hv_waterbal": dict(G=33), "hv_startup": dict(G=8)}),
    dict(id="boiler", label="Boilers, chiller and air handlers", what="Condensing boilers and an air-cooled chiller outdoors, water piped to air handlers, and boxes with heating coils in the ducts.",
         mark=["hv_chiller", "hv_vavrh"],
         parts={"hv_boiler": dict(S=5000), "hv_chiller": dict(S=239), "hv_ahu": dict(S=97400), "hv_vavrh": dict(S=120), "hv_pump": 6, "hv_coilhook": dict(S=26),
                "hv_cu1": dict(S=10571), "hv_stl2": dict(S=2426), "hv_stl4": dict(S=2261), "hv_stl6": dict(S=211),
                "hv_pipeins": dict(S=12623), "hv_pipeins4": dict(S=2635), "hv_pipeins8": dict(S=211),
                "hv_convector": dict(S=41), "hv_uh": dict(S=4), "hv_minisplit": dict(S=18), "hv_airsep": 2, "hv_exptank35": 2, "hv_glycolfeed": 2, "hv_flush": FLUSH,
                "hv_ddc": dict(S=136), "hv_waterbal": dict(S=126), "hv_startup": dict(S=16)}),
    dict(id="fancoil", label="Boilers, chiller and fan coil units", what="Boilers and an air-cooled chiller, water piped to a fan coil unit in each room, and a separate unit for fresh air.",
         mark=["hv_chiller", "hv_fcu"],
         parts={"hv_boiler": dict(I=6000), "hv_chiller": dict(I=375), "hv_fcu": ("hv_chiller", 2, "one for two tons of cooling"), "hv_doas": dict(I=15000), "hv_ahu": dict(I=18000), "hv_pump": 10,
                "hv_pipe": dict(H=26588), "hv_cond": dict(W=2580), "hv_convector": dict(I=6), "hv_uh": dict(I=8), "hv_airsep": 2, "hv_exptank35": 2, "hv_glycolfeed": 1, "hv_flush": FLUSH,
                "hv_ddc": ("hv_fcu", 1, OWNER), "hv_waterbal": ("hv_fcu", 1, "one for each fan coil unit"), "hv_startup": ("hv_fcu", 1, "one for each fan coil unit")}),
    dict(id="vrf", label="Variable refrigerant system", what="Heat pumps outdoors with small refrigerant pipes to many indoor units, and a separate unit for fresh air.",
         mark=["hv_vrf"],
         parts={"hv_vrf": dict(W=110), "hv_refrig": dict(W=11880), "hv_doas": dict(W=20000), "hv_ahu": dict(W=18500), "hv_vav": dict(W=80), "hv_cond": dict(W=2580), "hv_condpump": dict(W=86),
                "hv_minisplit": dict(W=8), "hv_uh": dict(W=4), "hv_ddc": dict(W=84), "hv_startup": dict(W=90)}),
    dict(id="ground", label="Ground source heat pumps", what="Wells and a water loop to a heat pump in each zone, and a separate unit for fresh air.",
         mark=["hv_gloop"],
         parts={"hv_wshp": dict(T=60, A=125, H=280), "hv_gloop": dict(T=60, A=125, H=280), "hv_geotest": 1, "hv_geomanif": ("hv_gloop", 40, "one for about ten wells of four tons"),
                "hv_geoflush": ("hv_gloop", 4, "one for each well of about four tons"), "hv_doas": dict(T=7525, A=10590, H=24000), "hv_pump": 8, "hv_pipe": dict(T=3360, A=3200, H=26588), "hv_cond": dict(T=300, A=240),
                "hv_airsep": 2, "hv_exptank35": 2, "hv_buffer": 1, "hv_glycolfeed": 1, "hv_flush": FLUSH,
                "hv_ddc": ("hv_wshp", 3, "one for each heat pump of about three tons"), "hv_waterbal": ("hv_wshp", 3, "one for each heat pump of about three tons"),
                "hv_startup": ("hv_wshp", 3, "one for each heat pump of about three tons")}),
]


def main():
    form = next(t for t in json.load(open(os.path.join(ROOT, "app", "data", "trades.json"), encoding="utf-8")) if t["id"] == "23-hvac")["form"]
    D, out = {d["key"]: d for d in form["drivers"]}, []
    assert not D["other_pct"]["default"]
    for s in SYSTEMS:
        parts = []
        assert set(s["mark"]) <= set(s["parts"]), s["id"]
        for key, v in s["parts"].items():
            assert all(k in D and not D[k]["default"] for k in SIZES.get(key, [key])), (s["id"], key)
            if isinstance(v, dict):
                assert set(v) <= set(JOBS), (s["id"], key)
                r = {"counts": v, **({"load": True} if key in LOAD else {}), **({"sizes": SIZES[key]} if key in SIZES else {})}
            elif isinstance(v, tuple):
                assert v[0] is None or v[0] in [p["key"] for p in parts], (s["id"], key)      # the part it follows comes first
                r = {"of": v[0], "each": v[1], "why": v[2]}
            else:
                r = {"flat": v}
            parts.append({"key": key, **r})
        out.append({**s, "parts": parts})
    with open(os.path.join(ROOT, "app", "data", "hvac_systems.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"types": TYPES, "load": form["types"]["school"]["sf_per_ton"], "jobs": JOBS, "systems": out}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"{len(out)} heating and cooling systems, {sum(len(s['parts']) for s in out)} parts, from {len(JOBS)} buildings")


if __name__ == "__main__":
    main()
