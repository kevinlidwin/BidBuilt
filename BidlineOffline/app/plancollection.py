"""Rules for collecting plan sets, so a model does not learn one firm's drafting style.

The rules, by category of sheet: at least five drafting teams, no team over a fifth of the category, and about
70 / 15 / 15 between learning, checking and testing. Revisions, related projects and sets that share a firm stay in one
group, so a testing group holds only firms the learning group never saw. A set BidLine's rules were adjusted on can
never be in the testing group, because it is no longer unfamiliar.

The list itself is data/plan_collection.json: names, teams and counts, no drawings. Run this file for the report.
"""
from __future__ import annotations

import itertools
import json
import os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "plan_collection.json")
GROUPS = ("learning", "checking", "testing")


def load(path=PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def usable(data):
    """Sets that may be studied: not the permit-only one, not the ones skipped for their notices."""
    return [s for s in data["sets"] if s.get("use", "study") == "study"]


def balanced_size(counts, share):
    """The most sheets that can be kept so that no team is over its share of what is kept."""
    total = int(sum(counts))
    while total > 0:
        cap = int(total * share + 1e-9)
        if sum(min(c, cap) for c in counts) >= total:
            return total
        total -= 1
    return 0


def categories(data):
    """Each category against its target and the team rules."""
    rules, out = data["rules"], []
    for cat in data["categories"]:
        teams = {}
        for s in usable(data):
            for team, n in s["sheets"].get(cat["key"], {}).items():
                teams[team] = teams.get(team, 0) + n
        cap = int(cat["target"] * rules["max_team_share"] + 1e-9)
        counted = min(cat["target"], sum(min(n, cap) for n in teams.values()))
        short = cat["target"] - counted
        out.append({
            "key": cat["key"], "name": cat["name"], "target": cat["target"], "have": sum(teams.values()),
            "teams": dict(sorted(teams.items(), key=lambda kv: -kv[1])), "team_cap": cap, "counted": counted, "short": short,
            "balanced_now": min(cat["target"], balanced_size(teams.values(), rules["max_team_share"])),
            "enough_teams": len(teams) >= rules["min_teams"], "teams_missing": max(0, rules["min_teams"] - len(teams)),
            "met": short == 0 and len(teams) >= rules["min_teams"],
        })
    return out


def linked(data):
    """Sets that must stay together: same family, or a drafting team in common."""
    sets = usable(data)
    parent = {s["id"]: s["id"] for s in sets}

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i
    seen = {}
    for s in sets:
        keys = [("family", s["family"])] + [("team", t) for teams in s["sheets"].values() for t in teams]
        for k in keys:
            if k in seen:
                parent[root(s["id"])] = root(seen[k])
            seen[k] = s["id"]
    groups = {}
    for s in sets:
        groups.setdefault(root(s["id"]), []).append(s)
    return list(groups.values())


def split(data):
    """Learning, checking and testing groups, as near 70 / 15 / 15 in every category as whole groups of sets allow."""
    want = data["rules"]["split"]
    caps = {c["key"]: c["target"] * data["rules"]["max_team_share"] for c in data["categories"]}

    def weight(group):
        w = {}
        for s in group:
            for cat, teams in s["sheets"].items():
                w[cat] = w.get(cat, 0) + sum(min(n, caps[cat]) for n in teams.values())
        return w
    groups = linked(data)
    fixed = [weight(g) for g in groups if any(s.get("used_to_fix") for s in g)]
    free = sorted((g for g in groups if not any(s.get("used_to_fix") for s in g)), key=lambda g: g[0]["id"])
    free_w = [weight(g) for g in free]
    total = {c: sum(w.get(c, 0) for w in fixed + free_w) for c in caps}
    base = {c: sum(w.get(c, 0) for w in fixed) for c in caps}
    def spread(choice):
        got = {c: [base[c], 0, 0] for c in caps}
        for g, w in zip(choice, free_w):
            for c, n in w.items():
                got[c][g] += n
        miss = 0
        for c in caps:
            if total[c]:
                miss += sum((got[c][i] / total[c] - want[GROUPS[i]]) ** 2 for i in range(3))
                miss += 0.05 * (got[c][2] == 0)      # a category nobody tests is worse than an uneven one
        return miss, got
    if len(free) <= 8:
        pick = min(itertools.product(range(3), repeat=len(free)), key=lambda ch: spread(ch)[0])
    else:                                            # too many ways to try them all: move one or two groups at a time while it helps
        ends = []
        for start in range(3):
            now = [start] * len(free)
            score, better = spread(now)[0], True
            while better:
                better = False
                for a, b in itertools.combinations_with_replacement(range(len(free)), 2):
                    for ga, gb in itertools.product(range(3), repeat=2):
                        trial = list(now)
                        trial[a], trial[b] = ga, gb
                        miss = spread(trial)[0]
                        if miss < score - 1e-12:
                            now, score, better = trial, miss, True
            ends.append((score, now))
        pick = min(ends)[1]
    chosen = spread(pick)[1]
    where = {s["id"]: "learning" for g in groups for s in g}
    for g, grp in zip(pick, free):
        for s in grp:
            where[s["id"]] = GROUPS[g]
    share = {c: {GROUPS[i]: round(chosen[c][i] / total[c], 2) for i in range(3)} for c in caps if total[c]}
    return {"sets": where, "share": share}


def firms(data, group, where):
    return {t for s in usable(data) if where[s["id"]] == group for teams in s["sheets"].values() for t in teams}


def report(data=None):
    data = data or load()
    cats, sp = categories(data), split(data)
    learn, test = firms(data, "learning", sp["sets"]), firms(data, "testing", sp["sets"])
    return {
        "categories": cats, "target": sum(c["target"] for c in cats), "counted": sum(c["counted"] for c in cats),
        "groups": sp["sets"], "group_share": sp["share"], "testing_firms": sorted(test),
        "firms_in_both_learning_and_testing": sorted(learn & test),
        "layers": {s["id"]: s["layers"] for s in usable(data) if s["sheets"]},
        "held_back": [{"id": s["id"], "name": s["name"], "use": s["use"], "why": s["why"]} for s in data["sets"] if s.get("use", "study") != "study"],
        "names": {s["id"]: s["name"] for s in data["sets"]},
        "first_try": {s["name"]: s["first_try"] for s in data["sets"] if s.get("first_try")},
        "trained_on": 0,
        "note": "No model is trained on these plans. They are read to write BidLine's own rules and to test them. "
                "A public posting is not permission to train a commercial model.",
    }


def text(rep=None):
    rep = rep or report()
    lines = ["%d of %d sheets counted, no team over its share" % (rep["counted"], rep["target"])]
    for c in rep["categories"]:
        need = [] if c["met"] else ["%d more sheets" % c["short"]] * bool(c["short"]) + ["%d more teams" % c["teams_missing"]] * bool(c["teams_missing"])
        lines.append("%-34s %3d of %3d   %d teams%s" % (c["name"], c["counted"], c["target"], len(c["teams"]), "   needs " + ", ".join(need) if need else ""))
    for g in GROUPS:
        lines.append("%s: %s" % (g.capitalize(), "; ".join(rep["names"][i] for i, w in rep["groups"].items() if w == g) or "none"))
    return "\n".join(lines + [rep["note"]])


if __name__ == "__main__":
    print(text())
