"""A sheet of notes for the people who must review a generated house set: the structural engineer and whoever checks the
energy code. It lists what BidLine drew, the few load figures that the residential code fixes for every house, and blanks for
everything that depends on the town, the soil and the code edition. Nothing on it is a design."""
BLANK = "________"

LOADS = [("Rooms other than sleeping rooms, live load", "40 psf", "IRC Table R301.5"),
         ("Sleeping rooms, live load", "30 psf", "IRC Table R301.5"),
         ("Stairs, live load", "40 psf", "IRC Table R301.5"),
         ("Attic with limited storage, live load", "20 psf", "IRC Table R301.5"),
         ("Attic without storage, live load", "10 psf", "IRC Table R301.5"),
         ("Decks and balconies, live load", "40 psf", "IRC Table R301.5"),
         ("Guards and handrails, load at any point", "200 lb", "IRC Table R301.5"),
         ("Roof snow load", BLANK + " psf", "the town's table"),
         ("Wind speed and exposure", BLANK, "the town's table"),
         ("Seismic design category", BLANK, "the town's table"),
         ("Frost depth", BLANK + " in", "the town's table"),
         ("Soil bearing", BLANK + " psf", "soils report, or the code's value for the soil found")]

LOADS_OTHER = [("Offices, live load", "50 psf", "IBC Table 1607.1"),
               ("Lobbies and first-floor corridors, live load", "100 psf", "IBC Table 1607.1"),
               ("Corridors above the first floor, live load", "80 psf", "IBC Table 1607.1"),
               ("Stairs and exits, live load", "100 psf", "IBC Table 1607.1"),
               ("Stores, first floor, live load", "100 psf", "IBC Table 1607.1"),
               ("Storage, light, live load", "125 psf", "IBC Table 1607.1"),
               ("Storage, heavy, live load", "250 psf", "IBC Table 1607.1"),
               ("Roof, ordinary flat, live load", "20 psf", "IBC Table 1607.1"),
               ("Use of each floor, for the rows above", BLANK, "the designer"),
               ("Partition allowance, equipment and rooftop unit weights", BLANK, "the engineer"),
               *LOADS[7:]]

# by what the rooms are, as drawexit.kind_of reads their names
LOADS_USE = {"sleep": [("Guest rooms and the halls that serve them, live load", "40 psf", "IBC Table 1607.1"), ("Public rooms of a hotel, live load", "100 psf", "IBC Table 1607.1")],
             "chairs": [("Assembly, seats that move, live load", "100 psf", "IBC Table 1607.1"), ("Assembly, seats fixed to the floor, live load", "60 psf", "IBC Table 1607.1")],
             "class": [("Classrooms, live load", "40 psf", "IBC Table 1607.1")]}


def loads(B):
    """The load rows for a building that is not a house: those of its own rooms first, without the store and storage rows it has no use for."""
    import drawexit
    kinds = [drawexit.kind_of(e.get("name")) for e in B.m["els"] if e["kind"] == "room"]
    own = [q for k, rows in LOADS_USE.items() if k in kinds for q in rows]
    if not own:
        return LOADS_OTHER
    if any(r["kind"] == "floor" and "deck" in B.T[r["type"]]["name"].lower() and r["z"][0] > B.base + 3 for r in B.R.values()):
        own.append(("Walkways and balconies, live load", BLANK, "the engineer, from the rooms they serve"))
    skip = [w for k, w in (("sales", "Stores"), ("back", "Storage, light"), ("warehouse", "Storage, heavy")) if k not in kinds]
    return own + [q for q in LOADS_OTHER if not q[0].startswith(tuple(skip) or ("-",))]


STRUCT_OTHER = ["The engineer of record sizes every footing, wall, column, beam, joist, deck, slab and connection. The sizes on the S sheets are placeholders for pricing and layout; no load was calculated.",
                "Footings bear on undisturbed soil or engineered fill, below the frost depth above. A soils report sets the bearing value and the slab's base.",
                "Concrete strength, reinforcing, joints and curing by the engineer. Masonry strength, grout, reinforcing and control joints by the engineer.",
                "Structural steel, joists and deck are detailed by the fabricator from the engineer's drawings; their shop drawings are reviewed before fabrication.",
                "Wind and seismic bracing (frames, shear walls, deck as a diaphragm) is not drawn in this set.",
                "Rooftop units, openings in the deck and loads hung from the structure are framed and checked by the engineer.",
                "Special inspections and testing as the code asks for this building."]

STRUCT = ["The engineer of record sizes every footing, wall, beam, header, column, joist, truss and connection. The sizes on the S sheets are placeholders for pricing and layout; no load was calculated.",
          "Footings bear on undisturbed soil or engineered fill, below the frost depth above, and step where the ground slopes.",
          "Concrete strength, air content and reinforcing by the engineer, not less than the code asks for the weather here. No concrete on frozen ground.",
          "Anchor the sill plate to the foundation with bolts or straps of the size and spacing the engineer gives. Treated wood wherever wood touches concrete or is near the ground.",
          "Framing lumber grade and species, nailing and sheathing schedule by the engineer or the code's tables. Braced wall lines and hold-downs are not drawn in this set.",
          "Engineered joists, beams and roof trusses are designed and sealed by their makers from the loads above. Send the makers this set; their layouts govern over the framing plans.",
          "Do not cut or notch engineered joists, beams or trusses except as their maker's guide allows.",
          "Carry every beam and girder truss down to a footing through posts or studs under it on each floor."]

ENERGY = ["Fill in the climate zone and the code edition, then the value the code asks for each part. BidLine did not look these up: they change with the town and the year.",
          "The estimate carries the insulation named in the wall and roof types. If the code asks for more, change the type in the model so the price follows.",
          "Air sealing, a blower door test, duct sealing and testing, and the heating and cooling load calculation are by the energy rater and the mechanical designer.",
          "Window and door makers give the U-factor and solar heat gain of what is ordered. Confirm them against the row above before ordering."]


def drawn(B):
    """What the model holds that an engineer or an energy reviewer starts from: [(part, as drawn)]."""
    rows, seen = [], set()
    for i, r in B.R.items():
        t = B.T.get(r.get("type")) or {}
        if r["kind"] in ("footing", "wall", "floor", "roof", "beam", "column") and r["type"] not in seen and not r["type"].startswith("DG-SITE"):
            seen.add(r["type"])
            rows.append(({"footing": "Footing", "wall": "Wall", "floor": "Floor", "roof": "Roof", "beam": "Beam", "column": "Column"}[r["kind"]], t.get("name", r["type"])))
    order = ["Footing", "Wall", "Column", "Beam", "Floor", "Roof"]
    return sorted(rows, key=lambda q: (order.index(q[0]), q[1]))


def envelope(B):
    """The outside of the heated house, measured from the model: [(part, as drawn, how much)]."""
    wall = sum(B.R[i]["q"]["length"] * (B.R[i]["z"][1] - B.R[i]["z"][0]) for i in B.own)
    win = [r for r in B.R.values() if r["kind"] == "window"]
    wa = sum(r["q"]["width"] * r["q"]["height"] for r in win)
    out = {B.E[j].get("host") for j in B.R} & set(B.ext)
    doors = [r for j, r in B.R.items() if r["kind"] == "door" and B.E[j].get("host") in B.ext]
    wt = max((B.E[i] for i in B.own), key=lambda e: B.R[e["id"]]["q"]["length"], default=None)
    stud = next((q["name"] for q in (B.T[wt["type"]].get("layers") or []) if "stud" in q["name"].lower()), "-") if wt else "-"
    rt = next((B.T[r["type"]] for r in B.R.values() if r["kind"] == "roof"), {})
    roof = rt.get("name", "-")
    ins = next((f"{q['name']}, {q['t']:g} in" for q in rt.get("layers") or [] if "insul" in q["name"].lower()), None)
    wins = next((f"{q['name']}, {q['t']:g} in" for q in (B.T[wt["type"]].get("layers") or []) if "insul" in q["name"].lower()), None) if wt else None
    if stud == "-" and wt:
        stud = B.T[wt["type"]]["name"] + (f"; {wins}" if wins else "")
    rows = [("Roof", f"{roof}; {ins}", "-") if ins else ("Ceiling under the roof", f"Insulation over the ceiling, thickness by the code value at right; {roof.lower()}", "-"),
            ("Outside walls", stud, f"{wall:,.0f} SF with openings"),
            ("Windows", f"{len(win)} windows, kinds in the window schedule", f"{wa:,.0f} SF, {100 * wa / wall:.0f}% of the outside wall" if wall else "-"),
            ("Outside doors", f"{len(doors)} doors, in the door schedule", "-")]
    if B.below:
        fd = next((B.T[r["type"]]["name"] for r in B.R.values() if r["kind"] == "wall" and r["level"] == B.below[0]["id"] and "oncrete" in B.T[r["type"]]["name"]), "Concrete wall")
        rows.append(("Basement walls", fd, "-"))
        rows.append(("Basement slab", "Concrete on a vapor retarder and gravel", "-"))
    elif any(r["kind"] == "floor" and abs(r["z"][1] - B.base) < .1 and "oncrete" in B.T[r["type"]]["name"] for r in B.R.values()):
        rows.append(("Slab edge", "Concrete slab on grade; edge insulation is not in the model", "-"))
    return rows


def has(B):
    return bool(B.ext) and any(r["kind"] == "roof" for r in B.R.values())


def sheet(sh, B, S, info, l, house=True):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    t = "FOR REVIEW. This sheet is a starting list for the structural engineer and for the energy code review. Every blank is theirs to fill, and every figure is theirs to confirm against the code edition in force here. Nothing on it is a design."
    L = sh.wrap(t, x1 - x0 - 24 * k, S["note"] * 1.15)
    bh = (len(L) * S["note"] * 1.15 * 1.3 + 16) * k
    sh.rect(x0, y0, x1, y0 + bh, "heavy")
    for j, ln in enumerate(L):
        sh.text(x0 + 12 * k, y0 + (12 + j * S["note"] * 1.15 * 1.3) * k, ln, S["note"] * 1.15, True)
    y = y0 + bh + 22 * k
    gap = 30 * k
    w = (x1 - x0 - gap) / 2
    ya, _ = D.table(sh, x0, y, w, "Design loads", ["Load", "Value", "From"], [list(q) for q in (LOADS if house else loads(B))], [3.4, 1.3, 2.6], y1)
    ya, _ = D.table(sh, x0, ya + 22 * k, w, "What BidLine drew, as placeholders", ["Part", "In the model"], [list(q) for q in drawn(B)], [1, 5], y1 - 40 * k)
    got = sh.notes(x0, ya + 22 * k, w, "Structural notes", STRUCT if house else STRUCT_OTHER, bottom=y1)
    x2 = x0 + w + gap
    sh.text(x2, y + S["head"] * k * .5, "ENERGY CODE", S["head"], True)
    yb = y + S["head"] * k * 1.35
    sh.line((x2, yb), (x1, yb), "medium")
    sh.text(x2, yb + 16 * k, f"Climate zone: {BLANK}        Code edition: {BLANK}        Path: prescriptive / performance / rating index (circle one)", S["note"])
    yb, _ = D.table(sh, x2, yb + 34 * k, x1 - x2, "The outside of the heated building", ["Part", "As drawn in the model", "How much", "The code asks (fill in)"], [[*q, "R or U " + BLANK] for q in envelope(B)], [1.6, 3.6, 2.2, 1.8], y1)
    sh.notes(x2, yb + 22 * k, x1 - x2, "Energy notes", ENERGY if house else ENERGY[:2] + ["Air barrier testing, lighting power and controls, equipment efficiency and commissioning are part of the commercial energy code and are by the designers.", ENERGY[3]], bottom=y1)
