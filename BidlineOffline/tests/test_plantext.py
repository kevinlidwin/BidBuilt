"""Text on a scanned drawing: lettering between lines, and sideways, is read and lands where it stands."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf
import docintel, engine

page = pymupdf.open().new_page(width=1400, height=900)
sh = page.new_shape()
for i in range(12):                                  # a busy sheet: grid lines close to the lettering
    sh.draw_line((60, 80 + 65 * i), (1340, 80 + 65 * i)); sh.draw_line((80 + 105 * i, 60), (80 + 105 * i, 840))
sh.finish(width=1); sh.commit()
page.insert_text((200, 128), "STORAGE 104", fontsize=9)
page.insert_text((520, 388), "OFFICE 12", fontsize=9)
page.insert_text((905, 700), "CORRIDOR 7", fontsize=9, rotate=90)
pix = page.get_pixmap(dpi=200)
scan = pymupdf.open().new_page(width=1400, height=900)
scan.insert_image(scan.rect, pixmap=pix)
if not docintel.tessdata():
    print("SKIP  no text-reading data"); sys.exit()
op, text = engine.ocr_copy(scan)
flat = " ".join(text.split()).upper()
for want in ("STORAGE", "OFFICE", "CORRIDOR"):
    assert want in flat, (want, flat)
w = next(w for w in op.get_text("words") if "CORRIDOR" in w[4].upper())
assert abs((w[0] + w[2]) / 2 - 902) < 15 and abs((w[1] + w[3]) / 2 - 672) < 40, w
print("PASS  upright and sideways lettering among lines is read and placed")
