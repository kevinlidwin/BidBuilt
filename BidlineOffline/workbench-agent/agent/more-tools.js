/* The second half of the agent connection's tools: reading the set (sheet kinds, schedules, layers, the drawing's own
 * lines), more ways to measure, revising and proposing, RFIs, and handing work off. Same rules as the first half:
 * everything measured is pending, nothing a person approved is changed, and a tool that cannot do what was asked
 * says so instead of guessing. */
module.exports = function register(ctx) {
  const { tool, server, z, C, fs, path, state, pdfjs, sheetOf, metaOf, uppOf, needScale, itemFor, addShape, text, round, uid, mask, history, outPath } = ctx;
  const P = () => { if (!state.project) throw new Error('Open plans first.'); return state.project; };
  const pt = z.array(z.number()).length(2), pts = (min) => z.array(pt).min(min);
  const itemNamed = (name, kind) => {
    const c = P().conditions.find((q) => q.name.toLowerCase() === String(name).toLowerCase() && (!kind || q.kind === kind));
    if (!c) throw new Error('No ' + (kind ? kind + ' ' : '') + 'item named "' + name + '". Items so far: ' + (P().conditions.map((q) => q.name + ' (' + q.kind + ')').join(', ') || 'none'));
    return c;
  };
  const sheetNo = ctx.sheetNo;
  const qtyOf = (s) => { const upp = uppOf(s.sheetId, s); return s.kind === 'count' ? C.countOf(s) : !upp ? null : s.kind === 'linear' ? Math.max(0, C.pathLength(s.pts, !!s.closed) * upp - (s.lessFt > 0 ? s.lessFt : 0)) : C.polyArea(s.pts) * upp * upp; };
  const unitOf = (s) => s.kind === 'count' ? 'EA' : s.kind === 'linear' ? 'LF' : 'SF';
  const pendingShape = (id) => {
    const s = P().shapes.find((q) => q.id === id);
    if (!s) throw new Error('No measurement with that id. list_shapes gives the ids.');
    if (s.approved) throw new Error('That measurement was approved by a person, so it is not changed here. Use mark_verdict to flag it, or add a markup beside it.');
    return s;
  };
  const roleOf = (sh) => C.sheetRole(metaOf(sh).label, sh.lines, sh.w, sh.h);
  const safeWrite = (out, ext, overwrite) => {
    if (!new RegExp('\\.' + ext + '$', 'i').test(out)) throw new Error('The file name must end in .' + ext);
    if (fs.existsSync(out) && !overwrite) throw new Error('A file is already there, so nothing was written. Pass overwrite: true to replace it, or choose another name.');
  };

  /* ---------- reading the set ---------- */

  tool(server, 'sheet_info', 'One sheet in full: its number, size, what kind of sheet it is and why, its scale and scale notes, how much text it has, its PDF layers, and what has been measured on it so far.',
    { sheet: z.number().int() }, async ({ sheet }) => {
      const sh = sheetOf(sheet), m = metaOf(sh), role = roleOf(sh), occ = await ctx.layersOf(sh), mine = P().shapes.filter((s) => s.sheetId === sh.id), drawn = (await ctx.vectorsOf(sh)).length;
      const shr = ctx.inkShares(await ctx.mask(sh));
      return text({ sheet: sh.n, drawn_lines: drawn, ink: { dark_pct: round(shr.dark * 100, 2), light_pct: round(shr.light * 100, 2), mostly_drawn_light: shr.drawnLight }, number: m.label || null, file: sh.file, widthPt: round(sh.w, 1), heightPt: round(sh.h, 1), kind: role.role, kind_from: role.why, worth_measuring_on: role.countable,
        scale: m.scale && m.scale.confirmed ? { text: m.scale.text, feetPerPoint: round(m.scale.upp, 6), source: m.scale.source } : null,
        scaleNotes: sh.scales.options.map((o, i) => ({ noteIndex: i, note: o.text, feetPerPoint: round(o.upp, 6), seen: o.count })), notToScaleNote: sh.scales.nts || undefined,
        textLines: sh.lines.length, layers: occ ? occ.list.length : 0, measurements: mine.length, pending: mine.filter((s) => !s.approved).length, markups: (P().marks || []).filter((k) => k.sheetId === sh.id).length });
    });

  tool(server, 'sheet_index', 'The set at a glance: every sheet with its number, its kind (plan, finish plan, ceiling plan, schedule, elevation, section, detail, cover) and the text that decided it, whether a schedule heading is on it, and which other sheets its notes point to. Use it to pick the sheets worth measuring before opening any of them.',
    {}, async () => {
      const known = {}; state.sheets.forEach((sh) => { known[String(metaOf(sh).label || '').toUpperCase().replace(/[^A-Z0-9]/g, '')] = sh.n; });
      return text(state.sheets.map((sh) => {
        const role = roleOf(sh), refs = {}, heads = [];
        sh.lines.forEach((ln) => { C.findSheetRefs(ln.text).forEach((r) => { refs[r] = known[r.replace(/[^A-Z0-9]/g, '')] || null; }); if (C.scheduleHeading(ln.text)) heads.push(ln.text.trim()); });
        return { sheet: sh.n, number: metaOf(sh).label || null, kind: role.role, kind_from: role.why, worth_measuring_on: role.countable, has_scale: !!uppOf(sh.id), printed_at: sh.scales.check && sh.scales.check.agrees === false ? sh.scales.check.size || 'not its noted scale' : undefined, schedule_headings: heads.slice(0, 6),
          points_to: Object.keys(refs).map((r) => ({ number: r, sheet: refs[r], in_set: !!refs[r] })) };
      }));
    });

  tool(server, 'find_schedule', 'Find schedules in the set by their headings (finish, door, window, hardware and so on). A room finish schedule is read into rows straight away; for any other, the heading\'s position is returned so read_table can be given a box around it.',
    { kind: z.string().optional().describe('A word the heading must contain, such as DOOR or FINISH. Left out, every schedule heading is listed.') }, async ({ kind }) => {
      const out = [], rules = await ctx.rulesOfSet();
      state.sheets.forEach((sh) => {
        const fin = C.findFinishSchedule(sh.texts, sh.lines, rules.get(sh));
        sh.lines.forEach((ln) => {
          if (!C.scheduleHeading(ln.text)) return;
          if (kind && ln.text.toUpperCase().indexOf(kind.toUpperCase()) < 0) return;
          const isFin = fin && ln.text.trim() === String(fin.title || '').trim();
          out.push({ sheet: sh.n, heading: ln.text.trim(), at: [round(ln.x, 1), round(ln.y, 1)], rows: isFin ? fin.rows.length : undefined, columns: isFin ? fin.rows[0].filter(Boolean) : undefined,
            box: isFin ? fin.box.map((v) => round(v, 1)) : undefined, table: isFin ? fin.rows : undefined, lists_rooms: isFin ? C.isRoomSchedule(fin.rows) : undefined, next: isFin ? undefined : 'Render the sheet near this heading and call read_table with a box around the table.' });
        });
      });
      return text({ found: out.length, schedules: out });
    });

  tool(server, 'resolve_room', 'Look one room up in the room finish schedule: give its number or name and get the schedule row back with each column named, the sheet the schedule is on, and where the room\'s label sits on the plans. Answers "what floor finish is room 105" with the row it came from.',
    { room: z.string().describe('Room number or name as printed, such as 105 or BREAK ROOM') }, async ({ room }) => {
      const want = room.trim().toUpperCase(), rules = await ctx.rulesOfSet(); let hit = null;
      for (const sh of state.sheets) {
        const fin = C.findFinishSchedule(sh.texts, sh.lines, rules.get(sh)); if (!fin || !C.isRoomSchedule(fin.rows)) continue;
        const cols = C.scheduleRoomColumns(fin.rows), head = fin.rows[0];
        const row = fin.rows.slice(1).find((r) => String(r[cols.no] || '').trim().toUpperCase() === want) || fin.rows.slice(1).find((r) => String(r[cols.name] || '').trim().toUpperCase() === want);
        if (row) { const o = {}; head.forEach((hh, i) => { if (hh) o[String(hh).trim()] = String(row[i] || '').trim(); }); hit = { schedule_on_sheet: sh.n, schedule: fin.title, row: o, no: String(row[cols.no] || '').trim(), name: String(row[cols.name] || '').trim() }; break; }
      }
      if (!hit) throw new Error('No room finish schedule in the set lists "' + room + '". find_schedule shows which schedules there are.');
      const labels = [];
      state.sheets.forEach((sh) => sh.lines.forEach((ln) => { const t = ln.text.trim().toUpperCase(); if (t === hit.no || (hit.name && t === hit.name) || t === (hit.no + ' ' + hit.name).trim()) labels.push({ sheet: sh.n, text: ln.text.trim(), at: [round(ln.x + ln.w / 2, 1), round(ln.y - ln.h / 2, 1)] }); }));
      return text(Object.assign(hit, { labels_on_plans: labels.slice(0, 12), note: labels.length ? undefined : 'The schedule lists this room but no label with its number or name was found on a sheet.' }));
    });

  tool(server, 'sheet_vectors', 'The straight line segments the PDF itself draws inside a box, in points. These are the drawing\'s exact line ends, so points for measure_polygon or measure_path can be taken from them instead of read off a picture. Linework on hidden layers is included. A scanned sheet has none.',
    { sheet: z.number().int(), box: z.array(z.number()).length(4).describe('[x0, y0, x1, y1] in points'), min_length_pt: z.number().min(0).optional(), limit: z.number().int().min(1).max(20000).optional().describe('How many to return at a time. Default 400'), cursor: z.number().int().min(0).optional().describe('A previous reply\'s next_cursor: carry on from there') }, async ({ sheet, box, min_length_pt, limit, cursor }) => {
      const sh = sheetOf(sheet), b = [Math.min(box[0], box[2]), Math.min(box[1], box[3]), Math.max(box[0], box[2]), Math.max(box[1], box[3])];
      await ctx.vectorsOf(sh);
      const inb = (x, y) => x >= b[0] && x <= b[2] && y >= b[1] && y <= b[3], minL = min_length_pt || 0;
      const hits = sh.segs.filter((s) => (inb(s[0], s[1]) || inb(s[2], s[3])) && Math.hypot(s[2] - s[0], s[3] - s[1]) >= minL).sort((p, q) => Math.hypot(q[2] - q[0], q[3] - q[1]) - Math.hypot(p[2] - p[0], p[3] - p[1]));
      const cap = limit || 400, upp = uppOf(sh.id), from = Math.min(cursor || 0, hits.length), page = hits.slice(from, from + cap);
      return text({ segments_on_sheet: sh.segs.length, in_box: hits.length, returned: page.length, longest_first: true, next_cursor: from + page.length < hits.length ? from + page.length : undefined,
        segments: page.map((s) => ({ from: [round(s[0], 2), round(s[1], 2)], to: [round(s[2], 2), round(s[3], 2)], length_ft: upp ? round(Math.hypot(s[2] - s[0], s[3] - s[1]) * upp) : undefined })),
        note: sh.segs.length ? undefined : 'This sheet has no vector linework (a scan or an image). Use render_sheet and the measuring tools that read pixels.' });
    });

  tool(server, 'list_layers', 'The layers named inside a CAD-exported PDF, each sorted by what its name says is on it (walls, doors and windows, dimensions, text, hatch, furniture and so on) with the part of the name that decided it, and whether it is drawn now.',
    { sheet: z.number().int() }, async ({ sheet }) => {
      const sh = sheetOf(sheet); if (sh.kind === 'stitch') throw new Error('Layers belong to a plan file. Set them on the member sheets of the stitch; the stitched sheet follows.');
      const occ = await ctx.layersOf(sh);
      if (!occ) return text({ layers: 0, note: 'This PDF carries no layers. Everything on the sheet is drawn.' });
      return text({ layers: occ.list.length, list: occ.list.map((l) => { const r = C.layerRole(l.name); return { name: l.name, role: r.role, role_from: r.why, shown: occ.cfg.isVisible({ type: 'OCG', id: l.id }) }; }),
        presets: { all: 'show everything', takeoff: 'hide hatch, dimensions, furniture, ceiling, services and the title block', walls: 'walls, openings and structure only' } });
    });

  tool(server, 'set_layers', 'Hide or show PDF layers on a sheet\'s file, by name or by a preset. A hidden layer is not drawn, so measure_room, count_symbol, find_doors and detect_walls no longer see what is on it. Layers whose names are not recognised are never hidden by a preset. The choice is saved with the project.',
    { sheet: z.number().int(), preset: z.enum(['all', 'takeoff', 'walls']).optional(), hide: z.array(z.string()).optional(), show: z.array(z.string()).optional() }, async ({ sheet, preset, hide, show }) => {
      const sh = sheetOf(sheet); if (sh.kind === 'stitch') throw new Error('Layers belong to a plan file. Set them on the member sheets of the stitch; the stitched sheet follows.');
      const occ = await ctx.layersOf(sh);
      if (!occ) throw new Error('This PDF carries no layers.');
      const names = occ.list.map((l) => l.name), bad = (hide || []).concat(show || []).filter((n) => names.indexOf(n) < 0);
      if (bad.length) throw new Error('No layer named ' + bad.join(', ') + '. list_layers gives the names.');
      let off = occ.list.filter((l) => !occ.cfg.isVisible({ type: 'OCG', id: l.id })).map((l) => l.name);
      if (preset) { const roles = {}; names.forEach((n) => { roles[n] = C.layerRole(n).role; }); off = C.layerPreset(roles, preset); }
      (hide || []).forEach((n) => { if (off.indexOf(n) < 0) off.push(n); }); off = off.filter((n) => (show || []).indexOf(n) < 0);
      occ.list.forEach((l) => occ.cfg.setVisibility(l.id, off.indexOf(l.name) < 0));
      (P().layersOff = P().layersOff || {})[sh.file] = off.slice();
      state.sheets.forEach((x) => { if (x.doc === sh.doc) x.mask = null; });
      return text({ hidden: off, shown: names.filter((n) => off.indexOf(n) < 0) });
    });

  /* ---------- more ways to measure ---------- */

  tool(server, 'place_count', 'Record counts at points you supply, one per point, as pending marks. For things count_symbol cannot match by shape. Supplying points does not prove something is there: render the sheet and check.',
    { sheet: z.number().int(), points: pts(1).max(500), item: z.string().optional() }, async ({ sheet, points, item }) => {
      const sh = sheetOf(sheet), cond = itemFor(item, 'count'), off = points.filter((p) => p[0] < 0 || p[1] < 0 || p[0] > sh.w || p[1] > sh.h);
      if (off.length) throw new Error(off.length + ' of those points are off the sheet, which is ' + round(sh.w, 0) + ' by ' + round(sh.h, 0) + ' points.');
      const ids = points.map((p) => addShape(sh, cond, 'count', [p], 'points supplied').id);
      return text({ count: ids.length, item: cond.name, ids, status: 'pending review' });
    });

  tool(server, 'cut_out', 'Take an opening out of an area item: a column, a shaft, a floor box. The cut-out must sit inside an area already measured for that item on the sheet. Its area comes off the item\'s total.',
    { sheet: z.number().int(), item: z.string(), points: pts(3) }, async ({ sheet, item, points }) => {
      const sh = sheetOf(sheet), upp = needScale(sh), cond = itemNamed(item, 'area'), c = C.centroid(points);
      const host = P().shapes.find((s) => s.sheetId === sh.id && s.condId === cond.id && s.kind === 'area' && C.pointInPoly(c[0], c[1], s.pts));
      if (!host) throw new Error('That cut-out does not sit inside any area measured for ' + cond.name + ' on sheet ' + sheet + ', so there is nothing to take it out of.');
      const sf = C.polyArea(points) * upp * upp, hostSf = C.polyArea(host.pts) * upp * upp;
      if (sf >= hostSf) throw new Error('That cut-out (' + round(sf) + ' SF) is as large as the area it sits in (' + round(hostSf) + ' SF).');
      const sp = addShape(sh, cond, 'deduct', points, 'cut-out, points supplied');
      return text({ id: sp.id, cut_out_sf: round(sf), from_area: host.id, room: host.tag || undefined, status: 'pending review' });
    });

  tool(server, 'measure_wall_area', 'Record a wall run from points and price it by its face: length times height. The item carries the height, so every run under one item must share it; use a different item name for a different height.',
    { sheet: z.number().int(), points: pts(2), height_ft: z.number().positive().max(60), item: z.string().optional(), closed: z.boolean().optional() }, async ({ sheet, points, height_ft, item, closed }) => {
      const sh = sheetOf(sheet), upp = needScale(sh), had = P().conditions.length, cond = itemFor(item || 'Wall, ' + C.formatFeetInches(height_ft) + ' high', 'linear'), isNew = P().conditions.length > had;
      if (!isNew && cond.height > 0 && Math.abs(cond.height - height_ft) > 1e-6) throw new Error(cond.name + ' is already ' + C.formatFeetInches(cond.height) + ' high. Runs of another height need their own item name.');
      cond.height = height_ft; cond.priceBy = 'SF';
      const sp = addShape(sh, cond, 'linear', points, 'points supplied', closed ? { closed: true } : null), lf = C.pathLength(points, !!closed) * upp;
      return text({ id: sp.id, item: cond.name, lengthLF: round(lf), height_ft, wallSF: round(lf * height_ft), status: 'pending review' });
    });

  tool(server, 'measure_curve', 'Record an area or a length whose outline has curved edges. bends lists the positions (from 0) of points an edge bends through instead of turning at: one bend between two corners is a true circular arc through the three points, several in a row a smooth curve through all of them.',
    { sheet: z.number().int(), kind: z.enum(['area', 'length']), points: pts(3), bends: z.array(z.number().int().min(0)).min(1), item: z.string().optional() }, async ({ sheet, kind, points, bends, item }) => {
      const sh = sheetOf(sheet), upp = needScale(sh), flags = points.map((_, i) => bends.indexOf(i) >= 0);
      if (bends.some((i) => i >= points.length)) throw new Error('A bend position is past the last point.');
      if (kind === 'length' && (flags[0] || flags[points.length - 1])) throw new Error('A length starts and ends at a corner; only the points between can be bends.');
      const out = C.mixedOutline(points, flags, kind === 'area').map((p) => [round(p[0], 2), round(p[1], 2)]);
      const sp = addShape(sh, itemFor(item, kind === 'area' ? 'area' : 'linear'), kind === 'area' ? 'area' : 'linear', out, 'points supplied, ' + bends.length + ' curved edge point' + (bends.length === 1 ? '' : 's'));
      return text(kind === 'area' ? { id: sp.id, areaSF: round(C.polyArea(out) * upp * upp), perimeterLF: round(C.pathLength(out, true) * upp), status: 'pending review' } : { id: sp.id, lengthLF: round(C.pathLength(out, false) * upp), status: 'pending review' });
    });

  tool(server, 'derive_base', 'Wall base from rooms already measured: the perimeter of every area of one item becomes a pending closed length under a base item. Door openings are not taken out, so say how many doors and how wide if the base should stop at them.',
    { from_item: z.string(), base_item: z.string().optional(), doors: z.number().int().min(0).optional(), door_width_ft: z.number().positive().max(12).optional(), openings: z.array(z.object({ id: z.string().describe('The room\'s measurement id'), lf: z.number().min(0) })).optional().describe('Openings stated room by room, in feet of wall with no base') }, async ({ from_item, base_item, doors, door_width_ft, openings }) => {
      const src = itemNamed(from_item, 'area'), rooms = P().shapes.filter((s) => s.condId === src.id && s.kind === 'area' && uppOf(s.sheetId, s));
      if (!rooms.length) throw new Error('No areas measured for ' + src.name + ' on a sheet with a scale.');
      const cond = itemFor(base_item || 'Base at ' + src.name, 'linear'); let lf = 0;
      let applied = 0;
      const ids = rooms.map((s) => { const sh = ctx.sheetById(s.sheetId), run = C.pathLength(s.pts, true) * uppOf(s.sheetId, s), op = (openings || []).filter((o) => o.id === s.id).reduce((t, o) => t + o.lf, 0), less = Math.min(op, run); lf += run; applied += less;
        const extra = { closed: true, tag: s.tag, from: s.id }; if (less > 0) extra.lessFt = round(less, 3);
        return addShape(sh, cond, 'linear', s.pts.map((p) => [p[0], p[1]]), 'perimeter of ' + (s.tag || 'an area of ' + src.name) + (less > 0 ? ', less ' + round(less) + ' ft of stated openings' : ''), extra).id; });
      const stated = (openings || []).filter((o) => rooms.some((s) => s.id === o.id)), unknown = (openings || []).filter((o) => !rooms.some((s) => s.id === o.id)).map((o) => o.id);
      const byCount = (doors || 0) * (door_width_ft || 3), any = doors || stated.length;
      return text({ item: cond.name, rooms: ids.length, perimeterLF: round(lf), openings_taken_out_LF: applied ? round(applied) : undefined, recorded_LF: round(lf - applied), door_openings_to_take_out_LF: byCount ? round(byCount) : undefined, net_if_doors_removed_LF: byCount ? round(lf - applied - byCount) : undefined, openings_not_matched_to_a_room: unknown.length ? unknown : undefined, ids, status: 'pending review',
        note: (applied ? 'Openings stated room by room were taken out of that room\'s run. ' : 'The recorded lengths are full perimeters. ') + (byCount ? 'A door count cannot be placed in a room, so it is reported, not applied: state the openings room by room (openings) to have them taken out.' : any ? '' : 'Door openings are still in.') });
    });

  tool(server, 'propose_takeoff', 'Submit several measurements as one proposal a person can take or leave as a whole. Each lands pending, carries the proposal\'s id and note, and can be withdrawn together with withdraw_proposal. Use it when the measurements only make sense as a set.',
    { note: z.string().min(3).max(300), shapes: z.array(z.object({ sheet: z.number().int(), kind: z.enum(['area', 'length', 'count']), item: z.string(), points: pts(1), closed: z.boolean().optional(), room: z.string().optional() })).min(1).max(300) }, async ({ note, shapes }) => {
      const pid = 'p' + uid(), made = [];
      shapes.forEach((s, i) => {                                         // check all of it before recording any of it
        const sh = sheetOf(s.sheet); if (s.kind !== 'count') needScale(sh);
        if (s.kind === 'area' && s.points.length < 3) throw new Error('Shape ' + (i + 1) + ' is an area with fewer than three points.');
        if (s.kind === 'length' && s.points.length < 2) throw new Error('Shape ' + (i + 1) + ' is a length with fewer than two points.');
      });
      shapes.forEach((s) => {
        const sh = sheetOf(s.sheet), kind = s.kind === 'length' ? 'linear' : s.kind, list = kind === 'count' ? s.points.map((p) => [p]) : [s.points];
        list.forEach((p) => { const extra = { proposal: pid }; if (s.closed && kind === 'linear') extra.closed = true; if (s.room) extra.tag = s.room; const sp = addShape(sh, itemFor(s.item, kind), kind, p, 'proposal: ' + note, extra); made.push({ id: sp.id, item: s.item, quantity: round(qtyOf(sp)), unit: unitOf(sp) }); });
      });
      (P().proposals = P().proposals || []).push({ id: pid, note, at: new Date().toISOString().slice(0, 16), by: 'agent', shapes: made.length });
      return text({ proposal: pid, measurements: made.length, list: made.slice(0, 60), status: 'pending review' });
    });

  /* ---------- revising ---------- */

  tool(server, 'edit_shape', 'Change a pending measurement: move it to another item of the same kind, replace its points, or set its room label. Approved measurements are a person\'s and are refused.',
    { id: z.string(), item: z.string().optional(), points: pts(1).optional(), room: z.string().optional(), rise_ft: z.number().min(0).max(500).nullable().optional().describe('A run of its own leg up, in place of its item\'s; null goes back to the item\'s'), drop_ft: z.number().min(0).max(500).nullable().optional(), as: z.enum(['area', 'deduct', 'length']).optional().describe('Turn an area into a cut-out of its item, or a cut-out back into an area. length turns an area\'s outline into a closed run, and area turns a run back into the area it encloses: both need item, since the measurement moves to an item of the other kind') }, async ({ id, item, points, room, rise_ft, drop_ft, as }) => {
      const s = pendingShape(id); let kind = s.kind === 'deduct' ? 'area' : s.kind;
      if (as === 'length' && kind === 'area') { if (!item) throw new Error('An area\'s outline as a run goes under a length item: give item.'); s.kind = 'linear'; s.closed = true; kind = 'linear'; s.origin.method += ', outline taken as a run'; }
      else if (as === 'area' && kind === 'linear') { if (!item) throw new Error('A run as the area it encloses goes under an area item: give item.'); if (s.pts.length < 3) throw new Error('A run needs at least three points to enclose an area.'); s.kind = 'area'; delete s.closed; delete s.rise; delete s.drop; delete s.lessFt; kind = 'area'; s.origin.method += ', run taken as the area it encloses'; }
      else if (as === 'length') { if (kind !== 'linear') throw new Error('A count cannot become a length.'); }
      else if (as) { if (kind !== 'area') throw new Error('Only an area can become a cut-out, or a cut-out an area. A run becomes an area with as "area" and an area item.'); s.kind = as; }
      if (points) { const need = s.kind === 'count' ? 1 : s.kind === 'linear' ? 2 : 3; if (points.length < need || (s.kind === 'count' && points.length !== 1)) throw new Error('A ' + (s.kind === 'linear' ? 'length' : s.kind) + ' needs ' + (s.kind === 'count' ? 'exactly one point.' : 'at least ' + need + ' points.')); s.pts = points; s.origin.method += ', points replaced'; }
      if (item) s.condId = itemFor(item, kind).id;
      if (room !== undefined) { if (room.trim()) s.tag = room.trim(); else delete s.tag; }
      if (rise_ft !== undefined || drop_ft !== undefined) { if (s.kind !== 'linear') throw new Error('Rise and drop apply to a length.'); if (rise_ft === null) delete s.rise; else if (rise_ft !== undefined) s.rise = rise_ft; if (drop_ft === null) delete s.drop; else if (drop_ft !== undefined) s.drop = drop_ft; }
      const q = qtyOf(s);
      return text({ id: s.id, item: P().conditions.find((c) => c.id === s.condId).name, quantity: q == null ? 'no scale' : round(q), unit: unitOf(s), room: s.tag || undefined, status: 'pending review' });
    });

  tool(server, 'duplicate_item', 'Make a twin of an item: the same finish measured somewhere else (another floor, another phase). The twin takes every rate later changed on the original until that rate is changed on the twin itself.',
    { item: z.string(), new_name: z.string().optional() }, async ({ item, new_name }) => {
      const o = itemNamed(item), root = o.twinOf && P().conditions.find((q) => q.id === o.twinOf) || o; let n = 2, name = (new_name || '').trim();
      if (name && P().conditions.some((q) => q.name.toLowerCase() === name.toLowerCase())) throw new Error('An item named "' + name + '" already exists.');
      if (!name) do { name = root.name + ' (' + n++ + ')'; } while (P().conditions.some((q) => q.name === name));
      const t = JSON.parse(JSON.stringify(root)); t.id = uid(); t.name = name; t.twinOf = root.id; t.own = {}; t.hidden = false; t.color = ctx.COLORS[P().conditions.length % ctx.COLORS.length];
      P().conditions.push(t);
      return text({ item: t.name, follows: root.name, kind: t.kind });
    });

  tool(server, 'split_item', 'Move some of an item\'s pending measurements to a new item with the same rates: by sheet, or by their ids. For when one item turns out to be two finishes.',
    { item: z.string(), new_name: z.string(), sheet: z.number().int().optional(), ids: z.array(z.string()).optional() }, async ({ item, new_name, sheet, ids }) => {
      const src = itemNamed(item), sid = sheet ? sheetOf(sheet).id : null;
      if (!sid && !(ids && ids.length)) throw new Error('Say which measurements to move: a sheet, or their ids.');
      if (P().conditions.some((q) => q.name.toLowerCase() === new_name.trim().toLowerCase())) throw new Error('An item named "' + new_name + '" already exists. Use edit_shape to move measurements into it.');
      const move = P().shapes.filter((s) => s.condId === src.id && (!sid || s.sheetId === sid) && (!ids || ids.indexOf(s.id) >= 0));
      if (!move.length) throw new Error('None of ' + src.name + '\'s measurements match that.');
      const locked = move.filter((s) => s.approved);
      if (locked.length) throw new Error(locked.length + ' of those were approved by a person, so they are not moved. Split only pending measurements.');
      const t = JSON.parse(JSON.stringify(src)); t.id = uid(); t.name = new_name.trim(); delete t.twinOf; delete t.own; t.color = ctx.COLORS[P().conditions.length % ctx.COLORS.length];
      P().conditions.push(t); move.forEach((s) => { s.condId = t.id; });
      return text({ moved: move.length, to: t.name, left_in: src.name, remaining: P().shapes.filter((s) => s.condId === src.id).length });
    });

  tool(server, 'edit_materials', 'Set what one unit of an item is made of: each part with how much of it one unit takes and what one of it costs. The item\'s material rate becomes the sum of its parts. An empty list goes back to a flat rate.',
    { item: z.string(), parts: z.array(z.object({ name: z.string().min(1), per_unit: z.number().positive(), cost_each: z.number().min(0), unit: z.string().max(20).optional().describe('What the part is bought in: gal, bag, roll'), whole_units: z.boolean().optional().describe('Bought rounded up to whole units (a pail, a bag). false takes the rounding off'), pack_size: z.number().positive().optional().describe('Bought in packs of this many units, rounded up to whole packs'), note: z.string().max(200).optional() })).max(40) }, async ({ item, parts }) => {
      const c = itemNamed(item);
      const old = c.parts || [];
      c.parts = parts.map((p) => { const was = old.find((q) => q.name.toLowerCase() === p.name.trim().toLowerCase()); const o = Object.assign({}, was || {}, { id: was ? was.id : uid(), name: p.name.trim(), factor: p.per_unit, cost: p.cost_each }); if (p.unit !== undefined) o.unit = p.unit.trim(); if (p.note !== undefined) o.note = p.note.trim(); if (p.pack_size !== undefined) o.pack = p.pack_size; else if (p.whole_units === true) o.pack = o.pack > 0 ? o.pack : 1; else if (p.whole_units === false) delete o.pack; return o; });
      const rate = c.parts.reduce((t, p) => t + p.factor * p.cost, 0);
      return text({ item: c.name, parts: c.parts.length, material_rate_per_unit: round(rate, 4), unit: c.kind === 'area' ? 'SF' : c.kind === 'count' ? 'EA' : c.priceBy === 'SF' ? 'wall SF' : 'LF' });
    });

  tool(server, 'list_markups', 'The notes, clouds, highlights and dimension lines on the sheets, with ids. Markups are never counted in a quantity.',
    { sheet: z.number().int().optional(), item: z.string().optional().describe('Only markups attached to this item') }, async ({ sheet, item }) => {
      const sid = sheet ? sheetOf(sheet).id : null, cid = item ? itemNamed(item).id : null, list = (P().marks || []).filter((m) => (!sid || m.sheetId === sid) && (!cid || m.condId === cid));
      const nameOf = (id) => { const c = P().conditions.find((q) => q.id === id); return c ? c.name : undefined; };
      return text({ count: list.length, markups: list.map((m) => ({ id: m.id, sheet: sheetNo(m.sheetId), kind: m.kind === 'hilite' && m.box ? 'box' : m.kind, text: m.text || undefined, points: m.pts, radius: m.r || undefined, item: m.condId ? nameOf(m.condId) : undefined, made_by: m.by || 'a person' })) });
    });

  tool(server, 'delete_markup', 'Remove a markup this agent connection made. A person\'s markups are left alone.',
    { id: z.string() }, async ({ id }) => {
      const m = (P().marks || []).find((q) => q.id === id);
      if (!m) throw new Error('No markup with that id. list_markups gives the ids.');
      if (m.by !== 'agent') throw new Error('That markup was made by a person, so it is not removed.');
      P().marks = P().marks.filter((q) => q.id !== id);
      return text({ removed: id, markups_left: P().marks.length });
    });

  tool(server, 'mark_verdict', 'Leave a verdict on one measurement for the person reviewing: "ok" when you have checked it against the drawing, "doubt" with the reason when something looks wrong. It shows beside the measurement in the app\'s Review list and changes nothing else. "clear" removes your verdict.',
    { id: z.string(), verdict: z.enum(['ok', 'doubt', 'clear']), note: z.string().max(200).optional() }, async ({ id, verdict, note }) => {
      const s = P().shapes.find((q) => q.id === id); if (!s) throw new Error('No measurement with that id.');
      if (verdict === 'doubt' && !(note || '').trim()) throw new Error('A doubt needs its reason, so the reviewer knows what to look at.');
      P().verdicts = (P().verdicts || []).filter((v) => v.shapeId !== id);
      if (verdict !== 'clear') P().verdicts.push({ id: uid(), shapeId: id, verdict, note: (note || '').trim(), by: 'agent', at: new Date().toISOString().slice(0, 16) });
      return text({ id, verdict: verdict === 'clear' ? 'cleared' : verdict, verdicts_in_project: P().verdicts.length });
    });

  tool(server, 'undo_last', 'Take back the last change this session made to the takeoff (a measurement, an edit, a markup, a layer or scale change). Call it again to go further back. Files already written are not unwritten.',
    { steps: z.number().int().min(1).max(40).optional().describe('How many changes to step back over. Default 1') }, async ({ steps }) => {
      if (!history.length) throw new Error('Nothing to undo in this session.');
      const tools = []; let h = null;
      for (let i = 0; i < (steps || 1) && history.length; i++) { h = history.pop(); tools.push(h.tool); }
      state.project = JSON.parse(h.before); state.sheets.forEach((sh) => { sh.mask = null; });
      await ctx.reapplyLayers();
      return text({ undone: tools.length === 1 ? tools[0] : tools, steps: tools.length, measurements_now: state.project.shapes.length, more_to_undo: history.length });
    });

  tool(server, 'propose_item_edit', 'Suggest a change to an item\'s name or rates without making it: the change is held and shown in the app\'s Review tab, where a person accepts or rejects it. Use this for any item a person set up or priced; edit_item is for items this session created.',
    { item: z.string(), note: z.string().min(3).max(300), name: z.string().optional(), waste_pct: z.number().min(0).max(100).optional(), material_rate: z.number().min(0).optional(), labour_rate: z.number().min(0).optional(),
      height_ft: z.number().min(0).max(60).optional(), multiplier: z.number().int().min(1).max(500).optional(), bid_as: z.string().optional(), rise_ft: z.number().min(0).max(500).optional().describe('A length item: the leg up every run adds'), drop_ft: z.number().min(0).max(500).optional(),
      price_by: z.enum(['SF', 'SY', 'LF', 'EA']).optional().describe('The unit the item is priced in') ,
      roll: ctx.ROLL_ARG.nullable().optional().describe('Roll goods for an area item, as in edit_item; null takes them off'), priced_by_sy: z.boolean().optional() }, async (a) => {
      const c = itemNamed(a.item), ch = {};
      if (a.name !== undefined) ch.name = a.name.trim(); if (a.waste_pct !== undefined) ch.wastePct = a.waste_pct; if (a.material_rate !== undefined) ch.matCost = a.material_rate; if (a.labour_rate !== undefined) ch.labCost = a.labour_rate;
      if (a.height_ft !== undefined) { if (c.kind !== 'linear') throw new Error('A height applies to a length item.'); ch.height = a.height_ft; } if (a.roll !== undefined) { if (c.kind !== 'area') throw new Error('Roll goods apply to an area item.'); ch.roll = a.roll === null ? null : ctx.rollFrom(a.roll, c.roll); } if (a.priced_by_sy !== undefined) { if (c.kind !== 'area') throw new Error('Square yards apply to an area item.'); ch.sy = a.priced_by_sy; }
      if (a.multiplier !== undefined) ch.times = a.multiplier; if (a.bid_as !== undefined) ch.alt = a.bid_as.trim();
      if (a.rise_ft !== undefined || a.drop_ft !== undefined) { if (c.kind !== 'linear') throw new Error('Rise and drop apply to a length item.'); if (a.rise_ft !== undefined) ch.rise = a.rise_ft; if (a.drop_ft !== undefined) ch.drop = a.drop_ft; }
      if (a.price_by !== undefined) { const ok = c.kind === 'area' ? ['SF', 'SY'] : c.kind === 'linear' ? ['LF', 'SF'] : ['EA']; if (ok.indexOf(a.price_by) < 0) throw new Error(c.name + ' is priced by ' + ok.join(' or ') + '.'); ch.priceBy = a.price_by; }
      Object.keys(ch).forEach((k) => { if (JSON.stringify(c[k] === undefined ? null : c[k]) === JSON.stringify(ch[k])) delete ch[k]; });
      if (!Object.keys(ch).length) throw new Error('Nothing in that differs from the item as it stands.');
      const e = { id: 'e' + uid(), item: c.id, changes: ch, note: a.note.trim(), by: 'agent', at: new Date().toISOString().slice(0, 16) };
      (P().itemEdits = P().itemEdits || []).push(e);
      return text({ held: e.id, item: c.name, would_change: ch, status: 'waiting for a person to accept or reject in the app' });
    });

  tool(server, 'withdraw_proposal', 'Take back something proposed in this session and not yet decided: a proposal from propose_takeoff (its pending measurements are removed; any a person already approved stay) or a held change from propose_item_edit.',
    { id: z.string() }, async ({ id }) => {
      const e = (P().itemEdits || []).find((q) => q.id === id);
      if (e) { P().itemEdits = P().itemEdits.filter((q) => q.id !== id); return text({ withdrawn: id, kind: 'held item change' }); }
      const pr = (P().proposals || []).find((q) => q.id === id);
      if (!pr) throw new Error('No proposal or held change with that id.');
      const mine = P().shapes.filter((s) => s.proposal === id), kept = mine.filter((s) => s.approved).length;
      P().shapes = P().shapes.filter((s) => s.proposal !== id || s.approved); P().proposals = P().proposals.filter((q) => q.id !== id);
      return text({ withdrawn: id, kind: 'takeoff proposal', measurements_removed: mine.length - kept, kept_because_approved: kept || undefined });
    });

  /* ---------- RFIs ---------- */

  tool(server, 'create_rfi', 'Draft a request for information for the log: one clear question, with the sheet it concerns. run_checks returns ready-made wording for what it finds. The RFI is a draft until a person sends it.',
    { question: z.string().min(10).max(1200), sheet: z.number().int().optional(), markup_ids: z.array(z.string()).max(20).optional().describe('Markups (a cloud, a note) that show what the question is about') }, async ({ question, sheet, markup_ids }) => {
      const sh = sheet ? sheetOf(sheet) : null, no = P().rfis.reduce((n, r) => Math.max(n, r.no || 0), 0) + 1;
      if (P().rfis.some((r) => r.question.trim().toLowerCase() === question.trim().toLowerCase())) throw new Error('That question is already in the log.');
      const r = { id: uid(), no, sheet: sh ? (metaOf(sh).label || 'sheet ' + sh.n) : '', question: question.trim(), status: 'Draft', by: 'agent', date: new Date().toISOString().slice(0, 10) };
      if (markup_ids && markup_ids.length) { const missing = markup_ids.filter((id) => !(P().marks || []).some((m) => m.id === id)); if (missing.length) throw new Error('No markup with id ' + missing[0] + '. list_markups gives the ids.'); r.marks = markup_ids.slice(); }
      P().rfis.push(r);
      return text({ rfi: no, id: r.id, sheet: r.sheet || undefined, status: r.status });
    });

  tool(server, 'list_rfis', 'The RFI log: each with its number, sheet, question, status and answer if it has one.',
    {}, async () => text({ count: P().rfis.length, rfis: P().rfis.map((r) => ({ rfi: r.no, id: r.id, sheet: r.sheet || undefined, question: r.question, status: r.status, answer: r.answer || undefined })) }));

  tool(server, 'resolve_rfi', 'Record the answer to an RFI and mark it answered, so the log shows what was decided and where it came from.',
    { rfi: z.number().int(), answer: z.string().min(2).max(1200), source: z.string().max(200).optional().describe('Where the answer came from: an addendum number, an email, a sheet') }, async ({ rfi, answer, source }) => {
      const r = P().rfis.find((q) => q.no === rfi); if (!r) throw new Error('No RFI ' + rfi + ' in the log.');
      r.answer = answer.trim() + (source ? ' (' + source.trim() + ')' : ''); r.status = 'Answered';
      return text({ rfi: r.no, status: r.status, answer: r.answer });
    });

  /* ---------- handing off ---------- */

  tool(server, 'import_takeoff', 'Bring another .takeoff.json into this session: its items, measurements, scales, schedules, RFIs and markups. Matching items are combined and anything already here is skipped. Pending stays pending and approved stays approved. The sheets must be the same PDFs opened in the same order.',
    { path: z.string() }, async ({ path: file }) => {
      file = outPath(file);
      if (!fs.existsSync(file)) throw new Error('No file at that path.');
      let other; try { other = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (e) { throw new Error('That file is not JSON.'); }
      if (!other || other.v !== 1 || !Array.isArray(other.shapes) || !Array.isArray(other.conditions)) throw new Error('That file is not a takeoff project.');
      const known = {}; state.sheets.forEach((sh) => { known[sh.id] = 1; });
      const strangers = other.shapes.filter((s) => !known[s.sheetId]).length;
      const r = C.mergeProjects(P(), other, path.basename(file));
      await ctx.reapplyLayers();
      return text(Object.assign({ merged_from: path.basename(file) }, r, { on_sheets_not_open: strangers || undefined }));
    });

  tool(server, 'export_report', 'Write the takeoff as a CSV: totals per item, then every measurement with its sheet, quantity, status, how it was made and its room; or, with by_room, the floor-by-room table (a row per room per sheet, a column per finish). Pending work is listed as pending and left out of totals. Units can be metric.',
    { path: z.string(), units: z.enum(['imperial', 'metric']).optional(), by_room: z.boolean().optional(), include_pending_in_totals: z.boolean().optional(), overwrite: z.boolean().optional(), project_name: z.string().max(120).optional().describe('A project name to head the report with; the project\'s own name if absent') }, async ({ path: out, units, by_room, include_pending_in_totals, overwrite, project_name }) => {
      out = outPath(out);
      safeWrite(out, 'csv', overwrite);
      const sys = units === 'metric' ? 'metric' : 'imperial', shapes = include_pending_in_totals ? JSON.parse(JSON.stringify(P().shapes)).map((s) => Object.assign(s, { approved: true })) : P().shapes;
      const esc = (v) => { v = v === null || v === undefined ? '' : String(v); if (/^[=+\-@\t]/.test(v) && isNaN(Number(v))) v = '\'' + v; return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
      const label = (id) => { const sh = ctx.sheetById(id); return sh ? (metaOf(sh).label || 'sheet ' + sh.n) : id; };
      let rows;
      if (by_room) {
        const t = C.roomsTable(P().conditions, shapes, uppOf, label), k = C.unitOut('SF', sys);
        rows = [['Sheet', 'Room'].concat(t.items.map((i) => i.name + ' (' + k.unit + ')')).concat(['Total (' + k.unit + ')'])];
        t.sheets.forEach((s) => { t.rows.filter((r) => r.sheetId === s.sheetId).forEach((r) => rows.push([r.sheet, r.room || '(no room label)'].concat(t.items.map((i) => r.cells[i.id] ? (r.cells[i.id] * k.k).toFixed(2) : '')).concat([(r.total * k.k).toFixed(2)]))); rows.push([s.sheet, 'Sheet total'].concat(t.items.map(() => '')).concat([(s.total * k.k).toFixed(2)])); });
        if (!t.rows.length) throw new Error('No ' + (include_pending_in_totals ? '' : 'approved ') + 'areas to lay out by room. An agent\'s work is pending until a person approves it: pass include_pending_in_totals to see it as it would read once approved.');
      } else {
        const ls = C.convertLines(C.rollup(P().conditions, shapes, uppOf, P().trades), sys);
        rows = [['Item', 'Kind', 'Quantity', 'Unit', 'Waste %', 'With waste', 'Material', 'Labour', 'Total', 'Pending measurements']];
        ls.forEach((l) => rows.push([l.name, l.kind, l.qty.toFixed(2), l.unit, l.wastePct, l.order.toFixed(2), l.material.toFixed(2), l.labour.toFixed(2), l.total.toFixed(2), P().shapes.filter((s) => s.condId === l.id && !s.approved).length]));
        rows.push([]); rows.push(['Sheet', 'Item', 'Kind', 'Quantity', 'Unit', 'Status', 'How it was made', 'Room', 'Agent verdict']);
        P().shapes.forEach((s) => { const c = P().conditions.find((q) => q.id === s.condId), q = qtyOf(s), u = C.unitOut(unitOf(s), sys), v = (P().verdicts || []).find((x) => x.shapeId === s.id);
          rows.push([label(s.sheetId), c ? c.name : '', s.kind, q == null ? '' : (q * u.k).toFixed(2), u.unit, s.approved ? 'approved' : 'pending', (s.origin && s.origin.method) || '', s.tag || '', v ? v.verdict + (v.note ? ': ' + v.note : '') : '']); });
      }
      const titled = (project_name && project_name.trim()) || ''; if (titled) rows.unshift(['Project', titled], []);       // only when asked: a report read by a script keeps its first row
      fs.writeFileSync(out, rows.map((r) => r.map(esc).join(',')).join('\r\n') + '\r\n');
      return text({ saved: out, project_name: titled || null, rows: rows.length, units: sys, totals_include_pending: !!include_pending_in_totals });
    });

  tool(server, 'export_dxf', 'Write the measured shapes as a DXF drawing for CAD: one layer per item, areas and closed runs as closed polylines, open runs as open ones, counts as points, in feet (or metres) at each sheet\'s scale. Sheets are set side by side. Shapes on sheets with no scale are left out and counted.',
    { path: z.string(), metric: z.boolean().optional(), approved_only: z.boolean().optional(), overwrite: z.boolean().optional(), sheet: z.number().int().optional().describe('Only this sheet') }, async ({ path: out, metric, approved_only, overwrite, sheet }) => {
      out = outPath(out);
      safeWrite(out, 'dxf', overwrite);
      const only = sheet ? sheetOf(sheet) : null, sheetsOut = (only ? [only] : state.sheets.concat(ctx.stitched())).map((sh) => ({ id: sh.id, w: sh.w, h: sh.h }));
      const r = C.takeoffDxf(P().conditions, P().shapes.filter((s) => s.kind !== 'deduct' && (!only || s.sheetId === only.id)), uppOf, sheetsOut, { metric: !!metric, approvedOnly: !!approved_only });
      if (!r.written) throw new Error('Nothing to write: no measurements on a sheet with a scale' + (approved_only ? ' have been approved' : '') + '.');
      fs.writeFileSync(out, r.text);
      return text({ saved: out, shapes_written: r.written, left_out_no_scale: r.skipped || undefined, units: metric ? 'metres' : 'feet', layers: P().conditions.length });
    });
};
