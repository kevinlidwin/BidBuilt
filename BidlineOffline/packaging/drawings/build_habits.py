"""Builds app/data/drawing_habits.json: the habits BidLine's drawing generator starts with, measured from plan sets.

    python packaging/drawings/build_habits.py set1.json set2.json ... [--rooms rooms.json]

Each set file is drawlearn.measure_pdf()'s answer saved as JSON. rooms.json holds the middle room sizes of a floor plan
collection. Only numbers go in: no drawing, detail or sentence from any set."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
args = sys.argv[1:]
rooms = {}
if "--rooms" in args:
    i = args.index("--rooms")
    with open(args[i + 1], encoding="utf-8") as f:
        d = json.load(f)
    rooms = {k: d[k]["sf"][2] for k in ("bed1", "bed", "bath")}
    args = args[:i] + args[i + 2:]
sets = []
for p in args:
    with open(p, encoding="utf-8") as f:
        sets.append(json.load(f))
out = {"about": "How finished plan sets are laid out, measured by drawlearn.py. Numbers only: no drawing, detail or text from any set is stored here.",
       "rooms_about": "rooms: BidLine's own starting sizes, SF. rooms_collection: middle sizes from ResPlan (17,000 apartment plans, github.com/m-agour/ResPlan; its files disagree on CC BY 4.0 or CC BY-NC-SA 4.0, so treat these three numbers as noncommercial). Delete rooms_collection to remove them.",
       "rooms": {"living": 300, "kitchen": 235, "bed1": 195, "bed": 132, "bath": 52, "laundry": 60, "den": 125, "office": 125, "conference": 220, "reception": 200, "breakroom": 190}, "rooms_collection": rooms, "sets": sets}
with open(os.path.join(ROOT, "app", "data", "drawing_habits.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1)
print(len(sets), "sets")
