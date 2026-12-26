"""Builds the trade estimators' data: the starter assemblies (app/data/assemblies.json), one bundled starter material per
assembly (app/data/materials.json), and the trade list with each trade's bidding window and checklist (app/data/trades.json).
The forms are in trade_catalog.py, the windows laid over them in trade_windows.py and windows/, names in more/names.py.

Run from the BidlineOffline folder, then rebuild the crews and hours:
    python packaging/trades/build_trade_data.py
    python packaging/build_labor_data.py

Safe to run again: entries it made before are replaced, and the program's original assemblies and materials are kept.
"""
import ast, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "app", "data")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import asm_table, trade_catalog, trade_windows   # noqa: E402
import build_labor_data as BL              # noqa: E402

STARTER = ("Starter price: a BidLine assumption so the trade can be priced on day one, not a quote or a published cost. "
           "Replace it with your own cost records, productivity or a subcontractor's price.")
PHASE = {"01": 0.0, "02": 0.0, "03": 0.2, "04": 0.35, "05": 0.3, "06": 0.4, "07": 0.5, "08": 0.6, "09": 0.7, "10": 0.85, "11": 0.8,
         "12": 0.9, "13": 0.4, "14": 0.5, "21": 0.45, "22": 0.4, "23": 0.4, "25": 0.6, "26": 0.4, "27": 0.65, "28": 0.65, "31": 0.05,
         "32": 0.85, "33": 0.15, "34": 0.8, "35": 0.3}
GROUP = {"01": "general conditions", "02": "demolition", "03": "concrete", "04": "masonry", "05": "structural steel", "06": "carpentry",
         "07": "envelope", "08": "openings", "09": "finishes", "10": "specialties", "11": "equipment", "12": "furnishings",
         "13": "special construction", "14": "conveying", "21": "fire protection", "22": "plumbing", "23": "hvac", "25": "controls",
         "26": "electrical", "27": "low voltage", "28": "fire alarm", "31": "earthwork", "32": "site improvements", "33": "site utilities",
         "34": "transportation", "35": "marine"}
# the trade list's original entries that change with the new trades
OVERRIDES = {
    "08-openings": {"keywords": ["door", "frame", "hardware", "overhead door", "coiling door", "louver", "access door"]},
    "09-finishes": {"name": "Other finishes", "keywords": ["frp", "fiberglass reinforced", "acoustical wall panel", "acoustic panel", "special finish"],
                    "inclusions": ["Specialty wall finishes as shown"]},
    "26-electrical": {"csi": ["26"]},      # communications (27) and electronic safety and security (28) are trades of their own now
}
PROJECT_TYPES = ("house", "multifamily", "office", "interior", "retail", "restaurant", "industrial", "datacenter", "health", "school", "road", "utilities",
                 "sitework", "walls", "shoring", "marine", "demolition", "hotel", "safety", "garage", "parking", "lab", "recreation")       # app/tradebid.py
FA_CSI = "28 46 00"   # MasterFormat 2018 number for fire detection and alarm (28 31 00 is intrusion detection since 2016)


def key_of(code):
    return code.lower().replace("-", "_")


FUNCS = {"min", "max", "abs", "round", "sqrt", "exp", "ln", "log", "log10", "sin", "cos", "tan", "asin", "acos", "atan", "radians",
         "degrees", "ceil", "floor", "sum", "pi", "e_const", "q"}


def names_in(expr):
    return {n.id for n in ast.walk(ast.parse(expr, mode="eval")) if isinstance(n, ast.Name)} - FUNCS


def crew_rate(crew):
    return sum(s * BL.ref_rate(c) for c, s in crew)


def main():
    BL.CRAFTS.update({k: v[:4] for k, v in trade_catalog.NEW_CRAFTS.items()})
    asm = [a for a in json.load(open(os.path.join(DATA, "assemblies.json"), encoding="utf-8")) if not a.get("starter")]
    mats = [m for m in json.load(open(os.path.join(DATA, "materials.json"), encoding="utf-8")) if not m["key"].startswith("tr_")]
    old_trades = {t["id"]: t for t in json.load(open(os.path.join(DATA, "trades.json"), encoding="utf-8"))}
    seed = json.load(open(os.path.join(DATA, "knowledge", "seed.json"), encoding="utf-8"))["tables"]
    formulas = {r["knowledge_id"]: r for r in seed["knowledge_records"] if r.get("expr")}

    # fire alarm carries its current MasterFormat number
    for a in asm:
        if a["code"] == "FA-DEV":
            a["csi"] = FA_CSI
    for m in mats:
        if m["key"] in ("fa_device", "fa_cable"):
            m["csi"] = FA_CSI

    have = {a["code"] for a in asm}
    new = asm_table.rows() + trade_windows.rows()
    TRADES = trade_windows.overlay(trade_catalog.TRADES)
    trade_of = {}                       # an item belongs to the first form that has it: the catalog's own forms, then the windows
    for T in (trade_catalog.TRADES, TRADES):
        for t in T:
            for ln in t["lines"]:
                code = ln if isinstance(ln, str) else ln[0]
                trade_of.setdefault(code, t["id"])
    unused = {r["code"] for r in new} - set(trade_of)
    assert not unused, f"items on no form: {sorted(unused)}"
    types = set(PROJECT_TYPES)
    was = {c: x["old_cost"] for c, x in json.load(open(os.path.join(DATA, "price_revisions.json"), encoding="utf-8"))["items"].items() if "old_cost" in x}      # starter prices changed later
    for r in new:
        assert r["code"] not in have, f"{r['code']} already exists"
        assert r["crew"] or r["hours"] == 0, r["code"]
        ref = r["hours"] * crew_rate(r["crew"]) + r["other"]
        a = {"code": r["code"], "desc": r["desc"], "csi": r["csi"], "unit": r["unit"], "labor": round(ref, 4),
             "phase": PHASE[r["csi"][:2]], "aliases": r["aliases"], "materials": [], "starter": True,
             "trade": trade_of.get(r["code"], ""), "basis": STARTER}
        if r["mat"] > 0:
            k = "tr_" + key_of(r["code"])
            a["materials"].append({"m": k, "f": 1, "waste": 0})
            mats.append({"key": k, "desc": f"{r['desc']} (starter material price)", "csi": r["csi"], "group": GROUP[r["csi"][:2]],
                         "unit": r["unit"], "unit_cost": r["mat"], "pack_size": 1, "pack_name": r["unit"], "lead_p50": r["lead_p50"],
                         "lead_p90": r["lead_p90"], "starter": True, **({"model_cost": was[r["code"]]} if r["code"] in was else {})})
        asm.append(a)
    A = {a["code"]: a for a in asm}

    # trades: the original packages keep their scope-sheet fields; every trade gets a form and a checklist
    out = []
    by_id = {t["id"]: t for t in TRADES}
    assert sorted(by_id) == sorted(trade_catalog.ORDER), set(by_id) ^ set(trade_catalog.ORDER)
    for tid in trade_catalog.ORDER:
        c = by_id[tid]
        t = {"id": tid, **(old_trades.get(tid) or {})}
        t.update(OVERRIDES.get(tid, {}))
        for k in ("name", "csi", "keywords", "inclusions", "exclusions", "missed", "building"):
            if k in c and (k not in t or tid not in old_trades or k == "csi"):
                t[k] = c[k]
        t.setdefault("building", False)
        if not t["building"]:
            t.pop("building")
        for k in ("family", "uniformat", "quantify", "watch", "also_check", "submittals", "notes"):
            t[k] = c.get(k, [])
        was = t.pop("scope_added", {})      # what an earlier run added, so a changed window does not leave its old wording behind
        for k in ("inclusions", "exclusions"):
            base = [x for x in t.get(k) or [] if x not in was.get(k, [])]
            t[k] = base + [x for x in c["more_" + k] if x not in base]
        t["scope_added"] = {k: c["more_" + k] for k in ("inclusions", "exclusions")}
        t["needs"] = c["needs"]
        t["note_refs"] = []
        for nid in t["notes"]:     # the knowledge records behind the checklist (Bidline's notes, by their note id)
            rec = next((r for r in seed["knowledge_records"] if f"Bidline's note {nid}," in (r.get("limitations") or "")), None)
            assert rec, f"{tid}: note {nid} is not in the knowledge library"
            t["note_refs"].append({"note": nid, "id": rec["knowledge_id"], "title": rec["concept"]})
        drivers = [{"key": k, "label": lab, "unit": u, "default": d, "help": h} for k, lab, u, d, h in c["drivers"]]
        dk = {d["key"] for d in drivers}
        lines = []
        for ln in c["lines"]:
            if isinstance(ln, str):
                code, expr, extra = ln, key_of(ln), {}
            else:
                code, expr = ln[0], ln[1]
                extra = ln[2] if len(ln) > 2 else {}
            assert code in A, f"{tid}: no assembly {code}"
            line = {"asm": code, "qty": expr, "section": extra["section"]}
            if extra.get("formula"):
                f = formulas[extra["formula"]]
                line.update({"formula": extra["formula"], "formula_expr": f["expr"], "formula_name": f["concept"], "args": extra["args"]})
                if extra.get("scale"):
                    line["scale"] = extra["scale"]
                syms = {i["symbol"] for i in f["inputs"]}
                assert set(extra["args"]) == syms, (tid, code, syms, extra["args"])
            if extra.get("when"):
                line["when"] = extra["when"]
            lines.append(line)
        # a count typed straight in, or a code named in a line's expression, gets a driver of its own
        for line in lines:
            exprs = [line["qty"]] if line["qty"] else []
            exprs += list(line.get("args", {}).values()) + [line.get("when", ""), line.get("scale", "")]
            for e in filter(None, exprs):
                for n in sorted(names_in(e)):
                    if n in dk:
                        continue
                    code = next((x for x in A if key_of(x) == n), None)
                    assert code, f"{tid}: '{n}' in '{e}' is neither a driver nor an assembly"
                    a = A[code]
                    drivers.append({"key": n, "label": a["desc"], "unit": a["unit"], "default": 0, "help": "", "asm": code})
                    dk.add(n)
        # an input sits in the first section whose items use it, its own typed count before the calculator that adds to it
        for d in drivers:
            uses = [ln["section"] for ln in lines if any(d["key"] in names_in(e) for e in filter(None, [ln["qty"], ln.get("when"), ln.get("scale"), *ln.get("args", {}).values()]))]
            assert uses, f"{tid}: no item uses the input {d['key']}"
            d["section"] = next((ln["section"] for ln in lines if ln["asm"] == d.get("asm")), uses[0])
        assert set(c["types"]) <= types, (tid, set(c["types"]) - types)
        for ty, v in c["types"].items():
            assert set(v) <= dk, (tid, ty, set(v) - dk)
        t["form"] = {"drivers": drivers, "lines": lines, "sections": c["sections"], "types": c["types"]}
        out.append(t)
    for tid in old_trades:
        assert tid in by_id, f"trade {tid} dropped"

    trade_windows.name_items(asm)
    json.dump(asm, open(os.path.join(DATA, "assemblies.json"), "w", encoding="utf-8"), indent=1)
    json.dump(mats, open(os.path.join(DATA, "materials.json"), "w", encoding="utf-8"), indent=1)
    json.dump(out, open(os.path.join(DATA, "trades.json"), "w", encoding="utf-8"), indent=1)
    print(len(asm), "assemblies (", len(new), "starter ),", len(mats), "materials,", len(out), "trades,",
          sum(len(t["form"]["lines"]) for t in out), "form lines")


if __name__ == "__main__":
    main()
