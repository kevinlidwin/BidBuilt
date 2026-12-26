/* Trade suites on the agent connection: what a trade derives from what was traced (src/core.js tradeRoof and the rest).
 * Each tool reports its figures with every allowance named, and with apply (the default) writes the derived quantities
 * on the item as supporting-material rows, so they land in the report and the estimate. Rows a suite wrote before are
 * replaced on a re-run; rows a person added are left alone. Derived shapes (deducts, mullion lines) land pending.
 * The tool names and arguments follow OpenTakeoff's published suite tools. Lengths are feet and inches, or metric with
 * units: "metric" (the _m and _mm arguments, and a result in metres and square metres). With draw, a quantity that follows
 * traced work (wall angle, drip edge, starter, cap, fascia, trim, sealant) is drawn on the sheet, pending, not written as a row. */
module.exports = function register(ctx) {
  const { tool, server, z, C, state, sheetOf, uppOf, itemFor, addShape, text, round } = ctx;
  const P = () => { if (!state.project) throw new Error('Open plans first.'); return state.project; };
  const find = (name, kind) => P().conditions.find((q) => q.name.toLowerCase() === String(name).toLowerCase() && (!kind || q.kind === kind));
  const need = (name, kind, what) => { const c = find(name, kind); if (!c) throw new Error('No ' + kind + ' item named "' + name + '" (' + what + '). Trace it under that name first, or pass the name you used. Items so far: ' + (P().conditions.map((q) => q.name + ' (' + q.kind + ')').join(', ') || 'none')); return c; };
  const shapesOf = (c, kind) => P().shapes.filter((s) => s.condId === c.id && s.kind === (kind || c.kind) && uppOf(s.sheetId, s));
  const unscaled = (c) => P().shapes.filter((s) => s.condId === c.id && s.kind !== 'count' && !uppOf(s.sheetId, s)).length;
  const sf = (s) => { const u = uppOf(s.sheetId, s); return C.polyArea(s.pts) * u * u; };
  const lf = (s) => C.pathLength(s.pts, !!s.closed) * uppOf(s.sheetId, s);
  const planLF = (name) => { const c = find(name, 'linear'); return c ? shapesOf(c).reduce((t, s) => t + lf(s), 0) : 0; };
  const box = (s) => { const u = uppOf(s.sheetId, s), xs = s.pts.map((p) => p[0]), ys = s.pts.map((p) => p[1]); return { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys), w: (Math.max(...xs) - Math.min(...xs)) * u, h: (Math.max(...ys) - Math.min(...ys)) * u }; };
  /** The item's order quantity with everything measured counted (an agent's work is all pending). */
  const line = (c) => C.rollup(P().conditions, JSON.parse(JSON.stringify(P().shapes)).map((s) => Object.assign(s, { approved: true })), uppOf, P().trades).find((l) => l.id === c.id);
  /** Write a suite's rows on an item so that each row's quantity comes out exactly as figured, whatever the item's waste. */
  let MET = false, SKIP = {}, DRAW = [];
  const rows = (c, suite, list) => {
    list = list.filter((r) => !SKIP[r.name]); if (MET) list = C.tradeRowsMetric(list);
    const l = line(c), base = l && l.order > 0 ? l.order : 0;
    c.parts = C.suiteParts(c.parts, suite, base ? list.filter((r) => r.qty > 0).map((r) => ({ name: r.name, factor: r.qty / base })) : []);
    return c.parts.filter((p) => p.suite === suite).map((p) => p.name);
  };
  const r2 = (v) => v == null ? null : round(v, 2), allow = (r) => r.wasteIsAllowance ? 'the usual allowance, not a figure from the spec' : undefined;
  const sheetOfShape = (s) => ctx.sheetById(s.sheetId);
  /** Arguments common to every suite: the unit system, and whether to draw what follows traced work. */
  const COMMON = { units: z.enum(['imperial', 'metric']).default('imperial').describe('"metric": give the _m and _mm arguments, and the result is in metres and square metres'),
    draw: z.boolean().default(false).describe('Draw the quantities that follow traced work on the sheet, pending, under their own items, in place of a supporting-material row') };
  const METRIC = [['hanger_spacing_m', 'hanger_spacing_ft', 0.3048], ['main_piece_m', 'main_piece_ft', 0.3048], ['piece_length_m', 'piece_length_ft', 0.3048], ['coupling_every_m', 'coupling_every_ft', 0.3048], ['strap_every_m', 'strap_every_ft', 0.3048],
    ['sightline_mm', 'sightline_in', 25.4], ['exposure_mm', 'exposure_in', 25.4], ['overhang_mm', 'overhang_in', 25.4], ['rake_overhang_mm', 'rake_overhang_in', 25.4], ['eave_m', 'eave_ft', 0.3048], ['valley_m', 'valley_ft', 0.3048],
    ['attic_m2', 'attic_sf', 0.09290304], ['nfa_mm2_per_m', 'nfa_per_lf', 645.16 / 0.3048], ['hanger_every_m', 'hanger_every_ft', 0.3048], ['whip_m', 'whip_ft', 0.3048]];
  /** Start of a suite call: note the unit system, and turn metric arguments into the feet and inches the arithmetic works in. */
  const begin = (a) => {
    MET = a.units === 'metric'; SKIP = {}; DRAW = [];
    const conv = (o) => { if (Array.isArray(o)) return o.map(conv); if (!o || typeof o !== 'object') return o; const q = {}; Object.keys(o).forEach((k) => { q[k] = conv(o[k]); });
      METRIC.forEach(([m, i, per]) => { if (q[m] != null) { if (q[i] == null) q[i] = q[m] / per; delete q[m]; } }); return q; };
    return conv(a);
  };
  /** With draw: find what the suite would draw (the engine works it out), leave those rows out, and hold the shapes to add once the rows are written. */
  const plan = (a, suite, args) => {
    if (!a.draw || !a.apply) return;
    const t = C.tradeRun(suite, Object.assign({ draw: true }, args), P(), uppOf); if (t.error) return;
    SKIP = t.drawn; const items = Object.keys(t.drawn).map((k) => t.drawn[k]); DRAW = t.shapes.filter((d) => items.indexOf(d.item) >= 0);
  };
  const commit = () => {
    const made = {}; DRAW.forEach((d) => { const fresh = !find(d.item, 'linear'), it = itemFor(d.item, 'linear'); if (fresh) it.wastePct = 0; if (d.itemTimes) it.times = d.itemTimes;
      addShape(ctx.sheetById(d.sheetId), it, 'linear', d.pts, d.note, { derived: d.derived, closed: d.closed || undefined, slope: d.slope, part: d.part }); made[d.item] = (made[d.item] || 0) + 1; });
    DRAW = []; return Object.keys(made).length ? made : undefined;
  };
  const FT = 0.3048, M2 = 0.09290304;
  /** A result in metric: a key ending _sf, _lf, _ft or _in becomes _m2, _m, _m or _mm with its number converted; squares are left out. */
  const metricOut = (o) => {
    if (Array.isArray(o)) return o.map(metricOut); if (!o || typeof o !== 'object') return o;
    const q = {}; Object.keys(o).forEach((k) => { const v = o[k], n = typeof v === 'number';
      if (/squares$/.test(k)) return;
      if (/_sf$/.test(k) || k === 'sf') q[k.replace(/sf$/, 'm2')] = n ? round(v * M2, 2) : v;
      else if (/_lf$/.test(k) || k === 'lf') q[k.replace(/lf$/, 'm')] = n ? round(v * FT, 2) : v;
      else if (/_ft$/.test(k)) q[k.replace(/ft$/, 'm')] = n ? round(v * FT, 3) : v;
      else if (/_sq_in$/.test(k)) q[k.replace(/sq_in$/, 'mm2')] = n ? round(v * 645.16, 0) : v;
      else if (k === 'lite_in' && typeof v === 'string') q.lite_mm = v.split(' x ').map((x) => Math.round(parseFloat(x) * 25.4)).join(' x ');
      else if (/_in$/.test(k)) q[k.replace(/in$/, 'mm')] = n ? round(v * 25.4, 1) : v;
      else q[k] = metricOut(v); });
    return q;
  };
  const out = (o) => { const drawn = commit(); if (drawn) { o.drawn_pending = drawn; o.drawn_note = 'Drawn on the sheet under these items in place of a row; each waits for a person to approve.'; } return text(MET ? Object.assign({ units: 'metric' }, metricOut(o)) : o); };

  tool(server, 'open_suite', 'The trade suites there are and what each figures. With a suite id it returns that trade\'s tool, method and the item names it looks for by default; with a CSI division, every suite in it. Opening is safe to repeat. The finishes and doors suites use the core tools.',
    { suite: z.enum(C.TRADE_SUITES.map((s) => s.id)).optional(), division: z.string().max(2).optional().describe('CSI division, e.g. "07", "08", "22", "26"') }, async ({ suite, division }) => {
      const pick = C.TRADE_SUITES.filter((s) => (suite && s.id === suite) || (division && s.division === String(division).padStart(2, '0')));
      if (!suite && !division) return text({ suites: C.TRADE_SUITES.map((s) => ({ suite: s.id, division: s.division, figures: s.figures, tool: s.tool || 'core tools' })) });
      if (!pick.length) throw new Error('No suite in division ' + division + '. Divisions with suites: ' + [...new Set(C.TRADE_SUITES.map((s) => s.division))].join(', '));
      if (ctx.openTrade) pick.forEach((s) => s.tool && ctx.openTrade(s.tool));
      return text({ opened: pick.map((s) => ({ suite: s.id, division: s.division, figures: s.figures, tool: s.tool || 'core tools (measure, count, read_table)', item_names: s.items.length ? s.items : undefined,
        method: s.tool ? 'Trace the work under the item names above (or your own, passed to the tool), set each sheet\'s scale, then call ' + s.tool + '. Figures that come from the drawings or the spec (pitch, module, spacing) are arguments: read them, do not assume them.' : undefined })) });
    });

  tool(server, 'ceiling_takeoff', 'Acoustical ceilings. From lay-in areas traced on the reflected ceiling plan and the module from its legend: tiles (before and with waste), main runner LF and pieces, 4 ft and 2 ft cross tees, hanger wires at the spec spacing, and wall angle LF from the areas\' perimeters. Grid by the usual layout: mains at 4 ft, 4 ft tees at 2 ft, a 2 ft tee in each opening for a 2x2. apply (default true) writes these as supporting-material rows on the item. Without hanger_spacing_ft, hangers are reported as not figured.',
    { condition: z.string().default('ACT-1'), module: z.string().describe('Lay-in module from the legend: "2x2" or "2x4" (feet), or "600x600", "600x1200" (mm)'), hanger_spacing_ft: z.number().positive().optional(), hanger_spacing_m: z.number().positive().optional(), main_piece_ft: z.number().positive().optional(), main_piece_m: z.number().positive().optional(), waste_pct: z.number().min(0).max(100).optional(), apply: z.boolean().default(true), wall_angle: z.string().max(60).optional().describe('With draw: the item the wall angle runs are drawn under; the ceiling item\'s name followed by "wall angle" if absent'), ...COMMON },
    async (a0) => {
      const a = begin(a0), { condition, module, hanger_spacing_ft, main_piece_ft, waste_pct, apply } = a;
      const c = need(condition, 'area', 'the lay-in ceiling areas'), areas = shapesOf(c).map((s) => ({ sf: sf(s), perimLF: C.pathLength(s.pts, true) * uppOf(s.sheetId, s) }));
      if (!areas.length) throw new Error('Nothing is traced under ' + c.name + ' on a sheet with a scale.');
      const r = C.tradeCeiling({ areas, module, hangerSpacingFt: hanger_spacing_ft, mainPieceFt: main_piece_ft, wastePct: waste_pct }); if (r.error) throw new Error(r.error);
      let wrote; plan(a, 'acoustical_ceilings', { condition: c.name, module, hangerSpacingFt: hanger_spacing_ft, mainPieceFt: main_piece_ft, wastePct: waste_pct, wallAngleItem: a.wall_angle });
      if (apply) { c.wastePct = r.wastePct; wrote = rows(c, 'ceiling', [{ name: 'Lay-in tile ' + r.module + ' (EA)', qty: r.tilesWithWaste }, { name: 'Main runner (LF)', qty: r.mainLF }, { name: 'Cross tee ' + round(r.longTeeFt, 2) + ' ft (EA)', qty: r.longTees },
        { name: 'Cross tee ' + round(r.shortTeeFt, 2) + ' ft (EA)', qty: r.shortTees }, { name: 'Hanger wire (EA)', qty: r.hangers || 0 }, { name: 'Wall angle (LF)', qty: r.wallAngleLF }]); }
      return out({ item: c.name, areas: areas.length, ceiling_sf: r2(r.sf), module: r.module, tiles: r.tiles, waste_pct: r.wastePct, waste_is: allow(r), tiles_with_waste: r.tilesWithWaste, main_runner_lf: r2(r.mainLF), main_runner_pieces: r.mainPieces, main_piece_ft: r.mainPieceFt,
        cross_tees_long: r.longTees, cross_tees_short: r.shortTees || undefined, hanger_wires: r.hangers === null ? 'not figured: no hanger_spacing_ft given (spec, suspension section)' : r.hangers, wall_angle_lf: r2(r.wallAngleLF), wall_angle_pieces: r.wallAnglePieces,
        rows_written: wrote, on_unscaled_sheets: unscaled(c) || undefined });
    });

  tool(server, 'roof_takeoff', 'Roofing, one pitch. Turns the roof traced in plan into true quantities: sloped SF and squares (with waste), true rake, hip and valley LF, drip edge, starter, ridge cap, underlayment, and ice and water where band widths are given. apply (default true) puts the slope factor on the field and rake items and the hip factor on hip and valley so every total reads true, sets the field waste, and writes drip edge, starter, ridge cap and underlayment as supporting-material rows on the field item. The pitch must come from the drawings.',
    { pitch: z.union([z.string(), z.number()]).describe('"6/12", 6, "1/4 per ft", "2%", "22.5 deg", "1:48", "1/4:12"'), field: z.string().default('RF-FIELD'), eave: z.string().default('RF-EAVE'), rake: z.string().default('RF-RAKE'), ridge: z.string().default('RF-RIDGE'), hip: z.string().default('RF-HIP'), valley: z.string().default('RF-VALLEY'),
      waste_pct: z.number().min(0).max(100).optional(), ice_water: z.object({ eave_ft: z.number().min(0).optional(), valley_ft: z.number().min(0).optional(), eave_m: z.number().min(0).optional(), valley_m: z.number().min(0).optional() }).optional().describe('Self-adhered underlayment band widths up the slope, feet, from the spec or code'), buildings: z.number().int().min(1).max(500).default(1), apply: z.boolean().default(true), ...COMMON },
    async (a0) => {
      const a = begin(a0), f = need(a.field, 'area', 'the roof planes, traced in plan'), planSF = shapesOf(f).reduce((t, s) => t + sf(s), 0) - shapesOf(f, 'deduct').reduce((t, s) => t + sf(s), 0);
      if (!(planSF > 0)) throw new Error('Nothing is traced under ' + f.name + ' on a sheet with a scale.');
      const r = C.tradeRoof({ planSF, eaveLF: planLF(a.eave), rakeLF: planLF(a.rake), ridgeLF: planLF(a.ridge), hipLF: planLF(a.hip), valleyLF: planLF(a.valley), pitch: a.pitch, wastePct: a.waste_pct, iceWater: a.ice_water ? { eaveFt: a.ice_water.eave_ft, valleyFt: a.ice_water.valley_ft } : null, buildings: a.buildings });
      if (r.error) throw new Error(r.error);
      let wrote; plan(a, 'roofing', { pitch: a.pitch, field: a.field, eave: a.eave, rake: a.rake, ridge: a.ridge, hip: a.hip, valley: a.valley, wastePct: a.waste_pct, iceWater: a.ice_water ? { eaveFt: a.ice_water.eave_ft, valleyFt: a.ice_water.valley_ft } : null, buildings: a.buildings });
      if (a.apply) {
        const set = (name, slope) => { const c = find(name, 'linear'); if (c) { c.slope = slope; c.times = a.buildings; } };
        f.slope = r.slopeFactor; f.times = a.buildings; f.wastePct = r.wastePct; set(a.rake, r.slopeFactor); set(a.hip, r.hipFactor); set(a.valley, r.hipFactor); set(a.eave, 1); set(a.ridge, 1);
        wrote = rows(f, 'roofing', [{ name: 'Drip edge (LF)', qty: r.dripEdgeLF }, { name: 'Starter (LF)', qty: r.starterLF }, { name: 'Ridge and hip cap (LF)', qty: r.ridgeCapLF }, { name: 'Underlayment (SF)', qty: r.underlaymentSF }, { name: 'Ice and water (SF)', qty: r.iceWaterSF || 0 }]);
      }
      const missing = [a.eave, a.rake, a.ridge].filter((n) => !find(n, 'linear'));
      return out({ pitch: r.pitch, slope_factor: round(r.slopeFactor, 4), hip_valley_factor: round(r.hipFactor, 4), buildings: r.buildings, plan_sf: r2(r.planSF), sloped_sf: r2(r.slopedSF), squares: r2(r.squares), waste_pct: r.wastePct, waste_is: allow(r), order_squares: r2(r.orderSquares),
        eave_lf: r2(r.eaveLF), rake_true_lf: r2(r.rakeLF), ridge_lf: r2(r.ridgeLF), hip_true_lf: r2(r.hipLF), valley_true_lf: r2(r.valleyLF), drip_edge_lf: r2(r.dripEdgeLF), starter_lf: r2(r.starterLF), ridge_cap_lf: r2(r.ridgeCapLF), underlayment_sf: r2(r.underlaymentSF),
        ice_and_water_sf: r.iceWaterSF === null ? 'not figured: no band widths given' : r2(r.iceWaterSF), low_slope: r.lowSlope ? 'under 2 in 12: check that the roofing specified suits it' : undefined, rows_written: wrote,
        not_traced: missing.length ? missing.join(', ') + ' (no length item of that name, so counted as zero)' : undefined });
    });

  tool(server, 'siding_takeoff', 'Siding, from elevations. Gross and net wall SF, squares with waste, opening trim LF (doors on 3 sides, windows on 4), starter LF along each wall\'s bottom edge, corner LF, and lap pieces when exposure_in and piece_length_ft are given. Openings are the shapes under the openings item and deducts already on the wall item. apply (default true) sets the wall waste, adds a pending deduct on the wall item for each opening traced under the openings item, and writes trim, starter, corners and pieces as supporting-material rows.',
    { walls: z.string().default('SD-WALL'), openings: z.string().default('SD-OPEN'), outside_corners: z.string().default('SD-OSC'), inside_corners: z.string().default('SD-ISC'), door_openings: z.array(z.string()).default([]).describe('Shape ids of door openings (trimmed on 3 sides)'),
      waste_pct: z.number().min(0).max(100).optional(), exposure_in: z.number().positive().optional(), exposure_mm: z.number().positive().optional(), piece_length_ft: z.number().positive().optional(), piece_length_m: z.number().positive().optional(), apply: z.boolean().default(true), ...COMMON },
    async (a0) => {
      const a = begin(a0), w = need(a.walls, 'area', 'the walls, traced on the elevations'), wallShapes = shapesOf(w); if (!wallShapes.length) throw new Error('Nothing is traced under ' + w.name + ' on a sheet with a scale.');
      const o = find(a.openings, 'area'), openShapes = (o ? shapesOf(o) : []), deducts = shapesOf(w, 'deduct'), doors = new Set(a.door_openings);
      const fresh = openShapes.filter((s) => !deducts.some((d) => d.derived === s.id));
      const open = openShapes.concat(deducts.filter((d) => !d.derived)).map((s) => { const b = box(s); return { w: b.w, h: b.h, door: doors.has(s.id) }; });
      const r = C.tradeSiding({ walls: wallShapes.map((s) => ({ sf: sf(s), bottomLF: box(s).w })), openings: open, outsideCornerLF: planLF(a.outside_corners), insideCornerLF: planLF(a.inside_corners), wastePct: a.waste_pct, exposureIn: a.exposure_in, pieceLengthFt: a.piece_length_ft });
      let wrote, added = 0; plan(a, 'siding', { walls: a.walls, openings: a.openings, outsideCorners: a.outside_corners, insideCorners: a.inside_corners, doorOpenings: a.door_openings, wastePct: a.waste_pct, exposureIn: a.exposure_in, pieceLengthFt: a.piece_length_ft });
      if (a.apply) {
        w.wastePct = r.wastePct;
        fresh.forEach((s) => { addShape(sheetOfShape(s), w, 'deduct', s.pts.map((p) => p.slice()), 'siding suite: opening ' + s.id + ' taken out of the wall', { derived: s.id }); added++; });
        wrote = rows(w, 'siding', [{ name: 'Opening trim (LF)', qty: r.trimLF }, { name: 'Starter (LF)', qty: r.starterLF }, { name: 'Outside corner (LF)', qty: r.outsideCornerLF }, { name: 'Inside corner (LF)', qty: r.insideCornerLF }, { name: 'Lap siding pieces (EA)', qty: r.pieces || 0 }]);
      }
      return out({ walls: wallShapes.length, openings: open.length, doors: open.filter((q) => q.door).length, gross_sf: r2(r.grossSF), opening_sf: r2(r.openingSF), net_sf: r2(r.netSF), squares: r2(r.squares), waste_pct: r.wastePct, waste_is: allow(r), order_squares: r2(r.orderSquares),
        opening_trim_lf: r2(r.trimLF), starter_lf: r2(r.starterLF), outside_corner_lf: r2(r.outsideCornerLF), inside_corner_lf: r2(r.insideCornerLF), lap_pieces: r.pieces === null ? 'not figured: give exposure_in and piece_length_ft' : r.pieces,
        deducts_added_pending: added || undefined, rows_written: wrote, note: 'Wall and opening sizes are taken from each shape\'s width and height on the elevation.' });
    });

  tool(server, 'soffit_takeoff', 'Soffit and fascia. From eave and rake runs (the roofing items by default) and the soffit depth from the wall section: soffit SF (eave LF times depth, rake soffit when rake_overhang_in is given, a square per outside corner), fascia LF (true rake length with the pitch), wall receiver LF, and the attic intake vent area when vent is given. apply (default true) writes soffit, fascia, receiver and vented soffit as supporting-material rows on the eave item.',
    { eave: z.string().default('RF-EAVE'), rake: z.string().default('RF-RAKE'), overhang_in: z.number().positive().optional().describe('Eave soffit depth, inches, wall face to fascia'), overhang_mm: z.number().positive().optional(), rake_overhang_in: z.number().positive().optional(), rake_overhang_mm: z.number().positive().optional(), pitch: z.union([z.string(), z.number()]).optional(), outside_corners: z.number().int().min(0).optional(), waste_pct: z.number().min(0).max(100).optional(),
      vent: z.object({ attic_sf: z.number().positive().optional(), attic_m2: z.number().positive().optional(), nfa_mm2_per_m: z.number().positive().optional(), ratio: z.number().positive().optional().describe('150 or 300: one square foot of net free vent area per this many of attic floor'), intake_share: z.number().min(0).max(1).optional().describe('Share of the vent area at the eaves; 0.5 if absent'), nfa_per_lf: z.number().positive().optional().describe('Net free area of the vented soffit, square inches per foot, from the product data') }).optional(), apply: z.boolean().default(true), ...COMMON },
    async (a0) => {
      const a = begin(a0), e = need(a.eave, 'linear', 'the eave runs');
      const r = C.tradeSoffit({ eaveLF: planLF(a.eave), rakeLF: planLF(a.rake), overhangIn: a.overhang_in, rakeOverhangIn: a.rake_overhang_in, pitch: a.pitch, outsideCorners: a.outside_corners, wastePct: a.waste_pct,
        vent: a.vent ? { atticSF: a.vent.attic_sf, ratio: a.vent.ratio, intakeShare: a.vent.intake_share, nfaPerLF: a.vent.nfa_per_lf } : null });
      if (r.error) throw new Error(r.error);
      let wrote; plan(a, 'soffit_fascia', { eave: a.eave, rake: a.rake, overhangIn: a.overhang_in, rakeOverhangIn: a.rake_overhang_in, pitch: a.pitch, outsideCorners: a.outside_corners, wastePct: a.waste_pct });
      if (a.apply) wrote = rows(e, 'soffit', [{ name: 'Soffit (SF)', qty: r.orderSF }, { name: 'Fascia (LF)', qty: r.fasciaLF }, { name: 'Wall receiver (LF)', qty: r.receiverLF }, { name: 'Vented soffit (LF)', qty: r.vent && r.vent.ventedLF ? r.vent.ventedLF : 0 }]);
      return out({ eave_soffit_sf: r2(r.eaveSoffitSF), rake_soffit_sf: r.rakeSoffitSF === null ? 'not figured: no rake_overhang_in given' : r2(r.rakeSoffitSF), corner_sf: r2(r.cornerSF) || undefined, soffit_sf: r2(r.soffitSF), waste_pct: r.wastePct, waste_is: allow(r), order_sf: r2(r.orderSF),
        fascia_lf: r2(r.fasciaLF), rake_true_lf: r2(r.rakeTrueLF), wall_receiver_lf: r2(r.receiverLF),
        vent: r.vent ? { attic_sf: r.vent.atticSF, ratio: '1 to ' + r.vent.ratio, intake_share: r.vent.intakeShare, intake_net_free_sq_in: r2(r.vent.intakeNFAsqIn), vented_soffit_lf: r.vent.ventedLF === null ? 'not figured: give nfa_per_lf from the product data' : r2(r.vent.ventedLF) } : 'not figured: no vent given',
        rows_written: wrote });
    });

  tool(server, 'glazing_takeoff', 'Glazing. For each storefront or curtain-wall frame traced on an elevation: width, height, lites, lite size (daylight opening), glass SF, vertical and horizontal mullion LF and perimeter sealant LF, with totals. The grid (bays across, rows up) is read off the elevation per shape; unlisted shapes use default_bays and default_rows. apply (default true) writes glass, mullions and sealant as supporting-material rows and commits equal-spaced mullion lines, pending, under mullion_condition so they show on the marked set.',
    { condition: z.string().describe('The frame item, e.g. GL-SF1'), grid: z.array(z.object({ shape: z.string(), bays: z.number().int().min(1).max(60), rows: z.number().int().min(1).max(40) })).default([]), default_bays: z.number().int().min(1).default(1), default_rows: z.number().int().min(1).default(1),
      sightline_in: z.number().positive().optional().describe('Mullion face width, inches; 2 if absent'), sightline_mm: z.number().positive().optional(), sealant_sides: z.number().int().min(1).max(2).default(2), mullion_condition: z.string().default('GL-MULLION'), apply: z.boolean().default(true), ...COMMON },
    async (a0) => {
      const a = begin(a0), c = need(a.condition, 'area', 'the frames, traced on the elevations'), list = shapesOf(c); if (!list.length) throw new Error('Nothing is traced under ' + c.name + ' on a sheet with a scale.');
      const bad = a.grid.filter((g) => !list.some((s) => s.id === g.shape)); if (bad.length) throw new Error('No frame with id ' + bad[0].shape + ' under ' + c.name + '. list_shapes gives the ids.');
      const frames = list.map((s) => { const b = box(s), g = a.grid.find((q) => q.shape === s.id); return { id: s.id, w: b.w, h: b.h, bays: g ? g.bays : a.default_bays, rows: g ? g.rows : a.default_rows }; });
      const r = C.tradeGlazing({ frames, sightlineIn: a.sightline_in, sealantSides: a.sealant_sides });
      let wrote, lines = 0; plan(a, 'glazing', { condition: a.condition, grid: a.grid.reduce((m, g) => { m[g.shape] = { bays: g.bays, rows: g.rows }; return m; }, {}), defaultBays: a.default_bays, defaultRows: a.default_rows, sightlineIn: a.sightline_in, sealantSides: a.sealant_sides, mullionCondition: a.mullion_condition });
      if (a.apply) {
        wrote = rows(c, 'glazing', [{ name: 'Glass (SF)', qty: r.totals.glassSF }, { name: 'Vertical mullion (LF)', qty: r.totals.vertLF }, { name: 'Horizontal mullion (LF)', qty: r.totals.horizLF }, { name: 'Perimeter sealant (LF)', qty: r.totals.sealantLF }]);
        const mc = itemFor(a.mullion_condition, 'linear');
        list.forEach((s) => {
          if (P().shapes.some((q) => q.derived === s.id && q.condId === mc.id)) return;                       // a frame it already drew the mullions of
          const b = box(s), f = r.frames.find((q) => q.id === s.id), sh = sheetOfShape(s);
          for (let i = 0; i <= f.bays; i++) { const x = b.x0 + (b.x1 - b.x0) * i / f.bays; addShape(sh, mc, 'linear', [[x, b.y0], [x, b.y1]], 'glazing suite: mullion of frame ' + s.id, { derived: s.id }); lines++; }
          for (let j = 0; j <= f.rows; j++) { const y = b.y0 + (b.y1 - b.y0) * j / f.rows; addShape(sh, mc, 'linear', [[b.x0, y], [b.x1, y]], 'glazing suite: mullion of frame ' + s.id, { derived: s.id }); lines++; }
        });
      }
      return out({ item: c.name, sightline_in: r.sightlineIn, sealant_sides: r.sealantSides, frames: r.frames.map((f) => ({ shape: f.id, width_ft: r2(f.w), height_ft: r2(f.h), bays: f.bays, rows: f.rows, lites: f.lites, lite_in: round(f.liteWIn, 1) + ' x ' + round(f.liteHIn, 1), glass_sf: r2(f.glassSF), vertical_mullion_lf: r2(f.vertLF), horizontal_mullion_lf: r2(f.horizLF), sealant_lf: r2(f.sealantLF) })),
        totals: { frames: r.totals.frames, frame_sf: r2(r.totals.frameSF), lites: r.totals.lites, glass_sf: r2(r.totals.glassSF), vertical_mullion_lf: r2(r.totals.vertLF), horizontal_mullion_lf: r2(r.totals.horizLF), sealant_lf: r2(r.totals.sealantLF) },
        rows_written: wrote, mullion_lines_added_pending: lines || undefined, note: 'Frame sizes are each shape\'s width and height on the elevation; mullions are spaced equally (move one with edit_shape).' });
    });

  tool(server, 'plumbing_rollup', 'Plumbing. Fixture counts checked against the fixture schedule\'s quantity (the plan count is carried, the schedule quantity only when nothing was counted, and every difference is listed in needs_you), and per pipe run: LF, hangers at the spec spacing, a fittings allowance, insulation LF. apply (default true) writes hangers, fittings and insulation as supporting-material rows on each pipe item. A run without hanger_every_ft is reported as not figured.',
    { fixtures: z.array(z.object({ condition: z.string(), schedule_qty: z.number().int().min(0).optional().describe('QTY from the fixture schedule (read_table), if it gives one') })).default([]),
      pipes: z.array(z.object({ condition: z.string(), hanger_every_ft: z.number().positive().optional(), hanger_every_m: z.number().positive().optional(), fittings_per_100_lf: z.number().positive().optional().describe('Fittings to allow for every 100 ft of pipe, as a count'), fittings_per_100_m: z.number().positive().optional(), fittings_pct: z.number().min(0).max(200).optional().describe('Fittings allowance as a percentage of pipe length'), insulated: z.boolean().optional(), insulate: z.boolean().optional() })).default([]), apply: z.boolean().default(true), units: COMMON.units },
    async (a0) => {
      const a = begin(a0);
      if (!a.fixtures.length && !a.pipes.length) throw new Error('Name the fixture count items and the pipe length items to roll up.');
      const fx = a.fixtures.map((f) => { const c = need(f.condition, 'count', 'a fixture count'); return { c, tag: c.name, counted: P().shapes.filter((s) => s.condId === c.id && s.kind === 'count').reduce((t, s) => t + C.countOf(s), 0) * (c.times > 0 ? c.times : 1), scheduleQty: f.schedule_qty }; });
      const pp = a.pipes.map((p) => { const c = need(p.condition, 'linear', 'a pipe run'); return { c, name: c.name, lf: line(c).length, hangerEveryFt: p.hanger_every_ft, fittingsPct: p.fittings_pct, fittingsPer100: p.fittings_per_100_lf || (p.fittings_per_100_m ? p.fittings_per_100_m * 0.3048 : undefined), insulated: !!(p.insulated || p.insulate) }; });
      const r = C.tradePlumbing({ fixtures: fx, pipes: pp }), wrote = {};
      if (a.apply) r.pipes.forEach((p, i) => { wrote[p.name] = rows(pp[i].c, 'plumbing', [{ name: 'Hangers (EA)', qty: p.hangers || 0 }, { name: 'Fittings allowance (LF of pipe)', qty: p.fittingsPct ? p.lf * p.fittingsPct / 100 : 0 }, { name: 'Fittings (EA)', qty: p.fittings || 0 }, { name: 'Pipe insulation (LF)', qty: p.insulationLF }]); });
      return out({ fixtures: r.fixtures.map((f) => ({ item: f.tag, counted_on_plans: f.counted, schedule_qty: f.scheduleQty === null ? undefined : f.scheduleQty, carried: f.carry, differs: f.differs || undefined })),
        pipes: r.pipes.map((p) => ({ item: p.name, lf: r2(p.lf), hangers: p.hangers === null ? 'not figured: no hanger_every_ft given (spec)' : p.hangers, fittings_allowance_pct: p.fittingsPct === null ? 'not figured' : p.fittingsPct, fittings: p.fittings === null ? undefined : p.fittings, insulation_lf: r2(p.insulationLF) })),
        needs_you: r.needsYou, rows_written: a.apply ? wrote : undefined });
    });

  tool(server, 'electrical_rollup', 'Electrical. From committed runs, device counts and fixture counts: wire LF per run (conduit LF with rise and drop, times conductors, times sets, plus slack), couplings and straps, a box and plate per device, fixture whip LF. apply (default true) writes these as supporting-material rows on each item. Conductors, slack, whip length and spacing are arguments with stated defaults (3 conductors, 10 % slack, 6 ft whips, 10 ft sticks and supports): take them from the drawings and spec.',
    { runs: z.array(z.object({ condition: z.string(), conductors: z.number().int().min(1).max(40).optional(), sets: z.number().int().min(1).max(20).optional(), slack_pct: z.number().min(0).max(100).optional() })).default([]),
      devices: z.array(z.string()).default([]).describe('Count items that get a box and plate each'), fixtures: z.array(z.object({ condition: z.string(), whip_ft: z.number().positive().optional(), whip_m: z.number().positive().optional() })).default([]),
      coupling_every_ft: z.number().positive().optional(), coupling_every_m: z.number().positive().optional(), strap_every_ft: z.number().positive().optional(), strap_every_m: z.number().positive().optional(), apply: z.boolean().default(true), units: COMMON.units },
    async (a0) => {
      const a = begin(a0);
      if (!a.runs.length && !a.devices.length && !a.fixtures.length) throw new Error('Name the conduit runs, device counts and fixture counts to roll up.');
      const cnt = (c) => P().shapes.filter((s) => s.condId === c.id && s.kind === 'count').reduce((t, s) => t + C.countOf(s), 0) * (c.times > 0 ? c.times : 1);
      const rr = a.runs.map((x) => { const c = need(x.condition, 'linear', 'a conduit run'); return { c, name: c.name, lf: line(c).length, conductors: x.conductors, sets: x.sets, slackPct: x.slack_pct }; });
      const dd = a.devices.map((n) => { const c = need(n, 'count', 'a device count'); return { c, name: c.name, count: cnt(c) }; });
      const ff = a.fixtures.map((x) => { const c = need(x.condition, 'count', 'a fixture count'); return { c, name: c.name, count: cnt(c), whipFt: x.whip_ft }; });
      const r = C.tradeElectrical({ runs: rr, devices: dd, fixtures: ff, couplingEveryFt: a.coupling_every_ft, strapEveryFt: a.strap_every_ft }), wrote = {};
      if (a.apply) {
        r.runs.forEach((x, i) => { wrote[x.name] = rows(rr[i].c, 'electrical', [{ name: 'Wire (LF)', qty: x.wireLF }, { name: 'Couplings (EA)', qty: x.couplings }, { name: 'Straps (EA)', qty: x.straps }]); });
        r.devices.forEach((x, i) => { wrote[x.name] = rows(dd[i].c, 'electrical', [{ name: 'Box (EA)', qty: x.boxes }, { name: 'Plate (EA)', qty: x.plates }]); });
        r.fixtures.forEach((x, i) => { wrote[x.name] = rows(ff[i].c, 'electrical', [{ name: 'Fixture whip (LF)', qty: x.whipLF }]); });
      }
      return out({ stick_ft: r.couplingEveryFt, support_every_ft: r.strapEveryFt, runs: r.runs.map((x) => ({ item: x.name, conduit_lf: r2(x.conduitLF), conductors: x.conductors, sets: x.sets, slack_pct: x.slackPct, wire_lf: r2(x.wireLF), couplings: x.couplings, straps: x.straps })),
        devices: r.devices.map((x) => ({ item: x.name, count: x.count, boxes: x.boxes, plates: x.plates })), fixtures: r.fixtures.map((x) => ({ item: x.name, count: x.count, whip_ft: x.whipFt, whip_lf: r2(x.whipLF) })),
        totals: { conduit_lf: r2(r.totals.conduitLF), wire_lf: r2(r.totals.wireLF), couplings: r.totals.couplings, straps: r.totals.straps, boxes: r.totals.boxes, plates: r.totals.plates, whip_lf: r2(r.totals.whipLF) }, rows_written: a.apply ? wrote : undefined });
    });
  tool(server, 'steel_takeoff', 'Structural steel by weight. Each member item is its traced length (or its count) times its weight per foot (or each), in pounds and tons, plus an allowance for connections, plates and bolts. The weight comes from the callout: W, M, S, HP, C, MC and WT shapes carry it in the name (W14X30 is 30 lb a foot); bars go by size (#5); HSS, angles and plate are figured from the section, within about one per cent of the mill tables; or give it outright ("30 lb/ft", "45 lb"). A member with no weight gets no tons: its length is never read as weight. apply (default true) writes a row in tons on each item and records the member and weight on it. Columns are counts: give each its weight for its height.',
    { members: z.array(z.object({ item: z.string(), member: z.string().optional().describe('The callout (W14X30, HSS6X6X3/8, L4X4X1/4, #5, PL1/2X12) or a weight ("30 lb/ft" for a length item, "462 lb" for a count item). Left out, the weight already recorded on the item is used') })).min(1).max(60),
      connection_pct: z.number().min(0).max(50).optional().describe('Connections, plates and bolts as a share of member weight. 10 if absent, reported as an allowance'), apply: z.boolean().default(true) },
    async (a) => {
      const t = C.tradeRun('steel', { members: a.members.map((m) => ({ condition: m.item, member: m.member })), connectionPct: a.connection_pct }, P(), uppOf);
      if (t.error) throw new Error(t.error);
      const r = t.result, wrote = {};
      if (a.apply) {
        t.sets.forEach((x) => { const c = P().conditions.find((q) => q.id === x.condId); if (c) c[x.field] = x.value; });
        const by = {}; t.rows.forEach((x) => { (by[x.condId] = by[x.condId] || []).push({ name: x.name, qty: x.qty }); });
        Object.keys(by).forEach((id) => { const c = P().conditions.find((q) => q.id === id); wrote[c.name] = rows(c, 'steel', by[id]); });
      }
      return text({ members: r.members.map((m) => ({ item: m.name, member: m.member || undefined, quantity: r2(m.qty), unit: m.unit, weight_each_unit_lb: m.lbPer, weight_from: m.how || undefined, lb: m.lb == null ? 'needs a weight: not figured' : r2(m.lb), tons: m.tons == null ? undefined : r2(m.tons) })),
        member_lb: r2(r.lb), member_tons: r2(r.tons), connection_pct: r.connectionPct, connection_pct_is: r.connectionIsAllowance ? 'an allowance, not a figure from the drawings' : undefined, connection_tons: r2(r.connectionTons), total_tons: r2(r.totalTons),
        needs_a_weight: r.needs.length ? r.needs : undefined, notes: t.notes, rows_written: a.apply ? wrote : undefined });
    });
  tool(server, 'concrete_takeoff', 'Cast-in-place concrete by volume. Slabs are area items times a thickness, footings are length items times a width and depth, pads and piers are count items times a size, all in cubic yards, with an over-order. Also: slab edge forms (the traced outline), form area for footings and pads, bars by weight (a mat each way in slabs, continuous bars in footings, with laps), and a vapour barrier. An item with no thickness or section gets no volume: area is never read as cubic yards. apply (default true) writes rows on each item and records its thickness or section. Edge forms are the whole outline, thickened edges and steps are not figured: say so.',
    { slabs: z.array(z.object({ item: z.string(), thickness_in: z.number().positive().max(96).optional().describe('Left out, the thickness recorded on the item is used') })).max(40).optional(),
      footings: z.array(z.object({ item: z.string(), width_in: z.number().positive().max(240).optional(), depth_in: z.number().positive().max(240).optional(), bars: z.string().optional().describe('Continuous bars, written "2 #5"') })).max(40).optional(),
      pads: z.array(z.object({ item: z.string(), length_in: z.number().positive().max(600), width_in: z.number().positive().max(600), depth_in: z.number().positive().max(240) })).max(40).optional(),
      slab_bars: z.string().optional().describe('A mat each way in every slab, written "#4 @ 18" (bar size at inches on centre)'), vapor_barrier: z.boolean().optional(),
      waste_pct: z.number().min(0).max(30).optional().describe('Over-order on the concrete. 5 if absent, reported as an allowance'), lap_pct: z.number().min(0).max(40).optional().describe('Laps and waste on bars. 10 if absent, reported as an allowance'), apply: z.boolean().default(true) },
    async (a) => {
      const mat = a.slab_bars ? C.barCallout(a.slab_bars) : null; if (a.slab_bars && !(mat && mat.spacingIn)) throw new Error('slab_bars is a bar size and a spacing in inches, written "#4 @ 18".');
      const bars = (t) => { if (!t) return undefined; const b = C.barCallout(t); if (!(b && b.n)) throw new Error('Footing bars are a number of continuous bars and a size, written "2 #5".'); return b; };
      const t = C.tradeRun('concrete', { slabs: (a.slabs || []).map((x) => ({ condition: x.item, thicknessIn: x.thickness_in })), footings: (a.footings || []).map((x) => ({ condition: x.item, widthIn: x.width_in, depthIn: x.depth_in, bars: bars(x.bars) })),
        pads: (a.pads || []).map((x) => ({ condition: x.item, lengthIn: x.length_in, widthIn: x.width_in, depthIn: x.depth_in })), mat, vapor: !!a.vapor_barrier, wastePct: a.waste_pct, lapPct: a.lap_pct }, P(), uppOf);
      if (t.error) throw new Error(t.error);
      const r = t.result, wrote = {};
      if (a.apply) {
        t.sets.forEach((x) => { const c = P().conditions.find((q) => q.id === x.condId); if (c) c[x.field] = x.value; });
        const by = {}; t.rows.forEach((x) => { (by[x.condId] = by[x.condId] || []).push({ name: x.name, qty: x.qty }); });
        Object.keys(by).forEach((id) => { const c = P().conditions.find((q) => q.id === id); wrote[c.name] = rows(c, 'concrete', by[id]); });
      }
      const none = 'needs a size: not figured';
      return text({ slabs: r.slabs.map((x) => ({ item: x.name, sf: r2(x.sf), thickness_in: x.thicknessIn || undefined, cy: x.cy == null ? none : r2(x.cy), edge_form_lf: r2(x.edgeFormLf), bar_lb: x.barLb ? r2(x.barLb) : undefined, vapor_barrier_sf: x.vaporSf ? r2(x.vaporSf) : undefined })),
        footings: r.footings.map((x) => ({ item: x.name, lf: r2(x.lf), width_in: x.widthIn || undefined, depth_in: x.depthIn || undefined, cy: x.cy == null ? none : r2(x.cy), form_sf: r2(x.formSf), bar_lb: x.barLb ? r2(x.barLb) : undefined })),
        pads: r.pads.map((x) => ({ item: x.name, count: x.count, cy_each: x.cyEach == null ? undefined : r2(x.cyEach), cy: x.cy == null ? none : r2(x.cy), form_sf: r2(x.formSf) })),
        cy_in_place: r2(r.cy), waste_pct: r.wastePct, waste_pct_is: r.wasteIsAllowance ? 'an allowance, not a figure from the spec' : undefined, cy_to_order: r2(r.orderCy), cy_rounded_up_to_the_half_yard: r.orderHalfYards,
        edge_form_lf: r2(r.edgeFormLf), form_sf: r2(r.formSf), bar_lb: r2(r.rebarLb), bar_tons: r2(r.rebarTons), lap_pct: r.rebarLb ? r.lapPct : undefined, lap_pct_is: r.rebarLb && r.lapIsAllowance ? 'an allowance' : undefined, vapor_barrier_sf: r.vaporSf ? r2(r.vaporSf) : undefined,
        needs_a_size: r.needs.length ? r.needs : undefined, notes: t.notes, rows_written: a.apply ? wrote : undefined });
    });
  /* ---------- an item's assembly: parts figured per unit, from the outline, the volume, or a formula ---------- */
  const partShape = z.object({ name: z.string().min(1).max(80), by: z.enum(['unit', 'outline', 'volume', 'fixed', 'formula']).default('unit').describe('unit: quantity per SF, LF or EA of the item. outline: per LF round its traced areas. volume: per CY (the item needs a thickness or section). fixed: this quantity once. formula: worked out from measures and inputs'),
    quantity: z.number().positive().optional().describe('The quantity per unit, per LF of outline, per CY, or the fixed quantity. Not used with a formula'),
    formula: z.string().max(300).optional().describe('For by formula. Reads the measures area_sf, length_lf, outline_lf, perimeter_lf, wall_sf, count, volume_cy, weight_lb, the item\'s height_ft, and the named inputs, with + - * / ( ) and ceil, floor, round, min, max, sqrt. Example: ceil(length_lf * 12 / spacing_in) + 1'),
    labour: z.boolean().optional().describe('A labour row: the quantity is hours. It is priced by a person per hour, or at the item\'s labour class rate'), whole: z.boolean().optional().describe('Bought as whole things: rounded up'), no_waste: z.boolean().optional().describe('For a formula: do not add the item\'s waste'), pack: z.number().positive().optional().describe('Pack size: bought in whole packs of this many') });
  const partsOf = (list) => list.map((x) => { const q = { name: x.name.trim() }; if (x.by === 'formula') { q.by = 'formula'; q.formula = x.formula || ''; if (x.no_waste) q.noWaste = true; } else { if (x.by !== 'unit') q.by = x.by; q.factor = x.quantity || 0; } if (x.whole) q.whole = true; if (x.pack && !x.labour) q.pack = x.pack; if (x.labour) q.labour = true; return q; });
  const rowOut = (r) => r.labour ? { part: r.name, hours: r2(r.hours), needs_a_rate: r.problem && /hourly rate/.test(r.problem) ? 'a person types the hourly rate, or gives the item a labour class' : undefined, not_figured: r.problem && !/hourly rate/.test(r.problem) ? r.problem : undefined } : { part: r.name, quantity: r.problem ? undefined : r2(r.buy), packs: r.packs == null ? undefined : r.packs, not_figured: r.problem || undefined };
  tool(server, 'test_assembly', 'Work a parts list out on made-up measures, before putting it on an item: what 100 SF (or LF, or EA) of it calls for. Quantities only. A part that reads an input with no value is reported as not figured, never guessed.',
    { kind: z.enum(['area', 'linear', 'count']), parts: z.array(partShape).min(1).max(40), inputs: z.record(z.string(), z.number()).optional().describe('Named numbers the formulas read, such as {"spacing_in": 16, "sides": 2}'), waste_pct: z.number().min(0).max(100).optional(),
      on: z.number().positive().default(100).describe('The test quantity, in the item\'s unit'), outline_lf: z.number().min(0).optional(), height_ft: z.number().min(0).optional(), volume_cy: z.number().min(0).optional() },
    async (a) => {
      const asm = { name: 'test', kind: a.kind, parts: partsOf(a.parts), inputs: a.inputs || {}, wastePct: a.waste_pct || 0 }, bad = C.assemblyProblems(asm);
      const t = C.assemblyTest(asm, { qty: a.on, outline_lf: a.outline_lf, height_ft: a.height_ft, volume_cy: a.volume_cy });
      const look = C.assemblyWarnings(asm);
      return text({ on: a.on + ' ' + t.unit, with_waste: r2(t.order), rows: t.rows.map(rowOut), labour_hours: t.hours ? r2(t.hours) : undefined, look_at: look.length ? look : undefined, not_figured: t.problems.filter((m) => !/hourly rate/.test(m)).length ? t.problems.filter((m) => !/hourly rate/.test(m)) : undefined, would_not_save_because: bad.length ? bad : undefined });
    });
  tool(server, 'set_assembly', 'Write an item\'s assembly: the parts it is built from and the named inputs its formulas read. Each part is figured per unit, per LF of outline, per CY, as a fixed quantity, or by a formula over the item\'s measures. Rows a trade suite wrote are kept. Prices are not set here: a cost a person typed on a row of the same name is kept, and a new row has none until a person prices it. The item\'s own height, thickness and waste are not changed. Returns each part worked out on the item as it is measured now.',
    { item: z.string(), parts: z.array(partShape).min(1).max(40), inputs: z.record(z.string(), z.number()).optional().describe('Named numbers the formulas read. A value already on the item is kept unless given here') },
    async (a) => {
      const c = find(a.item); if (!c) throw new Error('No item named "' + a.item + '". list_items shows the names.');
      const asm = { name: c.name, kind: c.kind, parts: partsOf(a.parts), inputs: Object.assign({}, c.inputs || {}, a.inputs || {}) }, bad = C.assemblyProblems(asm).filter((m) => !(c.kind === 'linear' && /reads height_ft/.test(m)));
      if (bad.length) throw new Error('Not written. ' + bad.join(' '));
      const r = C.assemblyApply({ parts: c.parts || [], inputs: {} }, asm); c.parts = r.parts; c.inputs = asm.inputs;
      const all = JSON.parse(JSON.stringify(P().shapes)).map((sp) => Object.assign(sp, { approved: true })), line = C.rollup(P().conditions, all, uppOf, P().trades).find((l) => l.id === c.id), env = C.itemEnv({ kind: c.kind, area: c.kind === 'area' ? line.qty : 0, length: line.length, outline: line.outlineLf || 0, count: line.count, volume: line.volumeCy || 0, weight: line.weightLb || 0, height: c.height || 0 }, c.inputs);
      const rws = C.partRows(c.parts, line.order, { outlineLf: line.outlineLf != null ? line.outlineLf : line.length, volumeCy: line.orderCy || 0, lengthLf: c.kind === 'linear' ? line.length : line.outlineLf || 0, wastePct: line.wastePct || 0, env });
      return text({ item: c.name, measured: r2(line.qty) + ' ' + line.unit + ', counting measurements still pending', parts: rws.map(rowOut), inputs: c.inputs, look_at: C.assemblyWarnings(asm).length ? C.assemblyWarnings(asm) : undefined, not_figured: line.problems && line.problems.filter((m) => !/hourly rate/.test(m)).length ? line.problems.filter((m) => !/hourly rate/.test(m)) : undefined,
        prices: 'not set by this tool: a person prices the rows', note: 'A row that reads an input with no value stays at nothing until the input is given.' });
    });
};
