"""Adds the highway-agency soldier pile wall option (section 107) to the wall estimate, in template.xlsx and model.js together.
Run once, after add_systems.py. A wall switched to "Yes" in Wall Schedule column S carries what a state highway agency's
soldier pile wall price covers and a private wall usually does not: the contractor's sealed design, galvanized piles, stud
connectors, No. 57 stone behind the face and under it, the cut in front of the wall, and heavier or closer piles on tall walls.
With the switch off (blank or No) every quantity and price is what it was.

Prices and sizes are starter assumptions: galvanizing $800 a ton (between the galvanizers' association's 2020 figure and an
Iowa DOT research report's 2018 one), design $3.00 per SF and studs $5.00 each (no public price found)."""
import re, sys
from lxml import etree
import add_systems as A

Q, WCOL, ECOL, letters = A.Q, A.WCOL, A.ECOL, A.letters


def main():
    b = A.Book()
    if "TK_SUBDAYS" not in b.model["names"]:
        sys.exit("Run add_systems.py first.")
    if "AG_FaceW" in b.model["names"]:
        sys.exit("The wall estimate already has the agency option.")
    p = b.put

    # ---- Wall Schedule: the switch
    W = "Wall Schedule"
    p(W, "S4", None, like="R4")
    p(W, "S5", "Highway-agency soldier pile wall? (Yes adds design, galvanizing, stone, face cut)", like="P5")
    for r in range(6, 14):
        p(W, f"S{r}", None, like=f"P{r}", typed=True)
    b.model["sheets"][b.si[W]]["cols"].append(96)
    t = b.tree(W)[0]
    etree.SubElement(t.find(Q + "cols"), Q + "col", width="13", customWidth="1", min="19", max="19")
    dvs = t.find(Q + "dataValidations")
    yn = next(d for d in dvs if d.get("sqref") == "P6:P13")
    new = etree.fromstring(etree.tostring(yn)); new.set("sqref", "S6:S13"); dvs.append(new); dvs.set("count", str(len(dvs)))
    src = next(d[5] for d in b.model["dv"] if d[0] == b.si[W] and d[2] == 16)
    b.model["dv"].append([b.si[W], 6, 19, 13, 19, list(src)])

    # ---- Takeoff: sizes and quantities
    T = "Takeoff"
    p(T, "P137", "Highway-agency soldier pile wall (assumptions)", like="P132")
    for r, n, label, v, u in ((138, "AG_TallH", "Height above which piles stand closer", 14, "ft"), (139, "AG_TallSp", "Pile spacing above that height", 6, "ft"),
                              (140, "AG_HeavyH", "Height above which the heaviest section is used", 18, "ft"), (141, "AG_HeavyW", "Heaviest section weight (HP14x117)", 117, "lb/ft"),
                              (142, "AG_StudPerFt", "Stud connectors per ft of exposed pile", 2, "EA/ft"), (143, "AG_StoneT", "No. 57 stone behind the face, thickness", 1, "ft"),
                              (144, "AG_FaceW", "Cut in front of the wall carried in the wall price, width", 6, "ft")):
        p(T, f"P{r}", label, like="P133"); p(T, f"Q{r}", v, like="Q134", typed=True); p(T, f"R{r}", u, like="R133")
        b.name(n, T, f"Q{r}")
    p(T, "B139", "Highway-agency soldier pile wall - quantities (switch on Wall Schedule column S)", like="B131")
    for c in "CDEFGHIJKLM":
        p(T, f"{c}139", None, like=f"{c}131")
    rows = [(140, "F_AG", "Agency soldier pile wall", "flag", "=#16*IF('Wall Schedule'!S@=\"Yes\",1,0)", 132, None),
            (141, "Q_AG_FACE", "Face under the contractor's design", "SF", "=#140*#8*#9", 134, "M"),
            (142, "Q_AG_GALV", "Soldier pile steel to galvanize", "TON", "=#140*#73", 129, "M129"),
            (143, "Q_AG_STUD", "Stud connectors on piles", "EA", "=#140*#70*ROUNDUP(#9*AG_StudPerFt,0)", 134, "M"),
            (144, "Q_AG_STONE", "No. 57 stone behind the face and in the leveling pad", "CY", "=#140*#8*(#9*AG_StoneT+1)/27", 134, "M")]
    for r, code, label, unit, f, like, tot in rows:
        for c, v in (("B", code), ("C", label), ("D", unit)):
            p(T, c + str(r), v, like=f"{c}{like}")
        for i, c in enumerate(WCOL):
            p(T, c + str(r), f.replace("#", c).replace("@", str(6 + i)), like=f"{c}{like}")
        if tot:
            p(T, f"M{r}", f"=SUM(E{r}:L{r})", like="M129" if tot == "M129" else "M134")
    for c in WCOL:
        def swap(r, old, new):
            t = b.text(T, f"{c}{r}")
            assert t.count(old) == 1, (c, r, t)
            p(T, f"{c}{r}", t.replace(old, new))
        swap(70, "SPL_Spacing", f"IF({c}140*IF({c}9>AG_TallH,1,0)=1,AG_TallSp,SPL_Spacing)")
        swap(72, "SPL_W2,SPL_W3))", f"SPL_W2,IF({c}140*IF({c}9>AG_HeavyH,1,0)=1,AG_HeavyW,SPL_W3)))")
        swap(87, "*SPL_FaceW/27", f"*IF({c}140=1,MAX(SPL_FaceW,AG_FaceW),SPL_FaceW)/27")

    # ---- Materials B: three starter prices
    M = "Materials"
    b.move(M, "B66", "B69")
    note = "Starter price, an assumption. Replace with a quote"
    for r, code, item, unit, price, k in (
            (65, "S-GALV", "Hot-dip galvanizing of soldier piles (at the galvanizer, incl. handling)", "TON", 800, "Between $540 (galvanizers' association, 2020) and $1,030 a ton (Iowa DOT research, 2018). " + note),
            (66, "S-STUD", "Welded stud shear connectors on soldier piles", "EA", 5, "No public price found. " + note),
            (67, "S-WDSN", "Soldier pile wall design by the contractor's engineer, sealed, with submittals & survey", "SF", 3, "Per SF of face. No public price found. " + note)):
        for c, v in (("B", code), ("C", item), ("D", unit), ("E", price), ("F", "Material"), ("G", b.text(M, "G62").replace("62", str(r))),
                     ("H", b.text(M, "H62")), ("J", b.text(M, "J62").replace("62", str(r))), ("K", k)):
            p(M, f"{c}{r}", v, like=f"{c}62", typed=c in "BCDEF")
    b.name("Sub_Code", M, "B48", "B67"); b.name("Sub_Net", M, "J48", "J67")
    b.stretch(M, "F48:F64", "F48:F67", [48, 6, 64, 6], [48, 6, 67, 6])
    for d in b.model["dv"]:
        if d[5] == [b.si[M], 48, 2, 64, 2]:
            d[5] = [b.si[M], 48, 2, 67, 2]

    # ---- Estimate: four lines
    Es = "Estimate"
    for r, code, csi, item, unit, row, prod, mat, y, sub in (
            (139, "E88", "01 33 00", "Agency wall: soldier pile wall design, sealed, with submittals (subcontract)", "SF", 141, None, None, None, "S-WDSN"),
            (140, "E89", "05 05 13", "Agency wall: hot-dip galvanize soldier piles", "TON", 142, None, None, None, "S-GALV"),
            (141, "E90", "05 05 23", "Agency wall: stud shear connectors on piles", "EA", 143, None, None, None, "S-STUD"),
            (142, "E91", "31 23 23", "Agency wall: No. 57 stone behind the face & leveling pad", "CY", 144, "DR-01", "M-STN57", 1.4, None)):
        for c in range(2, 36):
            a = letters(c)
            f = b.text(Es, f"{a}63")
            if f is not None and f.startswith("="):
                f = f"=Takeoff!{WCOL[ECOL.index(a)]}{row}" if a in ECOL else re.sub(r"(?<![\d$])63\b", str(r), f)
            f = {"B": code, "C": csi, "D": item, "E": "SP", "F": "Soldier pile & lagging", "G": unit, "R": prod, "X": mat, "Y": y, "AA": sub}.get(a, f)
            p(Es, f"{a}{r}", f, like=f"{a}63", typed=a in ("R", "X", "Y", "AA"))
    for n, v in list(b.model["names"].items()):
        if v[0] == b.si[Es] and v[1] == 8 and v[3] == 138:
            b.name(n, Es, f"{letters(v[2])}8", f"{letters(v[2])}142")
    for c in ("AC", "AD", "AE", "AF", "AG", "AH", "AI"):
        f = b.text(Es, f"{c}102"); assert f.endswith(f"SUM({c}136:{c}138)"), f
        p(Es, f"{c}102", f.replace(f"{c}136:{c}138", f"{c}136:{c}142"))
    for c in ECOL:
        for r in (106, 107, 108, 109, 111, 112, 115):
            f = b.text(Es, f"{c}{r}"); assert "$136:" in f and "$138" in f, f
            p(Es, f"{c}{r}", re.sub(r"\$136:(\$?[A-Z]+)\$138", r"$136:\1$142", f))
    p(Es, "B135", "Soil nail, sheet pile, precast face & agency soldier pile lines (in the direct cost above; cost group: soldier pile & lagging)")

    # ---- where the money shows
    C = "Scope Checklist"
    p(C, "G109", b.text(C, "G109") + "+Estimate!$AG$139+Estimate!$AG$140+Estimate!$AG$141+Estimate!$AG$142")
    p(C, "D109", "Soldier piles furnished & set; shaft concrete (agency walls: design, galvanizing, studs & stone too)")
    p("Bid Summary", "I59", b.text("Bid Summary", "I59") + "; North Carolina averaged $273 per pay SF in 2023-2025 for its agency wall, which includes design, galvanized piles, panels, stone and excavation (switch: Wall Schedule column S)")
    p("Model Checks", "D15", '=COUNTIF(Takeoff!E6:L144,"<0")')
    p("Cover", "D30", b.text("Cover", "D30").replace("87-line", "91-line"))

    n = b.recompile(); b.reorder(); b.save()
    print(f"{n} formulas follow the longer lists; {len(b.model['order'])} formulas in all")


if __name__ == "__main__":
    main()
