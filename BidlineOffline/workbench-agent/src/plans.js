/* Takeoff Workbench: reading what a plan set says about itself, and checking it.
 * The printed scale against the sheet's own yardsticks (stations along a road or sewer, offsets across a cross
 * section, the graphic scale bar), road-plan title blocks, two-line equipment tags, rooms drawn twice on one sheet,
 * earthwork from the cut and fill areas on cross sections, pipe runs from their labels, and quantity tables whose
 * rows are added up again. Pure functions with no DOM access. Positions are PDF points, y down, a text's x at its
 * left and y at its baseline. Written for this program from how the trades do these checks by hand.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.TKPlans = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function str(t) { return String(t.str || '').replace(/\u00a0/g, ' ').trim(); }
  function cx(t) { return t.x + (t.w || 0) / 2; }
  function median(a) { var s = a.slice().sort(function (p, q) { return p - q; }), n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : 0; }
  /** 48+58.99 -> 4858.99, or null. Blanks around the plus are allowed. */
  function station(s) { var m = /^(\d{1,4})\s*\+\s*(\d{2}(?:\.\d{1,3})?)$/.exec(String(s).trim()); return m ? +m[1] * 100 + +m[2] : null; }
  function stationText(v) { var h = Math.floor(v / 100 + 1e-9), r = v - h * 100; return h + '+' + (r < 10 ? '0' : '') + r.toFixed(2); }

  /* ---------- the scale a sheet is really printed at ---------- */

  /** Straight-line fit of value against position. Returns { per, r2, n } (per = value per point) or null. */
  function fit(list) {
    var n = list.length; if (n < 3) return null;
    var mx = 0, my = 0; list.forEach(function (p) { mx += p.x / n; my += p.v / n; });
    var sxx = 0, sxy = 0, syy = 0; list.forEach(function (p) { sxx += (p.x - mx) * (p.x - mx); sxy += (p.x - mx) * (p.v - my); syy += (p.v - my) * (p.v - my); });
    if (sxx < 1 || syy <= 0) return null;
    return { per: Math.abs(sxy / sxx), r2: sxy * sxy / (sxx * syy), n: n };
  }
  /** Texts grouped into rows that share a baseline. */
  function rowsOf(list, tol) {
    var rows = [], cur = null;
    list.slice().sort(function (a, b) { return a.y - b.y; }).forEach(function (t) { if (cur && t.y - cur.y <= tol) cur.items.push(t); else { cur = { y: t.y, items: [t] }; rows.push(cur); } });
    return rows;
  }
  /**
   * Yardsticks a sheet carries: each gives feet per point measured off the sheet itself.
   *   stations  a row of 36+00, 36+50, 37+00 ... under a profile
   *   offsets   a row of 20 15 10 5 0 5 10 15 20 along a cross section
   *   bar       a graphic scale: 0 20 40 60 with FEET, FT, SCALE or foot marks beside it
   */
  function yardsticks(texts) {
    var out = [], all = (texts || []).filter(function (t) { return str(t); });
    // stations along a profile
    rowsOf(all.map(function (t) { return { x: cx(t), y: t.y, v: station(str(t)), h: t.h || 8 }; }).filter(function (t) { return t.v != null; }), 3).forEach(function (r) {
      if (r.items.length < 4) return;
      var f = fit(r.items); if (f && f.r2 > 0.9995) out.push({ kind: 'stations', upp: f.per, n: f.n, y: r.y, says: 'the stations along the sheet' });
    });
    // offsets either side of a centreline
    rowsOf(all.map(function (t) { return { x: cx(t), y: t.y, v: /^\d{1,3}$/.test(str(t)) ? +str(t) : null }; }).filter(function (t) { return t.v != null; }), 3).forEach(function (r) {
      var it = r.items.slice().sort(function (a, b) { return a.x - b.x; }), z = -1; if (it.length < 9) return;
      it.forEach(function (t, i) { if (t.v === 0 && z < 0) z = i; }); if (z < 3 || it.length - z < 4) return;
      var ok = true, i; for (i = 1; i < it.length; i++) if (i <= z ? it[i].v >= it[i - 1].v : it[i].v <= it[i - 1].v) { ok = false; break; }
      if (!ok) return;
      var f = fit(it.map(function (t, k) { return { x: t.x, v: k < z ? -t.v : t.v }; })); if (f && f.r2 > 0.9995) out.push({ kind: 'offsets', upp: f.per, n: f.n, y: r.y, says: 'the offsets across the cross section' });
    });
    // a graphic scale bar
    var cue = all.filter(function (t) { return /\bSCALE\b|\bFEET\b|\bFT\b/i.test(str(t)); });
    rowsOf(all.map(function (t) { var m = /^(\d{1,4})\s*('|FT\.?|FEET)?$/i.exec(str(t)); return { x: cx(t), y: t.y, v: m ? +m[1] : null, foot: !!(m && m[2]), h: t.h || 8 }; }).filter(function (t) { return t.v != null; }), 3).forEach(function (r) {
      var it = r.items.slice().sort(function (a, b) { return a.x - b.x; });
      for (var i = 0; i < it.length; i++) {
        if (it[i].v !== 0) continue;
        var run = [it[i]], j = i + 1; while (j < it.length && it[j].v > run[run.length - 1].v) run.push(it[j++]);
        if (run.length < 3) continue;
        var near = run.some(function (t) { return t.foot; }) || cue.some(function (t) { return Math.abs(t.y - r.y) < 90 && t.x < run[run.length - 1].x + 120 && t.x + (t.w || 0) > run[0].x - 120; });
        if (!near) continue;
        var a = run[0], b = run[run.length - 1], per = b.v / (b.x - a.x);
        // every label within a letter's width of where the bar puts it
        if (run.every(function (t) { return Math.abs(t.x - (a.x + t.v / per)) < Math.max(4, t.h * 0.9); })) out.push({ kind: 'bar', upp: per, n: run.length, y: r.y, rough: (b.x - a.x) < 200, says: 'the graphic scale bar' });
      }
    });
    return out;
  }
  var SIZES = [[2, 'half size'], [4 / 3, 'three-quarter size'], [1.5, 'two-thirds size'], [3, 'one-third size'], [4, 'quarter size']];
  /**
   * The scale note against the sheet's own yardsticks. upp: feet per point by the note. Returns null when there is
   * nothing to check with, else { agrees, upp (feet per point as printed), times (how many times too short a length at
   * the note comes out), size, says }. A short graphic bar is trusted only for full or half size: legends draw odd ones. A sheet printed small carries the note of the full-size sheet, so lengths taken
   * at the note come out short by the same factor and areas by its square.
   */
  function checkScale(upp, texts, sticks) {
    var ys = sticks || yardsticks(texts); if (!upp || !ys.length) return null;
    var hit = ys.filter(function (y) { return Math.abs(y.upp / upp - 1) < (y.rough ? 0.06 : 0.03); });
    if (hit.length) return { agrees: true, upp: upp, times: 1, size: 'full size', says: hit[0].says };
    var i, k, y;
    for (i = 0; i < ys.length; i++) { y = ys[i]; for (k = 0; k < (y.rough ? 1 : SIZES.length); k++) if (Math.abs(y.upp / upp / SIZES[k][0] - 1) < (y.rough ? 0.05 : 0.03)) return { agrees: false, upp: upp * SIZES[k][0], times: SIZES[k][0], size: SIZES[k][1], says: y.says }; }
    y = ys.filter(function (q) { return !q.rough; })[0]; if (!y) return null;
    return { agrees: false, upp: y.upp, times: y.upp / upp, size: '', says: y.says };
  }
  /**
   * Put the checked scale first among a sheet's scale choices. scales: { options, mixed, nts } from the notes. A sheet
   * with one note that its own yardstick contradicts gets the measured scale as its first choice, with the note after it.
   * Only a sheet with a single note is corrected: with several, which view the yardstick belongs to is for a person.
   */
  function withCheck(scales, texts) {
    var ys = yardsticks(texts), opts = scales.options; if (!ys.length) return scales;
    if (!opts.length) {
      var s = ys.filter(function (y) { return !y.rough; })[0]; if (!s) return scales;
      return { options: [{ upp: s.upp, text: 'measured from ' + s.says, kind: 'checked', count: 1 }], mixed: false, nts: scales.nts, check: { agrees: null, upp: s.upp, says: s.says } };
    }
    // several notes: a yardstick that fits any of them belongs to that view, and a short bar cannot say whose it is
    if (opts.length > 1) {
      if (ys.some(function (y) { return opts.some(function (o, i) { return i && Math.abs(y.upp / o.upp - 1) < (y.rough ? 0.06 : 0.03); }); })) return scales;
      ys = ys.filter(function (y) { return !y.rough || Math.abs(y.upp / opts[0].upp - 1) < 0.06; }); if (!ys.length) return scales;
    }
    var c = checkScale(opts[0].upp, null, ys), out = { options: opts, mixed: scales.mixed, nts: scales.nts, check: c || undefined };
    if (c && !c.agrees && opts.length === 1) out.options = [{ upp: c.upp, text: opts[0].text + (c.size ? ' printed at ' + c.size : ' corrected') + ', by ' + c.says, kind: 'checked', count: opts[0].count }].concat(opts);
    return out;
  }

  /* ---------- road-plan title blocks ---------- */

  /** The sheet number in a highway title block: the number under SHEET NO. beside TOTAL SHEETS. '' when there is none. */
  function roadSheetNumber(texts, W, H) {
    var low = (texts || []).filter(function (t) { return t.y > H * 0.82 && t.x > W * 0.6 && str(t); });
    var total = low.filter(function (t) { return /^TOTAL(\s+SHEETS?)?$/i.test(str(t)); }), best = '';
    total.forEach(function (tt) {
      if (best) return;
      var heads = low.filter(function (t) { return /^(SHEET(\s+NO\.?)?|NO\.?)$/i.test(str(t)) && t.x > tt.x + (tt.w || 0) * 0.5 && t.x - tt.x < 90 && Math.abs(t.y - tt.y) < 30; }); if (!heads.length) return;
      var hx = median(heads.map(cx)), hy = Math.max.apply(null, heads.map(function (t) { return t.y; }));
      var under = low.filter(function (t) { return /^\d{1,4}[A-Z]?$/.test(str(t)) && Math.abs(cx(t) - hx) < 16 && t.y > hy && t.y - hy < 40; }).sort(function (a, b) { return a.y - b.y; })[0];
      if (under) best = str(under);
    });
    return best || labelledSheetNumber(texts, W, H);
  }
  /**
   * The number printed under the words SHEET NO. in a title block at the right edge, top or bottom (2C-5, 3B-1, TMP-2A),
   * or a large plain number such as 4.2 over the word SHEET in the bottom right corner. '' when there is neither.
   */
  function labelledSheetNumber(texts, W, H) {
    var side = (texts || []).filter(function (t) { return t.x > W * 0.8 && (t.y < H * 0.1 || t.y > H * 0.82) && str(t); }), best = '';
    side.filter(function (t) { return /^SHEET\s+NO\.?:?$/i.test(str(t)); }).forEach(function (l) {
      if (best) return; var h = Math.max(t0(l), 6);
      var under = side.filter(function (t) { return /^(?:[A-Z]{1,3}-?)?\d{0,2}[A-Z]{0,2}-?\d{1,3}(?:\.\d{1,2})?[A-Z]?$/.test(str(t)) && t.y > l.y && t.y - l.y < h * 5 && cx(t) > l.x - h && cx(t) < l.x + (l.w || 0) + h; }).sort(function (a, b) { return a.y - b.y; })[0];
      if (under) best = str(under);
    });
    if (best) return best;
    var big = side.filter(function (t) { return t.x > W * 0.88 && t.y > H * 0.88; }).sort(function (a, b) { return t0(b) - t0(a); })[0];
    if (big && t0(big) >= 20 && /^\d{1,2}\.\d{1,2}$/.test(str(big)) && side.some(function (t) { return /^SHEETS?$/i.test(str(t)) && Math.abs(cx(t) - cx(big)) < t0(big) * 3 && Math.abs(t.y - big.y) < t0(big) * 2; })) return str(big);
    return '';
  }
  function t0(t) { return t.h || 0; }

  /* ---------- two-line equipment tags ---------- */

  var STATUS = { XM: 'existing to remain', X: 'to be removed', XN: 'relocated here', XR: 'to be relocated', E: 'existing', EX: 'existing', ETR: 'existing to remain', R: 'relocated', N: 'new', D: 'to be removed' };
  /**
   * Tags drawn as letters over a number inside one symbol (RTU over 2, FCU over 027-A, P over 3). Returns
   * [{ mark: 'RTU-2', x, y, status, statusText }], one per tag, at the middle of the two lines. status is a code in
   * brackets under or beside the tag, such as (XM), as the drawing prints it. label marks the ones that only name the
   * unit a thermostat runs.
   */
  function stackedTags(texts) {
    var all = (texts || []).filter(function (t) { return str(t); }), out = [];
    var tops = all.filter(function (t) { return /^[A-Z]{1,5}$/.test(str(t)); }), lows = all.filter(function (t) { return /^[0-9A-Z][0-9A-Z.\-]{0,8}$/.test(str(t)); }), used = [];
    tops.forEach(function (a) {
      var h = a.h || 8, best = null, bd = 1e9;
      lows.forEach(function (b, i) {
        if (b === a || used[i] || (!/\d/.test(str(b)) && (str(b).length > 1 || str(a).length < 2))) return; var dy = b.y - a.y, dx = Math.abs(cx(b) - cx(a)), hb = b.h || 8;
        if (dy < h * 0.7 || dy > h * 2.1 || dx > h * 0.75 || hb > h * 1.4 || hb < h * 0.7) return;
        if (dy + dx < bd) { bd = dy + dx; best = i; }
      });
      if (best == null) return;
      var b = lows[best], low = str(b); used[best] = true;
      var st = all.filter(function (t) { return /^\([A-Z]{1,3}\)$/.test(str(t)) && Math.abs(cx(t) - cx(b)) < h * 4 && t.y - b.y > -h && t.y - b.y < h * 2.6; })[0], code = st ? str(st).slice(1, -1) : '';
      // the same letters beside a thermostat's T say which unit it runs: a label, not another unit
      var stat = all.some(function (t) { return t !== a && t !== b && /^(T|TS|H|CO2)$/.test(str(t)) && t.y > a.y - h * 1.6 && t.y < b.y + h * 1.6 && (t.x > a.x ? t.x - Math.max(a.x + (a.w || 0), b.x + (b.w || 0)) < h * 1.8 : Math.min(a.x, b.x) - t.x - (t.w || 0) < h * 1.8); });
      out.push({ label: stat || undefined, mark: str(a) + '-' + low, prefix: str(a), number: low, x: (cx(a) + cx(b)) / 2, y: (a.y + b.y) / 2 - h * 0.35, status: code || undefined, statusText: STATUS[code] || undefined });
    });
    return out;
  }

  /* ---------- one room drawn in two views ---------- */

  /**
   * Rooms measured twice because a sheet shows the same floor in two views (a floor plan with its ceiling plan beside
   * it, an existing plan with its new one). rooms: [{ id, name, sf, x, y }] on one sheet. Two views stand a fixed step
   * apart, so pairs that share a name, an area within 3 % and the same step are the same room; one pair alone is not
   * enough to say so. Returns { step, pairs: [{ keep, again, name, sf }], sf } or null.
   */
  function repeatedViews(rooms) {
    var pairs = [], i, j; function plain(s) { return String(s || '').toUpperCase().replace(/\b\d+\s*'.*$/, '').replace(/[^A-Z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim(); }
    for (i = 0; i < rooms.length; i++) for (j = 0; j < rooms.length; j++) {
      var a = rooms[i], b = rooms[j]; if (i === j || !plain(a.name) || plain(a.name) !== plain(b.name) || !(a.sf > 0) || Math.abs(a.sf - b.sf) > 0.03 * Math.max(a.sf, b.sf)) continue;
      var dx = b.x - a.x, dy = b.y - a.y; if (dx > 0.5 || (Math.abs(dx) <= 0.5 && dy > 0.5)) pairs.push({ a: a, b: b, dx: dx, dy: dy });
    }
    var best = [];
    pairs.forEach(function (p) {
      var same = pairs.filter(function (q) { return Math.hypot(q.dx - p.dx, q.dy - p.dy) < 30; }), seen = {}, list = [];
      same.forEach(function (q) { if (seen['a' + q.a.id] || seen['b' + q.b.id]) return; seen['a' + q.a.id] = seen['b' + q.b.id] = 1; list.push(q); });
      if (list.length > best.length) best = list;
    });
    if (best.length < 2) return null;
    // a room at the same step whose two outlines disagree: one of them ran out through an opening or took in its neighbours
    var off = []; rooms.forEach(function (a) { rooms.forEach(function (b) { if (a !== b && plain(a.name) && plain(a.name) === plain(b.name) && Math.abs(a.sf - b.sf) > 0.03 * Math.max(a.sf, b.sf) && Math.hypot((b.lx || b.x) - (a.lx || a.x) - best[0].dx, (b.ly || b.y) - (a.ly || a.y) - best[0].dy) < 90) off.push({ a: a.id, b: b.id, name: a.name, sf: [a.sf, b.sf] }); }); });
    // a number in every name says it is the same room; names alone also repeat where two alike apartments stand side by side
    return { step: [best[0].dx, best[0].dy], differ: off, sure: best.every(function (p) { return /\d/.test(plain(p.a.name)); }), pairs: best.map(function (p) { return { keep: p.a.id, again: p.b.id, name: p.a.name, sf: p.b.sf }; }), sf: best.reduce(function (t, p) { return t + p.b.sf; }, 0) };
  }

  /* ---------- the same fixture drawn again ---------- */

  /**
   * The parts of a sheet taken up by riser, isometric and flow diagrams: they letter the fixtures and units of the plan
   * again. A diagram is named by a title under it, larger than the notes. Returns [[x0, y0, x1, y1]].
   */
  function diagramBoxes(texts, W, H) {
    var all = (texts || []).filter(function (t) { return str(t); }), hs = median(all.map(function (t) { return t.h || 8; })) || 8;
    var titles = all.filter(function (t) { return (t.h || 8) >= hs * 1.4 && /\b(PLAN|DIAGRAM|RISERS?|ISOMETRIC|SCHEMATIC|DETAILS?|ELEVATION|SCHEDULE|NOTES?)\b|NOTE\(S\)/i.test(str(t)); });
    return titles.filter(function (t) { return /\b(RISERS?|ISOMETRIC|SCHEMATIC|DIAGRAM)\b/i.test(str(t)) && !/\b(PLAN|SCHEDULE|NOTES?)\b|:\s*$/i.test(str(t)) && t.y > H * 0.08; }).map(function (t) {
      var x0 = cx(t) - W * 0.2, x1 = cx(t) + W * 0.2, top = Math.max(0, t.y - H * 0.4);
      titles.forEach(function (q) { if (q !== t && q.y < t.y - (t.h || 8) * 2 && q.x < x1 && q.x + (q.w || 0) > x0) top = Math.max(top, q.y + 1); });
      return [x0, top, x1, t.y];
    });
  }
  /**
   * Which marks on sheet b are sheet a's drawn again: water and waste plans of one floor letter the same fixtures in the
   * same places. a and b: [{ mark, x, y }]. Three or more marks must sit at one common offset, and most of those shared.
   * Returns the entries of b that repeat a.
   */
  function drawnAgain(a, b) {
    var pairs = []; b.forEach(function (q) { a.forEach(function (p) { if (p.mark === q.mark) pairs.push({ q: q, dx: q.x - p.x, dy: q.y - p.y }); }); });
    var best = []; pairs.forEach(function (o) { var g = pairs.filter(function (r) { return Math.hypot(r.dx - o.dx, r.dy - o.dy) < 10; }); if (g.length > best.length) best = g; });
    var kinds = {}, shared = {}; best.forEach(function (o) { kinds[o.q.mark] = 1; }); pairs.forEach(function (o) { shared[o.q.mark] = 1; });
    var n = Object.keys(kinds).length; if (n < 3 || n < 0.6 * Object.keys(shared).length) return [];
    return best.map(function (o) { return o.q; }).filter(function (q, i, l) { return l.indexOf(q) === i; });
  }

  /* ---------- earthwork from cross sections ---------- */

  /**
   * The cross sections on a sheet: a station with its printed cut and fill end areas (C = 12  F = 145, or CUT and
   * FILL), in square feet. Returns { sections: [{ sta, cut, fill, y }], bare: [stations with no areas printed] }.
   * Areas in a box marked (AH) or (BK), at a gap such as a bridge, are not taken: the section beside them carries the figure.
   */
  function crossSections(texts, W, H) {
    var all = (texts || []).filter(function (t) { return str(t); }), hs = median(all.map(function (t) { return t.h || 8; }));
    var labels = []; all.forEach(function (t) { var v = station(str(t)); if (v != null && t.y < H * 0.92 && (t.h || 8) > hs * 1.25) labels.push({ sta: v, y: t.y, x: cx(t), h: t.h || 8 }); });
    var marks = [];
    all.forEach(function (t) {
      var s = str(t).toUpperCase(), m = /^(C|CUT|F|FILL)\s*(?:=|:)?\s*(\d[\d,]*(?:\.\d+)?)?(?:\s*S\.?F\.?)?$/.exec(s); if (!m || (!/[=:]/.test(s) && m[2])) return;
      var v = m[2] != null ? +m[2].replace(/,/g, '') : null, end = t.x + (t.w || 0);
      if (v == null) {
        var row = all.filter(function (q) { return q !== t && Math.abs(q.y - t.y) < (t.h || 8) * 0.6 && q.x > t.x && q.x - end < (t.h || 8) * 7; }).sort(function (a, b) { return a.x - b.x; });
        var eq = /[=:]$/.test(s), k; for (k = 0; k < row.length && v == null; k++) { var q = str(row[k]); if (/^[=:]$/.test(q)) { eq = true; continue; } var n = /^[=:]?\s*(\d[\d,]*(?:\.\d+)?)$/.exec(q); if (n && (eq || /^[=:]/.test(q))) v = +n[1].replace(/,/g, ''); else break; }
        if (v == null) return;
      }
      if (all.some(function (q) { return /^\((AH|BK|AHEAD|BACK)\)$/i.test(str(q)) && Math.abs(q.y - t.y) < (t.h || 8) && q.x > t.x && q.x - t.x < (t.h || 8) * 16; })) return;
      marks.push({ cut: m[1].charAt(0) === 'C', v: v, y: t.y });
    });
    var sections = labels.map(function (l) { return { sta: l.sta, cut: null, fill: null, y: l.y }; });
    marks.forEach(function (m) {                                          // each area goes to the station label nearest its height
      var near = sections.slice().sort(function (a, b) { return Math.abs(a.y - m.y) - Math.abs(b.y - m.y); })[0]; if (!near || Math.abs(near.y - m.y) > H * 0.12) return;
      var k = m.cut ? 'cut' : 'fill'; if (near[k] == null || Math.abs(m.y - near.y) < near[k + 'D']) { near[k] = m.v; near[k + 'D'] = Math.abs(m.y - near.y); }
    });
    sections.forEach(function (s) { delete s.cutD; delete s.fillD; });
    var ok = sections.filter(function (s) { return s.cut != null || s.fill != null; }).map(function (s) { return { sta: s.sta, cut: s.cut || 0, fill: s.fill || 0, y: s.y }; });
    return { sections: ok, bare: sections.filter(function (s) { return s.cut == null && s.fill == null; }).map(function (s) { return s.sta; }) };
  }
  /**
   * Cut and fill by average end areas: (A1 + A2) / 2 x the distance between, in cubic yards. sections: [{ sta, cut,
   * fill }]. opts.gaps: [[from, to]] stretches with no earthwork (a bridge); opts.from, opts.to: limits of the job;
   * opts.shrinkPct: how much excavated soil loses when it is compacted; opts.otherCut and opts.otherUsePct: excavation
   * from elsewhere (a channel) and the share of it fit for fill. Areas at a limit or the edge of a gap are carried
   * level from the nearest section. Returns { parts, cut, fill, usable, balance, borrow, waste, spans }.
   */
  function earthwork(sections, opts) {
    opts = opts || {}; var by = {}, list = [];
    sections.forEach(function (s) { by[s.sta.toFixed(2)] = s; }); Object.keys(by).forEach(function (k) { list.push(by[k]); }); list.sort(function (a, b) { return a.sta - b.sta; });
    if (list.length < 2) return { error: 'Two or more cross sections with their areas are needed.' };
    var lo = opts.from != null ? opts.from : list[0].sta, hi = opts.to != null ? opts.to : list[list.length - 1].sta, gaps = (opts.gaps || []).slice().sort(function (a, b) { return a[0] - b[0]; });
    var runs = [], at = lo; gaps.forEach(function (g) { if (g[1] <= at || g[0] >= hi) return; if (g[0] > at) runs.push([at, g[0]]); at = Math.max(at, g[1]); }); if (at < hi) runs.push([at, hi]);
    var shrink = 1 - (opts.shrinkPct || 0) / 100, parts = runs.map(function (r) {
      var mid = list.filter(function (s) { return s.sta >= r[0] - 0.01 && s.sta <= r[1] + 0.01; }); if (!mid.length) return { from: r[0], to: r[1], cut: 0, fill: 0, sections: 0, note: 'no section falls in this stretch' };
      var pts = mid.slice(); if (pts[0].sta > r[0] + 0.01) pts.unshift({ sta: r[0], cut: pts[0].cut, fill: pts[0].fill, carried: true }); if (pts[pts.length - 1].sta < r[1] - 0.01) pts.push({ sta: r[1], cut: pts[pts.length - 1].cut, fill: pts[pts.length - 1].fill, carried: true });
      var c = 0, f = 0, long = 0; for (var i = 1; i < pts.length; i++) { var d = pts[i].sta - pts[i - 1].sta; c += (pts[i].cut + pts[i - 1].cut) / 2 * d / 27; f += (pts[i].fill + pts[i - 1].fill) / 2 * d / 27; long = Math.max(long, d); }
      return { from: r[0], to: r[1], cut: c, fill: f, sections: mid.length, longest_gap_ft: long };
    });
    var cut = parts.reduce(function (t, p) { return t + p.cut; }, 0), fill = parts.reduce(function (t, p) { return t + p.fill; }, 0), other = opts.otherCut || 0;
    var usable = cut * shrink + other * (opts.otherUsePct != null ? opts.otherUsePct : 100) / 100 * shrink, bal = usable - fill;
    return { parts: parts, cut: cut, fill: fill, usable: usable, balance: bal, borrow: bal < 0 ? -bal : 0, waste: bal > 0 ? bal : 0 };
  }

  /* ---------- pipe runs from their labels ---------- */

  var PIPE = /(\d{1,4}(?:\.\d+)?)\s*(?:'|LF|L\.F\.|FT)\s*(?:[-~\u2013]|OF)?\s*(\d{1,3}(?:\s+\d\/\d|\.\d+)?)\s*(?:"|''|IN\.?|INCH)\s*(?:\u00d8|DIA\.?)?\s*([A-Z][A-Z0-9 .\-#\/]*?)?\s*(?:@|AT|S\s*=)\s*(?:S\s*=\s*)?(-?\d+(?:\.\d+)?)\s*(%|FT\/FT|'\/')?/i;
  /** One label such as 95'-12" SDR35 @ 2.47% as { lf, dia, material, slope }, or null. */
  function pipeLabel(text) {
    // a scan reads the foot mark as a degree sign or drops it before the dash, and SDR35 as SDRI5
    var t = String(text || '').replace(/[\u2018\u2019\u2032]/g, "'").replace(/[\u201c\u201d\u2033]/g, '"').replace(/(\d)\s*\u00b0\s*-/g, "$1'-").replace(/_/g, ' ').replace(/^\D*?(\d{2,4})\s*-\s*(\d{1,3})\s*"/, "$1'-$2\"").replace(/SDR\s*-?\s*[I3l]5/gi, 'SDR35');
    var m = PIPE.exec(t); if (!m) return null;
    var dia = m[2].indexOf('/') > 0 ? (function (p) { var a = p.split(/\s+/), b = a[1].split('/'); return +a[0] + b[0] / b[1]; })(m[2]) : +m[2]; if (!(+m[1] > 0) || !(dia > 0) || dia > 144) return null;
    return { lf: +m[1], dia: dia, material: String(m[3] || '').replace(/[- ]?PIPE\b/i, '').replace(/\s+/g, ' ').trim().toUpperCase(), slope: +m[4] };
  }
  /**
   * Pipe runs from the labels on plan-and-profile sheets, by diameter and material. labels: [{ text, sheet, x, y }].
   * The same run is lettered on the plan and again on the profile, and often on both sheets at a match line, so labels
   * that agree in length, size, material and slope are one run. Existing and proposed pipe are told apart by material
   * only, so the caller says which materials are new. Returns { runs, totals }.
   */
  function pipeRuns(labels) {
    var runs = []; (labels || []).forEach(function (l) {
      var p = pipeLabel(l.text); if (!p) return;
      var same = runs.filter(function (r) { return r.lf === p.lf && r.dia === p.dia && r.material === p.material && Math.abs(r.slope - p.slope) < 1e-6; })[0];
      if (same) { same.seen++; if (same.sheets.indexOf(l.sheet) < 0) same.sheets.push(l.sheet); } else runs.push({ lf: p.lf, dia: p.dia, material: p.material, slope: p.slope, seen: 1, sheets: [l.sheet] });
    });
    var by = {}; runs.forEach(function (r) { var k = r.dia + '|' + r.material; (by[k] = by[k] || { dia: r.dia, material: r.material, lf: 0, runs: 0 }); by[k].lf += r.lf; by[k].runs++; });
    return { runs: runs, totals: Object.keys(by).map(function (k) { return by[k]; }).sort(function (a, b) { return b.dia - a.dia || b.lf - a.lf; }) };
  }

  /* ---------- quantity tables, added up again ---------- */

  var UNIT = /^(CU\.?\s?YD\.?|SQ\.?\s?YD\.?|SQ\.?\s?FT\.?|CY|SY|SF|LF|FOOT|FEET|FT|TONS?|EACH|EA|ACRES?|AC|POUNDS?|LBS?|GAL(LONS?)?|L\.?\s?SUM|LS|HOURS?|UNITS?)\.?$/i;
  function number(s) { var m = /^\*?\s*(-?\d[\d,]*(?:\.\d+)?)$/.exec(String(s).trim()); return m ? +m[1].replace(/,/g, '') : null; }
  /**
   * Quantity schedules set out as a heading, a unit, rows by station and a TOTAL. Every number above a TOTAL in its
   * column, up to the unit, is added and set beside the printed total. Returns [{ title, unit, rows: [{ where, qty }],
   * sum, total, adds_up, rounded }]. A total that differs by no more than rounding (half the last printed place per row)
   * adds up; one marked as a minimum (TOTAL PER MIN.) is reported as rounded.
   */
  function quantityTables(texts) {
    var all = (texts || []).filter(function (t) { return str(t); }), out = [];
    all.filter(function (t) { return /^\*?TOTAL\b/i.test(str(t)) && !/SHEETS?/i.test(str(t)); }).forEach(function (tt) {
      var h = tt.h || 8, right = all.filter(function (t) { return Math.abs(t.y - tt.y) < h * 0.6 && t.x > tt.x && t.x - (tt.x + (tt.w || 0)) < h * 40 && number(str(t)) != null; }).sort(function (a, b) { return a.x - b.x; })[0]; if (!right) return;
      if (all.some(function (t) { return Math.abs(t.y - tt.y) < h * 0.6 && t.x > tt.x + (tt.w || 0) && t.x < right.x && /^\*?TOTAL\b/i.test(str(t)); })) return;
      var col = cx(right), up = all.filter(function (t) { return t.y < tt.y - h * 0.5 && Math.abs(cx(t) - col) < h * 2.6; }).sort(function (a, b) { return b.y - a.y; }), rows = [], unit = '', top = tt.y, last = tt.y, uy = null;
      for (var i = 0; i < up.length; i++) {
        var s = str(up[i]); if (last - up[i].y > h * 4) break;
        if (UNIT.test(s)) { unit = s.toUpperCase(); uy = up[i].y; break; }
        var n = number(s); if (n == null) break;
        var star = /^\*/.test(s), left = all.filter(function (t) { return Math.abs(t.y - up[i].y) < h * 0.6 && t.x < up[i].x - 1; }).sort(function (a, b) { return b.x - a.x; }), edge = up[i].x, words = [];
        for (var w = 0; w < left.length; w++) { if (edge - left[w].x - (left[w].w || 0) > h * 16 || (words.length && number(str(left[w])) != null)) break; words.unshift(str(left[w])); edge = left[w].x; }
        var where = words.join(' ').replace(/\s+/g, ' ');
        rows.unshift({ where: where, qty: n, flagged: star || undefined }); last = up[i].y; top = up[i].y;
      }
      if (!unit || !rows.length) return;
      var head = all.filter(function (t) { return t.y < uy - h * 0.6 && uy - t.y < h * 5 && t.x < col + h * 3 && t.x + (t.w || 0) > tt.x - h * 9 && number(str(t)) == null && !UNIT.test(str(t)); }).sort(function (a, b) { return b.y - a.y || a.x - b.x; });
      var hy = head.length ? head[0].y : 0, title = head.filter(function (t) { return Math.abs(t.y - hy) < h * 0.6; }).sort(function (a, b) { return a.x - b.x; }).map(str).join(' ').replace(/\s+/g, ' ');
      var total = number(str(right)), sum = rows.reduce(function (t, r) { return t + r.qty; }, 0), dec = Math.max.apply(null, rows.map(function (r) { return (String(r.qty).split('.')[1] || '').length; })), slack = 0.5 * Math.pow(10, -dec) * rows.length + 1e-9;
      out.push({ title: title, unit: unit, rows: rows, sum: Math.round(sum * 1000) / 1000, total: total, adds_up: Math.abs(sum - total) <= slack || undefined, rounded: Math.abs(sum - total) > slack && total > sum && total - sum < 0.06 * total || undefined, x: tt.x, y: tt.y });
    });
    return out;
  }

  return { station: station, stationText: stationText, yardsticks: yardsticks, checkScale: checkScale, withCheck: withCheck, roadSheetNumber: roadSheetNumber, stackedTags: stackedTags, repeatedViews: repeatedViews, diagramBoxes: diagramBoxes, drawnAgain: drawnAgain,
    crossSections: crossSections, earthwork: earthwork, pipeLabel: pipeLabel, pipeRuns: pipeRuns, quantityTables: quantityTables };
});
