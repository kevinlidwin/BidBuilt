/* The drawing's own lines, for the agent connection: rooms, closings, strips and symbols read from a PDF's strokes
 * (src/vector.js), and plans checked against schedules (src/graph.js). server.js hands every tool it registers
 * through here. Most pass straight through. Four are changed:
 *   measure_room   tries the lines first and falls back to the tool as server.js wrote it
 *   count_symbol   the same
 *   run_checks     runs as written, then adds what the plans and the finish schedule leave open between them
 *   detect_rooms   is replaced by a version that tries each label on the lines first, but only while the tool in
 *                  server.js is still the one this was written against. If it has been changed there, it is left
 *                  exactly as it is and its answer says so.
 * Everything runs inside server.js's own wrapper, so undo, a failed tool leaving nothing behind and the Bidline
 * hand-off work as for any other tool.
 */
const crypto = require('crypto');
const V = require('../src/vector.js'), G = require('../src/graph.js');

module.exports = function linework(z, ctx) {
  /** A sheet's text with each item's rotation, which the stroke reader and the sheet graph both use. */
  async function textsOf(sh) {
    if (sh.lwTexts) return sh.lwTexts;
    const c = ctx();
    try {
      const vp = sh.page.getViewport({ scale: 1 }), tc = await sh.page.getTextContent();
      sh.lwTexts = tc.items.filter((it) => it.str && it.str.trim()).map((it) => { const t = c.pdfjs.Util.transform(vp.transform, it.transform); return { str: it.str, x: t[4], y: t[5], w: it.width, h: Math.hypot(t[2], t[3]), r: Math.atan2(t[1], t[0]) }; });
    } catch (e) { sh.lwTexts = []; }
    if (!sh.lwTexts.length) sh.lwTexts = (sh.texts || []).map((t) => Object.assign({ r: 0 }, t));     // a scanned sheet read by OCR
    return sh.lwTexts;
  }
  /**
   * The sheet's own strokes. Null for a scan or a page with almost no linework. Read again when the set of hidden
   * layers changes: strokes on a hidden layer are left out, so the tools see what the picture shows.
   */
  async function geomOf(sh) {
    const { state, pdfjs, layersOf } = ctx();
    const off = ((state.project.layersOff || {})[sh.file] || []).slice().sort().join('|');
    if (sh.vecGeom === undefined || sh.vecLayers !== off) {
      try {
        const occ = off ? await layersOf(sh) : null;
        if (off && occ) { const hide = (state.project.layersOff || {})[sh.file] || []; occ.list.forEach((l) => occ.cfg.setVisibility(l.id, hide.indexOf(l.name) < 0)); }
        sh.vecGeom = off && !occ ? null : V.readPaths(await sh.page.getOperatorList(), pdfjs.OPS, sh.page.getViewport({ scale: 1 }).transform, occ ? { visible: (g) => occ.cfg.isVisible(g) } : null);
      } catch (e) { sh.vecGeom = null; }
      sh.vecLayers = off; sh.vec = null;
    }
    return sh.vecGeom && sh.vecGeom.n >= 40 ? sh.vecGeom : null;
  }
  /** Every stroke of the sheet, however few: a symbol search has no use for the room fill's floor of 40 lines. */
  async function linesOf(sh) { await geomOf(sh); return sh.vecGeom && sh.vecGeom.n >= 2 ? sh.vecGeom : null; }
  /** The sheet's text items by their middles, as the symbol search and the tag reader take them. */
  async function centredTexts(sh) {
    return (await textsOf(sh)).map((t) => { const r = t.r || 0, dx = Math.cos(r), dy = Math.sin(r); return { str: t.str, cx: t.x + dx * t.w / 2 + dy * t.h / 2, cy: t.y + dy * t.w / 2 - dx * t.h / 2, w: t.w, h: t.h, rot: r * 180 / Math.PI }; });
  }
  /** Room labels from the sheet's own convention, a number in a box with its name over it (src/vector.js boxedTags). */
  async function boxedTags(sh) {
    const g = sh.kind === 'stitch' ? null : await linesOf(sh); if (!g) return [];
    const texts = (await textsOf(sh)).map((t) => { const r = t.r || 0, dx = Math.cos(r), dy = Math.sin(r); return { str: t.str, cx: t.x + dx * t.w / 2 + dy * t.h / 2, cy: t.y + dy * t.w / 2 - dx * t.h / 2, w: t.w, h: t.h, rot: r * 180 / Math.PI }; });
    return V.boxedTags(g, texts);
  }
  /** The strokes prepared for room fills at the sheet's scale. Null when there is no scale or no linework to use. */
  async function vecOf(sh, viewUpp) {
    const upp = viewUpp || ctx().uppOf(sh.id), g = upp ? await geomOf(sh) : null;
    if (!g) return null;
    if (viewUpp) {                                              // a view drawn at another scale: prepared at that scale, kept beside the sheet's own
      sh.vecViews = sh.vecViews || {};
      if (!(String(upp) in sh.vecViews)) { try { sh.vecViews[String(upp)] = V.prepare(g, sh.w, sh.h, { pxPerFt: 1 / upp, texts: await centredTexts(sh) }); } catch (e) { sh.vecViews[String(upp)] = null; } }
      return sh.vecViews[String(upp)];
    }
    if (sh.vec && sh.vec.key === String(upp)) return sh.vec.prep;
    sh.vec = { key: String(upp), prep: null };
    try {
      const texts = (await textsOf(sh)).map((t) => { const r = t.r || 0, dx = Math.cos(r), dy = Math.sin(r); return { str: t.str, cx: t.x + dx * t.w / 2 + dy * t.h / 2, cy: t.y + dy * t.w / 2 - dx * t.h / 2, w: t.w, h: t.h, rot: r * 180 / Math.PI }; });
      sh.vec.prep = V.prepare(g, sh.w, sh.h, { pxPerFt: 1 / upp, texts });
    } catch (e) { sh.vec.prep = null; }
    return sh.vec.prep;
  }
  /** Every sheet as the sheet graph takes it. */
  async function graphSheets() {
    const { state, metaOf } = ctx(), out = [];
    for (const q of state.sheets) {
      // a ruled room finish schedule is read from its drawn rules and handed to the graph as read
      let ruled = null;
      if (q.kind !== 'stitch' && (q.lines || []).some((l) => /\bFINISH SCHEDULE\b/i.test(l.text))) { const f = ctx().C.findFinishSchedule(q.texts, q.lines, await linesOf(q)); if (f && f.ruled) ruled = f; }
      out.push({ id: q.id, number: metaOf(q).label, texts: await textsOf(q), ruled });
    }
    return out;
  }
  /** A tool's answer read back as the object it was made from, changed, and written again. An answer that is not JSON passes untouched. */
  function amend(out, change) {
    try {
      const part = out && !out.isError && out.content && out.content.find((p) => p.type === 'text'), val = part ? JSON.parse(part.text) : undefined;
      if (val === undefined) return out;
      const next = change(val);
      return next === undefined ? out : ctx().text(next);
    } catch (e) { return out; }
  }
  const print = (fn) => crypto.createHash('sha1').update(String(fn).replace(/\s+/g, ' ')).digest('hex');

  /* ---------- measure_room ---------- */
  const inRing = (p, x, y) => { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) c = !c; return c; };
  let linesSaid = null;                                    // why the lines did not settle the last room asked for
  const roomFromLines = (c) => { const { C, sheetOf, needScale, state, addShape, itemFor, round, text } = c; return (
  async ({ sheet, x, y, item, boundary, open_closings, take_in_strips, deduct, sensitivity, layers, from }) => {
    linesSaid = null;
    const sh = sheetOf(sheet), sheetUpp = needScale(sh);
    // a click in a view drawn at another scale than the sheet is set to: that view's lines, at that view's scale
    const vs = state.project.viewScales === false ? null : C.otherScaleAt(C.scaleViews(sh.lines || []), x, y, sheetUpp), upp = vs ? vs.upp : sheetUpp;
    // the lines are asked first unless the caller asked for the picture (from, or one of its controls) or for the middle of the wall line
    const prep = boundary === 'centre' || from === 'picture' || sensitivity !== undefined || layers || sh.kind === 'stitch' ? null : await vecOf(sh, vs ? vs.upp : undefined);
    if (vs && !prep) throw new Error('This point is in a view drawn at ' + vs.note + ', not the scale the sheet is set to, and only that view\'s own lines can be measured at its scale. Leave out from, sensitivity, layers and boundary, or trace the room with measure_polygon on a copy of the sheet set to that scale.');
    if (prep) {
      let got = V.roomWith(prep, x, y, { open: !!open_closings, absorb: !!take_in_strips });
      // a click on a table or a desk: a closed shape with no doorway standing whole inside a room is not the room
      if (!got.error && !open_closings && !take_in_strips) { const ar = V.roomAround(prep, got.room); if (ar) got = { room: ar, record: V.roomRecord([x, y], ar), how: ', the click was on furniture, so the room round it was taken' + V.roomWords(ar), stepped: true }; }
      // A click that lands in a room's tag (the small box round its number) or in a symbol closes on that box, not the
      // room. Where the outline is smaller than any room, the room around the box is asked for instead.
      if (!got.error && !open_closings && !take_in_strips && V.ringArea(got.room.ring) * upp * upp < 12) {
        const xs = got.room.ring.map((p) => p[0]), ys = got.room.ring.map((p) => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), w = x1 - x0, h = Math.max(1, y1 - y0), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
        // just outside the box on each side, nearest first; the room is the first outline that is room-sized and holds the click
        for (const d of [[0, -(h / 2 + 6)], [0, h / 2 + 6], [-(w / 2 + 6), 0], [w / 2 + 6, 0], [0, -(h / 2 + 18)], [0, h / 2 + 18], [-(w / 2 + 18), 0], [w / 2 + 18, 0]]) {
          const r = V.roomAt(prep, cx + d[0], cy + d[1]); if (r.status !== 'ok' || r.area * upp * upp < 12) continue;
          if (!inRing(r.ring, x, y)) continue;   // a neighbouring room is a wrong answer that looks right: the click has to lie inside the outline
          got = { room: r, record: V.roomRecord([cx + d[0], cy + d[1]], r), how: ', the click was in a tag or symbol, so the room around it was taken' + V.roomWords(r), stepped: true }; break;
        }
      }
      // walls drawn as one thick stroke: the lines run down the middle of the wall, so the picture, which stops at the wall's face, answers
      const thick = !got.error && boundary !== 'centre' && from !== 'lines' ? V.thickWalls(prep, got.room.ring, upp) : null;
      if (thick && vs) throw new Error('This point is in a view drawn at ' + vs.note + ', not the scale the sheet is set to. That view\'s own lines do not give a room outline here, and the picture is read at the sheet\'s scale, so nothing was measured. Trace the room with measure_polygon on a copy of the sheet set to that scale.');
      if (thick) { linesSaid = { why: 'the walls are single thick strokes, so the wall face was taken from the picture', status: 'thick' }; return null; }
      if (!got.error) {
        const r = got.room, pts = r.ring.map((p) => [round(p[0], 2), round(p[1], 2)]);
        const sp = addShape(sh, itemFor(item, 'area'), deduct ? 'deduct' : 'area', pts, 'outline from linework' + got.how, { lw: got.record });
        const same = V.sameSizeWarning(state.project.shapes.filter((q) => q.sheetId === sh.id && q.lw && q.kind === 'area').map((q) => C.polyArea(q.pts) * upp * upp));
        const out = { id: sp.id, areaSF: round(C.polyArea(pts) * upp * upp), perimeterLF: round(C.pathLength(pts, true) * upp), corners: pts.length, polygon: pts, from: 'linework',
          closedAt: r.closedAt.map((c) => ({ from: c.from.map((v) => round(v, 1)), to: c.to.map((v) => round(v, 1)), widthFt: round(c.width * upp, 2) })),
          openingsLeftOpen: got.record.opened.length,
          stripsLeftOut: got.record.absorbed ? [] : r.pockets.map((k) => ({ areaSF: round(k.area * upp * upp, 1), depthFt: round(k.depth, 2), box: k.box.map((v) => round(v, 1)) })),
          stripsTakenIn: got.record.taken.length, status: 'pending review' };
        if (r.note) out.note = r.note;
        if (vs) { sp.upp = vs.upp; sp.viewScale = vs.note; if (sp.origin) sp.origin.method += ', at the scale of its view (' + vs.note + ')'; out.measured_at = 'the scale printed under this view, ' + vs.note + ', not the scale the sheet is set to'; }
        if (got.stepped) out.clicked_in_a_tag = 'The click was inside a tag, a symbol or a piece of furniture; the room around it was outlined instead.';
        else if (out.areaSF < 12) out.smaller_than_a_room = 'This outline is under 12 SF: the click may be inside a tag, a symbol or a wall, not on clear floor. Look at it (view_sheet) and, if it is not the room, delete it and click clear floor, or trace the room with measure_polygon.';
        if (same) out.warning = same;
        return text(out);
      }
      if (open_closings || take_in_strips || from === 'lines') throw new Error(got.error);
      linesSaid = { why: got.error, status: got.status };
    }
    else if (from === 'lines') throw new Error(sh.kind === 'stitch' ? 'A stitched sheet has no linework of its own: outline the room on its member sheet.' : 'This sheet has no linework to read (a scan, or too few drawn lines), or no scale yet.');
    if (vs) throw new Error('This point is in a view drawn at ' + vs.note + ', not the scale the sheet is set to. That view\'s own lines do not give a room outline here, and the picture is read at the sheet\'s scale, so nothing was measured. Trace the room with measure_polygon on a copy of the sheet set to that scale.');
    return null;                                           // the lines do not settle it: the picture-based outline runs
  }
  ); };
  /* ---------- count_symbol ---------- */
  const symbolFromLines = (c) => { const { C, sheetOf, state, metaOf, addShape, itemFor, round, text } = c; return (
  async ({ sheet, box, item, exclude }) => {
    const sh = sheetOf(sheet), g = await geomOf(sh), bx = [Math.min(box[0], box[2]), Math.min(box[1], box[3]), Math.max(box[0], box[2]), Math.max(box[1], box[3])];
    if (g) {
      const fp = V.fingerprint(g, bx);
      if (fp && fp.n >= 3) {
        const sw = V.sweep(fp, g, { seedAt: [fp.cx, fp.cy], exclude: (exclude || []).map((b) => [Math.min(b[0], b[2]), Math.min(b[1], b[3]), Math.max(b[0], b[2]), Math.max(b[1], b[3])]) });
        if (sw.guard) throw new Error(sw.guard);
        if (sw.matches.length || sw.withheld.length) {
          const cond = itemFor(item, 'count'), sz = round(Math.max(fp.w, fp.h, 4) * 1.5, 2);
          const pts = [{ x: fp.cx, y: fp.cy, score: 1 }].concat(sw.matches).map((mt) => { const p = [round(mt.x, 1), round(mt.y, 1)]; addShape(sh, cond, 'count', [p], 'symbol match ' + Math.round(mt.score * 100) + '%, from linework', { sz }); return { at: p, score: round(mt.score, 2) }; });
          // the look-alikes are kept with the project the way the app keeps them: marked on the sheet, listed in Review, in no total
          const meta = metaOf(sh); meta.held = (meta.held || []).filter((q) => q.condId !== cond.id);
          const held = sw.withheld.map((w) => { meta.held.push({ x: round(w.x, 2), y: round(w.y, 2), sz, score: round(w.score, 2), condId: cond.id, why: w.reason }); return { at: [round(w.x, 1), round(w.y, 1)], score: round(w.score, 2), reason: w.reason }; });
          if (!meta.held.length) delete meta.held;
          return text({ count: pts.length, matches: pts, from: 'linework', heldBack: held, leftOutByExclude: sw.excluded, status: 'pending review' });
        }
      }
    }
    return null;                                           // no linework to match on: the picture-based match runs
  }
  ); };
  /* ---------- detect_rooms, as server.js had it when this was written, with each label tried on the lines first ---------- */
  const DETECT_ROOMS_WRITTEN_AGAINST = 'b3689300f1dc64d32b3202ce14418b4cc37294a5';
  const detectRooms = (c, unscheduled) => { const { C, sheetOf, needScale, mask, state, metaOf, addShape, itemFor, round, text } = c; return (
  async ({ sheet, group_by, item, boundary, exclude }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), m = await mask(sh), ppf = m.s / upp;
    const sched = C.findFinishSchedule(sh.texts, sh.lines), rows = sched && C.isRoomSchedule(sched.rows) ? sched.rows : null;
    const ex = (exclude || []).map((b) => [Math.min(b[0], b[2]), Math.min(b[1], b[3]), Math.max(b[0], b[2]), Math.max(b[1], b[3])]); if (sched) ex.push(sched.box);
    const found = C.findRoomTags(C.groupLinesPos(sh.texts, 1.6), { schedule: rows, exclude: ex });
    // rooms tagged on this sheet that the schedule does not list are outlined too, under their own item
    let extra = [];
    if (rows) {
      extra = (unscheduled || []).filter((u) => !ex.some((b) => u.cx >= b[0] && u.cx <= b[2] && u.cy >= b[1] && u.cy <= b[3]) && !found.tags.some((t) => Math.abs(t.cx - u.cx) < 3 * u.h && Math.abs(t.cy - u.cy) < 3 * u.h));
      extra.forEach((u) => { u.unscheduled = true; found.tags.push(u); });
    }
    let col = -1;
    if (group_by) { if (!rows) throw new Error('This sheet has no room schedule to sort by. Leave group_by out.'); col = rows[0].findIndex((h) => String(h).trim().toUpperCase() === group_by.trim().toUpperCase()); if (col < 0) throw new Error('The schedule has no column titled ' + group_by + '. Its columns are: ' + rows[0].filter(Boolean).join(', ')); }
    const px = found.tags.map((t) => ({ cx: t.cx * m.s, cy: t.cy * m.s, x0: t.x0 * m.s, y0: t.y0 * m.s, x1: t.x1 * m.s, y1: t.y1 * m.s, h: t.h * m.s, name: (t.no + ' ' + t.name).trim() }));
    const ink = new Uint8Array(m.ink);                          // a label is lettering, not a wall
    px.forEach((t) => { for (let y = Math.max(0, Math.floor(t.y0) - 1); y <= Math.min(m.H - 1, Math.ceil(t.y1) + 1); y++) ink.fill(0, y * m.W + Math.max(0, Math.floor(t.x0) - 1), y * m.W + Math.min(m.W - 1, Math.ceil(t.x1) + 1) + 1); });
    const dist = C.chamfer(ink, m.W, m.H, 3 * (Math.ceil(7 * ppf * 0.54) + 1) + 12), why = { ink: 'no clear floor beside the label', open: 'open to the rest of the sheet', hollow: 'label sits in the space around other rooms', tiny: 'boxed in by hatch or linework', elsewhere: 'nearest closed space does not contain the label' };
    const out = { rooms_from: rows ? sched.title : 'room names on the plan', schedule_columns: rows ? rows[0].filter(Boolean) : undefined, labels: found.tags.length, rooms: [], not_outlined: [], open_to_each_other: [], in_schedule_but_not_labelled: found.missing.map((x) => (x.no + ' ' + x.name).trim()), status: 'pending review' };
    const made = [];
    // the drawing's own lines first, label by label; a label the lines cannot settle goes to the picture-based fill
    const prep = boundary === 'centre' ? null : await vecOf(sh);
    // a number confirmed only by the room numbering: the room it runs on from has to be the one through the wall
    if (prep) found.tags.forEach((t, i) => {
      if (!t.bare || !t.runFrom) return;
      const nd = V.nextDoor(prep, found.tags, i, 1 / upp);
      if (!nd) return;
      if (nd.shared >= 2) t.confirm = 'it runs on from room ' + t.runFrom + ' next door';
      else { t.confirm = ''; t.unrun = 'it is numbered after room ' + t.runFrom + ', which is not the room next to it'; }
    });
    found.tags.forEach((t, i) => {
      let vr = prep ? V.roomForTag(prep, t, found.tags.filter((_, k) => k !== i)) : null, r = {};
      if (vr && (vr.status !== 'ok' || vr.area * upp * upp < 12)) vr = null;
      // a number with no name is a room only on proof from the lines: alone in a closed room, out in its open floor,
      // not in a mark of its own and not beside a door swing. With no linework to ask, it is left out.
      if (t.bare && (!vr || !V.labelEvidence(prep, [t.x0, t.y0, t.x1, t.y1], vr.ring).roomLike)) return;
      if (!vr) {
        r = C.roomFromTag(ink, m.W, m.H, px[i], { pxPerFt: ppf, lum: m.lum, boundary: boundary || 'face', dist, minAreaFt2: 12, others: px.filter((_, k) => k !== i) });
        if (!r.ok) { out.not_outlined.push({ room: px[i].name, why: why[r.reason] || r.reason }); return; }
        if (r.holds) { const set = [px[i].name].concat(r.holds.map((o) => o.name)).sort().join(', '); if (!out.open_to_each_other.includes(set)) out.open_to_each_other.push(set); return; }
      }
      const pts = vr ? vr.ring.map((p) => [round(p[0], 2), round(p[1], 2)]) : r.poly.map((p) => [round(p[0] / m.s, 2), round(p[1] / m.s, 2)]), c0 = C.centroid(pts), a0 = C.polyArea(pts);
      if (made.some((q) => { const c1 = C.centroid(q), a1 = C.polyArea(q); return Math.hypot(c1[0] - c0[0], c1[1] - c0[1]) < 4 && Math.abs(a1 - a0) < a0 * 0.02; })) return;
      made.push(pts);
      let value = col >= 0 && !t.unscheduled ? String(rows[t.row][col] || '').trim() : ''; if (/^(-+|N\/?A|NONE|TBD|T\.B\.D\.?)$/i.test(value)) value = '';
      const name = t.bare && !t.confirm ? 'Number only, not confirmed as a room' : col >= 0 ? (t.unscheduled ? 'Rooms not in the schedule' : value || 'Rooms with no ' + rows[0][col] + ' given') : (item || 'Rooms');
      if (t.unscheduled && t.bare && !t.confirm) (out.number_only_not_confirmed_as_room = out.number_only_not_confirmed_as_room || []).push(px[i].name);
      else if (t.unscheduled) (out.tagged_but_not_in_schedule = out.tagged_but_not_in_schedule || []).push(px[i].name + (t.bare ? ' (a number with no name; ' + t.confirm + ')' : ''));
      const sp = addShape(sh, itemFor(name, 'area'), 'area', pts, 'room detect, label ' + px[i].name + (value ? ', ' + rows[0][col] + ' ' + value + ' from the schedule' : '') + (t.unscheduled ? ', not in the schedule' + (t.bare ? ', a number with no name, ' + (t.confirm || t.unrun || 'nothing else in the set confirms it is a room') : '') : '') + (vr ? ', from linework' + V.roomWords(vr) : '') + (r.parted ? ', doorway closed to part it from the next room' : ''), vr ? { tag: px[i].name, lw: V.roomRecord(vr.seed, vr) } : { tag: px[i].name });
      out.rooms.push({ id: sp.id, room: px[i].name, item: name, areaSF: round(a0 * upp * upp), from: vr ? 'linework' : 'picture', closed_at_openings: vr && vr.closedAt.length ? vr.closedAt.length : undefined, strips_left_out: vr && vr.pockets.length ? vr.pockets.length : undefined, parted_at_a_doorway: r.parted ? true : undefined });
    });
    return text(out);
  }
  ); };

  const CHANGED = {
    measure_room: (description, shape, fn) => ({
      description: 'Outline the closed space around a point by following the drawing\'s own lines, and record its area as a pending measurement. On a PDF with real linework the outline is read from the lines themselves: hatch, fixtures and door swings are seen through, and the answer says where an opening with no door was closed (closedAt) and which shallow strips behind a counter or cabinet line were left out (stripsLeftOut). Call again at the same point with open_closings or take_in_strips to change either; delete the first shape if it is replaced. boundary "centre" goes to the middle of the lines (zones, slabs, centreline areas) and always works from the picture. Refuses when the space is open, hollow or tiny.',
      shape: Object.assign({}, shape, {
        from: z.enum(['lines', 'picture']).optional().describe('lines: only the drawing\'s own lines, refusing where they do not settle it. picture: only the picture-based fill. Left out, the lines are asked first and the picture is the fallback'),
        fallback_boundary: z.enum(['face', 'centre']).optional().describe('Where the picture-based fallback stops when boundary is left out: the wall face (default) or the middle of the line'),
        open_closings: z.boolean().optional().describe('Leave doorway closings open, so a hall mouth or cased opening joins the spaces on both sides'),
        take_in_strips: z.boolean().optional().describe('Run the room to the wall behind a counter or cabinet line drawn like a wall') }),
      fn: async (args) => { const a = Object.assign({}, args); if (a.boundary === undefined && a.fallback_boundary) { const got = await roomFromLines(ctx())(a); if (got) return got; a.boundary = a.fallback_boundary; } else { const got = await roomFromLines(ctx())(a); if (got) return got; } const asked = a.from; delete a.fallback_boundary; delete a.from; delete a.open_closings; delete a.take_in_strips;
        const said = linesSaid, out = await fn(a);
        // The lines say the walls do not close here, and the picture then fills more than any one room: that is the
        // fill running through a gap, not a room. Nothing is recorded unless the caller asked for the picture.
        let big = null; amend(out, (v) => { if (said && said.status === 'leak' && !asked && v.areaSF > 8000) big = v; });
        if (big) {
          const st = ctx().state, k = st.project.shapes.findIndex((q) => q.id === big.id); if (k >= 0) st.project.shapes.splice(k, 1);
          throw new Error('The walls do not close around this point on the drawing\'s own lines, and the picture-based fill ran to ' + Math.round(big.areaSF).toLocaleString('en-US') + ' SF, more than any one room. Nothing was recorded. If this is one space, ask again with from "picture", or trace it with measure_polygon.');
        }
        return amend(out, (v) => Object.assign(v, { from: 'picture', lines_said: said ? said.why : undefined })); }
    }),
    count_symbol_as_first_written: (description, shape, fn) => ({
      description: 'Find every copy of the symbol inside a tight box, at any quarter turn or mirrored, and record each as a pending count. On a PDF with real linework the match is made on the strokes themselves: a copy with strokes missing, or with more linework inside it, is not counted but returned under heldBack with the reason, for a person to look at. Otherwise the match is made on the picture, by shape only, so lookalikes can be included. Either way pass exclude boxes for the legend and check the returned points.',
      shape,
      fn: async (args) => (await symbolFromLines(ctx())(args)) || amend(await fn(args), (v) => Object.assign(v, { from: 'picture' }))
    }),
    run_checks: (description, shape, fn) => ({
      description: 'Checks that need no judgement: sheets the set points to but does not contain, undetermined items, repeated sheet numbers, sheets with no scale note or no text, and what the plans and the room finish schedule leave open between them (a tagged room with no row, a scheduled room no plan tags, a room with two rows, a finish code no legend defines). Each finding carries the text it came from or a draft RFI.',
      shape,
      fn: async (args) => {
        const out = await fn(args);
        let between = [];
        try { between = G.openItems(await graphSheets()); } catch (e) { between = []; }          // the other checks stand without it
        if (!between.length) return out;
        const { state } = ctx();
        return amend(out, (v) => Array.isArray(v) ? v.concat(between.map((f) => ({ level: 'check', finding: f.title, sheet: (state.sheets.find((s) => s.id === f.sheetId) || {}).n, from: 'plans compared with schedules', draftRFI: f.ask }))) : undefined);
      }
    }),
    detect_rooms_as_first_written: (description, shape, fn) => {
      if (print(fn) !== DETECT_ROOMS_WRITTEN_AGAINST) {
        // server.js's own detect_rooms has changed since. It is not second-guessed: it runs as it is, from the picture.
        return { description, shape, fn: async (args) => amend(await fn(args), (v) => v && typeof v === 'object' && !Array.isArray(v) ? Object.assign(v, { linework: 'not used by this tool: it has changed in server.js since the linework upgrade was written. measure_room reads the lines for one room at a time.' }) : undefined) };
      }
      return { description: 'Outline every labelled room on a sheet in one pass and record each as a pending area named by its label. When the sheet has a room finish schedule, rooms are taken from it and can be sorted into items by one of its columns (group_by, such as FLOOR FINISH). Reports what it could not do: rooms not outlined and why, schedule rows with no label on the sheet, rooms open to each other. Nothing is guessed.', shape, fn: async (args) => detectRooms(ctx(), await G.unscheduledOn(await graphSheets(), ctx().sheetOf(args.sheet).id))(args) };
    }
  };
  // (count_symbol and detect_rooms are no longer wrapped here: server.js's own versions call geomOf and vecOf below, so their
  // other arguments (apply, count_example, scope, assign_from_schedule, layers) hold for the linework path too)
  function lineworkTool(name, description, shape, fn) {
    return CHANGED[name] ? CHANGED[name](description, shape, fn) : { description, shape, fn };
  }
  lineworkTool.geomOf = geomOf; lineworkTool.linesOf = linesOf; lineworkTool.boxedTags = boxedTags; lineworkTool.centredTexts = centredTexts; lineworkTool.vecOf = vecOf; lineworkTool.V = V; lineworkTool.G = G; lineworkTool.graphSheets = graphSheets;
  return lineworkTool;
};
