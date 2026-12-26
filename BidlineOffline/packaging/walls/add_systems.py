"""Adds soil nail walls, sheet pile walls and precast faces on soldier piles to the wall estimate, in the workbook a user saves
(template.xlsx) and in the page's copy of it (model.js) together. Run once on the files before section 101; it stops if they
already have the new systems. Existing cells stay where they are, so saved estimates keep every input.

Prices are starter prices before location and markup, assumptions fitted to public highway bids: $125 per SF of soil nail face,
$45 per SF of steel sheet with the buried part. The precast face uses the precast lagging panel and its crew."""
import json, os, re, sys, zipfile
from lxml import etree
import xl2js

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
Q = "{%s}" % NS
XLSX, JS = os.path.join(xl2js.WALLS, "template.xlsx"), os.path.join(xl2js.WALLS, "model.js")
NAIL, SHEET, FACE = "Soil Nail", "Sheet Pile", "Timber + precast face"
WCOL = "EFGHIJKL"                                   # the eight walls on Takeoff
ECOL = "HIJKLMNO"                                   # and on Estimate


def a1(a):
    m = re.fullmatch(r"([A-Z]+)(\d+)", a)
    return int(m.group(2)), xl2js.col(m.group(1))


def letters(c):
    s = ""
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


class Book:
    def __init__(self):
        self.model, self.fx, self.wrap = xl2js.load(JS)
        z = zipfile.ZipFile(XLSX)
        self.files = [(i, z.read(i.filename)) for i in z.infolist()]
        self.data = {i.filename: d for i, d in self.files}
        self.wb = etree.fromstring(self.data["xl/workbook.xml"])
        rel = {r.get("Id"): r.get("Target") for r in etree.fromstring(self.data["xl/_rels/workbook.xml.rels"])}
        rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        self.path = {s.get("name"): "xl/" + rel[s.get(rid)].lstrip("/").removeprefix("xl/") for s in self.wb.iter(Q + "sheet")}
        self.si = {s["name"]: i for i, s in enumerate(self.model["sheets"])}
        self.xml, self.added = {}, []
        self.style = {n: {(c[0], c[1]): c for c in s["cells"]} for n, s in zip(self.si, self.model["sheets"])}

    def tree(self, sheet):
        if sheet not in self.xml:
            t = etree.fromstring(self.data[self.path[sheet]])
            self.xml[sheet] = (t, {c.get("r"): c for c in t.iter(Q + "c")})
        return self.xml[sheet]

    def key(self, sheet, r, c):
        return (self.si[sheet] * 10000 + r) * 1000 + c

    def text(self, sheet, a):
        """A cell as typed: a formula with its =, or the value."""
        c = self.tree(sheet)[1].get(a)
        if c is None:
            return None
        f = c.find(Q + "f")
        return "=" + f.text if f is not None else "".join(c.itertext())

    def cell(self, sheet, a, like=None):
        t, cells = self.tree(sheet)
        r, c = a1(a)
        el = cells.get(a)
        if el is None:
            data = t.find(Q + "sheetData")
            row = next((x for x in data if int(x.get("r")) == r), None)
            if row is None:
                row = etree.Element(Q + "row", r=str(r))
                data.insert(sum(int(x.get("r")) < r for x in data), row)
            el = etree.Element(Q + "c", r=a)
            row.insert(sum(a1(x.get("r"))[1] < c for x in row), el)
            cells[a] = el
        old = self.style[sheet].get((r, c))
        src = self.style[sheet].get(a1(like)) if like else old
        if src and (like or not old):
            rec = [r, c, src[2], src[3]]
            if old:
                old[2:] = rec[2:]
            else:
                self.style[sheet][(r, c)] = rec
            el.set("s", str(src[2] + 1))              # the workbook's style 0 is Excel's own default
        return el

    def put(self, sheet, a, v, like=None, typed=False):
        """v: '=formula', a number, a text or None for an empty input. typed: a value the user is meant to change."""
        el, k = self.cell(sheet, a, like), self.key(sheet, *a1(a))
        for x in list(el):
            el.remove(x)
        el.attrib.pop("t", None)
        was_new = k not in self.fx and str(k) not in self.model["consts"]
        self.fx.pop(k, None); self.model["consts"].pop(str(k), None)
        if isinstance(v, str) and v.startswith("="):
            etree.SubElement(el, Q + "f").text = v[1:]
            etree.SubElement(el, Q + "v")
            self.fx[k] = xl2js.Compiler(self.model)(v, sheet, a1(a)[0])
        elif isinstance(v, str):
            el.set("t", "inlineStr")
            etree.SubElement(etree.SubElement(el, Q + "is"), Q + "t").text = v
            self.model["consts"][str(k)] = v
        elif v is not None:
            el.set("t", "n")
            etree.SubElement(el, Q + "v").text = repr(v)
            self.model["consts"][str(k)] = v
        if typed and k not in self.model["inputs"]:
            self.model["inputs"].append(k)
        if k not in self.fx and (was_new or not typed):
            self.added.append(k)

    def move(self, sheet, a, b):
        """A note goes to a free row below."""
        v = self.text(sheet, a)
        self.put(sheet, b, v, like=a)
        r, h = str(a1(a)[0]), self.model["sheets"][self.si[sheet]]["rows"]
        d = a1(b)[0] - a1(a)[0]
        for mc in self.tree(sheet)[0].iter(Q + "mergeCell"):      # a note merged across columns moves with its merge
            if mc.get("ref").startswith(a + ":"):
                lo, hi = mc.get("ref").split(":")
                mc.set("ref", f"{b}:{re.sub(r'\d+', lambda x: str(int(x.group()) + d), hi)}")
        for mg in self.model["sheets"][self.si[sheet]]["merges"]:
            if mg[0] == a1(a)[0] and mg[1] == a1(a)[1]:
                mg[0], mg[2] = mg[0] + d, mg[2] + d
        self.put(sheet, a, None)
        if r in h:
            h[str(a1(b)[0])] = h.pop(r)
            rows = {x.get("r"): x for x in self.tree(sheet)[0].iter(Q + "row")}
            for n in ("ht", "customHeight"):
                if rows[r].get(n):
                    rows[str(a1(b)[0])].set(n, rows[r].attrib.pop(n))

    def name(self, n, sheet, a, b=None):
        (r1, c1), (r2, c2) = a1(a), a1(b or a)
        self.model["names"][n] = [self.si[sheet], r1, c1, r2, c2]
        ref = f"'{sheet}'!${letters(c1)}${r1}" + (f":${letters(c2)}${r2}" if b else "")
        d = self.wb.find(Q + "definedNames")
        el = next((x for x in d if x.get("name") == n), None)
        if el is None:
            el = etree.SubElement(d, Q + "definedName", name=n)
        el.text = ref

    def stretch(self, sheet, old, new, page_old, page_new):
        """A dropdown or coloring that covers more rows, or a list with more values."""
        t = self.tree(sheet)[0]
        for x in t.iter(Q + "dataValidation", Q + "conditionalFormatting"):
            if x.get("sqref") == old:
                x.set("sqref", new)
        for kind in ("dv", "cf"):
            for d in self.model[kind]:
                if d[0] == self.si[sheet] and d[1:5] == page_old:
                    d[1:5] = page_new

    def recompile(self):
        """Every formula again, since the names they use may cover more rows now."""
        comp, n = xl2js.Compiler(self.model), 0
        for s in self.si:
            t, cells = self.tree(s)
            for a, el in cells.items():
                f = el.find(Q + "f")
                if f is None:
                    continue
                k = self.key(s, *a1(a))
                try:
                    js = comp(f.text, s, a1(a)[0])
                except ValueError:                  # INDEX():INDEX() on Chart Data, which no name here touches
                    assert "INDEX" in f.text and k in self.fx, (s, a)
                    continue
                n += js != self.fx.get(k)
                self.fx[k] = js
        return n

    def reorder(self):
        """The calculating order: each cell after the cells it reads, otherwise as it was."""
        deps = {}
        for k, js in self.fx.items():
            d = [(int(s) * 10000 + int(r)) * 1000 + int(c) for s, r, c in re.findall(r"\bg\((\d+),(\d+),(\d+)\)", js)]
            for s, r1, c1, r2, c2 in re.findall(r"\bR\((\d+),(\d+),(\d+),(\d+),(\d+)\)", js):
                d += [(int(s) * 10000 + r) * 1000 + c for r in range(int(r1), int(r2) + 1) for c in range(int(c1), int(c2) + 1)]
            deps[k] = [x for x in d if x in self.fx]
        old = [k for k in self.model["order"] if k in self.fx]
        old += [k for k in self.fx if k not in set(old)]
        out, state = [], {}
        for top in old:
            stack = [(top, iter(deps[top]))] if top not in state else []
            state.setdefault(top, 1)
            while stack:
                k, it = stack[-1]
                x = next(it, None)
                if x is None:
                    stack.pop(); state[k] = 2; out.append(k)
                elif x not in state:
                    state[x] = 1; stack.append((x, iter(deps[x])))
                elif state[x] == 1:
                    raise ValueError(f"cell {x} reads itself through {k}")
        self.model["order"] = out

    def save(self):
        for i, s in enumerate(self.model["sheets"]):
            s["cells"] = [c for _, c in sorted(self.style[s["name"]].items())]
            s["maxR"] = max(s["maxR"], max(c[0] for c in s["cells"]))
            s["maxC"] = max(s["maxC"], max(c[1] for c in s["cells"]))
        self.model["inputs"].sort()
        self.model["added101"] = sorted(set(self.model.get("added101", [])) | set(self.added))
        head, tail, mid, end = self.wrap
        body = [f"{k}:()=>{v}," for k, v in sorted(self.fx.items())]
        open(JS, "w", encoding="utf-8", newline="").write("\n".join(
            [head + json.dumps(self.model, ensure_ascii=False, separators=(",", ":")) + tail] + mid + body + end))
        for s, (t, cells) in self.xml.items():
            rc = [a1(a) for a in cells]
            t.find(Q + "dimension").set("ref", f"A1:{letters(max(c for _, c in rc))}{max(r for r, _ in rc)}")
            self.data[self.path[s]] = etree.tostring(t, xml_declaration=False, encoding="UTF-8")
        self.data["xl/workbook.xml"] = etree.tostring(self.wb, encoding="UTF-8")
        with zipfile.ZipFile(XLSX, "w", zipfile.ZIP_DEFLATED) as z:
            for i, _ in self.files:
                z.writestr(i, self.data[i.filename], zipfile.ZIP_DEFLATED)


def main():
    b = Book()
    if "TK_SUBDAYS" in b.model["names"]:
        sys.exit("The wall estimate already has these systems.")
    p = b.put

    # ---- lists: the wall types and laggings to pick from
    for a, v in (("B9", NAIL), ("B10", SHEET), ("B11", "None"), ("D8", FACE)):
        p("Lists", a, v, like="B8")
    b.name("L_WallTypes", "Lists", "B5", "B11"); b.name("L_Lag", "Lists", "D5", "D8")
    for d in b.model["dv"]:
        if d[5] == [b.si["Lists"], 5, 2, 9, 2]:
            d[5] = [b.si["Lists"], 5, 2, 11, 2]
        elif d[5] == [b.si["Lists"], 5, 4, 7, 4]:
            d[5] = [b.si["Lists"], 5, 4, 8, 4]

    # ---- Wall Schedule: how deep the sheets go, and the two systems in the table below
    p("Wall Schedule", "R4", None, like="Q4")
    p("Wall Schedule", "R5", "Buried depth of sheet pile (ft; blank = estimated)", like="P5")
    for r in range(6, 14):
        p("Wall Schedule", f"R{r}", None, like=f"F{r}", typed=True)
    s = b.model["sheets"][b.si["Wall Schedule"]]
    s["cols"].append(96)
    cols = b.tree("Wall Schedule")[0].find(Q + "cols")
    etree.SubElement(cols, Q + "col", width="13", customWidth="1", min="18", max="18")
    b.move("Wall Schedule", "B25", "B27"); b.move("Wall Schedule", "B24", "B26")
    for r, row in ((23, (NAIL, "Cuts in firm ground, built from the top down", "8-40 ft", "Exposed face SF, by a specialty subcontractor", "Specialty subcontractor")),
                   (24, (SHEET, "Cuts and waterfronts, soft or wet ground", "6-20 ft", "Steel SF with the buried part, cap beam", "Pile drivers, operators; subcontractor"))):
        for c, v in zip("CDFHQ", row):
            p("Wall Schedule", f"{c}{r}", v, like=f"{c}22")

    # ---- Takeoff: quantities
    p("Takeoff", "B131", "Soil nail, sheet pile & precast face - geometry & quantities", like="B68")
    for c in "CDEFGHIJKLM":
        p("Takeoff", f"{c}131", None, like=f"{c}68")
    rows = [(132, "F_NAIL", "Soil nail wall", "flag", f'=IF(#7="{NAIL}",1,0)', 14), (133, "F_SHEET", "Sheet pile wall", "flag", f'=IF(#7="{SHEET}",1,0)', 14),
            (134, "Q_N_FACE", "Soil nail wall, exposed face", "SF", "=#132*#8*#9", 79),
            (135, "SH_EMB", "Sheet pile, buried depth", "ft", "=#133*IF('Wall Schedule'!R@>0,'Wall Schedule'!R@,SHP_EmbRatio*#9)", 69),
            (136, "Q_SH_SF", "Steel sheet incl. the buried part", "SF", "=#133*#8*(#9+#135)", 79),
            (137, "Q_P_FACEP", "Precast face in front of the timber lagging", "SF", f'=#16*IF(#12="{FACE}",1,0)*#8*#9', 79),
            (138, "SUBDAYS", "Subcontractor's working days (soil nail, sheet pile)", "day", "=#134/NAIL_SFDay+#136/SHP_SFDay", 69)]
    b.name("SHP_EmbRatio", "Takeoff", "Q133"); b.name("NAIL_SFDay", "Takeoff", "Q134"); b.name("SHP_SFDay", "Takeoff", "Q135")
    p("Takeoff", "P132", "Soil nail & sheet pile (assumptions)", like="P35")
    for r, t, v, u, like in ((133, "Sheet pile buried depth / exposed height, when the plans do not give it", 1.5, "x", 37),
                             (134, "Soil nail wall finished per working day", 400, "SF/day", 40), (135, "Steel sheet driven per working day", 800, "SF/day", 40)):
        p("Takeoff", f"P{r}", t, like=f"P{like}"); p("Takeoff", f"Q{r}", v, like=f"Q{like}", typed=True); p("Takeoff", f"R{r}", u, like=f"R{like}")
    for r, code, label, unit, f, like in rows:
        for c, v in (("B", code), ("C", label), ("D", unit)):
            p("Takeoff", c + str(r), v, like=f"{c}{like}")
        for i, c in enumerate(WCOL):
            p("Takeoff", c + str(r), f.replace("#", c).replace("@", str(6 + i)), like=f"{c}{like}")
        if unit == "SF":
            p("Takeoff", f"M{r}", f"=SUM(E{r}:L{r})", like="M79")
    b.name("TK_SUBDAYS", "Takeoff", "E138", "L138")
    for c in WCOL:
        def swap(r, old, new):
            t = b.text("Takeoff", f"{c}{r}")
            assert t.count(old) == 1, (c, r, t)
            p("Takeoff", f"{c}{r}", t.replace(old, new))
        swap(18, f"{c}14+{c}15+{c}16+{c}17", f"{c}14+{c}15+{c}16+{c}17+{c}132+{c}133")
        swap(77, f'IF({c}12="Timber",1,0)', f'IF(OR({c}12="Timber",{c}12="{FACE}"),1,0)')
        for r in (80, 81, 86, 87):                   # the cap beam and the face cut, which sheet pile walls need too
            swap(r, f"={c}16*", f"=({c}16+{c}133)*")
    p("Takeoff", "P53", "Face-cut strip in front of soldier and sheet pile walls carried in this bid (0 = site contractor)")

    # ---- Materials: the two starter prices
    b.move("Materials", "B64", "B66")
    note = "Starter price, an assumption fitted to public highway bids. Get a subcontractor's quote before bidding"
    for r, code, item, price, k in ((63, "S-NAIL", "Soil nail wall, all in: design, bench digging, nails, grout, shotcrete, drainage & concrete face", 125, "Per SF of exposed face. " + note),
                                    (64, "S-SHPL", "Permanent steel sheet pile, delivered & driven", 45, "Per SF of steel, buried part included. " + note)):
        for c, v in (("B", code), ("C", item), ("D", "SF"), ("E", price), ("F", "Material"), ("G", b.text("Materials", "G62").replace("62", str(r))),
                     ("H", b.text("Materials", "H62")), ("J", b.text("Materials", "J62").replace("62", str(r))), ("K", k)):
            p("Materials", f"{c}{r}", v, like=f"{c}62", typed=c in "BCDEF")
    b.name("Sub_Code", "Materials", "B48", "B64"); b.name("Sub_Net", "Materials", "J48", "J64")
    b.stretch("Materials", "F48:F62", "F48:F64", [48, 6, 62, 6], [48, 6, 64, 6])
    for d in b.model["dv"]:
        if d[5] == [b.si["Materials"], 48, 2, 62, 2]:
            d[5] = [b.si["Materials"], 48, 2, 64, 2]

    # ---- Estimate: three lines below the summary tables, inside every total
    p("Estimate", "B135", "Soil nail, sheet pile & precast face (in the direct cost above; cost group: soldier pile & lagging)", like="B54")
    for r, code, csi, item, row, prod, mat, sub in ((136, "E85", "31 32 36", "Soil nail wall - design, digging, nails, shotcrete & concrete face (subcontract)", 134, None, None, "S-NAIL"),
                                                    (137, "E86", "31 41 16", "Steel sheet pile wall - furnish & drive, buried part included (subcontract)", 136, None, None, "S-SHPL"),
                                                    (138, "E87", "31 41 00", "Precast face panels in front of timber lagging - furnish & install", 137, "LG-02", "M-LAGP", None)):
        for c in range(2, 36):
            a = letters(c)
            f = b.text("Estimate", f"{a}63")
            if f is not None and f.startswith("="):
                f = f"=Takeoff!{WCOL[ECOL.index(a)]}{row}" if a in ECOL else re.sub(r"(?<![\d$])63\b", str(r), f)
            f = {"B": code, "C": csi, "D": item, "E": "SP", "F": "Soldier pile & lagging", "G": "SF", "R": prod, "X": mat,
                 "Y": 1 if mat else None, "AA": sub}.get(a, f)
            p("Estimate", f"{a}{r}", f, like=f"{a}63", typed=a in ("R", "X", "Y", "AA"))
    ends = {n: v for n, v in b.model["names"].items() if v[0] == b.si["Estimate"] and v[1] == 8 and v[3] == 101}
    for n, v in ends.items():
        b.name(n, "Estimate", f"{letters(v[2])}8", f"{letters(v[2])}138")
    p("Estimate", "AF131", b.text("Estimate", "AF131").replace("Est_SubCode", "$AA$8:$AA$101").replace("Est_Sub)", "$AF$8:$AF$101)"))   # it sits between the two blocks: it must not read itself
    for c in ("AC", "AD", "AE", "AF", "AG", "AH", "AI"):
        assert b.text("Estimate", f"{c}102") == f"=SUM({c}8:{c}101)"
        p("Estimate", f"{c}102", f"=SUM({c}8:{c}101)+SUM({c}136:{c}138)")
    for c in ECOL:
        for r in (106, 107, 108, 109, 111, 112, 115):
            f = b.text("Estimate", f"{c}{r}")
            assert f.startswith(f"=SUMPRODUCT({c}$8:"), f
            p("Estimate", f"{c}{r}", f + "+" + re.sub(r"\$8:(\$?[A-Z]+)\$101", r"$136:\1$138", f[1:]))

    # ---- General Conditions, risks and schedule follow the wall types
    types = lambda *t: "+".join(f'COUNTIF(WS_Type,"{x}")' for x in t)
    SP = "Soldier Pile & Lagging"
    p("General Conditions", "B31", "Wall & track movement monitoring (soldier pile, sheet pile & soil nail walls)")
    p("General Conditions", "F31", f'=IF({types(SP, NAIL, SHEET)}=0,0,SUMPRODUCT(((WS_Type="{SP}")+(WS_Type="{NAIL}")+(WS_Type="{SHEET}"))*SC_Dur)+4)')
    p("General Conditions", "F32", f"=IF({types(SP, NAIL, SHEET)}>0,1,0)")
    p("General Conditions", "I32", "Only when a soldier pile, sheet pile or soil nail wall is in scope")
    p("General Conditions", "H61", b.text("General Conditions", "H61") + f'+IF(COUNTIF(WS_Type,"{NAIL}")>0,1,0)+IF(COUNTIF(WS_Type,"{SHEET}")>0,1,0)')
    R = "Risk & Contingency"
    p(R, "T11", b.text(R, "T11").replace(f'COUNTIF(WS_Type,"{SP}")', types(SP, SHEET)))
    p(R, "T13", b.text(R, "T13").replace(f'COUNTIF(WS_Type,"{SP}")', types(SP, SHEET, NAIL)))
    p(R, "S11", "CIP, soldier pile or sheet pile walls"); p(R, "S13", "Soldier pile, sheet pile or soil nail walls")
    for i in range(8):
        r, S = 6 + i, "Schedule & Cash"
        assert b.text(S, f"H{r}") == f"=IF(E{r}=0,0,ROUNDUP(F{r}/(DaysPerWeek*G{r}),0)+1)"
        d = f"INDEX(TK_SUBDAYS,{i + 1})"
        p(S, f"H{r}", f"=IF(E{r}+{d}=0,0,ROUNDUP(F{r}/(DaysPerWeek*G{r})+{d}/DaysPerWeek,0)+1)")

    # ---- Bid Summary: price by system beside the public bids
    b.move("Bid Summary", "B62", "B64")
    for r, t, lo, hi, src in ((61, NAIL, 117, 181, "DOT bids for whole soil nail walls: Alabama $117 and $129 (Jan 2025), North Carolina averages $158, $162 and $181 (2023 to 2025)"),
                              (62, SHEET, None, None, "Public bids are per SF of steel, not of face: Florida average $52 furnished & driven (2025), Wisconsin $35-$51; North Carolina sheet pile wall $100 (2025)")):
        for c in "BCDEFGHI":
            f = b.text("Bid Summary", f"{c}59")
            v = {"B": t, "F": lo, "G": hi, "I": src}.get(c, f.replace("59", str(r)) if f else None)
            p("Bid Summary", f"{c}{r}", v, like=f"{c}60", typed=c in "FG")

    # ---- Scope Checklist
    C = "Scope Checklist"
    p(C, "G110", b.text(C, "G110") + "+Estimate!$AG$138")
    for r, no, item, line, t in ((135, 114, "Soil nail wall - design, digging, nails, shotcrete & concrete face", 136, NAIL), (136, 115, "Steel sheet pile, delivered & driven, buried part included", 137, SHEET)):
        for c, v in (("B", no), ("C", "Soil nail & sheet pile"), ("D", item), ("E", f'=IF(COUNTIF(WS_Type,"{t}")=0,"N/A","Included")'), ("F", "Estimate (Materials B)"),
                     ("G", f"=Estimate!$AG${line}"), ("H", "Starter price; get a subcontractor's quote before bidding"), ("I", f"=IF(Estimate!$P${line}>0,1,0)")):
            p(C, f"{c}{r}", v, like=f"{c}114")
    for n, c in (("SC_Item", "D"), ("SC_Status", "E"), ("SC_Amt", "G"), ("SC_Expect", "I")):
        b.name(n, C, f"{c}22", f"{c}136")
    b.stretch(C, "E22:E134", "E22:E136", [22, 5, 134, 5], [22, 5, 136, 5])
    p(C, "I35", "=IF(DirEq>0,1,0)")                 # standby is a share of our own equipment: a subcontracted wall has none
    p("Model Checks", "D15", '=COUNTIF(Takeoff!E6:L138,"<0")')
    p("Cover", "D20", "Parametric quantities by wall (CIP, SRW/MSE, soldier pile & lagging, modular block, soil nail, sheet pile) + design basis")
    p("Cover", "D30", b.text("Cover", "D30").replace("84-line", "87-line"))

    n = b.recompile(); b.reorder(); b.save()
    print(f"{n} formulas follow the longer lists; {len(b.model['order'])} formulas in all, {len(b.model['added101'])} cells new or reworded")


if __name__ == "__main__":
    main()
