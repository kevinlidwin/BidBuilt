"""The bidding window of each trade, laid over the trade forms of trade_catalog.py.

The windows are text files in windows/ (one trade after another; more files can be added beside them). Each line starts
with a mark:
  @ trade                                       the trade the lines below belong to
  * code|csi|unit|crew|hours|equip|mat|lead|desc|aliases    a new starter item, in the format of asm_table.py. Its description
                                                is "Group, kind; size or type", the way every BidLine item is named
  d key | label | unit | default | help         an input of the trade's calculator
  ~ key | expression                            what the calculator adds to a quantity that can also be typed (key is its name)
  = CODE | expression                           the quantity of an item, in place of the form's own rule
  # Section | CODE, CODE                        a section of the window. Every item of the trade is in exactly one
  + Section | CODE, CODE                        more items for a section that is already there
  i text   x text                               an inclusion or exclusion added to the trade's scope
  t type,type | key=value, key=value            starting values for a type of construction (app/tradebid.py PROJECT_TYPES)
  n text                                        what would make this trade's numbers better than a starter price
An item with no rule is a count typed straight in.
"""
import ast
import glob
import json
import os
import re

import asm_table

HERE = os.path.dirname(os.path.abspath(__file__))
CODES = os.path.join(HERE, "line_codes.json")       # line numbers once given out never change
KINDS = "*d~=#+ixtn@"


def key_of(code):
    return code.lower().replace("-", "_")


def parse():
    """{trade: window} from every file in windows/."""
    out, w = {}, None
    for path in sorted(glob.glob(os.path.join(HERE, "windows", "*.txt"))):
        for n, raw in enumerate(open(path, encoding="utf-8"), 1):
            ln = raw.strip()
            if not ln or ln.startswith("//"):
                continue
            at = f"{os.path.basename(path)}:{n}"
            mark, body = ln[0], ln[1:].strip()
            assert mark in KINDS and (len(ln) < 2 or ln[1] == " "), f"{at}: {ln[:50]}"
            if mark == "@":
                w = out.setdefault(body, {"rows": [], "drivers": [], "add": {}, "qty": {}, "sections": [], "inclusions": [], "exclusions": [], "types": {}, "needs": []})
                continue
            f = [x.strip() for x in body.split("|")]
            if mark == "*":
                assert len(f) == 10, f"{at}: {len(f)} fields"
                assert ";" in f[8], f"{at}: name the item 'Group, kind; size or type'"
                w["rows"].append("|".join(f))
            elif mark == "d":
                assert len(f) == 5, f"{at}: {len(f)} fields"
                w["drivers"].append((f[0], f[1], f[2], float(f[3]) if "." in f[3] else int(f[3]), f[4]))
            elif mark in "~=":
                k, e = f
                box = w["add" if mark == "~" else "qty"]
                assert k not in box, f"{at}: {k} twice"
                ast.parse(e, mode="eval")
                box[k] = e
            elif mark in "#+":
                codes = [c.strip() for c in f[1].split(",") if c.strip()]
                have = next((s for s in w["sections"] if s[0] == f[0]), None)
                assert bool(have) == (mark == "+"), f"{at}: section {f[0]}"
                if have:
                    have[1].extend(codes)
                else:
                    w["sections"].append((f[0], codes))
            elif mark == "t":
                vals = {k.strip(): float(v) for k, v in (x.split("=") for x in f[1].split(","))}
                for ty in f[0].split(","):
                    w["types"].setdefault(ty.strip(), {}).update(vals)
            else:
                w[{"i": "inclusions", "x": "exclusions", "n": "needs"}[mark]].append(body)
    return out


def rows():
    """The new starter items of every window, parsed like asm_table's own. An item can be used by several trades but is described once."""
    out = asm_table.rows("\n".join(r for w in parse().values() for r in w["rows"]))
    seen = [r["code"] for r in out]
    assert len(seen) == len(set(seen)), {c for c in seen if seen.count(c) > 1}
    return out


class _Add(ast.NodeTransformer):
    def __init__(self, add):
        self.add, self.used = add, set()

    def visit_Name(self, node):
        if node.id not in self.add:
            return node
        self.used.add(node.id)
        return ast.BinOp(node, ast.Add(), ast.parse(self.add[node.id], mode="eval").body)


def overlay(trades):
    """The catalog's trades with their windows: calculator inputs, item rules, sections, scope, starting values by type."""
    W, out = parse(), []
    assert set(W) == {t["id"] for t in trades}, set(W) ^ {t["id"] for t in trades}
    for t in trades:
        w, tid = W[t["id"]], t["id"]
        add = _Add(w["add"])
        fix = lambda e: ast.unparse(add.visit(ast.parse(e, mode="eval"))) if e else e
        if not w["add"]:
            fix = lambda e: e
        by = {}
        for ln in t["lines"]:
            code, expr, extra = (ln, key_of(ln), {}) if isinstance(ln, str) else (ln[0], ln[1], dict(ln[2]) if len(ln) > 2 else {})
            if code in w["qty"]:
                continue
            for k in ("when", "scale"):
                if extra.get(k):
                    extra[k] = fix(extra[k])
            if extra.get("args"):
                extra["args"] = {k: fix(e) for k, e in extra["args"].items()}
            by.setdefault(code, []).append((code, fix(expr), extra))
        for code, e in w["qty"].items():
            by[code] = [(code, fix(e), {})]
        lines, placed = [], []
        for title, codes in w["sections"]:
            for c in codes:
                assert c not in placed, f"{tid}: {c} is in two sections"
                placed.append(c)
                for ln in by.pop(c, None) or [(c, fix(key_of(c)), {})]:
                    lines.append((ln[0], ln[1], {**ln[2], "section": title}))
        assert not by, f"{tid}: not in a section: {sorted(by)}"
        assert add.used == set(w["add"]), f"{tid}: the calculator adds to {set(w['add']) - add.used}, which no item uses"
        have = {d[0] for d in t["drivers"]}
        assert not have & {d[0] for d in w["drivers"]}, f"{tid}: input twice: {have & {d[0] for d in w['drivers']}}"
        out.append({**t, "drivers": [*t["drivers"], *w["drivers"]], "lines": lines, "sections": [s for s, _ in w["sections"]], "types": w["types"], "needs": w["needs"],
                    "more_inclusions": w["inclusions"], "more_exclusions": w["exclusions"]})
    return out


# ------------------------------------------------------------------ names and line numbers
def _names():
    path = os.path.join(HERE, "more", "names.py")
    if not os.path.exists(path):
        return {}
    ns = {}
    exec(compile(open(path, encoding="utf-8").read(), path, "exec"), ns)
    return ns["NAMES"]


def _split(desc):
    """(group, parent, variation) of a description that has no entry in names.py."""
    if ";" in desc:
        parent, var = (x.strip() for x in desc.split(";", 1))
        return parent.split(",")[0].strip(), parent, var
    head, _, tail = desc.partition(",")
    m = re.match(r"(.{4,}?)\s*\((.*)\)\s*$", desc)
    if m and "," not in m.group(1):
        head, tail = m.group(1), m.group(2)
    return head.strip(), head.strip(), tail.strip()


def name_items(asm):
    """Give every item its group, parent text, variation and line number: section.group-line, such as 26 51 00.10-020. The
    numbers are BidLine's own. They are kept in line_codes.json, so an item keeps its number when others are added."""
    names = _names()
    reg = json.load(open(CODES, encoding="utf-8")) if os.path.exists(CODES) else {"groups": {}, "lines": {}}
    lost = set(names) - {a["code"] for a in asm}
    assert not lost, f"names.py names items that do not exist: {sorted(lost)}"
    for a in sorted(asm, key=lambda a: a["csi"]):
        group, parent, var = names.get(a["code"]) or _split(a["desc"])
        a["group"], a["parent"], a["variation"] = group, parent, var
        gk = f"{a['csi']}|{group}"
        if gk not in reg["groups"]:
            used = {v for k, v in reg["groups"].items() if k.startswith(a["csi"] + "|")}
            reg["groups"][gk] = next(n for n in [*range(10, 100, 10), *range(5, 100, 10), *range(1, 100)] if n not in used)
        pre = f"{a['csi']}.{reg['groups'][gk]:02d}-"
        if not reg["lines"].get(a["code"], "").startswith(pre):
            used = {v for v in reg["lines"].values() if v.startswith(pre)}
            reg["lines"][a["code"]] = next(f"{pre}{n:03d}" for n in [*range(10, 1000, 10), *range(5, 1000, 10)] if f"{pre}{n:03d}" not in used)
        a["line"] = reg["lines"][a["code"]]
    json.dump(reg, open(CODES, "w", encoding="utf-8"), indent=1, sort_keys=True)
    assert len({a["line"] for a in asm}) == len(asm)


# ------------------------------------------------------------------ crews
def crew_of(crew, hours):
    """A whole crew in the shares given: (crew code, people). "LAB1-OPE1" is one laborer and one operator. The size is the smallest
    that keeps the shares, and two people at least for one craft's work that takes one person more than half a day."""
    if not crew or not hours:
        return "", 0
    for n in range(1, 13):
        k = [s * n for _, s in crew]
        if all(abs(x - round(x)) < 0.08 and round(x) >= 1 for x in k):
            break
    if len(crew) == 1 and hours > 4 and crew[0][0] not in ("MGR", "SUP", "TMS"):
        n = 2
    k = [max(1, round(s * n)) for _, s in crew]
    while hours / sum(k) > 40 and sum(k) < 12:       # a long item: a bigger crew of the same make-up
        k = [2 * x for x in k]
    return "-".join(f"{c}{x}" for (c, _), x in zip(crew, k)), sum(k)
