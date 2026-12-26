"""Rooms from walls: a plan drawn here with known sizes is read back and must measure right."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import pymupdf
import geometry, roomsense

P = 18.0            # 1/4" = 1'-0"
T = 0.5             # 6 in. walls


def draw(ox=100, oy=100, page=None, names=("BEDROOM 1", "BEDROOM 2", "BATH", "KITCHEN", "HALL"), door=3.0, tags=False, swings=True):
    """30 x 24 ft outside. Three rooms over a hall, one room below it, every door 3 ft with its swing."""
    if page is None:
        page = pymupdf.open().new_page(width=1700, height=900)
    sh = page.new_shape()
    def rect(x0, y0, x1, y1):
        c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        sh.draw_polyline([pymupdf.Point(ox + x * P, oy + y * P) for x, y in c])
    W, H = 30, 24
    rect(0, 0, W, T); rect(0, H - T, W, H); rect(0, T, T, H - T); rect(W - T, T, W, H - T)
    for x in (12, 20):
        rect(x, T, x + T, 10)
    for y, holes in ((10, (4, 15, 24)), (14, (10,))):          # the two walls of the hall, broken at the doors
        x = T
        for h in holes:
            rect(x, y, h, y + T); x = h + door
        rect(x, y, W - T, y + T)
    sh.finish(width=0.7, closePath=False)
    if swings:
        for y, holes, d in ((10, (4, 15, 24), -1), (14.5, (10,), 1)):
            for h in holes:
                a, c = pymupdf.Point(ox + h * P, oy + (y + d * door) * P), pymupdf.Point(ox + (h + door) * P, oy + y * P)
                sh.draw_line(pymupdf.Point(ox + h * P, oy + y * P), a)
                k = 0.5523 * door * P
                sh.draw_bezier(a, pymupdf.Point(a.x + k, a.y), pymupdf.Point(c.x, c.y + d * k), c)
        sh.finish(width=0.3, closePath=False)
    sh.commit()
    for (x, y), n, sf in zip(((3, 5), (14, 5), (22, 5), (12, 19), (14, 12.5)), names, (109, 71, 86, 261, 102)):
        if n:
            page.insert_text((ox + x * P, oy + y * P), n + (f"\n{sf} SF" if tags else ""), fontsize=8)
    return page


def read(page, ppf=P):
    return roomsense.read_sheet(page.get_drawings(), page.rect, ppf, (), page.get_text("words"), page.get_text())


def by_name(got):
    return {r["name"]: r for r in got["rooms"]}


WANT = {"BEDROOM 1": 11.5 * 9.5, "BEDROOM 2": 7.5 * 9.5, "BATH": 9 * 9.5, "HALL": 29 * 3.5, "KITCHEN": 29 * 9}


def test_sizes_names_doors():
    got = read(draw())
    r = by_name(got)
    assert set(r) == set(WANT), r.keys()
    for n, sf in WANT.items():
        assert abs(r[n]["sf"] - sf) <= 0.01 * sf, (n, r[n]["sf"], sf)
    assert abs(r["BATH"]["perimeter_ft"] - 37) < 0.3
    doors = [o for o in got["openings"] if o["door"]]
    hall = r["HALL"]["id"]
    assert len(doors) == 4 and all(hall in o["between"] and abs(o["width_ft"] - 3) < 0.1 for o in doors), doors
    assert got["note"] == ""


def test_no_swings_still_closes():
    r = by_name(read(draw(swings=False)))
    assert set(r) == set(WANT)


def test_long_face_pairs_with_every_wall_behind_it():
    # a 30 ft outside face with three separate inside faces behind it: all three are wall, not just the first
    got = geometry._pair_walls([(0, 0, 30), (0.5, 0.5, 12), (0.5, 12.5, 20), (0.5, 20.5, 29.5)], 0.3, 1.2, 1.0)
    assert abs(sum(q - p for _, p, q, _ in got) - 28) < 1e-6, got


def test_repeat_plan_left_out():
    page = draw()
    draw(ox=900, page=page, names=("",) * 5)
    got = read(page)
    assert len(got["rooms"]) == 10
    assert sum(1 for r in got["rooms"] if r.get("repeat_of")) == 5
    assert not any(r.get("repeat_of") for r in got["rooms"] if r["name"])


def test_half_size_print():
    page = draw(tags=True)
    assert read(page)["note"] == ""
    assert "Check the scale" in read(page, ppf=2 * P)["note"]
    assert "Check the scale" in roomsense.scale_doubt(draw_doors(), 2 * P)
    assert roomsense.scale_doubt(draw_doors(), P) == ""


def draw_doors():
    return draw().get_drawings() + draw(ox=900).get_drawings()


def test_guesses():
    got = read(draw(names=("", "", "", "KITCHEN", "")))
    assert not any("guess" in r for r in got["rooms"]), "no guess unless the sheet shows a dwelling"
    got = read(draw(names=("BEDROOM", "", "", "", "")))
    assert all(r["guess"] and 0 < r["confidence"] <= 1 for r in got["rooms"])


def test_empty_and_noise():
    page = pymupdf.open().new_page()
    assert read(page)["rooms"] == []


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)

# a page stored sideways reads the same as one stored upright, and boxes of writing are not rooms
def _page(turn, media=None):
    doc = pymupdf.open(); pg = doc.new_page(width=1200, height=800)
    def wall(x0, y0, x1, y1): pg.draw_rect(pymupdf.Rect(x0, y0, x1, y1), width=0.5)
    wall(100, 100, 500, 106); wall(100, 400, 500, 406); wall(100, 106, 106, 400); wall(494, 106, 500, 400); wall(300, 106, 306, 400)
    pg.insert_text((170, 250), "OFFICE", fontsize=10); pg.insert_text((370, 250), "LOBBY", fontsize=10)
    wall(600, 100, 900, 106); wall(600, 400, 900, 406); wall(600, 106, 606, 400); wall(894, 106, 900, 400)
    for k in range(22):
        pg.insert_text((615, 125 + 12 * k), "GENERAL NOTES APPLY TO ALL WORK SHOWN ON THIS SHEET", fontsize=8)
    if turn:
        src, doc = doc, pymupdf.open()
        size = (800, 1200) if turn in (90, 270) else (1200, 800)
        pg = doc.new_page(width=size[0], height=size[1])
        pg.show_pdf_page(pg.rect, src, 0, rotate=turn)
        pg.set_rotation(turn)
    return doc, pg
seen = []
for turn in (0, 90, 180, 270):
    keep, pg = _page(turn)
    look = pg.get_pixmap(dpi=36).samples
    up = geometry.upright(pg)
    assert up.rotation == 0 and tuple(up.rect) == (0, 0, 1200, 800), (turn, up.rect)
    assert up.get_pixmap(dpi=36).samples == look, f"the page turned {turn} looks different"
    got = roomsense.read_sheet(up.get_drawings(), up.rect, 12.0, (), up.get_text("words"), "")
    seen.append(sorted((r["name"], round(r["sf"]), [round(v / 3) for v in r["bbox"]]) for r in got["rooms"]))
assert [r[0] for r in seen[0]] == ["LOBBY", "OFFICE"], seen[0]
assert all(s == seen[0] for s in seen), seen
print("sideways pages and note boxes ok")
