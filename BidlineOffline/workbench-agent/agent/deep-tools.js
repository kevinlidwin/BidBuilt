/* Deep flooring and outline editing on the agent connection (src/deep.js): tile laid out piece by piece in an item's
 * rooms, stairs from flights drawn as rectangles and the plan's note, a shower or tub surround for each count, an
 * area parted in two, and two areas joined. The trade tools' rules hold here too: figures are reported with what they
 * assume, apply writes supporting-material rows on the item and replaces only the rows this tool wrote before, and any
 * shape a tool makes lands pending. An area a person approved is never parted or joined. Feet and inches only.
 */
const D = require('../src/deep.js');

module.exports = function register(ctx) {
  const { tool, server, z, C, state, uppOf, addShape, text, round, sheetById } = ctx;
  const P = () => { if (!state.project) throw new Error('Open plans first.'); return state.project; };
  const need = (name, kind, what) => { const c = P().conditions.find((q) => q.name.toLowerCase() === String(name).toLowerCase() && q.kind === kind);
    if (!c) throw new Error('No ' + kind + ' item named "' + name + '" (' + what + '). Items so far: ' + (P().conditions.map((q) => q.name + ' (' + q.kind + ')').join(', ') || 'none')); return c; };
  const line = (c) => C.rollup(P().conditions, JSON.parse(JSON.stringify(P().shapes)).map((s) => Object.assign(s, { approved: true })), uppOf, P().trades).find((l) => l.id === c.id);
  const rows = (c, suite, list) => { const l = line(c), base = l && l.order > 0 ? l.order : 0;
    c.parts = C.suiteParts(c.parts, suite, base ? list.filter((r) => r.qty > 0).map((r) => ({ name: r.name, factor: r.qty / base })) : []);
    return c.parts.filter((p) => p.suite === suite).map((p) => p.name); };
  const r2 = (v) => round(v, 2);
  const roomFt = (sp) => { const u = uppOf(sp.sheetId, sp); if (!(u > 0)) return null; const ft = (p) => [p[0] * u, p[1] * u];
    const holes = P().shapes.filter((d) => { if (d.kind !== 'deduct' || d.sheetId !== sp.sheetId || d.condId !== sp.condId) return false; const c = C.centroid(d.pts); return C.pointInPoly(c[0], c[1], sp.pts); }).map((d) => d.pts.map(ft));
    return { u, ring: sp.pts.map(ft), holes }; };
  const layRoom = (rm, t, corner) => D.layWithBorder(rm.ring, rm.holes, { wIn: t.wIn, lIn: t.lIn, jointIn: t.jointIn, pattern: t.pattern, angle: t.angle, borderIn: t.borderIn, borderLenIn: t.borderLenIn, borderOffsetIn: t.borderOffsetIn, crumb: t.thin === false ? 0.002 : 0, balance: t.balance,
    origin: corner ? 'corner' : (t.origin ? [t.origin[0] * rm.u, t.origin[1] * rm.u] : null) });

  tool(server, 'tile_layout', 'Tile laid out piece by piece in the areas of one item, room by room: whole tiles, cut tiles, cuts under half a tile, slivers under 2 in., tiles needed, tiles and boxes to buy, grout by the chart formula grout makers print, an optional border course at the wall or set in from it (border_offset_in), and a cut sheet. offcuts: "all" uses an offcut for as long as a straight cut fits it, "once" uses the offcut of a straight cut one more time so a factory edge is kept, "none" takes every cut from a new tile. Large-format tile (a side of 24 in. or more, or both 15 in. or more) is figured 15% up before waste unless large_format_bump is false; attic_pct adds spare stock. The balanced start, for grid, the running bonds and the diagonal, has the fewest cuts under half a tile and then the most even cuts at opposite walls. For the diagonal, turn_deg replaces its 45 degrees. Patterns: ' + Object.keys(D.PATTERNS).join(', ') + '. start "balanced" picks the start with the fewest slivers and small cuts; "corner" puts a full tile at each room\'s first corner; "slivers" is the Workbench\'s own search for the fewest pieces under 2 in. For herringbone and basketweave "balanced" leaves the start at the sheet\'s zero. shape_id lays out that one area and leaves the item\'s other rooms on the layouts they already have; the totals always cover every room that has a layout. apply (default true) keeps the layout on each room, where the Workbench draws it, and writes tiles, boxes, grout and border rows on the item. Sizes are inches.',
    { item: z.string().describe('The area item whose rooms are tiled'), shape_id: z.string().optional(), tile_w_in: z.number().positive(), tile_l_in: z.number().positive(), joint_in: z.number().min(0).max(2).default(0.125), thickness_in: z.number().positive().max(3).default(0.375),
      pattern: z.enum(Object.keys(D.PATTERNS)).default('grid'), turn_deg: z.number().min(-180).max(180).default(0), start: z.enum(['balanced', 'corner', 'slivers']).default('balanced'), border_w_in: z.number().min(0).default(0), border_l_in: z.number().min(0).default(0),
      border_offset_in: z.number().min(0).default(0), per_box: z.number().int().min(0).default(0), waste_pct: z.number().min(0).max(100).default(5), offcuts: z.enum(['all', 'once', 'none']).default('all'), large_format_bump: z.boolean().default(true), count_thin_pieces: z.boolean().default(true), attic_pct: z.number().min(0).max(100).default(0), apply: z.boolean().default(true) },
    async (a) => {
      const c = need(a.item, 'area', 'the rooms to tile'), shapes = P().shapes.filter((s) => s.condId === c.id && s.kind === 'area');
      const one = a.shape_id ? shapes.find((s) => s.id === a.shape_id) : null; if (a.shape_id && !one) throw new Error('No area with that id on ' + c.name + '. list_shapes gives the ids.');
      const fresh = { wIn: a.tile_w_in, lIn: a.tile_l_in, jointIn: a.joint_in, pattern: a.pattern, angle: a.turn_deg, borderIn: a.border_w_in, borderLenIn: a.border_l_in, borderOffsetIn: a.border_offset_in, thickIn: a.thickness_in, perBox: a.per_box, wastePct: a.waste_pct, reuse: a.offcuts, bump: a.large_format_bump, thin: a.count_thin_pieces, atticPct: a.attic_pct, balance: a.start === 'slivers' ? 'slivers' : undefined };
      const tot = { rooms: 0, full: 0, cut: 0, slivers: 0, small: 0, off: 0, sf: 0, grout: 0, borderLF: 0, borderPieces: 0 }, bySize = {}, perRoom = [], keep = []; let cuts = [], unscaled = 0, bare = 0;
      shapes.forEach((sp) => {
        const mine = !one || sp.id === one.id, t = mine ? fresh : sp.tile; if (!t) { bare++; return; }
        const rm = roomFt(sp); if (!rm) { unscaled++; return; }
        const lay = layRoom(rm, t, mine && a.start === 'corner'); if (lay.error) throw new Error(lay.error);
        const od = D.orderTiles(lay, { wIn: t.wIn, lIn: t.lIn, reuse: t.reuse === undefined ? true : t.reuse, pattern: t.pattern });
        tot.rooms++; tot.full += lay.full; tot.cut += lay.cut; tot.slivers += lay.slivers; tot.small += lay.small; tot.off += od.fromOffcuts; tot.sf += lay.sf; tot.grout += lay.sf * D.groutChart(t.lIn, t.wIn, t.thickIn > 0 ? t.thickIn : 0.375, t.jointIn);
        if (lay.border) { tot.borderLF += lay.border.lf; tot.borderPieces += lay.border.pieces; }
        const k = t.wIn + ' x ' + t.lIn, g = bySize[k] = bySize[k] || { tile_in: k, tiles: 0, waste: t.wastePct || 0, attic: t.atticPct || 0, perBox: t.perBox || 0, bump: t.bump !== false && D.largeFormat(t.wIn, t.lIn) }; g.tiles += od.tiles;
        if (mine) { cuts = cuts.concat(lay.cuts); keep.push([sp, Object.assign({}, fresh, { origin: [lay.origin[0] / rm.u, lay.origin[1] / rm.u] })]); }
        perRoom.push({ shape_id: sp.id, sheet: (sheetById(sp.sheetId) || {}).n, whole: lay.full, cut: lay.cut, slivers: lay.slivers, tiles: od.tiles, start: mine ? lay.start : 'as laid out before', laid_out_now: mine });
      });
      if (!keep.length) throw new Error(unscaled ? 'None of those areas is on a sheet with a scale yet.' : 'Nothing is traced under ' + c.name + '.');
      const sizes = Object.keys(bySize).map((k) => { const g = bySize[k]; g.figured = g.bump ? Math.ceil(g.tiles * 1.15 - 1e-9) : g.tiles; g.buy = Math.ceil(g.figured * (1 + g.waste / 100) + g.figured * g.attic / 100 - 1e-9); g.boxes = g.perBox > 0 ? Math.ceil(g.buy / g.perBox) : 0; return g; });
      let wrote;
      if (a.apply) {
        keep.forEach(([sp, t]) => { sp.tile = t; });
        const list = []; sizes.forEach((g) => { list.push({ name: 'Tile ' + g.tile_in + ' in., each', qty: g.buy }); if (g.boxes) list.push({ name: 'Tile ' + g.tile_in + ' in., boxes of ' + g.perBox, qty: g.boxes }); });
        list.push({ name: 'Grout, lb', qty: tot.grout }, { name: 'Border course, LF', qty: tot.borderLF }, { name: 'Border pieces, each', qty: tot.borderPieces });
        wrote = rows(c, 'deep_tile', list);
      }
      return text({ item: c.name, rooms: tot.rooms, whole_tiles: tot.full, cut_tiles: tot.cut, cuts_under_half_a_tile: tot.small, slivers_under_2_in: tot.slivers, cuts_from_offcuts: tot.off, tile_face_sf: r2(tot.sf), grout_lb: r2(tot.grout),
        to_buy: sizes.map((g) => ({ tile_in: g.tile_in, tiles_needed: g.tiles, with_15_pct_for_large_format: g.bump ? g.figured : undefined, waste_pct: g.waste, tiles_to_buy: g.buy, boxes: g.boxes || undefined })),
        border: tot.borderLF > 0 ? { centre_line_lf: r2(tot.borderLF), pieces_each_wall_rounded_up: tot.borderPieces } : undefined, by_room: perRoom,
        cut_sheet: D.cutSheet(cuts, a.tile_w_in === a.tile_l_in).slice(0, 20).map((x) => ({ w_in: x.wIn, l_in: x.lIn, shaped: x.shaped || undefined, count: x.count })),
        not_laid_out: bare || undefined, on_sheets_with_no_scale: unscaled || undefined, rows_written: wrote, applied: a.apply,
        note: (a.count_thin_pieces ? 'Every piece is counted as a cut, however thin; count_thin_pieces false sets aside pieces under 0.2% of a tile.' : 'A piece smaller than 0.2% of a tile is counted as floor, not as a cut.') + ' A cut\'s size is what is left of the tile face less half a joint on each side.' + ' Pending areas are laid out too.' });
    });

  tool(server, 'stair_takeoff', 'Stairs. Each area of the item is one flight drawn as a rectangle on the stair plan: its short side is the clear width and its long side the run. Give the plan\'s own note (for example 19T @ 11" = 17\'-5" 20R @ 6.85") or the counts and sizes; risers default to one more than treads. Returns treads, risers, tread and riser SF, nosing LF (one a tread and one a landing), stair carpet by run for the carpet finishes ("hollywood" wraps under the nosing and takes wrap_in more a step), stringers, landings, and every flight whose drawn run is more than 5% off the note. apply (default true) writes the rows on the item.',
    { item: z.string().describe('The area item the flights are drawn on'), note: z.string().optional(), treads: z.number().int().positive().optional(), tread_in: z.number().positive().optional(), risers: z.number().int().positive().optional(), riser_in: z.number().positive().optional(),
      width_in: z.number().positive().optional().describe('Leave out to take each flight\'s width as drawn'), finish: z.enum(['waterfall', 'hollywood', 'hard']).default('hard'), wrap_in: z.number().min(0).default(2), stringer_sides: z.number().int().min(0).max(2).default(0),
      landings: z.number().int().min(0).default(0), landing_depth_ft: z.number().min(0).default(0), apply: z.boolean().default(true) },
    async (a) => {
      const c = need(a.item, 'area', 'the flights, each drawn as a rectangle'), n = a.note ? D.parseStairNote(a.note) : null;
      if (a.note && !n) throw new Error('That note could not be read as a stair note. Give treads, tread_in, risers and riser_in instead.');
      const base = { treads: a.treads || (n && n.treads), risers: a.risers || (n && n.risers), treadIn: a.tread_in || (n && n.treadIn), riserIn: a.riser_in || (n && n.riserIn), style: a.finish, wrapIn: a.wrap_in, stringerSides: a.stringer_sides };
      const sum = { treads: 0, risers: 0, treadSF: 0, riserSF: 0, nosingLF: 0, runnerLF: 0, runnerSF: 0, stringerLF: 0 }, flights = []; let wSum = 0, rule = 0;
      P().shapes.filter((s) => s.condId === c.id && s.kind === 'area').forEach((sp) => {
        const u = uppOf(sp.sheetId, sp), fr = u > 0 ? D.flightRect(sp.pts) : null; if (!fr) return;
        const wI = a.width_in > 0 ? a.width_in : fr.width * u * 12, m = D.stairMetrics(Object.assign({}, base, { widthIn: wI })); if (m.error) throw new Error(m.error);
        Object.keys(sum).forEach((k) => { sum[k] += m[k]; }); wSum += wI; rule = m.ruleIn;
        const drawn = fr.run * u; flights.push({ shape_id: sp.id, width_in: r2(wI), run_drawn_ft: r2(drawn), run_noted_ft: r2(m.runFt), run_matches_note: Math.abs(drawn - m.runFt) <= 0.05 * m.runFt });
      });
      if (!flights.length) throw new Error('No flight is drawn under ' + c.name + ' on a sheet with a scale. Draw each flight as a rectangle first.');
      const land = a.landing_depth_ft > 0 ? a.landings : 0, lw = wSum / flights.length / 12, landSF = land * a.landing_depth_ft * lw, carpet = a.finish !== 'hard';
      sum.nosingLF += land * lw; sum.runnerLF += land * a.landing_depth_ft; sum.runnerSF += landSF;
      let wrote;
      if (a.apply) wrote = rows(c, 'deep_stairs', [{ name: 'Treads, each', qty: sum.treads }, { name: 'Risers, each', qty: sum.risers }].concat(carpet ? [{ name: 'Stair carpet, SF', qty: sum.runnerSF }] : [{ name: 'Treads, SF', qty: sum.treadSF }, { name: 'Risers, SF', qty: sum.riserSF }, { name: 'Nosing, LF', qty: sum.nosingLF }, { name: 'Landings, SF', qty: landSF }],
        [{ name: 'Stringers or skirts, LF', qty: sum.stringerLF }]));
      return text({ item: c.name, flights: flights.length, treads: sum.treads, risers: sum.risers, tread_sf: r2(sum.treadSF), riser_sf: r2(sum.riserSF), nosing_lf: r2(sum.nosingLF), carpet_run_lf: carpet ? r2(sum.runnerLF) : undefined, carpet_sf: carpet ? r2(sum.runnerSF) : undefined,
        stringer_lf: sum.stringerLF > 0 ? r2(sum.stringerLF) : undefined, landings: land || undefined, landing_sf: land ? r2(landSF) : undefined, by_flight: flights, read_from_note: n || undefined,
        two_risers_and_a_tread_in: r2(rule), outside_the_usual_24_to_25_in: rule < 24 || rule > 25.5 || undefined, rows_written: wrote, applied: a.apply });
    });

  tool(server, 'surround_takeoff', 'A shower or tub surround for each count of an item, from one surround\'s sizes: wall tile SF (niche sides and bench faces included), floor tile SF for a tiled pan, curb tile, waterproofing over every wet face, seam band LF (inside corners, the pan line, curb, niche rim, bench), edge trim LF and drains. Give a wall tile size and the walls are also laid out piece by piece, each wall on its own. Plain surfaces and edges only: a brand\'s kit by part number is not worked out. apply (default true) writes the rows on the item.',
    { item: z.string().describe('The count item with one count per surround'), back_ft: z.number().positive(), left_ft: z.number().min(0).default(0), right_ft: z.number().min(0).default(0), height_ft: z.number().positive(), base: z.enum(['pan', 'tub', 'none']).default('pan'),
      pan_depth_ft: z.number().min(0).default(0), curb_ft: z.number().min(0).default(0), niches: z.number().int().min(0).default(0), niche_w_in: z.number().positive().default(12), niche_h_in: z.number().positive().default(24), niche_d_in: z.number().positive().default(3.5),
      bench_ft: z.number().min(0).default(0), open_ends: z.number().int().min(0).max(2).default(2), top_open: z.boolean().default(true), wall_tile_w_in: z.number().positive().optional(), wall_tile_l_in: z.number().positive().optional(), wall_tile_joint_in: z.number().min(0).default(0.125), membrane_roll_w_in: z.number().positive().optional().describe('Give a sheet membrane roll width to get a cut plan: drops on the walls and length off the roll'), membrane_roll_l_ft: z.number().min(0).default(0), membrane_lap_in: z.number().min(0).default(2), apply: z.boolean().default(true) },
    async (a) => {
      const c = need(a.item, 'count', 'one count per surround'), n = P().shapes.filter((s) => s.condId === c.id && s.kind === 'count').length;
      if (!n) throw new Error('Nothing is counted under ' + c.name + '. Place one count per surround first.');
      const so = { backFt: a.back_ft, leftFt: a.left_ft, rightFt: a.right_ft, heightFt: a.height_ft, base: a.base, panDepthFt: a.pan_depth_ft, curbFt: a.curb_ft, niches: a.niches, nicheWIn: a.niche_w_in, nicheHIn: a.niche_h_in, nicheDIn: a.niche_d_in, benchFt: a.bench_ft, openEnds: a.open_ends, topOpen: a.top_open };
      const m = D.showerMetrics(so); if (m.error) throw new Error(m.error);
      let wt = null; if (a.wall_tile_w_in && a.wall_tile_l_in) { wt = D.surroundTiles(so, { wIn: a.wall_tile_w_in, lIn: a.wall_tile_l_in, jointIn: a.wall_tile_joint_in, reuse: true }); if (wt.error) throw new Error(wt.error); }
      const list = [['Wall tile, SF', m.wallTileSF], ['Floor tile, SF', m.floorTileSF], ['Curb tile, SF', m.curbTileSF], ['Waterproofing, SF', m.waterproofSF], ['Seam band, LF', m.seamLF], ['Edge trim, LF', m.trimLF], ['Drains, each', m.drains]].map((r) => ({ name: r[0], qty: r[1] * n }));
      if (wt) list.push({ name: 'Wall tiles ' + a.wall_tile_w_in + ' x ' + a.wall_tile_l_in + ' in., each', qty: wt.tiles * n });
      let mp = null; if (a.membrane_roll_w_in) { mp = D.membranePlan(so, { rollWIn: a.membrane_roll_w_in, rollLFt: a.membrane_roll_l_ft, lapIn: a.membrane_lap_in }); if (mp.error) throw new Error(mp.error); list.push({ name: 'Sheet membrane, LF', qty: mp.lf * n }); if (a.membrane_roll_l_ft > 0) list.push({ name: 'Sheet membrane rolls, each', qty: Math.ceil(mp.lf * n / a.membrane_roll_l_ft - 1e-9) }); }
      const wrote = a.apply ? rows(c, 'deep_shower', list) : undefined;
      return text({ item: c.name, surrounds: n, each: { wall_tile_sf: r2(m.wallTileSF), floor_tile_sf: r2(m.floorTileSF), curb_tile_sf: r2(m.curbTileSF), waterproofing_sf: r2(m.waterproofSF), seam_band_lf: r2(m.seamLF), edge_trim_lf: r2(m.trimLF), drains: m.drains,
          wall_tiles: wt ? { whole: wt.full, cut: wt.cut, slivers: wt.slivers, tiles: wt.tiles, by_wall: wt.walls.map((w) => ({ wall: w.name, whole: w.full, cut: w.cut })) } : undefined,
          membrane: mp ? { drops_on_the_walls: mp.drops, each_drop_ft: r2(mp.dropFt), off_the_roll_lf: r2(mp.lf), for_pan_curb_and_bench_lf: r2(mp.flatLF) } : undefined },
        all: list.map((r) => ({ name: r.name, qty: r2(r.qty) })), rows_written: wrote, applied: a.apply, note: wt ? 'Niche and bench faces are in the wall tile area, not in the piece count.' : undefined });
    });

  const pending = (id) => { const s = P().shapes.find((q) => q.id === id); if (!s) throw new Error('No measurement with the id ' + id + '. list_shapes gives the ids.'); if (s.kind !== 'area') throw new Error('That measurement is not an area.');
    if (s.approved) throw new Error('That area was approved by a person, so it is not changed. Ask them, or leave a verdict on it.'); return s; };
  const drop = (ids) => { state.project.shapes = P().shapes.filter((q) => ids.indexOf(q.id) < 0); };

  tool(server, 'split_area', 'Part a pending area in two along a straight line. Give two points in sheet coordinates, one each side of where it should part: the line through them is carried to the outline both ways. The area is replaced by two pending areas on the same item. An area a person approved is left alone.',
    { id: z.string(), a: z.array(z.number()).length(2), b: z.array(z.number()).length(2) },
    async (x) => {
      const s = pending(x.id), r = D.splitRing(s.pts, x.a, x.b); if (r.error) throw new Error(r.error);
      const sh = sheetById(s.sheetId), cond = P().conditions.find((q) => q.id === s.condId), u = uppOf(s.sheetId, s) || 0;
      drop([s.id]);
      const made = r.rings.map((ring) => addShape(sh, cond, 'area', ring, 'one part of an area parted in two', s.upp ? { upp: s.upp, viewScale: s.viewScale } : undefined));
      return text({ replaced: s.id, parts: made.map((m) => ({ id: m.id, sf: u ? r2(D.areaOf(m.pts) * u * u) : null })), pending: true });
    });

  tool(server, 'join_areas', 'Join two pending areas of one item into one. They must share an edge or face each other across a wall no thicker than max_gap_ft, side by side for at least half a foot. The strip of wall between them where they meet is inside the new outline unless leave_wall_out is true, which adds it as a pending deduct so the net stays the two rooms. Areas a person approved are left alone.',
    { id: z.string(), with_id: z.string(), max_gap_ft: z.number().min(0).max(3).default(1), leave_wall_out: z.boolean().default(false) },
    async (x) => {
      const a = pending(x.id), b = pending(x.with_id); if (a.id === b.id) throw new Error('Those are the same area.');
      if (a.condId !== b.condId) throw new Error('Those two areas are on different items. Move one first (edit_shape), then join them.');
      if (a.sheetId !== b.sheetId) throw new Error('Those two areas are on different sheets.');
      const u = uppOf(a.sheetId, a); if (!(u > 0)) throw new Error('That sheet has no scale yet, so a wall\'s thickness cannot be judged. Set the scale first.');
      const r = D.mergeRings(a.pts, b.pts, x.max_gap_ft / u, 0.5 / u); if (r.error) throw new Error(r.error);
      const sh = sheetById(a.sheetId), cond = P().conditions.find((q) => q.id === a.condId), extra = a.upp ? { upp: a.upp, viewScale: a.viewScale } : undefined;
      drop([a.id, b.id]);
      const made = addShape(sh, cond, 'area', r.ring, 'two areas joined', extra), strip = r.strip * u * u;
      const ded = x.leave_wall_out && r.strip > 1e-9 ? addShape(sh, cond, 'deduct', r.stripRing, 'the wall between two joined areas, left out', extra) : null;
      return text({ replaced: [a.id, b.id], id: made.id, sf: r2(D.areaOf(made.pts) * u * u), wall_strip_sf: r2(strip), wall_strip: strip > 0.005 ? (ded ? 'left out as the pending deduct ' + ded.id : 'inside the new outline; pass leave_wall_out to keep it out') : 'none: they shared an edge', pending: true });
    });
};
