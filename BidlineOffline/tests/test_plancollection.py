"""The plan collection rules, and the checks a sheet's own yardsticks make on its scale note.
Run: python tests/test_plancollection.py"""
import copy, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_plancollection_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import engine, geometry, plancollection as pc, planchecks, server  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra and not ok else ""))
    if not ok:
        FAILS.append(label)


# ---------- the list that ships
data = pc.load()
rep = pc.report(data)
check("the targets come to 400 sheets", rep["target"] == 400)
check("no team counts for more than a fifth of its category's target", all(c["team_cap"] == c["target"] * 0.2 and c["counted"] <= sum(min(n, c["team_cap"]) for n in c["teams"].values()) for c in rep["categories"]))
check("a category is met only with its sheets and five teams", all(c["met"] == (c["short"] == 0 and len(c["teams"]) >= 5) for c in rep["categories"]))
check("no firm is in both the learning and the testing group", rep["firms_in_both_learning_and_testing"] == [] and rep["testing_firms"])
check("a set the rules were adjusted on is never in the testing group", all(rep["groups"][s["id"]] == "learning" for s in pc.usable(data) if s["used_to_fix"]))
held = {h["id"] for h in rep["held_back"]}
check("the permit-only set and the ones with notices are held back", {"H06", "H02", "H03", "T07"} <= held and not held & set(rep["groups"]))
check("every set says whether its layers are native or inferred", set(rep["layers"].values()) == {"native", "inferred"})
check("nothing is claimed as trained", rep["trained_on"] == 0)
r = server.app.test_client().get("/api/plan-collection")
check("the report is served", r.status_code == 200 and r.get_json()["counted"] == rep["counted"])

# ---------- the rules on a made-up list
fake = {"categories": [{"key": "a", "name": "A", "target": 100}], "rules": data["rules"], "sets": [
    {"id": str(i), "name": str(i), "family": "f%d" % i, "used_to_fix": i < 3, "layers": "native", "sheets": {"a": {"T%d" % i: 50}}} for i in range(5)]}
c = pc.categories(fake)[0]
check("five teams of fifty count twenty each and fill a hundred", c["have"] == 250 and c["counted"] == 100 and c["met"])
four = copy.deepcopy(fake); four["sets"].pop()
c = pc.categories(four)[0]
check("four teams never fill it, however many sheets they drew", not c["met"] and c["teams_missing"] == 1 and c["counted"] == 80 and c["balanced_now"] == 0)
kin = copy.deepcopy(fake); kin["sets"][4]["family"] = "f0"
check("a revision or related project follows its family into learning", pc.split(kin)["sets"]["4"] == "learning")
kin = copy.deepcopy(fake); kin["sets"][4]["sheets"]["a"] = {"T1": 9}
check("a set by a firm already in learning follows it", pc.split(kin)["sets"]["4"] == "learning")
many = copy.deepcopy(fake); many["sets"] = [{"id": str(i), "name": str(i), "family": "f%d" % i, "used_to_fix": i < 14, "layers": "native", "sheets": {"a": {"T%d" % i: 5}}} for i in range(20)]
share = pc.split(many)["share"]["a"]
check("many unfamiliar sets are still split close to 70, 15 and 15", all(abs(share[g] - w) < 0.03 for g, w in many["rules"]["split"].items()), share)
check("a set used only for checks counts toward nothing", all(s["id"] not in rep["groups"] for s in data["sets"] if s.get("use") == "checks_only") and any(s.get("use") == "checks_only" and s.get("first_try") for s in data["sets"]))
check("with two unfamiliar firms, one is kept for testing", "testing" in pc.split(fake)["sets"].values())

# ---------- print size and road sheet numbers, on sheets drawn here
def sheet(step, note='SCALE: 1" = 20\'', extra=()):
    d = pymupdf.open(); p = d.new_page(width=1224, height=792)
    p.insert_text((80, 700), note, fontsize=8)
    for i in range(6):
        if step:
            p.insert_text((100 + i * step, 300), "%d+00" % (10 + i), fontsize=8)
    for x, y, t, h in extra:
        p.insert_text((x, y), t, fontsize=h)
    p.d = d
    return p


def scale(p):
    t = p.get_text(); a, l = geometry.detect_scale(t)
    return planchecks.check(a, l, t, p)


ppf, _, why = scale(sheet(180))
check("a half-size print is found by its stations", abs(ppf - 1.8) < 0.01 and "half" in why.lower(), (ppf, why))
ppf, _, why = scale(sheet(0))
check("a sheet with nothing to check it by keeps its note", abs(ppf - 3.6) < 0.01 and not why, (ppf, why))
ft = 1 / 0.05556
p = sheet(0, '1/2" = 1\'-0"', [(100, 200, '1/2" = 1\'-0"', 8), (100, 720, '1/4" = 1\'-0"', 8)] + [(100 + n * ft, 740, "%d'" % n if n else "0", 8) for n in (0, 2, 4, 8)])
check("a graphic bar that belongs to another view flags nothing", not scale(p)[2], scale(p))
check("2C-5 under SHEET NO. at the top right", engine.guess_sheet_no(sheet(0, "", [(1150, 24, "SHEET NO.", 6), (1152, 38, "2C-5", 10)])) == "2C-5")
check("the number under SHEET NO. beside TOTAL SHEETS", engine.guess_sheet_no(sheet(0, "", [(1090, 740, "TOTAL", 6), (1090, 747, "SHEETS", 6), (1130, 740, "SHEET", 6), (1132, 747, "NO.", 6), (1096, 762, "54", 8), (1136, 762, "12", 8)])) == "12")
print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED: %s" % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
