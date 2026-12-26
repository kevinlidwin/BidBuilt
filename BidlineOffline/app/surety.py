"""How sure BidLine is of what it measured on a building's plans, in plain words, before anyone uses the price.

  judge(p)    {"level": "unsure" | "check" | "steady", "says": one sentence, "why": [{"what", "do"}], "sheets": [...]}

"unsure" means a fault here moves the price a lot: a floor that was not found, an outline with large gaps, a sheet that may not
be a floor plan, a remodel whose new walls could not be told from the old ones. "check" is for what was assumed."""
import re
import numpy as np

import elevations
import planfix
import proof
import woodwalls as W

SAYS = {"unsure": "BidLine is not sure of these walls. Do not use this price until you have looked at the points below.",
        "check": "Most walls were read, but BidLine is not sure of everything or assumed some things. Look at the points below before you use the price.",
        "steady": "The walls read cleanly: every floor found, outlines closed. Still compare one or two dimensions with the drawings."}
FLOORS = ("basement", "ground", "first", "second", "third", "fourth", "attic")


def _touching(P):
    """A number for each wall, the same for walls that meet. P: ends in feet."""
    n = len(P)
    lo, hi = np.minimum(P[:, :2], P[:, 2:]) - 0.7, np.maximum(P[:, :2], P[:, 2:]) + 0.7
    near = ((lo[:, None] <= hi[None]) & (lo[None] <= hi[:, None])).all(2)
    part = list(range(n))
    for i in range(n):
        seen, todo = {i}, [i]
        if part[i] != i:
            continue
        while todo:
            for j in np.nonzero(near[todo.pop()])[0].tolist():
                if j not in seen:
                    seen.add(j)
                    todo.append(j)
        for j in seen:
            part[j] = i
    return part


def outline(s, all_plans=False):
    """(feet of outside wall found, feet round the plans on the sheet at the least): the box round a plan is the shortest its
    outside can be. all_plans: also those with no outside wall found."""
    from PIL import Image, ImageDraw
    from scipy import ndimage
    ppf, walls = s.get("ppf") or 0, s.get("walls") or []
    if not ppf or not walls:
        return 0, 0
    P = []
    for w in walls:
        P.append((*w["p"][0], *w["p"][1]) if w["o"] == "x" else (w["a"], w["c"], w["b"], w["c"]) if w["o"] == "h" else (w["c"], w["a"], w["c"], w["b"]))
    P = np.array(P, float) / ppf
    # strips by themselves with no outside wall in them, such as the rules of a table beside the plan, are not the building
    part, tot = _touching(P), sum(w["len_ft"] for w in walls)
    keep = np.ones(len(walls), bool)
    for k in set(part):
        on = [i for i, q in enumerate(part) if q == k]
        if not any(walls[i].get("outside") for i in on) and sum(walls[i]["len_ft"] for i in on) < 0.2 * tot:
            keep[on] = False
    walls, P = [w for w, q in zip(walls, keep) if q], P[keep]
    if not walls:
        return 0, 0
    lo = np.minimum(P[:, :2], P[:, 2:]).min(0) - 6
    hi = np.maximum(P[:, :2], P[:, 2:]).max(0) + 6
    if max(hi - lo) > 1500:
        return 0, 0
    im = Image.new("L", tuple(int(v) + 1 for v in hi - lo), 0)
    pen = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in P:
        pen.line([x0 - lo[0], y0 - lo[1], x1 - lo[0], y1 - lo[1]], fill=1)
    lab, n = ndimage.label(ndimage.binary_dilation(np.asarray(im) > 0, iterations=4))
    mid = ((P[:, :2] + P[:, 2:]) / 2 - lo).astype(int)
    of = lab[mid[:, 1].clip(0, lab.shape[0] - 1), mid[:, 0].clip(0, lab.shape[1] - 1)]
    found = least = 0.0
    for k in range(1, n + 1):
        on = of == k
        if not on.any():
            continue
        size = np.maximum(P[on][:, :2], P[on][:, 2:]).max(0) - np.minimum(P[on][:, :2], P[on][:, 2:]).min(0)
        ws = [w for w, q in zip(walls, on) if q]
        out = W.run_through({**s, "walls": ws}, every="all")
        if min(size) < 8 or sum(w["len_ft"] for w in ws) < 40 or not (out or all_plans):      # a shed, a fence or a loose line, not a floor
            continue
        found += out
        least += 2 * float(size.sum())
    return found, least


def _list(names):
    names = list(names)
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


FEW = 10            # walls on the priced sheets of a house: fewer is too few to be sure of


def _nothing(p):
    """Said when there are building drawings and no wall came out of them."""
    live = [s for s in W._live(p) if s.get("kind") == "drawing"]
    plans = [s for s in live if s.get("discipline") == "Architectural" or s.get("ppf") and not s.get("discipline") or any(re.search(r"FLOOR\s+PLAN", t, re.I) for t in (s.get("plans") or []) + [s.get("title") or ""])]
    if any(t.get("method") not in ("schedule", "geometry") for t in p.get("takeoff") or []):         # measured by hand
        return None
    held = [s for s in live if s.get("walls")]
    if held:
        what = f"Walls were found on {_list([s.get('sheet_no') or s.get('title') or s['id'] for s in held][:4])}, but BidLine takes none of them for a wall to build."
        return {"level": "unsure", "says": "No walls are in the price.", "why": [{"what": what, "do": "Look for the floor plans on the Sheets page. Check their titles and scales, or measure the walls in the Workbench.", "bad": True}],
                "sheets": [], "old_ft": 0, "all_ft": 0, "remodel": False, "price_existing": False}
    if not plans:
        return None
    why = []
    scans, bare = [s for s in plans if not s.get("vector") and not s.get("pictured")], [s for s in plans if not s.get("ppf")]
    if scans:
        why.append({"what": f"{len(scans)} of {len(plans)} building drawings are scans or photos, with no lines Bidline can measure.", "do": "Ask for the PDF saved from the drawing program.", "bad": True})
    if bare:
        why.append({"what": f"No scale was found on {len(bare)} of {len(plans)} building drawings.", "do": "Set the scale on the Sheets page, then build the takeoff again, or measure the walls in the Workbench.", "bad": True})
    if not why:
        why.append({"what": "BidLine found drawings with a scale, but no floor plan it could measure walls on.", "do": "Look for the floor plans on the Sheets page, and check their titles.", "bad": True})
    return {"level": "unsure", "says": "No walls were found on these drawings, so none are in the price.", "why": why, "sheets": [], "old_ft": 0, "all_ft": 0, "remodel": False, "price_existing": False}


def judge(p):
    """How sure the wall quantities are, or None when the drawings are not of a building."""
    if not any(t.get("method") == "geometry" for t in p.get("takeoff") or []):
        return _nothing(p)
    wood = W.framing(p)
    live = [s for s in W._live(p) if s.get("kind") == "drawing"]
    if wood == "wood":
        ids = W.counted(p)
    else:
        ids = list(dict.fromkeys(q["sid"] for t in p["takeoff"] if t.get("method") == "geometry" for q in t.get("trace") or []))
    use = [s for i in ids for s in live if s["id"] == i]
    if not use:
        return _nothing(p) if wood == "wood" else None      # its walls are only on a site plan
    bad, look = [], []
    name = lambda s: s.get("sheet_no") or s.get("title") or s["id"]
    house = wood == "wood"

    mine = {s["id"] for s in use if planfix.traced(s)}          # outside walls you traced: what was read there is not doubted
    chosen = bool(planfix.picked(p))

    # the floors
    have = set().union(*(W.stories(s) for s in use))
    told = {}
    for s in live:
        for t in s.get("plans") or [s.get("title") or ""]:
            if (re.search(r"PLAN", t, re.I) or t in (s.get("plans") or []) and re.search(r"PLAN", s.get("title") or "", re.I) and re.search(r"FLOOR|LEVEL|STOR(?:E)?Y", t, re.I)) and not W.TRADE.search(t) and not W.NO_FLOOR.search(t) and not (W.BEFORE.search(t) and not re.search(r"\bNEW\b|PROPOSED", t, re.I)):
                for f in W.stories({"title": t}):
                    if f in FLOORS:
                        told.setdefault(f, name(s))
    if house and not chosen:
        lost = [f for f in FLOORS if f in told and f not in have]
        if lost:
            bad.append((f"The drawings show a {_list(lost)} floor plan ({_list(sorted({told[f] for f in lost}))}), and its walls are not in the price.", "Measure it in the Takeoff Workbench, or check the scale of that sheet on the Sheets page."))
        seen = set().union(set(), *(W.stories(s) for s in live if W.was(s) and s.get("walls"))) & set(FLOORS) - have - set(lost)
        if seen and have & set(FLOORS):
            look.append((f"The {_list([f for f in FLOORS if f in seen])} floor is only on an existing or demolition plan, so nothing on it is priced.", "If there is new work on that floor, find its new plan on the Sheets page."))
        if not lost and have & {"second", "third"} and "first" not in have and not any(q.get("remodel") for q in live):
            bad.append(("An upper floor is priced and no first floor plan was found.", "Look for the first floor plan on the Sheets page. Check its title and scale, or measure it in the Takeoff Workbench."))
    for s in use:
        if chosen or s["id"] in mine:
            continue
        t = W.titles(s)
        heads = [q for q in [*(s.get("plans") or []), s.get("title") or ""] if re.search(r"\bPLANS?\b|FLOOR|LEVEL|STOR(?:E)?Y|ATTIC|BASEMENT|BSMT", q, re.I)]
        if not any(not W.TRADE.search(re.sub(r"FURNITURE", "", q, flags=re.I)) for q in heads):
            bad.append((f"The walls come from {name(s)}, and its title does not say that it is a floor plan.", "Open the sheet. If it is not the plan to build from, delete its walls or mark it replaced."))
        elif W.no_floor(s):
            bad.append((f"The walls come from {name(s)}, which shows framing or foundations and not the finished floor.", "Look for the floor plan, and check its title and scale."))
        elif W.was(s):
            bad.append((f"The walls come from {name(s)}, a plan of what is there now or is taken down.", "Look for the plan of the new work, and check its scale."))

        old = [q for q in heads if W.BEFORE.search(q) and not re.search(r"\bNEW\b|PROPOSED", q, re.I)]
        if len(old) > 1 and len(old) < len(heads) and not p["info"].get("price_existing"):
            bad.append((f"{name(s)} shows {len(old)} plans of the house as it is beside the new one, and some of their walls may be in the price.", "Take out the walls of the existing plans on the Takeoff page."))
    if wood == "metal" and p["info"].get("studs") != "metal" and not sum((s.get("framing") or {}).get("metal", 0) for s in live):
        rooms = [r.get("name") or "" for s in use for r in (s.get("spaces") or {}).get("rooms", [])]
        if any((s.get("framing") or {}).get("home") for s in live) or sum(bool(re.search(r"\bBED|BEDROOM|\bBATH|KITCHEN|LIVING|DINING|LAUNDRY|PANTRY", q, re.I)) for q in rooms) >= 3:
            bad.append(("This looks like a home, and its walls are priced as metal studs, because the drawings do not say what they are.", "If the house is wood framed, the wall items and the wall height have to be changed on the Takeoff page."))

    # the outlines
    for s in use if house else []:
        if W.stories(s) == {"basement"} or s["id"] in mine:
            continue
        got, least = outline(s)
        if s.get("told") and not any(w["code"] in W.WALLS for w in s["walls"]):         # nothing on this floor is priced
            if got < 0.82 * least:
                look.append((f"Nothing on {name(s)} is priced: every wall found there is an existing one, and some outside wall was not found.", "Look at the sheet for new walls."))
        elif least and got < 0.75 * least or not least:
            bad.append((f"Only about {got:,.0f} ft of outside wall was found on {name(s)}" + (f"; a plan this size has at least {least:,.0f} ft." if least else "."), "Look at the marked walls on the Sheets page and add what is missing in the Takeoff Workbench."))
        elif got < 0.82 * least:
            look.append((f"Some outside wall may be missing on {name(s)}: about {got:,.0f} of {least:,.0f} ft was found.", "Look at the marked walls on the Sheets page."))
    for s in use if house else []:
        if s["id"] in mine:
            continue
        ft = proof.beside(s)
        if ft >= 24:
            bad.append((f"On {name(s)} about {ft:,.0f} ft of new outside wall runs close along another wall. It may be an eave, a lower roof or a deck.", "Take it out on the Takeoff page if it is not a wall."))
        ft = sum(w["len_ft"] for w in s["walls"] if w["code"] in W.WALLS and w["thick_in"] > 16)
        if ft >= 20 and W.stories(s) & {"second", "third", "attic"} and not W.stories(s) & {"basement", "first"}:
            bad.append((f"{name(s)} has {ft:,.0f} ft of priced wall more than 16 inches thick, which upper floors of wood houses do not have. It may be the edge of a roof.", "Look at the thick walls on the Sheets page."))
    size = {name(s): outline(s)[1] for s in use if s["id"] not in mine and not W.stories(s) & {"basement", "attic"} and outline(s)[1]} if house else {}
    if len(size) > 1 and max(size.values()) > 2.2 * min(size.values()):
        a, b = max(size, key=size.get), min(size, key=size.get)
        bad.append((f"{a} measures more than twice as far round as {b}. One of them may have extra drawings on it or a wrong scale.", "Check both sheets on the Sheets page."))

    # against what else is printed on the sheets
    if house and any(s.get("proof") for s in use):
        checks, short = 0, set()
        for s in use:
            q = s.get("proof")
            if not q:
                continue
            checks += q["ends"] + q["rooms"]
            got, least = outline(s)
            if s["id"] in mine:
                q = {**q, "ends": 0, "rooms": 0, "open": []}
            if q["ends"] >= 8 and (q["ends_ok"] < 0.35 * q["ends"] or q["ends_ok"] < 0.7 * q["ends"] and got < 0.85 * least):
                bad.append((f"{q['ends'] - q['ends_ok']} of {q['ends']} places on {name(s)} where a printed dimension starts or ends have no wall there, so walls are missing or the scale is wrong.", "Compare the marked walls with the drawing on the Sheets page."))
            if q["rooms"] >= 5 and q["rooms_ok"] < 0.7 * q["rooms"]:
                bad.append((f"{q['rooms'] - q['rooms_ok']} of {q['rooms']} named rooms on {name(s)} do not have walls round them, so walls are missing.", "Compare the marked walls with the drawing on the Sheets page."))
            priced = lambda w: w["code"] in W.WALLS
            ring = sorted({t.lower() for t, x, y in q["open"] if proof.sides(s, x, y, priced) == 4})
            if ring:
                bad.append((f"On {name(s)} walls are priced all round what the plan calls {_list(ring)}.", "Take those walls out on the Takeoff page if they are railings, edges or foundations."))
            all_ft = sum(w["len_ft"] for w in s["walls"])
            if q["footprint"] and s["id"] not in mine and all_ft > 0.42 * q["footprint"] and all_ft > 100:
                bad.append((f"{name(s)} has {all_ft:,.0f} ft of wall for about {q['footprint']:,.0f} square feet of floor, more than houses have. Lines that are not walls may be counted, or the outside is not closed.", "Look at the marked walls on the Sheets page."))
            floors = W.stories(s)
            own = [a for a, t in q["areas"] if W.stories({"title": t}) & floors and len(s.get("plans") or []) < 2]
            most = 1.75 if any(re.search(r"GARAGE", x.get("name") or "", re.I) for x in (s.get("spaces") or {}).get("rooms", [])) else 1.33       # printed areas leave the garage out
            if own and q["footprint"] and not any(0.75 < q["footprint"] / a < most for a in own):
                bad.append((f"The drawings give {min(own, key=lambda a: abs(a - q['footprint'])):,.0f} square feet for the floor on {name(s)}, and the walls found go round about {q['footprint']:,.0f}.", "Check the scale of the sheet and the marked outside walls."))
        if checks < 4 and not mine:
            bad.append(("No dimensions or room names could be read on these plans, so nothing on them backs up the walls that were found.", "Measure two walls on the Sheets page and compare the marked walls with the drawing."))
    if house and any(s.get("told") in ("key", "pen", "plan", "note", "names") for s in use) and not p["info"].get("price_existing"):
        bits = [proof.patches(s) for s in use if s.get("told") != "you"] or [(0, 0)]
        part, new = sum(a for a, _ in bits), sum(b for _, b in bits)
        if part >= 40 and part > 0.35 * new:
            bad.append((f"This is a remodel, and {part:,.0f} of the {new:,.0f} ft of new wall are short pieces in line with existing walls. They may be windows in walls that stay.", "Compare the new and the gray walls on the Sheets page with the drawings."))

    # the scale
    def fits(s):        # most printed dimensions end at walls, so the scale is right after all
        q = s.get("proof") or {}
        return q.get("ends", 0) >= 8 and q["ends_ok"] >= 0.7 * q["ends"]
    odd = [name(s) for s in use if not s.get("scale_ok") and not fits(s) and any(re.search(r"^Check the scale:|does not fit the graphic|scale bar", n) for n in s.get("notes") or [])]
    if odd:
        bad.append((f"The scale of {_list(odd)} may be wrong.", "Measure one printed dimension on the Sheets page and set the scale."))
    for s in use:               # the doors measure the drawing too: a house door is about 2 ft 6 in. wide
        q = s.get("doors") or {}
        if q.get("fits") is False and not s.get("scale_ok") and name(s) not in odd:
            bad.append((f"The {q['n']} doors on {name(s)} measure about {q['ft']:.1f} ft wide at its scale, and a house door is about 2 ft 6 in. The scale may be wrong.", "Open Fix the walls: it offers the scale the doors point to."))

    # old and new
    old = sum(w["len_ft"] for s in use for w in s["walls"] if w.get("stays"))
    ft = sum(w["len_ft"] for s in use for w in s["walls"])
    if any(s.get("remodel") for s in live):
        blind = [name(s) for s in use if not s.get("told")]
        if blind and not p["info"].get("price_existing"):
            bad.append((f"This is a remodel, and on {_list(blind)} BidLine cannot tell the walls that are there from the new ones, so all of them are priced as new.", "Take out the existing walls on the Takeoff page."))
        part = []
        for s in use:
            if s.get("told") == "pen":
                o = [w for w in s["walls"] if w.get("outside")]
                q = sum(w["len_ft"] for w in o if w.get("stays")) / max(sum(w["len_ft"] for w in o), 1e-9)
                if 0.15 < q < 0.85:
                    part.append(name(s))
        if part and not p["info"].get("price_existing"):
            bad.append((f"This is a remodel. On {_list(part)} only a gray pen tells the existing walls from the new ones, and some outside walls are gray and some are not.", "Compare the gray walls on the Sheets page with the drawings."))
        if old and not p["info"].get("price_existing"):
            look.append((f"This is a remodel: {old:,.0f} of {ft:,.0f} ft of wall are there already and are not priced. New board, insulation or siding on them is not in the price either.", "Look at the gray walls on the Sheets page, and add work on existing walls yourself."))
            if not any(s.get("fix") for s in use):
                bad.append(("BidLine told the new walls from the old ones by itself. On the remodels it was tried on, that first price was often a third too low or too high.", "Open Fix the walls, compare the new walls with the drawing, and click the ones that are wrong."))

    # what was assumed
    if house:
        if W.ceiling(p) is None and W.storey(p) is None and not p["info"].get("height_set"):
            look.append((f"No ceiling height could be read, so the walls are {float(p['info'].get('wall_height') or 9):g} ft high.", "Type the height on the Overview page."))
        if p["info"].get("studs") != "wood" and not any((s.get("framing") or {}).get("wood") for s in live):
            look.append(("The drawings do not say what the studs are. Wood is assumed because this is a house.", "Change the wall items on the Takeoff page if they are metal."))
        clad, _ = W.cladding(p)
        new_out = any(w.get("outside") and w["code"] in W.WALLS for s in use for w in s["walls"])
        if new_out and not clad:
            look.append(("The drawings do not name a siding, brick or stucco, so none is priced.", "Add it on the Takeoff page."))
        e = elevations.totals(p, W.widest(p)) if new_out and clad else None
        if new_out and clad and (not e or e["sides"] < 4):
            look.append(("No outside elevation could be read, so windows and doors are not taken out of the siding." if not e else f"Only {e['sides']} of 4 outside elevations could be read, so some windows and doors are still in the siding.", "Take them out on the Takeoff page."))
    elif wood == "both":
        look.append(("The drawings name both wood and metal studs. The walls are priced as metal.", "Change the wall items on the Takeoff page where they are wood."))
    seen = [name(s) for s in use if s.get("pictured") and not any(op["do"] != "outline" for op in s.get("fix") or [])]
    if seen:
        bad.append((f"The walls on {_list(seen)} were read from a scan, where walls are missed more often.", "Compare the marked walls with the drawing under Fix the walls, and draw the missing ones there."))
    flat = [name(s) for s in live if not s.get("vector") and not s.get("pictured") and re.search(r"\bFLOOR\s+PLAN|\bPLAN\b", s.get("title") or "", re.I) and not W.TRADE.search(s.get("title") or "")]
    if flat and len(flat) >= len(use):
        look.append((f"{_list(flat[:5])} {'is a picture' if len(flat) == 1 else 'are pictures'}, so no walls were measured there.", "If a floor is only on those, measure it in the Takeoff Workbench."))
    under = [name(s) for s in use if W.stories(s) & {"basement"} and not planfix.scanned(s) and sum(w["len_ft"] for w in s["walls"] if w["code"] == "EXISTING" and w.get("outside") and not w.get("stays") and not w.get("base")) >= 20]
    if house and under and (mine or chosen or any(s.get("fix") for s in use)):
        look.append((f"The outside walls of the basement on {_list(under)} are taken for the foundation and are not priced.", "If the basement opens to the yard, some of them are framed. Click those under Fix the walls and mark them as new."))
    empty = [name(s) for s in use if s["id"] in mine and planfix.scanned(s) and not any(op["do"] == "wall" for op in s["fix"])]
    if empty:
        bad.append((f"{_list(empty)} {'is a picture' if len(empty) == 1 else 'are pictures'}, and BidLine cannot read the walls inside the ones you traced.", "Draw the inside walls under Fix the walls, step 4."))
    if mine - {s["id"] for s in use if planfix.scanned(s)}:
        look.insert(0, (f"You traced the outside walls on {_list([name(s) for s in use if s['id'] in mine and not planfix.scanned(s)])}. The walls inside them are still the ones BidLine read.", "Look at them once more under Fix the walls."))
    few = sum(len(s.get("walls") or []) for s in use)
    if not chosen and not mine and 0 < few < FEW:         # a floor has more walls than that
        look.append((f"Only {few} walls were read on {_list([name(s) for s in use])}. A floor has more, so walls may be missing.", "Look at the marked walls on the Fix the walls page."))
    level = "unsure" if bad else "check" if look else "steady"
    return {"level": level, "says": SAYS[level], "why": [{"what": a, "do": c, "bad": True} for a, c in bad] + [{"what": a, "do": c, "bad": False} for a, c in look],
            "sheets": [name(s) for s in use], "old_ft": round(old), "all_ft": round(ft), "remodel": any(s.get("remodel") for s in live), "price_existing": bool(p["info"].get("price_existing"))}
