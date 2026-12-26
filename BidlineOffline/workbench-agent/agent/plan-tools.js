/* Tools for what a plan set says about its own numbers: whether a sheet is printed at the size its scale note was written
 * for, the quantity tables on road and utility sheets, earthwork from the cut and fill areas on cross sections, and
 * pipe runs from the labels on plan-and-profile sheets. The arithmetic is in src/plans.js. These tools report; they
 * record nothing in the takeoff. */
module.exports = function register(ctx) {
  const { tool, server, z, C, state, sheetOf, metaOf, uppOf, text, round } = ctx, PL = C.plans();
  const flat = (sheets) => (sheets && sheets.length ? sheets.map(sheetOf) : state.sheets).filter((sh) => sh.kind !== 'stitch');
  const STA = z.union([z.string(), z.number()]).describe('a station such as 48+58.99, or feet');
  const sta = (v) => { if (typeof v === 'number') return v; const n = PL.station(v); if (n == null) throw new Error('"' + v + '" does not read as a station. Write it as 48+58.99.'); return n; };

  tool(server, 'check_scale', 'Whether each sheet is printed at the size its scale note was written for. The note is set against the sheet\'s own stations, cross-section offsets or graphic scale bar. A half-size print gives lengths half as long and areas a quarter as big at the noted scale. Sheets with nothing to check against are listed, so one printed dimension can be measured there.',
    { sheet: z.number().int().optional() }, async ({ sheet }) => {
      if (!state.project) throw new Error('Open plans first.');
      const list = flat(sheet ? [sheet] : null), out = [], blind = [];
      list.forEach((sh) => { const k = sh.scales.check, o = sh.scales.options, set = uppOf(sh.id);
        if (!k) { if (o.length) blind.push(sh.n); return; }
        out.push({ sheet: sh.n, number: metaOf(sh).label || null, note: (o.find((q) => q.kind !== 'checked') || {}).text || null, checked_against: k.says, agrees: k.agrees === null ? undefined : k.agrees, printed_at: k.agrees === false ? k.size || 'not its noted scale' : undefined, feet_per_point: round(k.upp, 6),
          lengths_at_the_note_too_short_by: k.agrees === false ? round(k.times) + ' times' : undefined, scale_now_set: set ? (Math.abs(set / k.upp - 1) < 0.03 ? 'fits' : 'does not fit: ' + round(set, 6) + ' feet per point is set') : 'none' }); });
      const off = out.filter((q) => q.agrees === false), sizes = [...new Set(off.map((q) => q.printed_at))];
      return text({ checked: out.length, do_not_fit: off.length, sheets: out, have_a_note_but_nothing_to_check_it_with: blind.length ? blind : undefined,
        note: off.length && sizes.length === 1 && blind.length ? 'Every sheet that fails is ' + sizes[0] + '. The rest of the set was most likely printed the same way: measure one printed dimension on a sheet before using its note.' : undefined });
    });

  tool(server, 'read_quantity_tables', 'The quantity tables on road, bridge and utility sheets: rows by station with a unit and a TOTAL. Each table\'s rows are added up again and set beside the printed total. Reads tables lettered as text; a scanned summary sheet has to be read by eye.',
    { sheets: z.array(z.number().int()).optional() }, async ({ sheets }) => {
      if (!state.project) throw new Error('Open plans first.');
      const out = []; flat(sheets).forEach((sh) => PL.quantityTables(sh.texts).forEach((t) => out.push({ sheet: sh.n, title: t.title || null, unit: t.unit, rows: t.rows, sum_of_rows: t.sum, printed_total: t.total, adds_up: t.adds_up ? true : t.rounded ? 'printed total is rounded up' : false, at: [round(t.x, 1), round(t.y, 1)] })));
      const bare = flat(sheets).filter((sh) => sh.texts.length < 5).map((sh) => sh.n);
      return text({ tables: out.length, do_not_add_up: out.filter((t) => t.adds_up === false).length, list: out, sheets_with_no_text_to_read: bare.length ? bare : undefined, note: 'These are the designer\'s quantities, read off the sheet. They are not measured from the drawing.' });
    });

  tool(server, 'earthwork_from_sections', 'Cut and fill in cubic yards by average end areas, from the cut and fill areas printed on the cross-section sheets. Give the bridge or other gap where there is no earthwork, and the shrinkage, to get borrow or waste. Sections with no areas printed are listed: the volume there is carried from the sections either side.',
    { sheets: z.array(z.number().int()).optional(), from: STA.optional(), to: STA.optional(), gaps: z.array(z.object({ from: STA, to: STA })).optional().describe('Stretches with no earthwork, such as a bridge between its abutments'), shrink_pct: z.number().min(0).max(60).optional().describe('How much excavated soil loses when compacted into fill. 0 unless given: take it from the plans or the soils report'),
      other_cut_cy: z.number().min(0).optional().describe('Excavation from elsewhere on the job, such as a channel'), other_usable_pct: z.number().min(0).max(100).optional().describe('How much of that is fit for fill, 100 unless given'), sections: z.array(z.object({ station: STA, cut_sf: z.number().min(0), fill_sf: z.number().min(0) })).optional().describe('Sections read by eye, added to those found or put in their place') },
    async ({ sheets, from, to, gaps, shrink_pct, other_cut_cy, other_usable_pct, sections }) => {
      const found = [], bare = new Map();
      if (state.project) flat(sheets).forEach((sh) => { const x = PL.crossSections(sh.texts, sh.w, sh.h); if (!x.sections.length && !sheets) return; x.sections.forEach((s) => found.push(Object.assign({ sheet: sh.n }, s))); if (/section/.test(ctx.roleOf(sh).role)) x.bare.forEach((s) => bare.set(s, sh.n)); });
      const by = new Map(); found.forEach((s) => by.set(s.sta.toFixed(2), s)); (sections || []).forEach((s) => { const v = sta(s.station); by.set(v.toFixed(2), { sta: v, cut: s.cut_sf, fill: s.fill_sf, given: true }); bare.delete(v); });
      const list = [...by.values()].sort((a, b) => a.sta - b.sta), r = PL.earthwork(list, { from: from != null ? sta(from) : undefined, to: to != null ? sta(to) : undefined, gaps: (gaps || []).map((g) => [sta(g.from), sta(g.to)]), shrinkPct: shrink_pct, otherCut: other_cut_cy, otherUsePct: other_usable_pct });
      if (r.error) throw new Error(r.error + ' Cross sections were looked for as a station with C = and F = beside it.');
      const twoAreas = found.filter((s) => found.some((q) => q !== s && q.sta === s.sta && (q.cut !== s.cut || q.fill !== s.fill))).map((s) => PL.stationText(s.sta));
      return text({ sections_used: list.length, sections: list.map((s) => ({ station: PL.stationText(s.sta), cut_sf: s.cut, fill_sf: s.fill, sheet: s.sheet, given_by_hand: s.given })), stations_with_no_areas_printed: bare.size ? [...bare.keys()].sort((a, b) => a - b).map(PL.stationText) : undefined, read_twice_with_different_areas: twoAreas.length ? [...new Set(twoAreas)] : undefined,
        stretches: r.parts.map((p) => ({ from: PL.stationText(p.from), to: PL.stationText(p.to), sections: p.sections, cut_cy: round(p.cut, 1), fill_cy: round(p.fill, 1), longest_step_ft: p.longest_gap_ft ? round(p.longest_gap_ft, 1) : undefined, note: p.note })),
        cut_cy: round(r.cut, 1), fill_cy: round(r.fill, 1), usable_for_fill_cy: round(r.usable, 1), borrow_cy: r.borrow ? round(r.borrow, 1) : undefined, waste_cy: r.waste ? round(r.waste, 1) : undefined, shrinkage_pct: shrink_pct || 0,
        note: 'Average end areas, bank cubic yards for cut. Topsoil stripping, undercut and the fill in slope wraps at a bridge are not in these areas unless the sections show them.' });
    });

  tool(server, 'pipe_runs', 'Sewer, storm and water runs from the labels on plan-and-profile sheets (95\'-12" SDR35 @ 2.47%): length, size, material and slope, added up by size. A run lettered on the plan and again on the profile counts once. Pass labels read by eye for sheets whose lettering is drawn as lines.',
    { sheets: z.array(z.number().int()).optional(), labels: z.array(z.string()).max(500).optional() }, async ({ sheets, labels }) => {
      const list = (labels || []).map((t) => ({ text: t, sheet: 'given' })); let bare = [];
      if (state.project && (sheets || !labels)) { flat(sheets).forEach((sh) => sh.lines.forEach((l) => list.push({ text: l.text, sheet: sh.n }))); bare = flat(sheets).filter((sh) => sh.texts.length < 5).map((sh) => sh.n); }
      const r = PL.pipeRuns(list), unread = (labels || []).filter((t) => !PL.pipeLabel(t));
      return text({ runs: r.runs.length, by_size: r.totals.map((t) => ({ diameter_in: t.dia, material: t.material || null, runs: t.runs, length_ft: round(t.lf, 1) })), list: r.runs.map((q) => ({ length_ft: q.lf, diameter_in: q.dia, material: q.material || null, slope_pct: q.slope, sheets: q.sheets, lettered: q.seen > 1 ? q.seen + ' times, counted once' : undefined })), labels_not_read: unread.length ? unread : undefined, sheets_with_no_text_to_read: bare.length ? bare : undefined,
        note: 'Two different runs with the same length, size, material and slope would count as one: check the manhole numbers when a label is lettered more than twice. Lengths are as lettered, usually centre to centre of manholes.' });
    });
};
