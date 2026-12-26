"""Questions to the knowledge library (app/lookup.py), the same in Python and in the Workbench's agent server, and beside the
documents' own answers. Run: python tests/test_lookup.py"""
import json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_lookup_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import docqa, knowledge, lookup, server, store, vision  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


# ---- 1. what it finds: the words that must stand in what the first three notes say
GOOD = [("How is suspended ceiling measured?", "ceiling"), ("What is retainage?", "retain"), ("How do I calculate board feet?", "board"),
        ("What goes in the general conditions?", "general conditions"), ("What is a schedule of values?", "schedule of values"),
        ("How do I estimate mortar for brick?", "mortar"), ("What is the swell of excavated soil?", "swell"), ("How is structural steel priced?", "steel")]
for q, word in GOOD:
    r = lookup.ask(q, 3)
    said = " ".join(n["title"] + " " + " ".join(n["text"]) for n in r["notes"]).lower()
    check(f"the library answers: {q}", r["found"] and word in said, "; ".join(n["title"][:50] for n in r["notes"]))
    check("   every note names its source", bool(r["notes"]) and all(n["sources"] and all(s["name"] for s in n["sources"]) for n in r["notes"]))
r = lookup.ask("What does O.C. mean?", 3)
check("an abbreviation is spelled out", r["found"] and any("On center" in a["meanings"] for a in r["abbr"]), str(r["abbr"]))
check("every answer says that it is general practice and the project's own documents govern", "govern" in r["answer"])

# the kind of answer asked for decides: how to measure, how long, what size. The first note must be one of these
BEST = [("How is a retaining wall footing measured?", ["KNW-EST-000319"]), ("How do I measure concrete footings?", ["KNW-EST-000319"]), ("How long does concrete take to cure?", ["KNW-MTH-001030"]),
        ("What is the curing time for concrete?", ["KNW-MTH-001030"]), ("How is excavation for a footing measured?", ["KNW-EST-000374"]), ("How is structural steel measured?", ["KNW-EST-000573", "KNW-EST-001118"]),
        ("How do I count doors?", ["KNW-EST-001135"]), ("How do you estimate paint gallons?", ["KNW-EST-000369"]), ("How do I take off suspended ceiling?", ["KNW-EST-000297"]),
        ("How deep should a footing be below frost?", ["KNW-GEO-001059", "KNW-GEO-001029"]), ("How long do submittals take to review?", ["KNW-CA-001051"]), ("What is a lien waiver?", ["KNW-CA-000009"])]
for q, want in BEST:
    r = lookup.ask(q, 3)
    check(f"the best note comes first: {q}", bool(r["notes"]) and r["notes"][0]["id"] in want, "; ".join(n["id"] for n in r["notes"]))
r = lookup.ask("How is a retaining wall footing measured?", 3)
check("a note named for just the thing asked about is still shown when none says how to measure it", any("dewatering" in (n["title"] + " ".join(n["text"])).lower() for n in lookup.ask("How do I estimate dewatering?", 3)["notes"]))
check("a note on walls that says nothing of measuring is left out", all(n["id"] != "KNW-ASM-001071" for n in r["notes"]))

# ---- 2. what it must not answer
BAD = ["How tall is the Eiffel Tower?", "Who won the 2018 World Cup?", "How do I bake a chocolate cake?", "What is the price of bitcoin?",
       "Who is the architect on this project?", "When are bids due?", "What finish is specified for the elevator cab interior?", "How long does it take asphalt to cool before traffic?", "What is the mayor's email address?"]
for q in BAD:
    r = lookup.ask(q, 3)
    check(f"the library says it has nothing: {q}", not r["found"] and not r["notes"] and not r["abbr"] and len(r["answer"]) > 10)

# ---- 3. the agent server reads the same library the same way
path = lookup.export()
stamp = os.stat(path).st_mtime_ns
check("the library is written for the agent server, and not again while nothing changed", os.path.isfile(path) and lookup.export() == path and os.stat(path).st_mtime_ns == stamp)
node = shutil.which("node")
if node:
    qs = [q for q, _ in GOOD + BEST] + [b for b in BAD if b] + ["What does O.C. mean?"]
    js = json.loads(subprocess.run([node, os.path.join(HERE, "..", "workbench-agent", "agent", "lookup.js"), path], input=json.dumps(qs), capture_output=True, text=True, encoding="utf-8", timeout=120).stdout)
    key = lambda x: (x["found"], [n["id"] for n in x["notes"]], [n["text"] for n in x["notes"]], x["abbr"])  # noqa: E731
    differ = [q for q, a in zip(qs, js) if key(a) != key(lookup.ask(q))]
    check("the agent server gives the same answers as Bidline", len(js) == len(qs) and not differ, str(differ))
else:
    print("SKIP  the agent server's side: Node.js is not installed")

# ---- 4. the route, and beside the documents' answer
c = server.app.test_client()
j = c.get("/api/knowledge/ask?q=How+is+suspended+ceiling+measured%3F").get_json()
check("Bidline's pages can ask the library", j["found"] and j["notes"][0]["sources"])
check("a note it names opens in the library", c.get(f"/api/knowledge/records/{j['notes'][0]['id']}").status_code == 200)
real = lookup.ask
lib = docqa._library("How is suspended ceiling measured?")
check("the documents' answer carries up to three library notes, numbered apart from its own pages", 1 <= len(lib["notes"]) <= 3 and [n["n"] for n in lib["notes"]] == [f"L{i + 1}" for i in range(len(lib["notes"]))])


def broken(*a, **k):
    raise RuntimeError("library out of reach")


lookup.ask = broken
b = docqa._library("anything at all")
lookup.ask = real
check("a library that cannot be read never stops the documents' answer", b["found"] is False and "out of reach" in b["answer"])
seen, chat = {}, vision.chat_json


def model(url, name, prompt, **k):
    seen["prompt"] = prompt
    return {"answer": seen["answer"], "confidence": "high"}


vision.chat_json = model
passages = [{"label": "A-101", "where": "note 4", "set": "Bid set", "text": "Suspended ceilings at 9'-0\" above finished floor."}]
st = {"ollama_url": "", "vision_model": "test"}
seen["answer"] = "Ceilings are at 9'-0\" [1]. General practice: measure by room area [L1] [L9]."
a = docqa._ai_answer("How is suspended ceiling measured?", passages, st, lib)
check("the local AI is given the notes as general practice, apart from the documents", "ONLY the numbered" in seen["prompt"] and "[1] (A-101" in seen["prompt"] and "[L1]" in seen["prompt"] and "say nothing about this project" in seen["prompt"])
check("it may cite a note it was given and no other", "[L1]" in a["answer"] and "[L9]" not in a["answer"] and a["cited"] == [1], a["answer"])
seen["answer"] = "Measure by room area [L1]."
try:
    docqa._ai_answer("How is suspended ceiling measured?", passages, st, lib)
    check("an answer resting on the library alone is not passed off as the documents'", False)
except ValueError as e:
    check("an answer resting on the library alone is not passed off as the documents'", "cited none" in str(e))
vision.chat_json = chat

print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)
