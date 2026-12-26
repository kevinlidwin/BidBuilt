/* The rest of what OpenTakeoff's agent connection can do, written for this server: locating text and counting schedule
 * marks, settling an overlap, revising a proposal, the small edits to notes, verdicts and RFIs, the priced estimate and
 * its settings, files to hand off (Excel estimate, marked-up plan set, bid proposal), PDF page work, stitched sheets,
 * the estimator's taught lessons, and a message thread with the person in the app. The same rules hold: what an agent
 * measures is pending, a person's approved work is not changed, prices and settings are held for a person to accept.
 * Then, last, OpenTakeoff's names for tools that exist here under another name (see alias()). */
module.exports = function register(ctx) {
  const { tool, server, z, C, fs, path, state, sheetOf, metaOf, uppOf, needScale, itemFor, addShape, text, round, uid, mask, outPath, REG, DEFS } = ctx;
  const P = () => { if (!state.project) throw new Error('Open plans first.'); return state.project; };
  const pt = z.array(z.number()).length(2);
  const sheetNo = ctx.sheetNo;
  const itemNamed = (name) => { const c = P().conditions.find((q) => q.name.toLowerCase() === String(name).toLowerCase()); if (!c) throw new Error('No item named "' + name + '". Items so far: ' + (P().conditions.map((q) => q.name).join(', ') || 'none')); return c; };
  const roleOf = (sh) => C.sheetRole(metaOf(sh).label, sh.lines, sh.w, sh.h);
  const allCounted = () => C.rollup(P().conditions, JSON.parse(JSON.stringify(P().shapes)).map((s) => Object.assign(s, { approved: true })), uppOf, P().trades);
  /** Run an export with the project named as asked for this one file. The project's own name is left as it was. */
  const named = async (name, fn) => { if (!name || !name.trim()) return fn(); const was = P().name; P().name = name.trim().slice(0, 120); try { return await fn(); } finally { P().name = was; } };
  const NAME = z.string().max(120).optional().describe('The project name to print on this file; the project\'s own name if absent');
  const safeOut = (out, ext, overwrite) => {
    const full = outPath(out);
    if (!new RegExp('\\.' + ext + '$', 'i').test(full)) throw new Error('The file name must end in .' + ext);
    if (fs.existsSync(full) && !overwrite) throw new Error('A file is already there, so nothing was written. Pass overwrite: true to replace it, or choose another name.');
    return full;
  };
  const PDFLib = () => require('pdf-lib');
  const srcOf = (sh) => { if (!sh.path || !fs.existsSync(sh.path)) throw new Error('The plan file for sheet ' + sh.n + ' is not where it was opened from.'); return sh.path; };

  /* ---------- reading ---------- */
  tool(server, 'find_text', 'Find where a string you already know sits on a sheet: every piece of text that contains it (or equals it, with exact), with its position in points. read_text returns what a sheet says; this finds where.',
    { sheet: z.number().int().optional(), query: z.string().min(1).max(120), exact: z.boolean().optional(), limit: z.number().int().min(1).max(500).optional(), box: z.array(z.number()).length(4).optional().describe('Only text inside x0, y0, x1, y1 in points (give the sheet too)') }, async ({ sheet, query, exact, limit, box }) => {
      const want = query.trim().toUpperCase(), hits = [], inB = (t) => !box || (t.x >= Math.min(box[0], box[2]) && t.x <= Math.max(box[0], box[2]) && t.y >= Math.min(box[1], box[3]) && t.y <= Math.max(box[1], box[3]));
      if (box && !sheet) throw new Error('A box is on one sheet: give the sheet too.');
      (sheet ? [sheetOf(sheet)] : state.sheets).forEach((sh) => sh.texts.forEach((t) => { const s = t.str.trim().toUpperCase(); if (inB(t) && (exact ? s === want : s.indexOf(want) >= 0)) hits.push({ sheet: sh.n, text: t.str.trim(), x: round(t.x, 1), y: round(t.y, 1), w: round(t.w, 1), h: round(t.h, 1) }); }));
      return text({ hits: hits.length, list: hits.slice(0, limit || 200), more: hits.length > (limit || 200) ? hits.length - (limit || 200) : undefined });
    });

  tool(server, 'sheet_context', 'A sheet\'s structure in one call: what kind of sheet it is, its scale, and the text pieces and long drawn lines inside a box (the whole sheet if no box is given). For working out where things are before measuring.',
    { sheet: z.number().int(), box: z.array(z.number()).length(4).optional().describe('x0, y0, x1, y1 in points'), min_length_pt: z.number().min(0).optional().describe('Leave out drawn lines shorter than this. Default 18'), max_lines: z.number().int().min(1).max(4000).optional().describe('How many lines to return, longest first. Default 200') }, async ({ sheet, box, min_length_pt, max_lines }) => {
      const sh = sheetOf(sheet), b = box ? [Math.min(box[0], box[2]), Math.min(box[1], box[3]), Math.max(box[0], box[2]), Math.max(box[1], box[3])] : [0, 0, sh.w, sh.h], inB = (x, y) => x >= b[0] && x <= b[2] && y >= b[1] && y <= b[3];
      const texts = sh.texts.filter((t) => inB(t.x, t.y)), role = roleOf(sh);
      let segs = []; try { segs = ((await ctx.vectorsOf(sh)) || []).filter((s) => inB(s[0], s[1]) || inB(s[2], s[3])); } catch (e) { segs = []; }
      const long = segs.map((s) => ({ s, len: Math.hypot(s[2] - s[0], s[3] - s[1]) })).filter((q) => q.len >= (min_length_pt == null ? 18 : min_length_pt)).sort((p, q) => q.len - p.len);
      return text({ sheet: sh.n, number: metaOf(sh).label || null, kind: role.role, kind_from: role.why || undefined, scale: uppOf(sh.id) ? { feet_per_point: round(uppOf(sh.id), 6), note: (metaOf(sh).scale || {}).text || null } : 'not set',
        box: b.map((v) => round(v, 1)), text_pieces: texts.length, text: texts.slice(0, 300).map((t) => ({ text: t.str.trim(), x: round(t.x, 1), y: round(t.y, 1) })),
        drawn_lines: segs.length, long_lines: long.slice(0, max_lines || 200).map((q) => q.s.slice(0, 4).map((v) => round(v, 1))), lines_left_out: long.length > (max_lines || 200) ? long.length - (max_lines || 200) : undefined, has_linework: segs.length > 0 });
    });

  /** Tags lettered on two lines in one symbol (RTU over 2), read once for each sheet. */
  const tagsOf = (sh) => sh.stacked || (sh.stacked = C.plans().stackedTags(sh.texts));
  const plain = (m) => String(m).trim().toUpperCase().replace(/[^A-Z0-9.]/g, '');
  /**
   * Where each mark stands by itself on the plan sheets (schedules, legends and title sheets are left out). A mark
   * lettered as a two-line tag is taken from its tags: the same letters written out on one line are then a label that
   * names the unit (a thermostat, a duct note) and are only reported. One marked existing or to be removed is set
   * aside, and so is the same tag on another trade's sheets or on a demolition plan. Each list carries what was set aside.
   */
  const markHits = (marks, sheets) => {
    const want = {}, named = !!(sheets && sheets.length); marks.forEach((m) => { want[String(m).trim().toUpperCase()] = []; });
    const look = named ? sheets.map(sheetOf) : state.sheets.filter((sh) => !/schedule|legend|cover|notes|detail|text page/i.test(roleOf(sh).role || ''));
    look.forEach((sh) => sh.texts.forEach((t) => {
      const k = t.str.trim().toUpperCase(); if (want[k]) want[k].push({ sh, lx: t.x, x: t.x + (t.w || 0) / 2, y: t.y - (t.h || 0) / 2 });
    }));
    // the row of a schedule, a riser diagram and a second plan of the same floor letter a unit again
    const flatHits = {}; Object.keys(want).forEach((k) => want[k].forEach((q) => { (flatHits[q.sh.id] = flatHits[q.sh.id] || []).push(Object.assign(q, { mark: k })); }));
    const before = []; Object.keys(flatHits).forEach((id) => { const l = flatHits[id], boxes = C.plans().diagramBoxes(l[0].sh.texts, l[0].sh.w, l[0].sh.h);
      l.forEach((q) => { if (new Set(l.filter((p) => (Math.abs(p.lx - q.lx) < 2 || Math.abs(p.x - q.x) < 2) && Math.abs(p.y - q.y) < l[0].sh.h * 0.3).map((p) => p.mark)).size >= 4) q.aside = 'a schedule row'; else if (boxes.some((b) => q.x > b[0] && q.x < b[2] && q.y > b[1] && q.y < b[3])) q.aside = 'a diagram'; });
      const kept = l.filter((q) => !q.aside); if (!named) before.forEach((p) => C.plans().drawnAgain(p, kept.filter((q) => !q.aside)).forEach((q) => { q.aside = 'the same floor on another sheet'; })); before.push(kept.filter((q) => !q.aside)); });
    Object.keys(want).forEach((k) => { const all = want[k]; want[k] = all.filter((q) => !q.aside); const gone = all.filter((q) => q.aside); if (gone.length) want[k].aside = gone.map((q) => ({ sheet: q.sh.n, is: q.aside })); });
    Object.keys(want).forEach((k) => {
      if (!/^[A-Z]{2,5}[-. ]?[A-Z0-9]/.test(k)) return;
      let tags = [], stats = 0; look.forEach((sh) => tagsOf(sh).forEach((t) => { if (plain(t.mark) !== plain(k)) return; if (t.label) stats++; else tags.push({ sh, x: t.x, y: t.y, status: t.statusText, kind: roleOf(sh).role }); }));
      if (!tags.length) return;
      const labels = want[k].length + stats, aside = { existing: tags.filter((t) => t.status && t.status !== 'new' && t.status !== 'relocated here').map((t) => ({ sheet: t.sh.n, marked: t.status })) };
      tags = tags.filter((t) => !t.status || t.status === 'new' || t.status === 'relocated here');
      if (!named) {
        // a tag marked existing on its own trade's sheet is existing everywhere: an electrical sheet shows it again without the code
        const own = (list) => { const by = (d) => list.filter((t) => C.disciplineOf(String(metaOf(t.sh).label || '').replace(/^([A-Z])D(?=[-. ]?\d)/i, '$1')) === d); return ['Mechanical', 'Plumbing', 'Fire protection', 'Electrical'].map(by).find((l) => l.length) || list; };
        const all = tags.concat(aside.existing.map((e) => ({ sh: sheetOf(e.sheet), existing: true, kind: roleOf(sheetOf(e.sheet)).role }))), first = own(all.filter((t) => t.kind !== 'demolition')), keep = new Set(first.map((t) => t.sh.id));
        const rest = tags.filter((t) => !keep.has(t.sh.id)); aside.again = [...new Set(rest.map((t) => t.sh.n))]; tags = first.filter((t) => !t.existing);
      }
      want[k] = tags; want[k].tagged = true; want[k].labels = labels || undefined; want[k].existing = aside.existing.length ? aside.existing : undefined; want[k].again = aside.again && aside.again.length ? aside.again : undefined;
    });
    return want;
  };
  tool(server, 'count_marks', 'The count takeoff from marks: every place a mark (a door number, a fixture tag, a type letter) stands by itself on the plan sheets, counted per mark. Give the marks, or a schedule table (sheet and table from find_schedule) whose first column holds them. A tag lettered on two lines in one symbol (RTU over 2) is read as RTU-2. A unit marked existing, or shown again on a demolition plan or another trade\'s sheets, is not counted unless you name that sheet, and is reported. Sheets that are schedules, legends, details or notes are left out unless you name the sheets. With apply, each count lands pending under an item named after the mark.',
    { marks: z.array(z.string().min(1).max(20)).max(200).optional(), schedule: z.object({ sheet: z.number().int(), table: z.number().int().min(0).default(0) }).optional(), sheets: z.array(z.number().int()).optional(), apply: z.boolean().default(false), item_prefix: z.string().max(30).optional() },
    async ({ marks, schedule, sheets, apply, item_prefix }) => {
      let list = marks || [];
      if (!list.length && schedule) {
        const t = (P().tables || []).filter((q) => q.sheetId === sheetOf(schedule.sheet).id)[schedule.table] || (ctx.tableOf ? await ctx.tableOf(sheetOf(schedule.sheet), schedule.table) : null);
        if (!t || !t.rows || !t.rows.length) throw new Error('No table read on that sheet. Call read_table on it first, or pass the marks.');
        list = t.rows.slice(1).map((r) => String(r[0] || '').trim()).filter((v) => v && v.length <= 20);
      }
      list = [...new Set(list.map((m) => m.trim()).filter(Boolean))];
      if (!list.length) throw new Error('Give the marks to count, or a schedule whose first column holds them.');
      const hits = markHits(list, sheets), out = [];
      list.forEach((m) => {
        const h = hits[m.toUpperCase()] || [], ids = [];
        if (apply && h.length) { const c = itemFor((item_prefix || '') + m, 'count'); h.forEach((q) => { if (!P().shapes.some((s) => s.condId === c.id && s.sheetId === q.sh.id && Math.hypot(s.pts[0][0] - q.x, s.pts[0][1] - q.y) < 3)) ids.push(addShape(q.sh, c, 'count', [[q.x, q.y]], 'mark ' + m + ' read from the sheet\'s text').id); }); }
        out.push({ mark: m, count: h.length, by_sheet: h.reduce((o, q) => { o[q.sh.n] = (o[q.sh.n] || 0) + 1; return o; }, {}), read_from: h.tagged ? 'two-line tags' : undefined, marked_existing_not_counted: h.existing, drawn_again_on_sheets_not_counted: h.again, labels_that_only_name_it: h.labels, lettered_again_not_counted: h.aside,
          on_several_sheets: !h.tagged && new Set(h.map((q) => q.sh.id)).size > 1 ? 'counted on every sheet it stands on: if two of them show one floor, name the sheet to count' : undefined, added_pending: apply ? ids.length : undefined });
      });
      return text({ marks: out.length, total: out.reduce((t, o) => t + o.count, 0), not_found: out.filter((o) => !o.count).map((o) => o.mark), list: out, note: 'A mark is counted where its text stands alone. A mark drawn as a picture, or written with other words in one piece of text, is not seen: render the sheet and check.' });
    });

  tool(server, 'sweep_schedule_row', 'Take off one schedule row from its mark: every place that mark stands by itself on the plan sheets becomes a pending count under one item. For a type that exists only as a schedule row plus tags scattered on the plans.',
    { mark: z.string().min(1).max(20), item: z.string().optional().describe('The item to count under; the mark itself if absent'), sheets: z.array(z.number().int()).optional(), apply: z.boolean().optional().describe('Default true. false counts and reports without recording anything') }, async ({ mark, item, sheets, apply }) => {
      const h = markHits([mark], sheets)[mark.trim().toUpperCase()] || [];
      if (!h.length && (h.existing || h.again)) throw new Error('"' + mark + '" is on the plans only as ' + (h.existing ? 'existing (sheet ' + h.existing.map((e) => e.sheet + ', ' + e.marked).join('; ') + ')' : 'a unit on a demolition plan (sheet ' + h.again.join(', ') + ')') + ', so nothing was counted. Name the sheet to count it there.');
      if (!h.length) throw new Error('"' + mark + '" does not stand by itself anywhere on the plan sheets. find_text shows where it appears inside other text.');
      if (apply === false) return text({ mark: mark.trim(), found: h.length, sheets: [...new Set(h.map((q) => q.sh.n))], at: h.slice(0, 200).map((q) => ({ sheet: q.sh.n, at: [round(q.x, 1), round(q.y, 1)] })), status: 'counted only: nothing was recorded' });
      const c = itemFor(item || mark.trim(), 'count'), ids = [];
      h.forEach((q) => { if (!P().shapes.some((s) => s.condId === c.id && s.sheetId === q.sh.id && Math.hypot(s.pts[0][0] - q.x, s.pts[0][1] - q.y) < 3)) ids.push(addShape(q.sh, c, 'count', [[q.x, q.y]], 'schedule row ' + mark.trim() + ': tag read from the sheet\'s text').id); });
      return text({ mark: mark.trim(), item: c.name, found: h.length, added_pending: ids.length, already_there: h.length - ids.length || undefined, sheets: [...new Set(h.map((q) => q.sh.n))], ids });
    });

  /* ---------- schedules read into rows and checked against the plans; a count split by the tags beside its symbols ---------- */
  const schedulesOf = async () => {
    const out = [];
    for (const sh of state.sheets) {
      if (sh.kind === 'stitch' || !(sh.lines || []).some((l) => C.scheduleHeading(l.text))) continue;
      let rules = null; try { rules = await ctx.LINEWORK.linesOf(sh); } catch (e) { rules = null; }   // with no linework a schedule set out in columns is still read
      C.findSchedules(sh.texts, sh.lines, rules).forEach((t) => { const kind = C.scheduleKind(t.title, t.rows[0]);
        out.push({ sh, title: t.title, box: t.box, rows: t.rows, kind, ruled: t.ruled, trades: C.scheduleTrades(t.title, t.rows[0], metaOf(sh).label), read: kind === 'door' || kind === 'window' || kind === 'equipment' ? C.markSchedule(t, kind) : null }); });
    }
    return out;
  };
  const pickSchedule = (list, sheet, title, what) => {
    const sid = sheet ? sheetOf(sheet).id : null, want = String(title || '').trim().toUpperCase();
    const hit = list.filter((s) => s.read && (!sid || s.sh.id === sid) && (!want || s.title.toUpperCase().indexOf(want) >= 0));
    if (!hit.length) throw new Error('No door, window or equipment schedule matches ' + what + '. read_schedules lists the ones that can be read: ' + (list.filter((s) => s.read).map((s) => s.title + ' on sheet ' + s.sh.n).join('; ') || 'none') + '.');
    if (hit.length > 1) throw new Error('More than one schedule matches ' + what + ': ' + hit.map((s) => s.title + ' on sheet ' + s.sh.n).join('; ') + '. Give the sheet, or more of the title.');
    return hit[0];
  };
  tool(server, 'read_schedules', 'Every ruled schedule in the set under a heading with SCHEDULE in it, with the trades it belongs to. Door, window and equipment schedules (fixtures, fans, units: anything listed by mark) are read into rows by their marks, with the columns recognised as fields. A schedule drawn without rules, or headed some other way, is not found: read_table reads any box.',
    { trade: z.string().optional().describe('Only schedules of this trade, such as Electrical or Glazing'), kind: z.enum(['door', 'window', 'equipment', 'finish', 'other']).optional(), sheet: z.number().int().optional(), max_rows: z.number().int().min(0).max(500).optional().describe('Rows returned for each schedule, 60 unless given') }, async ({ trade, kind, sheet, max_rows }) => {
      const sid = sheet ? sheetOf(sheet).id : null, cap = max_rows == null ? 60 : max_rows;
      const list = (await schedulesOf()).filter((s) => (!sid || s.sh.id === sid) && (!kind || s.kind === kind) && (!trade || s.trades.some((t) => t.toLowerCase().indexOf(trade.trim().toLowerCase()) >= 0)));
      const by = {}; list.forEach((s) => s.trades.forEach((t) => { by[t] = (by[t] || 0) + 1; }));
      return text({ schedules: list.length, by_trade: by, list: list.map((s) => ({ title: s.title, sheet: s.sh.n, number: metaOf(s.sh).label || null, kind: s.kind, trades: s.trades, ruled: s.ruled === false ? 'no: read from the spacing of its columns, so check the rows' : undefined, box: s.box.map((v) => round(v, 1)), rows_printed: s.rows.length - 1,
        marks: s.read ? s.read.rows.length : undefined, fields: s.read ? s.read.fields : undefined, rows: s.read ? s.read.rows.slice(0, cap) : undefined, rows_left_out: s.read && s.read.rows.length > cap ? s.read.rows.length - cap : undefined,
        note: s.read ? undefined : (s.kind === 'finish' ? 'find_schedule reads a room finish schedule into rows.' : 'Not a schedule listed by mark that this tool reads: read_table with the box gives its cells.') })) });
    });
  tool(server, 'check_schedule', 'One door, window or equipment schedule against the plans: where each mark stands as text on the other sheets. On a sheet with a scale the drawing\'s own lines say which numbers are tags (drawn in a circle, oval, hexagon or diamond, or for a door beside a door swing) and which are room numbers (a room name stands straight above). Doors are paired with the nearest swing, which gives the drawn width to set against the scheduled one, and swings with no scheduled number are listed. With count, each place found becomes a pending count: doors on an item for their hardware set (or their door type, when the schedule gives no sets), other marks on an item for the mark. Only floor plans are looked at for doors and windows, and the architect\'s where the set has them; a number over a sheet number is a view callout and is left out; where doors and windows carry the same numbers in two kinds of mark, the doors are the kind at the swings. Text only: a tag drawn as a picture is not seen.',
    { sheet: z.number().int().optional().describe('The sheet the schedule is on'), title: z.string().optional().describe('A word of its heading, such as DOOR'), count: z.boolean().optional().describe('Record a pending count at each place found. Default false: report only') }, async ({ sheet, title, count }) => {
      const list = await schedulesOf(), sc = pickSchedule(list, sheet, title, (title ? '"' + title + '"' : 'that') + (sheet ? ' on sheet ' + sheet : '')), V = ctx.LINEWORK.V, sheets = [];
      let blind = 0;
      // doors and windows are counted on floor plans only (an elevation shows the same window again); equipment on ceiling plans too
      const flat = state.sheets.filter((sh) => sh.kind !== 'stitch'); let plans = flat.filter((sh) => { const r = roleOf(sh).role; return r === 'plan' || r === 'unknown' || (sc.kind === 'equipment' && r === 'ceiling plan'); });
      if (sc.kind !== 'equipment') plans = C.openingPlans(plans.map((sh) => ({ label: metaOf(sh).label, title: roleOf(sh).why, sh }))).map((q) => q.sh);
      for (const sh of plans.length ? plans : flat) {
        const own = list.filter((q) => q.sh === sh).map((q) => q.box), upp = uppOf(sh.id); let prep = null, lines = null;
        if (upp) { try { prep = await ctx.LINEWORK.vecOf(sh); } catch (e) { prep = null; } }
        if (!prep) { try { const g = await ctx.LINEWORK.linesOf(sh); lines = g ? { g, swing: new Uint8Array(g.n), pxPerFt: 0 } : null; } catch (e) { lines = null; } }   // with no scale a mark round a number is still seen; a door swing is not
        if (!prep && !own.length) blind++;
        const ev = prep || lines;
        if (sc.kind === 'equipment') own.push(...C.plans().diagramBoxes(sh.texts, sh.w, sh.h));      // a riser diagram letters the plan's fixtures again
        sheets.push({ id: sh.id, texts: sh.texts, skip: own, look: ev ? (b) => V.labelEvidence(ev, b, null) : null, swings: prep ? prep.seals.filter((q) => q[4] === 'swing') : null, pxPerFt: upp ? 1 / upp : 0 });
      }
      const twice = [];
      if (sc.kind === 'equipment') {                            // the waste plan and the water plan of one floor carry the same fixtures
        const names = new Set(sc.read.rows.map((r) => r.mark)), seen = [];
        sheets.forEach((q) => { const l = q.texts.filter((t) => names.has(t.str.trim().toUpperCase())).map((t) => ({ mark: t.str.trim().toUpperCase(), x: t.x + (t.w || 0) / 2, y: t.y - (t.h || 0) / 2 })).filter((t) => !q.skip.some((b) => t.x > b[0] && t.x < b[2] && t.y > b[1] && t.y < b[3]));
          seen.forEach((p) => C.plans().drawnAgain(p.l, l).forEach((t) => { if (t.gone) return; t.gone = true; q.skip.push([t.x - 1, t.y - 1, t.x + 1, t.y + 1]); twice.push({ mark: t.mark, sheet: ctx.sheetById(q.id).n, counted_on: ctx.sheetById(p.id).n }); }));
          seen.push({ id: q.id, l: l.filter((t) => !t.gone) }); });
        // a water heater on the plumbing plan is shown again on the electrical plan that feeds it
        const trade = (id) => C.disciplineOf(metaOf(ctx.sheetById(id)).label), home = trade(sc.sh.id), at = {};
        seen.forEach((p) => p.l.forEach((t) => { if (home && trade(p.id) === home && !at[t.mark]) at[t.mark] = ctx.sheetById(p.id).n; }));
        seen.forEach((p) => { if (trade(p.id) === home) return; const q = sheets.find((s) => s.id === p.id); p.l.forEach((t) => { if (!at[t.mark]) return; q.skip.push([t.x - 1, t.y - 1, t.x + 1, t.y + 1]); twice.push({ mark: t.mark, sheet: ctx.sheetById(p.id).n, counted_on: at[t.mark] }); }); });
      }
      let avoid;                                                // doors and windows often share their numbers: the doors' kind of mark is found first and left alone
      if (sc.kind !== 'door') { const ds = list.find((q) => q.kind === 'door' && q.read && q.read.rows.some((r) => sc.read.rows.some((w) => w.mark === r.mark))); if (ds) avoid = C.marksOnPlan(ds.read.rows, sheets, { kind: 'door' }).shape || undefined; }
      const ck = C.marksOnPlan(sc.read.rows, sheets, { kind: sc.kind, avoidShape: avoid }), nOf = (id) => ctx.sheetById(id).n, ids = [];
      if (count) ck.rows.forEach((r, ri) => { if (!r.found) return; const src = sc.read.rows[ri];
        const c = itemFor(sc.kind === 'door' ? (ck.noHardware ? (r.type ? 'Doors, type ' + r.type : 'Doors') : 'Doors, hardware set ' + (r.hardware || 'not given')) : (r.mark + ' ' + (src.description || src.type || (sc.kind === 'window' ? 'window' : ''))).replace(/\s+/g, ' ').trim().slice(0, 60), 'count');
        r.at.forEach((p) => { if (P().shapes.some((s) => s.kind === 'count' && s.sheetId === p.sheetId && Math.hypot(s.pts[0][0] - p.x, s.pts[0][1] - p.y) < 3)) return;
          ids.push(addShape(ctx.sheetById(p.sheetId), c, 'count', [[p.x, p.y]], (sc.kind === 'door' ? 'door ' : 'mark ') + r.mark + ' of the ' + sc.kind + ' schedule, found on the plan' + (p.as === 'tag' ? ', drawn as a tag' : ', with nothing drawn round it') + (p.swingFt ? ', at a door swing ' + p.swingFt + ' ft wide' : '') + (p.times > 1 ? ', lettered as typical of ' + p.times : ''), p.times > 1 ? { tag: r.mark, each: p.times } : { tag: r.mark }).id); }); });
      return text({ schedule: sc.title, sheet: sc.sh.n, kind: sc.kind, marks: ck.rows.length, found: ck.rows.length - ck.missing.length, not_found: ck.missing, found_more_than_once: ck.repeated.length ? ck.repeated : undefined,
        only_as_a_room_number_or_bare_text: ck.roomOnly.length ? ck.roomOnly : undefined, unsure_nothing_drawn_round_them: ck.unsure.length && !ck.mixedShapes ? ck.unsure : undefined, not_the_scheduled_quantity: ck.short.length ? ck.short : undefined,
        width_differs_from_schedule: ck.widthOff.length ? ck.widthOff : undefined, swings_with_no_scheduled_number: ck.untagged.length ? ck.untagged.map((u) => ({ sheet: nOf(u.sheetId), at: [round(u.x, 1), round(u.y, 1)], width_ft: u.widthFt })) : undefined, by_hardware_set: ck.noHardware ? undefined : ck.hardware, by_door_type: ck.noHardware ? ck.types : undefined,
        counted_in: ck.shape ? (ck.shape === 'round' ? 'round marks (circles or ovals)' : 'marks with straight sides (diamonds or hexagons)') : undefined, same_numbers_in_the_other_kind_of_mark_left_out: ck.rows.reduce((t, r) => t + (r.otherMark || 0), 0) || undefined,
        two_kinds_of_mark_not_told_apart: ck.mixedShapes ? Object.assign({ why: 'These numbers stand in two kinds of mark and which is this schedule\'s could not be told, so every one is counted and unsure. Set the scale on the plan sheets: doors are then found by their swings.' }, ck.shapes) : undefined,
        drawn_again_on_another_plan_counted_once: ck.rows.filter((r) => r.alsoOn).map((r) => r.mark).length ? ck.rows.filter((r) => r.alsoOn).map((r) => r.mark) : undefined,
        same_units_drawn_again_not_counted: twice.length ? twice : undefined, sheets_looked_at: sheets.map((q) => nOf(q.id)), sheets_without_scale_so_swings_not_read: (sc.kind === 'door' && blind) || undefined, rows: ck.rows.map((r) => ({ mark: r.mark, found: r.found, places_drawn: r.found > r.places ? r.places : undefined, scheduled: r.qty, set_aside_as_room_numbers_or_bare_text: r.rooms || undefined, view_callouts_left_out: r.callouts || undefined, rows_of_a_list_left_out: r.listed || undefined, at: r.at.slice(0, 40).map((p) => ({ sheet: nOf(p.sheetId), at: [round(p.x, 1), round(p.y, 1)], drawn_as: p.as, mark_shape: p.shape, swing_ft: p.swingFt, typical_of: p.times })) })),
        added_pending: count ? ids.length : undefined, ids: count ? ids : undefined, note: 'A mark is found where a piece of text is exactly it. Only floor plans are looked at for doors and windows. A mark that is a plain number or a lone letter is counted only where a mark is drawn round it. Marks listed as unsure have nothing drawn round them and may be room numbers: render the sheet and look before relying on them.' });
    });
  tool(server, 'compare_schedules', 'What changed between two issues of one schedule, row by row by mark: rows added, rows removed, and the fields that differ. For an addendum or a revised set opened beside the earlier one.',
    { earlier_sheet: z.number().int(), later_sheet: z.number().int(), title: z.string().optional().describe('A word of the heading, when a sheet carries more than one schedule') }, async ({ earlier_sheet, later_sheet, title }) => {
      const list = await schedulesOf(), a = pickSchedule(list, earlier_sheet, title, 'the earlier sheet ' + earlier_sheet), b = pickSchedule(list, later_sheet, title, 'the later sheet ' + later_sheet);
      if (a.kind !== b.kind) throw new Error('Those are different kinds of schedule: ' + a.title + ' (' + a.kind + ') and ' + b.title + ' (' + b.kind + ').');
      const d = C.scheduleDiff(a.read, b.read);
      return text({ earlier: a.title + ' on sheet ' + a.sh.n, later: b.title + ' on sheet ' + b.sh.n, added: d.added, removed: d.removed, changed: d.changed, unchanged: d.same });
    });
  tool(server, 'split_count_by_tag', 'Sort one count item\'s pending counts by the tag written beside each symbol (SD-1, SD-2, 3A), for a symbol that serves several types. A tag is a short code within about one symbol\'s size of the count, or one a leader line runs to from the symbol; where two different tags are in reach, or none, the count has no clear tag and stays where it is. Without apply it reports the groups. With apply each group moves to a count item named by its tag (or the name given in names), still pending. Counts a person approved are never moved. The tag is read from the sheet\'s text and is a suggestion: say so when you report it.',
    { item: z.string(), apply: z.boolean().optional(), names: z.record(z.string(), z.string()).optional().describe('Item names by tag, such as {"SD-1": "Supply diffuser SD-1"}. A tag with no name here goes to an item named by the tag'), reach: z.number().min(0.25).max(3).optional().describe('How far from the symbol a tag may stand, in symbol sizes. 1 unless given'), symbol_size_pt: z.number().positive().max(200).optional().describe('The symbol\'s size on the sheet, for counts that do not carry one') },
    async ({ item, apply, names, reach, symbol_size_pt }) => {
      const c = itemNamed(item); if (c.kind !== 'count') throw new Error(c.name + ' is not a count item.');
      const by = {}, groups = {}, order = [], segsOf = {}; let approved = 0, none = 0, led = 0;
      P().shapes.forEach((s) => { if (s.condId !== c.id || s.kind !== 'count') return; if (s.approved) { approved++; return; } (by[s.sheetId] = by[s.sheetId] || []).push(s); });
      for (const sid of Object.keys(by)) { const sh = ctx.sheetById(sid); try { segsOf[sid] = sh && sh.kind !== 'stitch' ? await ctx.LINEWORK.linesOf(sh) : null; } catch (e) { segsOf[sid] = null; } }
      Object.keys(by).forEach((sid) => { const sh = ctx.sheetById(sid);
        C.splitByTag(by[sid].map((s) => ({ id: s.id, x: s.pts[0][0], y: s.pts[0][1], sz: s.sz })), (sh && sh.texts) || [], { size: symbol_size_pt, reach, segs: segsOf[sid] }).groups.forEach((g) => { led += g.byLeader || 0;
          if (!g.key) { none += g.ids.length; return; }
          if (!groups[g.key]) { groups[g.key] = { key: g.key, tag: g.tag, ids: [] }; order.push(g.key); }
          groups[g.key].ids.push(...g.ids); }); });
      const list = order.map((k) => groups[k]).sort((a, b) => b.ids.length - a.ids.length || (a.key < b.key ? -1 : 1)), given = {}; Object.keys(names || {}).forEach((k) => { given[C.tagKey(k)] = names[k]; });
      list.forEach((g) => { const have = P().conditions.find((q) => q.id !== c.id && q.kind === 'count' && C.tagKey(q.name) === g.key); g.name = (given[g.key] || (have ? have.name : g.tag)).replace(/\s+/g, ' ').trim(); });
      let moved = 0;
      if (apply) list.forEach((g) => { if (!g.name || g.name.toLowerCase() === c.name.toLowerCase()) return; const t = itemFor(g.name, 'count'); if (c.ringIn && !t.ringIn) t.ringIn = c.ringIn;
        g.ids.forEach((id) => { const s = P().shapes.find((q) => q.id === id); if (s && !s.approved && s.condId === c.id) { s.condId = t.id; s.tag = g.tag; moved++; } }); });
      return text({ item: c.name, pending_counts: list.reduce((t, g) => t + g.ids.length, 0) + none, groups: list.map((g) => ({ tag: g.tag, count: g.ids.length, item: g.name, ids: g.ids.slice(0, 200) })), no_clear_tag: none, reached_by_a_leader_line: led || undefined, approved_left_alone: approved || undefined,
        moved: apply ? moved : undefined, status: apply ? (moved ? 'moved, still pending' : 'nothing to move') : 'reported only: nothing was changed', note: 'Tags are read from the sheet\'s text near each count. A tag that only sits close can belong to something else: a person should check each group before approving.' });
    });

  /* ---------- settling an overlap, revising a proposal ---------- */
  const convex = (p) => { let sign = 0; for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length], c = p[(i + 2) % p.length], cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]); if (Math.abs(cr) < 1e-9) continue; if (sign && Math.sign(cr) !== sign) return false; sign = Math.sign(cr); } return true; };
  tool(server, 'scope_merge', 'Settle one overlap from check_overlaps: of two area measurements that claim the same floor, the winner keeps it and the loser gives it up. The shared floor is taken out of the loser as a pending deduct, so the floor is counted once. The loser must be pending; an approved measurement is a person\'s and is not trimmed here.',
    { shape_a: z.string(), shape_b: z.string(), winner: z.string().describe('The id of the measurement that keeps the shared floor') }, async ({ shape_a, shape_b, winner }) => {
      const a = P().shapes.find((s) => s.id === shape_a), b = P().shapes.find((s) => s.id === shape_b);
      if (!a || !b || a.kind !== 'area' || b.kind !== 'area') throw new Error('Both must be area measurements. check_overlaps gives the pairs.');
      if (a.sheetId !== b.sheetId) throw new Error('Those two are on different sheets.');
      if (winner !== a.id && winner !== b.id) throw new Error('The winner must be one of the two.');
      const win = winner === a.id ? a : b, lose = winner === a.id ? b : a, upp = uppOf(a.sheetId, a); if (!upp) throw new Error('That sheet has no scale.');
      if (lose.approved) throw new Error('The measurement that would give up the floor was approved by a person, so it is not trimmed here. Leave a verdict on it (mark_verdict) saying which floor is counted twice.');
      const shared = C.overlapArea(a.pts, b.pts).area; if (!(shared * upp * upp > 0.05)) throw new Error('Those two do not overlap.');
      const cut = convex(win.pts) ? C.clipConvex(lose.pts, win.pts) : convex(lose.pts) ? C.clipConvex(win.pts, lose.pts) : null;
      if (!cut || cut.length < 3 || Math.abs(C.polyArea(cut) / shared - 1) > 0.02) throw new Error('The shared floor has too irregular an outline to cut exactly here. Trace it with cut_out on ' + lose.id + ' instead.');
      const c = P().conditions.find((q) => q.id === lose.condId), d = addShape(ctx.sheetById(lose.sheetId), c, 'deduct', cut.map((p) => [round(p[0], 2), round(p[1], 2)]), 'overlap with ' + win.id + ' given up', { derived: lose.id });
      return text({ kept_by: win.id, taken_out_of: lose.id, item: c.name, sf: round(shared * upp * upp), deduct: d.id, status: 'pending review' });
    });

  tool(server, 'revise_proposal', 'Replace every still-pending measurement in a proposal with a new set, in one step: for "I measured again and got a better batch". Measurements a person already approved stay. The proposal keeps its id.',
    { proposal: z.string(), note: z.string().min(3).max(300).optional(), shapes: z.array(z.object({ sheet: z.number().int(), kind: z.enum(['area', 'length', 'count']), item: z.string(), points: z.array(pt).min(1), closed: z.boolean().optional(), room: z.string().optional() })).min(1).max(300) }, async ({ proposal, note, shapes }) => {
      const pr = (P().proposals || []).find((q) => q.id === proposal); if (!pr) throw new Error('No proposal with that id in this takeoff.');
      shapes.forEach((s, i) => { const sh = sheetOf(s.sheet); if (s.kind !== 'count') needScale(sh); if (s.kind === 'area' && s.points.length < 3) throw new Error('Shape ' + (i + 1) + ' is an area with fewer than three points.'); if (s.kind === 'length' && s.points.length < 2) throw new Error('Shape ' + (i + 1) + ' is a length with fewer than two points.'); });
      const before = P().shapes.filter((s) => s.proposal === proposal), kept = before.filter((s) => s.approved).length;
      P().shapes = P().shapes.filter((s) => s.proposal !== proposal || s.approved);
      let made = 0;
      shapes.forEach((s) => { const sh = sheetOf(s.sheet), kind = s.kind === 'length' ? 'linear' : s.kind; (kind === 'count' ? s.points.map((p) => [p]) : [s.points]).forEach((p) => { const extra = { proposal }; if (s.closed && kind === 'linear') extra.closed = true; if (s.room) extra.tag = s.room; addShape(sh, itemFor(s.item, kind), kind, p, 'proposal: ' + (note || pr.note), extra); made++; }); });
      if (note) pr.note = note; pr.shapes = made + kept; pr.revised = (pr.revised || 0) + 1;
      return text({ proposal, replaced: before.length - kept, kept_because_approved: kept || undefined, measurements_now: made + kept, revision: pr.revised, status: 'pending review' });
    });

  tool(server, 'withdraw_condition_edit', 'Drop a change to an item that is held for a person and not yet decided, without touching the item.',
    { id: z.string() }, async ({ id }) => {
      const e = (P().itemEdits || []).find((q) => q.id === id); if (!e) throw new Error('No held item change with that id.');
      if (e.by !== 'agent') throw new Error('That change was not proposed by an agent.');
      P().itemEdits = P().itemEdits.filter((q) => q.id !== id);
      return text({ withdrawn: id });
    });

  /* ---------- the small edits ---------- */
  tool(server, 'delete_rfi', 'Withdraw an RFI this agent connection drafted. One a person wrote, or one already sent or answered, is left alone.',
    { rfi: z.number().int() }, async ({ rfi }) => {
      const r = P().rfis.find((q) => q.no === rfi); if (!r) throw new Error('No RFI ' + rfi + ' in the log.');
      if (r.by !== 'agent' || r.status !== 'Draft') throw new Error('RFI ' + rfi + ' is ' + (r.by !== 'agent' ? 'a person\'s' : r.status.toLowerCase()) + ', so it is not withdrawn here.');
      P().rfis = P().rfis.filter((q) => q !== r);
      return text({ withdrawn: rfi, rfis_left: P().rfis.length });
    });
  tool(server, 'delete_verdict', 'Lift a verdict this agent connection left, by its id (from mark_verdict or list_shapes).',
    { id: z.string() }, async ({ id }) => {
      const v = (P().verdicts || []).find((q) => q.id === id || q.shapeId === id); if (!v) throw new Error('No verdict with that id.');
      if (v.by !== 'agent') throw new Error('That verdict is a person\'s.');
      P().verdicts = P().verdicts.filter((q) => q !== v);
      return text({ lifted: v.id, on_measurement: v.shapeId });
    });
  const ownMark = (id) => { const m = (P().marks || []).find((q) => q.id === id); if (!m) throw new Error('No markup with that id. list_markups gives the ids.'); if (m.by !== 'agent') throw new Error('That markup was made by a person, so it is not changed here.'); return m; };
  tool(server, 'edit_annotation', 'Change or clear the words of a note this agent connection placed. A note cannot be left empty: delete it instead.',
    { id: z.string(), text: z.string().max(400) }, async ({ id, text: words }) => {
      const m = ownMark(id); if (m.kind !== 'note' && m.kind !== 'callout') throw new Error('Only a note carries words.');
      if (!words.trim()) throw new Error('A note needs its text. Use delete_markup to remove it.');
      m.text = words.trim(); return text({ id, text: m.text });
    });
  tool(server, 'link_annotation', 'Attach a markup this agent connection placed to an item, so it is listed with that item; an empty item detaches it.',
    { id: z.string(), item: z.string() }, async ({ id, item }) => {
      const m = ownMark(id);
      if (!item.trim()) { delete m.condId; return text({ id, attached_to: null }); }
      const c = itemNamed(item); m.condId = c.id; return text({ id, attached_to: c.name });
    });

  /* ---------- the bid once it has gone out: where it stands, and a change order drafted from what the takeoff moved ---------- */
  const approvedLines = () => C.rollup(P().conditions, P().shapes.filter((s) => s.approved), uppOf, P().trades);
  const dayNow = () => { const d = new Date(), z2 = (n) => (n < 10 ? '0' : '') + n; return d.getFullYear() + '-' + z2(d.getMonth() + 1) + '-' + z2(d.getDate()); };
  const stageWord = (list, v) => (list.find((x) => x[0] === v) || ['', v])[1];
  const sheetNames = (condId) => { const seen = {}, out = []; P().shapes.forEach((sp) => { if (sp.condId !== condId || seen[sp.sheetId]) return; seen[sp.sheetId] = 1; const sh = ctx.sheetById(sp.sheetId), m = sh && metaOf(sh); if (sh) out.push(String((m && m.label) || 'Page ' + sh.n)); }); return out.slice(0, 8); };
  tool(server, 'trade_status', 'For each trade a person has set up in the takeoff (Trade takeoff in the app makes one item for each quantity of that trade\'s Bidline form): the quantities, the item that measures each, what is approved, what is pending, and what still has no approved work or needs a thickness or a steel member before it counts. Read only: it prices nothing and sends nothing. A person sends the approved quantities to the trade form in the app. To measure a quantity, measure on its item with the usual tools; what you measure stays pending until a person approves it.',
    {}, async () => {
      const lines = C.rollup(P().conditions, P().shapes, uppOf, P().trades), trades = C.tradeStatus(P().conditions, lines);
      return text({ trades: trades, note: trades.length ? 'Quantities are the approved measurements in the unit the trade form asks for. Pending work is not counted until a person approves it.' : 'No trade has been set up in this takeoff. A person picks one under Trade takeoff in the app, inside Bidline.' });
    });
  tool(server, 'bid_status', 'Where the bid stands: being priced, sent, won or lost; its bid date; the figure kept when it went out; what the takeoff prices at now and which lines differ from the bid and its approved changes; the contract (award plus approved change orders); the change orders and purchase orders. Read only. The estimate here counts approved measurements only, as the app prices it: an agent\'s own measurements are pending and are not in it.',
    {}, async () => {
      const b = C.bidClean(P().bid), f = C.bidFigureOf(approvedLines(), P().markups || {}, P().office), pend = P().shapes.filter((s) => !s.approved).length, out = { status: stageWord(C.BID_STATUSES, b.status), bid_date: b.due || undefined, due: b.status === 'working' && b.due ? C.bidDue(b.due, dayNow()) : undefined, estimate_now: round(f.total), pending_measurements: pend || undefined };
      if (b.sent) {
        const d = C.bidDrift(C.bidWithApproved(b.sent, b.orders), f.lines, f.total, f.extras), c = C.contractSum(b);
        out.sent = { on: b.sent.at, total: round(b.sent.total) };
        out.differs = d.moved.slice(0, 40).map((m) => ({ item: m.name, what: m.what, as_sent: m.was ? { quantity: m.was.qty, unit: m.unit, cost: m.was.total } : null, now: m.now ? { quantity: m.now.qty, unit: m.unit, cost: m.now.total } : null }));
        out.contract = { award: c.original, award_is: c.fromBid ? 'the bid as sent' : 'an amount a person entered', approved_changes: c.approved, waiting_on_an_answer: c.pending || undefined, contract: c.contract, days_added: c.days || undefined };
      }
      if (b.orders.length) out.change_orders = b.orders.map((o) => { const t = C.changeOrderTotals(o); return { order: o.id, status: stageWord(C.CO_STATUSES, o.status), title: o.title || undefined, total: t.total, lines: o.lines.length, unpriced_lines: t.unpriced || undefined, days: o.days == null ? undefined : o.days }; });
      if (b.pos.length) out.purchase_orders = b.pos.map((o) => ({ order: o.id, supplier: o.vendor || 'not named', status: stageWord(C.PO_STATUSES, o.status), total: C.poTotal(o), required_by: o.requiredBy || undefined }));
      const seenSh = {}, un = []; P().shapes.forEach((sp) => { if (seenSh[sp.sheetId]) return; seenSh[sp.sheetId] = 1; if (!(uppOf(sp.sheetId) > 0)) { const sh = ctx.sheetById(sp.sheetId), m = sh && metaOf(sh); un.push(sh ? String((m && m.label) || 'Page ' + sh.n) : 'a sheet no longer open'); } });
      const rd = C.bidReadiness({ lines: approvedLines(), pending: pend, unscaled: un, addenda: (P().office || {}).addenda, due: b.due, today: dayNow(), status: b.status, header: P().proposalDoc || {}, moved: (out.differs || []).length });
      out.before_it_goes_out = { verdict: rd.headline, must_fix: rd.items.filter((i) => i.severity === 'block').map((i) => i.label + (i.detail ? ': ' + i.detail : '')), to_check: rd.items.filter((i) => i.severity === 'warn').map((i) => i.label + (i.detail ? ': ' + i.detail : '')) };
      out.note = b.sent ? 'The figure that went out is kept. The takeoff does not replace it: what moved is priced as a change order, which a person submits and approves.' : 'The bid has not gone out. A person marks it sent in the app.';
      return text(out);
    });
  tool(server, 'draft_change_order', 'Draft a change order on a won bid from what the takeoff has moved since the bid went out. A changed quantity is priced at the bid\'s own unit prices, material and labour apart; work taken out is a credit; an item the bid never had gets no unit cost, because the bid has no price for it and a person sets prices. Only approved measurements count, as in the estimate. The order is a draft: a person prices any new item, submits it and approves it in the app. This tool cannot submit, approve or price.',
    { title: z.string().max(120).optional(), description: z.string().max(2000).optional().describe('What changed and why, in the words a person gave or the documents use'), days: z.number().int().min(-365).max(365).optional().describe('Change to the contract time in days, only if a person or a document states it') },
    async (a) => {
      const b = C.bidClean(P().bid);
      if (!b.sent || b.status !== 'won') throw new Error('Change orders are written against a won bid. This bid is ' + stageWord(C.BID_STATUSES, b.status).toLowerCase() + '; a person marks it won in the app.');
      const f = C.bidFigureOf(approvedLines(), P().markups || {}, P().office), lines = C.changeOrderFromTakeoff(b.sent, f.lines, b.orders), pend = P().shapes.filter((s) => !s.approved).length;
      if (!lines.length) throw new Error('Nothing has moved in the takeoff since the bid and its change orders.' + (pend ? ' ' + pend + ' measurement' + (pend === 1 ? ' is' : 's are') + ' still pending: they are not in the estimate until a person approves them.' : ''));
      const open = b.orders.find((o) => o.status === 'draft' && o.lines.some((l) => l.origin)); if (open) throw new Error(open.id + ' is a draft that already prices what the takeoff moved. A person submits it or removes it in the app before another is drafted.');
      lines.forEach((l) => { const sh = sheetNames(l.origin.id); if (sh.length) l.sheets = sh; });
      const m = P().markups || {}, o = { id: C.nextNumber(b.orders, 'CO'), status: 'draft', title: (a.title || 'Changes in the takeoff since the bid').trim(), desc: (a.description || '').trim(), at: dayNow(), days: a.days == null ? null : a.days, credit: 'carry',
        markups: b.sent.markups || { taxPct: +m.taxPct || 0, overheadPct: +m.overheadPct || 0, profitPct: +m.profitPct || 0, profitMode: m.profitMode === 'margin' ? 'margin' : 'markup' }, lines };
      b.orders.push(o); P().bid = C.bidClean(b);
      const t = C.changeOrderTotals(o), g = C.changeFigures(P().bid, o.id);
      return text({ order: o.id, status: 'Draft', title: o.title, lines: o.lines.map((l) => ({ work: l.desc, category: l.cat, quantity: l.qty, unit: l.unit, unit_cost: l.unitCost, rate: l.frozen ? 'the bid\'s own rate' : 'left for a person: the bid has no price for this item', takeoff_prices_it_at: l.now, on_sheets: l.sheets })),
        totals: { direct_cost: t.direct, tax: t.tax, overhead: t.overhead, profit: t.profit, total: t.total, unpriced_lines: t.unpriced || undefined }, contract: { original: g.original, prior_approved_changes: g.prior, this_change: g.change, new_sum: g.newSum },
        pending_measurements: pend || undefined, note: 'A draft. A person prices any new item, submits it and approves it in the app; nothing is added to the contract until then.' });
    });

  /* ---------- the estimate ---------- */
  const priced = () => { const lines = allCounted().filter((l) => l.qty > 0 || l.pending), bid = C.priceBid(lines, P().markups || {}); return { lines, bid }; };
  tool(server, 'estimate_summary', 'The priced estimate as data: one line per item with its quantity, what is ordered after waste, material and labour, then tax, overhead, profit and the total, with each alternate priced apart. Pending measurements are counted, since an agent\'s work is all pending. An item with no rates prices at zero and is listed in unpriced.',
    {}, async () => {
      const { lines, bid } = priced(), m = P().markups || {}, t = (x) => ({ material: round(x.material), labour: round(x.labour), tax: round(x.tax), overhead: round(x.overhead), profit: round(x.profit), total: round(x.total) });
      return text({ lines: lines.map((l) => ({ item: l.name, bid_as: l.alt || undefined, quantity: round(l.qty), unit: l.unit, waste_pct: round(l.wastePct, 1), order: round(l.order), material_rate: round(l.matCost, 4), labour_rate: round(l.labCost, 4), material: round(l.material), labour: round(l.labour), total: round(l.total) })),
        markups: { tax_pct_on_material: m.taxPct || 0, overhead_pct: m.overheadPct || 0, profit_pct: m.profitPct || 0, profit_is: m.profitMode === 'margin' ? 'a margin: that share of the selling price' : 'a markup on cost and overhead' }, base_bid: t(bid.base), alternates: bid.alternates.map((a) => Object.assign({ name: a.name }, t(a.totals))),
        unpriced: lines.filter((l) => !(l.matCost > 0) && !(l.labCost > 0)).map((l) => l.name), held_for_a_person: (P().itemEdits || []).length + (P().settingsEdits || []).length || undefined });
    });
  tool(server, 'set_pricing', 'Price one item: its material and labour rate per unit. The prices are held and shown in the app\'s Review tab for a person to accept; nothing in the estimate changes until they do.',
    { item: z.string(), material_rate: z.number().min(0).optional(), labour_rate: z.number().min(0).optional(), note: z.string().max(300).optional().describe('Where the price came from: a quote, a price book, last job'),
      price_by: z.enum(['SF', 'SY', 'LF', 'EA']).optional().describe('The unit the item is priced in: SF or SY for an area, LF (or SF of wall) for a length, EA for a count'),
      parts: z.array(z.object({ name: z.string(), price: z.number().min(0) })).max(40).optional().describe('Prices for the item\'s supporting-material rows, each per the row\'s own unit') }, async ({ item, material_rate, labour_rate, note, price_by, parts }) => {
      const c = itemNamed(item), ch = {}; if (material_rate !== undefined && material_rate !== (c.matCost || 0)) ch.matCost = material_rate; if (labour_rate !== undefined && labour_rate !== (c.labCost || 0)) ch.labCost = labour_rate;
      if (price_by !== undefined && price_by !== c.priceBy) { const ok = c.kind === 'area' ? ['SF', 'SY'] : c.kind === 'linear' ? ['LF', 'SF'] : ['EA']; if (ok.indexOf(price_by) < 0) throw new Error(c.name + ' is ' + (c.kind === 'linear' ? 'a length' : c.kind === 'area' ? 'an area' : 'a count') + ': it is priced by ' + ok.join(' or ') + '.'); ch.priceBy = price_by; }
      if (parts && parts.length) { const have = c.parts || [], miss = parts.filter((q) => !have.some((x) => x.name.toLowerCase() === q.name.toLowerCase())); if (miss.length) throw new Error('No supporting-material row named "' + miss[0].name + '" on ' + c.name + '. Its rows: ' + (have.map((x) => x.name).join(', ') || 'none') + '.');
        const pc = {}; parts.forEach((q) => { const x = have.find((y) => y.name.toLowerCase() === q.name.toLowerCase()); if ((x.cost || 0) !== q.price) pc[x.name] = q.price; }); if (Object.keys(pc).length) ch.partCosts = pc; }
      if (!Object.keys(ch).length) throw new Error('Nothing in that differs from the item\'s rates as they stand.');
      const e = { id: 'e' + uid(), item: c.id, changes: ch, note: (note || 'Pricing').trim(), by: 'agent', at: new Date().toISOString().slice(0, 16) };
      (P().itemEdits = P().itemEdits || []).push(e);
      return text({ held: e.id, item: c.name, would_change: { material_rate: ch.matCost, labour_rate: ch.labCost, price_by: ch.priceBy, part_prices: ch.partCosts }, status: 'waiting for a person to accept or reject in the app' });
    });
  tool(server, 'set_estimate_settings', 'The project\'s markups and the bid proposal\'s wording: tax, overhead and profit percentages, the company and client, what is included and excluded, and how long the price holds. They are held and shown in the app\'s Review tab for a person to accept; export_proposal uses what has been accepted.',
    { tax_pct: z.number().min(0).max(30).optional(), overhead_pct: z.number().min(0).max(100).optional(), profit_pct: z.number().min(0).max(100).optional(), company: z.string().max(200).optional(), client: z.string().max(200).optional(), project_address: z.string().max(200).optional(),
      inclusions: z.array(z.string().max(300)).max(40).optional(), exclusions: z.array(z.string().max(300)).max(40).optional(), valid_days: z.number().int().min(1).max(365).optional(), note: z.string().max(300).optional(),
      company_contact: z.array(z.string().max(160)).max(6).optional().describe('The company\'s address, phone, email and licence, a line each, printed under its name'), client_reference: z.string().max(120).optional().describe('The client\'s bid or project number'), scope_note: z.string().max(1200).optional().describe('A paragraph printed above the scope lines'), terms: z.string().max(2000).optional(), itemized: z.boolean().optional().describe('Print a price beside each scope line: its share of the base bid'), profit_mode: z.enum(['markup', 'margin']).optional().describe('markup: profit is the percentage of cost and overhead (the default). margin: it is that share of the selling price') }, async (a) => {
      const ch = {}, m = P().markups || {}, d = P().proposalDoc || {};
      if (a.profit_mode !== undefined && a.profit_mode !== (m.profitMode || 'markup')) ch.profitMode = a.profit_mode;
      if (a.tax_pct !== undefined && a.tax_pct !== m.taxPct) ch.taxPct = a.tax_pct; if (a.overhead_pct !== undefined && a.overhead_pct !== m.overheadPct) ch.overheadPct = a.overhead_pct; if (a.profit_pct !== undefined && a.profit_pct !== m.profitPct) ch.profitPct = a.profit_pct;
      [['company', 'company'], ['client', 'client'], ['project_address', 'address'], ['inclusions', 'inclusions'], ['exclusions', 'exclusions'], ['valid_days', 'validDays'], ['company_contact', 'contact'], ['client_reference', 'reference'], ['scope_note', 'scopeNote'], ['terms', 'terms'], ['itemized', 'itemized']].forEach(([k, f]) => { if (a[k] !== undefined && JSON.stringify(a[k]) !== JSON.stringify(d[f] === undefined ? null : d[f])) ch[f] = a[k]; });
      if (!Object.keys(ch).length) throw new Error('Nothing in that differs from the settings as they stand.');
      const e = { id: 'g' + uid(), changes: ch, note: (a.note || 'Estimate settings').trim(), by: 'agent', at: new Date().toISOString().slice(0, 16) };
      (P().settingsEdits = P().settingsEdits || []).push(e);
      return text({ held: e.id, would_change: ch, status: 'waiting for a person to accept or reject in the app' });
    });

  /* ---------- files to hand off ---------- */
  const esc = (v) => String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const col = (i) => { let s = ''; i++; while (i > 0) { s = String.fromCharCode(65 + (i - 1) % 26) + s; i = Math.floor((i - 1) / 26); } return s; };
  /** A plain .xlsx: sheets of rows whose cells are text, numbers or {f: formula, v: value}. No styles; opens in Excel, Numbers and LibreOffice. */
  const xlsx = (sheets) => {
    const enc = (s) => new TextEncoder().encode(s), files = [];
    files.push({ name: '[Content_Types].xml', data: enc('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>' + sheets.map((s, i) => '<Override PartName="/xl/worksheets/sheet' + (i + 1) + '.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>').join('') + '</Types>') });
    files.push({ name: '_rels/.rels', data: enc('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>') });
    files.push({ name: 'xl/workbook.xml', data: enc('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + sheets.map((s, i) => '<sheet name="' + esc(s.name.slice(0, 31)) + '" sheetId="' + (i + 1) + '" r:id="rId' + (i + 1) + '"/>').join('') + '</sheets><calcPr fullCalcOnLoad="1"/></workbook>') });
    files.push({ name: 'xl/_rels/workbook.xml.rels', data: enc('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + sheets.map((s, i) => '<Relationship Id="rId' + (i + 1) + '" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet' + (i + 1) + '.xml"/>').join('') + '</Relationships>') });
    sheets.forEach((s, i) => {
      const rows = s.rows.map((r, ri) => '<row r="' + (ri + 1) + '">' + r.map((v, ci) => { const ref = col(ci) + (ri + 1); if (v === null || v === undefined || v === '') return ''; if (typeof v === 'number') return '<c r="' + ref + '"><v>' + v + '</v></c>'; if (typeof v === 'object') return '<c r="' + ref + '"><f>' + esc(v.f) + '</f>' + (typeof v.v === 'number' ? '<v>' + v.v + '</v>' : '') + '</c>'; return '<c r="' + ref + '" t="inlineStr"><is><t xml:space="preserve">' + esc(v) + '</t></is></c>'; }).join('') + '</row>').join('');
      files.push({ name: 'xl/worksheets/sheet' + (i + 1) + '.xml', data: enc('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols>' + (s.widths || []).map((w, ci) => '<col min="' + (ci + 1) + '" max="' + (ci + 1) + '" width="' + w + '" customWidth="1"/>').join('') + '</cols><sheetData>' + rows + '</sheetData></worksheet>') });
    });
    return Buffer.from(C.zipStore(files));
  };
  tool(server, 'export_estimate', 'Write the priced estimate as an Excel workbook: an Estimate tab (every line with its rates, then material, labour, tax, overhead, profit and the total, each as a live formula) and a Takeoff tab (every measurement with its sheet, item and quantity). Pending measurements are included and marked.',
    { path: z.string().describe('Where to write it; must end in .xlsx'), overwrite: z.boolean().optional(), project_name: NAME }, ({ path: out, overwrite, project_name }) => named(project_name, async () => {
      const full = safeOut(out, 'xlsx', overwrite), { lines, bid } = priced(), m = P().markups || {}, n = lines.length, first = 2, last = n + 1;
      const est = [['Item', 'Bid as', 'Quantity', 'Unit', 'Waste %', 'Order', 'Material rate', 'Labour rate', 'Material', 'Labour', 'Line total']];
      lines.forEach((l, i) => { const r = i + 2; est.push([l.name, l.alt || 'Base bid', round(l.qty, 3), l.unit, round(l.wastePct, 2), { f: 'C' + r + '*(1+E' + r + '/100)', v: round(l.order, 3) }, round(l.matCost, 4), round(l.labCost, 4), { f: 'F' + r + '*G' + r, v: round(l.material) }, { f: 'C' + r + '*H' + r, v: round(l.labour) }, { f: 'I' + r + '+J' + r, v: round(l.total) }]); });
      const b = n + 3, sum = (c) => n ? 'SUMIF(B' + first + ':B' + last + ',"Base bid",' + c + first + ':' + c + last + ')' : '0';
      est.push([]); est.push(['Base bid']);
      est.push(['Material', null, null, null, null, null, null, null, null, null, { f: sum('I'), v: round(bid.base.material) }]);
      est.push(['Labour', null, null, null, null, null, null, null, null, null, { f: sum('J'), v: round(bid.base.labour) }]);
      est.push(['Tax on material %', null, null, null, m.taxPct || 0, null, null, null, null, null, { f: 'K' + (b + 1) + '*E' + (b + 3) + '/100', v: round(bid.base.tax) }]);
      est.push(['Overhead %', null, null, null, m.overheadPct || 0, null, null, null, null, null, { f: '(K' + (b + 1) + '+K' + (b + 2) + '+K' + (b + 3) + ')*E' + (b + 4) + '/100', v: round(bid.base.overhead) }]);
      const before = '(K' + (b + 1) + '+K' + (b + 2) + '+K' + (b + 3) + '+K' + (b + 4) + ')', pe = 'E' + (b + 5);
      est.push([m.profitMode === 'margin' ? 'Profit, % of the price' : 'Profit %', null, null, null, m.profitPct || 0, null, null, null, null, null, { f: m.profitMode === 'margin' ? before + '*' + pe + '/(100-' + pe + ')' : before + '*' + pe + '/100', v: round(bid.base.profit) }]);
      est.push(['Total', null, null, null, null, null, null, null, null, null, { f: 'SUM(K' + (b + 1) + ':K' + (b + 5) + ')', v: round(bid.base.total) }]);
      bid.alternates.forEach((a) => est.push([a.name + ' (alternate), total with the same markups', null, null, null, null, null, null, null, null, null, round(a.totals.total)]));
      const tk = [['Sheet', 'Item', 'Kind', 'Quantity', 'Unit', 'Room', 'Status', 'How it was made', 'Id']];
      P().shapes.forEach((s) => { const c = P().conditions.find((q) => q.id === s.condId) || {}, upp = uppOf(s.sheetId, s), q = s.kind === 'count' ? C.countOf(s) : !upp ? null : s.kind === 'linear' ? C.pathLength(s.pts, !!s.closed) * upp : C.polyArea(s.pts) * upp * upp; const sh = state.sheets.find((x) => x.id === s.sheetId);
        tk.push([sh ? (metaOf(sh).label || 'Sheet ' + sh.n) : '', c.name || '', s.kind === 'deduct' ? 'cut-out' : s.kind, q === null ? 'no scale' : round(s.kind === 'deduct' ? -q : q, 3), s.kind === 'count' ? 'EA' : s.kind === 'linear' ? 'LF' : 'SF', s.tag || '', s.approved ? 'approved' : 'pending', (s.origin || {}).method || '', s.id]); });
      fs.writeFileSync(full, xlsx([{ name: 'Estimate', rows: est, widths: [34, 14, 11, 7, 9, 11, 13, 12, 13, 13, 14] }, { name: 'Takeoff', rows: tk, widths: [16, 28, 9, 11, 6, 12, 10, 44, 14] }]));
      return text({ written: full, lines: n, base_bid_total: round(bid.base.total), alternates: bid.alternates.length || undefined, measurements: P().shapes.length, pending: P().shapes.filter((s) => !s.approved).length });
    }));

  const rgbOf = (hex) => { const { rgb } = PDFLib(); const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || ''); return m ? rgb(parseInt(m[1], 16) / 255, parseInt(m[2], 16) / 255, parseInt(m[3], 16) / 255) : rgb(0.1, 0.4, 0.8); };
  tool(server, 'export_marked_pdf', 'The marked-up plan set: the plans themselves with every measurement drawn on them in its item\'s colour (areas tinted, lengths as lines, counts as dots; pending work dashed), and a last page listing each item with its quantity. Only sheets that carry measurements are included unless all_sheets is set.',
    { path: z.string().describe('Where to write it; must end in .pdf'), all_sheets: z.boolean().optional(), overwrite: z.boolean().optional(), project_name: NAME }, ({ path: out, all_sheets, overwrite, project_name }) => named(project_name, async () => {
      const full = safeOut(out, 'pdf', overwrite), { PDFDocument, StandardFonts, rgb } = PDFLib(), doc = await PDFDocument.create(), font = await doc.embedFont(StandardFonts.Helvetica), bold = await doc.embedFont(StandardFonts.HelveticaBold), srcs = {};
      // work measured on a stitched sheet is drawn on each member page, moved back to where it sits on that page
      const onPage = (sh) => { const own = P().shapes.filter((s) => s.sheetId === sh.id), via = []; ctx.stitched().forEach((st) => st.parts.forEach((pt) => { if (pt.ref !== sh) return; const inv = C.invertM(pt.m); P().shapes.filter((s) => s.sheetId === st.id).forEach((s) => via.push(Object.assign({}, s, { pts: s.pts.map((p) => C.applyM(inv, p)) }))); })); return own.concat(via); };
      const use = state.sheets.filter((sh) => all_sheets || onPage(sh).length); if (!use.length) throw new Error('Nothing is measured yet, so there is nothing to mark. Pass all_sheets to write the plans anyway.');
      let drawn = 0;
      for (const sh of use) {
        const file = srcOf(sh), src = srcs[file] || (srcs[file] = await PDFDocument.load(fs.readFileSync(file), { ignoreEncryption: true })), n = +/p(\d+)$/.exec(sh.id)[1];
        const [pg] = await doc.copyPages(src, [n - 1]); doc.addPage(pg);
        const vp = sh.page.getViewport({ scale: 1 }), to = (p) => { const q = vp.convertToPdfPoint(p[0], p[1]); return { x: q[0], y: q[1] }; };
        onPage(sh).forEach((s) => {
          const c = P().conditions.find((q) => q.id === s.condId) || {}, col = s.kind === 'deduct' ? rgb(0.55, 0.55, 0.55) : rgbOf(c.color), q = s.pts.map(to), dash = s.approved ? undefined : [4, 3];
          if (s.kind === 'count') { pg.drawCircle({ x: q[0].x, y: q[0].y, size: 4.5, color: col, opacity: 0.85, borderColor: rgb(1, 1, 1), borderWidth: 0.8 }); drawn++; return; }
          const d = 'M ' + q.map((p) => p.x.toFixed(2) + ' ' + (-p.y).toFixed(2)).join(' L ') + (s.kind !== 'linear' || s.closed ? ' Z' : '');
          if (s.kind === 'linear') pg.drawSvgPath(d, { x: 0, y: 0, borderColor: col, borderWidth: 2, borderDashArray: dash, borderOpacity: 0.9 });
          else pg.drawSvgPath(d, { x: 0, y: 0, color: col, opacity: s.kind === 'deduct' ? 0.35 : 0.22, borderColor: col, borderWidth: 1.2, borderDashArray: dash, borderOpacity: 0.95 });
          drawn++;
        });
      }
      const lines = allCounted().filter((l) => l.qty > 0 || l.pending), page = doc.addPage([612, 792]); let y = 740;
      page.drawText('Takeoff: ' + (P().name || ''), { x: 54, y, size: 15, font: bold }); y -= 20;
      page.drawText(use.length + ' sheet' + (use.length === 1 ? '' : 's') + ' marked. Dashed work is pending review. Quantities include pending work.', { x: 54, y, size: 9, font, color: rgb(0.3, 0.3, 0.3) }); y -= 24;
      lines.slice(0, 60).forEach((l) => { const c = P().conditions.find((q) => q.id === l.id) || {}; page.drawRectangle({ x: 54, y: y - 1, width: 10, height: 10, color: rgbOf(c.color), opacity: 0.8 });
        page.drawText(String(l.name).replace(/[^\x20-\x7E]/g, '?').slice(0, 60), { x: 72, y, size: 10, font }); page.drawText(round(l.qty, 1).toLocaleString('en-US') + ' ' + l.unit, { x: 400, y, size: 10, font: bold }); y -= 15; });
      fs.writeFileSync(full, await doc.save());
      return text({ written: full, sheets: use.length, measurements_drawn: drawn, items_listed: Math.min(60, lines.length), pending_drawn_dashed: P().shapes.filter((s) => !s.approved).length || undefined });
    }));

  tool(server, 'export_proposal', 'Write the bid proposal as a PDF: the company and who it is prepared for, the scope (each priced item with its quantity), the price with alternates listed apart, what is included and excluded, how long the price holds, and a line to sign. Company, client, inclusions and exclusions come from the estimate settings a person has accepted; anything not set is left out, never invented.',
    { path: z.string().describe('Where to write it; must end in .pdf'), show_quantities: z.boolean().default(true), overwrite: z.boolean().optional(), project_name: NAME }, ({ path: out, show_quantities, overwrite, project_name }) => named(project_name, async () => {
      const full = safeOut(out, 'pdf', overwrite), { PDFDocument, StandardFonts, rgb } = PDFLib(), doc = await PDFDocument.create(), font = await doc.embedFont(StandardFonts.Helvetica), bold = await doc.embedFont(StandardFonts.HelveticaBold);
      const { lines, bid } = priced(), d = P().proposalDoc || {}, pending = P().shapes.filter((s) => !s.approved).length, clean = (t) => String(t).replace(/[^\x20-\x7E]/g, '?'), money = (v) => '$' + round(v, 0).toLocaleString('en-US');
      if (!(bid.base.total > 0)) throw new Error('The estimate totals zero: no item is priced yet. Price the items (set_pricing, accepted in the app) before writing a proposal.');
      let page = doc.addPage([612, 792]), y = 736;
      const line = (t, o) => { o = o || {}; const size = o.size || 10.5, f = o.bold ? bold : font, max = 504 - (o.indent || 0), words = clean(t).split(' '); let cur = '';
        const put = (s) => { if (y < 70) { page = doc.addPage([612, 792]); y = 736; } page.drawText(s, { x: 54 + (o.indent || 0), y, size, font: f, color: o.grey ? rgb(0.35, 0.35, 0.35) : rgb(0, 0, 0) }); y -= size + 4.5; };
        words.forEach((w) => { const next = cur ? cur + ' ' + w : w; if (f.widthOfTextAtSize(next, size) > max && cur) { put(cur); cur = w; } else cur = next; }); put(cur); if (o.gap) y -= o.gap; };
      line(d.company || 'Proposal', { size: 18, bold: true, gap: 2 }); (d.contact || []).forEach((t) => line(t, { grey: true, size: 9 })); if (d.company) line('Proposal', { size: 12, grey: true });
      line(new Date().toISOString().slice(0, 10), { grey: true, gap: 8 });
      if (d.client) line('Prepared for: ' + d.client); if (d.reference) line('Reference: ' + d.reference); line('Project: ' + (P().name || '') + (d.address ? ', ' + d.address : ''), { gap: 10 });
      line('Scope of work', { bold: true, size: 12, gap: 2 });
      if (d.scopeNote) line(d.scopeNote, { gap: 4 });
      const scopeLines = lines.filter((l) => !l.alt && l.total > 0), costSum = scopeLines.reduce((t, l) => t + l.total, 0);     // itemized: each line's share of the base bid, so they add up to it
      scopeLines.forEach((l) => line('- ' + l.name + (show_quantities ? ': ' + round(l.qty, l.unit === 'EA' ? 0 : 1).toLocaleString('en-US') + ' ' + l.unit : '') + (d.itemized && costSum > 0 ? '   ' + money(bid.base.total * l.total / costSum) : ''), { indent: 8 }));
      y -= 8; line('Price', { bold: true, size: 12, gap: 2 }); line('Base bid: ' + money(bid.base.total), { bold: true, size: 13, gap: 2 });
      bid.alternates.forEach((a) => line('Alternate, ' + a.name + ': ' + money(a.totals.total), { indent: 8 }));
      line('Tax, overhead and profit are included in the prices above.', { grey: true, size: 9, gap: 8 });
      if ((d.inclusions || []).length) { line('Included', { bold: true, size: 12, gap: 2 }); d.inclusions.forEach((t) => line('- ' + t, { indent: 8 })); y -= 8; }
      if ((d.exclusions || []).length) { line('Not included', { bold: true, size: 12, gap: 2 }); d.exclusions.forEach((t) => line('- ' + t, { indent: 8 })); y -= 8; }
      if (d.validDays) line('This price holds for ' + d.validDays + ' days from the date above.', { gap: 8 });
      if (d.terms) { line('Terms', { bold: true, size: 12, gap: 2 }); line(d.terms, { gap: 8 }); }
      if (pending) line('Draft: ' + pending + ' measurement' + (pending === 1 ? ' is' : 's are') + ' still pending review, and the price includes them.', { grey: true, size: 9, gap: 8 });
      y -= 26; line('Accepted by: ______________________________      Date: ______________');
      fs.writeFileSync(full, await doc.save());
      return text({ written: full, pages: doc.getPageCount(), itemized: !!d.itemized, base_bid: round(bid.base.total), alternates: bid.alternates.map((a) => ({ name: a.name, total: round(a.totals.total) })), scope_lines: lines.filter((l) => !l.alt && l.total > 0).length,
        left_out_because_not_set: ['company', 'client', 'inclusions', 'exclusions', 'validDays'].filter((k) => !d[k] || (Array.isArray(d[k]) && !d[k].length)), draft: pending ? pending + ' measurements pending' : undefined });
    }));

  /* ---------- PDF page work: each writes a new file; the open set and the takeoff keep the file they were opened from ---------- */
  const pagesOf = async (file) => { const { PDFDocument } = PDFLib(); if (!/\.pdf$/i.test(file) || !fs.existsSync(file)) throw new Error('No PDF at ' + file); return PDFDocument.load(fs.readFileSync(file), { ignoreEncryption: true }); };
  const fileArg = z.string().describe('A PDF on disk, or the file name of an open plan');
  const resolveFile = (f) => { const sh = state.sheets.find((s) => s.file === f || s.path === f); return sh && sh.path ? sh.path : f; };
  tool(server, 'rotate_page', 'Turn pages of a PDF by 90, 180 or 270 degrees clockwise and write the result as a new file. For a sheet scanned or exported sideways: open the new file to measure on it.',
    { file: fileArg, pages: z.array(z.number().int().min(1)).min(1).describe('Page numbers, from 1'), degrees: z.union([z.literal(90), z.literal(180), z.literal(270)]), path: z.string(), overwrite: z.boolean().optional() }, async ({ file, pages, degrees, path: out, overwrite }) => {
      const full = safeOut(out, 'pdf', overwrite), { degrees: deg } = PDFLib(), doc = await pagesOf(resolveFile(file)), n = doc.getPageCount();
      pages.forEach((p) => { if (p > n) throw new Error('That file has ' + n + ' pages; there is no page ' + p + '.'); const pg = doc.getPage(p - 1); pg.setRotation(deg((pg.getRotation().angle + degrees) % 360)); });
      fs.writeFileSync(full, await doc.save()); return text({ written: full, pages_turned: pages, degrees_clockwise: degrees, note: 'The open set still uses the original file. Open the new one to measure on it.' });
    });
  tool(server, 'reorder_pages', 'Write a PDF with its pages in a new order. Every page must be named exactly once.',
    { file: fileArg, order: z.array(z.number().int().min(1)).min(1).describe('The page numbers in the order wanted'), path: z.string(), overwrite: z.boolean().optional() }, async ({ file, order, path: out, overwrite }) => {
      const full = safeOut(out, 'pdf', overwrite), { PDFDocument } = PDFLib(), src = await pagesOf(resolveFile(file)), n = src.getPageCount();
      if (order.length !== n || new Set(order).size !== n || order.some((p) => p > n)) throw new Error('The order must name each of the ' + n + ' pages exactly once.');
      const doc = await PDFDocument.create(); (await doc.copyPages(src, order.map((p) => p - 1))).forEach((p) => doc.addPage(p));
      fs.writeFileSync(full, await doc.save()); return text({ written: full, pages: n, order });
    });
  tool(server, 'extract_pages', 'Write some pages of a PDF as a new, smaller PDF: the architectural sheets out of a full set, say.',
    { file: fileArg, pages: z.array(z.number().int().min(1)).min(1), path: z.string(), overwrite: z.boolean().optional() }, async ({ file, pages, path: out, overwrite }) => {
      const full = safeOut(out, 'pdf', overwrite), { PDFDocument } = PDFLib(), src = await pagesOf(resolveFile(file)), n = src.getPageCount();
      if (pages.some((p) => p > n)) throw new Error('That file has ' + n + ' pages.');
      const doc = await PDFDocument.create(); (await doc.copyPages(src, pages.map((p) => p - 1))).forEach((p) => doc.addPage(p));
      fs.writeFileSync(full, await doc.save()); return text({ written: full, pages: pages.length, of: n });
    });
  tool(server, 'merge_documents', 'Join several PDFs into one, in the order given.',
    { files: z.array(fileArg).min(2).max(60), path: z.string(), overwrite: z.boolean().optional() }, async ({ files, path: out, overwrite }) => {
      const full = safeOut(out, 'pdf', overwrite), { PDFDocument } = PDFLib(), doc = await PDFDocument.create(), counts = [];
      for (const f of files) { const src = await pagesOf(resolveFile(f)); (await doc.copyPages(src, src.getPageIndices())).forEach((p) => doc.addPage(p)); counts.push(src.getPageCount()); }
      fs.writeFileSync(full, await doc.save()); return text({ written: full, files: files.length, pages: counts.reduce((t, v) => t + v, 0), pages_each: counts });
    });

  /* ---------- stitched sheets: the record the app builds its joined sheet from ---------- */
  const axesOut = (a) => a ? { judged: a.judged, agreement: round(a.agreement, 1), lines_with_a_twin: round(a.twinShare, 2), lines: a.lines } : undefined;
  const stitchOut = (r) => ({ stitch: r.id, join_held: r.held ? (r.held.unaligned ? 'until it is lined up with align_stitch' : 'seam out by ' + r.held.max_in + ' in') : undefined, sheet_number: sheetNo(r.id) || undefined, label: (P().sheets[r.id] || {}).label, sheets: r.parts.map((p) => sheetNo(p.sheet)), placements: r.parts.map((p) => p.m.map((v) => round(v, 4))), scale_feet_per_point: ((P().sheets[r.id] || {}).scale || {}).upp || null, measurements: P().shapes.filter((s) => s.sheetId === r.id).length });
  tool(server, 'stitch_sheets', 'Join 2 to 4 plan sheets across their match lines into one surface, set side by side (right) or one under the next (below), so a floor split across sheets can be measured whole. The joined sheet appears in the app\'s sheet list, where Room, Area and Walls work across the join; every measuring tool here works across the join too when given the number of the stitched sheet (sheet_number in the result). Line the join up exactly with align_stitch, before measuring on it.',
    { sheets: z.array(z.number().int()).min(2).max(4), side: z.enum(['right', 'below']).default('right'), name: z.string().max(80).optional().describe('What to call the joined sheet; the member sheets\' numbers joined by + if absent'),
      placements: z.array(z.object({ sheet: z.number().int(), dx: z.number(), dy: z.number() })).max(4).optional().describe('Where each sheet\'s top-left corner sits on the joined sheet, in points, in place of setting them side by side'),
      hold: z.boolean().optional().describe('Hold the join until align_stitch has lined it up: until then a measurement that runs from one sheet to the other is refused') }, async ({ sheets, side, name, placements, hold }) => {
      const list = sheets.map(sheetOf); if (new Set(list.map((s) => s.id)).size !== list.length) throw new Error('Name each sheet once.');
      const used = (P().stitches || []).find((r) => r.parts.some((p) => list.some((s) => s.id === p.sheet))); if (used) throw new Error('One of those sheets is already part of stitch ' + used.id + '.');
      const u0 = uppOf(list[0].id), parts = []; let at = 0;
      if (placements && placements.some((q) => !list.some((sh) => sh.n === q.sheet))) throw new Error('placements names a sheet that is not one of the sheets being joined.');
      list.forEach((sh) => { const k = u0 && uppOf(sh.id) ? uppOf(sh.id) / u0 : 1, put = (placements || []).find((q) => q.sheet === sh.n); parts.push({ sheet: sh.id, m: put ? [k, 0, 0, k, put.dx, put.dy] : side === 'below' ? [k, 0, 0, k, 0, at] : [k, 0, 0, k, at, 0] }); at += (side === 'below' ? sh.h : sh.w) * k; });
      const rec = { id: 'st' + uid(), parts, by: 'agent' }, m0 = metaOf(list[0]);
      if (hold) rec.held = { unaligned: true };
      (P().stitches = P().stitches || []).push(rec);
      P().sheets[rec.id] = { label: (name && name.trim()) || list.map((sh) => metaOf(sh).label || 'Page ' + sh.n).join(' + '), scale: m0.scale && m0.scale.upp ? { upp: m0.scale.upp, text: m0.scale.text, source: 'from ' + (m0.label || 'the first sheet'), confirmed: !!m0.scale.confirmed } : null };
      return text(Object.assign(stitchOut(rec), { note: list.some((sh) => !uppOf(sh.id)) ? 'A sheet with no scale was joined at its own size; set the scales and stitch again if they differ.' : undefined }));
    });
  /* The seam check: where the drawings' own lines cross each match line of a stitched sheet, how far apart the two
   * sheets' drawings of the same line are. Sideways distance in points on the joined sheet and, where it has a scale,
   * in inches in the building. */
  const seamOf = async (rec) => {
    const st = ctx.stitched().find((x) => x.id === rec.id); if (!st || st.parts.length < 2) return null;
    const upp = ((P().sheets[rec.id] || {}).scale || {}).upp || uppOf(st.parts[0].ref.id) || null, joins = [];
    const placed = async (pp) => (await ctx.vectorsOf(pp.ref)).map((g) => { const a = C.applyM(pp.m, [g[0], g[1]]), b = C.applyM(pp.m, [g[2], g[3]]); return [a[0], a[1], b[0], b[1]]; });
    const boxOf = (pp) => { const c = [[0, 0], [pp.ref.w, 0], [pp.ref.w, pp.ref.h], [0, pp.ref.h]].map((q) => C.applyM(pp.m, q)); return [Math.min(...c.map((q) => q[0])), Math.min(...c.map((q) => q[1])), Math.max(...c.map((q) => q[0])), Math.max(...c.map((q) => q[1]))]; };
    for (let i = 1; i < st.parts.length; i++) {
      const A = st.parts[i - 1], B = st.parts[i], r = C.seamCheck(await placed(A), await placed(B), boxOf(A), boxOf(B), { searchPt: upp ? Math.max(4, 0.5 / upp) : 9, overlapSearchPt: upp ? Math.min(60, Math.max(8, 2 / upp)) : 18 });   // lines meeting at an edge: within 6 in in the building; lines both sheets draw: looked for up to 2 ft away, so a join picked a foot out can be found and put right   // two lines up to 6 in apart in the building are taken as one line
      const inch = (v) => upp ? round(v * upp * 12, 2) : undefined;
      joins.push(r.checked ? { between_sheets: [A.ref.n, B.ref.n], checked_over: r.method === 'overlap' ? 'the part the two sheets share' : 'the edge where they meet', agreement: r.agreement != null ? round(r.agreement, 1) : undefined, lines_with_a_twin: r.twinShare != null ? round(r.twinShare, 2) : undefined, by_direction: r.axes ? { left_right: axesOut(r.axes.x), up_down: axesOut(r.axes.y) } : undefined, lines_matched: r.pairs, lines_reaching_the_match_line: [r.linesA, r.linesB], second_sheet_sits_off_by_points: [round(r.shift[0], 2), round(r.shift[1], 2)], off_known_in: [r.shiftKnown[0] ? 'x' : null, r.shiftKnown[1] ? 'y' : null].filter(Boolean), shift: r.shift, shiftKnown: r.shiftKnown, part: i, centre: r.seam && r.seam.overlap ? [(r.seam.overlap[0] + r.seam.overlap[2]) / 2, (r.seam.overlap[1] + r.seam.overlap[3]) / 2] : null, max_off_in: inch(r.maxPt), p95_off_in: inch(r.p95Pt), median_off_in: inch(r.medianPt), max_off_points: round(r.maxPt, 2), p95_off_points: round(r.p95Pt, 2), median_off_points: round(r.medianPt, 2), leftover_turn_degrees: round(r.turnDeg, 3), worst_at: r.worst.map((v) => round(v, 1)), matched_within_box: r.within ? r.within.map((v) => round(v, 1)) : undefined, sample: r.sample, maxPt: r.maxPt, turn: r.turnDeg }
        : { between_sheets: [A.ref.n, B.ref.n], checked: false, lines_do_not_line_up: r.suspect || undefined, agreement: r.agreement != null ? round(r.agreement, 1) : undefined, lines_with_a_twin: r.twinShare != null ? round(r.twinShare, 2) : undefined, by_direction: r.axes ? { left_right: axesOut(r.axes.x), up_down: axesOut(r.axes.y) } : undefined, lines_matched: r.pairs, why: r.why });
    }
    return { joins, upp };
  };
  tool(server, 'align_stitch', 'Line a stitched sheet up across its match line from the same two points picked on two of its member sheets (two grid crossings on the match line, say): the second sheet is moved, turned and sized so its points land on the first\'s. Reports how far the fit is off; a turn within a degree of a quarter turn, and a size within 2 % of what the two scales call for, are taken as exact. Then it checks the seam: where the drawings\' own lines cross the match line, how far apart the two sheets\' drawings of the same line are. With tolerance_in, a join whose lines are further out than that is refused and the placement is left as it was. Called with only the stitch, it checks the seam as it stands and moves nothing.',
    { stitch: z.string(), sheet_a: z.number().int().optional(), a1: pt.optional(), a2: pt.optional(), sheet_b: z.number().int().optional(), b1: pt.optional(), b2: pt.optional(),
      tolerance_in: z.number().positive().max(120).optional().describe('Refuse the alignment when any line across the join is out by more than this, in inches in the building. Left out, the seam check is reported and nothing is refused'),
      rot_tolerance_deg: z.number().positive().max(10).optional().describe('With tolerance_in: also refuse when the lines across the join are turned from each other by more than this. Default 0.25'),
      refine: z.boolean().optional().describe('Points picked by eye are never exact. True slides the later sheet of each join by the offset the drawings\' own lines show, then checks the seam again'),
      hold: z.boolean().optional().describe('With tolerance_in: when the seam is out, keep the placement instead of refusing it, and hold the join: a measurement that runs from one sheet to the other is refused until the seam checks within tolerance') }, async ({ stitch, sheet_a, a1, a2, sheet_b, b1, b2, tolerance_in, rot_tolerance_deg, refine, hold }) => {
      const rec = (P().stitches || []).find((r) => r.id === stitch); if (!rec) throw new Error('No stitched sheet with that id. list_stitches gives them.');
      const moving = sheet_a != null || a1 || a2 || sheet_b != null || b1 || b2; let fit = {};
      if (moving) {
        if (sheet_a == null || sheet_b == null || !a1 || !a2 || !b1 || !b2) throw new Error('To move a sheet give sheet_a, a1, a2, sheet_b, b1 and b2. To check the seam as it stands give only the stitch.');
        const A = sheetOf(sheet_a), B = sheetOf(sheet_b), pa = rec.parts.find((p) => p.sheet === A.id), pb = rec.parts.find((p) => p.sheet === B.id);
        if (!pa || !pb || pa === pb) throw new Error('Both sheets must be different members of that stitch.');
        const hint = uppOf(A.id) && uppOf(B.id) ? uppOf(B.id) / uppOf(A.id) : 0, t = C.stitchTransform(a1, a2, b1, b2, { kHint: hint });
        if (!t) throw new Error('The two points on a sheet must be apart from each other.');
        pb.m = C.composeM(pa.m, t.m);
        fit = { moved: sheet_b, turn_degrees: round(t.deg, 2), size: round(t.k, 4), fit_off_by_points: round(t.residual, 2), sizes_agree_with_scales: t.sizeAgrees === null ? undefined : t.sizeAgrees };
      }
      if (moving) rec.aligned = { pairs: 2, by: 'agent' };
      let seam = null; try { seam = await seamOf(rec); } catch (e) { seam = null; }
      if (refine && seam) {                                                    // slide each later sheet on to the lines it shares with the one before it
        let any = false; const slid = [];
        seam.joins.forEach((q) => { if (q.checked === false || !q.shift) return; const tx = q.shiftKnown[0] ? q.shift[0] : 0, ty = q.shiftKnown[1] ? q.shift[1] : 0, th = q.centre && Math.abs(q.turn) > 0.01 ? q.turn * Math.PI / 180 : 0; if (Math.hypot(tx, ty) < 0.01 && !th) return;
          // the later sheet sits where the first one's drawing would be if turned by th about the middle of the shared part and slid by t: undo both
          const cs = Math.cos(th), sn = Math.sin(th), cx = q.centre ? q.centre[0] : 0, cy = q.centre ? q.centre[1] : 0, fix = [cs, -sn, sn, cs, cx - (cs * (tx + cx) + sn * (ty + cy)), cy - (-sn * (tx + cx) + cs * (ty + cy))];
          for (let k = q.part; k < rec.parts.length; k++) rec.parts[k].m = C.composeM(fix, rec.parts[k].m);
          slid.push({ sheet: q.between_sheets[1], slid_by_points: [round(-tx, 2), round(-ty, 2)], turned_by_degrees: th ? round(-q.turn, 3) : undefined }); any = true; });
        if (any) { fit.refined = slid; try { seam = await seamOf(rec); } catch (e) { seam = null; } }
      }
      const joins = seam ? seam.joins : [], checked = joins.filter((q) => q.checked !== false), worst = checked.reduce((m, q) => Math.max(m, q.maxPt), 0), turn = checked.reduce((m, q) => Math.max(m, Math.abs(q.turn)), 0);
      const worstIn = seam && seam.upp ? worst * seam.upp * 12 : null, rotTol = rot_tolerance_deg || 0.25;
      const report = { checked: checked.length > 0, joins: joins.map((q) => { const o = Object.assign({}, q); delete o.maxPt; delete o.turn; delete o.shift; delete o.shiftKnown; delete o.part; delete o.centre; delete o.sample; return o; }),
        within_tolerance: tolerance_in && checked.length && worstIn != null ? worstIn <= tolerance_in && turn <= rotTol : undefined, tolerance_in: tolerance_in || undefined,
        note: !checked.length ? 'The seam could not be checked against the drawings: ' + ((joins[0] && joins[0].why) || 'the sheets have no line work to read.') : worstIn == null ? 'The joined sheet has no scale, so how far out the lines are is given in points only.' : undefined };
      const astray = joins.find((q) => q.lines_do_not_line_up);                 // lines on both sheets in the shared part, and they do not meet: worse than out of tolerance
      if (astray && tolerance_in) {
        if (!hold) throw new Error('The join was not accepted: ' + astray.why + (moving ? ' The placement was left as it was.' : ''));
        rec.held = { max_in: 'more than the check can measure', tolerance_in, rot_tolerance_deg: rotTol }; report.held = true; report.within_tolerance = false; report.note = 'The placement was kept, but the join is held: ' + astray.why;
      }
      const out = !astray && !!(tolerance_in && checked.length && worstIn != null && (worstIn > tolerance_in || turn > rotTol));
      if (tolerance_in && checked.length && worstIn != null && !out) delete rec.held;
      if (rec.held && rec.held.unaligned && moving && !out && !astray) delete rec.held;     // lined up from picked points; where there is no line work to check against, that is all that can be done
      if (out && hold) { rec.held = { max_in: round(worstIn, 2), turn_degrees: round(turn, 3), tolerance_in, rot_tolerance_deg: rotTol }; report.held = true; report.note = 'The placement was kept, but the join is held: across the match line the drawings\' own lines are out by up to ' + round(worstIn, 2) + ' in. A measurement that runs from one sheet to the other is refused until the seam checks within ' + tolerance_in + ' in. Pick the points again on sharp line ends, or pass refine.'; }
      else if (out)
        throw new Error('The join was not accepted: across the match line the drawings\' own lines are out by up to ' + round(worstIn, 2) + ' in (' + round(worst, 2) + ' points), turned by up to ' + round(turn, 3) + ' degrees. The limit is ' + tolerance_in + ' in and ' + rotTol + ' degrees. ' + (moving ? 'The placement was left as it was. Pick the two points again on sharp line ends, such as grid crossings.' : 'Line it up with two points on each sheet.'));
      return text(Object.assign(stitchOut(rec), fit, { seam_check: report }));
    });
  tool(server, 'list_stitches', 'The stitched sheets in this takeoff: each with its member sheets, where each is placed, its scale and how many measurements sit on it.',
    {}, async () => text({ count: (P().stitches || []).length, stitches: (P().stitches || []).map(stitchOut) }));

  /* ---------- the estimator's lessons ---------- */
  tool(server, 'apply_rules', 'Run the lessons the estimator taught on the work now pending. When a person rejects a mark that Find or Doors made, the takeoff remembers what it looked like; this checks each pending count against those lessons and leaves a doubt on any that looks like something rejected, for the reviewer. It removes nothing.',
    { sheet: z.number().int().optional().describe('Only the pending work on this sheet') }, async ({ sheet }) => {
      const only = sheet ? sheetOf(sheet).id : null, T = P().taught || {}, items = Object.keys(T).filter((k) => T[k] && (T[k].neg || []).length); let checked = 0; const doubted = [];
      if (!items.length) return text({ lessons: 0, note: 'Nothing has been taught in this takeoff: a lesson is made when a person rejects a mark in the app.' });
      for (const s of P().shapes) {
        if (s.approved || s.kind !== 'count' || !T[s.condId] || !(s.sz > 0) || (only && s.sheetId !== only)) continue;
        const sh = ctx.sheetById(s.sheetId); if (!sh) continue; const m = await mask(sh), v = C.patchVec(m.ink, m.W, m.H, s.pts[0][0] * m.s, s.pts[0][1] * m.s, s.sz * m.s); checked++;
        if (!C.taughtVerdict(v, T[s.condId]).keep && !(P().verdicts || []).some((q) => q.shapeId === s.id)) { (P().verdicts = P().verdicts || []).push({ id: uid(), shapeId: s.id, verdict: 'doubt', note: 'Looks like a mark the estimator rejected for this item.', by: 'agent', at: new Date().toISOString().slice(0, 16) }); doubted.push(s.id); }
      }
      return text({ lessons: items.reduce((t, k) => t + T[k].neg.length + (T[k].pos || []).length, 0), items_with_lessons: items.map((k) => (P().conditions.find((q) => q.id === k) || {}).name).filter(Boolean), pending_counts_checked: checked, doubts_left: doubted.length, on: doubted });
    });

  /* ---------- a message thread with the person in the app ---------- */
  const thread = () => { let t = null; try { t = JSON.parse(fs.readFileSync(ctx.threadFile(), 'utf8')); } catch (e) { t = null; } return t && Array.isArray(t.messages) ? t : { open: false, messages: [] }; };
  const saveThread = (t) => { const f = ctx.threadFile(), tmp = f + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(t)); fs.renameSync(tmp, f); };
  tool(server, 'assistant_open', 'Open the message thread in the Takeoff Workbench, so the person can talk to you from inside the app (Ask tab). Say hello with assistant_say, then wait for them with assistant_listen.',
    { title: z.string().max(80).optional() }, async ({ title }) => { const t = thread(); t.open = true; t.title = (title || t.title || 'Agent').trim(); saveThread(t); return text({ open: true, title: t.title, messages: t.messages.length,
      where: ctx.threadWhere === 'bidline' ? 'The Takeoff Workbench inside Bidline shows it on the Ask tab.' : 'The Takeoff Workbench shows it on the Ask tab when it was started with start.js on this computer. The messages are kept in ' + ctx.threadFile() + '.' }); });
  tool(server, 'assistant_say', 'Show a message from you in the app\'s message thread.',
    { text: z.string().min(1).max(4000) }, async ({ text: words }) => { const t = thread(); if (!t.open) throw new Error('Open the thread first with assistant_open.'); t.messages.push({ id: uid(), from: 'agent', text: words.trim(), at: new Date().toISOString() }); t.messages = t.messages.slice(-200); saveThread(t); return text({ shown: true, messages: t.messages.length }); });
  tool(server, 'assistant_listen', 'Wait for the person\'s next message in the app\'s message thread. Returns it, or says that none came in the time given.',
    { wait_seconds: z.number().int().min(1).max(120).default(30) }, async ({ wait_seconds }) => {
      let t = thread(); if (!t.open) throw new Error('Open the thread first with assistant_open.');
      const seen = t.heard || 0, until = Date.now() + wait_seconds * 1000;
      for (;;) {
        const mine = t.messages.filter((m) => m.from === 'person');
        if (mine.length > seen) { const fresh = mine.slice(seen); t.heard = mine.length; saveThread(t); return text({ messages: fresh.map((m) => ({ text: m.text, at: m.at })) }); }
        if (Date.now() >= until) return text({ messages: [], note: 'No message came in ' + wait_seconds + ' seconds. The person may be working; call again to keep waiting.' });
        await new Promise((r) => setTimeout(r, 500)); t = thread();
      }
    });

  /* ---------- OpenTakeoff's names for what exists here under another name ---------- */
  const ALIASES = { annotate: 'add_markup', list_annotations: 'list_markups', duplicate_condition: 'duplicate_item', edit_condition: 'edit_item', split_condition: 'split_item', propose_condition_edit: 'propose_item_edit', derive_transitions: 'find_transitions',
    get_sheet_vectors: 'sheet_vectors', load_plan: 'open_plans', measure_line: 'measure_path', measure_surface: 'measure_wall_area', one_click: 'measure_room', read_sheet_text: 'read_text', sheet_graph: 'sheet_index', view_sheet: 'render_sheet',
    symbol_sweep: 'count_symbol', scope_duplicates: 'check_overlaps', resolve_tag: 'resolve_room', export_takeoff: 'save_project' };
  ctx.ALIASES = ALIASES;
  if (ctx.otNames) Object.keys(ALIASES).forEach((name) => { const d = DEFS[ALIASES[name]]; if (!d) throw new Error('alias ' + name + ' names a tool that does not exist: ' + ALIASES[name]); tool(server, name, d.description + ' (OpenTakeoff calls this ' + name + '; here it is also ' + ALIASES[name] + ', with the same arguments.)', d.shape, d.fn); });
};
