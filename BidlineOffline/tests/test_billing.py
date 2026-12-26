"""Proposals, billing and QuickBooks for every build. Run: python tests/test_billing.py
  1. The company profile and the client: what is missing is reported before anything goes out.
  2. A data center project: the estimate's sections become the schedule of values; two payment applications with a change
     order, stored material and two retainage rates add up to the cent (summary lines 1-9 of the payment application).
  3. The four PDFs (proposal, estimate summary, progress invoice, change order) open and say the right amounts.
  4. QuickBooks Online CSVs: the invoice lines add up to the payment due, none negative, item names fit; customers and items.
  5. QuickBooks Desktop IIF: every transaction balances to zero, the estimate is non-posting, retainage has its own line.
  6. A retaining-wall project (the wall estimator's SOV lines and scope checklist) and a retail project (takeoff by division).
  7. A residential & commercial project (the development model's GMP lines, qualifications, exclusions, open alternates) and a
     FrameOps framing bid (its schedule of values, scope, exclusions, schedule and payment terms on the proposal), and
     FrameOps' business record: margins re-price every saved framing bid, the register lists them, the Excel workbook."""
import csv, io, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_billing_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import billing, server, store  # noqa: E402
import pymupdf  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


SECTIONS = [("SC", "Soft Costs / Pre-Construction", 110836618.2), ("01", "General Conditions & Requirements", 45174962.27),
            ("CX", "Commissioning & Testing", 51156675.9), ("03", "Concrete", 33466040.39), ("23", "HVAC / Cooling Systems", 237808460.4),
            ("26", "Electrical / Critical Power", 263036652.05), ("33", "Utilities", 63598602.38)]
TOTAL = round(sum(s[2] for s in SECTIONS), 2)


def dc_state():
    return {"model": "dc-1.0", "overrides": [], "total": TOTAL, "saved": "2026-12-03 10:00",
            "summary": {"project": "Ashburn DC1", "location": "Ashburn, VA", "total": TOTAL, "mw": 90, "gsf": 800000, "per_mw": TOTAL / 90,
                        "per_w": TOTAL / 90e6, "per_sf": TOTAL / 800000, "tdc": 1.55e9, "tdc_per_mw": 1.55e9 / 90, "archetype": "Hyperscale",
                        "tier": "Tier III", "redundancy": "N+1", "cooling": "Liquid-Cooled (DLC)", "density": "High (15–30 kW)",
                        "pricing_tier": "Low", "contingency": 0.1, "escalation": 0.035, "start": "2026-05-01", "finish": "Q3 2028",
                        "sections": [{"code": c, "name": n, "cat": "", "amount": a} for c, n, a in SECTIONS],
                        "allowances": [{"no": "1", "desc": "Owner-Furnished Equipment Allowance", "div": "27", "amount": 2500000}],
                        "alternates": [{"no": "ALT-06", "desc": "Lithium-Ion UPS Batteries (vs. VRLA)", "div": "26", "net": -2022857, "accepted": "No"}],
                        "assumptions": ["Pricing reflects market conditions as of the estimate date."], "inclusions": ["All civil work within the property line."],
                        "exclusions": ["Land acquisition and due diligence."],
                        "bench": [{"label": "Construction $/W vs North Virginia (T&T)", "ours": "$12.46/W", "theirs": "$11.80/W", "delta": "+5.6%",
                                   "note": "In line.", "source": "Turner & Townsend", "url": "https://www.turnerandtownsend.com/"}]}}


def iif_blocks(text):
    blocks, cur = [], None
    for line in text.split("\r\n"):
        f = line.split("\t")
        if f[0] == "TRNS":
            cur = [f]
        elif f[0] == "SPL" and cur is not None:
            cur.append(f)
        elif f[0] == "ENDTRNS" and cur is not None:
            blocks.append(cur)
            cur = None
    return blocks


def main():
    c = server.app.test_client()
    # 1. missing company and client
    pid = c.post("/api/projects", json={"name": "Ashburn DC1", "kind": "datacenter", "location": "Ashburn, VA", "state": "VA"}).get_json()["id"]
    check("a data center project is made with the datacenter type", store.load_project(pid)["info"]["kind"] == "datacenter")
    v = c.get(f"/api/projects/{pid}/billing").get_json()
    check("before an estimate is saved the page asks for the data center estimator, the company and the client",
          len(v["checks"]) == 3 and any("data center estimator" in x for x in v["checks"]), " / ".join(v["checks"]))
    r = c.get(f"/api/projects/{pid}/qb/customers.csv")
    check("a QuickBooks file without a client is refused with a reason", r.status_code == 400 and "client" in r.get_json()["error"].lower())
    r = c.put(f"/api/projects/{pid}/datacenter/state", json=dc_state())
    check("the data center estimator's state is saved with the project", r.status_code == 200 and store.load_project(pid)["dc_state"]["total"] == TOTAL)
    check("the project list shows the data center estimate", next(x for x in c.get("/api/projects").get_json() if x["id"] == pid)["total"] == TOTAL)
    c.put("/api/company", json={"name": "Sample Contractor LLC", "street": "100 Main Street", "city": "Anytown", "state": "NJ", "zip": "07000",
                               "phone": "(201) 555-0142", "contact": "Pat Example", "title": "Principal", "retainage_pct": 10})
    v = c.put(f"/api/projects/{pid}/billing", json={"client": {"name": "Confidential Hyperscaler LLC", "street": "21000 Atlantic Blvd", "city": "Dulles",
                                                                  "state": "VA", "zip": "20166"},
                                                       "contract": {"number": "DC1-GMP-001", "date": "2026-12-01", "retainage_pct": 10, "retainage_stored_pct": 5}}).get_json()
    check("with the company, client and estimate in place nothing is missing", v["checks"] == [], " / ".join(v["checks"]))

    # 2. schedule of values and two applications
    check("the schedule of values is the estimate's sections and adds up to the estimate",
          [x["code"] for x in v["sov"]] == [s[0] for s in SECTIONS] and abs(sum(x["value"] for x in v["sov"]) - TOTAL) < 0.01)
    v = c.post(f"/api/projects/{pid}/billing/apps", json={"period_to": "2026-12-31"}).get_json()
    check("the first application fixes the schedule of values it bills against", v["billing"]["sov"] is not None and len(v["apps"]) == 1)
    ids = [l["id"] for l in v["lines"]]
    c.put(f"/api/projects/{pid}/billing/apps/1", json={"pct": {i: 0.10 for i in ids}, "stored": {ids[3]: 250000}, "date": "2027-01-05"})
    v = c.post(f"/api/projects/{pid}/billing/co", json={"title": "Add a 2.5 MW generator bay", "amount": 4850000, "days": 21, "reason": "Owner request"}).get_json()
    co = v["cos"][-1]
    c.put(f"/api/projects/{pid}/cos/{co['id']}", json={"status": "approved"})
    v = c.post(f"/api/projects/{pid}/billing/apps", json={"period_to": "2027-01-31"}).get_json()
    lines = v["lines"]
    check("an approved change order is billed on its own line after the schedule of values", lines[-1]["id"] == "CO:" + co["id"] and lines[-1]["value"] == 4850000)
    pct = {l["id"]: 0.25 for l in lines}
    pct["CO:" + co["id"]] = 0.5
    v = c.put(f"/api/projects/{pid}/billing/apps/2", json={"pct": pct, "stored": {ids[3]: 100000}, "date": "2027-02-04"}).get_json()
    s1, s2 = v["apps"][0]["summary"], v["apps"][1]["summary"]
    exp_work1 = sum(round(x * 0.10, 2) for x in [s[2] for s in SECTIONS])
    check("application 1: completed = 10% of every line + $250,000 stored; retainage 10% of work + 5% of stored",
          abs(s1["completed"] - (exp_work1 + 250000)) < 0.02 and abs(s1["retainage"] - (exp_work1 * 0.10 + 12500)) < 0.05, f"{s1['completed']} {s1['retainage']}")
    work2 = sum(round(x * 0.25, 2) for x in [s[2] for s in SECTIONS]) + 0.5 * 4850000
    check("application 2: contract sum includes the change order, completed and stored to date add up",
          abs(s2["contract"] - (TOTAL + 4850000)) < 0.01 and abs(s2["completed"] - (work2 + 100000)) < 0.05, f"{s2['contract']} {s2['completed']}")
    check("application 2: previous certificates = application 1's earned less retainage; due = earned − previous",
          abs(s2["prev_certs"] - s1["earned"]) < 0.01 and abs(s2["due"] - (s2["earned"] - s2["prev_certs"])) < 0.01, f"{s2['prev_certs']} vs {s1['earned']}")
    check("application 2: balance to finish including retainage = contract − earned", abs(s2["balance"] - (s2["contract"] - s2["earned"])) < 0.01)
    check("invoice numbers: the prefix and the application number, 11 characters at most",
          s2["invoice_no"].endswith("-002") and len(s2["invoice_no"]) <= 11, s2["invoice_no"])
    r = c.delete(f"/api/projects/{pid}/billing/apps/1")
    check("an earlier application cannot be deleted", r.status_code == 400)

    # 3. PDFs
    p = store.load_project(pid)
    texts = {}
    for name, url in [("proposal", f"/api/projects/{pid}/billing/proposal.pdf"), ("estimate", f"/api/projects/{pid}/billing/estimate.pdf"),
                      ("invoice", f"/api/projects/{pid}/billing/invoice/2.pdf"), ("co", f"/api/projects/{pid}/billing/co/{co['id']}.pdf")]:
        r = c.get(url)
        ok = r.status_code == 200 and r.mimetype == "application/pdf"
        d = pymupdf.open("pdf", r.data) if ok else None
        # one line of text, ligatures spelled out (the PDF's text layer keeps "ﬁ" as one glyph)
        texts[name] = " ".join("\n".join(pg.get_text() for pg in d).replace("\ufb01", "fi").replace("\ufb02", "fl").split()) if d else ""
        check(f"{name} PDF opens ({d.page_count if d else 0} pages)", ok and d.page_count >= 1)
    t = texts["proposal"]
    check("the proposal names the company, the client and the base bid in figures and words",
          "Sample Contractor LLC" in t and "Confidential Hyperscaler LLC" in t and billing.money(TOTAL) in t and "Hundred" in t and "Acceptance" in t)
    check("the proposal lists the alternate (a deduct), the allowance, the exclusion and the schedule",
          "Deduct $2,022,857" in t and "Owner-Furnished Equipment Allowance" in t and "Land acquisition" in t and "Schedule" in t)
    t = texts["estimate"]
    check("the estimate summary has the sections, the $/MW and the cost check with its source",
          "Electrical / Critical Power" in t and "Per MW" in t and "Turner & Townsend" in t)
    t = texts["invoice"]
    check("the invoice shows the payment due and the continuation sheet with the change order line",
          billing.money(s2["due"]) in t and "Continuation sheet" in t and "Change order 1" in t and "CURRENT PAYMENT DUE" in t)
    t = texts["co"]
    check("the change order shows the contract sum before and after and the added time",
          billing.money(TOTAL) in t and billing.money(TOTAL + 4850000) in t and "+21 calendar days" in t)

    # the bid submission package: cover sheet and bid form, then the proposal letter and the estimate summary, numbered straight through
    r = c.get(f"/api/projects/{pid}/billing/bid_package.pdf")
    d = pymupdf.open("pdf", r.data) if r.status_code == 200 else None
    pages = [" ".join(pg.get_text().split()) for pg in d] if d else []
    t = " ".join(" ".join(pages).split())
    n_prop = pymupdf.open("pdf", c.get(f"/api/projects/{pid}/billing/proposal.pdf").data).page_count
    n_est = pymupdf.open("pdf", c.get(f"/api/projects/{pid}/billing/estimate.pdf").data).page_count
    check("the bid submission package holds the cover sheet, the bid form, the proposal and the estimate summary, in that order",
          d is not None and "BID SUBMISSION" in pages[0] and "BID FORM" in t and t.index("BID FORM") < t.index("PROPOSAL") < t.index("ESTIMATE SUMMARY")
          and d.page_count >= 2 + n_prop + n_est - 1, f"{d.page_count if d else 0} pages")
    check("its pages are numbered straight through", d is not None and f"Page {d.page_count} of {d.page_count}" in pages[-1]
          and "Page 1 of" in pages[0])
    check("the bid form gives the base bid in figures and words, the alternates and the addenda lines, and is signed by the bidder",
          billing.money(TOTAL) in t and "Hundred" in t and "Addenda received" in t and "Alternates" in t and "Bidder: Sample Contractor LLC" in t)
    r = c.get(f"/api/projects/{pid}/billing/bid_form.pdf")
    check("the bid form also comes on its own", r.status_code == 200 and r.mimetype == "application/pdf" and "BID FORM" in pymupdf.open("pdf", r.data)[0].get_text())

    # 4. QuickBooks Online
    r = c.get(f"/api/projects/{pid}/qb/invoices.csv")
    rows = list(csv.DictReader(io.StringIO(r.data.decode("utf-8-sig"))))
    by = {}
    for x in rows:
        by.setdefault(x["InvoiceNo"], []).append(float(x["ItemAmount"]))
    check("QBO invoices: one invoice per application, lines add up to each application's payment due",
          len(by) == 2 and abs(sum(by[s2["invoice_no"]]) - s2["due"]) < 0.01 and abs(sum(by[s1["invoice_no"]]) - s1["due"]) < 0.01,
          f"{ {k: round(sum(v), 2) for k, v in by.items()} } vs {s1['due']} / {s2['due']}")
    check("QBO invoices: no negative lines, quantity 1, not taxable, dates MM/DD/YYYY",
          all(float(x["ItemAmount"]) > 0 and x["ItemQuantity"] == "1" and x["Taxable"] == "N" and len(x["InvoiceDate"]) == 10 and x["InvoiceDate"][2] == "/" for x in rows))
    items = list(csv.DictReader(io.StringIO(c.get(f"/api/projects/{pid}/qb/items.csv").data.decode("utf-8-sig"))))
    names = {x["Product/Service Name"] for x in items}
    check("QBO products and services: one service per line, names of 31 characters or less with no colons, every invoice item exists",
          all(len(n) <= 31 and ":" not in n for n in names) and all(x["Type"] == "Service" for x in items) and {x["Item(Product/Service)"] for x in rows} <= names,
          f"{len(items)} items")
    cust = list(csv.DictReader(io.StringIO(c.get(f"/api/projects/{pid}/qb/customers.csv").data.decode("utf-8-sig"))))
    check("QBO customer: the client with its address", len(cust) == 1 and cust[0]["Name"] == "Confidential Hyperscaler LLC" and cust[0]["ZIP"] == "20166")

    # 5. QuickBooks Desktop
    r = c.get(f"/api/projects/{pid}/qb/quickbooks.iif")
    text = r.data.decode("cp1252")
    blocks = iif_blocks(text)
    hdr = text.split("\r\n")
    trns_cols = next(l for l in hdr if l.startswith("!TRNS")).split("\t")
    spl_cols = next(l for l in hdr if l.startswith("!SPL")).split("\t")
    ai, si_ = trns_cols.index("AMOUNT"), spl_cols.index("AMOUNT")
    sums = [round(float(b[0][ai]) + sum(float(x[si_]) for x in b[1:]), 2) for b in blocks]
    types = [b[0][trns_cols.index("TRNSTYPE")] for b in blocks]
    check("IIF: an estimate and two invoices, each transaction balancing to zero", types == ["ESTIMATE", "INVOICE", "INVOICE"] and all(abs(x) < 0.005 for x in sums),
          f"{types} {sums}")
    inv2 = blocks[2]
    ret = [x for x in inv2[1:] if x[spl_cols.index("INVITEM")] == "Retainage"]
    check("IIF: the invoice's amount is the payment due, the estimate posts to Estimates, retainage goes to Retainage Receivable",
          abs(float(inv2[0][ai]) - s2["due"]) < 0.01 and blocks[0][0][trns_cols.index("ACCNT")] == "Estimates"
          and len(ret) == 1 and ret[0][spl_cols.index("ACCNT")] == "Retainage Receivable" and abs(float(ret[0][si_]) - s2["ret_this"]) < 0.01)
    check("IIF: the account, customer and item lists come first", text.startswith("!ACCNT") and "\r\nCUST\tConfidential Hyperscaler LLC" in text and "INVITEM\tRetainage\tOTHC" in text)
    r = c.get(f"/api/projects/{pid}/qb/quickbooks.iif?accounts=0&estimate=0&apps=2")
    b2 = iif_blocks(r.data.decode("cp1252"))
    check("IIF options: no accounts, no estimate, only application 2", not r.data.startswith(b"!ACCNT") and [b[0][trns_cols.index("TRNSTYPE")] for b in b2] == ["INVOICE"])

    # 6. a retaining-wall project and a retail project
    wid = c.post("/api/projects", json={"name": "Route 23 walls", "kind": "walls", "location": "Wayne, NJ", "state": "NJ"}).get_json()["id"]
    sov = [{"desc": "Bonds & insurance", "value": 41250.0}, {"desc": "Mobilization", "value": 82500.0}, {"desc": "W-1 CIP Cantilever", "value": 1626250.0}]
    c.put(f"/api/projects/{wid}/walls/state", json={"model": "1.8", "overrides": [], "bid": 1750000.0,
                                                    "summary": {"location": "NJ | North New Jersey - union CBA rates", "face SF": 7000, "direct cost": 1500000,
                                                                "sov": sov, "scope": [{"item": "Dewatering", "status": "Excluded", "note": ""},
                                                                                      {"item": "Bid bond", "status": "Included", "note": ""}]}})
    v = c.get(f"/api/projects/{wid}/billing").get_json()
    check("a wall project's schedule of values is the wall estimator's SOV lines", [x["desc"] for x in v["sov"]] == [s["desc"] for s in sov] and v["basis"]["total"] == 1750000)
    check("its scope checklist gives the proposal's inclusions and exclusions", "Bid bond" in v["defaults"]["inclusions"] and "Dewatering" in v["defaults"]["exclusions"])
    r = c.get(f"/api/projects/{wid}/billing/proposal.pdf")
    check("the wall project's proposal opens", r.status_code == 200 and "1,750,000.00" in "".join(pg.get_text() for pg in pymupdf.open("pdf", r.data)))
    rid = store.new_project({"name": "Store 112 fit-out", "state": "NJ"})["id"]
    q = store.load_project(rid)
    q["info"]["kind"] = "retail"
    q["takeoff"] = [{"id": "t1", "code": "PART-362-2S", "desc": "Partition", "qty": 100, "unit": "SF", "total": 6000.0},
                    {"id": "t2", "code": "DOOR-HM", "desc": "Door", "qty": 2, "unit": "EA", "total": 4000.0}]
    q["totals"] = {"direct": 10000.0, "total": 12500.0}
    store.save_project(q)
    v = c.get(f"/api/projects/{rid}/billing").get_json()
    check("a retail project's schedule of values is its takeoff by division, markups spread so it adds to the estimate",
          abs(sum(x["value"] for x in v["sov"]) - 12500.0) < 0.01 and len(v["sov"]) >= 1, str([(x["code"], x["value"]) for x in v["sov"]]))
    # 7. a residential & commercial project and a FrameOps framing bid
    gid = c.post("/api/projects", json={"name": "Riverside Commons", "kind": "gc", "location": "New Rochelle, NY", "state": "NY"}).get_json()["id"]
    gl = [{"code": "03", "name": "Concrete", "amount": 9818904.0}, {"code": "06", "name": "Wood, Plastics & Composites", "amount": 15960064.0},
          {"code": "01", "name": "General conditions & general requirements", "amount": 6430749.0}, {"code": "FEE", "name": "Builder's fee", "amount": 4500705.0}]
    gt = sum(x["amount"] for x in gl)
    r = c.put(f"/api/projects/{gid}/gc/state", json={"model": "gc-1.0", "overrides": [], "total": gt, "focus": 13, "summary": {
        "project": "Sound Shore Lofts", "location": "New Rochelle", "total": gt, "detailed": True, "lines": gl, "gsf": 233857, "units": 236, "per_gsf": gt / 233857,
        "per_unit": gt / 236, "stage": "Construction documents", "cls": "Class 2", "type": "Type III-A over Type I podium", "basis": "The detailed GMP",
        "inclusions": ["Priced at Westchester open-shop rates"], "exclusions": ["Land, soft costs, financing"],
        "alternates": [{"no": "VE-1", "desc": "Thin-brick panel", "net": -235225, "accepted": "Accepted"}, {"no": "ALT-2", "desc": "Rooftop PV", "net": 532846, "accepted": "Open"}],
        "allowances": [{"desc": "Elevator pits", "amount": 165000}]}})
    v = c.get(f"/api/projects/{gid}/billing").get_json()
    check("a residential & commercial project's schedule of values is the GMP's lines and adds up to it", r.status_code == 200 and abs(sum(x["value"] for x in v["sov"]) - gt) < 0.01
          and len(v["sov"]) == 4 and abs(v["basis"]["total"] - gt) < 0.01, str([(x["code"], x["value"]) for x in v["sov"]]))
    check("its proposal carries the qualifications and exclusions, and only the open alternates", "Westchester" in v["defaults"]["inclusions"] and "financing" in v["defaults"]["exclusions"]
          and [a["desc"] for a in v["defaults"]["alternates"]] == ["ALT-2 Rooftop PV"], str(v["defaults"]["alternates"]))
    check("the project list shows the GMP", next(x for x in c.get("/api/projects").get_json() if x["id"] == gid)["total"] == gt)
    import framing  # noqa: E402
    fid = c.post("/api/projects", json={"name": "Harbor View Townhomes", "kind": "framing", "location": "Bayonne, NJ", "state": "NJ"}).get_json()["id"]
    biz = c.get("/api/framing/business").get_json()
    e = dict(biz["rates"], client="Sample Builders LLC", market="NYC five boroughs", type="Wood framing", basis="Labor and materials", laborMethod="Crew quote (hired crew)",
             crewQuote=96500, wood=18000, metal=0, wall=3200, sheath=21000, open=140, floors=3, selected="Target", status="Submitted")
    pr = framing.price(e, biz["settings"]["margins"])
    price = next(x["price"] for x in pr["scenarios"] if x["name"] == "Target")
    f = price / pr["direct"]
    lines = [{"code": "LAB", "name": "Framing labor", "amount": round((pr["labor"] + pr["burden"]) * f, 2)}, {"code": "MAT", "name": "Framing materials", "amount": round(pr["material"] * f, 2)},
             {"code": "EQP", "name": "Equipment and rentals", "amount": round((pr["equipment"] + pr["delivery"] + pr["supervision"]) * f, 2)}]
    lines[-1]["amount"] = round(lines[-1]["amount"] + round(price, 2) - sum(x["amount"] for x in lines), 2)
    c.put(f"/api/projects/{fid}/framing/state", json={"est": e, "proposal": {}, "total": price, "summary": {
        "lines": lines, "scope": "Wood framing for Harbor View Townhomes: 18,000 SF of wood framing.", "inclusions": ["Labor and materials in the accepted scope"],
        "exclusions": ["Firestopping", "Insulation"], "clarifications": "Concealed conditions require a change order.", "schedule": "Six weeks of framing",
        "terms": "Monthly progress billing; payment per executed subcontract", "quantities": [{"desc": "Wood framing", "qty": 18000, "unit": "SF"}], "type": "Wood framing",
        "basis": "Labor and materials", "selected": "Target", "margin": 22, "price": price}})
    v = c.get(f"/api/projects/{fid}/billing").get_json()
    check("a framing bid's schedule of values is FrameOps' lines, adding up to the price of its scenario", abs(sum(x["value"] for x in v["sov"]) - round(price, 2)) < 0.01
          and [x["code"] for x in v["sov"]] == ["LAB", "MAT", "EQP"] and "Price per SF framed" in str(v["basis"]["metrics"]), str([(x["code"], x["value"]) for x in v["sov"]]))
    r = c.get(f"/api/projects/{fid}/billing/proposal.pdf")
    t = "".join(pg.get_text() for pg in pymupdf.open("pdf", r.data)) if r.status_code == 200 else ""
    check("the framing proposal carries FrameOps' scope, exclusions, schedule and payment terms", "18,000 SF of wood framing" in t and "Firestopping" in t
          and "Six weeks of framing" in t and "payment per executed subcontract" in t, t[:200].replace("\n", " "))
    c.put("/api/framing/business", json={"settings": {"margins": dict(biz["settings"]["margins"], Target=25)}})
    st = store.load_project(fid)["fr_state"]
    new = next(x["price"] for x in framing.price(e, dict(biz["settings"]["margins"], Target=25))["scenarios"] if x["name"] == "Target")
    check("a new Target margin re-prices the saved framing bid and scales its schedule of values to the new price", abs(st["total"] - new) < 0.01
          and abs(sum(x["amount"] for x in st["summary"]["lines"]) - round(new, 2)) < 0.01, f"{st['total']:.2f} vs {new:.2f}")
    reg = c.get("/api/framing/register").get_json()
    check("the bid register lists the framing bid with its status and price", len(reg) == 1 and reg[0]["status"] == "Submitted" and abs(reg[0]["price"] - new) < 0.01)
    r = c.get(f"/api/projects/{fid}/framing/export.xlsx")
    import openpyxl  # noqa: E402
    wb = openpyxl.load_workbook(io.BytesIO(r.data)) if r.status_code == 200 else None
    check("FrameOps' Excel workbook has the estimate with live formulas, the register, crews, models and checklist, and the Names tab",
          wb is not None and wb.sheetnames == ["Estimate", "Markets", "Bid register", "Crews", "Financial model", "Checklist", "Names"]
          and any(isinstance(cell.value, str) and cell.value.startswith("=INDEX(") for row in wb["Estimate"].iter_rows() for cell in row), str(wb.sheetnames if wb else r.status_code))
    check("money in words", billing.money_words(1234.5) == "One Thousand Two Hundred Thirty-Four and 50/100 Dollars"
          and billing.money_words(2000000) == "Two Million and 00/100 Dollars", billing.money_words(1234.5))
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
