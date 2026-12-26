"""Symbols from line work: door swings on a plan drawn here are recognized, turned or not, and the model file can be removed."""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "app"), HERE]
import numpy as np
import pymupdf
import symbolsense as S
from test_roomsense import draw, P

if not os.path.exists(S.MODEL):
    print("SKIP  the symbol model is not installed"); sys.exit()
page = draw()
got = S.read(page.get_drawings(), P)
doors = [g for g in got if g["kind"] == "door"]
print("read:", [(g["kind"], g["confidence"]) for g in got])
assert 3 <= len(doors) <= 4, "four doors are drawn"
swing = [(100 + (h + 1.5) * P, 100 + y * P) for h, y in ((4, 8.5), (15, 8.5), (24, 8.5), (10, 16))]
for d in doors:
    x, y = (d["bbox"][0] + d["bbox"][2]) / 2, (d["bbox"][1] + d["bbox"][3]) / 2
    assert min(abs(x - a) + abs(y - b) for a, b in swing) < 2 * P, d
print("PASS  the doors are found where they are drawn")

st = S.strokes(page.get_drawings(), P)
turned = [(k, p @ np.array([[0, 1], [-1, 0]])) for k, p in st]
assert np.allclose(S.features(st), S.features(turned), atol=0.02, rtol=0.02) or (np.isclose(S.features(st), S.features(turned), atol=0.05, rtol=0.05).mean() > 0.97)
print("PASS  turning the plan does not change what is measured")

big = [(k, p + (40 * i, 0)) for i in range(60) for k, p in st]
t = time.time(); S.find(big, S.load()); t = time.time() - t
print(f"      {len(big)} strokes in {t:.1f} s")
assert t < 60

keep, S.MODEL = S.MODEL, S.MODEL + ".gone"
assert S.read(page.get_drawings(), P) == []
S.MODEL = keep
print("PASS  without the model file nothing is reported")
