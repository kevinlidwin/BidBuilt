"""Single-trade bids: a subcontractor bids one trade, on this computer or in a package filled out alone.
Run: python tests/test_tradebid.py"""
import io, json, os, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_tradebid_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import billing, engine, gc_tools, server, store, tradebid, trades  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" else ""))
    if not ok:
        FAILS.append(label)


near = lambda a, b, tol=0.02: abs(float(a) - float(b)) <= tol


def J(method, url, body=None, code=200):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != code:
        check(f"{method} {url} gives {code}", False, (r.status_code, r.get_data(as_text=True)[:200]))
    return r.get_json()


def pdf_text(data):
    with pymupdf.open("pdf", data) as d:
        return " ".join("\n".join(pg.get_text() for pg in d).split())


def drawings():
    """A small building set: a general sheet, an architectural, an electrical and a plumbing sheet, two specification sections, an addendum."""
    d = pymupdf.open()
    def page(lines, w=1224, h=792, no=None):
        pg = d.new_page(width=w, height=h)
        for n, t in enumerate(lines):
            pg.insert_text((60, 80 + 16 * n), t, fontsize=10)
        if no:
            pg.insert_text((w - 120, h - 40), no, fontsize=20)
    page(["GENERAL NOTES", "COVER SHEET"], no="G-001")
    page(["FLOOR PLAN", "1. PROVIDE GYPSUM BOARD ON ALL PARTITIONS."], no="A-101")
    page(["LIGHTING AND POWER PLAN", "1. CONTRACTOR SHALL PROVIDE ELECTRICAL PANEL LP-1 AND ALL CONDUIT.", "2. CLOCKS ARE ELECTRICAL WORK BY OTHERS."], no="E-101")
    page(["PLUMBING PLAN", "1. PROVIDE WATER CLOSET WC-1."], no="P-101")
    page(["SECTION 26 05 00 - COMMON WORK RESULTS FOR ELECTRICAL", "PART 1 GENERAL", "1.1 SUBMITTALS", "A. Submit product data for panelboards.", "PART 2 PRODUCTS", "END OF SECTION"], 612, 792)
    page(["SECTION 22 05 00 - COMMON WORK RESULTS FOR PLUMBING", "PART 1 GENERAL", "A. Submit product data for fixtures.", "END OF SECTION"], 612, 792)
    page(["ADDENDUM NO. 1", "The electrical panel LP-1 is 200 A."], 612, 792)
    return d.tobytes()


def read(pid, data):
    C.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(data), "SECRET-FILE-NAME.pdf")})
    engine.process(pid)
    assert engine.JOBS[pid]["status"] == "done", engine.JOBS[pid]


def line(d, code):
    return next(x for x in d["bid"]["lines"] if x["code"] == code)


def main():
    store.put_settings({"use_vision": False})
    # ---------------------------------------------------------------- the drop-downs
    S = J("get", "/api/subcontractors")
    ids = {t["id"] for t in trades.trades()}
    kinds = set(store.all_kind_labels())
    check("every trade can be chosen and has a subcontractor name", {t["id"] for t in S["trades"]} == ids == set(tradebid.SUB_NAMES))
    check("each type of construction lists only real trades and a real project kind", all(set(t["trades"]) <= ids and t["kind"] in store.kinds_offered() and len(t["trades"]) >= 5 for t in S["types"]), len(S["types"]))
    lists = [tuple(t["trades"]) for t in S["types"]]
    new = {t["id"]: t for t in S["types"] if t["id"] in ("hotel", "lab", "safety", "recreation", "garage", "parking")}
    vals = {t["id"]: t["form"].get("types") or {} for t in trades.trades()}
    check("a hotel, laboratory, police or fire station, gym, vehicle garage and parking garage can be chosen, each with its own starting values",
          len(new) == 6 and all(vals["26-electrical"].get(k) and vals["01-general"].get(k) and vals["28-security"].get(k) for k in new)
          and new["garage"]["trades"][0] == "11-equipment" and new["parking"]["trades"][0] == "03-precast", sorted(new))
    check("the list changes with the type of construction", len(set(lists)) == len(lists) and lists[0][0] != lists[7][0])
    check("every trade is usual on at least one type", ids - set(sum((t["trades"] for t in S["types"]), [])) <= {"01-general"}, sorted(ids - set(sum((t["trades"] for t in S["types"]), []))))
    check("every kind of whole project maps to a type", kinds <= set(S["kind_types"]) and set(S["kind_types"].values()) <= {t["id"] for t in S["types"]}, kinds - set(S["kind_types"]))
    T = {t["id"]: t for t in trades.trades()}
    lost = [(ty, tid, x) for ty, v in tradebid.FIRST.items() for tid, xs in v.items() for x in xs if x not in T[tid]["form"]["sections"]]
    check("the parts put first for a type of construction are real parts of that trade's window", not lost and set(tradebid.FIRST) <= {t["id"] for t in S["types"]}, lost)
    eq = {ty: tradebid.sections(T["11-equipment"], ty) for ty in ("safety", "garage", "school", "office")}
    check("the equipment window opens on fire station parts, vehicle lifts or the gym as the type asks, with every part still there",
          [eq[k][0] for k in ("safety", "garage", "school")] == ["Fire station", "Vehicle lifts", "Gymnasium"] and eq["office"] == T["11-equipment"]["form"]["sections"]
          and all(sorted(v) == sorted(eq["office"]) for v in eq.values()), {k: v[:2] for k, v in eq.items()})
    # ---------------------------------------------------------------- a subcontractor's own project
    store.put_company({"name": "Volt Electric", "contact": "R. Diaz", "email": "bids@volt.example"})
    p = J("post", "/api/projects", {"name": "Main St Offices", "kind": "gc", "state": "NJ", "labor": "Open shop", "sub_type": "office", "bid_trade": "26-electrical"})
    pid = p["id"]
    d = J("post", f"/api/projects/{pid}/tradebids", {"trade": "26-electrical"})
    bid, U = d["bid"]["id"], f"/api/projects/{pid}/tradebids/{d['bid']['id']}"
    check("the bid takes the company profile and starts empty", d["bid"]["bidder"]["name"] == "Volt Electric" and d["bid"]["lines"] == [] and d["own"])
    read(pid, drawings())
    p = store.load_project(pid)
    p["takeoff"] = [{"id": "x1", "code": "EL-RECEP", "desc": "Receptacle", "unit": "EA", "qty": 40, "raw_qty": 40, "method": "symbol", "basis": "", "confidence": "high", "alt": [], "trace": [{"sheet_no": "E-101"}], "mat_unit": 0, "lab_unit": 0},
                    {"id": "x2", "code": "PL-WC", "desc": "Water closet", "unit": "EA", "qty": 6, "raw_qty": 6, "method": "schedule", "basis": "", "confidence": "high", "alt": [], "mat_unit": 0, "lab_unit": 0}]
    engine.compute(p); store.save_project(p)
    d = J("get", U)
    check("after the drawings are read the bid holds the electrical quantities and no plumbing", [x["code"] for x in d["bid"]["lines"]] == ["EL-RECEP"] and line(d, "EL-RECEP")["qty"] == 40)
    s = {x["sheet_no"]: x["suggested"] for x in d["docs"]["sheets"]}
    check("the electrical and general sheets are picked, the plumbing sheet is not", s.get("E-101") and s.get("G-001") and s.get("P-101") is False, s)
    check("the electrical section and the addendum are listed, the plumbing section is not", [x["section"] for x in d["docs"]["specs"]] == ["26 05 00"] and len(d["docs"]["addenda"]) == 1, (d["docs"]["specs"], d["docs"]["addenda"]))
    want = next(t for t in store.load_project(pid)["takeoff"] if t["code"] == "EL-RECEP")
    x = line(d, "EL-RECEP")
    check("a line is priced exactly as the takeoff prices it", near(x["mat_unit"], want["mat_unit"]) and near(x["lab_unit"], want["lab_unit"]) and x["mat_unit"] > 0, (x["mat_unit"], x["lab_unit"]))
    before = json.dumps([store.load_project(pid)[k] for k in ("takeoff", "totals", "bom")])
    d = J("put", U, {"lines": [{"id": x["id"], "qty": 50, "mat": 100, "lab": "60"}], "markups": {"tax": 6, "cont": 5, "overhead": 10, "profit": 8, "bond": 1}})
    T, m, l = d["bid"]["totals"], 5000.0, 3000.0
    a = (m + l + m * .06) * 1.05
    check("markups build up in order: tax on material, contingency, overhead, profit, bond", near(T["total"], a * 1.10 * 1.08 * 1.01, 0.05), (T["total"], a * 1.10 * 1.08 * 1.01))
    check("the parts shown add up to the total to the cent", near(sum(T[k] for k in ("material", "labor", "tax", "cont", "overhead", "profit", "bond")), T["total"], 0.001))
    check("a bid never changes the project's estimate", json.dumps([store.load_project(pid)[k] for k in ("takeoff", "totals", "bom")]) == before)
    p = store.load_project(pid); p["takeoff"][0]["qty"] = 44; store.save_project(p)
    d = J("get", U)
    check("changed drawing quantities are pointed out, not silently applied", d["stale"] and line(d, "EL-RECEP")["qty"] == 50)
    d = J("put", U, {"pull": True})
    x = line(d, "EL-RECEP")
    check("updating keeps a typed quantity and price and shows the new reading beside it", not d["stale"] and (x["qty"], x["qty_src"], x["mat"]) == (50, 44, 100))
    d = J("put", U, {"lines": [{"id": x["id"], "qty": ""}]})
    check("clearing a typed quantity goes back to the drawings", line(d, "EL-RECEP")["qty"] == 44)
    t = trades.trade("26-electrical"); drv = next(z for z in t["form"]["drivers"] if z.get("asm") == "EL-RECEP")
    d = J("put", U, {"form": {drv["key"]: 10}})
    check("the estimating form adds lines to the bid only, and a double count is flagged", any(z["src"] == "form" and z["code"] == "EL-RECEP" for z in d["bid"]["lines"]) and any("Counted twice" in c for c in d["checks"])
          and len(store.load_project(pid)["takeoff"]) == 2)
    d = J("put", U, {"form": None})
    d = J("put", U, {"add": {"desc": "Temporary power <b>", "unit": "LS", "qty": 1}})
    own = next(z for z in d["bid"]["lines"] if z["src"] == "manual")
    check("an own item starts with no price and says so", own["unpriced"] and any("no price" in c for c in d["checks"]) and not any(z["src"] == "form" for z in d["bid"]["lines"]))
    d = J("put", U, {"lines": [{"id": own["id"], "mat": 200, "lab": 300}, {"id": line(d, "EL-RECEP")["id"], "on": False}]})
    check("unticking a line takes it out of the price", near(d["bid"]["totals"]["direct"], 500))
    d = J("put", U, {"lump": "12,500"})
    check("a typed lump sum replaces the added-up price", d["bid"]["totals"]["total"] == 12500 and d["bid"]["totals"]["computed"] < 1000)
    row = next(z for z in J("get", "/api/projects") if z["id"] == pid)
    check("the project list shows the trade and its bid", row["total"] == 12500 and row["bid_trade"] == "26-electrical")
    J("post", U + "/submit")
    p = store.load_project(pid)
    check("a subcontractor's own project does not put the bid in leveling", not p.get("bids"))
    txt = pdf_text(C.get(U + "/proposal.pdf").data)
    check("the proposal has the trade, price, company and the line left out as an exclusion", all(w in txt for w in ("Electrical", "$12,500.00", "Volt Electric", "26 05 00", "Temporary power <b>")) and "Receptacle" in txt.split("Exclusions")[1])
    check("the proposal never shows unit costs or markups", "$200" not in txt and "$300" not in txt and "Overhead" not in txt and "Profit" not in txt)
    B = J("get", f"/api/projects/{pid}/billing")
    check("proposals and billing follow the trade bid, and its schedule of values adds up", near(B["basis"]["total"], 12500) and near(sum(z["amount"] for z in B["basis"]["lines"]), 12500), B["basis"]["lines"])
    # ---------------------------------------------------------------- a whole project: bids made here and packages
    store.put_company({"name": "Acme Builders", "contact": "Pat", "email": "pat@acme.example"})
    p = J("post", "/api/projects", {"name": "Clinic & <Lab>", "kind": "gc", "state": "NJ", "markup_ohp": 13.37, "markup_cont": 4.44, "sub_markup": 17.77})
    gid = p["id"]
    read(gid, drawings())
    p = store.load_project(gid)
    p["takeoff"] = [{"id": "a", "code": "EL-RECEP", "desc": "Receptacle", "unit": "EA", "qty": 40, "raw_qty": 40, "method": "manual", "basis": "PRIVATE BASIS", "confidence": "high", "alt": [], "mat_unit": 0, "lab_unit": 0, "mat_own": 987.65, "lab_own": 43.21},
                    {"id": "b", "code": "EL-PANEL", "desc": "Panelboard", "unit": "EA", "qty": 2, "raw_qty": 2, "method": "manual", "basis": "", "confidence": "high", "alt": [], "mat_unit": 0, "lab_unit": 0, "trade": "26-electrical", "trade_form": "26-electrical"},
                    {"id": "c", "code": "PL-WC", "desc": "Water closet", "unit": "EA", "qty": 6, "raw_qty": 6, "method": "manual", "basis": "", "confidence": "high", "alt": [], "mat_unit": 0, "lab_unit": 0}]
    p["bids"] = []
    engine.compute(p)
    gc_tools.add_bid(p, {"bidder": "RIVAL ELECTRIC", "package": "plumbing", "amount": 55555})
    gc_tools.refresh(p); store.save_project(p)
    direct = p["gc_summary"]["bids"]["estimate_direct"]
    d = J("post", f"/api/projects/{gid}/tradebids", {"trade": "26-electrical", "bidder": {"name": "Sparks Inc"}})
    check("inside a contractor's project the prices start blank, so the contractor's costs do not show", all(z["mat_unit"] == 0 and z["lab_unit"] == 0 for z in d["bid"]["lines"]) and len(d["bid"]["lines"]) == 2 and "987.65" not in json.dumps(d))
    G = f"/api/projects/{gid}/tradebids/{d['bid']['id']}"
    J("post", G + "/submit", code=400)
    J("put", G, {"lines": [{"id": line(d, "EL-RECEP")["id"], "mat": 100, "lab": 50, "qty": 30}, {"id": line(d, "EL-PANEL")["id"], "on": False}], "markups": {k: 0 for k in tradebid.MARKUPS}})
    J("post", G + "/submit"); J("post", G + "/submit")
    lv = J("get", f"/api/projects/{gid}/leveling")
    pk = [z for z in lv["packages"] if any(b["bidder"] == "Sparks Inc" for b in z["bids"])]
    b = pk[0]["bids"][0]
    check("submitting twice leaves one bid in leveling, against all of the trade's lines", len(pk) == 1 and len(pk[0]["bids"]) == 1 and {z["code"] for z in pk[0]["scope"]} == {"EL-RECEP", "EL-PANEL"} and b["amount"] == 4500)
    panel = sum(z["cost"] for z in pk[0]["scope"] if z["code"] == "EL-PANEL")
    check("the item left out is plugged at the contractor's cost", b["missing"] == ["EL-PANEL"] and near(b["plug"], panel) and near(b["leveled"], 4500 + panel) and panel > 0)
    check("a quantity more than 10% off is flagged", any("EL-RECEP" in f and "30" in f and "40" in f for f in b["flags"]), b["flags"])
    check("the contractor's own estimate is unchanged", near(lv["summary"]["estimate_direct"], direct))
    # the package
    K = f"/api/projects/{gid}/tradepackages"
    W = J("get", K + "/for/26-electrical")
    addn = W["addenda"]
    k = J("post", K, {"trade": "26-electrical", "due": "2027-01-15 14:00", "note": "</script><script>alert(1)</script>"})
    z = zipfile.ZipFile(io.BytesIO(C.get(f"{K}/{k['id']}.zip").data))
    names = z.namelist()
    form = z.read(next(n for n in names if n.endswith(".html"))).decode()
    pdf = pdf_text(z.read(next(n for n in names if n.endswith(".pdf"))))
    raw = json.loads(form.split("const K=", 1)[1].split(";\n", 1)[0])
    check("the package holds a form, the drawings and instructions", len(names) == 3)
    check("nothing private is in the form", not [w for w in ("987.65", "43.21", "13.37", "4.44", "17.77", "RIVAL", "55555", "Sparks", "Water closet", "PRIVATE BASIS", "SECRET-FILE", "EL-RECEP", "mat_unit") if w in form],
          [w for w in ("987.65", "43.21", "13.37", "4.44", "17.77", "RIVAL", "55555", "Sparks", "Water closet", "PRIVATE BASIS", "SECRET-FILE", "EL-RECEP", "mat_unit") if w in form])
    check("text typed into the package cannot run as code", form.count("<script>") == 1 and raw["note"].startswith("</script>") and "<Lab>" not in form)
    check("the PDF holds the trade's sheets and section and not the plumbing ones", "LIGHTING AND POWER" in pdf and "26 05 00" in pdf and "PLUMBING PLAN" not in pdf and "22 05 00" not in pdf)
    L = {q["desc"]: q["id"] for q in raw["lines"]}
    rid = [i["id"] for i in raw["lines"]]
    ans = {"format": raw["format"], "package": raw["package"], "uid": "abc", "bidder": {"name": "Bright <i>Electric"}, "mode": "lines", "total": 6300, "addenda": addn,
           "lines": [{"id": rid[0], "on": True, "qty": 40, "price": 150}, {"id": rid[1], "on": True, "qty": 2, "price": 100}, {"id": "bogus", "on": True, "qty": 1, "price": 1e9}],
           "extra": [{"desc": "Temporary power", "unit": "LS", "qty": 1, "price": 100}], "alternates": [{"desc": "LED upgrade", "amount": -250}], "exclusions": "Trenching\nPatching"}
    send = lambda o, code=200: (lambda r: (r.status_code == code or check("return gives " + str(code), False, r.get_data(as_text=True)[:200]), r.get_json())[1])(
        C.post(K + "/return", data={"file": (io.BytesIO(o if isinstance(o, bytes) else json.dumps(o).encode()), "b.json")}))
    r = send(ans)
    check("a returned bid is added up again from its lines; items not in the package are ignored", r["read"]["amount"] == 6300 and r["read"]["notes"] == [], r["read"])
    ans["lines"][1]["on"] = False; ans["total"] = 1
    r = send(ans)
    rec = [q for q in store.load_project(gid)["bids"] if q["bidder"].startswith("Bright")]
    check("sending it again replaces the first; a wrong total in the file is reported", len(rec) == 1 and rec[0]["amount"] == 6100 and any("$1.00" in n for n in r["read"]["notes"]), r["read"])
    check("its exclusions and alternates reach leveling", rec[0]["exclusions_text"] == ["Trenching", "Patching"] and "deduct $250" in rec[0]["alternates"] and rec[0]["excludes"] == ["EL-PANEL"])
    r = send({**ans, "uid": "lump", "bidder": {"name": "Lump Co"}, "mode": "lump", "lump": "7,000", "total": 7000, "addenda": []})
    check("a lump sum bid is read, and an addendum not acknowledged is reported", r["read"]["amount"] == 7000 and any("Addenda" in n for n in r["read"]["notes"]))
    n = len(store.load_project(gid)["bids"])
    for bad in (b"not json", b"[1,2]", b"[" * 200000, {**ans, "package": "other"}, {**ans, "bidder": {}}, {**ans, "lines": [], "extra": []}, {**ans, "lines": [{"id": rid[0], "on": True, "qty": "NaN", "price": "Infinity"}], "extra": []}):
        send(bad, 400)
    check("files that are not a priced bid for this project are refused and add nothing", len(store.load_project(gid)["bids"]) == n)
    lv = J("get", f"/api/projects/{gid}/leveling")
    pk = [q for q in lv["packages"] if any(b["bidder"] == "Lump Co" for b in q["bids"])]
    check("bids made here and returned bids compare in one package", len(pk) == 1 and len(pk[0]["bids"]) == 3)
    J("post", f"/api/projects/{gid}/tradebids", {"trade": "nope"}, 400)
    J("get", f"/api/projects/{gid}/tradebids/nope", code=404)
    d = J("post", f"/api/projects/{gid}/tradebids", {"trade": "14-conveying", "bidder": {"name": "Lift Co"}, "prices": "blank"})
    V = f"/api/projects/{gid}/tradebids/{d['bid']['id']}"
    J("put", V, {"lump": 90000}); J("post", V + "/submit")
    lv = J("get", f"/api/projects/{gid}/leveling")
    check("a bid for a trade the takeoff does not have still shows in leveling", any(q["key"] == "14-conveying" and q["bids"] for q in lv["packages"]))
    d = pymupdf.open()
    for words in ("", "PLUMBING PLAN"):
        pg = d.new_page(width=1224, height=792)
        for n in range(60):
            pg.draw_line((60, 60 + 10 * n), (900, 65 + 10 * n))
        pg.insert_text((60, 40), words or "UDIG", fontsize=10)
        if words:
            pg.insert_text((1104, 752), "P-101", fontsize=20)
    un = J("post", "/api/projects", {"name": "Unreadable"})["id"]
    read(un, d.tobytes())
    sh = {r["page"]: r for r in tradebid.documents(store.load_project(un), "26-electrical")["sheets"]}
    check("a drawing BidLine can't read is offered and says so; a readable one of another trade is not", sh[1]["suggested"] and "can't read" in sh[1]["why"] and not sh[2]["suggested"], sh)
    J("delete", V)
    check("deleting a bid takes it out of leveling", not any(b["bidder"] == "Lift Co" for b in store.load_project(gid)["bids"]))
    engine.JOBS[gid]["status"] = "running"
    J("put", G, {"lump": 1}, 409)
    engine.JOBS[gid]["status"] = "done"
    W = billing.client_words
    check("a client reads allowance, not the estimator's note about the price", W("Hangar door; fabric door that lifts, with motors, starter figure until a quote replaces it") == "Hangar door; fabric door that lifts, with motors, allowance"
          and W("Foodservice equipment item, average (quote required)") == "Foodservice equipment item, average (allowance)" and W("Stone column; built with a vibrating probe, quote line") == "Stone column; built with a vibrating probe, allowance")
    check("and what a line leaves out, in plain words", W("Boilers, condensing; about 500 MBH, set, piped and started, flue priced apart") == "Boilers, condensing; about 500 MBH, set, piped and started, flue not in this item"
          and W("HVAC controls, digital; per piece of equipment, when not in Division 25") == "HVAC controls, digital; per piece of equipment" and W("Brick coating; thin coats on damp brick a day apart") == "Brick coating; thin coats on damp brick a day apart")
    check("no line of the price list says quote or starter figure to a client", not [d for d in (W(x["desc"]) for x in store.load_data("assemblies.json")) if "starter figure" in d or "until a quote" in d or d.endswith((" quote", "quote line"))])
    p = store.new_project({"name": "School", "kind": "building", "sub_type": "school", "location": "Paterson, NJ", "gsf": 42000})
    b = tradebid.new_bid(p, "23-hvac")
    t = "".join(x.get_text() for x in pymupdf.open(stream=tradebid.proposal(p, b), filetype="pdf")).replace("\n", " ")
    check("a proposal without a company name yet still reads right", "We propose to furnish" in t and "for the HVAC work only" in t, t[:900])
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
