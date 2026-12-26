"""Pipeline: read sheets -> measure -> local vision -> takeoff -> bill of materials -> pricing/lead times -> value engineering."""
import copy, datetime as dt, hashlib, io, math, os, re, statistics, threading, time, traceback
from collections import defaultdict
import pymupdf
from PIL import Image
# The optional pymupdf-layout package makes find_tables run a layout model. Bidline ships without it and its table reading is
# tuned for the line-based finder, so keep that behavior (and its speed) even where the package happens to be installed.
if hasattr(pymupdf, "_layout_enabled"):
    pymupdf._layout_enabled = False
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import cellar, curvewalls, docintel, doorscale, openair, secondlook, elevations, geometry, hourfix, labor, ml, oldwalls, planfix, plantext, pricefix, proof, roomsense, scanlines, store, submarkup, symbolsense, underlay, vision, walls, wallsense, woodwalls, zlib
import docqa, pagesort, planchecks, readapart, schedfix, scheddoubt, schedpic, schedtable, schedules

JOBS = {}          # pid -> live job status
METHOD_RANK = {"manual": 0, "schedule": 1, "symbol": 2, "geometry": 3, "vision": 4}

NO_DOOR = schedules.NO_DOOR      # a cased opening is on the schedule, but no door is bought for it

def assemblies():
    return {a["code"]: a for a in store.load_data("assemblies.json")}

class AsmMatcher:
    def __init__(self):
        # drawing text is matched to the program's own assemblies; the trade estimators' starter assemblies are added
        # from their forms (or by hand), so reading a set prices the same way it did before they were added
        A = {k: a for k, a in assemblies().items() if not a.get("starter")}
        self.codes = list(A)
        docs = [f"{a['desc']} {a['aliases']} {a['code'].replace('-', ' ')}" for a in A.values()]
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit(docs)
        self.X = self.vec.transform(docs)
    def match(self, text, min_score=0.18):
        s = cosine_similarity(self.vec.transform([text]), self.X)[0]
        i = int(s.argmax())
        return self.codes[i] if s[i] >= min_score else None

SHEET_RX = re.compile(r"((?:\b\d{1,2}-(?=[A-Z]{1,2}-?\d{3}))?\b[ACDEFGILMPST][A-Z]?[-.]?\d{1,3}(?:\.\d{1,2})?[A-Z]?)\b")
def guess_sheet_no(page):
    """Sheet numbers are printed largest in the title block: take the biggest text that looks like one."""
    road = planchecks.road_sheet_no(planchecks.words_of(page), page.rect.width, page.rect.height)
    if road:
        return road
    if best := planchecks.boxed_sheet_no(planchecks.words_of(page), page.rect.width, page.rect.height):
        return best
    best = (0, "")
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for sp in l["spans"]:
                t = sp["text"].strip()
                if SHEET_RX.fullmatch(t) and re.search(r"\d", t) and sp["size"] > best[0]:
                    best = (sp["size"], t)
    return best[1]

def ocr_copy(page):
    """A searchable copy of a scanned page: Tesseract (inside PyMuPDF) adds a text layer at the page's own size, so every
    text reader (sheet numbers, wall schedules, notes, references, soil reports) works on scans too. Returns (page, text)."""
    td = docintel.tessdata()
    if not td:
        return None, ""
    try:
        W, H = page.rect.width, page.rect.height
        dpi = max(120, min(300, int(7000 / (max(W, H) / 72))))
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        doc = pymupdf.open("pdf", pix.pdfocr_tobytes(language="eng", tessdata=td))
        op = doc[0]
        if abs(op.rect.width - W) > 2:          # keep PDF coordinates identical to the original page
            k = W / op.rect.width
            doc2 = pymupdf.open()
            np_ = doc2.new_page(width=W, height=H)
            np_.show_pdf_page(np_.rect, doc, 0)
            doc, op = doc2, doc2[0]
        _KEEP.append(doc)
        if W * H > 800000 or W > H:             # a drawing: also the lettering among its line work
            try:
                plantext.add_to(op, pix, td)
            except Exception:   # noqa: BLE001 - the plain read stands
                pass
        return op, op.get_text()
    except Exception:
        return None, ""

def picture_scale(page):
    """The scale note printed inside a picture on a sheet that has text of its own but no scale in it (a pasted scan of a
    plan, for one). Returns the line that holds it, or "". The largest pictures are looked at first, six at most."""
    td = docintel.tessdata()
    if not td:
        return ""
    whole, spots = page.rect.width * page.rect.height, []
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & page.rect
        if not r.is_empty and r.width * r.height >= .01 * whole and min(info["width"], info["height"]) >= 150 and not any(r in q for q in spots):
            spots.append(r)
    for r in sorted(spots, key=lambda q: -q.width * q.height)[:6]:
        try:
            dpi = max(120, min(300, int(7000 / (max(r.width, r.height) / 72))))
            with pymupdf.open("pdf", page.get_pixmap(dpi=dpi, clip=r, alpha=False).pdfocr_tobytes(language="eng", tessdata=td)) as doc:
                lines = doc[0].get_text().split("\n")
        except Exception:   # noqa: BLE001 - the sheet is read without it
            continue
        for line in lines:
            if len(line) < 80 and geometry.scale_notes(line):
                return line.strip()
    return ""

_KEEP = []      # OCR copies stay open while a read runs (their pages are referenced); cleared at the end of ingest

TELL = None     # set in the program that only reads (readapart.py): what happens is told to Bidline instead of kept here

def _log(pid, msg, progress=None):
    if TELL:
        return TELL({"log": msg, "progress": progress})
    j = JOBS.setdefault(pid, {"status": "running", "log": [], "progress": 0})
    j["log"].append(time.strftime("%H:%M:%S ") + msg)
    if progress is not None:
        j["progress"] = progress

def _live(pid, step, sheet=None, found=None, total=None):
    """What the page shows while a set is read: the sheet being worked on, the step, and what was found on it so far.
    sheet: the fields the list of sheets shows; found: marks to draw, in the sheet's own points."""
    if TELL:
        return TELL({"step": step, "sheet": sheet, "found": found, "total": total})
    j = JOBS.setdefault(pid, {"status": "running", "log": [], "progress": 0})
    v = j.setdefault("live", {"now": None, "step": "", "total": 0, "sheets": []})
    v["step"] = step
    if total:
        v["total"] = total
    if sheet:
        v["now"] = sheet["id"]
        at = next((x for x in v["sheets"] if x["id"] == sheet["id"]), None)
        if at:
            at.update(sheet)
        else:
            v["sheets"].append(dict(sheet))
        if sheet.get("done") and v["total"]:
            j["progress"] = max(j.get("progress") or 0, 2 + int(24 * sum(1 for x in v["sheets"] if x.get("done")) / v["total"]))
        if found:
            j.setdefault("found", {}).setdefault(sheet["id"], {}).update(found)

def _heard(pid, event):
    """One line from the program doing the reading."""
    if "log" in event:
        _log(pid, event["log"], event.get("progress"))
    else:
        _live(pid, event["step"], event.get("sheet"), event.get("found"), event.get("total"))

def _marks(s):
    """What has been found on a sheet, as the marks the live view draws."""
    sp = s.get("spaces") or {}
    return {"walls": [{k: w[k] for k in ("o", "a", "b", "c", "p", "code") if k in w} for w in s["walls"]],
            "rooms": [{"id": r["id"], "name": r.get("name") or "", "ring": r["ring"]} for r in sp.get("rooms", []) if not r.get("repeat_of")],
            "symbols": [b for c in s["clusters"] for b in c["boxes"]], "recognized": [f["bbox"] for f in s.get("recognized") or []],
            "schedules": [x["bbox"] for x in s["schedules"]]}

def read_files(p, pid):
    """Every sheet of the project, read in a program of its own so the window keeps answering (readapart.py)."""
    if os.environ.get("BIDLINE_READ_HERE") != "1":
        try:
            return readapart.read(pid, lambda e: _heard(pid, e))
        except readapart.Unavailable as e:
            _log(pid, f"Reading inside Bidline's own program, because a second one could not finish: {e}. The window may pause on large sheets.")
            JOBS[pid].pop("live", None)
            JOBS[pid].pop("found", None)
    return ingest(p, pid)

# ---------------------------------------------------------------- ingest
def file_sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ingest(p, pid):
    """Render every page and measure what the vector geometry gives exactly."""
    sheets, words_by_sheet = [], {}
    settings = store.get_settings()
    lib = {r["signature"]: dict(r) for r in store.db().execute("SELECT * FROM symbol_library")}
    files = p["files"]
    walls_mode = store.is_geo(p["info"].get("kind"))
    seen = {}
    ahead, total = _read_ahead(files, pid, settings)
    _live(pid, "Opening the drawings", total=total)
    for fi, f in enumerate(files):
        path = store.project_path(pid, "files", f["stored"])
        try:
            digest = file_sha1(path)
        except OSError:
            _log(pid, f"Skipped {f['name']}: the file is missing from the project folder. Remove it and add it again.")
            continue
        if digest in seen:          # the same file added twice: read it once
            _log(pid, f"Skipped {f['name']}: it is the same file as {seen[digest]}, which is already being read.")
            continue
        seen[digest] = f["name"]
        try:
            doc = pymupdf.open(path)
            if doc.page_count < 1:
                raise ValueError("it has no pages")
        except Exception:
            _log(pid, f"Skipped {f['name']}: it could not be opened (the file is empty, damaged or not really a "
                      f"{os.path.splitext(f['name'])[1][1:].upper() or 'drawing'}). If it came out of a .zip, extract the zip first, "
                      f"then remove this file and add the extracted one.")
            continue
        is_image = not doc.is_pdf
        running = None
        for pno in range(doc.page_count):
            page = geometry.upright(doc[pno])
            sid = f"{fi + 1}-{pno + 1}"
            _log(pid, f"Reading {f['name']} page {pno + 1}")
            W, H = page.rect.width, page.rect.height
            zoom = settings["render_px"] / max(W, H)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            pix.save(store.project_path(pid, "sheets", f"{sid}.png"))
            tz = 420 / max(W, H)
            page.get_pixmap(matrix=pymupdf.Matrix(tz, tz), alpha=False).save(store.project_path(pid, "sheets", f"{sid}_t.png"))
            card = {"id": sid, "file": f["name"], "page": pno + 1, "w": W, "h": H, "name": "", "title": "", "done": False}
            _live(pid, "Reading the text", card, {})
            text = page.get_text()
            drawn = read = None                  # words of a sheet whose tables are lettered with lines
            tpage, method = page, "pdf"     # tpage: the page whose text layer is read (an OCR copy for scans)
            if len(text.strip()) < 30 and settings.get("use_ocr", True):
                _log(pid, f"OCR on {f['name']} page {pno + 1} (scanned, no text layer)")
                _live(pid, "Reading the lettering from the picture, because the sheet has no text in it", card)
                tpage, otext = _ocr_ready(ahead, sid) or ocr_copy(page)
                if tpage is not None and len(otext.strip()) >= 30:
                    text, method = otext, "ocr"
                else:
                    tpage = page
            elif not is_image and not walls_mode and settings.get("use_ocr", True) and (drawn_lettering(page, text) or lettered_tables(page, text)):
                _log(pid, f"Reading lettering drawn as lines on {f['name']} page {pno + 1}")
                _live(pid, "Reading the lettering, which is drawn as lines on this sheet", card)
                copy, otext = ocr_copy(page)
                read = copy
                note = wallsense.drawn_scale(otext) if copy is not None and not geometry.scale_notes(text) else ""
                if note:        # the sheet's own text stays, the lettering and its scale note are added
                    tpage, text, method = copy, text + "\n" + otext + "\n" + note, "lines"
                elif copy is not None and (schedtable.may_have(text + "\n" + otext) or schedtable.hints(copy.get_text("words"))):
                    drawn = page.get_text("words") + copy.get_text("words")
            named = []                      # titles of drawings read from their outlines, and notes on what is new and what is there
            if method == "pdf" and not is_image and not walls_mode and settings.get("use_ocr", True) and drawn_notes(page, text):
                _log(pid, f"Reading the notes, which are drawn as lines, on {f['name']} page {pno + 1}")
                _live(pid, "Reading the notes, which are drawn as lines on this sheet", card)
                copy = read if read is not None else ocr_copy(page)[0]        # the search for tables may have read it already
                told = new_or_old(copy.get_text("words")) if copy is not None else []
                if told:
                    named = [(*w[:5], w[5] + 100000, *w[6:]) for r in told for w in r]
                    text += "\n" + "\n".join(" ".join(q[4] for q in r) for r in told)
            if method == "pdf" and not named and not is_image and not walls_mode and settings.get("use_ocr", True) and bare_lettering(page, text):
                _log(pid, f"Reading the names of the drawings, which are drawn as outlines, on {f['name']} page {pno + 1}")
                _live(pid, "Reading the names of the drawings, which are drawn as outlines on this sheet", card)
                copy, otext = ocr_copy(page)
                if copy is not None:        # the sheet's own text stays; only the lines that name a drawing are added
                    rows = defaultdict(list)
                    for w in copy.get_text("words"):
                        rows[(w[5], w[6])].append(w)
                    told = [r for r in rows.values() if NAMED.search(" ".join(q[4] for q in r)) or geometry.scale_notes(" ".join(q[4] for q in r))]
                    if any(NAMED.search(" ".join(q[4] for q in r)) for r in told):
                        named = [(*w[:5], w[5] + 100000, *w[6:]) for r in told for w in r]       # lines of their own beside the sheet's text
                        text += "\n" + "\n".join(" ".join(q[4] for q in r) for r in told)
            pictured = ""
            if method == "pdf" and not is_image and len(text.strip()) >= 30 and settings.get("use_ocr", True) and not geometry.scale_notes(text) and pagesort.is_drawing(page, text, W, H):
                pictured = picture_scale(page)
                if pictured:
                    text += "\n" + pictured
            words = tpage.get_text("words") + named
            blocks = tpage.get_text("blocks")
            scanned_text = method == "ocr" and (walls.is_report(text) or bool(pagesort.section_heads(text)) or (H > W and W * H < 800000))
            shown = words           # what can be seen of them, for the schedules and the count of their marks
            is_dwg = (is_image or pagesort.is_drawing(page, text, W, H)) and not scanned_text
            ppf, scale_label = geometry.detect_scale(text)
            noted = ppf
            ppf, scale_label, size_note = planchecks.check(ppf, scale_label, text, tpage)
            if is_dwg and walls_mode and not ppf and not re.search(r"NOT\s+TO\s+SCALE", text, re.I):
                ppf, scale_label, size_note = planchecks.bar_scale(tpage)
            if is_dwg and not is_image and not walls_mode and not size_note:
                ppf, scale_label, size_note = wallsense.scale_by_dimensions(ppf, scale_label, text, page.get_drawings(), words)
            s = {"id": sid, "file": f["name"], "page": pno + 1, "w": W, "h": H, "zoom": zoom, "kind": "drawing" if is_dwg else "text",
                 "sheet_no": guess_sheet_no(tpage) if is_dwg else "", "title": "", "discipline": "", "scale": scale_label,
                 "ppf": ppf, "walls": [], "clusters": [], "rooms": [], "gross_sf": None, "schedules": [], "vision": None,
                 "framing": woodwalls.words_of(text) if is_dwg else {}, "notes": [], "vector": False, "text_len": len(text), "text_method": method,
                 "set": f.get("set") or "Bid set", "set_seq": docintel.set_seq(f.get("set") or "Bid set")}
            if named:
                s["outlined"] = [[round(v, 1) for v in w[:4]] + list(w[4:]) for w in named]
            if size_note:
                s["notes"].append(size_note)
            if noted and ppf and abs(ppf / noted - 1) > 0.01:
                s["printed"] = round(ppf / noted, 4)
            if pictured:
                s["notes"].append(f"The scale was read from a picture on this sheet ({pictured}). A pasted picture may have been resized: check it against a dimension.")
            if method == "lines":
                s["notes"].append(f"This sheet's lettering is drawn as lines, so it was read from the picture. The scale was read as {scale_label}: check it against the sheet.")
                docqa.save_words(pid, sid, tpage)
            if method == "ocr":
                s["notes"].append("Scanned page: its text was read by OCR. Check numbers that matter against the image.")
                docqa.save_words(pid, sid, tpage)
            number = title = ""
            if is_dwg and (method == "ocr" or (method == "lines" and not s["sheet_no"])):
                try:
                    number, title = plantext.corner(page, docintel.tessdata())
                    s["sheet_no"] = number or s["sheet_no"]
                except Exception:   # noqa: BLE001 - what the plain read gave stands
                    pass
            docintel.save_text(pid, sid, text)
            try:
                docintel.page_meta(tpage, s, text)
            except Exception as e:
                s["notes"].append(f"Register details could not be read: {e}")
            if number:
                s["title"] = title or (s["title"] if plantext.TITLE.search(s["title"].upper()) else "")
                s["discipline"] = docintel.discipline(number, s["title"], text)
            card.update(name=s["sheet_no"], title=s["title"], drawing=is_dwg)
            _live(pid, "Finding the schedules, walls and symbols" if is_dwg else "Sorting the page", card)
            if is_dwg:   # the project's own legend and abbreviation list, where this sheet has one
                try:
                    s["legend"] = docintel.read_legend(page, tpage if method == "ocr" else None)
                except Exception:   # noqa: BLE001 - the rest of the read goes on
                    s["legend"] = {}
            if is_dwg and not is_image and walls_mode:
                s["vector"] = len(page.get_drawings()) > 50 and not _scan(page)
            elif is_dwg and not is_image:
                drawings = page.get_drawings()
                s["vector"] = len(drawings) > 50 and not _scan(page)
                s["rooms"], s["gross_sf"] = geometry.area_tags(blocks)
                if method == "pdf":
                    shown = schedpic.showing(page, words)
                s["schedules"] = read_schedules(s, page, text, shown, drawings, method, drawn)
                if ppf and s["vector"]:
                    read_walls(s, drawings, page.rect, words, page=page)
                    ppf = s["ppf"]
                    pasted = half_picture(s, page, words, text)
                    cl = geometry.symbol_clusters(drawings, ppf)
                    for c in cl:
                        hit = lib.get(c["signature"])
                        c["code"], c["source"] = (hit["code"], "library") if hit else (None, "")
                    s["clusters"] = cl
                    _live(pid, "Measuring the rooms and recognizing doors, windows and fixtures", card, _marks(s))
                    if not pasted:
                        read_spaces(s, drawings, page.rect, words, text)
                elif not ppf and (s["vector"] or _scan(page)):
                    s["notes"].append("No scale note found. Set the scale on the Sheets page to measure walls and symbols.")
                    if s["vector"] and not walls_mode and not re.search(r"NOT\s+TO\s+SCALE", text, re.I) and any(v["rank"] == 2 for v in wallsense.views(words)):
                        s["leaves"] = [round(q[2], 2) for q in doorscale.swings(drawings, 40)]
                if ppf and not s["vector"] and _scan(page):
                    _live(pid, "Finding the walls on the picture", card)
                    read_scan(s, page, words, text)
                    ppf = s["ppf"]
                if s["vector"]:
                    read_elevations(s, drawings, page.rect, words)
            # retaining walls: wall schedules, callouts, TW/BW elevations and notes; soil-report facts on text pages
            try:
                if is_dwg and (not is_image or method == "ocr"):
                    s["rw"] = walls.read_drawing(tpage, s["sheet_no"] or sid, ppf, walls_mode)
                    if s["rw"]:
                        _log(pid, f"Retaining walls on {s['sheet_no'] or sid}: " + (", ".join(sorted({w['id'] for k in ('table', 'callouts') for w in s['rw'][k]} | {x['id'] for x in s['rw'].get('profiles', [])})) or "notes only"))
                elif not is_dwg:
                    if running is None:
                        running = walls.running_lines(pg.get_text() for pg in doc)
                    s["geo"] = walls.read_report(text, f"{f['name']} p.{pno + 1}", running)
                    s["is_report"] = walls.is_report(text)
            except Exception as e:
                s["notes"].append(f"Retaining-wall reader failed on this sheet: {e}")
            words_by_sheet[sid] = shown
            sheets.append(s)
            card.update(name=s["sheet_no"], title=s["title"], done=True, walls=round(sum(w["len_ft"] for w in s["walls"])), scale=s["scale"] or "",
                        rooms=len([r for r in (s.get("spaces") or {}).get("rooms", []) if not r.get("repeat_of")]), symbols=sum(c["count"] for c in s["clusters"]),
                        schedules=len(s["schedules"]))
            _live(pid, "Sheet read", card, _marks(s))
        doc.close()
    if ahead:
        ahead.close()
    _KEEP.clear()
    printed_alike(p, pid, sheets)
    scale_by_doors(p, pid, sheets)
    docintel.settle_pages(pid, sheets)      # specification pages with no heading, bid forms and contract papers, by their place in the file
    # schedule marks counted across all drawing sheets, and the measured rooms given their numbers
    schedules.settle(sheets, words_by_sheet)
    schedules.number_rooms(sheets, words_by_sheet)
    return sheets

def read_schedules(s, page, text, words, drawings, method, drawn=None):
    """The door, window, finish and fixture schedules of a sheet, cell by cell (schedules.py)."""
    words = schedtable.tidied(words)
    out, tries = [], [(words, method)] if schedtable.may_have(text) or schedtable.hints(words) else []
    if tries and method == "ocr" and len(drawings) > 1000 and not any(pymupdf.Rect(i["bbox"]).get_area() > .5 * page.rect.get_area() for i in page.get_image_info()):
        tries = [(words, "lines")]          # not a scan: only its lettering is drawn, and its ruled lines are real
    if drawn:           # tables lettered with lines are added to the ones read from the sheet's own words
        tries.append((drawn, "lines"))
    try:
        for ws, how in tries:
            for t in schedules.read(page, ws, drawings, docintel.tessdata(), how == "ocr", how == "lines"):
                b = t["bbox"]
                if not any(b[0] < o["bbox"][2] and b[2] > o["bbox"][0] and b[1] < o["bbox"][3] and b[3] > o["bbox"][1] for o in out if how == "lines"):
                    out.append(t)
    except Exception as e:   # noqa: BLE001 - the rest of the sheet is still read
        s["notes"].append(f"The schedules on this sheet could not be read: {e}")
    s["schedules_unread"] = []
    for ws, _ in tries:
        try:
            s["schedules_unread"] += scheddoubt.unread(ws, drawings, page.rect.width, page.rect.height, out + [{"bbox": u["box"]} for u in s["schedules_unread"]], [tuple(i["bbox"]) for i in page.get_image_info()][:400])
        except Exception:   # noqa: BLE001 - only a hint for the estimator
            pass
    return out


def _read_ahead(files, pid, settings):
    """Pages with no text take longest, so their lettering is read ahead, several at a time. Returns (readapart.Pages or
    None, how many pages there are). Only in the program that does nothing but read."""
    jobs, total, seen = [], 0, set()
    for fi, f in enumerate(files):
        path = store.project_path(pid, "files", f["stored"])
        try:
            digest = file_sha1(path)
            if digest in seen:
                continue
            seen.add(digest)
            with pymupdf.open(path) as doc:
                total += doc.page_count
                if TELL and settings.get("use_ocr", True) and docintel.tessdata():
                    jobs += [(f"{fi + 1}-{n + 1}", path, n) for n in range(doc.page_count) if len(doc[n].get_text().strip()) < 30]
        except Exception:   # noqa: BLE001 - the read itself says what is wrong with the file
            continue
    return (readapart.Pages(jobs) if len(jobs) > 1 else None), total

def _ocr_ready(ahead, sid):
    """(page, text) of the searchable copy made ahead, or None."""
    path = ahead.get(sid) if ahead else None
    if not path:
        return None
    try:
        doc = pymupdf.open("pdf", open(path, "rb").read())
    except Exception:   # noqa: BLE001
        return None
    _KEEP.append(doc)
    return doc[0], doc[0].get_text()

def drawn_lettering(page, text):
    """A line drawing with next to no text and no scale note: its lettering was plotted as strokes."""
    return len(text) < 3000 and not geometry.scale_notes(text) and len(page.get_drawings()) > 3000

def lettered_tables(page, text):
    """A sheet whose title block is text and names a schedule, while the rest of its lettering was plotted as strokes: the schedule
    can only be read from the picture."""
    return len(text) < 3000 and schedtable.may_have(text) and not schedtable.hints(ws := page.get_text("words")) and not schedtable.typed(ws) and len(page.get_drawings()) > 3000


TITLED = re.compile(r"FLOOR|PLAN|ELEVATION|SECTION|DETAIL|BASEMENT|ATTIC|ROOF", re.I)
NAMED = re.compile(r"\b(?:PLANS?|ELEVATIONS?|SECTIONS?)\b", re.I)         # a line that names a drawing

def bare_lettering(page, text):
    """A drawing with text on it and not one titled drawing: the names under its drawings were plotted as outlines, though
    its notes and room names may be text."""
    return len(text) < 3000 and len(page.get_drawings()) > 150 and not any(TITLED.search(v["title"] or "") for v in wallsense.views(page.get_text("words")))

NEW_OR_OLD = re.compile(r"\bEXIST|\bNEW\b|\bPROPOSED\b|\([NE\u20ac\u00a3]\)|\bNO\s+WORK\b|\bNO\s+CHANGE", re.I)

def drawn_notes(page, text):
    """A floor plan whose titles and room names are text while its notes were plotted as strokes: thousands of strokes, a few
    words, and none of them is a key to new and old walls."""
    if len(text) >= 3000 or len(page.get_drawings()) <= 8000:
        return False
    words = page.get_text("words")
    return any(v["rank"] == 2 for v in wallsense.views(words)) and not any(oldwalls.OLD.search(q[4]) or oldwalls.NEW.search(q[4]) for q in oldwalls._lines(words)) and plotted_lines(page, words) >= 40

def plotted_lines(page, words, z=2):
    """How many lines of lettering the sheet's picture shows where the file has no text: rows of four or more marks as tall as
    letters, side by side on one foot line."""
    import numpy as np
    from scipy import ndimage
    pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
    ink = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width] < 150        # a new array: the picture itself is read only
    for w in words:
        ink[max(0, int(w[1] * z)):int(w[3] * z) + 1, max(0, int(w[0] * z)):int(w[2] * z) + 1] = False
    lab, _ = ndimage.label(ink, np.ones((3, 3)))
    B = np.array([(b[1].start, b[0].start, b[1].stop, b[0].stop) for b in ndimage.find_objects(lab)], float).reshape(-1, 4) / z
    h, w = B[:, 3] - B[:, 1], B[:, 2] - B[:, 0]
    B = B[(h >= 4) & (h <= 12) & (w >= 0.8) & (w <= 1.3 * h)]
    B = B[np.lexsort((B[:, 0], np.round(B[:, 3])))]
    h = B[:, 3] - B[:, 1]
    side = (np.abs(np.diff(B[:, 3])) < 1.1) & (np.abs(np.diff(h)) < 1.1) & (np.diff(B[:, 0]) > 0) & (B[1:, 0] - B[:-1, 2] < 0.9 * h[1:])
    rows = run = 0
    for on in side.tolist():
        run = run + 1 if on else 0
        rows += run == 4
    return rows

def new_or_old(words):
    """The lines read from the picture that say what is new, what stands already or where no work is done, each with the two lines under it."""
    rows = defaultdict(list)
    for w in words:
        rows[(w[5], w[6])].append(w)
    rows = [sorted(r, key=lambda w: w[0]) for r in rows.values()]
    box = [(r[0][0], min(w[1] for w in r), max(w[3] for w in r)) for r in rows]
    keep = set()
    for i, r in enumerate(rows):
        if not NEW_OR_OLD.search(" ".join(w[4] for w in r)):
            continue
        keep.add(i)
        x, y0, y1 = box[i]
        h = max(y1 - y0, 1)
        keep |= {j for j, (a, b, c) in enumerate(box) if abs(a - x) < 3 * h and 0 < b - y0 < 3.2 * h and c - b < 2 * h}
    out = []
    for i in sorted(keep):
        each = sorted((w[2] - w[0]) / len(w[4]) for w in rows[i])[len(rows[i]) // 2]        # the reader's boxes can reach over the line below: a letter is not that much taller than wide
        mid, half = (box[i][1] + box[i][2]) / 2, min(box[i][2] - box[i][1], 2 * each) / 2
        out.append([(w[0], mid - half, w[2], mid + half, *w[4:]) for w in rows[i]])
    return out

def _scan(page):
    """Whether pictures cover the page and there are next to no lines on it. Some scanning programs cut the page into several
    pictures and draw a few dozen of its longest lines again."""
    n = len(page.get_drawings())
    share = sum(abs(pymupdf.Rect(i["bbox"]) & page.rect) for i in page.get_image_info()) / max(abs(page.rect), 1)
    return n <= 50 and share > 0.5 or n <= 400 and share > 0.95

def read_scan(s, page, words, text, keep_scale=False):
    """The walls and rooms of a scanned sheet, from the lines found on its picture. What is found is told apart as less sure."""
    s["notes"] = [n for n in s["notes"] if n != SCANNED]
    s.pop("pictured", None)
    title = s.get("title") or ""
    if wallsense.NOT_PLAN.search(title) and not wallsense.FLOOR.search(title) and not any(v["rank"] == 2 for v in wallsense.views(words)):
        return              # elevations, sections and details
    try:
        drawings = scanlines.drawings(page, s["ppf"])
        if len(drawings) < 30:
            return
        read_walls(s, drawings, page.rect, words, keep_scale=keep_scale, page=page, scan=True)
        if s["walls"]:
            s["pictured"] = True
            s["notes"].append(SCANNED)
            read_spaces(s, drawings, page.rect, words, text)
    except Exception as e:   # noqa: BLE001 - the rest of the read goes on
        s["walls"] = []
        s["notes"].append(f"The walls on this scan could not be read: {e}")

SCANNED = "This sheet is a scan. Its walls were read from the picture and need a look: some may be missing."

def read_walls(s, drawings, rect, words, keep_scale=False, page=None, scan=False):
    """The sheet's walls. A sheet with drawings at several scales is measured at the scale of its floor plan."""
    s["notes"] = [n for n in s["notes"] if n not in (s.get("wall_notes") or [])]
    title = s.get("title") or ""
    views = wallsense.views(words)
    seen = [v for v in views if v["rank"] == 2][:12]
    s["lot"] = woodwalls.on_the_lot(views, s.get("ppf"), " ".join(w[4] for w in words))
    s["plans"], s["plan_at"] = [v["title"] for v in seen], [[round(v["x"], 1), round(v["y"], 1)] for v in seen]
    if wallsense.NOT_PLAN.search(title) and not wallsense.FLOOR.search(title) and not s["plans"]:
        s["walls"], s["wall_notes"] = [], ["No walls measured: the drawings on this sheet are elevations, sections or details."]
        s["notes"] += s["wall_notes"]
        return
    s["before"] = []
    s.pop("read", None)
    s.pop("told", None)
    s.pop("against", None)
    s.pop("key", None)
    lines = drawings if scan else curvewalls.straight(drawings, s["ppf"])        # straight lines stored as curves
    s["walls"], notes, ppf = wallsense.read_plan(lines, rect, s["ppf"], [x["bbox"] for x in s["schedules"]], words,
                                                   printed=1.0 if keep_scale else s.get("printed") or 1.0, before=s["before"], **({"scan": True} if scan else {}))
    s["walls"] = wallsense.once(s["walls"], ppf)
    if not scan:
        s["walls"] += curvewalls.read(drawings, ppf, s["walls"])         # two arcs round one centre: a curved wall
    if not keep_scale and abs(ppf / s["ppf"] - 1) > 0.01:
        s["ppf"], s["scale"] = ppf, wallsense.scale_label(words, ppf) or s["scale"]
        notes.append(f"This sheet has drawings at several scales. The floor plan was measured at {s['scale']}, the scale under its title.")
    if page is not None:
        oldwalls.mark(page, s, drawings, words)
        if s["walls"] and ("basement" in woodwalls.stories(s) or scan or oldwalls.TELLS.search(woodwalls.titles(s))):
            cellar.mark(oldwalls.picture(page), s)
        if s["before"]:
            cellar.mark(oldwalls.picture(page), {"walls": s["before"], "ppf": s["ppf"]})
        underlay.keep(page, s)
    s["proof"] = proof.read(s, drawings, words)
    s["doors"] = None if scan else doorscale.read(s, drawings)
    try:
        s["more"] = secondlook.look(page, s) if page is not None else None
    except Exception:           # noqa: BLE001 - the second look only asks; without it the sheet reads as before
        s["more"] = None
    s["wall_notes"] = notes
    s["notes"] += notes


def half_picture(s, page, words, text):
    """Some sheets hold one plan drawn with lines and another pasted in as a picture. When pictures cover the sheet and a titled
    plan on it gave no wall though another did, or shadows are drawn beside its walls, the whole sheet is read from its picture. That is kept if it gives walls on more of the plans, or on the new one where only the old one was drawn with lines."""
    s.pop("pasted", None)
    drawn = lambda q: (any(not old for _, _, old, _ in oldwalls.drawings_of(q)), len(oldwalls.drawings_of(q))) if q["walls"] else (False, 0)
    had = drawn(s)
    if had[1] >= len(s["plans"]) or sum(abs(pymupdf.Rect(i["bbox"]) & page.rect) for i in page.get_image_info()) < 0.9 * abs(page.rect):
        return False
    if not had[1] and scanlines.shadows(oldwalls.picture(page, shaded=True)) is None:        # the walls are drawn with shadows, or the picture is something else
        return False
    other = copy.deepcopy(s)
    other["before"] = []
    read_scan(other, page, words, text, keep_scale=True)
    if not other["walls"] or drawn(other) <= had:
        return False
    s.clear()
    s.update(other, pasted=True)
    return True


def printed_alike(p, pid, sheets):
    """Sheets of one size in one file come from one print. When the dimensions show that some were printed smaller than they
    were drawn, the others that have a scale note were too, though their own dimensions are too few to show it."""
    sets = defaultdict(list)
    for s in sheets:
        if s["kind"] == "drawing" and s["ppf"]:
            sets[s["file"], round(s["w"]), round(s["h"])].append(s)
    for group in sets.values():
        small = [s["printed"] for s in group if s.get("printed")]
        size = statistics.median(small) if small else 1.0
        rest = [s for s in group if not s.get("printed") and s.get("text_method") != "ocr"]
        doors = [s["doors"]["ft"] for s in rest if s.get("doors")]
        fit = lambda k: sum(doorscale.FITS[0] <= ft * k <= doorscale.FITS[1] for ft in doors)
        if size > 0.8 or max(small) - min(small) > 0.05 * size or len(small) + fit(1 / size) < 2 or fit(1) > fit(1 / size):
            continue
        for s in rest:
            s["ppf"], s["scale"], s["printed"] = s["ppf"] * size, f"{s['scale']} printed at {size:.0%}", round(size, 4)
            if s["vector"]:
                _log(pid, f"{s['sheet_no'] or s['id']} was printed at {size:.0%} like the sheets with it: measuring it again")
                measure_again(p, pid, s)
            s["notes"].append(f"Other sheets of this print are at {size:.0%} of the size they were drawn, by their dimensions. The scale of this one was corrected the same way.")


def lettering(pid, s, page):
    """(words, text) of a sheet as they were when it was first read. Lettering drawn as lines is not in the file: what was read
    from its picture then was kept, and a sheet measured again without it has no titles and no room names."""
    kept = docqa.saved_words(pid, s["id"]) if s.get("text_method") in ("ocr", "lines") else []
    if kept:
        return kept, " ".join(w[4] for w in kept)
    outlined = [tuple(w) for w in s.get("outlined") or []]
    return page.get_text("words") + outlined, page.get_text() + "\n" + " ".join(w[4] for w in outlined)


def measure_again(p, pid, s):
    """The walls, rooms and elevations of a sheet with lines on it, once its scale is known better."""
    with pymupdf.open(store.project_path(pid, "files", p["files"][int(s["id"].split("-")[0]) - 1]["stored"])) as doc:
        page = geometry.upright(doc[s["page"] - 1])
        drawings, (words, text) = page.get_drawings(), lettering(pid, s, page)
        read_walls(s, drawings, page.rect, words, page=page)
        if not half_picture(s, page, words, text):
            read_spaces(s, drawings, page.rect, words, text)
        read_elevations(s, drawings, page.rect, words)
    s["notes"] = [n for n in s["notes"] if not n.startswith("No scale note")]


def scale_by_doors(p, pid, sheets):
    """Floor plans with no scale on them are measured by their doors. Sheets of one size in one file are printed alike, so the
    doors of all of them count where a sheet has too few of its own."""
    bare = [s for s in sheets if s.get("leaves") is not None and not s["ppf"]]
    got = {}
    for s in bare:
        got[s["id"]] = doorscale.alone(s["leaves"]) or doorscale.alone([v for q in bare if (q["file"], q["w"], q["h"]) == (s["file"], s["w"], s["h"]) for v in q["leaves"]])
    for s in bare:
        ppf = got[s["id"]]
        s.pop("leaves")
        if not ppf:
            continue
        known = next((k for k, v in geometry.SCALE_CHOICES.items() if abs(ppf / v - 1) < 0.005), None)
        s["ppf"], s["scale"] = ppf, known or f"{ppf:.4g} points to the foot"
        _log(pid, f"No scale is written on {s['sheet_no'] or s['id']}: measuring it by its doors")
        measure_again(p, pid, s)
        s["notes"].append(f"No scale note was found. The widths of the doors give the scale: {s['scale']}. Check it against one dimension.")


def scan_again(p, pid, s):
    """Reads the walls of a scanned plan sheet once its scale is set or changed. False when the sheet is not a scan."""
    if s.get("vector") or s.get("kind") != "drawing" or not p.get("files"):
        return False
    try:
        with pymupdf.open(store.project_path(pid, "files", p["files"][int(s["id"].split("-")[0]) - 1]["stored"])) as doc:
            if not doc.is_pdf or not _scan(geometry.upright(doc[s["page"] - 1])):
                return False
    except (OSError, ValueError, IndexError, RuntimeError):
        return False
    walls_again(p, pid, s)
    return True

def walls_again(p, pid, s):
    """Measures the walls and rooms of one sheet again at the scale it has now."""
    f = p["files"][int(s["id"].split("-")[0]) - 1]
    with pymupdf.open(store.project_path(pid, "files", f["stored"])) as doc:
        page = geometry.upright(doc[s["page"] - 1])
        if _scan(page) or s.get("pasted"):
            words = docqa.saved_words(pid, s["id"]) or page.get_text("words")
            read_scan(s, page, words, " ".join(w[4] for w in words), keep_scale=True)
        else:
            drawings, (words, text) = page.get_drawings(), lettering(pid, s, page)
            read_walls(s, drawings, page.rect, words, keep_scale=True, page=page)
            read_spaces(s, drawings, page.rect, words, text)
    s["notes"] = [n for n in s["notes"] if not n.startswith("No scale note")]

def read_elevations(s, drawings, rect, words):
    """The windows, doors and gables on the sheet's outside elevations."""
    s["notes"] = [n for n in s["notes"] if not n.startswith(elevations.NOTE)]
    try:
        s["elevations"] = elevations.read(drawings, rect, words, s["ppf"], s.get("title") or "")
    except Exception as e:   # noqa: BLE001 - the rest of the read goes on
        s["elevations"] = []
        s["notes"].append(f"The elevations on this sheet could not be measured: {e}")
    said = elevations.note(s["elevations"])
    if said:
        s["notes"].append(said)

def read_spaces(s, drawings, rect, words, text):
    """Rooms enclosed by the sheet's walls, with a note when the scale does not fit them."""
    s["notes"] = [n for n in s["notes"] if not n.startswith("Check the scale:")]
    title = s.get("title") or ""
    if wallsense.NOT_PLAN.search(title) and not wallsense.FLOOR.search(title):       # boxes on an elevation are not rooms
        s["spaces"], s["recognized"] = {"rooms": [], "openings": []}, []
        return
    try:
        got = roomsense.read_sheet(drawings, rect, s["ppf"], [x["bbox"] for x in s["schedules"]], words, text, s["walls"])
    except Exception as e:   # noqa: BLE001 - the rest of the read goes on
        s["spaces"] = {"rooms": [], "openings": []}
        s["notes"].append(f"Rooms could not be measured on this sheet: {e}")
        return
    note = got.pop("note")
    if note:
        s["notes"].append(note)
    s["spaces"] = got
    woodwalls.mark_outside(s["walls"], got["rooms"], s["ppf"])
    openair.read(s, words)
    try:
        found = symbolsense.read(roomsense.without_letters(drawings, words), s["ppf"], [x["bbox"] for x in s["schedules"]])
    except Exception as e:   # noqa: BLE001
        found = []
        s["notes"].append(f"Symbols could not be recognized on this sheet: {e}")
    # a crossed box in a bathroom is a shower
    baths = [r["ring"] for r in got["rooms"] if re.search(r"BATH|SHOWER|TOILET|RESTROOM", r.get("name") or "", re.I)]
    found = [f for f in found if f["kind"] != "elevator" or not any(roomsense._inside(q, (f["bbox"][0] + f["bbox"][2]) / 2, (f["bbox"][1] + f["bbox"][3]) / 2) for q in baths)]
    again = [r["bbox"] for r in got["rooms"] if r.get("repeat_of")]
    if again:       # the plan drawn a second time: its doors are the same doors
        x0, y0, x1, y1 = min(b[0] for b in again), min(b[1] for b in again), max(b[2] for b in again), max(b[3] for b in again)
        e = 2 * s["ppf"]
        found = [f for f in found if not (x0 - e <= (f["bbox"][0] + f["bbox"][2]) / 2 <= x1 + e and y0 - e <= (f["bbox"][1] + f["bbox"][3]) / 2 <= y1 + e)]
    s["recognized"] = found

def measured_summary(s, h):
    lines = []
    by = defaultdict(float)
    for w in s["walls"]:
        by[w["code"]] += w["len_ft"]
    for code, lf in by.items():
        lines.append(f"{code}: {lf:,.0f} LF of wall" + (f" ({lf * h:,.0f} SF at {h} ft high)" if code != "EXISTING" else " (existing/exterior, not priced)"))
    if s["rooms"]:
        lines.append("Room area tags: " + "; ".join(f"{r['name']} {r['sf']:,.0f} SF" for r in s["rooms"][:25]))
    sp = [r for r in (s.get("spaces") or {}).get("rooms", []) if not r.get("repeat_of")]
    if sp:
        lines.append("Rooms measured wall to wall: " + "; ".join(f"{r['name'] or r['id']} {r['sf']:,.0f} SF" for r in sorted(sp, key=lambda r: -r["sf"])[:25]))
    if s["gross_sf"]:
        lines.append(f"Gross area noted: {s['gross_sf']:,.0f} SF")
    for sch in s["schedules"]:
        lines.append(f"{sch['kind']} schedule: " + "; ".join(f"{e['mark']} ({e['desc'][:50]})" for e in sch["entries"][:20]))
    return "\n".join(lines)

def _jpeg(img, maxpx=1600):
    img = img.convert("RGB")
    img.thumbnail((maxpx, maxpx))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=88)
    return b.getvalue()

def run_vision(p, pid, sheets, scans_only=False):
    st = store.get_settings()
    if not st["use_vision"]:
        _log(pid, "Vision model turned off in Settings; using measured geometry and schedules only.")
        return
    if scans_only and not any(s["kind"] == "drawing" and s.get("text_len", 0) < 200 for s in sheets):
        return
    stat = vision.status(st["ollama_url"])
    if not stat["ok"]:
        _log(pid, "The optional local AI (Ollama) is off: the sheets were measured, but not read by the vision model. To add that, start Ollama and read the drawings again.")
        return
    if not any(m.split(":")[0] == st["vision_model"].split(":")[0] for m in stat["models"]):
        _log(pid, f"Vision model {st['vision_model']} is not installed. Run: ollama pull {st['vision_model']}")
        return
    A = [a for a in assemblies().values() if not a.get("starter")]
    walls_mode = store.is_geo(p["info"].get("kind"))
    dwgs = [s for s in sheets if s["kind"] == "drawing"]
    if walls_mode:
        dwgs = [s for s in dwgs if s.get("rw") or not s.get("vector")]     # wall sheets and scans
    if scans_only:                  # the PDF text already gave every wall: only pages without a text layer need the model
        dwgs = [s for s in dwgs if s.get("text_len", 0) < 200]
    for i, s in enumerate(dwgs):
        _log(pid, f"Vision model reading sheet {s['sheet_no'] or s['id']} ({i + 1} of {len(dwgs)})", 30 + int(50 * i / max(1, len(dwgs))))
        _live(pid, "The local AI model is reading this sheet", {"id": s["id"], "file": s["file"], "page": s["page"], "w": s["w"], "h": s["h"], "name": s["sheet_no"], "title": s["title"]}, _marks(s))
        try:
            img = Image.open(store.project_path(pid, "sheets", f"{s['id']}.png"))
            images = [_jpeg(img)]
            n_tiles = 0
            if st["detail_tiles"]:
                Wp, Hp = img.size
                for (x0, y0) in ((0, 0), (0.5, 0), (0, 0.5), (0.5, 0.5)):
                    images.append(_jpeg(img.crop((int(x0 * Wp), int(y0 * Hp), int((x0 + 0.5) * Wp), int((y0 + 0.5) * Hp)))))
                n_tiles = 4
            if walls_mode or (s.get("rw") or {}).get("hits", 0) >= 3:
                lab = f"{s['file']} page {s['page']} {s['sheet_no']}"
                r = vision.chat_json(st["ollama_url"], st["vision_model"], walls.vision_prompt(lab, walls.summarize_found(s.get("rw"))), images, timeout=st["vision_timeout_s"])
                if not s.get("rw"):
                    s["rw"] = {"hits": 0, "label": s["sheet_no"] or s["id"], "table": [], "callouts": [], "elevations": [], "geometry": [], "notes": []}
                s["rw"]["vision"] = r
                s["sheet_no"] = s["sheet_no"] or str(r.get("sheet") or "")
                s["title"] = s.get("title") or str(r.get("title") or "")
                s["discipline"] = s.get("discipline") or "Civil"
                continue
            todo = [c for c in s["clusters"] if not c.get("code")][:8]
            for c in todo:
                x0, y0, x1, y1 = c["boxes"][0]
                pad = max(x1 - x0, y1 - y0) * 1.5
                z = s["zoom"]
                images.append(_jpeg(img.crop((int((x0 - pad) * z), int((y0 - pad) * z), int((x1 + pad) * z), int((y1 + pad) * z))), 400))
            prompt = vision.takeoff_prompt(A, f"{s['file']} page {s['page']} {s['sheet_no']}", measured_summary(s, p["info"]["wall_height"]), todo, n_tiles)
            r = vision.chat_json(st["ollama_url"], st["vision_model"], prompt, images, timeout=st["vision_timeout_s"])
            s["vision"] = r
            s["sheet_no"] = s["sheet_no"] or str(r.get("sheet") or "")
            s["title"] = s.get("title") or str(r.get("title") or "")
            s["discipline"] = s.get("discipline") or str(r.get("discipline") or "")
            codes = assemblies()
            for lab in r.get("symbols") or []:
                c = next((c for c in s["clusters"] if c["id"] == lab.get("id")), None)
                if c and not c.get("code") and lab.get("code") in codes:
                    c["code"], c["source"] = lab["code"], "vision"
            s["notes"] += [str(n) for n in (r.get("notes") or [])][:12]
        except Exception as e:
            s["notes"].append(f"Vision model failed on this sheet: {e}")
            _log(pid, f"Vision failed on {s['id']}: {e}")

# ---------------------------------------------------------------- takeoff
def build_takeoff(p):
    import finish, openings
    A = assemblies()
    h = float(p["info"].get("wall_height") or 12)
    woodwalls.apply(p)
    wood = woodwalls.framing(p) == "wood"
    once = set(woodwalls.counted(p)) if planfix.picked(p) or wood and store.get_settings()["combine_sheets"] != "sum" else None    # one sheet for each floor
    if once is None and not wood and store.get_settings()["combine_sheets"] != "sum":
        once = woodwalls.floor_plans(p) or None      # an office: its ceiling, life safety and enlarged plans show the same walls again
    extra = woodwalls.from_elevations(p, h) if once is not None and wood else {}
    house = wood and finish.kind_of(p) == "house"
    less = openings.from_board(p, h) if once is not None and house else None
    p.pop("board_out", None)
    if less:
        p["board_out"] = less[1]                    # the paint is worked out from the whole wall (finish.py)
        extra.setdefault(less[0], []).append(("DRY-WOOD", -less[1], less[2]))
    mt = AsmMatcher()
    per_sheet = []        # (sheet_id, code, method, qty, desc, basis, confidence)
    for s in p["sheets"]:
        if s["kind"] != "drawing" or s.get("superseded_by"):
            continue
        lab = s["sheet_no"] or s["id"]
        by = defaultdict(float)
        for w in s["walls"]:
            if w.get("code") and w["code"] != "EXISTING" and (once is None or s["id"] in once):       # lines on an elevation carry no item
                by[w["code"]] += w["len_ft"]
        for code, lf in by.items():
            per_sheet.append((s["id"], code, "geometry", lf * h, A[code]["desc"], f"{lf:,.0f} LF measured on {lab} x {h:g} ft", "high"))
        for code, sf, how in woodwalls.lines(s, h) if once is None or s["id"] in once else []:
            per_sheet.append((s["id"], code, "geometry", sf, A[code]["desc"], f"{how} on {lab}", "medium"))
        for code, sf, how in extra.get(s["id"], []):
            per_sheet.append((s["id"], code, "geometry", sf, A[code]["desc"], how, "medium"))
        for c in s["clusters"]:
            if c.get("code") in A:
                per_sheet.append((s["id"], c["code"], "symbol", c["count"], A[c["code"]]["desc"],
                                  f"{c['count']} symbols {c['id']} on {lab} ({c['source']})", "high" if c["source"] == "library" else "medium"))
        for it in ((s.get("vision") or {}).get("items") or []):
            try:
                q = float(str(it.get("qty")).replace(",", ""))
            except (TypeError, ValueError):
                continue
            code = it.get("code") if it.get("code") in A else "OTHER"
            per_sheet.append((s["id"], code, "vision", q, str(it.get("desc") or code)[:100], f"vision, {lab}: {it.get('basis', '')}"[:160],
                              it.get("confidence") if it.get("confidence") in ("high", "medium", "low") else "low"))
    for sid, code, q, desc, basis, conf in schedules.takeoff(p, A, wood, mt.match, house):
        per_sheet.append((sid, code, "schedule", q, desc, basis, conf))
    # sum within a sheet, then combine sheets
    combine = store.get_settings()["combine_sheets"]
    sheet_sum = defaultdict(lambda: [0.0, [], None, None, set()])
    for sid, code, method, q, desc, basis, conf in per_sheet:
        k = (sid, code, method, desc if code == "OTHER" else "")
        e = sheet_sum[k]
        e[0] += q; e[1].append(basis); e[2] = e[2] or desc; e[3] = conf if e[3] is None else min(e[3], conf, key=["low", "medium", "high"].index)
    by_cm = {}
    for (sid, code, method, okey), (q, bases, desc, conf, _) in sheet_sum.items():
        k = (code, method, okey)
        if k not in by_cm:
            by_cm[k] = [q, bases, desc, conf, [sid]]
        elif combine == "sum" or method == "schedule" or (once and method == "geometry"):     # a schedule printed twice is counted once already
            by_cm[k][0] += q; by_cm[k][1] += bases; by_cm[k][4].append(sid)
        elif q > by_cm[k][0]:
            by_cm[k] = [q, bases, desc, conf, [sid]]
    factors = ml.correction_factors()
    items = []
    by_code = defaultdict(list)
    for (code, method, okey), v in by_cm.items():
        by_code[(code, okey)].append((method, v))
    for (code, okey), lst in by_code.items():
        lst.sort(key=lambda mv: METHOD_RANK[mv[0]])
        method, (q, bases, desc, conf, sids) = lst[0]
        f, n = factors.get((code, method), (1.0, 0))
        a = A.get(code)
        items.append({"id": f"{code}-{method}-{len(items)}", "code": code, "desc": desc if code == "OTHER" else a["desc"],
                      "unit": a["unit"] if a else "EA", "qty": round(q * f, 2), "raw_qty": round(q, 2), "method": method,
                      "basis": "; ".join(dict.fromkeys(bases))[:240], "confidence": conf, "corr_factor": f, "corr_n": n,
                      "alt": [{"method": m, "qty": round(v[0], 2)} for m, v in lst[1:]],
                      "trace": [_trace(p, sid) for sid in dict.fromkeys(sids)]})
    items += visual_lines(p, A)
    # lines you added by hand stay through a re-read (so do lines an earlier version of Bidline marked "model")
    items += [t for t in (p.get("takeoff") or []) if t.get("method") in ("manual", "model")]
    items.sort(key=lambda x: (A[x["code"]]["csi"] if x["code"] in A else "99", x["code"]))
    return items

def _trace(p, sid, mid=None):
    s = next((x for x in p["sheets"] if x["id"] == sid), None) or {}
    t = {"sid": sid, "sheet_no": s.get("sheet_no") or sid, "file": s.get("file", ""), "page": s.get("page"), "set": s.get("set", "Bid set")}
    if mid:
        t["mid"] = mid
    return t

def visual_line_id(code, label):
    return f"V-{code}-{zlib.crc32((label or '').encode()) % 9999}"

def visual_lines(p, A=None):
    """One takeoff line per assembly (and label) from the measurements drawn on the sheets, with every measurement traced."""
    import measure
    A = A or assemblies()
    sheets = {s["id"]: s for s in p.get("sheets", [])}
    groups = defaultdict(list)
    for m in p.get("measures") or []:
        s = sheets.get(m["sid"])
        measure.evaluate(m, s, A.get(m["code"]))
        if m["code"] in A or m["code"] == "OTHER":
            groups[(m["code"], m.get("label") or "")].append(m)
    out = []
    for (code, label), ms in groups.items():
        a = A.get(code, {})
        q = sum(m["qty"] for m in ms)
        stale = [m for m in ms if (sheets.get(m["sid"]) or {}).get("superseded_by")]
        per = defaultdict(float)
        for m in ms:
            per[(sheets.get(m["sid"]) or {}).get("sheet_no") or m["sid"]] += m["qty"]
        basis = "; ".join(f"{k}: {v:,.2f} {a.get('unit') or ms[0].get('unit') or 'EA'}" for k, v in per.items())
        probs = [m["problem"] for m in ms if m.get("problem")]
        unit = a.get("unit") or ms[0].get("unit") or "EA"       # a line with no assembly is in the unit it was measured in
        line = {"id": visual_line_id(code, label), "code": code, "desc": (a.get("desc") or "Measured item") + (f" - {label}" if label else ""),
                "unit": unit, "qty": round(q, 2), "raw_qty": round(q, 2), "method": "visual",
                "basis": f"{len(ms)} measurement{'s' if len(ms) != 1 else ''} drawn on the sheets ({basis})"[:240],
                "confidence": "low" if (probs or stale) else "high", "corr_factor": 1.0, "corr_n": 0, "alt": [],
                "problem": (probs[0] if probs else (f"{len(stale)} measurement(s) are on a sheet replaced by a newer version: check them on the current sheet." if stale else "")),
                "trace": [_trace(p, m["sid"], m["id"]) for m in ms]}
        # what an item of the Takeoff Workbench carried with its measurements: a quantity to buy and, if asked, its own rates
        carried = []
        if any(m.get("order_qty") is not None for m in ms):
            line["mat_qty"] = round(sum(m["order_qty"] if m.get("order_qty") is not None else m["qty"] for m in ms), 2)
            why = next((str((m.get("adj") or {}).get("why") or "") for m in ms if m.get("order_qty") is not None), "")
            carried.append(f"materials for {line['mat_qty']:,.2f} {line['unit']}" + (f" ({why})" if why else ""))
        if ms and all(m.get("rate") for m in ms) and q:
            line["wb_rates"] = [round(sum(m["qty"] * m["rate"][i] for m in ms) / q, 4) for i in (0, 1)]
            carried.append("priced at the item's own rates")
        ex = sum(float((m.get("adj") or {}).get("extra") or 0) for m in ms)
        tm = {float((m.get("adj") or {}).get("times") or 1) for m in ms} - {1.0}
        if ex:
            carried.append(f"{ex:,.1f} {ms[0]['base_unit']} of rise and drop")
        if tm:
            carried.append("multiplier x " + ", ".join(f"{t:g}" for t in sorted(tm)))
        if carried:
            line["carried"] = "From the Takeoff Workbench: " + "; ".join(carried)
            line["basis"] = (line["carried"] + ". " + line["basis"])[:240]
        out.append(line)
    return out

def refresh_docs(p, pid, reanalyze=False):
    """Scope sheets, gaps and the forecast (and, if asked, the document analysis) without reading the drawings again."""
    import forecast, scope
    if reanalyze:
        docintel.analyze(p, pid)
        if p.get("walls") is not None or store.is_geo(p["info"].get("kind")):
            p["walls"] = combine_walls(p)
        p["takeoff"] = build_takeoff(p)
        compute(p)
    scope.build(p, pid)
    forecast.build(p)
    return p

def combine_walls(p, sheets=None):
    """Retaining-wall reading from the current version of each sheet (superseded sheets are left out)."""
    use = sheets if sheets is not None else [s for s in p.get("sheets", []) if not s.get("superseded_by")]
    return walls.combine(dict(p, sheets=use))

# ---------------------------------------------------------------- pricing, BOM, VE
def _factor(f, h):
    return float(eval(f, {"__builtins__": {}}, {"h": h})) if isinstance(f, str) else float(f)

def start_guessed(p):
    """True while the construction start is the date a new project got by itself, today or six weeks on. Order-by dates counted
    back from it say how long things take, not that anything is late."""
    i = p.get("info") or {}
    try:
        made, start = dt.date.fromisoformat(str(p.get("created") or "")[:10]), dt.date.fromisoformat(str(i.get("start_date") or "")[:10])
    except ValueError:
        return not i.get("start_date")
    return not i.get("start_set") and (start - made).days in (0, 41, 42, 43)


def compute(p):
    A = assemblies()
    cat = ml.catalog()
    info = p["info"]
    h = float(info.get("wall_height") or 12)
    state = (info.get("state") or "US").upper()[:2]
    reg = ml.regions()
    mat_f, lab_f = reg["states"].get(state, [1.0, 1.0])
    union = reg["union_labor_multiplier"] if "union" in str(info.get("labor", "")).lower() else 1.0
    LB = labor.Pricer(info, lab_f, reg["union_labor_multiplier"])   # hours per unit x crew wage rates (labor.py)
    start = info.get("start_date") or dt.date.today().isoformat()
    dur = float(info.get("duration_weeks") or 12)
    # explode assemblies into materials
    need = defaultdict(lambda: {"qty": 0.0, "phase": 1.0, "used_by": set()})
    for it in p["takeoff"]:
        a = A.get(it["code"])
        if not a:
            continue
        for m in a["materials"]:
            # a line that came with its own quantity to buy uses it; otherwise the assembly's waste allowance applies
            q = (float(it["mat_qty"]) * _factor(m["f"], h)) if it.get("mat_qty") is not None else float(it["qty"]) * _factor(m["f"], h) * (1 + m["waste"])
            n = need[m["m"]]
            n["qty"] += q; n["phase"] = min(n["phase"], a["phase"]); n["used_by"].add(it["code"])
    reqs = [(k, need[k]["qty"] if k in need else 100.0) for k in cat]
    pred = ml.predict_materials(reqs, state, start, old=pricefix.uses_old(info))
    def asm_unit(code):
        a = A[code]
        mat = sum(_factor(m["f"], h) * (1 + m["waste"]) * pred[m["m"]][0] for m in a["materials"])
        return mat, LB.unit(code, a["labor"]), max([pred[m["m"]][2] for m in a["materials"]] or [0])
    mat_t = lab_t = 0.0
    moved = hourfix.Watch(p, LB)     # lines whose labor hours BidLine changed since this estimate was last priced
    repriced = pricefix.Watch(p)     # and lines whose starter price it changed
    import trades as trade_est
    of, sub_pct, sub_base = trade_est.csi_index(), submarkup.percent(info), 0.0
    tax_rate = float(info.get("markup_tax") or 0) / 100
    for it in p["takeoff"]:
        moved.before(it)
        if it["code"] in A:
            mu, lu, _ = asm_unit(it["code"])
            if it.get("mat_qty") is not None and float(it["qty"]):
                # materials on the quantity to buy, with no second waste allowance; labor stays on the installed quantity
                bare = sum(_factor(m["f"], h) * pred[m["m"]][0] for m in A[it["code"]]["materials"])
                mu = bare * float(it["mat_qty"]) / float(it["qty"])
        else:
            mu, lu = float(it.get("mat_unit") or 0), float(it.get("lab_unit") or 0)
        if it.get("wb_rates"):
            mu, lu = float(it["wb_rates"][0]), float(it["wb_rates"][1])
        if it.get("price_override"):
            mu, lu = float(it.get("mat_unit") or 0), float(it.get("lab_unit") or 0)
        # your own $ per unit for the material or the labor side of an assembly line (a trade form's price fields);
        # the side left blank keeps the catalog price and the crew hours
        own_m, own_l = it.get("mat_own"), it.get("lab_own")
        if it["code"] in A and not it.get("wb_rates") and not it.get("price_override"):
            if own_m is not None:
                mu = float(own_m)
            if own_l is not None:
                lu = float(own_l)
        if it["code"] in A and not it.get("wb_rates") and not it.get("price_override") and own_l is None:
            LB.add(it["code"], it["qty"], A[it["code"]]["labor"])
            it["lab_hours"] = round(LB.line_hours(it["code"]), 5)
            it["equip_unit"] = round(LB.equipment(it["code"]), 2)      # the part of lab_unit that is equipment
        else:
            LB.add_manual(it["qty"], lu)
            it.pop("lab_hours", None)
            it.pop("equip_unit", None)
        it["mat_unit"], it["lab_unit"] = round(mu, 2), round(lu, 2)
        it["mat_exact"], it["lab_exact"] = round(mu, 6), round(lu, 6)      # what the totals are made of; the client files use them so both agree
        it["total"] = round(float(it["qty"]) * (mu + lu), 2)
        moved.after(it)
        it["subbed"] = submarkup.sides(it, it["code"] in A) if sub_pct and submarkup.subbed(info, trade_est.trade_of_line(it, A, of)) else [0, 0]
        repriced.after(it)
        sub_base += float(it["qty"]) * (it["subbed"][0] * mu * (1 + tax_rate) + it["subbed"][1] * lu)
        mat_t += float(it["qty"]) * mu; lab_t += float(it["qty"]) * lu
    t0 = dt.date.fromisoformat(start[:10])
    today = dt.date.today()
    guessed = p["start_guess"] = start_guessed(p)
    bom = []
    for k, n in sorted(need.items(), key=lambda kv: cat[kv[0]]["csi"]):
        m = cat[k]
        price, l50, l90 = pred[k]
        packs = math.ceil(round(n["qty"], 6) / m["pack_size"]) if n["qty"] > 0 else 0
        needed = t0 + dt.timedelta(weeks=n["phase"] * dur)
        order_by = needed - dt.timedelta(weeks=l90 + 1)
        status = "ok" if guessed else "late" if order_by < today else ("tight" if order_by < today + dt.timedelta(weeks=2) else "ok")
        bom.append({"key": k, "desc": m["desc"], "csi": m["csi"], "unit": m["unit"], "qty": round(n["qty"], 2),
                    "pack_size": m["pack_size"], "pack_name": m["pack_name"], "packs": packs, "buy_qty": round(packs * m["pack_size"], 2),
                    "unit_price": round(price, 4), "ext": round(packs * m["pack_size"] * price, 2), "lead_p50": l50, "lead_p90": l90,
                    "needed_by": needed.isoformat(), "order_by": order_by.isoformat(), "status": status, "used_by": sorted(n["used_by"])})
    p["bom"] = bom
    # value engineering
    accepted = p.get("ve_accept", {})
    ve = []
    for r in store.load_data("ve_rules.json"):
        lines = [it for it in p["takeoff"] if it["code"] in r["match"] and float(it["qty"]) > 0]
        for it in lines:
            mu, lu, lead_cur = asm_unit(it["code"])
            if r["kind"] == "swap":
                q = float(it["qty"]) * r["share"]
                amu, alu, lead_alt = asm_unit(r["alt"])
                cur, alt = q * (mu + lu), q * (amu + alu)
                lead_d = round(lead_alt - lead_cur, 1)
                scope = f"{r['share'] * 100:.0f}% of {q / r['share']:,.0f} {it['unit']} -> {A[r['alt']]['desc']}"
            else:
                q = float(it["qty"])
                cur = q * (mu + lu)
                alt = cur - q * (mu * r["mat_pct"] + lu * r["lab_pct"])
                lead_d = r["lead_delta"]
                scope = f"{q:,.0f} {it['unit']} {it['code']}"
            sav = round(cur - alt, 2)
            if sav <= 1 and lead_d >= 0:
                continue
            vid = f"{r['id']}:{it['code']}"
            ve.append({"id": vid, "rule": r["id"], "title": r["title"], "code": it["code"], "scope": scope,
                       "current": round(cur, 2), "alternate": round(alt, 2), "savings": sav, "lead_delta": lead_d,
                       "tradeoff": r["tradeoff"], "approval": r["approval"], "accepted": bool(accepted.get(vid))})
    for b in bom:
        if b["status"] in ("late", "tight") and b["lead_p90"] >= 3:
            vid = f"SCH:{b['key']}"
            ve.append({"id": vid, "rule": "SCHED", "title": f"Release {b['desc']} now (order by {b['order_by']})", "code": ", ".join(b["used_by"]),
                       "scope": f"p90 lead {b['lead_p90']:g} wk; needed on site {b['needed_by']}", "current": 0, "alternate": 0, "savings": 0,
                       "lead_delta": 0, "tradeoff": "Pre-purchase or approve an in-stock equal; otherwise the schedule slips.",
                       "approval": "Owner / GC", "accepted": bool(accepted.get(vid)), "late": b["status"]})
    ve.sort(key=lambda v: (-(v["savings"]), v["lead_delta"]))
    p["ve"] = ve
    p["unit_costs"] = {c: [round(x, 4) for x in asm_unit(c)] for c in A}
    p["labor"] = LB.summary()
    p["mat_pred"] = {k: list(v) for k, v in pred.items()}
    k = info
    direct = mat_t + lab_t
    tax = mat_t * float(k.get("markup_tax") or 0) / 100
    subs = sub_base * sub_pct / 100       # the subcontractors' own overhead and profit (submarkup.py)
    cont = (direct + tax + subs) * float(k.get("markup_cont") or 0) / 100
    ohp = (direct + tax + subs + cont) * float(k.get("markup_ohp") or 0) / 100
    total = direct + tax + subs + cont + ohp
    ve_acc = sum(v["savings"] for v in ve if v["accepted"])
    gsf = float(info.get("gsf") or 0)
    p["totals"] = {"material": round(mat_t, 2), "labor": round(lab_t, 2), "direct": round(direct, 2), "tax": round(tax, 2),
                   "sub": round(subs, 2), "sub_pct": sub_pct,
                   "cont": round(cont, 2), "ohp": round(ohp, 2), "total": round(total, 2), "per_sf": round(total / gsf, 2) if gsf else 0,
                   "bom_purchase": round(sum(b["ext"] for b in bom), 2), "ve_potential": round(sum(v["savings"] for v in ve), 2),
                   "ve_accepted": round(ve_acc, 2), "late_items": sum(1 for b in bom if b["status"] == "late"),
                   "tight_items": sum(1 for b in bom if b["status"] == "tight"), "region": [mat_f, lab_f, union]}
    moved.done(p["totals"]["total"], (1 + float(k.get("markup_cont") or 0) / 100) * (1 + float(k.get("markup_ohp") or 0) / 100), subs, sub_pct)
    repriced.done(p["totals"]["total"], (1 + float(k.get("markup_cont") or 0) / 100) * (1 + float(k.get("markup_ohp") or 0) / 100), tax_rate, sub_pct)
    p["trade_totals"] = trade_est.summary(p)
    import gc_tools
    gc_tools.refresh(p)
    return p

def ai_ve(p):
    st = store.get_settings()
    lines = "\n".join(f"{t['code']} {t['desc']}: {t['qty']:,.0f} {t['unit']}, ${t.get('total', 0):,.0f}" for t in p["takeoff"])
    longest = sorted(p["bom"], key=lambda b: -b["lead_p90"])[:12]
    bl = "\n".join(f"{b['desc']}: {b['lead_p90']:g} wk, {b['status']}" for b in longest)
    rules = "\n".join(v["title"] for v in p["ve"])
    r = vision.chat_json(st["ollama_url"], st["vision_model"], vision.ve_prompt(p["info"], lines, bl, rules), timeout=st["vision_timeout_s"])
    return [i for i in (r.get("ideas") or []) if isinstance(i, dict) and i.get("title")][:8]

# ---------------------------------------------------------------- job
def process(pid):
    JOBS[pid] = {"status": "running", "log": [], "progress": 0, "started": time.time()}
    try:
        p = store.load_project(pid)
        _log(pid, "Rendering and measuring sheets", 2)
        kept = planfix.keep(p)              # what you corrected on the plans stays through a new read
        p["sheets"] = read_files(p, pid)
        if not p["sheets"]:
            raise RuntimeError("none of the files could be read. Remove them and add the PDFs again (extract any .zip first).")
        n = schedfix.restore(p, pid)
        if n:
            _log(pid, f"Your corrections to {n} schedule{'s' if n != 1 else ''} were kept")
        _log(pid, "Indexing the documents: register, sheet references, specifications, revisions and conflicts", 26)
        try:
            d = docintel.analyze(p, pid)
            c = d["counts"]
            _log(pid, f"Register: {c['drawings']} drawing sheets, {c['spec_sections']} specification sections, {c['reports']} report pages"
                      + (f", {c['ocr_pages']} pages read by OCR" if c["ocr_pages"] else "")
                      + f"; {c['refs']} sheet references ({c['refs_broken']} to check); {c['conflicts']} possible conflicts"
                      + (f"; {c['changed_sheets']} sheets changed by addenda" if c["changed_sheets"] else ""))
        except Exception as e:
            _log(pid, f"Document indexing failed: {e}")
        store.save_project(p)
        _log(pid, f"{len(p['sheets'])} pages read; {sum(1 for s in p['sheets'] if s['kind'] == 'drawing')} drawing sheets", 28)
        scans_only = False
        if store.is_geo(p["info"].get("kind")) and walls.reading_complete(combine_walls(p)):
            scans_only = True
            _log(pid, "The PDF text gave every wall's system, length, heights and cut or fill, so the vision model is not needed "
                      "for these sheets" + (" (it still reads the scanned pages)." if any(s["kind"] == "drawing" and s.get("text_len", 0) < 200 for s in p["sheets"]) else "."), 30)
        run_vision(p, pid, p["sheets"], scans_only=scans_only)
        if not float(p["info"].get("gsf") or 0):
            g = max([s["gross_sf"] or 0 for s in p["sheets"]] + [0])
            if g:
                p["info"]["gsf"] = g
        if store.is_geo(p["info"].get("kind")) or any(s.get("rw") or s.get("geo") for s in p["sheets"]):
            _log(pid, "Combining the retaining-wall readings", 80)
            p["walls"] = combine_walls(p)
            _log(pid, f"Retaining walls: {len(p['walls']['walls'])} walls, {len(p['walls']['scope'])} scope items flagged, {len(p['walls']['geotech'])} soil-report findings, {len(p['walls']['questions'])} open questions")
        else:
            p["walls"] = None
        tall, how = None, ""
        if woodwalls.framing(p) == "wood" and not p["info"].get("height_set"):
            tall, how = woodwalls.ceiling(p), "the ceiling height printed in the rooms"
            if tall is None:
                tall, how = woodwalls.storey(p), "by the floor levels on the elevations, less a foot for the floor between"
            if tall is None:        # no height is printed: 9 ft suits a house better than the 12 ft of a commercial space
                tall, how = 9, "as usual for a house, because no ceiling height is printed"
        if tall and tall != 12 and float(p["info"].get("wall_height") or 12) == 12:      # 12 ft is what a new project starts with
            p["info"]["wall_height"] = round(tall, 3)
            _log(pid, f"Wall height set to {round(tall, 2):g} ft, {how}. Change it on the Overview page.", 81)
        _log(pid, "Building takeoff", 82)
        p["takeoff"] = build_takeoff(p)
        if kept:
            planfix.restore(p, kept, lambda s: walls_again(p, pid, s))
            p["takeoff"] = build_takeoff(p)
            _log(pid, "Your corrections on the plans were kept", 85)
        _log(pid, "Pricing materials and lead times with the ML models", 88)
        compute(p)
        _log(pid, "Trade scope sheets, scope gaps and the forecast", 91)
        try:
            refresh_docs(p, pid)
        except Exception as e:
            _log(pid, f"Scope sheets or forecast failed: {e}")
        st = store.get_settings()
        if st["use_vision"] and vision.status(st["ollama_url"])["ok"] and p["takeoff"]:
            _log(pid, "Asking the local model for project-specific value engineering ideas", 93)
            try:
                p["ve_ai"] = ai_ve(p)
            except Exception as e:
                _log(pid, f"AI value engineering skipped: {e}")
        p["log"] = JOBS[pid]["log"][-200:]
        p.pop("last_error", None)
        store.save_project(p)
        if store.is_geo(p["info"].get("kind")):
            _log(pid, f"Done: {len((p.get('walls') or {}).get('walls', []))} retaining walls read. Open the Retaining walls tab.", 100)
        else:
            _log(pid, f"Done: {len(p['takeoff'])} takeoff lines, {len(p['bom'])} materials, {len(p['ve'])} value engineering items", 100)
        JOBS[pid]["status"] = "done"
    except Exception as e:
        _log(pid, "Failed: " + str(e))
        JOBS[pid]["status"] = "error"
        JOBS[pid]["error"] = traceback.format_exc()
        try:                        # keep what went wrong with the project, so the page can show it after a restart
            q = store.load_project(pid)
            q["log"], q["last_error"] = JOBS[pid]["log"][-200:], str(e)[:600]
            store.save_project(q)
        except Exception:
            pass
    if JOBS[pid].pop("again", False):   # files were added while this read ran: read again with them
        threading.Thread(target=process, args=(pid,), daemon=True).start()

def start(pid):
    j = JOBS.get(pid, {})
    if j.get("status") == "running":
        j["again"] = True           # read again as soon as this read finishes
        return False
    threading.Thread(target=process, args=(pid,), daemon=True).start()
    return True
