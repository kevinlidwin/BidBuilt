/* Takeoff Workbench: measuring engine.
 * Pure functions with no DOM access, so the same file runs in the page and in Node tests.
 * Written from published methods: shoelace area, Douglas-Peucker simplification, scanline
 * flood fill, chamfer distance transform, pixel-edge contour following, binary template matching.
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.TKCore = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /** What a plan set says about itself (plans.js): beside this file in Node, on the page before it. */
  var PLANS = null;
  function plans() { return PLANS || (PLANS = typeof module === 'object' && module.exports ? require('./plans.js') : self.TKPlans); }

  /* ---------- lengths ---------- */

  function cleanQuotes(s) {
    return String(s)
      .replace(/[‘’′´`]/g, "'")
      .replace(/[“”″]/g, '"')
      .replace(/''/g, '"');
  }

  /** "12'-6 1/2\"", "150\"", "12.5", "3.2 m" -> feet, or null when it cannot be read. */
  function parseLength(input) {
    if (input == null) return null;
    var s = cleanQuotes(input).trim().toLowerCase();
    if (!s) return null;
    var metric = s.match(/^(\d+(?:\.\d+)?)\s*(mm|cm|m)$/);
    if (metric) {
      var v = parseFloat(metric[1]);
      var metres = metric[2] === 'mm' ? v / 1000 : metric[2] === 'cm' ? v / 100 : v;
      return metres > 0 ? metres / 0.3048 : null;
    }
    s = s.replace(/\b(feet|foot|ft)\b\.?/g, "'").replace(/\b(inches|inch|in)\b\.?/g, '"').replace(/\s+/g, ' ').trim();
    var hasFt = s.indexOf("'") >= 0, hasIn = s.indexOf('"') >= 0;
    var num = '(\\d+(?:\\.\\d+)?)', frac = '(\\d+)\\s*/\\s*(\\d+)';
    var m, feet = 0, inches = 0;
    function mixed(whole, n, d) {
      var out = whole ? parseFloat(whole) : 0;
      if (n && d && +d !== 0) out += (+n) / (+d);
      return out;
    }
    if (hasFt) {
      m = s.match(new RegExp('^' + num + "\\s*'\\s*-?\\s*(?:" + num + '(?![\\d/]))?\\s*(?:' + frac + ')?\\s*"?$'));
      if (!m) return null;
      feet = parseFloat(m[1]);
      inches = mixed(m[2], m[3], m[4]);
    } else if (hasIn) {
      m = s.match(new RegExp('^(?:' + num + '(?![\\d/]))?\\s*(?:' + frac + ')?\\s*"$'));
      if (!m || (m[1] == null && m[2] == null)) return null;
      inches = mixed(m[1], m[2], m[3]);
    } else {
      m = s.match(new RegExp('^(?:' + num + '(?![\\d/]))?\\s*(?:' + frac + ')?$'));
      if (!m || (m[1] == null && m[2] == null)) return null;
      feet = mixed(m[1], m[2], m[3]);
    }
    var total = feet + inches / 12;
    return isFinite(total) && total > 0 ? total : null;
  }

  /** 12.5417 -> 12'-6 1/2" (nearest half inch). */
  function formatFeetInches(ft) {
    if (!isFinite(ft)) return '';
    var sign = ft < 0 ? '-' : '';
    var halves = Math.round(Math.abs(ft) * 24);
    var f = Math.floor(halves / 24), rem = halves - f * 24;
    var whole = Math.floor(rem / 2), half = rem % 2;
    return sign + f + "'-" + whole + (half ? ' 1/2' : '') + '"';
  }

  /* ---------- scale notes ---------- */

  var RATIO_SCALES = [1, 2, 5, 10, 20, 25, 40, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1250, 2000, 2500, 5000];

  var STANDARD_IN = [1 / 32, 1 / 16, 3 / 32, 1 / 8, 3 / 16, 1 / 4, 3 / 8, 1 / 2, 3 / 4, 1, 1.5, 3];
  function isStandard(v) { return STANDARD_IN.some(function (x) { return Math.abs(x - v) < 1e-6; }); }

  function mixedNumber(str) {
    var m = String(str).trim().match(/^(?:(\d+(?:\.\d+)?)(?![\d/]))?\s*(?:(\d+)\s*\/\s*(\d+))?$/);
    if (!m || (m[1] == null && m[2] == null)) return NaN;
    var v = m[1] ? parseFloat(m[1]) : 0;
    if (m[2] && +m[3]) v += (+m[2]) / (+m[3]);
    return v;
  }

  /** Find scale notes in lines of drawing text. upp = real feet per PDF point (1/72 inch of paper). */
  /**
   * The scale notes on a sheet with where they stand: a sheet often holds a plan at one scale and an enlarged plan or
   * details at another, each with its scale under its own title. lines: positioned text lines (groupLinesPos).
   * Returns [{ text, upp, x, y }] (y = the note's baseline), one per note that gives a usable scale.
   */
  function scaleViews(lines) {
    var out = [];
    (lines || []).forEach(function (l) {
      if (!l || !l.text || l.text.length > 80) return;
      parseScaleNotes([l.text]).forEach(function (hit) { if (hit.upp) out.push({ text: hit.text, upp: hit.upp, x: l.x, y: l.y }); });
    });
    return out;
  }
  /**
   * Which view's scale note governs a point. A view's title and scale sit under it, at its left: the note taken is
   * the nearest one below the point, and among notes at much the same height, the one that starts nearest to the
   * point's left. Returns that note, or null when no note lies below the point.
   */
  function viewScaleAt(views, x, y) {
    var below = (views || []).filter(function (v) { return v.y >= y; });
    if (!below.length) return null;
    var dy = Math.min.apply(null, below.map(function (v) { return v.y - y; })), band = below.filter(function (v) { return v.y - y <= dy + 60; });
    var left = band.filter(function (v) { return v.x <= x + 20; });
    if (left.length) return left.sort(function (p, q) { return q.x - p.x; })[0];
    return band.sort(function (p, q) { return Math.abs(p.x - x) - Math.abs(q.x - x); })[0];
  }
  /**
   * A point's view, when that view is drawn at a scale other than the one the sheet is set to (2 % or more apart).
   * Returns { note, upp, times } (times = how many times too large or small an area measured at the sheet's scale
   * would be) or null. A measurement there at the sheet's scale is wrong by the square of the ratio.
   */
  function otherScaleAt(views, x, y, upp) {
    if (!upp || !views || views.length < 2) return null;
    var v = viewScaleAt(views, x, y);
    if (!v || Math.abs(v.upp - upp) <= 0.02 * upp) return null;
    if (!views.some(function (q) { return Math.abs(q.upp - upp) <= 0.02 * upp; })) return null;   // the sheet's own scale is not one of its notes: no telling
    return { note: v.text, upp: v.upp, times: Math.round((upp / v.upp) * (upp / v.upp) * 100) / 100 };
  }
  function parseScaleNotes(lines) {
    var hits = [];
    for (var i = 0; i < lines.length; i++) {
      var raw = cleanQuotes(lines[i]).replace(/\s+/g, ' ').trim();
      if (!raw || raw.length > 400) continue;
      var m;
      // 1/4" = 1'-0"   3/16"=1'-0"   1" = 20'   1 IN = 40 FT
      var arch = /(\d+\s+\d+\s*\/\s*\d+|\d+\s*\/\s*\d+|\d+(?:\.\d+)?)\s*(?:"|in\.?|inch(?:es)?)\s*=\s*(\d+(?:\.\d+)?)\s*(?:'|ft\.?|feet|foot)\s*-?\s*(?:(\d+(?:\.\d+)?)\s*(?:"|in\.?)?)?/gi;
      while ((m = arch.exec(raw))) {
        var paperStr = m[1].replace(/\s*\/\s*/, '/'), shown = m[0].trim();
        var paperIn = mixedNumber(paperStr);
        var realFt = parseFloat(m[2]) + (m[3] && !/^0\d$/.test(m[3]) ? parseFloat(m[3]) / 12 : 0);   // 1'-01" is 1'-0" lettered over itself: no scale has an odd inch written 01
        // "1 1/8" = 1'-0"" is usually a view number followed by 1/8": prefer the fraction when it is a standard scale
        if (/^0\s+\d/.test(paperStr)) { paperStr = paperStr.replace(/^0\s+/, ''); shown = shown.replace(/^0\s+/, ''); }   // the 0 of a graphic scale beside its note
        var lone = paperStr.match(/^\d+\s+(\d+\/\d+)$/);
        if (lone && !isStandard(paperIn) && isStandard(mixedNumber(lone[1]))) {
          paperIn = mixedNumber(lone[1]);
          shown = shown.replace(/^\d+\s+/, '');
        }
        if (paperIn > 0 && realFt > 0 && realFt / paperIn <= 2000) {
          hits.push({ text: shown, upp: realFt / (paperIn * 72), kind: 'imperial', line: i });
        }
      }
      // a scan often loses the foot mark: 1/4" = 1-0". Accepted only for a standard fraction, and only when no clean note was found on the line
      if (!hits.some(function (h) { return h.line === i; })) {
        var lost = /(\d+\s*\/\s*\d+)\s*"\s*=\s*(\d{1,2})\s*-\s*(\d{1,2})(?:\s*")?(?![\d'\/])/g;
        while ((m = lost.exec(raw))) {
          var pIn = mixedNumber(m[1].replace(/\s*\/\s*/, '/')), rFt = parseFloat(m[2]) + parseFloat(m[3]) / 12;
          if (isStandard(pIn) && rFt > 0 && parseFloat(m[3]) < 12) hits.push({ text: m[1].replace(/\s/g, '') + '" = ' + m[2] + "'-" + m[3] + '"', upp: rFt / (pIn * 72), kind: 'imperial', repaired: true });
        }
      }
      // 1:100 style ratios, only for common drawing scales and only near the word "scale" or alone on the line
      var ratio = /\b1\s*:\s*(\d{1,4})\b/g;
      while ((m = ratio.exec(raw))) {
        var n = parseInt(m[1], 10);
        var near = /scale/i.test(raw) || raw.replace(m[0], '').trim().length < 3;
        if (RATIO_SCALES.indexOf(n) >= 0 && near) hits.push({ text: '1:' + n, upp: n / 864, kind: 'ratio' });
      }
      if (/\b(n\.?\s?t\.?\s?s\.?|not to scale)\b/i.test(raw) && /scale|n\.?t\.?s/i.test(raw)) {
        hits.push({ text: 'NTS', upp: null, kind: 'nts' });
      }
    }
    return hits;
  }

  /** Group hits by value. Returns the most frequent first; mixed = more than one scale on the sheet. */
  function rankScales(hits) {
    var groups = [];
    hits.forEach(function (h) {
      if (h.upp == null) return;
      var g = groups.find(function (x) { return Math.abs(x.upp - h.upp) / h.upp < 0.002; });
      if (g) g.count++;
      else groups.push({ upp: h.upp, text: h.text, kind: h.kind, count: 1 });
    });
    groups.sort(function (a, b) { return b.count - a.count; });
    return { options: groups, mixed: groups.length > 1, nts: hits.some(function (h) { return h.kind === 'nts'; }) };
  }

  /**
   * A sheet's scale choices from its text: its notes, ranked, then checked against the sheet's own stations, offsets
   * or graphic bar. A set printed at half size carries the full-size note; the size it is really printed at is then
   * the first choice and the note stays second. Returns { options, mixed, nts, check }.
   */
  function readScales(texts) { return plans().withCheck(rankScales(parseScaleNotes(groupLines(texts))), texts); }

  /** Join positioned text items into reading lines with their boxes. items: {str, x, y, w, h}, y at the baseline. */
  function groupLinesPos(items, gapH) {
    gapH = gapH || 12;                                      // how far apart, in text heights, two runs on one baseline may be and still be one line
    var rows = items.filter(function (t) { return t.str && t.str.trim(); }).slice()
      .sort(function (a, b) { return a.y - b.y || a.x - b.x; });
    var lines = [], cur = null;
    rows.forEach(function (t) {
      var tol = Math.max(2, (t.h || 8) * 0.5);
      if (cur && Math.abs(t.y - cur.y) <= tol) cur.items.push(t);
      else { cur = { y: t.y, items: [t] }; lines.push(cur); }
    });
    var out = [];
    lines.forEach(function (ln) {
      ln.items.sort(function (a, b) { return a.x - b.x; });
      var cur = null, lastEnd = null, lastH = null;
      ln.items.forEach(function (t) {
        // text far along the same baseline belongs to another note or view, not to this line; so does lettering of
        // quite another size: a big view number in front of 1/2" = 1'-0" does not make it 1 1/2"
        var tall = Math.max(t.h || 8, lastH || 8), low = Math.min(t.h || 8, lastH || 8);
        if (cur && (t.x - lastEnd > (t.h || 8) * gapH || (tall >= 12 && tall >= 1.9 * low))) { out.push(cur); cur = null; }
        lastH = t.h;
        if (!cur) cur = { text: '', x: t.x, y: ln.y, w: 0, h: t.h || 8 };
        else if (t.x - lastEnd > (t.h || 8) * 0.2 && !/\s$/.test(cur.text)) cur.text += ' ';
        cur.text += t.str;
        lastEnd = t.x + (t.w || 0);
        cur.w = lastEnd - cur.x; if ((t.h || 0) > cur.h) cur.h = t.h;
      });
      if (cur) out.push(cur);
    });
    return out;
  }
  function groupLines(items) { return groupLinesPos(items).map(function (l) { return l.text; }); }

  var DISCIPLINES = [
    ['FP', 'Fire protection'], ['FA', 'Fire alarm'], ['ID', 'Interiors'], ['AD', 'Demolition'],
    ['G', 'General'], ['C', 'Civil'], ['L', 'Landscape'], ['S', 'Structural'], ['A', 'Architectural'],
    ['I', 'Interiors'], ['Q', 'Equipment'], ['F', 'Fire protection'], ['P', 'Plumbing'],
    ['M', 'Mechanical'], ['E', 'Electrical'], ['T', 'Telecom'], ['D', 'Demolition'], ['H', 'Hazmat']
  ];
  function disciplineOf(label) {
    var s = String(label || '').toUpperCase();
    for (var i = 0; i < DISCIPLINES.length; i++) if (s.indexOf(DISCIPLINES[i][0]) === 0) return DISCIPLINES[i][1];
    return '';
  }

  /** Sheet number from the title block: the largest label-shaped text in the bottom-right corner. */
  function guessSheetNumber(items, W, H) {
    // 1-FP-101: a building or volume number may lead the sheet's own
    var shape = /^(?:\d{1,2}-(?=[A-Z]{1,3}-?\d{3}))?(?:[A-Z]{1,3}\d{0,2}[-. ]?|[A-Z]-[A-Z]{2})\d{1,3}(?:\.\d{1,2})?[A-Z]?$/;
    function best(filter) {
      var pick = null;
      items.forEach(function (t) {
        var s = (t.str || '').trim().toUpperCase();
        if (!shape.test(s) || !filter(t)) return;
        if (!pick || (t.h || 0) > (pick.h || 0)) pick = { str: s, h: t.h || 0 };
      });
      return pick ? pick.str : '';
    }
    return plans().roadSheetNumber(items, W, H) || best(function (t) { return t.x > W * 0.62 && t.y > H * 0.72; }) ||
           best(function (t) { return t.x > W * 0.8 || t.y > H * 0.85; });
  }

  /* ---------- polygon math ---------- */

  function signedArea(pts) {
    var a = 0;
    for (var i = 0, n = pts.length; i < n; i++) {
      var p = pts[i], q = pts[(i + 1) % n];
      a += p[0] * q[1] - q[0] * p[1];
    }
    return a / 2;
  }
  function polyArea(pts) { return pts.length < 3 ? 0 : Math.abs(signedArea(pts)); }
  function pathLength(pts, closed) {
    var len = 0;
    for (var i = 1; i < pts.length; i++) len += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    if (closed && pts.length > 2) len += Math.hypot(pts[0][0] - pts[pts.length - 1][0], pts[0][1] - pts[pts.length - 1][1]);
    return len;
  }
  function centroid(pts) {
    var a = signedArea(pts);
    if (Math.abs(a) < 1e-9) {
      var sx = 0, sy = 0;
      pts.forEach(function (p) { sx += p[0]; sy += p[1]; });
      return [sx / pts.length, sy / pts.length];
    }
    var cx = 0, cy = 0;
    for (var i = 0, n = pts.length; i < n; i++) {
      var p = pts[i], q = pts[(i + 1) % n], f = p[0] * q[1] - q[0] * p[1];
      cx += (p[0] + q[0]) * f; cy += (p[1] + q[1]) * f;
    }
    return [cx / (6 * a), cy / (6 * a)];
  }
  function pointInPoly(x, y, pts) {
    var inside = false;
    for (var i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      var xi = pts[i][0], yi = pts[i][1], xj = pts[j][0], yj = pts[j][1];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }
  function distToSegment(px, py, ax, ay, bx, by) {
    var dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
    var t = l2 ? ((px - ax) * dx + (py - ay) * dy) / l2 : 0;
    t = Math.max(0, Math.min(1, t));
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }

  function dpRange(pts, i0, i1, eps, keep) {
    var stack = [[i0, i1]];
    while (stack.length) {
      var r = stack.pop(), a = r[0], b = r[1], worst = 0, idx = -1;
      for (var i = a + 1; i < b; i++) {
        var d = distToSegment(pts[i][0], pts[i][1], pts[a][0], pts[a][1], pts[b][0], pts[b][1]);
        if (d > worst) { worst = d; idx = i; }
      }
      if (idx >= 0 && worst > eps) { keep[idx] = 1; stack.push([a, idx], [idx, b]); }
    }
  }
  /** Douglas-Peucker. For a closed ring the two anchors are the farthest-apart pair found in two sweeps. */
  function simplify(pts, eps, closed) {
    var n = pts.length;
    if (n < 3) return pts.slice();
    if (!closed) {
      var keepOpen = new Uint8Array(n); keepOpen[0] = keepOpen[n - 1] = 1;
      dpRange(pts, 0, n - 1, eps, keepOpen);
      return pts.filter(function (_, i) { return keepOpen[i]; });
    }
    function farthest(from) {
      var best = 0, at = 0;
      for (var i = 0; i < n; i++) {
        var d = Math.hypot(pts[i][0] - pts[from][0], pts[i][1] - pts[from][1]);
        if (d > best) { best = d; at = i; }
      }
      return at;
    }
    var a = farthest(0), b = farthest(a);
    if (a > b) { var t = a; a = b; b = t; }
    var ring = pts.slice(a).concat(pts.slice(0, a));          // starts at a
    var mid = b - a;
    ring.push(ring[0]);
    var keep = new Uint8Array(ring.length); keep[0] = keep[mid] = keep[ring.length - 1] = 1;
    dpRange(ring, 0, mid, eps, keep);
    dpRange(ring, mid, ring.length - 1, eps, keep);
    var out = [];
    for (var i = 0; i < ring.length - 1; i++) if (keep[i]) out.push(ring[i]);
    return out;
  }

  /** Drop vertices that sit on the straight line between their neighbours. */
  function dropCollinear(pts, tol) {
    var out = pts.slice(), changed = true;
    while (changed && out.length > 3) {
      changed = false;
      for (var i = 0; i < out.length && out.length > 3; i++) {
        var a = out[(i - 1 + out.length) % out.length], b = out[i], c = out[(i + 1) % out.length];
        if (distToSegment(b[0], b[1], a[0], a[1], c[0], c[1]) <= tol) { out.splice(i, 1); i--; changed = true; }
      }
    }
    return out;
  }

  /* ---------- raster: ink mask, flood, distance, contour ---------- */

  /** RGBA pixels -> 1 where the pixel is darker than the threshold. */
  function inkMask(rgba, W, H, threshold) {
    var out = new Uint8Array(W * H), thr = threshold == null ? 150 : threshold;
    for (var i = 0, j = 0; i < out.length; i++, j += 4) {
      var a = rgba[j + 3];
      var lum = (rgba[j] * 77 + rgba[j + 1] * 150 + rgba[j + 2] * 29) >> 8;
      if (a < 255) lum = (lum * a + 255 * (255 - a)) / 255;
      out[i] = lum < thr ? 1 : 0;
    }
    return out;
  }

  /** RGBA pixels -> luminance 0..255 over white paper. */
  function lumMap(rgba, W, H) {
    var out = new Uint8Array(W * H);
    for (var i = 0, j = 0; i < out.length; i++, j += 4) {
      var a = rgba[j + 3], lum = (rgba[j] * 77 + rgba[j + 1] * 150 + rgba[j + 2] * 29) >> 8;
      out[i] = a < 255 ? (lum * a + 255 * (255 - a)) / 255 : lum;
    }
    return out;
  }

  /**
   * Remove ink thinner than k pixels (a k x k opening), keeping heavier linework. k = 2 removes strokes one
   * pixel thick. Callers pass k from the render scale so that "hairline" means the same paper thickness on every sheet.
   */
  function dropHairlines(ink, W, H, k) {
    k = Math.max(2, k | 0 || 2);
    var core = new Uint8Array(W * H), out = new Uint8Array(W * H), x, y, i, dx, dy, all;
    for (y = 0; y <= H - k; y++) for (x = 0; x <= W - k; x++) {
      i = y * W + x;
      if (!ink[i]) continue;
      all = 1;
      for (dy = 0; dy < k && all; dy++) for (dx = 0; dx < k; dx++) if (!ink[i + dy * W + dx]) { all = 0; break; }
      if (all) core[i] = 1;
    }
    for (y = 0; y <= H - k; y++) for (x = 0; x <= W - k; x++) {
      i = y * W + x;
      if (core[i]) for (dy = 0; dy < k; dy++) for (dx = 0; dx < k; dx++) out[i + dy * W + dx] = 1;
    }
    return out;
  }

  /** Scanline flood over pixels where blocked[i] === 0. 4-connected. */
  function flood(blocked, W, H, sx, sy) {
    var region = new Uint8Array(W * H);
    var res = { region: region, count: 0, minX: sx, maxX: sx, minY: sy, maxY: sy, touchesBorder: false };
    if (sx < 0 || sy < 0 || sx >= W || sy >= H || blocked[sy * W + sx]) return res;
    var stack = new Int32Array(1 << 16), sp = 0;
    function push(v) {
      if (sp >= stack.length) { var bigger = new Int32Array(stack.length * 2); bigger.set(stack); stack = bigger; }
      stack[sp++] = v;
    }
    push(sy * W + sx);
    while (sp) {
      var p = stack[--sp];
      if (region[p] || blocked[p]) continue;
      var y = (p / W) | 0, x0 = p - y * W, x1 = x0, row = y * W;
      while (x0 > 0 && !blocked[row + x0 - 1] && !region[row + x0 - 1]) x0--;
      while (x1 < W - 1 && !blocked[row + x1 + 1] && !region[row + x1 + 1]) x1++;
      for (var x = x0; x <= x1; x++) region[row + x] = 1;
      res.count += x1 - x0 + 1;
      if (x0 < res.minX) res.minX = x0;
      if (x1 > res.maxX) res.maxX = x1;
      if (y < res.minY) res.minY = y;
      if (y > res.maxY) res.maxY = y;
      if (x0 === 0 || x1 === W - 1 || y === 0 || y === H - 1) res.touchesBorder = true;
      for (var dy = -1; dy <= 1; dy += 2) {
        var ny = y + dy;
        if (ny < 0 || ny >= H) continue;
        var nrow = ny * W, open = false;
        for (x = x0; x <= x1; x++) {
          var free = !blocked[nrow + x] && !region[nrow + x];
          if (free && !open) { push(nrow + x); open = true; }
          else if (!free) open = false;
        }
      }
    }
    return res;
  }

  /** 3-4 chamfer distance to the nearest set pixel, in thirds of a pixel, capped. */
  function chamfer(src, W, H, cap) {
    var INF = 65535, d = new Uint16Array(W * H), x, y, i, v;
    var limit = Math.min(INF - 8, cap || 60000);
    for (i = 0; i < d.length; i++) d[i] = src[i] ? 0 : limit;
    for (y = 0; y < H; y++) for (x = 0; x < W; x++) {
      i = y * W + x; v = d[i];
      if (!v) continue;
      if (x > 0 && d[i - 1] + 3 < v) v = d[i - 1] + 3;
      if (y > 0) {
        if (d[i - W] + 3 < v) v = d[i - W] + 3;
        if (x > 0 && d[i - W - 1] + 4 < v) v = d[i - W - 1] + 4;
        if (x < W - 1 && d[i - W + 1] + 4 < v) v = d[i - W + 1] + 4;
      }
      d[i] = v;
    }
    for (y = H - 1; y >= 0; y--) for (x = W - 1; x >= 0; x--) {
      i = y * W + x; v = d[i];
      if (!v) continue;
      if (x < W - 1 && d[i + 1] + 3 < v) v = d[i + 1] + 3;
      if (y < H - 1) {
        if (d[i + W] + 3 < v) v = d[i + W] + 3;
        if (x < W - 1 && d[i + W + 1] + 4 < v) v = d[i + W + 1] + 4;
        if (x > 0 && d[i + W - 1] + 4 < v) v = d[i + W - 1] + 4;
      }
      d[i] = v;
    }
    return d;
  }

  /** Outer boundary of a 4-connected region, following pixel edges with the region on the right. */
  function traceOuter(region, W, H, bounds) {
    var sx = -1, sy = -1, x, y;
    var y0 = bounds ? bounds.minY : 0, y1 = bounds ? bounds.maxY : H - 1;
    var x0 = bounds ? bounds.minX : 0, x1 = bounds ? bounds.maxX : W - 1;
    for (y = y0; y <= y1 && sx < 0; y++) for (x = x0; x <= x1; x++) if (region[y * W + x]) { sx = x; sy = y; break; }
    if (sx < 0) return [];
    function inside(px, py) { return px >= 0 && py >= 0 && px < W && py < H && region[py * W + px] === 1; }
    var DX = [1, 0, -1, 0], DY = [0, 1, 0, -1];
    var cx = sx, cy = sy, dir = 0, pts = [[cx, cy]], guard = 8 * (W + H) + 4 * W * H, first = true;
    while (guard-- > 0) {
      var R, L;
      if (dir === 0) { R = inside(cx, cy); L = inside(cx, cy - 1); }
      else if (dir === 1) { R = inside(cx - 1, cy); L = inside(cx, cy); }
      else if (dir === 2) { R = inside(cx - 1, cy - 1); L = inside(cx - 1, cy); }
      else { R = inside(cx, cy - 1); L = inside(cx - 1, cy - 1); }
      var nd = dir;
      if (!R) nd = (dir + 1) & 3; else if (L) nd = (dir + 3) & 3;
      if (!first && cx === sx && cy === sy && nd === 0) break;   // back at the start, heading out the same way
      if (nd !== dir) { pts.push([cx, cy]); dir = nd; }
      first = false;
      cx += DX[dir]; cy += DY[dir];
    }
    return pts;
  }

  /**
   * Door swings and open doorways leave a bump on a traced room: the outline leaves a straight wall
   * line, wanders through the opening or around the door leaf and arc, and comes back to the same
   * line. Replace such a detour with the straight chord. A square recess (column, alcove) has only
   * right-angle segments and is kept.
   */
  /**
   * A room parted from its neighbour at a doorway is cut in the middle of the wall, which leaves a square step, half a
   * wall deep and a door wide, sticking out of the room at each doorway. Take those steps off so the outline runs
   * straight along the wall face. Only a step outward, no deeper than maxDepth and no longer than maxSpan, is removed.
   */
  function dropDoorSteps(poly, maxSpan, maxDepth) {
    var pts = poly.slice(), changed = true, rounds = 0;
    while (changed && rounds++ < 20 && pts.length > 5) {
      changed = false;
      for (var i = 0, n = pts.length; i < n; i++) {
        var A = pts[i], B = pts[(i + 1) % n], Cc = pts[(i + 2) % n], D = pts[(i + 3) % n];
        var ab = [B[0] - A[0], B[1] - A[1]], bc = [Cc[0] - B[0], Cc[1] - B[1]], cd = [D[0] - Cc[0], D[1] - Cc[1]];
        var lab = Math.hypot(ab[0], ab[1]), lbc = Math.hypot(bc[0], bc[1]), lcd = Math.hypot(cd[0], cd[1]);
        if (lab < 0.5 || lcd < 0.5 || lab > maxDepth || lcd > maxDepth || lbc > maxSpan || lbc < 2 * Math.max(lab, lcd) || Math.abs(lab - lcd) > 2.5) continue;
        var sq = 0.25;                                                   // how far from square a corner may be (sine)
        if (Math.abs(ab[0] * bc[0] + ab[1] * bc[1]) > sq * lab * lbc || Math.abs(cd[0] * bc[0] + cd[1] * bc[1]) > sq * lcd * lbc || ab[0] * cd[0] + ab[1] * cd[1] > -0.9 * lab * lcd) continue;
        var rest = pts.filter(function (_, k) { return k !== (i + 1) % n && k !== (i + 2) % n; });
        if (polyArea(rest) >= polyArea(pts)) continue;                   // a step into the room is a real jog in the wall: kept
        pts = rest; changed = true; break;
      }
    }
    return pts;
  }
  function straightenOpenings(poly, maxSpan, lineTol) {
    var pts = poly.slice(), tol = lineTol || 2.5, changed = true, rounds = 0;
    while (changed && rounds++ < 40 && pts.length > 4) {
      changed = false;
      var n = pts.length;
      outer:
      for (var i = 0; i < n; i++) {
        var A = pts[i], prev = pts[(i - 1 + n) % n];
        for (var k = Math.min(n - 2, 18); k >= 3; k--) {
          var j = (i + k) % n, B = pts[j], next = pts[(j + 1) % n];
          var cx = B[0] - A[0], cy = B[1] - A[1], clen = Math.hypot(cx, cy);
          if (clen < 3 || clen > maxSpan) continue;
          var ux = cx / clen, uy = cy / clen;
          // the runs before A and after B must lie on the chord's line and point outward
          var pa = (prev[0] - A[0]) * ux + (prev[1] - A[1]) * uy;
          var pd = Math.abs((prev[0] - A[0]) * -uy + (prev[1] - A[1]) * ux);
          var na = (next[0] - B[0]) * ux + (next[1] - B[1]) * uy;
          var nd = Math.abs((next[0] - B[0]) * -uy + (next[1] - B[1]) * ux);
          if (pa > -2 || na < 2 || pd > tol || nd > tol) continue;
          var oblique = false, ok = true, deep = 0;
          for (var s = 0; s < k; s++) {
            var P = pts[(i + s) % n], Q = pts[(i + s + 1) % n];
            if (s > 0) {
              var along = (P[0] - A[0]) * ux + (P[1] - A[1]) * uy;
              var off = Math.abs((P[0] - A[0]) * -uy + (P[1] - A[1]) * ux);
              if (off > maxSpan || along < -maxSpan * 0.6 || along > clen + maxSpan * 0.6) { ok = false; break; }
              if (off > deep) deep = off;
            }
            var sl = Math.hypot(Q[0] - P[0], Q[1] - P[1]);
            if (sl >= 3) {
              var cos = Math.abs(((Q[0] - P[0]) * ux + (Q[1] - P[1]) * uy) / sl);
              if (cos > 0.2 && cos < 0.98) oblique = true;
            }
          }
          if (!ok || !oblique || deep < 3) continue;
          var removeFrom = (i + 1) % n, cut = k - 1, next2 = [];
          for (var q = 0; q < n; q++) {
            var rel = (q - removeFrom + n) % n;
            if (rel >= cut) next2.push(pts[q]);
          }
          pts = next2; changed = true;
          break outer;
        }
      }
    }
    return pts;
  }

  function nearestFree(blocked, W, H, sx, sy, reach) {
    if (sx >= 0 && sy >= 0 && sx < W && sy < H && !blocked[sy * W + sx]) return [sx, sy];
    for (var r = 1; r <= reach; r++) {
      for (var dy = -r; dy <= r; dy++) for (var dx = -r; dx <= r; dx++) {
        if (Math.max(Math.abs(dx), Math.abs(dy)) !== r) continue;
        var x = sx + dx, y = sy + dy;
        if (x >= 0 && y >= 0 && x < W && y < H && !blocked[y * W + x]) return [x, y];
      }
    }
    return null;
  }

  function recount(res, W, x0, y0, x1, y1) {
    var n = 0, minX = x1, maxX = x0, minY = y1, maxY = y0;
    for (var y = y0; y <= y1; y++) for (var x = x0; x <= x1; x++) if (res.region[y * W + x]) {
      n++; if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y;
    }
    res.count = n; res.minX = minX; res.maxX = maxX; res.minY = minY; res.maxY = maxY;
    return res;
  }
  /** Absorb hairline stubs that poke into a region (dimension ticks, dash ends): close it by r pixels. */
  function closeRegion(res, W, H, r) {
    var x0 = Math.max(0, res.minX - r - 2), y0 = Math.max(0, res.minY - r - 2), x1 = Math.min(W - 1, res.maxX + r + 2), y1 = Math.min(H - 1, res.maxY + r + 2);
    var w = x1 - x0 + 1, h = y1 - y0 + 1, sub = new Uint8Array(w * h), x, y;
    for (y = 0; y < h; y++) for (x = 0; x < w; x++) sub[y * w + x] = res.region[(y + y0) * W + x + x0];
    // square (not round) growth and shrink, so right-angle corners come back exactly as they were
    function pass(src, horizontal, grow) {
      var dst = new Uint8Array(w * h), n = horizontal ? w : h, m = horizontal ? h : w;
      for (var j = 0; j < m; j++) {
        var run = 0, i, idx;
        // count of "hit" cells in the sliding window of width 2r+1; hit = set (grow) or clear (shrink)
        for (i = -r; i < n + r; i++) {
          var enter = i + r, leave = i - r - 1;
          if (enter < n) { idx = horizontal ? j * w + enter : enter * w + j; if (grow ? src[idx] : !src[idx]) run++; }
          else if (!grow) run++;                                   // outside the window counts as clear when shrinking
          if (leave >= 0) { idx = horizontal ? j * w + leave : leave * w + j; if (grow ? src[idx] : !src[idx]) run--; }
          else if (!grow && leave >= -r - 1 && i >= 0) { /* cells before the start were never counted */ }
          if (i >= 0 && i < n) { idx = horizontal ? j * w + i : i * w + j; dst[idx] = grow ? (run > 0 ? 1 : 0) : (run > 0 ? 0 : 1); }
        }
      }
      return dst;
    }
    var closed = pass(pass(pass(pass(sub, true, true), false, true), true, false), false, false);
    for (y = 0; y < h; y++) for (x = 0; x < w; x++) if (closed[y * w + x]) res.region[(y + y0) * W + x + x0] = 1;
    return recount(res, W, x0, y0, x1, y1);
  }
  /**
   * Move the outline from the face of its boundary lines to their centre: each boundary ink pixel goes to
   * whichever open space it is nearer, this region or the space on the other side.
   */
  function growToCentre(res, ink, W, H, maxT, pocket) {
    var x0 = Math.max(0, res.minX - maxT - 2), y0 = Math.max(0, res.minY - maxT - 2), x1 = Math.min(W - 1, res.maxX + maxT + 2), y1 = Math.min(H - 1, res.maxY + maxT + 2);
    var w = x1 - x0 + 1, h = y1 - y0 + 1, mine = new Uint8Array(w * h), other = new Uint8Array(w * h), inkSub = new Uint8Array(w * h), x, y, g, i, cap = 3 * maxT + 12;
    for (y = 0; y < h; y++) for (x = 0; x < w; x++) { g = (y + y0) * W + x + x0; i = y * w + x; inkSub[i] = ink[g]; mine[i] = res.region[g]; }
    // open space on the far side counts only where it is wider than a pocket inside a wall (a window drawn hollow)
    var dI = chamfer(inkSub, w, h, 3 * pocket + 12);
    var stack = [];
    for (i = 0; i < w * h; i++) if (!mine[i] && !inkSub[i] && dI[i] >= 3 * pocket) { other[i] = 1; stack.push(i); }
    // spread from those wide cores through the rest of the same open space, so its edge is measured from the line itself
    while (stack.length) {
      i = stack.pop(); x = i % w; y = (i / w) | 0;
      if (x > 0 && !other[i - 1] && !mine[i - 1] && !inkSub[i - 1]) { other[i - 1] = 1; stack.push(i - 1); }
      if (x < w - 1 && !other[i + 1] && !mine[i + 1] && !inkSub[i + 1]) { other[i + 1] = 1; stack.push(i + 1); }
      if (y > 0 && !other[i - w] && !mine[i - w] && !inkSub[i - w]) { other[i - w] = 1; stack.push(i - w); }
      if (y < h - 1 && !other[i + w] && !mine[i + w] && !inkSub[i + w]) { other[i + w] = 1; stack.push(i + w); }
    }
    var dM = chamfer(mine, w, h, cap), dO = chamfer(other, w, h, cap);
    for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
      i = y * w + x;
      if (!mine[i] && !other[i] && dO[i] < cap && dM[i] <= dO[i] && dM[i] <= 3 * maxT) res.region[(y + y0) * W + x + x0] = 1;
    }
    return recount(res, W, x0, y0, x1, y1);
  }

  /* ---------- trade suites: what each trade derives from what was traced. Standard trade arithmetic, every figure stated. ---------- */
  /** A roof pitch as rise in 12 of run: "6/12", 6, "6:12", "1/4 per ft", "2%", "22.5 deg", "1:48", "1/4:12". Null if it does not read as one. */
  function parsePitch(p) {
    if (typeof p === 'number') return p >= 0 && p <= 48 ? p : null;
    var t = String(p == null ? '' : p).toLowerCase().replace(/[“”″]/g, '"').replace(/\s+/g, ' ').trim(); if (!t) return null;
    var num = function (v) { v = String(v).replace(/["']/g, '').trim(); var f = /^(\d+(?:\.\d+)?)\s*\/\s*(\d+(?:\.\d+)?)$/.exec(v), w = /^(\d+)[ -](\d+)\/(\d+)$/.exec(v); return w ? +w[1] + w[2] / w[3] : f ? f[1] / f[2] : /^\d+(?:\.\d+)?$/.test(v) ? +v : NaN; };
    var m, r = NaN;
    if ((m = /^([\d.]+)\s*(?:deg|degrees|°)/.exec(t))) r = 12 * Math.tan(+m[1] * Math.PI / 180);
    else if ((m = /^([\d.]+)\s*%/.exec(t))) r = 12 * m[1] / 100;
    else if ((m = /^(.+?)\s*(?:in\.?|inch(?:es)?)?\s*(?:per|\/)\s*(?:ft|foot)\b/.exec(t))) r = num(m[1]);
    else if ((m = /^(.+?)\s*(?::|\bin\b|\bon\b)\s*([\d.]+)$/.exec(t))) { var a = num(m[1]), b = +m[2]; r = b > 0 ? a * 12 / b : NaN; }
    else if ((m = /^([\d.]+)\s*\/\s*([\d.]+)$/.exec(t))) r = +m[2] === 12 ? +m[1] : m[1] / m[2];       // "6/12" is 6 in 12; "1/4" alone is a quarter inch per foot
    else r = num(t);
    return isFinite(r) && r >= 0 && r <= 48 ? r : null;
  }
  /** True length or area on a slope, per unit measured in plan. */
  function slopeFactor(rise) { return Math.sqrt(1 + (rise / 12) * (rise / 12)); }
  /** True length of a hip or valley per unit of its plan length (it runs at 45 degrees to the eaves between two planes of the same pitch). */
  function hipFactor(rise) { return Math.sqrt(1 + (rise / 12) * (rise / 12) / 2); }
  var up = function (v) { return Math.ceil(v - 1e-9); };
  /**
   * Roofing, one pitch. In: plan SF of the roof planes, plan LF of eaves, rakes, ridges, hips and valleys, the pitch.
   * Out: sloped SF and squares, true rake / hip / valley LF, drip edge, starter, ridge cap, underlayment, ice and water.
   * Waste: the figure given, or the usual allowance (10 %, 15 % with hips or valleys), marked as an allowance.
   */
  function tradeRoof(q) {
    var rise = parsePitch(q.pitch); if (rise == null) return { error: 'The pitch does not read as a slope. Give it as on the drawings: "6/12", "1/4 per ft", "2%", "22.5 deg".' };
    var n = q.buildings > 1 ? Math.round(q.buildings) : 1, sf = slopeFactor(rise), hf = hipFactor(rise), g = function (v) { return (v > 0 ? v : 0) * n; };
    var hips = g(q.hipLF) * hf, valleys = g(q.valleyLF) * hf, rakes = g(q.rakeLF) * sf, eaves = g(q.eaveLF), ridges = g(q.ridgeLF), sloped = g(q.planSF) * sf;
    var given = q.wastePct >= 0 && q.wastePct !== null && q.wastePct !== undefined, waste = given ? +q.wastePct : (hips + valleys > 0 ? 15 : 10);
    var iw = q.iceWater && (q.iceWater.eaveFt > 0 || q.iceWater.valleyFt > 0) ? eaves * (q.iceWater.eaveFt || 0) + valleys * (q.iceWater.valleyFt || 0) : null;
    return { rise: rise, pitch: (Math.round(rise * 100) / 100) + '/12', slopeFactor: sf, hipFactor: hf, buildings: n, planSF: g(q.planSF), slopedSF: sloped, squares: sloped / 100, wastePct: waste, wasteIsAllowance: !given,
      orderSquares: sloped / 100 * (1 + waste / 100), eaveLF: eaves, rakeLF: rakes, ridgeLF: ridges, hipLF: hips, valleyLF: valleys, dripEdgeLF: eaves + rakes, starterLF: eaves, ridgeCapLF: ridges + hips,
      underlaymentSF: sloped, iceWaterSF: iw, lowSlope: rise < 2 };
  }
  /** Lay-in module sizes in feet: [tile width, tile length]. The mains run at the long dimension's spacing (4 ft, or 1200 mm). */
  var CEILING_MODULES = { '2x2': [2, 2], '2x4': [2, 4], '600x600': [600 / 304.8, 600 / 304.8], '600x1200': [600 / 304.8, 1200 / 304.8] };
  /**
   * Acoustical lay-in ceiling. In: the areas (SF and perimeter LF each), the module, hanger spacing along the mains.
   * Grid by the usual layout: mains at 4 ft, 4 ft cross tees at 2 ft, and for a 2x2 a 2 ft tee in each 2x4 opening.
   */
  function tradeCeiling(q) {
    var mod = CEILING_MODULES[String(q.module || '').toLowerCase().replace(/\s|'|"/g, '').replace('×', 'x')]; if (!mod) return { error: 'The module must be 2x2 or 2x4 (or 600x600, 600x1200 in millimetres), as the reflected ceiling plan\'s legend gives it.' };
    var sf = 0, perim = 0; (q.areas || []).forEach(function (a) { sf += a.sf > 0 ? a.sf : 0; perim += a.perimLF > 0 ? a.perimLF : 0; });
    var long = mod[1] > mod[0] ? mod[1] : mod[0] * 2, short = long / 2, waste = q.wastePct >= 0 && q.wastePct != null ? +q.wastePct : 10, piece = q.mainPieceFt > 0 ? q.mainPieceFt : 12;
    var mainLF = sf / long, longTees = sf / (long * short), shortTees = mod[1] === mod[0] ? sf / (long * short) : 0, tiles = sf / (mod[0] * mod[1]);
    return { module: q.module, sf: sf, tiles: up(tiles), wastePct: waste, wasteIsAllowance: !(q.wastePct >= 0 && q.wastePct != null), tilesWithWaste: up(tiles * (1 + waste / 100)), mainLF: mainLF, mainPieces: up(mainLF / piece), mainPieceFt: piece,
      longTees: up(longTees), longTeeFt: long, shortTees: up(shortTees), shortTeeFt: short, hangers: q.hangerSpacingFt > 0 ? up(mainLF / q.hangerSpacingFt) : null, hangerSpacingFt: q.hangerSpacingFt || null,
      wallAngleLF: perim, wallAnglePieces: up(perim / piece),
      // per SF of ceiling, for supporting-material rows
      perSF: { tiles: 1 / (mod[0] * mod[1]), mainLF: 1 / long, longTees: 1 / (long * short), shortTees: mod[1] === mod[0] ? 1 / (long * short) : 0, hangers: q.hangerSpacingFt > 0 ? 1 / (long * q.hangerSpacingFt) : 0 } };
  }
  /**
   * Siding, from elevations. In: walls (SF and bottom-edge LF each), openings (width and height in feet, door or not),
   * corner LF, lap exposure and piece length. Doors are trimmed on three sides, windows on four.
   */
  function tradeSiding(q) {
    var gross = 0, starter = 0, open = 0, trim = 0;
    (q.walls || []).forEach(function (w) { gross += w.sf > 0 ? w.sf : 0; starter += w.bottomLF > 0 ? w.bottomLF : 0; });
    (q.openings || []).forEach(function (o) { if (!(o.w > 0 && o.h > 0)) return; open += o.w * o.h; trim += o.door ? o.w + 2 * o.h : 2 * (o.w + o.h); if (o.door) starter -= Math.min(starter, o.w); });
    var net = Math.max(0, gross - open), given = q.wastePct >= 0 && q.wastePct != null, waste = given ? +q.wastePct : 10;
    var pieces = q.exposureIn > 0 && q.pieceLengthFt > 0 ? up(net * (1 + waste / 100) / (q.exposureIn / 12 * q.pieceLengthFt)) : null;
    return { grossSF: gross, openingSF: open, netSF: net, squares: net / 100, wastePct: waste, wasteIsAllowance: !given, orderSquares: net / 100 * (1 + waste / 100), trimLF: trim, starterLF: Math.max(0, starter),
      outsideCornerLF: q.outsideCornerLF > 0 ? q.outsideCornerLF : 0, insideCornerLF: q.insideCornerLF > 0 ? q.insideCornerLF : 0, pieces: pieces };
  }
  /**
   * Soffit and fascia. In: eave LF and plan rake LF, the eave soffit depth (wall face to fascia), the rake soffit depth
   * and pitch if the rakes have soffit, outside corners. vent: {atticSF, ratio (150 or 300), intakeShare (0.5), nfaPerLF}.
   */
  function tradeSoffit(q) {
    if (!(q.overhangIn > 0)) return { error: 'The eave soffit depth is needed: wall face to fascia, from the wall section or eave detail.' };
    var rise = q.pitch == null || q.pitch === '' ? 0 : parsePitch(q.pitch); if (rise == null) return { error: 'The pitch does not read as a slope.' };
    var d = q.overhangIn / 12, eave = q.eaveLF > 0 ? q.eaveLF : 0, rake = (q.rakeLF > 0 ? q.rakeLF : 0) * slopeFactor(rise), corners = q.outsideCorners > 0 ? Math.round(q.outsideCorners) : 0;
    var eaveSF = eave * d, rakeSF = q.rakeOverhangIn > 0 ? rake * q.rakeOverhangIn / 12 : null, cornerSF = corners * d * d, given = q.wastePct >= 0 && q.wastePct != null, waste = given ? +q.wastePct : 10;
    var total = eaveSF + (rakeSF || 0) + cornerSF, v = q.vent, vent = null;
    if (v && v.atticSF > 0) { var need = v.atticSF * 144 / (v.ratio > 0 ? v.ratio : 150) * (v.intakeShare > 0 ? v.intakeShare : 0.5); vent = { atticSF: v.atticSF, ratio: v.ratio > 0 ? v.ratio : 150, intakeShare: v.intakeShare > 0 ? v.intakeShare : 0.5, intakeNFAsqIn: need, ventedLF: v.nfaPerLF > 0 ? need / v.nfaPerLF : null }; }
    return { eaveSoffitSF: eaveSF, rakeSoffitSF: rakeSF, cornerSF: cornerSF, soffitSF: total, wastePct: waste, wasteIsAllowance: !given, orderSF: total * (1 + waste / 100), fasciaLF: eave + rake, receiverLF: eave + (rakeSF == null ? 0 : rake), rakeTrueLF: rake, vent: vent };
  }
  /**
   * Storefront and curtain wall. In: frames (width and height in feet, bays across, rows up), the mullion face width.
   * Mullions are equal-spaced; jambs, head and sill count as members. Lite sizes are daylight openings, in inches.
   */
  function tradeGlazing(q) {
    var sl = (q.sightlineIn > 0 ? q.sightlineIn : 2) / 12, sides = q.sealantSides === 1 ? 1 : 2, tot = { frames: 0, frameSF: 0, lites: 0, glassSF: 0, vertLF: 0, horizLF: 0, sealantLF: 0 };
    var frames = (q.frames || []).filter(function (f) { return f.w > 0 && f.h > 0; }).map(function (f) {
      var bays = f.bays >= 1 ? Math.round(f.bays) : 1, rows = f.rows >= 1 ? Math.round(f.rows) : 1;
      var lw = Math.max(0, (f.w - (bays + 1) * sl) / bays), lh = Math.max(0, (f.h - (rows + 1) * sl) / rows);
      var r = { id: f.id, w: f.w, h: f.h, bays: bays, rows: rows, frameSF: f.w * f.h, lites: bays * rows, liteWIn: lw * 12, liteHIn: lh * 12, glassSF: bays * rows * lw * lh, vertLF: (bays + 1) * f.h, horizLF: (rows + 1) * f.w, sealantLF: 2 * (f.w + f.h) * sides };
      tot.frames++; ['frameSF', 'lites', 'glassSF', 'vertLF', 'horizLF', 'sealantLF'].forEach(function (k) { tot[k] += r[k]; });
      return r;
    });
    return { sightlineIn: sl * 12, sealantSides: sides, frames: frames, totals: tot };
  }
  /**
   * Plumbing. fixtures: {tag, counted, scheduleQty}: the plan count is carried, the schedule quantity only when nothing
   * was counted, and every difference is listed. pipes: {name, lf, hangerEveryFt, fittingsPct, insulated}.
   */
  function tradePlumbing(q) {
    var needs = [];
    var fixtures = (q.fixtures || []).map(function (f) {
      var counted = f.counted > 0 ? f.counted : 0, sched = f.scheduleQty >= 0 && f.scheduleQty != null ? +f.scheduleQty : null, carry = counted > 0 ? counted : (sched || 0);
      if (sched != null && counted > 0 && counted !== sched) needs.push(f.tag + ': ' + counted + ' counted on the plans, ' + sched + ' in the schedule. The plan count is carried.');
      else if (sched != null && !counted && sched > 0) needs.push(f.tag + ': none counted on the plans; the schedule\'s ' + sched + ' is carried. Check the plans.');
      else if (sched == null && counted > 0) needs.push(f.tag + ': ' + counted + ' counted, and no schedule quantity to check it against.');
      return { tag: f.tag, counted: counted, scheduleQty: sched, carry: carry, differs: sched != null && counted !== sched };
    });
    var pipes = (q.pipes || []).map(function (p) {
      var lf = p.lf > 0 ? p.lf : 0;
      if (!(p.hangerEveryFt > 0)) needs.push((p.name || 'pipe') + ': no hanger spacing given, so hangers are not figured. Take it from the spec.');
      return { name: p.name, lf: lf, hangers: p.hangerEveryFt > 0 ? up(lf / p.hangerEveryFt) + (lf > 0 ? 1 : 0) : null, hangerEveryFt: p.hangerEveryFt || null, fittingsPct: p.fittingsPct >= 0 && p.fittingsPct != null ? +p.fittingsPct : null, fittings: p.fittingsPer100 > 0 ? up(lf / 100 * p.fittingsPer100) : null, fittingsPer100: p.fittingsPer100 > 0 ? +p.fittingsPer100 : null, insulationLF: p.insulated ? lf : 0 };
    });
    return { fixtures: fixtures, pipes: pipes, needsYou: needs };
  }
  /**
   * Electrical. runs: {name, lf (conduit, rise and drop included), conductors, sets, slackPct}; devices: {name, count};
   * fixtures: {name, count, whipFt}. Couplings one per stick, straps at the support spacing plus one each run end.
   */
  function tradeElectrical(q) {
    var stick = q.couplingEveryFt > 0 ? q.couplingEveryFt : 10, strap = q.strapEveryFt > 0 ? q.strapEveryFt : 10, tot = { conduitLF: 0, wireLF: 0, couplings: 0, straps: 0, boxes: 0, plates: 0, whipLF: 0 };
    var runs = (q.runs || []).map(function (r) {
      var lf = r.lf > 0 ? r.lf : 0, cond = r.conductors >= 1 ? Math.round(r.conductors) : 3, sets = r.sets >= 1 ? Math.round(r.sets) : 1, slack = r.slackPct >= 0 && r.slackPct != null ? +r.slackPct : 10;
      var o = { name: r.name, conduitLF: lf, conductors: cond, sets: sets, slackPct: slack, wireLF: lf * cond * sets * (1 + slack / 100), couplings: lf > 0 ? Math.max(0, up(lf / stick) - 1) : 0, straps: lf > 0 ? up(lf / strap) + 1 : 0 };
      tot.conduitLF += lf; tot.wireLF += o.wireLF; tot.couplings += o.couplings; tot.straps += o.straps; return o;
    });
    var devices = (q.devices || []).map(function (d) { var n = d.count > 0 ? d.count : 0; tot.boxes += n; tot.plates += n; return { name: d.name, count: n, boxes: n, plates: n }; });
    var fixtures = (q.fixtures || []).map(function (f) { var n = f.count > 0 ? f.count : 0, w = f.whipFt > 0 ? f.whipFt : 6; tot.whipLF += n * w; return { name: f.name, count: n, whipFt: w, whipLF: n * w }; });
    return { couplingEveryFt: stick, strapEveryFt: strap, runs: runs, devices: devices, fixtures: fixtures, totals: tot };
  }
  /** The suites there are, what each figures and the item names it looks for by default. "finishes" and "doors" use the core tools. */
  var TRADE_SUITES = [
    { id: 'finishes', division: '09', name: 'Finishes', figures: 'flooring, base, transitions, wall finishes', tool: null, items: [] },
    { id: 'acoustical_ceilings', division: '09', name: 'Acoustical ceilings', figures: 'lay-in tiles, main runners, cross tees, hanger wires and wall angle from areas on the reflected ceiling plan', tool: 'ceiling_takeoff', items: ['ACT-1'] },
    { id: 'roofing', division: '07', name: 'Roofing', figures: 'sloped roof area and squares, true rake, hip and valley lengths, drip edge, starter, ridge cap, underlayment', tool: 'roof_takeoff', items: ['RF-FIELD', 'RF-EAVE', 'RF-RAKE', 'RF-RIDGE', 'RF-HIP', 'RF-VALLEY'] },
    { id: 'siding', division: '07', name: 'Siding', figures: 'net wall area and squares from elevations, opening trim, starter, corners, lap pieces', tool: 'siding_takeoff', items: ['SD-WALL', 'SD-OPEN', 'SD-OSC', 'SD-ISC'] },
    { id: 'soffit_fascia', division: '07', name: 'Soffit and fascia', figures: 'soffit area from eave and rake length times depth, fascia, wall receiver, attic intake vent area', tool: 'soffit_takeoff', items: ['RF-EAVE', 'RF-RAKE'] },
    { id: 'glazing', division: '08', name: 'Glazing', figures: 'storefront and curtain wall: frame area, lites, glass area, mullion length, perimeter sealant', tool: 'glazing_takeoff', items: ['GL-SF1'] },
    { id: 'concrete', division: '03', name: 'Concrete', figures: 'cast-in-place concrete by volume: slabs by thickness, footings by section, pads by size, in cubic yards with an over-order; edge forms, form area, bars by weight, vapour barrier', tool: 'concrete_takeoff', items: [] },
    { id: 'steel', division: '05', name: 'Structural steel', figures: 'steel by weight: each member\'s length or count times its weight per foot or each, in pounds and tons, with an allowance for connections', tool: 'steel_takeoff', items: [] },
    { id: 'doors', division: '08', name: 'Doors', figures: 'doors per type and size from the door schedule, matched to tags on the plans', tool: null, items: [] },
    { id: 'plumbing', division: '22', name: 'Plumbing', figures: 'fixture counts checked against the schedule, pipe length by system and size, hangers, fittings, insulation', tool: 'plumbing_rollup', items: [] },
    { id: 'electrical', division: '26', name: 'Electrical', figures: 'devices and fixtures counted, conduit with drops, wire by conductors, boxes, whips', tool: 'electrical_rollup', items: [] }
  ];
  /**
   * Supporting-material rows a suite writes on an item: the rows it wrote before are replaced, a person's own rows are
   * left alone. rows: [{name, factor (per unit of the item), cost?}]. Returns the item's new parts list.
   */
  function suiteParts(parts, suite, rows) {
    var keep = (parts || []).filter(function (p) { return p.suite !== suite; }), old = {};
    (parts || []).forEach(function (p) { if (p.suite === suite) old[p.name] = p; });
    return keep.concat(rows.filter(function (r) { return r.factor > 0; }).map(function (r, i) {
      var was = old[r.name]; return { id: was ? was.id : 's' + suite.slice(0, 3) + i + Math.random().toString(36).slice(2, 7), name: r.name, factor: r.factor, cost: was ? was.cost || 0 : (r.cost || 0), pack: was ? was.pack : undefined, suite: suite };
    }));
  }

  /**
   * Run a trade suite on a takeoff: gather what was traced under the named items (on sheets with a scale, pending and
   * approved alike), figure the trade's quantities, and say what applying it would write. a: the suite's inputs.
   * Returns {error} or {figures: [[label, value]], notes: [..], rows: [{condId, name, qty}] (supporting-material rows,
   * each at its exact quantity), sets: [{condId, field, value}], shapes: [{sheetId, item, kind, pts, derived, note}]}.
   */
  var FT_M = 0.3048, SF_M2 = 0.09290304;
  /**
   * A suite's arguments given in metric, as the feet and inches the arithmetic works in. Metric names: hangerSpacingM,
   * mainPieceM, pieceLengthM, couplingEveryM, strapEveryM (metres); sightlineMm, exposureMm, overhangMm, rakeOverhangMm
   * (millimetres); iceWater {eaveM, valleyM}; vent {atticM2, nfaMm2PerM}; a pipe's hangerEveryM; a fixture's whipM.
   * A value already given in feet or inches is left as it is.
   */
  function tradeMetricIn(a) {
    var o = {}, k; for (k in a) o[k] = a[k];
    var mv = function (obj, from, to, per) { if (obj[from] != null && obj[from] !== '' && isFinite(+obj[from])) obj[to] = +obj[from] / per; delete obj[from]; };
    [['hangerSpacingM', 'hangerSpacingFt'], ['mainPieceM', 'mainPieceFt'], ['pieceLengthM', 'pieceLengthFt'], ['couplingEveryM', 'couplingEveryFt'], ['strapEveryM', 'strapEveryFt']].forEach(function (x) { mv(o, x[0], x[1], FT_M); });
    [['sightlineMm', 'sightlineIn'], ['exposureMm', 'exposureIn'], ['overhangMm', 'overhangIn'], ['rakeOverhangMm', 'rakeOverhangIn']].forEach(function (x) { mv(o, x[0], x[1], 25.4); });
    if (o.iceWater) { o.iceWater = Object.assign({}, o.iceWater); mv(o.iceWater, 'eaveM', 'eaveFt', FT_M); mv(o.iceWater, 'valleyM', 'valleyFt', FT_M); }
    if (o.vent) { o.vent = Object.assign({}, o.vent); mv(o.vent, 'atticM2', 'atticSF', SF_M2); mv(o.vent, 'nfaMm2PerM', 'nfaPerLF', 645.16 / FT_M); }
    if (Array.isArray(o.pipes)) o.pipes = o.pipes.map(function (p) { p = Object.assign({}, p); mv(p, 'hangerEveryM', 'hangerEveryFt', FT_M); if (p.fittingsPer100M > 0) { p.fittingsPer100 = p.fittingsPer100M * FT_M; } delete p.fittingsPer100M; return p; });
    if (Array.isArray(o.fixtures)) o.fixtures = o.fixtures.map(function (p) { if (!p || typeof p !== 'object') return p; p = Object.assign({}, p); mv(p, 'whipM', 'whipFt', FT_M); return p; });
    return o;
  }
  /** A suite's rows in metric: a row named in LF or SF becomes metres or square metres, and a size in feet in its name becomes metres. */
  function tradeRowsMetric(rows) {
    return rows.map(function (x) { var name = x.name, qty = x.qty;
      if (/ \(LF[^)]*\)$/.test(name)) { name = name.replace(/ \(LF([^)]*)\)$/, function (m, rest) { return ' (m' + rest.replace(/ of pipe/, ' of pipe') + ')'; }); qty = qty * FT_M; }
      else if (/ \(SF\)$/.test(name)) { name = name.replace(/ \(SF\)$/, ' (m\u00b2)'); qty = qty * SF_M2; }
      name = name.replace(/(\d+(?:\.\d+)?) ft /g, function (m, v) { return (Math.round(v * FT_M * 100) / 100) + ' m '; });
      return Object.assign({}, x, { name: name, qty: qty }); });
  }
  function tradeRun(suite, a, project, uppOf) {
    a = a || {}; var M = a.units === 'metric'; if (M) a = tradeMetricIn(a);
    var conds = project.conditions || [], shapes = project.shapes || [], notes = [], rows = [], sets = [], derived = [];
    var find = function (name, kind) { var n = String(name || '').trim().toLowerCase(); return conds.filter(function (c) { return c.name.toLowerCase() === n && (!kind || c.kind === kind); })[0] || null; };
    var of = function (c, kind) { return !c ? [] : shapes.filter(function (s) { return s.condId === c.id && s.kind === (kind || c.kind) && uppOf(s.sheetId, s); }); };
    var sfOf = function (s) { var u = uppOf(s.sheetId, s); return polyArea(s.pts) * u * u; }, lfOf = function (s) { return pathLength(s.pts, !!s.closed) * uppOf(s.sheetId, s); };
    var plan = function (name) { return of(find(name, 'linear')).reduce(function (t, s) { return t + lfOf(s); }, 0); };
    var cnt = function (c) { return shapes.filter(function (s) { return s.condId === c.id && s.kind === 'count'; }).reduce(function (t, s) { return t + countOf(s); }, 0) * (c.times > 0 ? c.times : 1); };
    var box = function (s) { var u = uppOf(s.sheetId, s), x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; s.pts.forEach(function (p) { if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1]; }); return { x0: x0, y0: y0, x1: x1, y1: y1, w: (x1 - x0) * u, h: (y1 - y0) * u }; };
    var miss = function (name, kind, what) { return { error: 'No ' + kind + ' item named "' + name + '" (' + what + '). Trace it under that name first, or give the name you used.' }; };
    var n1 = function (v) { return (Math.round(v * 10) / 10).toLocaleString('en-US'); }, n2 = function (v) { return (Math.round(v * 100) / 100).toLocaleString('en-US'); };
    var allow = function (r) { return r.wastePct + ' %' + (r.wasteIsAllowance ? ' (the usual allowance, not a figure from the spec)' : ''); };
    var A = function (v) { return M ? n1(v * SF_M2) + ' m\u00b2' : n1(v) + ' SF'; }, L = function (v) { return M ? n1(v * FT_M) + ' m' : n1(v) + ' LF'; };
    var Ft = function (v) { return M ? n2(v * FT_M) + ' m' : n2(v) + ' ft'; }, In = function (v) { return M ? n1(v * 25.4) + ' mm' : n2(v) + ' in.'; };
    // draw: a supporting quantity that follows traced work is drawn there, pending, under its own item, and its row is left out
    var drawn = {}, draw = function (rowName, item, src, pts, o) { o = o || {}; drawn[rowName] = item;
      if (shapes.some(function (q) { var k = find(item, 'linear'); return k && q.condId === k.id && q.derived === src.id && (q.part || '') === (o.part || ''); })) return;
      derived.push({ sheetId: src.sheetId, item: item, kind: 'linear', pts: pts.map(function (p) { return p.slice(); }), closed: !!o.closed, slope: o.slope > 1 ? o.slope : undefined, itemTimes: o.times > 1 ? o.times : undefined, part: o.part, derived: src.id, note: o.note }); };
    var copies = function (rowName, item, name, o) { of(find(name, 'linear')).forEach(function (q) { if (!q.derived) draw(rowName, item, q, q.pts, o); }); };
    var c, r, f = [];
    if (suite === 'acoustical_ceilings') {
      c = find(a.condition || 'ACT-1', 'area'); if (!c) return miss(a.condition || 'ACT-1', 'area', 'the lay-in ceiling areas');
      var areas = of(c).map(function (s) { return { sf: sfOf(s), perimLF: pathLength(s.pts, true) * uppOf(s.sheetId, s) }; }); if (!areas.length) return { error: 'Nothing is traced under ' + c.name + ' on a sheet with a scale.' };
      r = tradeCeiling({ areas: areas, module: a.module, hangerSpacingFt: a.hangerSpacingFt, mainPieceFt: a.mainPieceFt, wastePct: a.wastePct }); if (r.error) return r;
      f = [['Ceiling', A(r.sf) + ' in ' + areas.length + ' area' + (areas.length === 1 ? '' : 's')], ['Tiles, ' + r.module, r.tiles + ' (' + r.tilesWithWaste + ' with ' + allow(r) + ')'], ['Main runner', L(r.mainLF) + ', ' + r.mainPieces + ' pieces of ' + Ft(r.mainPieceFt)],
        ['Cross tees, ' + Ft(r.longTeeFt), String(r.longTees)]].concat(r.shortTees ? [['Cross tees, ' + Ft(r.shortTeeFt), String(r.shortTees)]] : []).concat([['Hanger wires', r.hangers === null ? 'not figured: give the hanger spacing from the spec' : String(r.hangers)], ['Wall angle', L(r.wallAngleLF) + ', ' + r.wallAnglePieces + ' pieces']]);
      if (a.draw) of(c).forEach(function (q) { draw('Wall angle (LF)', (a.wallAngleItem && String(a.wallAngleItem).trim()) || c.name + ' wall angle', q, q.pts, { closed: true, note: 'ceiling suite: wall angle around the ceiling' }); });
      sets.push({ condId: c.id, field: 'wastePct', value: r.wastePct });
      rows = [['Lay-in tile ' + r.module + ' (EA)', r.tilesWithWaste], ['Main runner (LF)', r.mainLF], ['Cross tee ' + n2(r.longTeeFt) + ' ft (EA)', r.longTees], ['Cross tee ' + n2(r.shortTeeFt) + ' ft (EA)', r.shortTees], ['Hanger wire (EA)', r.hangers || 0], ['Wall angle (LF)', r.wallAngleLF]].map(function (x) { return { condId: c.id, name: x[0], qty: x[1] }; });
    } else if (suite === 'roofing') {
      c = find(a.field || 'RF-FIELD', 'area'); if (!c) return miss(a.field || 'RF-FIELD', 'area', 'the roof planes, traced in plan');
      var planSF = of(c).reduce(function (t, s) { return t + sfOf(s); }, 0) - of(c, 'deduct').reduce(function (t, s) { return t + sfOf(s); }, 0); if (!(planSF > 0)) return { error: 'Nothing is traced under ' + c.name + ' on a sheet with a scale.' };
      var nm = { eave: a.eave || 'RF-EAVE', rake: a.rake || 'RF-RAKE', ridge: a.ridge || 'RF-RIDGE', hip: a.hip || 'RF-HIP', valley: a.valley || 'RF-VALLEY' };
      r = tradeRoof({ planSF: planSF, eaveLF: plan(nm.eave), rakeLF: plan(nm.rake), ridgeLF: plan(nm.ridge), hipLF: plan(nm.hip), valleyLF: plan(nm.valley), pitch: a.pitch, wastePct: a.wastePct, iceWater: a.iceWater, buildings: a.buildings }); if (r.error) return r;
      f = [['Pitch', r.pitch + ' (slope factor ' + (Math.round(r.slopeFactor * 10000) / 10000) + ')'], ['Roof area', A(r.planSF) + ' in plan, ' + A(r.slopedSF) + ' on the slope'], M ? ['To order', A(r.orderSquares * 100) + ' with ' + allow(r)] : ['Squares', n2(r.squares) + ' (' + n2(r.orderSquares) + ' with ' + allow(r) + ')'],
        ['Eave', L(r.eaveLF)], ['Rake, true length', L(r.rakeLF)], ['Ridge', L(r.ridgeLF)], ['Hip and valley, true length', L(r.hipLF) + ' and ' + L(r.valleyLF)], ['Drip edge', L(r.dripEdgeLF)], ['Starter', L(r.starterLF)], ['Ridge and hip cap', L(r.ridgeCapLF)],
        ['Underlayment', A(r.underlaymentSF)], ['Ice and water', r.iceWaterSF === null ? 'not figured: give the band widths' : A(r.iceWaterSF)]];
      ['eave', 'rake', 'ridge'].forEach(function (k) { if (!find(nm[k], 'linear')) notes.push('No length item named ' + nm[k] + ', so it is counted as zero.'); });
      if (r.lowSlope) notes.push('Under 2 in 12: check that the roofing specified suits a low slope.');
      sets.push({ condId: c.id, field: 'slope', value: r.slopeFactor }, { condId: c.id, field: 'wastePct', value: r.wastePct }, { condId: c.id, field: 'times', value: r.buildings });
      [['rake', r.slopeFactor], ['hip', r.hipFactor], ['valley', r.hipFactor], ['eave', 1], ['ridge', 1]].forEach(function (x) { var q = find(nm[x[0]], 'linear'); if (q) sets.push({ condId: q.id, field: 'slope', value: x[1] }, { condId: q.id, field: 'times', value: r.buildings }); });
      if (a.draw) { var tm = { times: r.buildings };
        copies('Drip edge (LF)', 'RF-DRIP EDGE', nm.eave, { times: r.buildings, part: 'eave', note: 'roofing suite: drip edge along the eave' }); copies('Drip edge (LF)', 'RF-DRIP EDGE', nm.rake, { times: r.buildings, slope: r.slopeFactor, part: 'rake', note: 'roofing suite: drip edge up the rake, true length' });
        copies('Starter (LF)', 'RF-STARTER', nm.eave, { times: tm.times, note: 'roofing suite: starter along the eave' });
        copies('Ridge and hip cap (LF)', 'RF-CAP', nm.ridge, { times: tm.times, part: 'ridge', note: 'roofing suite: cap along the ridge' }); copies('Ridge and hip cap (LF)', 'RF-CAP', nm.hip, { times: tm.times, slope: r.hipFactor, part: 'hip', note: 'roofing suite: cap down the hip, true length' }); }
      rows = [['Drip edge (LF)', r.dripEdgeLF], ['Starter (LF)', r.starterLF], ['Ridge and hip cap (LF)', r.ridgeCapLF], ['Underlayment (SF)', r.underlaymentSF], ['Ice and water (SF)', r.iceWaterSF || 0]].map(function (x) { return { condId: c.id, name: x[0], qty: x[1] }; });
    } else if (suite === 'siding') {
      c = find(a.walls || 'SD-WALL', 'area'); if (!c) return miss(a.walls || 'SD-WALL', 'area', 'the walls, traced on the elevations');
      var ws = of(c); if (!ws.length) return { error: 'Nothing is traced under ' + c.name + ' on a sheet with a scale.' };
      var oc = find(a.openings || 'SD-OPEN', 'area'), os = of(oc), ded = of(c, 'deduct'), doors = a.doorOpenings || [];
      var opens = os.concat(ded.filter(function (d) { return !d.derived; })).map(function (s) { var b = box(s); return { w: b.w, h: b.h, door: doors.indexOf(s.id) >= 0 }; });
      r = tradeSiding({ walls: ws.map(function (s) { return { sf: sfOf(s), bottomLF: box(s).w }; }), openings: opens, outsideCornerLF: plan(a.outsideCorners || 'SD-OSC'), insideCornerLF: plan(a.insideCorners || 'SD-ISC'), wastePct: a.wastePct, exposureIn: a.exposureIn, pieceLengthFt: a.pieceLengthFt });
      f = [['Walls', A(r.grossSF) + ' gross in ' + ws.length + ' wall' + (ws.length === 1 ? '' : 's')], ['Openings', A(r.openingSF) + ' in ' + opens.length + ' (' + opens.filter(function (o) { return o.door; }).length + ' doors)'], ['Net', M ? A(r.netSF) + ' (' + A(r.orderSquares * 100) + ' with ' + allow(r) + ')' : n1(r.netSF) + ' SF, ' + n2(r.squares) + ' squares (' + n2(r.orderSquares) + ' with ' + allow(r) + ')'],
        ['Opening trim', L(r.trimLF) + ' (doors on 3 sides, windows on 4)'], ['Starter', L(r.starterLF)], ['Corners', L(r.outsideCornerLF) + ' outside, ' + L(r.insideCornerLF) + ' inside'], ['Lap pieces', r.pieces === null ? 'not figured: give the exposure and piece length' : String(r.pieces)]];
      notes.push('Wall and opening sizes are each shape\'s width and height on the elevation.');
      sets.push({ condId: c.id, field: 'wastePct', value: r.wastePct });
      os.filter(function (s) { return !ded.some(function (d) { return d.derived === s.id; }); }).forEach(function (s) { derived.push({ sheetId: s.sheetId, item: c.name, kind: 'deduct', pts: s.pts.map(function (p) { return p.slice(); }), derived: s.id, note: 'siding suite: opening taken out of the wall' }); });
      if (a.draw) {
        var srcs = os.concat(ded.filter(function (d) { return !d.derived; }));
        srcs.forEach(function (q) { var b = box(q), door = doors.indexOf(q.id) >= 0;                               // a door has no trim along its sill
          draw('Opening trim (LF)', 'SD-TRIM', q, door ? [[b.x0, b.y1], [b.x0, b.y0], [b.x1, b.y0], [b.x1, b.y1]] : [[b.x0, b.y0], [b.x1, b.y0], [b.x1, b.y1], [b.x0, b.y1]], { closed: !door, note: 'siding suite: trim around the opening' }); });
        ws.forEach(function (w) { var b = box(w), cuts = srcs.filter(function (q) { return doors.indexOf(q.id) >= 0 && q.sheetId === w.sheetId; }).map(box).filter(function (d) { return d.x1 > b.x0 && d.x0 < b.x1 && d.y1 > b.y0 && d.y0 < b.y1 + 1; }).sort(function (p, q) { return p.x0 - q.x0; });
          var x = b.x0, k = 0; cuts.concat([{ x0: b.x1, x1: b.x1 }]).forEach(function (d) { var to = Math.min(b.x1, Math.max(x, d.x0)); if (to - x > 1e-6) draw('Starter (LF)', 'SD-STARTER', w, [[x, b.y1], [to, b.y1]], { part: 'run ' + (k++), note: 'siding suite: starter along the bottom of the wall, stopped at doors' }); x = Math.max(x, Math.min(b.x1, d.x1)); }); });
      }
      rows = [['Opening trim (LF)', r.trimLF], ['Starter (LF)', r.starterLF], ['Outside corner (LF)', r.outsideCornerLF], ['Inside corner (LF)', r.insideCornerLF], ['Lap siding pieces (EA)', r.pieces || 0]].map(function (x) { return { condId: c.id, name: x[0], qty: x[1] }; });
    } else if (suite === 'soffit_fascia') {
      c = find(a.eave || 'RF-EAVE', 'linear'); if (!c) return miss(a.eave || 'RF-EAVE', 'length', 'the eave runs');
      r = tradeSoffit({ eaveLF: plan(a.eave || 'RF-EAVE'), rakeLF: plan(a.rake || 'RF-RAKE'), overhangIn: a.overhangIn, rakeOverhangIn: a.rakeOverhangIn, pitch: a.pitch, outsideCorners: a.outsideCorners, wastePct: a.wastePct, vent: a.vent }); if (r.error) return r;
      f = [['Eave soffit', A(r.eaveSoffitSF)], ['Rake soffit', r.rakeSoffitSF === null ? 'not figured: give the rake soffit depth' : A(r.rakeSoffitSF)], ['Soffit in all', A(r.soffitSF) + ' (' + A(r.orderSF) + ' with ' + allow(r) + ')'], ['Fascia', L(r.fasciaLF)], ['Wall receiver', L(r.receiverLF)],
        ['Intake vent', r.vent ? (M ? n1(r.vent.intakeNFAsqIn * 645.16) + ' mm\u00b2' : n1(r.vent.intakeNFAsqIn) + ' sq in') + ' of net free area' + (r.vent.ventedLF === null ? '' : ', ' + L(r.vent.ventedLF) + ' of vented soffit') : 'not figured: give the attic area']];
      if (a.draw) { var rk = a.rake || 'RF-RAKE', sfac = r.rakeTrueLF > 0 && plan(rk) > 0 ? r.rakeTrueLF / plan(rk) : 1;
        copies('Fascia (LF)', 'RF-FASCIA', a.eave || 'RF-EAVE', { part: 'eave', note: 'soffit and fascia suite: fascia along the eave' }); copies('Fascia (LF)', 'RF-FASCIA', rk, { slope: sfac, part: 'rake', note: 'soffit and fascia suite: fascia up the rake, true length' }); }
      rows = [['Soffit (SF)', r.orderSF], ['Fascia (LF)', r.fasciaLF], ['Wall receiver (LF)', r.receiverLF], ['Vented soffit (LF)', r.vent && r.vent.ventedLF ? r.vent.ventedLF : 0]].map(function (x) { return { condId: c.id, name: x[0], qty: x[1] }; });
    } else if (suite === 'glazing') {
      c = find(a.condition, 'area'); if (!c) return miss(a.condition || '', 'area', 'the frames, traced on the elevations');
      var fs = of(c); if (!fs.length) return { error: 'Nothing is traced under ' + c.name + ' on a sheet with a scale.' };
      var grid = a.grid || {}, frames = fs.map(function (s) { var b = box(s), g = grid[s.id]; return { id: s.id, w: b.w, h: b.h, bays: g ? g.bays : (a.defaultBays || 1), rows: g ? g.rows : (a.defaultRows || 1) }; });
      r = tradeGlazing({ frames: frames, sightlineIn: a.sightlineIn, sealantSides: a.sealantSides });
      f = [['Frames', r.totals.frames + ', ' + A(r.totals.frameSF)], ['Lites', String(r.totals.lites)], ['Glass', A(r.totals.glassSF) + ' (daylight openings, ' + In(r.sightlineIn) + ' mullions)'], ['Vertical mullion', L(r.totals.vertLF)], ['Horizontal mullion', L(r.totals.horizLF)], ['Perimeter sealant', L(r.totals.sealantLF) + ', ' + r.sealantSides + ' side' + (r.sealantSides === 1 ? '' : 's')]];
      r.frames.forEach(function (q, i) { f.push(['Frame ' + (i + 1), M ? n2(q.w * FT_M) + ' x ' + n2(q.h * FT_M) + ' m, ' + q.bays + ' x ' + q.rows + ', lites ' + Math.round(q.liteWIn * 25.4) + ' x ' + Math.round(q.liteHIn * 25.4) + ' mm' : n2(q.w) + ' x ' + n2(q.h) + ' ft, ' + q.bays + ' x ' + q.rows + ', lites ' + n1(q.liteWIn) + ' x ' + n1(q.liteHIn) + ' in.']); });
      var mname = a.mullionCondition || 'GL-MULLION', mc = find(mname, 'linear');
      fs.forEach(function (s) {
        if (mc && shapes.some(function (q) { return q.derived === s.id && q.condId === mc.id; })) return;
        var b = box(s), q = r.frames.filter(function (x) { return x.id === s.id; })[0], i;
        for (i = 0; i <= q.bays; i++) { var x = b.x0 + (b.x1 - b.x0) * i / q.bays; derived.push({ sheetId: s.sheetId, item: mname, kind: 'linear', pts: [[x, b.y0], [x, b.y1]], derived: s.id, note: 'glazing suite: mullion' }); }
        for (i = 0; i <= q.rows; i++) { var y = b.y0 + (b.y1 - b.y0) * i / q.rows; derived.push({ sheetId: s.sheetId, item: mname, kind: 'linear', pts: [[b.x0, y], [b.x1, y]], derived: s.id, note: 'glazing suite: mullion' }); }
      });
      notes.push('Frame sizes are each shape\'s width and height on the elevation; mullions are spaced equally.');
      if (a.draw) fs.forEach(function (q) { var b = box(q); draw('Perimeter sealant (LF)', 'GL-SEALANT', q, [[b.x0, b.y0], [b.x1, b.y0], [b.x1, b.y1], [b.x0, b.y1]], { closed: true, times: r.sealantSides, note: 'glazing suite: sealant around the frame' }); });
      rows = [['Glass (SF)', r.totals.glassSF], ['Vertical mullion (LF)', r.totals.vertLF], ['Horizontal mullion (LF)', r.totals.horizLF], ['Perimeter sealant (LF)', r.totals.sealantLF]].map(function (x) { return { condId: c.id, name: x[0], qty: x[1] }; });
    } else if (suite === 'concrete') {
      var badC = null, hold = function (list, kind, what, make) { return (list || []).map(function (x) { var q = find(x.condition, kind); if (!q) { if (!badC) badC = miss(x.condition, kind === 'linear' ? 'length' : kind, what); return null; } return make(q, x); }).filter(Boolean); };
      if (!((a.slabs || []).length + (a.footings || []).length + (a.pads || []).length)) return { error: 'Name at least one slab (an area item and its thickness), footing (a length item and its width and depth) or pad (a count item and its size).' };
      var cs = hold(a.slabs, 'area', 'a slab', function (q, x) { var sh = of(q), tm = q.times > 0 ? q.times : 1; return { c: q, name: q.name, sf: Math.max(0, sh.reduce(function (t, sp) { return t + sfOf(sp); }, 0) - of(q, 'deduct').reduce(function (t, sp) { return t + sfOf(sp); }, 0)) * tm, outlineLf: sh.reduce(function (t, sp) { return t + pathLength(sp.pts, true) * (uppOf(sp.sheetId, sp) || 0); }, 0) * (q.times > 0 ? q.times : 1), thicknessIn: x.thicknessIn > 0 ? x.thicknessIn : q.depthIn }; });
      var cf = hold(a.footings, 'linear', 'a footing', function (q, x) { return { c: q, name: q.name, lf: of(q).reduce(function (t, sp) { return t + lfOf(sp); }, 0) * (q.times > 0 ? q.times : 1), widthIn: x.widthIn > 0 ? x.widthIn : q.widthIn, depthIn: x.depthIn > 0 ? x.depthIn : q.depthIn, bars: x.bars }; });
      var cp = hold(a.pads, 'count', 'a pad or pier', function (q, x) { return { c: q, name: q.name, count: cnt(q), lengthIn: x.lengthIn, widthIn: x.widthIn, depthIn: x.depthIn }; });
      if (badC) return badC;
      r = tradeConcrete({ slabs: cs, footings: cf, pads: cp, mat: a.mat, vapor: a.vapor, wastePct: a.wastePct, lapPct: a.lapPct }); c = (cs[0] || cf[0] || cp[0]).c;
      var CY = function (v) { return M ? n2(v * 0.764554858) + ' m\u00b3' : n2(v) + ' CY'; }, cyk = M ? 0.764554858 : 1, cyu = M ? ' (m\u00b3)' : ' (CY)', LB = function (v) { return M ? n1(v * 0.45359237) + ' kg' : n1(v) + ' lb'; }, lbk = M ? 0.45359237 : 1, lbu = M ? ' (kg)' : ' (lb)', wk = 1 + r.wastePct / 100, IN = function (v) { return M ? Math.round(v * 25.4) + ' mm' : n2(v) + ' in.'; };
      var none = function (what) { return 'needs ' + what + ': its ' + (what === 'a thickness' ? 'area' : what === 'a size' ? 'count' : 'length') + ' is not read as volume'; };
      r.slabs.forEach(function (x, i) { var id = cs[i].c.id;
        f.push([x.name, x.cy == null ? none('a thickness') : A(x.sf) + ' x ' + IN(x.thicknessIn) + ' = ' + CY(x.cy)]); if (x.cy == null) return;
        rows.push({ condId: id, name: 'Concrete' + cyu, qty: x.cy * wk * cyk }); if (x.edgeFormLf > 0) rows.push({ condId: id, name: 'Edge forms (LF)', qty: x.edgeFormLf });
        if (x.barLb > 0) rows.push({ condId: id, name: 'Bars #' + r.mat.size + ' at ' + r.mat.spacingIn + ' in. each way' + lbu, qty: x.barLb * lbk }); if (x.vaporSf > 0) rows.push({ condId: id, name: 'Vapour barrier (SF)', qty: x.vaporSf });
        sets.push({ condId: id, field: 'depthIn', value: x.thicknessIn }); });
      r.footings.forEach(function (x, i) { var id = cf[i].c.id;
        f.push([x.name, x.cy == null ? none('a width and a depth') : L(x.lf) + ' x ' + IN(x.widthIn) + ' x ' + IN(x.depthIn) + ' = ' + CY(x.cy) + (x.bars ? ', ' + x.bars.n + ' #' + x.bars.size + ' bars ' + LB(x.barLb) : '')]); if (x.cy == null) return;
        rows.push({ condId: id, name: 'Concrete' + cyu, qty: x.cy * wk * cyk }, { condId: id, name: 'Forms, both sides (SF)', qty: x.formSf }); if (x.barLb > 0) rows.push({ condId: id, name: x.bars.n + ' #' + x.bars.size + ' bars' + lbu, qty: x.barLb * lbk });
        sets.push({ condId: id, field: 'depthIn', value: x.depthIn }, { condId: id, field: 'widthIn', value: x.widthIn }); });
      r.pads.forEach(function (x, i) { var id = cp[i].c.id;
        f.push([x.name, x.cy == null ? none('a size') : n1(x.count) + ' EA x ' + CY(x.cyEach) + ' = ' + CY(x.cy)]); if (x.cy == null) return;
        rows.push({ condId: id, name: 'Concrete' + cyu, qty: x.cy * wk * cyk }, { condId: id, name: 'Forms, four sides (SF)', qty: x.formSf }); sets.push({ condId: id, field: 'cyEach', value: x.cyEach }); });
      f.push(['Concrete in place', CY(r.cy)], ['To order', CY(r.orderCy) + ' with ' + r.wastePct + ' % over' + (r.wasteIsAllowance ? ' (an allowance)' : '') + (M ? '' : ', ' + n1(r.orderHalfYards) + ' CY rounded up to the half yard')]);
      if (r.edgeFormLf > 0) f.push(['Slab edge forms', L(r.edgeFormLf)]); if (r.formSf > 0) f.push(['Footing and pad forms', A(r.formSf)]);
      if (r.rebarLb > 0) f.push(['Bars', LB(r.rebarLb) + ' = ' + (M ? n2(r.rebarLb * 0.00045359237) + ' tonne' : n2(r.rebarTons) + ' ton') + ', with ' + r.lapPct + ' % for laps and waste' + (r.lapIsAllowance ? ' (an allowance)' : '')]);
      if (r.vaporSf > 0) f.push(['Vapour barrier', A(r.vaporSf) + ' with 10 % for laps']);
      if (r.needs.length) notes.push('No size, so no volume: ' + r.needs.join(', ') + '.');
      notes.push('Slab edge forms are the traced outline, all of it: take off the edges that meet a wall or another pour. Thickened edges, steps and haunches are not figured.');
    } else if (suite === 'steel') {
      var ml = a.members || [], badS = null, sm = [];
      if (!ml.length) return { error: 'Name the steel items and what each is, one a line: the item, then its callout (Beams, W14X30) or its weight (Base plates, 45 lb).' };
      ml.forEach(function (x) {
        var q = find(x.condition, 'linear') || find(x.condition, 'count'); if (!q) { if (!badS) badS = miss(x.condition, 'length or count', 'a steel member'); return; }
        var lin = q.kind === 'linear', qty = lin ? of(q).reduce(function (t, sp) { return t + lfOf(sp) * (sp.slope > 1 ? sp.slope : 1); }, 0) * (q.times > 0 ? q.times : 1) * (q.slope > 1 ? q.slope : 1) : cnt(q);
        sm.push({ c: q, name: q.name, unit: lin ? 'LF' : 'EA', qty: qty, member: x.member || q.member || '', lbPerFt: x.member || q.member ? 0 : q.lbPerFt, lbEach: x.member || q.member ? 0 : q.lbEach });
      });
      if (badS) return badS;
      r = tradeSteel({ members: sm, connectionPct: a.connectionPct }); c = sm[0].c;
      var W = function (lb) { return M ? n1(lb * 0.45359237) + ' kg' : n1(lb) + ' lb'; }, Tn = function (t) { return M ? n2(t * 0.90718474) + ' tonne' : n2(t) + ' ton'; }, tk = M ? 0.90718474 : 1, tu = M ? ' (tonne)' : ' (ton)';
      r.members.forEach(function (x, i) {
        f.push([x.name, x.lb == null ? 'needs a weight: ' + (x.member ? '"' + x.member + '" is not a callout this reads' : 'no callout given') + '. Its ' + (x.unit === 'LF' ? 'length' : 'count') + ' is not read as weight'
          : (x.unit === 'LF' ? L(x.qty) : n1(x.qty) + ' EA') + ' x ' + (M && x.unit === 'LF' ? n2(x.lbPer * 1.48816394) + ' kg/m' : n2(x.lbPer) + (x.unit === 'LF' ? ' lb/ft' : ' lb each')) + ' = ' + W(x.lb) + ' = ' + Tn(x.tons) + (x.member ? ' (' + x.member + ', from ' + x.how + ')' : ' (from the weight given)')]);
        if (x.lb == null) return;
        rows.push({ condId: sm[i].c.id, name: 'Steel' + (x.member ? ' ' + x.member : '') + tu, qty: x.tons * tk }); if (r.connectionPct > 0) rows.push({ condId: sm[i].c.id, name: 'Connections, plates and bolts' + tu, qty: x.tons * r.connectionPct / 100 * tk });
        if (x.member) sets.push({ condId: sm[i].c.id, field: 'member', value: x.member }); sets.push({ condId: sm[i].c.id, field: x.unit === 'LF' ? 'lbPerFt' : 'lbEach', value: x.lbPer });
      });
      f.push(['Members', W(r.lb) + ' = ' + Tn(r.tons)], ['Connections, plates and bolts', Tn(r.connectionTons) + ' at ' + r.connectionPct + ' %' + (r.connectionIsAllowance ? ' (an allowance, not a figure from the drawings)' : '')], ['Steel in all', Tn(r.totalTons)]);
      if (r.figured) notes.push('HSS, angle and plate weights are figured from the section at 490 lb a cubic foot, within about one per cent of the mill tables. Check them against the supplier\'s list before buying.');
      if (r.needs.length) notes.push('No weight, so no tons: ' + r.needs.join(', ') + '. Give the callout or the weight.');
      notes.push('Lengths are as traced in plan: a column is its count times its height, so count columns and give each its weight (W10X33 at 14 ft is 462 lb).');
    } else if (suite === 'plumbing' || suite === 'electrical') {
      var lenOf = function (q) { var per = Math.max(0, q.rise || 0) + Math.max(0, q.drop || 0), t = 0; of(q).forEach(function (s) { t += lfOf(s) + runVertical(s, per); }); return t * (q.times > 0 ? q.times : 1) * (q.slope > 1 ? q.slope : 1); };
      var bad = null, need = function (name, kind, what) { var q = find(name, kind); if (!q && !bad) bad = miss(name, kind === 'linear' ? 'length' : kind, what); return q; };
      if (suite === 'plumbing') {
        var fx = (a.fixtures || []).map(function (x) { var q = need(x.condition, 'count', 'a fixture count'); return q && { c: q, tag: q.name, counted: cnt(q), scheduleQty: x.scheduleQty }; }), pp = (a.pipes || []).map(function (x) { var q = need(x.condition, 'linear', 'a pipe run'); return q && { c: q, name: q.name, lf: lenOf(q), hangerEveryFt: x.hangerEveryFt, fittingsPct: x.fittingsPct, fittingsPer100: x.fittingsPer100, insulated: !!x.insulated }; });
        if (bad) return bad; if (!fx.length && !pp.length) return { error: 'Name the fixture count items and the pipe length items to roll up.' };
        r = tradePlumbing({ fixtures: fx, pipes: pp }); notes = r.needsYou.slice();
        r.fixtures.forEach(function (x) { f.push([x.tag, x.carry + ' carried (' + x.counted + ' counted' + (x.scheduleQty === null ? '' : ', schedule ' + x.scheduleQty) + ')']); });
        r.pipes.forEach(function (x, i) { f.push([x.name, L(x.lf) + ', ' + (x.hangers === null ? 'hangers not figured' : x.hangers + ' hangers') + (x.fittingsPct === null ? '' : ', fittings ' + x.fittingsPct + ' %') + (x.fittings === null ? '' : ', ' + x.fittings + ' fittings') + (x.insulationLF ? ', ' + L(x.insulationLF) + ' insulated' : '')]);
          [['Hangers (EA)', x.hangers || 0], ['Fittings allowance (LF of pipe)', x.fittingsPct ? x.lf * x.fittingsPct / 100 : 0], ['Fittings (EA)', x.fittings || 0], ['Pipe insulation (LF)', x.insulationLF]].forEach(function (w) { rows.push({ condId: pp[i].c.id, name: w[0], qty: w[1] }); }); });
      } else {
        var rr = (a.runs || []).map(function (x) { var q = need(x.condition, 'linear', 'a conduit run'); return q && { c: q, name: q.name, lf: lenOf(q), conductors: x.conductors, sets: x.sets, slackPct: x.slackPct }; }), dd = (a.devices || []).map(function (x) { var q = need(x, 'count', 'a device count'); return q && { c: q, name: q.name, count: cnt(q) }; }),
          ff = (a.fixtures || []).map(function (x) { var q = need(x.condition, 'count', 'a fixture count'); return q && { c: q, name: q.name, count: cnt(q), whipFt: x.whipFt }; });
        if (bad) return bad; if (!rr.length && !dd.length && !ff.length) return { error: 'Name the conduit runs, device counts and fixture counts to roll up.' };
        r = tradeElectrical({ runs: rr, devices: dd, fixtures: ff, couplingEveryFt: a.couplingEveryFt, strapEveryFt: a.strapEveryFt });
        r.runs.forEach(function (x, i) { f.push([x.name, L(x.conduitLF) + ' of conduit, ' + x.conductors + ' conductors' + (x.sets > 1 ? ' x ' + x.sets + ' sets' : '') + ', ' + L(x.wireLF) + ' of wire with ' + x.slackPct + ' % slack, ' + x.couplings + ' couplings, ' + x.straps + ' straps']);
          [['Wire (LF)', x.wireLF], ['Couplings (EA)', x.couplings], ['Straps (EA)', x.straps]].forEach(function (w) { rows.push({ condId: rr[i].c.id, name: w[0], qty: w[1] }); }); });
        r.devices.forEach(function (x, i) { f.push([x.name, x.count + ' devices: a box and a plate each']); rows.push({ condId: dd[i].c.id, name: 'Box (EA)', qty: x.boxes }, { condId: dd[i].c.id, name: 'Plate (EA)', qty: x.plates }); });
        r.fixtures.forEach(function (x, i) { f.push([x.name, x.count + ' fixtures, ' + L(x.whipLF) + ' of ' + Ft(x.whipFt) + ' whips']); rows.push({ condId: ff[i].c.id, name: 'Fixture whip (LF)', qty: x.whipLF }); });
        notes.push('Sticks and supports every ' + Ft(r.couplingEveryFt) + ' and ' + Ft(r.strapEveryFt) + '. Conductors, slack and whip length are yours to set from the drawings and spec.');
      }
    } else return { error: 'That suite has no calculation of its own: it uses the measuring tools.' };
    var onSheet = Object.keys(drawn);
    if (onSheet.length) { rows = rows.filter(function (x) { return !drawn[x.name]; }); notes.push('Drawn on the sheet instead of a row, pending in Review: ' + onSheet.map(function (k) { return k.replace(/ \((LF|SF)\)$/, '') + ' under ' + drawn[k]; }).join(', ') + '.'); }
    if (M) rows = tradeRowsMetric(rows);
    return { suite: suite, units: M ? 'metric' : 'imperial', result: r, figures: f, notes: notes, rows: rows, sets: sets, shapes: derived, drawn: drawn };
  }
  /**
   * Write a suite's rows on the items of a project so each row's quantity comes out exactly as figured, whatever the
   * item's waste. order(condId) -> the item's order quantity now (after any sets were applied). Returns rows written.
   */
  function tradeWriteRows(conditions, suiteId, rows, order) {
    var by = {}, n = 0; rows.forEach(function (r) { (by[r.condId] = by[r.condId] || []).push(r); });
    Object.keys(by).forEach(function (id) {
      var c = conditions.filter(function (q) { return q.id === id; })[0], base = c ? order(id) : 0; if (!c) return;
      c.parts = suiteParts(c.parts, suiteId, base > 0 ? by[id].filter(function (r) { return r.qty > 0; }).map(function (r) { return { name: r.name, factor: r.qty / base }; }) : []);
      n += c.parts.filter(function (p) { return p.suite === suiteId; }).length;
    });
    return n;
  }

  /**
   * The room at a point, as the Room tool and the agent server both find it: one click, then, if the outline holds more
   * than one room number, parted again with those numbers to go on; and if it still holds more than one, the rooms meet
   * through an opening wider than a door (a cased opening), so wider openings are tried until one number is left.
   *   o: pxPerFt, lum, boundary, part (false = never part), doorFt (widest doorway to part at, 3.5), wallFt (deepest
   *      gap that is still a doorway, 1.5), numbersIn(poly) -> how many room numbers lie inside an outline (optional)
   */
  /**
   * roomAtPoint, with more tries when the spot reads as boxed in by lines closer together than a room. On real sheets
   * that is nearly always one of two things: the click landed in the room's tag (the small box around its number), or
   * the floor is hatched (tile grid, a finish pattern). So: if lettering sits in the boxed-in spot, the box is rubbed
   * out and the room tried again; failing that, thin lines are dropped (hatch is thin, walls are not) and it is tried
   * again, with and without the tag. more: { texts: [{x0, y0, x1, y1}] in mask pixels, hairPx }. The result says how
   * it was found in via: 'tag', 'hatch' or 'tag and hatch'.
   */
  function roomAtSpot(ink, W, H, sx, sy, o, more) {
    var r = roomAtPoint(ink, W, H, sx, sy, o); more = more || {};
    if (r.ok || r.reason !== 'tiny') return r;
    var ppf = (o && o.pxPerFt) || 10, cap = Math.round(ppf * ppf * 60), texts = more.texts || [];
    var boxAround = function (src) {                               // the boxed-in spot around the click, if it is small: its bounding box
      if (sx < 0 || sy < 0 || sx >= W || sy >= H || src[sy * W + sx]) return null;
      var seen = {}, q = [sy * W + sx], n = 0, x0 = sx, x1 = sx, y0 = sy, y1 = sy; seen[q[0]] = 1;
      while (q.length) { var i = q.pop(), x = i % W, y = (i - x) / W; n++; if (n > cap) return null; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
        if (x > 0 && !src[i - 1] && !seen[i - 1]) { seen[i - 1] = 1; q.push(i - 1); } if (x < W - 1 && !src[i + 1] && !seen[i + 1]) { seen[i + 1] = 1; q.push(i + 1); }
        if (y > 0 && !src[i - W] && !seen[i - W]) { seen[i - W] = 1; q.push(i - W); } if (y < H - 1 && !src[i + W] && !seen[i + W]) { seen[i + W] = 1; q.push(i + W); } }
      return [x0, y0, x1, y1];
    };
    var untag = function (src) {
      var b = boxAround(src); if (!b) return null;
      var pad = Math.max(3, Math.ceil(ppf * 0.2)), lettered = texts.some(function (t) { var cx = (t.x0 + t.x1) / 2, cy = (t.y0 + t.y1) / 2; return cx >= b[0] - pad && cx <= b[2] + pad && cy >= b[1] - pad && cy <= b[3] + pad; });
      if (!lettered) return null;
      var out = new Uint8Array(src), X0 = Math.max(0, b[0] - pad), X1 = Math.min(W - 1, b[2] + pad), Y0 = Math.max(0, b[1] - pad), Y1 = Math.min(H - 1, b[3] + pad);
      for (var y = Y0; y <= Y1; y++) for (var x = X0; x <= X1; x++) out[y * W + x] = 0;
      return out;
    };
    var a = untag(ink), t;
    if (a) { t = roomAtPoint(a, W, H, sx, sy, o); if (t.ok) { t.via = 'tag'; return t; } }
    if (more.hairPx) {
      var thin = dropHairlines(ink, W, H, more.hairPx); t = roomAtPoint(thin, W, H, sx, sy, o); if (t.ok) { t.via = 'hatch'; return t; }
      var both = untag(a || thin); if (both) { both = dropHairlines(both, W, H, more.hairPx); t = roomAtPoint(both, W, H, sx, sy, o); if (t.ok) { t.via = 'tag and hatch'; return t; } }
    }
    return r;
  }
  function roomAtPoint(ink, W, H, sx, sy, o) {
    o = o || {};
    var mk = function (more) { var b = { pxPerFt: o.pxPerFt, lum: o.lum, boundary: o.boundary, maxDoorFt: o.doorFt || 3.5, maxWallFt: o.wallFt || undefined, partOpenings: o.part === false ? false : undefined, sealFallback: false }; for (var k in more) b[k] = more[k]; return b; };   // (closing every gap by brute force can dodge the room numbers themselves: not used here)
    var res = oneClickRoom(ink, W, H, sx, sy, mk({}));
    if (o.part === false || !res.ok || !o.numbersIn || res.method === 'fill') return res;
    var n = o.numbersIn(res.poly);
    if (n >= 2 && res.method === 'flood') { var alone = oneClickRoom(ink, W, H, sx, sy, mk({ partOpenings: true })); if (alone.ok && alone.method === 'parted') { res = alone; n = o.numbersIn(res.poly); } }
    if (n >= 2) {
      var widths = [5, 6.5, 8];
      for (var i = 0; i < widths.length; i++) {
        if (widths[i] <= (o.doorFt || 3.5)) continue;
        var wide = oneClickRoom(ink, W, H, sx, sy, mk({ partOpenings: true, maxDoorFt: widths[i] }));
        if (wide.ok && wide.method === 'parted' && o.numbersIn(wide.poly) === 1) { wide.wideFt = widths[i]; return wide; }
      }
    }
    return res;
  }

  /* ---------- scoring outlines against answers, the built-in questions for a model, and spoken commands ---------- */
  /** Intersection over union of two outlines: 1 is the same shape, 0 is no overlap. */
  function outlineIoU(a, b) { var o = overlapArea(a, b).area, u = polyArea(a) + polyArea(b) - o; return u > 0 ? o / u : 0; }
  /** Up to n points well inside an outline, deepest first: where a person would click to outline the room. */
  function interiorPoints(poly, n) {
    var x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, i, j, pts = [], G = 28;
    for (i = 0; i < poly.length; i++) { x0 = Math.min(x0, poly[i][0]); x1 = Math.max(x1, poly[i][0]); y0 = Math.min(y0, poly[i][1]); y1 = Math.max(y1, poly[i][1]); }
    for (i = 0; i < G; i++) for (j = 0; j < G; j++) {
      var x = x0 + (x1 - x0) * (i + 0.5) / G, y = y0 + (y1 - y0) * (j + 0.5) / G; if (!pointInPoly(x, y, poly)) continue;
      var d = 1e9; for (var k = 0; k < poly.length; k++) { var a = poly[k], b = poly[(k + 1) % poly.length]; d = Math.min(d, distToSegment(x, y, a[0], a[1], b[0], b[1])); }
      pts.push([x, y, d]);
    }
    pts.sort(function (p, q) { return q[2] - p[2]; });
    var out = [], gap = Math.max(x1 - x0, y1 - y0) / 6;
    for (i = 0; i < pts.length && out.length < (n || 5); i++) { if (out.every(function (o) { return Math.hypot(o[0] - pts[i][0], o[1] - pts[i][1]) >= gap; })) out.push([pts[i][0], pts[i][1]]); }
    return out;
  }
  /** Sums a list of {iou, areaErrPct} into what a benchmark reports. */
  function scoreSummary(rows, floor) {
    floor = floor || 0.9; var done = rows.filter(function (r) { return r.iou != null; });
    if (!done.length) return { rooms: 0, missed: rows.length, mean: 0, worst: 0, low: 0, meanAreaErr: 0 };
    var sum = 0, worst = 1, low = 0, err = 0;
    done.forEach(function (r) { sum += r.iou; if (r.iou < worst) worst = r.iou; if (r.iou < floor) low++; err += Math.abs(r.areaErrPct || 0); });
    return { rooms: done.length, missed: rows.length - done.length, mean: sum / done.length, worst: worst, low: low, meanAreaErr: err / done.length };
  }
  /**
   * Questions with known answers, for trying a model before relying on it. scale: lines of one sheet and the line that
   * states the main drawing's scale (0 = none does). rooms: pieces of text from one plan and which are room labels.
   */
  var MODEL_CASES = {
    scale: [
      { lines: ['FIRST FLOOR PLAN', 'SCALE: 1/8" = 1\'-0"', 'DRAWN BY: KM', 'DATE: 03/14/2025', 'SHEET A-101', 'PROJECT NO. 2417'], line: 2 },
      { lines: ['ENLARGED TOILET ROOM PLAN', 'A-401', '1/4" = 1\'-0"', 'NORTH', 'ISSUED FOR PERMIT', 'REV 2 04/02/2025'], line: 3 },
      { lines: ['GRADING PLAN', 'C-200', '1" = 20\'', 'CONTOUR INTERVAL 1 FT', 'BENCHMARK ELEV 102.50'], line: 3 },
      { lines: ['DOOR AND FRAME PLAN', '3\'-0" x 7\'-0" HM', 'SCALE: 3/16" = 1\'-0"', 'SEE SPEC 08 11 13', '1 HR RATED'], line: 3 },
      { lines: ['GROUND FLOOR PLAN', 'SCALE 1:100', 'ALL DIMENSIONS IN MILLIMETRES', 'DO NOT SCALE DRAWING'], line: 2 },
      { lines: ['FLOOR PLAN - LEVEL 2', 'SCALE: 1/8" = 1\'-0"', 'DETAIL 3 - DOOR JAMB', 'SCALE: 3" = 1\'-0"', 'A-102'], line: 2 },
      { lines: ['GENERAL NOTES', '1. VERIFY ALL DIMENSIONS IN FIELD.', '2. COORDINATE WITH MEP DRAWINGS.', 'SHEET G-001', 'ABBREVIATIONS'], line: 0 }
    ],
    rooms: [
      { items: ['OFFICE', '101', 'CORRIDOR', '100', 'BREAK ROOM', '105', '12\'-6"', 'SEE A-501 FOR PARTITION TYPES', 'FLOOR PLAN', 'A-101', 'TYP.'], rooms: ['OFFICE', '101', 'CORRIDOR', '100', 'BREAK ROOM', '105'] },
      { items: ['LOBBY', '001', 'MECH', '002', 'ELEC.', '003', 'JAN.', '004', 'UP', 'DN', '1 HR', 'FEC', 'ALIGN', '8\'-0" AFF', 'CONFERENCE', '005'], rooms: ['LOBBY', '001', 'MECH', '002', 'ELEC.', '003', 'JAN.', '004', 'CONFERENCE', '005'] },
      { items: ['KITCHEN', 'DINING', 'LIVING ROOM', 'BEDROOM 1', 'BEDROOM 2', 'BATH', 'W.I.C.', 'REF', 'DW', 'W/D', '36" RANGE', '10\'-0" CLG', 'SCALE: 1/4" = 1\'-0"'], rooms: ['KITCHEN', 'DINING', 'LIVING ROOM', 'BEDROOM 1', 'BEDROOM 2', 'BATH', 'W.I.C.'] }
    ]
  };
  /** Marks what a model named against what is right. named and right are lists of strings; case and spacing are ignored. */
  function scoreNamed(named, right) {
    var key = function (t) { return String(t).trim().toUpperCase().replace(/\s+/g, ' '); }, want = {}, got = {}, hit = 0, wrong = 0;
    right.forEach(function (t) { want[key(t)] = 1; });
    named.forEach(function (t) { var k = key(t); if (got[k]) return; got[k] = 1; if (want[k]) hit++; else wrong++; });
    return { hit: hit, wrong: wrong, missed: Object.keys(want).length - hit, of: Object.keys(want).length };
  }
  /** True only for an address on this computer. Sound for spoken commands is never sent anywhere else. */
  function isLocalUrl(u) {
    try { var x = new URL(String(u)); if (x.protocol !== 'http:' && x.protocol !== 'https:') return false; var hn = x.hostname.toLowerCase(); return hn === 'localhost' || hn === '127.0.0.1' || hn === '[::1]' || hn === '::1' || /\.localhost$/.test(hn); } catch (e) { return false; }
  }
  var NUM_WORDS = { zero: 0, oh: 0, one: 1, a: 1, an: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, eighty: 80, hundred: 100 };
  function spokenNumber(w) { if (/^\d+(\.\d+)?$/.test(w)) return +w; return Object.prototype.hasOwnProperty.call(NUM_WORDS, w) ? NUM_WORDS[w] : null; }
  /** "one eighth" -> "1/8", "three sixteenths" -> "3/16", "quarter" -> "1/4". Returns null if the words are not a fraction. */
  function spokenFraction(words) {
    var den = { half: 2, halves: 2, quarter: 4, quarters: 4, fourth: 4, fourths: 4, eighth: 8, eighths: 8, sixteenth: 16, sixteenths: 16, 'thirty-second': 32, 'thirty-seconds': 32 };
    if (words.length === 1 && den[words[0]]) return '1/' + den[words[0]];
    if (words.length === 2 && den[words[1]] && spokenNumber(words[0]) != null) return spokenNumber(words[0]) + '/' + den[words[1]];
    if (words.length === 1 && /^\d+\/\d+$/.test(words[0])) return words[0];
    return null;
  }
  function editDistance(a, b) {
    var m = a.length, n = b.length, prev = [], cur = [], i, j;
    for (j = 0; j <= n; j++) prev[j] = j;
    for (i = 1; i <= m; i++) {
      cur = [i];
      for (j = 1; j <= n; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a.charCodeAt(i - 1) === b.charCodeAt(j - 1) ? 0 : 1));
      prev = cur;
    }
    return prev[n];
  }
  var DIGIT_WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'];
  /** A phrase as its letters only, a lone digit written as its word ("Room 2" -> "roomtwo"), for comparing by sound-alike spelling. */
  function soundKey(t) { return String(t || '').toLowerCase().replace(/\b(\d)\b/g, function (_, d) { return ' ' + DIGIT_WORDS[+d] + ' '; }).replace(/[^a-z0-9]/g, ''); }
  /**
   * The one name closest to what a recogniser heard, for a mishearing such as "Rim tool" or "Room 2" for "Room tool".
   * items: [{forms: [ways of saying it]}]. Returns {index, score, form} only when one item is clearly closest: at least
   * min alike (default 0.72; 0.85 for what was heard in under six letters) and 0.08 clear of the next item. Otherwise
   * null, and nothing is guessed.
   */
  function spokenClosest(heard, items, min) {
    var keys = (Array.isArray(heard) ? heard : [heard]).map(soundKey).filter(function (k) { return k.length >= 3; });
    if (!keys.length) return null;
    var best = null, next = 0;
    items.forEach(function (it, index) {
      var top = 0, form = '';
      (it.forms || []).forEach(function (f) { var fk = soundKey(f); if (!fk) return; keys.forEach(function (k) { var sc = 1 - editDistance(k, fk) / Math.max(k.length, fk.length); if (k.length < 6 && sc < 0.85) return; if (sc > top) { top = sc; form = f; } }); });   // a short word one letter off another ("well", "wall") is too little to go on
      if (!best || top > best.score) { if (best) next = Math.max(next, best.score); best = { index: index, score: top, form: form }; } else next = Math.max(next, top);
    });
    return best && best.score >= (min || 0.72) && best.score - next >= 0.08 ? best : null;
  }
  /**
   * Turns what a speech recogniser heard into the words the action finder takes when typed: "Room tool." -> "room",
   * "Set the scale to one eighth inch equals one foot" -> scale 1/8" = 1'-0", "show only the carpet" -> "only carpet".
   * It only rewrites words; what the words then do is decided, and where needed confirmed, by the finder.
   */
  function spokenCommand(text) {
    var t = String(text || '').toLowerCase().replace(/[“”]/g, '"').replace(/[‘’]/g, "'").replace(/[.,!?;]+(\s|$)/g, ' ').replace(/\s+/g, ' ').trim();
    t = t.replace(/^"([^"]*)"$/, '$1').replace(/^(?:please |okay |ok |hey |now )+/, '').replace(/ please$/, '').trim();
    var m;
    if ((m = /^(?:set |change |make )?(?:the |this sheet'?s? )?scale (?:to |is |at |of )?(.+)$/.exec(t))) {
      // a recogniser often writes the scale out in symbols (1/8" = 1 foot): read those as the words they stand for
      var body = m[1].replace(/(\d+\/\d+)(?:st|nd|rd|ths|th)\b/g, '$1').replace(/"/g, ' inch ').replace(/(\d)\s*'/g, '$1 foot ').replace(/=/g, ' equals ')
        .replace(/\b(\d+)\s+(?:over|by)\s+(\d+)\b/g, '$1/$2').replace(/-/g, ' ').replace(/\bof an?\b/g, ' ').replace(/\binches\b|\binch\b|\bin\b/g, ' inch ').replace(/\bfeet\b|\bfoot\b|\bft\b/g, ' foot ').replace(/\s+/g, ' ').trim();
      var ratio = /^(\S+) (?:to|colon) (.+)$/.exec(body);
      if (ratio && !/inch|foot/.test(body)) { var ra = spokenNumber(ratio[1]), rb = ratio[2].split(' ').reduce(function (acc, w) { var v = spokenNumber(w); return acc == null || v == null ? null : (v === 100 && acc ? acc * 100 : acc + v); }, 0); if (ra != null && rb) return 'scale ' + ra + ':' + rb; }
      var sides = body.split(/ (?:equals|equal|is|to|per|=) /);
      if (sides.length === 2) {
        var side = function (sv) {
          var w = sv.split(' ').filter(Boolean), unit = w[w.length - 1] === 'inch' ? '"' : w[w.length - 1] === 'foot' ? "'" : '';
          if (unit) w.pop();
          var whole = null, frac = null;
          if (w.length && (frac = spokenFraction(w.slice(-2))) && w.length >= 2) w = w.slice(0, -2); else if (w.length && (frac = spokenFraction(w.slice(-1)))) w = w.slice(0, -1); else frac = null;
          if (w[w.length - 1] === 'and') w.pop();
          if (w.length) { whole = w.reduce(function (acc, x) { var v = spokenNumber(x); return acc == null || v == null ? null : (v === 100 && acc ? acc * 100 : acc + v); }, 0); if (whole == null) return null; }
          if (whole == null && frac == null) return null;
          return { text: (whole != null && !(frac && whole === 0) ? whole : '') + (whole != null && frac ? ' ' : '') + (frac || ''), unit: unit };
        };
        var L = side(sides[0]), R = side(sides[1]);
        if (L && R) { var lu = L.unit || '"', ru = R.unit || "'"; return 'scale ' + L.text + lu + ' = ' + R.text + (ru === "'" ? "'-0\"" : ru).replace(/^'-0"$/, R.text.indexOf('/') < 0 && +R.text > 1 ? "'" : "'-0\""); }
      }
      return 'scale ' + m[1];
    }
    if (/^approve (?:all|everything|them all|all pending|all of them|the lot)$/.test(t)) return 'approve all';
    if ((m = /^(?:show only|only show|isolate|just show|only) (?:the )?(.+)$/.exec(t))) return 'only ' + m[1];
    if ((m = /^(hide|show) (?:the )?(.+)$/.exec(t))) return m[1] + ' ' + m[2];
    if (/^(?:switch to |use |show )?(?:metric|metres|meters)(?: units)?$/.test(t)) return 'metric';
    if (/^(?:switch to |use |show )?(?:imperial|feet|feet and inches)(?: units)?$/.test(t)) return 'imperial';
    if ((m = /^(?:(\S+) (?:sheets?|panes?)(?: side by side)?|side by side (\S+)|(single|one) sheet(?: at a time)?)$/.exec(t))) { var pn = m[3] ? 1 : spokenNumber(m[1] || m[2]); if (pn === 1 || pn === 2 || pn === 4) return 'side by side ' + pn; }
    t = t.replace(/^(?:go to |open |switch to |select |pick |choose |use |start |take me to )+/, '').replace(/^the /, '').replace(/ (?:tool|tab|panel)$/, '');
    if ((m = /^sheet (.+)$/.exec(t))) t = m[1];
    return t;
  }

  /**
   * Parts a closed space into the rooms it is made of, going by the walls alone (no room numbers needed). A room is
   * somewhere a circle as wide as a door fits; two such places that meet only through a narrower gap, in a wall no
   * deeper than a wall is thick, are two rooms. Furniture and lettering standing free in the space are looked through;
   * a free-standing wall is not. A passage too narrow for the circle but too long to be a doorway (a 3 ft hall) is a
   * space of its own. Returns the part around (sx, sy) in the shape flood() returns, or null when the space is one room.
   *   opts: maxDoorFt (3.5), maxWallFt (1.5), minCutFt2 (25), hallFt2 (12)
   */
  function partByWidth(ink, W, H, res, sx, sy, pxPerFt, opts) {
    opts = opts || {};
    var r = (opts.maxDoorFt || 3.5) * pxPerFt / 2, wallPx = (opts.maxWallFt || 1.5) * pxPerFt, ft2 = pxPerFt * pxPerFt;
    if (r < 4) return null;                                             // too coarse a picture to tell a doorway from a wall
    var x0 = Math.max(0, res.minX - 1), y0 = Math.max(0, res.minY - 1), x1 = Math.min(W - 1, res.maxX + 1), y1 = Math.min(H - 1, res.maxY + 1);
    var bw = x1 - x0 + 1, bh = y1 - y0 + 1, n = bw * bh, inS = new Uint8Array(n), x, y, i, j, k, q, head, tail;
    for (y = 0; y < bh; y++) for (x = 0; x < bw; x++) inS[y * bw + x] = res.region[(y + y0) * W + x + x0];
    var queue = new Int32Array(n), N4 = [-1, 1, -bw, bw];
    // 1. what stands free inside the space: lettering, fixtures and furniture are looked through, a long thin island is a wall
    var mark = new Uint8Array(n);                                       // 1 = joined to the walls around the space
    head = tail = 0;
    var push = function (p) { if (!inS[p] && !mark[p]) { mark[p] = 1; queue[tail++] = p; } };
    for (x = 0; x < bw; x++) { push(x); push((bh - 1) * bw + x); }
    for (y = 0; y < bh; y++) { push(y * bw); push(y * bw + bw - 1); }
    while (head < tail) { i = queue[head++]; x = i % bw; if (x > 0) push(i - 1); if (x < bw - 1) push(i + 1); if (i >= bw) push(i - bw); if (i < n - bw) push(i + bw); }
    var solid = new Uint8Array(n), isle = false; for (i = 0; i < n; i++) { solid[i] = inS[i] || mark[i] ? 1 : 0; if (!solid[i]) isle = true; }
    var dIn = isle ? chamfer(solid, bw, bh, 3 * Math.ceil(wallPx) + 24) : null;      // how deep inside its island each island pixel is
    for (i = 0; i < n; i++) {
      if (inS[i] || mark[i]) continue;
      head = tail = 0; mark[i] = 2; queue[tail++] = i; var hx0 = bw, hx1 = 0, hy0 = bh, hy1 = 0;
      while (head < tail) {
        j = queue[head++]; x = j % bw; y = (j - x) / bw; if (x < hx0) hx0 = x; if (x > hx1) hx1 = x; if (y < hy0) hy0 = y; if (y > hy1) hy1 = y;
        for (k = 0; k < 4; k++) { q = j + N4[k]; if (q < 0 || q >= n || (k < 2 && ((q / bw) | 0) !== y)) continue; if (!inS[q] && !mark[q]) { mark[q] = 2; queue[tail++] = q; } }
      }
      // a wall standing free between two openings is a solid bar: at least as long as a door is wide, about 2 in. to a wall's
      // thickness through. Lettering (thin strokes), fixtures and furniture (short, or thick) are looked through.
      var long = Math.max(hx1 - hx0, hy1 - hy0) + 1, deepest = 0; for (j = 0; j < tail; j++) if (dIn[queue[j]] > deepest) deepest = dIn[queue[j]];
      var thick = Math.max(1, 2 * deepest / 3 - 1), isWall = long >= 2.5 * pxPerFt && thick >= Math.max(2.5, 0.18 * pxPerFt) && thick <= wallPx && tail / long <= wallPx;
      if (!isWall) for (j = 0; j < tail; j++) inS[queue[j]] = 1;
    }
    // 2. where a circle as wide as a door fits
    var src = new Uint8Array(n); for (i = 0; i < n; i++) src[i] = inS[i] ? 0 : 1;
    var dt = chamfer(src, bw, bh, 3 * Math.ceil(r * 1.15) + 24), need = Math.round(3 * r);     // measured far enough to tell a roomy place (1.15 r, below)
    var lab = new Int32Array(n), dist = new Int32Array(n), labels = 0, N8 = [-1, 1, -bw, bw, -bw - 1, -bw + 1, bw - 1, bw + 1];
    head = tail = 0;
    for (i = 0; i < n; i++) {
      if (lab[i] || !inS[i] || dt[i] < need) continue;
      labels++; var from = tail; lab[i] = labels; queue[tail++] = i;
      for (var h2 = from; h2 < tail; h2++) { j = queue[h2]; x = j % bw; for (k = 0; k < 4; k++) { q = j + N4[k]; if (q < 0 || q >= n || (k === 0 && x === 0) || (k === 1 && x === bw - 1)) continue; if (!lab[q] && inS[q] && dt[q] >= need) { lab[q] = labels; queue[tail++] = q; } } }
    }
    if (labels < 2) return null;
    // a wide place only counts as a room if it is comfortably wider than a door somewhere (a sliver that just fits is not one)
    var roomy = new Uint8Array(labels + 1), comfy = Math.round(3 * r * 1.15), real = 0;
    for (i = 0; i < n; i++) if (lab[i] && dt[i] >= comfy && !roomy[lab[i]]) { roomy[lab[i]] = 1; real++; }
    if (real < 2) return null;
    var keepAt = 0; for (j = 0; j < tail; j++) { i = queue[j]; if (roomy[lab[i]]) queue[keepAt++] = i; else lab[i] = 0; }
    tail = keepAt;
    // 3. every other part of the space goes to the wide place it is nearest to, walking inside the space
    var cores = labels;
    while (head < tail) {
      i = queue[head++]; x = i % bw;
      for (k = 0; k < 8; k++) {
        if ((x === 0 && (k === 0 || k === 4 || k === 6)) || (x === bw - 1 && (k === 1 || k === 5 || k === 7))) continue;
        q = i + N8[k]; if (q < 0 || q >= n || lab[q] || !inS[q]) continue;
        if (k >= 4 && !inS[i + (k === 4 || k === 6 ? -1 : 1)] && !inS[i + (k < 6 ? -bw : bw)]) continue;   // never between two ink corners
        lab[q] = lab[i]; dist[q] = dist[i] + 1; queue[tail++] = q;
      }
    }
    // 4. a passage that is far from every wide place and touches more than one of them is a space of its own (a narrow hall)
    // (far = not under any door-wide circle: measured straight from the wide places, so a circle's reach through a doorway stays small)
    var csrc = new Uint8Array(n); for (j = 0; j < tail; j++) if (dist[queue[j]] === 0) csrc[queue[j]] = 1;
    var dc = chamfer(csrc, bw, bh, 3 * Math.ceil(r) + 24), D = Math.round(3 * r) + 4, seen = new Uint8Array(n), q2 = new Int32Array(n);
    for (i = 0; i < n; i++) {
      if (!inS[i] || seen[i] || dc[i] <= D) continue;
      var t2 = 0, h3 = 0, touch = {}, nt = 0; seen[i] = 1; q2[t2++] = i;
      while (h3 < t2) {
        j = q2[h3++]; x = j % bw;
        for (k = 0; k < 4; k++) { q = j + N4[k]; if (q < 0 || q >= n || (k === 0 && x === 0) || (k === 1 && x === bw - 1) || !inS[q]) continue;
          if (dc[q] <= D) { if (!touch[lab[q]]) { touch[lab[q]] = 1; nt++; } } else if (!seen[q]) { seen[q] = 1; q2[t2++] = q; } }
      }
      if (nt >= 2 && t2 >= (opts.hallFt2 || 12) * ft2) { labels++; for (j = 0; j < t2; j++) lab[q2[j]] = labels; }
    }
    // 5. where two parts meet: how long the meeting is, how wide the gap, and how deep the wall it passes through
    var meet = {}, area = new Float64Array(labels + 1), a, b, key, m;
    var note = function (p, p2) {
      a = lab[p]; b = lab[p2]; if (!a || !b || a === b) return;
      key = a < b ? a + ':' + b : b + ':' + a; m = meet[key] || (meet[key] = { a: Math.min(a, b), b: Math.max(a, b), len: 0, gap: 1e9, half: 0 });
      m.len++; if (dist[p] + dist[p2] + 1 < m.gap) m.gap = dist[p] + dist[p2] + 1; if (dt[p] > m.half) m.half = dt[p]; if (dt[p2] > m.half) m.half = dt[p2];
    };
    for (y = 0; y < bh; y++) for (x = 0; x < bw; x++) { i = y * bw + x; if (!lab[i]) continue; area[lab[i]]++; if (x < bw - 1) note(i, i + 1); if (y < bh - 1) note(i, i + bw); }
    var root = new Int32Array(labels + 1); for (i = 0; i <= labels; i++) root[i] = i;
    var find = function (v) { while (root[v] !== v) { root[v] = root[root[v]]; v = root[v]; } return v; };
    var join = function (u, v) { u = find(u); v = find(v); if (u !== v) { root[v] = u; area[u] += area[v]; } };
    var keys = Object.keys(meet);
    keys.forEach(function (kk) {
      m = meet[kk]; if (m.a > cores || m.b > cores) return;              // a hall keeps to itself
      var half = m.half / 3, deep = m.gap - 2 * Math.sqrt(Math.max(0, r * r - half * half));
      m.deep = deep;
      if (deep > wallPx + 2) join(m.a, m.b);                             // a pinch in one room, not a doorway through a wall
    });
    // 6. a part too small to be a room goes with the part it shares most of its edge with, unless it is the one clicked
    var si = (sy - y0) * bw + (sx - x0), mine = lab[si]; if (!mine) return null;
    var minRoom = (opts.minCutFt2 || 25) * ft2, changed = true;
    while (changed) {
      changed = false;
      for (var L = 1; L <= labels; L++) {
        if (find(L) !== L || L === find(mine) || area[L] >= minRoom) continue;
        var best = 0, bestLen = 0, sums = {};
        keys.forEach(function (kk) { m = meet[kk]; var u = find(m.a), v = find(m.b); if (u === v) return; var o = u === L ? v : v === L ? u : 0; if (!o) return; sums[o] = (sums[o] || 0) + m.len; if (sums[o] > bestLen) { bestLen = sums[o]; best = o; } });
        if (best) { join(best, L); changed = true; }
      }
    }
    mine = find(mine);
    var blk = new Uint8Array(W * H), kept = 0; for (i = 0; i < blk.length; i++) blk[i] = 1;
    for (y = 0; y < bh; y++) for (x = 0; x < bw; x++) { i = y * bw + x; if (lab[i] && find(lab[i]) === mine && res.region[(y + y0) * W + x + x0]) { blk[(y + y0) * W + x + x0] = 0; kept++; } }
    if (res.count - kept < Math.max(minRoom, 0.08 * res.count)) return null;
    var out = flood(blk, W, H, sx, sy), wallDeep = 0;
    keys.forEach(function (kk) { m = meet[kk]; if (m.deep == null) return; var u = find(m.a), v = find(m.b); if (u !== v && (u === mine || v === mine) && m.deep > wallDeep) wallDeep = m.deep; });
    // the cut is mid-wall: how far the room pokes into each doorway (the depth found above runs a little short, so allow a margin)
    out.step = Math.min(wallPx / 2, Math.max(0, wallDeep) / 2 + 0.2 * pxPerFt) + 3;
    return out.count > 0 && !out.touchesBorder ? out : null;
  }

  /**
   * One-click room: flood from the click, bounded by the drawing's own ink.
   * If the plain flood escapes (an opening with no door drawn), retry with openings sealed at
   * growing widths, then grow the sealed region back out to the wall faces.
   * opts: pxPerFt, maxDoorFt (default 3.5), minAreaFt2 (default 4), dist (optional cached chamfer of ink),
   *       boundary 'face' (default) or 'centre', lum (luminance map, enables filled areas), tidy (default true)
   *       partOpenings: a closed space made of rooms joined through door-width openings with no door drawn is parted
   *       at those openings and the room around the click is returned (method 'parted'). By default this goes by the
   *       walls alone (see partByWidth). true: the caller has room numbers to go on, so a deeper gap also counts and
   *       closing every door-width gap is tried as well. false: never part.
   * Returns {ok, poly, method, sealFt} or {ok:false, reason: 'ink'|'open'|'tiny'|'hollow'}.
   */
  function oneClickRoom(ink, W, H, sx, sy, opts) {
    opts = opts || {};
    var pxPerFt = opts.pxPerFt || 20, maxDoorFt = opts.maxDoorFt || 3.5;
    var total = W * H, limit = total * 0.5;
    var seed = nearestFree(ink, W, H, sx | 0, sy | 0, 3);
    var minPx = (opts.minAreaFt2 == null ? 4 : opts.minAreaFt2) * pxPerFt * pxPerFt;
    var res = null, method = 'flood', sealFt = 0, bounded = true;
    sx |= 0; sy |= 0;
    if (!seed && opts.lum && sx >= 0 && sy >= 0 && sx < W && sy < H) {
      // the click is deep inside something dark: a solid-filled area such as a planting bed or a poche zone.
      // Follow the fill itself, by tone, and accept it only if it is a compact shape and not a wall network.
      var L = opts.lum, tone = L[sy * W + sx], tol = opts.fillTol || 26, other = new Uint8Array(total), k;
      for (k = 0; k < total; k++) other[k] = Math.abs(L[k] - tone) > tol ? 1 : 0;
      var f = flood(other, W, H, sx, sy), fw = f.maxX - f.minX + 1, fh = f.maxY - f.minY + 1;
      if (!f.touchesBorder && f.count < limit && f.count >= minPx && Math.min(fw, fh) >= 1.5 * pxPerFt && f.count > fw * fh * 0.2) { res = f; method = 'fill'; }
    }
    if (!res) {
      if (!seed) return { ok: false, reason: 'ink' };
      res = flood(ink, W, H, seed[0], seed[1]);
      bounded = !res.touchesBorder && res.count < limit;
    }
    if (!bounded || (opts.sealFt && method !== 'fill')) {
      // opening widths to seal, in feet; the radius is half the width plus a margin for chamfer error.
      // opts.sealFt forces one width even when the space is closed, to part rooms joined through a doorway
      var steps = opts.sealFt ? [opts.sealFt] : [1, 2, 3.5, 5], maxR = Math.ceil(steps[steps.length - 1] * pxPerFt * 0.54) + 1;
      var dist = opts.dist || chamfer(ink, W, H, 3 * maxR + 12);
      var found = null;
      for (var si = 0; si < steps.length && !found; si++) {
        var r = Math.max(2, Math.round(steps[si] * pxPerFt * 0.54));
        var sealed = new Uint8Array(total), lim = 3 * r, i;
        for (i = 0; i < total; i++) sealed[i] = dist[i] < lim ? 1 : 0;
        var s2 = nearestFree(sealed, W, H, seed[0], seed[1], r + 3);
        if (!s2) continue;
        var core = flood(sealed, W, H, s2[0], s2[1]);
        if (core.touchesBorder || core.count >= limit) continue;
        // grow the sealed core back out by r - 1, never onto ink
        var bx0 = Math.max(0, core.minX - r - 1), by0 = Math.max(0, core.minY - r - 1);
        var bx1 = Math.min(W - 1, core.maxX + r + 1), by1 = Math.min(H - 1, core.maxY + r + 1);
        var bw = bx1 - bx0 + 1, bh = by1 - by0 + 1, sub = new Uint8Array(bw * bh), x, y;
        for (y = 0; y < bh; y++) for (x = 0; x < bw; x++) sub[y * bw + x] = core.region[(y + by0) * W + x + bx0];
        var dBack = chamfer(sub, bw, bh, 3 * r + 12), grown = new Uint8Array(total), back = 3 * (r - 1);
        for (i = 0; i < total; i++) grown[i] = 1;
        for (y = 0; y < bh; y++) for (x = 0; x < bw; x++) {
          var gi = (y + by0) * W + x + bx0;
          if (dBack[y * bw + x] <= back && !ink[gi]) grown[gi] = 0;
        }
        var fin = flood(grown, W, H, s2[0], s2[1]);
        if (fin.count > 0 && !fin.touchesBorder && fin.count < limit) { found = fin; sealFt = steps[si]; }
      }
      if (!found) return { ok: false, reason: 'open' };
      res = found; method = 'sealed';
    }
    if (res.count < minPx) return { ok: false, reason: 'tiny' };
    // a closed space that is really several rooms joined through openings with no door drawn: if closing every opening up
    // to a door's width leaves a clearly smaller space around the click, that smaller space is the room
    var joined = 0;
    if (method !== 'fill' && !opts.sealFt && opts.partOpenings !== false) {
      // first by the walls alone; with room numbers to go on (partOpenings true) a deeper gap still counts as a doorway
      var pw = partByWidth(ink, W, H, res, seed[0], seed[1], pxPerFt, { maxDoorFt: maxDoorFt, maxWallFt: opts.partOpenings === true ? Math.max(4, opts.maxWallFt || 0) : opts.maxWallFt });
      if (pw && pw.count >= minPx) { joined = res.count; res = pw; method = 'parted'; }
      else if (bounded && method === 'flood' && opts.partOpenings === true && opts.sealFallback !== false) {
        var o2 = {}, ok2; for (ok2 in opts) o2[ok2] = opts[ok2];
        o2.sealFt = maxDoorFt; o2.partOpenings = false;
        var part = oneClickRoom(ink, W, H, sx, sy, o2), cut = part.ok ? res.count - part.pixels : 0;
        if (part.ok && part.pixels >= minPx && cut >= Math.max(25 * pxPerFt * pxPerFt, 0.08 * res.count)) { part.method = 'parted'; part.joined = res.count; return part; }
      }
    }
    if (opts.tidy !== false) closeRegion(res, W, H, 2);
    if (opts.boundary === 'centre') growToCentre(res, ink, W, H, Math.max(3, Math.ceil(1.5 * pxPerFt)), Math.max(2, Math.round(0.4 * pxPerFt)));
    var ring = traceOuter(res.region, W, H, res);
    // a region that wraps around other spaces (the sheet around a building) is mostly hole: refuse it
    var spansSheet = (res.maxX - res.minX) > W * 0.8 && (res.maxY - res.minY) > H * 0.8;
    if (spansSheet || res.count < polyArea(ring) * 0.5) return { ok: false, reason: 'hollow' };
    var poly = simplify(ring, opts.eps || 1.3, true);
    poly = straightenOpenings(poly, (maxDoorFt + 1.2) * pxPerFt, 2.5);
    if (method === 'parted' && res.step && opts.boundary !== 'centre') poly = dropDoorSteps(poly, (maxDoorFt + 1.2) * pxPerFt, res.step);
    poly = dropCollinear(poly, 1.0);
    if (poly.length < 3 || polyArea(poly) < minPx) return { ok: false, reason: 'tiny' };
    return { ok: true, poly: poly, method: method, sealFt: sealFt, pixels: res.count, joined: joined || undefined };
  }

  /* ---------- symbol search ---------- */

  function integral(ink, W, H) {
    var S = new Uint32Array((W + 1) * (H + 1));
    for (var y = 0; y < H; y++) {
      var run = 0;
      for (var x = 0; x < W; x++) {
        run += ink[y * W + x];
        S[(y + 1) * (W + 1) + x + 1] = S[y * (W + 1) + x + 1] + run;
      }
    }
    return S;
  }
  function dilate3(ink, W, H) {
    var out = new Uint8Array(W * H);
    for (var y = 0; y < H; y++) for (var x = 0; x < W; x++) {
      if (!ink[y * W + x]) continue;
      for (var dy = -1; dy <= 1; dy++) for (var dx = -1; dx <= 1; dx++) {
        var nx = x + dx, ny = y + dy;
        if (nx >= 0 && ny >= 0 && nx < W && ny < H) out[ny * W + nx] = 1;
      }
    }
    return out;
  }

  /**
   * Find every copy of the symbol inside box {x, y, w, h}, at 0, 90, 180 and 270 degrees.
   * Score = the lower of: share of the example's ink found at the spot, and share of the spot's ink
   * explained by the example. cache may carry {S, inkD} between calls on the same sheet.
   */
  function findSymbol(ink, W, H, box, opts, cache) {
    opts = opts || {}; cache = cache || {};
    var minScore = opts.minScore || 0.86;
    var bx = Math.max(0, box.x | 0), by = Math.max(0, box.y | 0);
    var bx1 = Math.min(W, Math.ceil(box.x + box.w)), by1 = Math.min(H, Math.ceil(box.y + box.h));
    var x, y, minX = W, minY = H, maxX = -1, maxY = -1;
    for (y = by; y < by1; y++) for (x = bx; x < bx1; x++) if (ink[y * W + x]) {
      if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y;
    }
    if (maxX < 0) return { error: 'empty', matches: [] };
    var tw = maxX - minX + 1, th = maxY - minY + 1, base = [];
    for (y = 0; y < th; y++) for (x = 0; x < tw; x++) if (ink[(y + minY) * W + x + minX]) base.push([x, y]);
    if (base.length < 10) return { error: 'empty', matches: [] };
    if (tw > 400 || th > 400) return { error: 'large', matches: [] };
    // a bare line or a solid block would match all over the sheet
    if (Math.min(tw, th) <= 3 || (!opts.allowSolid && base.length > tw * th * 0.8)) return { error: 'plain', matches: [] };
    var S = cache.S || (cache.S = integral(ink, W, H));
    var inkD = cache.inkD || (cache.inkD = dilate3(ink, W, H));
    var K = base.length, found = [];
    var turns = opts.mirror === false ? 4 : 8;       // four rotations, then the same four mirrored (door swings come both ways)
    for (var turn = 0; turn < turns; turn++) {
      var rot = turn % 4, flip = turn >= 4;
      if (rot && opts.rotations === false) continue;   // only as drawn (and its mirror image, unless that is off too)
      var w = rot % 2 ? th : tw, h = rot % 2 ? tw : th;
      var offs = base.map(function (q) {
        var p = flip ? [tw - 1 - q[0], q[1]] : q;
        if (rot === 0) return [p[0], p[1]];
        if (rot === 1) return [th - 1 - p[1], p[0]];
        if (rot === 2) return [tw - 1 - p[0], th - 1 - p[1]];
        return [p[1], tw - 1 - p[0]];
      });
      var tmplD = new Uint8Array((w + 2) * (h + 2));
      offs.forEach(function (o) {
        for (var dy = 0; dy <= 2; dy++) for (var dx = 0; dx <= 2; dx++) tmplD[(o[1] + dy) * (w + 2) + o[0] + dx] = 1;
      });
      var step = Math.max(1, Math.floor(K / 48)), sample = [];
      for (var si = 0; si < K; si += step) sample.push(offs[si][1] * W + offs[si][0]);
      var flat = offs.map(function (o) { return o[1] * W + o[0]; });
      var lo = K * 0.7, hi = K * 1.5 + 8, allowMiss = Math.floor(sample.length * 0.25);
      for (y = 0; y + h <= H; y++) {
        var rowA = y * (W + 1), rowB = (y + h) * (W + 1);
        for (x = 0; x + w <= W; x++) {
          var cnt = S[rowB + x + w] - S[rowA + x + w] - S[rowB + x] + S[rowA + x];
          if (cnt < lo || cnt > hi) continue;
          var p0 = y * W + x, miss = 0, q;
          for (q = 0; q < sample.length; q++) if (!inkD[p0 + sample[q]] && ++miss > allowMiss) break;
          if (miss > allowMiss) continue;
          var hit = 0;
          for (q = 0; q < K; q++) if (inkD[p0 + flat[q]]) hit++;
          var precision = hit / K;
          if (precision < minScore) continue;
          var explained = 0;
          for (var yy = 0; yy < h; yy++) for (var xx = 0; xx < w; xx++) {
            if (ink[p0 + yy * W + xx] && tmplD[(yy + 1) * (w + 2) + xx + 1]) explained++;
          }
          var recall = cnt ? explained / cnt : 0, score = Math.min(precision, recall);
          if (score < minScore) continue;
          if (opts.isolated) {
            // a symbol on a fill stands alone: the ring just outside its box must be mostly empty,
            // or this is only a piece of a larger shape
            var ringInk = 0, ringN = 0, rx0 = x - 2, ry0 = y - 2, rx1 = x + w + 1, ry1 = y + h + 1;
            if (rx0 < 0 || ry0 < 0 || rx1 >= W || ry1 >= H) continue;
            for (xx = rx0; xx <= rx1; xx++) { ringN += 2; ringInk += ink[ry0 * W + xx] + ink[ry1 * W + xx]; }
            for (yy = ry0 + 1; yy < ry1; yy++) { ringN += 2; ringInk += ink[yy * W + rx0] + ink[yy * W + rx1]; }
            if (ringInk > ringN * 0.15) continue;
          }
          found.push({ x: x + w / 2, y: y + h / 2, w: w, h: h, score: score, rot: rot * 90, mirrored: flip });
        }
      }
    }
    found.sort(function (a, b) { return b.score - a.score; });
    var kept = [], sep = Math.max(3, Math.min(tw, th) * 0.6);
    found.forEach(function (f) {
      if (!kept.some(function (k) { return Math.hypot(k.x - f.x, k.y - f.y) < sep; })) kept.push(f);
    });
    return { matches: kept, template: { x: minX, y: minY, w: tw, h: th, ink: K } };
  }

  /* ---------- symbols drawn on a filled area ---------- */

  /**
   * On a dark fill (a planting bed, a hatched slab) every pixel counts as ink, so a symbol there cannot be
   * told from its background. This builds a different mask: 1 where a pixel differs from the fill's tone and
   * belongs to a small island inside that tone. Open paper beside the fill is one huge island and drops out.
   */
  function islandMask(lum, W, H, bg, tol, maxSpan) {
    var n = W * H, out = new Uint8Array(n), seen = new Uint8Array(n), stack = new Int32Array(n), i, p;
    for (i = 0; i < n; i++) if (Math.abs(lum[i] - bg) <= tol) seen[i] = 1;     // the fill itself is never part of an island
    for (i = 0; i < n; i++) {
      if (seen[i]) continue;
      var top = 0, start = 0, minX = W, maxX = -1, minY = H, maxY = -1, members = [], big = false;
      stack[top++] = i; seen[i] = 1;
      while (top) {
        p = stack[--top];
        var x = p % W, y = (p - x) / W;
        if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y;
        if (!big) { members.push(p); if (maxX - minX > maxSpan || maxY - minY > maxSpan) { big = true; members = null; } }
        if (x > 0 && !seen[p - 1]) { seen[p - 1] = 1; stack[top++] = p - 1; }
        if (x < W - 1 && !seen[p + 1]) { seen[p + 1] = 1; stack[top++] = p + 1; }
        if (y > 0 && !seen[p - W]) { seen[p - W] = 1; stack[top++] = p - W; }
        if (y < H - 1 && !seen[p + W]) { seen[p + W] = 1; stack[top++] = p + W; }
      }
      // an island must be enclosed by the fill: one that touches the sheet edge is open paper
      if (!big && minX > 0 && minY > 0 && maxX < W - 1 && maxY < H - 1) for (var k = 0; k < members.length; k++) out[members[k]] = 1;
    }
    return out;
  }

  /** Symbol match for a template boxed on a filled area. Same result shape as findSymbol, with onFill: true. */
  function findSymbolOnFill(lum, W, H, box, opts, cache) {
    cache = cache || {};
    var bx = Math.max(0, box.x | 0), by = Math.max(0, box.y | 0), bx1 = Math.min(W, Math.ceil(box.x + box.w)), by1 = Math.min(H, Math.ceil(box.y + box.h));
    var hist = new Uint32Array(256), n = 0, x, y;
    for (y = by; y < by1; y++) for (x = bx; x < bx1; x++) { hist[lum[y * W + x]]++; n++; }
    if (!n) return { error: 'empty', matches: [] };
    // the fill is the most common tone in the box (a 9-wide window, so anti-aliasing does not split the vote)
    var bg = 0, best = -1, v;
    for (v = 4; v < 252; v++) { var c = 0; for (var d = -4; d <= 4; d++) c += hist[v + d]; if (c > best) { best = c; bg = v; } }
    var tol = (opts && opts.tol) || 26;
    if (best < n * 0.35 || bg > 235) return { error: 'plain', matches: [] };   // no dominant fill, or the "fill" is just paper
    var key = 'isl' + (bg >> 3), mask = cache[key] || (cache[key] = { m: islandMask(lum, W, H, bg, tol, Math.max(24, Math.ceil(Math.max(box.w, box.h) * 2))), c: {} });
    var res = findSymbol(mask.m, W, H, box, Object.assign({ allowSolid: true, isolated: true }, opts || {}), mask.c);
    res.onFill = true;
    return res;
  }

  /** Find for either case: a symbol on open paper, or one boxed on a filled area (most of the box is ink). */
  function findSymbolAuto(ink, lum, W, H, box, opts, cache) {
    var bx = Math.max(0, box.x | 0), by = Math.max(0, box.y | 0), bx1 = Math.min(W, Math.ceil(box.x + box.w)), by1 = Math.min(H, Math.ceil(box.y + box.h)), n = 0, on = 0;
    for (var y = by; y < by1; y++) for (var x = bx; x < bx1; x++) { n++; on += ink[y * W + x]; }
    if (lum && n && on > n * 0.6) { var f = findSymbolOnFill(lum, W, H, box, opts, cache); if (!f.error) return f; }
    return findSymbol(ink, W, H, box, opts, cache);
  }

  /* ---------- doors: a quarter-circle swing with a leaf on one end ---------- */

  /**
   * Finds door swings by geometry, with no trained model. Thin ink pixels vote for the point their curve
   * bends around (a vote along each normal at each door-sized radius). A centre with enough votes is then
   * checked directly: a quarter circle of ink at that radius, and a straight leaf from the centre to one end
   * of the arc. Returns [{x, y, r, widthFt, score}] with x, y at the hinge.
   */
  function findDoors(ink, W, H, pxPerFt, opts) {
    opts = opts || {};
    var minFt = opts.minFt || 2, maxFt = opts.maxFt || 4, n = W * H, x, y, i;
    function at(px, py) { px = Math.round(px); py = Math.round(py); return px >= 0 && py >= 0 && px < W && py < H && ink[py * W + px] === 1; }
    function near(px, py) {
      px = Math.round(px); py = Math.round(py);
      if (px < 1 || py < 1 || px >= W - 1 || py >= H - 1) return false;
      var p = py * W + px;
      return !!(ink[p] || ink[p - 1] || ink[p + 1] || ink[p - W] || ink[p + W] || ink[p - W - 1] || ink[p - W + 1] || ink[p + W - 1] || ink[p + W + 1]);
    }
    var straightL = Math.max(8, Math.round(1.2 * pxPerFt));
    // thin pixels and the direction of the stroke through each
    var px = [], py = [], nx = [], ny = [];
    for (y = 3; y < H - 3; y++) for (x = 3; x < W - 3; x++) {
      if (!ink[y * W + x]) continue;
      var c = 0, sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0;
      for (var dy = -3; dy <= 3; dy++) for (var dx = -3; dx <= 3; dx++) if (ink[(y + dy) * W + x + dx]) { c++; sx += dx; sy += dy; sxx += dx * dx; syy += dy * dy; sxy += dx * dy; }
      if (c < 5 || c > 22) continue;
      var mx = sx / c, my = sy / c, a = sxx / c - mx * mx, b = syy / c - my * my, cc = sxy / c - mx * my;
      var tr = a + b, det = a * b - cc * cc, disc = Math.sqrt(Math.max(0, tr * tr / 4 - det)), l1 = tr / 2 + disc, l2 = tr / 2 - disc;
      if (l2 > l1 * 0.35) continue;                                   // a blob or a crossing, not a stroke
      var th = 0.5 * Math.atan2(2 * cc, a - b), tx = Math.cos(th), ty = Math.sin(th);
      // a stroke that is still dead straight a door-width away in both directions is a wall, a hatch line or a
      // dimension, never part of a swing: leave it out of the vote
      if (near(x + tx * straightL, y + ty * straightL) && near(x - tx * straightL, y - ty * straightL)) continue;
      px.push(x); py.push(y); nx.push(-ty); ny.push(tx);
    }
    var aw = (W >> 1) + 1, ah = (H >> 1) + 1, acc = new Uint16Array(aw * ah), found = [];
    function quarter(cx, cy, r) {
      var on = new Uint8Array(180), total = 0, k;
      for (k = 0; k < 180; k++) { var ang = k * Math.PI / 90; if (near(cx + r * Math.cos(ang), cy + r * Math.sin(ang))) { on[k] = 1; total++; } }
      var run = 0, best = 0, bestAt = 0;
      for (k = 0; k < 45; k++) run += on[k];
      for (k = 0; k < 180; k++) { if (run > best) { best = run; bestAt = k; } run += on[(k + 45) % 180] - on[k]; }
      // the longest unbroken stretch of the circle (one missing sample forgiven). A fixture or a round table carries
      // on well past a quarter; hatch and walls crossing the circle only touch it here and there
      var longest = 0, cur = 0, gap = 0;
      for (k = 0; k < 360; k++) {
        if (on[k % 180]) { cur += 1 + gap; gap = 0; if (cur > longest) longest = cur; }
        else if (cur && gap < 1) gap++;
        else { cur = 0; gap = 0; }
      }
      return { total: total, best: best, at: bestAt, longest: Math.min(longest, 180) };
    }
    /** Share of a quarter circle's samples that carry ink at radius r, starting at sample `from`. */
    function ringShare(cx, cy, r, from) {
      var hit = 0;
      for (var k = 4; k < 41; k++) { var ang = (from + k) * Math.PI / 90; if (at(cx + r * Math.cos(ang), cy + r * Math.sin(ang)) || at(cx + (r + 1) * Math.cos(ang), cy + (r + 1) * Math.sin(ang)) || at(cx + (r - 1) * Math.cos(ang), cy + (r - 1) * Math.sin(ang))) hit++; }
      return hit / 37;
    }
    /** How much of the line from the hinge keeps going past the point where the swing ends: a wall does, a wedge's edge does not. */
    function runsOn(cx, cy, r, k) {
      var ang = k * Math.PI / 90, ux = Math.cos(ang), uy = Math.sin(ang), hit = 0, m = 0;
      for (var t = 1.12; t <= 1.5; t += 0.04) { m++; if (near(cx + ux * r * t, cy + uy * r * t)) hit++; }
      var back = 0, mb = 0;
      for (t = 0.15; t <= 0.5; t += 0.04) { mb++; if (near(cx - ux * r * t, cy - uy * r * t)) back++; }
      return Math.max(hit / m, back / mb);
    }
    function leafOn(cx, cy, r, k) {
      var ang = k * Math.PI / 90, ux = Math.cos(ang), uy = Math.sin(ang), hit = 0, m = 0;
      for (var t = 0.15; t <= 0.92; t += 0.04) { m++; if (near(cx + ux * r * t, cy + uy * r * t)) hit++; }
      return hit / m;
    }
    function fitArc(cx, cy, r, from) {
      // least-squares circle through the ink along one quarter, so the hinge and width come from the drawing
      var sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0, sxz = 0, syz = 0, sz = 0, m = 0;
      for (var k = 4; k < 41; k++) {                                   // the ends touch the wall and the leaf, so leave them out
        var ang = (from + k) * Math.PI / 90, ux = Math.cos(ang), uy = Math.sin(ang);
        for (var dr = -4; dr <= 4; dr++) {
          var X = Math.round(cx + ux * (r + dr)), Y = Math.round(cy + uy * (r + dr));
          if (!at(X, Y)) continue;
          X -= cx; Y -= cy;
          var z = X * X + Y * Y;
          m++; sx += X; sy += Y; sxx += X * X; syy += Y * Y; sxy += X * Y; sxz += X * z; syz += Y * z; sz += z;
        }
      }
      if (m < 12) return null;
      var det = sxx * (syy * m - sy * sy) - sxy * (sxy * m - sy * sx) + sx * (sxy * sy - syy * sx);
      if (Math.abs(det) < 1e-6) return null;
      var A = (-sxz * (syy * m - sy * sy) - sxy * (-syz * m + sy * sz) + sx * (-syz * sy + syy * sz)) / det;
      var B = (sxx * (-syz * m + sz * sy) + sxz * (sxy * m - sy * sx) + sx * (-sxy * sz + syz * sx)) / det;
      var Cc = (sxx * (-syy * sz + sy * syz) - sxy * (-sxy * sz + sx * syz) - sxz * (sxy * sy - syy * sx)) / det;
      var fx = cx - A / 2, fy = cy - B / 2, fr = Math.sqrt(Math.max(0, A * A / 4 + B * B / 4 - Cc)), radii = [];
      // radius: the middle of the stroke at each angle, then the median of those
      for (k = 4; k < 41; k++) {
        ang = (from + k) * Math.PI / 90; ux = Math.cos(ang); uy = Math.sin(ang);
        var sum = 0, cnt = 0;
        for (var d2 = -5; d2 <= 5; d2 += 0.5) if (at(fx + ux * (fr + d2), fy + uy * (fr + d2))) { sum += fr + d2; cnt++; }
        if (cnt) radii.push(sum / cnt);
      }
      if (radii.length > 20) { radii.sort(function (p, q) { return p - q; }); fr = radii[radii.length >> 1]; }
      return { x: fx, y: fy, r: fr };
    }
    function check(cx, cy, r) {
      var q = quarter(cx, cy, r);
      if (q.longest > 72 || q.best < 37) return null;                  // an arc that runs well past a quarter is a fixture; under 82 percent is not an arc
      var f = fitArc(cx, cy, r, q.at);
      if (!f || !(f.r > r * 0.7 && f.r < r * 1.4) || Math.hypot(f.x - cx, f.y - cy) > r * 0.5) return null;
      var f2 = fitArc(f.x, f.y, f.r, quarter(f.x, f.y, f.r).at);        // second pass, centred on the first fit
      var a1 = judge(f), a2 = f2 && Math.hypot(f2.x - f.x, f2.y - f.y) < 6 && Math.abs(f2.r - f.r) < 6 ? judge(f2) : null;
      return a2 && (!a1 || a2.score >= a1.score) ? a2 : a1;
    }
    function judge(f) {
      var gx = f.x, gy = f.y, fr = f.r;
      if (fr < (minFt - 0.09) * pxPerFt || fr > (maxFt + 0.09) * pxPerFt) return null;   // not a door-sized swing
      var q2 = quarter(gx, gy, fr);
      if (q2.longest > 72 || q2.best < 40) return null;                // the fitted circle must carry about 90 percent of a quarter
      // a drawn swing is one thin stroke: just inside and just outside it the paper is mostly clear.
      // Lettering and hatch put as much ink beside the circle as on it
      var gapPx = Math.max(4, fr * 0.14), beside = (ringShare(gx, gy, fr - gapPx, q2.at) + ringShare(gx, gy, fr + gapPx, q2.at)) / 2;
      if (beside > 0.5) return null;
      var l0 = leafOn(gx, gy, fr, q2.at), l1 = leafOn(gx, gy, fr, (q2.at + 45) % 180), lf = Math.max(l0, l1), far = false;
      if (Math.min(l0, l1) > 0.8 && !opts.allowWedge) {
        // lines on both ends. In a wall, one of them is the wall (or a finish line across the opening) and keeps going;
        // when both stop at the hinge and at the arc this is a closed quarter wedge, not a door
        if (Math.max(runsOn(gx, gy, fr, q2.at), runsOn(gx, gy, fr, (q2.at + 45) % 180)) < 0.75) return null;
      }
      if (lf < 0.8) {
        // some drafters draw the leaf from the hinge away from the swing (through the wall); accept it at a lower score
        lf = Math.max(leafOn(gx, gy, fr, (q2.at + 90) % 180), leafOn(gx, gy, fr, (q2.at + 135) % 180)); far = true;
        if (lf < 0.9) return null;                                     // no leaf at the hinge at all
      }
      return { x: gx, y: gy, r: fr, score: ((q2.best / 45) * 0.6 + lf * 0.4) * (far ? 0.9 : 1) * (1 - beside * 0.3), far: far, dir: q2.at };
    }
    var step = Math.max(1, pxPerFt / 6);                               // 2 inch steps of door width
    for (var r = minFt * pxPerFt; r <= maxFt * pxPerFt + 0.01; r += step) {
      acc.fill(0);
      for (i = 0; i < px.length; i++) for (var sgn = -1; sgn <= 1; sgn += 2) {
        var vx = Math.round(px[i] + sgn * nx[i] * r) >> 1, vy = Math.round(py[i] + sgn * ny[i] * r) >> 1;
        if (vx >= 0 && vy >= 0 && vx < aw && vy < ah) acc[vy * aw + vx]++;
      }
      var need = Math.max(8, 0.3 * Math.PI * r / 2), cands = [];
      for (y = 1; y < ah - 1; y++) for (x = 1; x < aw - 1; x++) {
        var v = acc[y * aw + x] + acc[y * aw + x - 1] + acc[y * aw + x + 1] + acc[(y - 1) * aw + x] + acc[(y + 1) * aw + x];
        if (v >= need) cands.push([v, x, y]);
      }
      cands.sort(function (p, q) { return q[0] - p[0]; });
      cands.slice(0, 400).forEach(function (cd) {
        var bestHit = null;
        for (var oy = -2; oy <= 2; oy++) for (var ox = -2; ox <= 2; ox++) {
          var hit = check(cd[1] * 2 + ox, cd[2] * 2 + oy, r);
          if (hit && (!bestHit || hit.score > bestHit.score)) bestHit = hit;
        }
        if (bestHit) found.push(bestHit);
      });
    }
    found.sort(function (p, q) { return q.score - p.score; });
    var kept = [];
    found.forEach(function (f) {
      if (!kept.some(function (k) { return sameDoor(k, f); })) kept.push(f);
    });
    var bx = opts.box;
    if (bx) kept = kept.filter(function (k) { return k.x >= bx.x && k.y >= bx.y && k.x <= bx.x + bx.w && k.y <= bx.y + bx.h; });
    return kept.map(function (k) { return { x: k.x, y: k.y, r: k.r, widthFt: Math.round(k.r / pxPerFt * 6) / 6, score: k.score, far: !!k.far, dir: k.dir }; });
  }
  /** Two finds are one door when their hinges are close and they swing the same way. Doors hung back to back on one jamb are two. */
  function sameDoor(a, b) {
    if (Math.hypot(a.x - b.x, a.y - b.y) >= Math.max(a.r, b.r) * 0.6) return false;
    var d = Math.abs((a.dir || 0) - (b.dir || 0)) % 180; if (d > 90) d = 180 - d;
    return d < 23;                                                       // within about 45 degrees
  }

  /** Door finder on a luminance map: door swings are often drawn light, so look at normal and at light lines and keep each door once. */
  function findDoorsLum(lum, W, H, pxPerFt, opts) {
    var all = [];
    [150, 200].forEach(function (thr) {
      var ink = new Uint8Array(W * H);
      for (var i = 0; i < ink.length; i++) ink[i] = lum[i] < thr ? 1 : 0;
      findDoors(ink, W, H, pxPerFt, opts).forEach(function (d) { all.push(d); });
    });
    all.sort(function (p, q) { return q.score - p.score; });
    var kept = [];
    all.forEach(function (d) { if (!kept.some(function (k) { return sameDoor(k, d); })) kept.push(d); });
    return kept;
  }

  /* ---------- quantities and pricing ---------- */

  /** Loaded hourly rate: wage with burden on it, plus fringes. */
  function loadedRate(t) {
    if (!t) return 0;
    return (t.wage || 0) * (1 + (t.burdenPct || 0) / 100) + (t.fringe || 0);
  }

  /**
   * Roll shapes up into one line per condition. Only approved shapes count.
   * shapes: {condId, kind: area|deduct|linear|count, pts (points), closed, sheetId, approved}
   * uppOf(sheetId) -> feet per point, or null when the sheet has no confirmed scale.
   * An item's material cost is its flat rate, or the sum of its assembly parts (factor x cost).
   * Its labour cost is its flat rate, or hours per unit x the trade's loaded rate.
   */
  function rollup(conditions, shapes, uppOf, trades) {
    trades = trades || [];
    return conditions.map(function (c) {
      var area = 0, deduct = 0, length = 0, count = 0, pending = 0, unscaled = 0, runs = 0, vertical = 0, border = 0, outline = 0;
      var itemRun = c.kind === 'linear' ? Math.max(0, c.rise || 0) + Math.max(0, c.drop || 0) : 0;
      shapes.forEach(function (s) {
        if (s.condId !== c.id) return;
        if (!s.approved) { pending++; return; }
        if (s.kind === 'count') { count += countOf(s); return; }
        var upp = uppOf(s.sheetId, s);
        if (!upp) { unscaled++; return; }
        if (s.kind === 'area') { area += polyArea(s.pts) * upp * upp; outline += pathLength(s.pts, true) * upp; if (c.border > 0) border += borderArea(s.pts.map(function (p) { return [p[0] * upp, p[1] * upp]; }), c.border); }
        else if (s.kind === 'deduct') deduct += polyArea(s.pts) * upp * upp;
        else if (s.kind === 'linear') { var runFt = pathLength(s.pts, !!s.closed) * upp * (s.slope > 1 ? s.slope : 1); length += runFt - (s.lessFt > 0 ? Math.min(s.lessFt, runFt) : 0); runs++; vertical += runVertical(s, itemRun); }   // lessFt: openings stated for this run (base that stops at doors)   // a run of its own slope: a rake drawn beside an eave
      });
      // a run that also goes up or down (conduit to a panel, pipe to a fixture): each run carries the item's rise and drop,
      // or its own where one was set for that run alone
      var plan = length;
      length += vertical;
      var times = c.times > 0 ? c.times : 1;                    // the same work repeated: typical floors, identical units
      // traced in plan but built on a slope (a roof plane, a rake, a hip): the true size is the plan size times this factor
      var slope = c.slope > 1 ? c.slope : 1;
      area *= times * slope; deduct *= times * slope; length *= times * slope; count *= times; border *= times * slope; vertical *= slope; plan *= slope;
      var qty, unit;
      if (c.kind === 'area') { qty = Math.max(0, area - deduct); unit = 'SF'; }
      else if (c.kind === 'linear') {
        if (c.priceBy === 'SF' && c.height > 0) { qty = length * c.height; unit = 'SF'; }
        else { qty = length; unit = 'LF'; }
      } else { qty = count; unit = 'EA'; }
      var waste = c.kind === 'count' ? 0 : (c.wastePct || 0);
      var order = qty * (1 + waste / 100), roll = null;
      if (c.kind === 'area' && c.roll && c.roll.width > 0) {
        // roll goods: what is ordered is the cuts off the roll, room by room, not the area plus a waste percentage
        roll = { cuts: 0, cutFt: 0, orderSF: 0, seamFt: 0, rolls: 0, tooLong: 0, rooms: 0 };
        var rollCuts = [], nestCuts = [], strips = [], itemDir = rollItemDir(c, shapes, uppOf);
        shapes.forEach(function (s) {
          if (s.condId !== c.id || !s.approved || s.kind !== 'area') return;
          var upp = uppOf(s.sheetId, s); if (!upp) return;
          var r = rollLayout(s.pts.map(function (p) { return [p[0] * upp, p[1] * upp]; }), { widthFt: c.roll.width, dir: itemDir, trimFt: c.roll.trim || 0, maxRollFt: c.roll.max || 0, shiftFt: s.rollShift || 0, patternFt: c.roll.pattern || 0, seamAllowFt: c.roll.allow || 0, laneFt: s.rollLanes || null, fills: !!c.roll.fills });
          if (!r) return;
          roll.cuts += r.pieces || r.cuts.length; if (r.turn) roll.turned = (roll.turned || 0) + 1; r.cuts.forEach(function (q) { if (c.roll.nest && !q.fill && q.widthFt < c.roll.width - (c.roll.allow || 0) - 1e-6) strips.push({ w: q.widthFt + 2 * (c.roll.allow || 0) + (c.roll.trim || 0), len: q.lengthFt }); else rollCuts.push(q.lengthFt); }); roll.cutFt += r.cutFt; roll.orderSF += r.orderSF; roll.seamFt += r.seamFt; roll.rolls += r.rolls || 0; roll.tooLong += r.tooLong; roll.rooms++;
        });
        if (strips.length) {                                   // narrow strips from any of the item's rooms are cut side by side off one length of roll
          var nested = nestStrips(strips, c.roll.width), alone = strips.reduce(function (t, q) { return t + q.len; }, 0);
          roll.nestedFt = alone - nested.lengthFt; roll.cutFt -= roll.nestedFt; roll.orderSF -= roll.nestedFt * c.roll.width; nestCuts = nested.cuts;
        }
        roll.cutFt *= times; roll.orderSF *= times; roll.seamFt *= times; roll.cuts *= times; roll.rolls *= times; if (roll.nestedFt) roll.nestedFt *= times;
        if (c.roll.max > 0 && (rollCuts.length || nestCuts.length)) {               // rolls are bought across the whole item, not room by room: what is left on the end of each is paid for
          var allCuts = [], allNest = []; for (var rt = 0; rt < times; rt++) { allCuts = allCuts.concat(rollCuts); allNest = allNest.concat(nestCuts); }
          var pk = packRolls(allCuts, c.roll.max, allNest); roll.rolls = pk.rolls; roll.tooLong = pk.tooLong; roll.endWasteFt = pk.endWasteFt; roll.orderSF += pk.endWasteFt * c.roll.width;
        }
        if (roll.rooms) { order = roll.orderSF; waste = qty ? (order / qty - 1) * 100 : 0; }
      }
      var parts = c.parts && c.parts.length ? c.parts : null;
      // volume: a slab's area times its thickness, a footing's length times its section, a pad's count times its volume each
      var volume = c.kind === 'area' && c.depthIn > 0 ? qty * c.depthIn / 12 / 27 : c.kind === 'linear' && c.depthIn > 0 && c.widthIn > 0 ? length * c.depthIn * c.widthIn / 144 / 27 : c.kind === 'count' && c.cyEach > 0 ? count * c.cyEach : null;
      var measures = { outlineLf: c.kind === 'area' ? outline * times : length, volumeCy: volume == null ? 0 : volume * (1 + waste / 100), lengthLf: c.kind === 'linear' ? length : outline * times, wastePct: waste,
        env: itemEnv({ kind: c.kind, area: c.kind === 'area' ? qty : 0, length: length, outline: outline * times, count: count, volume: volume || 0, weight: c.kind === 'linear' && c.lbPerFt > 0 ? length * c.lbPerFt : c.kind === 'count' && c.lbEach > 0 ? count * c.lbEach : 0, height: c.height || 0 }, c.inputs) };
      var trade = c.tradeId ? trades.filter(function (t) { return t.id === c.tradeId; })[0] : null;
      measures.hourRate = trade ? loadedRate(trade) : 0;
      var matUnit = parts ? parts.reduce(function (t, p) { return t + (p.by || p.labour ? 0 : (p.factor || 0) * (p.cost || 0)); }, 0) : (c.matCost || 0);
      // a part bought in whole packs (a pail, a carton, a bag) is bought rounded up, and costs what is bought; a part
      // figured from the outline, the volume or a spacing is not a rate per unit at all
      var packed = parts && parts.some(function (p) { return p.pack > 0 || p.by || p.labour; }) ? partRows(parts, order, measures) : null;
      var partsMat = packed ? packed.reduce(function (t, r) { return t + (r.labour ? 0 : r.total); }, 0) : 0, partsLab = packed ? packed.reduce(function (t, r) { return t + (r.labour ? r.total : 0); }, 0) : 0, partsHours = packed ? packed.reduce(function (t, r) { return t + (r.labour ? r.hours : 0); }, 0) : 0;
      if (packed && order > 0 && parts.some(function (p) { return p.by; })) matUnit = partsMat / order;
      var problems = packed ? packed.filter(function (r) { return r.problem; }).map(function (r) { return r.name + ': ' + r.problem; }) : [];
      var byHours = !!(trade && c.hoursPer > 0);
      var labUnit = byHours ? c.hoursPer * loadedRate(trade) : (c.labCost || 0);
      var mat = packed ? partsMat : order * matUnit, lab = qty * labUnit + partsLab;
      return { id: c.id, name: c.name, kind: c.kind, unit: unit, qty: qty, wastePct: waste, order: order, sy: !!(c.sy && unit === 'SF'), packed: !!packed, border: c.kind === 'area' && c.border > 0 ? border : null, borderFt: c.border || 0,
        length: length, area: area, deduct: deduct, count: count, pending: pending, unscaled: unscaled, times: times, slope: slope, vertical: vertical * times, planLength: plan * times, runs: runs, roll: roll,
        matCost: matUnit, labCost: labUnit, fromParts: !!parts, byHours: byHours, hours: byHours ? qty * c.hoursPer : 0,
        trade: trade ? trade.name : '', alt: c.alt || '', material: mat, labour: lab, total: mat + lab,
        partsLabour: partsLab, partsHours: partsHours, problems: problems, outlineLf: c.kind === 'area' ? outline * times : null, volumeCy: volume, orderCy: volume == null ? null : volume * (1 + waste / 100),
        member: c.member || '', weightLb: c.kind === 'linear' && c.lbPerFt > 0 ? length * c.lbPerFt : c.kind === 'count' && c.lbEach > 0 ? count * c.lbEach : null };
    });
  }

  /**
   * The area of a border of width w running round the inside of a room: its perimeter times the width, less what the
   * strips share at each corner (more at an inside corner). Exact while the border is narrower than the room's features;
   * never more than the room itself.
   */
  function borderArea(pts, w) {
    var n = pts.length; if (n < 3 || !(w > 0)) return 0;
    var A = polyArea(pts), P = pathLength(pts, true), sgn = 0, i, cot = 0;
    for (i = 0; i < n; i++) { var q = pts[(i + 1) % n]; sgn += pts[i][0] * q[1] - q[0] * pts[i][1]; }
    sgn = sgn >= 0 ? 1 : -1;
    for (i = 0; i < n; i++) {
      var a = pts[(i + n - 1) % n], b = pts[i], c = pts[(i + 1) % n], ux = a[0] - b[0], uy = a[1] - b[1], vx = c[0] - b[0], vy = c[1] - b[1];
      var lu = Math.hypot(ux, uy), lv = Math.hypot(vx, vy); if (lu < 1e-9 || lv < 1e-9) continue;
      var cross = (vx * uy - vy * ux) * sgn, dot = ux * vx + uy * vy, th = Math.atan2(cross, dot); if (th < 0) th += 2 * Math.PI;      // the corner's interior angle
      if (th < 1e-6 || Math.abs(th - 2 * Math.PI) < 1e-6) continue;
      cot += 1 / Math.tan(th / 2);
    }
    var inner = A - P * w + w * w * cot;                          // what is left inside the border
    if (inner <= 0 || (cot > 0 && w >= P / (2 * cot))) return A;     // a border as wide as the room is the room
    return Math.max(0, Math.min(A, A - inner));
  }
  /**
   * Quantities per sheet and item (approved work only, as measured: no waste, multiplier, rise or drop), for telling
   * which sheets changed between two takeoffs. Returns [{ sheetId, condId, name, unit, qty }].
   */
  function takeoffBySheet(conditions, shapes, uppOf) {
    var m = {};
    shapes.forEach(function (s) {
      if (!s.approved) return; var c = null; for (var i = 0; i < conditions.length; i++) if (conditions[i].id === s.condId) { c = conditions[i]; break; }
      if (!c) return; var upp = uppOf(s.sheetId, s), k = s.sheetId + '|' + c.id, r = m[k] = m[k] || { sheetId: s.sheetId, condId: c.id, name: c.name, unit: c.kind === 'area' ? 'SF' : c.kind === 'linear' ? 'LF' : 'EA', qty: 0 };
      if (s.kind === 'count') r.qty += countOf(s); else if (!upp) return;
      else if (s.kind === 'area') r.qty += polyArea(s.pts) * upp * upp; else if (s.kind === 'deduct') r.qty -= polyArea(s.pts) * upp * upp; else r.qty += pathLength(s.pts, !!s.closed) * upp;
    });
    return Object.keys(m).map(function (k) { return m[k]; });
  }
  /** What changed sheet by sheet between two takeoffBySheet lists, items matched by name and unit. Unchanged rows are left out. */
  function compareBySheet(before, after) {
    var key = function (r) { return r.sheetId + '|' + r.name + '|' + r.unit; }, B = {}, rows = [];
    before.forEach(function (r) { B[key(r)] = r; });
    after.forEach(function (r) { var o = B[key(r)]; if (o) delete B[key(r)]; var b = o ? o.qty : 0; if (Math.abs(r.qty - b) >= 0.005) rows.push({ sheetId: r.sheetId, name: r.name, unit: r.unit, before: b, after: r.qty, delta: r.qty - b }); });
    Object.keys(B).forEach(function (k) { var o = B[k]; if (Math.abs(o.qty) >= 0.005) rows.push({ sheetId: o.sheetId, name: o.name, unit: o.unit, before: o.qty, after: 0, delta: -o.qty }); });
    return rows.sort(function (p, q) { return p.sheetId < q.sheetId ? -1 : p.sheetId > q.sheetId ? 1 : p.name < q.name ? -1 : 1; });
  }
  /** Everything to buy for a takeoff: each item's material, or its parts where it has them, added up by name and unit. */
  function buyList(conditions, lines, each) {
    var m = {}, add = function (name, unit, qty, cost, c, pi) { var k = name + '|' + unit, r = m[k] = m[k] || { name: name, unit: unit, qty: 0, cost: 0 }; r.qty += qty; r.cost += cost; if (each) each(name, unit, qty, cost, c, pi); };
    lines.forEach(function (l) {
      var c = null; for (var i = 0; i < conditions.length; i++) if (conditions[i].id === l.id) { c = conditions[i]; break; }
      if (!l.order) return;
      if (c && c.parts && c.parts.length) partRows(c.parts, l.order, { outlineLf: l.outlineLf != null ? l.outlineLf : l.length, volumeCy: l.orderCy || 0, lengthLf: l.kind === 'linear' ? l.length : l.outlineLf || 0, wastePct: l.wastePct || 0,
          env: itemEnv({ kind: l.kind, area: l.kind === 'area' ? l.qty : 0, length: l.length, outline: l.outlineLf || 0, count: l.count, volume: l.volumeCy || 0, weight: l.weightLb || 0, height: c.height || 0 }, c.inputs) }).forEach(function (r, pi) { if (r.labour) return; add(r.name, r.unit || 'per ' + l.unit, r.buy, r.total, c, pi); });
      else add(l.name, l.unit, l.order, l.material, c, -1);
    });
    return Object.keys(m).map(function (k) { return m[k]; }).sort(function (p, q) { return p.name < q.name ? -1 : 1; });
  }
  function compareBuyLists(before, after) {
    var B = {}, rows = [], key = function (r) { return r.name + '|' + r.unit; };
    before.forEach(function (r) { B[key(r)] = r; });
    after.forEach(function (r) { var o = B[key(r)]; if (o) delete B[key(r)]; var b = o ? o.qty : 0, cb = o ? o.cost : 0; if (Math.abs(r.qty - b) >= 0.005 || Math.abs(r.cost - cb) >= 0.005) rows.push({ name: r.name, unit: r.unit, before: b, after: r.qty, delta: r.qty - b, costDelta: r.cost - cb }); });
    Object.keys(B).forEach(function (k) { var o = B[k]; rows.push({ name: o.name, unit: o.unit, before: o.qty, after: 0, delta: -o.qty, costDelta: -o.cost }); });
    return rows;
  }
  /**
   * What a person should know before another project file is merged into this one. Nothing here stops the merge; each
   * entry says what the merge will do about it. open: the ids of the sheets open now.
   */
  function importConflicts(mine, theirs, open) {
    var out = [], byName = {}, key = function (c) { return String(c.name || '').toLowerCase().trim(); };
    (mine.conditions || []).forEach(function (c) { (byName[key(c)] = byName[key(c)] || []).push(c); });
    (theirs.conditions || []).forEach(function (c) {
      var same = (byName[key(c)] || []);
      if (!same.length) return;
      var twin = same.filter(function (m) { return m.kind === c.kind; })[0];
      if (!twin) { out.push({ kind: 'item kind', text: c.name + ' is ' + same[0].kind + ' here and ' + c.kind + ' in the file: both are kept, under the same name.' }); return; }
      var diff = ['matCost', 'labCost', 'wastePct', 'height', 'times'].filter(function (f) { return Math.abs((twin[f] || 0) - (c[f] || 0)) > 1e-9; });
      if (diff.length) out.push({ kind: 'item rates', text: c.name + ' differs in ' + diff.map(function (f) { return { matCost: 'material cost', labCost: 'labour cost', wastePct: 'waste', height: 'height', times: 'multiplier' }[f]; }).join(', ') + ': the figures here are kept.' });
    });
    Object.keys(theirs.sheets || {}).forEach(function (id) {
      var a = (mine.sheets || {})[id], b = theirs.sheets[id];
      if (a && b && a.scale && b.scale && a.scale.upp > 0 && b.scale.upp > 0 && Math.abs(a.scale.upp / b.scale.upp - 1) > 0.01)
        out.push({ kind: 'scale', text: 'Sheet ' + (a.label || b.label || id) + ' is at ' + (a.scale.text || 'another scale') + ' here and ' + (b.scale.text || 'a different scale') + ' in the file: its measurements will be worked out at the scale here, ' + Math.round(Math.abs(Math.pow(a.scale.upp / b.scale.upp, 2) - 1) * 100) + '% off what the file showed for areas.' });
    });
    var ids = {}; (mine.shapes || []).forEach(function (s) { ids[s.id] = s; });
    var clash = (theirs.shapes || []).filter(function (s) { var m = ids[s.id]; return m && JSON.stringify(m.pts) !== JSON.stringify(s.pts); }).length;
    if (clash) out.push({ kind: 'geometry', text: clash + ' measurement' + (clash === 1 ? ' has' : 's have') + ' the same id here and in the file but a different outline: the one in the file is added beside the one here, so check for doubles.' });
    if (open) { var stray = {}; (theirs.shapes || []).forEach(function (s) { if (!open[s.sheetId]) stray[s.sheetId] = (stray[s.sheetId] || 0) + 1; }); var n = Object.keys(stray).reduce(function (t, k) { return t + stray[k]; }, 0);
      if (n) out.push({ kind: 'sheets', text: n + ' measurement' + (n === 1 ? ' is' : 's are') + ' on ' + Object.keys(stray).length + ' sheet' + (Object.keys(stray).length === 1 ? '' : 's') + ' not open in this plan set: they come in but are not counted until those plans are added.' }); }
    if ((theirs.units || 'imperial') !== (mine.units || 'imperial')) out.push({ kind: 'units', text: 'The file was last shown in ' + (theirs.units || 'imperial') + ' units and this job in ' + (mine.units || 'imperial') + ': nothing is converted twice, measurements are kept as measured.' });
    return out;
  }
  /**
   * What kind of strip goes where two finishes meet, from their names. A guess for the estimator to change:
   * carpet to a hard floor takes a carpet edge, tile to a thinner resilient floor a reducer, like to like a T-moulding.
   */
  function transitionKind(a, b) {
    var cls = function (n) { n = String(n || '').toLowerCase(); return /carpet|cpt|broadloom/.test(n) ? 'soft' : /tile|stone|ceramic|porcelain|terrazzo|\bct\b/.test(n) ? 'thick' : /lvt|vct|vinyl|resilient|rubber|linoleum|sheet/.test(n) ? 'thin' : /wood|laminate|bamboo|engineered/.test(n) ? 'wood' : /concrete|sealed|epoxy/.test(n) ? 'slab' : 'other'; };
    var x = cls(a), y = cls(b), pair = [x, y].sort().join('+');
    if (x === 'other' || y === 'other') return 'Transition strip';
    if (x === y) return 'T-moulding';
    if (pair.indexOf('soft') >= 0) return pair.indexOf('thick') >= 0 ? 'Carpet-to-tile edge' : 'Carpet edge (gripper bar)';
    if (pair.indexOf('slab') >= 0) return 'End cap';
    if (pair.indexOf('thick') >= 0) return 'Reducer';
    return 'T-moulding';
  }
  /**
   * Detail callouts on a sheet: a detail number over the sheet it is drawn on, written on one line ("3/A-501") or
   * stacked in a bubble (the number above, the sheet below). texts: [{ str, x, y, w, h }] in sheet units.
   * Returns [{ detail, sheet, x, y }], one per place, in reading order.
   */
  function detailCallouts(texts) {
    var SHEET = /^[A-Z]{1,3}[-.]?\d{1,3}(?:\.\d{1,2})?[A-Z]?$/, NUM = /^(?:\d{1,2}|[A-Z]\d?)$/, out = [], seen = {};
    var push = function (d, sh, x, y) { var k = d + '/' + sh + '@' + Math.round(x / 6) + ':' + Math.round(y / 6); if (seen[k]) return; seen[k] = 1; out.push({ detail: d, sheet: sh, x: x, y: y }); };
    var its = (texts || []).map(function (t) { return { s: String(t.str || '').trim().toUpperCase(), x: t.x, y: t.y, w: t.w || 0, h: t.h || 8 }; }).filter(function (t) { return t.s; });
    its.forEach(function (t) {
      var m = /^(\d{1,2}|[A-Z]\d?)\s*\/\s*([A-Z]{1,3}[-.]?\d{1,3}(?:\.\d{1,2})?[A-Z]?)$/.exec(t.s);
      if (m && /\d/.test(m[2])) push(m[1], m[2], t.x, t.y);
    });
    its.forEach(function (a) {
      if (!NUM.test(a.s)) return;
      var ax = a.x + a.w / 2, best = null;
      its.forEach(function (b) {
        if (b === a || !SHEET.test(b.s) || !/[A-Z]/.test(b.s) || !/\d/.test(b.s)) return;
        var dy = b.y - a.y, dx = Math.abs(b.x + b.w / 2 - ax), hh = Math.max(a.h, b.h);
        if (dy > 0.5 * hh && dy < 2.6 * hh && dx < Math.max(1.2 * hh, 0.6 * Math.max(a.w, b.w)) && (!best || dy < best.dy)) best = { b: b, dy: dy };
      });
      if (best) push(a.s, best.b.s, a.x, a.y);
    });
    return out.sort(function (p, q) { return p.y - q.y || p.x - q.x; });
  }
  /**
   * How many different room numbers (101, 204A, B12) are written inside an outline. Two or more in the space one click
   * found means it is several rooms joined through openings with no door drawn. texts: [{ str, x, y, w, h }].
   */
  function roomNumbersIn(texts, poly) {
    var seen = {}, n = 0;
    (texts || []).forEach(function (t) {
      var s = String(t.str || '').trim().toUpperCase(); if (!/^[A-Z]?\d{3,4}[A-Z]?$/.test(s) || seen[s]) return;
      if (pointInPoly(t.x + (t.w || 0) / 2, t.y - (t.h || 8) / 2, poly)) { seen[s] = 1; n++; }
    });
    return n;
  }
  /** A sheet number as people match it: capitals, with the dash and spaces left out ("A-501" and "A501" are one sheet). */
  function sheetKey(s) { return String(s || '').toUpperCase().replace(/[\s\-_.]/g, ''); }
  /** The feet one run adds going up and down: its own rise and drop where set for that run, otherwise the item's. */
  function runVertical(s, itemRun) {
    if (s.rise == null && s.drop == null) return itemRun;
    return Math.max(0, s.rise || 0) + Math.max(0, s.drop || 0);
  }
  /**
   * What an item's assembly parts come to for an order quantity. A part with a pack size is bought in whole packs.
   * Returns [{ name, unit, need, pack, packs, buy, cost, total }]: need = order x factor, buy = need rounded up to packs.
   */
  function partRows(parts, order, m) {
    m = m || {};
    return (parts || []).map(function (p) {
      // by: what the part is figured from when not the item's own quantity. outline: the LF round an area (edge forms).
      // volume: its cubic yards, waste included. spacing: one piece every spacingIn along its length, whole pieces. fixed: a set quantity.
      var f = p.factor > 0 ? p.factor : (p.by === 'spacing' ? 1 : 0);
      var need = p.by === 'outline' ? (m.outlineLf || 0) * f : p.by === 'volume' ? (m.volumeCy || 0) * f : p.by === 'fixed' ? f : p.by === 'spacing' ? (p.spacingIn > 0 && m.lengthLf > 0 ? Math.ceil(m.lengthLf * 12 / p.spacingIn - 1e-9) * f : 0) : order * (p.factor || 0), problem = '';
      // formula: worked out from the item's measures and named inputs, with the item's waste on top unless the part says not
      if (p.by === 'formula') { var fe = formulaEval(p.formula, m.env || {}); if (fe.error) problem = fe.error; else if (fe.needs.length) problem = 'needs ' + fe.needs.join(', '); need = problem ? 0 : fe.value * (p.noWaste ? 1 : 1 + (m.wastePct || 0) / 100); }
      if (p.whole) need = Math.ceil(need - 1e-9);                 // bought as whole things
      var pack = p.pack > 0 ? p.pack : 0, packs = pack ? Math.ceil(need / pack - 1e-9) : null, buy = pack ? packs * pack : need, row = { name: p.name || '', unit: p.unit || '', need: need, pack: pack, packs: packs, buy: buy, cost: p.cost || 0, total: buy * (p.cost || 0) };
      if (problem) row.problem = problem;
      if (p.labour) { row.labour = true; row.hours = need; row.cost = p.cost > 0 ? p.cost : (m.hourRate || 0); row.buy = need; row.packs = null; row.total = need * row.cost; if (!row.problem && !(row.cost > 0)) row.problem = 'needs an hourly rate: type one, or give the item a labour class'; }   // hours of labour, not something bought
      return row;
    });
  }
  /**
   * Ready-made coverage rates for the parts that go with a finish: how much of the part one unit of the item takes.
   * These are common starting figures, not a manufacturer's data sheet: the estimator checks them against the product.
   * per: the item unit the factor is for. factor = 1 / coverage (one gallon per 200 SF is 0.005).
   */
  var COVERAGE = [
    { name: 'Flooring adhesive', unit: 'gal', per: 'SF', covers: 200, pack: 4, note: '1 gal per 200 SF, 4 gal pails' },
    { name: 'Carpet adhesive', unit: 'gal', per: 'SF', covers: 135, pack: 4, note: '1 gal per 135 SF (15 SY), 4 gal pails' },
    { name: 'Primer', unit: 'gal', per: 'SF', covers: 300, pack: 1, note: '1 gal per 300 SF' },
    { name: 'Paint, one coat', unit: 'gal', per: 'SF', covers: 350, pack: 1, note: '1 gal per 350 SF per coat' },
    { name: 'Thinset mortar', unit: 'bag', per: 'SF', covers: 80, pack: 1, note: '50 lb bag per 80 SF, 1/4 in. notch' },
    { name: 'Self-levelling underlayment', unit: 'bag', per: 'SF', covers: 25, pack: 1, note: '50 lb bag per 25 SF at 1/4 in.' },
    { name: 'Moisture barrier', unit: 'gal', per: 'SF', covers: 150, pack: 5, note: '1 gal per 150 SF, 5 gal pails' },
    { name: 'Cove base adhesive', unit: 'tube', per: 'LF', covers: 40, pack: 1, note: '1 cartridge per 40 LF of 4 in. base' },
    { name: 'Joint compound', unit: 'gal', per: 'SF', covers: 110, pack: 4.5, note: '1 gal per 110 SF of board, 4.5 gal pails' },
    { name: 'Drywall screws', unit: 'lb', per: 'SF', covers: 300, pack: 5, note: '1 lb per 300 SF, 5 lb boxes' }
  ];
  /**
   * Grout for a tile floor or wall, in pounds per square foot: the volume of the joints around one tile over that
   * tile's area, times the density of the grout. Sizes in inches. density in lb per cubic inch (cement grout mixed
   * is about 0.065, which is 112 lb per cubic foot); pass the product's own figure where it is known. With no density
   * the figure is the one grout makers print on their coverage charts, which is what OpenTakeoff uses.
   */
  function groutPerSF(tileL, tileW, thick, joint, density) {
    if (!(tileL > 0 && tileW > 0 && thick > 0 && joint > 0)) return 0;
    if (!(density > 0)) return (tileL + tileW) / (tileL * tileW) * thick * joint * 8.33;       // with no density given, the formula grout makers print on their coverage charts
    var cubicInPerSqIn = (tileL + tileW) * joint * thick / ((tileL + joint) * (tileW + joint));
    return cubicInPerSqIn * 144 * (density > 0 ? density : 0.065);
  }
  /** The same lines with no material money, for a labour-only bid. Quantities and hours stay. */
  function labourOnly(ls) {
    return ls.map(function (l) { var o = {}, k; for (k in l) o[k] = l[k]; o.material = 0; o.matCost = 0; o.fromParts = false; o.total = l.labour; return o; });
  }

  /* ---------- floor claimed twice, takeoff revisions, checking a printed dimension ---------- */

  function spansAt(pts, y) {
    var xs = [], n = pts.length;
    for (var i = 0; i < n; i++) { var a = pts[i], b = pts[(i + 1) % n]; if ((a[1] <= y) !== (b[1] <= y)) xs.push(a[0] + (y - a[1]) / (b[1] - a[1]) * (b[0] - a[0])); }
    return xs.sort(function (p, q) { return p - q; });
  }
  /** Area two polygons share, by scan lines across both (even-odd fill). rows sets the fineness; 600 is within a fraction of a percent. */
  function overlapArea(a, b, rows) {
    var bb = function (p) { var r = [Infinity, Infinity, -Infinity, -Infinity]; p.forEach(function (q) { if (q[0] < r[0]) r[0] = q[0]; if (q[1] < r[1]) r[1] = q[1]; if (q[0] > r[2]) r[2] = q[0]; if (q[1] > r[3]) r[3] = q[1]; }); return r; };
    var A = bb(a), B = bb(b), y0 = Math.max(A[1], B[1]), y1 = Math.min(A[3], B[3]);
    if (y1 <= y0 || Math.min(A[2], B[2]) <= Math.max(A[0], B[0])) return { area: 0, at: null };
    rows = rows || 600; var step = (y1 - y0) / rows, sum = 0, cx = 0, cy = 0;
    for (var r = 0; r < rows; r++) {
      var y = y0 + (r + 0.5) * step, xa = spansAt(a, y), xb = spansAt(b, y), i = 0, j = 0;
      while (i + 1 < xa.length && j + 1 < xb.length) {
        var lo = Math.max(xa[i], xb[j]), hi = Math.min(xa[i + 1], xb[j + 1]);
        if (hi > lo) { sum += hi - lo; cx += (hi - lo) * (lo + hi) / 2; cy += (hi - lo) * y; }
        if (xa[i + 1] < xb[j + 1]) i += 2; else j += 2;
      }
    }
    return { area: sum * step, at: sum ? [cx / sum, cy / sum] : null };
  }
  /**
   * Floor that two approved area shapes both claim on the same sheet. Two different items over one floor is a scope
   * collision; the same item twice is a double trace. Deducts and pending shapes are not claims.
   */
  function overlapReport(shapes, uppOf, minSf) {
    var out = [], areas = shapes.filter(function (s) { return s.kind === 'area' && s.approved && s.pts && s.pts.length >= 3; });
    for (var i = 0; i < areas.length; i++) for (var j = i + 1; j < areas.length; j++) {
      var a = areas[i], b = areas[j]; if (a.sheetId !== b.sheetId) continue;
      var upp = uppOf(a.sheetId, a); if (!upp) continue;
      var o = overlapArea(a.pts, b.pts), sf = o.area * upp * upp;
      if (sf >= (minSf === undefined ? 0.5 : minSf)) out.push({ sheetId: a.sheetId, a: a.id, b: b.id, condA: a.condId, condB: b.condId, same: a.condId === b.condId, sf: sf, at: o.at });
    }
    return out.sort(function (p, q) { return q.sf - p.sf; });
  }

  /** What changed between two takeoffs, item by item. Lines are rollup() rows; items are matched by id, then by name. */
  function compareTakeoffs(before, after) {
    var rows = [], used = {};
    after.forEach(function (n) {
      var o = before.filter(function (q) { return q.id === n.id; })[0] || before.filter(function (q) { return !used[q.id] && q.name === n.name && q.unit === n.unit; })[0];
      if (o) used[o.id] = 1;
      var b = o ? o.qty : 0, d = n.qty - b;
      rows.push({ name: n.name, unit: n.unit, before: b, after: n.qty, delta: d, pct: b ? d / b * 100 : null, costBefore: o ? o.total : 0, costAfter: n.total,
        status: !o ? 'added' : Math.abs(d) < 0.005 && Math.abs(n.total - o.total) < 0.005 ? 'same' : 'changed' });
    });
    before.forEach(function (o) { if (!used[o.id]) rows.push({ name: o.name, unit: o.unit, before: o.qty, after: 0, delta: -o.qty, pct: -100, costBefore: o.total, costAfter: 0, status: 'removed' }); });
    var cb = 0, ca = 0; rows.forEach(function (r) { cb += r.costBefore; ca += r.costAfter; });
    return { rows: rows, changed: rows.filter(function (r) { return r.status !== 'same'; }).length, costBefore: cb, costAfter: ca, costDelta: ca - cb };
  }

  /* ---------- the measure kit: curved runs, flipping, roll goods, where two finishes meet ---------- */

  /** A smooth curve through the clicked points (Catmull-Rom, centripetal), as a polyline fine enough to measure. */
  function splinePoints(pts, per) {
    if (!pts || pts.length < 3) return (pts || []).map(function (p) { return [p[0], p[1]]; });
    per = per || 16; var out = [[pts[0][0], pts[0][1]]], n = pts.length;
    function knot(t, a, b) { return t + Math.pow(Math.hypot(b[0] - a[0], b[1] - a[1]), 0.5); }
    for (var i = 0; i < n - 1; i++) {
      var p1 = pts[i], p2 = pts[i + 1], p0 = i ? pts[i - 1] : [2 * p1[0] - p2[0], 2 * p1[1] - p2[1]], p3 = i + 2 < n ? pts[i + 2] : [2 * p2[0] - p1[0], 2 * p2[1] - p1[1]];
      var t0 = 0, t1 = knot(t0, p0, p1), t2 = knot(t1, p1, p2), t3 = knot(t2, p2, p3);
      if (t2 - t1 < 1e-9) continue;
      for (var k = 1; k <= per; k++) {
        var t = t1 + (t2 - t1) * k / per, pt = [0, 0];
        for (var d = 0; d < 2; d++) {
          var A1 = (t1 - t) / (t1 - t0 || 1) * p0[d] + (t - t0) / (t1 - t0 || 1) * p1[d], A2 = (t2 - t) / (t2 - t1) * p1[d] + (t - t1) / (t2 - t1) * p2[d], A3 = (t3 - t) / (t3 - t2 || 1) * p2[d] + (t - t2) / (t3 - t2 || 1) * p3[d];
          var B1 = (t2 - t) / (t2 - t0) * A1 + (t - t0) / (t2 - t0) * A2, B2 = (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3;
          pt[d] = (t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2;
        }
        out.push(pt);
      }
    }
    return out;
  }
  /** Mirror a shape about its own centre: 'h' left to right, 'v' top to bottom. Area and length do not change. */
  function flipShape(pts, axis) {
    var lo = Infinity, hi = -Infinity, d = axis === 'v' ? 1 : 0;
    pts.forEach(function (p) { if (p[d] < lo) lo = p[d]; if (p[d] > hi) hi = p[d]; });
    return pts.map(function (p) { var q = [p[0], p[1]]; q[d] = lo + hi - p[d]; return q; });
  }
  /**
   * Roll goods over one room: lanes one roll wide laid side by side, each cut as long as the room is at its longest
   * across that lane, plus trim. polygon in feet. opts: widthFt, dir (0: rolls run along x, 90: along y), trimFt per cut,
   * maxRollFt. Returns cuts (with their boxes, in the polygon's own axes), seams between lanes, and what to order.
   */
  /**
   * Narrow strips nested on one length of roll. Widest first (longest first among equals), each strip is laid at the
   * lowest place across the roll where it fits, so a short strip can go on the end of another instead of starting a
   * length of its own: three strips 7, 4 and 3 ft wide and 25, 21 and 17 ft long take 38 ft, the third on the end
   * of the second, not 25 + 17. Strips are {w, len}; the roll is fullFt wide. Returns the length taken, and that
   * length as cuts: one for each level the strips start at, each as long as that level adds.
   */
  function nestStrips(strips, fullFt) {
    var sky = [{ x: 0, w: fullFt, y: 0 }], placed = [];
    strips.slice().sort(function (p, q) { return Math.abs(q.w - p.w) > 1e-9 ? q.w - p.w : q.len - p.len; }).forEach(function (q) {
      var best = null, w = Math.min(q.w, fullFt);
      sky.forEach(function (g) {
        if (g.x + w > fullFt + 1e-6) return;
        var y = 0; sky.forEach(function (h) { if (h.x < g.x + w - 1e-9 && h.x + h.w > g.x + 1e-9) y = Math.max(y, h.y); });
        if (!best || y < best.y - 1e-9) best = { x: g.x, y: y };
      });
      var x0 = best.x, x1 = best.x + w, next = [];
      sky.forEach(function (g) {
        if (g.x + g.w <= x0 + 1e-9 || g.x >= x1 - 1e-9) { next.push(g); return; }
        if (g.x < x0 - 1e-9) next.push({ x: g.x, w: x0 - g.x, y: g.y });
        if (g.x + g.w > x1 + 1e-9) next.push({ x: x1, w: g.x + g.w - x1, y: g.y });
      });
      next.push({ x: x0, w: w, y: best.y + q.len }); sky = next.sort(function (a, b) { return a.x - b.x; });
      placed.push({ x: x0, y: best.y, w: w, len: q.len });
    });
    var levels = [], cuts = [], run = 0;
    placed.forEach(function (p) { if (!levels.some(function (y) { return Math.abs(y - p.y) < 1e-6; })) levels.push(p.y); });
    levels.sort(function (a, b) { return a - b; }).forEach(function (y) {
      var top = 0; placed.forEach(function (p) { if (Math.abs(p.y - y) < 1e-6) top = Math.max(top, p.y + p.len); });
      if (top > run + 1e-6) { cuts.push(top - run); run = top; }
    });
    return { cuts: cuts, lengthFt: run, placed: placed };
  }
  /**
   * Cuts packed into rolls of one length: the full-width cuts longest first, then the nested lengths (after) in the
   * order they come, each into the first roll with room for it. A cut longer than a roll takes whole rolls and is
   * counted in tooLong. endWasteFt is what is left on the end of every roll but the last one started: those are
   * bought whole, and the last is cut to length.
   */
  function packRolls(lengths, maxFt, after) {
    var bins = [], tooLong = 0;
    lengths.slice().sort(function (p, q) { return q - p; }).concat(after || []).forEach(function (L) {
      if (L > maxFt + 1e-9) { tooLong++; var left = L; while (left > 1e-6) { bins.push(maxFt - Math.min(left, maxFt)); left -= maxFt; } return; }
      for (var u = 0; u < bins.length; u++) if (bins[u] >= L - 1e-9) { bins[u] -= L; return; }
      bins.push(maxFt - L);
    });
    var waste = bins.reduce(function (t, b) { return t + b; }, 0) - (bins.length ? bins[bins.length - 1] : 0);
    return { rolls: bins.length, tooLong: tooLong, endWasteFt: Math.max(0, waste) };
  }
  /**
   * Which way an item's rolls run: 0 across the sheet, 90 up it. With dir 'auto' every room of the item is laid both
   * ways and the way that takes less off the roll in all is kept (on a tie the way with less seam, then up the sheet): one direction for the whole
   * item, because pile and pattern have to run one way from room to room. Counts the item's approved areas, or all of
   * them while none is approved yet.
   */
  function rollItemDir(c, shapes, uppOf) {
    if (!c.roll || c.roll.dir !== 'auto') return c.roll && c.roll.dir === 90 ? 90 : 0;
    var mine = shapes.filter(function (s) { return s.condId === c.id && s.kind === 'area' && uppOf(s.sheetId, s); }), ok = mine.filter(function (s) { return s.approved; }), use = ok.length ? ok : mine, tot = [0, 0], seam = [0, 0];
    use.forEach(function (s) { var upp = uppOf(s.sheetId, s), poly = s.pts.map(function (p) { return [p[0] * upp, p[1] * upp]; });
      [0, 90].forEach(function (d, i) { var r = rollLayout(poly, { widthFt: c.roll.width, dir: d, trimFt: c.roll.trim || 0, patternFt: c.roll.pattern || 0, seamAllowFt: c.roll.allow || 0, fills: !!c.roll.fills }); if (r) { tot[i] += r.cutFt; seam[i] += r.seamFt; } }); });
    if (Math.abs(tot[1] - tot[0]) > 1e-6) return tot[1] < tot[0] ? 90 : 0;
    return seam[1] <= seam[0] + 1e-6 ? 90 : 0;                 // the same length either way: fewer feet of seam, and up the sheet if that is the same too
  }
  /** rollLayout, with dir 'auto' laid both ways and the way that takes less off the roll kept (fewer seams on a tie). */
  function rollBest(poly, opts) {
    if (!opts || opts.dir !== 'auto') return rollLayout(poly, opts);
    var a = rollLayout(poly, Object.assign({}, opts, { dir: 0 })), b = rollLayout(poly, Object.assign({}, opts, { dir: 90 }));
    if (!a || !b) return a || b;
    return b.cutFt < a.cutFt - 1e-6 || (Math.abs(b.cutFt - a.cutFt) <= 1e-6 && b.seamFt <= a.seamFt + 1e-6) ? b : a;      // all else equal, up the sheet
  }
  function rollLayout(poly, opts) {
    opts = opts || {}; var full = opts.widthFt, trim = opts.trimFt || 0, turn = opts.dir === 90;
    if (!(full > 0) || !poly || poly.length < 3) return null;
    // a seam allowance is the strip lost where two widths overlap and are cut through: each lane covers that much less
    var allow = opts.seamAllowFt > 0 && opts.seamAllowFt < full / 2 ? opts.seamAllowFt : 0, Wd = full - allow, repeat = opts.patternFt > 0 ? opts.patternFt : 0;
    var P = poly.map(function (p) { return turn ? [p[1], p[0]] : [p[0], p[1]]; }), y0 = Infinity, y1 = -Infinity;
    P.forEach(function (p) { if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1]; });
    // the seams can be slid across the room: shiftFt is how far in from the starting wall the first seam falls
    var shift = ((opts.shiftFt || 0) % Wd + Wd) % Wd, s0 = shift > 1e-6 ? y0 + shift - Wd : y0;
    // one cut can be laid narrower than the roll (laneFt: { cut's lane number: its width }); the widths after it move up to meet it
    var edges = [s0], lw = opts.laneFt || {};
    while (edges[edges.length - 1] < y1 - 1e-6 && edges.length < 400) { var wk = +lw[edges.length]; edges.push(edges[edges.length - 1] + (wk >= 0.5 && wk < Wd - 1e-6 ? wk : Wd)); }
    var lanes = Math.max(1, edges.length - 1), cuts = [], seams = [], seamFt = 0, crossFt = 0, pieces = 0;
    for (var k = 0; k < lanes; k++) {
      var a = Math.max(y0, edges[k]), b = Math.min(y1, edges[k + 1]), ivs = [], S = 9;
      for (var i = 0; i < S; i++) { var xs = spansAt(P, a + (b - a) * (i + 0.5) / S); for (var j = 0; j + 1 < xs.length; j += 2) ivs.push([xs[j], xs[j + 1]]); }
      ivs.sort(function (p, q) { return p[0] - q[0]; });
      var merged = [];
      ivs.forEach(function (v) { var last = merged[merged.length - 1]; if (last && v[0] <= last[1] + 0.25) last[1] = Math.max(last[1], v[1]); else merged.push([v[0], v[1]]); });
      merged.forEach(function (v) { if (v[1] - v[0] < 0.05) return; var cut = { lane: k + 1, widthFt: b - a, narrow: +lw[k + 1] >= 0.5 && +lw[k + 1] < Wd - 1e-6, lengthFt: v[1] - v[0] + trim, box: turn ? [a, v[0], b, v[1]] : [v[0], a, v[1], b] };
        // a fill: a lane half the roll or less is cut as pieces side by side off one length of roll and laid end to end,
        // so it takes that fraction of its length off the roll, at the cost of a cross seam at each joint
        var across = opts.fills ? Math.floor((full + 1e-6) / (b - a + allow)) : 1;
        if (across >= 2) { cut.fill = across; cut.laidFt = cut.lengthFt; cut.lengthFt = cut.lengthFt / across; crossFt += (across - 1) * (b - a); pieces += across - 1; }
        cuts.push(cut); });
      if (k) { var sx = spansAt(P, a + 1e-4); for (var q = 0; q + 1 < sx.length; q += 2) { seamFt += sx[q + 1] - sx[q]; seams.push(turn ? [[a, sx[q]], [a, sx[q + 1]]] : [[sx[q], a], [sx[q + 1], a]]); } }
    }
    // a patterned material: every cut after the first carries one repeat more, so the pattern can be slid to match its neighbour
    cuts.forEach(function (c, i) { c.no = i + 1; c.matchFt = repeat && i ? repeat : 0; c.lengthFt += c.matchFt; });
    var cutFt = cuts.reduce(function (t, c) { return t + c.lengthFt; }, 0), net = polyArea(poly), rolls = null, tooLong = 0;
    if (opts.maxRollFt > 0) { var pk = packRolls(cuts.map(function (c) { return c.lengthFt; }), opts.maxRollFt); rolls = pk.rolls; tooLong = pk.tooLong; }
    return { lanes: lanes, cuts: cuts, cutFt: cutFt, orderSF: cutFt * full, orderSY: cutFt * full / 9, netSF: net, wastePct: net ? (cutFt * full / net - 1) * 100 : 0,
      matchFt: repeat ? repeat * Math.max(0, cuts.length - 1) : 0, seamAllowFt: allow, coverFt: Wd,
      seamFt: seamFt + crossFt, crossSeamFt: crossFt, pieces: cuts.length + pieces, seams: seams, rolls: rolls, tooLong: tooLong, widthFt: full, shiftFt: shift, turn: turn, across: [y0, y1] };
  }
  /**
   * Where two rooms meet: stretches where an edge of one runs alongside an edge of the other within gap. Flood-traced
   * rooms stop at the faces of the wall or threshold between them, so the edges are near each other, not shared.
   * Returns [{a, b, length}] in the polygons' own units, each run drawn midway between the two edges.
   */
  function sharedRuns(A, B, gap, minLen) {
    var out = [], n = A.length, m = B.length; minLen = minLen === undefined ? gap : minLen;
    for (var i = 0; i < n; i++) {
      var a0 = A[i], a1 = A[(i + 1) % n], ux = a1[0] - a0[0], uy = a1[1] - a0[1], L = Math.hypot(ux, uy); if (L < 1e-9) continue; ux /= L; uy /= L;
      for (var j = 0; j < m; j++) {
        var b0 = B[j], b1 = B[(j + 1) % m], vx = b1[0] - b0[0], vy = b1[1] - b0[1], M = Math.hypot(vx, vy); if (M < 1e-9) continue;
        if (Math.abs(ux * vy - uy * vx) / M > 0.05) continue;                                   // not parallel
        var d0 = (b0[0] - a0[0]) * -uy + (b0[1] - a0[1]) * ux, d1 = (b1[0] - a0[0]) * -uy + (b1[1] - a0[1]) * ux;
        if (Math.abs(d0) > gap || Math.abs(d1) > gap) continue;
        var s0 = (b0[0] - a0[0]) * ux + (b0[1] - a0[1]) * uy, s1 = (b1[0] - a0[0]) * ux + (b1[1] - a0[1]) * uy;
        var lo = Math.max(0, Math.min(s0, s1)), hi = Math.min(L, Math.max(s0, s1)); if (hi - lo < minLen) continue;
        var off = (d0 + d1) / 4;                                                                // midway between the two edges
        out.push({ a: [a0[0] + ux * lo - uy * off, a0[1] + uy * lo + ux * off], b: [a0[0] + ux * hi - uy * off, a0[1] + uy * hi + ux * off], length: hi - lo });
      }
    }
    return out;
  }

  /** A printed dimension measured at the sheet's scale. Within 1% the scale holds; past 5% it is the wrong scale, not a drafting slip. */
  function dimensionCheck(measuredFt, printedFt) {
    if (!(measuredFt > 0) || !(printedFt > 0)) return null;
    var err = (measuredFt / printedFt - 1) * 100, a = Math.abs(err);
    return { errPct: err, verdict: a <= 1 ? 'holds' : a <= 5 ? 'off' : 'wrong', factor: printedFt / measuredFt };
  }

  /* ---------- zip: reading a plan set or a project archive, and writing an archive (stored, not compressed) ---------- */

  var CRC_T = null;
  function crc32(bytes) {
    if (!CRC_T) { CRC_T = new Uint32Array(256); for (var n = 0; n < 256; n++) { var c = n; for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; CRC_T[n] = c >>> 0; } }
    var crc = 0xFFFFFFFF; for (var i = 0; i < bytes.length; i++) crc = CRC_T[(crc ^ bytes[i]) & 255] ^ (crc >>> 8);
    return (crc ^ 0xFFFFFFFF) >>> 0;
  }
  function utf8(str) { return new TextEncoder().encode(str); }
  /** files: [{name, data: Uint8Array}] -> Uint8Array of a zip with every file stored as it is. PDFs are already compressed inside. */
  function zipStore(files) {
    var parts = [], central = [], off = 0;
    files.forEach(function (f) {
      var name = utf8(f.name), crc = crc32(f.data), h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, 0, true); h.setUint32(10, 0x00210000, true);
      h.setUint32(14, crc, true); h.setUint32(18, f.data.length, true); h.setUint32(22, f.data.length, true); h.setUint16(26, name.length, true); h.setUint16(28, 0, true);
      var c = new DataView(new ArrayBuffer(46));
      c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true); c.setUint16(10, 0, true); c.setUint32(12, 0x00210000, true);
      c.setUint32(16, crc, true); c.setUint32(20, f.data.length, true); c.setUint32(24, f.data.length, true); c.setUint16(28, name.length, true); c.setUint32(42, off, true);
      parts.push(new Uint8Array(h.buffer), name, f.data); central.push(new Uint8Array(c.buffer), name); off += 30 + name.length + f.data.length;
    });
    var csize = central.reduce(function (t, p) { return t + p.length; }, 0), e = new DataView(new ArrayBuffer(22));
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, csize, true); e.setUint32(16, off, true);
    var all = parts.concat(central, [new Uint8Array(e.buffer)]), out = new Uint8Array(off + csize + 22), at = 0;
    all.forEach(function (p) { out.set(p, at); at += p.length; });
    return out;
  }
  /** The entries of a zip, from its directory at the end. Folders and Mac resource forks are left out. */
  function zipList(bytes) {
    var v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), e = -1;
    for (var i = bytes.length - 22; i >= Math.max(0, bytes.length - 66000); i--) if (v.getUint32(i, true) === 0x06054b50) { e = i; break; }
    if (e < 0) throw new Error('not a zip file');
    var n = v.getUint16(e + 10, true), at = v.getUint32(e + 16, true), out = [], dec = new TextDecoder();
    if (at === 0xFFFFFFFF) throw new Error('this zip is over 4 GB, which is not supported');
    for (var k = 0; k < n; k++) {
      if (v.getUint32(at, true) !== 0x02014b50) throw new Error('the zip directory is damaged');
      var method = v.getUint16(at + 10, true), cs = v.getUint32(at + 20, true), us = v.getUint32(at + 24, true), nl = v.getUint16(at + 28, true), xl = v.getUint16(at + 30, true), cl = v.getUint16(at + 32, true), lo = v.getUint32(at + 42, true);
      var name = dec.decode(bytes.subarray(at + 46, at + 46 + nl));
      if (!/\/$/.test(name) && !/(^|\/)(__MACOSX\/|\._|\.DS_Store)/.test(name)) out.push({ name: name, method: method, csize: cs, usize: us, crc: v.getUint32(at + 16, true), local: lo, encrypted: !!(v.getUint16(at + 8, true) & 1) });
      at += 46 + nl + xl + cl;
    }
    return out;
  }
  /** One entry's bytes. Stored entries are sliced out; deflated ones go through the platform's own inflater. */
  async function zipRead(bytes, entry) {
    if (entry.encrypted) throw new Error(entry.name + ' is password protected');
    var v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), start = entry.local + 30 + v.getUint16(entry.local + 26, true) + v.getUint16(entry.local + 28, true), raw = bytes.subarray(start, start + entry.csize);
    if (entry.method === 0) return raw.slice();
    if (entry.method !== 8) throw new Error(entry.name + ' uses a compression this app cannot read');
    if (typeof DecompressionStream === 'undefined') throw new Error('this browser cannot unpack compressed zips');
    var out = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer());
    if (crc32(out) !== entry.crc) throw new Error(entry.name + ' is damaged inside the zip');
    return out;
  }

  /** Markups in a stated order: tax on material, then overhead on cost, then profit on cost plus overhead. */
  function priceTotals(lines, markups) {
    var m = markups || {}, material = 0, labour = 0;
    lines.forEach(function (l) { material += l.material; labour += l.labour; });
    var tax = material * (m.taxPct || 0) / 100;
    var cost = material + labour + tax;
    var overhead = cost * (m.overheadPct || 0) / 100;
    // profit as a markup on cost, or (profitMode 'margin') as that share of the selling price
    var pp = m.profitPct || 0, profit = m.profitMode === 'margin' ? (pp < 100 ? (cost + overhead) * pp / (100 - pp) : 0) : (cost + overhead) * pp / 100;
    return { material: material, labour: labour, tax: tax, cost: cost, overhead: overhead, profit: profit, total: cost + overhead + profit };
  }

  /** Base bid and each alternate priced apart, with the same markups. */
  function priceBid(lines, markups) {
    var names = [];
    lines.forEach(function (l) { if (l.alt && names.indexOf(l.alt) < 0) names.push(l.alt); });
    return {
      base: priceTotals(lines.filter(function (l) { return !l.alt; }), markups),
      alternates: names.map(function (n) { return { name: n, totals: priceTotals(lines.filter(function (l) { return l.alt === n; }), markups) }; })
    };
  }

  /* ---------- walls: measurements of each pixel's surroundings, scored by a small trained network ---------- */

  var WALL_F = 17;
  /**
   * What the wall model is shown for a pixel, all in feet so one model serves any drawing scale:
   * how thick and how long the stroke or gap it sits in is, what lies on each side, how much ink is around,
   * and the same again after hatch has been closed up into solid shapes. Returns {cand, fill(i, out)}:
   * cand marks pixels thin enough to be wall at all; everything else is not wall without asking the model.
   */
  function wallFeatures(lum, W, H, ppf) {
    var n = W * H, i, x, y, ink = new Uint8Array(n), T = Math.min(250, Math.max(3, Math.round(1.9 * ppf))), CAP = 255;
    for (i = 0; i < n; i++) ink[i] = lum[i] < 200 ? 1 : 0;
    // hatch closed into solid: a square closing a little wider than hatch spacing
    var rc = Math.max(2, Math.round(0.16 * ppf)), I = new Int32Array((W + 1) * (H + 1)), W1 = W + 1;
    for (y = 0; y < H; y++) { var row = 0; for (x = 0; x < W; x++) { row += ink[y * W + x]; I[(y + 1) * W1 + x + 1] = I[y * W1 + x + 1] + row; } }
    function boxSum(S, x0, y0, x1, y1) { if (x0 < 0) x0 = 0; if (y0 < 0) y0 = 0; if (x1 > W) x1 = W; if (y1 > H) y1 = H; return S[y1 * W1 + x1] - S[y0 * W1 + x1] - S[y1 * W1 + x0] + S[y0 * W1 + x0]; }
    var dil = new Uint8Array(n), closed = new Uint8Array(n), J = new Int32Array((W + 1) * (H + 1));
    for (y = 0; y < H; y++) for (x = 0; x < W; x++) dil[y * W + x] = boxSum(I, x - rc, y - rc, x + rc + 1, y + rc + 1) > 0 ? 1 : 0;
    for (y = 0; y < H; y++) { row = 0; for (x = 0; x < W; x++) { row += dil[y * W + x]; J[(y + 1) * W1 + x + 1] = J[y * W1 + x + 1] + row; } }
    var full = (2 * rc + 1) * (2 * rc + 1);
    for (y = 0; y < H; y++) for (x = 0; x < W; x++) closed[y * W + x] = (ink[y * W + x] || boxSum(J, x - rc, y - rc, x + rc + 1, y + rc + 1) === full) ? 1 : 0;
    dil = null; J = null;
    // run lengths of same-valued pixels across and down (capped), and each pixel's place in its run
    function runs(m) {
      var rh = new Uint8Array(n), ph = new Uint8Array(n), rv = new Uint8Array(n), pv = new Uint8Array(n), a, b, k, len;
      for (y = 0; y < H; y++) for (a = 0; a < W; a = b) { k = y * W; b = a + 1; while (b < W && m[k + b] === m[k + a]) b++; len = Math.min(CAP, b - a); for (x = a; x < b; x++) { rh[k + x] = len; ph[k + x] = Math.min(CAP, x - a); } }
      for (x = 0; x < W; x++) for (a = 0; a < H; a = b) { b = a + 1; while (b < H && m[b * W + x] === m[a * W + x]) b++; len = Math.min(CAP, b - a); for (y = a; y < b; y++) { rv[y * W + x] = len; pv[y * W + x] = Math.min(CAP, y - a); } }
      // how far the narrowness carries on along the other direction: the length of the wall, or of the letter stroke
      var qv = new Uint8Array(n), qh = new Uint8Array(n);
      for (x = 0; x < W; x++) for (a = 0; a < H; a = b) { b = a + 1; var ok = rh[a * W + x] <= T; while (b < H && m[b * W + x] === m[a * W + x] && (rh[b * W + x] <= T) === ok) b++; len = ok ? Math.min(CAP, b - a) : 0; for (y = a; y < b; y++) qv[y * W + x] = len; }
      for (y = 0; y < H; y++) for (a = 0; a < W; a = b) { k = y * W; b = a + 1; var ok2 = rv[k + a] <= T; while (b < W && m[k + b] === m[k + a] && (rv[k + b] <= T) === ok2) b++; len = ok2 ? Math.min(CAP, b - a) : 0; for (x = a; x < b; x++) qh[k + x] = len; }
      return { rh: rh, ph: ph, rv: rv, pv: pv, qv: qv, qh: qh };
    }
    var A = runs(ink), B = runs(closed), cand = new Uint8Array(n);
    for (i = 0; i < n; i++) if (Math.min(A.rh[i], A.rv[i]) <= T || (closed[i] && Math.min(B.rh[i], B.rv[i]) <= T)) cand[i] = 1;
    var bS = Math.max(2, Math.round(0.2 * ppf)), bL = Math.round(1 * ppf);
    function fill(i, o) {
      var x = i % W, y = (i - x) / W, rh = A.rh[i], rv = A.rv[i], nh = rh <= rv, tN = nh ? rh : rv, tL = nh ? rv : rh, s1 = 0, s2 = 0, o1 = 0, o2 = 0, a, b, j;
      if (tN <= T) {
        if (nh) {                                           // narrow across: look left and right
          a = x - A.ph[i] - 1; b = x - A.ph[i] + rh;
          if (a >= 0) { s1 = A.rh[y * W + a]; j = a - s1; if (s1 < CAP && j >= 0) o1 = A.rh[y * W + j]; }
          if (b < W) { s2 = A.rh[y * W + b]; j = b + s2; if (s2 < CAP && j < W) o2 = A.rh[y * W + j]; }
        } else {
          a = y - A.pv[i] - 1; b = y - A.pv[i] + rv;
          if (a >= 0) { s1 = A.rv[a * W + x]; j = a - s1; if (s1 < CAP && j >= 0) o1 = A.rv[j * W + x]; }
          if (b < H) { s2 = A.rv[b * W + x]; j = b + s2; if (s2 < CAP && j < H) o2 = A.rv[j * W + x]; }
        }
      }
      var c = closed[i], rhc = B.rh[i], rvc = B.rv[i], nhc = rhc <= rvc, tNc = nhc ? rhc : rvc, tLc = nhc ? rvc : rhc, f1 = 0, f2 = 0;
      if (c && tNc <= T) {                                  // the two faces of the closed-up shape: real outlines run long, lettering does not
        if (nhc) { a = y * W + x - B.ph[i]; b = a + rhc - 1; if (ink[a]) f1 = A.rv[a]; if (ink[b]) f2 = A.rv[b]; }
        else { a = (y - B.pv[i]) * W + x; b = a + (rvc - 1) * W; if (ink[a]) f1 = A.rh[a]; if (ink[b]) f2 = A.rh[b]; }
      }
      var cl = function (v, m) { v = v / ppf; return v > m ? m : v; };
      o[0] = ink[i]; o[1] = lum[i] / 255; o[2] = cl(tN, 3); o[3] = cl(tL, 6); o[4] = cl(nh ? A.qv[i] : A.qh[i], 10);
      o[5] = cl(Math.min(s1, s2), 3); o[6] = cl(Math.max(s1, s2), 3); o[7] = cl(Math.min(o1, o2), 6); o[8] = cl(Math.max(o1, o2), 6);
      o[9] = c; o[10] = cl(tNc, 3); o[11] = cl(tLc, 6); o[12] = c ? cl(nhc ? B.qv[i] : B.qh[i], 10) : 0; o[13] = cl(Math.min(f1, f2), 8); o[14] = cl(Math.max(f1, f2), 8);
      o[15] = boxSum(I, x - bS, y - bS, x + bS + 1, y + bS + 1) / ((2 * bS + 1) * (2 * bS + 1)); o[16] = boxSum(I, x - bL, y - bL, x + bL + 1, y + bL + 1) / ((2 * bL + 1) * (2 * bL + 1));
    }
    return { cand: cand, fill: fill, ink: ink };
  }
  /** The network: inputs scaled by the training set's mean and spread, two small hidden layers, one output between 0 and 1. */
  function wallNet(model) {
    var mu = model.mean, sd = model.std, W1 = model.W1, b1 = model.b1, W2 = model.W2, b2 = model.b2, W3 = model.W3, b3 = model.b3, h1n = b1.length, h2n = b2.length;
    var z = new Float32Array(WALL_F), h1 = new Float32Array(h1n), h2 = new Float32Array(h2n);
    return function (f) {
      var j, k, s;
      for (k = 0; k < WALL_F; k++) z[k] = (f[k] - mu[k]) / sd[k];
      for (j = 0; j < h1n; j++) { s = b1[j]; for (k = 0; k < WALL_F; k++) s += W1[j * WALL_F + k] * z[k]; h1[j] = s > 0 ? s : 0; }
      for (j = 0; j < h2n; j++) { s = b2[j]; for (k = 0; k < h1n; k++) s += W2[j * h1n + k] * h1[k]; h2[j] = s > 0 ? s : 0; }
      s = b3; for (k = 0; k < h2n; k++) s += W3[k] * h2[k];
      return 1 / (1 + Math.exp(-s));
    };
  }
  /** Wall mask (1 = wall) for a picture. box, when given, limits the pixels scored: [x0, y0, x1, y1]. */
  function wallMask(lum, W, H, ppf, model, box, thresh) {
    var F = wallFeatures(lum, W, H, ppf), net = wallNet(model), out = new Uint8Array(W * H), f = new Float32Array(WALL_F), th = thresh || 0.5;
    var x0 = box ? Math.max(0, box[0] | 0) : 0, y0 = box ? Math.max(0, box[1] | 0) : 0, x1 = box ? Math.min(W, Math.ceil(box[2])) : W, y1 = box ? Math.min(H, Math.ceil(box[3])) : H;
    for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) { var i = y * W + x; if (!F.cand[i]) continue; F.fill(i, f); if (net(f) >= th) out[i] = 1; }
    return out;
  }

  /**
   * Centre lines of a wall mask, as paths in pixels. The mask is thinned to one pixel wide, followed from joint to joint,
   * and tidied: stubs shorter than a wall is thick are dropped, each free end is carried out to the end of the wall,
   * and (opts.bridgeFt) two ends facing each other across a doorway are joined so the wall is measured through the opening.
   * Returns { paths: [{pts, lengthFt, bridged}], lengthFt, bridges, dropped }.
   */
  function wallLines(mask, W, H, ppf, opts) {
    opts = opts || {};
    var n = W * H, m = new Uint8Array(mask), i, x, y, k, minLen = (opts.minFt || 2) * ppf, bridge = (opts.bridgeFt || 0) * ppf;
    // pin holes filled, lone specks dropped, so thinning does not loop round them
    for (y = 1; y < H - 1; y++) for (x = 1; x < W - 1; x++) { i = y * W + x; var c4 = mask[i - 1] + mask[i + 1] + mask[i - W] + mask[i + W]; if (!mask[i] && c4 >= 3) m[i] = 1; else if (mask[i] && c4 === 0) m[i] = 0; }
    for (x = 0; x < W; x++) { m[x] = 0; m[(H - 1) * W + x] = 0; } for (y = 0; y < H; y++) { m[y * W] = 0; m[y * W + W - 1] = 0; }
    // a floor pattern or a dimension line running into a wall leaves a hair-thin slit across the mask; close slits up
    var slit = Math.max(2, Math.round(0.08 * ppf)), src = new Uint8Array(m), d, u1, u2;
    for (y = slit; y < H - slit; y++) for (x = slit; x < W - slit; x++) {
      i = y * W + x; if (src[i]) continue;
      u1 = 0; u2 = 0; for (d = 1; d <= slit; d++) { if (!u1 && src[i - d * W]) u1 = d; if (!u2 && src[i + d * W]) u2 = d; }
      if (u1 && u2 && u1 + u2 - 1 <= slit) { m[i] = 1; continue; }
      u1 = 0; u2 = 0; for (d = 1; d <= slit; d++) { if (!u1 && src[i - d]) u1 = d; if (!u2 && src[i + d]) u2 = d; }
      if (u1 && u2 && u1 + u2 - 1 <= slit) m[i] = 1;
    }
    src = null;
    // Scraps the model marks by mistake are thinner and shorter than walls: a hairline of furniture, a sliver between
    // two lines. Anything under about two inches thick, or any blob shorter than a foot and a half, is taken out
    // before the centre lines are drawn.
    function thickness(mm) {
      var th = new Uint16Array(n), a, b, len;
      for (y = 0; y < H; y++) for (a = 0; a < W; a = b) { if (!mm[y * W + a]) { b = a + 1; continue; } b = a + 1; while (b < W && mm[y * W + b]) b++; len = b - a; for (x = a; x < b; x++) th[y * W + x] = len; }
      for (x = 0; x < W; x++) for (a = 0; a < H; a = b) { if (!mm[a * W + x]) { b = a + 1; continue; } b = a + 1; while (b < H && mm[b * W + x]) b++; len = b - a; for (y = a; y < b; y++) if (len < th[y * W + x]) th[y * W + x] = len; }
      return th;
    }
    var thinned = 0, specks = 0, tRef = 0;
    if (opts.clean !== false) {
      var th = thickness(m), hist = new Uint32Array(1024), tot = 0, acc = 0;
      for (i = 0; i < n; i++) if (m[i]) { hist[Math.min(1023, th[i])]++; tot++; }
      for (k = 1; k < 1024 && acc < tot * 0.2; k++) acc += hist[k];
      tRef = k - 1; var cut = Math.max(2, Math.round((opts.thinFt || 0.15) * ppf));   // about two inches: lighter than any wall, heavier than a drafting line
      for (i = 0; i < n; i++) if (m[i] && th[i] < cut) { m[i] = 0; thinned++; }
      th = null;
      var seenC = new Uint8Array(n), stC = [], comp = [], minExt = 1.5 * ppf;
      for (i = 0; i < n; i++) {
        if (!m[i] || seenC[i]) continue;
        comp.length = 0; stC.length = 0; stC.push(i); seenC[i] = 1; var bx0 = W, by0 = H, bx1 = 0, by1 = 0;
        while (stC.length) {
          var c0 = stC.pop(), c0x = c0 % W, c0y = (c0 / W) | 0; comp.push(c0); if (c0x < bx0) bx0 = c0x; if (c0x > bx1) bx1 = c0x; if (c0y < by0) by0 = c0y; if (c0y > by1) by1 = c0y;
          for (var dy8 = -1; dy8 <= 1; dy8++) for (var dx8 = -1; dx8 <= 1; dx8++) { var t8 = c0 + dy8 * W + dx8; if ((dx8 || dy8) && c0x + dx8 >= 0 && c0x + dx8 < W && t8 >= 0 && t8 < n && m[t8] && !seenC[t8]) { seenC[t8] = 1; stC.push(t8); } }
        }
        if (Math.max(bx1 - bx0, by1 - by0) < minExt) { for (k = 0; k < comp.length; k++) m[comp[k]] = 0; specks++; }
      }
      seenC = null;
    }
    // small enclosed gaps are wall too: the middle of a crossing, or a short length between a corner and a door
    var lab = new Uint8Array(n), st = [], holeMax = (opts.holeFt2 || 3) * ppf * ppf, cells = [];
    for (y = 1; y < H - 1; y++) for (x = 1; x < W - 1; x++) {
      i = y * W + x; if (m[i] || lab[i]) continue;
      cells.length = 0; st.length = 0; st.push(i); lab[i] = 1; var open = false;
      while (st.length) {
        var c = st.pop(), cx = c % W, cy = (c / W) | 0; if (cells.length <= holeMax) cells.push(c);
        if (cx <= 1 || cy <= 1 || cx >= W - 2 || cy >= H - 2) open = true;
        if (cx > 0 && !m[c - 1] && !lab[c - 1]) { lab[c - 1] = 1; st.push(c - 1); } if (cx < W - 1 && !m[c + 1] && !lab[c + 1]) { lab[c + 1] = 1; st.push(c + 1); }
        if (cy > 0 && !m[c - W] && !lab[c - W]) { lab[c - W] = 1; st.push(c - W); } if (cy < H - 1 && !m[c + W] && !lab[c + W]) { lab[c + W] = 1; st.push(c + W); }
      }
      if (!open && cells.length <= holeMax) for (k = 0; k < cells.length; k++) m[cells[k]] = 1;
    }
    lab = null;
    var body = new Uint8Array(m), list = [];
    for (i = 0; i < n; i++) if (m[i]) list.push(i);
    // thinning (Zhang and Suen's two-pass rule) over the list of wall pixels only
    var changed = true, pass, kill = [], q, p2, p3, p4, p5, p6, p7, p8, p9, B, A;
    while (changed) {
      changed = false;
      for (pass = 0; pass < 2; pass++) {
        kill.length = 0;
        for (q = 0; q < list.length; q++) {
          i = list[q]; p2 = m[i - W]; p3 = m[i - W + 1]; p4 = m[i + 1]; p5 = m[i + W + 1]; p6 = m[i + W]; p7 = m[i + W - 1]; p8 = m[i - 1]; p9 = m[i - W - 1];
          B = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9; if (B < 2 || B > 6) continue;
          A = (!p2 && p3) + (!p3 && p4) + (!p4 && p5) + (!p5 && p6) + (!p6 && p7) + (!p7 && p8) + (!p8 && p9) + (!p9 && p2); if (A !== 1) continue;
          if (pass === 0 ? (p2 * p4 * p6 === 0 && p4 * p6 * p8 === 0) : (p2 * p4 * p8 === 0 && p2 * p6 * p8 === 0)) kill.push(i);
        }
        if (kill.length) { changed = true; for (q = 0; q < kill.length; q++) m[kill[q]] = 0; var keep = []; for (q = 0; q < list.length; q++) if (m[list[q]]) keep.push(list[q]); list = keep; }
      }
    }
    // joints and ends: a pixel whose ring of neighbours is entered other than twice
    var NB = [-W, -W + 1, 1, W + 1, W, W - 1, -1, -W - 1], node = new Int32Array(n), nodes = [], stack = [];
    function crossings(i) { var c = 0, prev = m[i + NB[7]]; for (var d = 0; d < 8; d++) { var v = m[i + NB[d]]; if (v && !prev) c++; prev = v; } return c; }
    var isNode = new Uint8Array(n);
    for (q = 0; q < list.length; q++) { i = list[q]; var cn = crossings(i); if (cn !== 2) isNode[i] = 1; }
    for (q = 0; q < list.length; q++) {
      i = list[q]; if (!isNode[i] || node[i]) continue;
      var id = nodes.length + 1, sx = 0, sy = 0, cnt = 0; stack.length = 0; stack.push(i); node[i] = id;
      while (stack.length) { var j = stack.pop(); sx += j % W; sy += (j / W) | 0; cnt++; for (k = 0; k < 8; k++) { var t = j + NB[k]; if (isNode[t] && !node[t]) { node[t] = id; stack.push(t); } } }
      nodes.push({ x: sx / cnt, y: sy / cnt, edges: [] });
    }
    var seen = new Uint8Array(n), edges = [];
    function walk(from, first) {
      var pts = [[nodes[from - 1].x, nodes[from - 1].y]], cur = first, prev = -1, to = 0, guard = 0;
      while (guard++ < n) {
        seen[cur] = 1; pts.push([cur % W, (cur / W) | 0]);
        var next = -1, hit = 0;
        for (var pri = 0; pri < 2 && next < 0 && !hit; pri++) for (k = pri ? 1 : 0; k < 8; k += 2) {      // straight neighbours before diagonal ones
          var t = cur + NB[k]; if (!m[t] || t === prev) continue;
          if (node[t]) { if (node[t] !== from || pts.length > 3) { hit = node[t]; break; } continue; }
          if (!seen[t]) { next = t; break; }
        }
        if (hit) { to = hit; break; }
        if (next < 0) break;
        prev = cur; cur = next;
      }
      if (to) pts.push([nodes[to - 1].x, nodes[to - 1].y]);
      return { a: from, b: to, pts: pts };
    }
    for (q = 0; q < list.length; q++) {
      i = list[q]; if (!node[i]) continue;
      for (k = 0; k < 8; k++) { var t2 = i + NB[k]; if (m[t2] && !node[t2] && !seen[t2]) { var e = walk(node[i], t2); edges.push(e); } }
    }
    for (q = 0; q < list.length; q++) {                       // rings with no joint at all
      i = list[q]; if (node[i] || seen[i]) continue;
      nodes.push({ x: i % W, y: (i / W) | 0, edges: [] }); node[i] = nodes.length; var e2 = walk(nodes.length, i); e2.pts.push(e2.pts[1]); e2.b = e2.a; edges.push(e2);
    }
    function plen(pts) { var L = 0; for (var u = 1; u < pts.length; u++) L += Math.hypot(pts[u][0] - pts[u - 1][0], pts[u][1] - pts[u - 1][1]); return L; }
    function half(x, y) { x = Math.round(x); y = Math.round(y); var r = 0; while (r < 3 * ppf) { r++; if (!body[(y - r) * W + x] || !body[(y + r) * W + x] || !body[y * W + x - r] || !body[y * W + x + r]) break; } return r; }
    // stubs: an end branch no longer than the wall is thick there is the corner of the wall's end, not wall
    var deg, alive = edges.map(function () { return true; }), again = true, rounds = 0;
    function degrees() { deg = new Int32Array(nodes.length + 1); edges.forEach(function (e, u) { if (!alive[u]) return; deg[e.a]++; if (e.b) deg[e.b]++; }); }
    while (again && rounds++ < 4) {
      again = false; degrees();
      edges.forEach(function (e, u) {
        if (!alive[u] || !e.b || e.a === e.b) return;
        var endA = deg[e.a] === 1, endB = deg[e.b] === 1; if (endA === endB) return;
        var jn = nodes[(endA ? e.b : e.a) - 1], L = plen(e.pts);
        if (L <= 2.2 * half(jn.x, jn.y) + 2 && deg[endA ? e.b : e.a] >= 3) { alive[u] = false; again = true; }
      });
    }
    // chains through joints that now have only two branches become one path
    degrees();
    var paths = [], used = edges.map(function () { return false; }), at = {};
    edges.forEach(function (e, u) { if (!alive[u]) return; (at[e.a] = at[e.a] || []).push(u); if (e.b && e.b !== e.a) (at[e.b] = at[e.b] || []).push(u); });
    function extend(pts, endNode, fromEdge) {
      var nd = endNode, last = fromEdge, guard = 0;
      while (nd && deg[nd] === 2 && guard++ < 10000) {
        var nx = at[nd].filter(function (u) { return u !== last && !used[u]; })[0]; if (nx === undefined) break;
        var e = edges[nx]; used[nx] = true; var seg = e.a === nd ? e.pts : e.pts.slice().reverse();
        for (var u = 1; u < seg.length; u++) pts.push(seg[u]);
        nd = e.a === nd ? e.b : e.a; last = nx;
      }
      return nd;
    }
    edges.forEach(function (e, u) {
      if (!alive[u] || used[u]) return; used[u] = true;
      var pts = e.pts.slice(), endB = extend(pts, e.b, u); pts.reverse(); var endA = extend(pts, e.a, u);
      paths.push({ pts: pts, a: endB, b: endA });                // pts now runs from the far end back to the near one
    });
    // tidy each path, then carry free ends out to the end of the wall
    var eps = Math.max(1.5, 0.09 * ppf), out = [], dropped = 0, snap = (opts.snapFt || 1.6) * ppf, doorGap = Math.max(bridge, 4.5 * ppf), looseFt = opts.looseFt === undefined ? 8 : opts.looseFt;
    function square(pts) {                                      // thinning cuts a corner on the slant; put the corner back
      for (var u = 1; u + 2 < pts.length; u++) {
        var a = pts[u - 1], b = pts[u], c = pts[u + 1], d = pts[u + 2], L = Math.hypot(c[0] - b[0], c[1] - b[1]); if (L > 1.1 * ppf) continue;
        var ux = b[0] - a[0], uy = b[1] - a[1], vx = d[0] - c[0], vy = d[1] - c[1], lu = Math.hypot(ux, uy), lv = Math.hypot(vx, vy); if (lu < L || lv < L) continue;
        var cos = Math.abs(ux * vx + uy * vy) / (lu * lv), den = ux * vy - uy * vx; if (cos > 0.5 || !den) continue;
        var t = ((c[0] - a[0]) * vy - (c[1] - a[1]) * vx) / den; pts.splice(u, 2, [a[0] + ux * t, a[1] + uy * t]);
      }
      return pts;
    }
    paths.forEach(function (p) {
      var closed = p.a === p.b && p.pts.length > 3 && Math.hypot(p.pts[0][0] - p.pts[p.pts.length - 1][0], p.pts[0][1] - p.pts[p.pts.length - 1][1]) < 2;
      var pts = square(simplify(p.pts, eps, false));
      [0, 1].forEach(function (side) {
        var nd = side ? p.b : p.a; if (closed || (nd && deg[nd] > 1)) return;
        var e0 = side ? pts[pts.length - 1] : pts[0], e1 = side ? pts[pts.length - 2] : pts[1], dx = e0[0] - e1[0], dy = e0[1] - e1[1], L = Math.hypot(dx, dy) || 1, s = 0; dx /= L; dy /= L;
        while (s < 3 * ppf && body[Math.round(e0[1] + dy * (s + 1)) * W + Math.round(e0[0] + dx * (s + 1))]) s++;
        var ne = [e0[0] + dx * s, e0[1] + dy * s]; if (side) pts[pts.length - 1] = ne; else pts[0] = ne;
        p[side ? 'freeB' : 'freeA'] = true;
      });
      out.push({ pts: pts, freeA: !!p.freeA, freeB: !!p.freeB, a: p.a, b: p.b, closed: closed });
    });
    // which paths belong to one run of walls: they share a joint, or face each other across a doorway
    var par = out.map(function (_, u) { return u; });
    function root(u) { while (par[u] !== u) { par[u] = par[par[u]]; u = par[u]; } return u; }
    function union(u, v) { u = root(u); v = root(v); if (u !== v) par[u] = v; }
    var atNode = {}; out.forEach(function (p, u) { [p.a, p.b].forEach(function (nd) { if (!nd || deg[nd] < 2) return; if (atNode[nd] !== undefined) union(u, atNode[nd]); else atNode[nd] = u; }); });
    function endsOf() { var ends = []; out.forEach(function (p, u) { if (!p) return; [0, 1].forEach(function (side) { if (!(side ? p.freeB : p.freeA)) return; var e0 = side ? p.pts[p.pts.length - 1] : p.pts[0], e1 = side ? p.pts[p.pts.length - 2] : p.pts[1], L = Math.hypot(e0[0] - e1[0], e0[1] - e1[1]) || 1; ends.push({ path: u, side: side, x: e0[0], y: e0[1], dx: (e0[0] - e1[0]) / L, dy: (e0[1] - e1[1]) / L, done: false }); }); }); return ends; }
    // ends that face each other along one line: a doorway, or the gap the model leaves where walls cross
    var bridges = 0, ends = endsOf(), pairs = [], joinGap = Math.max(bridge, snap);
    for (var e1i = 0; e1i < ends.length; e1i++) for (var e2i = e1i + 1; e2i < ends.length; e2i++) {
      var E1 = ends[e1i], E2 = ends[e2i], gx = E2.x - E1.x, gy = E2.y - E1.y, g = Math.hypot(gx, gy);
      if (g > doorGap) continue;
      if (g >= 1) {
        if (E1.dx * E2.dx + E1.dy * E2.dy > -0.94) continue;                                   // must point at each other
        if ((gx * E1.dx + gy * E1.dy) / g < 0.97 || Math.abs(gx * E1.dy - gy * E1.dx) > 0.35 * ppf) continue;   // and lie on one line
      }
      pairs.push([g, e1i, e2i]);
    }
    pairs.sort(function (a, b) { return a[0] - b[0]; });
    var link = {};
    pairs.forEach(function (pr) { var E1 = ends[pr[1]], E2 = ends[pr[2]]; if (E1.done || E2.done) return; E1.done = E2.done = true; union(E1.path, E2.path); if (pr[0] > joinGap || E1.path === E2.path) return; if (pr[0] > snap) bridges++; link[E1.path + ':' + E1.side] = E2; link[E2.path + ':' + E2.side] = E1; });
    var taken = out.map(function () { return false; }), joined = [];
    function follow(pts, pi, side, grp) { var guard = 0; while (guard++ < 1000) { var L = link[pi + ':' + side]; if (!L || taken[L.path]) return side ? out[pi].freeB : out[pi].freeA; if (Math.hypot(L.x - pts[pts.length - 1][0], L.y - pts[pts.length - 1][1]) > snap) grp.bridged = true; taken[L.path] = true; var seg = L.side === 0 ? out[L.path].pts : out[L.path].pts.slice().reverse(); for (var u = 0; u < seg.length; u++) pts.push(seg[u]); pi = L.path; side = L.side === 0 ? 1 : 0; } return false; }
    out.forEach(function (p, u) {
      if (taken[u]) return; taken[u] = true;
      var grp = { bridged: false }, pts = p.pts.slice(), fb = follow(pts, u, 1, grp); pts.reverse(); var fa = follow(pts, u, 0, grp); pts.reverse();
      joined.push({ pts: dropCollinear(pts, eps), bridged: grp.bridged, freeA: !!fa && !link[u + ':0'] ? true : !!fa, freeB: !!fb, set: root(u), closed: p.closed });
    });
    out = joined; par = out.map(function (p) { return p.set; });
    var setOf = {}; out.forEach(function (p, u) { if (setOf[p.set] === undefined) setOf[p.set] = u; p.set = setOf[p.set]; }); par = out.map(function (p) { return p.set; });
    // a free end that stops just short of another wall is carried on to it; two that would meet at a corner are carried to the corner
    function rayHit(E, p) { var best = null; for (var u = 1; u < p.pts.length; u++) { var a = p.pts[u - 1], b = p.pts[u], sx = b[0] - a[0], sy = b[1] - a[1], den = E.dx * sy - E.dy * sx; if (Math.abs(den) < 1e-6) continue; var t = ((a[0] - E.x) * sy - (a[1] - E.y) * sx) / den, w = ((a[0] - E.x) * E.dy - (a[1] - E.y) * E.dx) / den; if (t > -2 && t <= snap && w >= -0.02 && w <= 1.02 && (best === null || t < best)) best = t; } return best; }
    ends = endsOf();
    ends.forEach(function (E) {
      var best = null, bp = -1; out.forEach(function (p, u) { if (u === E.path && p.pts.length < 4) return; var t = rayHit(E, u === E.path ? { pts: E.side ? p.pts.slice(0, -2) : p.pts.slice(2) } : p); if (t !== null && (best === null || t < best)) { best = t; bp = u; } });
      if (best === null) return; var p = out[E.path], ne = [E.x + E.dx * best, E.y + E.dy * best]; if (E.side) { p.pts[p.pts.length - 1] = ne; p.freeB = false; } else { p.pts[0] = ne; p.freeA = false; } E.done = true; union(E.path, bp);
    });
    ends = ends.filter(function (E) { return !E.done; });
    for (e1i = 0; e1i < ends.length; e1i++) for (e2i = e1i + 1; e2i < ends.length; e2i++) {
      E1 = ends[e1i]; E2 = ends[e2i]; if (E1.done || E2.done || Math.abs(E1.dx * E2.dx + E1.dy * E2.dy) > 0.5) continue;
      var den2 = E1.dx * E2.dy - E1.dy * E2.dx, t1 = ((E2.x - E1.x) * E2.dy - (E2.y - E1.y) * E2.dx) / den2, t2 = ((E2.x - E1.x) * E1.dy - (E2.y - E1.y) * E1.dx) / den2;
      if (t1 < -2 || t1 > snap || t2 < -2 || t2 > snap) continue;
      var cx = E1.x + E1.dx * t1, cy = E1.y + E1.dy * t1; [E1, E2].forEach(function (E) { var p = out[E.path]; if (E.side) { p.pts[p.pts.length - 1] = [cx, cy]; p.freeB = false; } else { p.pts[0] = [cx, cy]; p.freeA = false; } E.done = true; }); union(E1.path, E2.path);
    }
    // loose pieces: a short run joined to nothing, or a small closed shape standing alone, is furniture or lettering far more often than wall
    var sets = {}; out.forEach(function (p, u) { var r = root(u), L = plen(p.pts) / ppf, g = sets[r] = sets[r] || { len: 0, free: 0, n: 0 }; g.len += L; g.n++; g.free += (p.freeA ? 1 : 0) + (p.freeB ? 1 : 0); });
    var res = [], total = 0, loose = 0, looseLen = 0;
    out.forEach(function (p, u) {
      var L = plen(p.pts), g = sets[root(u)];
      if (looseFt && (g.len < looseFt || (g.free === 0 && g.len < 5 * looseFt))) { loose++; looseLen += L / ppf; return; }
      if (L < minLen && g.len < 3 * (opts.minFt || 2)) { dropped++; return; }
      total += L; res.push({ pts: p.pts, lengthFt: L / ppf, bridged: !!p.bridged });
    });
    return { paths: res, lengthFt: total / ppf, bridges: bridges, dropped: dropped, loose: loose, looseFt: looseLen, thicknessFt: tRef / ppf, specks: specks };
  }

  /* ---------- learning from review: marks the estimator approved or rejected teach the next search ---------- */

  var VEC_N = 28, vecCache = {};
  /**
   * What a mark looks like: a 28 x 28 grid around its centre, each cell on when any ink falls in it. side is the
   * width of the square looked at, in mask pixels. Returned as 196 hex digits so it stores compactly in a project.
   */
  function patchVec(ink, W, H, cx, cy, side) {
    var n = VEC_N, half = side / 2, cell = side / n, bits = [], out = '';
    for (var gy = 0; gy < n; gy++) for (var gx = 0; gx < n; gx++) {
      var x0 = Math.round(cx - half + gx * cell), x1 = Math.max(x0 + 1, Math.round(cx - half + (gx + 1) * cell));
      var y0 = Math.round(cy - half + gy * cell), y1 = Math.max(y0 + 1, Math.round(cy - half + (gy + 1) * cell)), on = 0;
      for (var y = y0; y < y1 && !on; y++) for (var x = x0; x < x1; x++) if (x >= 0 && y >= 0 && x < W && y < H && ink[y * W + x]) { on = 1; break; }
      bits.push(on);
    }
    for (var i = 0; i < bits.length; i += 4) out += (bits[i] * 8 + bits[i + 1] * 4 + bits[i + 2] * 2 + bits[i + 3]).toString(16);
    return out;
  }
  /** A stored patch as cells, with a copy grown by one cell (the slack a stroke gets when two patches are laid over each other). */
  function vecGrid(v) {
    if (vecCache[v]) return vecCache[v];
    var n = VEC_N, g = new Uint8Array(n * n), d = new Uint8Array(n * n), cnt = 0, i, x, y;
    for (i = 0; i < v.length; i++) { var h4 = parseInt(v.charAt(i), 16); g[i * 4] = (h4 >> 3) & 1; g[i * 4 + 1] = (h4 >> 2) & 1; g[i * 4 + 2] = (h4 >> 1) & 1; g[i * 4 + 3] = h4 & 1; }
    for (y = 0; y < n; y++) for (x = 0; x < n; x++) if (g[y * n + x]) {
      cnt++;
      for (var dy = -1; dy <= 1; dy++) for (var dx = -1; dx <= 1; dx++) { var yy = y + dy, xx = x + dx; if (yy >= 0 && xx >= 0 && yy < n && xx < n) d[yy * n + xx] = 1; }
    }
    return (vecCache[v] = { g: g, d: d, n: cnt });
  }
  function gridVec(g) { var out = ''; for (var i = 0; i < g.length; i += 4) out += (g[i] * 8 + g[i + 1] * 4 + g[i + 2] * 2 + g[i + 3]).toString(16); return out; }
  /** The eight ways a square patch can be turned or flipped, since a symbol is found at any quarter turn or mirrored. */
  function vecTurns(v) {
    var n = VEC_N, out = [], g = Array.prototype.slice.call(vecGrid(v).g);
    function rot(a) { var b = new Array(n * n); for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) b[x * n + (n - 1 - y)] = a[y * n + x]; return b; }
    function flip(a) { var b = new Array(n * n); for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) b[y * n + (n - 1 - x)] = a[y * n + x]; return b; }
    for (var k = 0; k < 4; k++) { out.push(gridVec(g)); out.push(gridVec(flip(g))); g = rot(g); }
    return out;
  }
  /**
   * How unlike two patches are, 0 (same) to 1: the share of each one's ink that the other does not have within
   * a cell, at the best of nine small shifts. An extra tick or a missing stroke shows up as ink with no partner,
   * however small it is next to the whole symbol.
   */
  function vecDist(a, b) {
    var A = vecGrid(a), B = vecGrid(b), n = VEC_N, best = 1;
    if (!A.n || !B.n) return A.n === B.n ? 0 : 1;
    for (var dy = -1; dy <= 1; dy++) for (var dx = -1; dx <= 1; dx++) {
      var missA = 0, missB = 0;
      for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) {
        var yy = y + dy, xx = x + dx, inB = yy >= 0 && xx >= 0 && yy < n && xx < n, i = y * n + x, j = yy * n + xx;
        if (A.g[i] && !(inB && B.d[j])) missA++;
        if (inB && B.g[j] && !A.d[i]) missB++;
      }
      // ink of B that the shift pushed off the edge of A's grid has no partner either
      var d = Math.max(missA / A.n, missB / B.n);
      if (d < best) best = d;
    }
    return best;
  }
  /**
   * Nearest-example verdict. taught: {pos: [vec], neg: [vec]}. A candidate is left out only when it matches
   * something the estimator rejected and is plainly closer to that than to anything approved. With nothing
   * rejected, or nothing approved to compare with, nothing is left out.
   */
  function taughtVerdict(vec, taught) {
    if (!taught || !taught.neg || !taught.neg.length) return { keep: true, dNeg: null, dPos: null };
    // rejections alone cannot tell good from bad: until something has been approved, nothing is left out
    if (!taught.pos || !taught.pos.length) return { keep: true, dNeg: null, dPos: null, unbased: true };
    function nearest(list) { var best = 1; (list || []).forEach(function (e) { (vecCache['t:' + e] || (vecCache['t:' + e] = vecTurns(e))).forEach(function (t) { var d = vecDist(vec, t); if (d < best) best = d; }); }); return best; }
    var dNeg = nearest(taught.neg), dPos = taught.pos && taught.pos.length ? nearest(taught.pos) : 1;
    return { keep: !(dNeg <= 0.05 && dNeg + 0.03 < dPos), dNeg: dNeg, dPos: dPos };
  }
  /** Add an example, newest first, keeping the store small and free of near-copies. */
  function teachExample(taught, vec, good) {
    taught = taught || { pos: [], neg: [] };
    var list = good ? taught.pos : taught.neg, other = good ? taught.neg : taught.pos;
    // the estimator changed their mind about a mark: it leaves the other list
    for (var i = other.length - 1; i >= 0; i--) if (vecDist(other[i], vec) < 0.015) other.splice(i, 1);
    if (!list.some(function (e) { return vecDist(e, vec) < 0.015; })) list.unshift(vec);
    if (list.length > 20) list.length = 20;
    return taught;
  }

  /* ---------- rooms: from the labels on the plan, matched to the set's own schedule ---------- */

  var ROOM_WORDS = /\b(OFFICE|ROOM|RM|CORRIDOR|CORR|HALL|HALLWAY|LOBBY|VESTIBULE|VEST|ENTRY|FOYER|RECEPTION|WAITING|CONFERENCE|CONF|MEETING|BREAK|LOUNGE|KITCHEN|KITCHENETTE|PANTRY|DINING|LIVING|FAMILY|GREAT|DEN|STUDY|BEDROOM|BED|BATH|BATHROOM|RESTROOM|TOILET|LAVATORY|MEN|WOMEN|SHOWER|LOCKER|CLOSET|CLO|WIC|STORAGE|STOR|JANITOR|JAN|CUSTODIAN|MECHANICAL|MECH|ELECTRICAL|ELEC|DATA|IDF|MDF|SERVER|TELECOM|UTILITY|LAUNDRY|GARAGE|STAIR|STAIRS|ELEVATOR|ELEV|EXAM|TREATMENT|NURSE|LAB|LABORATORY|CLASSROOM|LIBRARY|GYM|SHOP|WAREHOUSE|RETAIL|SALES|STOCK|FITTING|CASHWRAP|COPY|FILE|WORKROOM|WORK|OPEN|SUITE|PORCH|PATIO|DECK|MUDROOM|NOOK|SUPPORT)\b/i;
  function roomNumberLike(t) {
    t = String(t).trim();
    return /^[A-Z]{0,3}-?\d{1,4}([-.]\d{1,3})?[A-Z]?$/i.test(t) && t.replace(/\D/g, '').length >= 2 && t.replace(/\D/g, '').length <= 6 && !/^(19|20)\d\d$/.test(t);
  }

  /** Which columns of a schedule hold the room number and the room name; the rest are what rooms can be grouped by. */
  function scheduleRoomColumns(rows) {
    var head = (rows[0] || []).map(function (c) { return String(c || '').trim(); }), no = -1, name = -1, i, r;
    for (i = 0; i < head.length; i++) {
      if (no < 0 && /^(NO\.?|ROOM NO\.?|RM\.? ?NO\.?|ROOM NUMBER|NUMBER|#|ROOM #|RM\.? ?#|RM\.?)$/i.test(head[i])) no = i;
      else if (name < 0 && /^(ROOM NAME|NAME|ROOM|SPACE|SPACE NAME|DESCRIPTION|AREA)$/i.test(head[i])) name = i;
    }
    if (no < 0) {                                            // no heading says so: the column whose cells mostly look like room numbers
      var best = 0;
      for (i = 0; i < head.length; i++) {
        var hit = 0, tot = 0;
        for (r = 1; r < rows.length; r++) { var v = String(rows[r][i] || '').trim(); if (v) { tot++; if (roomNumberLike(v)) hit++; } }
        if (tot >= 2 && hit / tot > 0.7 && hit > best && i !== name) { best = hit; no = i; }
      }
    }
    var others = [];
    for (i = 0; i < head.length; i++) if (i !== no && i !== name && head[i]) others.push({ index: i, title: head[i] });
    return { no: no, name: name, others: others };
  }

  /** A schedule lists rooms when it has a number column, a name column, and names that read as rooms. A finish legend keyed by finish tag does not. */
  function isRoomSchedule(rows) {
    var c = scheduleRoomColumns(rows), n = 0, hit = 0;
    if (c.no < 0 || c.name < 0) return false;
    for (var r = 1; r < rows.length; r++) { var v = String(rows[r][c.name] || '').trim(); if (v) { n++; if (ROOM_WORDS.test(v)) hit++; } }
    return hit >= 2 && hit >= n * 0.4;
  }

  /**
   * Room labels on a sheet. lines: text lines with x, y (baseline), w, h. With a schedule, each of its rooms is
   * looked for by number, so nothing else on the sheet can pass for a room. Without one, lines that read as room
   * names are used, with a room number directly above or below if there is one. opts.exclude: boxes [x0,y0,x1,y1]
   * (the schedule itself, a legend, the title block) whose text is ignored.
   */
  function findRoomTags(lines, opts) {
    opts = opts || {};
    var ex = opts.exclude || [], pool = [], tags = [], i;
    function inEx(l) { var cx = l.x + l.w / 2, cy = l.y - l.h / 2; return ex.some(function (b) { return cx >= b[0] && cx <= b[2] && cy >= b[1] && cy <= b[3]; }); }
    lines.forEach(function (l) { var t = String(l.text || '').trim(); if (t && !inEx(l)) pool.push({ text: t, x: l.x, y: l.y, w: l.w, h: l.h, cx: l.x + l.w / 2, cy: l.y - l.h / 2 }); });
    function stacked(a, b) {                                 // b sits directly above or below a
      return Math.abs(a.cy - b.cy) <= Math.max(a.h, b.h) * 2.6 && Math.abs(a.cy - b.cy) > 0.3 * Math.min(a.h, b.h) && Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x) > -Math.max(a.h, b.h);
    }
    function nameLike(t) {
      var words = t.split(/\s+/);
      if (!/[A-Z]{3,}/.test(t) || t !== t.toUpperCase() || words.length > 5 || /[:;=]/.test(t)) return false;
      if (/\.$/.test(t) && words.length > 2) return false;                                   // a sentence, not a label
      if (/\b(WHEN|NOT|AND|TO|WITH|FOR|AT|OF|IF|ALL|PER|BY|SHALL|BE|IS|ARE)\b/.test(t)) return false;   // words a note uses and a room name does not
      return !/\.\s*\S/.test(t.replace(/\b[A-Z]{1,4}\.\s/g, ''));                              // a full stop mid-line, other than after an abbreviation
    }
    function partLike(t) { return /^[A-Z][A-Z .&\/-]{1,24}$/.test(t) && t.split(/\s+/).length <= 4; }      // a short piece of a stacked name: IV, TR, MGMT
    function make(noLine, nameLine, no, name, row) {
      var ls = [noLine, nameLine].filter(Boolean), x0 = Math.min.apply(null, ls.map(function (l) { return l.x; })), x1 = Math.max.apply(null, ls.map(function (l) { return l.x + l.w; }));
      var y0 = Math.min.apply(null, ls.map(function (l) { return l.y - l.h; })), y1 = Math.max.apply(null, ls.map(function (l) { return l.y; }));
      return { no: no || '', name: name || '', x0: x0, y0: y0, x1: x1, y1: y1, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, h: Math.max.apply(null, ls.map(function (l) { return l.h; })), row: row == null ? -1 : row };
    }
    var rows = opts.schedule, cols = rows ? scheduleRoomColumns(rows) : null;
    if (rows && cols.no >= 0) {
      var missing = [];
      for (var r = 1; r < rows.length; r++) {
        var no = String(rows[r][cols.no] || '').trim(), want = cols.name >= 0 ? String(rows[r][cols.name] || '').trim().toUpperCase() : '';
        if (!no) continue;
        var first = want.split(/\s+/)[0], best = null, bestScore = -1;
        pool.forEach(function (l) {
          var same = l.text.toUpperCase() === no.toUpperCase(), lead = new RegExp('^' + no.replace(/[-.]/g, '\\$&') + '\\b', 'i').test(l.text) && nameLike(l.text.replace(/^\S+\s*/, ''));
          if (!same && !lead) return;
          var near = pool.filter(function (o) { return o !== l && stacked(l, o) && nameLike(o.text); }), sc = l.h;          // bigger lettering wins a tie
          var match = near.filter(function (o) { return first && o.text.toUpperCase().indexOf(first) >= 0; })[0];
          if (match) sc += 1000; else if (lead && first && l.text.toUpperCase().indexOf(first) >= 0) sc += 1000; else if (near.length) sc += 100;
          if (sc > bestScore) { bestScore = sc; best = { line: l, nameLine: match || near[0] || null }; }
        });
        if (best) tags.push(make(best.line, best.nameLine, no, want || (best.nameLine ? best.nameLine.text : ''), r)); else missing.push({ no: no, name: want, row: r });
      }
      return { tags: tags, missing: missing, by: 'schedule', columns: cols };
    }
    // a label is one to four centred lines of capitals (STAFF / BREAK / ROOM) with its number just above or below
    var STOP = /\b(SCHEDULE|PLAN|LEGEND|NOTES?|DETAILS?|ELEVATIONS?|SECTIONS?|TYPICAL|SEE|REFER|PROVIDE|SCALE|ABBREVIATIONS?|PHASE|FINISH(ES)?|DOCUMENTS?|CONSTRUCTION|SHEET|DRAWING|PROJECT|TITLE|REVISIONS?|CONSULTANT|ARCHITECT|ENGINEER|SPRINKLERED|BUILDING|LOCATION|DATE|CHECKED|DRAWN|APPROVED)\b/i;
    var cand = pool.filter(function (l) { return (nameLike(l.text) || partLike(l.text)) && !STOP.test(l.text) && !roomNumberLike(l.text); }).sort(function (p, q) { return p.cy - q.cy; });
    var nums = pool.filter(function (l) { return roomNumberLike(l.text); }), group = cand.map(function (_, k) { return k; });
    function root(k) { while (group[k] !== k) k = group[k]; return k; }
    for (i = 0; i < cand.length; i++) for (var j = i + 1; j < cand.length; j++) {
      var p = cand[i], q = cand[j], hh = Math.max(p.h, q.h), dy = q.cy - p.cy;
      if (dy > hh * 1.7) break;
      if (dy > 0.3 * Math.min(p.h, q.h) && Math.abs(p.cx - q.cx) <= hh * 1.2 && Math.abs(p.h - q.h) <= hh * 0.3) group[root(j)] = root(i);
    }
    var sets = {};
    cand.forEach(function (l, k) { (sets[root(k)] = sets[root(k)] || []).push(l); });
    var takenNum = [];
    Object.keys(sets).forEach(function (k) {
      var ls = sets[k].sort(function (p, q) { return p.cy - q.cy; }), nm = ls.map(function (l) { return l.text; }).join(' ');
      if (ls.length > 4 || !ROOM_WORDS.test(nm)) return;
      var x0 = Math.min.apply(null, ls.map(function (l) { return l.x; })), x1 = Math.max.apply(null, ls.map(function (l) { return l.x + l.w; }));
      var y0 = Math.min.apply(null, ls.map(function (l) { return l.y - l.h; })), y1 = Math.max.apply(null, ls.map(function (l) { return l.y; })), hgt = ls[0].h, cx = (x0 + x1) / 2;
      var num = null, nd = 1e9;
      nums.forEach(function (o) {
        if (takenNum.indexOf(o) >= 0 || Math.abs(o.cx - cx) > (x1 - x0) / 2 + hgt) return;
        var gap = o.cy > y1 ? (o.y - o.h) - y1 : o.cy < y0 ? y0 - o.y : -1;       // clear distance below or above the name
        if (gap < -hgt * 0.5 || gap > hgt * 2.2) return;
        var dd = Math.max(gap, 0) + Math.abs(o.cx - cx) * 0.3 + (o.cy < y0 ? hgt * 0.5 : 0);   // below the name is the usual place
        if (dd < nd) { nd = dd; num = o; }
      });
      if (num) { takenNum.push(num); x0 = Math.min(x0, num.x); x1 = Math.max(x1, num.x + num.w); y0 = Math.min(y0, num.y - num.h); y1 = Math.max(y1, num.y); }
      tags.push({ no: num ? num.text : '', name: nm, x0: x0, y0: y0, x1: x1, y1: y1, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, h: hgt, row: -1 });
    });
    return { tags: tags, missing: [], by: 'names', columns: null };
  }

  /**
   * Outline the room a label sits in. The label itself is ink, so the click is tried beside it, and an
   * outline only counts if the label is inside it. tag: {cx, cy, x0, y0, x1, y1, h} in mask pixels.
   */
  function roomFromTag(ink, W, H, tag, opts) {
    var g = Math.max(4, tag.h * 1.3), hw = (tag.x1 - tag.x0) / 2 + g, hh = (tag.y1 - tag.y0) / 2 + g, last = { ok: false, reason: 'ink' };
    var seeds = [[tag.cx, tag.cy + hh], [tag.cx, tag.cy - hh], [tag.cx - hw, tag.cy], [tag.cx + hw, tag.cy], [tag.cx - hw, tag.cy + hh], [tag.cx + hw, tag.cy - hh]];
    var others = (opts && opts.others) || [];
    function holds(poly) { return others.filter(function (o) { return pointInPoly(o.cx, o.cy, poly); }); }
    for (var i = 0; i < seeds.length; i++) {
      var sx = Math.round(seeds[i][0]), sy = Math.round(seeds[i][1]);
      if (sx < 1 || sy < 1 || sx >= W - 1 || sy >= H - 1) continue;
      var r = oneClickRoom(ink, W, H, sx, sy, opts);
      if (r.ok) {
        if (!pointInPoly(tag.cx, tag.cy, r.poly)) { last = { ok: false, reason: 'elsewhere' }; continue; }
        var inside = holds(r.poly);
        if (!inside.length) { if (r.method === 'parted' && !r.parted) r.parted = (opts && opts.maxDoorFt) || 3.5; return r; }
        // other rooms' labels are inside this outline: the rooms are joined through an opening with no door drawn.
        // Close openings of growing width until this label stands alone; if none does, hand back the joined space and say so
        var widths = [2.5, 3.5, 5, 7];
        for (var k = 0; k < widths.length; k++) {
          var o2 = {}; for (var key in opts) o2[key] = opts[key]; o2.sealFt = widths[k];
          var r2 = oneClickRoom(ink, W, H, sx, sy, o2);
          if (r2.ok && pointInPoly(tag.cx, tag.cy, r2.poly) && !holds(r2.poly).length) { r2.parted = widths[k]; return r2; }
        }
        r.holds = inside;
        return r;
      }
      last = r;
      if (r.reason === 'open' || r.reason === 'hollow') return r;       // the space itself is not closed: another click in it gives the same
    }
    return last;
  }

  /** The schedule under a "... FINISH SCHEDULE" heading, found without the user boxing it. Returns {rows, box, title} or null. */
  /**
   * A table read from its own drawn rules. Real schedules are ruled: every column and row has a line, and a column of
   * finish codes can be narrower than the blank between two words, so the rules say where a cell ends far better than
   * the spacing of the text does. segs: the sheet's strokes as a flat [x0, y0, x1, y1, ...] array (or { n, segs }).
   * at: { x, y, w, h }, the table's title; the table is the ruled grid directly under it.
   * A rule can be drawn as one line, as a piece per cell, or as the two long edges of a thin filled bar: pieces at one
   * position are added up, and a rule counts when they cover most of the table that way.
   * A heading cell that spans several columns (WALL FINISH over NORTH, EAST, SOUTH, WEST) is put in front of each of
   * them. Returns { rows, cols, box: [x0, y0, x1, y1], headerRows } or null when no ruled grid is found there.
   */
  function tableFromRules(texts, segs, at) {
    var S = segs && segs.segs ? segs.segs : segs, n = segs && segs.n != null ? segs.n : (S ? S.length >> 2 : 0);
    if (!S || n < 8 || !at) return null;
    var H = [], V = [], i, o, reach = Math.max(at.h * 60, 700);
    for (i = 0; i < n; i++) {
      o = i * 4; var ax = S[o], ay = S[o + 1], bx = S[o + 2], by = S[o + 3], dx = Math.abs(bx - ax), dy = Math.abs(by - ay);
      if (Math.min(ay, by) < at.y - at.h * 3 || Math.min(ay, by) > at.y + reach + 1500) continue;
      if (dy <= 0.6 && dx >= 4) H.push([Math.min(ax, bx), Math.max(ax, bx), (ay + by) / 2]);
      else if (dx <= 0.6 && dy >= 4) V.push([Math.min(ay, by), Math.max(ay, by), (ax + bx) / 2]);
    }
    // pieces at one position, joined end to end: [pos, from, to] runs
    var runs = function (list) {
      list.sort(function (p, q) { return p[2] - q[2] || p[0] - q[0]; });
      var out = [], g = [];
      var flush = function () {
        if (!g.length) return; g.sort(function (p, q) { return p[0] - q[0]; });
        var pos = g.reduce(function (t, q) { return t + q[2]; }, 0) / g.length, cur = [pos, g[0][0], g[0][1]];
        for (var k = 1; k < g.length; k++) { if (g[k][0] <= cur[2] + 2.5) cur[2] = Math.max(cur[2], g[k][1]); else { out.push(cur); cur = [pos, g[k][0], g[k][1]]; } }
        out.push(cur); g = [];
      };
      list.forEach(function (q) { if (g.length && q[2] - g[g.length - 1][2] > 1.6) flush(); g.push(q); });
      flush(); return out;
    };
    var hr = runs(H), vr = runs(V);
    // the top rule: the first long level rule under the title that reaches across it (the title may be centred or set left)
    var mid = at.x + at.w / 2, tops = hr.filter(function (r) { return r[0] > at.y - at.h * 0.2 && r[0] < at.y + at.h * 8 + 40 && r[2] - r[1] >= Math.max(120, at.w * 0.8) && r[1] <= mid && r[2] >= at.x + Math.min(at.w, 20); }).sort(function (p, q) { return p[0] - q[0]; });
    if (!tops.length) return null;
    var top = tops[0], x0 = top[1], x1 = top[2], W = x1 - x0;
    // the rows' rules: level rules across most of that width, carried down while an upright rule joins each to the next
    var across = hr.filter(function (r) { return r[0] >= top[0] - 0.5 && Math.min(r[2], x1) - Math.max(r[1], x0) >= 0.9 * W && r[1] >= x0 - 3 && r[2] <= x1 + 3; }).sort(function (p, q) { return p[0] - q[0]; });
    var joined = function (ya, yb) { return vr.some(function (v) { return v[0] >= x0 - 3 && v[0] <= x1 + 3 && v[1] <= ya + 2.5 && v[2] >= yb - 2.5; }); };
    var ys = [across[0][0]];
    // A heading block is sometimes drawn apart from the rows, with a blank strip between them and no rule down the
    // sides of the strip. The table carries on across such a strip when it is narrow, holds no text (text there is
    // the title of the next table) and comes right under the heading: a strip further down is the end of the table.
    var blank = function (ya, yb) { return yb - ya <= 30 && !(texts || []).some(function (t) { var cy = t.y - (t.h || 0) / 2, cx = t.x + (t.w || 0) / 2; return String(t.str || '').trim() && cy > ya + 1 && cy < yb - 1 && cx > x0 && cx < x1; }); };
    for (i = 1; i < across.length; i++) { if (across[i][0] - ys[ys.length - 1] < 2.5) continue; if (!joined(ys[ys.length - 1], across[i][0]) && !(ys.length <= 3 && blank(ys[ys.length - 1], across[i][0]))) break; ys.push(across[i][0]); }
    if (ys.length < 4) return null;                            // a heading band and two rows at the least
    var y0 = ys[0], y1 = ys[ys.length - 1], T = y1 - y0;
    // the columns' rules: upright rules inside the table that run most of its height (a heading group stops short of the top)
    var cover = {}, xs = [];
    vr.forEach(function (v) { if (v[0] < x0 - 3 || v[0] > x1 + 3) return; var c = Math.min(v[2], y1) - Math.max(v[1], y0); if (c <= 0) return; var k = xs.filter(function (q) { return Math.abs(q - v[0]) <= 1.6; })[0]; if (k === undefined) { xs.push(v[0]); k = v[0]; } cover[k] = (cover[k] || 0) + c; });
    xs = xs.filter(function (q) { return cover[q] >= 0.6 * T; }).sort(function (p, q) { return p - q; });
    if (xs.length < 4) return null;                            // three columns at the least
    var rowOf = function (y) { for (var k = 0; k < ys.length - 1; k++) if (y >= ys[k] - 0.5 && y < ys[k + 1] - 0.5) return k; return -1; };
    var colOf = function (x) { for (var k = 0; k < xs.length - 1; k++) if (x >= xs[k] - 0.5 && x < xs[k + 1] - 0.5) return k; return -1; };
    var nr = ys.length - 1, nc = xs.length - 1, cells = [], r, c;
    for (r = 0; r < nr; r++) { cells.push([]); for (c = 0; c < nc; c++) cells[r].push([]); }
    // heading groups: a level rule inside the first band that covers two or more columns but not the table
    var groups = hr.filter(function (g) { return g[0] > ys[0] + 2 && g[0] < ys[1] - 2 && g[2] - g[1] < 0.9 * W && g[2] - g[1] > 8; });
    var spans = [];
    (texts || []).forEach(function (t) {
      if (!t.str || !String(t.str).trim()) return;
      var cx = t.x + (t.w || 0) / 2, cy = t.y - (t.h || 0) / 2, ri = rowOf(cy), ci = colOf(cx);
      if (ri < 0 || ci < 0) return;
      if (ri === 0) {
        var g = groups.filter(function (q) { return cy < q[0] && cx >= q[1] - 1 && cx <= q[2] + 1; })[0];
        if (g) {
          // the group's own cell: between the upright rules that pass the label's height on either side of it (the
          // rules between its sub-columns start lower, under the group's rule)
          var gl = g[1], gr = g[2];
          vr.forEach(function (v) { if (v[1] > cy || v[2] < cy || v[0] < x0 - 3 || v[0] > x1 + 3) return; if (v[0] <= cx && v[0] > gl) gl = v[0]; if (v[0] >= cx && v[0] < gr) gr = v[0]; });
          var from = colOf(gl + 1.5), to = colOf(gr - 1.5);
          if (from >= 0 && to > from) { spans.push({ from: from, to: to, x: t.x, y: t.y, str: String(t.str).trim() }); return; }
        }
      }
      // one run of text laid across several columns (EAST NORTH SOUTH typed as one string): each word goes to the
      // column it stands in, placed by where it falls along the run
      var str = String(t.str), cl = colOf(t.x + 1), cr = colOf(t.x + (t.w || 0) - 1);
      if (cl >= 0 && cr > cl && /\s/.test(str.trim()) && t.w) {
        var words = str.split(/(\s+)/), pos = 0, placed = false;
        words.forEach(function (wd) {
          if (wd.trim()) { var wc = colOf(t.x + t.w * (pos + wd.length / 2) / str.length); if (wc >= 0) { cells[ri][wc].push({ str: wd, x: t.x + t.w * pos / str.length, y: t.y, h: t.h }); placed = true; } }
          pos += wd.length;
        });
        if (placed) return;
      }
      cells[ri][ci].push(t);
    });
    var say = function (items) {
      items.sort(function (p, q) { return Math.abs(p.y - q.y) > (p.h || 6) * 0.5 ? p.y - q.y : p.x - q.x; });
      return items.map(function (q) { return String(q.str).trim(); }).join(' ').replace(/\s+/g, ' ').trim();
    };
    var rows = cells.map(function (row) { return row.map(say); });
    spans.sort(function (p, q) { return p.y - q.y || p.x - q.x; });
    var lead = {}; spans.forEach(function (sp) { var key = sp.from + ':' + sp.to; lead[key] = (lead[key] ? lead[key] + ' ' : '') + sp.str; });
    Object.keys(lead).forEach(function (key) { var ft = key.split(':'); for (var k = +ft[0]; k <= +ft[1]; k++) rows[0][k] = (lead[key] + ' ' + rows[0][k]).trim(); });
    rows = rows.filter(function (row, k) { return k === 0 || row.some(function (v) { return v; }); });
    if (rows.length < 3) return null;
    return { rows: rows, cols: nc, box: [x0, y0, x1, y1], headerRows: 1 };
  }

  /**
   * The room finish schedule on a sheet. With the sheet's strokes (segs) a ruled schedule is read from its rules;
   * several schedules with the same columns (one per floor) are read as one. Without strokes, or where the schedule
   * is not ruled, columns come from the blanks in the text.
   */
  /** Whether a line is a schedule's heading, not a note that mentions one and not pipe or duct of a schedule (SCHEDULE 40). */
  function scheduleHeading(text) {
    var t = String(text || '').replace(/\s+/g, ' ').trim().toUpperCase();
    if (!/\bSCHEDULE\b/.test(t) || t.length >= 60 || /\bSCHEDULE\s*#?\s*(5S?|10S?|20|30|40S?|60|80S?|100|120|140|160)\b/.test(t)) return false;
    if (/\b(SEE|REFER|PER|SHALL|THE|IS|ARE|AS|BE|IN|ON|WITH|FROM|WHERE|UNLESS|PROVIDE|COORDINATE|INDICATED|NOTED)\b[^()]*\bSCHEDULE\b/.test(t)) return false;
    if (/\bTYP\b|\bSCHEDULE\.$/.test(t)) return false;
    return !/\bSCHEDULE\b.*\b(SHALL|IS|ARE|FOR THE|PRIOR|BEFORE|WITH THE)\b/.test(t) && !/[a-z)]\.\s+[A-Z]/.test(String(text));
  }
  /** Every ruled table on a sheet that sits under a heading with SCHEDULE in it: [{ title, box, rows, cols }]. */
  function findSchedules(texts, lines, segs) {
    var out = [], loose = [];
    (lines || []).filter(function (l) { return scheduleHeading(l.text); }).forEach(function (hd) {
      var t = tableFromRules(texts, segs, { x: hd.x, y: hd.y, w: hd.w, h: hd.h });
      if (!t || !t.rows || t.rows.length < 2) { loose.push(hd); return; }
      if (out.some(function (g) { return Math.abs(g.box[1] - t.box[1]) < 2 && Math.abs(g.box[0] - t.box[0]) < 2; })) return;
      out.push({ title: hd.text.replace(/\s+/g, ' ').trim(), box: t.box, rows: t.rows, cols: t.cols, ruled: true });
    });
    // a heading with no ruled table under it: a schedule set out in columns, when the heading reads as a title (not a
    // note such as SEE SCHEDULE), what is under it is a table, and it is not the lettering over a ruled schedule already found
    loose.forEach(function (hd) {
      var title = hd.text.replace(/\s+/g, ' ').trim();
      if (title.length > 40 || !/^[A-Z0-9 \/&.,()-]*[A-Z]{3,} SCHEDULE$/.test(title) || /\b(SEE|PER|REFER|REF|SCHED|TO|AND)\b/.test(title.replace(/ SCHEDULE$/, ''))) return;
      var t = spacedSchedule(texts, lines, hd); if (!t) return;
      var full = t.rows.filter(function (r) { return r.filter(function (c) { return String(c || '').trim(); }).length >= 2; }).length;
      if (t.rows[0].filter(function (c) { return String(c || '').trim(); }).length < 2 || full < Math.max(3, t.rows.length * 0.6)) return;
      var b = t.box, area = Math.max(1, (b[2] - b[0]) * (b[3] - b[1]));
      if (out.some(function (g) { var ix = Math.min(b[2], g.box[2]) - Math.max(b[0], g.box[0]), iy = Math.min(b[3], g.box[3]) - Math.max(b[1], g.box[1]); return (ix > 0 && iy > 0 && ix * iy > 0.25 * area) || g.title === title; })) return;
      out.push({ title: title, box: t.box, rows: t.rows, cols: t.cols, ruled: false });
    });
    return out;
  }
  /**
   * Which trades a schedule belongs to: from its printed title first, then its column names, then the sheet's
   * discipline letter. A schedule can belong to several (a room finish schedule is flooring, paint and ceilings; an
   * equipment schedule with MCA or MOCP columns is the electrician's too). One nothing recognises is 'Other schedules'.
   */
  function scheduleTrades(title, header, sheetNumber) {
    var t = String(title || '').toUpperCase(), hdr = (header || []).join(' | ').toUpperCase(), out = [], add = function (n) { if (out.indexOf(n) < 0) out.push(n); };
    if (/\bDOOR|HARDWARE|FRAME SCHEDULE/.test(t)) add('Doors and hardware');
    if (/FINISH/.test(t)) { add('Flooring'); add('Paint'); add('Ceilings'); }
    if (/WINDOW|GLAZ|STOREFRONT|CURTAIN ?WALL/.test(t)) add('Glazing');
    if (/PLUMBING/.test(t) || (/FIXTURE/.test(t) && !/LIGHT|LUMINAIRE/.test(t))) add('Plumbing');
    if (/LIGHT|LUMINAIRE|PANEL|ELECTRICAL/.test(t)) add('Electrical');
    if (/MECHANICAL|EQUIPMENT|\bFAN\b|DIFFUSER|GRILLE|\bVAV\b|\bAHU\b|\bRTU\b/.test(t)) add('Mechanical');
    if (/PARTITION|WALL TYPE/.test(t)) add('Walls and partitions');
    if (/ACCESSOR|SIGNAGE/.test(t)) add('Specialties');
    if (!out.length) {
      if (/\bH(AR)?DW|HDWR|\bFRAME\b/.test(hdr)) add('Doors and hardware');
      if (/\bFLOOR|\bBASE\b/.test(hdr)) add('Flooring'); if (/\bWALLS?\b/.test(hdr) && /\bFLOOR|CEIL/.test(hdr)) add('Paint'); if (/\bCEIL/.test(hdr)) add('Ceilings');
      if (/\bCFM\b|\bMBH\b|\bESP\b/.test(hdr)) add('Mechanical');
      if (/\bVOLT|\bLAMP|WATT/.test(hdr)) add('Electrical');
    }
    if (/\bMCA\b|\bMOCP\b/.test(hdr)) add('Electrical');
    if (!out.length) { var d = /^\s*(FP|[A-Z])/.exec(String(sheetNumber || '').toUpperCase()), by = { M: 'Mechanical', P: 'Plumbing', E: 'Electrical', FP: 'Fire protection', S: 'Structural' }; if (d && by[d[1]]) add(by[d[1]]); }
    return out.length ? out : ['Other schedules'];
  }
  /**
   * A door schedule read into doors. table: { rows } with the heading row first. The door's number is the column
   * headed NO., NUMBER, MARK, TAG or DOOR, else the first. Returns { doors: [{ mark, width, height, type, hardware }],
   * columns } or null when no row has a door number.
   */
  /**
   * A schedule's heading row and where its rows start. Many schedules print a row of group names above the real
   * headings (SIZE over WIDTH and HEIGHT): the heading row is the first of the top three that names a mark column.
   * Where two columns then carry one heading (HEIGHT under SIZE, HEIGHT under HEAD), each takes its group's name in front.
   */
  function scheduleHeader(rows) {
    var up = function (r) { return (r || []).map(function (c) { return String(c || '').replace(/\s+/g, ' ').trim().toUpperCase(); }); }, k = 0;
    for (var i = 0; i < Math.min(3, rows.length - 1); i++) if (up(rows[i]).some(function (c) { return /^(\w+ )?(NO\.?|NUMBER|NUM\.?|MARK|TAG|#|SYMBOL|DESIGNATION|ID)$/.test(c); })) { k = i; break; }
    var hdr = up(rows[k]);
    if (k > 0) { var above = up(rows[k - 1]), was = hdr.slice(); hdr = hdr.map(function (c, j) { return c && above[j] && was.filter(function (x) { return x === c; }).length > 1 ? above[j] + ' ' + c : c; }); }
    return { header: hdr, start: k + 1 };
  }
  /** A printed size tidied: 3' - 0" becomes 3'-0". */
  function tidyDim(v) { return String(v == null ? '' : v).replace(/\s*'\s*/g, "'").replace(/\s*-\s*/g, '-').replace(/\s+"/g, '"').replace(/\s+/g, ' ').trim(); }
  /** One cell holding a width and a height (3'-0" 6'-8", 3'-0" x 6'-8", or the nominal 3068) as [width, height], or null. */
  function splitSize(v) {
    var s = String(v == null ? '' : v), t = s.match(/\d+\s*'\s*-?\s*\d*(?:\s+\d+\/\d+)?\s*"?|\d+(?:\s+\d+\/\d+)?\s*"/g), n = /^\s*(\d)(\d)\s*[xX]?\s*(\d)(\d)\s*$/.exec(s);
    if (t && t.length === 2) return [tidyDim(t[0]), tidyDim(t[1])];
    return n ? [n[1] + "'-" + n[2] + '"', n[3] + "'-" + n[4] + '"'] : null;
  }
  function doorSchedule(table) {
    if (!table || !table.rows || table.rows.length < 2) return null;
    var hd = scheduleHeader(table.rows), hdr = hd.header, find = function (re) { for (var i = 0; i < hdr.length; i++) if (re.test(hdr[i])) return i; return -1; };
    var m = find(/^(DOOR ?)?(NO\.?|NUMBER|NUM\.?|MARK|TAG|#)$|^DOOR$/), cols = { mark: m < 0 ? 0 : m, width: find(/^(?:(?:DOOR|LEAF|PANEL|NOMINAL) )?W(IDTH)?\.?$/), height: find(/^(?:(?:DOOR|LEAF|PANEL|NOMINAL) )?(?:H(EIGH)?T?\.?|HGT\.?)$/), type: find(/\bTYPE\b/), hardware: find(/H(AR)?DW(ARE)?|HDWR|\bHW\b/) };
    var both = cols.width < 0 || cols.height < 0 ? find(/WIDTH.*H(EIGH)?T|^(DOOR )?SIZE$|W\.? ?X ?H/) : -1;
    var cell = function (r, i) { return i >= 0 && r[i] !== undefined ? String(r[i]).replace(/\s+/g, ' ').trim() : ''; }, doors = [], seen = {};
    table.rows.slice(hd.start).forEach(function (r) {
      var mark = cell(r, cols.mark).toUpperCase(); if (!/\d/.test(mark) || !/^[A-Z0-9][A-Z0-9.\-\/]{0,9}$/.test(mark) || seen[mark]) return;
      seen[mark] = 1; var wh = both >= 0 ? splitSize(cell(r, both)) : null;
      doors.push({ mark: mark, width: wh ? wh[0] : tidyDim(cell(r, cols.width)), height: wh ? wh[1] : tidyDim(cell(r, cols.height)), type: cell(r, cols.type), hardware: cell(r, cols.hardware) });
    });
    if (both >= 0) { cols.width = cols.height = both; }
    return doors.length ? { doors: doors, columns: cols } : null;
  }
  /* ---------- assemblies: parts figured by formula from named measures and inputs, a test calculator, saved recipes ---------- */
  var FORMULA_FN = { ceil: Math.ceil, floor: Math.floor, round: Math.round, min: Math.min, max: Math.max, sqrt: Math.sqrt, abs: Math.abs };
  /** The measures a formula may read, with what each is. */
  var MEASURES = { area_sf: 'the measured area, SF', wall_sf: 'wall area, SF: a run\'s length times its height, or an area\'s outline times height_ft', length_lf: 'the measured length, LF', perimeter_lf: 'a run\'s length, or the outline of an area, LF',
    outline_lf: 'the outline of an area, LF', count: 'the count', volume_cy: 'the volume in place, CY', weight_lb: 'the weight, lb' };
  /**
   * A quantity formula worked out. src: numbers, names, + - * / and brackets, with ceil, floor, round, min, max, sqrt
   * and abs. env: the value of each name. Nothing else is run: the text is read by this parser and never handed to the
   * browser. Returns { value, names: [every name read], needs: [names with no value] } or { error }.
   */
  function formulaEval(src, env) {
    var names = [], needs = [];
    env = env || {};
    var r = formulaRun(src, {
      num: function (v) { return v; },
      name: function (name) { var val = Object.prototype.hasOwnProperty.call(env, name) ? env[name] : undefined; if (typeof val !== 'number' || !isFinite(val)) { if (needs.indexOf(name) < 0) needs.push(name); return 0; } return val; },
      neg: function (a) { return -a; }, add: function (a, b) { return a + b; }, sub: function (a, b) { return a - b; }, mul: function (a, b) { return a * b; },
      div: function (a, b) { if (b === 0 && !needs.length) throw new Error('it divides by zero'); return b === 0 ? 0 : a / b; },
      call: function (fn, args) { return FORMULA_FN[fn].apply(null, args); }
    });
    names = r.names;
    if (r.error) return { error: r.error, names: names, needs: needs };
    if (!needs.length && (!isFinite(r.value) || r.value < 0)) return { error: r.value < 0 ? 'it comes out below zero' : 'it does not come out as a number', names: names, needs: needs };
    return { value: needs.length ? 0 : r.value, names: names, needs: needs };
  }
  /** The reader both of the above share: the formula's text walked once, with what a number, a name and each operation mean passed in. Returns { value, names } or { error, names }. */
  function formulaRun(src, ops) {
    var s = String(src == null ? '' : src), i = 0, names = [];
    var ws = function () { while (i < s.length && /\s/.test(s.charAt(i))) i++; };
    var fail = function (m) { throw new Error(m); };
    var primary = function () {
      ws(); var ch = s.charAt(i), m;
      if (ch === '(') { i++; var v = expr(); ws(); if (s.charAt(i) !== ')') fail('a bracket is not closed'); i++; return v; }
      if ((m = /^(\d+\.?\d*|\.\d+)/.exec(s.slice(i)))) { i += m[0].length; return ops.num(parseFloat(m[0])); }
      if ((m = /^[A-Za-z_][A-Za-z0-9_]*/.exec(s.slice(i)))) {
        i += m[0].length; var name = m[0]; ws();
        if (s.charAt(i) === '(') {
          if (!Object.prototype.hasOwnProperty.call(FORMULA_FN, name)) fail(name + '() is not a function this reads');
          i++; var args = []; ws(); if (s.charAt(i) !== ')') { args.push(expr()); ws(); while (s.charAt(i) === ',') { i++; args.push(expr()); ws(); } }
          if (s.charAt(i) !== ')') fail('a bracket is not closed'); i++; if (!args.length) fail(name + '() needs a value'); return ops.call(name, args);
        }
        if (names.indexOf(name) < 0) names.push(name);
        return ops.name(name);
      }
      return fail(i >= s.length ? 'the formula stops short' : 'it cannot read "' + s.slice(i, i + 8) + '"');
    };
    var unary = function () { ws(); if (s.charAt(i) === '-') { i++; return ops.neg(unary()); } if (s.charAt(i) === '+') { i++; return unary(); } return primary(); };
    var term = function () { var v = unary(); for (;;) { ws(); var ch = s.charAt(i); if (ch === '*') { i++; v = ops.mul(v, unary()); } else if (ch === '/') { i++; v = ops.div(v, unary()); } else return v; } };
    var expr = function () { var v = term(); for (;;) { ws(); var ch = s.charAt(i); if (ch === '+') { i++; v = ops.add(v, term()); } else if (ch === '-') { i++; v = ops.sub(v, term()); } else return v; } };
    try {
      if (!s.trim()) fail('no formula is written'); if (s.length > 300) fail('the formula is too long');
      var out = expr(); ws(); if (i < s.length) fail('it cannot read "' + s.slice(i, i + 8) + '"');
      return { value: out, names: names };
    } catch (e) { return { error: e.message, names: names }; }
  }
  /** What a named input is measured in, from its name: ft, SF, in or a plain number. null when the name does not say, and then it must be chosen. */
  function inputUnit(name) {
    var n = String(name || '').toLowerCase();
    if (/_in$|spacing|^oc$|on_center/.test(n)) return 'in';
    if (/_sf$|area/.test(n)) return 'SF';
    if (/_ft$|height|length|width|depth|thick|run\b|_run|rise/.test(n)) return 'ft';
    if (/count|factor|ratio|coats|sides|layers|number|qty|pct|percent|rows|courses|per_/.test(n)) return 'number';
    return null;
  }
  /**
   * What an item's formulas may read. m: { kind, area, length, outline, count, volume, weight, height } as measured,
   * before waste. inputs: the item's own named numbers. The item's wall height stands as height_ft unless an input of
   * that name is given.
   */
  function itemEnv(m, inputs) {
    var env = {}, k; for (k in (inputs || {})) if (Object.prototype.hasOwnProperty.call(inputs, k) && typeof inputs[k] === 'number' && isFinite(inputs[k])) env[k] = inputs[k];
    if (env.height_ft === undefined && m.height > 0) env.height_ft = m.height;
    var area = m.kind === 'area' ? m.area || 0 : 0, len = m.kind === 'linear' ? m.length || 0 : 0, outline = m.kind === 'area' ? m.outline || 0 : 0;
    env.area_sf = area; env.length_lf = len; env.outline_lf = outline; env.perimeter_lf = m.kind === 'area' ? outline : len; env.count = m.kind === 'count' ? m.count || 0 : 0;
    env.volume_cy = m.volume || 0; env.weight_lb = m.weight || 0; env.wall_sf = (m.kind === 'area' ? outline : len) * (env.height_ft || 0);
    return env;
  }
  /** The formula a simple form stands for. wall: a run's length times height, sides and layers. spacing: one piece every spacing_in along the length, whole pieces. */
  var PART_FORMS = { wall: { formula: 'perimeter_lf * height_ft * sides * layers', inputs: { sides: 2, layers: 1 }, needs: ['height_ft'] }, spacing: { formula: 'ceil(perimeter_lf * 12 / spacing_in) + 1', inputs: {}, needs: ['spacing_in'], whole: true, noWaste: true } };
  /**
   * An assembly tried on made-up measures: what a part list would call for and cost. a: { kind, parts, inputs,
   * wastePct }. test: { qty (the SF, LF or count), outline_lf, height_ft, volume_cy, weight_lb }. Returns { unit, order,
   * rows (as partRows), total, perUnit, problems }.
   */
  function assemblyTest(a, test) {
    test = test || {}; var kind = a.kind === 'linear' || a.kind === 'count' ? a.kind : 'area', qty = test.qty > 0 ? +test.qty : 0, waste = kind === 'count' ? 0 : (a.wastePct > 0 ? +a.wastePct : 0), order = qty * (1 + waste / 100);
    var m = { kind: kind, area: kind === 'area' ? qty : 0, length: kind === 'linear' ? qty : 0, count: kind === 'count' ? qty : 0, outline: test.outline_lf || 0, volume: test.volume_cy || 0, weight: test.weight_lb || 0, height: test.height_ft || 0 };
    var env = itemEnv(m, a.inputs), rows = partRows(a.parts || [], order, { outlineLf: kind === 'area' ? m.outline : m.length, volumeCy: m.volume * (1 + waste / 100), lengthLf: kind === 'linear' ? m.length : m.outline, env: env, wastePct: waste, hourRate: test.hour_rate || 0 });
    var total = rows.reduce(function (t, r) { return t + r.total; }, 0), labour = rows.reduce(function (t, r) { return t + (r.labour ? r.total : 0); }, 0);
    return { unit: kind === 'area' ? 'SF' : kind === 'linear' ? 'LF' : 'EA', order: order, rows: rows, total: total, labour: labour, material: total - labour, hours: rows.reduce(function (t, r) { return t + (r.labour ? r.hours : 0); }, 0), perUnit: qty > 0 ? total / qty : 0, problems: rows.filter(function (r) { return r.problem; }).map(function (r) { return r.name + ': ' + r.problem; }) };
  }
  /** What stands between a drafted assembly and saving it, in words. An empty list means it can be saved. */
  function assemblyProblems(a) {
    var out = [], inputs = a.inputs || {}, seen = {};
    if (!String(a.name || '').trim()) out.push('It has no name.');
    if (!(a.parts || []).length) out.push('It has no parts.');
    (a.parts || []).forEach(function (p, i) {
      var nm = String(p.name || '').trim() || 'Part ' + (i + 1);
      if (!String(p.name || '').trim()) out.push('Part ' + (i + 1) + ' has no name.');
      if (seen[nm.toLowerCase()]) out.push('Two parts are called ' + nm + '.'); seen[nm.toLowerCase()] = 1;
      if (p.by === 'formula') {
        var fe = formulaEval(p.formula, {});
        if (fe.error) out.push(nm + ': ' + fe.error + '.');
        else fe.names.forEach(function (n) { if (!MEASURES[n] && typeof inputs[n] !== 'number' && !(n === 'height_ft')) out.push(nm + ' reads ' + n + ', which is not a measure and has no value among the inputs.'); });
      } else if (!(p.factor > 0)) out.push(nm + ' has no quantity.');
    });
    Object.keys(inputs).forEach(function (n) { if (MEASURES[n]) out.push('An input cannot be called ' + n + ': that is a measure.'); else if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(n)) out.push('"' + n + '" is not a name a formula can read: letters, digits and _ only.'); else if (!inputUnit(n)) out.push('Say what ' + n + ' is measured in by its name: end it _ft, _in or _sf, or call it a count, factor, ratio, sides or layers.'); });
    return out;
  }
  /**
   * A saved assembly put on an item. The item's own measuring inputs (its height, thickness, section, waste) are left
   * alone; an input value already on the item is kept; rows a trade suite wrote are kept unless the assembly has a
   * row of the same name; a cost typed on a row of the same name is kept where the assembly gives none.
   * Returns { parts, inputs } to store on the item.
   */
  function assemblyApply(c, a) {
    var mine = {}, names = {}; (c.parts || []).forEach(function (p) { mine[String(p.name).toLowerCase()] = p; }); (a.parts || []).forEach(function (p) { names[String(p.name).toLowerCase()] = 1; });
    var kept = (c.parts || []).filter(function (p) { return p.suite && !names[String(p.name).toLowerCase()]; });
    var rows = (a.parts || []).map(function (p, i) { var q = JSON.parse(JSON.stringify(p)), was = mine[String(p.name).toLowerCase()]; q.id = 'a' + i + Math.random().toString(36).slice(2, 8); q.from = a.name; delete q.suite; if (!(q.cost > 0) && was && was.cost > 0) q.cost = was.cost; return q; });
    var inputs = {}, k; for (k in (a.inputs || {})) inputs[k] = a.inputs[k]; for (k in (c.inputs || {})) inputs[k] = c.inputs[k];
    return { parts: kept.concat(rows), inputs: inputs };
  }
  /** Recipes to start from. Quantities only, no prices: the arithmetic is the common rule of thumb for each, to be checked against the job's own details. */
  var ASSEMBLY_EXAMPLES = [
    { name: 'Example: metal stud partition, board both sides', kind: 'linear', wastePct: 5, inputs: { spacing_in: 16, sides: 2, layers: 1 },
      parts: [{ name: 'Studs (EA)', by: 'formula', formula: 'ceil(length_lf * 12 / spacing_in) + 1', whole: true, noWaste: true }, { name: 'Track, top and bottom (LF)', by: 'formula', formula: 'length_lf * 2' }, { name: 'Gypsum board (SF)', by: 'formula', formula: 'length_lf * height_ft * sides * layers' }, { name: 'Joint tape (LF)', by: 'formula', formula: 'length_lf * height_ft * sides / 4' }] },
    { name: 'Example: slab on grade', kind: 'area', wastePct: 5, inputs: {},
      parts: [{ name: 'Ready-mix (CY)', by: 'volume', factor: 1 }, { name: 'Edge forms (LF)', by: 'outline', factor: 1 }, { name: 'Vapour barrier (SF)', factor: 1.1 }, { name: 'Curing compound (gal)', factor: 0.005 }] },
    { name: 'Example: suspended ceiling, 2 x 4 grid', kind: 'area', wastePct: 5, inputs: {},
      parts: [{ name: 'Lay-in panels 2 x 4 (EA)', by: 'formula', formula: 'area_sf / 8', whole: true }, { name: 'Main runners (LF)', by: 'formula', formula: 'area_sf / 4' }, { name: 'Cross tees 4 ft (LF)', by: 'formula', formula: 'area_sf / 2' }, { name: 'Wall angle (LF)', by: 'outline', factor: 1 }, { name: 'Hanger wires (EA)', by: 'formula', formula: 'area_sf / 16', whole: true }] },
    { name: 'Example: painted wall, two coats', kind: 'linear', wastePct: 0, inputs: { coats: 2, coverage_sf_per_gal: 350 },
      parts: [{ name: 'Paint (gal)', by: 'formula', formula: 'length_lf * height_ft * coats / coverage_sf_per_gal', whole: true }] }
  ];
  /* ---------- the price list as a library: an import reviewed line by line, items repriced, labour in an assembly, a unit check ---------- */
  /** What makes two price lines the same line: the code when there is one, else the description and unit. */
  function priceKey(p) {
    var code = String((p && p.code) || '').replace(/\s+/g, ' ').trim().toUpperCase();
    return code ? 'c:' + code : 'd:' + String((p && p.desc) || '').replace(/\s+/g, ' ').trim().toLowerCase() + '|' + String((p && p.unit) || '').trim().toLowerCase();
  }
  /**
   * A price list coming in, set against the one in use, line by line. Returns { added: [lines], changed: [{ key, from,
   * to, fields }], same, missing: [lines in use that the new list lacks], repeated } where repeated counts lines of
   * the incoming list that share a key with an earlier one (the first is kept). Nothing is removed by an import.
   */
  function priceBookDiff(old, incoming) {
    var have = {}, seen = {}, out = { added: [], changed: [], same: 0, missing: [], repeated: 0 }, r4 = function (v) { return Math.round((+v || 0) * 10000) / 10000; };
    (old || []).forEach(function (p) { var k = priceKey(p); if (!have[k]) have[k] = p; });
    (incoming || []).forEach(function (p) {
      var k = priceKey(p); if (seen[k]) { out.repeated++; return; } seen[k] = 1;
      var o = have[k]; if (!o) { out.added.push(p); return; }
      var f = []; if (r4(o.mat) !== r4(p.mat)) f.push('mat'); if (r4(o.lab) !== r4(p.lab)) f.push('lab'); if (String(o.unit || '').trim().toLowerCase() !== String(p.unit || '').trim().toLowerCase()) f.push('unit'); if (String(o.desc || '').replace(/\s+/g, ' ').trim().toLowerCase() !== String(p.desc || '').replace(/\s+/g, ' ').trim().toLowerCase()) f.push('desc');
      if (String(p.sup || '').trim() && String(p.sup).trim() !== String(o.sup || '').trim()) f.push('sup');
      if (f.length) out.changed.push({ key: k, from: o, to: p, fields: f }); else out.same++;
    });
    (old || []).forEach(function (p) { if (!seen[priceKey(p)]) out.missing.push(p); });
    return out;
  }
  /** The list after a reviewed import. pick: { add: true, false or a list of keys; change: true, false or a list of keys }. Lines the new list lacks stay. */
  function priceBookMerge(old, diff, pick) {
    pick = pick || {}; var on = function (sel, k) { return sel === true || (Array.isArray(sel) && sel.indexOf(k) >= 0); }, swap = {};
    diff.changed.forEach(function (c) { if (on(pick.change, c.key)) swap[c.key] = c.to; });
    var done = {}, out = (old || []).map(function (p) { var k = priceKey(p), to = swap[k]; if (to && !done[k]) { done[k] = 1; return to; } return p; });
    diff.added.forEach(function (p) { if (on(pick.add, priceKey(p))) out.push(p); });
    return out;
  }
  /** The line an item or a part was priced from, kept so a later change to the list can be shown against it. */
  function priceRef(p) { return { key: priceKey(p), code: p.code || '', desc: String(p.desc || '').slice(0, 120), unit: p.unit || '', mat: +p.mat || 0, lab: +p.lab || 0 }; }
  /**
   * Items and parts whose price line has moved since they were priced. Returns [{ condId, item, part (its name, or
   * null for the item's own rates), was: { mat, lab }, now: { mat, lab } or null when the line is no longer listed }].
   * Nothing is changed: a person reviews the list.
   */
  function repriceList(conditions, book) {
    var by = {}, out = []; (book || []).forEach(function (p) { var k = priceKey(p); if (!by[k]) by[k] = p; });
    var r4 = function (v) { return Math.round((+v || 0) * 10000) / 10000; };
    (conditions || []).forEach(function (c) {
      var look = function (ref, part) { if (!ref || !ref.key) return; var p = by[ref.key];
        if (!p) { out.push({ condId: c.id, item: c.name, part: part, was: { mat: ref.mat, lab: ref.lab }, now: null }); return; }
        if (r4(p.mat) !== r4(ref.mat) || (!part && r4(p.lab) !== r4(ref.lab))) out.push({ condId: c.id, item: c.name, part: part, was: { mat: ref.mat, lab: ref.lab }, now: { mat: +p.mat || 0, lab: +p.lab || 0 }, per: ref.per > 1 ? ref.per : undefined }); };
      look(c.priceFrom, null); (c.parts || []).forEach(function (p) { look(p.priceFrom, p.name); });
    });
    return out;
  }
  /** Take the list's current prices onto the items and parts named in rows (from repriceList). A line no longer listed changes nothing. Returns how many were updated. */
  function repriceApply(conditions, book, rows) {
    var by = {}, n = 0; (book || []).forEach(function (p) { var k = priceKey(p); if (!by[k]) by[k] = p; });
    (rows || []).forEach(function (r) { var c = (conditions || []).filter(function (q) { return q.id === r.condId; })[0]; if (!c || !r.now) return;
      if (r.part == null) { var p = c.priceFrom && by[c.priceFrom.key]; if (!p) return; var per = c.priceFrom.per > 1 ? c.priceFrom.per : 1, r4 = function (v) { return Math.round(v * 10000) / 10000; }; c.matCost = r4((+p.mat || 0) / per); if (!(c.tradeId && c.hoursPer > 0)) c.labCost = r4((+p.lab || 0) / per); c.priceFrom = priceRef(p); if (per > 1) c.priceFrom.per = per; n++; }
      else (c.parts || []).forEach(function (q) { if (q.name !== r.part || !q.priceFrom) return; var p2 = by[q.priceFrom.key]; if (!p2) return; q.cost = +p2.mat || 0; q.priceFrom = priceRef(p2); n++; }); });
    return n;
  }
  /**
   * What a formula comes out in, worked from what its names are measured in. Returns { dim: 'a count' | 'a length' |
   * 'an area' | 'a volume' | 'a weight' | 'something else' } or { error } when it adds unlike things (a length to an
   * area). A bare number adds to anything; one that multiplies or divides may carry a unit of its own (8 SF a panel),
   * so what such a formula comes out in is 'not known' and nothing is claimed about it.
   */
  function formulaDim(src, inputs) {
    var UNITS = { area_sf: [2, 0], wall_sf: [2, 0], length_lf: [1, 0], perimeter_lf: [1, 0], outline_lf: [1, 0], count: [0, 0], volume_cy: [3, 0], weight_lb: [0, 1], height_ft: [1, 0] };
    var words = function (d) { return d[1] === 1 && d[0] === 0 ? 'a weight' : d[1] !== 0 ? 'something else' : d[0] === 0 ? 'a count' : d[0] === 1 ? 'a length' : d[0] === 2 ? 'an area' : d[0] === 3 ? 'a volume' : 'something else'; };
    var same = function (a, b) { return a[0] === b[0] && a[1] === b[1]; }, join = function (a, b, op) { if (!a) return b; if (!b) return a; if (!same(a, b)) throw new Error('it ' + op + ' ' + words(b) + (op === 'adds' ? ' to ' : ' from ') + words(a)); return a; };
    var r = formulaRun(src, {
      num: function () { return null; },
      name: function (n) { if (UNITS[n]) return UNITS[n]; var u = inputUnit(n); return /per_|ratio|factor|coverage|pct|percent/.test(n.toLowerCase()) ? null : u === 'ft' || u === 'in' ? [1, 0] : u === 'SF' ? [2, 0] : u === 'number' ? [0, 0] : null; },
      neg: function (a) { return a; }, add: function (a, b) { return join(a, b, 'adds'); }, sub: function (a, b) { return join(a, b, 'takes'); },
      // a bare number that multiplies or divides may carry a unit of its own (8 SF a panel, 12 in. a foot): what comes out is then not known
      mul: function (a, b) { return a && b ? [a[0] + b[0], a[1] + b[1]] : null; }, div: function (a, b) { return a && b ? [a[0] - b[0], a[1] - b[1]] : null; },
      call: function (fn, args) { if (fn === 'sqrt') { var a = args[0]; return a ? [a[0] / 2, a[1] / 2] : null; } var out = null; args.forEach(function (a2) { out = join(out, a2, 'adds'); }); return out; }
    });
    if (r.error) return { error: r.error };
    return { dim: r.value ? words(r.value) : 'not known' };
  }
  /** What a part's own name says it is counted in, from a unit in brackets at its end: (SF), (LF), (EA), (CY), (lb), (ton). null when it does not say. */
  function partDim(name) {
    var m = /\(([A-Za-z.\u00b2\u00b3 ]+)\)\s*$/.exec(String(name || '')), u = m ? m[1].trim().toLowerCase().replace(/\.$/, '') : '';
    return /^(sf|sq ?ft|sy|m\u00b2)$/.test(u) ? 'an area' : /^(lf|ft|lin ?ft|m)$/.test(u) ? 'a length' : /^(ea|each|pcs?|no)$/.test(u) ? 'a count' : /^(cy|cf|cu ?yd|m\u00b3)$/.test(u) ? 'a volume' : /^(lb|lbs|ton|tons|kg|tonne)$/.test(u) ? 'a weight' : null;
  }
  /** Things to look at before trusting an assembly, in words: a formula that adds unlike things, or comes out as a length where its part is named as an area. Never a reason it cannot be saved. */
  function assemblyWarnings(a) {
    var out = [];
    (a.parts || []).forEach(function (p) {
      if (p.by !== 'formula' || formulaEval(p.formula, {}).error) return;
      var d = formulaDim(p.formula, a.inputs || {}), want = p.labour ? null : partDim(p.name);
      if (d.error) out.push(p.name + ': ' + d.error + '. Check the formula.');
      else if (want && d.dim !== want && d.dim !== 'something else' && d.dim !== 'not known') out.push(p.name + ': the formula comes out as ' + d.dim + ', and the part is named as ' + want + '. Check it.');
    });
    return out;
  }
  /* ---------- the library screen: price lines edited in place, items made from lines, reusable items, cost codes by trade ---------- */
  /** A price line with no price on it yet. */
  function priceStatus(p) { return (+p.mat || 0) === 0 && (+p.lab || 0) === 0 ? 'needs a price' : 'priced'; }
  /**
   * What a draft of the price list changes. orig: the list in use. draft: the same lines in the same order, each
   * maybe edited, maybe marked gone, with new lines after them (a new line has isNew). Returns { changed: [{ from, to,
   * fields }], added: [lines], removed: [lines], lines: the list as it would be }. A new line with no description is dropped.
   */
  function priceDraftChanges(orig, draft, today) {
    var out = { changed: [], added: [], removed: [], lines: [] }, r4 = function (v) { return Math.round((+v || 0) * 10000) / 10000; }, clean = function (p) { var o = { code: String(p.code || '').trim(), desc: String(p.desc || '').trim(), unit: String(p.unit || '').trim(), mat: Math.max(0, +p.mat || 0), lab: Math.max(0, +p.lab || 0) }; if (String(p.sup || '').trim()) o.sup = String(p.sup).trim().slice(0, 60); if (today) o.at = today; return o; };
    (draft || []).forEach(function (d, i) {
      if (d.isNew) { var n = clean(d); if (n.desc && !d.gone) { out.added.push(n); out.lines.push(n); } return; }
      var o = orig[i]; if (!o) return; if (d.gone) { out.removed.push(o); return; }
      var c = clean(d), f = []; if (r4(o.mat) !== r4(c.mat)) f.push('mat'); if (r4(o.lab) !== r4(c.lab)) f.push('lab'); if (String(o.unit || '').trim() !== c.unit) f.push('unit'); if (String(o.desc || '').trim() !== c.desc) f.push('desc'); if (String(o.code || '').trim() !== c.code) f.push('code'); if (String(o.sup || '').trim() !== (c.sup || '')) f.push('sup');
      if (f.length) { if (today && f.length === 1 && f[0] === 'sup' && o.at) c.at = o.at; else if (!today && o.at) c.at = o.at; out.changed.push({ from: o, to: c, fields: f }); out.lines.push(c); } else out.lines.push(o);
    });
    return out;
  }
  /**
   * What a price line's unit says an item made from it would measure. SF and SY are areas (a price per SY is a ninth of
   * that per SF), LF a length, EA a count. A lump sum is priced once and not measured, so no item is made from it
   * unless a person says what it measures; a pack unit (gal, roll, box, bag) is for a person to decide.
   * Returns { kind: 'area' | 'linear' | 'count' | null, per: the divisor to the item's unit, why }.
   */
  function lineKind(unit) {
    var u = String(unit || '').toLowerCase().replace(/[^a-z]/g, '');
    if (/^(sf|sqft|sft)$/.test(u)) return { kind: 'area', per: 1 };
    if (/^(sy|sqyd|syd)$/.test(u)) return { kind: 'area', per: 9, why: 'priced by the square yard: a ninth of it a square foot' };
    if (/^(csf)$/.test(u)) return { kind: 'area', per: 100, why: 'priced by the hundred square feet' };
    if (/^(lf|lnft|ft|linft)$/.test(u)) return { kind: 'linear', per: 1 };
    if (/^(clf)$/.test(u)) return { kind: 'linear', per: 100, why: 'priced by the hundred feet' };
    if (/^(ea|each|pc|pcs|no|ct)$/.test(u)) return { kind: 'count', per: 1 };
    if (/^(ls|lump|lumpsum|job|lot)$/.test(u)) return { kind: null, per: 1, why: 'a lump sum is priced once, not measured on the plans' };
    return { kind: null, per: 1, why: u ? 'sold by the ' + String(unit).trim() + ': say what the item measures' : 'no unit given: say what the item measures' };
  }
  /** A new item's fields from a price line, measuring what kind says. The line is remembered, with the divisor from its unit to the item's. */
  function itemFromLine(p, kind) {
    var lk = lineKind(p.unit), per = lk.kind === kind ? lk.per : 1, ref = priceRef(p); if (per !== 1) ref.per = per;
    var r4 = function (v) { return Math.round(v * 10000) / 10000; }, code = String(p.code || '').replace(/[^0-9]/g, '');
    return { name: String(p.desc || '').replace(/\s+/g, ' ').trim().slice(0, 60), kind: kind, wastePct: 0, height: 0, priceBy: kind === 'area' ? 'SF' : kind === 'linear' ? 'LF' : 'EA', matCost: r4((+p.mat || 0) / per), labCost: r4((+p.lab || 0) / per), priceFrom: ref,
      code: code.length >= 2 && code.length <= 8 ? (code.length % 2 ? '0' + code : code).match(/../g).slice(0, 4).join(' ') : '' };
  }
  /** An item as it is kept for other jobs: what it measures and how it is priced and built, and nothing of this job (no id, no measurements, no labour class, which belongs to a job). */
  function itemTemplate(c) {
    var keep = ['name', 'kind', 'color', 'wastePct', 'height', 'priceBy', 'matCost', 'labCost', 'depthIn', 'widthIn', 'cyEach', 'member', 'lbPerFt', 'lbEach', 'ringIn', 'stroke', 'sy', 'border', 'code', 'hoursPer', 'slope', 'times'], t = {};
    keep.forEach(function (k) { if (c[k] !== undefined && c[k] !== null && c[k] !== '' && c[k] !== 0 && c[k] !== false) t[k] = c[k]; });
    t.name = String(c.name || ''); t.kind = c.kind;
    if (c.parts && c.parts.length) t.parts = JSON.parse(JSON.stringify(c.parts)).filter(function (p) { return !p.suite; }).map(function (p) { delete p.id; return p; });
    if (c.inputs && Object.keys(c.inputs).length) t.inputs = JSON.parse(JSON.stringify(c.inputs));
    if (c.priceFrom) t.priceFrom = JSON.parse(JSON.stringify(c.priceFrom));
    return t;
  }
  /** Is this a kept item that can be put on a job? */
  function itemTemplateOk(t) { return !!(t && typeof t.name === 'string' && t.name.trim() && (t.kind === 'area' || t.kind === 'linear' || t.kind === 'count') && (!t.parts || Array.isArray(t.parts))); }
  /** Common section numbers by division, with plain titles, offered when a cost code is typed. Not the whole of MasterFormat: the sections a takeoff most often prices. */
  var STANDARD_CODES = {
    '03': [['03 10 00', 'Concrete forming'], ['03 20 00', 'Concrete reinforcing'], ['03 30 00', 'Cast-in-place concrete'], ['03 35 00', 'Concrete finishing']],
    '04': [['04 20 00', 'Unit masonry'], ['04 22 00', 'Concrete unit masonry'], ['04 40 00', 'Stone assemblies']],
    '05': [['05 12 00', 'Structural steel framing'], ['05 21 00', 'Steel joists'], ['05 31 00', 'Steel decking'], ['05 40 00', 'Cold-formed metal framing'], ['05 50 00', 'Metal fabrications']],
    '06': [['06 10 00', 'Rough carpentry'], ['06 16 00', 'Sheathing'], ['06 20 00', 'Finish carpentry'], ['06 40 00', 'Architectural woodwork']],
    '07': [['07 21 00', 'Thermal insulation'], ['07 26 00', 'Vapour retarders'], ['07 31 00', 'Shingles and shakes'], ['07 46 00', 'Siding'], ['07 54 00', 'Thermoplastic membrane roofing'], ['07 62 00', 'Sheet metal flashing and trim'], ['07 92 00', 'Joint sealants']],
    '08': [['08 11 00', 'Metal doors and frames'], ['08 14 00', 'Wood doors'], ['08 41 00', 'Entrances and storefronts'], ['08 44 00', 'Curtain wall'], ['08 51 00', 'Metal windows'], ['08 71 00', 'Door hardware'], ['08 80 00', 'Glazing']],
    '09': [['09 22 16', 'Non-structural metal framing'], ['09 29 00', 'Gypsum board'], ['09 30 00', 'Tiling'], ['09 51 00', 'Acoustical ceilings'], ['09 64 00', 'Wood flooring'], ['09 65 00', 'Resilient flooring'], ['09 68 00', 'Carpeting'], ['09 91 00', 'Painting']],
    '10': [['10 14 00', 'Signage'], ['10 21 13', 'Toilet compartments'], ['10 28 00', 'Toilet and bath accessories'], ['10 44 00', 'Fire protection specialties']],
    '22': [['22 11 00', 'Water distribution'], ['22 13 00', 'Sanitary sewerage'], ['22 40 00', 'Plumbing fixtures']],
    '23': [['23 31 00', 'HVAC ducts'], ['23 37 00', 'Air outlets and inlets'], ['23 74 00', 'Packaged outdoor HVAC equipment'], ['23 82 00', 'Convection heating and cooling units']],
    '26': [['26 05 19', 'Low-voltage conductors and cables'], ['26 05 33', 'Raceways and boxes'], ['26 24 16', 'Panelboards'], ['26 27 26', 'Wiring devices'], ['26 51 00', 'Interior lighting']],
    '31': [['31 20 00', 'Earth moving'], ['31 23 00', 'Excavation and fill']],
    '32': [['32 12 16', 'Asphalt paving'], ['32 13 13', 'Concrete paving'], ['32 31 00', 'Fences and gates'], ['32 32 00', 'Retaining walls']]
  };
  /** The codes to offer, the company's own divisions first and in the order given, the rest after in number order: [{ code, title, mine }]. */
  function codesFor(divs) {
    var mine = (divs || []).filter(function (d, i, a) { return STANDARD_CODES[d] && a.indexOf(d) === i; }), rest = Object.keys(STANDARD_CODES).sort().filter(function (d) { return mine.indexOf(d) < 0; }), out = [];
    mine.concat(rest).forEach(function (d) { STANDARD_CODES[d].forEach(function (c) { out.push({ code: c[0], title: c[1], mine: mine.indexOf(d) >= 0 }); }); });
    return out;
  }
  /* ---------- the library grid: a number as typed, cell checks, labour lines paired with their materials, statuses, filters, saved views, what a change reaches ---------- */
  /** A figure as a person types it: "$1,250.50", "12,5" and "1.250,50" are all read. Not one number: NaN. */
  function amountOf(text) {
    var t = String(text == null ? '' : text).replace(/[$\s]/g, ''); if (!t) return NaN;
    var c = t.lastIndexOf(','), d = t.lastIndexOf('.');
    if (c >= 0 && d >= 0) t = c > d ? t.replace(/\./g, '').replace(',', '.') : t.replace(/,/g, '');
    else if (c >= 0) t = (t.match(/,/g).length === 1 && !/,\d{3}$/.test(t)) ? t.replace(',', '.') : t.replace(/,/g, '');
    return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(t) ? parseFloat(t) : NaN;
  }
  /** What is wrong with a cell of the price grid as typed, or '' when it is fine. */
  function priceCellProblem(field, text) {
    var t = String(text == null ? '' : text).trim();
    if (field === 'desc') return t ? '' : 'A line needs a description.';
    if (field === 'mat' || field === 'lab') { if (t === '') return ''; var n = amountOf(t); return isFinite(n) && n >= 0 ? '' : 'Enter a price of 0 or more.'; }
    if (field === 'unit') return t.length > 12 ? 'A unit is a short word: SF, LF, EA.' : '';
    return '';
  }
  /** The description with its labour marker taken off ("Gypsum board 5/8 - labor", "Labor: gypsum board 5/8"), or null when it carries none. */
  function labourBase(desc) {
    var t = String(desc == null ? '' : desc).replace(/\s+/g, ' ').trim(), m = /^(.*?)[\s,:;(\[\-\u2013\u2014]+(?:labou?r|install(?:ation)?)(?: only)?[)\]]?$/i.exec(t);
    if (m && m[1].trim()) return m[1].trim();
    m = /^(?:labou?r|install(?:ation)? labou?r)(?: to install| for)?\s*[:,\-\u2013\u2014]?\s+(.+)$/i.exec(t);
    return m && m[1].trim() ? m[1].trim() : null;
  }
  /**
   * Labour lines and the material line each goes with: the one other line of the same code, else the one line of the
   * same name. lines: the price list (a line marked gone is passed over). Returns [{ lab, mat, by: 'code' | 'name',
   * price, problem }] by index; a pair with a problem is shown and not joined. A labour line with no material line is
   * not listed: it stays a line of its own.
   */
  function labourPairs(lines) {
    var norm = function (v) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().toLowerCase(); }, byCode = {}, byName = {}, out = [], taken = {};
    (lines || []).forEach(function (p, i) { if (!p || p.gone || labourBase(p.desc) != null) return; var c = norm(p.code), n = norm(p.desc); if (c) (byCode[c] = byCode[c] || []).push(i); if (n) (byName[n] = byName[n] || []).push(i); });
    (lines || []).forEach(function (p, i) {
      if (!p || p.gone) return; var base = labourBase(p.desc); if (base == null) return;
      var cc = byCode[norm(p.code)] || [], nn = byName[norm(base)] || [], mat = -1, by = '';
      if (norm(p.code) && cc.length === 1) { mat = cc[0]; by = 'code'; }
      else { var both = nn.filter(function (j) { return !cc.length || cc.indexOf(j) >= 0; }); if (both.length === 1) { mat = both[0]; by = 'name'; } else if (nn.length === 1) { mat = nn[0]; by = 'name'; } }
      if (mat < 0) return;
      var m = lines[mat], price = (+p.lab || 0) > 0 ? +p.lab : (+p.mat || 0), pair = { lab: i, mat: mat, by: by, price: price }, u1 = norm(p.unit), u2 = norm(m.unit);
      if ((+p.lab || 0) > 0 && (+p.mat || 0) > 0) pair.problem = 'it carries a material price as well as a labour price';
      else if (u1 && u2 && u1 !== u2) pair.problem = 'it is priced by the ' + String(p.unit).trim() + ' and the material by the ' + String(m.unit).trim();
      else if ((+m.lab || 0) > 0 && Math.abs((+m.lab || 0) - price) > 0.00005) pair.problem = 'the material line already has a labour price';
      else if (taken[mat] != null) pair.problem = 'another labour line already goes with that material';
      else if (!(price > 0)) pair.problem = 'it has no price to carry over';
      if (!pair.problem) taken[mat] = i;
      out.push(pair);
    });
    return out;
  }
  /** Each sound pair joined in the draft: the labour price goes onto the material line and the labour line is marked gone. Returns { joined, left: [pairs with a problem] }. */
  function joinLabour(draft, pairs) {
    var joined = 0, left = [];
    (pairs || labourPairs(draft)).forEach(function (q) { if (q.problem) { left.push(q); return; } var m = draft[q.mat], l = draft[q.lab]; if (!m || !l || l.gone || m.gone) return; m.lab = q.price; l.gone = true; joined++; });
    return { joined: joined, left: left };
  }
  var RECENT_DAYS = 30;
  function dayNumber(d) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(d || '')); return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) / 86400000 : NaN; }
  /** The status words of a price line: 'needs a price' or 'priced', and 'changed' when its price was set in the last 30 days. today: YYYY-MM-DD. */
  function priceStatuses(p, today) {
    var out = [priceStatus(p)], a = dayNumber(p && p.at), t = dayNumber(today);
    if (isFinite(a) && isFinite(t) && t - a >= 0 && t - a < RECENT_DAYS) out.push('changed');
    return out;
  }
  function lineDivision(p) { var d = String((p && p.code) || '').replace(/[^0-9]/g, ''); if (!d) return ''; if (d.length === 1) d = '0' + d; return d.slice(0, 2); }
  var PRICE_FACETS = ['division', 'unit', 'supplier', 'status'];
  function facetOf(p, facet, today) { return facet === 'status' ? priceStatuses(p, today) : [facet === 'division' ? lineDivision(p) : facet === 'unit' ? String(p.unit || '').trim().toUpperCase() : String(p.sup || '').trim()]; }
  /** For each filter, its values with how many lines carry each: { division: [[value, count]], unit, supplier, status }, values in order, the blank one last. */
  function priceFacets(lines, today) {
    var out = {};
    PRICE_FACETS.forEach(function (f) { var n = {}; (lines || []).forEach(function (p) { if (!p || p.gone) return; facetOf(p, f, today).forEach(function (v) { n[v] = (n[v] || 0) + 1; }); });
      out[f] = Object.keys(n).sort(function (a, b) { return (a === '') - (b === '') || (a < b ? -1 : a > b ? 1 : 0); }).map(function (v) { return [v, n[v]]; }); });
    return out;
  }
  /** The lines a view leaves, by index. view: { q, facets: { division: [values], ... } }. Every word of q must be found in the code, description or supplier; a line must match one value of every filter that has any. */
  function priceFilter(lines, view, today) {
    view = view || {}; var words = String(view.q || '').toLowerCase().split(/\s+/).filter(Boolean), fs = view.facets || {}, out = [];
    (lines || []).forEach(function (p, i) {
      if (!p) return;
      for (var k = 0; k < PRICE_FACETS.length; k++) { var want = fs[PRICE_FACETS[k]]; if (want && want.length) { var have = facetOf(p, PRICE_FACETS[k], today); if (!have.some(function (v) { return want.indexOf(v) >= 0; })) return; } }
      var hay = (String(p.code || '') + ' ' + String(p.desc || '') + ' ' + String(p.unit || '') + ' ' + String(p.sup || '')).toLowerCase(); if (words.some(function (w) { return hay.indexOf(w) < 0; })) return;
      out.push(i);
    });
    return out;
  }
  /** The views every library starts with. A person's own views are kept beside them. */
  var LIBRARY_VIEWS = [{ id: 'all', name: 'All lines', q: '', facets: {} }, { id: 'needs', name: 'Needs a price', q: '', facets: { status: ['needs a price'] } }, { id: 'changed', name: 'Changed in the last 30 days', q: '', facets: { status: ['changed'] } }];
  /** A saved view made safe to keep: a name, a search and the filter values, and nothing else. Null when it has no name. */
  function libraryView(v) {
    if (!v || typeof v.name !== 'string' || !v.name.trim()) return null;
    var out = { name: v.name.replace(/\s+/g, ' ').trim().slice(0, 40), q: String(v.q || '').slice(0, 80), facets: {} };
    PRICE_FACETS.forEach(function (f) { var a = v.facets && v.facets[f]; if (Array.isArray(a) && a.length) out.facets[f] = a.filter(function (x) { return typeof x === 'string'; }).slice(0, 40); if (out.facets[f] && !out.facets[f].length) delete out.facets[f]; });
    return out;
  }
  /** What a change to a price line reaches: the job's items priced from it, the saved assemblies and the kept items that use it. */
  function priceImpact(p, conditions, assemblies, kept) {
    var key = priceKey(p), uses = function (c) { return !!(c && ((c.priceFrom && c.priceFrom.key === key) || (c.parts || []).some(function (q) { return q && q.priceFrom && q.priceFrom.key === key; }))); }, names = function (a) { return (a || []).filter(uses).map(function (c) { return String(c.name || ''); }); };
    return { items: names(conditions), assemblies: names(assemblies), kept: names(kept) };
  }
  function impactWords(im) {
    var bit = function (n, one, many) { return n ? n + ' ' + (n === 1 ? one : many) : ''; }, parts = [bit(im.items.length, 'item on this job', 'items on this job'), bit(im.assemblies.length, 'saved assembly', 'saved assemblies'), bit(im.kept.length, 'kept item', 'kept items')].filter(Boolean);
    return parts.length ? 'used by ' + parts.join(', ') : 'not used yet';
  }
  /** A production rate said both ways: 0.025 hr per SF is 40 SF per hour. '' when there is no rate. */
  function productivityBoth(hoursPerUnit, unit) {
    var hpu = +hoursPerUnit; if (!(hpu > 0) || !isFinite(hpu)) return '';
    var f = function (n) { return n >= 100 ? String(Math.round(n)) : n >= 1 ? String(Math.round(n * 100) / 100) : String(+n.toPrecision(3)); }, u = String(unit || 'unit');
    return f(hpu) + ' hr per ' + u + ' = ' + f(1 / hpu) + ' ' + u + ' per hour';
  }
  /** A margin (share of the price) as the markup on cost that gives it, and back. Percentages; null when there is none. */
  function marginToMarkup(pct) { var m = +pct / 100; return isFinite(m) && m < 1 && m > -1 ? Math.round(m / (1 - m) * 10000) / 100 : null; }
  function markupToMargin(pct) { var k = +pct / 100; return isFinite(k) && k > -1 ? Math.round(k / (1 + k) * 10000) / 100 : null; }
  /* ---------- a bid that has gone out: the estimate as sent is kept, and the takeoff never rewrites it on its own ---------- */
  var BID_STATUSES = [['working', 'Being priced'], ['sent', 'Sent'], ['won', 'Won'], ['lost', 'Lost']];
  /** Has this bid gone out? Then its sent figure stands until a person says otherwise. */
  function bidLocked(bid) { return !!(bid && bid.sent && (bid.status === 'sent' || bid.status === 'won' || bid.status === 'lost')); }
  /** The estimate as it stands, to keep when a bid goes out. lines: the priced lines. total: the bid total a person saw. extras: [{ name, total }] alternates, allowances and the like. */
  function bidSnapshot(lines, total, at, extras, markups) {
    var r2 = function (v) { return Math.round((+v || 0) * 100) / 100; };
    return { at: String(at || ''), total: r2(total), lines: (lines || []).filter(function (l) { return l && (l.qty || l.total); }).map(function (l) { var o = { id: l.id, name: String(l.name || ''), unit: l.unit || '', qty: r2(l.qty), total: r2(l.total) }; if (l.code) o.code = String(l.code).slice(0, 20); if (l.material != null || l.labour != null) { o.mat = r2(l.material); o.lab = r2(l.labour); } else if (l.mat != null || l.lab != null) { o.mat = r2(l.mat); o.lab = r2(l.lab); } if (l.alt) o.alt = l.alt; return o; }),
      markups: markups ? { taxPct: +markups.taxPct || 0, overheadPct: +markups.overheadPct || 0, profitPct: +markups.profitPct || 0, profitMode: markups.profitMode === 'margin' ? 'margin' : 'markup' } : null,
      extras: (extras || []).filter(function (x) { return x && x.total; }).map(function (x) { return { name: String(x.name || ''), total: r2(x.total) }; }) };
  }
  /** What the takeoff would now make of a bid that went out: { before, after, delta, moved: [{ name, unit, was, now, what }], same }. A line is matched by its item; cents apart is the same. */
  function bidDrift(snap, lines, total, extras) {
    var now = bidSnapshot(lines, total, '', extras), by = {}, seen = {}, moved = [], same = 0, near = function (a, b) { return Math.abs((+a || 0) - (+b || 0)) < 0.005; };
    (snap.lines || []).forEach(function (l) { by[l.id] = l; });
    now.lines.forEach(function (l) { var o = by[l.id]; seen[l.id] = 1; if (!o) moved.push({ name: l.name, unit: l.unit, was: null, now: { qty: l.qty, total: l.total }, what: 'new' }); else if (!near(o.qty, l.qty) || !(near(o.total, l.total) || (o.adj && Math.abs(o.total - l.total) <= Math.max(0.05, Math.abs(l.total) * 0.00002)))) moved.push({ name: l.name, unit: l.unit, was: { qty: o.qty, total: o.total }, now: { qty: l.qty, total: l.total }, what: near(o.qty, l.qty) ? 'repriced' : 'remeasured' }); else same++; });
    (snap.lines || []).forEach(function (l) { if (!seen[l.id]) moved.push({ name: l.name, unit: l.unit, was: { qty: l.qty, total: l.total }, now: null, what: 'gone' }); });
    var ex = {}; (snap.extras || []).forEach(function (x) { ex[x.name] = x.total; }); var exSeen = {};
    now.extras.forEach(function (x) { exSeen[x.name] = 1; if (!(x.name in ex)) moved.push({ name: x.name, unit: '', was: null, now: { qty: 0, total: x.total }, what: 'new' }); else if (!near(ex[x.name], x.total)) moved.push({ name: x.name, unit: '', was: { qty: 0, total: ex[x.name] }, now: { qty: 0, total: x.total }, what: 'repriced' }); });
    (snap.extras || []).forEach(function (x) { if (!exSeen[x.name]) moved.push({ name: x.name, unit: '', was: { qty: 0, total: x.total }, now: null, what: 'gone' }); });
    return { before: snap.total, after: now.total, delta: Math.round((now.total - snap.total) * 100) / 100, moved: moved, same: same };
  }
  /** How far off a bid date is, in words. Dates are YYYY-MM-DD; '' when there is none. */
  function bidDue(due, today) {
    var d = dayNumber(due), t = dayNumber(today); if (!isFinite(d) || !isFinite(t)) return '';
    var n = Math.round(d - t); return n === 0 ? 'due today' : n === 1 ? 'due tomorrow' : n > 1 ? 'due in ' + n + ' days' : n === -1 ? 'a day overdue' : (-n) + ' days overdue';
  }
  /* ---------- after the award: change orders against the contract, and purchase orders to suppliers ---------- */
  var CO_STATUSES = [['draft', 'Draft'], ['submitted', 'Submitted'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['void', 'Void']];
  var CO_CATS = [['material', 'Material'], ['labour', 'Labour'], ['equipment', 'Equipment'], ['subcontract', 'Subcontract']];
  function cents(v) { return Math.round((+v || 0) * 100) / 100; }
  /**
   * A change order's money. co: { lines: [{ qty, unitCost, cat, taxable }], markups: { taxPct, overheadPct, profitPct,
   * profitMode }, credit: 'carry' or 'net' }. Tax is taken on the taxable lines, overhead on cost, profit on cost plus
   * overhead, as the bid was priced. With credit 'net', a change that nets to a decrease is given back at cost, with no
   * overhead or profit on it. A line with no quantity or no unit cost is counted as unpriced and adds nothing.
   */
  function changeOrderTotals(co) {
    var m = (co && co.markups) || {}, direct = 0, taxable = 0, by = { material: 0, labour: 0, equipment: 0, subcontract: 0 }, unpriced = 0;
    ((co && co.lines) || []).forEach(function (l) {
      if (!l || l.unitCost == null || l.unitCost === '' || !isFinite(+l.unitCost) || !isFinite(+l.qty) || !+l.qty) { if (l) unpriced++; return; }
      var ext = (+l.qty) * (+l.unitCost); direct += ext; if (l.taxable) taxable += ext; by[by[l.cat] != null ? l.cat : 'material'] += ext;
    });
    var tax = taxable * (+m.taxPct || 0) / 100, cost = direct + tax, atNet = !!(co && co.credit === 'net' && cost < 0), pp = +m.profitPct || 0;
    var overhead = atNet ? 0 : cost * (+m.overheadPct || 0) / 100, profit = atNet ? 0 : m.profitMode === 'margin' ? (pp < 100 ? (cost + overhead) * pp / (100 - pp) : 0) : (cost + overhead) * pp / 100;
    Object.keys(by).forEach(function (k) { by[k] = cents(by[k]); });
    return { direct: cents(direct), byCat: by, tax: cents(tax), overhead: cents(overhead), profit: cents(profit), total: cents(cost + overhead + profit), unpriced: unpriced, atNet: atNet };
  }
  /** The contract as it stands: the award (the bid as sent unless an award amount is recorded), the approved changes, what is still waiting on an answer, and the days added. */
  function contractSum(bid) {
    var orders = (bid && bid.orders) || [], sent = bid && bid.sent, original = bid && bid.award != null && isFinite(+bid.award) ? cents(bid.award) : sent ? cents(sent.total) : null, approved = 0, pending = 0, days = 0;
    orders.forEach(function (o) { var t = changeOrderTotals(o).total; if (o.status === 'approved') { approved += t; days += Math.round(+o.days || 0); } else if (o.status === 'submitted') pending += t; });
    return { original: original, fromBid: !(bid && bid.award != null && isFinite(+bid.award)), approved: cents(approved), pending: cents(pending), contract: original == null ? null : cents(original + approved), days: days };
  }
  /** One order's place in the contract, as the standard change order form sets it out: the original sum, the changes approved before it, this change, the new sum, the days. */
  function changeFigures(bid, id) {
    var orders = (bid && bid.orders) || [], c = contractSum(bid), prior = 0, change = 0, days = null, found = false;
    orders.forEach(function (o) { if (o.id === id) { found = true; change = changeOrderTotals(o).total; days = o.days == null || o.days === '' ? null : Math.round(+o.days || 0); } else if (!found && o.status === 'approved') prior += changeOrderTotals(o).total; });
    return { original: c.original, prior: cents(prior), change: cents(change), newSum: c.original == null ? null : cents(c.original + prior + change), days: days };
  }
  function nextNumber(list, prefix) { var n = 0; (list || []).forEach(function (o) { var m = new RegExp('^' + prefix + '-(\\d+)$').exec(String(o && o.id)); if (m) n = Math.max(n, +m[1]); }); return prefix + '-' + (n + 1); }
  /** The quantity of each item already carried by change orders that are approved or waiting on an answer. */
  function changedQty(orders) {
    var q = {};
    (orders || []).forEach(function (o) { if (o.status !== 'approved' && o.status !== 'submitted') return; var seen = {}; (o.lines || []).forEach(function (l) { var id = l && l.origin && l.origin.id; if (!id || seen[id]) return; seen[id] = 1; q[id] = (q[id] || 0) + (+l.qty || 0); }); });
    return q;
  }
  /**
   * The lines of a change order for what the takeoff has moved since the bid went out. A changed quantity is priced at
   * the bid's own unit prices (material and labour apart, the rate marked frozen), less what change orders already
   * carry. A new item has no bid price: its unit cost is left for a person, with the takeoff's price now beside it.
   * snap: the bid as sent. lines: the priced lines now. orders: the bid's change orders.
   */
  function changeOrderFromTakeoff(snap, lines, orders) {
    var out = [], carried = changedQty(orders), now = {}, r4 = function (v) { return Math.round(v * 10000) / 10000; };
    (lines || []).forEach(function (l) { if (l && !l.alt) now[l.id] = l; });
    var pair = function (name, unit, d, matRate, labRate, id, frozen, hint) {
      var mk = function (cat, rate, h) { var o = { desc: name, cat: cat, code: '', qty: cents(d), unit: unit, unitCost: frozen ? r4(rate) : null, taxable: cat === 'material', origin: { id: id } }; if (frozen) o.frozen = true; else o.now = r4(h); return o; };
      if (frozen ? matRate : hint[0]) out.push(mk('material', matRate, hint && hint[0])); if (frozen ? labRate : hint[1]) out.push(mk('labour', labRate, hint && hint[1]));
      if (!out.length || out[out.length - 1].origin.id !== id) out.push(mk('material', matRate || 0, hint && hint[0] || 0));
    };
    ((snap && snap.lines) || []).forEach(function (s) {
      if (s.alt || !(+s.qty)) return; var n = now[s.id], d = (n ? +n.qty || 0 : 0) - s.qty - (carried[s.id] || 0); if (Math.abs(d) < 0.005) return;
      var split = s.mat != null || s.lab != null; pair(s.name + (n && +n.qty ? '' : ' (taken out)'), s.unit, d, split ? (+s.mat || 0) / s.qty : s.total / s.qty, split ? (+s.lab || 0) / s.qty : 0, s.id, true);
    });
    var had = {}; ((snap && snap.lines) || []).forEach(function (s) { had[s.id] = 1; });
    (lines || []).forEach(function (l) {
      if (!l || l.alt || had[l.id] || !(+l.qty)) return; var d = l.qty - (carried[l.id] || 0); if (Math.abs(d) < 0.005) return;
      pair(l.name + ' (new)', l.unit, d, 0, 0, l.id, false, [(+l.material || 0) / l.qty, (+l.labour || 0) / l.qty]);
    });
    return out;
  }
  /** The bid as sent with its approved changes laid on: what the takeoff is held against once changes are agreed. */
  function bidWithApproved(snap, orders) {
    var add = {}, money = {}, extra = 0;
    (orders || []).forEach(function (o) { if (o.status !== 'approved') return; var seen = {}; extra += changeOrderTotals(o).total;
      (o.lines || []).forEach(function (l) { var id = l && l.origin && l.origin.id; if (!id) return; if (!seen[id]) { seen[id] = 1; add[id] = (add[id] || 0) + (+l.qty || 0); } if (l.unitCost != null && isFinite(+l.unitCost)) money[id] = (money[id] || 0) + (+l.qty || 0) * (+l.unitCost); }); });
    var lines = (snap.lines || []).map(function (s) { var o = JSON.parse(JSON.stringify(s)); if (add[s.id] != null) { o.qty = cents(s.qty + add[s.id]); o.total = cents(s.total + (money[s.id] || 0)); o.adj = true; delete add[s.id]; } return o; }).filter(function (s) { return Math.abs(s.qty) >= 0.005 || Math.abs(s.total) >= 0.005; });
    (orders || []).forEach(function (o) { if (o.status !== 'approved') return; (o.lines || []).forEach(function (l) { var id = l && l.origin && l.origin.id; if (!id || add[id] == null) return; lines.push({ id: id, name: String(l.desc || '').replace(/ \(new\)$/, ''), unit: l.unit || '', qty: cents(add[id]), total: cents(money[id] || 0), adj: true }); delete add[id]; }); });
    return { at: snap.at, total: cents(snap.total + extra), lines: lines, extras: snap.extras || [], markups: snap.markups || null };
  }
  var PO_STATUSES = [['draft', 'Draft'], ['sent', 'Sent'], ['confirmed', 'Vendor confirmed'], ['part', 'Partly received'], ['received', 'Received'], ['cancelled', 'Cancelled']];
  function poOpen(po) { return !!po && po.status !== 'received' && po.status !== 'cancelled'; }
  /**
   * What the job buys, by supplier. Each item's material, or its parts where it has them, goes to the supplier of the
   * price line it was priced from; what has no supplier is grouped last under ''. book: the price list.
   * Returns [{ vendor, rows: [{ name, unit, qty, unitCost, cost }], total }].
   */
  function buyByVendor(conditions, lines, book) {
    var sup = {}, g = {}; (book || []).forEach(function (p) { if (p && p.sup) sup[priceKey(p)] = String(p.sup).trim(); });
    buyList(conditions, lines, function (name, unit, qty, cost, c, pi) {
      var from = c ? (pi >= 0 ? (c.parts[pi] || {}).priceFrom : c.priceFrom) : null, v = (c && pi < 0 && c.sup) || (from && sup[from.key]) || '';
      var rows = g[v] = g[v] || {}, k = name + '|' + unit, r = rows[k] = rows[k] || { name: name, unit: unit, qty: 0, cost: 0 }; r.qty += qty; r.cost += cost;
    });
    return Object.keys(g).sort(function (a, b) { return (a === '') - (b === '') || (a < b ? -1 : a > b ? 1 : 0); }).map(function (v) {
      var rows = Object.keys(g[v]).sort().map(function (k) { var r = g[v][k]; return { name: r.name, unit: r.unit, qty: cents(r.qty), unitCost: r.qty ? Math.round(r.cost / r.qty * 10000) / 10000 : 0, cost: cents(r.cost) }; }).filter(function (r) { return r.qty > 0; });
      return { vendor: v, rows: rows, total: cents(rows.reduce(function (t, r) { return t + r.cost; }, 0)) };
    }).filter(function (x) { return x.rows.length; });
  }
  /** A draft purchase order for each supplier that has none open. Returns { made: [orders], skipped: [vendors with an open order], unassigned: rows with no supplier }. */
  function poDrafts(groups, existing, at) {
    var made = [], skipped = [], unassigned = 0, all = (existing || []).slice();
    (groups || []).forEach(function (grp) {
      if (!grp.vendor) { unassigned += grp.rows.length; return; }
      if (all.some(function (po) { return poOpen(po) && String(po.vendor).toLowerCase() === grp.vendor.toLowerCase(); })) { skipped.push(grp.vendor); return; }
      var po = { id: nextNumber(all, 'PO'), vendor: grp.vendor, status: 'draft', at: String(at || ''), requiredBy: '', shipTo: '', notes: '', lines: grp.rows.map(function (r) { return { desc: r.name, qty: r.qty, unit: r.unit, unitCost: r.unitCost }; }) };
      made.push(po); all.push(po);
    });
    return { made: made, skipped: skipped, unassigned: unassigned };
  }
  function poTotal(po) { return cents(((po && po.lines) || []).reduce(function (t, l) { return t + (isFinite(+l.qty) && isFinite(+l.unitCost) ? (+l.qty) * (+l.unitCost) : 0); }, 0)); }
  /** The statuses an order may move to from where it stands. A received or cancelled order stays as it is. */
  function poNext(status) { return status === 'draft' ? ['sent', 'cancelled'] : status === 'sent' ? ['confirmed', 'part', 'received', 'cancelled'] : status === 'confirmed' ? ['part', 'received', 'cancelled'] : status === 'part' ? ['received', 'cancelled'] : []; }
  function coNext(status) { return status === 'draft' ? ['submitted', 'void'] : status === 'submitted' ? ['approved', 'rejected', 'draft', 'void'] : status === 'approved' ? ['void'] : status === 'rejected' ? ['draft', 'void'] : []; }
  /** The buy list by supplier as rows for a CSV file. */
  function buyCsvRows(groups) {
    var rows = [['Supplier', 'Item', 'Quantity', 'Unit', 'Unit cost', 'Cost']];
    (groups || []).forEach(function (g) { g.rows.forEach(function (r) { rows.push([g.vendor || 'No supplier', r.name, r.qty, r.unit, r.unitCost, r.cost]); }); rows.push([g.vendor || 'No supplier', 'Total', '', '', '', g.total]); });
    return rows;
  }
  /** A bid as a project holds it, made safe to use: a project file can hold anything. Only what is sound is kept. */
  function bidClean(raw) {
    var b = raw && typeof raw === 'object' ? raw : {}, str = function (v, n) { return String(v == null ? '' : v).slice(0, n); }, day = function (v) { return /^\d{4}-\d{2}-\d{2}$/.test(String(v || '')) ? String(v) : ''; }, arr = function (v) { return Array.isArray(v) ? v.filter(function (x) { return x && typeof x === 'object'; }) : []; };
    var numOrNull = function (v) { return v == null || v === '' || !isFinite(+v) ? null : +v; }, mk = function (m) { return m && typeof m === 'object' ? { taxPct: +m.taxPct || 0, overheadPct: +m.overheadPct || 0, profitPct: +m.profitPct || 0, profitMode: m.profitMode === 'margin' ? 'margin' : 'markup' } : null; };
    var sent = b.sent && typeof b.sent === 'object' && isFinite(+b.sent.total) && Array.isArray(b.sent.lines) ? { at: str(b.sent.at, 10), total: +b.sent.total, lines: arr(b.sent.lines).slice(0, 5000), extras: arr(b.sent.extras).slice(0, 200), markups: mk(b.sent.markups) } : null;
    var okIn = function (list, v, d) { return list.some(function (x) { return x[0] === v; }) ? v : d; };
    var orders = arr(b.orders).slice(0, 300).map(function (o, i) { return { id: /^CO-\d+$/.test(String(o.id)) ? String(o.id) : 'CO-' + (i + 1), status: okIn(CO_STATUSES, o.status, 'draft'), title: str(o.title, 120), desc: str(o.desc, 2000), at: day(o.at), days: numOrNull(o.days) == null ? null : Math.round(+o.days), credit: o.credit === 'net' ? 'net' : 'carry', markups: mk(o.markups) || { taxPct: 0, overheadPct: 0, profitPct: 0, profitMode: 'markup' },
      lines: arr(o.lines).slice(0, 500).map(function (l) { var x = { desc: str(l.desc, 200), cat: okIn(CO_CATS, l.cat, 'material'), code: str(l.code, 20), qty: +l.qty || 0, unit: str(l.unit, 12), unitCost: numOrNull(l.unitCost), taxable: !!l.taxable }; if (l.origin && typeof l.origin === 'object' && l.origin.id != null) x.origin = { id: str(l.origin.id, 60) }; if (l.frozen) x.frozen = true; if (numOrNull(l.now) != null) x.now = +l.now; if (Array.isArray(l.sheets) && l.sheets.length) x.sheets = l.sheets.filter(function (q) { return typeof q === 'string' && q; }).map(function (q) { return q.slice(0, 40); }).slice(0, 8); return x; }) }; });
    var pos = arr(b.pos).slice(0, 300).map(function (o, i) { return { id: /^PO-\d+$/.test(String(o.id)) ? String(o.id) : 'PO-' + (i + 1), status: okIn(PO_STATUSES, o.status, 'draft'), vendor: str(o.vendor, 80), at: day(o.at), requiredBy: day(o.requiredBy), shipTo: str(o.shipTo, 200), notes: str(o.notes, 2000),
      lines: arr(o.lines).slice(0, 500).map(function (l) { return { desc: str(l.desc, 200), qty: +l.qty || 0, unit: str(l.unit, 12), unitCost: numOrNull(l.unitCost) == null ? 0 : +l.unitCost }; }) }; });
    return { status: okIn(BID_STATUSES, b.status, 'working'), due: day(b.due), sent: sent, award: numOrNull(b.award), orders: orders, pos: pos, jobId: /^[A-Za-z0-9_-]{4,40}$/.test(String(b.jobId || '')) ? String(b.jobId) : '',
      acks: { unpriced: (b.acks && Array.isArray(b.acks.unpriced) ? b.acks.unpriced : []).filter(function (q) { return typeof q === 'string' && q; }).map(function (q) { return q.slice(0, 60); }).slice(0, 500) },
      result: b.result && typeof b.result === 'object' && (String(b.result.reason || '').trim() || numOrNull(b.result.winner) != null) ? { reason: str(b.result.reason, 200).trim(), winner: numOrNull(b.result.winner), at: day(b.result.at) } : null,
      sentOver: b.sentOver && typeof b.sentOver === 'object' && String(b.sentOver.reason || '').trim() ? { reason: str(b.sentOver.reason, 300).trim(), open: (Array.isArray(b.sentOver.open) ? b.sentOver.open : []).filter(function (q) { return typeof q === 'string'; }).map(function (q) { return q.slice(0, 120); }).slice(0, 12), at: day(b.sentOver.at) } : null,
      history: (Array.isArray(b.history) ? b.history : []).filter(function (x) { return x && isFinite(+x.total); }).map(function (x) { return { at: str(x.at, 10), total: +x.total, note: str(x.note, 40) }; }).slice(-20) };
  }
  /* ---------- the bid's figure in one place, and the board of every job's bid ---------- */
  /** The estimate as a bid: the base lines and their total with allowances and priced addenda, and the extras named. office: the project's bid office settings. */
  function bidFigureOf(lines, markups, office) {
    var pb = priceBid(lines || [], markups || {}), o = office || {}, extras = [], al = 0, ad = 0;
    (o.allowances || []).forEach(function (a) { if (a && String(a.name || '').trim() && +a.amount) { extras.push({ name: 'Allowance: ' + a.name, total: +a.amount }); al += +a.amount; } });
    (o.addenda || []).forEach(function (r) { if (r && String(r.no || '').trim() && r.priced) ad += +r.impact || 0; }); if (ad) extras.push({ name: 'Addenda, as priced', total: ad });
    pb.alternates.forEach(function (a) { extras.push({ name: 'Alternate: ' + a.name, total: a.totals.total }); });
    return { lines: (lines || []).filter(function (l) { return !l.alt; }), total: pb.base.total + al + ad, extras: extras };
  }
  /** A job as the board keeps it: its name, where its bid stands, the bid date, and what it is worth (the contract once won, the bid once sent, else the estimate as it stands). */
  function jobCard(id, name, bid, figure, today) {
    var b = bidClean(bid), c = contractSum(b), value = b.status === 'won' && c.contract != null ? c.contract : b.sent ? b.sent.total : +figure || 0;
    var card = { id: String(id || '').slice(0, 40), name: String(name || 'Untitled job').slice(0, 120), status: b.status, due: b.due, value: cents(value), seen: String(today || '').slice(0, 10) };
    if (b.status === 'lost' && b.result && b.result.reason) card.why = b.result.reason; return card;
  }
  /** The register with this job's card put in, newest last, held to 400 jobs. A card with the same id is replaced. */
  function boardPut(cards, card) {
    var out = (Array.isArray(cards) ? cards : []).filter(function (c) { return c && typeof c === 'object' && c.id && c.id !== card.id; }); if (card.id) out.push(card);
    return out.slice(-400);
  }
  /**
   * The board: every job by where its bid stands, each stage sorted by bid date, soonest first and no date last.
   * Returns { stages: { working, sent, won, lost }, open, dueThisWeek, overdue, pipeline, unpriced, winRate, decided }.
   * Open bids are those being priced or sent. Due this week counts bids being priced that are due today to seven days
   * out; overdue, bids being priced past their date. The pipeline is the worth of the open bids; one with no figure
   * yet is counted as unpriced. The win rate is won over won and lost, or null with none decided.
   */
  function bidBoard(cards, today) {
    var st = { working: [], sent: [], won: [], lost: [] }, t = dayNumber(today), out = { stages: st, open: 0, dueThisWeek: 0, overdue: 0, pipeline: 0, unpriced: 0, winRate: null, decided: 0 };
    (Array.isArray(cards) ? cards : []).forEach(function (c) {
      if (!c || typeof c !== 'object' || !st[c.status]) return;
      var d = dayNumber(c.due), card = { id: String(c.id || ''), name: String(c.name || 'Untitled job'), status: c.status, due: isFinite(d) ? c.due : '', value: +c.value || 0, seen: String(c.seen || '') };
      card.dueWords = card.status === 'working' ? bidDue(card.due, today) : ''; if (c.why) card.why = String(c.why).slice(0, 200); st[c.status].push(card);
      if (c.status === 'working' || c.status === 'sent') { out.open++; if (card.value > 0) out.pipeline += card.value; else out.unpriced++; }
      if (c.status === 'working' && isFinite(d) && isFinite(t)) { if (d < t) out.overdue++; else if (d - t <= 7) out.dueThisWeek++; }
    });
    Object.keys(st).forEach(function (k) { st[k].sort(function (a, b) { var x = dayNumber(a.due), y = dayNumber(b.due); return (isFinite(x) ? 0 : 1) - (isFinite(y) ? 0 : 1) || (isFinite(x) && isFinite(y) ? x - y : 0) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0); }); });
    out.decided = st.won.length + st.lost.length; out.winRate = out.decided ? Math.round(st.won.length / out.decided * 1000) / 1000 : null; out.pipeline = cents(out.pipeline);
    return out;
  }
  /* ---------- before a bid goes out: what must be fixed and what to look at; the bid's result; the budget for accounting ---------- */
  /**
   * The one check a bid passes before it goes to a client. inp: { lines (the priced lines), pending (measurements
   * waiting for approval), unscaled: [labels of sheets with measurements and no scale], addenda: [{ no, priced, ack }],
   * due, today, status, header: { company, client }, moved: lines differing from a bid already sent }.
   * Returns { state: 'ready' | 'warn' | 'block', headline, items: [{ key, severity: 'block' | 'warn', label, detail, fix }] }.
   * fix names where it is put right: takeoff, estimate, scale, office, proposal, bid.
   */
  function bidReadiness(inp) {
    inp = inp || {}; var items = [], add = function (key, severity, label, detail, fix) { items.push({ key: key, severity: severity, label: label, detail: detail || '', fix: fix }); };
    var some = function (a, n) { return a.slice(0, n).join(', ') + (a.length > n ? ' and ' + (a.length - n) + ' more' : ''); }, pl = function (n, one, many) { return n + ' ' + (n === 1 ? one : many); };
    var base = (inp.lines || []).filter(function (l) { return l && !l.alt; }), measured = base.filter(function (l) { return +l.qty > 0; });
    if (!measured.length) add('empty', 'block', 'Nothing is measured and priced yet', 'An approved measurement on an item with a price makes a line of the estimate.', 'takeoff');
    var unpriced = measured.filter(function (l) { return !(+l.total > 0); });
    // measured for reference and left out of the bid on purpose: a person may say so, for exactly these items
    var ackIds = (inp.ack && Array.isArray(inp.ack.unpriced) ? inp.ack.unpriced : []).map(String), acked = unpriced.length > 0 && unpriced.every(function (l) { return ackIds.indexOf(String(l.id)) >= 0; });
    if (unpriced.length) { add('unpriced', acked ? 'warn' : 'block', pl(unpriced.length, 'measured item has no price', 'measured items have no price') + (acked ? ', acknowledged as not in this bid' : ''), some(unpriced.map(function (l) { return String(l.name); }), 6), 'estimate'); items[items.length - 1].ids = unpriced.map(function (l) { return String(l.id); }); if (!acked) items[items.length - 1].canAck = true; }
    var un = (inp.unscaled || []).filter(Boolean);
    if (un.length) add('noscale', 'block', 'Measurements on ' + pl(un.length, 'sheet', 'sheets') + ' with no scale', 'Their quantities are not in the estimate: ' + some(un, 6) + '.', 'scale');
    if (+inp.moved > 0) add('moved', 'block', 'The takeoff has moved since the bid went out', pl(+inp.moved, 'line differs', 'lines differ') + ' from the figure sent. A new client copy would not match it: price the difference as a change order, or replace the bid.', 'bid');
    var recs = (inp.addenda || []).filter(function (r) { return r && String(r.no || '').trim(); }), nos = recs.map(function (r) { return String(r.no).trim(); }), seen = {}, twice = [];
    nos.forEach(function (n) { var k = n.toLowerCase(); if (seen[k] && twice.indexOf(n) < 0) twice.push(n); seen[k] = 1; });
    var ints = nos.filter(function (n) { return /^\d+$/.test(n); }).map(Number), missing = [];
    if (ints.length && ints.length === nos.length) { var top = Math.max.apply(null, ints); for (var k = 1; k <= top && missing.length < 20; k++) if (ints.indexOf(k) < 0) missing.push(String(k)); }
    if (twice.length || missing.length) add('addenda_numbering', 'block', twice.length ? 'An addendum number is recorded twice' : pl(missing.length, 'addendum is not recorded', 'addenda are not recorded'), (twice.length ? 'Recorded twice: ' + some(twice, 6) + '. ' : '') + (missing.length ? 'Missing from the run of numbers: ' + some(missing, 8) + '.' : ''), 'office');
    var noAck = recs.filter(function (r) { return !r.ack; }).map(function (r) { return String(r.no).trim(); });
    if (noAck.length) add('addenda_ack', 'block', pl(noAck.length, 'addendum is not acknowledged on the bid', 'addenda are not acknowledged on the bid'), 'Addendum ' + some(noAck, 8) + '.', 'office');
    var noPrice = recs.filter(function (r) { return !r.priced; }).map(function (r) { return String(r.no).trim(); });
    if (noPrice.length) add('addenda_unpriced', 'warn', pl(noPrice.length, 'addendum is not marked priced', 'addenda are not marked priced'), 'Addendum ' + some(noPrice, 8) + '. Mark each priced, or priced at no cost.', 'office');
    if (+inp.pending > 0) add('pending', 'warn', pl(+inp.pending, 'measurement is waiting for approval', 'measurements are waiting for approval'), 'A pending measurement is not in the estimate until a person approves it.', 'takeoff');
    var noLab = measured.filter(function (l) { return +l.total > 0 && +l.material > 0 && !(+l.labour > 0); });
    if (noLab.length) add('nolabour', 'warn', pl(noLab.length, 'item is priced with no labour', 'items are priced with no labour'), some(noLab.map(function (l) { return String(l.name); }), 6), 'estimate');
    var hd = inp.header || {}, blank = []; if (!String(hd.company || '').trim()) blank.push('your company'); if (!String(hd.client || '').trim()) blank.push('the client');
    if (blank.length) add('header', 'warn', 'The proposal prints with no name for ' + blank.join(' or for '), 'Fill the proposal\'s header before it is written.', 'proposal');
    if (!inp.status || inp.status === 'working') { var dw = bidDue(inp.due, inp.today); if (!inp.due) add('due', 'warn', 'No bid date is set', 'A bid date puts the job on the board in date order.', 'bid'); else if (/overdue/.test(dw)) add('due', 'warn', 'The bid date has passed', dw + ' (' + inp.due + ').', 'bid'); }
    var blockers = items.filter(function (i) { return i.severity === 'block'; }), warns = items.filter(function (i) { return i.severity === 'warn'; });
    return { state: blockers.length ? 'block' : warns.length ? 'warn' : 'ready', items: items, blockers: blockers.length, warnings: warns.length,
      headline: blockers.length ? pl(blockers.length, 'thing', 'things') + ' must be fixed before this goes to a client' : warns.length ? 'Ready for the client, ' + pl(warns.length, 'thing', 'things') + ' to check first' : 'Every check passes.' };
  }
  /** Why a bid was lost, as typed: '' when it says something, else what to tell the person. */
  function lostReasonProblem(text) { return String(text == null ? '' : text).replace(/[^A-Za-z0-9]/g, '').length >= 3 ? '' : 'Say why the bid was lost: the board shows it.'; }
  /** A reason typed for going ahead past open items: long enough to mean something. */
  function overrideProblem(text) { return String(text == null ? '' : text).trim().length >= 10 ? '' : 'Give the reason in a few words, ten letters at least: it is kept with the bid.'; }
  /** Mappings typed one to a line, "09 65 00 = 5010". Returns { map (keys lower-cased), problems: [the lines that do not read] }. */
  function parseMappings(text) {
    var map = {}, problems = [];
    String(text == null ? '' : text).split(/\r?\n/).forEach(function (ln) { var t = ln.trim(); if (!t || t.charAt(0) === '#') return; var i = t.indexOf('='), k = i > 0 ? t.slice(0, i).replace(/\s+/g, ' ').trim().toLowerCase() : '', v = i > 0 ? t.slice(i + 1).trim() : ''; if (!k || !v) { problems.push(t.slice(0, 60)); return; } map[k] = v.slice(0, 40); });
    return { map: map, problems: problems };
  }
  /** The account for a cost code: the code's own line, else its division's ("09"), else ''. */
  function accountFor(code, map) {
    var c = String(code || '').replace(/\s+/g, ' ').trim().toLowerCase(); if (!c || !map) return '';
    if (map[c]) return map[c]; var d = c.replace(/[^0-9]/g, '').slice(0, 2); return d.length === 2 && map[d] ? map[d] : '';
  }
  /**
   * The job's budget for accounting: the bid as sent plus the approved change orders, a row for each line's material
   * and labour, the allowances, and what tax, overhead and profit come to, so the rows add up to the contract.
   * codeOf(id): an item's cost code. maps: { accounts, types } as parseMappings gives them. job: the job's name.
   * Returns { header, rows, total, contract, unmapped: [cost codes with no account], uncoded: rows with no cost code }.
   */
  function accountingRows(bid, codeOf, maps, job) {
    var b = bidClean(bid), rows = [], acc = (maps && maps.accounts) || {}, types = (maps && maps.types) || {}, unmapped = {}, uncoded = 0, any = Object.keys(acc).length > 0;
    var word = { material: 'Material', labour: 'Labour', equipment: 'Equipment', subcontract: 'Subcontract', markup: 'Markup', allowance: 'Allowance' };
    var put = function (code, cat, desc, qty, unit, amount) {
      amount = cents(amount); if (!amount) return; code = String(code || '').trim(); var a = accountFor(code, acc);
      if (cat !== 'markup' && cat !== 'allowance') { if (!code) uncoded++; else if (any && !a) unmapped[code] = 1; }
      rows.push([String(job || ''), code, a, types[cat] || word[cat], desc, qty === '' ? '' : cents(qty), unit || '', amount]);
    };
    if (!b.sent) return { header: [], rows: [], total: 0, contract: null, unmapped: [], uncoded: 0 };
    var sum = 0; var sentCode = {}; b.sent.lines.forEach(function (l) { if (l) sentCode[l.id] = l.code || (codeOf ? codeOf(l.id) : '') || ''; });
    b.sent.lines.forEach(function (l) {
      if (!l || l.alt) return; var code = l.code || (codeOf ? codeOf(l.id) : '') || '', split = l.mat != null || l.lab != null; sum += +l.total || 0;
      if (split) { put(code, 'material', l.name, l.qty, l.unit, l.mat); put(code, 'labour', l.name, l.qty, l.unit, l.lab); var rest = (+l.total || 0) - (+l.mat || 0) - (+l.lab || 0); if (Math.abs(rest) >= 0.005) put(code, 'material', l.name + ', other', '', '', rest); }
      else put(code, 'material', l.name, l.qty, l.unit, l.total);
    });
    (b.sent.extras || []).forEach(function (x) { if (!x || /^Alternate: /.test(String(x.name))) return; sum += +x.total || 0; put('', 'allowance', String(x.name), '', '', x.total); });
    put('', 'markup', 'Tax, overhead and profit on the bid', '', '', b.sent.total - sum);
    if (b.award != null) put('', 'markup', 'Award against the bid as sent', '', '', b.award - b.sent.total);
    b.orders.forEach(function (o) {
      if (o.status !== 'approved') return; var t = changeOrderTotals(o), direct = 0;
      o.lines.forEach(function (l) { if (l.unitCost == null || !l.qty) return; var ext = l.qty * l.unitCost; direct += ext; put(l.code || (l.origin ? sentCode[l.origin.id] || (codeOf ? codeOf(l.origin.id) : '') : '') || '', l.cat, o.id + ': ' + l.desc, l.qty, l.unit, ext); });
      put('', 'markup', o.id + ': tax, overhead and profit', '', '', t.total - direct);
    });
    var total = cents(rows.reduce(function (t, r) { return t + r[7]; }, 0)), c = contractSum(b).contract, off = cents(c - total);
    if (off) { for (var i = rows.length - 1; i >= 0; i--) if (/tax, overhead and profit/i.test(rows[i][4])) { rows[i][7] = cents(rows[i][7] + off); total = cents(total + off); break; } }   // cents lost to rounding go to a markup row, so the file adds up to the contract
    return { header: ['Job', 'Cost code', 'Account', 'Cost type', 'Description', 'Quantity', 'Unit', 'Amount'], rows: rows, total: total, contract: c, unmapped: Object.keys(unmapped).sort(), uncoded: uncoded };
  }
  /* ---------- sized runs: pipe, duct and conduit by system and size, with their fittings ---------- */
  /** Inches as a drawing writes them: 0.75 is 3/4, 1.5 is 1-1/2, 2 is 2. To the nearest sixteenth. */
  function inchText(v) {
    var n = Math.round((+v || 0) * 16), whole = Math.floor(n / 16), f = n % 16, d = 16; if (!f) return String(whole);
    while (f % 2 === 0) { f /= 2; d /= 2; } return (whole ? whole + '-' : '') + f + '/' + d;
  }
  /**
   * A run's size as typed or lettered: a pipe or conduit by its diameter ("3/4", "1-1/2", "2 in"), a rectangular duct
   * ("24x12"), a round duct ("16 round", "16 dia"). Returns { kind: 'pipe' | 'rect' | 'round', key, label, rank } or
   * null when it does not read as a size. rank orders sizes largest first within a kind.
   */
  function runSize(text) {
    var t = String(text == null ? '' : text).toLowerCase().replace(/[\u2033\u201d"]/g, ' ').replace(/\bin(ch(es)?)?\b\.?/g, ' ').replace(/\s+/g, ' ').trim(); if (!t) return null;
    var m = /^(\d+(?:\.\d+)?)\s*[x\u00d7]\s*(\d+(?:\.\d+)?)$/.exec(t);
    if (m) { var w = +m[1], hh = +m[2]; return w > 0 && hh > 0 ? { kind: 'rect', key: 'rect:' + w + 'x' + hh, label: w + 'x' + hh, rank: w * hh } : null; }
    m = /^(?:\u00f8|dia\.?|round|rd\.?)\s*(\d+(?:\.\d+)?)$/.exec(t) || /^(\d+(?:\.\d+)?)\s*(?:\u00f8|dia\.?|round|rd\.?)$/.exec(t);
    if (m) { var dd = +m[1]; return dd > 0 ? { kind: 'round', key: 'round:' + dd, label: dd + '" round', rank: Math.PI * dd * dd / 4 } : null; }
    var v = null; m = /^(\d+)[ -](\d+)\/(\d+)$/.exec(t); if (m && +m[3]) v = +m[1] + (+m[2]) / (+m[3]);
    if (v == null) { m = /^(\d+)\/(\d+)$/.exec(t); if (m && +m[2]) v = (+m[1]) / (+m[2]); }
    if (v == null) { m = /^(\d+(?:\.\d+)?|\.\d+)$/.exec(t); if (m) v = +m[1]; }
    if (v == null || !(v > 0) || v > 144) return null; v = Math.round(v * 16) / 16; if (!v) return null;
    return { kind: 'pipe', key: 'pipe:' + v, label: inchText(v) + '"', rank: v };
  }
  /** The elbows a run turns through: each corner that turns more than 30 degrees. */
  function runElbows(pts, closed) {
    var n = (pts || []).length, e = 0; if (n < 3) return 0;
    for (var i = closed ? 0 : 1; i < (closed ? n : n - 1); i++) {
      var a = pts[(i - 1 + n) % n], b = pts[i], c = pts[(i + 1) % n], ux = b[0] - a[0], uy = b[1] - a[1], vx = c[0] - b[0], vy = c[1] - b[1], lu = Math.sqrt(ux * ux + uy * uy), lv = Math.sqrt(vx * vx + vy * vy);
      if (lu < 1e-6 || lv < 1e-6) continue; var cos = Math.max(-1, Math.min(1, (ux * vx + uy * vy) / (lu * lv))); if (Math.acos(cos) * 180 / Math.PI > 30) e++;
    }
    return e;
  }
  function fittingsText(elbows, tees) { var a = []; if (elbows) a.push(elbows + ' elbow' + (elbows === 1 ? '' : 's')); if (tees) a.push(tees + ' tee' + (tees === 1 ? '' : 's')); return a.join(' \u00b7 '); }
  /**
   * An item's runs by system and size: what an estimator reads off the takeoff as CW 3/4": 50 LF, CW 1": 20 LF, with
   * the elbows each turns through and the tees where one run ends on another. shapes: the item's runs to count.
   * uppOf(sheetId, shape): feet per point. itemRun: the item's own rise and drop per run, in feet.
   * Returns { rows: [{ system, size, kind, lf, runs, elbows }], other (LF of runs with no size), total, elbows, tees,
   * sized (runs with a size) }. The rows and other add up to total.
   */
  function runsBySize(shapes, uppOf, itemRun) {
    var g = {}, other = 0, total = 0, elbows = 0, tees = 0, sized = 0, list = (shapes || []).filter(function (s) { return s && s.kind === 'linear' && (s.pts || []).length > 1; });
    list.forEach(function (s) {
      var upp = uppOf ? uppOf(s.sheetId, s) : null; if (!(upp > 0)) return;
      var runFt = pathLength(s.pts, !!s.closed) * upp * (s.slope > 1 ? s.slope : 1), lf = runFt - (s.lessFt > 0 ? Math.min(s.lessFt, runFt) : 0) + runVertical(s, itemRun || 0), el = runElbows(s.pts, !!s.closed), sz = runSize(s.size), sys = String(s.system || '').trim().toUpperCase().slice(0, 12);
      total += lf; elbows += el;
      if (!sz) { other += lf; return; }
      sized++; var k = sys + '|' + sz.key, r = g[k] = g[k] || { system: sys, size: sz.label, kind: sz.kind, rank: sz.rank, lf: 0, runs: 0, elbows: 0 }; r.lf += lf; r.runs++; r.elbows += el;
    });
    // a tee: a run that ends on the body of another run of the same sheet, away from that run's own ends
    list.forEach(function (s, i) {
      [s.pts[0], s.pts[s.pts.length - 1]].forEach(function (p) {
        if (s.closed) return;
        for (var j = 0; j < list.length; j++) { if (j === i || list[j].sheetId !== s.sheetId) continue; var q = list[j].pts;
          for (var k = 0; k + 1 < q.length; k++) { var a = q[k], b = q[k + 1], dx = b[0] - a[0], dy = b[1] - a[1], L2 = dx * dx + dy * dy; if (L2 < 1e-9) continue; var t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2; if (t <= 0.02 || t >= 0.98) { if (!((k > 0 && t <= 0.02) || (k + 2 < q.length && t >= 0.98))) continue; t = Math.max(0, Math.min(1, t)); }
            var px = a[0] + t * dx - p[0], py = a[1] + t * dy - p[1]; if (px * px + py * py <= 2.25) { tees++; return; } } }
      });
    });
    var rows = Object.keys(g).map(function (k) { var r = g[k]; return { system: r.system, size: r.size, kind: r.kind, rank: r.rank, lf: cents(r.lf), runs: r.runs, elbows: r.elbows }; })
      .sort(function (a, b) { return (a.system === '') - (b.system === '') || (a.system < b.system ? -1 : a.system > b.system ? 1 : 0) || (a.kind < b.kind ? -1 : a.kind > b.kind ? 1 : 0) || b.rank - a.rank; });
    rows.forEach(function (r) { delete r.rank; });
    return { rows: rows, other: cents(other), total: cents(total), elbows: elbows, tees: tees, sized: sized };
  }
  /** The breakdown in a line: CW 3/4": 50 LF · CW 1": 20 LF · 12 LF with no size · 3 elbows · 1 tee. '' when no run has a size. */
  function runsText(b) {
    if (!b || !b.sized) return ''; var a = b.rows.map(function (r) { return (r.system ? r.system + ' ' : '') + r.size + ': ' + (Math.round(r.lf * 10) / 10) + ' LF'; });
    if (b.other >= 0.05) a.push((Math.round(b.other * 10) / 10) + ' LF with no size'); var f = fittingsText(b.elbows, b.tees); if (f) a.push(f); return a.join(' \u00b7 ');
  }
  /* ---------- the takeoff in three dimensions: floors laid flat, walls stood up to their height, runs and counts ---------- */
  /** The colour a duct is drawn in by its system, as mechanical drawings commonly tint them. A system not listed keeps the item's colour. */
  var DUCT_COLOURS = { SA: '#1e88e5', SUPPLY: '#1e88e5', RA: '#e53935', RETURN: '#e53935', EA: '#fb8c00', EXHAUST: '#fb8c00', OA: '#43a047', OSA: '#43a047', TA: '#8e24aa' };
  /**
   * One sheet's measurements as shapes in space, for a picture. conditions: the items. shapes: the measurements on the
   * sheet. upp: its feet per point. Plan positions stay in page points; a height in feet becomes points by the scale.
   * Returns { faces: [{ kind: 'floor' | 'wall' | 'run' | 'post', item, color, pts: [[x, y, z]] }], box: [x0, y0, x1, y1, zTop] }.
   * A linear item with a height is a wall stood up to it; one without is a run on the floor, lifted by its rise.
   */
  function scene3d(conditions, shapes, upp) {
    var by = {}, faces = [], box = [Infinity, Infinity, -Infinity, -Infinity, 0], k = upp > 0 ? 1 / upp : 0, notes = {}, NOMINAL = 9;
    (conditions || []).forEach(function (c) { by[c.id] = c; });
    var grow = function (p) { box[0] = Math.min(box[0], p[0]); box[1] = Math.min(box[1], p[1]); box[2] = Math.max(box[2], p[0]); box[3] = Math.max(box[3], p[1]); box[4] = Math.max(box[4], p[2]); };
    (shapes || []).forEach(function (s) {
      var c = by[s.condId]; if (!c || !(s.pts || []).length || s.deduct) return; var col = c.color || '#888888', name = c.name, pts3;
      var push = function (kind, pts) { pts.forEach(grow); faces.push({ kind: kind, item: name, color: col, pts: pts, pending: !s.approved }); };
      if (s.kind === 'area' && s.pts.length > 2) {
        // a ceiling is drawn at its height: the item's own, else a nominal 9 ft, said in a note
        var clg = k > 0 && (c.ceiling === true || /\b(ceiling|ceilings|clg|act)\b/i.test(String(c.name || ''))), ch = clg ? (+c.height > 0 ? +c.height : NOMINAL) : 0;
        if (clg && !(+c.height > 0)) notes['A ceiling with no height on its item is drawn at a nominal 9 ft.'] = 1;
        push(clg ? 'ceiling' : 'floor', s.pts.map(function (p) { return [p[0], p[1], ch * k]; }));
      }
      else if (s.kind === 'linear' && s.pts.length > 1) {
        var hgt = (+c.height > 0 ? +c.height : 0) * k, n = s.pts.length, last = s.closed ? n : n - 1;
        var dsz = runSize(s.size), duct = k > 0 && dsz && (dsz.kind === 'rect' || dsz.kind === 'round');
        if (duct) {
          // a duct: its section carried along each stretch, the bottom at the run's rise, else the item's, else a nominal 9 ft
          var bodFt = s.rise > 0 ? +s.rise : +c.rise > 0 ? +c.rise : NOMINAL, sys = String(s.system || '').toUpperCase(), dcol = DUCT_COLOURS[sys] || col, ring = [], m2 = /^(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)$/.exec(dsz.label);
          if (!(s.rise > 0) && !(+c.rise > 0)) notes['A duct with no rise on its run or item is drawn with its bottom at a nominal 9 ft.'] = 1;
          if (m2) { var w2 = +m2[1] / 24 * k, h2 = +m2[2] / 12 * k; ring = [[-w2, 0], [w2, 0], [w2, h2], [-w2, h2]]; }
          else { var rr = parseFloat(dsz.label) / 24 * k; for (var q = 0; q < 8; q++) ring.push([Math.cos(q * Math.PI / 4) * rr, rr + Math.sin(q * Math.PI / 4) * rr]); }
          var z0 = bodFt * k;
          for (var di = 0; di < last; di++) { var pa = s.pts[di], pb = s.pts[(di + 1) % n], dx = pb[0] - pa[0], dy = pb[1] - pa[1], L = Math.sqrt(dx * dx + dy * dy); if (L < 1e-6) continue; var nx = -dy / L, ny = dx / L;
            for (var ri = 0; ri < ring.length; ri++) { var r1 = ring[ri], r2 = ring[(ri + 1) % ring.length]; pts3 = [[pa[0] + nx * r1[0], pa[1] + ny * r1[0], z0 + r1[1]], [pb[0] + nx * r1[0], pb[1] + ny * r1[0], z0 + r1[1]], [pb[0] + nx * r2[0], pb[1] + ny * r2[0], z0 + r2[1]], [pa[0] + nx * r2[0], pa[1] + ny * r2[0], z0 + r2[1]]]; pts3.forEach(grow); faces.push({ kind: 'duct', item: name, color: dcol, pts: pts3, pending: !s.approved, size: dsz.label, system: sys }); } }
        }
        else if (hgt > 0) { for (var i = 0; i < last; i++) { var a = s.pts[i], b = s.pts[(i + 1) % n]; push('wall', [[a[0], a[1], 0], [b[0], b[1], 0], [b[0], b[1], hgt], [a[0], a[1], hgt]]); } }
        else { var z = Math.max(0, s.rise != null ? +s.rise || 0 : +c.rise || 0) * k; push('run', (s.closed ? s.pts.concat([s.pts[0]]) : s.pts).map(function (p) { return [p[0], p[1], z]; })); }
      }
      else if (s.kind === 'count') {
        // A counted air device is a two-foot square at the ceiling, and counted equipment a three-foot box on the floor. Both are stand-ins:
        // a count has no size, so the picture says they are nominal. Any other count is a post.
        var nm = String(c.name || ''), air = k > 0 && /\b(diffusers?|grilles?|registers?|louvers?|grd|air (?:device|terminal|outlet|inlet)s?)\b/i.test(nm), eq = k > 0 && !air && /\b(equipment|rtu|ahu|vav|fcu|fan|fans|pump|pumps|boiler|chiller|furnace|condenser|heater|unit|units|transformer|switchgear|switchboard|panelboard|generator|tank)\b/i.test(nm);
        s.pts.forEach(function (p) {
          if (air) {
            var zc = (+c.height > 0 ? +c.height : NOMINAL) * k, h1 = k; if (!(+c.height > 0)) notes['An air device with no height on its item is drawn at a nominal 9 ft.'] = 1;
            notes['Air devices are drawn as two-foot squares and equipment as three-foot boxes: a count has no size.'] = 1;
            push('device', [[p[0] - h1, p[1] - h1, zc], [p[0] + h1, p[1] - h1, zc], [p[0] + h1, p[1] + h1, zc], [p[0] - h1, p[1] + h1, zc]]);
          } else if (eq) {
            var e = 1.5 * k, top = 3 * k, cs = [[p[0] - e, p[1] - e], [p[0] + e, p[1] - e], [p[0] + e, p[1] + e], [p[0] - e, p[1] + e]];
            notes['Air devices are drawn as two-foot squares and equipment as three-foot boxes: a count has no size.'] = 1;
            for (var ei = 0; ei < 4; ei++) { var ea = cs[ei], eb = cs[(ei + 1) % 4]; push('equip', [[ea[0], ea[1], 0], [eb[0], eb[1], 0], [eb[0], eb[1], top], [ea[0], ea[1], top]]); }
            push('equip', cs.map(function (q) { return [q[0], q[1], top]; }));
          } else push('post', [[p[0], p[1], 0], [p[0], p[1], 3 * k]]);
        });
      }
    });
    if (!faces.length) box = [0, 0, 0, 0, 0];
    return { faces: faces, box: box, notes: Object.keys(notes) };
  }
  /** A point in space as it lands on the picture, seen from a turn (yaw) and a tilt (pitch) in degrees about a centre. Returns [x, y, depth]: larger depth is farther. */
  function project3d(p, yaw, pitch, centre) {
    var c = centre || [0, 0, 0], x = p[0] - c[0], y = p[1] - c[1], z = (p[2] || 0) - (c[2] || 0), a = yaw * Math.PI / 180, t = pitch * Math.PI / 180;
    var xr = x * Math.cos(a) - y * Math.sin(a), yr = x * Math.sin(a) + y * Math.cos(a);
    return [xr, yr * Math.sin(t) - z * Math.cos(t), yr * Math.cos(t) + z * Math.sin(t)];
  }
  /** The columns the budget for accounting can carry, by the name a person types. */
  var ACCOUNTING_COLUMNS = ['Job', 'Cost code', 'Account', 'Cost type', 'Description', 'Quantity', 'Unit', 'Amount'];
  /** Column sets that come with the program. A person's own are kept beside them. */
  var ACCOUNTING_PRESETS = [{ name: 'Every column', columns: ACCOUNTING_COLUMNS.join(', '), rollup: false },
    { name: 'Budget by cost code and cost type', columns: 'Job, Cost code, Cost type, Amount', rollup: true },
    { name: 'Budget by account', columns: 'Account, Description, Amount', rollup: false }];
  /**
   * The columns a person asked for, in their order, each with the heading to print: "Cost code as Phase, Amount".
   * Returns { cols: [{ from (index into the full row), header }], problems: [names that are not columns] }.
   */
  function accountingColumns(text) {
    var cols = [], problems = [], low = ACCOUNTING_COLUMNS.map(function (c) { return c.toLowerCase(); });
    String(text == null ? '' : text).split(/[,\n]/).forEach(function (part) {
      var t = part.replace(/\s+/g, ' ').trim(); if (!t) return; var m = /^(.*?)\s+as\s+(.+)$/i.exec(t), nm = (m ? m[1] : t).trim().toLowerCase(), i = low.indexOf(nm);
      if (i < 0) { problems.push((m ? m[1] : t).trim().slice(0, 30)); return; } cols.push({ from: i, header: (m ? m[2].trim() : ACCOUNTING_COLUMNS[i]).slice(0, 40) });
    });
    return { cols: cols, problems: problems };
  }
  /**
   * The budget in the columns asked for. rollup adds up the rows that agree in every column kept except Quantity,
   * Unit and Amount, so a file by cost code and cost type has one line for each. The total does not change.
   * res: what accountingRows returned. Returns { header, rows, total }.
   */
  function accountingShape(res, cols, rollup) {
    cols = cols && cols.length ? cols : ACCOUNTING_COLUMNS.map(function (c, i) { return { from: i, header: c }; });
    var rows = (res && res.rows) || [];
    if (rollup) {
      var g = {}, order = [], keyOf = function (r) { return cols.filter(function (c) { return c.from < 5; }).map(function (c) { return String(r[c.from]); }).join('\u0001'); };
      rows.forEach(function (r) { var k = keyOf(r); if (!g[k]) { g[k] = r.slice(); g[k][5] = ''; g[k][6] = ''; g[k][7] = 0; order.push(k); } g[k][7] = cents(g[k][7] + r[7]); });
      rows = order.map(function (k) { return g[k]; }).filter(function (r) { return r[7] !== 0; });
    }
    return { header: cols.map(function (c) { return c.header; }), rows: rows.map(function (r) { return cols.map(function (c) { return r[c.from]; }); }), total: cents(rows.reduce(function (t, r) { return t + r[7]; }, 0)) };
  }
  /** A saved column set made safe to keep: a name, the columns as typed, and whether lines are rolled up. Null with no name or no column that reads. */
  function accountingPreset(p) {
    if (!p || typeof p.name !== 'string' || !p.name.trim()) return null; var c = String(p.columns || '').slice(0, 400); if (!accountingColumns(c).cols.length) return null;
    return { name: p.name.replace(/\s+/g, ' ').trim().slice(0, 40), columns: c, rollup: !!p.rollup };
  }
  /** What to ask a library of methods for an item: its name, with what it is measured by. */
  function methodQuery(item) { var k = { area: 'area', linear: 'length', count: 'count' }[item && item.kind] || ''; return (String((item && item.name) || '').replace(/[^\w\s\/\-.,]/g, ' ').replace(/\s+/g, ' ').trim() + (k ? ' ' + k : '')).trim().slice(0, 80); }
  /* ---------- a trade's takeoff ----------
   * Bidline keeps a form for each trade: a few quantities (lengths, areas, counts, and typed figures such as a height
   * or a share) from which it builds that trade's priced lines. A quantity that can be measured on a sheet gets an
   * item here to measure it with, and the approved measurements go to the form in place of typing them. Nothing a
   * person typed in the form is lost: a figure is replaced only where approved work was measured for it. */
  var TRADE_UNITS = { SF: ['area', 1, 'plan'], SY: ['area', 1 / 9, 'plan'], LF: ['linear', 1, 'plan'], EA: ['count', 1, 'plan'], CY: ['area', 1, 'volume'], CF: ['area', 27, 'volume'] };
  /* A weight is offered only for the metals trade, and not for a figure given "per" something: a ton of chiller is a capacity and a ton of debris is not traced, so a unit alone does not say a weight can be measured. */
  function tradeUnit(trade, d) {
    var u = String(d.unit || '').toUpperCase(), label = String(d.label || '');
    // "Floor area per receptacle, 150" is a rate the form works from, not something on the drawing: a figure given per something, with a figure already in it, stays typed.
    // "Partition removal, per SF of wall face" is a quantity with its pricing basis after a comma, and is measured.
    if (/\bper\b/i.test(label) && !/,\s*(?:average\s+)?per\b/i.test(label) && parseFloat(d.default) > 0) return null;
    if ((u === 'LB' || u === 'TON') && /^05-/.test(String(trade.id)) && !/\bper\b/i.test(String(d.label || ''))) return ['linear', u === 'TON' ? 1 / 2000 : 1, 'weight'];
    return TRADE_UNITS[u] || null;
  }
  function tradeDrivers(trade) { return trade && trade.form && Array.isArray(trade.form.drivers) ? trade.form.drivers.filter(function (d) { return d && typeof d.key === 'string' && d.key; }) : []; }
  function tradeItemOf(trade, key, conditions) { return (conditions || []).filter(function (c) { return c.tradeForm && c.tradeForm.tid === trade.id && c.tradeForm.key === key; })[0] || null; }
  /** Each quantity of a trade's form: whether it can be measured on a sheet, as what, and the item that measures it, if there is one. */
  function tradeRows(trade, conditions) {
    return tradeDrivers(trade).map(function (d) {
      var u = tradeUnit(trade, d), it = tradeItemOf(trade, d.key, conditions), def = parseFloat(d.default);
      return { key: d.key, label: String(d.label || d.key).slice(0, 120), unit: String(d.unit || '').slice(0, 8), help: String(d.help || '').slice(0, 200), def: isFinite(def) ? def : 0, kind: u ? u[0] : null, factor: u ? u[1] : 0, via: u ? u[2] : null, itemId: it ? it.id : null };
    });
  }
  /** The items to add so a trade's measurable quantities can be measured: one for each that has none yet (only the keys given, when keys are given). No waste: the form's own assemblies carry it. */
  function tradeItems(trade, conditions, keys, colours) {
    var n = (conditions || []).length, pal = colours && colours.length ? colours : ['#2f6fed'], code = trade && Array.isArray(trade.csi) && trade.csi[0] ? String(trade.csi[0]).slice(0, 12) : '';
    return tradeRows(trade, conditions).filter(function (r) { return r.kind && !r.itemId && (!keys || keys.indexOf(r.key) >= 0); }).map(function (r, i) {
      var c = { name: r.label.slice(0, 80), kind: r.kind, color: pal[(n + i) % pal.length], wastePct: 0, height: 0, priceBy: 'LF', matCost: 0, labCost: 0, tradeForm: { tid: trade.id, key: r.key, unit: r.unit, via: r.via, trade: String(trade.name || trade.id).slice(0, 80) } };
      if (code) c.code = code;
      return c;
    });
  }
  /** What would go to the trade's form: what is saved there now, with each quantity that has approved measured work put in its place. lines = the rollup of approved work. */
  function tradeInputs(trade, conditions, lines, saved) {
    var by = {}, inputs = {}, measured = 0, waiting = 0; (lines || []).forEach(function (l) { by[l.id] = l; });
    var r2 = function (v) { return Math.round(v * 100) / 100; };
    var rows = tradeRows(trade, conditions).map(function (r) {
      var was = saved && isFinite(parseFloat(saved[r.key])) ? parseFloat(saved[r.key]) : null, l = r.itemId ? by[r.itemId] : null, got = null;
      var needs = null;
      if (l) {
        var plan = r.kind === 'area' ? (l.area || 0) - (l.deduct || 0) : r.kind === 'linear' ? (l.length || 0) : (l.count || 0);
        var raw = r.via === 'volume' ? (l.volumeCy || 0) : r.via === 'weight' ? (l.weightLb || 0) : plan;
        if (raw > 1e-9) got = r2(raw * r.factor); else if (plan > 1e-9) needs = r.via === 'volume' ? 'thickness' : 'member';   // measured, but an area is never read as a volume, nor a length as a weight
        if (l.pending) waiting += l.pending;
      }
      var send = got != null ? got : was != null ? was : r.def;
      if (got != null) measured++;
      if (got != null || was != null) inputs[r.key] = send;
      return { key: r.key, label: r.label, unit: r.unit, kind: r.kind, via: r.via, needs: needs, itemId: r.itemId, measured: got, was: was, def: r.def, send: send, from: got != null ? 'measured' : was != null ? 'typed' : 'default' };
    });
    return { inputs: inputs, rows: rows, measured: measured, pending: waiting, changed: rows.filter(function (r) { return r.from === 'measured' && r.was !== r.measured; }).length };
  }
  /** One line saying what a send would do. */
  function tradeWords(res) {
    var typed = res.rows.filter(function (r) { return r.from === 'typed'; }).length, need = res.rows.filter(function (r) { return r.needs; }).length, open = res.rows.filter(function (r) { return r.kind && r.measured == null && !r.needs; }).length;
    var wants = need ? need + (need === 1 ? ' is' : ' are') + ' measured but ' + (need === 1 ? 'needs' : 'need') + ' a thickness or a steel member on the item before ' + (need === 1 ? 'it counts' : 'they count') : '';
    if (!res.measured) return 'Nothing approved has been measured for this trade yet, so there is nothing to send.' + (wants ? ' ' + wants.charAt(0).toUpperCase() + wants.slice(1) + '.' : '');
    return res.measured + (res.measured === 1 ? ' quantity' : ' quantities') + ' measured here would go to the form' + (typed ? '; ' + typed + ' typed there ' + (typed === 1 ? 'stays' : 'stay') + ' as typed' : '') + (open ? '; ' + open + ' that could be measured ' + (open === 1 ? 'has' : 'have') + ' no approved work' : '') + (wants ? '; ' + wants : '') + (res.pending ? '. ' + res.pending + ' pending ' + (res.pending === 1 ? 'measurement is' : 'measurements are') + ' not counted until approved' : '') + '.';
  }
  /** For an agent or a report: each trade that has items in this takeoff, with what is approved, pending and still unmeasured for its form. Read only: it prices nothing and sends nothing. */
  function tradeStatus(conditions, lines) {
    var by = {}, out = [], seen = {}; (lines || []).forEach(function (l) { by[l.id] = l; });
    (conditions || []).forEach(function (c) {
      var f = c.tradeForm; if (!f || !f.tid || !f.key) return;
      if (!seen[f.tid]) { seen[f.tid] = { trade: f.trade || f.tid, id: f.tid, quantities: [] }; out.push(seen[f.tid]); }
      var l = by[c.id] || {}, via = f.via || 'plan', plan = c.kind === 'area' ? (l.area || 0) - (l.deduct || 0) : c.kind === 'linear' ? (l.length || 0) : (l.count || 0);
      var fac = via === 'volume' ? (String(f.unit).toUpperCase() === 'CF' ? 27 : 1) : via === 'weight' ? (String(f.unit).toUpperCase() === 'TON' ? 1 / 2000 : 1) : String(f.unit).toUpperCase() === 'SY' ? 1 / 9 : 1;
      var raw = via === 'volume' ? (l.volumeCy || 0) : via === 'weight' ? (l.weightLb || 0) : plan, q = { quantity: c.name, item: c.id, unit: f.unit || l.unit || '', approved: raw > 1e-9 ? Math.round(raw * fac * 100) / 100 : 0, pending: l.pending || 0 };
      if (!(raw > 1e-9) && plan > 1e-9) q.needs = via === 'volume' ? 'a thickness on the item' : 'a steel member on the item';
      seen[f.tid].quantities.push(q);
    });
    out.forEach(function (t) { t.measured = t.quantities.filter(function (q) { return q.approved > 0; }).length; t.unmeasured = t.quantities.length - t.measured; });
    return out;
  }
  /** A search for the library made from an item: its own words, less sizes, numbers and filler, so the match is on the material and the work. */
  function methodWords(text) {
    var stop = { the: 1, and: 'x', with: 1, for: 1, per: 1, one: 1, two: 1, side: 1, sides: 1, type: 1, new: 1, area: 1, length: 1, count: 1, item: 1, run: 1, linear: 1, typ: 1, each: 1 };
    var out = [], seen = {};
    String(text || '').toLowerCase().replace(/[0-9]+(?:[-\/.][0-9]+)*\s*(?:in|ft|mm|"|')?/g, ' ').split(/[^a-z]+/).forEach(function (w) { if (w.length > 2 && !stop[w] && !seen[w]) { seen[w] = 1; out.push(w); } });
    return out.slice(0, 6);
  }
  /** The library's hits put in order for an item: those whose title shares the item's own words first, then the library's own order. Hits that share none are marked loose. */
  function methodRank(hits, words) {
    return (hits || []).map(function (h, i) {
      // most of the words first; then the title that names them soonest, since a long title can list a word far down
      var t = ' ' + String(h.concept || '').toLowerCase().replace(/[^a-z]+/g, ' ') + ' ', n = 0, at = 1e9;
      (words || []).forEach(function (w) { var k = t.indexOf(' ' + w); if (k >= 0) { n++; if (k < at) at = k; } });
      return { h: h, n: n, i: i, at: at };
    }).sort(function (a, b) { return b.n - a.n || a.at - b.at || a.i - b.i; }).map(function (x) { return Object.assign({}, x.h, { shares: x.n, loose: x.n === 0 }); });
  }
  /* ---------- concrete by volume ---------- */
  /**
   * Cast-in-place concrete. slabs: [{ name, sf, outlineLf, thicknessIn }]. footings: [{ name, lf, widthIn, depthIn,
   * bars: { n, size } }] (continuous bars). pads: [{ name, count, lengthIn, widthIn, depthIn }]. mat: { size, spacingIn }
   * slab bars each way. vapor: a vapour barrier under the slabs. wastePct: over-order on the concrete (5 when absent,
   * and said to be an allowance). lapPct: laps and waste on bars (10 when absent, an allowance) and 10 % on the barrier.
   * A slab with no thickness, or a footing with no section, has no volume: area is never read as cubic yards.
   */
  function tradeConcrete(q) {
    var wGiven = q.wastePct != null && q.wastePct >= 0, waste = wGiven ? +q.wastePct : 5, lGiven = q.lapPct != null && q.lapPct >= 0, lap = lGiven ? +q.lapPct : 10, needs = [];
    var mat = q.mat && REBAR_LB[q.mat.size] && q.mat.spacingIn > 0 ? q.mat : null, cy = 0, lb = 0, formLf = 0, formSf = 0, vapor = 0;
    var slabs = (q.slabs || []).map(function (s) {
      var t = s.thicknessIn > 0 ? +s.thicknessIn : 0, v = t ? s.sf * t / 12 / 27 : null; if (v == null) needs.push(s.name); else cy += v;
      var barLf = mat && v != null ? s.sf * 12 / mat.spacingIn * 2 * (1 + lap / 100) : 0, barLb = mat ? barLf * REBAR_LB[mat.size] : 0;
      lb += barLb; formLf += s.outlineLf || 0; if (q.vapor) vapor += s.sf * 1.1;
      return { name: s.name, kind: 'slab', sf: s.sf, thicknessIn: t, cy: v, edgeFormLf: s.outlineLf || 0, barLf: barLf, barLb: barLb, vaporSf: q.vapor ? s.sf * 1.1 : 0 };
    });
    var footings = (q.footings || []).map(function (f) {
      var ok = f.widthIn > 0 && f.depthIn > 0, v = ok ? f.lf * f.widthIn * f.depthIn / 144 / 27 : null; if (v == null) needs.push(f.name); else cy += v;
      var b = f.bars && f.bars.n > 0 && REBAR_LB[f.bars.size] ? f.bars : null, barLf = b ? f.lf * b.n * (1 + lap / 100) : 0, barLb = b ? barLf * REBAR_LB[b.size] : 0, fs = ok ? 2 * f.depthIn / 12 * f.lf : 0;
      lb += barLb; formSf += fs;
      return { name: f.name, kind: 'footing', lf: f.lf, widthIn: f.widthIn || 0, depthIn: f.depthIn || 0, cy: v, formSf: fs, bars: b, barLf: barLf, barLb: barLb };
    });
    var pads = (q.pads || []).map(function (p) {
      var ok = p.lengthIn > 0 && p.widthIn > 0 && p.depthIn > 0, each = ok ? p.lengthIn * p.widthIn * p.depthIn / 1728 / 27 : null, v = ok ? each * p.count : null; if (v == null) needs.push(p.name); else cy += v;
      var fs = ok ? 2 * (p.lengthIn + p.widthIn) * p.depthIn / 144 * p.count : 0; formSf += fs;
      return { name: p.name, kind: 'pad', count: p.count, cyEach: each, cy: v, formSf: fs };
    });
    var order = cy * (1 + waste / 100);
    return { slabs: slabs, footings: footings, pads: pads, cy: cy, wastePct: waste, wasteIsAllowance: !wGiven, orderCy: order, orderHalfYards: Math.ceil(order * 2 - 1e-9) / 2,
      lapPct: lap, lapIsAllowance: !lGiven, mat: mat, rebarLb: lb, rebarTons: lb / 2000, edgeFormLf: formLf, formSf: formSf, vaporSf: vapor, needs: needs };
  }
  /** Bars written the way a drawing does: "#4 @ 18" is a mat (size and spacing in inches), "2 #5" is a number of continuous bars. null when the text is neither. */
  function barCallout(str) {
    var s = String(str || '').toUpperCase().replace(/\s+/g, ' ').trim(), m;
    if ((m = /^#? ?(\d{1,2}) ?(?:@|AT) ?(\d+(?:\.\d+)?) ?(?:"|IN\.?)? ?(?:O\.?C\.?)? ?(?:E\.?W\.?|EACH WAY)?$/.exec(s)) && REBAR_LB[+m[1]]) return { size: +m[1], spacingIn: +m[2] };
    if ((m = /^\(?(\d{1,2})\)? ?[-X]? ?# ?(\d{1,2})(?: CONT\.?)?$/.exec(s)) && REBAR_LB[+m[2]]) return { n: +m[1], size: +m[2] };
    return null;
  }
  /* ---------- steel bought by weight ---------- */
  var REBAR_LB = { 3: 0.376, 4: 0.668, 5: 1.043, 6: 1.502, 7: 2.044, 8: 2.670, 9: 3.400, 10: 4.303, 11: 5.313, 14: 7.650, 18: 13.600 };
  var PIPE_STD_LB = { '0.5': 0.85, '0.75': 1.13, '1': 1.68, '1.25': 2.27, '1.5': 2.72, '2': 3.65, '2.5': 5.79, '3': 7.58, '3.5': 9.11, '4': 10.79, '5': 14.62, '6': 18.97, '8': 28.55, '10': 40.48, '12': 49.56 };
  function inchNum(s) { s = String(s).trim(); var m = /^(\d+)[\s-](\d+)\/(\d+)$/.exec(s); if (m) return +m[1] + m[2] / m[3]; m = /^(\d+)\/(\d+)$/.exec(s); if (m) return m[1] / m[2]; return /^\d*\.?\d+$/.test(s) ? +s : NaN; }
  /**
   * A steel member's weight from the way it is called out. W, M, S, HP, C, MC and WT shapes carry their weight per
   * foot in the name (W14X30 is 30 lb a foot). Reinforcing bars go by bar size, standard pipe by nominal size. HSS,
   * angles and flat plate are figured from the section at 490 lb a cubic foot (an HSS with corners of twice the wall
   * outside), which lands within about one per cent of the mill tables. A weight may also be given outright: 30 lb/ft, or
   * 45 lb each. Returns { lbPerFt } or { lbEach }, with how it was found, or null when the callout is not understood.
   */
  function memberWeight(d) {
    var s = String(d == null ? '' : d).toUpperCase().replace(/[\u201d"]/g, '').replace(/\u00d7/g, 'X').replace(/\s+/g, ' ').trim(), m, K = 490 / 144, r2 = function (v) { return Math.round(v * 100) / 100; }, a, b, t;
    if (!s) return null;
    if ((m = /^(\d*\.?\d+) ?(LB|LBS|#|PLF) ?(\/|PER)? ?(FT|LF|FOOT|')?$/.exec(s)) && (m[2] === 'PLF' || m[4])) return +m[1] > 0 ? { lbPerFt: +m[1], how: 'the weight given' } : null;
    if ((m = /^(\d*\.?\d+) ?(LB|LBS)( ?(EA|EACH))?$/.exec(s))) return +m[1] > 0 ? { lbEach: +m[1], how: 'the weight given' } : null;
    if ((m = /^#? ?(\d{1,2}) ?(BAR|REBAR)$|^# ?(\d{1,2})$/.exec(s)) && REBAR_LB[+(m[1] || m[3])]) return { lbPerFt: REBAR_LB[+(m[1] || m[3])], how: 'the bar size', shape: 'rebar' };
    if ((m = /^(W|M|S|HP|C|MC|WT|MT|ST) ?(\d+(?:\.\d+)?) ?X ?(\d+(?:\.\d+)?)$/.exec(s))) return { lbPerFt: +m[3], how: 'the callout, which carries the weight per foot', shape: m[1] };
    if ((m = /^HSS ?([\d.\/ -]+?) ?X ?([\d.\/ -]+?) ?X ?([\d.\/ -]+)$/.exec(s))) { a = inchNum(m[1]); b = inchNum(m[2]); t = inchNum(m[3]);
      return a > 0 && b > 0 && t > 0 && 2 * t < Math.min(a, b) ? { lbPerFt: r2(K * (2 * t * (a + b - 2 * t) - (4 - Math.PI) * 3 * t * t)), how: 'figured from the section', figured: true, shape: 'HSS' } : null; }
    if ((m = /^(?:HSS|PIPE|TUBE) ?([\d.]+) ?(?:OD)? ?X ?([\d.\/ -]+)$/.exec(s))) { a = +m[1]; t = inchNum(m[2]); return a > 0 && t > 0 && 2 * t < a ? { lbPerFt: r2(K * Math.PI * (a - t) * t), how: 'figured from the section', figured: true, shape: 'round' } : null; }
    if ((m = /^PIPE ?([\d.\/ -]+?) ?(STD|STANDARD|SCH ?40)?$/.exec(s)) && PIPE_STD_LB[String(inchNum(m[1]))]) return { lbPerFt: PIPE_STD_LB[String(inchNum(m[1]))], how: 'the nominal size, standard weight', shape: 'pipe' };
    if ((m = /^L ?([\d.\/ -]+?) ?X ?([\d.\/ -]+?) ?X ?([\d.\/ -]+)$/.exec(s))) { a = inchNum(m[1]); b = inchNum(m[2]); t = inchNum(m[3]); return a > 0 && b > 0 && t > 0 && t < Math.min(a, b) ? { lbPerFt: r2(K * t * (a + b - t)), how: 'figured from the section', figured: true, shape: 'L' } : null; }
    if ((m = /^(?:PL|PLATE|FB|BAR) ?([\d.\/ -]+?) ?X ?([\d.\/ -]+)$/.exec(s))) { t = inchNum(m[1]); a = inchNum(m[2]); return t > 0 && a > 0 ? { lbPerFt: r2(K * t * a), how: 'figured from the section', figured: true, shape: 'plate' } : null; }
    return null;
  }
  /**
   * Structural steel by weight. members: [{ name, unit: 'LF' or 'EA', qty, member, lbPerFt, lbEach }] (a weight given
   * on the member wins over its callout). connectionPct: connections, plates and bolts as a share of the member weight
   * (10 when absent, and said to be an allowance). A member with no weight has no tons: length is never read as weight.
   */
  function tradeSteel(q) {
    var given = q.connectionPct != null && q.connectionPct >= 0, pct = given ? +q.connectionPct : 10, lb = 0, needs = [], figured = false;
    var rows = (q.members || []).map(function (x) {
      var w = x.unit === 'EA' ? (x.lbEach > 0 ? { lbEach: +x.lbEach, how: 'the weight given' } : null) : (x.lbPerFt > 0 ? { lbPerFt: +x.lbPerFt, how: 'the weight given' } : null);
      if (!w) { w = memberWeight(x.member); if (w && ((x.unit === 'EA') !== (w.lbEach != null))) w = null; }
      var per = w ? (w.lbPerFt || w.lbEach) : null, wt = per ? per * (x.qty > 0 ? x.qty : 0) : null;
      if (wt == null) needs.push(x.name); else { lb += wt; if (w.figured) figured = true; }
      return { name: x.name, member: w && w.how === 'the weight given' ? '' : String(x.member || '').toUpperCase().trim(), unit: x.unit, qty: x.qty > 0 ? x.qty : 0, lbPer: per, how: w ? w.how : '', lb: wt, tons: wt == null ? null : wt / 2000 };
    });
    return { members: rows, lb: lb, tons: lb / 2000, connectionPct: pct, connectionIsAllowance: !given, connectionTons: lb / 2000 * pct / 100, totalTons: lb / 2000 * (1 + pct / 100), needs: needs, figured: figured };
  }
  /** How many a count mark stands for: one, unless the drawing says the mark is typical of several (each). */
  function countOf(s) { return s && s.each > 1 ? Math.round(s.each) : 1; }
  /**
   * A whole piece of text as one mark, with the number it stands for: 1 for the mark by itself, n for the mark followed
   * by TYP n, n TYP, TYP OF n or (n). null when the text is not that mark.
   */
  function markIn(str, mark) {
    var s = String(str || '').toUpperCase().replace(/\s+/g, ' ').trim(); if (s === mark) return 1;
    if (s.length <= mark.length || s.slice(0, mark.length) !== mark || !/[ (,]/.test(s.charAt(mark.length))) return null;
    var n = typCount(s.slice(mark.length)); return n > 1 ? n : null;
  }
  /** The number in a drafting multiplier: TYP 8, TYP. OF 8, 8 TYP, (8), (TYP 8), 8 PLACES. 0 when the text is not one. */
  function typCount(str) {
    var s = String(str || '').toUpperCase().replace(/\s+/g, ' ').replace(/^[ ,(]+|[ ).,]+$/g, '').trim(), m = /^TYP(?:ICAL)?\.? ?(?:OF |X ?)?(\d{1,3})$/.exec(s) || /^(\d{1,3}) ?(?:TYP(?:ICAL)?\.?|PLACES|PLCS\.?|REQ'?D\.?)$/.exec(s);
    if (!m && /^\(\s*\d{1,3}\s*\)$/.test(String(str || '').trim())) m = /(\d{1,3})/.exec(str);
    var n = m ? +m[1] : 0; return n >= 2 && n <= 200 ? n : 0;
  }
  /** The multiplier lettered beside a mark: a TYP n or (n) on the mark's own line within two letter heights, or straight below or above within one and a half. 1 when there is none. */
  function tagMultiplier(texts, box) {
    var hgt = Math.max(1, box[3] - box[1]), cx = (box[0] + box[2]) / 2, best = 1;
    (texts || []).forEach(function (q) {
      var n = typCount(q.str); if (!n) return; var b = textBox(q);
      var sameRow = Math.min(b[3], box[3]) - Math.max(b[1], box[1]) > 0.5 * Math.min(hgt, b[3] - b[1]) && Math.max(b[0] - box[2], box[0] - b[2]) < 2 * hgt && Math.max(b[0] - box[2], box[0] - b[2]) > -0.5 * hgt;
      var stacked = b[0] < cx + hgt && b[2] > cx - hgt && Math.max(b[1] - box[3], box[1] - b[3]) < 1.5 * hgt && Math.max(b[1] - box[3], box[1] - b[3]) > -0.3 * hgt;
      if (sameRow || stacked) best = Math.max(best, n);
    });
    return best;
  }
  /**
   * The one tag a count is tied to by a leader line, or null. segs: the sheet's strokes (a flat list x0, y0, x1, y1 or a
   * geometry with .segs and .n); idx: leaderIndex(segs). A leader starts within reach of the count, runs at least
   * three quarters of the symbol's size away from it, may bend twice, and ends within a letter height and a half of a
   * tag. Two different tags reached, or none, is no clear tag.
   */
  function leaderIndex(segs) {
    var S = segs && segs.segs ? segs.segs : segs, n = segs && segs.n != null ? segs.n : (S ? S.length >> 2 : 0), cell = 24, g = {};
    for (var i = 0; i < n; i++) for (var e = 0; e < 2; e++) { var k = Math.floor(S[i * 4 + e * 2] / cell) + ',' + Math.floor(S[i * 4 + e * 2 + 1] / cell); (g[k] = g[k] || []).push(i * 2 + e); }
    return { S: S, n: n, cell: cell, g: g, near: function (x, y, r, fn) { for (var cx = Math.floor((x - r) / cell); cx <= Math.floor((x + r) / cell); cx++) for (var cy = Math.floor((y - r) / cell); cy <= Math.floor((y + r) / cell); cy++) { var l = g[cx + ',' + cy]; if (l) for (var j = 0; j < l.length; j++) { var o = (l[j] >> 1) * 4 + (l[j] & 1) * 2; if (Math.hypot(S[o] - x, S[o + 1] - y) <= r) fn(l[j]); } } } };
  }
  function tagByLeader(tags, idx, at, size, reach) {
    if (!idx || !idx.n || !tags.length) return null;
    var R = size / 2 + (reach == null ? 1 : reach) * size, S = idx.S, found = {}, n = 0, one = null;
    var far = function (code) { var o = (code >> 1) * 4 + ((code & 1) ^ 1) * 2; return [S[o], S[o + 1]]; };
    var tagAt = function (p) { for (var i = 0; i < tags.length; i++) { var b = tags[i].box, h = Math.max(2, b[3] - b[1]), dx = Math.max(b[0] - p[0], 0, p[0] - b[2]), dy = Math.max(b[1] - p[1], 0, p[1] - b[3]); if (Math.hypot(dx, dy) <= 1.5 * h) return tags[i]; } return null; };
    var chase = function (code, depth) {
      var p = far(code), t = tagAt(p); if (t) { if (!found[t.key]) { found[t.key] = 1; one = t; n++; } return; }
      if (depth >= 2) return;
      idx.near(p[0], p[1], 1.5, function (c2) { if ((c2 >> 1) !== (code >> 1)) { var q = far(c2); if (Math.hypot(q[0] - at[0], q[1] - at[1]) > R) chase(c2, depth + 1); } });
    };
    idx.near(at[0], at[1], R, function (code) { var p = far(code), o = (code >> 1) * 4, len = Math.hypot(S[o + 2] - S[o], S[o + 3] - S[o + 1]); if (len >= 0.75 * size && len <= 60 * size && Math.hypot(p[0] - at[0], p[1] - at[1]) > R) chase(code, 0); });
    return n === 1 ? { tag: one.tag, key: one.key, via: 'leader' } : null;
  }
  /**
   * A schedule set out in columns with no ruled lines, under its heading. Rows are found by their steady pitch and the
   * columns by the blanks that stay empty in every row. Returns { title, box: [x0, y0, x1, y1], rows, cols, ruled: false }
   * or null when what stands under the heading is not at least three rows of two columns.
   */
  function spacedSchedule(texts, lines, head) {
    var below = (lines || []).filter(function (l) { return l.y > head.y + head.h * 0.3 && l.x + l.w > head.x - head.h * 2; }).sort(function (a, b) { return a.y - b.y; });
    if (below.length < 3) return null;
    var ys = [], i; below.forEach(function (l) { if (!ys.length || l.y - ys[ys.length - 1] > l.h * 0.5) ys.push(l.y); });
    if (ys.length < 3) return null;
    var gaps = []; for (i = 1; i < Math.min(ys.length, 16); i++) gaps.push(ys[i] - ys[i - 1]);
    var pitch = median(gaps), end = ys[0];
    if (ys[0] - head.y > Math.max(pitch * 4, head.h * 6)) return null;      // the first row must stand close under the heading
    for (i = 1; i < ys.length; i++) { if (ys[i] - ys[i - 1] > pitch * 2.4) break; end = ys[i]; }
    var inRows = below.filter(function (l) { return l.y <= end + 0.5; });
    var hgt = median(inRows.map(function (l) { return l.h; })) || head.h, mid = head.x + head.w / 2, x0 = mid, x1 = mid, grew = true;
    while (grew) { grew = false; inRows.forEach(function (l) { var lx1 = l.x + l.w; if (l.x <= x1 + hgt * 8 && lx1 >= x0 - hgt * 8 && (l.x < x0 || lx1 > x1)) { x0 = Math.min(x0, l.x); x1 = Math.max(x1, lx1); grew = true; } }); }
    var t = tableFromItems(texts, { x0: x0 - 4, y0: head.y + head.h * 0.5, x1: x1 + 4, y1: end + 3 });
    if (!t || t.rows.length < 3 || t.cols < 2) return null;
    return { title: head.text.replace(/\s+/g, ' ').trim(), box: [x0 - 4, head.y + head.h * 0.5, x1 + 4, end + 3], rows: t.rows, cols: t.cols, ruled: false };
  }
  /* ---------- tags beside counted symbols, schedules read into rows, and a schedule against the plans ---------- */
  /** A piece of text's upright box [x0, y0, x1, y1] on the sheet. t: { x, y, w, h, r } with x, y at the start of its baseline. */
  function textBox(t) {
    var r = t.r || 0, dx = Math.cos(r), dy = Math.sin(r), up = Math.abs(dy) > 0.7, w = t.w || 0, hh = t.h || 0, cx = t.x + dx * w / 2 + dy * hh / 2, cy = t.y + dy * w / 2 - dx * hh / 2, bw = up ? hh : w, bh = up ? w : hh;
    return [cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2];
  }
  /**
   * A piece of text as a type tag, or null. A tag is a short code: one to four letters, an optional hyphen, dot or
   * space, one to three digits and an optional letter (SD-3, EF2, RG 1, P-6A), or a bare type number of one or two
   * digits with an optional letter (3, 12, 3A). Brackets and a trailing comma round it are let through. Room numbers
   * (101), dimensions, air quantities and sheet references (A1.01) are not tags.
   */
  function asTag(str) {
    var s = String(str == null ? '' : str).trim().replace(/^[(\[{<"']+/, '').replace(/[)\]}>"',.;:]+$/, '').trim();
    return /^(?:[A-Za-z]{1,4}[-._ ]?\d{1,3}[A-Za-z]?|\d{1,2}[A-Za-z]?)$/.test(s) ? s.toUpperCase() : null;
  }
  /**
   * Text as it was lettered, where the file holds one tag in pieces. CAD programs often write EF-1 as three runs
   * (EF, -, 1). Upright pieces on one baseline that touch (a gap under a third of the letter height) are joined
   * across a hyphen or a dot when the whole reads as one code (letters and digits with hyphens or dots between).
   * The pieces that went into a joined code are left out, so the 1 of EF-1 is never read as a mark of its own.
   * Everything else is returned as it was.
   */
  function joinRuns(texts) {
    var list = (texts || []).filter(function (t) { return t && String(t.str || '').trim(); }), flat = list.filter(function (t) { return Math.abs(Math.sin(t.r || 0)) < 0.1 && t.h > 0; });
    if (flat.length < 2) return (texts || []).slice();
    flat = flat.slice().sort(function (a, b) { return Math.abs(a.y - b.y) > 0.3 * Math.min(a.h, b.h) ? a.y - b.y : a.x - b.x; });
    var used = [], made = [], hy = function (v) { return /^[-.‐-–]|[-.‐-–]$/.test(v); };
    for (var i = 0; i < flat.length; i++) {
      var run = [flat[i]], j = i;
      while (j + 1 < flat.length) {
        var a = flat[j], b = flat[j + 1], hh = Math.min(a.h, b.h), gap = b.x - (a.x + a.w), sa = String(a.str).trim(), sb = String(b.str).trim();
        if (Math.abs(a.y - b.y) > 0.3 * hh || Math.abs(a.h - b.h) > 0.35 * Math.max(a.h, b.h) || gap < -0.25 * hh || gap > 0.35 * hh || !(hy(sa) || hy(sb))) break;
        run.push(b); j++;
      }
      if (run.length > 1) {
        var str = run.map(function (t) { return String(t.str).trim(); }).join('').replace(/[‐-–]/g, '-');
        if (/^[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)+$/.test(str) && str.length <= 16) {
          var last = run[run.length - 1]; made.push({ str: str, x: run[0].x, y: run[0].y, w: last.x + last.w - run[0].x, h: Math.max.apply(null, run.map(function (t) { return t.h; })), r: 0, joined: run.length });
          run.forEach(function (t) { used.push(t); }); i = j;
        }
      }
    }
    return made.length ? list.filter(function (t) { return used.indexOf(t) < 0; }).concat(made) : (texts || []).slice();
  }
  /** What makes two tags the same tag: capitals, with every separator dropped (WT-1, wt 1 and WT1 are one tag). */
  function tagKey(tag) { return String(tag == null ? '' : tag).toUpperCase().replace(/[^A-Z0-9]/g, ''); }
  /** The tags among a sheet's text, each with its box: [{ tag, key, box }]. A piece of up to three words gives a tag for each word that is one. */
  function tagTexts(texts) {
    var out = [];
    joinRuns(texts).forEach(function (t) {
      var whole = asTag(t.str), box;
      if (whole) { out.push({ tag: whole, key: tagKey(whole), box: textBox(t) }); return; }
      var words = String(t.str || '').trim().split(/\s+/); if (words.length < 2 || words.length > 3) return;
      words.forEach(function (w) { var g = asTag(w); if (g) out.push({ tag: g, key: tagKey(g), box: box || (box = textBox(t)) }); });
    });
    return out;
  }
  /**
   * The one tag beside a counted symbol, or null. at: the count's point. size: the symbol's size on the sheet. A tag
   * counts when the nearest point of its box is within half the symbol plus reach times its size (reach 1 unless
   * given). Two different tags in reach, or none, is no clear tag: nothing is guessed.
   */
  function tagNear(tags, at, size, reach) {
    var R = size / 2 + (reach == null ? 1 : reach) * size, seen = {}, one = null, n = 0;
    for (var i = 0; i < tags.length; i++) {
      var b = tags[i].box, dx = Math.max(b[0] - at[0], 0, at[0] - b[2]), dy = Math.max(b[1] - at[1], 0, at[1] - b[3]);
      if (dx > R || dy > R || Math.hypot(dx, dy) > R || seen[tags[i].key]) continue;
      seen[tags[i].key] = 1; one = tags[i]; n++;
      if (n > 1) return null;
    }
    return one ? { tag: one.tag, key: one.key } : null;
  }
  /**
   * Counts sorted by the tag each stands beside. points: [{ id, x, y, sz }] on one sheet. Returns { groups: [{ key,
   * tag, ids }] } with the largest group first and the counts with no clear tag (key '') last.
   */
  function splitByTag(points, texts, opts) {
    opts = opts || {};
    var tags = tagTexts(texts), by = {}, order = [], idx = null, led = 0;
    (points || []).forEach(function (p) {
      var sz = p.sz > 0 ? p.sz : (opts.size || 14), t = tagNear(tags, [p.x, p.y], sz, opts.reach);
      if (!t && opts.segs) { idx = idx || leaderIndex(opts.segs); t = tagByLeader(tags, idx, [p.x, p.y], sz, opts.reach); if (t) led++; }
      var k = t ? t.key : '';
      if (!by[k]) { by[k] = { key: k, tag: t ? t.tag : '', ids: [], byLeader: 0 }; order.push(k); }
      by[k].ids.push(p.id); if (t && t.via) by[k].byLeader++;
    });
    var groups = order.map(function (k) { return by[k]; }).sort(function (a, b) { return (a.key === '') - (b.key === '') || b.ids.length - a.ids.length || (a.key < b.key ? -1 : 1); });
    return { groups: groups, byLeader: led };
  }
  /** What a schedule lists, from its title and column names: 'door', 'window', 'finish', 'equipment' (fixtures, fans, units, panels: anything with marks) or 'other'. */
  function scheduleKind(title, header) {
    var t = String(title || '').toUpperCase(), hdr = (header || []).join(' | ').toUpperCase();
    if (/WINDOW|STOREFRONT|GLAZ|CURTAIN ?WALL|LOUVER/.test(t)) return 'window';
    if (/\bDOORS?\b|HARDWARE|FRAME SCHEDULE/.test(t)) return 'door';
    if (/FINISH/.test(t)) return 'finish';
    if (/\bDOOR\b|\bH(AR)?DW|HDWR/.test(hdr) && !/EQUIP|FIXTURE|\bFANS?\b|PANEL/.test(t)) return 'door';
    if (/EQUIP|\bFANS?\b|PUMP|\bUNITS?\b|\bAHU|\bRTU|\bVAV|DIFFUSER|GRILLE|FIXTURE|LUMINAIRE|LIGHT|PANEL|APPLIANCE|ACCESSOR|HEATER|BOILER|CHILLER/.test(t)) return 'equipment';
    if (/\bCFM\b|\bMCA\b|\bMOCP\b|\bMBH\b|\bWATT|\bLAMP/.test(hdr)) return 'equipment';
    return 'other';
  }
  var SCHED_FIELDS = {
    window: [['width', /^W(IDTH)?\.?$|\bWIDTH\b/], ['height', /^H(EIGH)?T?\.?$|^HGT\.?$|\bHEIGHT\b/], ['type', /\bTYPE\b|STYLE|OPERATION/], ['glazing', /GLAZ|GLASS/], ['frame', /FRAME|MATERIAL/], ['qty', /^(QTY\.?|QUANTITY|COUNT|NO\.? REQ)/], ['remarks', /REMARK|NOTE|COMMENT/]],
    equipment: [['description', /DESC|SERVICE|\bITEM\b|\bNAME\b|\bTYPE\b/], ['manufacturer', /MANUF|\bMFR|\bMAKE\b/], ['model', /MODEL|CAT(ALOG)?\.? ?(NO|#)/], ['qty', /^(QTY\.?|QUANTITY|COUNT|NO\.? REQ)/], ['cfm', /\bCFM\b/], ['volts', /VOLT/], ['phase', /PHASE|^PH\.?$/], ['mca', /\bMCA\b/], ['mocp', /\bMOCP\b/], ['hp', /^HP$|\bHORSE/], ['watts', /WATT/], ['location', /LOCATION|SERVES|\bAREA\b/], ['remarks', /REMARK|NOTE|COMMENT/]]
  };
  /**
   * A door, window or equipment schedule read into rows by its marks. table: { rows } with the heading row first.
   * The mark is the column headed NO., NUMBER, MARK, TAG, SYMBOL or DESIGNATION, else the one headed for the thing
   * itself, else TYPE, else the first. Returns { kind, rows: [{ mark, ...fields }], fields: [names read], columns }
   * or null when no row has a mark. A door schedule is read as doorSchedule reads it.
   */
  function markSchedule(table, kind) {
    if (!table || !table.rows || table.rows.length < 2) return null;
    if (kind === 'door') { var d = doorSchedule(table); return d ? { kind: 'door', rows: d.doors, fields: ['width', 'height', 'type', 'hardware'].filter(function (f) { return d.columns[f] >= 0; }), columns: d.columns } : null; }
    var spec = SCHED_FIELDS[kind]; if (!spec) return null;
    var hd = scheduleHeader(table.rows), hdr = hd.header, find = function (re, not) { for (var i = 0; i < hdr.length; i++) if (i !== not && re.test(hdr[i])) return i; return -1; };
    var m = find(/^(\w+ )?(NO\.?|NUMBER|NUM\.?|MARK|TAG|#|SYMBOL|DESIGNATION|ID)$/); if (m < 0) m = find(/^(WINDOW|UNIT|FIXTURE|EQUIP(MENT)?)$/); if (m < 0) m = find(/^TYPE$/); if (m < 0) m = 0;
    var cols = { mark: m }, fields = [];
    spec.forEach(function (f) { var i = find(f[1], m); if (i >= 0 && !Object.keys(cols).some(function (k) { return cols[k] === i; })) { cols[f[0]] = i; fields.push(f[0]); } });
    var cell = function (r, i) { return i >= 0 && r[i] !== undefined ? String(r[i]).replace(/\s+/g, ' ').trim() : ''; }, rows = [], seen = {};
    table.rows.slice(hd.start).forEach(function (r) {
      var mark = cell(r, m).toUpperCase(); if (!/^[A-Z0-9][A-Z0-9.\-\/ ]{0,11}$/.test(mark) || !(/\d/.test(mark) || mark.length <= 3) || seen[mark]) return;
      seen[mark] = 1; var row = { mark: mark }; fields.forEach(function (f) { row[f] = f === 'width' || f === 'height' ? tidyDim(cell(r, cols[f])) : cell(r, cols[f]); }); rows.push(row);
    });
    return rows.length ? { kind: kind, rows: rows, fields: fields, columns: cols } : null;
  }
  /**
   * A schedule's marks against the plans. rows: [{ mark, hardware, width, qty }]. sheets: [{ id, texts, skip: [boxes
   * not to look in, the schedules themselves], look: function (box) giving { bubble, swingFt } from the linework round
   * a piece of text (optional), swings: [[x0, y0, x1, y1]] door swings hinge to strike (optional), pxPerFt }].
   * A mark is found where a piece of text is exactly it. Each place is then sorted:
   *   tag   it is drawn in a mark of its own (a circle, oval, hexagon or diamond) or, for a door, beside a door swing
   *   room  a line of words stands straight above it, as a room name stands above its number
   *   bare  neither
   * A mark found as a tag anywhere is counted at its tags only. One found only bare is counted there and listed as
   * unsure. One found only as a room number is not counted. A mark that is a lone letter or a plain number of one or
   * two digits (door 3, window B) is counted only as a tag: bare, it is also a grid line's name, a keynote or a figure. Doors are then paired one to one with the nearest swing within
   * 4 ft, which gives the drawn width, and the swings left over on sheets that carry scheduled doors are listed.
   * A number with a sheet number straight below it is a view callout and is never a tag, and neither is a large number
   * with a smaller scale note beside it, which numbers the view above. Bare marks standing one under another in a
   * column are a list (a room or device list), not places on the plan, and are set aside. Where the tags found are of
   * two kinds (round: a circle or oval; sided: a diamond or hexagon), doors keep the kind that stands nearer the swings
   * and another schedule leaves alone the kind named in opts.avoidShape; when neither can be told, every mark is unsure
   * (mixedShapes). A door drawn on two plans is counted on the plan carrying the most of the schedule's doors.
   * Returns { rows: [{ mark, found, at, rooms, unsure, qty }], missing, repeated, roomOnly, unsure, short, widthOff,
   * untagged, hardware }.
   */
  var SCALE_NOTE = /^(SCALE\b|N\.?T\.?S\.?$|NOT\s+TO\s+SCALE\b|\d[\d\s\/.]*"\s*=\s*\d)/i;
  /** Marks with nothing drawn round them that run down one column, five or more at list spacing, are rows of a list. */
  function listedMarks(all) {
    var by = {};
    all.forEach(function (hits, i) { hits.forEach(function (q) { if (q.as === 'bare') (by[q.sheetId] = by[q.sheetId] || []).push({ q: q, i: i }); }); });
    Object.keys(by).forEach(function (k) {
      var L = by[k].sort(function (a, b) { return a.q.y - b.q.y; });
      L.forEach(function (s) {
        if (s.q.listed) return; var run = [s], names = {}; names[s.i] = 1;
        L.forEach(function (n) { var last = run[run.length - 1], dy = n.q.y - last.q.y; if (dy > 0.5 * last.q.h && dy < 4 * last.q.h && Math.abs(n.q.x - s.q.x) < 0.8 * s.q.h) { run.push(n); names[n.i] = 1; } });
        if (Object.keys(names).length >= 5) run.forEach(function (n) { n.q.listed = true; });
      });
      L.forEach(function (n) { if (n.q.listed) n.q.as = 'list'; });
    });
    all.forEach(function (hits) { hits.forEach(function (q) { delete q.h; delete q.listed; }); });
  }
  /**
   * Some sets letter a door's number bare beside its swing and keep the drawn marks for keynotes. When one sheet carries
   * most of the schedule bare, and twice as many as stand in drawn marks there, the bare numbers on that sheet are the doors: the
   * drawn marks are set aside and a bare number within 3 ft of a swing is as good as a tag. Returns { sheetId } or null.
   */
  function plainNumbers(all) {
    var bare = {}, drawn = {}, home = null;
    all.forEach(function (hits, i) { hits.forEach(function (q) { var to = q.as === 'bare' ? bare : q.as === 'tag' && q.shape ? drawn : null; if (to) (to[q.sheetId] = to[q.sheetId] || {})[i] = 1; }); });
    var many = function (o, k) { return o[k] ? Object.keys(o[k]).length : 0; };
    Object.keys(bare).forEach(function (k) { if (home === null || many(bare, k) > many(bare, home)) home = k; });
    if (home === null || many(bare, home) < 8 || many(bare, home) < 0.6 * all.length || many(bare, home) < 2 * many(drawn, home)) return null;
    all.forEach(function (hits) { hits.forEach(function (q) { if (q.as === 'tag' && q.shape) q.as = 'other'; else if (q.as === 'bare' && q.nearFt != null && q.nearFt <= 3) q.as = 'tag'; }); });
    return { sheetId: home };
  }
  /** With eight or more doors tagged on one sheet, one or two numbers in a mark on another sheet, with no swing known near them, are that sheet's keynotes. */
  function strayTags(all) {
    var on = {}; all.forEach(function (hits, i) { hits.forEach(function (q) { if (q.as === 'tag') (on[q.sheetId] = on[q.sheetId] || {})[i] = 1; }); });
    var many = function (k) { return Object.keys(on[k]).length; }, top = Object.keys(on).reduce(function (m, k) { return Math.max(m, many(k)); }, 0);
    if (top < 8) return;
    all.forEach(function (hits) { hits.forEach(function (q) { if (q.as === 'tag' && q.nearFt == null && many(q.sheetId) <= 2) q.as = 'bare'; }); });
  }
  function marksOnPlan(rows, sheets, opts) {
    opts = opts || {};
    var door = opts.kind === 'door' || opts.kind === undefined, used = {};
    var joined = {};
    var med = function (v) { v = v.slice().sort(function (p, q) { return p - q; }); return v.length ? v[Math.floor(v.length / 2)] : null; };
    var all = (rows || []).map(function (d) {
      var hits = [];
      (sheets || []).forEach(function (sh) { var T = joined[sh.id] || (joined[sh.id] = joinRuns(sh.texts)); T.forEach(function (t) {
        var stands = markIn(t.str, d.mark); if (!stands) return;
        var b = textBox(t), x = (b[0] + b[2]) / 2, y = (b[1] + b[3]) / 2, hgt = Math.max(1, b[3] - b[1]);
        if (stands === 1) stands = tagMultiplier(T, b);
        if ((sh.skip || []).some(function (k) { return x >= k[0] - 2 && x <= k[2] + 2 && y >= k[1] - 2 && y <= k[3] + 2; })) return;
        // a number with a sheet number straight below it is a view callout (an elevation or section marker), not a tag
        if (T.some(function (q) { if (q === t || !/^[A-Z]{1,3}\d{0,2}[-.]\d{2,3}[A-Z]?$/.test(String(q.str || '').trim().toUpperCase())) return false;
          var qb = textBox(q); return qb[1] >= b[3] - 0.3 * hgt && qb[1] - b[3] < 2.5 * hgt && qb[0] < x && qb[2] > x; })) { hits.push({ sheetId: sh.id, x: x, y: y, as: 'callout' }); return; }
        // a big number with a scale note at its right is the number of the view whose title it stands before
        if (T.some(function (q) { if (q === t || !SCALE_NOTE.test(String(q.str || '').trim())) return false;
          var qb = textBox(q), qh = Math.max(1, qb[3] - qb[1]); return hgt > 1.3 * qh && qb[0] > x && qb[0] - b[2] < 14 * hgt && Math.abs((qb[1] + qb[3]) / 2 - y) < 1.6 * hgt; })) { hits.push({ sheetId: sh.id, x: x, y: y, as: 'callout' }); return; }
        var ev = sh.look ? sh.look(b) : null, as = 'bare', shape = ev && ev.bubble ? (ev.shape || 'round') : undefined;
        if (ev && (ev.bubble || (door && ev.swingFt != null && ev.swingFt < 1.5))) as = 'tag';
        else if (T.some(function (q) {
          if (q === t || /\d/.test(q.str) || String(q.str || '').replace(/[^A-Za-z]/g, '').length < 3) return false;
          var qb = textBox(q); return qb[3] <= b[1] + 0.3 * hgt && b[1] - qb[3] < 2.5 * hgt && qb[0] < x && qb[2] > x;
        })) as = 'room';
        var hit = { sheetId: sh.id, x: x, y: y, as: as }; if (shape) hit.shape = shape; if (ev && ev.swingFt != null) hit.nearFt = ev.swingFt; if (stands > 1) hit.times = stands; hit.h = hgt; hits.push(hit);
      }); });
      return hits;
    });
    listedMarks(all);
    var plain = door ? plainNumbers(all) : null;
    if (door && !plain) strayTags(all);
    // one number can sit in two kinds of mark (door 3 in an oval, window 3 in a diamond). Doors are the kind that stands
    // nearer the door swings; another schedule is told which kind the doors took (opts.avoidShape) and leaves it alone.
    var shapes = { round: 0, sided: 0 }, near = { round: [], sided: [] }, keep = null, mixed = false;
    all.forEach(function (hits) { hits.forEach(function (q) { if (q.as === 'tag' && q.shape) { shapes[q.shape]++; if (q.nearFt != null) near[q.shape].push(q.nearFt); } }); });
    if (shapes.round && shapes.sided) {
      if (!door) { if (opts.avoidShape) keep = opts.avoidShape === 'round' ? 'sided' : 'round'; else mixed = true; }
      else { var mr = med(near.round), ms = med(near.sided); if (mr != null && ms != null && Math.min(mr, ms) < 0.6 * Math.max(mr, ms)) keep = mr < ms ? 'round' : 'sided'; else mixed = true; }
    } else if (!door && opts.avoidShape && shapes[opts.avoidShape]) keep = opts.avoidShape === 'round' ? 'sided' : 'round';
    var out = (rows || []).map(function (d, di) {
      var hits = all[di], other = 0;
      if (keep) hits = hits.filter(function (q) { var drop = q.as === 'tag' && q.shape && q.shape !== keep; if (drop) other++; return !drop; });
      other += hits.filter(function (q) { return q.as === 'other'; }).length;
      var tags = hits.filter(function (q) { return q.as === 'tag'; }), bare = hits.filter(function (q) { return q.as === 'bare'; }), rooms = hits.filter(function (q) { return q.as === 'room'; }).length, lettersOnly = !/\d/.test(d.mark) || /^\d{1,2}[A-Z]?$/.test(d.mark);
      if (door && !plain && tags.some(function (q) { return q.shape; }) && tags.some(function (q) { return !q.shape; })) {   // the same number in its mark and bare by a swing: the bare one belongs to a room's name (OFFICE 1)
        rooms += tags.filter(function (q) { return !q.shape; }).length; tags = tags.filter(function (q) { return q.shape; });
      }
      if (door && tags.length > 1) {                           // a door has one number: drawn on two plans, it is counted on the plan that carries the most of this schedule's doors
        var on = {}; all.forEach(function (hh) { var seen = {}; hh.forEach(function (q) { if (q.as === 'tag' && (!keep || !q.shape || q.shape === keep) && !seen[q.sheetId]) { seen[q.sheetId] = 1; on[q.sheetId] = (on[q.sheetId] || 0) + 1; } }); });
        var home = tags.map(function (q) { return q.sheetId; }).sort(function (p, q) { return on[q] - on[p]; })[0], here = tags.filter(function (q) { return q.sheetId === home; });
        if (here.length < tags.length) { var also = tags.length - here.length; tags = here; }
      }
      if (plain && !tags.length && bare.some(function (q) { return q.sheetId === plain.sheetId; })) { var kept = bare.filter(function (q) { return q.sheetId === plain.sheetId; }); if (kept.length < bare.length) also = bare.length - kept.length; bare = kept; }
      var at = tags.length ? tags : (lettersOnly ? [] : bare), row = { mark: d.mark, type: d.type, hardware: d.hardware, found: at.reduce(function (t, q) { return t + (q.times || 1); }, 0), places: at.length, at: at, rooms: tags.length ? rooms + bare.length : rooms };
      if (also) row.alsoOn = also; if (other) row.otherMark = other;
      var co = hits.filter(function (q) { return q.as === 'callout'; }).length; if (co) row.callouts = co;
      var li = hits.filter(function (q) { return q.as === 'list'; }).length; if (li) row.listed = li;
      if ((!tags.length && at.length) || (mixed && tags.length)) row.unsure = true;
      if (!at.length && (rooms || (lettersOnly && bare.length))) row.roomOnly = true;
      var q = parseInt(d.qty, 10); if (q > 0) row.qty = q;
      return row;
    });
    var res = { rows: out, missing: out.filter(function (r) { return !r.found; }).map(function (r) { return r.mark; }), repeated: out.filter(function (r) { return r.places > 1 && !r.qty; }).map(function (r) { return r.mark; }),
      roomOnly: out.filter(function (r) { return r.roomOnly; }).map(function (r) { return r.mark; }), unsure: out.filter(function (r) { return r.unsure; }).map(function (r) { return r.mark; }),
      short: out.filter(function (r) { return r.qty && r.found !== r.qty; }).map(function (r) { return { mark: r.mark, scheduled: r.qty, found: r.found }; }), widthOff: [], untagged: [], shapes: shapes, shape: keep || (shapes.round && !shapes.sided ? 'round' : shapes.sided && !shapes.round ? 'sided' : null), mixedShapes: mixed };
    if (door) {
      var pairs = [], bySheet = {}; (sheets || []).forEach(function (sh) { bySheet[sh.id] = sh; });
      out.forEach(function (r, ri) { r.at.forEach(function (p, pi) { var sh = bySheet[p.sheetId]; if (!sh || !sh.swings || !(sh.pxPerFt > 0)) return; used[sh.id] = used[sh.id] || {};
        sh.swings.forEach(function (s, si) { var dd = distToSegment(p.x, p.y, s[0], s[1], s[2], s[3]); if (dd <= 4 * sh.pxPerFt) pairs.push({ d: dd, ri: ri, pi: pi, sid: sh.id, si: si, ft: Math.hypot(s[2] - s[0], s[3] - s[1]) / sh.pxPerFt }); }); }); });
      pairs.sort(function (a, b) { return a.d - b.d; }).forEach(function (pr) { var p = out[pr.ri].at[pr.pi]; if (p.swingFt != null || used[pr.sid][pr.si]) return; used[pr.sid][pr.si] = 1; p.swingFt = Math.round(pr.ft * 100) / 100; });
      out.forEach(function (r, ri) {
        var ws = rows[ri] && rows[ri].width, wf = ws && /['"]/.test(ws) ? parseLength(ws) : null; if (!(wf > 0)) return;
        r.at.forEach(function (p) { if (p.swingFt == null) return; var leaf = Math.abs(p.swingFt - wf) <= 0.34 || (wf >= 5 && Math.abs(p.swingFt - wf / 2) <= 0.34); if (!leaf) res.widthOff.push({ mark: r.mark, scheduled: rows[ri].width, drawnFt: p.swingFt }); });
      });
      Object.keys(used).forEach(function (sid) { var sh = bySheet[sid]; sh.swings.forEach(function (s, si) { var wft = Math.hypot(s[2] - s[0], s[3] - s[1]) / sh.pxPerFt; if (!used[sid][si] && wft >= 1.9 && wft <= 4.2) res.untagged.push({ sheetId: sh.id, x: (s[0] + s[2]) / 2, y: (s[1] + s[3]) / 2, widthFt: Math.round(Math.hypot(s[2] - s[0], s[3] - s[1]) / sh.pxPerFt * 100) / 100 }); }); });
      var sets = {}; out.forEach(function (r) { var k = r.hardware || ''; (sets[k] = sets[k] || { set: k, doors: 0, found: 0 }); sets[k].doors++; if (r.found) sets[k].found++; });
      res.hardware = Object.keys(sets).sort().map(function (k) { return sets[k]; });
      var kinds = {}; out.forEach(function (r) { var k = r.type || ''; (kinds[k] = kinds[k] || { type: k, doors: 0, found: 0 }); kinds[k].doors++; if (r.found) kinds[k].found++; });
      res.types = Object.keys(kinds).sort().map(function (k) { return kinds[k]; });
      res.noHardware = !(rows || []).some(function (r) { return r.hardware; });   // a schedule with no hardware sets is grouped by door type instead
    }
    return res;
  }
  /**
   * The plans doors and windows are looked for on. list: [{ label, ... }]. Where the set has architectural plans, the
   * plans of the other trades show the same doors again among keynotes of their own, so they are left out; a roof,
   * framing or foundation plan (title: what the sheet's kind was read from) is left out where there is another plan.
   */
  function openingPlans(list) {
    var arch = (list || []).filter(function (q) { return /^(Architectural|Interiors)$/.test(disciplineOf(q.label) || ''); });
    var mine = arch.length ? (list || []).filter(function (q) { return !/^(Mechanical|Electrical|Plumbing|Fire protection|Fire alarm|Structural|Civil|Landscape|Telecom)$/.test(disciplineOf(q.label) || ''); }) : (list || []);
    var floors = mine.filter(function (q) { return !/\b(ROOF|FRAMING|FOUNDATION)\b/i.test(q.title || '') || /\bFLOOR\s+PLAN/i.test(q.title || ''); });
    return floors.length ? floors : mine;
  }
  /** A door schedule against the plans: marksOnPlan for doors. */
  function doorsOnPlan(doors, sheets) { return marksOnPlan(doors, sheets, { kind: 'door' }); }
  /**
   * What changed between two issues of one schedule, by mark. a: the earlier { rows: [{ mark, ...fields }] }, b: the
   * later. Returns { added: [marks], removed: [marks], changed: [{ mark, fields: [{ field, from, to }] }], same }.
   * A field only one issue has a column for is not a change.
   */
  function scheduleDiff(a, b) {
    var A = {}, B = {}, out = { added: [], removed: [], changed: [], same: 0 }, norm = function (v) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().toUpperCase(); };
    ((a && a.rows) || []).forEach(function (r) { A[r.mark] = r; }); ((b && b.rows) || []).forEach(function (r) { B[r.mark] = r; });
    Object.keys(A).forEach(function (m) { if (!B[m]) out.removed.push(m); });
    ((b && b.rows) || []).forEach(function (r) {
      var o = A[r.mark]; if (!o) { out.added.push(r.mark); return; }
      var f = Object.keys(r).filter(function (k) { return k !== 'mark' && k in o && norm(o[k]) !== norm(r[k]); }).map(function (k) { return { field: k, from: o[k], to: r[k] }; });
      if (f.length) out.changed.push({ mark: r.mark, fields: f }); else out.same++;
    });
    return out;
  }
  function findFinishSchedule(texts, lines, segs) {
    if (segs) {
      var heads = lines.filter(function (l) { return /\b(ROOM )?FINISH SCHEDULE\b/i.test(l.text) && l.text.length < 60; }), got = [];
      heads.forEach(function (hd) { var t = tableFromRules(texts, segs, { x: hd.x, y: hd.y, w: hd.w, h: hd.h }); if (t && !got.some(function (g) { return Math.abs(g.t.box[1] - t.box[1]) < 2 && Math.abs(g.t.box[0] - t.box[0]) < 2; })) got.push({ t: t, title: hd.text.trim(), y: hd.y, h: hd.h }); });
      if (got.length) {
        var first = got[0], sameHead = function (g) { return g.t.cols === first.t.cols && g.t.rows[0].join('|').toUpperCase() === first.t.rows[0].join('|').toUpperCase(); }, all = got.filter(sameHead);
        var rws = first.t.rows.slice(), bx = [first.t.box[0], first.y - first.h * 1.2, first.t.box[2], first.t.box[3]];
        all.slice(1).forEach(function (g) { rws = rws.concat(g.t.rows.slice(1)); bx = [Math.min(bx[0], g.t.box[0]), Math.min(bx[1], g.y - g.h * 1.2), Math.max(bx[2], g.t.box[2]), Math.max(bx[3], g.t.box[3])]; });
        var base = function (t) { return t.replace(/\s*[-\u2013:]\s*[^-\u2013:]+$/, '').trim(); }, part = function (t) { var m = t.match(/[-\u2013:]\s*([^-\u2013:]+)$/); return m ? m[1].trim() : ''; };
        var title = all.length > 1 && all.every(function (g) { return base(g.title) === base(first.title) && part(g.title); }) ? base(first.title) + ' (' + all.map(function (g) { return part(g.title); }).join(', ') + ')' : first.title;
        return { rows: rws, box: bx, title: title, ruled: true, tables: all.length };
      }
    }
    return findFinishScheduleByText(texts, lines);
  }
  function findFinishScheduleByText(texts, lines) {
    var head = lines.filter(function (l) { return /\b(ROOM )?FINISH SCHEDULE\b/i.test(l.text) && l.text.length < 60; })[0];
    if (!head) return null;
    var below = lines.filter(function (l) { return l.y > head.y + head.h * 0.3 && l.x + l.w > head.x - head.h * 2; }).sort(function (a, b) { return a.y - b.y; });
    if (below.length < 2) return null;
    // rows keep a steady pitch; the table ends at the first gap well beyond it
    var ys = [], i; below.forEach(function (l) { if (!ys.length || l.y - ys[ys.length - 1] > l.h * 0.5) ys.push(l.y); });
    if (ys.length < 2) return null;
    // heading rows can be uneven (two-line column titles), so the pitch is the middle value of the first gaps
    var gaps = []; for (i = 1; i < Math.min(ys.length, 16); i++) gaps.push(ys[i] - ys[i - 1]);
    var pitch = median(gaps), end = ys[0];
    for (i = 1; i < ys.length; i++) { if (ys[i] - ys[i - 1] > pitch * 2.4) break; end = ys[i]; }
    var inRows = below.filter(function (l) { return l.y <= end + 0.5 && l.y - head.y < (end - head.y) + 1; });
    // columns start at the heading's left edge and run as far as the rows do, without jumping a wide blank
    // the table's own lettering sets the yardstick: a blank wider than eight text heights is the gap to the next table.
    // The heading may be centred over the table, so the columns are grown outward from the text under it, both ways
    inRows.sort(function (a, b) { return a.x - b.x; });
    var hgt = median(inRows.map(function (l) { return l.h; })) || head.h, mid = head.x + head.w / 2, x0 = mid, x1 = mid, grew = true;
    while (grew) {
      grew = false;
      inRows.forEach(function (l) {
        var lx1 = l.x + l.w;
        if (l.x <= x1 + hgt * 8 && lx1 >= x0 - hgt * 8 && (l.x < x0 || lx1 > x1)) { x0 = Math.min(x0, l.x); x1 = Math.max(x1, lx1); grew = true; }
      });
    }
    var box = { x0: x0 - 4, y0: head.y + head.h * 0.5, x1: x1 + 4, y1: end + 3 };
    var t = tableFromItems(texts, box);
    if (!t || t.rows.length < 3 || t.cols < 3) return null;
    var rows = t.rows, numCol = -1, bestN = 0, c, r;
    // a first column that reads "101 MECHANICAL" is the number and the name set close together: make it two columns
    var lead = rows.filter(function (row) { var mm = String(row[0] || '').match(/^(\S+)\s+\S/); return mm && roomNumberLike(mm[1]); }).length;
    if (lead >= 2 && lead >= rows.length * 0.5) {
      rows = rows.map(function (row) {
        var cell = String(row[0] || ''), mm = cell.match(/^(\S+)\s+(.*)$/), hd = cell.match(/^(ROOM\s*#|ROOM NO\.?|RM\.?\s*(NO\.?|#)?|NO\.?|#)\s+(.+)$/i);
        if (mm && roomNumberLike(mm[1])) return [mm[1], mm[2]].concat(row.slice(1));
        if (hd) return [hd[1], hd[3]].concat(row.slice(1));
        return [cell, ''].concat(row.slice(1));
      });
      t = { rows: rows, cols: t.cols + 1 };
    }
    // column titles on two or three lines become one heading row: everything above the first row that starts with a room number
    for (c = 0; c < t.cols; c++) { var n = 0; for (r = 0; r < rows.length; r++) if (roomNumberLike(rows[r][c] || '')) n++; if (n > bestN) { bestN = n; numCol = c; } }
    if (numCol >= 0 && bestN >= 2) {
      var d = 0; while (d < rows.length && !roomNumberLike(rows[d][numCol] || '')) d++;
      if (d > 1) {
        var headRow = []; for (c = 0; c < t.cols; c++) { var parts = []; for (r = 0; r < d; r++) if ((rows[r][c] || '').trim()) parts.push(rows[r][c].trim()); headRow.push(parts.join(' ')); }
        rows = [headRow].concat(rows.slice(d));
      }
    }
    return { rows: rows, box: [box.x0, head.y - head.h * 1.2, box.x1, box.y1], title: head.text.trim() };
  }

  /* ---------- a second read by a language model: what it is asked, and how far its answer is trusted ---------- */

  /** Pull the first JSON array or object out of a model's reply, which may wrap it in prose or a code fence. */
  function jsonFromReply(text) {
    var t = String(text || ''), tries = [['[', ']'], ['{', '}']];
    for (var k = 0; k < tries.length; k++) {
      var a = t.indexOf(tries[k][0]), b = t.lastIndexOf(tries[k][1]);
      if (a >= 0 && b > a) { try { return JSON.parse(t.slice(a, b + 1)); } catch (e) { /* try the other shape */ } }
    }
    return null;
  }
  var REVIEW_KINDS = { missing: 'Missing information', conflict: 'Conflict', undetermined: 'Undetermined item', reference: 'Reference to check', scope: 'Scope gap', other: 'Note' };

  /** The request for one batch of text lines. docs: [{id, text}], ids like S2L14. */
  function reviewPrompt(sheetNames, docs) {
    return 'You are checking construction drawings for an estimator before bid day. Below are text lines taken from the sheets, each with an id.\n' +
      'List problems the estimator should raise with the design team: information that is missing or marked to be determined, notes that conflict with each other, ' +
      'references to sheets, details or specifications that the lines do not show, and scope that is unclear about who provides it.\n' +
      'Rules: use only what the lines say. Every finding must name the id of the one line it rests on. Do not report ordinary notes. At most 8 findings; return [] if there are none.\n' +
      'Reply with JSON only, an array of objects: {"line": "S1L12", "kind": "missing|conflict|undetermined|reference|scope|other", "issue": "under 20 words", "question": "the RFI question, one sentence"}\n\n' +
      'Sheets:\n' + sheetNames.join('\n') + '\n\nText lines:\n' + docs.map(function (d) { return d.id + ': ' + String(d.text).slice(0, 220); }).join('\n');
  }
  /**
   * Turn the reply into findings. A finding that cites a line the model was not given is dropped, and so is one
   * with no issue text. Each survivor is compared with the rule checks: when a rule check flagged the same line,
   * both agree and the finding is rated confirmed; otherwise it rests on the model alone and says so.
   */
  function parseReview(text, validIds, ruleLineIds) {
    var arr = jsonFromReply(text), out = [], dropped = 0, seen = {};
    if (!Array.isArray(arr)) return { findings: [], dropped: 0, unreadable: !!String(text || '').trim() };
    arr.slice(0, 12).forEach(function (f) {
      var id = f && String(f.line || '').replace(/[\[\]\s]/g, ''), issue = f && String(f.issue || '').trim();
      if (!id || !validIds[id] || !issue || seen[id + issue]) { dropped++; return; }
      seen[id + issue] = 1;
      var kind = REVIEW_KINDS[String(f.kind || '').toLowerCase()] ? String(f.kind).toLowerCase() : 'other';
      out.push({ line: id, kind: kind, label: REVIEW_KINDS[kind], issue: issue.slice(0, 200), question: String(f.question || '').trim().slice(0, 400), agree: !!(ruleLineIds && ruleLineIds[id]) });
    });
    out.sort(function (x, y) { return (y.agree ? 1 : 0) - (x.agree ? 1 : 0); });
    return { findings: out, dropped: dropped, unreadable: false };
  }
  /** Split the set's lines into requests of a bounded size, and say what the run will send before it starts. */
  function reviewBatches(docs, maxChars) {
    maxChars = maxChars || 14000;
    var batches = [], cur = [], n = 0, total = 0;
    docs.forEach(function (d) {
      var len = Math.min(220, String(d.text).length) + d.id.length + 3;
      if (n + len > maxChars && cur.length) { batches.push(cur); cur = []; n = 0; }
      cur.push(d); n += len; total += len;
    });
    if (cur.length) batches.push(cur);
    return { batches: batches, lines: docs.length, chars: total, tokens: Math.round((total + batches.length * 1100) / 4) };
  }

  /* ---------- the in-app agent: what it is told, and what of its reply is accepted ---------- */

  /**
   * One turn of the agent. tools: [{name, args, does}], state: text describing the sheets and items,
   * steps: [{tool, args, result}] so far. The model picks one tool or finishes.
   */
  function agentPrompt(goal, tools, state, steps, maxSteps, note) {
    return 'You are the takeoff assistant inside a construction estimating app. The estimator asked:\n"' + String(goal).slice(0, 600) + '"\n\n' +
      'You work by calling the app\'s tools, one per reply. After each call you are shown its result.\n' +
      'Rules:\n- Everything a tool measures is left pending for the estimator to approve. You cannot approve work, set a scale, change prices or delete anything.\n' +
      '- Use only what tool results say. Never state a quantity a tool did not return.\n' +
      '- If a tool says a sheet has no confirmed scale, stop and ask the estimator to set it.\n' +
      '- Do not repeat a call that already ran. Finish in at most ' + maxSteps + ' calls, and finish early when the request is done or cannot be done.\n\n' +
      'Tools:\n' + tools.map(function (t) { return '- ' + t.name + ' ' + t.args + ': ' + t.does; }).join('\n') + '\n\n' +
      'The set right now:\n' + state + '\n\n' +
      'Calls so far:\n' + (steps.length ? steps.map(function (st, i) { return (i + 1) + '. ' + st.tool + ' ' + JSON.stringify(st.args || {}) + ' -> ' + JSON.stringify(st.result).slice(0, 1400); }).join('\n') : '(none yet)') + '\n\n' +
      (note ? note + '\n\n' : '') +
      'Reply with JSON only. To call a tool: {"say": "one short sentence on what you are doing", "tool": "name", "args": {}}\n' +
      'To finish: {"say": "what was done, what waits in Review, and what could not be done, under 80 words", "done": true}';
  }
  /** Accepts a reply only if it is one JSON object that finishes or names a tool the app offers. */
  function parseAgentReply(text, toolNames) {
    var o = jsonFromReply(text);
    if (Array.isArray(o)) o = o[0];
    if (!o || typeof o !== 'object') return { error: 'not JSON' };
    var say = String(o.say || '').trim().slice(0, 600);
    if (o.done === true || o.done === 'true') return { done: true, say: say || 'Finished.' };
    var tool = String(o.tool || '').trim();
    if (!tool) return { error: 'no tool named' };
    if (toolNames.indexOf(tool) < 0) return { error: 'unknown tool ' + tool.slice(0, 40), say: say };
    return { tool: tool, args: o.args && typeof o.args === 'object' && !Array.isArray(o.args) ? o.args : {}, say: say };
  }

  /** The request for a scope summary, and the check that every statement in the reply cites a line that exists. */
  function scopePrompt(sheetNames, docs, takeoff) {
    return 'You are drafting a scope summary for a construction estimator from the text on a drawing set.\n' +
      'Group the work by trade (for example Demolition, Concrete, Framing and drywall, Doors and hardware, Finishes, Mechanical, Electrical, Plumbing). ' +
      'Under each trade give short bullets of what the drawings call for. Use only the lines below. After every bullet cite the id of the line it rests on in double square brackets, like [[S1L12]]. ' +
      'Leave out a trade the lines say nothing about. End with a section named Open questions listing what the lines leave undetermined, each with its citation.\n' +
      'Plain text only: a trade name on its own line, then bullets starting with "- ". Under 300 words.\n\nSheets:\n' + sheetNames.join('\n') +
      (takeoff ? '\n\nMeasured so far:\n' + takeoff : '') + '\n\nText lines:\n' + docs.map(function (d) { return d.id + ': ' + String(d.text).slice(0, 220); }).join('\n');
  }
  function checkCitations(text, validIds) {
    var bullets = 0, cited = 0, bad = 0;
    String(text || '').split('\n').forEach(function (ln) {
      if (!/^\s*[-•*]\s+/.test(ln)) return;
      bullets++;
      var ids = ln.match(/\[\[(S\d+L\d+)\]\]/g) || [], good = ids.filter(function (c) { return validIds[c.slice(2, -2)]; });
      if (good.length) cited++;
      bad += ids.length - good.length;
    });
    return { bullets: bullets, cited: cited, uncited: bullets - cited, invented: bad };
  }

  /* ---------- bid leveling ---------- */

  /**
   * What one cell of a bid tab means. A number is a price (a figure in brackets is a credit). "incl" means the
   * scope is carried in another line of the same bid, so nothing is added. Blank, "excl", "NIC" or "no bid"
   * means the bidder left the scope out, and leveling has to plug it.
   */
  function parseBidCell(raw) {
    var t = String(raw == null ? '' : raw).trim();
    if (!t) return { status: 'missing' };
    if (/^(incl\.?|included|inc\.?|w\/ ?above|with above|in base|by others in base)$/i.test(t)) return { status: 'included' };
    if (/^(excl\.?|excluded|nic|n\.i\.c\.?|not included|no bid|n\/?a|none|-+|by owner|by others)$/i.test(t)) return { status: 'missing', said: t };
    var neg = /^\(.*\)$/.test(t) || /^-/.test(t), n = parseFloat(t.replace(/[^0-9.]/g, ''));
    if (!isFinite(n) || !/\d/.test(t) || /[a-z]{3,}/i.test(t.replace(/usd/i, ''))) return { status: 'unclear', said: t };
    return { status: 'priced', amount: neg ? -n : n };
  }
  function median(a) { var b = a.slice().sort(function (x, y) { return x - y; }), n = b.length; return n ? (n % 2 ? b[(n - 1) / 2] : (b[n / 2 - 1] + b[n / 2]) / 2) : 0; }

  /**
   * Level bids. lines: [{id, name, estimate}], bidders: [{id, name, cells: {lineId: raw text}, stated}].
   * opts.plug says what a missing scope is filled with: 'high' (the highest price any other bidder gave for
   * that line, the usual conservative choice), 'average', or 'estimate' (your own number).
   * Nothing is plugged without a basis: a line no one priced and with no estimate stays open and is reported.
   */
  function levelBids(lines, bidders, opts) {
    var plugBy = (opts && opts.plug) || 'high', outLines = [], by = {};
    bidders.forEach(function (b) { by[b.id] = { id: b.id, name: b.name, asBid: 0, plugs: 0, leveled: 0, missing: 0, open: 0, unclear: 0, flags: 0, stated: b.stated == null || b.stated === '' ? null : +b.stated }; });
    lines.forEach(function (ln) {
      var cells = {}, priced = [];
      bidders.forEach(function (b) { var c = parseBidCell((b.cells || {})[ln.id]); cells[b.id] = c; if (c.status === 'priced' && c.amount > 0) priced.push(c.amount); });
      var est = +ln.estimate > 0 ? +ln.estimate : null, lo = priced.length ? Math.min.apply(null, priced) : null, hi = priced.length ? Math.max.apply(null, priced) : null;
      var avg = priced.length ? priced.reduce(function (x, y) { return x + y; }, 0) / priced.length : null, med = median(priced);
      bidders.forEach(function (b) {
        var c = cells[b.id], t = by[b.id];
        if (c.status === 'priced') {
          t.asBid += c.amount;
          // a price far from the others usually means a different scope, not a bargain
          if (priced.length >= 3 && c.amount > 0 && med > 0) { if (c.amount < med * 0.5) c.flag = 'low'; else if (c.amount > med * 2) c.flag = 'high'; }
          if (c.flag) t.flags++;
        } else if (c.status === 'missing' || c.status === 'unclear') {
          var others = [];
          bidders.forEach(function (o) { var oc = cells[o.id]; if (o.id !== b.id && oc.status === 'priced' && oc.amount > 0) others.push(oc.amount); });
          var plug = null, basis = '';
          if (plugBy === 'estimate' && est != null) { plug = est; basis = 'estimate'; }
          else if (others.length) {
            if (plugBy === 'average') { plug = others.reduce(function (x, y) { return x + y; }, 0) / others.length; basis = 'average of ' + others.length; }
            else { plug = Math.max.apply(null, others); basis = 'highest of ' + others.length; }
          } else if (est != null) { plug = est; basis = 'estimate'; }
          if (c.status === 'unclear') t.unclear++; else t.missing++;
          if (plug == null) { c.open = true; t.open++; } else { c.plug = plug; c.basis = basis; t.plugs += plug; }
        }
      });
      outLines.push({ id: ln.id, name: ln.name, estimate: est, low: lo, high: hi, average: avg, spreadPct: lo ? (hi - lo) / lo * 100 : null, priced: priced.length, cells: cells });
    });
    var list = bidders.map(function (b) {
      var t = by[b.id]; t.leveled = t.asBid + t.plugs;
      t.statedGap = t.stated != null && isFinite(t.stated) ? t.stated - t.asBid : null;      // their total against the sum of their own lines
      return t;
    });
    function rank(key, out) {
      var order = list.slice().sort(function (x, y) { return x[key] - y[key]; });
      order.forEach(function (t, i) { t[out] = i + 1; });
      return order.length ? order[0] : null;
    }
    var apparent = rank('asBid', 'rankAsBid'), low = rank('leveled', 'rank');
    var estTotal = lines.reduce(function (x, l) { return x + (+l.estimate > 0 ? +l.estimate : 0); }, 0);
    return { lines: outLines, bidders: list, apparentLow: apparent ? apparent.id : null, leveledLow: low ? low.id : null, changed: !!(apparent && low && apparent.id !== low.id),
      estimate: estTotal, plug: plugBy, complete: list.every(function (t) { return !t.open && !t.unclear; }) };
  }

  /**
   * A bid tab as rows of cells (from CSV or a spreadsheet): the first column is the scope, a column headed
   * Estimate or Budget is yours, every other column is a bidder. A Total row is kept as that bidder's stated
   * total, so it can be checked against the sum of the lines.
   */
  function bidsFromRows(rows) {
    rows = (rows || []).filter(function (r) { return r && r.some(function (c) { return String(c == null ? '' : c).trim(); }); });
    if (rows.length < 2) return { error: 'The file needs a header row and at least one scope line.' };
    var head = rows[0].map(function (c) { return String(c == null ? '' : c).trim(); }), estCol = -1, cols = [];
    for (var i = 1; i < head.length; i++) {
      if (!head[i]) continue;
      if (estCol < 0 && /^(estimate|budget|our (number|estimate)|engineer'?s estimate|in-?house)$/i.test(head[i])) estCol = i; else cols.push(i);
    }
    if (!cols.length) return { error: 'No bidder columns found. Put the scope in the first column and one bidder per column after it.' };
    var bidders = cols.map(function (c, k) { return { id: 'b' + (k + 1), name: head[c], cells: {}, stated: null }; }), lines = [], n = 0;
    rows.slice(1).forEach(function (r) {
      var name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) return;
      if (/^(grand |bid |base bid )?total\b/i.test(name)) { cols.forEach(function (c, k) { var p = parseBidCell(r[c]); if (p.status === 'priced') bidders[k].stated = p.amount; }); return; }
      if (/^sub-?total\b/i.test(name)) return;
      var id = 'l' + (++n), est = estCol >= 0 ? parseBidCell(r[estCol]) : null;
      lines.push({ id: id, name: name, estimate: est && est.status === 'priced' ? est.amount : null });
      cols.forEach(function (c, k) { var raw = String(r[c] == null ? '' : r[c]).trim(); if (raw) bidders[k].cells[id] = raw; });
    });
    if (!lines.length) return { error: 'No scope lines found under the header row.' };
    return { lines: lines, bidders: bidders };
  }

  /* ---------- schedules: text inside a box -> rows and columns ---------- */

  /**
   * Rows come from baselines that line up; columns from vertical gaps that stay empty in every row.
   * A row with an empty first cell that sits close under the one above is treated as wrapped text.
   */
  function tableFromItems(items, box) {
    var inside = items.filter(function (t) {
      var cx = t.x + (t.w || 0) / 2;
      return t.str && t.str.trim() && cx >= box.x0 && cx <= box.x1 && t.y >= box.y0 && t.y <= box.y1;
    });
    if (inside.length < 2) return { rows: [], cols: 0 };
    var hs = inside.map(function (t) { return t.h || 8; }).sort(function (a, b) { return a - b; });
    var medH = hs[hs.length >> 1];
    var sorted = inside.slice().sort(function (a, b) { return a.y - b.y || a.x - b.x; });
    var rows = [], cur = null;
    sorted.forEach(function (t) {
      if (cur && Math.abs(t.y - cur.y) <= medH * 0.6) cur.items.push(t);
      else { cur = { y: t.y, items: [t] }; rows.push(cur); }
    });
    var x0 = Math.floor(box.x0), n = Math.max(1, Math.ceil(box.x1 - box.x0) + 2), cover = new Uint16Array(n);
    rows.forEach(function (r) {
      var seen = new Uint8Array(n);
      r.items.forEach(function (t) {
        var a = Math.max(0, Math.floor(t.x - x0)), b = Math.min(n - 1, Math.ceil(t.x + (t.w || 0) - x0));
        for (var i = a; i <= b; i++) seen[i] = 1;
      });
      for (var i = 0; i < n; i++) cover[i] += seen[i];
    });
    var minGap = Math.max(3, medH * 0.7), cuts = [], runStart = -1, started = false;
    for (var i = 0; i < n; i++) {
      var empty = cover[i] === 0;
      if (!empty) { if (started && runStart >= 0 && i - runStart >= minGap) cuts.push((runStart + i) / 2 + x0); started = true; runStart = -1; }
      else if (runStart < 0) runStart = i;
    }
    var out = rows.map(function (r) {
      var cells = []; for (var k = 0; k <= cuts.length; k++) cells.push('');
      r.items.sort(function (a, b) { return a.x - b.x; }).forEach(function (t) {
        var cx = t.x + (t.w || 0) / 2, col = 0;
        while (col < cuts.length && cx > cuts[col]) col++;
        cells[col] = cells[col] ? cells[col] + ' ' + t.str.trim() : t.str.trim();
      });
      return { y: r.y, cells: cells };
    });
    var merged = [];
    out.forEach(function (r) {
      var prev = merged[merged.length - 1];
      if (prev && !r.cells[0] && r.y - prev.y < medH * 1.5 && merged.length > 1) {
        r.cells.forEach(function (c, k) { if (c) prev.cells[k] = prev.cells[k] ? prev.cells[k] + ' ' + c : c; });
        prev.y = r.y;
      } else merged.push({ y: r.y, cells: r.cells.slice() });
    });
    return { rows: merged.map(function (r) { return r.cells; }), cols: cuts.length + 1 };
  }

  /* ---------- wall run: follow a straight stretch of ink under a click ---------- */

  function traceRun(ink, W, H, px, py) {
    function at(x, y) { x = Math.round(x); y = Math.round(y); return x >= 0 && y >= 0 && x < W && y < H && ink[y * W + x] === 1; }
    var start = null;
    for (var r = 0; r <= 5 && !start; r++) for (var dy = -r; dy <= r && !start; dy++) for (var dx = -r; dx <= r; dx++) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) === r && at(px + dx, py + dy)) { start = [Math.round(px + dx), Math.round(py + dy)]; break; }
    }
    if (!start) return null;
    function reach(x, y, ux, uy, gap) {
      var d = 0, miss = 0, last = 0, max = W + H;
      while (d < max) {
        d += 0.5;
        if (at(x + ux * d, y + uy * d)) { miss = 0; last = d; }
        else if (++miss > gap * 2) break;
      }
      return last;
    }
    function span(x, y, deg, gap) {
      var a = deg * Math.PI / 180, ux = Math.cos(a), uy = Math.sin(a);
      return [reach(x, y, ux, uy, gap), reach(x, y, -ux, -uy, gap), ux, uy];
    }
    var best = 0, bestLen = -1, deg, sp;
    for (deg = 0; deg < 180; deg += 5) { sp = span(start[0], start[1], deg, 1); if (sp[0] + sp[1] > bestLen) { bestLen = sp[0] + sp[1]; best = deg; } }
    for (deg = best - 4; deg <= best + 4; deg++) { sp = span(start[0], start[1], deg, 1); if (sp[0] + sp[1] > bestLen + 0.01) { bestLen = sp[0] + sp[1]; best = deg; } }
    // centre across the wall thickness, then straighten: a tilted ray through a thick wall is slightly
    // longer than a true one, so re-aim through the wall's centre at two points along the run
    function centre(x, y, deg) {
      var ac = span(x, y, deg + 90, 0), off = (ac[0] - ac[1]) / 2;
      return { x: x + ac[2] * off, y: y + ac[3] * off, t: ac[0] + ac[1] + 1 };
    }
    var c0 = centre(start[0], start[1], best), run = span(c0.x, c0.y, best, 1);
    if (run[0] + run[1] < 8) return null;
    var p1 = centre(c0.x + run[2] * run[0] * 0.6, c0.y + run[3] * run[0] * 0.6, best);
    var p2 = centre(c0.x - run[2] * run[1] * 0.6, c0.y - run[3] * run[1] * 0.6, best);
    var angle = best;
    if (p1.t <= c0.t * 2 + 2 && p2.t <= c0.t * 2 + 2 && Math.hypot(p1.x - p2.x, p1.y - p2.y) > 6) {
      angle = Math.atan2(p1.y - p2.y, p1.x - p2.x) * 180 / Math.PI;
      c0 = { x: (p1.x + p2.x) / 2, y: (p1.y + p2.y) / 2, t: c0.t };
      run = span(c0.x, c0.y, angle, 1);
    }
    // where the run dies into a crossing line, stop at that line's centre, as a centreline takeoff does
    function trim(len, dir) {
      var limit = Math.min(len * 0.4, c0.t * 6 + 10), d = 0;
      while (d < limit) {
        var q = centre(c0.x + dir * run[2] * (len - d), c0.y + dir * run[3] * (len - d), angle);
        if (q.t <= c0.t * 2 + 2) break;
        d += 1;
      }
      return d > 0 && d < limit ? len - d / 2 : len;
    }
    var fwd = trim(run[0], 1), back = trim(run[1], -1);
    return { a: [c0.x - run[2] * back, c0.y - run[3] * back], b: [c0.x + run[2] * fwd, c0.y + run[3] * fwd],
      thickness: c0.t, angle: ((angle % 180) + 180) % 180 };
  }

  /* ---------- compare two sheets ---------- */

  /** Ink present in one sheet with nothing within tol pixels in the other. Regions group nearby changes. */
  function diffMasks(a, b, W, H, tol) {
    tol = tol == null ? 2 : tol;
    var dA = chamfer(a, W, H, 3 * tol + 12), dB = chamfer(b, W, H, 3 * tol + 12), lim = 3 * tol, n = W * H;
    var added = new Uint8Array(n), removed = new Uint8Array(n), addCount = 0, remCount = 0, i;
    var cell = 24, gw = Math.ceil(W / cell), gh = Math.ceil(H / cell), ga = new Uint16Array(gw * gh), gr = new Uint16Array(gw * gh);
    for (i = 0; i < n; i++) {
      if (b[i] && dA[i] > lim) { added[i] = 1; addCount++; ga[((i / W | 0) / cell | 0) * gw + ((i % W) / cell | 0)]++; }
      else if (a[i] && dB[i] > lim) { removed[i] = 1; remCount++; gr[((i / W | 0) / cell | 0) * gw + ((i % W) / cell | 0)]++; }
    }
    var seen = new Uint8Array(gw * gh), regions = [];
    for (var g = 0; g < gw * gh; g++) {
      if (seen[g] || ga[g] + gr[g] < 3) continue;
      var stack = [g], x0 = gw, y0 = gh, x1 = -1, y1 = -1, add = 0, rem = 0;
      seen[g] = 1;
      while (stack.length) {
        var c = stack.pop(), gx = c % gw, gy = (c / gw) | 0;
        add += ga[c]; rem += gr[c];
        if (gx < x0) x0 = gx; if (gx > x1) x1 = gx; if (gy < y0) y0 = gy; if (gy > y1) y1 = gy;
        for (var oy = -1; oy <= 1; oy++) for (var ox = -1; ox <= 1; ox++) {
          var nx = gx + ox, ny = gy + oy, q = ny * gw + nx;
          if (nx < 0 || ny < 0 || nx >= gw || ny >= gh || seen[q] || ga[q] + gr[q] < 3) continue;
          seen[q] = 1; stack.push(q);
        }
      }
      if (add + rem >= 12) regions.push({ x: x0 * cell, y: y0 * cell, w: (x1 - x0 + 1) * cell, h: (y1 - y0 + 1) * cell, added: add, removed: rem });
    }
    regions.sort(function (p, q) { return (q.added + q.removed) - (p.added + p.removed); });
    return { added: added, removed: removed, addCount: addCount, remCount: remCount, regions: regions };
  }

  /* ---------- drawing checks ---------- */

  function normSheet(s) { return String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); }

  /** Sheet numbers that the text points to: "SEE A-501", "REFER TO SHEET S2.01", "3/A-501". */
  function findSheetRefs(text) {
    var out = [], m, t = String(text || '');
    var num = '([A-Z]{1,3}\\d{0,2}[-.]?\\d{1,3}(?:\\.\\d{1,2})?[A-Z]?)';
    var cue = new RegExp('(?:\\bSEE|\\bREFER TO|\\bREF\\.?|\\bSHEETS?|\\bSHT\\.?|\\bDWGS?\\.?|\\bDRAWINGS?)\\s+(?:SHEETS?\\s+|SHT\\.?\\s+|DWGS?\\.?\\s+|DRAWINGS?\\s+)?' + num + '(?![A-Z0-9])', 'gi');
    while ((m = cue.exec(t))) {
      // "REFER TO T24 REPORT" names a document, not a sheet
      if (/^\s+(REPORT|FORMS?|CALCS?|CALCULATIONS?|COMPLIANCE|ENERGY|STANDARDS?)\b/i.test(t.slice(cue.lastIndex))) continue;
      if (/\d/.test(m[1]) && /^[A-Z]/i.test(m[1])) out.push(m[1].toUpperCase());
    }
    var call = new RegExp('(?:^|[^A-Z0-9])\\d{1,2}\\s*/\\s*' + num + '(?![A-Z0-9/])', 'gi');
    while ((m = call.exec(t))) if (/^[A-Z]{1,3}\d{0,2}[-.]?\d{2,3}/i.test(m[1])) out.push(m[1].toUpperCase());
    return out;
  }

  /**
   * Checks that need no judgement: every finding points at text on a sheet.
   * sheets: [{id, label, lines: [{text, x, y, w, h}], scales (count of scale options), nts, hasText}]
   */
  function runChecks(sheets) {
    var found = [], known = {}, byLabel = {};
    sheets.forEach(function (sh) {
      var k = normSheet(sh.label);
      if (k) { known[k] = 1; (byLabel[k] = byLabel[k] || []).push(sh); }
    });
    Object.keys(byLabel).forEach(function (k) {
      if (byLabel[k].length > 1) byLabel[k].forEach(function (sh) {
        found.push({ kind: 'duplicate', level: 'check', sheetId: sh.id, title: 'Sheet number ' + sh.label + ' is used ' + byLabel[k].length + ' times',
          ask: 'Sheet number ' + sh.label + ' appears on more than one sheet in the set. Please confirm which sheet governs.' });
      });
    });
    sheets.forEach(function (sh) {
      if (!sh.hasText) { found.push({ kind: 'scan', level: 'note', sheetId: sh.id, title: 'No readable text on this sheet', ask: '' }); return; }
      if (!normSheet(sh.label)) found.push({ kind: 'unnumbered', level: 'note', sheetId: sh.id, title: 'No sheet number was read', ask: '' });
      if (sh.nts) found.push({ kind: 'nts', level: 'note', sheetId: sh.id, title: 'Part of this sheet is marked not to scale', ask: '' });
      if (!sh.scales) found.push({ kind: 'noscale', level: 'note', sheetId: sh.id, title: 'No scale note was found', ask: '' });
      if (sh.scaleCheck && sh.scaleCheck.agrees === false) found.push({ kind: 'printsize', level: 'check', sheetId: sh.id, title: 'The scale note does not fit ' + sh.scaleCheck.says + ': this sheet is ' + (sh.scaleCheck.size ? 'printed at ' + sh.scaleCheck.size : 'not printed at its noted scale') + ', so a length taken at the note comes out ' + sh.scaleCheck.times.toFixed(2).replace(/\.?0+$/, '') + ' times too short', ask: '' });
      if (sh.rooms && sh.rooms.length > 3) {
        var twice = plans().repeatedViews(sh.rooms);
        if (twice) found.push({ kind: 'twice', level: 'check', sheetId: sh.id, title: twice.pairs.length + ' rooms are measured twice on this sheet, ' + Math.round(twice.sf) + ' SF: ' + twice.pairs.slice(0, 6).map(function (p) { return p.name; }).join(', ') + (twice.pairs.length > 6 ? ' and more' : '') + '. ' + (twice.sure ? 'The floor is drawn in two views here: keep one of each pair' : 'Either the floor is drawn in two views, or two alike units stand side by side: look before removing any'), ask: '' });
      }
      var seen = {};
      (sh.lines || []).forEach(function (ln) {
        findSheetRefs(ln.text).forEach(function (ref) {
          var k = normSheet(ref);
          if (known[k] || seen[k] || k === normSheet(sh.label)) return;
          seen[k] = 1;
          found.push({ kind: 'missing', level: 'check', sheetId: sh.id, line: ln, title: 'Points to ' + ref + ', which is not in this set',
            ask: 'Sheet ' + (sh.label || '') + ' refers to ' + ref + ' ("' + ln.text.slice(0, 90) + '"). Sheet ' + ref + ' is not in the set received. Please issue it or confirm the correct reference.' });
        });
        if (/\bT\.?B\.?D\b\.?|\bTO BE (DETERMINED|CONFIRMED|SELECTED)\b/i.test(ln.text)) {
          found.push({ kind: 'open', level: 'check', sheetId: sh.id, line: ln, title: 'Open item: ' + ln.text.slice(0, 70),
            ask: 'Sheet ' + (sh.label || '') + ' shows an undetermined item ("' + ln.text.slice(0, 90) + '"). Please provide the missing information.' });
        }
      });
    });
    return found;
  }

  /* ---------- finding the lines that bear on a question ---------- */

  function words(s) { return (String(s).toLowerCase().match(/[a-z0-9][a-z0-9'./-]*/g) || []).map(function (w) { return w.replace(/[.']+$/, ''); }); }
  var STOP = { the: 1, a: 1, an: 1, of: 1, is: 1, are: 1, what: 1, which: 1, how: 1, in: 1, on: 1, to: 1, 'for': 1, and: 1, or: 1, 'do': 1, does: 1, there: 1, this: 1, that: 1, it: 1, at: 1, be: 1, many: 1, much: 1 };
  /** docs: [{id, text}]. Returns the k best by weighted word overlap (rarer words count more). */
  function rankLines(docs, query, k) {
    var q = words(query).filter(function (w) { return !STOP[w] && w.length > 1; });
    if (!q.length) return [];
    var df = {}, toks = docs.map(function (d) { var t = words(d.text), set = {}; t.forEach(function (w) { set[w] = (set[w] || 0) + 1; }); return set; });
    q.forEach(function (w) { df[w] = 0; });
    toks.forEach(function (set) { q.forEach(function (w) { if (set[w] || hasPrefix(set, w)) df[w]++; }); });
    function hasPrefix(set, w) { if (w.length < 4) return false; for (var key in set) if (key.indexOf(w) === 0 || (key.length >= 4 && w.indexOf(key) === 0)) return true; return false; }
    var scored = [];
    docs.forEach(function (d, i) {
      var score = 0, set = toks[i];
      q.forEach(function (w) {
        var tf = set[w] || (hasPrefix(set, w) ? 0.6 : 0);
        if (tf) score += Math.log(1 + docs.length / (1 + df[w])) * tf / (tf + 1);
      });
      if (score > 0) scored.push({ doc: d, score: score });
    });
    scored.sort(function (a, b) { return b.score - a.score; });
    return scored.slice(0, k || 30);
  }

  /* ---------- price books ---------- */

  function parseCSV(text) {
    var rows = [], row = [], cell = '', q = false, s = String(text).replace(/^\ufeff/, '');
    for (var i = 0; i < s.length; i++) {
      var ch = s[i];
      if (q) {
        if (ch === '"') { if (s[i + 1] === '"') { cell += '"'; i++; } else q = false; }
        else cell += ch;
      } else if (ch === '"') q = true;
      else if (ch === ',') { row.push(cell); cell = ''; }
      else if (ch === '\n' || ch === '\r') {
        if (ch === '\r' && s[i + 1] === '\n') i++;
        row.push(cell); cell = '';
        if (row.some(function (c) { return c.trim() !== ''; })) rows.push(row);
        row = [];
      } else cell += ch;
    }
    row.push(cell);
    if (row.some(function (c) { return c.trim() !== ''; })) rows.push(row);
    return rows;
  }
  function toNumber(v) { var n = parseFloat(String(v == null ? '' : v).replace(/[$,\s]/g, '')); return isFinite(n) ? n : 0; }
  /** Find the header row and map its columns, then return clean price lines. */
  function priceRows(rows) {
    var want = {
      code: /^(code|csi|csi code|item code|item no\.?|item #|number|masterformat|division|section)$/i,
      desc: /^(description|desc|item|item description|name|material|work item|scope)$/i,
      unit: /^(unit|uom|units|u\/m|um)$/i,
      mat: /(material|mat\.?)\s*(unit\s*)?(cost|price|\$|rate)|^(material \$|unit price|unit cost|price|cost)$/i,
      lab: /(labou?r|lab\.?|install)\s*(unit\s*)?(cost|price|\$|rate)|^labou?r( \$)?$/i,
      sup: /^(supplier|vendor|manufacturer|mfr\.?|source)$/i
    };
    for (var r = 0; r < Math.min(rows.length, 15); r++) {
      var map = {}, cells = rows[r].map(function (c) { return String(c == null ? '' : c).trim(); });
      cells.forEach(function (c, i) { for (var k in want) if (map[k] == null && want[k].test(c)) { map[k] = i; break; } });
      if (map.desc != null && (map.mat != null || map.lab != null)) {
        var out = [];
        for (var j = r + 1; j < rows.length; j++) {
          var row = rows[j], desc = String(row[map.desc] == null ? '' : row[map.desc]).trim();
          if (!desc) continue;
          out.push({ code: map.code != null ? String(row[map.code] == null ? '' : row[map.code]).trim() : '', desc: desc,
            unit: map.unit != null ? String(row[map.unit] == null ? '' : row[map.unit]).trim().toUpperCase() : '',
            mat: map.mat != null ? toNumber(row[map.mat]) : 0, lab: map.lab != null ? toNumber(row[map.lab]) : 0 });
          if (map.sup != null && String(row[map.sup] == null ? '' : row[map.sup]).trim()) out[out.length - 1].sup = String(row[map.sup]).trim().slice(0, 60);
        }
        return { ok: true, lines: out, map: map, headerRow: r };
      }
    }
    return { ok: false, lines: [] };
  }

  /* ---------- merging two estimators' work on the same plans ---------- */

  /**
   * Bring another project file into this one. Items match by name and kind; shapes are added unless the same
   * id or the same geometry on the same item is already here; scales and sheet names already set here win.
   * Returns counts of what was added. Mutates `mine`.
   */
  function mergeProjects(mine, theirs, tag) {
    var out = { items: 0, shapes: 0, duplicates: 0, trades: 0, tables: 0, rfis: 0, scales: 0 };
    var condMap = {}, tradeMap = {};
    function keyOf(c) { return (c.kind + '|' + c.name).toLowerCase().trim(); }
    (theirs.trades || []).forEach(function (t) {
      var same = (mine.trades = mine.trades || []).filter(function (m) { return m.name.toLowerCase() === t.name.toLowerCase(); })[0];
      if (same) tradeMap[t.id] = same.id;
      else { var copy = JSON.parse(JSON.stringify(t)); if (mine.trades.some(function (m) { return m.id === copy.id; })) copy.id = copy.id + '_m'; mine.trades.push(copy); tradeMap[t.id] = copy.id; out.trades++; }
    });
    (theirs.conditions || []).forEach(function (c) {
      var same = mine.conditions.filter(function (m) { return keyOf(m) === keyOf(c); })[0];
      if (same) { condMap[c.id] = same.id; return; }
      var copy = JSON.parse(JSON.stringify(c));
      if (mine.conditions.some(function (m) { return m.id === copy.id; })) copy.id = copy.id + '_m';
      if (copy.tradeId) copy.tradeId = tradeMap[copy.tradeId] || '';
      mine.conditions.push(copy); condMap[c.id] = copy.id; out.items++;
    });
    function sig(s) { return s.sheetId + '|' + s.condId + '|' + s.kind + '|' + s.pts.map(function (p) { return Math.round(p[0]) + ',' + Math.round(p[1]); }).join(';'); }
    var ids = {}, sigs = {};
    mine.shapes.forEach(function (s) { ids[s.id] = 1; sigs[sig(s)] = 1; });
    (theirs.shapes || []).forEach(function (s) {
      var copy = JSON.parse(JSON.stringify(s));
      copy.condId = condMap[s.condId];
      if (!copy.condId) return;
      if (ids[copy.id] || sigs[sig(copy)]) { out.duplicates++; return; }
      copy.origin = copy.origin || { method: 'manual' };
      if (tag) copy.origin.mergedFrom = tag;
      mine.shapes.push(copy); ids[copy.id] = 1; sigs[sig(copy)] = 1; out.shapes++;
    });
    Object.keys(theirs.sheets || {}).forEach(function (id) {
      var t = theirs.sheets[id], m = mine.sheets[id] = mine.sheets[id] || { label: '', scale: null };
      if (!m.label && t.label) m.label = t.label;
      if (!(m.scale && m.scale.confirmed) && t.scale && t.scale.confirmed) { m.scale = JSON.parse(JSON.stringify(t.scale)); out.scales++; }
    });
    ['tables', 'rfis'].forEach(function (k) {
      mine[k] = mine[k] || [];
      (theirs[k] || []).forEach(function (x) {
        if (mine[k].some(function (m) { return m.id === x.id; })) return;
        var copy = JSON.parse(JSON.stringify(x));
        if (k === 'rfis') copy.no = mine.rfis.reduce(function (n, r) { return Math.max(n, r.no); }, 0) + 1;
        mine[k].push(copy); out[k]++;
      });
    });
    // markups on the sheets, an agent's verdicts on shapes, held item changes and proposal records travel too
    out.marks = 0; out.verdicts = 0; out.itemEdits = 0;
    ['marks', 'verdicts', 'itemEdits', 'proposals'].forEach(function (k) {
      (theirs[k] || []).forEach(function (x) {
        mine[k] = mine[k] || [];
        if (mine[k].some(function (m) { return m.id === x.id; })) return;
        var copy = JSON.parse(JSON.stringify(x));
        if (k === 'itemEdits') { copy.item = condMap[copy.item] || copy.item; if (!mine.conditions.some(function (m) { return m.id === copy.item; })) return; }
        if (k === 'verdicts' && !ids[copy.shapeId]) return;               // a verdict on a shape that did not come across says nothing
        mine[k].push(copy); if (out[k] !== undefined) out[k]++;
      });
    });
    return out;
  }


  /* ---------- units: everything is stored in feet; metric is a display and export layer ---------- */

  var M_PER_FT = 0.3048, M2_PER_SF = 0.09290304;
  var UNIT_MAP = { SF: ['m²', M2_PER_SF], LF: ['m', M_PER_FT], SY: ['m²', M2_PER_SF * 9] };
  var UNIT_BACK = { 'm²': ['SF', M2_PER_SF], 'm': ['LF', M_PER_FT] };
  /** The factor from a stored unit to the one shown, and its name: SF to m2 is 0.0929. */
  function unitOut(unit, sys) {
    var m = sys === 'metric' ? UNIT_MAP[unit] : null;
    return m ? { unit: m[0], k: m[1] } : { unit: unit, k: 1 };
  }
  function fixed(v, d) { return (+v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }); }
  /** A quantity stored in SF, LF or EA, written in the project's units. */
  function formatQty(value, unit, sys, digits) {
    var u = unitOut(unit, sys);
    return fixed(value * u.k, digits == null ? (unit === 'EA' ? 0 : 1) : digits) + ' ' + u.unit;
  }
  /** A length in feet: feet and inches, or metres to the millimetre under 10 m and the centimetre above. */
  function formatLength(ft, sys, exact) {
    if (sys !== 'metric') return formatFeetInches(ft);
    if (!isFinite(ft)) return '';
    var m = ft * M_PER_FT;
    return (exact ? String(Math.round(m * 1e4) / 1e4) : fixed(m, Math.abs(m) < 10 ? 3 : 2)) + ' m';
  }
  /** A cost per stored unit shown per displayed unit, and back: $1 per SF is $10.76 per m2. */
  function rateOut(v, unit, sys) { return (v || 0) / unitOut(unit, sys).k; }
  function rateIn(v, unit, sys) { return (v || 0) * unitOut(unit, sys).k; }
  /** One rollup line moved to the other system. Money does not change; quantities and rates do. Safe to apply twice. */
  function convertLine(l, sys) {
    var to = null;
    if (sys !== 'metric' && l.sy && l.unit === 'SF') {                   // an area item reported in square yards: 9 SF to the yard
      var y = {}, yk; for (yk in l) y[yk] = l[yk];
      y.unit = 'SY'; y.qty = l.qty / 9; y.order = l.order / 9;
      if (l.matCost != null) y.matCost = l.matCost * 9;
      if (l.labCost != null) y.labCost = l.labCost * 9;
      return y;
    }
    if (sys === 'metric' && UNIT_MAP[l.unit]) to = { unit: UNIT_MAP[l.unit][0], k: UNIT_MAP[l.unit][1] };
    else if (sys !== 'metric' && UNIT_BACK[l.unit]) to = { unit: UNIT_BACK[l.unit][0], k: 1 / UNIT_BACK[l.unit][1] };
    if (!to) return l;
    var o = {}, key; for (key in l) o[key] = l[key];
    var lin = sys === 'metric' ? M_PER_FT : 1 / M_PER_FT, sq = sys === 'metric' ? M2_PER_SF : 1 / M2_PER_SF;
    o.unit = to.unit; o.qty = l.qty * to.k; o.order = l.order * to.k;
    if (l.matCost != null) o.matCost = l.matCost / to.k;
    if (l.labCost != null) o.labCost = l.labCost / to.k;
    ['length', 'vertical', 'planLength'].forEach(function (f) { if (l[f] != null) o[f] = l[f] * lin; });
    ['area', 'deduct', 'border'].forEach(function (f) { if (l[f] != null) o[f] = l[f] * sq; });
    if (l.roll) { o.roll = {}; for (key in l.roll) o.roll[key] = l.roll[key]; o.roll.cutFt = l.roll.cutFt * lin; o.roll.seamFt = l.roll.seamFt * lin; o.roll.orderSF = l.roll.orderSF * sq; }
    return o;
  }
  function convertLines(ls, sys) { return ls.map(function (l) { return convertLine(l, sys); }); }

  /* ---------- outlines with curved edges ---------- */

  function crSeg(p0, p1, p2, p3, per, out) {
    function knot(t, a, b) { return t + Math.pow(Math.hypot(b[0] - a[0], b[1] - a[1]), 0.5); }
    var t0 = 0, t1 = knot(t0, p0, p1), t2 = knot(t1, p1, p2), t3 = knot(t2, p2, p3);
    if (t2 - t1 < 1e-9) return;
    for (var k = 1; k <= per; k++) {
      var t = t1 + (t2 - t1) * k / per, pt = [0, 0];
      for (var d = 0; d < 2; d++) {
        var A1 = (t1 - t) / (t1 - t0 || 1) * p0[d] + (t - t0) / (t1 - t0 || 1) * p1[d], A2 = (t2 - t) / (t2 - t1) * p1[d] + (t - t1) / (t2 - t1) * p2[d], A3 = (t3 - t) / (t3 - t2 || 1) * p2[d] + (t - t2) / (t3 - t2 || 1) * p3[d];
        var B1 = (t2 - t) / (t2 - t0) * A1 + (t - t0) / (t2 - t0) * A2, B2 = (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3;
        pt[d] = (t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2;
      }
      out.push(pt);
    }
  }
  /** The circular arc from a through m to b, as points after a up to and including b. A straight line when the three are in line. */
  function arcThrough(a, m, b, out) {
    var d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]));
    var chord = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (Math.abs(d) < 1e-9 * Math.max(1, chord * chord)) { out.push([m[0], m[1]], [b[0], b[1]]); return; }
    var a2 = a[0] * a[0] + a[1] * a[1], m2 = m[0] * m[0] + m[1] * m[1], b2 = b[0] * b[0] + b[1] * b[1];
    var cx = (a2 * (m[1] - b[1]) + m2 * (b[1] - a[1]) + b2 * (a[1] - m[1])) / d, cy = (a2 * (b[0] - m[0]) + m2 * (a[0] - b[0]) + b2 * (m[0] - a[0])) / d;
    var r = Math.hypot(a[0] - cx, a[1] - cy), ta = Math.atan2(a[1] - cy, a[0] - cx), tm = Math.atan2(m[1] - cy, m[0] - cx), tb = Math.atan2(b[1] - cy, b[0] - cx);
    function norm(v) { while (v < 0) v += Math.PI * 2; while (v >= Math.PI * 2) v -= Math.PI * 2; return v; }
    var sweep = norm(tb - ta), mid = norm(tm - ta);
    if (mid > sweep) sweep -= Math.PI * 2;                            // the other way round passes through m
    var n = Math.max(6, Math.ceil(Math.abs(sweep) / (Math.PI / 36)));
    for (var k = 1; k < n; k++) { var t = ta + sweep * k / n; out.push([cx + r * Math.cos(t), cy + r * Math.sin(t)]); }
    out.push([b[0], b[1]]);
  }
  /**
   * An outline whose corners are pts, where smooth[i] marks a point the edge bends through instead of turning at.
   * One bend point between two corners gives a true circular arc through the three; a longer run of bend points
   * gives a smooth curve through all of them. Returns plain points, so area and length are worked out as usual.
   */
  function mixedOutline(pts, smooth, closed, per) {
    var n = pts ? pts.length : 0; smooth = smooth || []; per = per || 14;
    if (n < 3 || !smooth.some(function (s) { return s; })) return (pts || []).map(function (p) { return [p[0], p[1]]; });
    var i, start = 0, r = [], f = [];
    if (closed) {
      start = -1; for (i = 0; i < n; i++) if (!smooth[i]) { start = i; break; }
      if (start < 0) {                                                  // every point is a bend: one closed smooth loop
        var loop = [[pts[0][0], pts[0][1]]], at = function (k) { return pts[((k % n) + n) % n]; };
        for (i = 0; i < n; i++) crSeg(at(i - 1), at(i), at(i + 1), at(i + 2), per, loop);
        loop.pop();
        return loop;
      }
      for (i = 0; i <= n; i++) { r.push(pts[(start + i) % n]); f.push(!!smooth[(start + i) % n]); }
    } else for (i = 0; i < n; i++) { r.push(pts[i]); f.push(!!smooth[i]); }
    var L = r.length - 1, out = [[r[0][0], r[0][1]]];
    f[0] = false; f[L] = false;                                         // a line starts and ends at a corner
    i = 0;
    while (i < L) {
      var run = 0; while (f[i + run + 1]) run++;                        // bend points after corner i
      if (run === 0) { out.push([r[i + 1][0], r[i + 1][1]]); i += 1; continue; }
      if (run === 1) { arcThrough(r[i], r[i + 1], r[i + 2], out); i += 2; continue; }
      for (var k = 0; k <= run; k++) {
        var p1 = r[i + k], p2 = r[i + k + 1];
        var p0 = k ? r[i + k - 1] : [2 * p1[0] - p2[0], 2 * p1[1] - p2[1]], p3 = k < run ? r[i + k + 2] : [2 * p2[0] - p1[0], 2 * p2[1] - p1[1]];
        crSeg(p0, p1, p2, p3, per, out);
      }
      i += run + 1;
    }
    if (closed) out.pop();                                              // the loop came back to its first point
    return out;
  }
  /** The edge of a shape nearest a point, as the index to insert a new corner at, when within tol. */
  function nearestEdge(pts, p, closed, tol) {
    var best = -1, bd = tol, n = pts.length, m = closed ? n : n - 1;
    for (var i = 0; i < m; i++) {
      var a = pts[i], b = pts[(i + 1) % n], d = distToSegment(p[0], p[1], a[0], a[1], b[0], b[1]);
      if (d < bd) { bd = d; best = i + 1; }
    }
    return best;
  }

  /* ---------- PDF layers: what a layer's name says is on it ---------- */

  var LAYER_FIRST = [
    ['demolition', /\b(DEMO|DEMOLITION|DEMOLISH|REMOVE|REMOVAL)\b|-D$/],
    ['titleblock', /\b(TTLB|TTBL|TBLK|TITLE|TITLEBLOCK|BORDER|BRDR|SHEET|VIEWPORT|VPRT|LOGO|STAMP|SEAL)\b/],
    ['dimensions', /\b(DIMS?|DIMENSIONS?)\b/],
    ['pattern', /\b(PATT|PATTERN|HATCH|HATCHING|POCHE|FILL|SHADE|SHADING)\b/],
    ['text', /\b(ANNO|ANNOTATION|TEXT|TXT|NOTES?|KEYN|KEYNOTES?|TAGS?|IDEN|LABELS?|SYMB|SYMBOLS?|LEGN|LEGEND|REVS?|REVISION|REFR|CALLOUTS?|LEADERS?|NPLT|MARKS?|RMNA|NUMB)\b|ROOM-?NAMES?/]
  ];
  var LAYER_RULES = [
    ['openings', /\b(DOORS?|GLAZ|GLAZING|WINDOWS?|WNDW|WIND|STOREFRONT|STFR|CURTAIN|CWALL|OPENINGS?|OPNG)\b/],
    ['walls', /\b(WALLS?|PARTITIONS?|PRTN|CMU|MASONRY|STUD|GYP|DRYWALL|EXTERIOR|INTERIOR|SHEAR)\b/],
    ['ceiling', /\b(CLNG|CEILING|CEIL|RCP|SOFFIT|SOFF)\b/],
    ['structure', /\b(COLS?|COLUMNS?|GRID|GRIDS|BEAMS?|FNDN|FOUNDATION|FOOTINGS?|SLAB|JOISTS?|FRAMING|STRUCT|STRUCTURAL|BRACE)\b/],
    ['furniture', /\b(FURN|FURNITURE|CASE|CASEWORK|MILLWORK|MLWK|EQPM|EQUIP|EQUIPMENT|APPL|APPLIANCES?|SHELV|SHELVING|RACKS?)\b/],
    ['fixtures', /\b(FIXT|FIXTURES?|PLUMBING|PLUMB|PFIX|SANR|SANITARY|TOILETS?|LAVS?|SINKS?)\b/],
    ['electrical', /\b(ELEC|ELECTRICAL|LITE|LIGHTING|LIGHTS?|POWR|POWER|RECEPTACLES?|RCPT|SWITCH|DATA|COMM|TELE|ALRM)\b/],
    ['mechanical', /\b(HVAC|MECH|MECHANICAL|DUCT|DUCTWORK|DIFFUSERS?|PIPE|PIPING|SPRINKLERS?|SPRK|SPKL)\b/],
    ['site', /\b(SITE|TOPO|CONTOURS?|PAVING|PKNG|PARKING|PROPERTY|ROAD|CURB|LANDSCAPE|PLANTING|PLNT|SURVEY)\b/],
    ['floor', /\b(FLOR|FLOOR|FLOORING|STAIRS?|STRS|RAMPS?|LEVL|LEVEL)\b/]
  ];
  var DISC_FIRST = { S: 'structure', E: 'electrical', M: 'mechanical', P: 'fixtures', C: 'site', L: 'site', F: 'mechanical', T: 'electrical' };
  var LAYER_ROLE_NAMES = { walls: 'Walls', openings: 'Doors and windows', floor: 'Floor and stairs', structure: 'Structure and grid', dimensions: 'Dimensions', text: 'Text and tags', pattern: 'Hatch and fill',
    furniture: 'Furniture and equipment', fixtures: 'Plumbing fixtures', ceiling: 'Ceiling', electrical: 'Electrical', mechanical: 'Mechanical', site: 'Site', titleblock: 'Title block and border', demolition: 'Demolition', other: 'Not recognised' };
  /**
   * What a layer most likely carries, read from its name. Handles discipline-major-minor names (A-WALL, A-ANNO-DIMS,
   * S-COLS, E-POWR-WALL) and plain words (Walls, Hatch, Dimensions). What a layer is for (demolition, title block,
   * dimensions, hatch, text) is read first, then another discipline's letter, then the building part. A name that
   * says nothing comes back as 'other', which no preset hides. Returns { role, why }.
   */
  function layerRole(name) {
    var raw = String(name || ''), s = raw.toUpperCase().replace(/[_\s.|/\\]+/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '');
    if (!s) return { role: 'other', why: 'no name' };
    var spaced = ' ' + s.replace(/-/g, ' ') + ' ', i, m;
    for (i = 0; i < LAYER_FIRST.length; i++) { m = spaced.match(LAYER_FIRST[i][1]) || s.match(LAYER_FIRST[i][1]); if (m) return { role: LAYER_FIRST[i][0], why: 'name contains ' + m[0].trim() }; }
    var d = s.match(/^([A-Z])-/);
    if (d && DISC_FIRST[d[1]]) return { role: DISC_FIRST[d[1]], why: 'discipline letter ' + d[1] };
    for (i = 0; i < LAYER_RULES.length; i++) { m = spaced.match(LAYER_RULES[i][1]); if (m) return { role: LAYER_RULES[i][0], why: 'name contains ' + m[0].trim() }; }
    return { role: 'other', why: 'name not recognised' };
  }
  var LAYER_PRESETS = {
    all: { label: 'Show everything', keep: null },
    takeoff: { label: 'Plan for takeoff', keep: ['walls', 'openings', 'floor', 'structure', 'fixtures', 'text', 'other'] },
    walls: { label: 'Walls only', keep: ['walls', 'openings', 'structure', 'other'] }
  };
  /** Which layers a preset hides. roles: { layerName: role }. Unrecognised layers always stay on. */
  function layerPreset(roles, preset) {
    var p = LAYER_PRESETS[preset], off = [];
    if (!p || !p.keep) return off;
    Object.keys(roles).forEach(function (n) { if (p.keep.indexOf(roles[n]) < 0) off.push(n); });
    return off;
  }

  /* ---------- sheet roles: what kind of sheet this is, with the text that says so ---------- */

  var SHEET_TITLES = [
    ['photographs', /^(EXISTING\s+|SITE\s+|PROGRESS\s+)?(CONDITIONS?\s+)?PHOTO(GRAPH)?S(\s+(SHEET|LOG))?$/],
    ['detail', /\b(CASEWORK|MILLWORK|CABINET(RY)?|ENLARGED|TOILET|RESTROOM|STAIR)\b[\w\s\/,&-]{0,24}\bPLANS\s*(AND|&|\/)\s*DETAILS\b/],
    ['quantity schedule', /\b(SUMMARY|SCHEDULES?|ESTIMATE)\s+OF\s+QUANTITIES\b/],
    ['plan and profile', /\bPLAN\s*(AND|&|\/)\s*PROFILES?\b/],
    ['demolition', /\bDEMO(LITION)?\b[\w \/&-]{0,30}\bPLANS?\b|\bPLANS?\s*[-:(]\s*DEMO(LITION)?\b/],
    ['ceiling plan', /\bREFLECTED\s+CEILING\s+PLANS?\b|\bCEILING\s+PLANS?\b|\bRCP\b/],
    ['finish plan', /\bFINISH\s+(FLOOR\s+)?PLANS?\b|\bFLOOR\s+FINISH\s+PLANS?\b|\bFLOORING\s+PLANS?\b/],
    ['plan', /\b(EQUIPMENT|CASEWORK|FIXTURE|FURNITURE|MILLWORK)\s+PLANS?\s*(,|AND|&)[\w\s,&]*\b(SCHEDULES?|NOTES|DETAILS)\b/],
    ['schedule', /\bSCHEDULES?\b/],
    ['plan', /\b(FLOOR|FURNITURE|POWER|LIGHTING|ROOF|FOUNDATION|FRAMING|SLAB|PARTITION|CONSTRUCTION|DIMENSION(ED)?|EQUIPMENT|FIXTURE|ENLARGED|OVERALL|LIFE\s+SAFETY|EGRESS|PLUMBING|MECHANICAL|ELECTRICAL|HVAC|DUCTWORK|PIPING|SPRINKLER|ALARM|CASEWORK|SCOPE|WORK|RENOVATION|REMODEL(ING)?|PART|LEVEL\s+\w+)\s+PLANS?\b|\bF\.\s?[SA]\.\s+PLANS?\b|\b(DUCTWORK|PIPING|SPRINKLER|ROOF|HVAC)\b[\w. ]{0,24}\bPLANS?\b|\bFLOORPLANS?\b/],
    ['site plan', /\bSITE\s+PLANS?\b|\b(EROSION|DRAINAGE|UTILITY|PAVING|LANDSCAPE)\b[\w ]{0,24}\bPLANS?\b|\bCIVIL\s+PLANS?\b|\bSURVEY\b|\bGRADING\s+PLANS?\b/],
    ['elevation', /\bELEVATIONS?\b/],
    ['section', /\b(BUILDING|WALL)\s+SECTIONS?\b|\bSECTIONS\b/],
    ['detail', /\bDETAILS\b|\b\w+\s+DETAILS?\b/],
    ['cover', /\bCOVER\s+SHEET\b|\bTITLE\s+SHEET\b|\bDRAWING\s+INDEX\b|\bSHEET\s+(INDEX|LIST)\b|\bGENERAL\s+NOTES\b|\bABBREVIATIONS\b|\bCODE\s+(ANALYSIS|SUMMARY)\b/],
    ['borings', /\bBORING\s+LOGS?\b/],
    ['diagram', /\b(RISER|ONE[ -]?LINE|SINGLE[ -]LINE|WIRING|CONTROL)\s+DIAGRAMS?\b/]
  ];
  /** A line of a note, not a title: a sentence, or words that point at another sheet or say what to do. */
  function noteLine(t) {
    return /^(SEE|REFER|REF\.?|PER|NOTE)\b/.test(t) || /\b(SEE|REFER\s+TO|SHALL|THE|ARE|IS|BE|WITH|INDICATED|COORDINATE|PROVIDED?|FOR\s+DETAILS?)\b/.test(t) || /=/.test(t) || /\bSECTIONS?\s+\d/.test(t) || /[A-Z]{3,}[.;]\s+[A-Z]/.test(t);
  }
  /** A title lettered on several lines of the title block, joined: lines of one size, close under each other and lined up. */
  function joinedTitles(lines, W, H) {
    var block = lines.filter(function (l) { return (l.x > W * 0.78 || l.y > H * 0.86) && String(l.text || '').trim().length > 2 && String(l.text).length < 45; }).sort(function (a, b) { return a.y - b.y; }), out = [];
    block.forEach(function (a) {
      var run = [a], at = a;
      for (var k = 0; k < block.length && run.length < 4; k++) {
        var b = block[k], h = at.h || 8, dy = b.y - at.y; if (dy <= h * 0.5 || dy > h * 2.2 || Math.abs((b.h || 8) - h) > h * 0.08) continue;
        if (Math.abs(b.x - at.x) > h * 1.5 && Math.abs(b.x + (b.w || 0) / 2 - at.x - (at.w || 0) / 2) > h * 1.5) continue;
        run.push(b); at = b; out.push({ text: run.map(function (q) { return String(q.text).trim(); }).join(' '), x: a.x, y: a.y, h: a.h, last: String(b.text).toUpperCase() });
      }
    });
    return out;
  }
  var NCS_TYPE = { 0: 'cover', 1: 'plan', 2: 'elevation', 3: 'section', 4: 'plan', 5: 'detail', 6: 'schedule' };
  /** Where the sheet's own number is lettered in the title block: the largest piece of text in the right or bottom strip that ends in it. */
  function numberAt(label, lines, W, H) {
    var want = normSheet(label), at = null; if (!want || want.length < 2 || !W || !H) return null;
    lines.forEach(function (l) {
      if (normSheet(String(l.text || '').trim().split(/\s+/).pop()) !== want || l.x + (l.w || 0) < W * 0.78 || l.y < H * 0.6) return;
      if (!at || (l.h || 0) > at.h) at = { x: l.x + (l.w || 0), y: l.y, h: l.h || 0 };
    });
    return at;
  }
  /**
   * The kind of sheet, from its title and number. lines: text lines with x, y, h; W, H the sheet size. The title is
   * looked for where title blocks put it (the right-hand strip or the bottom strip) and among the largest text;
   * failing that, the sheet number's type digit (A-1xx plans, A-2xx elevations, A-6xx schedules) is used. A title
   * lettered beside the sheet's own number is preferred to a heading elsewhere, and a column headed GENERAL NOTES or
   * ABBREVIATIONS names the sheet only when nothing else does. A letter-size page with no title is a page of text.
   * Returns { role, why, countable } where countable says whether measuring on this sheet makes sense.
   */
  function sheetRole(label, lines, W, H) {
    lines = lines || [];
    var hs = lines.map(function (l) { return l.h || 0; }).filter(function (v) { return v > 0; }).sort(function (a, b) { return a - b; }), mid = hs.length ? hs[Math.floor(hs.length / 2)] : 0, best = null, key = null, fresh = null, num = numberAt(label, lines, W, H);
    (W && H ? lines.concat(joinedTitles(lines, W, H)) : lines).forEach(function (l) {
      var t = String(l.text || '').toUpperCase().trim(); if (t.length > 70 || t.length < 4) return;
      if (noteLine(t)) return;                                               // a note pointing at another sheet is not this sheet's title
      if (label && t.split(/\s+/).some(function (w, i, a) { return (i === 0 || i === a.length - 1) && /^(?:[A-Z]{1,3}-?\d{3}|[A-Z]{1,2}-?\d{1,2}\.\d{1,2}|[A-Z]-?[A-Z]{2}\d{2})$/.test(w) && normSheet(w) !== normSheet(label); })) return;   // a row of the sheet list, or a pointer: it carries another sheet's number
      if (/\bKEY\s*PLAN/.test(t)) { key = key || { role: 'plan', why: 'it carries a key plan' }; return; }   // a key plan stands on every sheet of a floor and names none of them
      if (l.last && !/\b(PLANS?|PROFILES?|SCHEDULES?|DETAILS?|NOTES|DIAGRAMS?|SECTIONS?|ELEVATIONS?|QUANTITIES)\b/.test(l.last)) return;   // the joined lines end at the word that says what the sheet is
      var inBlock = W && H ? (l.x > W * 0.78 || l.y > H * 0.86) : false, rel = mid ? Math.min(4, (l.h || 0) / mid) : 1;
      if (!inBlock && rel < 1.6) return;
      for (var i = 0; i < SHEET_TITLES.length; i++) if (SHEET_TITLES[i][1].test(t)) {
        var beside = num && inBlock && l.x + (l.w || 0) > W * 0.8 && Math.abs(l.y - num.y) < H * 0.14 && (l.h || 0) < num.h * 1.05;
        var score = (inBlock ? 1 : 0) + (l.last ? 0.5 : 0) + 2 * rel - i / 100 + (beside ? 3 : 0) - (/\b(GENERAL\s+NOTES|ABBREVIATIONS)\b/.test(t) && !beside ? 4 : 0);
        if (/plan/.test(SHEET_TITLES[i][0]) && !l.last && (!fresh || score > fresh.score)) fresh = { role: SHEET_TITLES[i][0], why: 'title reads "' + String(l.text).trim().slice(0, 60) + '"', score: score };
        if (!best || score > best.score) best = { role: SHEET_TITLES[i][0], why: 'title reads "' + String(l.text).trim().slice(0, 60) + '"', score: score };
        break;
      }
    });
    if (!best) {
      var m = normSheet(label).match(/^\d{0,2}([A-Z]{1,2})(\d)/);
      if (m && NCS_TYPE[m[2]] && String(label).replace(/^\d{1,2}-/, '').replace(/\D/g, '').length >= 3) best = { role: NCS_TYPE[m[2]], why: 'sheet number ' + label + ' (type digit ' + m[2] + ')' };
    }
    // a demolition plan and the new plan on one sheet: it is worth measuring as a plan, and says so
    if (best && best.role === 'demolition' && fresh && fresh.score > best.score - 1 && !/^[A-Z]*D[-. ]?\d/.test(normSheet(label))) best = { role: fresh.role, why: fresh.why + ', beside a demolition plan' };
    if (!best) best = key;
    if (!best && W && H && W < H && W <= 620 && H <= 1010) return { role: 'text page', why: 'a letter-size page with no drawing title', countable: false };
    if (!best) return { role: 'unknown', why: 'no title or sheet number to go by', countable: true };
    return { role: best.role, why: best.why, countable: /plan/.test(best.role) && best.role !== 'site plan' };
  }

  /* ---------- stitched sheets: two sheets joined at a match line into one surface ---------- */

  /** Matrices are [a, b, c, d, e, f]: x' = a x + c y + e, y' = b x + d y + f (the canvas convention). */
  function applyM(m, p) { return [m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]]; }
  function composeM(m, n) {                                              // m after n
    return [m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3], m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5]];
  }
  function invertM(m) {
    var det = m[0] * m[3] - m[1] * m[2]; if (Math.abs(det) < 1e-12) return null;
    var a = m[3] / det, b = -m[1] / det, c = -m[2] / det, d = m[0] / det;
    return [a, b, c, d, -(a * m[4] + c * m[5]), -(b * m[4] + d * m[5])];
  }
  function scaleOfM(m) { return Math.sqrt(Math.abs(m[0] * m[3] - m[1] * m[2])); }
  /**
   * How well two stitched sheets meet, read from the drawings' own lines. A and B are each sheet's line segments
   * [x0, y0, x1, y1] already placed on the stitched surface; boxA and boxB are the sheets' rectangles there
   * [x0, y0, x1, y1]. A wall that runs across the match line is drawn on both sheets: where the two drawings of it
   * reach the seam they should be the same line. For each such pair this measures how far apart they are sideways.
   * opts: searchPt (how far apart two lines may be and still be taken as the same one, default 9), reachPt (how near
   * the seam a line must come, default 40), minLenPt (default 10), maxTurnDeg (default 4).
   * Returns { checked, pairs, maxPt, p95Pt, medianPt, turnDeg, seam: {along: 'x'|'y', at}, worst: [x, y] } or
   * { checked: false, why }.
   */
  function seamAtEdge(A, B, boxA, boxB, opts) {
    opts = opts || {};
    var search = opts.searchPt || 9, reach = opts.reachPt || 40, minLen = opts.minLenPt || 10, maxTurn = (opts.maxTurnDeg || 4) * Math.PI / 180;
    var cax = (boxA[0] + boxA[2]) / 2, cay = (boxA[1] + boxA[3]) / 2, cbx = (boxB[0] + boxB[2]) / 2, cby = (boxB[1] + boxB[3]) / 2;
    var sideBySide = Math.abs(cbx - cax) / ((boxA[2] - boxA[0] + boxB[2] - boxB[0]) / 2) >= Math.abs(cby - cay) / ((boxA[3] - boxA[1] + boxB[3] - boxB[1]) / 2);
    // work as if the seam were a vertical line at x = at: for sheets one under the other, swap x and y
    var sw = function (g) { return sideBySide ? g : [g[1], g[0], g[3], g[2]]; }, bx = function (b) { return sideBySide ? b : [b[1], b[0], b[3], b[2]]; };
    var a = bx(boxA), b = bx(boxB), aLeft = (a[0] + a[2]) <= (b[0] + b[2]), L = aLeft ? a : b, R = aLeft ? b : a;
    var lo = Math.min(L[2], R[0]), hi = Math.max(L[2], R[0]), at = (lo + hi) / 2, y0 = Math.max(a[1], b[1]), y1 = Math.min(a[3], b[3]);
    if (y1 - y0 < minLen) return { checked: false, why: 'The two sheets do not share an edge.' };
    // each sheet's lines that come to the seam and are not running along it: where each would cross x = at, and its angle
    var crossers = function (segs) {
      var out = [];
      for (var i = 0; i < segs.length; i++) {
        var g = sw(segs[i]), dx = g[2] - g[0], dy = g[3] - g[1], len = Math.hypot(dx, dy);
        if (len < minLen || Math.abs(dx) < len * 0.5) continue;                       // too short, or more along the seam than across it
        var near = Math.min(Math.abs(g[0] - at), Math.abs(g[2] - at)), spans = (g[0] - at) * (g[2] - at) <= 0;
        if (!spans && near > reach + (hi - lo) / 2) continue;
        var y = g[1] + (at - g[0]) * dy / dx; if (y < y0 - 1 || y > y1 + 1) continue;
        out.push({ y: y, ang: Math.atan(dy / dx), len: len });
      }
      return out;
    };
    var ca = crossers(A), cb = crossers(B);
    if (!ca.length || !cb.length) return { checked: false, why: 'No drawn line crosses the match line on ' + (!ca.length && !cb.length ? 'either sheet' : 'one of the sheets') + ', so there is nothing to check the join against.' };
    // pair each line on one sheet with the nearest like-angled line on the other, closest pairs first, each used once
    var cand = [], i, j;
    var signed = [];
    for (i = 0; i < ca.length; i++) for (j = 0; j < cb.length; j++) { var sd = cb[j].y - ca[i].y; if (Math.abs(sd) <= search && Math.abs(ca[i].ang - cb[j].ang) <= maxTurn) { cand.push([Math.abs(sd), i, j, sd]); signed.push(sd); } }
    // the same line drawn on both sheets is out by the same amount everywhere along the join; a line paired with a
    // neighbour (the other face of a wall) is not. Keep the pairs that agree with the offset most lines share.
    var d0 = modeOf(signed, 0.5), band = opts.bandPt || Math.max(1.5, search / 4);
    if (d0 !== null) { cand = cand.filter(function (c) { return Math.abs(c[3] - d0) <= band; }); cand.forEach(function (c) { c[4] = Math.abs(c[3] - d0); }); cand.sort(function (p, q) { return p[4] - q[4]; }); }
    if (d0 === null) cand.sort(function (p, q) { return p[0] - q[0]; });
    var ua = {}, ub = {}, ds = [], turns = [], worst = null;
    cand.forEach(function (c) { if (ua[c[1]] || ub[c[2]]) return; ua[c[1]] = ub[c[2]] = 1; ds.push(c[0]); turns.push(cb[c[2]].ang - ca[c[1]].ang); if (!worst || c[0] > worst[0]) worst = [c[0], (ca[c[1]].y + cb[c[2]].y) / 2]; });
    if (!ds.length) return { checked: false, why: 'Lines come to the match line on both sheets, but none on one sheet is within ' + search + ' points of one on the other. The join may be far out, or the sheets may not be two halves of one drawing.' };
    ds.sort(function (p, q) { return p - q; }); turns.sort(function (p, q) { return p - q; });
    var pick = function (arr, f) { return arr[Math.min(arr.length - 1, Math.floor(f * arr.length))]; };
    return { checked: true, method: 'edge', pairs: ds.length, linesA: ca.length, linesB: cb.length, maxPt: ds[ds.length - 1], p95Pt: pick(ds, 0.95), medianPt: pick(ds, 0.5), turnDeg: pick(turns, 0.5) * 180 / Math.PI,
      shift: sideBySide ? [0, d0 || 0] : [d0 || 0, 0], shiftKnown: sideBySide ? [false, true] : [true, false],
      seam: { along: sideBySide ? 'y' : 'x', at: at }, worst: sideBySide ? [at, worst[1]] : [worst[1], at] };
  }

  /** The value most of a list of numbers sit at: the middle of the fullest window of the given width. Null for none. */
  function modeOf(vals, width) {
    if (!vals.length) return null;
    var v = vals.slice().sort(function (p, q) { return p - q; }), best = 0, at = 0, j = 0;
    for (var i = 0; i < v.length; i++) { while (v[i] - v[j] > width) j++; if (i - j + 1 > best) { best = i - j + 1; at = (i + j) >> 1; } }
    return v[at];
  }
  /**
   * The seam check where two sheets overlap, as real area plans do: each shows the drawing a little past the match
   * line. Every long straight line drawn on both sheets inside the overlap is found on each and compared. The same
   * line is out by the same amount all over the overlap, a line paired with a neighbour (the other face of a wall, a
   * door frame) is not, so the pairs kept are those that agree with the offset most lines share. A pair's miss is how
   * far the same point of the drawing lands apart on the two sheets: its measured sideways offset, with the shared
   * offset along its own length.
   */
  function seamInOverlap(A, B, ov, opts) {
    var search = opts.overlapSearchPt || opts.searchPt || 9, minLen = opts.minLenPt || 10, maxTurn = (opts.maxTurnDeg || 4) * Math.PI / 180, band = opts.bandPt || 0.3;   // the same line plotted on two sheets agrees to a fraction of a point
    var feat = function (segs) {
      var out = [];
      for (var i = 0; i < segs.length && out.length < 60000; i++) {
        var g = segs[i], mx = (g[0] + g[2]) / 2, my = (g[1] + g[3]) / 2; if (mx < ov[0] || mx > ov[2] || my < ov[1] || my > ov[3]) continue;
        var dx = g[2] - g[0], dy = g[3] - g[1], len = Math.hypot(dx, dy); if (len < minLen) continue;
        if (dx < 0 || (dx === 0 && dy < 0)) { dx = -dx; dy = -dy; }
        var ux = dx / len, uy = dy / len, c = -uy * mx + ux * my, t = ux * mx + uy * my;
        out.push({ ang: Math.atan2(uy, ux), ux: ux, uy: uy, c: c, t0: t - len / 2, t1: t + len / 2, len: len, mx: mx, my: my });
      }
      return out;
    };
    var fa = feat(A), fb = feat(B);
    if (!fa.length || !fb.length) return { checked: false, why: 'No long straight line is drawn in the part ' + (!fa.length && !fb.length ? 'the two sheets share' : 'one of the sheets shares with the other') + ', so there is nothing to check the join against.' };
    // B's lines by direction (2 degree bins, a line also looked for in the bins either side) and sideways position
    var bins = {}, wrap = function (k) { return k >= 45 ? k - 90 : k < -45 ? k + 90 : k; }, key = function (ang) { var d = ang * 180 / Math.PI; if (d >= 90) d -= 180; if (d < -90) d += 180; return wrap(Math.round(d / 2)); };
    fb.forEach(function (f, j) { f.j = j; (bins[key(f.ang)] = bins[key(f.ang)] || []).push(f); });
    var cand = [], near = function (f, k) {
      var list = bins[k]; if (!list) return;
      for (var q = 0; q < list.length; q++) {

        var h = list[q], flip = h.ux * f.ux + h.uy * f.uy < 0, turn = h.ang - f.ang; if (turn > Math.PI / 2) turn -= Math.PI; if (turn < -Math.PI / 2) turn += Math.PI; if (Math.abs(turn) > maxTurn) continue;
        // the two must be the same stretch of line: lying over each other for most of the shorter one's length
        var h0 = flip ? -h.t1 : h.t0, h1 = flip ? -h.t0 : h.t1, same = Math.min(f.t1, h1) - Math.max(f.t0, h0); if (same < 0.6 * Math.min(f.len, h.len)) continue;
        // how far B's line passes from the middle of A's, measured square to A's: a line near upright can read as pointing either way, which turns its sign
        var dl = (h.c - (-h.uy * f.mx + h.ux * f.my)) * (flip ? -1 : 1); if (Math.abs(dl) > search) continue;
        cand.push({ i: f.i, j: h.j, d: dl, f: f, turn: turn });
      }
    };
    fa.forEach(function (f, i) { f.i = i; var k = key(f.ang); near(f, k); near(f, wrap(k - 1)); near(f, wrap(k + 1)); });
    if (!cand.length) return { checked: false, why: 'Lines are drawn in the part the two sheets share, but none on one sheet lies within ' + search + ' points of the same line on the other. The join may be far out, or the sheets may not show the same part of the building there.' };
    // how far B's drawing sits from A's: up and down from the lines running across, left and right from the lines running up
    var flat = cand.filter(function (c) { return Math.abs(c.f.uy) < 0.17; }).map(function (c) { return c.d / c.f.ux; }), up = cand.filter(function (c) { return Math.abs(c.f.ux) < 0.17; }).map(function (c) { return -c.d / c.f.uy; });
    var ty = modeOf(flat, 0.5), tx = modeOf(up, 0.5), known = [tx !== null, ty !== null]; if (tx === null) tx = 0; if (ty === null) ty = 0;
    // a sheet left slightly turned is out by more the further a line is from the middle of the shared part: read the turn
    // from the lines that agree loosely, take it out, and only then hold the pairs to the tight band
    var cx = (ov[0] + ov[2]) / 2, cy = (ov[1] + ov[3]) / 2, th = 0, loose = cand.filter(function (c) { return Math.abs(c.d - (-c.f.uy * tx + c.f.ux * ty)) <= Math.max(band, search / 3); }).map(function (c) { return c.turn; }).sort(function (p, q) { return p - q; });
    if (loose.length) th = loose[loose.length >> 1];
    if (Math.abs(th) > 1e-5) {
      var lean = function (c) { return th * (c.f.ux * (c.f.mx - cx) + c.f.uy * (c.f.my - cy)); };
      var ty2 = modeOf(cand.filter(function (c) { return Math.abs(c.f.uy) < 0.17; }).map(function (c) { return (c.d - lean(c)) / c.f.ux; }), 0.5), tx2 = modeOf(cand.filter(function (c) { return Math.abs(c.f.ux) < 0.17; }).map(function (c) { return -(c.d - lean(c)) / c.f.uy; }), 0.5);
      if (ty2 !== null) ty = ty2; if (tx2 !== null) tx = tx2;
      cand.forEach(function (c) { c.want = -c.f.uy * tx + c.f.ux * ty + lean(c); });
    } else cand.forEach(function (c) { c.want = -c.f.uy * tx + c.f.ux * ty; });
    cand.forEach(function (c) { c.res = Math.abs(c.d - c.want); });
    // Up-and-down and left-and-right are read from different lines (the offset up and down from lines running across,
    // left and right from lines running up), so each is judged by itself: a join can be right one way and far out the other.
    var G = opts.cellPt || 72, cellOf = function (x, y) { return Math.floor(x / G) + ':' + Math.floor(y / G); };
    var kindOf = function (f) { return Math.abs(f.uy) < 0.17 ? 'y' : Math.abs(f.ux) < 0.17 ? 'x' : null; }, every = { x: 0, y: 0 }, near2 = { x: 0, y: 0 };
    cand.forEach(function (c) { var k = kindOf(c.f); if (k) { every[k]++; if (c.res <= band) near2[k]++; } });
    cand = cand.filter(function (c) { return c.res <= band; }).sort(function (p, q) { return p.res - q.res; });
    var ua = {}, ub = {}, ds = [], turns = [], worst = null, kept = [];
    cand.forEach(function (c) { if (ua[c.i] || ub[c.j]) return; ua[c.i] = ub[c.j] = 1; var along = c.f.ux * tx + c.f.uy * ty + th * (c.f.uy * (c.f.mx - cx) - c.f.ux * (c.f.my - cy)), miss = Math.hypot(c.d, along); ds.push(miss); turns.push(c.turn); kept.push(c); if (!worst || miss > worst[0]) worst = [miss, c.f.mx, c.f.my]; });
    if (!ds.length) return { checked: false, why: 'The lines the two sheets share do not agree on how far the join is out, so the join could not be checked.' };
    // Unrelated drawings still give a few pairs by chance, and a regular building (the same room over and over) can give
    // a false agreement. Two measures tell a true join: how many times more near pairs agree than would if they were
    // spread evenly over the search distance, and, of the lines in the squares (an inch of paper across) where both
    // sheets draw, how many found their twin.
    // Measured on two real pairs of area plans and five more real sheets cut into overlapping halves, 46 placements in
    // all, each direction by itself: where the join was within reach, agreement was 7.4 or more and the twin share 0.34
    // or more; where it was not, no direction had both an agreement of 6 and a twin share over 0.21. The limits sit
    // between. They are starting values from seven drawings, not a guarantee.
    var need = opts.minAgreement || 6, needTwin = opts.minTwinShare || 0.25, axes = {}, failed = [];
    ['x', 'y'].forEach(function (k) {
      var inA = {}, inB = {}, nA = 0, nB = 0, got = 0, la = fa.filter(function (f) { return kindOf(f) === k; }), lb = fb.filter(function (f) { return kindOf(f) === k; });
      la.forEach(function (f) { inA[cellOf(f.mx, f.my)] = 1; }); lb.forEach(function (f) { inB[cellOf(f.mx - tx, f.my - ty)] = 1; });
      la.forEach(function (f) { if (inB[cellOf(f.mx, f.my)]) nA++; }); lb.forEach(function (f) { if (inA[cellOf(f.mx - tx, f.my - ty)]) nB++; });
      kept.forEach(function (c) { if (kindOf(c.f) === k && inB[cellOf(c.f.mx, c.f.my)]) got++; });
      var few = Math.min(la.length, lb.length) < 3 || Math.min(nA, nB) < 2, a = { lines: [la.length, lb.length], agreement: every[k] ? near2[k] / (every[k] * band / search) : 0, twinShare: Math.min(nA, nB) ? got / Math.min(nA, nB) : 0, judged: !few };
      axes[k] = a; if (few) { if (k === 'x') known[0] = false; else known[1] = false; } else if (a.agreement < need || a.twinShare < needTwin) failed.push(k);
    });
    var judged = ['x', 'y'].filter(function (k) { return axes[k].judged; }), sharp = judged.length ? Math.min.apply(null, judged.map(function (k) { return axes[k].agreement; })) : 0, twin = judged.length ? Math.min.apply(null, judged.map(function (k) { return axes[k].twinShare; })) : 0;
    if (!judged.length) return { checked: false, why: 'Too few long lines run straight across or straight up in the part the two sheets share to check the join against.', axes: axes };
    if (ds.length < 6 || failed.length) return { checked: false, suspect: true, pairs: ds.length, agreement: sharp, twinShare: twin, axes: axes, linesA: fa.length, linesB: fb.length,
      why: 'Both sheets draw long lines in the part they share (' + fa.length + ' and ' + fb.length + '), but they do not line up with each other' + (failed.length === 1 && judged.length === 2 ? (failed[0] === 'x' ? ' left to right (the lines running up the sheet do not meet their twins)' : ' up and down (the lines running across the sheet do not meet their twins)') : '') + ': no more agree than chance would give. The join is probably far out, or the sheets do not show the same part of the building there.' };
    ds.sort(function (p, q) { return p - q; }); turns.sort(function (p, q) { return p - q; });
    var pick = function (arr, f) { return arr[Math.min(arr.length - 1, Math.floor(f * arr.length))]; };
    return { checked: true, method: 'overlap', agreement: sharp, twinShare: twin, axes: axes, pairs: ds.length, linesA: fa.length, linesB: fb.length, maxPt: ds[ds.length - 1], p95Pt: pick(ds, 0.95), medianPt: pick(ds, 0.5), turnDeg: pick(turns, 0.5) * 180 / Math.PI,
      shift: [tx, ty], shiftKnown: known, seam: { overlap: ov }, worst: [worst[1], worst[2]],
      within: kept.reduce(function (b, c) { return [Math.min(b[0], c.f.mx), Math.min(b[1], c.f.my), Math.max(b[2], c.f.mx), Math.max(b[3], c.f.my)]; }, [Infinity, Infinity, -Infinity, -Infinity]),
      sample: kept.slice(0, 400).map(function (c) { return [c.f.mx, c.f.my]; }) };
  }
  /**
   * The seam check of a stitched join. Sheets that overlap (real area plans show a little past the match line) are
   * checked over the part they share; sheets that only meet at an edge are checked where lines run off one and on to
   * the other. Both report shift: how far the second sheet's drawing sits from the first's, as [x, y].
   */
  function seamCheck(A, B, boxA, boxB, opts) {
    opts = opts || {};
    var ov = [Math.max(boxA[0], boxB[0]), Math.max(boxA[1], boxB[1]), Math.min(boxA[2], boxB[2]), Math.min(boxA[3], boxB[3])], reach = opts.reachPt || 40;
    if (ov[2] - ov[0] > 2 * reach && ov[3] - ov[1] > 2 * reach) { var r = seamInOverlap(A, B, ov, opts); if (r.checked || r.suspect || opts.overlapOnly) return r; }
    return seamAtEdge(A, B, boxA, boxB, opts);
  }
  /**
   * The move, turn and resize that carries sheet B onto sheet A, from the same two points picked on each (two grid
   * crossings on the match line, say). Two clicked points are never exact, so a turn within a degree of a quarter
   * turn is taken as that quarter turn, and a size within 2% of what the two sheets' scales call for (opts.kHint,
   * B's feet per point over A's) is taken as that. Both are reported, so a real mismatch is not hidden.
   */
  function stitchTransform(a1, a2, b1, b2, opts) {
    opts = opts || {};
    var da = [a2[0] - a1[0], a2[1] - a1[1]], db = [b2[0] - b1[0], b2[1] - b1[1]], la = Math.hypot(da[0], da[1]), lb = Math.hypot(db[0], db[1]);
    if (la < 1e-6 || lb < 1e-6) return null;
    var k = la / lb, rawK = k, deg = (Math.atan2(da[1], da[0]) - Math.atan2(db[1], db[0])) * 180 / Math.PI;
    while (deg > 180) deg -= 360; while (deg <= -180) deg += 360;
    var rawDeg = deg, q = Math.round(deg / 90) * 90, turnSnapped = false, sizeSnapped = false;
    if (Math.abs(deg - q) <= 1) { deg = q === -180 ? 180 : q; turnSnapped = true; }
    if (opts.kHint > 0 && Math.abs(k / opts.kHint - 1) <= 0.02) { k = opts.kHint; sizeSnapped = true; }
    else if (!(opts.kHint > 0) && Math.abs(k - 1) <= 0.02) { k = 1; sizeSnapped = true; }
    var r = deg * Math.PI / 180, cs = Math.cos(r) * k, sn = Math.sin(r) * k;
    if (turnSnapped) { cs = Math.round(Math.cos(r)) * k; sn = Math.round(Math.sin(r)) * k; }
    var mb = [(b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2], ma = [(a1[0] + a2[0]) / 2, (a1[1] + a2[1]) / 2];
    var m = [cs, sn, -sn, cs, 0, 0], t = applyM(m, mb);
    m[4] = ma[0] - t[0]; m[5] = ma[1] - t[1];
    var e1 = applyM(m, b1), e2 = applyM(m, b2);
    return { m: m, k: k, deg: deg, rawK: rawK, rawDeg: rawDeg, turnSnapped: turnSnapped, sizeSnapped: sizeSnapped,
      sizeAgrees: opts.kHint > 0 ? Math.abs(rawK / opts.kHint - 1) <= 0.02 : null,
      residual: Math.max(Math.hypot(e1[0] - a1[0], e1[1] - a1[1]), Math.hypot(e2[0] - a2[0], e2[1] - a2[1])) };
  }
  /** Sheet B set against an edge of sheet A, before any alignment: side 'right' or 'below', k B's size relative to A. */
  function buttTransform(aW, aH, side, k) { k = k > 0 ? k : 1; return side === 'below' ? [k, 0, 0, k, 0, aH] : [k, 0, 0, k, aW, 0]; }
  /**
   * The surface that holds every part. parts: [{ w, h, m }] with m placing the part on a shared plane. Returns the
   * width and height of the surface and each part's matrix moved so the surface's top-left corner is 0,0.
   */
  function stitchExtent(parts) {
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    parts.forEach(function (p) {
      [[0, 0], [p.w, 0], [p.w, p.h], [0, p.h]].forEach(function (c) { var q = applyM(p.m, c); if (q[0] < x0) x0 = q[0]; if (q[0] > x1) x1 = q[0]; if (q[1] < y0) y0 = q[1]; if (q[1] > y1) y1 = q[1]; });
    });
    return { w: x1 - x0, h: y1 - y0, dx: -x0, dy: -y0, mats: parts.map(function (p) { return composeM([1, 0, 0, 1, -x0, -y0], p.m); }) };
  }
  /* ---------- dividing a measurement between the sheets a stitched sheet is made of ---------- */

  function crossZ(a, b, p) { return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]); }
  /** The part of a polygon on one side of the line a->b (keep = 1: its left, -1: its right). Any simple polygon; the area of the result is exact. */
  function clipHalf(poly, a, b, keep) {
    var out = [], n = poly.length;
    for (var i = 0; i < n; i++) {
      var p = poly[i], q = poly[(i + 1) % n], dp = crossZ(a, b, p) * keep, dq = crossZ(a, b, q) * keep;
      if (dp >= 0) out.push(p);
      if ((dp > 0 && dq < 0) || (dp < 0 && dq > 0)) { var t = dp / (dp - dq); out.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]); }
    }
    return out;
  }
  function ringSign(q) { var a = 0; for (var i = 0; i < q.length; i++) { var r = q[(i + 1) % q.length]; a += q[i][0] * r[1] - r[0] * q[i][1]; } return a >= 0 ? 1 : -1; }
  /** The part of a polygon inside a convex outline (a sheet's four corners on a stitched surface). */
  function clipConvex(poly, quad) {
    var out = poly, sg = ringSign(quad);
    for (var i = 0; i < quad.length && out.length >= 3; i++) out = clipHalf(out, quad[i], quad[(i + 1) % quad.length], sg);
    return out.length >= 3 ? out : [];
  }
  /** The parts of a polygon outside a convex outline, as pieces that do not overlap one another. */
  function subtractConvex(poly, quad) {
    var pieces = [], inside = poly, sg = ringSign(quad);
    for (var i = 0; i < quad.length && inside.length >= 3; i++) {
      var a = quad[i], b = quad[(i + 1) % quad.length], off = clipHalf(inside, a, b, -sg);
      if (off.length >= 3 && polyArea(off) > 1e-9) pieces.push(off);
      inside = clipHalf(inside, a, b, sg);
    }
    return pieces;
  }
  /** The stretch [t0, t1] of the segment a->b that lies inside a convex outline, or null. */
  function segInConvex(a, b, quad) {
    var t0 = 0, t1 = 1, sg = ringSign(quad);
    for (var i = 0; i < quad.length; i++) {
      var da = crossZ(quad[i], quad[(i + 1) % quad.length], a) * sg, db = crossZ(quad[i], quad[(i + 1) % quad.length], b) * sg;
      if (da < 0 && db < 0) return null;
      if (da < 0) t0 = Math.max(t0, da / (da - db)); else if (db < 0) t1 = Math.min(t1, da / (da - db));
    }
    return t1 - t0 > 1e-9 ? [t0, t1] : null;
  }
  function pointInConvex(p, quad) { var sg = ringSign(quad); for (var i = 0; i < quad.length; i++) if (crossZ(quad[i], quad[(i + 1) % quad.length], p) * sg < 0) return false; return true; }
  /**
   * Divide one measurement between overlapping-or-abutting convex outlines, each point of it going to the first outline
   * that covers it; what no outline covers goes to the first. kind: 'area' (pts is a closed outline, cut-outs already
   * bridged in), 'linear' (pts is a path, already closed if it is a loop) or 'count' (pts are the markers).
   * Returns [{ part, pts }]: areas whose plain polygon areas add up to the whole, paths whose lengths add up to the whole.
   */
  function splitByOutlines(kind, pts, quads) {
    var out = [], i, j;
    if (kind === 'count') {
      pts.forEach(function (p) { var at = 0; for (i = 0; i < quads.length; i++) if (pointInConvex(p, quads[i])) { at = i; break; } out.push({ part: at, pts: [p] }); });
      return out;
    }
    if (kind === 'linear') {
      var runs = quads.map(function () { return []; });
      var put = function (part, a, b) {
        var list = runs[part], last = list[list.length - 1];
        if (last && Math.hypot(last[last.length - 1][0] - a[0], last[last.length - 1][1] - a[1]) < 1e-6) last.push(b); else list.push([a, b]);
      };
      for (i = 0; i + 1 < pts.length; i++) {
        var a = pts[i], b = pts[i + 1], taken = [];                         // stretches of this segment already given to a sheet
        var at = function (t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]; };
        var give = function (part, iv) {
          var free = [iv];
          taken.forEach(function (k) { var next = []; free.forEach(function (f) { if (k[1] <= f[0] || k[0] >= f[1]) { next.push(f); return; } if (k[0] > f[0]) next.push([f[0], k[0]]); if (k[1] < f[1]) next.push([k[1], f[1]]); }); free = next; });
          free.forEach(function (f) { if (f[1] - f[0] > 1e-9) { put(part, at(f[0]), at(f[1])); taken.push(f); } });
        };
        for (j = 0; j < quads.length; j++) { var iv = segInConvex(a, b, quads[j]); if (iv) give(j, iv); }
        give(0, [0, 1]);                                                    // whatever lies on no sheet
      }
      runs.forEach(function (list, part) { list.forEach(function (r) { out.push({ part: part, pts: r }); }); });
      return out;
    }
    var rest = [pts], whole = polyArea(pts);
    quads.forEach(function (q, part) {
      var next = [];
      rest.forEach(function (r) {
        var inq = clipConvex(r, q);
        if (inq.length >= 3 && polyArea(inq) > 1e-9 * Math.max(1, whole)) out.push({ part: part, pts: inq });
        subtractConvex(r, q).forEach(function (x) { next.push(x); });
      });
      rest = next;
    });
    rest.forEach(function (r) { if (polyArea(r) > 1e-6 * Math.max(1, whole)) out.push({ part: 0, pts: r }); });
    return out;
  }

  /** The box of a part (in its own coordinates) that a box on the surface needs, or null when they do not meet. */
  function partBox(m, w, h, box) {
    var inv = invertM(m); if (!inv) return null;
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    [[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]]].forEach(function (c) { var q = applyM(inv, c); if (q[0] < x0) x0 = q[0]; if (q[0] > x1) x1 = q[0]; if (q[1] < y0) y0 = q[1]; if (q[1] > y1) y1 = q[1]; });
    x0 = Math.max(0, x0); y0 = Math.max(0, y0); x1 = Math.min(w, x1); y1 = Math.min(h, y1);
    return x1 - x0 > 1e-6 && y1 - y0 > 1e-6 ? [x0, y0, x1, y1] : null;
  }

  /* ---------- floor by room: the sheet and room-label cross-section of the takeoff ---------- */

  /**
   * Approved area work laid out by sheet (a floor) and room label. Each row is one room on one sheet with its net
   * area per item; work with no room label is rolled into one row per sheet so a sheet's rows add up to its total.
   * Deducts come off the room they sit in (or the sheet's unlabelled row). labelOf(sheetId) names the sheet.
   * Returns { items: [{id, name}], rows: [{sheetId, sheet, room, cells: {itemId: SF}, total}], sheets: [{sheetId, sheet, total}] }.
   */
  function roomsTable(conditions, shapes, uppOf, labelOf) {
    var items = conditions.filter(function (c) { return c.kind === 'area'; }), ids = {}, rows = [], byKey = {}, sheets = [], bySheet = {}, order = [];
    items.forEach(function (c) { ids[c.id] = c; });
    function row(sheetId, room) {
      var key = sheetId + '\u0001' + room;
      if (!byKey[key]) { byKey[key] = { sheetId: sheetId, sheet: labelOf ? labelOf(sheetId) : sheetId, room: room, cells: {}, total: 0, shapes: 0 }; rows.push(byKey[key]); }
      return byKey[key];
    }
    var areas = shapes.filter(function (s) { return s.approved && s.kind === 'area' && ids[s.condId] && uppOf(s.sheetId, s); });
    areas.forEach(function (s) {
      var upp = uppOf(s.sheetId, s), sf = polyArea(s.pts) * upp * upp * (ids[s.condId].times > 0 ? ids[s.condId].times : 1), r = row(s.sheetId, s.tag ? String(s.tag) : '');
      r.cells[s.condId] = (r.cells[s.condId] || 0) + sf; r.total += sf; r.shapes++;
      if (order.indexOf(s.sheetId) < 0) order.push(s.sheetId);
    });
    shapes.forEach(function (s) {
      if (!s.approved || s.kind !== 'deduct' || !ids[s.condId]) return;
      var upp = uppOf(s.sheetId, s); if (!upp) return;
      var c = centroid(s.pts), host = areas.filter(function (a) { return a.sheetId === s.sheetId && a.condId === s.condId && pointInPoly(c[0], c[1], a.pts); })[0];
      var sf = polyArea(s.pts) * upp * upp * (ids[s.condId].times > 0 ? ids[s.condId].times : 1), r = row(s.sheetId, host && host.tag ? String(host.tag) : '');
      r.cells[s.condId] = (r.cells[s.condId] || 0) - sf; r.total -= sf;
      if (order.indexOf(s.sheetId) < 0) order.push(s.sheetId);
    });
    rows.sort(function (a, b) {
      var sa = order.indexOf(a.sheetId), sb = order.indexOf(b.sheetId); if (sa !== sb) return sa - sb;
      if (!a.room !== !b.room) return a.room ? -1 : 1;                 // the unlabelled row closes each sheet
      return a.room.localeCompare(b.room, 'en', { numeric: true });
    });
    rows.forEach(function (r) { if (!bySheet[r.sheetId]) { bySheet[r.sheetId] = { sheetId: r.sheetId, sheet: r.sheet, total: 0, rooms: 0 }; sheets.push(bySheet[r.sheetId]); } bySheet[r.sheetId].total += r.total; if (r.room) bySheet[r.sheetId].rooms++; });
    var used = {}; rows.forEach(function (r) { Object.keys(r.cells).forEach(function (k) { used[k] = 1; }); });
    return { items: items.filter(function (c) { return used[c.id]; }).map(function (c) { return { id: c.id, name: c.name }; }), rows: rows, sheets: sheets };
  }

  /* ---------- the drawing's own lines, and a drawing-exchange file of the takeoff ---------- */

  /**
   * Straight segments a PDF page draws, from its operator list, in sheet coordinates (points, origin top-left).
   * ops: { fnArray, argsArray } from the page; OPS: the PDF library's operator numbers; base: the viewport matrix.
   * Curves are kept as their chords end to end. Used to snap to line ends and to hand an agent the linework.
   */
  function pathSegments(ops, OPS, base, limit) {
    var out = [], stack = [], ctm = base.slice(), fn = ops.fnArray, args = ops.argsArray, cap = limit || 60000, pend = [];
    function seg(a, b) { if (out.length < cap) { var p = applyM(ctm, a), q = applyM(ctm, b); if (Math.hypot(p[0] - q[0], p[1] - q[1]) > 0.2) pend.push([p[0], p[1], q[0], q[1]]); } }
    for (var i = 0; i < fn.length; i++) {
      var f = fn[i], a = args[i];
      if (f === OPS.save) stack.push(ctm.slice());
      else if (f === OPS.restore) { if (stack.length) ctm = stack.pop(); }
      else if (f === OPS.transform) ctm = composeM(ctm, a);
      else if (f === OPS.constructPath) {
        var sub = a[0], co = a[1], j = 0, cur = null, first = null;
        for (var s = 0; s < sub.length; s++) {
          var o = sub[s];
          if (o === OPS.moveTo) { cur = [co[j], co[j + 1]]; first = cur; j += 2; }
          else if (o === OPS.lineTo) { var n = [co[j], co[j + 1]]; if (cur) seg(cur, n); cur = n; j += 2; }
          else if (o === OPS.rectangle) { var x = co[j], y = co[j + 1], w = co[j + 2], hh = co[j + 3]; j += 4; seg([x, y], [x + w, y]); seg([x + w, y], [x + w, y + hh]); seg([x + w, y + hh], [x, y + hh]); seg([x, y + hh], [x, y]); cur = first = [x, y]; }
          else if (o === OPS.curveTo) { var e = [co[j + 4], co[j + 5]]; if (cur) seg(cur, e); cur = e; j += 6; }
          else if (o === OPS.curveTo2 || o === OPS.curveTo3) { var e2 = [co[j + 2], co[j + 3]]; if (cur) seg(cur, e2); cur = e2; j += 4; }
          else if (o === OPS.closePath) { if (cur && first) seg(cur, first); cur = first; }
        }
      } else if (f === OPS.stroke || f === OPS.closeStroke || f === OPS.fillStroke || f === OPS.eoFillStroke || f === OPS.closeFillStroke || f === OPS.closeEOFillStroke || f === OPS.fill || f === OPS.eoFill) { for (var k = 0; k < pend.length; k++) out.push(pend[k]); pend = []; }
      else if (f === OPS.endPath) pend = [];                              // a path that was only a clip
    }
    return out;
  }
  /** Line ends worth snapping to, thinned to one per cell so a hatch does not flood the list. */
  function segmentEnds(segs, cell) {
    cell = cell || 1.5; var seen = {}, out = [];
    segs.forEach(function (s) {
      [[s[0], s[1]], [s[2], s[3]]].forEach(function (p) { var k = Math.round(p[0] / cell) + ':' + Math.round(p[1] / cell); if (!seen[k]) { seen[k] = 1; out.push(p); } });
    });
    return out;
  }
  /* ---------- a CAD drawing (ASCII DXF) made into a sheet ----------
   * A DXF file is a list of pairs: a group code on one line and its value on the next. dxfRead takes the model-space
   * drawing out of it as plain lines and text in the file's own units, blocks set out where they are inserted.
   * dxfSheet picks a sheet and the largest usual scale the drawing fits at, so the scale is known and not guessed.
   * dxfPdf writes that sheet as a one-page PDF with one switchable layer for each CAD layer, so the rest of the
   * program reads it like any other vector plan. Paper-space layouts are not read: the model is drawn whole.
   * A DWG file is a closed binary format and is not read at all. */
  var DXF_UNITS = { 1: ['inches', 1 / 12], 2: ['feet', 1], 4: ['millimetres', 1 / 304.8], 5: ['centimetres', 1 / 30.48], 6: ['metres', 1 / 0.3048] };
  var DXF_COLOURS = { 1: [220, 0, 0], 2: [170, 140, 0], 3: [0, 140, 0], 4: [0, 150, 150], 5: [0, 0, 220], 6: [180, 0, 180], 8: [110, 110, 110], 9: [150, 150, 150] };
  var DXF_LIMIT = 400000;
  function dxfKind(name, head) {
    if (/\.dwg$/i.test(name || '') || /^AC10\d\d/.test(head || '')) return 'dwg';
    if (/^AutoCAD Binary DXF/.test(head || '')) return 'binary';
    return /\.dxf$/i.test(name || '') ? 'dxf' : '';
  }
  function dxfMText(s) {
    return String(s).replace(/\\U\+([0-9A-Fa-f]{4})/g, function (m, x) { return String.fromCharCode(parseInt(x, 16)); })
      .replace(/\\\\/g, '\u0001').replace(/\\\{/g, '\u0002').replace(/\\\}/g, '\u0003')
      .replace(/\\S([^;]*);/g, function (m, x) { return x.replace(/[#^]/g, '/'); }).replace(/\\[ACFHQTWfacfhqtw][^;\\]*;/g, '').replace(/\\[LlOoKkXx]/g, '')
      .replace(/\\P/g, '\n').replace(/\\~/g, ' ').replace(/[{}]/g, '').replace(/\u0001/g, '\\').replace(/\u0002/g, '{').replace(/\u0003/g, '}');
  }
  function dxfPlain(s) { return String(s).replace(/%%[dD]/g, '\u00b0').replace(/%%[pP]/g, '\u00b1').replace(/%%[cC]/g, '\u00d8').replace(/%%[uUoO]/g, ''); }
  function dxfArc(cx, cy, r, a0, sweep) {                              // degrees; sweep signed, counter-clockwise positive
    var n = Math.max(4, Math.min(90, Math.ceil(Math.abs(sweep) / 6))), out = [];
    for (var i = 0; i <= n; i++) { var a = (a0 + sweep * i / n) * Math.PI / 180; out.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); }
    return out;
  }
  function dxfBulged(vs, closed) {                                     // vertices [x, y, bulge]: a bulge is the tangent of a quarter of the arc's angle
    var out = [], n = vs.length, last = closed ? n : n - 1;
    for (var i = 0; i < last; i++) {
      var p = vs[i], q = vs[(i + 1) % n], b = p[2] || 0; out.push([p[0], p[1]]);
      if (!b || Math.abs(b) < 1e-9) continue;
      var dx = q[0] - p[0], dy = q[1] - p[1], f = (1 - b * b) / (4 * b), cx = (p[0] + q[0]) / 2 - dy * f, cy = (p[1] + q[1]) / 2 + dx * f;
      var arc = dxfArc(cx, cy, Math.hypot(p[0] - cx, p[1] - cy), Math.atan2(p[1] - cy, p[0] - cx) * 180 / Math.PI, 4 * Math.atan(b) * 180 / Math.PI);
      for (var j = 1; j < arc.length - 1; j++) out.push(arc[j]);
    }
    if (!closed && n) out.push([vs[n - 1][0], vs[n - 1][1]]);
    return out;
  }
  function dxfRead(text) {
    text = String(text || '');
    if (dxfKind('', text.slice(0, 30)) === 'binary') throw new Error('this is a binary DXF; save it as an ASCII DXF and open that');
    if (dxfKind('', text.slice(0, 30)) === 'dwg') throw new Error('this is a DWG file, which cannot be read here; save it as a DXF, or plot it to PDF');
    var raw = text.split(/\r\n|\r|\n/), recs = [], cur = null, bad = 0;
    for (var i = 0; i + 1 < raw.length; i += 2) {
      var code = parseInt(raw[i], 10), val = raw[i + 1];
      if (isNaN(code)) { if (++bad > 20) break; i--; continue; }       // a stray line: step one line on and try to pick the pairs up again
      if (code === 0) { cur = { t: val.trim().toUpperCase(), p: [] }; recs.push(cur); } else if (cur) cur.p.push([code, code === 1 || code === 3 ? val : val.trim()]);
    }
    if (recs.length < 3 || !recs.some(function (r) { return r.t === 'SECTION'; })) throw new Error('this does not look like a DXF file');
    var g = function (r, c, d) { for (var k = 0; k < r.p.length; k++) if (r.p[k][0] === c) return r.p[k][1]; return d; };
    var num = function (r, c, d) { var v = parseFloat(g(r, c, '')); return isFinite(v) ? v : d; };
    var all = function (r, c) { return r.p.filter(function (x) { return x[0] === c; }).map(function (x) { return x[1]; }); };
    var M = { units: '', unitFeet: 0, unitsAssumed: false, layers: [], lines: [], fills: [], texts: [], box: null, counts: {}, skipped: {}, layouts: 0, paper: 0, notes: [] };
    var section = '', layerOf = {}, blocks = {}, block = null, ents = [], insunits = 0, metric = 0, mirrored = 0;
    var item = function (r, tail) {                                     // one record as something to draw, in its own coordinates
      var L = g(r, 8, '0'), flip = num(r, 230, 1) < 0 ? -1 : 1, t = r.t;
      if (flip < 0 && !/^(LINE|CIRCLE|ARC|LWPOLYLINE)$/.test(t)) { mirrored++; return null; }
      if (t === 'LINE') return { k: 'pl', L: L, pts: [[num(r, 10, 0), num(r, 20, 0)], [num(r, 11, 0), num(r, 21, 0)]] };
      if (t === 'CIRCLE') return { k: 'pl', L: L, closed: true, pts: dxfArc(flip * num(r, 10, 0), num(r, 20, 0), num(r, 40, 0), 0, 360).slice(0, -1) };
      if (t === 'ARC') { var a0 = num(r, 50, 0), a1 = num(r, 51, 0), sw = ((a1 - a0) % 360 + 360) % 360 || 360; return { k: 'pl', L: L, pts: flip < 0 ? dxfArc(-num(r, 10, 0), num(r, 20, 0), num(r, 40, 0), 180 - a0, -sw) : dxfArc(num(r, 10, 0), num(r, 20, 0), num(r, 40, 0), a0, sw) }; }
      if (t === 'LWPOLYLINE') {
        var vs = [], v = null; r.p.forEach(function (x) { if (x[0] === 10) { v = [flip * parseFloat(x[1]), 0, 0]; vs.push(v); } else if (v && x[0] === 20) v[1] = parseFloat(x[1]); else if (v && x[0] === 42) v[2] = flip * parseFloat(x[1]); });
        var cl = (num(r, 70, 0) & 1) === 1; return vs.length > 1 ? { k: 'pl', L: L, closed: cl, pts: dxfBulged(vs, cl) } : null;
      }
      if (t === 'POLYLINE') { var pv = (tail || []).filter(function (x) { return x.t === 'VERTEX' && !(num(x, 70, 0) & 128); }).map(function (x) { return [num(x, 10, 0), num(x, 20, 0), num(x, 42, 0)]; }), pc = (num(r, 70, 0) & 1) === 1; return pv.length > 1 ? { k: 'pl', L: L, closed: pc, pts: dxfBulged(pv, pc) } : null; }
      if (t === 'ELLIPSE') {
        var ex = num(r, 10, 0), ey = num(r, 20, 0), mx = num(r, 11, 0), my = num(r, 21, 0), q = num(r, 40, 1), t0 = num(r, 41, 0), t1 = num(r, 42, 2 * Math.PI); if (t1 <= t0) t1 += 2 * Math.PI;
        var en = Math.max(8, Math.ceil((t1 - t0) / (Math.PI / 30))), ep = []; for (var e = 0; e <= en; e++) { var tt = t0 + (t1 - t0) * e / en; ep.push([ex + mx * Math.cos(tt) - my * q * Math.sin(tt), ey + my * Math.cos(tt) + mx * q * Math.sin(tt)]); }
        return { k: 'pl', L: L, pts: ep };
      }
      if (t === 'SPLINE') { var fx = all(r, 11), fy = all(r, 21), sx = fx.length > 1 ? fx : all(r, 10), sy = fx.length > 1 ? fy : all(r, 20), sp = sx.map(function (x, n) { return [parseFloat(x), parseFloat(sy[n]) || 0]; }); M.approx = (M.approx || 0) + 1; return sp.length > 1 ? { k: 'pl', L: L, closed: (num(r, 70, 0) & 1) === 1, pts: sp } : null; }
      if (t === 'TEXT' || t === 'ATTRIB') {
        var ha = num(r, 72, 0), va = num(r, 73, 0), two = (ha || va) && g(r, 11) != null, s = dxfPlain(g(r, 1, '')).trim(); if (!s || (num(r, 70, 0) & 1 && t === 'ATTRIB')) return null;
        return { k: 'tx', L: L, p: two ? [num(r, 11, 0), num(r, 21, 0)] : [num(r, 10, 0), num(r, 20, 0)], h: num(r, 40, 1), rot: num(r, 50, 0), lines: [s], ha: two ? (ha === 1 || ha === 4 ? 1 : ha === 2 ? 2 : 0) : 0, va: two ? (va === 3 ? 1 : va === 2 || ha === 4 ? 2 : 3) : 3 };
      }
      if (t === 'MTEXT') {
        var ms = dxfPlain(dxfMText(all(r, 3).join('') + g(r, 1, ''))).split('\n').map(function (x) { return x.trim(); }).filter(Boolean), at = num(r, 71, 1), dxv = num(r, 11, NaN), dyv = num(r, 21, 0); if (!ms.length) return null;
        return { k: 'tx', L: L, p: [num(r, 10, 0), num(r, 20, 0)], h: num(r, 40, 1), rot: isFinite(dxv) ? Math.atan2(dyv, dxv) * 180 / Math.PI : num(r, 50, 0), lines: ms, ha: (at - 1) % 3, va: at <= 3 ? 1 : at <= 6 ? 2 : 3 };
      }
      if (t === 'INSERT') { var out = [{ k: 'in', L: L, name: g(r, 2, ''), p: [num(r, 10, 0), num(r, 20, 0)], sx: num(r, 41, 1), sy: num(r, 42, 1), rot: num(r, 50, 0) }]; (tail || []).forEach(function (x) { if (x.t === 'ATTRIB') { var a = item(x); if (a) out.push(a); } }); if (num(r, 70, 1) > 1 || num(r, 71, 1) > 1) M.arrays = (M.arrays || 0) + 1; return out; }
      if (t === 'HATCH') {
        // The boundary is a list of loops after code 91: a loop is a polyline (flag 2) or a chain of edges (line, arc, ellipse, spline). It ends where the pattern's own figures start (code 75).
        var loops = [], lp = null, ed = null, start = -1, solid = num(r, 70, 0) === 1, P = r.p;
        for (var hi = 0; hi < P.length; hi++) if (P[hi][0] === 91) { start = hi + 1; break; }
        var endEdge = function () {
          if (!lp || !ed) return; var e = ed; ed = null;
          if (e.t === 1) lp.pts.push([e.x, e.y], [e.x2, e.y2]);
          else if (e.t === 2) { var ccw = e.ccw !== 0, a0 = ccw ? e.a0 : -e.a0, a1 = ccw ? e.a1 : -e.a1, sw = ccw ? (((a1 - a0) % 360 + 360) % 360 || 360) : -((((a0 - a1) % 360 + 360) % 360) || 360); dxfArc(e.x, e.y, e.r, a0, sw).forEach(function (q) { lp.pts.push(q); }); }
          else { (e.more || []).forEach(function (q) { lp.pts.push(q); }); if (e.t === 3) lp.pts.push([e.x + (e.x2 || 0), e.y + (e.y2 || 0)]); M.approx = (M.approx || 0) + 1; }
        };
        for (var hj = start; start >= 0 && hj < P.length; hj++) {
          var hc = P[hj][0], hv = parseFloat(P[hj][1]);
          if (hc === 75) break;
          if (hc === 92) { endEdge(); lp = { poly: (hv & 2) === 2, pts: [], vs: [] }; loops.push(lp); continue; }
          if (!lp) continue;
          if (lp.poly) { if (hc === 10) lp.vs.push([hv, 0, 0]); else if (hc === 20 && lp.vs.length) lp.vs[lp.vs.length - 1][1] = hv; else if (hc === 42 && lp.vs.length) lp.vs[lp.vs.length - 1][2] = hv; continue; }
          if (hc === 72) { endEdge(); ed = { t: hv, more: [] }; continue; }
          if (hc === 97) { endEdge(); continue; }
          if (!ed) continue;
          if (hc === 10) { if (ed.t === 4) ed.more.push([hv, 0]); else ed.x = hv; } else if (hc === 20) { if (ed.t === 4 && ed.more.length) ed.more[ed.more.length - 1][1] = hv; else ed.y = hv; }
          else if (hc === 11) ed.x2 = hv; else if (hc === 21) ed.y2 = hv; else if (hc === 40) ed.r = hv; else if (hc === 50) ed.a0 = hv; else if (hc === 51) ed.a1 = hv; else if (hc === 73) ed.ccw = hv;
        }
        endEdge();
        var paths = loops.map(function (l) { return l.poly ? dxfBulged(l.vs, true) : l.pts; }).filter(function (q) { return q.length > 2 && q.every(function (z) { return isFinite(z[0]) && isFinite(z[1]); }); });
        return paths.length ? { k: 'fill', L: L, paths: paths, solid: solid } : undefined;      // a hatch whose boundary cannot be read is counted as not drawn
      }
      if (t === 'DIMENSION') return g(r, 2) ? { k: 'in', L: L, name: g(r, 2, ''), p: [0, 0], sx: 1, sy: 1, rot: 0, dim: true } : null;
      return undefined;
    };
    for (var n = 0; n < recs.length; n++) {
      var r = recs[n];
      if (r.t === 'SECTION') { section = String(g(r, 2, '')).toUpperCase(); if (section === 'HEADER') { for (var hh = 0; hh < r.p.length - 1; hh++) { if (r.p[hh][0] === 9 && r.p[hh][1] === '$INSUNITS') insunits = parseInt(r.p[hh + 1][1], 10) || 0; if (r.p[hh][0] === 9 && r.p[hh][1] === '$MEASUREMENT') metric = parseInt(r.p[hh + 1][1], 10) || 0; } } continue; }
      if (r.t === 'ENDSEC') { section = ''; continue; }
      if (section === 'TABLES' && r.t === 'LAYER') { var nm = g(r, 2, ''), col = parseInt(g(r, 62, '7'), 10) || 7; if (nm && !layerOf[nm]) { layerOf[nm] = { name: nm, rgb: DXF_COLOURS[Math.abs(col)] || [0, 0, 0], off: col < 0 || (num(r, 70, 0) & 1) === 1 }; M.layers.push(layerOf[nm]); } continue; }
      if (section === 'OBJECTS') { if (r.t === 'LAYOUT' && !/^model$/i.test(String(g(r, 1, '')))) M.layouts++; continue; }
      if (section !== 'BLOCKS' && section !== 'ENTITIES') continue;
      if (r.t === 'BLOCK') { block = { base: [num(r, 10, 0), num(r, 20, 0)], items: [] }; blocks[g(r, 2, '')] = block; continue; }
      if (r.t === 'ENDBLK') { block = null; continue; }
      if (section === 'BLOCKS' && !block) continue;
      var tail = null;
      if (r.t === 'POLYLINE' || (r.t === 'INSERT' && num(r, 66, 0) === 1)) { tail = []; while (n + 1 < recs.length && recs[n + 1].t !== 'SEQEND' && (recs[n + 1].t === 'VERTEX' || recs[n + 1].t === 'ATTRIB')) tail.push(recs[++n]); if (n + 1 < recs.length && recs[n + 1].t === 'SEQEND') n++; }
      if (section === 'ENTITIES' && num(r, 67, 0) === 1) { M.paper++; continue; }
      var it = item(r, tail);
      if (it === undefined) { M.skipped[r.t] = (M.skipped[r.t] || 0) + 1; continue; }
      if (!it) continue;
      if (section === 'ENTITIES') M.counts[r.t] = (M.counts[r.t] || 0) + 1;
      (Array.isArray(it) ? it : [it]).forEach(function (x) { (block ? block.items : ents).push(x); });
    }
    var made = 0, full = false, missing = {};
    var put = function (items, m, over, depth) {                        // m = [a, b, c, d, e, f]: x' = a x + c y + e, y' = b x + d y + f
      for (var k = 0; k < items.length && !full; k++) {
        var x = items[k], L = x.L === '0' && over ? over : x.L, T = function (p) { return [m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]]; };
        if (x.k === 'pl') { M.lines.push({ layer: L, pts: x.pts.map(T), closed: !!x.closed }); made += x.pts.length; if (made > DXF_LIMIT) full = true; }
        else if (x.k === 'fill') { M.fills.push({ layer: L, paths: x.paths.map(function (q) { return q.map(T); }), solid: x.solid }); x.paths.forEach(function (q) { made += q.length; }); if (!x.solid) M.tinted = (M.tinted || 0) + 1; }
        else if (x.k === 'tx') { var sc = Math.hypot(m[0], m[1]); M.texts.push({ layer: L, p: T(x.p), h: x.h * sc, rot: x.rot + Math.atan2(m[1], m[0]) * 180 / Math.PI, lines: x.lines, ha: x.ha, va: x.va }); made += 4; }
        else if (x.k === 'in') {
          var b = blocks[x.name]; if (!b) { missing[x.name] = 1; continue; } if (depth >= 8) continue;
          var c = Math.cos(x.rot * Math.PI / 180), s = Math.sin(x.rot * Math.PI / 180), a = [c * x.sx, s * x.sx, -s * x.sy, c * x.sy, x.p[0], x.p[1]];
          a[4] -= a[0] * b.base[0] + a[2] * b.base[1]; a[5] -= a[1] * b.base[0] + a[3] * b.base[1];
          put(b.items, [m[0] * a[0] + m[2] * a[1], m[1] * a[0] + m[3] * a[1], m[0] * a[2] + m[2] * a[3], m[1] * a[2] + m[3] * a[3], m[0] * a[4] + m[2] * a[5] + m[4], m[1] * a[4] + m[3] * a[5] + m[5]], x.dim ? null : (L === '0' ? over : L), depth + 1);
        }
      }
    };
    put(ents, [1, 0, 0, 1, 0, 0], null, 0);
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, grow = function (p) { if (isFinite(p[0]) && isFinite(p[1])) { if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1]; } };
    M.lines.forEach(function (l) { l.pts.forEach(grow); }); M.fills.forEach(function (f) { f.paths.forEach(function (q) { q.forEach(grow); }); }); M.texts.forEach(function (t) { grow(t.p); });
    if (!isFinite(x0)) throw new Error('nothing to draw was found in the model space of this DXF');
    M.box = [x0, y0, x1, y1];
    M.lines.concat(M.texts, M.fills).forEach(function (o) { if (!layerOf[o.layer]) { layerOf[o.layer] = { name: o.layer, rgb: [0, 0, 0], off: false }; M.layers.push(layerOf[o.layer]); } });
    var u = DXF_UNITS[insunits]; if (!u) { u = metric ? DXF_UNITS[4] : DXF_UNITS[1]; M.unitsAssumed = true; }
    M.units = u[0]; M.unitFeet = u[1];
    if (M.unitsAssumed) M.notes.push('The file does not say what its units are. It was read as ' + M.units + ': check one known length before trusting any quantity.');
    var sk = Object.keys(M.skipped).filter(function (k) { return !/^(VIEWPORT|SEQEND|VERTEX|ATTDEF|POINT|ENDTAB|TABLE|EOF)$/.test(k); });
    if (sk.length) M.notes.push('Not drawn: ' + sk.map(function (k) { return M.skipped[k] + ' ' + k; }).join(', ') + '.');
    if (M.tinted) M.notes.push(M.tinted + (M.tinted === 1 ? ' patterned hatch is' : ' patterned hatches are') + ' shown as a light tint, not as the pattern.');
    if (M.approx) M.notes.push(M.approx + (M.approx === 1 ? ' curve is' : ' curves are') + ' drawn straight from point to point.');
    if (mirrored) M.notes.push(mirrored + ' mirrored ' + (mirrored === 1 ? 'object was' : 'objects were') + ' left out.');
    if (M.arrays) M.notes.push(M.arrays + ' block ' + (M.arrays === 1 ? 'array is' : 'arrays are') + ' drawn once, not repeated.');
    if (Object.keys(missing).length) M.notes.push('Blocks named but not in the file: ' + Object.keys(missing).slice(0, 6).join(', ') + '.');
    if (M.layouts || M.paper) M.notes.push('The file has ' + (M.layouts ? M.layouts + ' paper ' + (M.layouts === 1 ? 'layout' : 'layouts') : 'paper-space drawing') + '. The model was drawn whole instead: title blocks and viewports are not shown.');
    if (full) M.notes.push('The drawing is very large: it stops after ' + DXF_LIMIT + ' points.');
    return M;
  }
  var DXF_FT_SCALES = [[1, '1" = 1\'-0"'], [0.75, '3/4" = 1\'-0"'], [0.5, '1/2" = 1\'-0"'], [0.375, '3/8" = 1\'-0"'], [0.25, '1/4" = 1\'-0"'], [0.1875, '3/16" = 1\'-0"'], [0.125, '1/8" = 1\'-0"'], [0.1, '1" = 10\''], [0.0625, '1/16" = 1\'-0"'], [0.05, '1" = 20\''], [1 / 30, '1" = 30\''], [0.025, '1" = 40\''], [0.02, '1" = 50\''], [0.01, '1" = 100\''], [0.005, '1" = 200\'']];
  var DXF_RATIOS = [20, 25, 50, 75, 100, 125, 150, 200, 250, 500, 1000, 2000];
  /** The sheet a CAD model is put on: the largest usual scale at which it fits a D-size sheet (A1 for a metric file), then an E-size (A0), with half an inch of margin. */
  function dxfSheet(M) {
    var wFt = (M.box[2] - M.box[0]) * M.unitFeet, hFt = (M.box[3] - M.box[1]) * M.unitFeet, wide = wFt >= hFt, metric = /metre/.test(M.units), m = 0.5, pick = null;
    var papers = (metric ? [[33.11, 23.39, 'A1'], [46.81, 33.11, 'A0']] : [[36, 24, 'ARCH D'], [48, 36, 'ARCH E']]).map(function (p) { return wide ? p : [p[1], p[0], p[2]]; });
    var scales = metric ? DXF_RATIOS.map(function (n) { return [12 / n, '1:' + n]; }) : DXF_FT_SCALES;              // paper inches for one foot of building
    var fits = function (p, s) { return wFt * s <= p[0] - 2 * m + 1e-9 && hFt * s <= p[1] - 2 * m + 1e-9; };
    var cut = metric ? 12 / 100 : 0.125;
    papers.some(function (p) { return scales.some(function (s) { if (s[0] >= cut - 1e-9 && fits(p, s[0])) { pick = { p: p, s: s[0], text: s[1] }; return true; } return false; }); });
    if (!pick) scales.some(function (s) { if (fits(papers[1], s[0])) { pick = { p: papers[1], s: s[0], text: s[1] }; return true; } return false; });
    var fitted = !pick;
    if (!pick) {
      var s = Math.min((papers[1][0] - 2 * m) / Math.max(wFt, 1e-9), (papers[1][1] - 2 * m) / Math.max(hFt, 1e-9));
      if (metric) { var N = Math.ceil(12 / s); pick = { p: papers[1], s: 12 / N, text: '1:' + N }; } else { var F = Math.ceil(10 / s) / 10; pick = { p: papers[1], s: 1 / F, text: '1" = ' + F + '\'' }; }
    }
    var W = pick.p[0] * 72, H = pick.p[1] * 72, upp = 1 / (72 * pick.s), k = M.unitFeet / upp;
    return { w: W, h: H, paper: pick.p[2], upp: upp, text: pick.text, k: k, ox: (W - (M.box[2] - M.box[0]) * k) / 2 - M.box[0] * k, oy: (H - (M.box[3] - M.box[1]) * k) / 2 - M.box[1] * k, widthFt: wFt, heightFt: hFt, fitted: fitted };
  }
  /** The model on its sheet as a one-page PDF (bytes): hairlines in each layer's colour, text as text, one switchable layer per CAD layer; layers off or frozen in the file start hidden. */
  function dxfPdf(M, sheet) {
    var n2 = function (v) { return (Math.round(v * 100) / 100).toString(); }, X = function (p) { return n2(sheet.ox + p[0] * sheet.k) + ' ' + n2(sheet.oy + p[1] * sheet.k); };
    var esc = function (s) { return s.replace(/[^\x20-\xff]/g, '?').replace(/[\x7f-\x9f]/g, '?').replace(/([\\()])/g, '\\$1'); };
    var hex = function (s) { var o = 'FEFF'; for (var i = 0; i < s.length; i++) o += ('000' + s.charCodeAt(i).toString(16)).slice(-4); return '<' + o.toUpperCase() + '>'; };
    var by = {}; M.layers.forEach(function (l, i) { by[l.name] = { i: i, l: l, c: [] }; });
    M.lines.forEach(function (l) { if (l.pts.length < 2) return; var s = X(l.pts[0]) + ' m'; for (var i = 1; i < l.pts.length; i++) s += ' ' + X(l.pts[i]) + ' l'; by[l.layer].c.push(s + (l.closed ? ' h S' : ' S')); });
    var under = {}; M.layers.forEach(function (l) { under[l.name] = []; });
    (M.fills || []).forEach(function (f) {
      var rgb = by[f.layer].l.rgb.map(function (v) { return n2((f.solid ? v : 255 - (255 - v) * 0.12) / 255); }).join(' ');
      under[f.layer].push(rgb + ' rg ' + f.paths.map(function (q) { var s = X(q[0]) + ' m'; for (var i = 1; i < q.length; i++) s += ' ' + X(q[i]) + ' l'; return s + ' h'; }).join(' ') + ' f*');
    });
    M.texts.forEach(function (t) {
      var size = Math.max(1, t.h * sheet.k / 0.718), cap = t.h * sheet.k, a = t.rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), gap = cap * 1.6, nl = t.lines.length, px = sheet.ox + t.p[0] * sheet.k, py = sheet.oy + t.p[1] * sheet.k;
      t.lines.forEach(function (ln, i) {
        var w = ln.length * size * 0.5, dx = t.ha === 1 ? -w / 2 : t.ha === 2 ? -w : 0, dy = t.va === 1 ? -cap - i * gap : t.va === 2 ? ((nl - 1) / 2 - i) * gap - cap / 2 : (nl - 1 - i) * gap;
        by[t.layer].c.push('BT /F1 ' + n2(size) + ' Tf ' + n2(c) + ' ' + n2(s) + ' ' + n2(-s) + ' ' + n2(c) + ' ' + n2(px + dx * c - dy * s) + ' ' + n2(py + dx * s + dy * c) + ' Tm (' + esc(ln) + ') Tj ET');
      });
    });
    var content = '0.5 w 1 J 1 j\n', used = M.layers.filter(function (l) { return by[l.name].c.length || under[l.name].length; });
    used.forEach(function (l, i) { var rgb = l.rgb.map(function (v) { return n2(v / 255); }).join(' '); content += '/OC /L' + i + ' BDC ' + (under[l.name].length ? under[l.name].join('\n') + '\n' : '') + rgb + ' RG ' + rgb + ' rg\n' + by[l.name].c.join('\n') + '\nEMC\n'; });
    var refs = used.map(function (l, i) { return (6 + i) + ' 0 R'; }), objs = [
      '<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [' + refs.join(' ') + '] /D << /Order [' + refs.join(' ') + '] /OFF [' + used.map(function (l, i) { return l.off ? (6 + i) + ' 0 R' : ''; }).filter(Boolean).join(' ') + '] >> >> >>',
      '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
      '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + n2(sheet.w) + ' ' + n2(sheet.h) + '] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> /Properties << ' + used.map(function (l, i) { return '/L' + i + ' ' + (6 + i) + ' 0 R'; }).join(' ') + ' >> >> >>',
      '<< /Length ' + content.length + ' >>\nstream\n' + content + 'endstream',
      '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>'
    ].concat(used.map(function (l) { return '<< /Type /OCG /Name ' + hex(l.name) + ' >>'; }));
    var out = '%PDF-1.5\n%\xe2\xe3\xcf\xd3\n', offs = [];
    objs.forEach(function (o, i) { offs.push(out.length); out += (i + 1) + ' 0 obj\n' + o + '\nendobj\n'; });
    var xref = out.length; out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' + offs.map(function (o) { return ('0000000000' + o).slice(-10) + ' 00000 n \n'; }).join('') + 'trailer\n<< /Size ' + (objs.length + 1) + ' /Root 1 0 R >>\nstartxref\n' + xref + '\n%%EOF\n';
    var bytes = new Uint8Array(out.length); for (var i = 0; i < out.length; i++) bytes[i] = out.charCodeAt(i) & 255;
    return bytes;
  }
  /** What to tell the person about a CAD file just made into a sheet. */
  function dxfWords(M, sheet) {
    var n = function (v) { return (Math.round(v * 10) / 10).toString(); };
    return ['Drawn from the CAD model: ' + n(sheet.widthFt) + ' ft by ' + n(sheet.heightFt) + ' ft, in ' + M.units + ', on ' + (M.layers.length === 1 ? '1 layer' : M.layers.length + ' layers') + '. Put on ' + 'an ' + sheet.paper + ' sheet at ' + sheet.text + (sheet.fitted ? ', the largest scale it fits at' : '') + '.'].concat(M.notes);
  }
  /**
   * The takeoff as an ASCII DXF (R12 entities): one layer per item, areas and closed runs as closed polylines, open
   * runs as open ones, counts as points. Coordinates are feet (or metres) at each sheet's scale, y up, each sheet
   * set to the right of the one before so they do not overlap. Shapes on sheets with no scale are left out.
   */
  function takeoffDxf(conditions, shapes, uppOf, sheets, opts) {
    opts = opts || {}; var k = opts.metric ? M_PER_FT : 1, L = [], left = 0, skipped = 0, written = 0, byId = {};
    conditions.forEach(function (c) { byId[c.id] = c; });
    function g(code, v) { L.push(String(code), String(v)); }
    function layer(c) { return String(c.name).toUpperCase().replace(/[^A-Z0-9_-]+/g, '_').slice(0, 30) || 'ITEM'; }
    function r6(v) { return Math.round(v * 1e6) / 1e6; }
    g(0, 'SECTION'); g(2, 'HEADER'); g(9, '$INSUNITS'); g(70, opts.metric ? 6 : 2); g(0, 'ENDSEC');
    g(0, 'SECTION'); g(2, 'TABLES'); g(0, 'TABLE'); g(2, 'LAYER'); g(70, conditions.length);
    conditions.forEach(function (c, i) { g(0, 'LAYER'); g(2, layer(c)); g(70, 0); g(62, (i % 7) + 1); g(6, 'CONTINUOUS'); });
    g(0, 'ENDTAB'); g(0, 'ENDSEC'); g(0, 'SECTION'); g(2, 'ENTITIES');
    sheets.forEach(function (sh) {
      var upp = uppOf(sh.id), mine = shapes.filter(function (s) { return s.sheetId === sh.id && byId[s.condId] && (!opts.approvedOnly || s.approved); });
      if (!upp) { skipped += mine.filter(function (s) { return s.kind !== 'count'; }).length; if (!mine.some(function (s) { return s.kind === 'count'; })) return; }
      var f = (upp || 1) * k, H = sh.h * f;
      mine.forEach(function (s) {
        var c = byId[s.condId];
        if (s.kind === 'count') { if (!upp) return; g(0, 'POINT'); g(8, layer(c)); g(10, r6(left + s.pts[0][0] * f)); g(20, r6(H - s.pts[0][1] * f)); written++; return; }
        if (!upp) return;
        g(0, 'POLYLINE'); g(8, layer(c)); g(66, 1); g(70, s.kind === 'linear' && !s.closed ? 0 : 1);
        s.pts.forEach(function (p) { g(0, 'VERTEX'); g(8, layer(c)); g(10, r6(left + p[0] * f)); g(20, r6(H - p[1] * f)); });
        g(0, 'SEQEND'); written++;
      });
      if (upp) left += sh.w * f * 1.1;
    });
    g(0, 'ENDSEC'); g(0, 'EOF');
    return { text: L.join('\n') + '\n', written: written, skipped: skipped };
  }

  return {
    parseLength: parseLength, formatFeetInches: formatFeetInches,
    parseScaleNotes: parseScaleNotes, rankScales: rankScales, readScales: readScales, scheduleHeading: scheduleHeading, plans: plans, groupLines: groupLines, groupLinesPos: groupLinesPos,
    guessSheetNumber: guessSheetNumber, disciplineOf: disciplineOf,
    signedArea: signedArea, polyArea: polyArea, pathLength: pathLength, centroid: centroid,
    pointInPoly: pointInPoly, distToSegment: distToSegment, simplify: simplify, dropCollinear: dropCollinear,
    inkMask: inkMask, lumMap: lumMap, dropHairlines: dropHairlines, flood: flood, chamfer: chamfer, traceOuter: traceOuter,
    straightenOpenings: straightenOpenings, oneClickRoom: oneClickRoom,
    findSymbol: findSymbol, rollup: rollup, priceTotals: priceTotals, priceBid: priceBid, loadedRate: loadedRate,
    tableFromItems: tableFromItems, traceRun: traceRun, diffMasks: diffMasks, findSheetRefs: findSheetRefs, runChecks: runChecks,
    splinePoints: splinePoints, flipShape: flipShape, nestStrips: nestStrips, rollItemDir: rollItemDir, roomAtSpot: roomAtSpot, rollLayout: rollLayout, rollBest: rollBest, packRolls: packRolls, sharedRuns: sharedRuns, overlapArea: overlapArea, overlapReport: overlapReport, compareTakeoffs: compareTakeoffs, dimensionCheck: dimensionCheck, crc32: crc32, zipStore: zipStore, zipList: zipList, zipRead: zipRead, normSheet: normSheet, rankLines: rankLines, parseCSV: parseCSV, priceRows: priceRows, mergeProjects: mergeProjects, findDoors: findDoors, findDoorsLum: findDoorsLum, islandMask: islandMask, findSymbolOnFill: findSymbolOnFill, findSymbolAuto: findSymbolAuto, parseBidCell: parseBidCell, levelBids: levelBids, bidsFromRows: bidsFromRows, roomNumberLike: roomNumberLike, scheduleRoomColumns: scheduleRoomColumns, isRoomSchedule: isRoomSchedule, findRoomTags: findRoomTags, roomFromTag: roomFromTag, scaleViews: scaleViews, viewScaleAt: viewScaleAt, otherScaleAt: otherScaleAt, findFinishSchedule: findFinishSchedule, findSchedules: findSchedules, scheduleTrades: scheduleTrades, doorSchedule: doorSchedule, doorsOnPlan: doorsOnPlan, textBox: textBox, asTag: asTag, tagKey: tagKey, tagTexts: tagTexts, tagNear: tagNear, splitByTag: splitByTag, scheduleKind: scheduleKind, markSchedule: markSchedule, openingPlans: openingPlans, marksOnPlan: marksOnPlan, scheduleDiff: scheduleDiff, scheduleHeader: scheduleHeader, priceStatus: priceStatus, priceDraftChanges: priceDraftChanges, lineKind: lineKind, itemFromLine: itemFromLine, itemTemplate: itemTemplate, itemTemplateOk: itemTemplateOk, STANDARD_CODES: STANDARD_CODES, codesFor: codesFor, CO_STATUSES: CO_STATUSES, CO_CATS: CO_CATS, changeOrderTotals: changeOrderTotals, contractSum: contractSum, changeFigures: changeFigures, nextNumber: nextNumber, changedQty: changedQty, changeOrderFromTakeoff: changeOrderFromTakeoff, bidWithApproved: bidWithApproved, PO_STATUSES: PO_STATUSES, poOpen: poOpen, buyByVendor: buyByVendor, poDrafts: poDrafts, poTotal: poTotal, poNext: poNext, coNext: coNext, buyCsvRows: buyCsvRows, bidFigureOf: bidFigureOf, jobCard: jobCard, boardPut: boardPut, bidBoard: bidBoard, bidReadiness: bidReadiness, lostReasonProblem: lostReasonProblem, overrideProblem: overrideProblem, parseMappings: parseMappings, accountFor: accountFor, accountingRows: accountingRows, inchText: inchText, runSize: runSize, runElbows: runElbows, fittingsText: fittingsText, runsBySize: runsBySize, runsText: runsText, scene3d: scene3d, project3d: project3d, DUCT_COLOURS: DUCT_COLOURS, ACCOUNTING_COLUMNS: ACCOUNTING_COLUMNS, ACCOUNTING_PRESETS: ACCOUNTING_PRESETS, accountingColumns: accountingColumns, accountingShape: accountingShape, accountingPreset: accountingPreset, methodQuery: methodQuery, BID_STATUSES: BID_STATUSES, bidLocked: bidLocked, bidClean: bidClean, bidSnapshot: bidSnapshot, bidDrift: bidDrift, bidDue: bidDue, amountOf: amountOf, priceCellProblem: priceCellProblem, labourBase: labourBase, labourPairs: labourPairs, joinLabour: joinLabour, priceStatuses: priceStatuses, priceFacets: priceFacets, priceFilter: priceFilter, LIBRARY_VIEWS: LIBRARY_VIEWS, libraryView: libraryView, priceImpact: priceImpact, impactWords: impactWords, productivityBoth: productivityBoth, marginToMarkup: marginToMarkup, markupToMargin: markupToMargin, priceKey: priceKey, priceBookDiff: priceBookDiff, priceBookMerge: priceBookMerge, priceRef: priceRef, repriceList: repriceList, repriceApply: repriceApply, formulaDim: formulaDim, partDim: partDim, assemblyWarnings: assemblyWarnings, formulaEval: formulaEval, inputUnit: inputUnit, itemEnv: itemEnv, assemblyTest: assemblyTest, assemblyProblems: assemblyProblems, assemblyApply: assemblyApply, ASSEMBLY_EXAMPLES: ASSEMBLY_EXAMPLES, MEASURES: MEASURES, PART_FORMS: PART_FORMS, tradeConcrete: tradeConcrete, barCallout: barCallout, memberWeight: memberWeight, tradeSteel: tradeSteel, countOf: countOf, markIn: markIn, typCount: typCount, tagMultiplier: tagMultiplier, leaderIndex: leaderIndex, tagByLeader: tagByLeader, spacedSchedule: spacedSchedule, joinRuns: joinRuns, splitSize: splitSize, tidyDim: tidyDim, tableFromRules: tableFromRules, WALL_F: WALL_F, wallFeatures: wallFeatures, wallNet: wallNet, wallMask: wallMask, wallLines: wallLines, patchVec: patchVec, vecTurns: vecTurns, vecDist: vecDist, taughtVerdict: taughtVerdict, teachExample: teachExample, jsonFromReply: jsonFromReply, reviewPrompt: reviewPrompt, parseReview: parseReview, reviewBatches: reviewBatches, scopePrompt: scopePrompt, checkCitations: checkCitations, agentPrompt: agentPrompt, parseAgentReply: parseAgentReply,
    unitOut: unitOut, formatQty: formatQty, formatLength: formatLength, rateOut: rateOut, rateIn: rateIn, convertLine: convertLine, convertLines: convertLines,
    mixedOutline: mixedOutline, arcThrough: arcThrough, nearestEdge: nearestEdge, layerRole: layerRole, layerPreset: layerPreset, LAYER_PRESETS: LAYER_PRESETS, LAYER_ROLE_NAMES: LAYER_ROLE_NAMES, sheetRole: sheetRole,
    applyM: applyM, composeM: composeM, invertM: invertM, scaleOfM: scaleOfM, stitchTransform: stitchTransform, buttTransform: buttTransform, stitchExtent: stitchExtent, seamCheck: seamCheck, partBox: partBox,
    roomsTable: roomsTable, pathSegments: pathSegments, segmentEnds: segmentEnds, takeoffDxf: takeoffDxf,
    clipConvex: clipConvex, subtractConvex: subtractConvex, segInConvex: segInConvex, splitByOutlines: splitByOutlines,
    outlineIoU: outlineIoU, interiorPoints: interiorPoints, scoreSummary: scoreSummary, MODEL_CASES: MODEL_CASES, scoreNamed: scoreNamed, isLocalUrl: isLocalUrl, spokenCommand: spokenCommand, spokenClosest: spokenClosest, soundKey: soundKey, parsePitch: parsePitch, slopeFactor: slopeFactor, hipFactor: hipFactor, tradeRoof: tradeRoof, tradeCeiling: tradeCeiling, tradeSiding: tradeSiding, tradeSoffit: tradeSoffit, tradeGlazing: tradeGlazing, tradePlumbing: tradePlumbing, tradeElectrical: tradeElectrical, TRADE_SUITES: TRADE_SUITES, suiteParts: suiteParts, tradeRun: tradeRun, tradeWriteRows: tradeWriteRows, tradeMetricIn: tradeMetricIn, tradeRowsMetric: tradeRowsMetric, roomAtPoint: roomAtPoint, partByWidth: partByWidth, detailCallouts: detailCallouts, sheetKey: sheetKey, roomNumbersIn: roomNumbersIn, borderArea: borderArea, takeoffBySheet: takeoffBySheet, compareBySheet: compareBySheet, buyList: buyList, compareBuyLists: compareBuyLists, importConflicts: importConflicts, transitionKind: transitionKind,
    runVertical: runVertical, partRows: partRows, COVERAGE: COVERAGE, groutPerSF: groutPerSF, labourOnly: labourOnly,
    tradeRows: tradeRows, tradeItems: tradeItems, tradeInputs: tradeInputs, tradeWords: tradeWords, tradeStatus: tradeStatus, methodWords: methodWords, methodRank: methodRank,
    dxfKind: dxfKind, dxfRead: dxfRead, dxfSheet: dxfSheet, dxfPdf: dxfPdf, dxfWords: dxfWords, dxfMText: dxfMText, dxfBulged: dxfBulged
  };
});
