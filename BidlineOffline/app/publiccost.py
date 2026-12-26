"""What published estimates of public jobs carried for a trade, per square foot of building, beside a trade window's own price.

app/data/public_costs.json (built by packaging/trades/build_public_costs.py, where the sources are) holds jobs of a few
types of construction. An estimate often gives one amount for several trades (electrical with data and security), so a
trade is compared as part of the smallest group of trades that at least two jobs can be read for; the project's own side is
then the sum of the same windows. The amounts are a check on a price, never a price: nothing here changes a bid.
"""
import store
import trades

LOW, HIGH = 0.7, 1.5       # a window this far under the lowest job, or over the highest one, is worth a second look (the jobs are years old and far apart already)
AREA_TRADES = ("21-fire", "23-hvac", "26-electrical", "27-communications", "28-security")      # their calculators start from the floor area


def area(p):
    """The building's gross area in SF, or 0 when nobody has typed it."""
    try:
        return max(0.0, float(p["info"].get("gsf") or 0))
    except (TypeError, ValueError):
        return 0.0


def jobs(ty):
    return [j for j in store.load_data("public_costs.json")["jobs"] if ty in j["types"]]


def _psf(job, group):
    """What the job carried for exactly these trades, or None when one of its amounts reaches outside them or a trade is missing."""
    got, total = set(), 0.0
    for r in job["rows"]:
        ids = set(r["trades"])
        if ids <= group:
            got |= ids
            total += r["psf"]
    return round(total, 2) if got == group else None


def group_of(ty, tid):
    """(the trades to compare together, [(job, $ per SF)]) for one trade on this type of construction, or None."""
    js, best = jobs(ty), None
    for g in {frozenset(r["trades"]) for j in js for r in j["rows"] if tid in r["trades"]}:
        found = [(j, v) for j in js for v in [_psf(j, g)] if v is not None]
        rank = (min(len(found), 2), -len(g), len(found), sorted(g))
        if best is None or rank > best[0]:
            best = (rank, g, found)
    return best and (best[1], sorted(best[2], key=lambda x: x[1]))


def compare(p, ty, tid, totals, T=None):
    """The public side and this project's side for one trade. totals: the bid price of each trade that is being compared here.
    T: the list of trades when it is already read."""
    hit = group_of(ty, tid)
    if not hit:
        return None
    group, found = hit
    name = {t["id"]: t["name"] for t in T or trades.trades()}
    group = sorted(group, key=list(name).index)
    sf = area(p)
    lo, hi = found[0][1], found[-1][1]
    have = [t for t in group if totals.get(t)]
    ours = round(sum(totals[t] for t in have) / sf, 2) if sf and have else None
    out = {"with": [{"id": t, "name": name[t], "started": t in have} for t in group if t != tid], "low": lo, "high": hi, "sf": sf, "ours": ours,
           "low_cost": round(lo * sf) if sf else None, "high_cost": round(hi * sf) if sf else None, "flag": "",
           "jobs": [{**{k: j[k] for k in ("name", "place", "sf", "date", "stage", "source", "url")}, "survey": bool(j.get("survey")), "psf": v} for j, v in found]}
    # one job is too thin to call a price low or high, and so is a group with windows that nobody has started
    if ours is not None and totals.get(tid) and len(have) == len(group) and (len(found) > 1 or found[0][0].get("survey")):
        out["flag"] = "low" if ours < lo * LOW else "high" if ours > hi * HIGH else ""
    return out


def note(c, name):
    """The flag in words, for the list of things to settle."""
    if not c or not c["flag"]:
        return None
    both = f"{name} with {_and([w['name'] for w in c['with']])}" if c["with"] else name
    said = f"${c['low']:,.2f}" if c["low"] == c["high"] else f"${c['low']:,.2f} to ${c['high']:,.2f}"
    look = "Look for parts that are not in here yet." if c["flag"] == "low" else "Look for a quantity that is too large or in here twice."
    who = "the builders' survey" if c["jobs"][0]["survey"] else "public estimates of this type"
    return f"{both}: ${c['ours']:,.2f} a square foot of building, against {said} on {who}. {look}"


def _and(a):
    return a[0] if len(a) == 1 else ", ".join(a[:-1]) + " and " + a[-1]
