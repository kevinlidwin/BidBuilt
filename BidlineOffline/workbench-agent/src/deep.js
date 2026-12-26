/* Takeoff Workbench: deep flooring and outline editing.
 * Tile laid out piece by piece in a room, stairs read off a flight and its note, a shower or tub surround from its
 * sizes, a line that parts one outline in two, and two outlines that face each other across a wall joined into one.
 * Pure functions with no DOM access. Lengths are feet unless a name ends in In (inches). Rings are [[x, y], ...],
 * not closed, in any one unit. Written for this program from how the trade figures these things.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.TKDeep = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function signed(p) { var a = 0; for (var i = 0; i < p.length; i++) { var q = p[(i + 1) % p.length]; a += p[i][0] * q[1] - q[0] * p[i][1]; } return a / 2; }
  function areaOf(p) { return p.length < 3 ? 0 : Math.abs(signed(p)); }
  function ccw(p) { return signed(p) >= 0 ? p.slice() : p.slice().reverse(); }
  function boxOf(p) { var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity; p.forEach(function (q) { if (q[0] < x0) x0 = q[0]; if (q[0] > x1) x1 = q[0]; if (q[1] < y0) y0 = q[1]; if (q[1] > y1) y1 = q[1]; }); return [x0, y0, x1, y1]; }
  function turn(p, o, a) { var c = Math.cos(a), s = Math.sin(a), x = p[0] - o[0], y = p[1] - o[1]; return [o[0] + x * c - y * s, o[1] + x * s + y * c]; }

  /** The part of a ring inside an upright rectangle. A ring that is not convex can come back with edges that run
   *  along the rectangle's side and back; they enclose nothing, so the area and the extent are still right. */
  function clipBox(ring, x0, y0, x1, y1) {
    var out = ring, pass = [[0, x0, 1], [0, x1, -1], [1, y0, 1], [1, y1, -1]];
    for (var k = 0; k < 4 && out.length >= 3; k++) {
      var ax = pass[k][0], lim = pass[k][1], sg = pass[k][2], nxt = [];
      for (var i = 0; i < out.length; i++) {
        var a = out[i], b = out[(i + 1) % out.length], da = (a[ax] - lim) * sg, db = (b[ax] - lim) * sg;
        if (da >= 0) nxt.push(a);
        if ((da > 0 && db < 0) || (da < 0 && db > 0)) { var t = da / (da - db); nxt.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]); }
      }
      out = nxt;
    }
    return out.length >= 3 ? out : [];
  }

  /** A ring cut into triangles (ears taken one at a time). Clipping a triangle is exact, where clipping a room with a
   *  notch in one go leaves stray edges along the cutter that spoil the measured size of a piece. */
  function triangulate(ring) {
    var P = ccw(ring).filter(function (p, i, r) { var q = r[(i + 1) % r.length]; return Math.hypot(p[0] - q[0], p[1] - q[1]) > 1e-12; }), out = [], guard = 0;
    var cross = function (a, b, c) { return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]); };
    while (P.length > 3 && guard++ < 100000) {
      var n = P.length, done = false, flat = -1, least = Infinity;
      for (var i = 0; i < n && !done; i++) {
        var a = P[(i + n - 1) % n], b = P[i], c = P[(i + 1) % n], cr = cross(a, b, c);
        if (Math.abs(cr) < least) { least = Math.abs(cr); flat = i; }
        if (cr <= 1e-12) continue;
        var clear = true;
        for (var k = 0; k < n && clear; k++) { var q = P[k]; if (q === a || q === b || q === c) continue; if (cross(a, b, q) >= -1e-12 && cross(b, c, q) >= -1e-12 && cross(c, a, q) >= -1e-12) clear = false; }
        if (clear) { out.push([a, b, c]); P.splice(i, 1); done = true; }
      }
      if (!done) P.splice(flat, 1);                 // nothing to take: drop the flattest corner and go on
    }
    if (P.length === 3 && Math.abs(cross(P[0], P[1], P[2])) > 1e-12) out.push([P[0], P[1], P[2]]);
    return out.map(function (t) { return { p: t, b: boxOf(t) }; });
  }
  var HONOURS = { grid: 1, brick: 1, third: 1, diagonal: 1 };       // the patterns whose start the balance moves
  var PATTERNS = { grid: 'Straight grid', brick: 'Running bond, half offset', third: 'Running bond, third offset', diagonal: 'Diagonal grid, 45 degrees', herringbone: 'Herringbone', basket: 'Basketweave' };

  /** Every tile position that can touch a box, in the pattern's own upright frame. A position is the tile and half a
   *  joint all round: { x, y, w, h } with w across and h up; up: true when the tile's long side runs up the page. */
  function cells(pattern, pw, pl, ox, oy, bx) {
    var out = [], i, k;
    if (pattern === 'herringbone') {
      // a stair of pairs: one tile lying, one standing at its end; each step moves by the short side both ways, and
      // the next stair sits the long side over and the long side down
      var a = Math.max(pw, pl), b = Math.min(pw, pl), span = (bx[2] - bx[0]) + (bx[3] - bx[1]) + 4 * a;
      var nk = Math.ceil(span / b) + 2, nm = Math.ceil(span / a) + 2, cx = (bx[0] + bx[2]) / 2, cy = (bx[1] + bx[3]) / 2;
      // the stair nearest the box centre, so the search is centred on the room whatever the origin
      var m0 = Math.round(((cx - ox) - (cy - oy)) / (2 * a)), k0 = Math.round(((cx - ox) - m0 * a) / b);
      for (var m = m0 - nm; m <= m0 + nm; m++) for (k = k0 - nk; k <= k0 + nk; k++) {
        var x = ox + k * b + m * a, y = oy + k * b - m * a;
        if (x < bx[2] && x + a > bx[0] && y < bx[3] && y + b > bx[1]) out.push({ x: x, y: y, w: a, h: b, up: false, ci: m, ck: k, cp: 0 });
        var vx = x + a, vy = y + b - a;
        if (vx < bx[2] && vx + b > bx[0] && vy < bx[3] && vy + a > bx[1]) out.push({ x: vx, y: vy, w: b, h: a, up: true, ci: m, ck: k, cp: 1 });
      }
      return out;
    }
    if (pattern === 'basket') {
      // square blocks, each of n tiles side by side, lying and standing turn about
      // a block is n tiles wide, joints included; a tile shorter than that leaves the difference as a wider joint at its ends
      var t = Math.min(pw, pl), Lp = Math.max(pw, pl), nT = Math.max(1, Math.round(Lp / t)), B = nT * t, e = (B - Lp) / 2;
      for (k = Math.floor((bx[1] - oy) / B); k < Math.ceil((bx[3] - oy) / B); k++) for (i = Math.floor((bx[0] - ox) / B); i < Math.ceil((bx[2] - ox) / B); i++) {
        var lying = ((i + k) % 2 + 2) % 2 === 0;
        for (var q = 0; q < nT; q++) out.push(lying ? { x: ox + i * B + e, y: oy + k * B + q * t, w: Lp, h: t, up: false, ci: i, ck: k, cp: q } : { x: ox + i * B + q * t, y: oy + k * B + e, w: t, h: Lp, up: true, ci: i, ck: k, cp: q });
      }
      return out;
    }
    var f = pattern === 'brick' ? 0.5 : pattern === 'third' ? 1 / 3 : 0;
    var r0 = Math.floor((bx[1] - oy) / pl), r1 = Math.ceil((bx[3] - oy) / pl);
    for (k = r0; k < r1; k++) {
      var sh = f ? (((k * f) % 1) + 1) % 1 * pw : 0, c0 = Math.floor((bx[0] - ox - sh) / pw), c1 = Math.ceil((bx[2] - ox - sh) / pw);
      for (i = c0; i < c1; i++) out.push({ x: ox + sh + i * pw, y: oy + k * pl, w: pw, h: pl, up: false, ci: i, ck: k, cp: 0 });
    }
    return out;
  }

  /** Lay one origin out. Returns the pieces; polys only when asked for, since a big room has thousands. */
  function layAt(ring, holes, o, ox, oy, keep) {
    var j = o.jointIn / 12, pw = o.wIn / 12 + j, pl = o.lIn / 12 + j, bx = boxOf(ring), list = cells(o.pattern, pw, pl, ox, oy, bx);
    var full = 0, cuts = [], slivers = 0, small = 0, area = 0, polys = keep ? [] : null, short = Math.min(o.wIn, o.lIn), tris = ring._t || (ring._t = triangulate(ring)), U = o.unit && o.unit.skus && o.unit.w > 0 && o.unit.h > 0 ? o.unit : null, fullBy = {};
    for (var n = 0; n < list.length; n++) {
      var c = list[n], x0 = c.x + j / 2, y0 = c.y + j / 2, x1 = c.x + c.w - j / 2, y1 = c.y + c.h - j / 2, face = (x1 - x0) * (y1 - y0);
      var a = 0, b = null, got = null;
      for (var ti = 0; ti < tris.length; ti++) {
        var tb = tris[ti].b; if (tb[0] >= x1 || tb[2] <= x0 || tb[1] >= y1 || tb[3] <= y0) continue;
        var g = clipBox(tris[ti].p, x0, y0, x1, y1), ga = g.length ? areaOf(g) : 0; if (!(ga > 0)) continue;
        a += ga; var gb = boxOf(g); b = b ? [Math.min(b[0], gb[0]), Math.min(b[1], gb[1]), Math.max(b[2], gb[2]), Math.max(b[3], gb[3])] : gb;
      }
      if (!b) continue;
      if (keep) got = clipBox(ring, x0, y0, x1, y1);
      for (var hI = 0; hI < holes.length; hI++) { var cut = clipBox(holes[hI], x0, y0, x1, y1); if (cut.length) a -= areaOf(cut); }
      if (a <= 0) continue;
      area += a;
      if (a < face * o.crumb) continue;                     // a crumb at a corner is floor, but nobody cuts a piece for it
      // which colour of the repeat this position takes: the repeat is a block of positions, counted from the start
      var sku = U ? U.skus[(((c.ck % U.h) + U.h) % U.h) * U.w + (((c.ci % U.w) + U.w) % U.w)] : undefined;
      if (a >= face * (1 - o.crumb)) { full++; if (U) fullBy[sku] = (fullBy[sku] || 0) + 1; if (keep) polys.push({ p: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], full: true, sku: sku }); continue; }
      // A cut's size is what is left of the tile's face, taken in by half a joint on each side, as OpenTakeoff sizes
      // it; so a strip the tile's full width reads the width less one joint. Whether it is cut across, along or both
      // is told from the untrimmed piece.
      var cutX = b[2] - b[0] < x1 - x0 - 1e-6, cutY = b[3] - b[1] < y1 - y0 - 1e-6;
      var bw = Math.max(0, Math.min(b[2], x1 - j / 2) - Math.max(b[0], x0 + j / 2)) * 12, bh = Math.max(0, Math.min(b[3], y1 - j / 2) - Math.max(b[1], y0 + j / 2)) * 12, wIn = bw, lIn = bh, across = cutX, along = cutY;
      if (o.pattern === 'herringbone' || o.pattern === 'basket') { var lg = c.up ? bh : bw, st = c.up ? bw : bh, cLg = c.up ? cutY : cutX, cSt = c.up ? cutX : cutY; if (o.wIn <= o.lIn) { wIn = st; lIn = lg; across = cSt; along = cLg; } else { wIn = lg; lIn = st; across = cLg; along = cSt; } }
      wIn = Math.min(wIn, o.wIn); lIn = Math.min(lIn, o.lIn);
      var shaped = a < (b[2] - b[0]) * (b[3] - b[1]) * 0.98, least = Math.min(across ? wIn : 1e9, along ? lIn : 1e9, Math.max(wIn, lIn));
      if (least < o.sliverIn) slivers++; else if (wIn < o.wIn / 2 || lIn < o.lIn / 2) small++;
      cuts.push({ wIn: wIn, lIn: lIn, shaped: shaped, sf: a, across: across, along: along, sku: sku, q: [x0, y0, x1, y1] });
      if (keep) polys.push({ p: got, full: false, sku: sku });
    }
    return { full: full, cuts: cuts, slivers: slivers, small: small, sf: area, polys: polys, fullBy: U ? fullBy : null };
  }

  /**
   * Tile laid out in a room, piece by piece.
   *   ring, holes: the room and what is cut out of it, in feet
   *   o: wIn, lIn (the tile's face; with herringbone the longer is the length), jointIn, pattern (a key of PATTERNS),
   *      angle (degrees the whole layout is turned; for the diagonal a turn replaces its 45), origin ([x, y] where a joint crossing sits; without it the
   *      layout is balanced), sliverIn (a cut narrower than this is a sliver, 2), unit (a repeat of colours or products of the one size:
   *      { w, h, skus } as parseRepeat gives it; the result then has bySku, each with its whole count and its cuts), crumb (a piece smaller than this share of a tile is
   *      floor but not a cut; 0, the default, counts every piece however thin), balance ('slivers' for the older aim), polys (true to get every piece's outline)
   * Returns { full, cut, slivers, small, sf, cuts: [{ wIn, lIn, shaped, sf }], origin, start, pieces }.
   * Balanced, for the grid, the running bonds and the diagonal, is the search described where it is made below. For
   * herringbone and basketweave, and for balance 'slivers', it means: of a joint on the room's centre, a tile on the centre (each way), and a full tile in the corner,
   * the start with the fewest slivers, then the fewest cuts under half the tile in their own direction, then the fewest cuts. If the best of
   * those still has a sliver or a small cut, 143 more starts a twelfth of a tile apart are tried (search: false skips it).
   */
  function layTiles(ring, holes, o) {
    o = Object.assign({ jointIn: 0.125, pattern: 'grid', angle: 0, sliverIn: 2, crumb: 0 }, o || {});
    if (!(o.crumb > 1e-7)) o.crumb = 1e-7;                              // every piece counts, however thin; the floor is only there for rounding
    if (!(o.wIn > 0 && o.lIn > 0)) return { error: 'The tile needs a width and a length.' };
    if (!PATTERNS[o.pattern]) return { error: 'There is no pattern called ' + o.pattern + '.' };
    if (!ring || ring.length < 3 || areaOf(ring) <= 0) return { error: 'The room has no area.' };
    if (!(o.jointIn >= 0)) o.jointIn = 0;
    if (o.origin === 'corner') o.origin = ring[0];                    // a full tile at the room's first corner
    if (o.pattern === 'basket') { var lgP = Math.max(o.wIn, o.lIn) + o.jointIn, stP = Math.min(o.wIn, o.lIn) + o.jointIn, nB = Math.round(lgP / stP); if (nB < 2 || Math.abs(lgP - nB * stP) > 0.1 * stP) return { error: 'Basketweave needs a tile whose length is two, three or more of its widths, joint included.' }; }
    var b0 = boxOf(ring), pivot = [(b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2], ang = (o.pattern === 'diagonal' ? (+o.angle || 45) : (+o.angle || 0)) * Math.PI / 180;      // a diagonal is the grid at 45 degrees unless a turn is given, which then replaces the 45
    var R = ang ? ring.map(function (p) { return turn(p, pivot, -ang); }) : ring.slice(), H = (holes || []).map(function (h) { return ang ? h.map(function (p) { return turn(p, pivot, -ang); }) : h; });
    var bx = boxOf(R), j = o.jointIn / 12, pw = o.wIn / 12 + j, pl = o.lIn / 12 + j, cx = (bx[0] + bx[2]) / 2, cy = (bx[1] + bx[3]) / 2;
    if ((bx[2] - bx[0]) * (bx[3] - bx[1]) / (pw * pl) > 400000) return { error: 'That is more than 400,000 tiles in one room. Check the tile size and the scale.' };
    var best = null, start = '', better = function (r, b) { return r.slivers < b.slivers || (r.slivers === b.slivers && (r.small < b.small || (r.small === b.small && r.cuts.length < b.cuts.length))); };
    if (o.origin) { var og = ang ? turn(o.origin, pivot, -ang) : o.origin; best = layAt(R, H, o, og[0], og[1], !!o.polys); best.o = og; start = 'where you set it'; }
    else if (HONOURS[o.pattern] && o.balance !== 'slivers') {
      // The balanced start as OpenTakeoff finds it. Tried, each way: the sheet's own zero, a joint on every corner
      // of the room, and the start that splits the leftover evenly between the two walls. The best has the fewest
      // cuts under half a tile in their own direction; among those, the one whose cuts against opposite walls are
      // most alike. The first found wins a tie.
      var rb = boxOf(ring), modp = function (v, q) { var m = v % q; return m < 0 ? m + q : m; };
      var uniq = function (vals) { var seen = {}, out = []; vals.forEach(function (v) { var k = v.toFixed(9); if (!seen[k]) { seen[k] = 1; out.push(v); } }); return out; };
      var mid = function (mn, mx, q) { var span = mx - mn; if (!(span > 0)) return 0; var n = Math.ceil(span / q - 1e-9); return modp(mn - (n * q - span) / 2, q); };
      var xs = uniq([0].concat(ring.map(function (q) { return modp(q[0], pw); }), [mid(rb[0], rb[2], pw)])), ys = uniq([0].concat(ring.map(function (q) { return modp(q[1], pl); }), [mid(rb[1], rb[3], pl)]));
      xs.forEach(function (ox) { ys.forEach(function (oy) {
        var og = ang ? turn([ox, oy], pivot, -ang) : [ox, oy], r = layAt(R, H, o, og[0], og[1], false), half = 0, lo = [0, 0], hi = [0, 0];
        r.cuts.forEach(function (c) {
          if ((c.wIn > 0.1 && c.wIn < 0.5 * o.wIn) || (c.lIn > 0.1 && c.lIn < 0.5 * o.lIn)) half++;
          var w2 = (c.q[2] - c.q[0]) / 2, h2 = (c.q[3] - c.q[1]) / 2, ctr = [(c.q[0] + c.q[2]) / 2, (c.q[1] + c.q[3]) / 2]; if (ang) ctr = turn(ctr, pivot, ang);
          if (Math.abs(ctr[0] - w2 - rb[0]) < 1e-3) lo[0] += c.wIn; if (Math.abs(ctr[0] + w2 - rb[2]) < 1e-3) hi[0] += c.wIn;
          if (Math.abs(ctr[1] - h2 - rb[1]) < 1e-3) lo[1] += c.lIn; if (Math.abs(ctr[1] + h2 - rb[3]) < 1e-3) hi[1] += c.lIn;
        });
        r.score = half * 1000 + Math.abs(lo[0] - hi[0]) + Math.abs(lo[1] - hi[1]); r.half = half; r.o = og;
        if (!best || r.score < best.score) best = r;
      }); });
      start = 'the fewest cuts under half a tile (' + best.half + '), then the cuts at opposite walls evened';
      if (o.polys) { var ob = best.o, hb = best.half; best = layAt(R, H, o, ob[0], ob[1], true); best.o = ob; best.half = hb; }
    }
    else if (o.balance !== 'slivers') {
      // herringbone and basketweave: OpenTakeoff does not move the start for these, so it stays at the sheet's zero
      var z0 = ang ? turn([0, 0], pivot, -ang) : [0, 0]; best = layAt(R, H, o, z0[0], z0[1], !!o.polys); best.o = z0; start = 'the sheet\'s zero: the start is not moved for this pattern';
    }
    else {
      var tries = [[cx, cy, 'a joint on the centre both ways'], [cx + pw / 2, cy, 'a tile on the centre across, a joint on the centre up'], [cx, cy + pl / 2, 'a joint on the centre across, a tile on the centre up'],
        [cx + pw / 2, cy + pl / 2, 'a tile on the centre both ways'], [bx[0] - j / 2, bx[1] - j / 2, 'a full tile in the corner']];
      tries.forEach(function (t) {
        var r = layAt(R, H, o, t[0], t[1], false); r.o = [t[0], t[1]];
        if (!best || better(r, best)) { best = r; start = t[2]; }
      });
      // then every start on a grid over one tile, kept only when it is strictly better than the named ones
      if (o.search !== false && (best.slivers || best.small)) {
        var per = o.pattern === 'herringbone' || o.pattern === 'basket' ? Math.max(pw, pl) : 0, sx = per || pw, sy = per || pl;
        var G = (bx[2] - bx[0]) * (bx[3] - bx[1]) / (pw * pl) > 3000 ? 6 : 12;        // a twelfth of a tile apart, a sixth in a very large room
        for (var gi = 0; gi < G && (best.slivers || best.small); gi++) for (var gk = 0; gk < G; gk++) {
          if (!gi && !gk) continue;
          var r2 = layAt(R, H, o, cx + gi * sx / G, cy + gk * sy / G, false); r2.o = [cx + gi * sx / G, cy + gk * sy / G];
          if (better(r2, best)) { best = r2; start = 'a searched start, ' + Math.round(gi * sx * 120 / G) / 10 + ' in. across and ' + Math.round(gk * sy * 120 / G) / 10 + ' in. up from a centred joint'; }
        }
      }
      if (o.polys) { var oo = best.o; best = layAt(R, H, o, oo[0], oo[1], true); best.o = oo; }
    }
    var pieces = best.polys ? best.polys.map(function (q) { return { full: q.full, sku: q.sku, p: ang ? q.p.map(function (p) { return turn(p, pivot, ang); }) : q.p }; }) : null;
    var bySku = null;
    if (best.fullBy) { bySku = {}; o.unit.skus.forEach(function (n) { bySku[n] = bySku[n] || { full: best.fullBy[n] || 0, cuts: [] }; }); best.cuts.forEach(function (c) { if (bySku[c.sku]) bySku[c.sku].cuts.push(c); }); }
    return { bySku: bySku, full: best.full, cut: best.cuts.length, slivers: best.slivers, small: best.small, sf: best.sf, cuts: best.cuts, origin: ang ? turn(best.o, pivot, ang) : best.o, start: start, pieces: pieces };
  }

  /** A repeat typed as rows of names: "A B / B A" is a checkerboard, "A A B" one accent in three along a row. */
  function parseRepeat(text) {
    var rows = String(text || '').split('/').map(function (r) { return r.trim().split(/[\s,]+/).filter(Boolean); }).filter(function (r) { return r.length; });
    if (!rows.length) return null;
    if (rows.some(function (r) { return r.length !== rows[0].length; })) return { error: 'Every row of the repeat needs the same number of names.' };
    if (rows.length * rows[0].length > 144) return { error: 'The repeat is too large: 144 positions at most.' };
    // the first row typed is the top row; positions count upward from the start, so the rows are turned over
    return { w: rows[0].length, h: rows.length, skus: [].concat.apply([], rows.slice().reverse()) };
  }
  /**
   * Markups already drawn on a PDF, as measurements. annots: a page's annotations as pdf.js gives them; conv: (x, y)
   * in the PDF's own units to sheet coordinates. A polygon or a rectangle is an area, a polyline or a line a length.
   * The markup's own text names the item it lands on.
   */
  function markupShapes(annots, conv) {
    var out = [];
    (annots || []).forEach(function (a) {
      var t = String(a.subtype || '').toLowerCase(), pts = null, kind = '';
      var vs = a.vertices && a.vertices.length ? (typeof a.vertices[0] === 'number' ? a.vertices.reduce(function (r, v, i) { if (i % 2) r[r.length - 1].push(v); else r.push([v]); return r; }, []) : a.vertices.map(function (v) { return [v.x, v.y]; })) : null;
      if (t === 'polygon' && vs && vs.length >= 3) { pts = vs; kind = 'area'; }
      else if (t === 'polyline' && vs && vs.length >= 2) { pts = vs; kind = 'linear'; }
      else if (t === 'line' && a.lineCoordinates && a.lineCoordinates.length === 4) { pts = [[a.lineCoordinates[0], a.lineCoordinates[1]], [a.lineCoordinates[2], a.lineCoordinates[3]]]; kind = 'linear'; }
      else if (t === 'square' && a.rect && a.rect.length === 4) { pts = [[a.rect[0], a.rect[1]], [a.rect[2], a.rect[1]], [a.rect[2], a.rect[3]], [a.rect[0], a.rect[3]]]; kind = 'area'; }
      if (!pts) return;
      var label = String((a.contentsObj && a.contentsObj.str) || a.contents || '').replace(/\s+/g, ' ').trim().slice(0, 40);
      out.push({ kind: kind, pts: pts.map(function (p) { return conv(p[0], p[1]); }), label: label });
    });
    return out;
  }
  /** Tile that is awkward to handle and cut: a side of 24 in. or more, or both sides 15 in. or more. */
  function largeFormat(wIn, lIn) { return Math.min(wIn, lIn) >= 15 || Math.max(wIn, lIn) >= 24; }
  /**
   * What to buy for a layout. o: wIn, lIn, perBox, wastePct, kerfIn (1/8), pattern, bump (extra share for large
   * format, such as 0.15; added before the waste and rounded up first), atticPct (spare kept for repairs, a share of
   * the same figure, added with the waste), and reuse:
   *   false or 'none'  every cut comes from a new tile
   *   true or 'once'   the offcut of a straight cut across a whole tile serves one more straight cut the same way,
   *                    so the second piece still has a factory edge to set against the joint
   *   'all'            offcuts are used for as long as a piece fits: straight cuts, largest first, each from the
   *                    smallest offcut that holds it in the same direction with room for the saw; what is left of an
   *                    offcut is two strips, and a strip under 2 in. is scrap. A piece cut on two sides, a shaped
   *                    piece, and any piece of a diagonal, herringbone or basketweave layout takes a whole tile.
   */
  function orderTiles(lay, o) {
    o = Object.assign({ perBox: 0, wastePct: 0, atticPct: 0, reuse: true, kerfIn: 0.125 }, o || {});
    var eps = 0.06, pool = [], fresh = 0, reused = 0, mode = o.reuse === 'all' ? 'all' : o.reuse === false || o.reuse === 'none' ? 'none' : 'once';
    var list = lay.cuts.slice().sort(function (a, b) { return b.wIn * b.lIn - a.wIn * a.lIn || b.wIn - a.wIn || b.lIn - a.lIn; });
    if (mode === 'all') {
      var turned = o.pattern === 'diagonal' || o.pattern === 'herringbone' || o.pattern === 'basket', k = o.kerfIn;
      var fits = function (r, c) { var dw = r.w - c.wIn, dl = r.l - c.lIn; return (Math.abs(dw) < 1e-6 || dw >= k - 1e-9) && (Math.abs(dl) < 1e-6 || dl >= k - 1e-9); };
      var keep = function (r) { if (Math.min(r.w, r.l) + 1e-6 >= 2) pool.push(r); };
      var split = function (r, c) { if (r.w - c.wIn > 1e-6) keep({ w: r.w - c.wIn - k, l: r.l }); if (r.l - c.lIn > 1e-6) keep({ w: c.wIn, l: r.l - c.lIn - k }); };
      list.forEach(function (c) {
        var wide = c.across !== undefined ? c.across : c.wIn < o.wIn - 1e-6, long = c.along !== undefined ? c.along : c.lIn < o.lIn - 1e-6;
        if (turned || c.shaped || (wide && long)) { fresh++; return; }
        var pick = -1; for (var i = 0; i < pool.length; i++) if (fits(pool[i], c) && (pick < 0 || pool[i].w * pool[i].l < pool[pick].w * pool[pick].l - 1e-9)) pick = i;
        if (pick >= 0) { var r = pool.splice(pick, 1)[0]; reused++; split(r, c); } else { fresh++; split({ w: o.wIn, l: o.lIn }, c); }
      });
    } else list.forEach(function (c) {
      var cw = c.across !== undefined ? c.across : c.wIn < o.wIn - eps, cl = c.along !== undefined ? c.along : c.lIn < o.lIn - eps, wide = cw && !cl, long = cl && !cw, straight = !c.shaped && (wide || long);
      if (mode === 'once' && straight) {
        var need = wide ? c.wIn : c.lIn, pick = -1;
        for (var i = 0; i < pool.length; i++) if (pool[i].wide === wide && pool[i].left >= need - eps && (pick < 0 || pool[i].left < pool[pick].left)) pick = i;
        if (pick >= 0) { pool.splice(pick, 1); reused++; return; }
      }
      fresh++;
      if (straight) { var left = (wide ? o.wIn - c.wIn : o.lIn - c.lIn) - o.kerfIn; if (left >= 1) pool.push({ wide: wide, left: left }); }
    });
    var tiles = lay.full + fresh, figured = o.bump > 0 ? Math.ceil(tiles * (1 + o.bump) - 1e-9) : tiles, buy = Math.ceil(figured * (1 + (+o.wastePct || 0) / 100) + figured * (+o.atticPct || 0) / 100 - 1e-9), boxes = o.perBox > 0 ? Math.ceil(buy / o.perBox) : 0;
    return { tiles: tiles, fromOffcuts: reused, everyCutFresh: lay.full + lay.cuts.length, figured: figured, buy: buy, boxes: boxes, boughtSF: (boxes && o.perBox > 0 ? boxes * o.perBox : buy) * o.wIn * o.lIn / 144 };
  }
  /** Grout in pounds a square foot of tile by the formula grout makers print on their coverage charts: joint length a square foot, times the joint's width and depth, times 8.33. Sizes in inches. */
  function groutChart(lIn, wIn, thickIn, jointIn) { return lIn > 0 && wIn > 0 && thickIn > 0 && jointIn > 0 ? (lIn + wIn) / (lIn * wIn) * thickIn * jointIn * 8.33 : 0; }

  /** Cuts gathered into rows a cutter can work from: the same size to the nearest eighth is one row. square: the tile is square.
   *  per: steps to the inch when not eighths (25.4 rounds to the millimetre). */
  function cutSheet(cuts, square, per) {
    var by = {}, r8 = function (v) { return Math.round(v * (per || 8)) / (per || 8); };
    cuts.forEach(function (c) { var w = r8(c.wIn), l = r8(c.lIn); if (square && w > l) { var t = w; w = l; l = t; }          // a square tile cut 6 x 12 is the same piece as one cut 12 x 6
      var k = w + 'x' + l + (c.shaped ? 's' : ''); (by[k] = by[k] || { wIn: w, lIn: l, shaped: !!c.shaped, count: 0 }).count++; });
    return Object.keys(by).map(function (k) { return by[k]; }).sort(function (a, b) { return b.count - a.count || b.wIn * b.lIn - a.wIn * a.lIn; });
  }

  /** A ring moved in by d all round, corners kept sharp. null when the room is too narrow for it somewhere. */
  function insetRing(ring, d) {
    var R = ccw(ring), n = R.length, out = [];
    for (var i = 0; i < n; i++) {
      var a = R[(i + n - 1) % n], b = R[i], c = R[(i + 1) % n], l1 = Math.hypot(b[0] - a[0], b[1] - a[1]), l2 = Math.hypot(c[0] - b[0], c[1] - b[1]); if (!(l1 > 0 && l2 > 0)) return null;
      var n1 = [-(b[1] - a[1]) / l1, (b[0] - a[0]) / l1], n2 = [-(c[1] - b[1]) / l2, (c[0] - b[0]) / l2], den = 1 + n1[0] * n2[0] + n1[1] * n2[1];
      if (den < 1e-6) return null;                                   // a spike that turns straight back
      out.push([b[0] + (n1[0] + n2[0]) * d / den, b[1] + (n1[1] + n2[1]) * d / den]);
    }
    if (out.length < 3 || signed(out) <= 0) return null;
    // every edge must still run the way it did: an edge that has flipped means the border swallowed that part of the room
    for (var k = 0; k < n; k++) { var p = R[k], q = R[(k + 1) % n], u = out[k], v = out[(k + 1) % n]; if ((q[0] - p[0]) * (v[0] - u[0]) + (q[1] - p[1]) * (v[1] - u[1]) <= 0) return null; }
    return out;
  }
  /**
   * A border course round the inside of a room. o: widthIn (across the border), lenIn (a border tile's length along
   * it), jointIn. The field is what is left inside the border and its joint. Pieces are counted wall by wall along the
   * border's centre line, each wall rounded up, so every wall ends in its own cut.
   */
  function borderCourse(ring, o) {
    if (!(o.widthIn > 0 && o.lenIn > 0)) return { error: 'A border needs its width and its tile length.' };
    var j = (o.jointIn >= 0 ? o.jointIn : 0) / 12, w = o.widthIn / 12, d = o.offsetIn > 0 ? o.offsetIn / 12 : 0;
    var outer = d ? insetRing(ring, d) : ring, field = insetRing(ring, d + w + j), mid = insetRing(ring, d + w / 2), inner = insetRing(ring, d + w);
    if (!outer || !field || !mid || !inner) return { error: 'The border is too wide, or set too far in, for this room somewhere. Part the room or bring the border out.' };
    var lf = 0, pieces = 0;
    mid.forEach(function (p, i) { var q = mid[(i + 1) % mid.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]); lf += L; pieces += Math.ceil(L * 12 / (o.lenIn + j * 12) - 1e-9); });
    // offsetIn sets the border in from the wall as a band: field tile then runs both outside it (outer) and inside it (field)
    return { field: field, outer: d ? outer : null, lf: lf, pieces: pieces, corners: mid.length, sf: areaOf(outer) - areaOf(inner) };
  }
  /**
   * A room with a border laid out whole: the border course, then the field tile inside it and, when the border is set
   * in from the wall, outside it too, all on one start so the joints line up through the band. t: layTiles' settings
   * plus borderIn, borderLenIn, borderOffsetIn. Returns layTiles' result with border: the course.
   */
  function layWithBorder(ring, holes, t) {
    if (!(t.borderIn > 0)) return layTiles(ring, holes, t);
    var bc = borderCourse(ring, { widthIn: t.borderIn, lenIn: t.borderLenIn > 0 ? t.borderLenIn : t.lIn, jointIn: t.jointIn, offsetIn: t.borderOffsetIn }); if (bc.error) return bc;
    var inside = function (hh, r) { var x = hh[0][0], y = hh[0][1], c = false; for (var i = 0, k = r.length - 1; i < r.length; k = i++) if ((r[i][1] > y) !== (r[k][1] > y) && x < (r[k][0] - r[i][0]) * (y - r[i][1]) / (r[k][1] - r[i][1]) + r[i][0]) c = !c; return c; };
    // from a corner, a border at the wall starts the field at the field's corner; a band set in starts it at the room's, where the outer tile meets the wall
    var a = layTiles(bc.field, (holes || []).filter(function (hh) { return inside(hh, bc.field); }), t.origin === 'corner' && bc.outer ? Object.assign({}, t, { origin: ring[0] }) : t); if (a.error) return a;
    if (bc.outer) {
      var b = layTiles(ring, (holes || []).filter(function (hh) { return !inside(hh, bc.outer); }).concat([bc.outer]), Object.assign({}, t, { origin: a.origin })); if (b.error) return b;
      a.full += b.full; a.cut += b.cut; a.slivers += b.slivers; a.small += b.small; a.sf += b.sf; a.cuts = a.cuts.concat(b.cuts); if (a.pieces && b.pieces) a.pieces = a.pieces.concat(b.pieces);
    }
    a.border = bc; return a;
  }

  /* ---------- stairs ---------- */
  function inches(s) {
    s = String(s).replace(/["”″]|in\.?$/gi, '').trim();
    var m = /^(\d+)[\s-]+(\d+)\s*\/\s*(\d+)$/.exec(s); if (m) return +m[1] + (+m[2]) / (+m[3]);
    m = /^(\d+)\s*\/\s*(\d+)$/.exec(s); if (m) return (+m[1]) / (+m[2]);
    return isFinite(+s) ? +s : NaN;
  }
  /** A stair note as drawn on a plan: "19T @ 11" = 17'-5"  20R @ 6.85"", "18 RISERS @ 7 1/8", "17 TREADS AT 11". */
  function parseStairNote(text) {
    var t = String(text || ''), out = {}, num = '(\\d+(?:\\.\\d+)?(?:[\\s-]+\\d+\\s*/\\s*\\d+)?|\\d+\\s*/\\s*\\d+)';
    var mt = new RegExp('(\\d+)\\s*(?:T\\b|TR\\b|TREADS?)\\s*(?:@|AT|EQ\\.?\\s*@)\\s*' + num, 'i').exec(t), mr = new RegExp('(\\d+)\\s*(?:R\\b|RISERS?)\\s*(?:@|AT|EQ\\.?\\s*@)\\s*' + num, 'i').exec(t);
    if (mt) { out.treads = +mt[1]; out.treadIn = inches(mt[2]); }
    if (mr) { out.risers = +mr[1]; out.riserIn = inches(mr[2]); }
    if (out.treads && !out.risers) out.risers = out.treads + 1;
    if (out.risers && !out.treads) out.treads = out.risers - 1;
    return out.treads || out.risers ? out : null;
  }
  /** The smallest upright-or-turned rectangle round a drawn flight: its short side is the clear width, its long side the run. */
  function flightRect(pts) {
    var best = null;
    for (var i = 0; i < pts.length; i++) {
      var a = pts[i], b = pts[(i + 1) % pts.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]); if (!(L > 0)) continue;
      var ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
      pts.forEach(function (p) { var u = p[0] * ux + p[1] * uy, v = -p[0] * uy + p[1] * ux; if (u < u0) u0 = u; if (u > u1) u1 = u; if (v < v0) v0 = v; if (v > v1) v1 = v; });
      var w = u1 - u0, h = v1 - v0; if (!best || w * h < best.w * best.h) best = { w: w, h: h };
    }
    return best ? { width: Math.min(best.w, best.h), run: Math.max(best.w, best.h) } : null;
  }
  /**
   * One flight, or several alike. o: treads, risers (treads + 1 when left out: the top riser steps up to the floor
   * above), treadIn, riserIn, widthIn, style ('waterfall' carpet falls straight off the nosing, 'hollywood' carpet is
   * wrapped under it and takes wrapIn more a step, 'hard' is treads and risers as pieces), wrapIn (2), flights (1),
   * stringerSides (0, 1 or 2), landings and landingFt (how many landings in all, and each one's depth; a landing is the
   * stair's width). Nosing runs across the stair, one a tread and one a landing.
   */
  function stairMetrics(o) {
    o = Object.assign({ style: 'waterfall', flights: 1, stringerSides: 0, landings: 0, landingFt: 0 }, o || {});
    var T = Math.round(+o.treads || 0), Rn = Math.round(+o.risers || 0) || (T ? T + 1 : 0), n = Math.max(1, Math.round(+o.flights || 1));
    if (!T && Rn) T = Rn - 1;
    if (!(T > 0 && o.treadIn > 0 && o.riserIn > 0 && o.widthIn > 0)) return { error: 'A stair needs its treads, tread depth, riser height and width.' };
    var wrap = o.style === 'hollywood' ? (o.wrapIn >= 0 ? +o.wrapIn : 2) : 0, runFt = T * o.treadIn / 12, riseFt = Rn * o.riserIn / 12;
    var land = o.landingFt > 0 ? Math.max(0, Math.round(+o.landings || 0)) : 0;        // each landing is the stair's width by landingFt, with a nosing on its leading edge
    var runnerLF = (T * (o.treadIn + wrap) + Rn * o.riserIn) / 12, sides = Math.max(0, Math.min(2, Math.round(+o.stringerSides || 0)));
    return { treads: T * n, risers: Rn * n, flights: n, runFt: runFt, riseFt: riseFt, treadSF: T * o.treadIn * o.widthIn / 144 * n, riserSF: Rn * o.riserIn * o.widthIn / 144 * n,
      nosingLF: (T * n + land) * o.widthIn / 12, runnerLF: runnerLF * n + land * o.landingFt, runnerSF: (runnerLF * n + land * o.landingFt) * o.widthIn / 12, landings: land, landingSF: land * o.landingFt * o.widthIn / 12, stringerLF: sides * Math.hypot(runFt, riseFt) * n,
      // 2 x riser + tread between 24 and 25 in. is the usual comfort rule; outside it the note may have been misread
      ruleIn: 2 * o.riserIn + o.treadIn };
  }

  /* ---------- a shower or tub surround ---------- */
  /**
   * o: backFt, leftFt, rightFt (the two returns; 0 for none), heightFt (tile height above the pan or tub),
   *    base ('pan' tiled floor, 'tub', 'none'), panDepthFt (the deeper return when left out), curbFt (length; 0 none),
   *    curbHIn (4), curbWIn (5), niches, nicheWIn, nicheHIn, nicheDIn (3.5), benchFt (length; 0 none), benchDIn (15),
   *    benchHIn (18), openEnds (ends of the tile that finish in the open, 0 to 2), topOpen (tile stops short of the ceiling)
   * Plain surfaces and edges only: what a brand's kit needs by part number is not worked out here.
   */
  function showerMetrics(o) {
    o = Object.assign({ leftFt: 0, rightFt: 0, base: 'pan', curbFt: 0, curbHIn: 4, curbWIn: 5, niches: 0, nicheWIn: 12, nicheHIn: 24, nicheDIn: 3.5, benchFt: 0, benchDIn: 15, benchHIn: 18, openEnds: 2, topOpen: true }, o || {});
    if (!(o.backFt > 0 && o.heightFt > 0)) return { error: 'A surround needs its back wall length and its tile height.' };
    var run = o.backFt + o.leftFt + o.rightFt, walls = run * o.heightFt, n = Math.max(0, Math.round(+o.niches || 0));
    var nOpen = n * o.nicheWIn * o.nicheHIn / 144, nSides = n * 2 * (o.nicheWIn + o.nicheHIn) * o.nicheDIn / 144, nRim = n * 2 * (o.nicheWIn + o.nicheHIn) / 12;
    var depth = o.panDepthFt > 0 ? o.panDepthFt : Math.max(o.leftFt, o.rightFt), floor = o.base === 'pan' ? o.backFt * depth : 0;
    var curb = o.curbFt > 0 ? o.curbFt * (2 * o.curbHIn + o.curbWIn) / 12 : 0, bench = o.benchFt > 0 ? o.benchFt * (o.benchDIn + o.benchHIn) / 12 : 0;
    var corners = (o.leftFt > 0 ? 1 : 0) + (o.rightFt > 0 ? 1 : 0);
    return { wallTileSF: walls + nSides + bench, floorTileSF: floor, curbTileSF: curb, nicheSF: nOpen + nSides, benchSF: bench,
      waterproofSF: walls + nSides + floor + curb + bench,           // the niche back stands in for the wall it replaces
      seamLF: corners * o.heightFt + (o.base === 'none' ? 0 : run) + (o.curbFt > 0 ? 2 * o.curbFt : 0) + nRim + (o.benchFt > 0 ? 2 * o.benchFt : 0),
      trimLF: Math.max(0, Math.min(2, Math.round(+o.openEnds || 0))) * o.heightFt + (o.topOpen ? run : 0) + nRim + (o.curbFt > 0 ? 2 * o.curbFt : 0),
      drains: o.base === 'pan' ? 1 : 0, insideCorners: corners, wallRunFt: run };
  }

  /** The surround's walls tiled piece by piece: each wall is its own layout, balanced, with the first niche cut out of the back wall.
   *  walls: each wall's name, width and its pieces (when t.polys), for drawing the elevations. */
  function surroundTiles(o, t) {
    var names = ['Back wall', 'Left return', 'Right return'], full = 0, cuts = [], slivers = 0, walls = [];
    [o.backFt, o.leftFt, o.rightFt].forEach(function (w, i) {
      if (!(w > 0)) return;
      var holes = []; if (i === 0 && o.niches > 0 && o.nicheWIn > 0 && o.nicheHIn > 0) { var nw = o.nicheWIn / 12, nh = o.nicheHIn / 12, x = (o.backFt - nw) / 2, y = Math.min(Math.max(0, o.heightFt - nh), 4); holes.push([[x, y], [x + nw, y], [x + nw, y + nh], [x, y + nh]]); }
      var lay = layTiles([[0, 0], [w, 0], [w, o.heightFt], [0, o.heightFt]], holes, t); if (lay.error) { walls.error = lay.error; return; }
      full += lay.full; cuts = cuts.concat(lay.cuts); slivers += lay.slivers;
      walls.push({ name: names[i], wFt: w, hFt: o.heightFt, full: lay.full, cut: lay.cut, slivers: lay.slivers, pieces: lay.pieces, holes: holes });
    });
    if (walls.error) return { error: walls.error };
    var od = orderTiles({ full: full, cuts: cuts }, t);
    return { full: full, cut: cuts.length, slivers: slivers, tiles: od.tiles, buy: od.buy, boxes: od.boxes, walls: walls };
  }
  /**
   * Sheet waterproofing membrane for a surround as a cut plan. The walls take drops hung floor to tile height, each
   * lapping the last; the pan and curb take their area with the same lap allowance. o: the surround, m: rollWIn (39),
   * rollLFt (the roll's length; 0 to skip the roll count), lapIn (2).
   */
  function membranePlan(o, m) {
    m = Object.assign({ rollWIn: 39, rollLFt: 0, lapIn: 2 }, m || {});
    var sm = showerMetrics(o); if (sm.error) return sm;
    var cover = (m.rollWIn - m.lapIn) / 12; if (!(cover > 0)) return { error: 'The lap is as wide as the roll.' };
    var drops = Math.ceil(sm.wallRunFt / cover - 1e-9), dropFt = o.heightFt + m.lapIn / 12, wallLF = drops * dropFt;
    var flat = sm.floorTileSF + sm.curbTileSF + sm.benchSF, flatLF = flat > 0 ? flat * (1 + m.lapIn / m.rollWIn) / (m.rollWIn / 12) : 0, lf = wallLF + flatLF;
    return { drops: drops, dropFt: dropFt, wallLF: wallLF, flatLF: flatLF, lf: lf, sf: lf * m.rollWIn / 12, rolls: m.rollLFt > 0 ? Math.ceil(lf / m.rollLFt - 1e-9) : 0 };
  }

  /* ---------- parting one outline, joining two ---------- */
  /** A straight line from a to b, carried on to the outline both ways, parts the ring in two. It must cross exactly twice. */
  function splitRing(ring, a, b) {
    var hits = [], dx = b[0] - a[0], dy = b[1] - a[1]; if (!(Math.hypot(dx, dy) > 0)) return { error: 'The two points are the same.' };
    for (var i = 0; i < ring.length; i++) {
      var p = ring[i], q = ring[(i + 1) % ring.length], ex = q[0] - p[0], ey = q[1] - p[1], den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-12) continue;
      var s = ((p[0] - a[0]) * ey - (p[1] - a[1]) * ex) / den, t = ((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / den;
      if (t >= 0 && t < 1) hits.push({ i: i, s: s, pt: [a[0] + dx * s, a[1] + dy * s] });
    }
    hits.sort(function (u, v) { return u.s - v.s; });
    // of every crossing of the endless line, the pair that brackets the stretch the estimator drew
    var mid = 0.5, lo = null, hi = null;
    hits.forEach(function (hh) { if (hh.s <= mid) lo = hh; else if (!hi) hi = hh; });
    if (!lo || !hi) return { error: 'The line does not cross the outline. Click one point each side of where it should part.' };
    if (hits.indexOf(hi) - hits.indexOf(lo) !== 1 || hits.indexOf(lo) % 2 !== 0) return { error: 'The line runs along or outside the outline there.' };
    var n = ring.length, one = [lo.pt], two = [hi.pt], k;
    for (k = (lo.i + 1) % n; ; k = (k + 1) % n) { one.push(ring[k]); if (k === hi.i) break; }
    one.push(hi.pt);
    for (k = (hi.i + 1) % n; ; k = (k + 1) % n) { two.push(ring[k]); if (k === lo.i) break; }
    two.push(lo.pt);
    var tidy = function (r) { return r.filter(function (p, i2) { var q = r[(i2 + 1) % r.length]; return Math.hypot(p[0] - q[0], p[1] - q[1]) > 1e-9; }); };
    one = tidy(one); two = tidy(two);
    if (areaOf(one) < 1e-9 || areaOf(two) < 1e-9) return { error: 'That would leave a piece with no area.' };
    return { rings: [one, two] };
  }
  /**
   * Two outlines that share an edge, or face each other across a wall no thicker than gap, become one. They are
   * joined where their two facing edges overlap the longest, and the strip of wall between that overlap is taken in.
   * minOverlap: the least the facing edges must run side by side.
   */
  function mergeRings(r1, r2, gap, minOverlap) {
    var A = ccw(r1), B = ccw(r2), best = null; gap = gap > 0 ? gap : 0; minOverlap = minOverlap > 0 ? minOverlap : 1e-6;
    for (var i = 0; i < A.length; i++) {
      var a0 = A[i], a1 = A[(i + 1) % A.length], L = Math.hypot(a1[0] - a0[0], a1[1] - a0[1]); if (!(L > 0)) continue;
      var ux = (a1[0] - a0[0]) / L, uy = (a1[1] - a0[1]) / L;
      for (var j = 0; j < B.length; j++) {
        var b0 = B[j], b1 = B[(j + 1) % B.length], M = Math.hypot(b1[0] - b0[0], b1[1] - b0[1]); if (!(M > 0)) continue;
        if ((b1[0] - b0[0]) / M * ux + (b1[1] - b0[1]) / M * uy > -0.996) continue;                 // must run the other way, within about 5 degrees
        var s0 = (b1[0] - a0[0]) * ux + (b1[1] - a0[1]) * uy, s1 = (b0[0] - a0[0]) * ux + (b0[1] - a0[1]) * uy;
        var d0 = -(b1[0] - a0[0]) * uy + (b1[1] - a0[1]) * ux, d1 = -(b0[0] - a0[0]) * uy + (b0[1] - a0[1]) * ux;
        // B lies outside A, which is to the right of A's edge: its offset is zero or negative, and no deeper than the gap
        if (Math.max(d0, d1) > gap * 0.05 + 1e-9 || Math.min(d0, d1) < -gap - 1e-9) continue;
        var lo = Math.max(0, s0), hi = Math.min(L, s1); if (hi - lo < minOverlap) continue;
        if (!best || hi - lo > best.len) best = { i: i, j: j, lo: lo, hi: hi, len: hi - lo, ux: ux, uy: uy, a0: a0, b0: b0, b1: b1, s0: s0, s1: s1 };
      }
    }
    if (!best) return { error: 'These two do not share an edge or face each other closely enough to join.' };
    var onB = function (s) { var t = (s - best.s0) / (best.s1 - best.s0); return [best.b1[0] + (best.b0[0] - best.b1[0]) * t, best.b1[1] + (best.b0[1] - best.b1[1]) * t]; };
    var P0 = [best.a0[0] + best.ux * best.lo, best.a0[1] + best.uy * best.lo], P1 = [best.a0[0] + best.ux * best.hi, best.a0[1] + best.uy * best.hi], out = [], k;
    for (k = 0; k <= best.i; k++) out.push(A[k]);
    out.push(P0, onB(best.lo));
    for (k = 1; k <= B.length; k++) out.push(B[(best.j + k) % B.length]);
    out.push(onB(best.hi), P1);
    for (k = best.i + 1; k < A.length; k++) out.push(A[k]);
    var ring = out.filter(function (p, n) { var q = out[(n + 1) % out.length]; return Math.hypot(p[0] - q[0], p[1] - q[1]) > 1e-9; });
    // a point that only repeats a straight run adds nothing
    ring = ring.filter(function (p, n) { var a = ring[(n + ring.length - 1) % ring.length], b = ring[(n + 1) % ring.length]; return Math.abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) > 1e-9 || (p[0] - a[0]) * (b[0] - p[0]) + (p[1] - a[1]) * (b[1] - p[1]) < 0; });
    return { ring: ring, strip: areaOf(ring) - areaOf(A) - areaOf(B), stripRing: [P0, onB(best.lo), onB(best.hi), P1] };
  }

  /* ---------- undo, in the estimator's words ---------- */
  /** What changed between two saved states of a project, as a short phrase for the undo list. */
  function describeChange(before, after) {
    var kinds = { area: ['area', 'areas'], deduct: ['deduct', 'deducts'], linear: ['length', 'lengths'], count: ['count', 'counts'] };
    var name = function (P, id) { var c = (P.conditions || []).filter(function (q) { return q.id === id; })[0]; return c ? c.name : ''; };
    var say = function (list, P) { var k = list[0].kind, same = list.every(function (s) { return s.kind === k; }), it = list.every(function (s) { return s.condId === list[0].condId; }) ? name(P, list[0].condId) : '';
      var w = same && kinds[k] ? kinds[k][list.length === 1 ? 0 : 1] : (list.length === 1 ? 'measurement' : 'measurements'); return (list.length === 1 ? 'a ' : list.length + ' ') + (it ? it + ' ' : '') + w; };
    var bS = {}, aS = {}; (before.shapes || []).forEach(function (s) { bS[s.id] = s; }); (after.shapes || []).forEach(function (s) { aS[s.id] = s; });
    var added = (after.shapes || []).filter(function (s) { return !bS[s.id]; }), gone = (before.shapes || []).filter(function (s) { return !aS[s.id]; });
    var changed = (after.shapes || []).filter(function (s) { return bS[s.id] && JSON.stringify(bS[s.id]) !== JSON.stringify(s); });
    var bC = {}, aC = {}; (before.conditions || []).forEach(function (c) { bC[c.id] = c; }); (after.conditions || []).forEach(function (c) { aC[c.id] = c; });
    var cAdd = (after.conditions || []).filter(function (c) { return !bC[c.id]; }), cGone = (before.conditions || []).filter(function (c) { return !aC[c.id]; });
    var cChg = (after.conditions || []).filter(function (c) { return bC[c.id] && JSON.stringify(bC[c.id]) !== JSON.stringify(c); });
    if (cGone.length && changed.length && changed.every(function (s) { return bS[s.id].condId !== s.condId; })) return 'Merged ' + cGone[0].name + ' into ' + name(after, changed[0].condId);
    if (added.length && gone.length) return added.length === 1 && gone.length === 2 ? 'Joined two areas into one' : added.length === 2 && gone.length === 1 ? 'Parted an area in two' : 'Replaced ' + say(gone, before) + ' with ' + say(added, after);
    if (added.length) return (added.every(function (s) { return !s.approved; }) && added.length > 1 ? 'Added ' : 'Drew ') + say(added, after);
    if (gone.length) return 'Deleted ' + say(gone, before);
    if (changed.length) {
      if (changed.every(function (s) { return !bS[s.id].approved && s.approved; })) return 'Approved ' + say(changed, after);
      if (changed.every(function (s) { return bS[s.id].condId !== s.condId; })) return 'Moved ' + say(changed.map(function (s) { return bS[s.id]; }), before) + ' to ' + name(after, changed[0].condId);
      if (changed.every(function (s) { return JSON.stringify(bS[s.id].pts) !== JSON.stringify(s.pts); })) return 'Reshaped ' + say(changed, after);
      return 'Changed ' + say(changed, after);
    }
    if (cAdd.length) return 'Added the item ' + cAdd[0].name + (cAdd.length > 1 ? ' and ' + (cAdd.length - 1) + ' more' : '');
    if (cGone.length) return 'Deleted the item ' + cGone[0].name;
    if (cChg.length) return 'Changed the item ' + cChg[0].name + (cChg.length > 1 ? ' and ' + (cChg.length - 1) + ' more' : '');
    if (JSON.stringify(before.sheets || {}) !== JSON.stringify(after.sheets || {})) return 'Changed a sheet\'s scale or settings';
    if (JSON.stringify(before.markups || {}) !== JSON.stringify(after.markups || {})) return 'Changed the markups';
    return 'Changed the project';
  }

  return { PATTERNS: PATTERNS, clipBox: clipBox, areaOf: areaOf, triangulate: triangulate, cells: cells, layTiles: layTiles, parseRepeat: parseRepeat, markupShapes: markupShapes, orderTiles: orderTiles, largeFormat: largeFormat, groutChart: groutChart, layWithBorder: layWithBorder, membranePlan: membranePlan, cutSheet: cutSheet, parseStairNote: parseStairNote, flightRect: flightRect, stairMetrics: stairMetrics,
    showerMetrics: showerMetrics, surroundTiles: surroundTiles, insetRing: insetRing, borderCourse: borderCourse, splitRing: splitRing, mergeRings: mergeRings, describeChange: describeChange };
});
