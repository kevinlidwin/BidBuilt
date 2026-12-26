/* OpenTakeoff's way of calling, for an agent set up for that program (server started with --opentakeoff-names).
 *
 * Written from OpenTakeoff's published tool descriptions and its parity notes, read as a specification; no code of
 * theirs is here. In this mode every tool, under either name, speaks OpenTakeoff's conventions:
 *   - positions are image pixels at render scale 2.0 (PDF points x 2, origin top-left, y down), in and out;
 *   - a sheet is named by its number here, its file ("plan.pdf", "plan.pdf#2") or its title-block number ("A-101");
 *   - an item is a "condition"; a shape's points are "verts" or "pts"; ids are shape_id, proposal_id, rfi_id and so on;
 *   - a reply carries the field names OpenTakeoff documents (area_sf, length_lf, shape_id, upp, width_px and the
 *     rest) beside this server's own.
 * An argument this server has no counterpart for is not guessed at: the reply lists it under not_used. */
module.exports = function (h) {
  const { C, state, metaOf, stitched, sheetNo, path } = h, K = 2;
  let SHAPER = null; const shaper = () => SHAPER || (SHAPER = require('./ot-replies.js')({ C, state, metaOf, all, keyOf, K }));
  const isNum = (v) => typeof v === 'number' && isFinite(v);
  const scale = (v, k) => Array.isArray(v) ? v.map((x) => scale(x, k)) : isNum(v) ? v * k : v;
  const norm = (s) => String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  const all = () => state.sheets.concat(stitched());
  const keyOf = (sh) => sh.kind === 'stitch' ? sh.id : sh.file + (+/p(\d+)$/.exec(sh.id)[1] > 1 ? '#' + /p(\d+)$/.exec(sh.id)[1] : '');
  /** A sheet named the way OpenTakeoff names one, as this server's sheet number. */
  function sheetNum(v) {
    if (isNum(v)) return v;
    const s = String(v == null ? '' : v).trim(); if (/^\d+$/.test(s)) return +s;
    const m = /^(.*?)(?:#(\d+))?$/.exec(s), file = m[1].toLowerCase(), page = m[2] ? +m[2] : 1;
    const byFile = state.sheets.filter((sh) => sh.file.toLowerCase() === file || path.basename(sh.path || '').toLowerCase() === file || (sh.path || '').toLowerCase() === file);
    if (byFile.length) { const sh = byFile.find((x) => +/p(\d+)$/.exec(x.id)[1] === page); if (sh) return sh.n; throw new Error(m[1] + ' has no page ' + page + '.'); }
    const byLabel = all().filter((sh) => norm((metaOf(sh) || {}).label) === norm(s) || sh.id === s);
    if (byLabel.length === 1) return byLabel[0].n;
    if (byLabel.length > 1) throw new Error('More than one sheet is numbered ' + s + ' (sheets ' + byLabel.map((x) => x.n).join(', ') + '). Name it by its number here or by its file and page.');
    throw new Error('No sheet "' + s + '". Sheets open: ' + (all().map((sh) => sh.n + (metaOf(sh) && metaOf(sh).label ? ' (' + metaOf(sh).label + ')' : '') + ' ' + sh.file).join('; ') || 'none') + '.');
  }
  const sheetObj = (v) => { const n = sheetNum(v), sh = all().find((x) => x.n === n); if (!sh) throw new Error('There is no sheet ' + n + '.'); return sh; };
  /** A rectangle given as {x0,y0,x1,y1} or as two corners, as [x0, y0, x1, y1]. */
  const rect = (r) => !r ? undefined : Array.isArray(r) ? (Array.isArray(r[0]) ? [r[0][0], r[0][1], r[1][0], r[1][1]] : r) : [r.x0, r.y0, r.x1, r.y1];
  const shapeById = (id) => { const s = state.project && state.project.shapes.find((q) => q.id === id); if (!s) throw new Error('No measurement with id ' + id + '. list_shapes gives the ids.'); return s; };
  const condNamed = (n) => state.project && state.project.conditions.find((q) => q.name.toLowerCase() === String(n || '').toLowerCase());
  const itemName = (condId) => { const c = state.project.conditions.find((q) => q.id === condId); return c ? c.name : undefined; };
  const KIND = { floor_area: 'area', deduct: 'area', linear: 'length', surface_area: 'length', count: 'count' };
  const lines = (v) => Array.isArray(v) ? v : String(v || '').split(/\n|;/).map((x) => x.trim()).filter(Boolean);
  const mv = (a, from, to, f) => { if (a[from] !== undefined) { if (a[to] === undefined) a[to] = f ? f(a[from]) : a[from]; delete a[from]; } };

  /* What each of OpenTakeoff's tools needs beyond renaming. a holds the arguments as sent, positions still in image px.
   * A tool sets this server's argument names on a. ctl.pt lists the ones already put in points; ctl.say adds a note;
   * ctl.route names another tool that does this call's work here; ctl.after gives a second step to run on the result. */
  const PRE = {
    align_stitch(a, ctl) {
      if (a.tolerance_in === undefined) a.tolerance_in = 0.5;                                   // OpenTakeoff refuses a join whose lines are out by more than 1/2 in
      if (a.hold === undefined) a.hold = true;                                                  // and keeps the placement, holding the join, as OpenTakeoff does
      if (!a.anchor && !a.moving) return;
      if (!a.anchor || !a.moving) throw new Error('Give both anchor and moving, or neither to check the seam as it stands.');
      const st = stitched().find((x) => x.id === a.stitch); if (!st) throw new Error('No stitched sheet with that id. list_stitches gives them.');
      const A = scale(a.anchor, 1 / K), B = scale(a.moving, 1 / K), loc = (pp, p) => C.applyM(C.invertM(pp.m), p), inside = (pp, p) => { const q = loc(pp, p); return q[0] >= -1 && q[1] >= -1 && q[0] <= pp.ref.w + 1 && q[1] <= pp.ref.h + 1; };
      const pa = st.parts.find((pp) => inside(pp, A)), pb = st.parts.find((pp) => pp !== pa && inside(pp, B));
      if (!pa || !pb) throw new Error('anchor and moving must each lie on a different member sheet of the stitch, in the stitched sheet\'s own pixels.');
      a.sheet_a = pa.ref.n; a.a1 = loc(pa, A); a.a2 = loc(pa, [A[0] + 200, A[1]]); a.sheet_b = pb.ref.n; a.b1 = loc(pb, B); a.b2 = loc(pb, [B[0] + 200, B[1]]);
      ['a1', 'a2', 'b1', 'b2', 'sheet_a', 'sheet_b'].forEach((k) => ctl.pt.add(k)); delete a.anchor; delete a.moving;
      ctl.say('The sheet under moving was slid so that point meets anchor; its turn and size were kept.');
    },
    annotate(a) {
      const t = a.type; delete a.type; const need = (k, what) => { if (!a[k]) throw new Error(what); };
      if (t === 'cloud' || t === 'highlight') { const r = rect(a.rect); if (!r) throw new Error('A ' + t + ' needs rect.'); a.kind = t === 'cloud' ? 'cloud' : 'box'; a.points = [[r[0], r[1]], [r[2], r[3]]]; }
      else if (t === 'dimension') { need('from', 'A dimension needs from and to.'); need('to', 'A dimension needs from and to.'); a.kind = 'dim'; a.points = [a.from, a.to]; }
      else if (t === 'arrow') { need('from', 'An arrow needs from and to.'); need('to', 'An arrow needs from and to.'); a.kind = 'arrow'; a.points = [a.from, a.to]; }
      else if (t === 'text') { need('at', 'A text note needs at.'); a.kind = 'note'; a.points = [a.at]; }
      else if (t === 'callout') { need('at', 'A callout needs at and target.'); need('target', 'A callout needs at and target.'); a.kind = 'callout'; a.points = [a.target, a.at]; }
      else if (t === 'bubble') { need('at', 'A bubble needs at.'); a.kind = 'bubble'; a.points = [a.at]; if (isNum(a.r)) a.radius = a.r / K; }
      else throw new Error('type must be cloud, text, callout, highlight, arrow, bubble or dimension.');
      ['rect', 'from', 'to', 'at', 'target', 'r'].forEach((k) => delete a[k]);
    },
    ceiling_takeoff(a) { if (a.draw === undefined) a.draw = true; if (a.wall_angle === undefined && a.draw) a.wall_angle = (a.condition || a.item || 'ACT-1') + '-WA'; },   // OpenTakeoff commits the wall angle as runs
    compare_sheets(a, ctl) { mv(a, 'sheet_a', 'earlier'); mv(a, 'sheet_b', 'sheet'); if (a.alignment && typeof a.alignment === 'object') { a.alignment = { dx: (a.alignment.dx || 0) / K, dy: (a.alignment.dy || 0) / K }; ctl.pt.add('alignment'); } },
    count_marks(a) { mv(a, 'commit', 'apply'); },
    create_rfi(a) { if (a.title) { a.question = a.question ? a.title + '\n' + a.question : a.title; delete a.title; } },
    cut_out(a, ctl) { if (a.parent_shape_id) { const s = shapeById(a.parent_shape_id); a.sheet = sheetNo(s.sheetId); a.item = itemName(s.condId); ctl.pt.add('sheet'); delete a.parent_shape_id; } },
    derive_base(a) { mv(a, 'source_condition', 'from_item'); mv(a, 'condition', 'base_item'); if (Array.isArray(a.openings)) a.openings = a.openings.map((o) => o && o.shape_id ? { id: o.shape_id, lf: o.lf } : o); },
    derive_transitions(a) { mv(a, 'condition_a', 'item_a'); mv(a, 'condition_b', 'item_b'); mv(a, 'max_gap_in', 'gap_ft', (v) => v / 12); mv(a, 'min_run_in', 'min_run_ft', (v) => v / 12); },
    duplicate_condition(a) { mv(a, 'label', 'new_name'); },
    edit_condition(a, ctl) { rollArg(a, ctl); },
    propose_condition_edit(a, ctl) { mv(a, 'finish_tag', 'name'); rollArg(a, ctl); },
    __roll(a, ctl) {
      const rs = a.roll_setup; if (rs === undefined) return; delete a.roll_setup;
      if (rs === null) { a.roll = null; return; }
      const c = condNamed(a.condition || a.item), was = (c && c.roll) || {}, width = rs.roll_width_ft || was.width;
      if (!(width > 0)) throw new Error('roll_setup needs roll_width_ft the first time an item is made roll goods.');
      const fresh = !c || !c.roll || (rs.material && was.material !== rs.material), r = { width_ft: width };
      if (rs.material) r.material = rs.material; else if (fresh) ctl.say('roll_setup names no material class, so no seam allowance or overage was added: give material, or the allowances themselves.');
      if (rs.roll_length_ft !== undefined) r.max_roll_ft = rs.roll_length_ft;
      if (rs.wall_overage_in !== undefined) r.trim_ft = rs.wall_overage_in * 2 / 12;                  // OpenTakeoff adds it at each end of a cut; here trim is per cut
      if (rs.seam_allowance_in !== undefined) r.seam_allowance_in = rs.seam_allowance_in;
      if (rs.doorway_overage_in !== undefined) r.doorway_overage_in = rs.doorway_overage_in;
      if (rs.direction !== undefined) r.direction = { ns: 'up', ew: 'across', auto: 'auto' }[rs.direction] || rs.direction; else if (fresh) r.direction = 'auto';
      if (rs.price_unit !== undefined) a.priced_by_sy = String(rs.price_unit).toLowerCase() === 'sy';
      a.roll = r;
      if ((rs.doorway_overage_in > 0) || (fresh && rs.material)) ctl.say('The doorway overage is kept with the set-up but not added to any cut: a room outline here does not record its doorways.');
    },
    edit_materials(a, ctl) {
      if (!a.add && !a.remove && !a.patch) return;
      const c = condNamed(a.condition || a.item); if (!c) throw new Error('No item named "' + (a.condition || a.item) + '".');
      let parts = (c.parts || []).map((p) => ({ id: p.id, name: p.name, per_unit: p.factor, cost_each: p.cost || 0 }));
      (a.remove || []).forEach((id) => { parts = parts.filter((p) => p.id !== id && p.name !== id); });
      (a.patch || []).forEach((q) => { const p = parts.find((x) => x.id === q.id || x.name === q.id); if (!p) throw new Error('No supporting-material row with id ' + q.id + '.'); const f = q.fields || {};
        if (f.name) p.name = String(f.name); if (f.per > 0) p.per_unit = 1 / f.per; if (f.unit !== undefined) p.unit = String(f.unit); if (f.round !== undefined) p.whole_units = !!f.round; if (f.note !== undefined) p.note = String(f.note);
        if (f.basis !== undefined && !basisOk(c, f.basis)) ctl.say('Row "' + p.name + '": a row here is figured on its own item\'s quantity, so basis "' + f.basis + '" was not kept.'); });
      (a.add || []).forEach((r) => { if (r.basis !== undefined && !basisOk(c, r.basis)) { ctl.say('Row "' + r.name + '" was not added: a row here is figured on its own item\'s quantity (' + (c.kind === 'area' ? 'area' : c.kind === 'linear' ? 'linear' : 'count') + '), not on "' + r.basis + '".'); return; }
        if (r.per > 0) parts.push({ name: r.name, per_unit: 1 / r.per, cost_each: 0, unit: r.unit, whole_units: r.round !== false, note: r.note }); else ctl.say('Row "' + r.name + '" has no coverage rate, so it was not added.'); });
      a.parts = parts.filter((p) => p.per_unit > 0).map((p) => { const o = { name: p.name, per_unit: p.per_unit, cost_each: p.cost_each }; ['unit', 'whole_units', 'note'].forEach((k) => { if (p[k] !== undefined && p[k] !== null) o[k] = p[k]; }); return o; }); delete a.add; delete a.remove; delete a.patch;
      ctl.say('A row\'s coverage rate (units covered per purchase unit) is kept here as its amount per unit, 1 divided by the rate.');
    },
    edit_shape(a, ctl) { mv(a, 'label', 'room'); const as = { floor_area: 'area', deduct: 'deduct', linear: 'length', surface_area: 'length' }[a.role]; if (as) { a.as = as; if (a.role === 'surface_area') ctl.say('A wall surface here is a run under a length item that has a height: name such an item in condition.'); delete a.role; } },
    export_proposal(a, ctl) {
      const co = a.company; if (co === undefined) return; delete a.company;
      const more = co && typeof co === 'object' ? [co.address, co.phone, co.email, co.license ? 'Licence ' + co.license : null].filter(Boolean) : [], name = co && typeof co === 'object' ? co.name : String(co || '');
      ctl.also = () => ({ name: 'set_estimate_settings', args: Object.assign({ note: 'Letterhead passed with export_proposal' }, name ? { company: name } : {}, more.length ? { company_contact: more } : {}), as: 'company_held' });
      ctl.say('The company passed with this call was not printed: a letterhead comes only from settings a person has accepted. It was put forward as a held settings change (company_held) for them to accept; write the proposal again after that.');
    },
    export_dxf(a) { if (a.units) { a.metric = a.units === 'metric'; delete a.units; } },
    get_sheet_vectors(a) { if (a.region) { a.box = rect(a.region); delete a.region; } else if (!a.box && a.sheet != null) { const sh = sheetObj(a.sheet); a.box = [0, 0, sh.w * K, sh.h * K]; } a.limit = Math.min(a.limit || 20000, 20000); },
    glazing_takeoff(a) { if (Array.isArray(a.grid)) a.grid = a.grid.map((g) => g && g.shape_id ? { shape: g.shape_id, bays: g.bays, rows: g.rows } : g); },
    load_plan(a) { if (a.path) { a.paths = [a.path]; delete a.path; } if (a.merge !== undefined) { a.add = !!a.merge && !!state.project; delete a.merge; } },
    mark_verdict(a, ctl) {
      if (a.shape_id) { a.id = a.shape_id; delete a.shape_id; if (!a.verdict) a.verdict = 'ok'; mv(a, 'text', 'note'); return; }
      if (a.sheet != null && a.at) { ctl.route = 'add_markup'; a.kind = 'note'; a.points = [a.at]; a.text = 'AGENT' + (a.text ? ': ' + a.text : ''); delete a.at; ctl.say('A mark at a point on a sheet is kept here as a note reading AGENT.'); return; }
      if (!a.id) throw new Error('Give shape_id to mark a measurement, or sheet and at to mark a spot.');
    },
    measure_line(a, ctl) { if (Array.isArray(a.arc_through) && a.arc_through.length) { ctl.route = 'measure_curve'; a.kind = 'length'; a.bends = a.arc_through; if (a.rise_ft !== undefined || a.drop_ft !== undefined) ctl.say('A curved run\'s own rise and drop: set them with edit_shape.'); } delete a.arc_through; },
    measure_polygon(a, ctl) {
      mv(a, 'label', 'room');
      if (Array.isArray(a.arc_through) && a.arc_through.length) { ctl.route = 'measure_curve'; a.kind = 'area'; a.bends = a.arc_through; if (a.role === 'deduct') ctl.say('A curved cut-out: measure it, then edit_shape with role "deduct".'); delete a.role; }
      else if (a.role) { a.deduct = a.role === 'deduct'; delete a.role; }
      delete a.arc_through;
    },
    measure_surface(a, ctl) { if (Array.isArray(a.arc_through) && a.arc_through.length) ctl.say('arc_through is not taken on a wall surface here: trace the curve with more points.'); else delete a.arc_through; },
    one_click(a, ctl) { mv(a, 'label', 'room'); if (a.role) { a.deduct = a.role === 'deduct'; delete a.role; } ctl.verts = !!a.return_verts; delete a.return_verts; if (a.boundary === undefined && a.fallback_boundary === undefined) a.fallback_boundary = 'centre'; },   // the drawing's own lines first; where the picture has to answer, OpenTakeoff's outline runs down the middle of the wall line (run side by side, its areas match that, not the wall face)
    detect_rooms(a, ctl) { if (a.role === 'floor_area') delete a.role; delete a.return_verts; if (a.assign_from_schedule === false) delete a.assign_from_schedule; },
    plumbing_rollup(a) { if (Array.isArray(a.pipes)) a.pipes = a.pipes.map((p) => { if (!p || typeof p !== 'object') return p; const o = Object.assign({}, p); if (o.insulate !== undefined) { o.insulated = !!o.insulate; delete o.insulate; } return o; }); },
    propose_takeoff(a) { if (a.label || a.rationale) { a.note = [a.label, a.rationale].filter(Boolean).join(': '); delete a.label; delete a.rationale; } },
    read_sheet_text(a) { if (a.region) { a.box = rect(a.region); delete a.region; } },
    revise_proposal(a) { mv(a, 'proposal_id', 'proposal'); },
    rotate_page(a) { if (a.sheet != null && !a.file) { const sh = sheetObj(a.sheet); if (sh.kind === 'stitch') throw new Error('A stitched sheet is not a page of a file.'); a.file = sh.path; a.pages = [+/p(\d+)$/.exec(sh.id)[1]]; delete a.sheet; } if (a.angle != null) { a.degrees = +a.angle; delete a.angle; } },
    scope_duplicates() {},
    set_estimate_settings(a, ctl) {
      const p = a.proposal; if (p && typeof p === 'object') { if (p.inclusions != null) a.inclusions = lines(p.inclusions); if (p.exclusions != null) a.exclusions = lines(p.exclusions); if (p.valid_days != null) a.valid_days = p.valid_days;
        ['itemized', 'scope_note', 'terms'].forEach((k) => { if (p[k] != null) a[k] = p[k]; }); delete a.proposal; }
      const cl = a.client; if (cl && typeof cl === 'object') { a.client = cl.name || ''; if (cl.address) a.project_address = cl.address; if (cl.reference) a.client_reference = cl.reference; }
      const co = a.company; if (co && typeof co === 'object') { a.company = co.name || ''; const more = [co.address, co.phone, co.email, co.license ? 'Licence ' + co.license : null].filter(Boolean); if (more.length) a.company_contact = more; if (!a.company) delete a.company; }
    },
    set_pricing(a, ctl) {
      if (a.material !== undefined) { if (a.material !== null) a.material_rate = a.material; delete a.material; } if (a.labor !== undefined) { if (a.labor !== null) a.labour_rate = a.labor; delete a.labor; }
      if (a.line !== undefined && a.unit === undefined) { a.unit = a.line; } if (a.line !== undefined) { if (a.line !== a.unit) ctl.say('An item has one priced line here: line "' + a.line + '" was not priced apart from its main line.'); delete a.line; }
      mv(a, 'unit', 'price_by');
      if (Array.isArray(a.materials)) { a.parts = a.materials.filter((m) => m && m.price != null).map((m) => ({ name: m.name, price: m.price })); delete a.materials; }
    },
    set_scale(a, ctl) {
      if (a.label) { const o = C.parseScaleNotes([String(a.label)]); if (!o.length) throw new Error('"' + a.label + '" does not read as a scale. Write it as on the drawing, for example 1/4" = 1\'-0" or 1:100.'); a.feetPerPoint = o[0].upp; ctl.pt.add('feetPerPoint'); ctl.label = o[0].text; delete a.label; }
      else if (isNum(a.upp)) { a.feetPerPoint = a.upp * K; ctl.pt.add('feetPerPoint'); delete a.upp; }
      else if (a.calibrate) { a.from = a.calibrate.p1; a.to = a.calibrate.p2; a.realLength = a.calibrate.feet + ' ft'; delete a.calibrate; }
      else if (a.use_detected) { a.noteIndex = 0; delete a.use_detected; }
    },
    sheet_context(a) { if (a.region) { a.box = rect(a.region); delete a.region; } mv(a, 'min_len_px', 'min_length_pt', (v) => v / K); mv(a, 'max_segments', 'max_lines', (v) => Math.min(v, 4000)); },
    stitch_sheets(a, ctl) {
      if (Array.isArray(a.members)) { a.placements = a.members.map((m) => ({ sheet: sheetNum(m.key), dx: (m.dx || 0) / K, dy: (m.dy || 0) / K })); if (!a.sheets) a.sheets = a.members.map((m) => m.key); delete a.members; }
      const al = a.align; delete a.align;
      if (a.hold === undefined && !a.placements) a.hold = true;                                // set side by side to start with: held until align_stitch has lined it up, as in OpenTakeoff
      if (al && al.anchor && al.moving) ctl.after = (first) => ({ name: 'align_stitch', args: { stitch: first.stitch, anchor: al.anchor, moving: al.moving } });
    },
    sweep_schedule_row(a) { if (a.tag) { a.mark = a.tag; if (!a.item) a.item = a.tag; delete a.tag; } mv(a, 'commit', 'apply'); },
    symbol_sweep(a, ctl) {
      if (a.seed_rect) { a.box = rect(a.seed_rect); delete a.seed_rect; } if (Array.isArray(a.exclude)) a.exclude = a.exclude.map(rect);
      a.apply = !!a.commit; delete a.commit; a.count_example = !!a.commit_seed; delete a.commit_seed;      // OpenTakeoff commits nothing, and leaves the example out, unless asked
      if (a.match === undefined) a.match = 'auto';                                                     // by the symbol's own lines, as OpenTakeoff matches; by its picture where the box holds none
      if (a.tolerance_px !== undefined) { a.tolerance_pt = a.tolerance_px / K; delete a.tolerance_px; }
      if (a.scope === 'set' && a.count_example) throw new Error('commit_seed is for sheet scope: across the set the example may be a legend or detail drawing.');
    },
    undo_last(a) { mv(a, 'n', 'steps'); },
    view_sheet(a) { if (a.region) { a.box = rect(a.region); delete a.region; } mv(a, 'px', 'maxPixels'); if (a.marks && typeof a.marks === 'object') { const m = {}; Object.keys(a.marks).forEach((k) => { m[k] = scale(a.marks[k], 1 / K); }); a.marks = m; } },
    resolve_tag(a) { mv(a, 'tag', 'room'); },
    find_text(a) { mv(a, 'q', 'query'); if (a.region) { a.box = rect(a.region); delete a.region; } }
  };
  /* Names OpenTakeoff uses for what this server calls something else, wherever they appear. */
  const RENAME = { condition: 'item', verts: 'points', pts: 'points', shape_id: 'id', annotation_id: 'id', verdict_id: 'id', proposal_id: 'id', rfi_id: 'rfi', output_path: 'path', wait_s: 'wait_seconds', rationale: 'note' };
  const POINTS = ['points', 'box', 'from', 'to', 'x', 'y', 'a1', 'a2', 'b1', 'b2', 'exclude', 'min_length_pt'];

  /** OpenTakeoff's arguments for a tool, as this server's. ownOf(tool): the names a tool takes. Returns { args, notUsed, notes, route, after }. */
  const basisOk = (c, b) => b === (c.kind === 'area' ? 'area' : c.kind === 'linear' ? 'linear' : 'count');
  function rollArg(a, ctl) { return PRE.__roll(a, ctl); }
  function translate(name, raw, ownOf) {
    const a = Object.assign({}, raw), ctl = { pt: new Set(), notes: [], route: null, after: null, also: null, verts: null, label: null }; ctl.say = (t) => { if (ctl.notes.indexOf(t) < 0) ctl.notes.push(t); };
    const pre = PRE[name]; if (pre) pre(a, ctl);
    const own = ownOf(ctl.route || name), pt = ctl.pt;
    Object.keys(RENAME).forEach((k) => { const to = RENAME[k]; if (a[k] === undefined || own.indexOf(k) >= 0 || own.indexOf(to) < 0) return; if (a[to] === undefined) a[to] = a[k]; delete a[k]; });
    if (a.region !== undefined && own.indexOf('box') >= 0 && a.box === undefined) { a.box = rect(a.region); delete a.region; }
    ['sheet', 'earlier', 'sheet_a', 'sheet_b'].forEach((k) => { if (a[k] !== undefined && !pt.has(k) && own.indexOf(k) >= 0) a[k] = sheetNum(a[k]); });
    if (Array.isArray(a.sheets) && own.indexOf('sheets') >= 0) a.sheets = a.sheets.map(sheetNum);
    if (Array.isArray(a.shapes)) a.shapes = a.shapes.map((s) => { if (!s || typeof s !== 'object') return s; const o = Object.assign({}, s);
      if (o.verts) { o.points = o.verts; delete o.verts; } if (o.condition !== undefined) { o.item = o.condition; delete o.condition; } if (o.label !== undefined) { o.room = o.label; delete o.label; }
      if (o.role) { if (o.role === 'deduct') ctl.say('A proposed deduct is taken as an area here: cut it out once the proposal is accepted.'); if (o.role === 'surface_area') ctl.say('A proposed wall surface is taken as its length here.'); o.kind = KIND[o.role] || o.role; delete o.role; }
      if (o.height_ft !== undefined) delete o.height_ft;
      if (o.sheet !== undefined) o.sheet = sheetNum(o.sheet); if (o.points) o.points = scale(o.points, 1 / K); return o; });
    POINTS.forEach((k) => { if (a[k] !== undefined && !pt.has(k) && own.indexOf(k) >= 0) a[k] = scale(a[k], 1 / K); });
    if (isNum(a.feetPerPoint) && !pt.has('feetPerPoint')) a.feetPerPoint = a.feetPerPoint * K;        // given per pixel, as every position is
    const notUsed = Object.keys(a).filter((k) => own.indexOf(k) < 0 && a[k] !== undefined); notUsed.forEach((k) => delete a[k]);
    return { args: a, notUsed: notUsed, notes: ctl.notes, route: ctl.route, after: ctl.after, also: ctl.also, verts: ctl.verts, label: ctl.label, raw: raw };
  }

  /* Positions in a reply, from points to image px. placements are matrices: only the slide is a position. */
  const OUT = { at: 1, box: 1, from: 1, to: 1, hinge: 1, long_lines: 1, points: 1, polygon: 1, centre: 1, center: 1, x: 1, y: 1, w: 1, h: 1, fit_off_by_points: 1, second_sheet_sits_off_by_points: 1, matched_within_box: 1, slid_by_points: 1, p95_off_points: 1, median_off_points: 1, worst_at: 1, max_off_points: 1, radius: 1 };
  const PER = { feetPerPoint: 'feetPerPixel', feet_per_point: 'feet_per_pixel', scale_feet_per_point: 'scale_feet_per_pixel' }, SIZE = { widthPt: 'widthPx', heightPt: 'heightPx' };
  function outward(o) {
    if (Array.isArray(o)) return o.map(outward);
    if (!o || typeof o !== 'object') return o;
    const q = {};
    Object.keys(o).forEach((k) => { const v = o[k];
      if (OUT[k] && (isNum(v) || Array.isArray(v))) q[/_points$/.test(k) ? k.replace(/_points$/, '_pixels') : k] = scale(v, K);
      else if (PER[k] && isNum(v)) q[PER[k]] = v / K;
      else if (SIZE[k] && isNum(v)) q[SIZE[k]] = v * K;
      else if (k === 'pixelsPerPoint' && isNum(v)) q.pictureScale = v / K;
      else if (k === 'placements' && Array.isArray(v)) q[k] = v.map((m) => Array.isArray(m) && m.length === 6 ? [m[0], m[1], m[2], m[3], m[4] * K, m[5] * K] : m);
      else q[k] = outward(v); });
    return q;
  }

  /* The reply field names OpenTakeoff documents, added beside this server's own. j is already in pixels. */
  const ID_AS = { one_click: 'shape_id', measure_room: 'shape_id', measure_polygon: 'shape_id', measure_line: 'shape_id', measure_path: 'shape_id', measure_surface: 'shape_id', measure_wall_area: 'shape_id', measure_curve: 'shape_id', cut_out: 'cuts_shape_id',
    annotate: 'annotation_id', add_markup: 'annotation_id', create_rfi: 'rfi_id', duplicate_condition: 'condition_id', duplicate_item: 'condition_id' };
  const SAME = { areaSF: 'area_sf', perimeterLF: 'perimeter_lf', lengthLF: 'length_lf', wallSF: 'wall_sf', rise_and_drop_lf: 'vertical_lf', widthPx: 'width_px', heightPx: 'height_px', in_box: 'total_in_region', has_linework: 'has_vector_linework', sf_counted_twice: 'shared_floor_sf', overlaps: 'collisions' };
  function names(tool, j, t) {
    if (!j || typeof j !== 'object' || Array.isArray(j)) return j;
    Object.keys(SAME).forEach((k) => { if (j[k] !== undefined && j[SAME[k]] === undefined) j[SAME[k]] = j[k]; });
    if (ID_AS[tool] && typeof j.id === 'string' && j[ID_AS[tool]] === undefined) j[ID_AS[tool]] = j.id;
    if (typeof j.held === 'string' && j.proposal_id === undefined) j.proposal_id = j.held;
    if (j.item !== undefined && typeof j.item === 'string' && j.condition === undefined) j.condition = j.item;
    else if (j.condition === undefined && ID_AS[tool] === 'shape_id' && t && t.args && typeof t.args.item === 'string') j.condition = t.args.item;
    if (tool === 'measure_line' || tool === 'measure_path') { if (j.length_lf !== undefined && j.plan_lf === undefined) { j.plan_lf = j.length_lf; j.vertical_lf = 0; } }
    if (tool === 'one_click' || tool === 'measure_room') { if (t && t.verts === false) delete j.polygon; else if (j.polygon) j.verts = j.polygon; }
    if (tool === 'set_scale') { const sh = t && t.args && t.args.sheet != null ? all().find((x) => x.n === t.args.sheet) : null, m = sh ? (metaOf(sh) || {}).scale : null; if (m && m.upp) { j.upp = m.upp / K; if (m.text || t.label) j.label = t.label || m.text; } }
    if (tool === 'sheet_info') { const sh = all().find((x) => x.n === j.sheet), m = sh ? (metaOf(sh) || {}).scale : null; j.scale_set = !!(m && m.upp && m.confirmed !== false); if (m && m.upp) j.upp = m.upp / K; const d = sh && sh.scales && sh.scales.options && sh.scales.options[0]; if (d) j.detected_scale = d.text; if (sh) j.sheet_key = keyOf(sh); if (sh && metaOf(sh) && metaOf(sh).label) j.sheet_number = metaOf(sh).label; }
    if (tool === 'place_count') { const c = condNamed(j.item || (t && t.args && t.args.item)); if (c) j.ea_total = state.project.shapes.filter((s) => s.condId === c.id && s.kind === 'count').length; }
    if (tool === 'symbol_sweep' || tool === 'count_symbol') { if (j.count !== undefined) j.ea_total = j.count; }
    if (tool === 'derive_base') { if (j.perimeterLF !== undefined) j.gross_lf = j.perimeterLF; if (j.door_openings_to_take_out_LF !== undefined) j.openings_lf = j.door_openings_to_take_out_LF; }
    if (tool === 'derive_transitions' || tool === 'find_transitions') { if (j.length_ft !== undefined) j.total_lf = j.length_ft; }
    if (tool === 'view_sheet' || tool === 'render_sheet') { if (j.width !== undefined) { j.img_w = j.width; j.img_h = j.height; } if (Array.isArray(j.box)) j.region = { x0: j.box[0], y0: j.box[1], x1: j.box[2], y1: j.box[3] }; }
    if (tool === 'withdraw_condition_edit' || tool === 'withdraw_proposal') { if (typeof j.withdrawn === 'string') { j.proposal_id = j.withdrawn; j.withdrawn = true; } else if (j.withdrawn === undefined) j.withdrawn = true; }
    if (tool === 'takeoff_summary' && Array.isArray(j.lines)) j.conditions = j.lines.length;
    return j;
  }
  /** load_plan's reply, which is a list here: OpenTakeoff's page_count, file and sheet keys around it. */
  function plans(j) {
    if (!Array.isArray(j)) return j;
    const files = []; state.sheets.forEach((sh) => { if (files.indexOf(sh.file) < 0) files.push(sh.file); });
    const o = { page_count: state.sheets.length, file: files[files.length - 1], files: files, sheets: state.sheets.map(keyOf), list: j };
    if (state.sheets.length === 1) { o.sheet = keyOf(state.sheets[0]); const l = (metaOf(state.sheets[0]) || {}).label; if (l) o.sheet_number = l; }
    return o;
  }
  /** A tool's reply in OpenTakeoff's pixels and field names, with what was not used and why. */
  function reply(out, t, tool) {
    if (!out || !Array.isArray(out.content) || out.isError) return out;
    const extra = {}; if (t.notUsed.length) extra.not_used = t.notUsed; if (t.notes.length) extra.notes_on_arguments = t.notes;
    let put = false;
    const content = out.content.map((c) => { if (c.type !== 'text') return c; let j; try { j = JSON.parse(c.text); } catch (e) { return c; }
      j = outward(j); if (tool === 'load_plan' || tool === 'open_plans') j = plans(j); j = names(tool, j, t); j = shaper().shape(tool, j, t);
      if (j && typeof j === 'object' && !Array.isArray(j) && !put) { Object.assign(j, extra); put = true; } return { type: 'text', text: JSON.stringify(j, null, 1) }; });
    if (!put && Object.keys(extra).length) content.push({ type: 'text', text: JSON.stringify(extra, null, 1) });
    return Object.assign({}, out, { content: content });
  }
  const NOTE = ' [OpenTakeoff conventions: positions are image pixels (PDF points x 2); a sheet may be named by number, file ("plan.pdf#2") or title-block number; OpenTakeoff\'s argument names are accepted, and one with no counterpart here is listed under not_used; replies carry OpenTakeoff\'s documented field names beside this server\'s.]';
  /** A refusal that OpenTakeoff gives as an answer, not an error: a tag no schedule can answer for comes back unresolved. */
  function soften(tool, t, message) {
    if ((tool === 'resolve_tag' || tool === 'resolve_room') && /^No room finish schedule/.test(message)) return { status: 'unresolved', tag: (t.raw && (t.raw.tag || t.raw.room)) || null, room: null, reason: message };
    return null;
  }
  return { translate: translate, reply: reply, soften: soften, NOTE: NOTE, sheetNum: sheetNum };
};
