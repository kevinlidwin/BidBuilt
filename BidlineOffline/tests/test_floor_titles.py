"""The names of the floors on a sheet, the sheet's own title, and which sheets are counted. The sheets are made up here."""
import os
import sys
import tempfile

os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import pymupdf                                              # noqa: E402
import docintel                                             # noqa: E402
import docqa                                                # noqa: E402
import elevations                                           # noqa: E402
import oldwalls                                             # noqa: E402
import wallsense                                            # noqa: E402
import woodwalls                                            # noqa: E402

ROOMS = ["KITCHEN", "DINING", "LIVING ROOM", "BATH", "BEDROOM", "CLOSET", "HALL", "PANTRY", "STUDY"]


def sheet(*lines, w=1224, h=792):
    """A page with room names in small lettering and the given (x, y, size, text) or (x, y, size, text, turn)."""
    page = pymupdf.open().new_page(width=w, height=h)
    for i, t in enumerate(ROOMS):
        page.insert_text((200 + 90 * (i % 4), 200 + 60 * (i // 4)), t, fontsize=6)
    page.insert_text((1130, 60), "OFFICE", fontsize=6)          # the title block
    for x, y, size, t, *turn in lines:
        page.insert_text((x, y), t, fontsize=size, rotate=turn[0] if turn else 0)
    return page


def plans(page):
    return [v["title"] for v in wallsense.views(page.get_text("words")) if v["rank"] == 2]


def named(page, no=""):
    return docintel.title_block(docintel._spans(page), page.rect.width, page.rect.height, no)


def test_plan_names():
    # the usual way: a scale under the title
    assert plans(sheet((200, 600, 12, "FIRST FLOOR PLAN"), (200, 614, 8, "SCALE: 1/4\" = 1'-0\""))) == ["FIRST FLOOR PLAN"]
    # the number in the circle hangs lower than the title, on the same line
    low = [(180, 598, 206, 618, "1", 0, 0, 0), (212, 590, 260, 604, "Proposed", 0, 0, 1), (264, 590, 310, 604, "Attic", 0, 0, 2), (314, 590, 340, 604, "Plan", 0, 0, 3),
           (212, 606, 230, 616, "1/4\"", 0, 1, 0), (232, 606, 236, 616, "=", 0, 1, 1), (240, 606, 262, 616, "1'-0\"", 0, 1, 2)]
    assert [(v["title"], v["ppf"]) for v in wallsense.views(low)] == [("Proposed Attic Plan", 18.0)]
    # two plans with no scale note under them
    assert sorted(plans(sheet((700, 300, 16, "EXISTING ATTIC"), (700, 640, 16, "PROPOSED ATTIC 1,156 SF")))) == ["EXISTING ATTIC", "PROPOSED ATTIC"]
    # the word that says what plan it is stands on a line over the title: one drawing, not two
    for over in ("ASBUILT", "EXISTING", "PROPOSED"):
        p = sheet((200, 580, 16, over), (200, 600, 16, "FIRST FLOOR PLAN"), (200, 616, 12, "SCALE: 1/4\" = 1'-0\""))
        assert plans(p) == [over + " FIRST FLOOR PLAN"], plans(p)
    # only the title block names the floor, with a scale note of its own beside it
    p = sheet((760, 740, 22, "A2- PROPOSED FIRST FLOOR PLAN"), (520, 740, 9, "SCALE: 1/8\"=1'-0\""), (520, 728, 9, "DATE: 01-30-2019"))
    assert plans(p) == ["A2- PROPOSED FIRST FLOOR PLAN"]
    assert not [v for v in wallsense.views(p.get_text("words")) if v["rank"] == 1]


def test_floor_named_alone():
    # a drawing titled with the floor alone, a scale under it: "FIRST", "29 - EXISTING 1ST FL"
    sc = "1/4\" = 1'-0\""
    p = sheet((200, 300, 12, "BASEMENT"), (200, 314, 8, sc), (200, 600, 12, "FIRST"), (200, 614, 8, sc))
    assert sorted(plans(p)) == ["BASEMENT", "FIRST"]
    p = sheet((200, 300, 12, "29 - EXISTING 1ST FL"), (200, 314, 8, sc), (600, 300, 12, "29 - PROPOSED 2ND FL"), (600, 314, 8, sc), (200, 600, 12, "Existing Third"), (200, 614, 8, sc))
    assert sorted(plans(p)) == ["29 - EXISTING 1ST FL", "29 - PROPOSED 2ND FL", "Existing Third"]
    # what only starts with a floor's name, or names a height or a kind, is no floor plan
    for t in ("FIRST AID STATION", "TYPE A", "TOP OF WALL", "SECOND FLOOR CEILING", "THIRD FLOOR FRAMING SECTION", "NORTH ELEVATION"):
        assert t not in plans(sheet((200, 600, 12, t), (200, 614, 8, sc))), t


def test_title_over_the_drawing():
    p = sheet((100, 60, 16, "PROPOSED SECOND FLOOR PLAN,"), (209, 80, 16, "UNIT 2"), (900, 740, 16, "PROPOSED SECOND FLOOR"), (900, 760, 16, "PLAN, UNIT 2"))
    assert plans(p) == ["PROPOSED SECOND FLOOR PLAN, UNIT 2"]


def test_what_names_no_plan():
    assert not plans(sheet((900, 300, 12, "SECOND FLOOR"), (900, 400, 12, "FIRST FLOOR"), (300, 700, 16, "EXISTING BACK ELEVATION")))      # heights on an elevation
    assert not plans(sheet((300, 400, 8, "NEW HARDWOOD FLOORING"), (300, 420, 12, "SEE FIRST FLOOR PLAN"), (300, 440, 6, "FIRST FLOOR PLAN")))
    # the title block's own title stands under no drawing when the drawings have titles
    p = sheet((200, 600, 12, "BASEMENT FLOOR PLAN"), (200, 614, 8, "1/4\" = 1'-0\""), (600, 600, 12, "FIRST FLOOR PLAN"), (600, 614, 8, "1/4\" = 1'-0\""), (1080, 700, 12, "BASEMENT AND FIRST"), (1080, 714, 8, "1/4\" = 1'-0\""))
    assert plans(p) == ["BASEMENT FLOOR PLAN", "FIRST FLOOR PLAN"]


def test_sheet_title():
    # a phone number, an initial or an office address is not the title
    assert named(sheet((780, 740, 14, "A3- PROPOSED SECOND FLOOR PLAN"), (900, 770, 16, "(617) 555-0100 / mail@office.com"))) == "A3- PROPOSED SECOND FLOOR PLAN"
    assert named(sheet((1150, 700, 24, "N"), (1100, 740, 8, "FRONT UNIT BASEMENT AND"), (1100, 750, 8, "FIRST FLOOR PLANS"))) == "FRONT UNIT BASEMENT AND FIRST FLOOR PLANS"
    assert named(sheet((1200, 500, 14, "EXISTING AND PROPOSED ROOF PLAN", 90), (1130, 700, 20, "K B A"))) == "EXISTING AND PROPOSED ROOF PLAN"
    assert named(sheet((900, 770, 16, "mail@office.com"))) == ""
    assert named(sheet((950, 700, 16, "SECOND FLOOR PLAN"))) == "SECOND FLOOR PLAN"


def house(*sheets):
    out = []
    for i, (title, heads, ft) in enumerate(sheets):
        out.append({"id": f"1-{i + 1}", "kind": "drawing", "sheet_no": f"A{i + 1}", "title": title, "plans": heads, "ppf": 18.0, "notes": [],
                    "walls": [{"o": "h", "c": 10, "a": 0, "b": ft * 18, "len_ft": ft, "thick_in": 4.5, "code": "WD-WALL-2X4"}]})
    return {"info": {}, "files": [{}], "sheets": out}


def test_counted():
    two = house(("FRONT UNIT PLANS", ["FRONT UNIT - FIRST FLOOR PLAN"], 200), ("FRONT UNIT PLANS", ["FRONT UNIT - SECOND FLOOR PLAN"], 180),
                ("REAR UNIT PLANS", ["REAR UNIT - FIRST FLOOR PLAN"], 300), ("REAR UNIT PLANS", ["REAR UNIT - SECOND FLOOR PLAN"], 280),
                ("FAR", ["FIRST FLOOR PROPOSED FAR", "SECOND FLOOR PROPOSED FAR"], 500))
    assert sorted(woodwalls.counted(two)) == ["1-1", "1-2", "1-3", "1-4"]
    one = house(("PLANS", ["FIRST FLOOR PLAN"], 200), ("PLANS", ["SECOND FLOOR PLAN"], 200), ("LARGE PLAN", ["REAR HOUSE - FIRST FLOOR PLAN"], 90))
    assert sorted(woodwalls.counted(one)) == ["1-1", "1-2"]
    unit = house(*[("PLANS", [f"PROPOSED {k} FLOOR PLAN, UNIT 2"], 200) for k in ("FIRST", "SECOND", "THIRD")], ("PLANS", ["PROPOSED FIRST FLOOR PLAN, UNIT 1"], 100))
    assert sorted(woodwalls.counted(unit)) == ["1-1", "1-2", "1-3", "1-4"]
    flats = house(("PLANS", ["UNIT A FLOOR PLAN"], 200), ("PLANS", ["UNIT B FLOOR PLAN"], 180), ("PLANS", ["UNIT A FINISHED PLAN"], 150))
    assert sorted(woodwalls.counted(flats)) == ["1-1", "1-2"]
    assert [woodwalls.stories({"title": t}) for t in ("LEVEL 02 PLAN", "LEVEL-03 PLAN", "LEVEL 12", "FLOOR ONE")] == [{"second"}, {"third"}, set(), {"first"}]
    sums = house(("ZONING COMPLIANCE - AREA CALCULATIONS", ["First Floor", "Third Floor"], 400), ("THIRD FLOOR PLAN - PROPOSED AND EXISTING", ["Third Floor - Existing", "Third Floor - Proposed"], 30))
    assert woodwalls.counted(sums)[0] == "1-2"


def test_small_buildings():
    """Section 318. A second small house or a garage by itself on the lot has floors of its own; a garage the house's plan already shows does not count twice."""
    def lot(*sheets, garage=False):
        p = house(*sheets)
        p["sheets"][0]["framing"] = {"garage": garage}
        for s in p["sheets"][1:]:
            s["framing"] = {"garage": False}
        return sorted(woodwalls.counted(p))
    main, adu, own = ("PLANS", ["PROPOSED MAIN HOUSE GROUND FLOOR PLAN"], 350), ("PLANS", ["PROPOSED ADU GROUND FLOOR"], 95), ("PLANS", ["PROPOSED GARAGE PLAN"], 60)
    assert lot(main, adu) == ["1-1", "1-2"]
    assert lot(main, own) == ["1-1", "1-2"] and lot(main, own, garage=True) == ["1-1"]
    assert lot(("PLANS", ["FIRST FLOOR PLAN"], 200), ("PLANS", ["FIRST FLOOR POWER PLAN"], 150)) == ["1-1"]


def test_brush_clearing_is_no_floor():
    p = house(("VEGETATIVE MANAGEMENT PLAN", ["VEGETATIVE MANAGEMENT PLAN SHOWING 100'-0\" RADIUS"], 690), ("GROUND FLOOR PLAN", ["PROPOSED GROUND FLOOR PLAN"], 350))
    assert woodwalls.counted(p) == ["1-2"]
    assert not any(woodwalls.LAND.search(t) for t in ("FIRST FLOOR PLAN", "UPPER LEVEL FLOOR PLAN"))


def test_letters_for_old_and_new():
    """"(E) MAIN FLOOR PLAN" beside "(N) MAIN FLOOR PLAN"."""
    for m in (wallsense, elevations):
        assert m.WAS.search("(E) MAIN FLOOR PLAN") and not m.WAS.search("(N) MAIN FLOOR PLAN") and not m.WAS.search("MAIN FLOOR PLAN (SEE NOTE E)")
    assert woodwalls.was({"title": "(E) MAIN FLOOR PLAN"}) and not woodwalls.was({"title": "(N) MAIN FLOOR PLAN"})
    assert woodwalls.NOW.search("(N) MAIN FLOOR PLAN") and woodwalls.NOW.search("(P) UPPER FLOOR") and not woodwalls.NOW.search("(E) MAIN FLOOR PLAN")


def test_slanted_letters():
    assert plans(sheet((300, 600, 12, "EIRST ELOOR PLAN"), (300, 614, 8, "1/4\" = 1'-0\""))) == ["FIRST FLOOR PLAN"]


def test_roof_titled_like_the_floor():
    two = [(200, 600, 12, "PROPOSED GARAGE PLAN"), (200, 614, 8, "1/4\" = 1'-0\""), (700, 600, 12, "PROPOSED GARAGE PLAN"), (700, 614, 8, "1/4\" = 1'-0\"")]
    ranks = lambda *more: sorted((v["title"], v["rank"]) for v in wallsense.views(sheet(*two, *more).get_text("words")))
    assert ranks((220, 400, 7, "STANDING SEAM METAL ROOFING"), (220, 450, 7, "4:12 SLOPE")) == [("PROPOSED GARAGE PLAN", 2), ("PROPOSED GARAGE PLAN (ROOF)", 1)]
    assert ranks() == ranks((220, 400, 7, "4:12 SLOPE")) == [("PROPOSED GARAGE PLAN", 2)] * 2


def test_key_samples():
    page = sheet((600, 700, 9, "EXISTING CONSTRUCTION"), (600, 730, 9, "NEW CONSTRUCTION"), (640, 400, 9, "NEW"), (640, 411, 9, "STAIRS"))
    for y in (690, 720):
        page.draw_rect(pymupdf.Rect(560, y, 587, y + 18))
    for k in range(6):
        page.draw_line((560 + 4 * k, 708), (566 + 4 * k, 690), width=0.5)
    page.draw_rect(pymupdf.Rect(560, 395, 600, 410), fill=(0.5, 0.5, 0.5))         # beside the note, not a sample
    got = oldwalls.key(oldwalls.picture(page), page.get_drawings(), page.get_text("words"))
    assert len(got["old"]) == 1 and len(got["new"]) == 1 and sum(got["new"][0]) < 0.02 < sum(got["old"][0])


def test_saved_words(tmp_path=None):
    page = sheet((200, 600, 12, "PROPOSED FIRST FLOOR"))
    kept = docqa._words_path
    path = os.path.join(tempfile.mkdtemp(), "w.json")
    docqa._words_path = lambda *a: path
    try:
        docqa.save_words("p", "1-1", page)
        lines = [q[4] for q in wallsense.text_lines(docqa.saved_words("p", "1-1"))]
    finally:
        docqa._words_path = kept
    assert "PROPOSED FIRST FLOOR" in lines and "KITCHEN" in lines and "LIVING ROOM" in lines



def test_sheet_name_with_the_scale_is_no_drawing():
    """Section 197. Four plans titled in large lettering without scale notes; the title block says FLOOR PLANS and gives the scale."""
    page = sheet((175, 330, 20, "EXISTING SECOND FLOOR"), (660, 330, 20, "EXISTING FIRST FLOOR"), (175, 680, 20, "PROPOSED SECOND FLOOR"),
                 (660, 680, 20, "PROPOSED FIRST FLOOR"), (700, 760, 26, "FLOOR PLANS"), (700, 775, 8, "1/8\" = 1'-0\""))
    got = plans(page)
    assert sorted(got) == ["EXISTING FIRST FLOOR", "EXISTING SECOND FLOOR", "PROPOSED FIRST FLOOR", "PROPOSED SECOND FLOOR"], got
    one = sheet((300, 700, 20, "FLOOR PLAN"), (300, 715, 8, "1/4\" = 1'-0\""))          # a lone plan called FLOOR PLAN with its scale stays a drawing
    assert plans(one) == ["FLOOR PLAN"], plans(one)


def test_banner_along_the_foot():
    """Section 200. The floor's name stands in a banner along the foot of the sheet; over the one scale note at its right end there is only a date."""
    foot = lambda name: sheet((205, 776, 23, name), (1086, 742, 14, "15 December 2016"), (1100, 757, 14, "BZA Submission"), (1138, 769, 11, "1/8\" = 1'-0\""), (28, 764, 15, "ARCHITECT"))
    got = plans(foot("SMITH RESIDENCE - PROPOSED SECOND FLOOR PLAN"))
    assert len(got) == 1 and "SECOND FLOOR" in got[0], got
    assert not plans(foot("SMITH RESIDENCE - PROPOSED SOUTH ELEVATION"))


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
