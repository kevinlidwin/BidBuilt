#!/usr/bin/env node
/* Takeoff Workbench agent connection: an MCP server (stdio) that lets an AI agent open plan PDFs and use the
 * same measuring engine as the app (src/core.js). Everything the agent measures is saved as PENDING, so a person
 * reviews it in the app (Load project or Merge a project file) before it counts.
 *
 * Run:  node agent/server.js        Coordinates are PDF points, origin at the top-left of the sheet.
 *       node agent/server.js --bidline-project <folder of a Bidline project>
 *         tied to that project: its plans are open from the start, numbered as the Workbench inside Bidline numbers
 *         them; the takeoff is the one kept with the project (workbench.json), read again before every tool and
 *         written after every change, so the app and the agent work on one copy; files are only written inside the
 *         project's workbench_out folder.
 */
console.log = console.error;                       // stdout carries the protocol; keep library chatter off it
const fs = require('fs'), path = require('path');
const napi = require('@napi-rs/canvas'), { createCanvas } = napi;
if (!globalThis.DOMMatrix) globalThis.DOMMatrix = napi.DOMMatrix;        // pdf.js draws text as paths and needs these two
if (!globalThis.Path2D) globalThis.Path2D = napi.Path2D;
const pdfjs = require('pdfjs-dist/legacy/build/pdf.js');
const FONTS = require('path').join(require.resolve('pdfjs-dist/package.json'), '../standard_fonts/');
const { McpServer } = require('@modelcontextprotocol/sdk/server/mcp.js');
const { StdioServerTransport } = require('@modelcontextprotocol/sdk/server/stdio.js');
const { z } = require('zod');
const C = require('../src/core.js'), WALL_MODEL = require('../src/wallmodel.js');

const COLORS = ['#2f6fed', '#e0662b', '#1f9d73', '#b0429f', '#c9a227', '#d23f4f', '#2aa5c0', '#6b5bd6'];
class Factory {
  create(w, h) { const canvas = createCanvas(w, h); return { canvas, context: canvas.getContext('2d') }; }
  reset(c, w, h) { c.canvas.width = w; c.canvas.height = h; }
  destroy(c) { c.canvas.width = 0; c.canvas.height = 0; }
}
const factory = new Factory();
const state = { sheets: [], project: null };
const history = [];                                 // what each change replaced, newest last, for undo_last
const uid = () => Math.random().toString(36).slice(2, 10);

/* Stitched sheets: sheets of one floor joined into one surface (project.stitches, the same record the app keeps). Each
 * is a sheet of its own here, numbered after the plan sheets, so every tool that takes a sheet number measures across
 * the join: its picture is the member sheets drawn where the stitch places them, and so are its text and line work. */
const stitchCache = {};
function stitched() {
  if (!state.project) return [];
  return (state.project.stitches || []).map((rec) => {
    const sig = rec.id + '|' + rec.parts.map((p) => p.sheet + ':' + p.m.map((v) => Math.round(v * 1000) / 1000).join(',')).join('|') + '|' + state.sheets.length;
    if (stitchCache[rec.id] && stitchCache[rec.id].sig === sig) return stitchCache[rec.id];
    const refs = rec.parts.map((p) => state.sheets.find((x) => x.id === p.sheet)); if (refs.some((r) => !r)) return null;      // a member's file is not open
    const ext = C.stitchExtent(rec.parts.map((p, i) => ({ w: refs[i].w, h: refs[i].h, m: p.m })));
    const st = { id: rec.id, kind: 'stitch', sig, w: ext.w, h: ext.h, file: 'Stitched sheets', parts: rec.parts.map((p, i) => ({ ref: refs[i], m: ext.mats[i] })), texts: [] };
    st.parts.forEach((pt) => { const k = C.scaleOfM(pt.m); pt.ref.texts.forEach((t) => { const q = C.applyM(pt.m, [t.x, t.y]); st.texts.push(Object.assign({}, t, { x: q[0], y: q[1], w: (t.w || 0) * k, h: (t.h || 0) * k })); }); });
    st.lines = C.groupLinesPos(st.texts); st.scales = C.readScales(st.texts);
    return (stitchCache[rec.id] = st);
  }).filter(Boolean).map((st, i) => { st.n = state.sheets.length + i + 1; return st; });
}
const sheetById = (id) => state.sheets.find((x) => x.id === id) || stitched().find((x) => x.id === id);
const sheetNo = (id) => { const sh = sheetById(id); return sh ? sh.n : 0; };
async function renderSheet(sh, scale, box) {
  const b = box || [0, 0, sh.w, sh.h], w = Math.max(1, Math.round((b[2] - b[0]) * scale)), h = Math.max(1, Math.round((b[3] - b[1]) * scale));
  const c = factory.create(w, h);
  c.context.fillStyle = '#fff'; c.context.fillRect(0, 0, w, h);
  if (sh.kind === 'stitch') {
    for (const pt of sh.parts) {
      const pb = C.partBox(pt.m, pt.ref.w, pt.ref.h, b); if (!pb) continue;                         // the piece of this member the box shows, in the member's own points
      let s = scale * C.scaleOfM(pt.m); const area = (pb[2] - pb[0]) * (pb[3] - pb[1]) * s * s; if (area > 14e6) s *= Math.sqrt(14e6 / area);
      const t = await renderSheet(pt.ref, s, pb), g = c.context;
      g.save(); g.setTransform(scale, 0, 0, scale, -b[0] * scale, -b[1] * scale); g.transform(pt.m[0], pt.m[1], pt.m[2], pt.m[3], pt.m[4], pt.m[5]);
      g.globalCompositeOperation = 'multiply';                                                       // the white paper of one sheet never covers the ink of another
      g.drawImage(t.canvas, pb[0], pb[1], t.canvas.width / s, t.canvas.height / s); g.restore();
    }
    return c;
  }
  const vp = sh.page.getViewport({ scale, offsetX: -b[0] * scale, offsetY: -b[1] * scale });
  const occ = sh.doc && sh.doc.__occ ? { optionalContentConfigPromise: Promise.resolve(sh.doc.__occ.cfg) } : {};
  await sh.page.render(Object.assign({ canvasContext: c.context, viewport: vp, canvasFactory: factory }, occ)).promise;
  return c;
}
async function mask(sh) {
  if (sh.mask) return sh.mask;
  const s = Math.min(3, Math.sqrt(8e6 / (sh.w * sh.h))), c = await renderSheet(sh, s);
  const W = c.canvas.width, H = c.canvas.height, data = c.context.getImageData(0, 0, W, H).data;
  sh.mask = { s, W, H, ink: C.inkMask(data, W, H, 150), lum: C.lumMap(data, W, H), cache: {} };
  return sh.mask;
}
/** How much of a sheet's line work is drawn light (grey) and how much dark, as shares of its pixels. Walls drawn in grey
 * do not bound a room at the usual setting, so a sheet that is mostly grey line work is filled at a stricter one. */
function inkShares(m) {
  if (m.cache.shares) return m.cache.shares;
  let dark = 0, light = 0; for (let i = 0; i < m.lum.length; i += 3) { const v = m.lum[i]; if (v < 150) dark++; else if (v < 215) light++; }
  const n = Math.ceil(m.lum.length / 3); return (m.cache.shares = { dark: dark / n, light: light / n, drawnLight: light > dark * 0.8 && light / n > 0.004 });
}
/** The sheet's ink for the Room tools at a fill sensitivity: 0 strict (light and grey line work bounds a room too),
 * 0.5 as drawn (the default), 1 loose (only dark lines bound it, so the fill crosses hatch and grey backgrounds). */
function inkAt(m, sensitivity) {
  if (sensitivity == null || sensitivity === 0.5) return m.ink;
  const thr = Math.round(210 - 120 * Math.max(0, Math.min(1, sensitivity))), key = 'ink' + thr;
  if (!m.cache[key]) { const ink = new Uint8Array(m.W * m.H); for (let i = 0; i < ink.length; i++) ink[i] = m.lum[i] < thr ? 1 : 0; m.cache[key] = ink; }
  return m.cache[key];
}
/* Roll goods as an agent sets them. The class of material only supplies starting values for what is left out: a 2 in
 * seam allowance, 3 in over at each wall and 1 in at doorways for all three, and carpet priced by the square yard.
 * Those are the values OpenTakeoff's server reported for each class when asked, so a set-up written for it lays out
 * the same here. */
const ROLL_CLASS = { carpet: { seam: 2, wall: 3, door: 1, sy: true }, sheet_vinyl: { seam: 2, wall: 3, door: 1, sy: false }, rubber: { seam: 2, wall: 3, door: 1, sy: false } };
const ROLL_ARG = z.object({ width_ft: z.number().positive(), trim_ft: z.number().min(0).optional().describe('Added to every cut, in feet (both ends together)'), max_roll_ft: z.number().min(0).optional(), turned: z.boolean().optional().describe('Rolls run up the sheet instead of across it'),
  direction: z.enum(['across', 'up', 'auto']).optional().describe('Which way the rolls run; auto lays each room both ways and keeps the way that takes less off the roll. Overrides turned'),
  seam_allowance_in: z.number().min(0).max(24).optional().describe('The strip lost at each seam where two widths overlap and are cut through'), fills: z.boolean().optional().describe('Cut a strip half the roll wide or less as pieces side by side from one length of roll, laid end to end: less material, more cross seams'),
  nest: z.boolean().optional().describe('Default true: narrow strips from any of the item\'s rooms are cut side by side off one length of roll, so two rooms each needing a 4 ft strip share a cut. false prices every strip as its own cut'),
  pattern_repeat_ft: z.number().min(0).max(20).optional(), material: z.enum(['carpet', 'sheet_vinyl', 'rubber']).optional().describe('Class of material: supplies the seam allowance and trim when they are left out'),
  doorway_overage_in: z.number().min(0).max(24).optional().describe('Kept with the set-up and shown; not added to any cut, because a room outline here does not record its doorways') });
function rollFrom(a, was) {
  const cls = a.material ? ROLL_CLASS[a.material] : null, same = was && (!a.material || was.material === a.material) ? was : null;
  const r = { width: a.width_ft, trim: a.trim_ft !== undefined ? a.trim_ft : same ? same.trim || 0 : cls ? cls.wall * 2 / 12 : 0, max: a.max_roll_ft !== undefined ? a.max_roll_ft : same ? same.max || 0 : 0,
    dir: a.direction ? { across: 0, up: 90, auto: 'auto' }[a.direction] : a.turned !== undefined ? (a.turned ? 90 : 0) : same ? same.dir || 0 : 0,
    allow: a.seam_allowance_in !== undefined ? a.seam_allowance_in / 12 : same ? same.allow || 0 : cls ? cls.seam / 12 : 0, pattern: a.pattern_repeat_ft !== undefined ? a.pattern_repeat_ft : same ? same.pattern || 0 : 0,
    fills: a.fills !== undefined ? a.fills : same ? !!same.fills : false, nest: a.nest !== undefined ? a.nest : same ? !!same.nest : true };
  const mat = a.material || (same && same.material); if (mat) r.material = mat;
  const door = a.doorway_overage_in !== undefined ? a.doorway_overage_in : same && same.doorIn !== undefined ? same.doorIn : cls ? cls.door : undefined; if (door !== undefined) r.doorIn = door;
  return r;
}
const rollOut = (r) => ({ width_ft: r.width, trim_ft: round(r.trim || 0, 4), max_roll_ft: r.max || 0, direction: r.dir === 'auto' ? 'auto' : r.dir === 90 ? 'up' : 'across', seam_allowance_in: round((r.allow || 0) * 12, 3), fills: !!r.fills, nest: !!r.nest, pattern_repeat_ft: r.pattern || 0, material: r.material, doorway_overage_in: r.doorIn });
const LAYERS_ARG = z.object({ include: z.array(z.string()).optional().describe('Layers (by name or id) whose ink always bounds a room in this call, even when hidden with set_layers or drawn light'), exclude: z.array(z.string()).optional().describe('Layers whose ink is ignored in this call') }).optional().describe('Layer choices for this one call; the sheet\'s own layer settings are left as they are');
/** The ink the Room tools fill against, with one call's layer choices applied: the mask it belongs to, and the ink. */
async function inkFor(sh, sensitivity, layers) {
  const inc = (layers && layers.include) || [], exc = (layers && layers.exclude) || [];
  if (!inc.length && !exc.length) { const m0 = await mask(sh); return { m: m0, ink: inkAt(m0, sensitivity) }; }
  if (sh.kind === 'stitch') throw new Error('Layers belong to a plan file: name them in a call on a member sheet of the stitch.');
  const occ = await layersOf(sh); if (!occ) { const m0 = await mask(sh); return { m: m0, ink: inkAt(m0, sensitivity), note: 'This PDF carries no layers, so the layer choices changed nothing.' }; }
  const find = (n) => occ.list.find((l) => l.name === n || l.id === n), bad = inc.concat(exc).filter((n) => !find(n));
  if (bad.length) throw new Error('No layer named ' + bad.join(', ') + '. list_layers gives the names.');
  const was = occ.list.map((l) => occ.cfg.isVisible({ type: 'OCG', id: l.id })), I = inc.map((n) => find(n).id), X = exc.map((n) => find(n).id);
  try {
    occ.list.forEach((l, i) => occ.cfg.setVisibility(l.id, I.indexOf(l.id) >= 0 ? true : X.indexOf(l.id) >= 0 ? false : was[i]));
    sh.mask = null; const m1 = await mask(sh), ink = new Uint8Array(inkAt(m1, sensitivity));
    if (I.length) {                                                          // an included layer bounds hard: whatever it draws, however light
      occ.list.forEach((l) => occ.cfg.setVisibility(l.id, I.indexOf(l.id) >= 0)); sh.mask = null; const m2 = await mask(sh);
      for (let i = 0; i < ink.length; i++) if (m2.lum[i] < 250) ink[i] = 1;
    }
    return { m: m1, ink };
  } finally { occ.list.forEach((l, i) => occ.cfg.setVisibility(l.id, was[i])); sh.mask = null; }
}
function sheetOf(n) {
  const sh = state.sheets[n - 1] || stitched()[n - state.sheets.length - 1];
  if (!sh) throw new Error('There is no sheet ' + n + '. Open plans first; sheets are numbered from 1, and a stitched sheet takes the next number after them (list_stitches gives it).');
  return sh;
}
function metaOf(sh) { return state.project.sheets[sh.id]; }
// shape: a measurement made in a view drawn at another scale than its sheet carries that view's scale (shape.upp)
function uppOf(sheetId, shape) { const m = state.project.sheets[sheetId]; return m && m.scale && m.scale.confirmed ? (shape && shape.upp > 0 ? shape.upp : m.scale.upp) : null; }
/** The scale that governs a point: the sheet's, or the scale printed under the view the point is in when that differs. */
function scaleAt(sh, x, y) { const upp = needScale(sh), vs = state.project.viewScales === false ? null : C.otherScaleAt(C.scaleViews(sh.lines || []), x, y, upp); return vs ? { upp: vs.upp, view: vs.note, sheetUpp: upp } : { upp, view: null, sheetUpp: upp }; }
/** Mark a measurement as taken at its view's own scale. */
function stampView(sp, sc, out) { if (!sc.view) return; sp.upp = sc.upp; sp.viewScale = sc.view; if (sp.origin) sp.origin.method += ', at the scale of its view (' + sc.view + ')'; if (out) out.measured_at = 'the scale printed under this view, ' + sc.view + ', not the scale the sheet is set to'; }
function needScale(sh) {
  const upp = uppOf(sh.id);
  if (!upp) throw new Error('Sheet ' + sh.n + ' has no scale. Call set_scale first; measuring without a scale is refused.');
  return upp;
}
function itemFor(name, kind) {
  const P = state.project, want = (name || { area: 'Area', linear: 'Length', count: 'Count' }[kind]).trim();
  let c = P.conditions.find((x) => x.kind === kind && x.name.toLowerCase() === want.toLowerCase());
  if (!c) { c = { id: uid(), name: want, kind, color: COLORS[P.conditions.length % COLORS.length], wastePct: kind === 'count' ? 0 : 5, height: 0, priceBy: kind === 'area' ? 'SF' : kind === 'linear' ? 'LF' : 'EA', matCost: 0, labCost: 0 }; P.conditions.push(c); }
  return c;
}
function addShape(sh, cond, kind, pts, method, extra) {
  if (sh.kind === 'stitch') {                                               // a held join: nothing may be measured from one sheet across to the other
    const rec = (state.project.stitches || []).find((r) => r.id === sh.id);
    if (rec && rec.held) { const on = (pp, p) => { const q = C.applyM(C.invertM(pp.m), p); return q[0] >= -0.5 && q[1] >= -0.5 && q[0] <= pp.ref.w + 0.5 && q[1] <= pp.ref.h + 0.5; };
      if (!sh.parts.some((pp) => pts.every((p) => on(pp, p)))) throw new Error('This stitched sheet\'s join is held: ' + (rec.held.unaligned ? 'it has not been lined up yet' : 'its seam check was out by ' + rec.held.max_in + ' in, over the ' + rec.held.tolerance_in + ' in allowed') + '. Nothing can be measured from one sheet across to the other until align_stitch checks within tolerance (pick sharper points, or pass refine). A measurement that stays on one member sheet is fine.'); }
  }
  const sp = Object.assign({ id: uid(), sheetId: sh.id, condId: cond.id, kind, pts, approved: false,
    origin: { method: 'agent, ' + method, scale: (metaOf(sh).scale || {}).text || '', at: new Date().toISOString().slice(0, 16) } }, extra || {});
  state.project.shapes.push(sp);
  return sp;
}
const inAny = (boxes, x, y) => (boxes || []).some((b) => x >= Math.min(b[0], b[2]) && x <= Math.max(b[0], b[2]) && y >= Math.min(b[1], b[3]) && y <= Math.max(b[1], b[3]));
const text = (obj) => ({ content: [{ type: 'text', text: typeof obj === 'string' ? obj : JSON.stringify(obj, null, 1) }] });
const round = (v, d) => Math.round(v * Math.pow(10, d == null ? 2 : d)) / Math.pow(10, d == null ? 2 : d);
/** The layers a PDF names, with the project's hidden ones applied. Null when the file has none. */
async function layersOf(sh) {
  if (sh.kind === 'stitch') return null;                              // layers belong to a plan file: they are set on the member sheets
  if (sh.doc.__occ === undefined) {
    let cfg = null; try { cfg = await sh.doc.getOptionalContentConfig(); } catch (e) { cfg = null; }
    const groups = cfg && cfg.getGroups ? cfg.getGroups() : null, list = [];
    if (groups) Object.keys(groups).forEach((id) => list.push({ id, name: groups[id].name || 'Layer ' + (list.length + 1) }));
    sh.doc.__occ = list.length ? { cfg, list } : null;
    if (sh.doc.__occ) { const off = (state.project.layersOff || {})[sh.file] || []; list.forEach((l) => cfg.setVisibility(l.id, off.indexOf(l.name) < 0)); }
  }
  return sh.doc.__occ;
}
/** After the project is replaced (undo, import): make each file's layers agree with it again. */
async function reapplyLayers() {
  for (const sh of state.sheets) { const occ = await layersOf(sh); if (!occ) continue; const off = (state.project.layersOff || {})[sh.file] || []; occ.list.forEach((l) => occ.cfg.setVisibility(l.id, off.indexOf(l.name) < 0)); sh.mask = null; }
}
const REG = {}, DEFS = {};                           // every tool's handle, so stages can switch them on; and how each was defined, for its other names
/* Started with --opentakeoff-names the server speaks OpenTakeoff's conventions on every tool (ot-args.js): positions in
 * image pixels, sheets by file or title-block number, its argument names. Each tool then takes any argument, turns it
 * into its own, and checks the result against its own schema before it runs. */
const OT_MODE = process.argv.includes('--opentakeoff-names') || process.env.TK_OT_NAMES === '1';
let OTA = null; const ota = () => OTA || (OTA = require('./ot-args.js')({ C, state, metaOf, stitched, sheetNo, path }));
const RUN = {};
const sayIssues = (e) => e && Array.isArray(e.issues) ? e.issues.map((i) => (i.path && i.path.length ? i.path.join('.') + ': ' : '') + i.message).join('; ') : String((e && e.message) || e);
const LINEWORK = require('./linework-tools.js')(z, () => ({ C, state, pdfjs, sheetOf, metaOf, uppOf, needScale, itemFor, addShape, text, round, mask, layersOf }));   // rooms and symbols from the drawing's own lines
const ROOM_ARG = { measure_room: 1, measure_polygon: 1, measure_curve: 1 };
const withRoom = (name, shape, fn) => !ROOM_ARG[name] ? { shape, fn } : { shape: Object.assign({}, shape, { room: z.string().max(80).optional().describe('The room this area is: kept with the measurement as its room name, and shown in reports and the floor-by-room export') }), fn: async (a) => {
  const room = a && a.room, rest = Object.assign({}, a); delete rest.room; const out = await fn(rest);
  if (room && out && !out.isError) { let j = null; try { j = JSON.parse(out.content[0].text); } catch (e) { /* not JSON: nothing to tag */ }
    const sp = j && j.id ? state.project.shapes.find((q) => q.id === j.id) : null; if (sp && sp.kind !== 'length') { sp.tag = String(room).trim(); j.room = sp.tag; return text(j); } }
  return out; } };
const tool = (server, name, description, shape, fn) => { ({ description, shape, fn } = LINEWORK(name, description, shape, fn)); ({ shape, fn } = withRoom(name, shape, fn)); DEFS[name] = { description, shape, fn };
  const own = Object.keys(shape || {}), loose = () => { const o = {}; own.forEach((k) => { o[k] = z.any().optional().describe((shape[k] && shape[k].description) || ''); }); return z.looseObject(o); };
  RUN[name] = async (args) => {
  let before = null, t = null, run = fn;
  try {
    if (OT_MODE) {
      t = ota().translate(name, args || {}, (n) => Object.keys((DEFS[n] || {}).shape || {}));
      const d = t.route ? DEFS[t.route] : DEFS[name]; run = d.fn;              // some of OpenTakeoff's calls are another tool's work here (a curved outline, a mark at a point)
      try { args = z.object(d.shape).parse(t.args); } catch (e) { throw new Error(sayIssues(e)); }
    }
    if (BL) { await blSync(); blDoing(name, args || {}, false); }
    before = state.project && name !== 'undo_last' ? JSON.stringify(state.project) : null;
    const was = BL && state.project ? JSON.stringify(state.project) : null;
    let out = await run(args || {});
    if (name === 'open_plans') history.length = 0;
    else if (before && JSON.stringify(state.project) !== before) { history.push({ tool: name, before }); if (history.length > 40) history.shift(); }
    if (BL && state.project && JSON.stringify(state.project) !== was) blSave();
    if (BL) blDoing(name, args || {}, true);
    countCall(name, false);
    if (!OT_MODE) return out;
    out = ota().reply(out, t, name);
    if (t.also && !out.isError) {                                            // a second step whose result rides along in the first's reply (a letterhead put forward for a person)
      const next = t.also(); let extra = null;
      if (next && RUN[next.name]) { const second = await RUN[next.name](next.args); const txt = (second.content.find((c) => c.type === 'text') || {}).text || ''; try { extra = second.isError ? { not_held: txt } : JSON.parse(txt); } catch (e) { extra = { note: txt }; } }
      if (extra) out = Object.assign({}, out, { content: out.content.map((c, i) => { if (c.type !== 'text' || i !== out.content.findIndex((q) => q.type === 'text')) return c; try { const j = JSON.parse(c.text); j[next.as] = extra; return { type: 'text', text: JSON.stringify(j, null, 1) }; } catch (e) { return c; } }) });
    }
    if (t.after && !out.isError) {                                           // one OpenTakeoff call that is two steps here: the second runs on the first's result
      let first = null; try { first = JSON.parse(out.content.find((c) => c.type === 'text').text); } catch (e) { first = null; }
      const next = first && t.after(first); if (next && RUN[next.name]) { const second = await RUN[next.name](next.args); if (second.isError) return { isError: true, content: [{ type: 'text', text: 'The first step was done (' + name + '), but the step after it was not: ' + second.content[0].text }] }; return second; }
    }
    return out;
  } catch (e) {
    if (BL) blDoing(name, args || {}, true);
    countCall(name, true);
    if (before && JSON.stringify(state.project) !== before) state.project = JSON.parse(before);      // a tool that failed part-way leaves nothing behind
    if (OT_MODE && t) { const soft = ota().soften(name, t, String(e.message || e)); if (soft) return { content: [{ type: 'text', text: JSON.stringify(soft, null, 1) }] }; }
    return { isError: true, content: [{ type: 'text', text: String(e.message || e) }] };
  }
};
  REG[name] = server.registerTool(name, OT_MODE ? { description: description + ota().NOTE, inputSchema: loose() } : { description, inputSchema: shape }, RUN[name]); return REG[name]; };

const server = new McpServer({ name: 'takeoff-workbench', version: '0.1.0' });
const argAfter = (flag) => { const i = process.argv.indexOf(flag); return i > 0 && process.argv[i + 1] && !/^--/.test(process.argv[i + 1]) ? process.argv[i + 1] : null; };
const THREAD_FILE = path.resolve(argAfter('--thread-file') || process.env.TK_THREAD_FILE || path.join(require('os').homedir(), '.takeoff-workbench', 'thread.json'));
/* A count of tool calls, kept on this computer and sent nowhere. Off unless --usage-log <file> (or TK_USAGE_LOG) names
 * the file to keep it in: per tool, how many calls and how many ended in an error, since the file was started. */
const USAGE_FILE = (() => { const f = argAfter('--usage-log') || process.env.TK_USAGE_LOG; return f ? path.resolve(f) : null; })();
function countCall(name, failed) {
  if (!USAGE_FILE) return;
  try {
    let u = null; try { u = JSON.parse(fs.readFileSync(USAGE_FILE, 'utf8')); } catch (e) { u = null; }
    if (!u || u.app !== 'Takeoff Workbench usage' || typeof u.calls !== 'object') { if (u) return; u = { app: 'Takeoff Workbench usage', note: 'Kept on this computer only. Nothing in it is sent anywhere.', since: new Date().toISOString().slice(0, 19), calls: {}, errors: {} }; }
    u.calls[name] = (u.calls[name] || 0) + 1; if (failed) u.errors[name] = (u.errors[name] || 0) + 1; u.last = new Date().toISOString().slice(0, 19);
    fs.writeFileSync(USAGE_FILE + '.tmp', JSON.stringify(u, null, 1)); fs.renameSync(USAGE_FILE + '.tmp', USAGE_FILE);
  } catch (e) { /* a count that cannot be written never stops the work */ }
}

/** Open a set of plan PDFs. Each entry gives the path, the name to show and the number its sheet ids are built on. */
async function openSet(list) {
  const sheets = [];
  for (const f of list) {
    const doc = await pdfjs.getDocument({ data: new Uint8Array(fs.readFileSync(f.path)), canvasFactory: factory, disableFontFace: true, standardFontDataUrl: FONTS, verbosity: 0 }).promise;
    for (let p = 1; p <= doc.numPages; p++) {
      const page = await doc.getPage(p), vp = page.getViewport({ scale: 1 }), tc = await page.getTextContent();
      const texts = tc.items.filter((it) => it.str && it.str.trim()).map((it) => { const t = pdfjs.Util.transform(vp.transform, it.transform); return { str: it.str, x: t[4], y: t[5], w: it.width, h: Math.hypot(t[2], t[3]) }; });
      sheets.push({ id: 'f' + f.index + 'p' + p, n: sheets.length + 1, page, doc, w: vp.width, h: vp.height, file: f.name, path: f.path, texts, lines: C.groupLinesPos(texts), scales: C.readScales(texts) });
    }
  }
  return sheets;
}
/** What the sheet's own stations, offsets or graphic bar say about its scale note, in words; undefined when there is nothing to check with. */
const checkWords = (sh) => { const k = sh.scales.check; if (!k) return undefined;
  return k.agrees ? 'the note agrees with ' + k.says : k.agrees === null ? 'no note: the scale is measured from ' + k.says : 'the note does not fit ' + k.says + ': this sheet is ' + (k.size ? 'printed at ' + k.size : 'not printed at its noted scale') + ', so lengths at the note come out ' + round(k.times) + ' times too short and areas ' + round(k.times * k.times) + ' times too small'; };
const describeSheets = () => state.sheets.map((sh) => ({ sheet: sh.n, number: metaOf(sh).label || null, file: sh.file, widthPt: round(sh.w, 1), heightPt: round(sh.h, 1), textItems: sh.texts.length,
  scale: uppOf(sh.id) ? { feetPerPoint: round(uppOf(sh.id), 6), note: (metaOf(sh).scale || {}).text || null } : undefined,
  scaleNotes: sh.scales.options.map((o) => ({ note: o.text, feetPerPoint: round(o.upp, 6), seen: o.count })), notToScaleNote: sh.scales.nts, scaleCheck: checkWords(sh) }));

/* ---------- tied to a Bidline project ---------- */
const BL = (() => { const i = process.argv.indexOf('--bidline-project'); return i > 0 && process.argv[i + 1] ? { dir: path.resolve(process.argv[i + 1]), opened: false, stamp: undefined, mtime: 0, skipped: [] } : null; })();
const blFile = () => path.join(BL.dir, 'workbench.json');
const blOut = (p) => { const dir = path.join(BL.dir, 'workbench_out'); fs.mkdirSync(dir, { recursive: true }); const name = path.basename(String(p || '')); if (!name || name === '.' || name === '..') throw new Error('Give a file name.'); return path.join(dir, name); };
/** A path a tool was given: as it is on its own, or a file name inside the project's workbench_out folder when tied to Bidline. */
const outPath = (p) => BL ? blOut(p) : p;
function blRead() { try { return JSON.parse(fs.readFileSync(blFile(), 'utf8')); } catch (e) { return null; } }
function blAdopt(saved, map, name) {
  const P = saved && saved.v === 1 && Array.isArray(saved.shapes) && Array.isArray(saved.conditions) ? saved
    : { v: 1, app: 'Takeoff Workbench', name, fileName: state.sheets.map((s) => s.file).filter((f, i, a) => a.indexOf(f) === i).join(', '), sheets: {}, conditions: [], shapes: [] };
  P.sheets = P.sheets || {}; P.trades = P.trades || []; P.tables = P.tables || []; P.rfis = P.rfis || [];
  P.markups = P.markups && !Array.isArray(P.markups) ? P.markups : { taxPct: 0, overheadPct: 10, profitPct: 5 };
  P.hostFiles = Object.assign({}, P.hostFiles || {}, map);
  state.project = P;
  state.sheets.forEach((sh) => { if (!P.sheets[sh.id]) P.sheets[sh.id] = { label: C.guessSheetNumber(sh.texts, sh.w, sh.h), scale: null }; });
}
/** Before every tool: open the project's plans the first time, and take the takeoff from the project again if the app saved since. */
async function blSync() {
  const saved = blRead();
  if (!BL.opened) {
    let info; try { info = JSON.parse(fs.readFileSync(path.join(BL.dir, 'project.json'), 'utf8')); } catch (e) { throw new Error('That folder is not a Bidline project: it has no project.json that can be read.'); }
    // each plan file keeps one number for the life of the project, the same one the Workbench inside Bidline gives it
    const map = Object.assign({}, (saved && saved.hostFiles) || {}); let next = 0; Object.keys(map).forEach((k) => { next = Math.max(next, map[k] + 1); });
    const list = []; BL.skipped = [];
    (info.files || []).forEach((f) => {
      const src = path.join(BL.dir, 'files', f.stored); if (!fs.existsSync(src)) return;
      const tif = /\.tiff?$/i.test(f.name), shown = tif || /\.(pdf|png|jpe?g|gif|webp|bmp)$/i.test(f.name); if (!shown) return;
      if (!(f.stored in map)) map[f.stored] = next++;
      const copy = path.join(BL.dir, 'workbench_cache', f.stored + '.pdf');
      if (/\.pdf$/i.test(f.name)) list.push({ index: map[f.stored], path: src, name: f.name });
      else if (tif && fs.existsSync(copy)) list.push({ index: map[f.stored], path: copy, name: f.name });
      else BL.skipped.push(f.name + (tif ? ' (open the Takeoff Workbench in Bidline once, which makes the PDF copy this server reads)' : ' (an image: this server opens PDF plans)'));
    });
    list.sort((a, b) => a.index - b.index);
    if (!list.length) throw new Error('This Bidline project has no plan this server can open.' + (BL.skipped.length ? ' Left out: ' + BL.skipped.join('; ') + '.' : ' Add its plan PDFs in Bidline first.'));
    state.sheets = await openSet(list);
    blAdopt(saved, map, (info.info && info.info.name) || 'Bidline project');
    BL.opened = true; BL.stamp = saved ? saved.stamp : undefined; history.length = 0;
    await reapplyLayers();
    return;
  }
  if (saved && String(saved.stamp) !== String(BL.stamp)) {                // the app saved since this server last looked
    blAdopt(saved, state.project.hostFiles || {}, state.project.name);
    BL.stamp = saved.stamp; history.length = 0;                          // an undo must never roll back a person's work
    await reapplyLayers();
  }
}
/** What this server is doing and on which sheet, for the Workbench window that has the plans open (workbench_doing.json). */
function blDoing(name, args, done) {
  const n = Number.isInteger(args.sheet) ? args.sheet : Array.isArray(args.sheets) && Number.isInteger(args.sheets[0]) ? args.sheets[0] : null, sh = n ? state.sheets[n - 1] : null;
  try { fs.writeFileSync(path.join(BL.dir, 'workbench_doing.json'), JSON.stringify({ at: Date.now(), tool: name, sheet: sh ? sh.id : null, done })); } catch (e) { /* only a courtesy to whoever is watching */ }
}
function blSave() {
  state.project.stamp = Date.now();
  const tmp = blFile() + '.agent.tmp';
  fs.writeFileSync(tmp, JSON.stringify(state.project));
  fs.renameSync(tmp, blFile());
  BL.stamp = state.project.stamp;
}

tool(server, 'open_plans', BL ? 'List the plans of the Bidline project this server is tied to. They are already open; any paths given are ignored. Returns each sheet with its number, size in points, its scale if one is set and any scale notes found in its text.'
  : 'Open one or more plan PDFs. Returns each sheet with its number, size in points and any scale notes found in its text. Replaces whatever was open, unless add is true: then the files join the open set after its sheets and every scale, item and measurement is kept.',
  { paths: BL ? z.array(z.string()).optional() : z.array(z.string()).min(1).describe('Absolute paths of PDF files, in the order they will be opened in the app'), add: z.boolean().optional().describe('Add these files to the set already open and keep the work done') }, async ({ paths, add }) => {
    if (BL) return text({ project: state.project.name, sheets: describeSheets(), not_opened: BL.skipped.length ? BL.skipped : undefined,
      note: 'This takeoff is the one kept with the Bidline project. Everything you measure is saved there as pending and shows up in the Takeoff Workbench inside Bidline for a person to approve.' });
    if (add && state.project) {
      const open = state.sheets.map((sh) => path.resolve(sh.path)), again = paths.filter((p) => open.indexOf(path.resolve(p)) >= 0); if (again.length) throw new Error(path.basename(again[0]) + ' is already open. To reload a file, open the set afresh without add.');
      const base = Math.max.apply(null, state.sheets.map((sh) => +/^f(\d+)p/.exec(sh.id)[1])) + 1, more = await openSet(paths.map((p, fi) => ({ index: base + fi, path: p, name: path.basename(p) })));
      more.forEach((sh) => { sh.n = state.sheets.length + 1; state.sheets.push(sh); state.project.sheets[sh.id] = { label: C.guessSheetNumber(sh.texts, sh.w, sh.h), scale: null }; });
      state.project.fileName += ', ' + paths.map((p) => path.basename(p)).join(', ');
      return text(describeSheets());
    }
    state.sheets = await openSet(paths.map((p, fi) => ({ index: fi, path: p, name: path.basename(p) })));
    state.project = { v: 1, app: 'Takeoff Workbench', name: path.basename(paths[0]).replace(/\.[^.]+$/, ''), fileName: paths.map((p) => path.basename(p)).join(', '),
      sheets: {}, conditions: [], shapes: [], markups: { taxPct: 0, overheadPct: 10, profitPct: 5 }, trades: [], tables: [], rfis: [] };
    state.sheets.forEach((sh) => { state.project.sheets[sh.id] = { label: C.guessSheetNumber(sh.texts, sh.w, sh.h), scale: null }; });
    return text(describeSheets());
  });

tool(server, 'read_text', 'Read text lines on a sheet with their positions. With a query, returns the lines that best match it across the set or on one sheet.',
  { sheet: z.number().int().optional(), query: z.string().optional(), limit: z.number().int().optional(), box: z.array(z.number()).length(4).optional().describe('Only lines that start inside x0, y0, x1, y1 in points (give the sheet too)') }, async ({ sheet, query, limit, box }) => {
    if (box && !sheet) throw new Error('A box is on one sheet: give the sheet too.');
    const pool = (sheet ? [sheetOf(sheet)] : state.sheets), docs = [], inB = (ln) => !box || (ln.x >= Math.min(box[0], box[2]) && ln.x <= Math.max(box[0], box[2]) && ln.y >= Math.min(box[1], box[3]) && ln.y <= Math.max(box[1], box[3]));
    pool.forEach((sh) => sh.lines.forEach((ln, i) => { if (inB(ln)) docs.push({ id: sh.n + ':' + i, text: ln.text, sh, ln }); }));
    const picked = query ? C.rankLines(docs, query, limit || 30).map((r) => r.doc) : docs.slice(0, limit || 120);
    return text(picked.map((d) => ({ sheet: d.sh.n, text: d.text, x: round(d.ln.x, 1), y: round(d.ln.y, 1), w: round(d.ln.w, 1), h: round(d.ln.h, 1) })));
  });

if (BL) tool(server, 'look_up_library', 'Ask Bidline\'s knowledge library how something is measured, built, priced, drawn or abbreviated: general practice from the books, manuals and guides Bidline has read. Returns the answering sentences, formula and limits, each with its source and page. It knows nothing about this project: the drawings and specifications govern. Name the source when you use an answer. When found is false it has no answer: do not make one up.',
  { question: z.string().min(3).max(400).describe('One plain question, such as: how is suspended ceiling measured?'), limit: z.number().int().min(1).max(6).optional().describe('Most notes to return, 3 if left out') }, async ({ question, limit }) => {
    const lib = require('./lookup.js').open(BL.dir);
    if (!lib) throw new Error('Bidline has not written its library for this server yet. Open the project\'s agent page in Bidline once, then ask again.');
    const r = lib.ask(question, limit || 3);
    return text({ found: r.found, how_to_take_it: r.answer, abbreviations: r.abbr.length ? r.abbr : undefined, notes: r.notes.map((n) => ({ record: n.id, about: n.title.slice(0, 200), says: n.text.join(' '), formula: n.formula || undefined, units: n.units || undefined, limits: n.limits || undefined, sources: n.sources.map((s) => s.name + (s.where ? ', ' + s.where : '')), reviewed: n.status })) });
  });

tool(server, 'render_sheet', 'Return a PNG picture of a sheet, or of a box on it, so you can see the drawing and choose points. Pixel x,y in the picture maps to points as box.x0 + x / pixelsPerPoint.',
  { sheet: z.number().int(), box: z.array(z.number()).length(4).optional().describe('[x0, y0, x1, y1] in points'), maxPixels: z.number().int().optional(),
    overlay: z.boolean().optional().describe('Draw what has been measured on the picture: solid outline once a person approved it, dashed while pending'),
    grid: z.string().optional().describe('Draw a measuring grid, a fine line every foot and a heavier one every 5 ft: "auto" for the sheet\'s scale, or inches of paper to the foot such as "1/4" or "0.125"'),
    marks: z.object({ question: z.array(z.array(z.number()).length(2)).optional(), struck: z.array(z.array(z.number()).length(2)).optional(), ring: z.array(z.array(z.number()).length(2)).optional() }).optional().describe('Points to flag on the picture: question (an orange ? in a circle), struck (a magenta cross), ring (a violet double ring)') }, async ({ sheet, box, maxPixels, overlay, grid, marks }) => {
    const sh = sheetOf(sheet), b = box || [0, 0, sh.w, sh.h], cap = Math.min(maxPixels || 1600, 2400);
    const scale = Math.min(4, cap / Math.max(b[2] - b[0], b[3] - b[1])), c = await renderSheet(sh, scale, b), g = c.context, X = (p) => (p[0] - b[0]) * scale, Y = (p) => (p[1] - b[1]) * scale;
    if (grid) {
      let upp = uppOf(sh.id);
      if (grid !== 'auto') { const m = /^\s*(\d+(?:\.\d+)?)(?:\s*\/\s*(\d+(?:\.\d+)?))?\s*$/.exec(grid), inPerFt = m ? +m[1] / (m[2] ? +m[2] : 1) : 0; if (!(inPerFt > 0)) throw new Error('grid is "auto" or inches of paper to the foot, such as "1/4" or "0.125".'); upp = 1 / (inPerFt * 72); }
      if (!upp) throw new Error('This sheet has no scale, so a grid cannot be drawn to it. Set the scale, or give the grid as inches to the foot.');
      const ft = scale / upp, step = ft >= 5 ? 1 : 5;                                             // a 1 ft line only where the lines would be 5 px apart
      g.save(); for (let k = Math.ceil(b[0] * upp / step); k * step / upp <= b[2]; k++) { const x = (k * step / upp - b[0]) * scale, major = (k * step) % 5 === 0; g.strokeStyle = major ? 'rgba(0,120,200,.45)' : 'rgba(0,120,200,.18)'; g.lineWidth = major ? 1.2 : 0.6; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, c.canvas.height); g.stroke(); }
      for (let k = Math.ceil(b[1] * upp / step); k * step / upp <= b[3]; k++) { const y = (k * step / upp - b[1]) * scale, major = (k * step) % 5 === 0; g.strokeStyle = major ? 'rgba(0,120,200,.45)' : 'rgba(0,120,200,.18)'; g.lineWidth = major ? 1.2 : 0.6; g.beginPath(); g.moveTo(0, y); g.lineTo(c.canvas.width, y); g.stroke(); } g.restore();
    }
    let drawn = 0;
    if (overlay) state.project.shapes.filter((q) => q.sheetId === sh.id).forEach((q) => {
      const cnd = state.project.conditions.find((k) => k.id === q.condId) || {}, col = q.kind === 'deduct' ? '#777777' : (cnd.color || '#2f6fed'); g.save(); g.strokeStyle = col; g.fillStyle = col; g.lineWidth = 2; g.setLineDash(q.approved ? [] : [7, 4]);
      if (q.kind === 'count') { g.setLineDash([]); g.beginPath(); g.arc(X(q.pts[0]), Y(q.pts[0]), 5, 0, 6.3); g.globalAlpha = 0.85; g.fill(); }
      else { g.beginPath(); q.pts.forEach((p, i) => (i ? g.lineTo(X(p), Y(p)) : g.moveTo(X(p), Y(p)))); if (q.kind !== 'linear' || q.closed) g.closePath(); if (q.kind !== 'linear') { g.globalAlpha = 0.22; g.fill(); g.globalAlpha = 1; } g.stroke(); }
      g.restore(); drawn++; });
    if (marks) { g.save(); g.lineWidth = 2.2; g.font = 'bold 15px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
      (marks.question || []).forEach((p) => { g.strokeStyle = g.fillStyle = '#e07b00'; g.beginPath(); g.arc(X(p), Y(p), 11, 0, 6.3); g.stroke(); g.fillText('?', X(p), Y(p) + 1); });
      (marks.struck || []).forEach((p) => { g.strokeStyle = '#c2189b'; g.beginPath(); g.moveTo(X(p) - 9, Y(p) - 9); g.lineTo(X(p) + 9, Y(p) + 9); g.moveTo(X(p) + 9, Y(p) - 9); g.lineTo(X(p) - 9, Y(p) + 9); g.stroke(); });
      (marks.ring || []).forEach((p) => { g.strokeStyle = '#6b3fd6'; [8, 13].forEach((r) => { g.beginPath(); g.arc(X(p), Y(p), r, 0, 6.3); g.stroke(); }); }); g.restore(); }
    return { content: [{ type: 'text', text: JSON.stringify({ box: b, pixelsPerPoint: round(scale, 4), width: c.canvas.width, height: c.canvas.height, measurements_drawn: overlay ? drawn : undefined, grid_ft: grid ? 'every 5 ft, and every foot where there is room' : undefined }) },
      { type: 'image', data: c.canvas.toBuffer('image/png').toString('base64'), mimeType: 'image/png' }] };
  });

tool(server, 'set_scale', 'Set a sheet\'s scale: from one of its scale notes (note index from open_plans), from feetPerPoint, or by calibration from two points and the real length between them.',
  { sheet: z.number().int(), noteIndex: z.number().int().optional(), feetPerPoint: z.number().positive().optional(), from: z.array(z.number()).length(2).optional(), to: z.array(z.number()).length(2).optional(), realLength: z.string().optional().describe('such as 20\'-0" or 6.1 m') },
  async ({ sheet, noteIndex, feetPerPoint, from, to, realLength }) => {
    const sh = sheetOf(sheet); let sc;
    if (from && to && realLength) {
      const ft = C.parseLength(realLength), d = Math.hypot(to[0] - from[0], to[1] - from[1]);
      if (!ft || d < 2) throw new Error('Could not use that calibration: the length must read like 12\'-6" and the points must be apart.');
      sc = { upp: ft / d, text: 'calibrated, ' + C.formatFeetInches(ft) + ' reference', source: 'calibrated' };
    } else if (feetPerPoint) sc = { upp: feetPerPoint, text: round(1 / feetPerPoint, 3) + ' points per foot', source: 'preset' };
    else {
      const o = sh.scales.options[noteIndex || 0];
      if (!o) throw new Error('Sheet ' + sheet + ' has no scale note' + (noteIndex ? ' ' + noteIndex : '') + '. Calibrate from a printed dimension instead.');
      sc = { upp: o.upp, text: o.text, source: 'note', checked: o.kind === 'checked' };
    }
    const typed = sh.scales.options.some((o) => o.kind !== 'checked' && Math.abs(o.upp / sc.upp - 1) < 0.005);   // the note's own figure, typed
    const fits = (sc.source === 'note' || typed) && !sc.checked && sh.scales.check, off = fits && fits.agrees === false && Math.abs(fits.upp / sc.upp - 1) > 0.03, agreed = sc.checked || (fits && fits.agrees); delete sc.checked;
    metaOf(sh).scale = Object.assign(sc, { confirmed: true });
    return text({ sheet, scale: sc.text, feetPerPoint: round(sc.upp, 6), checked_against: agreed ? sh.scales.check.says : undefined, warning: off ? 'This note does not fit ' + fits.says + '. ' + checkWords(sh) + '. By that measure the scale is ' + round(fits.upp, 6) + ' feet per point: set that with feetPerPoint, unless the view you are measuring is drawn at another scale.' : agreed ? undefined : sc.source === 'note' ? 'A scale note is wrong if the set was printed at reduced size. Check one printed dimension with measure_distance.' : undefined });
  });

tool(server, 'measure_distance', 'Straight-line distance between two points at the sheet\'s scale. Use it to check a printed dimension.',
  { sheet: z.number().int(), from: z.array(z.number()).length(2), to: z.array(z.number()).length(2) }, async ({ sheet, from, to }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), ft = Math.hypot(to[0] - from[0], to[1] - from[1]) * upp;
    return text({ feet: round(ft, 3), reads: C.formatFeetInches(ft) });
  });

tool(server, 'measure_room', 'Outline the closed space around a point by following the drawing\'s own lines, and record its area as a pending measurement. boundary "face" stops at the inside of the lines (rooms with wall thickness); "centre" goes to the middle of the lines (zones, slabs, centreline areas). Refuses when the space is open, hollow or tiny.',
  { sheet: z.number().int(), x: z.number(), y: z.number(), item: z.string().optional(), boundary: z.enum(['face', 'centre']).optional(), part_openings: z.boolean().optional().describe('Default true: rooms joined through a doorway with no door drawn are outlined one at a time, going by the walls and by room numbers. false takes the whole joined space.'), max_door_ft: z.number().min(2).max(12).optional().describe('Widest doorway to part at, in feet. Default 3.5. Wider openings are still parted when room numbers on the plan tell the rooms apart.'), max_wall_ft: z.number().min(0.5).max(6).optional().describe('Deepest gap that still counts as a doorway through a wall, in feet. Default 1.5.'), deduct: z.boolean().optional().describe('Record the outline as a cut-out of the item instead of an area: a shaft, a stair, a column bay'), sensitivity: z.number().min(0).max(1).optional().describe('How readily the fill crosses light line work: 0 strict (grey lines and hatch bound the room), 0.5 as drawn (default), 1 loose (only dark lines bound it). Raise it when the outline stops short at hatching inside the room'), layers: LAYERS_ARG },
  async ({ sheet, x, y, item, boundary, part_openings, max_door_ft, max_wall_ft, sensitivity, deduct, layers }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), got = await inkFor(sh, sensitivity, layers), m = got.m;
    // one click, then parted again where room numbers show the outline still holds more than one room (C.roomAtPoint)
    const lettering = sh.texts.map((t) => ({ x0: t.x * m.s, y0: (t.y - (t.h || 0)) * m.s, x1: (t.x + (t.w || 0)) * m.s, y1: t.y * m.s }));
    const tryAt = (ink) => C.roomAtSpot(ink, m.W, m.H, Math.round(x * m.s), Math.round(y * m.s), { pxPerFt: m.s / upp, lum: m.lum, boundary: boundary || 'face', part: part_openings, doorFt: max_door_ft, wallFt: max_wall_ft,
      numbersIn: (poly) => C.roomNumbersIn(sh.texts, poly.map((p) => [p[0] / m.s, p[1] / m.s])) }, { texts: lettering, hairPx: Math.floor(0.8 * m.s) + 1 });
    let r = tryAt(got.ink), usedSens = sensitivity;
    // walls drawn light (grey poche) do not bound a room at the usual setting, and it reads as open: when the caller left
    // the sensitivity to the tool, try again counting lighter line work
    if (!r.ok && r.reason === 'open' && sensitivity === undefined && !got.note) for (const sv of [0.2, 0]) { const again = tryAt(layers ? (await inkFor(sh, sv, layers)).ink : inkAt(m, sv)); if (again.ok) { r = again; usedSens = sv; break; } }
    if (!r.ok) throw new Error({ ink: 'That point is on a line. Pick a point in the open floor of the room.', open: 'That space is open to the rest of the sheet, so there is no outline to follow. Use measure_polygon.', tiny: 'That point is boxed in by lines closer together than a room (hatch or a symbol).', hollow: 'That point is in the space around other rooms. Pick a point inside one room.' }[r.reason]);
    const pts = r.poly.map((p) => [round(p[0] / m.s, 2), round(p[1] / m.s, 2)]);
    const sp = addShape(sh, itemFor(item, 'area'), deduct ? 'deduct' : 'area', pts, r.method === 'sealed' ? 'outline with an opening closed' : r.method === 'parted' ? 'outline, parted from the next room at an opening with no door' : r.method === 'fill' ? 'outline of a filled area' : 'outline');
    if (usedSens !== sensitivity) sp.origin.method += ', following walls drawn light';
    if (r.via) sp.origin.method += r.via === 'tag' ? ', clicked in the room\'s tag' : r.via === 'hatch' ? ', floor hatch looked through' : ', clicked in the room\'s tag, floor hatch looked through';
    return text({ id: sp.id, areaSF: round(C.polyArea(pts) * upp * upp), perimeterLF: round(C.pathLength(pts, true) * upp), corners: pts.length, polygon: pts, sensitivity: usedSens == null ? undefined : usedSens, walls_drawn_light: usedSens !== sensitivity ? 'The space read as open at the usual setting, so lighter line work was counted as walls (sensitivity ' + usedSens + ').' : undefined, found_by: r.via === 'tag' ? 'The point was inside the room\'s tag box; the box was looked through.' : r.via === 'hatch' ? 'The floor is hatched; thin lines were looked through.' : r.via ? 'The point was inside the room\'s tag box and the floor is hatched; both were looked through.' : undefined, sheet_note: usedSens === sensitivity && sensitivity === undefined && inkShares(m).drawnLight ? 'Much of this sheet is drawn in grey. If the outline stops short of the walls or takes in too little, call again with sensitivity 0.2.' : undefined, parted_at_an_opening: r.method === 'parted' ? true : undefined, opening_up_to_ft: r.wideFt || undefined, layers_note: got.note, status: 'pending review' });
  });

tool(server, 'measure_polygon', 'Record an area from corner points you supply. Supplying points does not prove they match the drawing: render the sheet and check.',
  { sheet: z.number().int(), points: z.array(z.array(z.number()).length(2)).min(3), item: z.string().optional(), deduct: z.boolean().optional() }, async ({ sheet, points, item, deduct }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), sp = addShape(sh, itemFor(item, 'area'), deduct ? 'deduct' : 'area', points, 'points supplied');
    return text({ id: sp.id, areaSF: round(C.polyArea(points) * upp * upp), perimeterLF: round(C.pathLength(points, true) * upp), status: 'pending review' });
  });

tool(server, 'measure_path', 'Record a length along points you supply (closed: true measures the loop).',
  { sheet: z.number().int(), points: z.array(z.array(z.number()).length(2)).min(2), item: z.string().optional(), closed: z.boolean().optional(), size: z.string().max(20).optional().describe('The run\'s size as the drawing letters it: 3/4, 1-1/2, 24x12, 16 round'), system: z.string().max(12).optional().describe('The system the run belongs to, as lettered: CW, HW, SA'), rise_ft: z.number().min(0).max(500).optional().describe('This run\'s own leg up, added to its plan length, in place of its item\'s'), drop_ft: z.number().min(0).max(500).optional() }, async ({ sheet, points, item, closed, rise_ft, drop_ft, size, system }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), c = itemFor(item, 'linear'), extra = Object.assign(closed ? { closed: true } : {}, rise_ft !== undefined ? { rise: rise_ft } : {}, drop_ft !== undefined ? { drop: drop_ft } : {});
    if (size !== undefined && size.trim()) { const rs = C.runSize(size); if (!rs) throw new Error('"' + size + '" does not read as a size. Give it as the drawing letters it: 3/4, 1-1/2, 24x12 or 16 round.'); extra.size = rs.label.replace(/"/g, ''); } if (system !== undefined && system.trim()) extra.system = system.trim().toUpperCase().slice(0, 12);
    const sp = addShape(sh, c, 'linear', points, 'points supplied', extra), plan = C.pathLength(points, !!closed) * upp, legs = C.runVertical(sp, Math.max(0, c.rise || 0) + Math.max(0, c.drop || 0));
    return text({ id: sp.id, lengthLF: round(plan + legs), plan_lf: legs ? round(plan) : undefined, rise_and_drop_lf: legs ? round(legs) : undefined, size: sp.size ? C.runSize(sp.size).label : undefined, system: sp.system, elbows: C.runElbows(points, !!closed) || undefined, status: 'pending review' });
  });

tool(server, 'trace_wall', 'Follow the straight line under a point and record its length as a pending measurement. The run stops where the line stops and at the centre of a line it dies into.',
  { sheet: z.number().int(), x: z.number(), y: z.number(), item: z.string().optional() }, async ({ sheet, x, y, item }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), m = await mask(sh), r = C.traceRun(m.ink, m.W, m.H, Math.round(x * m.s), Math.round(y * m.s));
    if (!r) throw new Error('No line under that point.');
    const pts = [[round(r.a[0] / m.s, 2), round(r.a[1] / m.s, 2)], [round(r.b[0] / m.s, 2), round(r.b[1] / m.s, 2)]];
    const sp = addShape(sh, itemFor(item, 'linear'), 'linear', pts, 'wall trace');
    return text({ id: sp.id, lengthLF: round(C.pathLength(pts, false) * upp), from: pts[0], to: pts[1], status: 'pending review' });
  });

tool(server, 'count_symbol', 'Find every copy of the symbol inside a tight box, at any angle or mirrored, and record each as a pending count. From the drawing\'s own lines where it has them: a copy with a wire through it or with edges drawn in pieces is still found; a look-alike (strokes missing, more linework inside, another pen, a fill, other lettering) is held back with the reason, not counted. A box that holds only a letter or two counts that letter where it stands alone. Pass exclude boxes for a legend on the same sheet, or legend: true when the example itself sits on a legend sheet.',
  { sheet: z.number().int(), box: z.array(z.number()).length(4).describe('[x0, y0, x1, y1] in points around ONE symbol'), item: z.string().optional(), exclude: z.array(z.array(z.number()).length(4)).optional().describe('Boxes in points to leave out, such as the legend or the title block'),
    rotations: z.boolean().optional().describe('Default true: also match the symbol turned. false: only as drawn'), any_angle: z.boolean().optional().describe('lines: default true, a copy at any angle. false: quarter turns only'), mirror: z.boolean().optional().describe('Default true: also match its mirror image'),
    apply: z.boolean().optional().describe('Default true. false counts and reports without recording anything'), count_example: z.boolean().optional().describe('Default true: the symbol you boxed is one of the count. false leaves it out (when the example sits in a legend)'),
    match: z.enum(['picture', 'lines', 'auto']).optional().describe('Left out or auto: the symbol\'s own drawn lines where the sheet has them (a copy with strokes missing, or with more linework inside it, is held back, not counted), else how it looks. lines: the drawn lines only, refusing a sheet or box without them. picture: how the symbol looks only, which works on scans'),
    tolerance_pt: z.number().positive().max(10).optional().describe('lines: how far a line end may be from where the symbol has it, in points. Default 1'), variant_guard: z.boolean().optional().describe('lines: a copy drawn with over 15 % more linework inside it than the symbol has is held back as a likely different symbol. false counts it'),
    scope: z.enum(['sheet', 'set']).optional().describe('lines: set looks on every plan sheet in the set, not only this one. A sheet at another scale is searched at the size the symbol has there'),
    legend: z.boolean().optional().describe('lines: the example is boxed on a legend or reference sheet. That whole sheet is left out, the example is not counted, and every other plan sheet is searched'),
    pen_guard: z.boolean().optional().describe('lines: a copy in lighter or darker ink (a pale screen, a grey pen), or filled where the example is not, is held back. false counts it'),
    hold_other_weight: z.boolean().optional().describe('lines: also hold back a copy drawn in a pen half again heavier or lighter. Default false: it is counted, with its weight noted') }, async ({ sheet, box, item, exclude, rotations, any_angle, mirror, apply, count_example, match, tolerance_pt, variant_guard, scope, legend, pen_guard, hold_other_weight }) => {
    if (legend) { scope = 'set'; count_example = false; }
    const sh = sheetOf(sheet), bb = [Math.min(box[0], box[2]), Math.min(box[1], box[3]), Math.max(box[0], box[2]), Math.max(box[1], box[3])];
    // The drawing's own strokes first (src/vector.js): each copy scored by how much of the mark's linework is drawn there.
    // Asked for by match "lines"; tried first under "auto" and when match is left out; skipped by match "picture".
    if (match !== 'picture') {
      const V = LINEWORK.V, g = sh.kind === 'stitch' ? null : await LINEWORK.linesOf(sh), seedTexts = g ? await LINEWORK.centredTexts(sh) : [], fp = g ? V.fingerprint(g, bb, { tol: tolerance_pt || 1, texts: seedTexts }) : null;
      // a box that holds one short word and next to no linework: the symbol is that letter
      const letter = g && !(fp && fp.n >= 3) ? V.sweepText(seedTexts, bb, { exclude: (exclude || []).map((b) => [Math.min(b[0], b[2]), Math.min(b[1], b[3]), Math.max(b[0], b[2]), Math.max(b[1], b[3])]) }) : null;
      if (letter) {
        const cond = apply === false ? null : itemFor(item, 'count'), sz = round(Math.max(letter.h * 1.5, 6), 2), out = { matched_by: 'letter', from: 'text', letter: letter.word, count: 0, matches: [], left_out: [], by_sheet: [] };
        const pool = scope === 'set' ? state.sheets.filter((x) => x === sh || CTX.roleOf(x).countable) : [sh];
        for (const x of pool) {
          if (x === sh && legend) { out.left_out.push({ sheet: x.n, why: 'reference only: the example was boxed here as a legend, so this whole sheet is left out' }); continue; }
          const ua = uppOf(sh.id), ub = uppOf(x.id), found = x === sh ? letter : (x.kind === 'stitch' ? null : V.sweepText(await LINEWORK.centredTexts(x), null, { word: letter.word, h: letter.h * (ua && ub ? ua / ub : 1) }));
          if (!found) { out.left_out.push({ sheet: x.n, why: 'no text to read on this sheet' }); continue; }
          const list = (x === sh && count_example !== false ? [Object.assign({ example: true }, letter.seed)] : []).concat(found.matches); let n = 0;
          list.forEach((mt) => { const at = [round(mt.x, 1), round(mt.y, 1)]; if (cond && state.project.shapes.some((q) => q.sheetId === x.id && q.condId === cond.id && q.kind === 'count' && q.pts.some((p) => Math.hypot(p[0] - at[0], p[1] - at[1]) <= letter.h))) { out.already_counted = { copies: ((out.already_counted || {}).copies || 0) + 1, why: 'this item already has a count at these places, so they were not added again' }; return; }
            if (cond) addShape(x, cond, 'count', [at], 'the letter ' + letter.word + ', from the sheet\'s text', { sz }); out.matches.push({ sheet: x.n, at, example: mt.example || undefined }); n++; });
          out.by_sheet.push({ sheet: x.n, count: n });
        }
        out.count = out.matches.length; out.note = letter.note; out.status = cond ? 'pending review' : 'counted only: nothing was recorded';
        return text(out);
      }
      if (match === 'lines' && !(fp && fp.n >= 3)) throw new Error(!g ? 'This sheet has no linework to read (a scan, a stitched sheet, or too few drawn lines). Use match "picture".' : 'Fewer than three drawn lines lie wholly inside that box. Box one whole symbol tightly, or use match "picture".');
      if (fp && fp.n >= 3) {
        const ex = (exclude || []).map((b) => [Math.min(b[0], b[2]), Math.min(b[1], b[3]), Math.max(b[0], b[2]), Math.max(b[1], b[3])]);
        const opt = { tol: tolerance_pt || 1, rotations: rotations !== false, anyAngle: any_angle !== false, mirror: mirror !== false, extraMax: variant_guard === false ? 1e9 : undefined, pen: pen_guard !== false, penWeight: !!hold_other_weight };
        const pool = scope === 'set' ? state.sheets.filter((x) => x === sh || CTX.roleOf(x).countable) : [sh], skipped = scope === 'set' ? state.sheets.filter((x) => pool.indexOf(x) < 0).map((x) => x.n) : [];
        const runs = []; let guard = null, anything = false;
        for (const x of pool) {
          if (x === sh && legend) { runs.push({ x, note: 'reference only: the example was boxed here as a legend, so this whole sheet is left out' }); continue; }
          if (x === sh && scope === 'set' && !CTX.roleOf(sh).countable) { runs.push({ x, note: 'the sheet the symbol was boxed on is not a plan, so nothing was counted on it' }); continue; }
          const gx = x === sh ? g : x.kind === 'stitch' ? null : await LINEWORK.linesOf(x); if (!gx) { runs.push({ x, note: 'no linework to read on this sheet' }); continue; }
          const ua = uppOf(sh.id), ub = uppOf(x.id), sw = V.sweep(fp, gx, Object.assign({ texts: x === sh ? seedTexts : await LINEWORK.centredTexts(x) }, opt, x === sh ? { seedAt: [fp.cx, fp.cy], exclude: ex } : { scale: ua && ub ? ub / ua : 1 }));
          if (x !== sh && ua && ub && Math.abs(ub / ua - 1) > 0.02) sw.otherScale = true;
          if (sw.guard) guard = guard || sw.guard; if (sw.matches.length || sw.withheld.length) anything = true; runs.push({ x, sw });
        }
        if (guard) throw new Error(guard);
        if (anything || match === 'lines') {
          const cond = apply === false ? null : itemFor(item, 'count'), sz = round(Math.max(fp.w, fp.h, 4) * 1.5, 2), out = { matched_by: 'line work', from: 'linework', symbol_lines: fp.n, example_lettered: fp.words && fp.words.length ? fp.words.join(' ') : undefined, example_numbered: fp.tagText ? { text: fp.tagText, why: 'a number of three digits or more, or letters followed by a number, is this one\'s own name, not part of the symbol: frames named otherwise are counted too' } : undefined, example_cropped: fp.cropped ? { lines_left_out: fp.cropped.segments, why: 'they belong to a line that runs through the box from outside, or lie behind the symbol in another pen' } : undefined, count: 0, matches: [], heldBack: [], left_out: [], by_sheet: [] };
          let already = 0, letteredN = 0; const letteredWords = [];
          const near = (x, at) => cond && state.project.shapes.some((q) => q.sheetId === x.id && q.condId === cond.id && q.kind === 'count' && q.pts.some((p) => Math.hypot(p[0] - at[0], p[1] - at[1]) <= Math.max(2, 0.5 * Math.min(fp.w, fp.h))));
          runs.forEach(({ x, sw, note }) => {
            if (!sw) { out.left_out.push({ sheet: x.n, why: note }); return; }
            const list = (x === sh && count_example !== false ? [{ x: fp.cx, y: fp.cy, score: 1, example: true }] : []).concat(sw.matches); let n = 0;
            if (x === sh && count_example === false) out.left_out.push({ sheet: x.n, at: [round(fp.cx, 1), round(fp.cy, 1)], why: 'the example itself' });
            if (sw.excluded) out.left_out.push({ sheet: x.n, copies: sw.excluded, why: 'inside an exclude box' });
            if (sw.lettered && sw.lettered.count) { letteredN += sw.lettered.count; sw.lettered.words.forEach((w) => { if (letteredWords.indexOf(w) < 0) letteredWords.push(w); }); }
            list.forEach((mt) => { const at = [round(mt.x, 1), round(mt.y, 1)]; if (near(x, at)) { already++; return; } if (cond) addShape(x, cond, 'count', [at], 'symbol match ' + Math.round(mt.score * 100) + '%, from linework', { sz }); out.matches.push({ sheet: x.n, at, score: round(mt.score, 2), turned: mt.rot || undefined, mirrored: mt.mirror || undefined, pen: mt.weight || undefined, lettered: mt.lettered || undefined, extra: mt.extra > 0.05 ? mt.extra : undefined, example: mt.example || undefined }); n++; });
            // the look-alikes are kept with the project the way the app keeps them: marked on the sheet, listed in Review, in no total
            if (cond) { const meta = metaOf(x); meta.held = (meta.held || []).filter((q) => q.condId !== cond.id); sw.withheld.forEach((w) => meta.held.push({ x: round(w.x, 2), y: round(w.y, 2), sz, score: round(w.score, 2), condId: cond.id, why: w.reason })); if (!meta.held.length) delete meta.held; }
            sw.withheld.forEach((w) => out.heldBack.push({ sheet: x.n, at: [round(w.x, 1), round(w.y, 1)], score: round(w.score, 2), hold: w.hold, reason: w.reason }));
            out.by_sheet.push({ sheet: x.n, count: n, held: sw.withheld.length || undefined, more_near_misses_not_listed: sw.heldMore || undefined, at_another_scale: sw.otherScale ? 'searched at the size the symbol has at this sheet\'s scale: check one before keeping these' : undefined, searched_in_full: sw.complete === false ? false : undefined });
          });
          out.count = out.matches.length; out.withheld = out.heldBack; if (already) out.already_counted = { copies: already, why: 'this item already has a count at these places, so they were not added again' }; if (letteredN) out.lettered_otherwise = { copies: letteredN, lettered: letteredWords, why: 'the same frame with other letters is a different item: not counted' }; out.leftOutByExclude = runs.reduce((t, q) => t + ((q.sw && q.sw.excluded) || 0), 0) || undefined; out.status = cond ? 'pending review' : 'counted only: nothing was recorded'; if (skipped.length) out.sheets_not_searched = { sheets: skipped, why: 'not plan sheets' };
          if (out.heldBack.length) out.note = 'Held back, not counted: look at each (render_sheet at its point) and place it with place_count if it belongs.';
          return text(out);
        }
      }
    }
    const m = await mask(sh);
    const r = C.findSymbolAuto(m.ink, m.lum, m.W, m.H, { x: Math.min(box[0], box[2]) * m.s, y: Math.min(box[1], box[3]) * m.s, w: Math.abs(box[2] - box[0]) * m.s, h: Math.abs(box[3] - box[1]) * m.s }, { rotations: rotations !== false, mirror: mirror !== false }, m.cache);
    if (r.error) throw new Error({ empty: 'That box has no linework in it.', large: 'That box is too large to be one symbol.', plain: 'That box holds a bare line or a solid fill, which would match everywhere.' }[r.error]);
    const cond = apply === false ? null : itemFor(item, 'count'), isExample = (mt) => count_example === false && inAny([bb], mt.x / m.s, mt.y / m.s);
    const pts = r.matches.filter((mt) => !inAny(exclude, mt.x / m.s, mt.y / m.s) && !isExample(mt)).map((mt) => { const p = [round(mt.x / m.s, 1), round(mt.y / m.s, 1)]; if (cond) addShape(sh, cond, 'count', [p], 'symbol match ' + Math.round(mt.score * 100) + '%'); return { at: p, score: round(mt.score, 2) }; });
    return text({ matched_by: 'picture', count: pts.length, matches: pts, status: cond ? 'pending review' : 'counted only: nothing was recorded', example_counted: count_example === false ? false : undefined, from: 'picture', note: match !== 'picture' ? 'The sheet\'s own lines did not settle it (a scan, a symbol drawn as an image, or no copy found on the lines), so it was matched by how it looks.' : undefined });
  });

tool(server, 'detect_rooms', 'Outline every labelled room on a sheet in one pass and record each as a pending area named by its label. When the sheet has a room finish schedule, rooms are taken from it and can be sorted into items by one of its columns (group_by, such as FLOOR FINISH). Reports what it could not do: rooms not outlined and why, schedule rows with no label on the sheet, rooms open to each other. Nothing is guessed.',
  { sheet: z.number().int(), group_by: z.string().optional().describe('Title of a schedule column to sort areas by; left out, all rooms go to one item. The schedule is the sheet\'s own or, when it has none, the room finish schedule elsewhere in the set that lists this sheet\'s rooms'), item: z.string().optional(), boundary: z.enum(['face', 'centre']).optional(), exclude: z.array(z.array(z.number()).length(4)).optional(), sensitivity: z.number().min(0).max(1).optional().describe('As in measure_room: 0 strict, 0.5 as drawn, 1 loose'), min_area_sf: z.number().min(1).max(500).optional().describe('Closed spaces smaller than this are left out as cavities, not rooms. Default 12'), layers: LAYERS_ARG,
    from: z.enum(['lines', 'picture']).optional().describe('lines: only the drawing\'s own lines. picture: only the picture-based fill. Left out, each label is tried on the lines first and the picture is the fallback'),
    assign_from_schedule: z.boolean().optional().describe('Put each room under the floor finish its own row of the room finish schedule gives, wherever in the set the schedule is. A room the schedule cannot answer for (no row, no floor finish in its row, or two finishes in one cell) is not recorded: it comes back under unresolved with the reason. Not together with item or group_by') },
  async ({ sheet, group_by, item, boundary, exclude, sensitivity, min_area_sf, layers, assign_from_schedule, from }) => {
    if (assign_from_schedule && (item || group_by)) throw new Error('assign_from_schedule sorts each room by its own schedule row: leave item and group_by out.');
    const sh = sheetOf(sheet), upp = needScale(sh), got = await inkFor(sh, sensitivity, layers), m = got.m, ppf = m.s / upp;
    // every room finish schedule in the set, for assign_from_schedule: its rows by room number and name, and its floor column
    const rules = await rulesOfSet();
    const books = !assign_from_schedule ? [] : state.sheets.map((x) => { const fin = C.findFinishSchedule(x.texts, x.lines, rules.get(x)); if (!fin || !C.isRoomSchedule(fin.rows)) return null; const cols = C.scheduleRoomColumns(fin.rows), head = fin.rows[0].map((v) => String(v || '').trim().toUpperCase());
      let fl = head.findIndex((v) => /^FLOOR(ING)?( FINISH| MATERIAL| COVERING)?$/.test(v)); if (fl < 0) fl = head.findIndex((v) => /FLOOR/.test(v) && !/BASE/.test(v)); return { sh: x, fin, cols, fl }; }).filter(Boolean);
    if (assign_from_schedule && !books.length) throw new Error('No room finish schedule in the set. Open the sheet that carries it together with the plans (open_plans with add), then call again.');
    const floorOf = (no, name) => { for (const b of books) { const up = (v) => String(v || '').trim().toUpperCase(), ri = b.fin.rows.findIndex((r, k) => k > 0 && ((no && up(r[b.cols.no]) === up(no)) || (!no && name && up(r[b.cols.name]) === up(name))));
      if (ri < 0) continue; if (b.fl < 0) return { why: 'the schedule (' + b.fin.title + ') has no floor finish column' };
      const v = String(b.fin.rows[ri][b.fl] || '').trim(); if (!v || /^(-+|N\/?A|NONE|TBD|T\.B\.D\.?)$/i.test(v)) return { why: 'its schedule row gives no floor finish' };
      if (/[\/,&+]| AND /i.test(v)) return { why: 'its schedule row gives more than one floor finish (' + v + ')' };
      return { value: v, cite: { from: 'schedule', source: b.fin.title || 'room schedule', sheetId: b.sh.id, row: ri, column: String(b.fin.rows[0][b.fl]).trim(), room: (no || name) } }; }
      return { why: 'no schedule row for it' }; };
    // the sheet's own room finish schedule; asked to sort by a column, failing that the set's (schedules are often on a sheet of their own)
    let sched = C.findFinishSchedule(sh.texts, sh.lines, rules.get(sh)), schedSheet = sh; if (sched && !C.isRoomSchedule(sched.rows)) sched = null;
    if (!sched && group_by) { const onSheet = {}; C.groupLinesPos(sh.texts, 1.6).forEach((l) => { onSheet[l.text.trim().toUpperCase()] = 1; }); let best = 0;
      for (const x of state.sheets) { if (x === sh) continue; const f = C.findFinishSchedule(x.texts, x.lines, rules.get(x)); if (!f || !C.isRoomSchedule(f.rows)) continue; const cc = C.scheduleRoomColumns(f.rows), hits = f.rows.slice(1).filter((r) => onSheet[String(r[cc.no] || '').trim().toUpperCase()]).length; if (hits >= 2 && hits > best) { best = hits; sched = f; schedSheet = x; } } }
    const rows = sched ? sched.rows : null;
    const ex = (exclude || []).map((b) => [Math.min(b[0], b[2]), Math.min(b[1], b[3]), Math.max(b[0], b[2]), Math.max(b[1], b[3])]); if (sched && schedSheet === sh) ex.push(sched.box);
    const found = C.findRoomTags(C.groupLinesPos(sh.texts, 1.6), { schedule: rows, exclude: ex });
    // with no schedule to go by, the sheet's own convention comes first: a room number in a box with its name over it
    // names every room whatever it is called, where the list of room words knows OFFICE but not BUNK #1 or DISPATCH
    let labelsFrom = null;
    if (!rows) { const boxed = (await LINEWORK.boxedTags(sh)).filter((u) => !ex.some((b) => u.cx >= b[0] && u.cx <= b[2] && u.cy >= b[1] && u.cy <= b[3])); if (boxed.length >= 5) { found.tags = boxed; labelsFrom = 'room numbers in boxes on the plan'; } }
    // rooms tagged on this sheet that the schedule does not list are outlined too, under their own item (the sheet graph finds them)
    if (rows && sh.kind !== 'stitch') {
      let unscheduled = []; try { unscheduled = await LINEWORK.G.unscheduledOn(await LINEWORK.graphSheets(), sh.id); } catch (e) { unscheduled = []; }
      unscheduled.filter((u) => !ex.some((b) => u.cx >= b[0] && u.cx <= b[2] && u.cy >= b[1] && u.cy <= b[3]) && !found.tags.some((t) => Math.abs(t.cx - u.cx) < 3 * u.h && Math.abs(t.cy - u.cy) < 3 * u.h)).forEach((u) => { u.unscheduled = true; found.tags.push(u); });
    }
    let col = -1;
    if (group_by) { if (!rows) throw new Error('No room finish schedule was found on this sheet or elsewhere in the set to sort by. Leave group_by out.'); col = rows[0].findIndex((h) => String(h).trim().toUpperCase() === group_by.trim().toUpperCase()); if (col < 0) throw new Error('The schedule has no column titled ' + group_by + '. Its columns are: ' + rows[0].filter(Boolean).join(', ')); }
    const px = found.tags.map((t) => ({ cx: t.cx * m.s, cy: t.cy * m.s, x0: t.x0 * m.s, y0: t.y0 * m.s, x1: t.x1 * m.s, y1: t.y1 * m.s, h: t.h * m.s, name: (t.no + ' ' + t.name).trim() }));
    // walls drawn light: when the caller left the sensitivity to the tool, try a few labelled rooms at each setting and
    // keep the first at which most of them close
    let lightAt = null;
    if (sensitivity === undefined && !layers && px.length) {
      const sample = px.filter((_, i) => i % Math.max(1, Math.floor(px.length / 10)) === 0).slice(0, 10), closes = (sv) => sample.filter((t) => C.roomAtPoint(inkAt(m, sv), m.W, m.H, Math.round(t.cx), Math.round(t.y1 + 1.5 * t.h + 2), { pxPerFt: ppf, lum: m.lum, boundary: boundary || 'face' }).ok).length;
      const base = closes(0.5); if (base < sample.length * 0.6) { let best = [base, 0.5]; for (const sv of [0.2, 0]) { const n = closes(sv); if (n > best[0]) best = [n, sv]; if (n >= sample.length * 0.6) break; } if (best[1] !== 0.5) { lightAt = best[1]; got.ink = inkAt(m, lightAt); } }
    }
    const ink = new Uint8Array(got.ink);                         // a label is lettering, not a wall
    px.forEach((t) => { for (let y = Math.max(0, Math.floor(t.y0) - 1); y <= Math.min(m.H - 1, Math.ceil(t.y1) + 1); y++) ink.fill(0, y * m.W + Math.max(0, Math.floor(t.x0) - 1), y * m.W + Math.min(m.W - 1, Math.ceil(t.x1) + 1) + 1); });
    const dist = C.chamfer(ink, m.W, m.H, 3 * (Math.ceil(7 * ppf * 0.54) + 1) + 12), why = { ink: 'no clear floor beside the label', open: 'open to the rest of the sheet', hollow: 'label sits in the space around other rooms', tiny: 'boxed in by hatch or linework', elsewhere: 'nearest closed space does not contain the label' };
    const views = C.scaleViews(sh.lines || []);
    const out = { rooms_from: rows ? sched.title : labelsFrom || 'room names on the plan', schedule_on_sheet: rows && schedSheet !== sh ? schedSheet.n : undefined, schedule_read_from: rows ? (sched.ruled ? 'its drawn rules' : 'the spacing of its text') : undefined, schedule_columns: rows ? rows[0].filter(Boolean) : undefined, labels: found.tags.length, rooms: [], not_outlined: [], open_to_each_other: [], in_schedule_but_not_labelled: found.missing.map((x) => (x.no + ' ' + x.name).trim()), layers_note: got.note, walls_drawn_light: lightAt !== null ? 'Few rooms closed at the usual setting, so lighter line work was counted as walls (sensitivity ' + lightAt + ').' : undefined, status: 'pending review' };
    const made = [];
    // the drawing's own lines first, label by label (src/vector.js); a label the lines cannot settle goes to the picture-based
    // fill. Not when the caller asked for the middle of the line or gave the picture's own controls (sensitivity, layers).
    const prep = boundary === 'centre' || from === 'picture' || sensitivity !== undefined || layers || sh.kind === 'stitch' ? null : await LINEWORK.vecOf(sh), V = LINEWORK.V;
    // views drawn at another scale on this sheet: their lines are prepared at their own scale, once each
    const sheetUpp = upp, sheetPrep = prep, viewPreps = new Map();
    if (sheetPrep && state.project.viewScales !== false) for (const t of found.tags) { const o = C.otherScaleAt(views, t.cx, t.cy, sheetUpp); if (o && !viewPreps.has(o.upp)) viewPreps.set(o.upp, await LINEWORK.vecOf(sh, o.upp)); }
    // a number confirmed only by the room numbering: the room it runs on from has to be the one through the wall
    if (prep) found.tags.forEach((t, i) => {
      if (!t.bare || !t.runFrom) return;
      const nd = V.nextDoor(prep, found.tags, i, 1 / upp); if (!nd) return;
      if (nd.shared >= 2) t.confirm = 'it runs on from room ' + t.runFrom + ' next door';
      else { t.confirm = ''; t.unrun = 'it is numbered after room ' + t.runFrom + ', which is not the room next to it'; }
    });
    const pics = new Map(), picOf = (k) => { if (!pics.has(k)) pics.set(k, C.roomFromTag(ink, m.W, m.H, px[k], { pxPerFt: ppf, lum: m.lum, boundary: boundary || 'face', dist, minAreaFt2: min_area_sf || 12, others: px.filter((_, q) => q !== k) })); return pics.get(k); };
    found.tags.forEach((t, i) => {
      const other = state.project.viewScales === false ? null : C.otherScaleAt(views, t.cx, t.cy, sheetUpp);
      // a label in a view drawn at another scale: its room is read from the lines prepared at that scale and measured at it
      const upp = other ? other.upp : sheetUpp, prep = other ? viewPreps.get(other.upp) || null : sheetPrep;
      let vr = prep ? V.roomForTag(prep, t, found.tags.filter((_, k) => k !== i)) : null, r = {};
      // why the lines did not settle a room, kept with it when the picture answers instead
      let linesSaid = !prep ? undefined : !vr ? 'no outline' : vr.status !== 'ok' ? (vr.reason || vr.status) : vr.area * upp * upp < (min_area_sf || 12) ? 'the outline round the label is smaller than a room' : V.thickWalls(prep, vr.ring, upp) ? 'the walls are single thick strokes, so the wall face was taken from the picture' : undefined;
      // the lines put this label and others in one space: the picture's parting of it counts only if its rooms add up to most of that space
      if (vr && vr.status === 'shared' && vr.area && !t.bare && from !== 'lines' && !other) {
        const group = [i].concat(vr.holds.map((o) => found.tags.indexOf(o)).filter((k) => k >= 0));
        if (!V.partedInto(vr.area, group.map((k) => { const q = picOf(k); return q.ok && !q.holds ? C.polyArea(q.poly) / (m.s * m.s) : 0; }))) {
          const set = group.map((k) => px[k].name).sort().join(', '); if (!out.open_to_each_other.includes(set)) out.open_to_each_other.push(set); return;
        }
      }
      if (vr && linesSaid) vr = null;
      // in a view at another scale only that view's own lines are trusted: the picture is read at the sheet's scale
      if (other && !vr) { out.not_outlined.push({ room: px[i].name, why: 'it is in a view drawn at ' + other.note + ', and that view\'s lines do not close a room round the label' + (linesSaid ? ' (' + linesSaid + ')' : '') }); return; }
      if (other) (out.in_a_view_at_another_scale = out.in_a_view_at_another_scale || []).push({ room: px[i].name, view_scale: other.note, measured_at_that_scale: true });
      // a number with no name is a room only on proof from the lines: alone in a closed room, out in its open floor,
      // not in a mark of its own and not beside a door swing. With no linework to ask, it is left out.
      if (t.bare && (!vr || !V.labelEvidence(prep, [t.x0, t.y0, t.x1, t.y1], vr.ring).roomLike)) return;
      if (!vr) {
        if (from === 'lines') { out.not_outlined.push({ room: px[i].name, why: 'the drawing\'s own lines do not close a room around the label' }); return; }
        r = picOf(i);
        if (!r.ok) { out.not_outlined.push({ room: px[i].name, why: why[r.reason] || r.reason }); return; }
        if (r.holds) { const set = [px[i].name].concat(r.holds.map((o) => o.name)).sort().join(', '); if (!out.open_to_each_other.includes(set)) out.open_to_each_other.push(set); return; }
      }
      const how = vr ? ', from linework' + V.roomWords(vr) : '', lw = vr ? V.roomRecord([t.cx, t.cy], vr) : undefined;
      const pts = vr ? vr.ring.map((p) => [round(p[0], 2), round(p[1], 2)]) : r.poly.map((p) => [round(p[0] / m.s, 2), round(p[1] / m.s, 2)]), c0 = C.centroid(pts), a0 = C.polyArea(pts);
      if (made.some((q) => { const c1 = C.centroid(q), a1 = C.polyArea(q); return Math.hypot(c1[0] - c0[0], c1[1] - c0[1]) < 4 && Math.abs(a1 - a0) < a0 * 0.02; })) return;
      const fromRow = assign_from_schedule && !t.unscheduled ? floorOf(t.no, t.name) : null;
      if (fromRow && !fromRow.value) { (out.unresolved = out.unresolved || []).push({ room: px[i].name, why: fromRow.why, at: [round(t.cx, 1), round(t.cy, 1)], areaSF: round(a0 * upp * upp) }); return; }
      made.push(pts);
      if (fromRow) { const spa = addShape(sh, itemFor(fromRow.value, 'area'), 'area', pts, 'room detect, label ' + px[i].name + ', floor finish ' + fromRow.value + ' from its row of the schedule' + how + (r.parted ? ', doorway closed to part it from the next room' : ''), { tag: px[i].name, lw });
        spa.origin.cite = fromRow.cite; if (other) stampView(spa, { view: other.note, upp: other.upp }); out.rooms.push({ id: spa.id, room: px[i].name, item: fromRow.value, areaSF: round(a0 * upp * upp), measured_at: other ? other.note : undefined, from: vr ? 'linework' : 'picture', from_schedule: { sheet: sheetNo(fromRow.cite.sheetId), schedule: fromRow.cite.source, column: fromRow.cite.column }, parted_at_a_doorway: r.parted ? true : undefined }); return; }
      let value = col >= 0 && !t.unscheduled ? String(rows[t.row][col] || '').trim() : ''; if (/^(-+|N\/?A|NONE|TBD|T\.B\.D\.?)$/i.test(value)) value = '';
      const name = t.bare && !t.confirm ? 'Number only, not confirmed as a room' : col >= 0 || (assign_from_schedule && t.unscheduled) ? (t.unscheduled ? 'Rooms not in the schedule' : value || 'Rooms with no ' + rows[0][col] + ' given') : (item || 'Rooms');
      if (t.unscheduled && t.bare && !t.confirm) (out.number_only_not_confirmed_as_room = out.number_only_not_confirmed_as_room || []).push(px[i].name);
      else if (t.unscheduled) (out.tagged_but_not_in_schedule = out.tagged_but_not_in_schedule || []).push(px[i].name + (t.bare ? ' (a number with no name; ' + t.confirm + ')' : ''));
      const sp = addShape(sh, itemFor(name, 'area'), 'area', pts, 'room detect, label ' + px[i].name + (value ? ', ' + rows[0][col] + ' ' + value + ' from the schedule' : '') + (t.unscheduled ? ', not in the schedule' + (t.bare ? ', a number with no name, ' + (t.confirm || t.unrun || 'nothing else in the set confirms it is a room') : '') : '') + how + (r.parted ? ', doorway closed to part it from the next room' : ''), { tag: px[i].name, lw });
      if (other) stampView(sp, { view: other.note, upp: other.upp });
      out.rooms.push({ id: sp.id, room: px[i].name, item: name, areaSF: round(a0 * upp * upp), measured_at: other ? other.note : undefined, from: vr ? 'linework' : 'picture', lines_said: vr ? undefined : linesSaid, closed_at_openings: vr && vr.closedAt.length ? vr.closedAt.length : undefined, strips_left_out: vr && vr.pockets.length ? vr.pockets.length : undefined, parted_at_a_doorway: r.parted ? true : undefined });
    });
    // one floor drawn in two views on this sheet (a ceiling plan beside the floor plan): numbered rooms are kept once
    const drawn = out.rooms.map((q) => ({ q, s: state.project.shapes.find((s) => s.id === q.id) })).filter((q) => q.s), twice = C.plans().repeatedViews(drawn.map(({ q, s }) => { const c = C.centroid(s.pts); return { id: q.id, name: q.room, sf: q.areaSF, x: c[0], y: c[1], lx: s.lw && s.lw.seed ? s.lw.seed[0] : undefined, ly: s.lw && s.lw.seed ? s.lw.seed[1] : undefined }; }));
    if (twice && twice.sure) {
      const again = new Set(twice.pairs.map((p) => p.again));
      state.project.shapes = state.project.shapes.filter((s) => !again.has(s.id)); out.rooms = out.rooms.filter((q) => !again.has(q.id));
      out.drawn_in_two_views_measured_once = twice.pairs.map((p) => p.name);
    } else if (twice) out.maybe_measured_twice = { rooms: twice.pairs.map((p) => ({ room: p.name, areaSF: round(p.sf), ids: [p.keep, p.again] })), why: 'The same names and areas stand twice on this sheet, a fixed step apart. Either the floor is drawn in two views (a floor plan and its ceiling plan) or two alike units stand side by side. Render the sheet: if it is one floor, delete the second of each pair.' };
    if (twice && twice.differ.length) out.outlines_that_disagree = twice.differ.map((p) => ({ room: p.name, areaSF: p.sf.map((v) => round(v)), ids: [p.a, p.b], why: 'the two views give different areas, so one outline ran out through an opening or took in its neighbours: keep the one that fits the room' }));
    return text(out);
  });

tool(server, 'find_doors', 'Find swing doors by their geometry (a quarter-circle swing with a leaf at the hinge) inside a box, and record each as a pending count at its hinge. Give a box around the floor plan so legend symbols stay out. Sliding, folding and unswung doors are not found; on small-scale sheets expect misses.',
  { sheet: z.number().int(), box: z.array(z.number()).length(4).optional().describe('[x0, y0, x1, y1] in points; the whole sheet if left out'), item: z.string().optional(), exclude: z.array(z.array(z.number()).length(4)).optional().describe('Boxes in points to leave out, such as the legend or the title block') }, async ({ sheet, box, item, exclude }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), m = await mask(sh);
    const bx = box ? [Math.min(box[0], box[2]), Math.min(box[1], box[3]), Math.max(box[0], box[2]), Math.max(box[1], box[3])] : [0, 0, sh.w, sh.h];
    // small-scale sheets: draw the boxed part again at about 20 px per foot, so lettering and fixtures do not pass for swings
    let v = { lum: m.lum, W: m.W, H: m.H, s: m.s, x0: 0, y0: 0 };
    if (m.s / upp < 16) {
      const pad = 4 / upp, r = [Math.max(0, bx[0] - pad), Math.max(0, bx[1] - pad), Math.min(sh.w, bx[2] + pad), Math.min(sh.h, bx[3] + pad)];
      const s2 = Math.min(20 * upp, Math.sqrt(14e6 / ((r[2] - r[0]) * (r[3] - r[1]))));
      if (s2 >= m.s * 1.15) { const c = await renderSheet(sh, s2, r), W = c.canvas.width, H = c.canvas.height; v = { lum: C.lumMap(c.context.getImageData(0, 0, W, H).data, W, H), W, H, s: s2, x0: r[0], y0: r[1] }; }
    }
    const ppf = v.s / upp;
    if (ppf < 7) throw new Error('At this scale a door swing is only a few pixels across, so doors cannot be told apart from other marks.');
    const b = { x: (bx[0] - v.x0) * v.s, y: (bx[1] - v.y0) * v.s, w: (bx[2] - bx[0]) * v.s, h: (bx[3] - bx[1]) * v.s };
    const found = C.findDoorsLum(v.lum, v.W, v.H, ppf, { box: b }).map((d) => ({ x: d.x / v.s + v.x0, y: d.y / v.s + v.y0, widthFt: d.widthFt, score: d.score })).filter((d) => !inAny(exclude, d.x, d.y)), cond = itemFor(item || 'Doors', 'count');
    const out = found.map((d) => { const p = [round(d.x, 1), round(d.y, 1)], w = C.formatFeetInches(d.widthFt); addShape(sh, cond, 'count', [p], 'door finder, ' + w + ' swing'); return { hinge: p, width: w, score: round(d.score, 2) }; });
    return text({ count: out.length, doors: out, status: 'pending review' });
  });

tool(server, 'detect_walls', 'Trial tool. A small model trained on made-up floor plans marks what it takes for walls inside a box and measures along their centres; each run is recorded as a pending length. It follows heavy and thick linework, so it also picks up borders, cabinet runs and heavy finish lines, and it misses walls drawn in ways it was not trained on. Give a box around one floor plan only.',
  { sheet: z.number().int(), box: z.array(z.number()).length(4).describe('[x0, y0, x1, y1] in points, around the floor plan'), through_doors: z.boolean().optional().describe('Measure straight through door openings (default true)'), item: z.string().optional(), exclude: z.array(z.array(z.number()).length(4)).optional().describe('Boxes in points to leave out') }, async ({ sheet, box, through_doors, item, exclude }) => {
    const sh = sheetOf(sheet), upp = needScale(sh), bx = [Math.min(box[0], box[2]), Math.min(box[1], box[3]), Math.max(box[0], box[2]), Math.max(box[1], box[3])];
    const pad = 4 / upp, r = [Math.max(0, bx[0] - pad), Math.max(0, bx[1] - pad), Math.min(sh.w, bx[2] + pad), Math.min(sh.h, bx[3] + pad)];
    const s2 = Math.min(20 * upp, Math.sqrt(9e6 / ((r[2] - r[0]) * (r[3] - r[1])))), ppf = s2 / upp;
    if (ppf < 9) throw new Error('That box covers too much of the sheet: a wall would be only a pixel or two thick. Box one plan, or part of it.');
    const c = await renderSheet(sh, s2, r), W = c.canvas.width, H = c.canvas.height, lum = C.lumMap(c.context.getImageData(0, 0, W, H).data, W, H);
    (sh.texts || []).forEach((t) => {                     // lettering out first
      const x0 = Math.max(0, Math.floor((t.x - r[0]) * s2) - 1), x1 = Math.min(W, Math.ceil((t.x + t.w - r[0]) * s2) + 1), y0 = Math.max(0, Math.floor((t.y - t.h * 0.95 - r[1]) * s2)), y1 = Math.min(H, Math.ceil((t.y + t.h * 0.3 - r[1]) * s2));
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) lum[y * W + x] = 255;
    });
    const wm = C.wallMask(lum, W, H, ppf, WALL_MODEL, [(bx[0] - r[0]) * s2, (bx[1] - r[1]) * s2, (bx[2] - r[0]) * s2, (bx[3] - r[1]) * s2]);
    const res = C.wallLines(wm, W, H, ppf, { bridgeFt: through_doors === false ? 0 : 4.5 }), cond = itemFor(item || 'Walls (model)', 'linear');
    const runs = res.paths.map((q) => ({ pts: q.pts.map((p) => [round(p[0] / s2 + r[0], 1), round(p[1] / s2 + r[1], 1)]), lengthFt: q.lengthFt, bridged: q.bridged })).filter((q) => !inAny(exclude, q.pts[q.pts.length >> 1][0], q.pts[q.pts.length >> 1][1]));
    let total = 0; runs.forEach((q) => { total += q.lengthFt; addShape(sh, cond, 'linear', q.pts, 'wall model' + (q.bridged ? ', carried through a door opening' : '')); });
    return text({ runs: runs.length, length_ft: round(total, 1), door_openings_measured_through: res.bridges, loose_pieces_left_out: res.loose, loose_ft: round(res.looseFt, 1), status: 'pending review',
      caution: 'Trained on made-up plans only. Check each run against the plan before using the length.' });
  });

tool(server, 'read_table', 'Read the text inside a box as rows and columns (a schedule or legend).',
  { sheet: z.number().int(), box: z.array(z.number()).length(4) }, async ({ sheet, box }) => {
    const sh = sheetOf(sheet), t = C.tableFromItems(sh.texts, { x0: Math.min(box[0], box[2]), y0: Math.min(box[1], box[3]), x1: Math.max(box[0], box[2]), y1: Math.max(box[1], box[3]) });
    if (t.rows.length < 2) throw new Error('No rows and columns were found in that box.');
    state.project.tables.push({ id: uid(), name: 'Schedule from ' + (metaOf(sh).label || 'sheet ' + sh.n), sheetId: sh.id, rows: t.rows });
    return text({ rows: t.rows.length, columns: t.cols, table: t.rows });
  });

/** The rooms measured on a sheet by their labels, for the check that finds one floor measured in two views. */
const roomsMeasured = (sh) => { const upp = uppOf(sh.id); return !upp ? [] : state.project.shapes.filter((s) => s.sheetId === sh.id && s.kind === 'area' && s.tag).map((s) => { const c = C.centroid(s.pts), u = s.upp || upp; return { id: s.id, name: s.tag, sf: C.polyArea(s.pts) * u * u, x: c[0], y: c[1], lx: s.lw && s.lw.seed ? s.lw.seed[0] : undefined, ly: s.lw && s.lw.seed ? s.lw.seed[1] : undefined }; }); };
tool(server, 'run_checks', 'Checks that need no judgement: sheets the set points to but does not contain, undetermined items, repeated sheet numbers, sheets with no scale note or no text, scale notes that do not fit the sheet\'s own stations or graphic bar (a set printed at half size), and rooms measured twice because the floor is drawn in two views. Each finding carries the text it came from.',
  {}, async () => {
    const found = C.runChecks(state.sheets.map((sh) => ({ id: sh.id, label: metaOf(sh).label, hasText: sh.texts.length > 0, scales: sh.scales.options.length, nts: sh.scales.nts, scaleCheck: sh.scales.check, rooms: roomsMeasured(sh), lines: sh.lines })));
    return text(found.map((f) => ({ level: f.level, finding: f.title, sheet: sheetNo(f.sheetId), text: f.line ? f.line.text : undefined, at: f.line ? [round(f.line.x, 1), round(f.line.y, 1)] : undefined, draftRFI: f.ask || undefined })));
  });

tool(server, 'compare_sheets', 'Compare a sheet with an earlier version of the same sheet (same size and position). Returns the changed areas as boxes in points.',
  { sheet: z.number().int(), earlier: z.number().int(), alignment: z.object({ dx: z.number(), dy: z.number() }).optional().describe('Slide the earlier sheet by this much, in points, before comparing: for a revision plotted a little off the first') }, async ({ sheet, earlier, alignment }) => {
    const cur = sheetOf(sheet), a = await mask(sheetOf(earlier)), b = await mask(cur);
    if (a.W !== b.W || a.H !== b.H) throw new Error('The two sheets are different sizes, so they cannot be laid over each other.');
    let was = a.ink; const sx = alignment ? Math.round(alignment.dx * a.s) : 0, sy = alignment ? Math.round(alignment.dy * a.s) : 0;
    if (sx || sy) { was = new Uint8Array(a.W * a.H); for (let y = 0; y < a.H; y++) { const yy = y - sy; if (yy < 0 || yy >= a.H) continue; for (let x = 0; x < a.W; x++) { const xx = x - sx; if (xx >= 0 && xx < a.W) was[y * a.W + x] = a.ink[yy * a.W + xx]; } } }
    const d = C.diffMasks(was, b.ink, b.W, b.H, 2), boxes = d.regions.map((r) => [r.x / b.s, r.y / b.s, (r.x + r.w) / b.s, (r.y + r.h) / b.s]);
    // measurements on the newer sheet that sit over something that changed: the ones to look at again
    const touched = state.project.shapes.filter((sp) => sp.sheetId === cur.id && sp.pts.length && boxes.some((q) => { const xs = sp.pts.map((p) => p[0]), ys = sp.pts.map((p) => p[1]); return Math.min(...xs) <= q[2] && Math.max(...xs) >= q[0] && Math.min(...ys) <= q[3] && Math.max(...ys) >= q[1]; })).map((sp) => sp.id);
    return text({ changedAreas: d.regions.length, slid_earlier_by_points: alignment ? [round(sx / a.s, 2), round(sy / a.s, 2)] : undefined, measurements_over_a_change: touched,
      areas: d.regions.slice(0, 60).map((r) => ({ box: [round(r.x / b.s, 1), round(r.y / b.s, 1), round((r.x + r.w) / b.s, 1), round((r.y + r.h) / b.s, 1)], added: r.added > 0, removed: r.removed > 0 })) });
  });

tool(server, 'takeoff_summary', 'Quantities per item. Everything an agent measures is pending until a person approves it in the app, so both figures are shown.',
  {}, async () => {
    const P = state.project, all = JSON.parse(JSON.stringify(P.shapes)).map((s) => Object.assign(s, { approved: true }));
    const pending = C.rollup(P.conditions, all, uppOf, P.trades);
    return text(pending.map((l) => { const c = P.conditions.find((q) => q.id === l.id), b = c && c.kind === 'linear' ? C.runsBySize(P.shapes.filter((s) => s.condId === l.id), uppOf, Math.max(0, c.rise || 0) + Math.max(0, c.drop || 0)) : null;
      return { item: l.name, quantityIfApproved: round(l.qty), unit: l.unit, shapes: P.shapes.filter((s) => s.condId === l.id).length, onUnscaledSheets: l.unscaled || undefined, by_size: b && b.sized ? b.rows.map((r) => ({ system: r.system || undefined, size: r.size, lf: r.lf, runs: r.runs, elbows: r.elbows || undefined })) : undefined, lf_with_no_size: b && b.sized && b.other >= 0.05 ? b.other : undefined, fittings: b && b.sized ? C.fittingsText(b.elbows, b.tees) || undefined : undefined }; }));
  });

tool(server, 'list_shapes', 'Every measurement in the takeoff: its id, item, sheet, kind, quantity and how it was made. Filter by item name or sheet.',
  { item: z.string().optional(), sheet: z.number().int().optional() }, async ({ item, sheet }) => {
    const P = state.project, sid = sheet ? sheetOf(sheet).id : null;
    const rows = P.shapes.filter((s) => (!sid || s.sheetId === sid)).map((s) => {
      const c = P.conditions.find((q) => q.id === s.condId), upp = uppOf(s.sheetId, s), n = sheetNo(s.sheetId);
      const qty = s.kind === 'count' ? C.countOf(s) : !upp ? null : s.kind === 'linear' ? C.pathLength(s.pts, !!s.closed) * upp : C.polyArea(s.pts) * upp * upp;
      return { id: s.id, item: c ? c.name : '', sheet: n, kind: s.kind, quantity: qty == null ? 'no scale' : round(qty), unit: s.kind === 'count' ? 'EA' : s.kind === 'linear' ? 'LF' : 'SF', status: s.approved ? 'approved' : 'pending review', made_by: s.origin && s.origin.method };
    }).filter((r) => !item || r.item.toLowerCase().includes(item.toLowerCase()));
    return text({ count: rows.length, shapes: rows.slice(0, 400), truncated: rows.length > 400 || undefined });
  });

tool(server, 'edit_item', 'Set an item\'s waste percentage, multiplier, wall height, hatch or roll goods. Without waste and a multiplier a takeoff ships net equal to gross. Only the fields given are changed.',
  { item: z.string(), waste_pct: z.number().min(0).max(100).optional(), multiplier: z.number().int().min(1).max(500).optional(), height_ft: z.number().min(0).max(60).optional(),
    hatch: z.enum(['solid', 'diag', 'diag2', 'cross', 'horiz', 'vert', 'grid', 'dots']).optional(),
    rise_ft: z.number().min(0).max(500).optional().describe('A length item: the leg up that every run adds to its plan length'), drop_ft: z.number().min(0).max(500).optional().describe('A length item: the leg down that every run adds'),
    roll: ROLL_ARG.nullable().optional().describe('Roll goods for an area item: the order becomes the cuts off the roll. null goes back to an ordinary area'),
    priced_by_sy: z.boolean().optional().describe('An area item: show and price it by the square yard') }, async ({ item, waste_pct, multiplier, height_ft, hatch, roll, rise_ft, drop_ft, priced_by_sy }) => {
    const c = state.project.conditions.find((q) => q.name.toLowerCase() === item.toLowerCase());
    if (!c) throw new Error('No item named "' + item + '". Items so far: ' + (state.project.conditions.map((q) => q.name).join(', ') || 'none'));
    if (waste_pct !== undefined) c.wastePct = waste_pct;
    if (multiplier !== undefined) c.times = multiplier;
    if (rise_ft !== undefined || drop_ft !== undefined) { if (c.kind !== 'linear') throw new Error('Rise and drop apply to a length item.'); if (rise_ft !== undefined) c.rise = rise_ft; if (drop_ft !== undefined) c.drop = drop_ft; }
    if (height_ft !== undefined) { if (c.kind !== 'linear') throw new Error('A height applies to a length item.'); c.height = height_ft; if (height_ft > 0) c.priceBy = 'SF'; }
    if (hatch !== undefined) { if (c.kind !== 'area') throw new Error('A hatch applies to an area item.'); c.hatch = hatch === 'solid' ? null : hatch; }
    if (roll === null) delete c.roll;
    else if (roll !== undefined) { if (c.kind !== 'area') throw new Error('Roll goods apply to an area item.'); const fresh = !c.roll || (roll.material && c.roll.material !== roll.material); c.roll = rollFrom(roll, c.roll); if (fresh && roll.material && priced_by_sy === undefined) c.sy = ROLL_CLASS[roll.material].sy; }
    if (priced_by_sy !== undefined) { if (c.kind !== 'area') throw new Error('Square yards apply to an area item.'); c.sy = priced_by_sy; }
    const all = JSON.parse(JSON.stringify(state.project.shapes)).map((s) => Object.assign(s, { approved: true })), l = C.rollup(state.project.conditions, all, uppOf, state.project.trades).find((q) => q.id === c.id);
    return text({ item: c.name, waste_pct: round(l.wastePct, 1), multiplier: l.times, quantity_if_approved: round(l.qty), order_if_approved: round(l.order), unit: l.unit,
      roll: l.roll && l.roll.rooms ? { cuts: l.roll.cuts, lf_off_the_roll: round(l.roll.cutFt), left_on_roll_ends_lf: l.roll.endWasteFt ? round(l.roll.endWasteFt) : undefined, saved_by_cutting_strips_side_by_side_lf: l.roll.nestedFt ? round(l.roll.nestedFt) : undefined, order_lf: round(l.roll.orderSF / c.roll.width), sy: round(l.roll.orderSF / 9), seam_lf: round(l.roll.seamFt), rolls: l.roll.rolls || undefined, rooms_run_up_the_sheet: c.roll.dir === 'auto' ? (l.roll.turned || 0) : undefined, longer_than_a_roll: l.roll.tooLong || undefined } : undefined,
      roll_setup: c.roll ? rollOut(c.roll) : undefined });
  });

tool(server, 'find_transitions', 'Runs where a room of one area item sits alongside a room of another within a gap (a threshold or change of finish). Each run is recorded as a pending length under a transition item.',
  { item_a: z.string(), item_b: z.string(), gap_ft: z.number().positive().max(10).optional(), item: z.string().optional().describe('The length item to record the strips under; named from the two finishes if absent'), min_run_ft: z.number().min(0).max(20).optional().describe('Runs shorter than this are left out. Default 1') }, async ({ item_a, item_b, gap_ft, item, min_run_ft }) => {
    const P = state.project, find = (n) => P.conditions.find((q) => q.kind === 'area' && q.name.toLowerCase() === n.toLowerCase()), A = find(item_a), B = find(item_b), gap = gap_ft || 1;
    if (!A || !B || A.id === B.id) throw new Error('Give two different area items by name.');
    const cond = itemFor(item || 'Transition, ' + A.name + ' to ' + B.name, 'linear'), runs = [];
    P.shapes.filter((s) => s.kind === 'area' && s.condId === A.id).forEach((a) => {
      const upp = uppOf(a.sheetId, a), sh = sheetById(a.sheetId); if (!upp || !sh) return;
      P.shapes.filter((s) => s.kind === 'area' && s.condId === B.id && s.sheetId === a.sheetId).forEach((b) => {
        C.sharedRuns(a.pts, b.pts, gap / upp, (min_run_ft == null ? 1 : Math.max(0.05, min_run_ft)) / upp).forEach((r) => { addShape(sh, cond, 'linear', [r.a, r.b], 'transition where two finishes meet'); runs.push(round(r.length * upp)); });
      });
    });
    return text({ item: cond.name, runs: runs.length, length_ft: round(runs.reduce((t, v) => t + v, 0)), status: 'pending review', note: runs.length ? undefined : 'No rooms of the two items run alongside each other within ' + gap + ' ft; rooms traced to wall faces sit a wall apart, so try a wider gap.' });
  });

tool(server, 'check_overlaps', 'Floor claimed twice: where two area shapes on the same sheet overlap. Two items over one floor is a scope collision; one item twice is a double trace. Pending shapes are counted too, since an agent\'s work is all pending.',
  { sheet: z.number().int().optional(), min_fraction: z.number().min(0).max(1).optional().describe('Leave out overlaps smaller than this share of the smaller of the two shapes') }, async ({ sheet, min_fraction }) => {
    const P = state.project, sid = sheet ? sheetOf(sheet).id : null, all = JSON.parse(JSON.stringify(P.shapes)).filter((s) => !sid || s.sheetId === sid).map((s) => Object.assign(s, { approved: true }));
    const sfOf = (id) => { const q = all.find((x) => x.id === id), u = q && uppOf(q.sheetId, q); return q && u ? C.polyArea(q.pts) * u * u : 0; };
    const out = C.overlapReport(all, uppOf).filter((o) => !(min_fraction > 0) || o.sf >= min_fraction * Math.min(sfOf(o.a), sfOf(o.b))).map((o) => ({ sheet: sheetNo(o.sheetId), shape_a: o.a, shape_b: o.b,
      items: [o.condA, o.condB].map((id) => (P.conditions.find((q) => q.id === id) || {}).name), kind: o.same ? 'double trace' : 'two items over one floor', sf: round(o.sf), at: o.at.map((v) => round(v, 1)) }));
    return text({ overlaps: out.length, sf_counted_twice: round(out.reduce((t, o) => t + o.sf, 0)), list: out });
  });

tool(server, 'add_markup', 'Put a markup on a sheet: a note, a revision cloud, a dimension line, a highlighter stroke, a highlight box, an arrow, a callout with a leader, or a bubble (a circle with a tag in it). Markups are never counted in a quantity. A dimension line is labelled in the app with its length at the sheet\'s scale.',
  { sheet: z.number().int(), kind: z.enum(['note', 'cloud', 'dim', 'hilite', 'box', 'arrow', 'callout', 'bubble']), points: z.array(z.array(z.number()).length(2)).min(1).max(2).describe('One point for a note or a bubble (its centre). Two for a cloud or a highlight box (opposite corners), a dimension line or a highlighter stroke (its ends), an arrow (tail, then head), a callout (what it points at, then where its text sits). In points.'),
    text: z.string().max(400).optional(), radius: z.number().positive().max(400).optional().describe('A bubble: its radius in points. About 2 % of the sheet width if absent'), item: z.string().optional().describe('An item this markup is about; it is listed with that item') }, async ({ sheet, kind, points, text: words, radius, item }) => {
    const sh = sheetOf(sheet), one = kind === 'note' || kind === 'bubble', t = (words || '').trim();
    if ((kind === 'note' || kind === 'callout') && !t) throw new Error('A ' + kind + ' needs its text.');
    if (!one && points.length !== 2) throw new Error({ cloud: 'A cloud needs two points: opposite corners.', box: 'A highlight box needs two points: opposite corners.', dim: 'A dimension line needs its two ends.', hilite: 'A highlighter stroke needs its two ends.', arrow: 'An arrow needs its tail and its head.', callout: 'A callout needs the point it aims at and the point its text sits at.' }[kind]);
    if (kind === 'dim') needScale(sh);
    const m = { id: uid(), sheetId: sh.id, kind: kind === 'box' ? 'hilite' : kind, pts: one ? [points[0]] : points, by: 'agent' };
    if (kind === 'box') m.box = true; if (t && kind !== 'cloud' && kind !== 'hilite' && kind !== 'box') m.text = t; else if (t) m.text = t;
    if (kind === 'bubble') m.r = radius || round(sh.w * 0.02, 1);
    if (item) { const c = state.project.conditions.find((q) => q.name.toLowerCase() === item.toLowerCase()); if (!c) throw new Error('No item named "' + item + '".'); m.condId = c.id; }
    (state.project.marks = state.project.marks || []).push(m);
    return text({ added: kind, id: m.id, sheet, length_ft: kind === 'dim' ? round(C.pathLength(points, false) * uppOf(sh.id)) : undefined, markups_in_project: state.project.marks.length });
  });

tool(server, 'delete_shape', 'Remove a measurement this session made, by its id from list_shapes. Only pending shapes can be removed; anything a person approved is theirs.',
  { id: z.string() }, async ({ id }) => {
    const P = state.project, s = P.shapes.find((q) => q.id === id);
    if (!s) throw new Error('No measurement with that id.');
    if (s.approved) throw new Error('That measurement was approved by a person, so it is not removed.');
    P.shapes = P.shapes.filter((q) => q.id !== id);
    return text({ removed: id, measurements_left: P.shapes.length });
  });

tool(server, 'save_project', 'Write the takeoff as a .takeoff.json file. In the app, open the same PDFs in the same order, then use Load project, or Merge a project file to add it to existing work. Every measurement arrives pending.',
  { path: z.string() }, async ({ path: out }) => {
    out = outPath(out);
    if (!/\.json$/i.test(out)) throw new Error('The file name must end in .json');
    if (fs.existsSync(out)) { const old = JSON.parse(fs.readFileSync(out, 'utf8')); if (old.app !== 'Takeoff Workbench') throw new Error('That file exists and is not a takeoff project, so it was not overwritten.'); }
    fs.writeFileSync(out, JSON.stringify(state.project, null, 1));
    return text({ saved: out, measurements: state.project.shapes.length, items: state.project.conditions.length });
  });

// A ruled schedule is read from its own drawn rules: the strokes of each sheet whose text has a finish schedule heading, by sheet.
const rulesOfSet = async () => { const m = new Map(); for (const x of state.sheets) m.set(x, x.kind !== 'stitch' && (x.lines || []).some((l) => /\bFINISH SCHEDULE\b/i.test(l.text)) ? await LINEWORK.linesOf(x) : null); return m; };
const CTX = { rulesOfSet, ROLL_ARG, rollFrom, rollOut, inkFor, inkShares, tool, server, z, C, fs, path, state, pdfjs, sheetOf, metaOf, uppOf, needScale, itemFor, addShape, text, round, uid, mask, history, layersOf, reapplyLayers, COLORS, outPath, REG, DEFS, stitched, sheetById, sheetNo, otNames: OT_MODE,
  // the message thread: in the Bidline project's folder, or (run on its own) one file in the user's folder that start.js also serves
  threadFile: BL ? () => path.join(BL.dir, 'workbench_thread.json') : () => { const f = THREAD_FILE; fs.mkdirSync(path.dirname(f), { recursive: true }); return f; }, threadWhere: BL ? 'bidline' : 'alone' };
CTX.roleOf = (sh) => C.sheetRole(metaOf(sh).label, sh.lines, sh.w, sh.h);
CTX.vectorsOf = async (sh) => {
  if (sh.kind === 'stitch') { if (!sh.segs) { sh.segs = []; for (const pt of sh.parts) (await CTX.vectorsOf(pt.ref)).forEach((g) => { const p = C.applyM(pt.m, [g[0], g[1]]), q = C.applyM(pt.m, [g[2], g[3]]); sh.segs.push([p[0], p[1], q[0], q[1]]); }); } return sh.segs; }
  if (!sh.segs) { const ops = await sh.page.getOperatorList(); sh.segs = C.pathSegments(ops, pdfjs.OPS, sh.page.getViewport({ scale: 1 }).transform, 200000); } return sh.segs; };
CTX.LINEWORK = LINEWORK;
require('./more-tools.js')(CTX);
require('./trade-tools.js')(CTX);
require('./parity-tools.js')(CTX);
require('./deep-tools.js')(CTX);
require('./plan-tools.js')(CTX);

/* ---------- staged tools: start with what reads the set, and open the rest a group at a time ----------
 * A long tool list costs a model attention on every turn. Started with --staged (or TK_STAGED=1) the server lists
 * only the tools for reading the set plus open_tools; calling that switches a group on and tells the client its
 * tool list changed. Without the flag every tool is listed from the start. */
const STAGES = {
  read: { about: 'open the set, look at sheets, read text, schedules and layers, set the scale, check dimensions, see what has been measured',
    tools: ['open_plans', 'sheet_info', 'sheet_index', 'read_text', 'render_sheet', 'set_scale', 'measure_distance', 'find_schedule', 'read_table', 'read_schedules', 'compare_schedules', 'bid_status', 'trade_status', 'resolve_room', 'sheet_vectors', 'list_layers', 'set_layers', 'run_checks', 'compare_sheets', 'takeoff_summary', 'list_shapes', 'open_suite', 'find_text', 'sheet_context', 'estimate_summary', 'list_stitches', 'check_scale', 'read_quantity_tables'] },
  measure: { about: 'measure areas, lengths, walls and counts, by hand or by detection; everything lands pending',
    tools: ['measure_room', 'measure_polygon', 'measure_path', 'measure_curve', 'measure_wall_area', 'trace_wall', 'count_symbol', 'place_count', 'cut_out', 'detect_rooms', 'find_doors', 'detect_walls', 'derive_base', 'find_transitions', 'propose_takeoff', 'count_marks', 'sweep_schedule_row', 'check_schedule', 'stitch_sheets', 'align_stitch'] },
  revise: { about: 'change items and pending measurements, mark up sheets, leave verdicts, hold proposals, keep the RFI log, undo',
    tools: ['edit_item', 'edit_shape', 'delete_shape', 'split_area', 'join_areas', 'duplicate_item', 'split_item', 'split_count_by_tag', 'draft_change_order', 'edit_materials', 'add_markup', 'list_markups', 'delete_markup', 'mark_verdict', 'check_overlaps', 'undo_last', 'propose_item_edit', 'withdraw_proposal', 'create_rfi', 'list_rfis', 'resolve_rfi', 'scope_merge', 'revise_proposal', 'withdraw_condition_edit', 'delete_rfi', 'delete_verdict', 'edit_annotation', 'link_annotation', 'set_pricing', 'set_estimate_settings', 'apply_rules', 'assistant_open', 'assistant_say', 'assistant_listen'] },
  trades: { about: 'trade suites: ceilings, roofing, siding, soffit and fascia, glazing, concrete by volume, structural steel by weight, earthwork from cross sections, sewer and water runs, plumbing, electrical (open_suite lists them); tile laid out piece by piece, stairs, shower surrounds',
    tools: ['ceiling_takeoff', 'roof_takeoff', 'siding_takeoff', 'soffit_takeoff', 'glazing_takeoff', 'plumbing_rollup', 'electrical_rollup', 'steel_takeoff', 'concrete_takeoff', 'earthwork_from_sections', 'pipe_runs', 'test_assembly', 'set_assembly', 'tile_layout', 'stair_takeoff', 'surround_takeoff'] },
  handoff: { about: 'bring in another takeoff file, write reports and CAD files, save the project for the app',
    tools: ['import_takeoff', 'export_report', 'export_dxf', 'save_project', 'export_estimate', 'export_marked_pdf', 'export_proposal', 'rotate_page', 'reorder_pages', 'extract_pages', 'merge_documents'] }
};
if (CTX.otNames) Object.keys(CTX.ALIASES).forEach((name) => { const k = Object.keys(STAGES).find((q) => STAGES[q].tools.includes(CTX.ALIASES[name])); STAGES[k].tools.push(name); });
if (BL) STAGES.read.tools.push('look_up_library');
(function checkStages() {                              // every tool is in exactly one stage, or the server does not start
  const seen = {}; Object.keys(STAGES).forEach((k) => STAGES[k].tools.forEach((n) => { if (seen[n]) throw new Error('tool ' + n + ' is in two stages'); if (!REG[n]) throw new Error('stage ' + k + ' names a tool that does not exist: ' + n); seen[n] = k; }));
  Object.keys(REG).forEach((n) => { if (!seen[n]) throw new Error('tool ' + n + ' is in no stage'); });
})();
const STAGED = process.argv.includes('--staged') || process.env.TK_STAGED === '1';
if (STAGED) {
  const open = { read: true };
  CTX.openTrade = (name) => { if (REG[name]) REG[name].enable(); };                 // open_suite switches on just that trade's tool
  Object.keys(STAGES).forEach((k) => { if (k !== 'read') STAGES[k].tools.forEach((n) => REG[n].disable()); });
  server.registerTool('open_tools', { description: 'Switch on another group of tools. Groups: ' + Object.keys(STAGES).filter((k) => k !== 'read').map((k) => k + ' (' + STAGES[k].about + ')').join('; ') + '. The reading tools are always on. Opening a group that is already open changes nothing.',
    inputSchema: { group: z.enum(['measure', 'revise', 'trades', 'handoff']) } }, async ({ group }) => {
    const was = !!open[group];
    if (!was) { open[group] = true; STAGES[group].tools.forEach((n) => REG[n].enable()); }
    return text({ group, already_open: was || undefined, tools_now_available: STAGES[group].tools, open_groups: Object.keys(open), still_closed: Object.keys(STAGES).filter((k) => !open[k]) });
  });
}

server.connect(new StdioServerTransport()).catch((e) => { console.error(e); process.exit(1); });
