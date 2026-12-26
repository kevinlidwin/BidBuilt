"""A scale printed in a picture: on a scanned sheet, and in a picture pasted on a sheet that has text of its own.
Run: python tests/test_scale_pictures.py"""
import io, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_scalepic_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import docintel, engine, geometry, server, store  # noqa: E402
import pymupdf  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


# ---- 1. the mark a scan loses
ppf = lambda t: geometry.detect_scale(t)[0]  # noqa: E731
check("a lost foot mark still reads as one foot", ppf('SCALE: 1/4" = 1-0"') == 18.0 and ppf('3/32" = 1-0') == 6.75)
check("a clean note reads as before", ppf("SCALE: 1/8\" = 1'-0\"") == 9.0)
for t in ('1/5" = 1-0"', '1/4" = 1-05', "ROOM 1/4 1-0", '11/4" = 1-0"'):
    check(f"no scale is made of {t}", ppf(t) is None, str(ppf(t)))


# ---- 2. pictures
def picture(scale, size=(1500, 1000)):
    """A drawing made of dots: a plan with its scale lettered under it."""
    d = pymupdf.open(); p = d.new_page(width=size[0] * .48, height=size[1] * .48)
    p.draw_rect(pymupdf.Rect(60, 60, 560, 360), width=3); p.draw_line((300, 60), (300, 360), width=3)
    p.insert_text((90, 400), "FIRST FLOOR PLAN", fontsize=20)
    if scale:
        p.insert_text((90, 425), scale, fontsize=13)
    return p.get_pixmap(dpi=150).tobytes("png")


def sheet(png, text=True):
    d = pymupdf.open(); p = d.new_page(width=1224, height=792)
    p.insert_image(pymupdf.Rect(60, 60, 780, 540), stream=png)
    if text:
        for i, t in enumerate(["A-101", "FIRST FLOOR PLAN", "GENERAL NOTES", "1. VERIFY ALL DIMENSIONS IN THE FIELD.", "2. PATCH TO MATCH EXISTING."]):
            p.insert_text((900, 100 + 24 * i), t, fontsize=12)
        for i in range(60):
            p.draw_line((900, 300 + 4 * i), (1150, 300 + 4 * i), width=.4)
    return d.tobytes()


if not docintel.tessdata():
    print("SKIP  reading pictures: no OCR data on this computer")
else:
    c = server.app.test_client()

    def read(name, data):
        pid = store.new_project({"name": name, "kind": "retail", "location": "Garfield, NJ", "state": "NJ"})["id"]
        c.post(f"/api/projects/{pid}/files", data={"set": "Bid set", "files": (io.BytesIO(data), name + ".pdf")}, content_type="multipart/form-data")
        engine.process(pid)
        return store.load_project(pid)["sheets"][0]
    s = read("Pasted", sheet(picture("SCALE: 1/4\" = 1'-0\"")))
    check("a scale in a picture pasted on a sheet with text is read", s["ppf"] == 18.0 and s["text_method"] == "pdf", f"{s['scale']} {s['notes']}")
    check("and the sheet says where it came from and to check it", any("from a picture" in n and "check it" in n for n in s["notes"]))
    s = read("None", sheet(picture("")))
    check("a picture with no scale gives none", s["ppf"] is None and not any("from a picture" in n for n in s["notes"]), str(s["scale"]))
    s = read("Scan", sheet(picture("SCALE: 1/8\" = 1'-0\""), text=False))
    check("a scanned sheet's scale is read", s["ppf"] == 9.0 and s["text_method"] == "ocr", f"{s['scale']} {s['text_method']}")

print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)
