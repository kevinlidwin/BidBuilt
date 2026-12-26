"""Door hardware sets: what hangs, latches, closes and seals each door of the model, worked out from the door's type and the rooms
on its two sides. A first list for the owner and the hardware supplier. Makers, finishes and keying are left blank."""
import math
import re

CASED = "opening"

# function: (name, the usual wording for the lock, parts as (part, how many for a leaf, how many for the opening, remark))
SHOP = {
    "entrance": ("Entrance door, glass", [("Pivots or hinges, as the door maker supplies", 1, 0, "set"), ("Push bar inside, pull outside", 1, 0, ""), ("Deadlock with a cylinder outside", 0, 1, "opens from inside without a key whenever people are in"), ("Closer", 1, 0, ""), ("Stop", 1, 0, ""), ("Threshold, 1/2 in high at most", 0, 1, ""), ("Weatherstrip and bottom sweep", 0, 1, "set")]),
    "exit": ("Outside door", [("Hinges with fixed pins", 3, 0, ""), ("Lever lock, always free from inside", 0, 1, "locked outside, key outside"), ("Closer", 1, 0, ""), ("Stop or holder", 1, 0, ""), ("Kick plate, inside", 1, 0, ""), ("Threshold, 1/2 in high at most", 0, 1, ""), ("Weatherstrip and bottom sweep", 0, 1, "set"), ("Drip cap over the frame", 0, 1, "")]),
    "panic": ("Outside door with a panic bar", [("Hinges with fixed pins", 3, 0, ""), ("Panic bar, latches by itself", 0, 1, "lever and key outside; no bolt or other lock on this door"), ("Closer", 1, 0, ""), ("Stop or holder", 1, 0, ""), ("Kick plate, inside", 1, 0, ""), ("Threshold, 1/2 in high at most", 0, 1, ""), ("Weatherstrip and bottom sweep", 0, 1, "set"), ("Drip cap over the frame", 0, 1, "")]),
    "restroom": ("Restroom", [("Hinges", 3, 0, ""), ("Lever privacy lock", 0, 1, "shows when in use, opens from outside in an emergency"), ("Closer", 1, 0, ""), ("Wall stop", 1, 0, ""), ("Kick plate, push side", 1, 0, ""), ("Silencers in the frame", 0, 3, "")]),
    "storage": ("Storage or service room", [("Hinges", 3, 0, ""), ("Lever storeroom lock", 0, 1, "always locked outside, always free inside"), ("Closer", 1, 0, ""), ("Wall stop", 1, 0, ""), ("Silencers in the frame", 0, 3, "")]),
    "office": ("Private office", [("Hinges", 3, 0, ""), ("Lever office lock", 0, 1, "key outside, turn button inside"), ("Wall stop", 1, 0, ""), ("Silencers in the frame", 0, 3, "")]),
    "passage": ("Inside door that does not lock", [("Hinges", 3, 0, ""), ("Lever latch, no lock", 0, 1, ""), ("Closer", 1, 0, "leave out where the door stands open"), ("Wall stop", 1, 0, ""), ("Silencers in the frame", 0, 3, "")]),
    "overhead": ("Overhead door", [("Track, springs and rollers by the door maker", 0, 1, "set"), ("Slide bolt or motor lock", 0, 1, "")]),
}
HOME = {
    "entrance": ("Outside door", [("Hinges", 3, 0, ""), ("Entry lock with a lever or knob", 0, 1, ""), ("Deadbolt, turn button inside", 0, 1, ""), ("Threshold and weatherstrip", 0, 1, "set"), ("Door stop", 1, 0, "")]),
    "garage": ("Door between the garage and the house", [("Hinges, self-closing", 3, 0, "or a closer"), ("Entry lock that latches by itself", 0, 1, ""), ("Deadbolt, turn button inside", 0, 1, ""), ("Threshold and weatherstrip", 0, 1, "set")]),
    "privacy": ("Bedroom or bath", [("Hinges", 3, 0, ""), ("Privacy lock", 0, 1, "opens from outside in an emergency"), ("Door stop", 1, 0, "")]),
    "passage": ("Closet, hall or utility door", [("Hinges", 3, 0, ""), ("Passage latch, no lock", 0, 1, ""), ("Door stop", 1, 0, "")]),
    "folding": ("Closet pair", [("Top track, pivots and guides", 0, 1, "set"), ("Pull", 1, 0, "")]),
    "slider": ("Sliding glass door", [("Track, rollers, latch and pull by the door maker", 0, 1, "set"), ("Bar or pin lock", 0, 1, "")]),
    "overhead": ("Garage door", [("Track, springs and rollers by the door maker", 0, 1, "set"), ("Opener with a sensor near the floor each side", 0, 1, "set")]),
}
ORDER = ["entrance", "exit", "panic", "garage", "restroom", "privacy", "storage", "office", "passage", "folding", "slider", "overhead"]
STORE = ("storage", "stock", "janitor", "supplies", "mechanical", "electrical", "utility", " it")
CARRY = {"DOOR-HM": "one hardware allowance a leaf", "DOOR-WD": "one hardware allowance a leaf", "DOOR-ALUM": "hardware is part of the door's price", "DOOR-PAIR": "hardware of the second leaf",
         "DOOR-RES": "a prehung door: confirm that the lock is in it", "DOOR-RES-EXT": "a prehung door: confirm that the lock is in it", "DOOR-PATIO": "hardware comes with the door", "DOOR-GARAGE": "door with its opener", "HW-PANIC": "the panic bar", "DOOR-OH-SECT": "door with its track; an opener is not in it"}


def lived_in(B):
    """A house for the notes on its sheets: also one drawn by hand, by its rooms or its wood framing where the rooms have no names."""
    names = [e.get("name") or "" for e in B.m["els"] if e["kind"] == "room"]
    if is_home(B) or any(n.startswith(("Kitchen", "Living", "Family", "Laundry", "Garage", "Dining", "Bath")) for n in names):
        return True
    return not any(n and not n.startswith("Room") for n in names) and any(re.search(r"\bwood|\b2 ?x ?[468]\b", B.T[r["type"]]["name"].lower()) for r in B.R.values() if r["kind"] == "wall")


def is_home(B):
    return B.m.get("use") == "house" or any(e["kind"] == "room" and (e.get("name") or "").startswith(("Bedroom", "Primary bed", "Kitchen and")) for e in B.m["els"])


def _function(t, ext, rooms, home):
    nm, R = t["name"].lower(), [r.lower() for r in rooms]
    if not t.get("leaf"):
        if "overhead" in nm or "garage door" in nm:
            return "overhead"
        return "slider" if "slid" in nm and home else None            # a cased opening or a curtain has no hardware
    if home:
        if any("garage" in r for r in R) and len(R) > 1:
            return "garage"
        if ext:
            return "entrance"
        if "closet door" in nm or t["leaf"] == 2:
            return "folding"
        if any("bath" in r for r in R):
            return "privacy"
        if any(w in r for r in R for w in ("closet", "pantry", "laundry", "mechanical", "basement")):
            return "passage"
        return "privacy" if any("bedroom" in r for r in R) else "passage"
    if ext:
        return "entrance" if t.get("glass") else "panic" if "panic" in nm else "exit"
    if any(w in r for r in R for w in ("restroom", "toilet", "bath")):
        return "restroom"
    if any(w in " " + r for r in R for w in STORE):
        return "storage"
    if any(r.startswith("office") for r in R):
        return "office"
    return "passage"


def sets(B):
    """[{id, key, name, doors: [(mark, leaves)], parts: [(part, for each opening as text, total, remark)], carry}] in the order they are
    lettered, and {door id: set id}. An opening without a door is in neither."""
    if getattr(B, "hard", None):
        return B.hard
    home = is_home(B)
    book = HOME if home else SHOP
    where = {}
    for s in B.sol["spaces"]:
        if s["room"]:
            for o in s["open"]:
                where.setdefault(o, []).append(B.E[s["room"]].get("name") or "Room")
    got = {}
    for i, r in B.R.items():
        if r["kind"] != "door":
            continue
        t = B.T[r["type"]]
        ext = bool(B.T[B.E[B.E[i]["host"]]["type"]].get("ext")) and len(where.get(i, [])) < 2
        f = _function(t, ext, where.get(i, []), home)
        if f:
            got.setdefault((ORDER.index(f), int(t.get("leaf") or 1), f), []).append(i)
    out, of = [], {}
    for n, (key, ids) in enumerate(sorted(got.items()), 1):
        _, leaves, f = key
        name, parts = book[f]
        ids.sort(key=lambda i: str(B.marks[i]))
        rows = [(p, a * leaves + b, (a * leaves + b) * len(ids), why) for p, a, b, why in parts]
        if leaves == 2 and f in ("entrance", "exit", "storage", "passage", "office"):
            rows.append(("Flush bolts, top and bottom, on the second leaf", 1, len(ids), "none where both leaves must open freely"))
        codes = list(dict.fromkeys(c[0] for i in ids for c in B.T[B.R[i]["type"]].get("cost") or [] if c[0] in CARRY))
        q = {"id": f"HW-{n}", "key": f, "name": name + (", pair" if leaves == 2 and f != "folding" else ""), "doors": [str(B.marks[i]) for i in ids], "parts": rows,
             "carry": "; ".join(CARRY[c] for c in codes) or "nothing: the door's type has no price"}
        out.append(q)
        of.update({i: q["id"] for i in ids})
    B.hard = (out, of)
    return B.hard


def has(B):
    return bool(sets(B)[0])


def seals(B):
    """Outside doors whose price holds a hardware allowance but no threshold or weatherstrip."""
    _, of = sets(B)
    key = {q["id"]: q["key"] for q in sets(B)[0]}
    return [str(B.marks[i]) for i, s in of.items() if key[s] in ("entrance", "exit", "panic", "garage") and any(c[0] in ("DOOR-HM", "DOOR-WD") for c in B.T[B.R[i]["type"]].get("cost") or [])]


SHOP_NOTES = ["The lists follow each door's type and the rooms it joins. The owner and a hardware supplier choose makers, finishes and keying, and may move a door to another set.",
              "Where a wheelchair passes: levers or pulls that work with one hand and no tight grip, 34 to 48 in above the floor; a closer that takes 5 seconds or more from open to nearly shut; thresholds 1/2 in or lower; a smooth push side for the lowest 10 in (2010 ADA Standards, 404.2).",
              "A door people leave by opens from inside without a key or special knowledge. Panic bars are common where many people gather, as in assembly rooms and schools for 50 or more: the building department decides.",
              "A rated door needs a closer and a latch that catches, and hardware listed for fire doors. BidLine does not rate doors.",
              "Card readers, door motors and hold-opens are not on this list."]
HOME_NOTES = ["The lists follow each door's type and the rooms it joins. The owner chooses makers, finishes and keying, and may move a door to another set.",
              "The door between the garage and the house: solid wood or steel 1-3/8 in thick or a 20-minute door, closing by itself, and never into a bedroom (IRC R302.5.1; some states change it).",
              "At least one outside door opens from inside without a key or special knowledge, with a clear opening of 32 in.",
              "Smart locks, door bells and alarm contacts are not on this list."]


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    Q, of = sets(B)
    home = is_home(B)
    nw = 400 * k
    gap = 24 * k
    cols = 2
    cw = (x1 - x0 - nw - gap * cols) / cols
    est = lambda q: (len(q["parts"]) + sum(len(p[3]) > 34 for p in q["parts"]) * .7 + 4.4) * S["note"] * 1.75 * k
    ys, left = [y0] * cols, []
    for q in Q:
        c = min(range(cols), key=lambda j: ys[j])
        X = x0 + c * (cw + gap)
        if ys[c] + est(q) > y1:
            left.append(q["id"])
            continue
        some = ", ".join(q["doors"][:14]) + (f" and {len(q['doors']) - 14} more" if len(q["doors"]) > 14 else "")
        y, _ = D.table(sh, X, ys[c], cw, f"{q['id']}  {q['name']}", ["Part", "Each door", "In all", "Remarks"], [[p, n, m, why] for p, n, m, why in q["parts"]], [4.1, 1, .8, 3.6], y1)
        y = sh.para(X, y + 5 * k, f"{'Door' if len(q['doors']) == 1 else 'Doors'} {some}", cw, bold=True)
        y = sh.para(X, y, f"In the estimate: {q['carry']}.", cw, S["small"], color=D.MID)
        ys[c] = y + 20 * k
    nx = x1 - nw
    # one door with the usual heights, 1/2" = 1'-0"
    p = 36 * k
    dx, fy = nx + 120 * k, y0 + 46 * k + 7 * p
    dw, dh = (3.0, 7.0) if not home else (2.6667, 6.6667)
    sh.text(nx, y0 + S["head"] * k * .5, "WHERE IT GOES", S["head"], True)
    sh.line((nx, y0 + S["head"] * k * 1.35), (x1, y0 + S["head"] * k * 1.35), "medium")
    X = lambda a, b: (dx + a * p, fy - b * p)
    sh.line(X(-1.2, 0), X(dw + .25, 0), "heavy")
    sh.rect(*X(-.17, dh + .17), *X(dw + .17, 0), "medium")
    sh.rect(*X(0, dh), *X(dw, 0), "medium", fill=D.WHITE)
    say = []
    for z in (.92, dh / 2, dh - .58):                                 # hinges
        sh.rect(*X(-.06, z + .19), *X(.06, z - .19), "medium", fill=D.BLACK)
    say.append((X(.0, dh - .58), "Hinges, three"))
    sh.circle(X(dw - .23, 3.17), 3 * k, "medium", fill=D.WHITE)       # lever at 38 in
    sh.line(X(dw - .23, 3.17), X(dw - .62, 3.17), "heavy")
    say.append((X(dw - .23, 3.17), "Lever at 38 in"))
    if home:
        sh.circle(X(dw - .23, 3.67), 2.4 * k, "medium", fill=D.WHITE)
        say.append((X(dw - .23, 3.67), "Deadbolt at outside doors"))
    else:
        sh.rect(*X(.12, dh - .06), *X(1.0, dh - .28), "medium", fill=D.PALE)       # closer and its arm
        sh.line(X(.6, dh - .06), X(1.5, dh + .1), "medium")
        say.append((X(.9, dh - .17), "Closer, on the room side"))
        sh.rect(*X(.12, .87), *X(dw - .12, .04), "thin", fill=D.PALE)
        say.append((X(dw - .4, .5), "Kick plate, 10 in"))
    say.append((X(dw - .7, 0), "Threshold at outside doors"))
    V = _View(X, p)
    if not home:
        for a, b, off in ((0, 34 / 12, -.75), (0, 4.0, -1.35)):       # the band a hand must reach
            D.dim(sh, V, (0, a), (0, b), -off, f"{b * 12:.0f} in")
    lx = X(dw + .17, 0)[0] + 30 * k
    yy = None
    for at, t in sorted(say, key=lambda q: q[0][1]):
        y = at[1] if yy is None else max(at[1], yy + S["small"] * k * 1.8)
        sh.circle(at, 1.6 * k, "thin", fill=D.BLACK)
        sh.line(at, (lx - 5 * k, y), "thin")
        sh.text(lx, y, t, S["small"])
        yy = y
    y = fy + 24 * k
    sh.text(nx, y, "Scale " + sh.at("1/2\" = 1'-0\"") + ", heights to confirm with the supplier", S["small"], color=D.MID)
    y += 26 * k
    n = sum(len(q["doors"]) for q in Q)
    extra = seals(B)
    held = sum(c[1] == "count" and c[2] or 0 for i in of for c in B.T[B.R[i]["type"]].get("cost") or [] if c[0] in ("DOOR-HM", "DOOR-WD"))
    rows = [["Doors on this sheet", str(n)], ["Hardware allowances in the estimate", f"{held:g}"]]
    y, _ = D.table(sh, nx, y, nw, "Against the estimate", ["Item", "Count"], rows, [4, 1], y1)
    more = ["Each hollow metal or wood door carries one hardware allowance for hinges, lock and closer. It is one round figure for every set, so a plain door is carried high and a door with many parts low."] if held else ["The doors' own prices carry their hardware."]
    if extra:
        more.append(f"Not in the estimate: thresholds and weatherstrip at outside {'door' if len(extra) == 1 else 'doors'} {', '.join(extra)}. Add the line HW-SEALS, one for each.")
    more.append("Not in the estimate: keying (HW-KEYING, one for each lock)" + ("." if home else " and openers (DOOR-OPER)." if any(q["key"] == "panic" for q in Q) else ", panic bars (HW-PANIC) and openers (DOOR-OPER)."))
    if left:
        more.append("No room on this sheet for " + ", ".join(left) + ". Pick a larger sheet size.")
    got = sh.notes(nx, y + 18 * k, nw, "What the price holds", more, bottom=y1)
    sh.notes(nx, got[0] + 16 * k, nw, "Hardware notes", HOME_NOTES if home else SHOP_NOTES, bottom=y1)
    return left


class _View:
    def __init__(self, X, p):
        self.X, self.p = X, p

    def __call__(self, q):
        return self.X(q[0], q[1])
