"""The Excel export (BOM and estimate) must open in Excel without a circular-reference warning, whether or not the project
has takeoff, material and value-engineering lines. A retaining-wall project keeps its takeoff in the wall estimator, so its
export has none: the totals then have to be plain zeros, not a SUM over their own cell.

Run: python tests/test_export.py   (uses a throwaway project under BIDLINE_HOME, or a temporary folder)
"""
import io, os, re, sys, tempfile

if not os.environ.get("BIDLINE_HOME"):
    os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_export_test_")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import openpyxl   # noqa: E402
import export, store   # noqa: E402

A1 = re.compile(r"(?:(?:'[^']+'|[A-Za-z_][\w ]*)!)?\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?")


def col_n(c):
    n = 0
    for ch in c:
        n = n * 26 + ord(ch) - 64
    return n


def self_refs(wb):
    """Formulas whose own cell falls inside a range they reference on the same sheet."""
    bad = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if not (isinstance(v, str) and v.startswith("=")):
                    continue
                for m in A1.finditer(re.sub(r'"[^"]*"', '""', v)):
                    if "!" in m.group(0) and not m.group(0).startswith(ws.title) and not m.group(0).startswith(f"'{ws.title}'"):
                        continue
                    c1, r1 = col_n(m.group(1)), int(m.group(2))
                    c2, r2 = (col_n(m.group(3)), int(m.group(4))) if m.group(3) else (c1, r1)
                    if c1 <= c.column <= c2 and r1 <= c.row <= r2:
                        bad.append(f"{ws.title}!{c.coordinate} {v}")
    return bad


def main():
    fails = 0
    p = store.load_project(store.new_project({"name": "Export test - no takeoff lines", "kind": "walls", "location": "Kearny, NJ", "state": "NJ"})["id"])
    wb = openpyxl.load_workbook(io.BytesIO(export.build(p)))
    bad = self_refs(wb)
    print(f"{'PASS' if not bad else 'FAIL'}  empty project exports with no formula that includes its own cell ({len(wb.sheetnames)} tabs)"
          + (f"  | {bad[:3]}" if bad else ""))
    fails += bool(bad)
    tk = wb["Takeoff"]
    totals = [tk.cell(r, 10).value for r in range(5, 8) if tk.cell(r, 3).value == "TOTAL DIRECT COST"]
    ok = totals == [0]
    print(f"{'PASS' if ok else 'FAIL'}  its takeoff total is a plain 0  | {totals}")
    fails += not ok
    # a wall project shows the estimate the wall estimator saved, and the walls read from the drawings
    text = lambda wb: " | ".join(str(c.value) for row in wb["Summary"].iter_rows() for c in row if c.value is not None)
    t0 = text(wb)
    ok = "Not priced yet" in t0 and "TOTAL ESTIMATE" not in t0
    print(f"{'PASS' if ok else 'FAIL'}  unpriced wall project says so instead of a $0 total estimate")
    fails += not ok
    p["walls"] = {"walls": [{"id": "RW-1", "type": "CIP Cantilever", "length": 520.0, "max_ht": 15.5, "avg_ht": 11.25, "cond": "Cut"},
                            {"id": "RW-2", "type": "SRW / Geogrid (MSE)", "length": 340.0, "max_ht": 11.0, "avg_ht": 8.32, "cond": "Fill"}]}
    p["walls_state"] = {"model": "1.6", "bid": 3118155.40, "saved": "2026-11-26 22:57",
                        "summary": {"location": "NJ | North New Jersey - union CBA rates", "direct cost": 2052396, "gross margin": "15.5%", "face SF": 15439}}
    wb2 = openpyxl.load_workbook(io.BytesIO(export.build(p)))
    sm = wb2["Summary"]
    vals = {sm.cell(r, 1).value: sm.cell(r, 2).value for r in range(1, sm.max_row + 1)}
    t2 = text(wb2)
    ok = vals.get("Bid price") == 3118155.40 and vals.get("Direct cost") == 2052396 and "RW-2" in t2 and "860" in t2.replace(",", "") or (
        vals.get("Bid price") == 3118155.40 and "RW-2" in t2 and any(sm.cell(r, 3).value == 860 for r in range(1, sm.max_row + 1)))
    print(f"{'PASS' if ok else 'FAIL'}  priced wall project shows its bid ($3,118,155.40), direct cost and the 2 walls (860 LF)")
    fails += not ok
    bad = self_refs(wb2)
    print(f"{'PASS' if not bad else 'FAIL'}  and still no formula includes its own cell")
    fails += bool(bad)
    print("all export checks pass" if not fails else f"{fails} export check(s) failed")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
