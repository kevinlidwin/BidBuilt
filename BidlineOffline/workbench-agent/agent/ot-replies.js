/* A reply in OpenTakeoff's shape, for an agent set up for that program (--opentakeoff-names).
 *
 * The shapes here were learned by running OpenTakeoff's open-source server (0.9.117, unchanged) beside this one with
 * the same calls and reading what it answered: the field names and how they nest. None of its code is here. Each
 * shaper adds OpenTakeoff's fields beside this server's own, from this server's own figures; where the two use one
 * name for different things (sheet: a number here, a file key there) OpenTakeoff's meaning wins in this mode.
 * A field this server has no figure for (a trace's confidence, a vector's pen weight) is left out, not made up. */
module.exports = function (h) {
  const { C, state, metaOf, all, keyOf, K } = h;
  const P = () => state.project, r2 = (v) => Math.round(v * 100) / 100, isNum = (v) => typeof v === 'number' && isFinite(v);
  const uppId = (id) => { const m = P() && P().sheets[id]; return m && m.scale && m.scale.upp ? m.scale.upp : null; };
  const shp = (id) => P() && P().shapes.find((s) => s.id === id), cnd = (id) => P() && P().conditions.find((c) => c.id === id);
  const cndNamed = (n) => P() && P().conditions.find((c) => c.name.toLowerCase() === String(n || '').toLowerCase());
  const keyById = (sid) => { const sh = all().find((x) => x.id === sid); return sh ? keyOf(sh) : sid; };
  const keyByNo = (n) => { const sh = all().find((x) => x.n === n); return sh ? keyOf(sh) : n; };
  const px = (pts) => pts.map((p) => [r2(p[0] * K), r2(p[1] * K)]);
  const role = (s) => { const c = cnd(s.condId); return s.kind === 'area' ? 'floor_area' : s.kind === 'deduct' ? 'deduct' : s.kind === 'count' ? 'count' : c && c.height > 0 ? 'surface_area' : 'linear'; };
  /** What one measurement comes to, in OpenTakeoff's field names. */
  const qty = (s) => {
    const u = uppId(s.sheetId), c = cnd(s.condId); if (s.kind === 'count' || !u) return {};
    if (s.kind === 'linear') { const plan = Math.max(0, C.pathLength(s.pts, !!s.closed) * u * (s.slope > 1 ? s.slope : 1) - (s.lessFt > 0 ? s.lessFt : 0)), legs = C.runVertical(s, c ? Math.max(0, c.rise || 0) + Math.max(0, c.drop || 0) : 0), o = { length_lf: r2(plan + legs) }; if (c && c.height > 0) o.area_sf = r2(plan * c.height); return o; }
    return { area_sf: r2(C.polyArea(s.pts) * u * u), perimeter_lf: r2(C.pathLength(s.pts, true) * u) };
  };
  const lines = () => { const Pj = P(), all2 = JSON.parse(JSON.stringify(Pj.shapes)).map((s) => Object.assign(s, { approved: true })); return C.rollup(Pj.conditions, all2, uppId, Pj.trades || []); };
  const markOut = (m) => { const c = m.condId ? cnd(m.condId) : null, o = { id: m.id, sheet: keyById(m.sheetId), type: { note: 'text', dim: 'dimension', hilite: m.box ? 'highlight' : 'highlight', pen: 'freehand' }[m.kind] || m.kind, text: m.text || '', condition: c ? c.name : '', condition_id: c ? c.id : '' };
    const p = px(m.pts || []);
    if (m.kind === 'cloud' || m.kind === 'hilite') o.rect = p; else if (m.kind === 'dim' || m.kind === 'arrow') { o.from = p[0]; o.to = p[1]; } else if (m.kind === 'callout') { o.target = p[0]; o.at = p[1]; } else if (p[0]) o.at = p[0];
    if (m.kind === 'bubble') o.r = Math.round((m.r || 0) * K);
    if (m.kind === 'dim') { const u = uppId(m.sheetId); if (u) o.length_lf = r2(C.pathLength(m.pts, false) * u); }
    return o; };
  const rfiOut = (r) => ({ id: r.id, number: 'RFI-' + String(r.no || 0).padStart(3, '0'), subject: String(r.question || '').split('\n')[0].slice(0, 120), question: r.question, status: /answer|closed|resolved/i.test(r.status || '') ? 'answered' : 'open', sheet: r.sheet || '', actor: r.by === 'agent' ? 'agent' : 'estimator', pending: r.by === 'agent' && /draft/i.test(r.status || ''), date: r.date || '', response: r.answer || '', response_date: r.answered || '', linked_markups: r.marks || [], conditions: [] });
  const sheetOut = (sh) => { const m = metaOf(sh) || {}, d = sh.scales && sh.scales.options && sh.scales.options[0], o = { sheet: keyOf(sh), page: sh.kind === 'stitch' ? 1 : +/p(\d+)$/.exec(sh.id)[1], width_pt: r2(sh.w), height_pt: r2(sh.h), width_px: r2(sh.w * K), height_px: r2(sh.h * K) }; if (m.label) o.sheet_number = m.label; if (d) o.detected_scale = d.text; return o; };

  /** A stitched sheet's reply the way OpenTakeoff gives it: its key, where each member sits, and the seam check's figures. */
  const stitchShape = (j) => { const rec = (P().stitches || []).find((r) => r.id === j.stitch), sh = all().find((x) => x.id === j.stitch); if (!rec) return j;
    j.stitch_id = rec.id; j.name = j.label; j.aligned = !!rec.aligned; if (sh) j.extent = { width_px: r2(sh.w * K), height_px: r2(sh.h * K) };
    j.members = rec.parts.map((p, i) => { const m = all().find((x) => x.id === p.sheet), at = sh && sh.parts[i] ? sh.parts[i].m : p.m; return { key: m ? keyOf(m) : p.sheet, dx: r2(at[4] * K), dy: r2(at[5] * K) }; });   // where each sits on the stitched sheet itself, whose corner is the top-left of them all
    const sc = (P().sheets[rec.id] || {}).scale; j.scale = sc && sc.upp ? { upp: sc.upp / K, scale_confirmed: !!sc.confirmed } : null;
    const c = j.seam_check; if (c && Array.isArray(c.joins)) { const ok = c.joins.filter((q) => q.checked !== false), worst = ok.slice().sort((a, b) => (b.max_off_pixels || 0) - (a.max_off_pixels || 0))[0];
      if (worst) Object.assign(c, { max_px: worst.max_off_pixels, p95_px: worst.p95_off_pixels, median_px: worst.median_off_pixels, max_in: worst.max_off_in, p95_in: worst.p95_off_in, median_in: worst.median_off_in, leftover_rotation_deg: worst.leftover_turn_degrees, sample_count: ok.reduce((n, q) => n + q.lines_matched, 0),
        discrepancies: ok.map((q) => ({ at: q.worst_at, miss_px: q.max_off_pixels, miss_in: q.max_off_in })) });
      c.withheld = !!c.held; c.passed = ok.length > 0 && !c.held && c.within_tolerance !== false; if (rec.held && !rec.held.unaligned) { c.rot_tolerance_deg = rec.held.rot_tolerance_deg; c.withheld_reasons = [c.note]; } }
    return j; };
  const SH = {
    load_plan(j) { const files = []; state.sheets.forEach((sh) => { if (files.indexOf(sh.file) < 0) files.push(sh.file); }); return Object.assign(Array.isArray(j) ? { list: j } : j, { file: files[files.length - 1], files: files, page_count: state.sheets.length, sheets: state.sheets.map(sheetOut) }); },
    sheet_info(j, t) { const sh = all().find((x) => x.n === (t.args && t.args.sheet)); if (!sh) return j; const m = metaOf(sh) || {}, sc = m.scale;
      Object.assign(j, sheetOut(sh), { has_vector_linework: j.drawn_lines > 0, seg_count: j.drawn_lines, scale_set: !!(sc && sc.upp), shape_count: P().shapes.filter((s) => s.sheetId === sh.id).length });
      if (sc && sc.upp) { j.upp = sc.upp / K; if (sc.text) j.label = sc.text; } return j; },
    set_scale(j, t) { const sh = all().find((x) => x.n === (t.args && t.args.sheet)), sc = sh && (metaOf(sh) || {}).scale; if (!sc || !sc.upp) return j; j.sheet = keyOf(sh); j.upp = sc.upp / K; if (t.label || sc.text) j.label = t.label || sc.text; j.source = t.label ? 'label' : t.raw && t.raw.calibrate ? 'calibrated' : t.raw && t.raw.use_detected ? 'detected' : 'upp'; j.confirmed = !!sc.confirmed; return j; },
    get_sheet_vectors(j, t) { const sh = all().find((x) => x.n === (t.args && t.args.sheet)); if (!sh || !Array.isArray(j.segments)) return j;
      j.sheet = keyOf(sh); j.sheet_px = [r2(sh.w * K), r2(sh.h * K)]; if (t.args.box) j.region = t.args.box.map((v) => r2(v * K)); j.points = [].concat.apply([], j.segments.map((g) => [g.from[0], g.from[1], g.to[0], g.to[1]]));
      j.total = j.in_box; j.offset = (t.args && t.args.cursor) || 0; j.limit = (t.args && t.args.limit) || 400; j.dropped = 0; return j; },
    sheet_context(j, t) { const sh = all().find((x) => x.n === (t.args && t.args.sheet)); if (!sh) return j; j.sheet = keyOf(sh); j.sheet_px = [r2(sh.w * K), r2(sh.h * K)]; j.region = j.box; j.has_vector_linework = !!j.has_linework;
      j.vectors = { segments: j.long_lines || [], kept: (j.long_lines || []).length, total_in_region: j.drawn_lines, truncated: !!j.lines_left_out, dropped: { short: Math.max(0, (j.drawn_lines || 0) - (j.long_lines || []).length - (j.lines_left_out || 0)), cap: j.lines_left_out || 0 } };
      const b = (t.args && t.args.box) || [0, 0, sh.w, sh.h], spans = sh.texts.filter((x) => x.x >= Math.min(b[0], b[2]) && x.x <= Math.max(b[0], b[2]) && x.y >= Math.min(b[1], b[3]) && x.y <= Math.max(b[1], b[3])).slice(0, 300).map((x) => ({ str: x.str.trim(), x0: r2(x.x * K), y0: r2((x.y - (x.h || 0)) * K), x1: r2((x.x + (x.w || 0)) * K), y1: r2(x.y * K) }));
      j.text = { spans: spans, count: spans.length }; return j; },
    one_click(j, t) { j.status_text = j.status; j.status = 'ok'; if (j.corners !== undefined) j.nverts = j.corners; if (t.verts === false) { delete j.polygon; delete j.verts; } else if (j.polygon) j.verts = j.polygon; return j; },
    measure_polygon(j, t) { const s = shp(j.id); j.nverts = s ? s.pts.length : (t.args.points || []).length; if (!t.args.item) delete j.shape_id; return j; },
    measure_line(j, t) { const s = shp(j.id); j.npts = s ? s.pts.length : (t.args.points || []).length; if (j.plan_lf === undefined) { j.plan_lf = j.length_lf; j.vertical_lf = 0; } if (t.raw && t.raw.rise_ft !== undefined) j.rise_ft = t.raw.rise_ft; if (t.raw && t.raw.drop_ft !== undefined) j.drop_ft = t.raw.drop_ft; if (t.route === 'measure_curve') { j.arcs = (t.args.bends || []).length; delete j.plan_lf; delete j.vertical_lf; } return j; },
    measure_surface(j, t) { const s = shp(j.id), c = s && cnd(s.condId); if (s) Object.assign(j, qty(s)); j.npts = s ? s.pts.length : 0; if (c) { j.condition = c.name; j.height_ft = c.height; } return j; },
    place_count(j) { j.committed = j.count; j.shape_ids = j.ids; return j; },
    cut_out(j) { const d = shp(j.id), par = shp(j.from_area); j.deduct_shape_id = j.id; j.parent_shape_id = j.from_area; j.hole_sf = j.cut_out_sf;
      if (par) { const u = uppId(par.sheetId), cuts = P().shapes.filter((s) => s.kind === 'deduct' && s.condId === par.condId && s.sheetId === par.sheetId && s.pts.length && C.pointInPoly(C.centroid(s.pts)[0], C.centroid(s.pts)[1], par.pts));
        if (u) j.parent_net = { area_sf: r2((C.polyArea(par.pts) - cuts.reduce((a, s) => a + C.polyArea(s.pts), 0)) * u * u), perimeter_lf: r2((C.pathLength(par.pts, true) + cuts.reduce((a, s) => a + C.pathLength(s.pts, true), 0)) * u) }; j.holes = cuts.length; }
      void d; return j; },
    edit_shape(j, t) { const s = shp(j.id); if (!s) return j; j.shape_id = s.id; j.changed = Object.keys(t.raw || {}).filter((k) => k !== 'shape_id' && k !== 'id' && (t.notUsed || []).indexOf(k) < 0); j.measure_role = role(s); j.nverts = s.pts.length; Object.assign(j, qty(s)); if (s.tag) j.label = s.tag; return j; },
    list_shapes(j) { if (!Array.isArray(j.shapes)) return j; j.shapes = j.shapes.map((o) => { const s = shp(o.id); if (!s) return o; const c = cnd(s.condId); return Object.assign(o, { sheet: keyById(s.sheetId), condition: c ? c.name : '', measure_role: role(s), nverts: s.pts.length, reviewed: !!s.approved, label: s.tag || undefined }, qty(s)); }); return j; },
    takeoff_summary(j) { const ls = lines(), list = Array.isArray(j) ? j : j.lines || [], tot = { total_sf: 0, total_sf_net: 0, lf: 0, lf_net: 0, ea: 0 };
      const conds = ls.filter((l) => l.qty > 0 || l.pending).map((l) => { const c = cnd(l.id) || {}, area = c.kind === 'area', wall = c.kind === 'linear' && c.height > 0, lin = c.kind === 'linear' && !wall, n = P().shapes.filter((s) => s.condId === l.id).length;
        const o = { id: l.id, finish_tag: l.name, multiplier: l.times || 1, waste_pct: r2(c.wastePct || 0), shape_count: n, floor_sf: area ? r2(l.qty) : 0, wall_sf: wall ? r2(l.qty) : 0, border_sf: l.border != null ? r2(l.border) : 0, lf: c.kind === 'linear' ? r2(l.length != null ? l.length : l.qty) : 0, ea: c.kind === 'count' ? l.qty : 0 };
        o.total_sf = r2(o.floor_sf + o.wall_sf); o.floor_sf_net = area ? r2(l.order) : 0; o.wall_sf_net = wall ? r2(l.order) : 0; o.lf_net = lin ? r2(l.order) : o.lf; o.total_sf_net = r2(o.floor_sf_net + o.wall_sf_net); o.sy_net = r2(o.total_sf_net / 9);
        tot.total_sf += o.total_sf; tot.total_sf_net += o.total_sf_net; tot.lf += o.lf; tot.lf_net += o.lf_net; tot.ea += o.ea; return o; });
      Object.keys(tot).forEach((k) => { tot[k] = r2(tot[k]); }); tot.sy_net = r2(tot.total_sf_net / 9);
      return { conditions: conds, totals: tot, scale_unconfirmed: all().filter((sh) => { const m = (metaOf(sh) || {}).scale; return m && m.upp && !m.confirmed; }).map(keyOf), lines: list }; },
    scope_duplicates(j, t) { const list = j.list || [], shape = (o) => ({ sheet: o.sheet, shape_a: o.shape_a, shape_b: o.shape_b, conditions: o.items, shared_floor_sf: o.sf, at: o.at });
      j.overlap_count = j.overlaps; j.collisions = list.filter((o) => o.kind !== 'double trace').map(shape); j.duplicates = list.filter((o) => o.kind === 'double trace').map(shape); j.shared_floor_sf = j.sf_counted_twice;
      j.floor_shapes = P().shapes.filter((s) => s.kind === 'area').length; if (t && t.args && t.args.min_fraction !== undefined) j.min_fraction = t.args.min_fraction; const per = {}; list.forEach((o) => { per[o.sheet] = (per[o.sheet] || 0) + (o.sf || 0); });
      j.by_sheet = Object.keys(per).map((k) => ({ sheet_id: isNum(+k) && !isNaN(+k) ? keyByNo(+k) : k, shared_floor_sf: r2(per[k]) })); j.unmeasured = all().filter((sh) => sh.kind !== 'stitch' && !uppId(sh.id)).map(keyOf); return j; },
    edit_condition(j, t) { const c = cndNamed(j.item || (t.args && t.args.item)); if (!c) return j; j.condition = c.name; j.condition_id = c.id; if (c.rise != null) j.rise_ft = c.rise; if (c.drop != null) j.drop_ft = c.drop; if (c.height) j.height_ft = c.height;
      j.effective_waste_pct = j.waste_pct; j.waste_pct = c.wastePct || 0;
      if (c.roll) { j.roll_setup = { material: c.roll.material, roll_width_ft: c.roll.width, roll_length_ft: c.roll.max || 0, seam_allowance_in: r2((c.roll.allow || 0) * 12), wall_overage_in: r2((c.roll.trim || 0) * 6), doorway_overage_in: c.roll.doorIn, direction: c.roll.dir === 'auto' ? 'auto' : c.roll.dir === 90 ? 'ns' : 'ew', price_unit: c.sy ? 'sy' : 'sf' };
        if (j.roll) { const n = j.roll.rooms_run_up_the_sheet; j.roll = Object.assign({ condition_id: c.id, finish_tag: c.name, material: c.roll.material, roll_width_ft: c.roll.width, roll_length_ft: c.roll.max || 0, direction: c.roll.dir === 'auto' ? (n > 0 ? 'ns' : 'ew') : c.roll.dir === 90 ? 'ns' : 'ew',
          order_qty: c.sy ? j.roll.sy : r2(j.roll.sy * 9), order_unit: c.sy ? 'sy' : 'sf', oversize: !!j.roll.longer_than_a_roll }, j.roll); } } return j; },
    edit_materials(j, t) { const c = cndNamed(j.item || (t.args && t.args.item)); if (!c) return j; j.condition = c.name; j.condition_id = c.id; j.materials = (c.parts || []).map((p) => ({ id: p.id, name: p.name, per: p.factor > 0 ? r2(1 / p.factor) : 0, basis: c.kind === 'area' ? 'area' : c.kind === 'linear' ? 'linear' : 'count', unit: p.unit || '', round: p.pack > 0, note: p.note || undefined, price: p.cost || null }));
      const raw = t.raw || {}; j.changed = { added: (raw.add || []).map((a) => { const p = (c.parts || []).find((q) => q.name === a.name); return p ? p.id : a.name; }), removed: raw.remove || [], patched: (raw.patch || []).map((q) => q.id) }; return j; },
    duplicate_condition(j, t) { const c = cndNamed(j.item), src = cndNamed(j.follows); if (c) { j.condition = c.name; j.condition_id = c.id; } if (src) { j.variant_of = src.id; j.family_id = src.twinOf || src.id; } if (t.raw && t.raw.label) j.variant_label = t.raw.label; j.inherited_rows = c && c.parts ? c.parts.length : 0; return j; },
    propose_condition_edit(j, t) { const c = cndNamed(j.item || (t.args && t.args.item)); if (!c) return j; j.condition = c.name; j.condition_id = c.id; const ch = j.would_change || {}, map = { wastePct: 'waste_pct', times: 'multiplier', height: 'height_ft', rise: 'rise_ft', drop: 'drop_ft', name: 'finish_tag', matCost: 'material', labCost: 'labor' };
      j.current = { finish_tag: c.name, waste_pct: c.wastePct || 0, multiplier: c.times || 1 }; j.proposed = {}; Object.keys(ch).forEach((k) => { j.proposed[map[k] || k] = ch[k]; }); if (t.raw && t.raw.rationale) j.rationale = t.raw.rationale; return j; },
    derive_base(j, t) { const c = cndNamed(j.item), src = cndNamed(t.args && t.args.from_item); if (c) { j.condition = c.name; } if (src) j.source_condition = src.name; const count = j.rooms; j.room_count = count;
      j.rooms = (j.ids || []).map((id) => { const s = shp(id), u = s && uppId(s.sheetId), gross = s && u ? C.pathLength(s.pts, true) * u : 0, less = s && s.lessFt > 0 ? Math.min(s.lessFt, gross) : 0; return { base_shape_id: id, source_shape_id: s && s.from ? s.from : undefined, sheet: s ? keyById(s.sheetId) : undefined, gross_lf: r2(gross), openings_lf: r2(less), net_lf: r2(gross - less) }; });
      j.committed = j.rooms.length; j.gross_lf = j.perimeterLF; j.total_lf = r2(j.rooms.reduce((a, q) => a + q.net_lf, 0)); return j; },
    derive_transitions(j, t) { j.between = [t.args && t.args.item_a, t.args && t.args.item_b]; j.committed = j.runs; j.total_lf = j.length_ft; j.run_count = j.runs; return j; },
    annotate(j, t) { const m = (P().marks || []).find((q) => q.id === j.id); return m ? Object.assign(j, markOut(m)) : j; },
    list_annotations(j) { const ids = (j.markups || []).map((q) => q.id), ms = (P().marks || []).filter((m) => ids.indexOf(m.id) >= 0); j.annotations = ms.map(markOut); j.unattached = ms.filter((m) => !m.condId).length; j.verdicts = (P().verdicts || []).map((v) => ({ id: v.id, shape_id: v.shapeId, actor: v.by || 'agent', text: v.note || '', verdict: v.verdict })); j.verdict_count = j.verdicts.length; return j; },
    mark_verdict(j, t) { j.actor = 'agent'; if (t.route === 'add_markup') { const m = (P().marks || []).find((q) => q.id === j.id); if (m) { j.sheet = keyById(m.sheetId); j.at = px(m.pts)[0]; j.text = (t.raw && t.raw.text) || ''; } } else if (t.raw && t.raw.shape_id) { j.shape_id = t.raw.shape_id; j.text = (t.raw && t.raw.text) || ''; } return j; },
    create_rfi(j) { const r = (P().rfis || []).find((q) => q.id === j.id); if (!r) return j; const o = rfiOut(r); o.note = 'Raised as the agent: a draft in the RFI log until a person sends it.'; o.status_here = j.status; return Object.assign(j, o); },
    list_rfis(j) { const rf = P().rfis || []; j.rfis = rf.map((r) => Object.assign({ rfi: r.no, status_here: r.status }, rfiOut(r))); j.open = j.rfis.filter((r) => r.status === 'open').length; j.pending = j.rfis.filter((r) => r.pending).length; return j; },
    find_text(j, t) { const list = Array.isArray(j) ? j : j.list || []; if (Array.isArray(j)) j = { list: list }; const one = t.args && t.args.sheet; if (one) j.sheet = keyByNo(one); j.q = t.args && t.args.query; j.count = list.length; j.truncated = !!j.more;
      j.hits = list.map((o) => ({ str: o.text, sheet: typeof o.sheet === 'number' ? keyByNo(o.sheet) : o.sheet, bbox: [o.x, r2(o.y - o.h), r2(o.x + o.w), o.y], center: [r2(o.x + o.w / 2), r2(o.y - o.h / 2)] })); return j; },
    read_sheet_text(j, t) { const list = Array.isArray(j) ? j : j.list || []; return { sheet: t.args && t.args.sheet ? keyByNo(t.args.sheet) : undefined, items: list.map((o) => ({ str: o.text, x: o.x, y: o.y, w: o.w, h: o.h, sheet: typeof o.sheet === 'number' ? keyByNo(o.sheet) : o.sheet })), text: list.map((o) => o.text).join(' ') }; },
    view_sheet(j, t) { const sh = all().find((x) => x.n === (t.args && t.args.sheet)); if (sh) { j.sheet = keyOf(sh); j.sheet_px = [r2(sh.w * K), r2(sh.h * K)]; } if (j.width !== undefined) { j.img_px = [j.width, j.height]; j.img_w = j.width; j.img_h = j.height; } if (isNum(j.pictureScale)) j.zoom = j.pictureScale; j.overlay = !!(t.args && t.args.overlay); if (j.measurements_drawn !== undefined) j.shapes_drawn = j.measurements_drawn; return j; },
    detect_rooms(j) { if (!Array.isArray(j.rooms)) return j; j.rooms = j.rooms.map((o) => { const s = shp(o.id); return Object.assign(o, { label: o.room, shape_id: o.id, condition: o.item, nverts: s ? s.pts.length : undefined }, s ? qty(s) : {}); }); j.detected = j.rooms.length; j.withheld = { total: (j.not_outlined || []).length + (j.open_to_each_other || []).length, unresolved: (j.not_outlined || []).length, list: j.not_outlined }; return j; },
    count_marks(j) { const list = j.list || []; j.mark_count = j.marks; j.marks = list.map((o) => ({ mark: o.mark, count: o.count, per_sheet: o.by_sheet })); j.complete = true; return j; },
    estimate_summary(j) { const m = (P().markups) || {}; if (j.base_bid) { j.material = j.base_bid.material; j.labor = j.base_bid.labour; j.tax = j.base_bid.tax; j.overhead = j.base_bid.overhead; j.profit = j.base_bid.profit; j.cost = r2((j.base_bid.material || 0) + (j.base_bid.labour || 0) + (j.base_bid.tax || 0)); } j.unpriced_items = j.unpriced; j.complete = !(j.unpriced || []).length; j.settings = { tax_pct: m.taxPct || 0, overhead_pct: m.overheadPct || 0, profit_pct: m.profitPct || 0, profit_mode: m.profitMode === 'margin' ? 'margin' : 'markup' };
      (j.lines || []).forEach((l) => { l.finish_tag = l.item; l.material_qty = l.order; l.labor_qty = l.quantity; l.labor_rate = l.labour_rate; l.material_cost = l.material; l.labor_cost = l.labour; const c = cndNamed(l.item); if (c) { l.id = c.id; l.key = c.id + ':' + l.unit; l.main = true; l.optional = !!c.alt; l.materials = (c.parts || []).map((p) => ({ name: p.name, unit: p.unit || '', price: p.cost || null, priced: p.cost > 0 })); } l.status = l.total > 0 ? 'priced' : 'unpriced'; l.missing = l.total > 0 ? [] : ['material', 'labor']; }); if (j.base_bid) j.total = j.base_bid.total; return j; },
    undo_last(j) { const tools = Array.isArray(j.undone) ? j.undone : [j.undone]; j.undone_tools = tools; j.undone = tools.length; j.steps = tools.map((x, i) => ({ seq: (j.more_to_undo || 0) + tools.length - i, tool: x, op: x })); j.shape_count = j.measurements_now; j.remaining = j.more_to_undo; return j; },
    delete_shape(j) { if (j.removed !== undefined) j.deleted = j.removed; if (j.measurements_left !== undefined) j.shape_count = j.measurements_left; return j; },
    open_suite(j) { const list = j.opened || j.suites || []; if (!Array.isArray(list)) return j; j.suites = list.map((s) => ({ id: s.suite, label: s.suite, divisions: [s.division], tools: s.tool ? [s.tool] : [], method: s.method || s.figures, presets: (s.item_names || []).map((n) => ({ tag: n })) })); j.next = 'Follow the method. A client that does not refresh its tool list can still call the suite\'s tool by name.'; if (j.opened) { j.opened = list.map((s) => s.suite); j.tools_enabled = list.filter((s) => s.tool && s.tool !== 'core tools').map((s) => s.tool); j.open_suites = j.opened; } return j; },
    stitch_sheets(j) { return stitchShape(j); }, align_stitch(j) { return stitchShape(j); },
    list_stitches(j) { if (Array.isArray(j.stitches)) j.stitches = j.stitches.map(stitchShape); return j; },
    sheet_graph(j) { const list = Array.isArray(j) ? j : j.sheets || []; const rooms = [], calls = [];
      const sheets = list.map((o) => { (o.points_to || []).forEach((q) => calls.push({ from: typeof o.sheet === 'number' ? keyByNo(o.sheet) : o.sheet, to: q.sheet !== undefined ? (typeof q.sheet === 'number' ? keyByNo(q.sheet) : q.sheet) : q, detail: q.detail })); return Object.assign({}, o, { sheet: typeof o.sheet === 'number' ? keyByNo(o.sheet) : o.sheet, sheet_number: o.number, role: o.kind, schedules: o.schedule_headings || [] }); });
      return { available: true, sheets: sheets, rooms: rooms, callouts: calls, counts: { rooms: rooms.length, schedules: sheets.reduce((n, o) => n + o.schedules.length, 0), callouts: calls.length }, list: list }; },
    compare_sheets(j, t) { j.sheet_a = keyByNo(t.args.earlier); j.sheet_b = keyByNo(t.args.sheet); j.diff_method = 'raster'; const al = j.slid_earlier_by_pixels || [0, 0]; j.alignment = { dx: al[0], dy: al[1], method: t.raw && t.raw.alignment ? 'manual' : 'none' };
      j.changed_regions = (j.areas || []).map((a, i) => ({ id: 'crg-' + (i + 1), type: a.added && a.removed ? 'modified' : a.added ? 'added' : 'removed', bounds: a.box, hull: [[a.box[0], a.box[1]], [a.box[2], a.box[1]], [a.box[2], a.box[3]], [a.box[0], a.box[3]]] })); j.flagged_shape_ids = j.measurements_over_a_change || []; return j; },
    count_marks(j) { const list = j.list || []; j.mark_count = j.marks; j.marks = list.map((o) => ({ mark: o.mark, count: o.count, per_sheet: o.by_sheet, occurrences: o.at || o.places || undefined })); const per = {}; list.forEach((o) => Object.keys(o.by_sheet || {}).forEach((k) => { (per[k] = per[k] || {})[o.mark] = o.by_sheet[k]; }));
      j.per_sheet = all().filter((sh) => sh.kind !== 'stitch').map((sh) => ({ sheet: keyOf(sh), counts: per[sh.n] || per[String(sh.n)] || {} })); j.skipped = []; j.complete = true; return j; },
    symbol_sweep(j) { if (j.count !== undefined) j.ea_total = j.count; j.committed = /pending/.test(j.status || '') ? j.count : 0; (j.matches || []).forEach((m) => { if (m.turned !== undefined) m.rotation = m.turned; }); return j; },
    set_pricing(j, t) { const c = cndNamed(j.item || (t.args && t.args.item)); if (c) { j.condition = c.name; j.condition_id = c.id; } const w = j.would_change || {}; j.pending = true; j.pricing = { unit: w.price_by || (t.raw && t.raw.unit), material: w.material_rate, labor: w.labour_rate }; return j; },
    set_estimate_settings(j) { const w = j.would_change || {}, m = P().markups || {}, d = P().proposalDoc || {}, pick = (k, was) => w[k] !== undefined ? w[k] : was; j.pending = true;
      j.estimate_settings = { tax_pct: pick('taxPct', m.taxPct || 0), overhead_pct: pick('overheadPct', m.overheadPct || 0), profit_pct: pick('profitPct', m.profitPct || 0), profit_mode: pick('profitMode', m.profitMode === 'margin' ? 'margin' : 'markup') };
      j.bid_proposal = { itemized: !!pick('itemized', d.itemized), scope_note: pick('scopeNote', d.scopeNote || ''), valid_days: pick('validDays', d.validDays || 0), inclusions: (pick('inclusions', d.inclusions || []) || []).join('\n'), exclusions: (pick('exclusions', d.exclusions || []) || []).join('\n'), terms: pick('terms', d.terms || '') };
      j.client_info = { client_name: pick('client', d.client || ''), client_address: pick('address', d.address || ''), client_reference: pick('reference', d.reference || '') }; j.settings_note = 'These are the settings as they would stand: they are held until a person accepts them in the app.'; return j; },
    resolve_tag(j, t) { if (j.status === undefined) j.status = 'resolved'; j.tag = t.raw && t.raw.tag; return j; }
  };
  ['export_estimate', 'export_marked_pdf', 'export_proposal', 'export_dxf', 'export_report', 'export_takeoff', 'rotate_page', 'reorder_pages', 'extract_pages', 'merge_documents'].forEach((n) => {
    const was = SH[n]; SH[n] = (j, t) => { if (was) j = was(j, t); const p = j.written || j.saved || j.path; if (typeof p === 'string') j.path = p; if (j.measurements_drawn !== undefined) j.shapes_drawn = j.measurements_drawn; if (j.sheets !== undefined && isNum(j.sheets)) j.sheets_marked = j.sheets; if (j.base_bid_total !== undefined) j.total = j.base_bid_total; if (j.shapes_written !== undefined) j.shapes = j.shapes_written;
      if (n === 'export_marked_pdf') { j.annotations_drawn = (P().marks || []).length; j.rfis_printed = (P().rfis || []).length; j.approvals_drawn = (P().verdicts || []).length; }
      if (n === 'export_estimate') { j.complete = !(P().conditions || []).some((c) => !(c.matCost > 0 || c.labCost > 0 || (c.parts || []).length)); }
      if (n === 'export_dxf' && t && t.args && t.args.sheet) { const sh = all().find((x) => x.n === t.args.sheet); if (sh) { j.sheet = keyOf(sh); const l = (metaOf(sh) || {}).label; if (l) j.sheet_number = l; } if (j.units === 'feet') j.units = 'ft'; }
      return j; }; });
  const ALIAS = { sheet_index: 'sheet_graph', open_plans: 'load_plan', sheet_vectors: 'get_sheet_vectors', measure_room: 'one_click', measure_path: 'measure_line', measure_curve: 'measure_line', measure_wall_area: 'measure_surface', check_overlaps: 'scope_duplicates', edit_item: 'edit_condition', duplicate_item: 'duplicate_condition',
    propose_item_edit: 'propose_condition_edit', find_transitions: 'derive_transitions', add_markup: 'annotate', list_markups: 'list_annotations', read_text: 'read_sheet_text', render_sheet: 'view_sheet', resolve_room: 'resolve_tag', save_project: 'export_takeoff', count_symbol: 'symbol_sweep' };
  /** A sheet a reply names by number here is named by its file key in OpenTakeoff. */
  function keyize(o) {
    if (Array.isArray(o)) return o.map(keyize); if (!o || typeof o !== 'object') return o;
    Object.keys(o).forEach((k) => { const v = o[k];
      if (k === 'sheet' && isNum(v)) { o.sheet_no = v; o.sheet = keyByNo(v); }
      else if ((k === 'sheets' || k === 'between_sheets') && Array.isArray(v) && v.length && v.every(isNum)) { o[k + '_no'] = v; o[k] = v.map(keyByNo); }
      else if (v && typeof v === 'object') keyize(v); });
    return o;
  }
  function shape(tool, j, t) {
    const fn = SH[tool] || SH[ALIAS[tool]]; if (fn && j && typeof j === 'object') { try { j = fn(j, t) || j; } catch (e) { if (j && !Array.isArray(j)) j.reply_shape_note = 'This reply could not be put in OpenTakeoff\'s shape: ' + (e.message || e); } }
    return keyize(j);
  }
  return { shape: shape };
};
