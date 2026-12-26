"""The plan sources directory (app/plansources.py, /api/plan-sources, the #plans page).
Run: python tests/test_plansources.py   (reads app/data/plan_sources.json, the catalog the user supplied; downloads nothing)"""
import json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_plans_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import plansources, server  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def main():
    raw = json.load(open(plansources.DATA, encoding="utf-8"))
    recs = raw["records"]
    check("the catalog is installed", plansources.available())
    check("70 entries, each with a unique id", len(recs) == 70 and len({r["id"] for r in recs}) == 70, len(recs))
    m = plansources.meta()
    check("meta counts follow the catalog", (m["entries"], m["starters"], m["unverified"]) == (70, 8, 63), (m["entries"], m["starters"], m["unverified"]))
    check("every clearance code is known", m["unrecognised_clearance"] == [], m["unrecognised_clearance"])
    check("nothing is cleared for training", m["cleared_for_training"] == 0)

    # 1 use limits: reading for practice is a different use from shipping or training
    for r in recs:
        c = plansources.get(r["id"])["clearance"]
        if c["ship_in_bidline"] != "no" or c["train_a_model"] != "no":
            check(f"{r['id']} is not cleared to ship or train", False, c)
            break
    else:
        check("every entry reports ship = no and train = no", True)
    ask = sorted(r["id"] for r in recs if plansources.get(r["id"])["clearance"]["read_for_practice"] != "yes")
    check("written-permission, permit-only and controlled entries say ask first", ask == ["H06", "S03", "S11", "T07"], ask)
    check("noncommercial datasets keep their terms", plansources.get("A01")["training_clearance"] == "noncommercial_terms"
          and "noncommercial" in plansources.get("A02")["training_clearance"], (plansources.get("A01")["training_clearance"], plansources.get("A02")["training_clearance"]))
    check("rights notes are kept word for word", all(plansources.get(r["id"])["rights_note"] == r["rights_note"] for r in recs))

    # 2 links: only http(s) URLs reach the page
    bad = [l["url"] for r in recs for l in plansources.get(r["id"])["links"] if not re.match(r"^https?://", l["url"])]
    check("every link served is http(s)", not bad, bad[:3])

    # 3 search and filters
    allr = plansources.search()
    check("unfiltered search returns all 70, reading order first", len(allr) == 70 and [s["id"] for s in allr[:8]] == raw["reading_order"], [s["id"] for s in allr[:8]])
    st = plansources.search(starter=True)
    check("starter filter returns the 8 starter sets", sorted(s["id"] for s in st) == sorted(r["id"] for r in recs if r["starter"]), [s["id"] for s in st])
    check("group filter", {s["group"] for s in plansources.search(group="Schools")} == {"Schools"} and len(plansources.search(group="Schools")) == 13)
    check("discipline filter", all("HVAC" in s["disciplines"] for s in plansources.search(discipline="HVAC")) and len(plansources.search(discipline="HVAC")) == 15)
    check("word search", [s["id"] for s in plansources.search(q="fishkill sewer")] == ["M01"], [s["id"] for s in plansources.search(q="fishkill sewer")])
    check("clearance filter", [s["id"] for s in plansources.search(clearance_code="controlled_access")] == ["S11"])
    check("unknown id returns None", plansources.get("Z99") is None)
    f = plansources.facets()
    check("facets cover groups and disciplines", len(f["group"]) == 7 and sum(n for _, n in f["group"]) == 70 and f["discipline"][0][0] == "Civil", f["group"])

    # 4 the API and the page
    c = server.app.test_client()
    r = c.get("/api/plan-sources")
    d = r.get_json()
    check("GET /api/plan-sources", r.status_code == 200 and len(d["records"]) == 70 and d["meta"]["cleared_for_training"] == 0, r.status_code)
    r = c.get("/api/plan-sources?group=Retail&starter=1")
    check("GET with filters", r.status_code == 200 and {x["id"] for x in r.get_json()["records"]} == {"T01", "T03"}, [x["id"] for x in r.get_json()["records"]])
    r = c.get("/api/plan-sources/t07")
    check("GET one entry (case-insensitive id)", r.status_code == 200 and r.get_json()["clearance"]["read_for_practice"] == "ask first", r.status_code)
    check("GET an unknown entry is 404", c.get("/api/plan-sources/Q42").status_code == 404)
    page = open(os.path.join(HERE, "..", "app", "static", "index.html"), encoding="utf-8").read()
    check("the start page has the Plan sources screen and nav item", "async function vPlans" in page and '["plans","Plan sources"]' in page and "plans:vPlans" in page)

    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
