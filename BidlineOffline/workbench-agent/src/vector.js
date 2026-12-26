/* Takeoff Workbench: vector engine.
 * Works on the lines a PDF page draws, not on a picture of them: which strokes are hatch, where doorways
 * close, the room around a click with its corners on real line ends, and every copy of a marked symbol.
 * Pure functions with no DOM access, so the same file runs in the page and in Node tests.
 * Written from published methods: Bresenham lines, 4-neighbour flood fill, crack-following contours,
 * Douglas-Peucker simplification, constellation (anchor and vote) matching.
 * Units are the caller's pixels unless a name says otherwise; pxPerFt converts where feet matter.
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.TKVec = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var F_CURVE = 1, F_FILL = 2, F_DASH = 4, F_SEAL = 8, F_SWING = 16, F_PALE = 32;
  var M_HATCH = 1;

  /* ---------- geometry holder ---------- */

  /** segs: flat [x0, y0, x1, y1, ...]; width: stroke width per segment; flags: F_* bits per segment. */
  function geom(segs, width, flags, lum) {
    var n = segs.length >> 2;
    // lum: how light each stroke's ink is, 0 black to 255 white (a fill's own tone for a filled edge); black when not given
    return { n: n, segs: segs, width: width || new Float32Array(n), flags: flags || new Uint8Array(n), lum: lum || new Uint8Array(n) };
  }
  /** From the older [[x0, y0, x1, y1], ...] list, which carries no widths or flags. */
  function fromList(list) {
    var a = new Float64Array(list.length * 4);
    for (var i = 0; i < list.length; i++) { a[i * 4] = list[i][0]; a[i * 4 + 1] = list[i][1]; a[i * 4 + 2] = list[i][2]; a[i * 4 + 3] = list[i][3]; }
    return geom(a);
  }
  function concat(g, extra, flag) {
    var n = g.n + extra.length, s = new Float64Array(n * 4), w = new Float32Array(n), f = new Uint8Array(n);
    s.set(g.segs); w.set(g.width); f.set(g.flags); var lm = new Uint8Array(n); if (g.lum) lm.set(g.lum);
    for (var i = 0; i < extra.length; i++) { var o = (g.n + i) * 4; s[o] = extra[i][0]; s[o + 1] = extra[i][1]; s[o + 2] = extra[i][2]; s[o + 3] = extra[i][3]; f[g.n + i] = flag; }
    return geom(s, w, f, lm);
  }
  function segLen(g, i) { var o = i * 4; return Math.hypot(g.segs[o + 2] - g.segs[o], g.segs[o + 3] - g.segs[o + 1]); }
  function distPointSeg(px, py, ax, ay, bx, by) {
    var dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy, t = L ? ((px - ax) * dx + (py - ay) * dy) / L : 0;
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    return Math.hypot(px - ax - t * dx, py - ay - t * dy);
  }
  function median(a) { if (!a.length) return 0; var b = a.slice().sort(function (x, y) { return x - y; }), m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; }

  /* ---------- spatial indexes ---------- */

  function pointGrid(cell) {
    var m = new Map();
    function key(ix, iy) { return (iy + 8192) * 262144 + (ix + 8192); }
    return {
      add: function (x, y, v) { var k = key(Math.floor(x / cell), Math.floor(y / cell)), b = m.get(k); if (!b) m.set(k, (b = [])); b.push(x, y, v); },
      /** Calls fn(x, y, v, dist) for every point within r. */
      near: function (x, y, r, fn) {
        var x0 = Math.floor((x - r) / cell), x1 = Math.floor((x + r) / cell), y0 = Math.floor((y - r) / cell), y1 = Math.floor((y + r) / cell);
        for (var iy = y0; iy <= y1; iy++) for (var ix = x0; ix <= x1; ix++) {
          var b = m.get(key(ix, iy)); if (!b) continue;
          for (var k = 0; k < b.length; k += 3) { var d = Math.hypot(b[k] - x, b[k + 1] - y); if (d <= r) fn(b[k], b[k + 1], b[k + 2], d); }
        }
      }
    };
  }
  /** Segments by the cells they pass through, for "is any line within r of this point". */
  function segGrid(g, cell, keep) {
    var m = new Map();
    function key(ix, iy) { return (iy + 8192) * 262144 + (ix + 8192); }
    for (var i = 0; i < g.n; i++) {
      if (keep && !keep(i)) continue;
      var o = i * 4, ax = g.segs[o], ay = g.segs[o + 1], bx = g.segs[o + 2], by = g.segs[o + 3];
      var steps = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / (cell / 2))), last = -1;
      for (var s = 0; s <= steps; s++) {
        var k = key(Math.floor((ax + (bx - ax) * s / steps) / cell), Math.floor((ay + (by - ay) * s / steps) / cell));
        if (k === last) continue; last = k;
        var b = m.get(k); if (!b) m.set(k, (b = [])); if (b[b.length - 1] !== i) b.push(i);
      }
    }
    return {
      /** Calls fn(i, dist) for every indexed segment within r of the point (r no larger than half a cell). */
      near: function (x, y, r, fn) {
        var cx = Math.floor(x / cell), cy = Math.floor(y / cell), seen = null;
        for (var iy = cy - 1; iy <= cy + 1; iy++) for (var ix = cx - 1; ix <= cx + 1; ix++) {
          var b = m.get(key(ix, iy)); if (!b) continue;
          for (var k = 0; k < b.length; k++) {
            var i = b[k]; if (seen && seen[i]) continue; (seen || (seen = {}))[i] = 1;
            var o = i * 4, d = distPointSeg(x, y, g.segs[o], g.segs[o + 1], g.segs[o + 2], g.segs[o + 3]);
            if (d <= r) fn(i, d);
          }
        }
      }
    };
  }

  /* ---------- reading a page's paths ---------- */

  function mulM(m, n) {
    return [m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
      m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5]];
  }
  /**
   * Every painted segment of a page with its stroke width and what kind of ink it is.
   * ops: { fnArray, argsArray } from the PDF library; OPS: its operator numbers; base: the viewport matrix.
   * Curves become short chords flagged F_CURVE (a door swing stays one closed arc). A path that is filled and
   * never stroked is flagged F_FILL with width 0. A dashed stroke is flagged F_DASH. A clip-only path is dropped.
   * Colour matters twice: a path filled in paper white is a mask behind a tag or a door leaf, not ink, and is
   * dropped; a stroke in a pale screen (a background drawn grey) and a broad shape filled in a light tone are flagged F_PALE.
   * A shape painted as a clip and a larger filled box is read by the clip's outline.
   */
  function readPaths(ops, OPS, base, opts) {
    opts = opts || {};
    var cap = (opts.limit || 250000) * 4, chords = opts.chords || 6, S = [], Wd = [], Fl = [], Lm = [], truncated = false;
    var st = { m: base ? base.slice() : [1, 0, 0, 1, 0, 0], lw: 1, dash: false, fill: 0, stroke: 0, clip: null }, stack = [], pend = [], open = null, clipNext = false;
    function copy() { return { m: st.m.slice(), lw: st.lw, dash: st.dash, fill: st.fill, stroke: st.stroke, clip: st.clip }; }
    function boxOf(a) { var b = [Infinity, Infinity, -Infinity, -Infinity]; for (var k = 0; k < a.length; k += 5) { b[0] = Math.min(b[0], a[k], a[k + 2]); b[1] = Math.min(b[1], a[k + 1], a[k + 3]); b[2] = Math.max(b[2], a[k], a[k + 2]); b[3] = Math.max(b[3], a[k + 1], a[k + 3]); } return b; }
    // the path just built becomes the clip: what is painted after it shows only inside it, until the matching restore
    function takeClip() { if (clipNext && pend.length) st.clip = { segs: pend.slice(), box: boxOf(pend) }; clipNext = false; }
    function lum(a) { return a && a.length >= 3 ? (0.299 * a[0] + 0.587 * a[1] + 0.114 * a[2]) / 255 : 0; }
    function pt(x, y) { return [st.m[0] * x + st.m[2] * y + st.m[4], st.m[1] * x + st.m[3] * y + st.m[5]]; }
    function emit(a, b, flag) { pend.push(a[0], a[1], b[0], b[1], flag); }
    // PDF layers: content marked as belonging to a layer the caller says is hidden is not read. opts.visible is
    // given the layer reference the PDF library puts in the list ({ type: 'OCG', id }) and answers true or false.
    var marks = [], hidden = 0;
    function flush(fill) {
      takeClip();
      if (hidden) { pend = []; open = null; return; }                         // drawn on a hidden layer
      // A shape painted as "clip to its outline, then fill a larger box" (how many CAD programs write wall poche and
      // solid hatch): the ink is the clip's outline, not the box, whose edges are never seen.
      if (fill && st.clip && pend.length) {
        var fb = boxOf(pend), cb = st.clip.box;
        if (fb[0] <= cb[0] + 0.5 && fb[1] <= cb[1] + 0.5 && fb[2] >= cb[2] - 0.5 && fb[3] >= cb[3] - 0.5) pend = st.clip.segs.slice();
      }
      if (fill && st.fill >= 0.92) { pend = []; open = null; return; }       // a paper-white fill hides, it does not draw
      // a stroke in a pale screen, or a broad shape filled in a light tone (a zone shaded behind the plan): seen, but never a wall
      var w = fill ? 0 : st.lw * Math.sqrt(Math.abs(st.m[0] * st.m[3] - st.m[1] * st.m[2])), pale = !fill && st.stroke >= 0.6 ? F_PALE : 0;
      if (fill && st.fill >= 0.8 && pend.length >= 15) {
        // Light walls are filled in light tones too, so the tone alone says nothing. A wall is a thin shape (its area
        // over its outline's length is half its thickness); a shaded zone is broad. Broad here is over 14 points,
        // which no wall reaches at the scales plans are drawn at.
        var ar = 0, pe = 0;
        for (var q = 0; q < pend.length; q += 5) { ar += pend[q] * pend[q + 3] - pend[q + 2] * pend[q + 1]; pe += Math.hypot(pend[q + 2] - pend[q], pend[q + 3] - pend[q + 1]); }
        if (pe > 0 && Math.abs(ar) / 2 / pe > 14) pale = F_PALE;
      }
      for (var k = 0; k < pend.length; k += 5) {
        if (Math.abs(pend[k] - pend[k + 2]) + Math.abs(pend[k + 1] - pend[k + 3]) < 0.05) continue;
        if (S.length >= cap) { truncated = true; break; }
        S.push(pend[k], pend[k + 1], pend[k + 2], pend[k + 3]); Wd.push(w); Lm.push(Math.max(0, Math.min(255, Math.round((fill ? st.fill : st.stroke) * 255))));
        Fl.push(pend[k + 4] | (fill ? F_FILL : 0) | (st.dash && !fill ? F_DASH : 0) | pale);
      }
      pend = []; open = null;
    }
    function closeOpen() { if (open && open.cur && open.first && (open.cur[0] !== open.first[0] || open.cur[1] !== open.first[1])) emit(open.cur, open.first, 0); }
    var fn = ops.fnArray, args = ops.argsArray;
    for (var i = 0; i < fn.length; i++) {
      var f = fn[i], a = args[i];
      if (f === OPS.save) stack.push(copy());
      else if (f === OPS.beginMarkedContent || f === OPS.beginMarkedContentProps) {
        var off = 0;
        if (f === OPS.beginMarkedContentProps && opts.visible && a && a[0] === 'OC' && a[1]) { try { off = opts.visible(a[1]) ? 0 : 1; } catch (eV) { off = 0; } }
        marks.push(off); hidden += off;
      }
      else if (f === OPS.endMarkedContent) { if (marks.length) hidden -= marks.pop(); }
      else if (f === OPS.restore) { if (stack.length) st = stack.pop(); }
      else if (f === OPS.transform) st.m = mulM(st.m, a);
      else if (f === OPS.setLineWidth) st.lw = +a[0] || 0;
      else if (f === OPS.setDash) st.dash = !!(a && a[0] && a[0].length);
      else if (f === OPS.setFillRGBColor) st.fill = lum(a);
      else if (f === OPS.setStrokeRGBColor) st.stroke = lum(a);
      else if (f === OPS.paintFormXObjectBegin) { stack.push(copy()); if (a && a[0] && a[0].length === 6) st.m = mulM(st.m, a[0]); }
      else if (f === OPS.paintFormXObjectEnd) { if (stack.length) st = stack.pop(); }
      else if (f === OPS.constructPath) {
        // pdf.js can hand one path over in two pieces (its operator list is cut in chunks, and the cut can fall between a
        // move and the line after it): a path piece that follows another with nothing painted between carries on from it
        var went = i > 0 && fn[i - 1] === OPS.constructPath ? open : null;
        var sub = a[0], co = a[1], j = 0, cur = went ? went.cur : null, first = went ? went.first : null, raw = went ? went.raw : null;
        for (var s = 0; s < sub.length; s++) {
          var o = sub[s];
          if (o === OPS.moveTo) { raw = [co[j], co[j + 1]]; cur = pt(raw[0], raw[1]); first = cur; j += 2; }
          else if (o === OPS.lineTo) { var n = pt(co[j], co[j + 1]); if (cur) emit(cur, n, 0); cur = n; raw = [co[j], co[j + 1]]; j += 2; }
          else if (o === OPS.rectangle) {
            var x = co[j], y = co[j + 1], w = co[j + 2], h = co[j + 3]; j += 4;
            var c0 = pt(x, y), c1 = pt(x + w, y), c2 = pt(x + w, y + h), c3 = pt(x, y + h);
            emit(c0, c1, 0); emit(c1, c2, 0); emit(c2, c3, 0); emit(c3, c0, 0); cur = first = c0; raw = [x, y];
          } else if (o === OPS.curveTo || o === OPS.curveTo2 || o === OPS.curveTo3) {
            var p0 = raw, p1, p2, p3;
            if (o === OPS.curveTo) { p1 = [co[j], co[j + 1]]; p2 = [co[j + 2], co[j + 3]]; p3 = [co[j + 4], co[j + 5]]; j += 6; }
            else if (o === OPS.curveTo2) { p1 = raw; p2 = [co[j], co[j + 1]]; p3 = [co[j + 2], co[j + 3]]; j += 4; }
            else { p1 = [co[j], co[j + 1]]; p3 = [co[j + 2], co[j + 3]]; p2 = p3; j += 4; }
            if (p0 && cur) {
              var prev = cur;
              for (var t = 1; t <= chords; t++) {
                var u = t / chords, v = 1 - u, bx = v * v * v * p0[0] + 3 * v * v * u * p1[0] + 3 * v * u * u * p2[0] + u * u * u * p3[0],
                  by = v * v * v * p0[1] + 3 * v * v * u * p1[1] + 3 * v * u * u * p2[1] + u * u * u * p3[1], q = pt(bx, by);
                emit(prev, q, F_CURVE); prev = q;
              }
              cur = prev;
            }
            raw = p3;
          } else if (o === OPS.closePath) { if (cur && first) emit(cur, first, 0); cur = first; }
        }
        open = { cur: cur, first: first, raw: raw };
      } else if (f === OPS.stroke || f === OPS.fillStroke || f === OPS.eoFillStroke) flush(false);
      else if (f === OPS.closeStroke || f === OPS.closeFillStroke || f === OPS.closeEOFillStroke) { closeOpen(); flush(false); }
      else if (f === OPS.fill || f === OPS.eoFill) flush(true);
      else if (f === OPS.clip || f === OPS.eoClip) clipNext = true;
      else if (f === OPS.endPath) { takeClip(); pend = []; open = null; }
    }
    var g = geom(Float64Array.from(S), Float32Array.from(Wd), Uint8Array.from(Fl), Uint8Array.from(Lm));
    g.truncated = truncated;
    if (opts.arcs !== false) g.arcs = markChordArcs(g);
    return g;
  }
  /**
   * Arcs drawn as a chain of short straight chords. Many CAD programs write a door swing or a round fixture to PDF
   * that way, not as a curve. A chain counts when it has four or more strokes joined end to end, all much the same
   * length, each turning the same way by 2 to 30 degrees, for 12 degrees or more in all (a door drawn part open sweeps little). Its strokes are flagged
   * F_CURVE, so a door swing is found and a fixture is not taken for a wall. Filled shapes are left alone.
   * Returns how many strokes were flagged.
   */
  function markChordArcs(g) {
    var n = g.n, flagged = 0, i = 0;
    function turn(a, b) {
      var oa = a * 4, ob = b * 4, ux = g.segs[oa + 2] - g.segs[oa], uy = g.segs[oa + 3] - g.segs[oa + 1], vx = g.segs[ob + 2] - g.segs[ob], vy = g.segs[ob + 3] - g.segs[ob + 1];
      return Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy) * 180 / Math.PI;
    }
    function joins(a, b) { var oa = a * 4, ob = b * 4; return Math.abs(g.segs[oa + 2] - g.segs[ob]) < 0.05 && Math.abs(g.segs[oa + 3] - g.segs[ob + 1]) < 0.05; }
    while (i < n - 3) {
      if (g.flags[i] & (F_CURVE | F_FILL) || !joins(i, i + 1)) { i++; continue; }
      var t0 = turn(i, i + 1), sign = t0 > 0 ? 1 : -1, L0 = segLen(g, i), j = i, total = 0;
      if (Math.abs(t0) < 2 || Math.abs(t0) > 30 || L0 < 0.3) { i++; continue; }
      while (j + 1 < n && !(g.flags[j + 1] & (F_CURVE | F_FILL)) && joins(j, j + 1)) {
        var t = turn(j, j + 1), L = segLen(g, j + 1);
        // the last chord of an arc may be a short remainder; inside the chain the chords keep one length
        if (t * sign < 2 || t * sign > 30 || L > 1.35 * L0 || L < 0.2 * L0) break;
        total += Math.abs(t); j++;
        if (L < 0.7 * L0) break;
      }
      if (j - i + 1 >= 4 && total >= 12) { for (var k = i; k <= j; k++) { g.flags[k] |= F_CURVE; flagged++; } i = j + 1; }
      else i++;
    }
    return flagged;
  }

  /* ---------- hatch ---------- */

  /**
   * Marks strokes that are hatch: many parallel lines at an even pitch that overlap along their length.
   * Walls do not do that; a floor pattern, a ceiling grid and wall poche do. Returns a Uint8Array, M_HATCH per stroke.
   * A line much heavier than the rest of its family stays a wall, and so does one much longer than the rest unless it
   * sits inside the pattern on its pitch (a wall riding the pattern is at its edge or off its pitch).
   * opts: maxPitch (px between rows), minRows, angleTol (degrees), minLen, rowEps.
   */
  function classifyHatch(g, opts) {
    opts = opts || {};
    var maxPitch = opts.maxPitch || 16, minRows = opts.minRows || 8, tol = opts.angleTol || 2, minLen = opts.minLen || 3;
    var rowEps = opts.rowEps || 0.75, marks = new Uint8Array(g.n), nb = Math.round(180 / tol), buckets = {}, angSum = {};
    for (var i = 0; i < g.n; i++) {
      if (g.flags[i] & (F_CURVE | F_FILL | F_SEAL)) continue;
      var o = i * 4, dx = g.segs[o + 2] - g.segs[o], dy = g.segs[o + 3] - g.segs[o + 1];
      if (Math.hypot(dx, dy) < minLen) continue;
      var ang = Math.atan2(dy, dx) * 180 / Math.PI; if (ang < 0) ang += 180; if (ang >= 180) ang -= 180;
      // the buckets are set a quarter step off, so the angles drawings are full of (0, 30, 45, 60, 90) fall in the
      // middle of one and a pattern drawn at exactly 45 degrees is not split in two by rounding
      var b = ((Math.round(ang / tol - 0.25) % nb) + nb) % nb; (buckets[b] || (buckets[b] = [])).push(i);
      angSum[b] = (angSum[b] || 0) + (b === 0 && ang > 90 ? ang - 180 : ang);
    }
    Object.keys(buckets).forEach(function (bk) {
      var items = buckets[bk], th = angSum[bk] / items.length * Math.PI / 180, ux = Math.cos(th), uy = Math.sin(th);   // the family's own mean direction
      if (items.length < minRows) return;
      var rows = [], recs = items.map(function (i) {
        var o = i * 4, ta = g.segs[o] * ux + g.segs[o + 1] * uy, tb = g.segs[o + 2] * ux + g.segs[o + 3] * uy;
        return { i: i, d: -(g.segs[o] + g.segs[o + 2]) / 2 * uy + (g.segs[o + 1] + g.segs[o + 3]) / 2 * ux, t0: Math.min(ta, tb), t1: Math.max(ta, tb) };
      }).sort(function (p, q) { return p.d - q.d; });
      recs.forEach(function (r) {                      // pieces of one drawn line (dashes, split paths) are one row
        for (var k = rows.length - 1; k >= 0 && rows[k].d >= r.d - rowEps; k--) {
          var w = rows[k];
          if (r.t0 <= w.t1 + maxPitch && r.t1 >= w.t0 - maxPitch) { w.t0 = Math.min(w.t0, r.t0); w.t1 = Math.max(w.t1, r.t1); w.m.push(r.i); w.w = Math.max(w.w, g.width[r.i]); return; }
        }
        rows.push({ d: r.d, t0: r.t0, t1: r.t1, m: [r.i], w: g.width[r.i] });
      });
      // the dashes of one line come in no order along it, so two far apart may each have begun a row before the ones
      // between them came: join rows of one line that now reach each other
      for (var a = 0; a < rows.length; a++) for (var b = a + 1; b < rows.length && rows[b].d - rows[a].d <= rowEps; b++) {
        var p = rows[a], q = rows[b]; if (q.t0 > p.t1 + maxPitch || q.t1 < p.t0 - maxPitch) continue;
        p.t0 = Math.min(p.t0, q.t0); p.t1 = Math.max(p.t1, q.t1); p.m = p.m.concat(q.m); p.w = Math.max(p.w, q.w); rows.splice(b, 1); b = a;
      }
      var open = [], done = [];
      rows.forEach(function (r) {
        var best = null, bestGap = Infinity, keep = [];
        open.forEach(function (c) {
          var last = c[c.length - 1], gap = r.d - last.d;
          if (gap > maxPitch) { done.push(c); return; }
          keep.push(c);
          if (gap <= rowEps) return;
          var ov = Math.min(r.t1, last.t1) - Math.max(r.t0, last.t0), sp = Math.min(r.t1 - r.t0, last.t1 - last.t0);
          if (sp > 0 && ov / sp >= 0.5 && gap < bestGap) { best = c; bestGap = gap; }
        });
        open = keep;
        if (best) best.push(r); else open.push([r]);
      });
      done.concat(open).forEach(function (c) {
        if (c.length < minRows) return;
        var gaps = [], spans = [], widths = [];
        for (var k = 0; k < c.length; k++) { if (k) gaps.push(c[k].d - c[k - 1].d); spans.push(c[k].t1 - c[k].t0); widths.push(c[k].w); }
        var mg = median(gaps), even = gaps.filter(function (x) { return Math.abs(x - mg) <= 0.35 * mg; }).length / gaps.length;
        if (even < 0.7) return;
        var ms = median(spans), mw = median(widths);
        c.forEach(function (r, k) {
          if (mw > 0 && r.w >= 2 * mw) return;
          // A line much longer than the rest stays a wall, unless it sits inside the pattern exactly on its pitch, with
          // a row one pitch away on each side. A diagonal hatch across a room is made of lines of every length (short
          // in the corners and round the lettering, long through the middle); a wall the pattern runs up to is at the
          // pattern's edge or off its pitch.
          var onPitch = k > 0 && k < c.length - 1 && Math.abs(r.d - c[k - 1].d - mg) <= 0.35 * mg && Math.abs(c[k + 1].d - r.d - mg) <= 0.35 * mg;
          if ((r.t1 - r.t0) > 3 * ms && !onPitch) return;
          r.m.forEach(function (i) { marks[i] = M_HATCH; });
        });
      });
    });
    // a cut corner of the outline can run the hatch's own way and sit on its pitch. It is told from a hatch line by its
    // ends: each meets the end of another line of the outline, where a hatch line stops part-way along one
    var tips = {}, tip = function (x, y) { return Math.round(x) + ',' + Math.round(y); };
    for (var e = 0; e < g.n; e++) {
      if (marks[e] || g.flags[e] & (F_CURVE | F_FILL | F_SEAL | F_DASH)) continue;
      [0, 2].forEach(function (k) { var x = g.segs[e * 4 + k], y = g.segs[e * 4 + k + 1], t = tip(x, y); (tips[t] || (tips[t] = [])).push([x, y, e]); });
    }
    var meets = function (i, x, y) {
      var o = i * 4, dx = g.segs[o + 2] - g.segs[o], dy = g.segs[o + 3] - g.segs[o + 1], L = Math.hypot(dx, dy);
      for (var a = -1; a <= 1; a++) for (var b = -1; b <= 1; b++) if ((tips[tip(x + a, y + b)] || []).some(function (p) {
        var q = p[2] * 4, ex = g.segs[q + 2] - g.segs[q], ey = g.segs[q + 3] - g.segs[q + 1], M = Math.hypot(ex, ey);
        return Math.hypot(p[0] - x, p[1] - y) <= 0.6 && M >= 6 && Math.abs(dx * ey - dy * ex) > 0.3 * L * M;
      })) return true;
      return false;
    };
    for (var h = 0; h < g.n; h++) if (marks[h] && meets(h, g.segs[h * 4], g.segs[h * 4 + 1]) && meets(h, g.segs[h * 4 + 2], g.segs[h * 4 + 3])) marks[h] = 0;
    return marks;
  }

  /* ---------- dimension lines ---------- */

  var LEN_TEXT = /^\d+(\.\d+)?\s*(?:'|\u2032|ft\b\.?)\s*(?:-\s*)?(?:\d+(?:\s+\d+\/\d+)?\s*(?:"|\u2033|in\b\.?)?)?$|^\d+(?:\s+\d+\/\d+)?\s*(?:"|\u2033|in\b\.?)$/i;
  /**
   * Marks dimension lines: the stroke a printed length sits on. texts: [{ str, cx, cy, w, h, rot }] with the
   * text's centre, its length along the baseline, its letter height and its turn in degrees. For each text that
   * is a bare length ("20 ft - 0 in", "10' - 7\"", "9 1/2\""), the nearest stroke running the same way within
   * 1.6 letter heights of the text's centre is the dimension line, with any piece of it broken round the text. A
   * stroke that runs the whole length of the text and past it is taken before a shorter one that happens to be nearer.
   * A dimension line drawn across a room is not a wall, whatever pen it is in. Returns a Uint8Array (1 = marked).
   */
  function dimensionLines(g, texts) {
    var out = new Uint8Array(g.n), grid = segGrid(g, 16, function (i) { return !(g.flags[i] & (F_CURVE | F_FILL | F_SEAL)); });
    (texts || []).forEach(function (t) {
      if (!LEN_TEXT.test(String(t.str || '').trim())) return;
      var r = (t.rot || 0) * Math.PI / 180, dx = Math.cos(r), dy = Math.sin(r), reach = 1.6 * t.h, cands = [], best = Infinity, seen = {};
      for (var a = -t.w / 2 - 8; a <= t.w / 2 + 8; a += 8) {                 // look along the text for strokes close under or over it
        for (var b = -reach; b <= reach; b += 8) grid.near(t.cx + dx * a - dy * b, t.cy + dy * a + dx * b, 8, function (i) { seen[i] = 1; });
      }
      Object.keys(seen).forEach(function (k) {
        var i = +k, o = i * 4, L = segLen(g, i); if (L < Math.max(6, 0.5 * t.h)) return;
        var ux = (g.segs[o + 2] - g.segs[o]) / L, uy = (g.segs[o + 3] - g.segs[o + 1]) / L;
        if (Math.abs(ux * dx + uy * dy) < 0.98) return;                      // runs the way the text reads
        var px = t.cx - g.segs[o], py = t.cy - g.segs[o + 1], along = px * ux + py * uy, off = Math.abs(px * uy - py * ux);
        if (off > reach || along < -0.75 * t.w || along > L + 0.75 * t.w) return;
        if (L < t.w && (along < 0 || along > L)) return;                     // a tick beside the text is not the line
        // a dimension line runs the whole length of its text and past it; a table edge or a chair beside the text does not
        cands.push({ i: i, off: off, under: along >= 0.45 * t.w && along <= L - 0.45 * t.w, pale: !!(g.flags[i] & F_PALE) });
      });
      // the pale box some programs lay behind a dimension's text, to blank what is under it, is not the dimension line
      if (cands.some(function (c) { return !c.pale; })) cands = cands.filter(function (c) { return !c.pale; });
      if (cands.some(function (c) { return c.under; })) cands = cands.filter(function (c) { return c.under; });
      cands.forEach(function (c) { if (c.off < best) best = c.off; });
      cands.forEach(function (c) { if (c.off <= best + 1) out[c.i] = 1; });  // the nearest line, and its other half
    });
    return out;
  }

  /* ---------- lines that run through the building ---------- */

  /**
   * Marks structural grid lines and other reference lines drawn across the plan: a long straight stroke that passes
   * clean through four or more other strokes (each carries on past the crossing on both sides) and ends in open
   * paper or at a bubble, not at another long stroke. A wall's face stops where it meets another wall; a grid line
   * does not, and it runs on past the building to its bubble. minLen: the shortest line considered, in drawing units.
   * Returns a Uint8Array (1 = a through line).
   */
  function throughLines(g, marks, minLen) {
    var out = new Uint8Array(g.n), plain = function (i) { return !(g.flags[i] & (F_CURVE | F_FILL | F_SEAL | F_DASH | F_PALE)) && !(marks && marks[i]); };
    var cand = []; for (var i = 0; i < g.n; i++) if (plain(i) && segLen(g, i) >= minLen) cand.push(i);
    if (!cand.length) return out;
    var grid = segGrid(g, 16, function (k) { return plain(k) && segLen(g, k) >= 12; });
    cand.forEach(function (ci) {
      var o = ci * 4, ax = g.segs[o], ay = g.segs[o + 1], bx = g.segs[o + 2], by = g.segs[o + 3], L = segLen(g, ci), ux = (bx - ax) / L, uy = (by - ay) / L;
      var seen = {}, cross = 0, held = false, steps = Math.ceil(L / 8);
      for (var st = 0; st <= steps && !held; st++) {
        var px = ax + ux * L * st / steps, py = ay + uy * L * st / steps;
        grid.near(px, py, 8, function (k) {
          if (k === ci || seen[k]) return; seen[k] = 1;
          var q = k * 4, cx = g.segs[q], cy = g.segs[q + 1], dx = g.segs[q + 2] - cx, dy = g.segs[q + 3] - cy, M = Math.hypot(dx, dy), vx = dx / M, vy = dy / M;
          var sin = ux * vy - uy * vx;
          if (Math.abs(sin) < 0.5) {
            // running the same way: only one that meets this line's end matters (a wall face carried on by another)
            return;
          }
          // where the two lines meet, as a distance along each
          var t = ((cx - ax) * vy - (cy - ay) * vx) / sin, u = ((cx - ax) * uy - (cy - ay) * ux) / sin;
          if (u < -1.5 || u > M + 1.5 || t < -1.5 || t > L + 1.5) return;
          var atEnd = t < 3 || t > L - 3;
          if (atEnd && M >= 30) { held = true; return; }           // it ends on a long stroke, or a long stroke ends at it: a corner or a tee
          if (!atEnd && u > 6 && u < M - 6 && t > 6 && t < L - 6 && g.width[k] >= 0.6 * g.width[ci]) cross++;
        });
      }
      if (!held && cross >= 4) out[ci] = 1;
    });
    return out;
  }

  /* ---------- tag boxes ---------- */

  /**
   * Marks the box drawn round a room number or a tag: four strokes that close a small upright rectangle hugging one
   * piece of level text. It is lettering, not a wall. Left as linework, a click on the room's number fills the box
   * and not the room, and a box wider than a closet cuts the closet in two.
   * texts as for dimensionLines. The box may be at most 2.6 letter heights tall and the text's length plus 4 letter
   * heights wide. Returns a Uint8Array (1 = a side of a tag box).
   */
  function tagBoxes(g, texts) {
    var out = new Uint8Array(g.n), hs = [], vs = [], i, o;
    for (i = 0; i < g.n; i++) {
      if (g.flags[i] & (F_CURVE | F_FILL | F_SEAL)) continue;
      o = i * 4; var dx = Math.abs(g.segs[o + 2] - g.segs[o]), dy = Math.abs(g.segs[o + 3] - g.segs[o + 1]);
      if (dy <= 0.3 && dx >= 4 && dx <= 400) hs.push(i); else if (dx <= 0.3 && dy >= 3 && dy <= 80) vs.push(i);
    }
    if (!hs.length || !vs.length) return out;
    var hg = pointGrid(24), vg = pointGrid(24);
    hs.forEach(function (k) { var q = k * 4; hg.add((g.segs[q] + g.segs[q + 2]) / 2, g.segs[q + 1], k); });
    vs.forEach(function (k) { var q = k * 4; vg.add(g.segs[q], (g.segs[q + 1] + g.segs[q + 3]) / 2, k); });
    (texts || []).forEach(function (t) {
      if (!t || !t.h || Math.abs(((t.rot || 0) % 180 + 180) % 180) > 3 || !String(t.str || '').trim()) return;
      var maxH = 2.6 * t.h, maxW = t.w + 4 * t.h, tops = [], bots = [];
      hg.near(t.cx, t.cy, Math.max(maxH, maxW / 2) + 2, function (x, y, k) {
        var q = k * 4, x0 = Math.min(g.segs[q], g.segs[q + 2]), x1 = Math.max(g.segs[q], g.segs[q + 2]);
        if (x1 - x0 > maxW || x1 - x0 < 0.7 * t.w || x0 > t.cx - 0.3 * t.w || x1 < t.cx + 0.3 * t.w) return;
        // a text's height is its font's, so its middle as reckoned here sits above the middle of its capitals: the top side may stand closer
        if (y < t.cy && t.cy - y <= 0.75 * maxH && t.cy - y >= 0.18 * t.h) tops.push(k); else if (y > t.cy && y - t.cy <= 0.75 * maxH && y - t.cy >= 0.3 * t.h) bots.push(k);
      });
      for (var a = 0; a < tops.length; a++) for (var b = 0; b < bots.length; b++) {
        var qa = tops[a] * 4, qb = bots[b] * 4, ax0 = Math.min(g.segs[qa], g.segs[qa + 2]), ax1 = Math.max(g.segs[qa], g.segs[qa + 2]), bx0 = Math.min(g.segs[qb], g.segs[qb + 2]), bx1 = Math.max(g.segs[qb], g.segs[qb + 2]);
        var ya = g.segs[qa + 1], yb = g.segs[qb + 1];
        if (Math.abs(ax0 - bx0) > 1 || Math.abs(ax1 - bx1) > 1 || yb - ya > maxH) continue;
        var side = function (x) { var hit = -1; vg.near(x, (ya + yb) / 2, 2, function (vx, vy, k) { var q = k * 4, y0 = Math.min(g.segs[q + 1], g.segs[q + 3]), y1 = Math.max(g.segs[q + 1], g.segs[q + 3]); if (Math.abs(vx - x) <= 1 && Math.abs(y0 - ya) <= 1 && Math.abs(y1 - yb) <= 1) hit = k; }); return hit; };
        var l = side(ax0), r = side(ax1);
        if (l >= 0 && r >= 0) { out[tops[a]] = out[bots[b]] = out[l] = out[r] = 1; return; }
      }
    });
    return out;
  }

  /**
   * Room labels read from the drawing's own convention: a room number in a box, its name on the line or lines above.
   * No list of room words is needed, so BUNK #1, RR and DISPATCH are found as readily as OFFICE.
   * texts as for dimensionLines. A boxed text counts when it reads as a room number (101, 110A, B-12) and a line of
   * capitals stands directly over the box. Returns [{ no, name, x0, y0, x1, y1, cx, cy, h, row: -1, boxed: true }].
   */
  function boxedTags(g, texts) {
    var out = [], list = (texts || []).filter(function (t) { return t && t.h && String(t.str || '').trim(); });
    var numbered = list.filter(function (t) { return /^(?:[A-Z]{1,2}-?)?\d{2,4}[A-Z]?$/.test(String(t.str).trim().toUpperCase()) && Math.abs(((t.rot || 0) % 180 + 180) % 180) <= 3; });
    if (!numbered.length) return out;
    numbered.forEach(function (t) {
      var tb = tagBoxes(g, [t]), sides = []; for (var i = 0; i < g.n; i++) if (tb[i]) sides.push(i);
      if (sides.length !== 4) return;
      var bx0 = Infinity, by0 = Infinity, bx1 = -Infinity, by1 = -Infinity;
      sides.forEach(function (i) { var o = i * 4; bx0 = Math.min(bx0, g.segs[o], g.segs[o + 2]); by0 = Math.min(by0, g.segs[o + 1], g.segs[o + 3]); bx1 = Math.max(bx1, g.segs[o], g.segs[o + 2]); by1 = Math.max(by1, g.segs[o + 1], g.segs[o + 3]); });
      // the name: capitals standing over the box, one or two lines
      var above = list.filter(function (q) { return q !== t && Math.abs(((q.rot || 0) % 180 + 180) % 180) <= 3 && q.cy < by0 && by0 - q.cy <= 3.2 * t.h && q.cx + q.w / 2 >= bx0 - 2.5 * t.h && q.cx - q.w / 2 <= bx1 + 2.5 * t.h && /[A-Z]{2,}/.test(String(q.str).toUpperCase()) && !LEN_TEXT.test(String(q.str).trim()) && String(q.str).trim().length <= 28; });
      if (!above.length) return;
      above.sort(function (p, q) { return Math.abs(p.cy - q.cy) > 0.5 * t.h ? p.cy - q.cy : p.cx - q.cx; });
      var x0 = bx0, y0 = by0, x1 = bx1, y1 = by1;
      above.forEach(function (q) { x0 = Math.min(x0, q.cx - q.w / 2); x1 = Math.max(x1, q.cx + q.w / 2); y0 = Math.min(y0, q.cy - q.h / 2); });
      out.push({ no: String(t.str).trim(), name: above.map(function (q) { return String(q.str).trim(); }).join(' ').replace(/\s+/g, ' '), x0: x0, y0: y0, x1: x1, y1: y1, cx: (bx0 + bx1) / 2, cy: (by0 + by1) / 2, h: t.h, row: -1, boxed: true });
    });
    return out;
  }

  /**
   * The lines put several labels in one closed space, and the picture was asked to part it. Did it? Only if the rooms
   * it gave those labels add up to most of the space. Where they come to a fraction of it, the picture found pockets
   * (a counter, an alcove), not rooms, and the labels are rooms open to each other. sharedArea and areas in one unit.
   * The mark is 45 %, set from three real cases: 17 % and 30 % where the rooms are open to each other, 57 % where they are not.
   */
  function partedInto(sharedArea, areas) { var sum = 0; (areas || []).forEach(function (a) { sum += a > 0 ? a : 0; }); return !(sharedArea > 0) || sum >= 0.45 * sharedArea; }

  /* ---------- pen weights ---------- */

  /**
   * Marks strokes drawn in the sheet's light pen when the sheet clearly has a light pen and a heavier one:
   * walls are drawn heavy, and fixtures, casework, furniture and notes light. Returns a Uint8Array (1 = light),
   * or null when the weights do not separate (a sheet drawn in one pen), so nothing is assumed.
   * The light pen is the thinnest width carrying a tenth of the drawn length; it must carry a quarter of it,
   * and pens at least half again as heavy must carry a twentieth. With fewer than 200 light strokes the result
   * is marked weak.
   */
  function lightPen(g, marks) {
    var byW = {}, total = 0;
    for (var i = 0; i < g.n; i++) {
      if ((g.flags[i] & (F_CURVE | F_FILL | F_SEAL)) || (marks && marks[i])) continue;
      var L = segLen(g, i), k = Math.round(g.width[i] * 100); byW[k] = (byW[k] || 0) + L; total += L;
    }
    var ws = Object.keys(byW).map(Number).sort(function (a, b) { return a - b; }), wl = -1;
    for (var j = 0; j < ws.length; j++) if (byW[ws[j]] >= 0.1 * total) { wl = ws[j]; break; }
    if (wl < 0 || !total) return null;
    var cut = wl * 1.5, light = 0, heavy = 0;
    ws.forEach(function (w) { if (w < cut) light += byW[w]; else heavy += byW[w]; });
    if (wl !== 0 && (light < 0.25 * total || heavy < 0.05 * total)) return null;
    if (wl === 0) {
      // A sheet drawn in many pens, the thinnest a hairline: half again of nothing is no cut at all, and the thinnest
      // pen says little. There the wall pen is read from the other end: the heaviest width that carries a twentieth
      // of the drawn length. Pens under five eighths of it are the furniture, fixtures and notes.
      var top = -1; ws.forEach(function (w) { if (byW[w] >= 0.05 * total) top = w; });
      if (top <= 0) return null;
      cut = 0.62 * top; light = 0; heavy = 0;
      ws.forEach(function (w) { if (w < cut) light += byW[w]; else heavy += byW[w]; });
      if (light < 0.1 * total || heavy < 0.05 * total) return null;
    }
    var out = new Uint8Array(g.n), count = 0, wallPen = cut;
    for (var n = 0; n < g.n; n++) if (!(g.flags[n] & (F_FILL | F_SEAL)) && Math.round(g.width[n] * 100) < cut) { out[n] = 1; count++; }
    if (count < 4) return null;
    // a few thin lines are thin evidence: the lighter pen may be the partitions. It is still let through, but only
    // to undo a small bite, and doorways are closed as if every line were a wall.
    out.weak = count < 200;
    // the wall pen: the heaviest width that carries a twentieth of the drawn length (a border alone does not)
    ws.forEach(function (w) { if (w >= cut && byW[w] >= 0.05 * total) wallPen = w; });
    out.wallPen = wallPen / 100;
    return out;
  }

  /* ---------- doorways ---------- */

  /**
   * Where the walls should close across a doorway, so a room fill stops on the wall line.
   *  swing  a door drawn as a leaf and an arc: the doorway is closed hinge to strike, and the leaf and arc stop
   *         being barriers (the floor runs under a door swing).
   *  ends   two wall lines that stop facing each other in one line, a door's width apart (a cased opening).
   *  caps   two short wall-end caps facing each other squarely, each with wall running away behind it.
   * Returns { seals: [[x0, y0, x1, y1, kind]], swing: Uint8Array (1 = leaf or arc, not a barrier) }.
   * Without pxPerFt only swings are found, since "a door's width" needs a scale.
   */
  function findOpenings(g, marks, opts) {
    opts = opts || {};
    var ppf = opts.pxPerFt || 0, eps = opts.eps || 1.5, swing = new Uint8Array(g.n), seals = [], light = opts.light || null;
    var straight = function (i) { return !(g.flags[i] & (F_CURVE | F_SEAL)) && !marks[i]; };
    var ends = pointGrid(8);
    for (var i = 0; i < g.n; i++) if (straight(i)) { var o = i * 4; ends.add(g.segs[o], g.segs[o + 1], i * 2); ends.add(g.segs[o + 2], g.segs[o + 3], i * 2 + 1); }
    function endOf(code) { var o = (code >> 1) * 4 + (code & 1) * 2; return [g.segs[o], g.segs[o + 1]]; }

    // swings: a run of curve chords that is a quarter turn about the far end of a straight leaf
    for (var a = 0; a < g.n; a++) {
      if (!(g.flags[a] & F_CURVE)) continue;
      var b = a;
      while (b + 1 < g.n && (g.flags[b + 1] & F_CURVE) && Math.abs(g.segs[b * 4 + 2] - g.segs[b * 4 + 4]) < 0.01 && Math.abs(g.segs[b * 4 + 3] - g.segs[b * 4 + 5]) < 0.01) b++;
      if (b - a + 1 >= 3) {
        var A = [g.segs[a * 4], g.segs[a * 4 + 1]], B = [g.segs[b * 4 + 2], g.segs[b * 4 + 3]], hit = null;
        [[A, B], [B, A]].forEach(function (pair) {
          if (hit) return;
          var T = pair[0], S = pair[1];
          ends.near(T[0], T[1], eps, function (x, y, code) {
            if (hit) return;
            var H = endOf(code ^ 1), r = Math.hypot(H[0] - T[0], H[1] - T[1]);
            if (r < 4 || (ppf && (r / ppf < 1.5 || r / ppf > 6.5))) return;
            if (Math.abs(Math.hypot(H[0] - S[0], H[1] - S[1]) - r) > 0.15 * r) return;
            var cos = ((T[0] - H[0]) * (S[0] - H[0]) + (T[1] - H[1]) * (S[1] - H[1])) / (r * Math.hypot(S[0] - H[0], S[1] - H[1]));
            if (cos > 0.94 || cos < -0.5) return;                      // a sweep of 20 to 120 degrees: a door is often drawn part open, at 30 or 45
            for (var k = a; k <= b; k++) if (Math.abs(Math.hypot(g.segs[k * 4 + 2] - H[0], g.segs[k * 4 + 3] - H[1]) - r) > 0.12 * r) return;
            hit = { H: H, S: S, leaf: code >> 1 };
          });
        });
        if (hit) { seals.push([hit.H[0], hit.H[1], hit.S[0], hit.S[1], 'swing']); swing[hit.leaf] = 1; for (var k = a; k <= b; k++) swing[k] = 1; }
      }
      a = b;
    }
    if (!ppf) return { seals: seals, swing: swing };
    function addSeal(x0, y0, x1, y1, kind) {            // one seal per doorway: a swing's seal is not added again
      for (var k = 0; k < seals.length; k++) {
        var c = seals[k], d1 = Math.hypot(c[0] - x0, c[1] - y0) + Math.hypot(c[2] - x1, c[3] - y1), d2 = Math.hypot(c[0] - x1, c[1] - y1) + Math.hypot(c[2] - x0, c[3] - y0);
        if (Math.min(d1, d2) <= 4 * eps) return;
      }
      seals.push([x0, y0, x1, y1, kind]);
    }

    // a wall end is a heavy-pen line where the sheet has a light pen: casework and fixtures are not wall ends
    var strongW = light && light.wallPen ? 0.85 * light.wallPen : 0;
    var wall = function (i) { return straight(i) && !swing[i] && !(light && light[i]) && !(g.flags[i] & F_PALE) && ((g.flags[i] & F_FILL) || g.width[i] >= strongW); };
    var body = segGrid(g, 16, function (i) { return !marks[i] && !swing[i] && !(g.flags[i] & F_SEAL) && !(light && light[i]); });
    var minWall = Math.max(4, 0.75 * ppf), lo = 2 * ppf, hi = 6 * ppf;
    function touches(code) {                             // does anything else meet this line end?
      var p = endOf(code), self = code >> 1, any = false;
      body.near(p[0], p[1], eps, function (i) { if (i !== self) any = true; });
      return any;
    }
    // ends: free wall ends facing each other in one line
    var free = [], freeGrid = pointGrid(hi);
    for (var w = 0; w < g.n; w++) {
      if (!wall(w) || segLen(g, w) < minWall) continue;
      for (var e = 0; e < 2; e++) {
        var code = w * 2 + e; if (touches(code)) continue;
        var p = endOf(code), q = endOf(code ^ 1), L = Math.hypot(p[0] - q[0], p[1] - q[1]);
        freeGrid.add(p[0], p[1], free.length); free.push({ p: p, u: [(p[0] - q[0]) / L, (p[1] - q[1]) / L], seg: w });
      }
    }
    var partner = free.map(function (f, fi) {
      var best = -1, bd = Infinity;
      freeGrid.near(f.p[0], f.p[1], hi, function (x, y, oi, d) {
        if (oi === fi || d < lo || d >= bd || free[oi].seg === f.seg) return;
        var o = free[oi], vx = (o.p[0] - f.p[0]) / d, vy = (o.p[1] - f.p[1]) / d;
        if (f.u[0] * vx + f.u[1] * vy >= 0.95 && -(o.u[0] * vx + o.u[1] * vy) >= 0.95) { best = oi; bd = d; }
      });
      return best;
    });
    partner.forEach(function (oi, fi) {                  // only a pair that picks each other
      if (oi > fi && partner[oi] === fi) addSeal(free[fi].p[0], free[fi].p[1], free[oi].p[0], free[oi].p[1], 'ends');
    });
    // caps: short closed wall ends that face each other squarely
    var caps = [], capGrid = pointGrid(hi);
    function wallBehind(p, self, ax, ay) {               // a wall line leaving this corner in direction (ax, ay)
      var ok = false;
      ends.near(p[0], p[1], eps, function (x, y, code) {
        var i = code >> 1; if (ok || i === self || !wall(i)) return;
        var far = endOf(code ^ 1), L = Math.hypot(far[0] - x, far[1] - y);
        if (L >= minWall && ((far[0] - x) * ax + (far[1] - y) * ay) / L >= 0.9) ok = true;
      });
      return ok;
    }
    for (var c = 0; c < g.n; c++) {
      if (!wall(c)) continue;
      var Lc = segLen(g, c); if (Lc < 0.2 * ppf || Lc > 1.3 * ppf) continue;
      var oc = c * 4; capGrid.add((g.segs[oc] + g.segs[oc + 2]) / 2, (g.segs[oc + 1] + g.segs[oc + 3]) / 2, caps.length);
      caps.push({ i: c, L: Lc, mx: (g.segs[oc] + g.segs[oc + 2]) / 2, my: (g.segs[oc + 1] + g.segs[oc + 3]) / 2, ux: (g.segs[oc + 2] - g.segs[oc]) / Lc, uy: (g.segs[oc + 3] - g.segs[oc + 1]) / Lc });
    }
    caps.forEach(function (ca, ci) {
      capGrid.near(ca.mx, ca.my, hi, function (x, y, oi, d) {
        if (oi <= ci || d < lo) return;
        var cb = caps[oi], vx = (cb.mx - ca.mx) / d, vy = (cb.my - ca.my) / d;
        if (Math.abs(ca.ux * cb.ux + ca.uy * cb.uy) < 0.97 || Math.abs(vx * ca.ux + vy * ca.uy) > 0.15) return;
        if (Math.abs(ca.L - cb.L) > 0.25 * Math.max(ca.L, cb.L)) return;
        var oa = ca.i * 4, ob = cb.i * 4;
        if (!wallBehind([g.segs[oa], g.segs[oa + 1]], ca.i, -vx, -vy) || !wallBehind([g.segs[oa + 2], g.segs[oa + 3]], ca.i, -vx, -vy)) return;
        if (!wallBehind([g.segs[ob], g.segs[ob + 1]], cb.i, vx, vy) || !wallBehind([g.segs[ob + 2], g.segs[ob + 3]], cb.i, vx, vy)) return;
        addSeal(ca.mx, ca.my, cb.mx, cb.my, 'caps');
      });
    });
    return { seals: seals, swing: swing };
  }

  /* ---------- mask, flood, contour ---------- */

  function drawLine(mask, mw, mh, x0, y0, x1, y1, bit) {
    x0 = Math.round(x0); y0 = Math.round(y0); x1 = Math.round(x1); y1 = Math.round(y1);
    var dx = Math.abs(x1 - x0), dy = Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1, err = dx - dy, guard = dx + dy + 2;
    while (guard-- > 0) {
      if (x0 >= 0 && y0 >= 0 && x0 < mw && y0 < mh) mask[y0 * mw + x0] |= bit;
      if (x0 === x1 && y0 === y1) break;
      var e2 = 2 * err;
      if (e2 > -dy) { err -= dy; x0 += sx; }
      if (e2 < dx) { err += dx; y0 += sy; }
    }
  }
  /**
   * Everything a room fill needs for one sheet, built once: hatch marks, doorway seals, and a two-level mask
   * opts.texts: the sheet's text (see dimensionLines), so a dimension line across a room is not taken for a wall.
   * (bit 1 walls and seals; bit 2 ink that is never a wall: hatch, dimension lines, dashed and pale lines; bit 4 ink that may be
   * one: curves and the light pen). W, H: sheet size in the same pixels as the geometry.
   */
  function prepare(g, W, H, opts) {
    opts = opts || {};
    var ppf = opts.pxPerFt || 0;
    var marks = classifyHatch(g, { maxPitch: opts.maxPitch || (ppf ? 2.5 * ppf : 16), minRows: opts.minRows }), hatch = 0, dims = 0;
    for (var h0 = 0; h0 < g.n; h0++) if (marks[h0]) hatch++;
    // dimension lines join the hatch marks: never a wall, never a wall end, not counted as a pen
    if (opts.texts && opts.texts.length) { var dm = dimensionLines(g, opts.texts); for (var d0 = 0; d0 < g.n; d0++) if (dm[d0] && !marks[d0]) { marks[d0] = M_HATCH; dims++; } }
    // so does a grid line run through the building (20 ft or longer at scale; without a scale, a fifth of the sheet)
    var through = 0; { var tl = throughLines(g, marks, opts.pxPerFt ? 20 * opts.pxPerFt : 0.2 * Math.max(w, h)); for (var g0 = 0; g0 < g.n; g0++) if (tl[g0] && !marks[g0]) { marks[g0] = M_HATCH; through++; } }
    // so does the box round a room number or a tag
    var tags = 0; if (opts.texts && opts.texts.length) { var tb = tagBoxes(g, opts.texts); for (var t0 = 0; t0 < g.n; t0++) if (tb[t0] && !marks[t0]) { marks[t0] = M_HATCH; tags++; } }
    var light = opts.pens === false ? null : lightPen(g, marks);
    var op = findOpenings(g, marks, { pxPerFt: ppf, light: light && !light.weak ? light : null });
    var s = Math.min(1, (opts.maxDim || 2400) / Math.max(W, H)), mw = Math.max(2, Math.ceil(W * s)), mh = Math.max(2, Math.ceil(H * s));
    var mask = new Uint8Array(mw * mh), ends = pointGrid(8);
    for (var i = 0; i < g.n; i++) {
      if (op.swing[i]) continue;
      // curves are soft too: fixtures are drawn with them and walls seldom are, and the growth limit covers a curved wall
      var o = i * 4, never = marks[i] || (g.flags[i] & (F_DASH | F_PALE)), soft = never || (g.flags[i] & F_CURVE) || (light && light[i]);
      drawLine(mask, mw, mh, g.segs[o] * s, g.segs[o + 1] * s, g.segs[o + 2] * s, g.segs[o + 3] * s, never ? 2 : soft ? 4 : 1);
      if (!soft) { ends.add(g.segs[o], g.segs[o + 1], i); ends.add(g.segs[o + 2], g.segs[o + 3], i); }
    }
    var base = mask.slice();                                   // the walls alone, so one doorway can be opened again
    op.seals.forEach(function (c) { drawLine(mask, mw, mh, c[0] * s, c[1] * s, c[2] * s, c[3] * s, 1); ends.add(c[0], c[1], -1); ends.add(c[2], c[3], -1); });
    return { base: base, g: g, marks: marks, swing: op.swing, seals: op.seals, mask: mask, mw: mw, mh: mh, s: s, ends: ends, hatch: hatch, dims: dims, through: through, tags: tags, light: light, W: W, H: H, pxPerFt: ppf };
  }
  /** 4-neighbour fill from (sx, sy) stopped by any pixel carrying a barrier bit. A one-pixel line stops it. */
  function flood(mask, mw, mh, sx, sy, barrier) {
    var reg = new Uint8Array(mw * mh), stack = new Int32Array(mw * mh), sp = 0, count = 0, edge = false, soft = 0, hard = 0, pattern = 0;
    var x0 = sx, x1 = sx, y0 = sy, y1 = sy, start = sy * mw + sx;
    if (mask[start] & barrier) return { reg: reg, count: 0, edge: false, soft: 0, hard: 0, pattern: 0, x0: sx, y0: sy, x1: sx, y1: sy };
    reg[start] = 1; stack[sp++] = start;
    while (sp) {
      var p = stack[--sp], x = p % mw, y = (p - x) / mw; count++;
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
      if (x === 0 || y === 0 || x === mw - 1 || y === mh - 1) edge = true;
      for (var k = 0; k < 4; k++) {
        var nx = x + (k === 0 ? 1 : k === 1 ? -1 : 0), ny = y + (k === 2 ? 1 : k === 3 ? -1 : 0);
        if (nx < 0 || ny < 0 || nx >= mw || ny >= mh) continue;
        var q = ny * mw + nx;
        if (reg[q]) continue;
        if (mask[q] & barrier) { if (mask[q] & 1) hard++; else { soft++; if (!(mask[q] & 4)) pattern++; } continue; }
        reg[q] = 1; stack[sp++] = q;
      }
    }
    return { reg: reg, count: count, edge: edge, soft: soft, hard: hard, pattern: pattern, x0: x0, y0: y0, x1: x1, y1: y1 };
  }
  /** The outer boundary of a filled region as corner points, walking pixel edges with the region on the right. */
  function contour(reg, mw, mh, fx, fy) {
    function at(x, y) { return x >= 0 && y >= 0 && x < mw && y < mh && reg[y * mw + x] === 1; }
    var DX = [1, 0, -1, 0], DY = [0, 1, 0, -1], x = fx, y = fy, d = 0, out = [], guard = 8 * mw * mh + 16;
    while (guard-- > 0) {
      var fr, fl;
      if (d === 0) { fr = at(x, y); fl = at(x, y - 1); }
      else if (d === 1) { fr = at(x - 1, y); fl = at(x, y); }
      else if (d === 2) { fr = at(x - 1, y - 1); fl = at(x - 1, y); }
      else { fr = at(x, y - 1); fl = at(x - 1, y - 1); }
      var nd = !fr ? (d + 1) % 4 : fl ? (d + 3) % 4 : d;
      if (out.length && x === fx && y === fy && nd === 0) break;   // back at the start, about to repeat
      if (nd !== d || !out.length) out.push([x, y]);
      d = nd; x += DX[d]; y += DY[d];
    }
    return out;
  }
  function dp(pts, a, b, eps, keep) {
    var ax = pts[a][0], ay = pts[a][1], bx = pts[b][0], by = pts[b][1], far = -1, fd = eps;
    for (var i = a + 1; i < b; i++) { var d = distPointSeg(pts[i][0], pts[i][1], ax, ay, bx, by); if (d > fd) { fd = d; far = i; } }
    if (far >= 0) { dp(pts, a, far, eps, keep); keep[far] = 1; dp(pts, far, b, eps, keep); }
  }
  /** Douglas-Peucker on a closed ring: split at the point farthest from the start, then simplify both halves. */
  function simplifyRing(pts, eps) {
    if (pts.length < 5) return pts.slice();
    var far = 0, fd = -1;
    for (var i = 1; i < pts.length; i++) { var d = Math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1]); if (d > fd) { fd = d; far = i; } }
    var ring = pts.concat([pts[0]]), keep = new Uint8Array(ring.length);
    keep[0] = keep[far] = 1; dp(ring, 0, far, eps, keep); dp(ring, far, ring.length - 1, eps, keep);
    return pts.filter(function (p, i) { return keep[i]; });
  }
  function ringArea(r) { var a = 0; for (var i = 0, j = r.length - 1; i < r.length; j = i++) a += r[j][0] * r[i][1] - r[i][0] * r[j][1]; return Math.abs(a) / 2; }
  function tidyRing(r) {
    var out = [];
    r.forEach(function (p) { var l = out[out.length - 1]; if (!l || Math.hypot(l[0] - p[0], l[1] - p[1]) > 0.01) out.push(p); });
    if (out.length > 1 && Math.hypot(out[0][0] - out[out.length - 1][0], out[0][1] - out[out.length - 1][1]) <= 0.01) out.pop();
    for (var pass = 0; pass < 2; pass++) out = out.filter(function (p, i, a) {
      var u = a[(i + a.length - 1) % a.length], v = a[(i + 1) % a.length];
      return a.length <= 3 || distPointSeg(p[0], p[1], u[0], u[1], v[0], v[1]) > 0.05 || Math.hypot(u[0] - v[0], u[1] - v[1]) < 0.01;
    });
    return out;
  }

  /* ---------- the room around a click ---------- */

  /**
   * The room around (x, y). prep: from prepare(). Soft lines are hatch, dashed lines and the light pen.
   *  walls            every line is a barrier, and little of the fill's edge is soft: that is the room.
   *  through-pattern  the click was caught in a pattern (between two hatch lines, in one tile): soft lines are
   *                   let through and the walls alone bound the room. Where that floods (a sheet whose walls are in
   *                   the light pen too), only ink that is never a wall is let through and the light pen still bounds it.
   *  checked          part of the edge is soft (a fixture, a bed, a counter, an overhead line): soft lines are let
   *                   through only if the room grows by no more than a third (little soft edge) or growMax (a lot),
   *                   so a wall drawn light cannot be lost.
   * opts.absorb: take shallow pockets behind a single line (a counter or cabinet run, 3 ft deep or less) into the
   * room. They are always listed in pockets: [{ area, depth (ft), box }].
   * opts.open: indexes into prep.seals to leave open (a hall mouth closed as if it were a cased opening).
   * No result is ever larger than maxRoomSf. Returns { status: 'ok', ring, area, tier, softShare, islands } with
   * the ring's corners moved onto real line ends, or { status: 'leak' | 'tiny' | 'on-line', reason }.
   * Areas are in square pixels of the caller's frame.
   */
  function roomAt(prep, x, y, opts) {
    opts = opts || {};
    var s = prep.s, mw = prep.mw, mh = prep.mh, mask = prep.mask, ppf = prep.pxPerFt, openSet = null;
    if (opts.open && opts.open.length) {                       // the estimator opened these doorways: fill through them
      // one doorway can carry two closings (a wall's two faces, or its centreline and a face): open them together
      var reach = ppf ? 1.5 * ppf : 12; openSet = {};
      opts.open.forEach(function (oi) {
        var a = prep.seals[oi]; if (!a) return; openSet[oi] = 1;
        prep.seals.forEach(function (c, i) {
          if (Math.hypot((a[0] + a[2]) / 2 - (c[0] + c[2]) / 2, (a[1] + a[3]) / 2 - (c[1] + c[3]) / 2) <= reach) openSet[i] = 1;
        });
      });
      mask = prep.base.slice();
      prep.seals.forEach(function (c, i) { if (!openSet[i]) drawLine(mask, mw, mh, c[0] * s, c[1] * s, c[2] * s, c[3] * s, 1); });
    }
    var softLow = opts.softLow == null ? 0.3 : opts.softLow, growMax = opts.growMax || 3;
    var leakShare = opts.leakShare || 0.3, sx = Math.round(x * s), sy = Math.round(y * s);
    var maxRoom = ppf ? (opts.maxRoomSf || 8000) * ppf * ppf * s * s : 0.12 * mw * mh, thin = ppf ? 2.5 * ppf * s : 0.012 * Math.max(mw, mh);
    if (sx < 0 || sy < 0 || sx >= mw || sy >= mh) return { status: 'leak', reason: 'The click is off the sheet.' };
    if (mask[sy * mw + sx]) {                                  // on a line: step to the nearest clear pixel
      var found = null;
      for (var r = 1; r <= 3 && !found; r++) for (var dy = -r; dy <= r && !found; dy++) for (var dx = -r; dx <= r; dx++) {
        var qx = sx + dx, qy = sy + dy; if (qx >= 0 && qy >= 0 && qx < mw && qy < mh && !mask[qy * mw + qx]) { found = [qx, qy]; break; }
      }
      if (!found) return { status: 'on-line', reason: 'The click is on linework with no clear floor beside it.' };
      sx = found[0]; sy = found[1];
    }
    function leaks(f) { return f.edge || f.count > leakShare * mw * mh; }
    function tiny(f) { return f.count < 30 || Math.min(f.x1 - f.x0, f.y1 - f.y0) < 3; }
    var strict = flood(mask, mw, mh, sx, sy, 7), pick = strict, tier = 'walls';
    if (leaks(strict)) return { status: 'leak', reason: 'The walls do not close around this point, even with doorways sealed.' };
    var share = strict.soft / Math.max(1, strict.soft + strict.hard);
    if (tiny(strict) || share >= 0.02) {
      var wide = flood(mask, mw, mh, sx, sy, 1);
      // caught in a pattern: a sliver between hatch lines, one tile, or a cell whose whole edge is ink that is never
      // a wall (a dashed ceiling grid at any spacing)
      var caught = tiny(strict) || strict.count / Math.max(1, Math.max(strict.x1 - strict.x0, strict.y1 - strict.y0)) < thin || strict.pattern >= 0.9 * (strict.soft + strict.hard);
      // a little soft edge is a fixture biting the room: it may add a third. A lot may be a bed, a counter run or
      // an overhead line: it may add up to growMax. More than that and a wall drawn light would be lost.
      var limit = share >= softLow && !(prep.light && prep.light.weak) ? growMax : 1.35;
      var fine = function (f) { return !leaks(f) && !tiny(f) && f.count <= maxRoom; };
      // (opts.keepLight: the caller found that letting the light lines through ran into the next room, so they stand)
      if (fine(wide) && (caught || (!opts.keepLight && wide.count <= limit * strict.count))) { pick = wide; tier = caught ? 'through-pattern' : 'checked'; }
      else {
        // Between the two: ink that is never a wall (hatch, dashed, pale and dimension lines) is let through while the
        // light pen still stops the fill. On a sheet drawn in one fine pen the walls are in that pen too, so letting
        // every light line through floods the floor; a room under a hatch is then bounded by its walls this way.
        var mid = flood(mask, mw, mh, sx, sy, 5);
        if (fine(mid) && mid.count > strict.count) {
          pick = mid; tier = 'through-pattern'; share = mid.soft / Math.max(1, mid.soft + mid.hard);
          if (!opts.keepLight && fine(wide) && wide.count <= limit * mid.count) { pick = wide; tier = 'checked'; }
        }
        else if (tiny(strict)) return leaks(wide) ? { status: 'leak', reason: 'Past the light lines, the walls do not close around this point.' } : { status: 'tiny', reason: 'The click landed in dense linework, not in a room.' };
      }
    }
    if (pick.count > maxRoom) return { status: 'leak', reason: 'The fill is larger than any one room; a wall is missing or drawn too light to stop it.' };
    // shallow pockets behind a single line: a counter or cabinet run drawn in the wall pen cuts a strip off the
    // room. Each is reported; with opts.absorb it is taken back into the room. A space behind a real wall (two
    // faces) is never reached, since the step across is only a line wide.
    var pockets = [], absorbed = 0;
    if (ppf && opts.pockets !== false) {
      var reg = pick.reg, seenP = new Uint8Array(mw * mh), cap = Math.max(60, Math.floor(0.35 * pick.count)), buf = new Int32Array(cap + 8), deep = 3 * ppf * s;
      var DXs = [1, -1, 0, 0], DYs = [0, 0, 1, -1];
      for (var py = pick.y0; py <= pick.y1 && pockets.length < 12; py++) for (var px = pick.x0; px <= pick.x1; px++) {
        if (!reg[py * mw + px]) continue;
        for (var dk = 0; dk < 4; dk++) {
          var bx = px + DXs[dk], by = py + DYs[dk];
          if (bx < 1 || by < 1 || bx >= mw - 1 || by >= mh - 1 || !(mask[by * mw + bx] & 1)) continue;
          var rx = bx + DXs[dk], ry = by + DYs[dk];
          if ((mask[ry * mw + rx] & 1) && rx + DXs[dk] > 0 && ry + DYs[dk] > 0 && rx + DXs[dk] < mw - 1 && ry + DYs[dk] < mh - 1) { rx += DXs[dk]; ry += DYs[dk]; }   // a line two pixels thick
          var r0 = ry * mw + rx;
          if ((mask[r0] & 1) || reg[r0] || seenP[r0]) continue;
          var n = 0, sp2 = 0, over = false, qx0 = rx, qx1 = rx, qy0 = ry, qy1 = ry; buf[sp2++] = r0; seenP[r0] = 1;
          var cells = [];
          while (sp2) {
            var c = buf[--sp2], cx2 = c % mw, cy2 = (c - cx2) / mw; n++; cells.push(c);
            if (cx2 < qx0) qx0 = cx2; if (cx2 > qx1) qx1 = cx2; if (cy2 < qy0) qy0 = cy2; if (cy2 > qy1) qy1 = cy2;
            if (n > cap || cx2 === 0 || cy2 === 0 || cx2 === mw - 1 || cy2 === mh - 1) { over = true; break; }
            for (var e = 0; e < 4; e++) {
              var ex = cx2 + DXs[e], ey = cy2 + DYs[e], ei = ey * mw + ex;
              if (ex < 0 || ey < 0 || ex >= mw || ey >= mh || seenP[ei] || reg[ei] || (mask[ei] & 1)) continue;
              seenP[ei] = 1; if (sp2 < cap + 4) buf[sp2++] = ei; else { over = true; break; }
            }
            if (over) break;
          }
          if (over || n < 20) continue;                      // another room, or the outside, or a speck
          var depth = n / Math.max(1, Math.max(qx1 - qx0, qy1 - qy0));
          // casework is a foot to three feet deep; a thinner strip is the inside of a wall, not a pocket
          if (depth > deep || depth < ppf * s || n < 3 * ppf * ppf * s * s) continue;
          // the strip belongs to the room along its long side. A room that only meets its end, through the wall
          // the counter runs into, is the room next door: the strip is not its to report or take in.
          var touch = 0;
          for (var ti = 0; ti < cells.length; ti++) {
            var tc = cells[ti], met = false;
            for (var td = 0; td < 4 && !met; td++) {
              var st = DXs[td] + DYs[td] * mw, w1 = tc + st, w2 = w1 + st, w3 = w2 + st;
              if (!(mask[w1] & 1)) continue;
              if (reg[w2] || ((mask[w2] & 1) && reg[w3])) met = true;
            }
            if (met) touch++;
          }
          if (touch < 0.5 * Math.max(qx1 - qx0, qy1 - qy0)) continue;
          pockets.push({ area: n / (s * s), depth: depth / (ppf * s), box: [qx0 / s, qy0 / s, (qx1 + 1) / s, (qy1 + 1) / s] });
          if (opts.absorb) {
            cells.forEach(function (ci) { reg[ci] = 1; }); pick.count += n; absorbed++;
            for (var pass = 0; pass < 2; pass++) for (var yy = Math.max(1, qy0 - 2); yy <= Math.min(mh - 2, qy1 + 2); yy++) for (var xx = Math.max(1, qx0 - 2); xx <= Math.min(mw - 2, qx1 + 2); xx++) {
              var ii = yy * mw + xx;                           // the line between the room and its pocket
              if (!reg[ii] && ((reg[ii - 1] && reg[ii + 1]) || (reg[ii - mw] && reg[ii + mw]))) { reg[ii] = 1; pick.count++; }
            }
            if (qx0 < pick.x0) pick.x0 = qx0; if (qy0 < pick.y0) pick.y0 = qy0; if (qx1 > pick.x1) pick.x1 = qx1; if (qy1 > pick.y1) pick.y1 = qy1;
          }
        }
      }
    }
    var fy = pick.y0, fx = pick.x0;
    while (fx < mw && !pick.reg[fy * mw + fx]) fx++;
    var raw = contour(pick.reg, mw, mh, fx, fy), simple = simplifyRing(raw, opts.eps || 1.2), tol = opts.snap || Math.max(3, 2.5 / s);
    var ring = tidyRing(simple.map(function (p) {
      var px = p[0] / s, py = p[1] / s, best = null, bd = tol;
      prep.ends.near(px, py, tol, function (ex, ey, v, d) { if (d <= bd) { bd = d; best = [ex, ey]; } });
      return best || [px, py];
    }));
    if (ring.length < 3) return { status: 'tiny', reason: 'The traced outline collapsed to a line.' };
    // the walked outline encloses exactly the filled pixels plus any islands inside it (columns, shafts)
    var area = ringArea(ring), islands = Math.max(0, ringArea(raw) - pick.count) / (s * s);
    // the doorway closings this outline runs along, so the app can draw them and offer to open one
    var closedAt = [];
    prep.seals.forEach(function (c, i) {
      if (openSet && openSet[i]) return;
      var mx = Math.round((c[0] + c[2]) / 2 * s), my = Math.round((c[1] + c[3]) / 2 * s), near = false;
      for (var dy = -3; dy <= 3 && !near; dy++) for (var dx = -3; dx <= 3; dx++) { var qx = mx + dx, qy = my + dy; if (qx >= 0 && qy >= 0 && qx < mw && qy < mh && pick.reg[qy * mw + qx]) { near = true; break; } }
      if (near) closedAt.push({ index: i, kind: c[4], from: [c[0], c[1]], to: [c[2], c[3]], width: Math.hypot(c[2] - c[0], c[3] - c[1]) });
    });
    var out = { status: 'ok', ring: ring, area: area, tier: tier, softShare: share, islands: islands, closedAt: closedAt, pockets: pockets, absorbed: absorbed };
    // kept at the strict outline although much of it is light linework: say so, the click may be on casework
    if ((tier === 'walls' || (tier === 'through-pattern' && pick !== wide)) && share >= softLow) out.note = Math.round(share * 100) + '% of this outline follows light lines (casework, furniture or a pattern), and letting them through would grow it past the limit. Check it against the walls.';
    return out;
  }

  /**
   * Is this outline a piece of furniture and not a room? A room has a way in and walls with some thickness. A closed
   * shape with no doorway whose outside, a quarter of a foot off its edge all the way round, is one larger closed
   * room that holds it whole, is a table, a desk or a fixture: a label is often set on a conference table, and a
   * click lands on a desk. Returns the room around it (with .around = the shape), or null when the outline stands.
   * A walled closet is not taken for furniture: a quarter of a foot outside its face is inside its wall.
   */
  function roomAround(prep, room) {
    var ppf = prep.pxPerFt, ring = room && room.ring;
    if (!ppf || !ring || room.status !== 'ok' || (room.closedAt && room.closedAt.length) || room.area > 400 * ppf * ppf) return null;
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    ring.forEach(function (q) { x0 = Math.min(x0, q[0]); y0 = Math.min(y0, q[1]); x1 = Math.max(x1, q[0]); y1 = Math.max(y1, q[1]); });
    var d = Math.max(0.25 * ppf, 1.5 / (prep.s || 1)), probes = [];
    [0.25, 0.5, 0.75].forEach(function (f) { probes.push([x0 + (x1 - x0) * f, y0 - d], [x0 + (x1 - x0) * f, y1 + d], [x0 - d, y0 + (y1 - y0) * f], [x1 + d, y0 + (y1 - y0) * f]); });
    var around = null, agree = 0;
    probes.forEach(function (pt) {
      var big = roomAt(prep, pt[0], pt[1]);
      // (its floor, less whatever stands in it, has to be the larger: the cavity of the walls round a closet is not a room)
      if (big.status !== 'ok' || big.area - (big.islands || 0) < 1.5 * room.area || !ring.every(function (q) { return inRing(big.ring, q[0], q[1]); })) return;
      agree++; if (!around || big.area < around.area) around = big;
    });
    if (!around || agree < 7) return null;
    around.around = { area: room.area, ring: ring };
    around.note = 'The point was on a closed shape with no doorway (furniture or a fixture) standing inside this room, so the room was taken.';
    return around;
  }

  function inRing(ring, x, y) {
    var c = false;
    for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) if ((ring[i][1] > y) !== (ring[j][1] > y) && x < (ring[j][0] - ring[i][0]) * (y - ring[i][1]) / (ring[j][1] - ring[i][1]) + ring[i][0]) c = !c;
    return c;
  }
  /**
   * The room a label names. box: the label's text box [x0, y0, x1, y1]. A label often sits on a symbol, a tag or
   * a leader, so the fill is tried from the label's middle and then from clear floor just around it, and a
   * result counts only if its outline holds the label. Returns roomAt's result with the seed used, or the first
   * failure when no try gives a room that holds the label.
   */
  function roomForLabel(prep, box, opts) {
    var cx = (box[0] + box[2]) / 2, cy = (box[1] + box[3]) / 2, w = box[2] - box[0], h = Math.max(1, box[3] - box[1]), first = null;
    var tries = [[0, 0], [0, -1.5 * h], [0, 1.5 * h], [-(w / 2 + h), 0], [w / 2 + h, 0], [0, -3 * h], [0, 3 * h], [-(w / 2 + 2.5 * h), 0], [w / 2 + 2.5 * h, 0]];
    for (var i = 0; i < tries.length; i++) {
      var r = roomAt(prep, cx + tries[i][0], cy + tries[i][1], opts);
      // the room holds its label and is far larger than it; a tag box hugging the text is not the room
      // (a closet can be little larger than its own label: there, a room's size in feet is enough)
      var stepped = 0; if (r.status === 'ok') { var ar = roomAround(prep, r); if (ar) { r = ar; stepped = 1; } }   // the label sits on a table: the room round the table
      if (r.status === 'ok' && inRing(r.ring, cx, cy) && (r.area >= 4 * w * h || (prep.pxPerFt && r.area >= 10 * prep.pxPerFt * prep.pxPerFt && r.area >= 1.2 * w * h))) { r.seed = [cx + tries[i][0], cy + tries[i][1]]; r.tries = i + 1 + stepped; return r; }
      if (!first) first = r.status === 'ok' ? { status: 'tiny', reason: 'The fill at the label did not hold the label; it landed in a symbol or a tag.' } : r;
    }
    return first;
  }

  /**
   * The room for one label among several on a sheet. tag and others: { x0, y0, x1, y1, cx, cy }, the label boxes.
   * Returns roomForLabel's result, or { status: 'shared', holds } when the outline also holds another label:
   * those rooms are open to each other, and how to part them is the caller's call.
   */
  function roomForTag(prep, tag, others, opts) {
    var r = roomForLabel(prep, [Math.min(tag.x0, tag.x1), Math.min(tag.y0, tag.y1), Math.max(tag.x0, tag.x1), Math.max(tag.y0, tag.y1)], opts);
    if (r.status !== 'ok') return r;
    var holds = (others || []).filter(function (o) { return inRing(r.ring, o.cx, o.cy); });
    if (holds.length && r.tier !== 'walls' && !(opts && opts.keepLight)) {
      // Letting the light lines through took in the next room (a serving counter or a shutter drawn light stands
      // between them). With the light lines kept as they are drawn, the room may stand alone.
      var again = roomForTag(prep, tag, others, Object.assign({}, opts || {}, { keepLight: true }));
      if (again.status === 'ok') return again;
    }
    return holds.length ? { status: 'shared', reason: 'The outline also holds another room label.', holds: holds, area: r.area } : r;
  }

  /**
   * How much wall two room outlines share: the length of ring a's boundary that lies within maxGap of ring b's.
   * Two rooms either side of a wall share its length; two that only meet at a corner, or stand apart, share next
   * to nothing. Lengths are in the rings' own units.
   */
  function sharedWall(a, b, maxGap) {
    if (!a || !b || a.length < 3 || b.length < 3) return 0;
    var step = Math.max(0.5, maxGap / 3), total = 0;
    var near = function (px, py) {
      for (var k = 0; k < b.length; k++) {
        var p = b[k], q = b[(k + 1) % b.length], dx = q[0] - p[0], dy = q[1] - p[1], l2 = dx * dx + dy * dy;
        var t = l2 ? Math.max(0, Math.min(1, ((px - p[0]) * dx + (py - p[1]) * dy) / l2)) : 0;
        if (Math.hypot(px - (p[0] + t * dx), py - (p[1] + t * dy)) <= maxGap) return true;
      }
      return false;
    };
    for (var i = 0; i < a.length; i++) {
      var p0 = a[i], p1 = a[(i + 1) % a.length], len = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]), n = Math.max(1, Math.round(len / step));
      for (var s = 0; s < n; s++) { var f = (s + 0.5) / n; if (near(p0[0] + f * (p1[0] - p0[0]), p0[1] + f * (p1[1] - p0[1]))) total += len / n; }
    }
    return total;
  }
  /**
   * For a bare number confirmed only by the room numbering (tags[i].runFrom names the room it runs on from): is
   * that room the one through the wall? Outlines both and returns { shared } in feet of common wall, walls up to
   * 15 in. thick, or null when either cannot be outlined or the other room is not labelled on this sheet.
   */
  function nextDoor(prep, tags, i, perFt) {
    var t = tags[i], k = -1;
    tags.forEach(function (q, j) { if (k < 0 && j !== i && String(q.no) === String(t.runFrom)) k = j; });
    if (k < 0 || !perFt) return null;
    var a = roomForTag(prep, t, tags.filter(function (_, j) { return j !== i; })), b = roomForTag(prep, tags[k], tags.filter(function (_, j) { return j !== k; }));
    if (!a || !b || a.status !== 'ok' || b.status !== 'ok') return null;
    return { shared: sharedWall(a.ring, b.ring, 1.25 * perFt) / perFt };
  }

  /**
   * What the linework round a bare number says about what it numbers. A room number stands in the open floor of
   * its room, bare or in an upright box. A door, window, keynote or equipment number is drawn in a small mark of
   * its own (a circle, oval, hexagon or diamond), or sits against a wall or beside a door swing.
   * box: the label [x0, y0, x1, y1]. ring: the outline of the room found from it.
   * Returns { roomLike, why, bubble, boxed, swingFt, edgeFt }. why says what ruled it out.
   */
  function labelEvidence(prep, box, ring) {
    var g = prep.g, ppf = prep.pxPerFt || 0, cx = (box[0] + box[2]) / 2, cy = (box[1] + box[3]) / 2, h = Math.max(2, Math.abs(box[3] - box[1])), w = Math.abs(box[2] - box[0]);
    var R = Math.max(w, h) / 2 + 1.7 * h, sectors = new Uint8Array(16), slant = 0, len = 0, swing = Infinity, curved = 0;
    for (var i = 0; i < g.n; i++) {
      var o = i * 4, ax = g.segs[o], ay = g.segs[o + 1], bx = g.segs[o + 2], by = g.segs[o + 3];
      if (prep.swing[i]) { var ds = distPointSeg(cx, cy, ax, ay, bx, by); if (ds < swing) swing = ds; }
      if (Math.hypot(ax - cx, ay - cy) > R || Math.hypot(bx - cx, by - cy) > R || (g.flags[i] & (F_FILL | F_SEAL))) continue;   // only strokes that stay close round the label
      var L = Math.hypot(bx - ax, by - ay); if (L < 0.05) continue;
      for (var k = 0, steps = Math.max(2, Math.ceil(L / (R / 6))); k <= steps; k++) {
        var px = ax + (bx - ax) * k / steps, py = ay + (by - ay) * k / steps;
        if (px >= box[0] && px <= box[2] && py >= Math.min(box[1], box[3]) && py <= Math.max(box[1], box[3])) continue;       // a stroke through the lettering itself
        sectors[Math.min(15, Math.floor((Math.atan2(py - cy, px - cx) + Math.PI) / (2 * Math.PI) * 16))] = 1;
      }
      len += L; if (g.flags[i] & F_CURVE) curved += L;
      if ((g.flags[i] & F_CURVE) || (Math.abs(bx - ax) > 0.2 * L && Math.abs(by - ay) > 0.2 * L)) slant += L;                  // curved, or neither level nor upright
    }
    var round = 0; for (var q = 0; q < 16; q++) round += sectors[q];
    var closed = round >= 13 && len > 2 * (w + h) * 0.6, out = { bubble: closed && slant >= 0.35 * len, boxed: closed && slant < 0.35 * len, swingFt: ppf && isFinite(swing) ? swing / ppf : null, edgeFt: null, roomLike: true, why: '' };
    if (ring && ring.length > 2 && ppf) {
      var edge = Infinity, x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (var r = 0; r < ring.length; r++) {
        var p0 = ring[r], p1 = ring[(r + 1) % ring.length], d = distPointSeg(cx, cy, p0[0], p0[1], p1[0], p1[1]);
        if (d < edge) edge = d;
        x0 = Math.min(x0, p0[0]); y0 = Math.min(y0, p0[1]); x1 = Math.max(x1, p0[0]); y1 = Math.max(y1, p0[1]);
      }
      out.edgeFt = edge / ppf; out.needFt = Math.min(2, 0.25 * Math.min(x1 - x0, y1 - y0) / ppf);
    }
    if (out.bubble) out.shape = curved >= 0.3 * len ? 'round' : 'sided';   // a circle or oval, or a hexagon or diamond
    if (out.bubble) { out.roomLike = false; out.why = 'it is drawn in a mark of its own, as door, window and equipment numbers are'; }
    else if (out.swingFt != null && out.swingFt < 1.5) { out.roomLike = false; out.why = 'it sits beside a door swing'; }
    else if (out.edgeFt != null && out.edgeFt < out.needFt) { out.roomLike = false; out.why = 'it sits against a wall, not in the open floor'; }
    return out;
  }

  /**
   * A check across one sheet's room fills. Four or more rooms of nearly the same size (within 3%), making up most
   * of the results, means the fills are following a repeating frame (joists, trusses, a grid), not rooms: the
   * sheet is a framing or ceiling plan. areas: the rooms' areas. Returns null or the warning.
   */
  function sameSizeWarning(areas) {
    var a = areas.filter(function (x) { return x > 0; }).sort(function (x, y) { return x - y; }), best = 0;
    for (var i = 0; i < a.length; i++) { var n = 0; for (var j = i; j < a.length && a[j] <= a[i] * 1.03; j++) n++; if (n > best) best = n; }
    return best >= 4 && best >= 0.6 * a.length ? best + ' of ' + a.length + ' rooms came out the same size. The fills are following a repeating frame, not walls; this is likely a framing or ceiling plan, not a floor plan.' : null;
  }

  /* ---------- Symbol Sweep ---------- */

  // rotations by 0, 90, 180, 270, then the same four mirrored: x' = a x + c y, y' = b x + d y
  var XF = [[1, 0, 0, 1], [0, 1, -1, 0], [-1, 0, 0, -1], [0, -1, 1, 0], [-1, 0, 0, 1], [0, -1, -1, 0], [1, 0, 0, -1], [0, 1, 1, 0]];

  /**
   * Does stroke i belong to a line that comes in from outside? Walks from each end of the stroke along its own
   * direction, over gaps as long as a dash gap, through strokes that lie on the same line; true when the walk reaches
   * a point that inside(x, y) rejects. A wire through a symbol, drawn solid or dashed, is found this way; a stroke of
   * the symbol itself is not, because nothing carries its line on past the symbol.
   */
  function fromOutside(g, ep, i, inside, tol) {
    var o = i * 4, ax = g.segs[o], ay = g.segs[o + 1], bx = g.segs[o + 2], by = g.segs[o + 3], L = Math.hypot(bx - ax, by - ay);
    if (L < 1e-6) return false;
    var ux = (bx - ax) / L, uy = (by - ay) / L, gap = Math.max(6 * tol, Math.min(1.5 * L, 12 * tol));
    function walk(x, y, dx, dy) {
      for (var step = 0; step < 40; step++) {
        var best = null;
        ep.near(x + dx * gap / 2, y + dy * gap / 2, gap / 2 + tol, function (px, py, code) {
          var j = code >> 1; if (j === i) return;
          var along = (px - x) * dx + (py - y) * dy, off = Math.abs((px - x) * dy - (py - y) * dx);
          if (along < -tol || along > gap + tol || off > tol) return;
          var jo = j * 4, far = (code & 1) ? 0 : 2, fx = g.segs[jo + far], fy = g.segs[jo + far + 1], Lj = Math.hypot(fx - px, fy - py);
          if (Lj < 1e-6 || Math.abs((fx - px) * dy - (fy - py) * dx) / Lj > 0.06 || (fx - px) * dx + (fy - py) * dy <= 0) return;
          if (!best || along < best.along) best = { along: along, x: fx, y: fy };
        });
        if (!best) return false;
        x = best.x; y = best.y;
        if (!inside(x, y)) return true;
      }
      return false;
    }
    return walk(bx, by, ux, uy) || walk(ax, ay, -ux, -uy);
  }
  /** Runs of strokes that lie end to end on one line, each as one stroke [ax, ay, bx, by]: an edge a plotter cut at every crossing. */
  function joinedRuns(segs, n, tol) {
    var ep = pointGrid(Math.max(2, 2 * tol)), next = new Int32Array(n).fill(-1), hasPrev = new Uint8Array(n), out = [], i;
    for (i = 0; i < n; i++) ep.add(segs[i * 4], segs[i * 4 + 1], i * 2), ep.add(segs[i * 4 + 2], segs[i * 4 + 3], i * 2 + 1);
    // each stroke is taken in the direction that points right, then down, so a run reads one way however it was drawn
    function ends(k) { var o = k * 4, f = segs[o] < segs[o + 2] - 1e-9 || (Math.abs(segs[o] - segs[o + 2]) <= 1e-9 && segs[o + 1] <= segs[o + 3]); return f ? [segs[o], segs[o + 1], segs[o + 2], segs[o + 3]] : [segs[o + 2], segs[o + 3], segs[o], segs[o + 1]]; }
    for (i = 0; i < n; i++) {
      var e = ends(i), L = Math.hypot(e[2] - e[0], e[3] - e[1]); if (L < 0.3) continue;
      var ux = (e[2] - e[0]) / L, uy = (e[3] - e[1]) / L, best = -1;
      ep.near(e[2], e[3], 0.6 * tol, function (px, py, code) {
        var j = code >> 1; if (j === i || best >= 0 || hasPrev[j]) return;
        var f = ends(j), Lj = Math.hypot(f[2] - f[0], f[3] - f[1]); if (Lj < 0.3) return;
        if (Math.hypot(f[0] - e[2], f[1] - e[3]) > 0.6 * tol) return;
        if (Math.abs((f[2] - f[0]) * uy - (f[3] - f[1]) * ux) / Lj > 0.035 || (f[2] - f[0]) * ux + (f[3] - f[1]) * uy <= 0) return;
        best = j;
      });
      if (best >= 0) { next[i] = best; hasPrev[best] = 1; }
    }
    for (i = 0; i < n; i++) {
      if (hasPrev[i] || next[i] < 0) continue;
      var a = ends(i), k = i, guard = 0; while (next[k] >= 0 && guard++ < 10000) k = next[k];
      var b = ends(k); out.push([a[0], a[1], b[2], b[3]]);
    }
    return out;
  }
  /**
   * Curves as single strokes: strokes that run on from one another end to end, each turning less than 45 degrees (an arc
   * a plotter drew as chords, a circle, the rounded outline of a tag), each run given as one stroke [ax, ay, bx, by]:
   * end to end for an open run, and across its two farthest points for a closed one. However small its chords, a
   * curve can then be searched by. Runs of fewer than 3 strokes, and runs that are one straight line, are left out.
   * An open run also carries the heading of the curve at each end (four more numbers), outward.
   */
  function curveRuns(segs, n, tol) {
    var ep = pointGrid(Math.max(2, 2 * tol)), used = new Uint8Array(n), out = [], i, r = 0.6 * tol;
    for (i = 0; i < n; i++) ep.add(segs[i * 4], segs[i * 4 + 1], i * 2), ep.add(segs[i * 4 + 2], segs[i * 4 + 3], i * 2 + 1);
    function grow(x, y, dx, dy, pts, turnSum) {               // from (x, y), heading (dx, dy): the stroke that carries on with the least turn
      for (var guard = 0; guard < 600; guard++) {
        var best = -1, bc = Math.cos(Math.PI / 4), bx = 0, by = 0;
        ep.near(x, y, r, function (px, py, code) {
          var j = code >> 1; if (used[j]) return;
          var o = j * 4, far = (code & 1) ? 0 : 2, fx = segs[o + far], fy = segs[o + far + 1], L = Math.hypot(fx - px, fy - py); if (L < 0.05) return;
          var c = ((fx - px) * dx + (fy - py) * dy) / L; if (c > bc) { bc = c; best = j; bx = fx; by = fy; }
        });
        if (best < 0) return;
        used[best] = 1; var L2 = Math.hypot(bx - x, by - y); turnSum[0] += Math.acos(Math.max(-1, Math.min(1, bc))); dx = (bx - x) / L2; dy = (by - y) / L2; x = bx; y = by; pts.push([x, y]);
      }
    }
    for (i = 0; i < n; i++) {
      if (used[i]) continue;
      var o = i * 4, L = Math.hypot(segs[o + 2] - segs[o], segs[o + 3] - segs[o + 1]); if (L < 0.05) continue;
      used[i] = 1;
      var ux = (segs[o + 2] - segs[o]) / L, uy = (segs[o + 3] - segs[o + 1]) / L, fwd = [[segs[o + 2], segs[o + 3]]], back = [[segs[o], segs[o + 1]]], turn = [0];
      grow(segs[o + 2], segs[o + 3], ux, uy, fwd, turn); grow(segs[o], segs[o + 1], -ux, -uy, back, turn);
      var pts = back.reverse().concat(fwd);
      if (pts.length < 4 || turn[0] < 0.35) continue;         // fewer than 3 strokes, or all but straight (a split line is joinedRuns' business)
      var a = pts[0], b = pts[pts.length - 1];
      if (Math.hypot(a[0] - b[0], a[1] - b[1]) > 2 * tol) {   // an open run: its ends, and which way the curve was heading as it left each
        var a1 = pts[1], b1 = pts[pts.length - 2], la = Math.hypot(a[0] - a1[0], a[1] - a1[1]) || 1, lb = Math.hypot(b[0] - b1[0], b[1] - b1[1]) || 1;
        out.push([a[0], a[1], b[0], b[1], (a[0] - a1[0]) / la, (a[1] - a1[1]) / la, (b[0] - b1[0]) / lb, (b[1] - b1[1]) / lb]); continue;
      }
      var far2 = 0, pa = a, pb = b, step = Math.max(1, Math.floor(pts.length / 200));
      for (var p = 0; p < pts.length; p += step) for (var q = p + step; q < pts.length; q += step) { var d = (pts[p][0] - pts[q][0]) * (pts[p][0] - pts[q][0]) + (pts[p][1] - pts[q][1]) * (pts[p][1] - pts[q][1]); if (d > far2) { far2 = d; pa = pts[p]; pb = pts[q]; } }
      out.push([pa[0], pa[1], pb[0], pb[1], 1]);           // a fifth number marks a closed run: which way it is turned cannot be told from it
    }
    return out;
  }
  /** Text items whose middle stands inside a box [x0, y0, x1, y1]: upper case, left to right. */
  function wordsIn(texts, inBox) {
    return (texts || []).filter(function (t) { return t && String(t.str || '').trim() && inBox(t.cx, t.cy); }).sort(function (a, b) { return a.cx - b.cx || a.cy - b.cy; }).map(function (t) { return String(t.str).toUpperCase().replace(/[^A-Z0-9]/g, ''); }).filter(function (w) { return w; });
  }

  /**
   * The strokes wholly inside a box, placed about their length-weighted centre. Wholly inside, so a box drawn
   * round a drain does not take the wall running behind it. A wire that runs through the box as dashes, each of them
   * wholly inside, is left out too (cropped says how much), unless the stroke closes a corner of the mark at both ends.
   * opts.texts: the sheet's text; a short code standing inside the mark becomes part of it (words: upper case, letters
   * and digits only). A room or door number, or a tag like EF-1, is the frame's own name: kept apart as tagText.
   * Returns null when the box holds fewer than 2 strokes.
   */
  function fingerprint(g, box, opts) {
    opts = opts || {};
    var idx = [], i, tol = opts.tol || 1;
    function inBox(x, y) { return x >= box[0] && x <= box[2] && y >= box[1] && y <= box[3]; }
    for (i = 0; i < g.n; i++) {
      var o = i * 4;
      if (!inBox(g.segs[o], g.segs[o + 1]) || !inBox(g.segs[o + 2], g.segs[o + 3])) continue;
      if (opts.skip && opts.skip(i)) continue;
      if (segLen(g, i) < 0.3) continue;
      idx.push(i);
    }
    var cropped = null;
    if (idx.length >= 2 && opts.crop !== false) {
      var ep = pointGrid(Math.max(2, 2 * tol)), lo = [box[0] - 30 * tol, box[1] - 30 * tol, box[2] + 30 * tol, box[3] + 30 * tol], inSet = {};
      for (i = 0; i < g.n; i++) { var q = i * 4; if (Math.max(g.segs[q], g.segs[q + 2]) < lo[0] || Math.min(g.segs[q], g.segs[q + 2]) > lo[2] || Math.max(g.segs[q + 1], g.segs[q + 3]) < lo[1] || Math.min(g.segs[q + 1], g.segs[q + 3]) > lo[3]) continue; ep.add(g.segs[q], g.segs[q + 1], i * 2); ep.add(g.segs[q + 2], g.segs[q + 3], i * 2 + 1); }
      idx.forEach(function (k) { inSet[k] = 1; });
      // a corner: another stroke of the mark starts or ends here and runs another way
      var corner = function (k, x, y) { var o2 = k * 4, L = segLen(g, k), ux = (g.segs[o2 + 2] - g.segs[o2]) / L, uy = (g.segs[o2 + 3] - g.segs[o2 + 1]) / L, hit = false;
        ep.near(x, y, 0.6 * tol, function (px, py, code) { var j = code >> 1; if (hit || j === k || !inSet[j]) return; var jo = j * 4, Lj = segLen(g, j) || 1; if (Math.abs((g.segs[jo + 2] - g.segs[jo]) * uy - (g.segs[jo + 3] - g.segs[jo + 1]) * ux) / Lj > 0.2) hit = true; });
        return hit; };
      var gone = 0, keptLen = 0, kept = [], n = 0;
      idx.forEach(function (k) {
        var o2 = k * 4, L = segLen(g, k);
        if (fromOutside(g, ep, k, inBox, tol) && !(corner(k, g.segs[o2], g.segs[o2 + 1]) && corner(k, g.segs[o2 + 2], g.segs[o2 + 3]))) { gone += L; n++; } else { kept.push(k); keptLen += L; }
      });
      if (n && kept.length >= 2) { idx = kept; cropped = { segments: n, share: Math.round(gone / (gone + keptLen) * 1000) / 1000 }; }
    }
    // strokes in another pen that run out past what the mark's main pen draws lie behind it (a window drawn in a
    // hairline under a tag): left out, and said so.
    if (idx.length >= 3 && opts.crop !== false) {
      var cls = function (q) { return (g.flags[q] & F_FILL) ? 'f' : ((g.flags[q] & F_PALE) ? 'p' : '') + (g.width[q] > 0 ? Math.round(Math.log(g.width[q]) / Math.log(1.5)) : 'z'); }, lens = {}, mid = {}, main = null, all = 0, bcx = (box[0] + box[2]) / 2, bcy = (box[1] + box[3]) / 2;
      idx.forEach(function (q) { var c = cls(q), L = segLen(g, q), o2 = q * 4; lens[c] = (lens[c] || 0) + L; all += L; mid[c] = mid[c] || [0, 0]; mid[c][0] += (g.segs[o2] + g.segs[o2 + 2]) / 2 * L; mid[c][1] += (g.segs[o2 + 1] + g.segs[o2 + 3]) / 2 * L; });
      // the main pen: of the pens that draw a fair share of the box, the one whose linework is centred where the box is
      var off = function (c) { return Math.hypot(mid[c][0] / lens[c] - bcx, mid[c][1] / lens[c] - bcy); };
      Object.keys(lens).forEach(function (c) { if (lens[c] >= 0.25 * all && (main === null || off(c) < off(main))) main = c; });
      var body = idx.filter(function (q) { return cls(q) === main; });
      if (body.length >= 2 && body.length < idx.length) {
        // a stroke in another pen belongs to the mark only as a detail inside it: both its ends within what the main pen draws
        var mx0 = Infinity, my0 = Infinity, mx1 = -Infinity, my1 = -Infinity;
        body.forEach(function (b) { var bo = b * 4; mx0 = Math.min(mx0, g.segs[bo], g.segs[bo + 2]); my0 = Math.min(my0, g.segs[bo + 1], g.segs[bo + 3]); mx1 = Math.max(mx1, g.segs[bo], g.segs[bo + 2]); my1 = Math.max(my1, g.segs[bo + 1], g.segs[bo + 3]); });
        var touches = function (q) { var o2 = q * 4, inB = function (x, y) { return x >= mx0 - tol && x <= mx1 + tol && y >= my0 - tol && y <= my1 + tol; }; return inB(g.segs[o2], g.segs[o2 + 1]) && inB(g.segs[o2 + 2], g.segs[o2 + 3]); };
        var stay = [], goneB = 0, lenB = 0, nB = 0;
        idx.forEach(function (q) { var L = segLen(g, q); if (cls(q) === main || touches(q)) { stay.push(q); lenB += L; } else { goneB += L; nB++; } });
        if (nB && stay.length >= 2) { idx = stay; cropped = { segments: (cropped ? cropped.segments : 0) + nB, share: Math.round(goneB / (goneB + lenB) * 1000) / 1000, pen: true }; }
      }
    }
    if (idx.length < 2) return null;
    var sum = 0, cx = 0, cy = 0, x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, wSum = 0, wLen = 0, pale = 0, fill = 0, lumSum = 0, lumLen = 0;
    idx.forEach(function (k) {
      var o2 = k * 4, ax = g.segs[o2], ay = g.segs[o2 + 1], bx = g.segs[o2 + 2], by = g.segs[o2 + 3], L = Math.hypot(bx - ax, by - ay);
      sum += L; cx += (ax + bx) / 2 * L; cy += (ay + by) / 2 * L;
      x0 = Math.min(x0, ax, bx); y0 = Math.min(y0, ay, by); x1 = Math.max(x1, ax, bx); y1 = Math.max(y1, ay, by);
      if (g.flags[k] & F_FILL) fill += L; else { if (g.width[k] > 0) { wSum += g.width[k] * L; wLen += L; } if (g.flags[k] & F_PALE) pale += L; lumSum += (g.lum ? g.lum[k] : 0) * L; lumLen += L; }
    });
    cx /= sum; cy /= sum;
    var rel = new Float64Array(idx.length * 4), len = new Float64Array(idx.length);
    idx.forEach(function (k, s) { var o2 = k * 4; rel[s * 4] = g.segs[o2] - cx; rel[s * 4 + 1] = g.segs[o2 + 1] - cy; rel[s * 4 + 2] = g.segs[o2 + 2] - cx; rel[s * 4 + 3] = g.segs[o2 + 3] - cy; len[s] = segLen(g, k); });
    var fp = { n: idx.length, rel: rel, len: len, total: sum, cx: cx, cy: cy, w: x1 - x0, h: y1 - y0, box: [x0 - cx, y0 - cy, x1 - cx, y1 - cy],
      pen: { width: wLen ? wSum / wLen : 0, pale: pale / sum, fill: fill / sum, lum: lumLen ? lumSum / lumLen : 0 } };
    if (cropped) fp.cropped = cropped;
    if (opts.texts) {
      fp.words = wordsIn(opts.texts, function (x, y) { return x >= x0 - tol && x <= x1 + tol && y >= y0 - tol && y <= y1 + tol; });
      // A short code says what the device is and is part of the symbol: letters (CR, OS, a panel letter), a number of
      // one or two digits (a keynote, a grid line), a digit and a letter (1A). A number of three digits or more (a room,
      // a door: 119, 110E) and letters followed by a number (EF-1, A2, P1) are this one's own name: every frame has a
      // different one, and it is not part of the symbol. This is the line OpenTakeoff's own engine was seen to draw.
      var code = fp.words.join('');
      if (code && (/\d{3,}/.test(code) || /^[A-Z]+\d+$/.test(code))) { fp.tagText = fp.words.join(' '); fp.words = []; }
    }
    return fp;
  }

  /**
   * Every place on a sheet that draws the fingerprint's strokes again, at any angle, mirrored or not.
   * A few of the mark's strokes with lengths that are rare on the sheet each vote: any sheet stroke of that length
   * says where the mark's centre would be, and how the mark would be turned, if it were that stroke. A run of strokes
   * end to end on one line votes as one stroke, on the sheet and in the mark, so an edge a plotter cut at every
   * crossing still votes. Each voted place is then scored by how much of the mark's linework the sheet really draws
   * there (by length). score >= high with no stroke of the mark missing is a match; anything less, down to low, is
   * withheld with what was missing.
   * A place that draws the whole mark is still withheld, with hold saying why, when it is not plainly the same thing:
   *   'interior'   it has over 15 % more linework inside than the mark (a line passing through from outside does not count)
   *   'pen'        its ink is lighter or darker than the mark's by more than lumTol (48 of 255), or it is in a pale
   *                screen where the mark is not; with opts.penWeight, also a pen half again heavier or lighter
   *                (without it a different weight is only noted on the match, as weight)
   *   'fill'       it is a filled patch where the mark is linework, or the other way round
   *   'lettering'  it has letters inside where the mark has none, or none where the mark has them (opts.texts)
   * A place lettered with other words than the mark is a different item: left out, and counted in lettered. Where the
   * mark has no letters, a lettered place is still counted, marked lettered (opts.holdLettered: true holds it instead).
   * opts: tol (px), scale (mark px per sheet px, from the two sheets' own scales), rotations (false: as drawn only),
   *       anyAngle (false: quarter turns only), mirror, high, low, seedAt [x, y] (the mark's own place on this sheet,
   *       never returned as a match), seedMin, commonMax, exclude [[x0, y0, x1, y1]] (a legend or schedule whose
   *       copies are not counted), extraMax, texts (the sheet's text items), pen (false: do not hold by pen or fill).
   * The work is capped and the cap is reported: complete false and dropped > 0 mean some places were never scored.
   */
  function sweep(fp, g, opts) {
    opts = opts || {};
    var tol = opts.tol || 1, k = 1 / (opts.scale || 1), high = opts.high || 0.9, low = opts.low || 0.7, cap = opts.maxCandidates || 60000;
    var ep = pointGrid(Math.max(2, tol * 2)), sg = segGrid(g, Math.max(6, 4 * tol)), i;
    for (i = 0; i < g.n; i++) { var o = i * 4; ep.add(g.segs[o], g.segs[o + 1], i * 2); ep.add(g.segs[o + 2], g.segs[o + 3], i * 2 + 1); }
    // what may vote on the sheet: every stroke, and every run of strokes on one line
    var src = [], srcClosed = [], byLen = new Map();
    function addSrc(ax, ay, bx, by, closed) { var L = Math.hypot(bx - ax, by - ay); if (L < 3 * tol) return; var q = Math.round(L / tol), b = byLen.get(q); if (!b) byLen.set(q, (b = [])); b.push(src.length / 4); src.push(ax, ay, bx, by); srcClosed.push(closed ? 1 : 0); }
    for (i = 0; i < g.n; i++) addSrc(g.segs[i * 4], g.segs[i * 4 + 1], g.segs[i * 4 + 2], g.segs[i * 4 + 3]);
    joinedRuns(g.segs, g.n, tol).forEach(function (r) { addSrc(r[0], r[1], r[2], r[3]); });
    curveRuns(g.segs, g.n, tol).forEach(function (r) { addSrc(r[0], r[1], r[2], r[3], r.length === 5); });
    function bucketCount(q) { var n = 0; for (var d = -1; d <= 1; d++) { var b = byLen.get(q + d); if (b) n += b.length; } return n; }
    // what may vote in the mark: its strokes and its own runs
    var seeds = [];
    for (var s = 0; s < fp.n; s++) seeds.push([fp.rel[s * 4] * k, fp.rel[s * 4 + 1] * k, fp.rel[s * 4 + 2] * k, fp.rel[s * 4 + 3] * k]);
    joinedRuns(fp.rel, fp.n, tol / k).forEach(function (r) { seeds.push([r[0] * k, r[1] * k, r[2] * k, r[3] * k]); });
    var seedCurves = curveRuns(fp.rel, fp.n, tol / k), openEnds = [];
    seedCurves.forEach(function (r) { seeds.push(r.length === 5 ? [r[0] * k, r[1] * k, r[2] * k, r[3] * k, 1] : [r[0] * k, r[1] * k, r[2] * k, r[3] * k]); if (r.length > 4) openEnds.push([r[0], r[1], r[4], r[5]], [r[2], r[3], r[6], r[7]]); });
    var order = [], seenQ = {};
    seeds.forEach(function (sd, si) { var L = Math.hypot(sd[2] - sd[0], sd[3] - sd[1]); if (L >= 3 * tol) { var q = Math.round(L / tol), c = bucketCount(q); if (c) order.push({ s: si, q: q, c: c }); } });
    order.sort(function (a, b) { return a.c - b.c || b.q - a.q; });
    var anchors = order.filter(function (a) { if (seenQ[a.q]) return false; seenQ[a.q] = 1; return true; }).slice(0, opts.anchors || 4);
    if (!anchors.length) return { matches: [], withheld: [], candidates: 0, dropped: 0, complete: true, guard: null, note: 'The mark has no stroke long enough to search by.' };

    var cands = new Map(), dropped = 0, DEG = Math.PI / 180, quarter = opts.anyAngle === false, asDrawn = opts.rotations === false;
    function vote(cx, cy, th, mx) {
      th = ((th % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
      var q90 = Math.round(th / (Math.PI / 2)) * (Math.PI / 2), off = Math.abs(th - q90);
      if (off <= 1.5 * DEG) th = q90 % (2 * Math.PI); else if (quarter || asDrawn) return;
      if (asDrawn && Math.abs(th) > 1e-9) return;
      var key = ((mx < 0 ? 1 : 0) * 128 + Math.round(th / (3 * DEG)) % 120) * 4294967296 + (Math.round(cy / (2 * tol)) + 32768) * 65536 + (Math.round(cx / (2 * tol)) + 32768);
      if (cands.has(key)) return;
      if (cands.size >= cap) { dropped++; return; }
      cands.set(key, [cx, cy, th, mx]);
    }
    var flips = opts.mirror === false ? [1] : [1, -1];
    anchors.forEach(function (a) {
      var sd = seeds[a.s];
      flips.forEach(function (mx) {
        var px = sd[0] * mx, py = sd[1], qx = sd[2] * mx, qy = sd[3], alpha = Math.atan2(qy - py, qx - px);
        for (var d = -1; d <= 1; d++) {
          var b = byLen.get(a.q + d); if (!b) continue;
          for (var j = 0; j < b.length; j++) {
            var so = b[j] * 4, ax = src[so], ay = src[so + 1], bx = src[so + 2], by = src[so + 3], beta = Math.atan2(by - ay, bx - ax);
            var t1 = beta - alpha, c1 = Math.cos(t1), s1 = Math.sin(t1);
            vote(ax - (c1 * px - s1 * py), ay - (s1 * px + c1 * py), t1, mx);                 // the mark's stroke lies a to b
            var t2 = t1 + Math.PI, c2 = -c1, s2 = -s1;
            vote(bx - (c2 * px - s2 * py), by - (s2 * px + c2 * py), t2, mx);                 // or b to a
            // a ring or other closed curve of the mark on a closed curve of the sheet: the place is known and the turn is
            // not, so every turn is tried, five degrees apart
            if (sd.length === 5 && srcClosed[b[j]] && !quarter && !asDrawn) {
              var mxc = (px + qx) / 2, myc = (py + qy) / 2, sxc = (ax + bx) / 2, syc = (ay + by) / 2;
              for (var deg = 0; deg < 360; deg += 5) { var tt = deg * DEG, ct = Math.cos(tt), st2 = Math.sin(tt); vote(sxc - (ct * mxc - st2 * myc), syc - (st2 * mxc + ct * myc), tt, mx); }
            }
          }
        }
      });
    });

    // does the sheet draw this stroke here? Returns the index of a sheet stroke that does, or -1.
    // A small mark is held to a finer fit: 1.5 points of slack on a mark 6 points across lets a ring pass for an arc of it and
    // a turned copy pass for an unturned one. The slack is 8 % of the mark's size, never more than tol and never under a third of a point.
    var tolS = Math.min(tol, Math.max(0.35, 0.08 * Math.max(fp.w, fp.h) * k));
    // drawnErr: how far off its ends were (the closest stroke is taken), so that of two readings of one place the truer wins
    var drawnErr = 0;
    function drawn(ax, ay, bx, by) {
      var hit = -1, r = 1.5 * tolS, best = Infinity;
      ep.near(ax, ay, r, function (x, y, code, d) {
        var oo = (code >> 1) * 4 + ((code & 1) ? 0 : 2), d2 = Math.hypot(g.segs[oo] - bx, g.segs[oo + 1] - by);
        if (d2 <= r && d + d2 < best) { best = d + d2; hit = code >> 1; }
      });
      if (hit >= 0) { drawnErr = best / 2; return hit; }
      drawnErr = 0.5 * tol;
      var L = Math.hypot(bx - ax, by - ay), steps = Math.max(2, Math.ceil(L / Math.max(1, 2 * tol))), on = 0, ux = (bx - ax) / L, uy = (by - ay) / L, last = -1;
      // a short stroke is a chord of a curve: another plotter cuts the same curve at other points, so its chords there lie
      // along the same curve at a slightly different angle
      var dirTol = L < 3 * tol ? 0.4 : 0.1;
      for (var t = 0; t <= steps; t++) {                   // one line drawn as several pieces is still that line
        var x = ax + (bx - ax) * t / steps, y = ay + (by - ay) * t / steps, ok = false;
        sg.near(x, y, Math.min(8, r), function (si) {
          if (ok) return;
          var io = si * 4, Li = segLen(g, si) || 1;
          if (Math.abs(((g.segs[io + 2] - g.segs[io]) * uy - (g.segs[io + 3] - g.segs[io + 1]) * ux) / Li) <= dirTol) { ok = true; last = si; }
        });
        if (ok) on++; else if (t + 1 - on > 0.1 * (steps + 1)) return -1;        // already too much of it missing
      }
      return on / (steps + 1) >= 0.9 ? last : -1;
    }
    function frame(c) { var co = Math.cos(c[2]), si = Math.sin(c[2]), mx = c[3]; return [co * mx, si * mx, -si, co]; }   // x' = T0 x + T2 y, y' = T1 x + T3 y
    var minMiss = Math.max(3 * tol, 0.05 * fp.total * k), scored = [], longFirst = [];
    for (i = 0; i < fp.n; i++) longFirst.push(i);
    longFirst.sort(function (a, b) { return fp.len[b] - fp.len[a]; });          // a wrong place fails soonest on the long strokes
    cands.forEach(function (c) {
      var T = frame(c), got = 0, miss = 0, lost = 0, allow = (1 - low) * fp.total, wSum = 0, wLen = 0, pale = 0, fill = 0, lumSum = 0, lumLen = 0, err = 0;
      for (var n2 = 0; n2 < fp.n && lost <= allow; n2++) {
        var s2 = longFirst[n2], o2 = s2 * 4, ax = c[0] + (T[0] * fp.rel[o2] + T[2] * fp.rel[o2 + 1]) * k, ay = c[1] + (T[1] * fp.rel[o2] + T[3] * fp.rel[o2 + 1]) * k,
          bx = c[0] + (T[0] * fp.rel[o2 + 2] + T[2] * fp.rel[o2 + 3]) * k, by = c[1] + (T[1] * fp.rel[o2 + 2] + T[3] * fp.rel[o2 + 3]) * k, L = fp.len[s2];
        var at = drawn(ax, ay, bx, by);
        if (at < 0) { miss++; lost += L; continue; }
        got += L; err += drawnErr * L;
        if (g.flags[at] & F_FILL) fill += L; else { if (g.width[at] > 0) { wSum += g.width[at] * L; wLen += L; } if (g.flags[at] & F_PALE) pale += L; lumSum += (g.lum ? g.lum[at] : 0) * L; lumLen += L; }
      }
      var score = got / fp.total;
      if (lost <= allow && score >= low) {
        var deg = Math.round(c[2] / DEG * 10) / 10; if (deg >= 359.95) deg = 0;
        scored.push({ x: c[0], y: c[1], rot: deg, mirror: c[3] < 0, score: Math.round(score * 1000) / 1000, missing: miss, off: got ? Math.round(err / got / tol * 10) / 10 : 0, lostLen: lost * k, pen: { width: wLen ? wSum / wLen : 0, pale: got ? pale / got : 0, fill: got ? fill / got : 0, lum: lumLen ? lumSum / lumLen : 0 }, th: c[2], mx: c[3] });
      }
    });
    // the best reading of each place: fullest first, then the plainest (not mirrored, least turned)
    function plain(m) { return (m.mirror ? 1000 : 0) + Math.min(m.rot, 360 - m.rot); }
    scored.sort(function (a, b) { return b.score - a.score || a.missing - b.missing || a.off - b.off || plain(a) - plain(b); });
    var r0 = Math.max(2 * tol, 0.5 * Math.min(fp.w, fp.h) * k), kept = [], seedFound = false, seedM = null;
    scored.forEach(function (m) {
      if (opts.seedAt && Math.hypot(m.x - opts.seedAt[0], m.y - opts.seedAt[1]) <= r0) { if (!seedFound) seedM = m; seedFound = true; return; }
      for (var j = 0; j < kept.length; j++) if (Math.hypot(kept[j].x - m.x, kept[j].y - m.y) <= r0) return;
      kept.push(m);
    });
    function back(m, x, y) { var T = frame([0, 0, m.th, m.mx]), dx = (x - m.x) / k, dy = (y - m.y) / k, det = T[0] * T[3] - T[2] * T[1]; return [(T[3] * dx - T[2] * dy) / det, (-T[1] * dx + T[0] * dy) / det]; }
    function within(m, x, y, pad) { var p = back(m, x, y); return p[0] >= fp.box[0] - pad && p[0] <= fp.box[2] + pad && p[1] >= fp.box[1] - pad && p[1] <= fp.box[3] + pad; }
    // linework inside the mark that the mark does not have: a different symbol built on the same shape
    function extraInk(m) {
      var T = frame([0, 0, m.th, m.mx]), P = [], extra = 0, seen = {}, pad = tol / k;
      for (var s3 = 0; s3 < fp.n; s3++) {
        var o3 = s3 * 4;
        P.push(m.x + (T[0] * fp.rel[o3] + T[2] * fp.rel[o3 + 1]) * k, m.y + (T[1] * fp.rel[o3] + T[3] * fp.rel[o3 + 1]) * k, m.x + (T[0] * fp.rel[o3 + 2] + T[2] * fp.rel[o3 + 3]) * k, m.y + (T[1] * fp.rel[o3 + 2] + T[3] * fp.rel[o3 + 3]) * k);
      }
      // is this sheet stroke one of the mark's own? It runs along a stroke of the mark for its whole length (crossing one, or
      // passing near several, is not being it)
      function ofMark(ax, ay, bx, by) {
        var L = Math.hypot(bx - ax, by - ay) || 1, ux = (bx - ax) / L, uy = (by - ay) / L;
        for (var t = 0; t <= 4; t++) {
          var x = ax + (bx - ax) * t / 4, y = ay + (by - ay) * t / 4, on = false;
          for (var q = 0; q < P.length && !on; q += 4) {
            var Lq = Math.hypot(P[q + 2] - P[q], P[q + 3] - P[q + 1]) || 1;
            if (L > 2 * tol && Math.abs((P[q + 2] - P[q]) * uy - (P[q + 3] - P[q + 1]) * ux) / Lq > 0.1) continue;
            if (distPointSeg(x, y, P[q], P[q + 1], P[q + 2], P[q + 3]) <= 1.5 * tol) on = true;
          }
          if (!on) return false;
        }
        return true;
      }
      function inside(x, y) { return within(m, x, y, pad); }
      // an open curve of the mark that carries on here past where the mark's ends: an arc matched against a full ring
      m.runsOn = openEnds.some(function (e) {
        var x = m.x + (T[0] * e[0] + T[2] * e[1]) * k, y = m.y + (T[1] * e[0] + T[3] * e[1]) * k, hx = T[0] * e[2] + T[2] * e[3], hy = T[1] * e[2] + T[3] * e[3];
        function offMark(px, py) { for (var q = 0; q < P.length; q += 4) if (distPointSeg(px, py, P[q], P[q + 1], P[q + 2], P[q + 3]) <= 2 * tol) return false; return true; }
        for (var step = 0; step < 16; step++) {                 // follow the curve on, chord by chord, until it is clear of the mark or stops
          var nx = null, ny = 0, best = 0.7;
          ep.near(x, y, 0.8 * tol, function (px, py, code) {
            var so = (code >> 1) * 4, far = (code & 1) ? 0 : 2, fx = g.segs[so + far], fy = g.segs[so + far + 1], L = Math.hypot(fx - px, fy - py); if (L < 0.05) return;
            var c = ((fx - px) * hx + (fy - py) * hy) / L; if (c > best) { best = c; nx = fx; ny = fy; }
          });
          if (nx === null) return false;
          var L2 = Math.hypot(nx - x, ny - y) || 1; hx = (nx - x) / L2; hy = (ny - y) / L2; x = nx; y = ny;
          if (offMark(x, y)) return true;
        }
        return false;
      });
      ep.near(m.x, m.y, Math.hypot(fp.w, fp.h) * k / 2 + 2 * tol + Math.hypot(fp.box[0] + fp.box[2], fp.box[1] + fp.box[3]) * k / 2, function (x, y, code) {
        var si = code >> 1; if (seen[si]) return; seen[si] = 1;
        var so = si * 4, ax = g.segs[so], ay = g.segs[so + 1], bx = g.segs[so + 2], by = g.segs[so + 3];
        if (!inside(ax, ay) || !inside(bx, by)) return;                    // a line passing behind the mark is not part of it
        if (ofMark(ax, ay, bx, by)) return;
        if (fromOutside(g, ep, si, inside, tol)) return;                   // nor is a dash of a line that runs on past it
        extra += Math.hypot(bx - ax, by - ay);
      });
      return extra / (fp.total * k);
    }
    var excluded = 0, extraMax = opts.extraMax == null ? 0.15 : opts.extraMax, lumTol = opts.lumTol == null ? 48 : opts.lumTol;
    if (opts.exclude && opts.exclude.length) kept = kept.filter(function (m) {
      var out = opts.exclude.some(function (b) { return m.x >= b[0] && m.x <= b[2] && m.y >= b[1] && m.y <= b[3]; });
      if (out) excluded++; return !out;
    });
    var matches = [], withheld = [], out_lettered = 0, lettered = { count: 0, words: [] }, lettering = opts.texts && fp.words, mine = lettering ? fp.words.join(' ') : '';
    function hold(m, why, reason) { m.hold = why; m.reason = reason; withheld.push(m); }
    // When the box was drawn across a curve, the curve carries on past the example at the example's own place too.
    // That says how the box was drawn, not that the other places are a different, larger shape.
    var seedRuns = false; if (seedM) { extraInk(seedM); seedRuns = !!seedM.runsOn; }
    kept.forEach(function (m) {
      var pen = m.pen, lost = m.lostLen; delete m.th0;
      if (m.score < high || (m.missing && lost >= minMiss)) { clean(m); return hold(m, 'missing', m.missing + ' of the mark\'s ' + fp.n + ' strokes are not drawn here; look before counting it.'); }
      if (lettering) {
        var here = wordsIn(opts.texts, function (x, y) { return within(m, x, y, tol / k); }).join(' ');
        if (here !== mine) {
          if (here && mine) { lettered.count++; if (lettered.words.indexOf(here) < 0) lettered.words.push(here); return; }
          if (here && !mine && opts.holdLettered !== true) { m.lettered = here; out_lettered++; }       // the example is the bare frame: a lettered one is still that frame, and is marked
          else { clean(m); return hold(m, 'lettering', here ? 'It is lettered ' + here + ' here; the example has no letters.' : 'It has no letters here; the example is lettered ' + mine + '.'); }
        }
      }
      m.extra = Math.round(extraInk(m) * 100) / 100;
      clean(m);
      var runsOn = m.runsOn; delete m.runsOn;
      if (runsOn && !seedRuns) return hold(m, 'interior', 'A curve of the mark carries on here past where the example ends: likely part of a larger shape.');
      if (m.extra > extraMax) return hold(m, 'interior', 'The mark is drawn here with more linework inside it (' + Math.round(m.extra * 100) + '% extra): likely a different symbol built on the same shape.');
      if (opts.pen !== false) {
        if (Math.abs(pen.fill - fp.pen.fill) > 0.5) return hold(m, 'fill', pen.fill > fp.pen.fill ? 'It is a filled patch here; the example is linework.' : 'It is linework here; the example is a filled patch.');
        if (Math.abs(pen.pale - fp.pen.pale) > 0.5) return hold(m, 'pen', pen.pale > fp.pen.pale ? 'It is drawn pale here, as existing or background work often is.' : 'It is drawn in full ink here; the example is pale.');
        if (Math.abs(pen.lum - fp.pen.lum) > lumTol) return hold(m, 'pen', pen.lum > fp.pen.lum ? 'It is drawn in a lighter ink here, as existing or background work often is.' : 'It is drawn in a darker ink here than the example.');
        if (opts.penWeight && pen.width > 0 && fp.pen.width > 0 && (pen.width > 1.5 * fp.pen.width || pen.width < fp.pen.width / 1.5)) return hold(m, 'pen', 'It is drawn in a ' + (pen.width > fp.pen.width ? 'heavier' : 'lighter') + ' pen here (' + (Math.round(pen.width * 100) / 100) + ' against ' + (Math.round(fp.pen.width * 100) / 100) + '): often another system, or existing work.');
      }
      if (pen.width > 0 && fp.pen.width > 0 && (pen.width > 1.5 * fp.pen.width || pen.width < fp.pen.width / 1.5)) m.weight = pen.width > fp.pen.width ? 'heavier' : 'lighter';
      matches.push(m);
    });
    function clean(m) { delete m.th; delete m.mx; delete m.pen; delete m.lostLen; delete m.off; }
    // a long list of near-misses is no use to the person who has to look at each: the 40 nearest to a match are kept
    var maxHeld = opts.maxHeld == null ? 40 : opts.maxHeld, heldMore = 0;
    if (withheld.length > maxHeld) { withheld.sort(function (a, b) { return (b.score || 0) - (a.score || 0) || (a.missing || 0) - (b.missing || 0); }); heldMore = withheld.length - maxHeld; withheld = withheld.slice(0, maxHeld); }
    var guard = null, seedMin = opts.seedMin || 12, commonMax = opts.commonMax || 50;
    if (fp.n < seedMin && matches.length > commonMax && !opts.allowCommon) {
      guard = 'The mark is only ' + fp.n + ' strokes and ' + matches.length + ' places match. Linework this small and this common is as often text, ticks or planting as the symbol. Box more of the symbol, or confirm that the box holds all of it.';
      withheld = matches.map(function (m) { m.reason = 'held back: the mark is too small and too common'; m.hold = 'common'; return m; }).concat(withheld); matches = [];
    }
    var out = { matches: matches, withheld: withheld, heldMore: heldMore, seedFound: seedFound, excluded: excluded, candidates: cands.size, dropped: dropped, complete: dropped === 0, guard: guard };
    if (lettering) { out.lettered = lettered; if (out_lettered) out.letteredCounted = out_lettered; }
    return out;
  }

  /**
   * A symbol that is only a letter or two (S for a switch, WP beside an outlet): the box holds one short word and it is
   * the mark. Its copies are the same word, the same size, standing alone: not the first letters of a longer word and
   * not run on from other text on its line. Returns null when the box does not hold exactly one word of 1 to 3
   * characters; else { word, h, seed, matches: [{ x, y, text: true }], note }. texts: { str, cx, cy, w, h }.
   * opts.word and opts.h search another sheet for a word already chosen; opts.exclude: boxes to leave out.
   */
  function sweepText(texts, box, opts) {
    opts = opts || {};
    var list = (texts || []).filter(function (t) { return t && t.h > 0 && String(t.str || '').trim(); });
    var seed, word;
    if (opts.word) { seed = { h: opts.h, cx: NaN, cy: NaN }; word = opts.word; }       // another sheet: the word and its height there are given
    else {
      var inside = list.filter(function (t) { return t.cx >= box[0] && t.cx <= box[2] && t.cy >= box[1] && t.cy <= box[3]; });
      if (inside.length !== 1) return null;
      seed = inside[0]; word = String(seed.str).trim();
      if (!/^[A-Za-z0-9]{1,3}$/.test(word)) return null;
    }
    function alone(t) {
      return !list.some(function (q) {
        if (q === t || Math.abs(q.cy - t.cy) > 0.5 * t.h) return false;
        var gap = Math.max(q.cx - q.w / 2 - (t.cx + t.w / 2), t.cx - t.w / 2 - (q.cx + q.w / 2));
        return gap < 0.8 * t.h;
      });
    }
    var ex = opts.exclude || [], matches = [];
    list.forEach(function (t) {
      if (t === seed || String(t.str).trim() !== word || Math.abs(t.h - seed.h) > 0.2 * seed.h || !alone(t)) return;
      if (ex.some(function (b) { return t.cx >= b[0] && t.cx <= b[2] && t.cy >= b[1] && t.cy <= b[3]; })) return;
      matches.push({ x: t.cx, y: t.cy, text: true });
    });
    return { word: word, h: seed.h, seed: { x: seed.cx, y: seed.cy }, matches: matches, note: 'The mark is the letter' + (word.length > 1 ? 's ' : ' ') + word + ', not linework. Every lone ' + word + ' of this size is listed: check what stands round each one before keeping it.' };
  }

  /**
   * Is this room walled by single thick strokes? A wall drawn as one stroke as wide as the wall itself has its faces half
   * that width either side of the line, so an outline along the lines runs down the middle of the wall and the room
   * comes out too large. Walls drawn as two thin face lines do not have this. feetPerUnit: the sheet's scale.
   * Returns null, or { widthIn, share } when over half the outline runs along strokes as wide as a wall: at least 3 points
   * on the sheet (heavier than any drafting pen) and at least 3.5 in at scale.
   */
  function thickWalls(prep, ring, feetPerUnit) {
    if (!feetPerUnit || !ring || ring.length < 3) return null;
    var g = prep.g, x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, i;
    ring.forEach(function (p) { x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]); });
    var near = [], reach = 2 / (prep.s || 1) + 1;
    for (i = 0; i < g.n; i++) {
      if (prep.marks[i] || prep.swing[i] || (g.flags[i] & (F_DASH | F_PALE | F_FILL))) continue;
      var o = i * 4; if (Math.max(g.segs[o], g.segs[o + 2]) < x0 - reach || Math.min(g.segs[o], g.segs[o + 2]) > x1 + reach || Math.max(g.segs[o + 1], g.segs[o + 3]) < y0 - reach || Math.min(g.segs[o + 1], g.segs[o + 3]) > y1 + reach) continue;
      near.push(i);
    }
    var per = 0; for (i = 0; i < ring.length; i++) { var q = ring[(i + 1) % ring.length]; per += Math.hypot(q[0] - ring[i][0], q[1] - ring[i][1]); }
    var step = Math.max(2, per / 300), on = 0, all = 0, wsum = 0;
    for (i = 0; i < ring.length; i++) {
      var a = ring[i], b = ring[(i + 1) % ring.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.round(L / step));
      for (var k = 0; k < n; k++) {
        var t = (k + 0.5) / n, px = a[0] + (b[0] - a[0]) * t, py = a[1] + (b[1] - a[1]) * t, best = Infinity, bw = 0;
        for (var j = 0; j < near.length; j++) {
          var m = near[j], c = m * 4, dx = g.segs[c + 2] - g.segs[c], dy = g.segs[c + 3] - g.segs[c + 1], u = Math.max(0, Math.min(1, ((px - g.segs[c]) * dx + (py - g.segs[c + 1]) * dy) / (dx * dx + dy * dy || 1)));
          var d = Math.hypot(px - g.segs[c] - u * dx, py - g.segs[c + 1] - u * dy); if (d < best) { best = d; bw = g.width[m]; }
        }
        all += L / n; if (best <= reach && bw >= 3 && bw * feetPerUnit * 12 >= 3.5) { on += L / n; wsum += bw * L / n; }
      }
    }
    return all && on > 0.5 * all ? { widthIn: Math.round(wsum / on * feetPerUnit * 12 * 10) / 10, share: Math.round(on / all * 100) / 100 } : null;
  }

  /* ---------- what a room from linework keeps with it ---------- */

  /**
   * The record kept on a room made from linework, so the app can draw where it stopped and refill it later.
   * was: { opened: [bars left open], absorbed: true when its strips were taken in }.
   * at: each closing as a bar [x0, y0, x1, y1] across the opening. strips: boxes left out. taken: boxes taken in.
   */
  function roomRecord(seed, vr, was) {
    var r2 = function (v) { return Math.round(v * 100) / 100; }, bar = function (c) { return [r2(c.from[0]), r2(c.from[1]), r2(c.to[0]), r2(c.to[1])]; };
    var took = !!(was && was.absorbed), boxes = vr.pockets.map(function (k) { return k.box.map(r2); });
    return { seed: [seed[0], seed[1]], closed: vr.closedAt.length, pockets: took ? 0 : vr.pockets.length, pocketArea: took ? 0 : vr.pockets.reduce(function (t, k) { return t + k.area; }, 0),
      at: vr.closedAt.map(bar), strips: took ? [] : boxes, taken: took ? boxes : [],
      opened: (was && was.opened) || [], absorbed: took && boxes.length > 0 };
  }
  /** The same in words, for the line that says how a measurement was made. */
  function roomWords(vr, took) {
    return (vr.closedAt.length ? ', closed at ' + vr.closedAt.length + ' opening' + (vr.closedAt.length === 1 ? '' : 's') + ' with no door' : '') +
      (vr.pockets.length && !took ? ', ' + vr.pockets.length + ' shallow strip' + (vr.pockets.length === 1 ? '' : 's') + ' beside it left out' : '');
  }
  /**
   * A room at a point with the estimator's two choices applied: leave its doorway closings open, take in the
   * strips beside it. One choice does not undo the other. Returns { room, first, record, how } or { error }.
   * how is the wording of the choices made and of what the room still stopped at.
   */
  function roomWith(prep, x, y, choice) {
    choice = choice || {};
    var first = roomAt(prep, x, y);
    if (first.status !== 'ok') return { error: first.reason, status: first.status };
    var r = first, bars = [];
    if (choice.open || choice.absorb) {
      var o = {};
      if (choice.open) { o.open = first.closedAt.map(function (c) { return c.index; }); bars = first.closedAt.map(function (c) { return [c.from[0], c.from[1], c.to[0], c.to[1]].map(function (v) { return Math.round(v * 100) / 100; }); }); }
      if (choice.absorb) o.absorb = true;
      r = roomAt(prep, x, y, o);
      if (r.status !== 'ok') return { error: choice.open ? 'With those openings left open the walls no longer close, so the room was left as it was.' : r.reason, status: r.status };
    }
    var record = roomRecord([x, y], r, { opened: bars, absorbed: !!choice.absorb });
    return { room: r, first: first, record: record, how: (bars.length ? ', openings left open' : '') + (record.absorbed ? ', strips beside it taken in' : '') + roomWords(r, !!choice.absorb) };
  }

  return {
    F_CURVE: F_CURVE, F_FILL: F_FILL, F_DASH: F_DASH, F_SEAL: F_SEAL, F_SWING: F_SWING, F_PALE: F_PALE, M_HATCH: M_HATCH,
    geom: geom, fromList: fromList, concat: concat, readPaths: readPaths, classifyHatch: classifyHatch, dimensionLines: dimensionLines, throughLines: throughLines, boxedTags: boxedTags, tagBoxes: tagBoxes, markChordArcs: markChordArcs, lightPen: lightPen, findOpenings: findOpenings,
    prepare: prepare, flood: flood, contour: contour, simplifyRing: simplifyRing, ringArea: ringArea, roomAt: roomAt, roomAround: roomAround, partedInto: partedInto, sweepText: sweepText, joinedRuns: joinedRuns, curveRuns: curveRuns, thickWalls: thickWalls, roomRecord: roomRecord, roomWords: roomWords, roomWith: roomWith, roomForLabel: roomForLabel, roomForTag: roomForTag, labelEvidence: labelEvidence, sharedWall: sharedWall, nextDoor: nextDoor, sameSizeWarning: sameSizeWarning,
    fingerprint: fingerprint, sweep: sweep, pointGrid: pointGrid, segGrid: segGrid
  };
});
