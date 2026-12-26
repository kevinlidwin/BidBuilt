/* Takeoff Workbench: sheet graph.
 * One index of a plan set built from placed text alone: what each sheet is, the schedule tables on it, the room
 * tags on the plans, and the links room tag -> schedule row -> finish definition.
 * Two rules hold everywhere. Every link carries its evidence (sheet, text, box), so it can be shown on the
 * drawing. Nothing is dropped quietly: a room with no row, a number used twice and a code with no definition
 * each come back with the reason, and a number used twice is never settled by taking the first.
 * Pure functions with no DOM access. Text items are { str, x, y, w, h } with y down, in any one unit per sheet.
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.TKGraph = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var ROOM_RE = /^(?:[A-Z]{1,2}-?)?\d{3,4}[A-Z]?$/;                // 101, 101A, A-134, B2104
  var CODE_RE = /\b[A-Z]{1,5}-?\d{1,2}[A-Z]?\b/g;                    // CPT-1, LVT2, RB-1, ACT-1
  var TITLE_RE = /\b(SCHEDULE|LEGEND|KEY)\b/;
  function norm(s) { return String(s == null ? '' : s).replace(/[\u2010-\u2015\u2212]/g, '-').replace(/\s+/g, ' ').trim().toUpperCase(); }
  function key(s) { return norm(s).replace(/[\s.]/g, ''); }
  function box(items) {
    var b = [Infinity, Infinity, -Infinity, -Infinity];
    items.forEach(function (t) { b[0] = Math.min(b[0], t.x); b[1] = Math.min(b[1], t.y); b[2] = Math.max(b[2], t.x + (t.w || 0)); b[3] = Math.max(b[3], t.y + (t.h || 0)); });
    return b;
  }
  function inBox(t, b) { var cx = t.x + (t.w || 0) / 2, cy = t.y + (t.h || 0) / 2; return cx >= b[0] && cx <= b[2] && cy >= b[1] && cy <= b[3]; }

  /** Text items grouped into lines, each line's items joined into cells where the gap is a word space. */
  function toLines(spans) {
    // level text only: a line set on end (rot near 90 or 270 degrees) is not part of any row
    var items = spans.filter(function (t) { return norm(t.str) && t.h > 0 && (t.rot == null || Math.abs(((t.rot % 180) + 180) % 180 - 90) > 60); })
      .slice().sort(function (a, b) { return (a.y + a.h / 2) - (b.y + b.h / 2) || a.x - b.x; });
    var lines = [];
    items.forEach(function (t) {
      var yc = t.y + t.h / 2, hit = null;
      // lettering of one size at one height is a line; a title beside small notes at the same height is another
      for (var k = lines.length - 1; k >= 0 && k >= lines.length - 12; k--) {
        var l = lines[k], ratio = t.h > l.h ? t.h / l.h : l.h / t.h;
        if (ratio <= 1.6 && Math.abs(yc - l.yc) <= 0.5 * Math.min(t.h, l.h)) { hit = l; break; }
      }
      if (hit) { hit.items.push(t); hit.yc = (hit.yc * (hit.items.length - 1) + yc) / hit.items.length; }
      else lines.push({ yc: yc, h: t.h, items: [t] });
    });
    lines.sort(function (a, b) { return a.yc - b.yc; });
    lines.forEach(function (l) {
      l.items.sort(function (a, b) { return a.x - b.x; });
      l.cells = [];
      l.items.forEach(function (t) {
        var c = l.cells[l.cells.length - 1];
        if (c && t.x - c.x1 <= 0.9 * l.h) { c.text += ' ' + norm(t.str); c.x1 = t.x + t.w; c.items.push(t); }
        else l.cells.push({ text: norm(t.str), x0: t.x, x1: t.x + t.w, items: [t] });
      });
      l.text = l.cells.map(function (c) { return c.text; }).join(' ');
      l.x0 = l.cells[0].x0; l.x1 = l.cells[l.cells.length - 1].x1;
    });
    return lines;
  }

  /** What a sheet is, from its title first and its number as a weak second. Mixed signals lower the confidence. */
  function sheetRole(title, number) {
    var t = norm(title), n = norm(number), hits = [];
    [[/\bDEMO(LITION)?\b/, 'demolition'], [/REFLECTED|\bRCP\b|CEILING PLAN/, 'ceiling'], [/\bSCHEDULES?\b/, 'schedule'], [/\bLEGEND\b|\bABBREVIATIONS\b|GENERAL NOTES/, 'legend'],
      [/\bELEVATIONS?\b/, 'elevation'], [/\bSECTIONS?\b/, 'section'], [/\bDETAILS?\b|\bENLARGED\b/, 'detail'], [/\bROOF\b/, 'roof'], [/\bSITE\b/, 'site'],
      [/FLOOR PLAN|FINISH PLAN|\bPLAN\b/, 'plan']].forEach(function (r) { if (r[0].test(t)) hits.push(r[1]); });
    if (hits.length) return { role: hits[0], confidence: hits.length === 1 ? 0.9 : hits[0] === 'plan' ? 0.6 : 0.7, also: hits.slice(1) };
    var m = n.match(/^[A-Z]{1,2}-?(\d)/);
    if (m) return { role: { 1: 'plan', 2: 'plan', 3: 'elevation', 4: 'section', 5: 'detail', 6: 'schedule', 9: 'schedule' }[m[1]] || 'unknown', confidence: 0.35, also: [] };
    return { role: 'unknown', confidence: 0, also: [] };
  }

  var TITLE_FULL = /^(?!SEE\b|PER\b|REFER\b|AND\b|RE:)[A-Z][A-Z \/&.'\u2019-]*\b(SCHEDULE|LEGEND|KEY)\b(\s*[-\u2013:]\s*[A-Z0-9 .#-]+)?(\s*\(?CONT(INUED|INUATION|['\u2019]?D)?\.?\)?)?$/;
  function isTitle(c) { return c.text.length <= 60 && c.text.split(' ').length <= 8 && TITLE_FULL.test(c.text); }
  /** A column heading is a word or three, not a sentence. */
  function headerLike(c) { return c.text.length <= 24 && c.text.split(' ').length <= 3 && /[A-Z#]/.test(c.text) && !/[;:,]$/.test(c.text) && !/\.\s/.test(c.text); }

  /**
   * Schedule tables on one sheet. A table is a title that ends in SCHEDULE, LEGEND or KEY, a heading row of
   * three or more short cells below it, and rows down to where the spacing breaks or the next title starts.
   * Titles and headings are found as cells, not whole lines, because sheets set tables side by side and print
   * notes at the same height. A row with nothing in the key column continues the row above (wrapped text).
   * Returns [{ title, headers, rows: [{ key, label, cells, ev }], box, ev }].
   */
  function findTables(sheetId, spans) {
    var lines = toLines(spans), out = [], titles = [];
    lines.forEach(function (l, li) { l.cells.forEach(function (c) { if (isTitle(c)) titles.push({ li: li, c: c, h: l.h, yc: l.yc }); }); });
    var taken = {};
    titles.forEach(function (tt) {
      // a heading row can start left of a centred subtitle, so the search reaches back as well as forward
      var H = tt.h, wx0 = tt.c.x0 - 12 * H, wx1 = tt.c.x0 + 45 * H, head = null, hl = -1, base = baseTitle(tt.c.text);
      for (var j = tt.li + 1; j < lines.length && lines[j].yc - tt.yc <= 8 * H + 60 && !head; j++) {
        var cand = lines[j].cells.filter(function (c) { return c.x0 >= wx0 && c.x0 <= wx1; });
        // another title below ends the search, unless it only repeats this one with more words (a subtitle)
        if (cand.some(function (c) { return c !== tt.c && isTitle(c) && baseTitle(c.text).indexOf(base) !== 0; })) break;
        for (var a = 0; a < cand.length && !head; a++) {
          if (!headerLike(cand[a]) || cand[a].x0 > tt.c.x0 + 12 * H) continue;
          var run = [cand[a]], gaps = [];
          for (var b = a + 1; b < cand.length; b++) {
            var gap = cand[b].x0 - run[run.length - 1].x1;
            if (!headerLike(cand[b]) || gap > Math.max(25 * lines[j].h, gaps.length >= 3 ? 4 * median(gaps) : 0)) break;
            gaps.push(gap); run.push(cand[b]);
          }
          if (run.length >= 3 && run.filter(isTitle).length === 0) { head = run; hl = j; }
        }
      }
      if (!head || taken[hl + ':' + Math.round(head[0].x0)]) return;                  // a title and its subtitle name one table
      taken[hl + ':' + Math.round(head[0].x0)] = 1;
      var hh = lines[hl].h, cols = head.map(function (c, k) {
        return { name: c.text, left: k ? (head[k - 1].x1 + c.x0) / 2 : -Infinity, right: k < head.length - 1 ? (c.x1 + head[k + 1].x0) / 2 : Infinity };
      });
      var starts = head.map(function (c) { return c.x0; }), steps = starts.slice(1).map(function (x, k) { return x - starts[k]; });
      // the table ends one and a half columns past its last heading: a note printed beside a row is not a cell
      var tx0 = Math.min(tt.c.x0, head[0].x0) - 2 * hh, tx1 = Math.max(head[head.length - 1].x1 + 4 * hh, starts[starts.length - 1] + 1.5 * median(steps));
      var rows = [], prevY = lines[hl].yc, pitches = [], used = tt.c.items.slice();
      head.forEach(function (c) { used = used.concat(c.items); });
      for (var r = hl + 1; r < lines.length; r++) {
        var ln = lines[r], inside = ln.cells.filter(function (c) { return c.x0 >= tx0 && c.x0 <= tx1; });
        if (!inside.length) continue;
        var gapY = ln.yc - prevY;
        if (inside.some(isTitle) || ln.h > 1.6 * hh) break;
        if (pitches.length >= 2 ? gapY > 3 * median(pitches) : gapY > 6 * hh) break;
        var cells = {}, kcell = '', its = [];
        inside.forEach(function (c) {
          var mid = (c.x0 + c.x1) / 2, ci = 0;
          for (var k = 0; k < cols.length; k++) if (mid >= cols[k].left && mid < cols[k].right) { ci = k; break; }
          cells[cols[ci].name] = (cells[cols[ci].name] ? cells[cols[ci].name] + ' ' : '') + c.text;
          if (ci === 0) kcell = cells[cols[0].name];
          its = its.concat(c.items);
        });
        if (!kcell && rows.length) {                                                  // wrapped text: belongs to the row above
          var up = rows[rows.length - 1];
          Object.keys(cells).forEach(function (h) { up.cells[h] = (up.cells[h] ? up.cells[h] + ' ' : '') + cells[h]; });
          up.ev.bbox = box(up._items = up._items.concat(its));
        } else if (kcell) {
          rows.push({ key: key(kcell), label: kcell, cells: cells, ev: { sheet: sheetId, text: inside.map(function (c) { return c.text; }).join(' '), bbox: box(its) }, _items: its });
          pitches.push(gapY);
        } else continue;
        used = used.concat(its); prevY = ln.yc;
      }
      if (!rows.length) return;
      rows.forEach(function (rw) { delete rw._items; });
      out.push({ title: tt.c.text, headers: cols.map(function (c) { return c.name; }), rows: rows, box: box(used), sheet: sheetId, ev: { sheet: sheetId, text: tt.c.text, bbox: box(tt.c.items) } });
    });
    return out;
  }
  function median(a) { var b = a.slice().sort(function (x, y) { return x - y; }), m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; }

  /** What a table lists, from its row keys first: room numbers, finish codes, or door and window marks by title. */
  function tableKind(t) {
    var title = t.title, keys = t.rows.map(function (r) { return r.label; });
    var rooms = keys.filter(function (k) { return ROOM_RE.test(key(k)); }).length, codes = keys.filter(function (k) { return /^[A-Z]{1,5}-?\d{1,2}[A-Z]?$/.test(key(k)) && !/^\d/.test(key(k)); }).length;
    if (/\bDOOR\b/.test(title)) return 'door';
    if (/\bWINDOW\b|GLAZING|STOREFRONT/.test(title)) return 'window';
    if (/FINISH|MATERIAL/.test(title) || /LEGEND|KEY/.test(title)) {
      if (codes > rooms && codes >= keys.length / 2) return 'finish_legend';
      if (rooms >= keys.length / 2) return 'room_finish';
    }
    if (/\bROOM\b/.test(title) && rooms >= keys.length / 2) return 'room_finish';
    // a small job schedules finishes by room name, with no room numbers at all
    if (/FINISH SCHEDULE/.test(title) && t.headers.some(function (h) { return /FLOOR/.test(h); })) return 'room_finish';
    return 'other';
  }
  function baseTitle(title) { return norm(title).replace(/\(?\b(CONTINUED|CONTINUATION|CONT['\u2019]?D?)\.?\)?/g, '').replace(/[-\u2013:]\s*$/, '').replace(/\s+/g, ' ').trim(); }

  /** A number that could belong to the schedule's run of room numbers: as many digits, and within ten of one of them. */
  function likeKnown(k, known) {
    var d = (String(k).match(/\d+/) || [''])[0], n = Number(d);
    if (!d) return false;
    return Object.keys(known).some(function (q) { var e = (q.match(/\d+/) || [''])[0]; return e && e.length === d.length && Math.abs(Number(e) - n) <= 10; });
  }
  /**
   * Room tags on a sheet, outside every table: a room number with its name printed just above it, or a number
   * or name that a room finish schedule lists. A bare number with neither is left out: it is as often a
   * keynote or a dimension. known: { key: 1 } of the set's room finish schedule rows.
   */
  function roomTags(sheetId, spans, tables, skip, known, onlyKnown, bare) {
    var lines = toLines(spans), tags = [], sizes = [];
    known = known || {};
    lines.forEach(function (ln) { ln.cells.forEach(function (c) { if (ROOM_RE.test(key(c.text)) && c.items.length === 1) sizes.push(c.items[0].h); }); });
    var usual = sizes.length ? median(sizes) : 0;                    // a sheet number or a detail mark is lettered larger
    lines.forEach(function (ln, li) {
      ln.cells.forEach(function (c) {
        var k = key(c.text), numbered = ROOM_RE.test(k) && c.items.length === 1;
        if (!numbered && !known[k]) return;
        if ((tables || []).some(function (tb) { return inBox(c.items[0], tb.box); })) return;
        if (!numbered) { tags.push({ tag: k, label: c.text, name: c.text, ev: { sheet: sheetId, text: c.text, bbox: box(c.items) } }); return; }
        var t = c.items[0], name = '';
        if ((skip && skip[k]) || (usual && t.h > 1.6 * usual)) return;
        for (var j = li - 1; j >= 0 && lines[j].yc > ln.yc - 3.2 * ln.h; j--) {
          var above = lines[j].cells.filter(function (a) { return a.x1 >= c.x0 - 6 * ln.h && a.x0 <= c.x1 + 6 * ln.h && /^[A-Z][A-Z .&\/'-]{2,}$/.test(a.text); });
          if (above.length) {
            name = above.map(function (a) { return a.text; }).join(' ');
            // a name set on two lines (PATIENT over ROOM): the line just above, where it stands over the first
            var ax0 = above[0].x0, ax1 = above[above.length - 1].x1, up = lines[j - 1];
            if (up && lines[j].yc - up.yc <= 1.7 * ln.h && Math.abs(up.h - lines[j].h) <= 0.25 * lines[j].h) {
              var more = up.cells.filter(function (a) { return a.x1 >= ax0 - ln.h && a.x0 <= ax1 + ln.h && /^[A-Z][A-Z .&\/'-]{2,}$/.test(a.text) && !ROOM_RE.test(key(a.text)); });
              if (more.length === 1) name = more[0].text + ' ' + name;
            }
            break;
          }
        }
        if (!known[k] && !name && !onlyKnown && bare && likeKnown(k, known) && (!usual || (t.h >= 0.75 * usual && t.h <= 1.35 * usual))) {
          // a number with no name, numbered like the schedule's rooms and lettered like the other tags: perhaps a room
          // the schedule forgot. It is kept apart: only a tool that can see it sits in a closed room of its own uses it.
          bare.push({ tag: k, label: c.text, name: '', ev: { sheet: sheetId, text: c.text, bbox: box([t]) } });
          return;
        }
        if (!known[k] && (!name || onlyKnown)) return;
        tags.push({ tag: k, label: c.text, name: name, ev: { sheet: sheetId, text: (name ? name + ' ' : '') + c.text, bbox: box([t]) } });
      });
    });
    return tags;
  }

  /**
   * The whole set. sheets: [{ id, number, title, spans }]. Tables with the same title and columns on later
   * sheets (a schedule marked continued, or simply carried on) are joined into one.
   */
  function build(sheets) {
    var g = { sheets: [], tables: [], rooms: [], bare: [], notes: [] }, numbers = {}, per = {};
    sheets.forEach(function (sh) { if (sh.number) numbers[key(sh.number)] = 1; });
    sheets.forEach(function (sh) {
      var role = sheetRole(sh.title, sh.number);
      if (!sh.spans || !sh.spans.length) { g.sheets.push({ id: sh.id, number: sh.number, title: sh.title, role: role.role, confidence: role.confidence, text: false }); g.notes.push({ sheet: sh.id, note: 'No text on this sheet; it needs a text read before it can be indexed.' }); return; }
      var tables = findTables(sh.id, sh.spans);
      // a schedule the caller has already read from its drawn rules stands in for whatever the text spacing gave there
      if (sh.ruled && sh.ruled.rows && sh.ruled.rows.length > 1 && sh.ruled.box) {
        var rb = sh.ruled.box, hd = sh.ruled.rows[0].map(function (hh, k) { return norm(hh) || 'COLUMN ' + (k + 1); });
        tables = tables.filter(function (t) { var cx = (t.box[0] + t.box[2]) / 2, cy = (t.box[1] + t.box[3]) / 2; return !(cx >= rb[0] && cx <= rb[2] && cy >= rb[1] && cy <= rb[3]); });
        tables.push({ title: norm(sh.ruled.title || 'ROOM FINISH SCHEDULE'), headers: hd, box: rb.slice(), sheet: sh.id, ev: { sheet: sh.id, text: norm(sh.ruled.title || ''), bbox: rb.slice() },
          rows: sh.ruled.rows.slice(1).filter(function (r) { return norm(r[0]); }).map(function (r) {
            var cells = {}; hd.forEach(function (hh, k) { if (norm(r[k])) cells[hh] = norm(r[k]); });
            return { key: key(r[0]), label: norm(r[0]), cells: cells, ev: { sheet: sh.id, text: r.filter(Boolean).join(' '), bbox: rb.slice() } };
          }) });
      }
      per[sh.id] = tables;
      tables.forEach(function (t) {
        t.kind = tableKind(t);
        var same = g.tables.filter(function (o) { return o.sheet !== sh.id && baseTitle(o.title) === baseTitle(t.title) && o.headers.join('|') === t.headers.join('|'); })[0];
        if (same) { same.rows = same.rows.concat(t.rows); same.sheets.push(sh.id); same.kind = tableKind(same); }
        else { t.id = 'T' + (g.tables.length + 1); t.sheets = [sh.id]; g.tables.push(t); }
      });
      g.sheets.push({ id: sh.id, number: sh.number, title: sh.title, role: role.role, confidence: role.confidence, also: role.also, text: true, tables: tables.length });
    });
    var known = {};
    g.tables.forEach(function (t) { if (t.kind === 'room_finish') t.rows.forEach(function (r) { known[r.key] = 1; }); });
    // marks listed by any schedule that is neither the room finish schedule nor a door schedule (doors are numbered after their rooms): equipment, fixtures, windows
    var marked = {}; g.tables.forEach(function (t) { if (t.kind !== 'room_finish' && t.kind !== 'door') t.rows.forEach(function (r) { if (r.key) marked[r.key] = 1; }); });
    sheets.forEach(function (sh) {
      var meta = g.sheets.filter(function (x) { return x.id === sh.id; })[0];
      if (!meta || !meta.text) return;
      // rooms are read off sheets known to be plans (a sheet can be a schedule and a plan too). A sheet whose kind
      // is only guessed from its number is left alone: notes and abbreviation sheets are full of look-alikes.
      var planLike = (['plan', 'ceiling', 'demolition'].indexOf(meta.role) >= 0 && meta.confidence >= 0.5) || (meta.also || []).indexOf('plan') >= 0;
      if (!planLike) return;
      var bare = [];
      roomTags(sh.id, sh.spans, per[sh.id], numbers, known, false, bare).forEach(function (r) { r.sheetNumber = sh.number || ''; g.rooms.push(r); });
      bare.forEach(function (r) { if (!marked[r.tag]) g.bare.push(r); });       // a number some other schedule lists as its own mark is that schedule's, not a room
    });
    // What else in the set says a bare number is a room: a door numbered after it in the door schedule or drawn on a
    // plan (doors take their room's number), a note that names it as a room, another plan that shows the same number,
    // another schedule that places something in it, or a neighbouring room numbered one below or above it. Without
    // one of these the number is only a guess, and is kept apart from the rooms.
    var label = function (id) { var m = g.sheets.filter(function (q) { return q.id === id; })[0]; return (m && m.number) || id; };
    g.bare.forEach(function (r) {
      var why = '';
      g.tables.forEach(function (t) { if (!why && t.kind === 'door') t.rows.forEach(function (row) { if (!why && row.key && row.key.indexOf(r.tag) === 0 && /^[A-Z]{0,2}$/.test(row.key.slice(r.tag.length))) why = 'the door schedule lists door ' + row.key; }); });
      var named = g.rooms.filter(function (q) { return q.tag === r.tag && q.name && q.ev && q.ev.sheet !== r.ev.sheet; })[0];
      if (!why && named) { why = 'sheet ' + label(named.ev.sheet) + ' names it ' + named.name; r.nameElsewhere = named.name; }
      if (!why) {
        var said = new RegExp('\\b(?:ROOM|RM\\.?)\\s*(?:NO\\.?|#)?\\s*' + r.tag + '\\b', 'i');
        sheets.forEach(function (sh) { if (!why && (sh.spans || []).some(function (t) { return said.test(t.str); })) why = 'a note on sheet ' + (sh.number || sh.id) + ' names room ' + r.tag; });
      }
      if (!why) { var twin = g.bare.filter(function (q) { return q !== r && q.tag === r.tag && q.ev.sheet !== r.ev.sheet; })[0]; if (twin) why = 'sheet ' + label(twin.ev.sheet) + ' shows the same number'; }
      // evidence a single plan can hold. A door tag drawn on a plan: the number with a letter, or with a dash or dot and
      // one more character ("106A", "106-1", "106.2").
      var esc = r.tag.replace(/[^0-9A-Za-z]/g, '\\$&');
      if (!why) {
        var doorTag = new RegExp('^' + esc + '(?:[A-Z]|[-.][0-9A-Z])$');
        sheets.forEach(function (sh) { if (why) return; var dt = (sh.spans || []).filter(function (t) { return doorTag.test(String(t.str).trim().toUpperCase()); })[0]; if (dt) why = 'sheet ' + (sh.number || sh.id) + ' shows door ' + String(dt.str).trim(); });
      }
      // any other schedule that places something in it: a column headed ROOM, LOCATION, SPACE, SERVES, FROM or TO
      if (!why) {
        var whole = new RegExp('(^|[^0-9A-Za-z])' + esc + '($|[^0-9A-Za-z])');
        g.tables.forEach(function (t) {
          if (why || t.kind === 'room_finish') return;
          t.rows.forEach(function (row) { Object.keys(row.cells || {}).forEach(function (h) {
            if (!why && /^(ROOM|RM\.?|ROOM NO\.?|ROOM NUMBER|ROOM #|LOCATION|LOC\.?|SPACE|SERVES|AREA SERVED|FROM|TO)$/i.test(h.trim()) && whole.test(String(row.cells[h]))) why = (t.title ? 'the ' + t.title.toLowerCase() : 'a schedule') + ' puts ' + row.label + ' in ' + r.tag;
          }); });
        });
      }
      r.confirm = why;
    });
    // and the numbering itself: one of the three labels nearest to it on the sheet is a room numbered one below or one
    // above it. Only a named room, a scheduled room or a number borne out by something written counts as that
    // neighbour: a number confirmed by its place in the run does not carry the run on, since the next bare number
    // may be a mark in a circle or stand in no room at all.
    var numOf = function (tag) { var m = String(tag).match(/^([A-Z]*)(\d+)([A-Z]*)$/); return m ? { pre: m[1], n: Number(m[2]), len: m[2].length, post: m[3] } : null; };
    var mid = function (ev) { return [(ev.bbox[0] + ev.bbox[2]) / 2, (ev.bbox[1] + ev.bbox[3]) / 2]; };
    var written = g.bare.filter(function (q) { return q.confirm; });
    g.bare.forEach(function (r) {
      var me = numOf(r.tag); if (r.confirm || !me || !r.ev.bbox) return;
      var c0 = mid(r.ev), seenTag = {}, around = [];
      g.rooms.concat(written).forEach(function (q) {
        if (q === r || q.tag === r.tag || !q.ev || q.ev.sheet !== r.ev.sheet || !q.ev.bbox || seenTag[q.tag]) return;
        seenTag[q.tag] = 1; var c1 = mid(q.ev); around.push({ tag: q.tag, d: Math.hypot(c1[0] - c0[0], c1[1] - c0[1]) });
      });
      around.sort(function (a, b) { return a.d - b.d; });
      var next = around.slice(0, 3).filter(function (q) { var o = numOf(q.tag); return o && o.pre === me.pre && o.post === me.post && o.len === me.len && Math.abs(o.n - me.n) === 1; })[0];
      if (next) { r.confirm = 'it runs on from room ' + next.tag + ', one of the labels nearest to it'; r.runFrom = next.tag; }   // runFrom: for a caller that can see the walls to check the two are next door
    });
    return g;
  }

  function rowsFor(g, kind, k) {
    var out = [];
    g.tables.forEach(function (t) { if (t.kind === kind) t.rows.forEach(function (r) { if (r.key === k) out.push({ table: t, row: r }); }); });
    return out;
  }
  function sameCells(a, b) { return JSON.stringify(a.row.cells) === JSON.stringify(b.row.cells); }

  /**
   * A room tag to its schedule row. opts.qualifier: a building or wing ("A", "BLDG 2") when the bare number is
   * used more than once. Returns one of
   *   { status: 'resolved', row, table, evidence: [tag sightings..., row] }
   *   { status: 'ambiguous', candidates: [{ table, sheet, row }], reason }   - never settled by taking the first
   *   { status: 'unresolved', reason }
   */
  function resolveTag(g, tag, opts) {
    opts = opts || {};
    var k = key(tag), sightings = g.rooms.filter(function (r) { return r.tag === k; }).map(function (r) { return r.ev; });
    if (!g.tables.some(function (t) { return t.kind === 'room_finish'; })) return { status: 'unresolved', tag: k, reason: 'No room finish schedule was found in this set.', evidence: sightings };
    var hits = rowsFor(g, 'room_finish', k);
    if (!hits.length) return { status: 'unresolved', tag: k, reason: 'Room ' + k + ' has no row in the room finish schedule.', evidence: sightings };
    var distinct = hits.filter(function (h, i) { return !hits.slice(0, i).some(function (o) { return sameCells(o, h); }); });
    if (distinct.length > 1 && opts.qualifier) {
      var q = norm(opts.qualifier), pick = distinct.filter(function (h) { return norm(h.table.title).indexOf(q) >= 0 || h.table.sheets.some(function (s) { return norm(s).indexOf(q) >= 0; }); });
      if (pick.length === 1) distinct = pick;
    }
    if (distinct.length > 1) return { status: 'ambiguous', tag: k, reason: 'Room ' + k + ' has ' + distinct.length + ' different schedule rows. Say which building or schedule is meant.',
      candidates: distinct.map(function (h) { return { table: h.table.title, sheet: h.row.ev.sheet, row: h.row }; }), evidence: sightings };
    return { status: 'resolved', tag: k, row: distinct[0].row, table: distinct[0].table.title, evidence: sightings.concat([distinct[0].row.ev]) };
  }

  /**
   * A room's finishes: for each schedule column that names a surface (floor, base, walls, ceiling), the codes
   * printed there and each code's definition from a finish legend. A code with no definition is listed as such.
   */
  function finishesFor(g, tag, opts) {
    var res = resolveTag(g, tag, opts);
    if (res.status !== 'resolved') return res;
    var out = { status: 'resolved', tag: res.tag, table: res.table, surfaces: [], open: [], evidence: res.evidence };
    Object.keys(res.row.cells).forEach(function (h) {
      var m = h.match(/FLOOR|BASE|WALL|NORTH|SOUTH|EAST|WEST|CEILING|CLG|WAINSCOT/);
      if (!m || /HEIGHT|HT\b/.test(h)) return;
      var text = res.row.cells[h], codes = (text.match(CODE_RE) || []).map(key);
      var items = codes.map(function (c) {
        var def = rowsFor(g, 'finish_legend', c);
        if (!def.length) { out.open.push('Code ' + c + ' (' + h + ', room ' + res.tag + ') is not defined in any finish legend.'); return { code: c, defined: false }; }
        return { code: c, defined: true, definition: Object.keys(def[0].row.cells).slice(1).map(function (x) { return def[0].row.cells[x]; }).join(' | '), ev: def[0].row.ev };
      });
      out.surfaces.push({ surface: h, text: text, codes: items });
    });
    return out;
  }

  /** Everything the set leaves open, each with its reason: the list an estimator works down before pricing. */
  function audit(g) {
    var out = { roomsWithoutRow: [], rowsWithoutTag: [], ambiguous: [], undefinedCodes: [], repeatedTags: [] }, seen = {}, tagged = {};
    g.rooms.forEach(function (r) { (seen[r.tag] || (seen[r.tag] = [])).push(r); tagged[r.tag] = 1; });
    Object.keys(seen).forEach(function (k) {
      var res = resolveTag(g, k);
      if (res.status === 'unresolved') out.roomsWithoutRow.push({ tag: k, name: seen[k][0].name, reason: res.reason, evidence: res.evidence, places: seen[k].map(function (r) { return r.ev; }) });
      else if (res.status === 'ambiguous') out.ambiguous.push({ tag: k, reason: res.reason, candidates: res.candidates.map(function (c) { return c.table + ' on ' + c.sheet; }) });
      var sheets = {}; seen[k].forEach(function (r) { sheets[r.ev.sheet] = 1; });
      if (Object.keys(sheets).length > 1) out.repeatedTags.push({ tag: k, sheets: Object.keys(sheets) });
    });
    var codes = {};
    g.tables.forEach(function (t) {
      if (t.kind !== 'room_finish') return;
      t.rows.forEach(function (r) {
        if (!tagged[r.key]) out.rowsWithoutTag.push({ tag: r.key, reason: 'Room ' + r.key + ' is scheduled but no plan tags it.', evidence: [r.ev] });
        Object.keys(r.cells).forEach(function (h) { if (/FLOOR|BASE|WALL|CEILING|CLG/.test(h)) (r.cells[h].match(CODE_RE) || []).forEach(function (c) { (codes[key(c)] || (codes[key(c)] = [])).push(r.key); }); });
      });
    });
    if (g.tables.some(function (t) { return t.kind === 'finish_legend'; }))
      Object.keys(codes).forEach(function (c) { if (!rowsFor(g, 'finish_legend', c).length) out.undefinedCodes.push({ code: c, rooms: codes[c], reason: 'Code ' + c + ' is used in ' + codes[c].length + ' room(s) and defined in no finish legend.' }); });
    out.open = out.roomsWithoutRow.length + out.rowsWithoutTag.length + out.ambiguous.length + out.undefinedCodes.length;
    return out;
  }

  /**
   * The graph for sheets given as the app holds them: [{ id, number, texts: [{ str, x, y (baseline), w, h, r (radians) }], ruled }]. Null when none has text.
   * ruled (optional): the sheet's room finish schedule as already read from its drawn rules, { title, rows, box }.
   */
  function fromSheets(sheets) {
    var list = (sheets || []).filter(function (sh) { return sh.texts && sh.texts.length; }).map(function (sh) {
      var spans = sh.texts.map(function (t) { return { str: t.str, x: t.x, y: t.y - t.h, w: t.w, h: t.h, rot: (t.r || 0) * 180 / Math.PI }; });
      var big = spans.filter(function (t) { return Math.abs(t.rot) < 5; }).sort(function (a, b) { return b.h - a.h; }).slice(0, 8).filter(function (t) { return /PLAN|SCHEDULE|DETAIL|SECTION|ELEVATION|NOTES|LEGEND/i.test(t.str); })[0];
      return { id: sh.id, number: sh.number, title: big ? big.str : '', spans: spans, ruled: sh.ruled || null };
    });
    return list.length ? { list: list, graph: build(list) } : null;
  }
  /**
   * Rooms tagged on one sheet that the set's room finish schedule does not list, as labels the room tools can
   * start from: [{ no, name, x0, y0, x1, y1, cx, cy, h }] in sheet coordinates. Empty when the set has no room
   * finish schedule at all: then nothing is missing from it. sheets as for fromSheets.
   * An entry marked bare is a number with no name that is numbered like the schedule's rooms. It is a guess until
   * the caller finds it sitting in a closed room that holds no other label; a caller that cannot check drops it.
   * confirm says what else in the set bears it out as a room (a door numbered after it, a note, another plan,
   * another schedule that places something in it, the room numbering beside it), or is empty: then the walls are the only evidence and the caller keeps it apart from the rooms.
   */
  function unscheduledOn(sheets, sheetId) {
    var got = fromSheets(sheets), out = [];
    if (!got || !got.graph.tables.some(function (t) { return t.kind === 'room_finish'; })) return out;
    audit(got.graph).roomsWithoutRow.forEach(function (r) {
      (r.places || []).forEach(function (ev) {
        if (!ev || ev.sheet !== sheetId || !ev.bbox) return;
        var b = ev.bbox;
        out.push({ no: r.tag, name: r.name || '', x0: b[0], y0: b[1], x1: b[2], y1: b[3], cx: (b[0] + b[2]) / 2, cy: (b[1] + b[3]) / 2, h: b[3] - b[1] });
      });
    });
    // numbers with no name that could be rooms the schedule forgot: marked bare, for the caller to prove or drop
    var tagged = {}; got.graph.rooms.forEach(function (r) { if (r.ev && r.ev.sheet === sheetId) tagged[r.tag] = 1; });   // named on this very sheet: the named tag is the room's
    (got.graph.bare || []).forEach(function (r) {
      var ev = r.ev; if (!ev || ev.sheet !== sheetId || !ev.bbox || tagged[r.tag]) return;
      var b = ev.bbox;
      out.push({ no: r.tag, name: r.nameElsewhere || '', bare: true, confirm: r.confirm || '', runFrom: r.runFrom || '', x0: b[0], y0: b[1], x1: b[2], y1: b[3], cx: (b[0] + b[2]) / 2, cy: (b[1] + b[3]) / 2, h: b[3] - b[1] });
    });
    return out;
  }
  /**
   * What the set leaves open between its plans and schedules, as findings the app and the agent server both list.
   * sheets: [{ id, number, texts: [{ str, x, y (baseline), w, h, r (radians) }] }]. Returns [{ sheetId, title, ask }].
   */
  function openItems(sheets) {
    var out = [], got = fromSheets(sheets);
    if (!got) return out;
    var list = got.list, g = got.graph, a = audit(g), where = function (ev) { return ev && ev[0] ? ev[0].sheet : list[0].id; };
    a.roomsWithoutRow.forEach(function (r) { out.push({ sheetId: where(r.evidence), title: 'Room ' + r.tag + (r.name ? ' ' + r.name : '') + ' has no row in the room finish schedule',
      ask: 'Room ' + r.tag + (r.name ? ' (' + r.name + ')' : '') + ' is tagged on the plan but does not appear in the room finish schedule. Please confirm its finishes.' }); });
    a.rowsWithoutTag.forEach(function (r) { out.push({ sheetId: where(r.evidence), title: 'Room ' + r.tag + ' is scheduled but no plan tags it',
      ask: 'Room ' + r.tag + ' is listed in the room finish schedule but is not tagged on any plan. Please confirm where it is.' }); });
    a.ambiguous.forEach(function (r) { out.push({ sheetId: list[0].id, title: 'Room ' + r.tag + ' has more than one schedule row',
      ask: 'Room ' + r.tag + ' has different rows in ' + r.candidates.join(' and ') + '. Please confirm which applies.' }); });
    var fin = g.tables.filter(function (t) { return t.kind === 'room_finish'; })[0];
    a.undefinedCodes.forEach(function (c) { out.push({ sheetId: fin ? fin.sheet : list[0].id, title: 'Finish code ' + c.code + ' is not defined in any legend',
      ask: 'Finish code ' + c.code + ' is used for ' + c.rooms.length + ' room(s) in the finish schedule but no finish legend defines it. Please provide the product.' }); });
    return out;
  }

  return { openItems: openItems, fromSheets: fromSheets, unscheduledOn: unscheduledOn, toLines: toLines, sheetRole: sheetRole, findTables: findTables, tableKind: tableKind, roomTags: roomTags, build: build, resolveTag: resolveTag, finishesFor: finishesFor, audit: audit };
});
