/* The ground and what is cut into it, for the building modeler (app.js, shapes.js). The ground is a custom shape whose type is a
   ground: an outline with a height at each corner and spot heights inside. app/bimsite.py builds its surface and measures the cut
   and fill of the pads on it. */
'use strict';
const hgt = v => (v < -1e-6 ? '-' : '') + (ft(Math.abs(v || 0)) || "0'-0\""), isGround = e => e?.kind === 'shape' && !!S.T[e.type]?.ground;
const gzNow = () => { const n = feet(S.opt.gz || ''); return n == null || Number.isNaN(n) ? 0 : n; };
const onLot = r => { const t = r.kind === 'shape' && S.T[r.type]; return t && (t.ground || t.rest) ? 'lot' : t && t.pad ? 'site' : ''; };      // drawn before the building: the ground and lawn, then the pads, paving and walks
const isPad = e => e?.kind === 'shape' && !!S.T[e.type]?.pad, onSite = () => { const t = S.T[S.pick.shape]; return !!(t && (t.ground || t.pad)); };
// The Ground and site tool is the Custom shape tool with a type for the ground: the ground itself first, a pad once there is one
function siteStart() { S.fromSite = true; S.opt.sform = 'pull'; ['sh', 'sz', 'slie'].forEach(k => delete S.opt[k]); S.pick.shape = S.model.els.some(isGround) ? (onSite() && !S.T[S.pick.shape].ground ? S.pick.shape : 'Z-PAD') : 'Z-GROUND'; }
// Retaining walls round a pad, where the ground stands higher or lower than a height you give (bimsite.py retain)
const RET = {}; const retTypes = () => Object.values(S.T).filter(t => t.retain);
async function siteRetain(e) {
  if (!S.model.els.some(isGround)) return toast('Draw the ground first with Ground and site. The walls go where it stands above or below this pad.', true);
  const had = S.model.els.find(x => x.holds === e.id), type = RET.type || had?.type || 'W-RET-SRW', over = feet(RET.over || "2'"); if (!(over >= .5)) return toast('Type a height of 6 inches or more.', true);
  working('Working out the walls and their price'); let r; try { r = await api('/api/modeler/retain', { json: { model: S.model, pid, pad: e.id, type, over, rail: !!RET.rail } }); } catch (x) { return toast(x.message, true); }
  const q = r.report, bits = [q.bank ? `${num(q.bank)} ft hold the bank above the pad` : '', q.below ? `${num(q.below)} ft hold the pad above the ground` : ''].filter(Boolean).join(', ');
  dialog(`<form id="rtf"><h2>Retaining walls round this pad</h2>${row('Wall', `<select id="rtt">${retTypes().map(t => `<option value="${esc(t.id)}"${t.id === type ? ' selected' : ''}>${esc(t.name)}</option>`).join('')}</select>`)}${row('Where the ground is off by more than', `<input type="text" id="rto" value="${esc(ft(over))}" style="width:90px">`)}${row('Railing', `<label><input type="checkbox" id="rtr"${RET.rail ? ' checked' : ''}> 42 in, on top where it holds more than 30 in</label>`)}
    ${r.els.length ? `<p><b>${num(q.length)} ft of wall, ${num(q.face)} SF of face${q.railing ? `, ${num(q.railing)} ft of railing` : ''}</b>${q.cost ? `, ${usd(Math.round(q.cost.total))} at this project’s prices with ${num(q.cost.hours)} labor hours` : ''}. ${bits}. The most it holds is ${num(q.high)} ft of earth.</p>` : `<p><b>No ${q.built ? 'other ' : ''}side needs a wall</b> at that height.</p>`}
    ${q.built ? `<p><b>The building’s own light walls have earth against them</b> along ${num(q.built)} ft of this pad, up to ${num(q.against)} ft high. Make the pad larger all round, so the bank stays off the building, or change those walls to concrete or block.</p>` : ''}
    ${q.way ? `<p>${num(q.way)} ft stays open where paving or a walk comes in.</p>` : ''}${q.off > 1 ? `<p>${num(q.off)} ft of the pad’s side lies past the ground, so it has no wall. Draw the ground larger if it goes on.</p>` : ''}${q.high > 4 ? '<p><b>Walls that hold more than about 4 ft usually need an engineer’s sealed design.</b> It is not in this price.</p>' : ''}
    <p class="note">Walls step with the ground in pieces up to 8 ft long, in courses of 8 in, with a tenth of the height buried. The digging and backfill behind them, a drain and a sealed design are not counted yet: click a wall afterwards, then Heights and work behind it. Surcharge and slopes above them are not counted.</p>
    <div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary"${r.els.length || r.drop.length ? '' : ' disabled'}>${r.els.length ? had ? 'Replace the walls' : 'Put them in the model' : had ? 'Take the walls out' : 'Put them in the model'}</button></div></form>`);
  const again = () => { RET.type = $('#rtt').value; RET.over = $('#rto').value; RET.rail = $('#rtr').checked; siteRetain(e); }; $('#rtt').onchange = again; $('#rtr').onchange = again; $('#rto').onchange = again;
  $('#rtf').onsubmit = ev => { ev.preventDefault(); $('#dlg').close(); change(m => { m.els = m.els.filter(x => !r.drop.includes(x.id)); r.els.forEach(x => add(m, x)); }); toast(r.els.length ? `${r.els.filter(x => x.kind === 'wall').length} pieces of retaining wall went in round the pad. Undo takes them out. After the pad or the ground changes, use the button again.` : 'The walls are out.'); };
}
// Heights along a line of retaining wall, as a civil plan gives them, and the work behind it (bimretain.py)
const WR = {}, wrStation = t => { const m = /^\s*(\d+)\+(\d+(?:\.\d+)?)\s*$/.exec(t); return m ? +m[1] * 100 + +m[2] : feet(t); }, wrShow = v => v == null ? '' : String(r3(v));
function wallMates(e) {      // the pieces of retaining wall that run on from this one, end to end
  const ws = S.model.els.filter(x => x.kind === 'wall' && x.type === e.type && x.level === e.level), ids = new Set([e.id]), go = [e];
  while (go.length) { const c = go.pop(); for (const x of ws) if (!ids.has(x.id) && [x.a, x.b].some(p => D(p, c.a) < .05 || D(p, c.b) < .05)) { ids.add(x.id); go.push(x); } } return ids;
}
function wallLine(e) { const ids = wallMates(e); S.model.els.forEach(x => { if (x.kind === 'railing' && x.holds && x.path.every(p => [...ids].some(i => nearest(p, E[i].a, E[i].b).d < .1))) ids.add(x.id); }); S.sel = ids; side(); draw(); }
async function wallRun(e) {
  working('Reading the heights of this wall'); let r; try { r = await api('/api/modeler/wallrun', { json: { model: S.model, id: e.id } }); } catch (x) { return toast(x.message, true); }
  Object.assign(WR, { id: e.id, typed: false, rep: null, els: null, ...r, rows: r.rows.map(x => x.map(wrShow)), zero: wrShow(r.zero), bury: ft(r.bury), slope: String(r.slope ?? 1), rail: r.rail || '', work: r.work || '', drain: !!r.drain, design: !!r.design }); wrDraw(); wrWork();
}
function wrDraw() {
  const cell = (i, k, name) => `<td><input type="text" data-wr="${i}:${k}" value="${esc(WR.rows[i][k])}" aria-label="${name}, row ${i + 1}" style="width:96px"></td>`, op = (list, v) => list.map(([a, n]) => `<option value="${esc(a)}"${a === v ? ' selected' : ''}>${esc(n)}</option>`).join('');
  const rails = Object.values(S.T).filter(t => t.kind === 'railing').map(t => [t.id, t.name]);
  dialog(`<form id="wrf"><h2>Heights and work behind this wall</h2><p>The wall is ${num(WR.length, 1)} ft long, from its first end through its corners. Type or paste the heights from the plan: distance or station, top of the wall, ground in front.</p>
    <table><thead><tr><th>Along the wall</th><th>Top of the wall</th><th>Ground in front</th><th></th></tr></thead><tbody>${WR.rows.map((x, i) => `<tr>${cell(i, 0, 'Distance')}${cell(i, 1, 'Top')}${cell(i, 2, 'Ground')}<td>${WR.rows.length > 1 ? `<button type="button" class="x" data-wrdel="${i}" aria-label="Delete row ${i + 1}">×</button>` : ''}</td></tr>`).join('')}</tbody></table>
    <p><button type="button" class="sh-btn sm" id="wradd">Add a row</button></p>
    ${row(`${esc(WR.level)} is at`, `<span><input type="text" data-wo="zero" value="${esc(WR.zero)}" style="width:96px"> in the plan’s heights, such as 412.5</span>`)}
    ${row('Wall', `<select data-wo="type">${op(retTypes().map(t => [t.id, t.name]), WR.type)}</select>`)}${row('In the ground at least', `<input type="text" data-wo="bury" value="${esc(WR.bury)}" style="width:96px">`)}
    ${row('On top where it holds over 30 in', `<select data-wo="rail">${op([['', 'Nothing'], ...rails], WR.rail)}</select>`)}
    ${row('Behind it', `<select data-wo="work">${op([['', 'Not counted'], ['cut', 'Cut into the bank: dig and backfill'], ['fill', 'New earth placed behind it: backfill']], WR.work)}</select>`)}
    ${WR.work === 'cut' ? row('Bank cut back', `<span><input type="text" data-wo="slope" value="${esc(WR.slope)}" style="width:96px"> ft for each foot of height</span>`) : ''}
    ${row('Drain', `<label><input type="checkbox" data-wo="drain"${WR.drain ? ' checked' : ''}> pipe along its foot, an outlet every 50 ft</label>`)}${row('Design', `<label><input type="checkbox" data-wo="design"${WR.design ? ' checked' : ''}> an engineer’s sealed design</label>`)}
    <div id="wrsum" aria-live="polite"></div><p class="note">Digging reaches behind the wall by 0.7 of its height for a segmental wall (4 ft at least), 4 ft for a block wall and 2 ft for the others, then goes up at the slope above. Hauling leftover soil is not in the price.${pid ? ` For crews by the day and a full bid, <a href="/walls/?pid=${encodeURIComponent(pid)}" target="_blank" rel="noopener">the retaining wall window</a> takes these walls over.` : ''}</p>
    <div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary" id="wrok" disabled>Build it</button></div></form>`);
  const f = $('#wrf'); wrSum();
  f.oninput = () => { WR.els = null; $('#wrok').disabled = true; };
  f.onchange = ev => { const t = ev.target, c = t.dataset.wr, o = t.dataset.wo; if (c) { const [i, k] = c.split(':').map(Number); WR.rows[i][k] = t.value.trim(); WR.typed = true; } else if (o === 'zero') { const a = feet(WR.zero), b = feet(t.value); WR.zero = t.value.trim(); if (!WR.typed && Number.isFinite(a) && Number.isFinite(b)) WR.rows = WR.rows.map(x => [x[0], wrShow(feet(x[1]) + b - a), wrShow(feet(x[2]) + b - a)]); } else if (o) { WR[o] = t.type === 'checkbox' ? t.checked : t.value; if (o === 'type') WR.bury = ft(WR.least[WR.type]); } if (o === 'zero' || o === 'type' || o === 'work') { wrDraw(); $(`#wrf [data-wo="${o}"]`)?.focus(); } wrWork(); };
  f.onpaste = ev => { const c = ev.target.dataset?.wr, L = (ev.clipboardData?.getData('text') || '').trim().split(/\r?\n/).map(l => l.trim().split(/\t|\s*,\s*|\s+/).filter(Boolean)).filter(l => l.length >= 3 && l.slice(0, 3).every(x => Number.isFinite(wrStation(x)))); if (!c || !L.length) return; ev.preventDefault(); const s0 = wrStation(L[0][0]), far = wrStation(L[L.length - 1][0]) > WR.length + .5; WR.rows = L.map(l => [wrShow(wrStation(l[0]) - (far ? s0 : 0)), l[1], l[2]]); WR.typed = true; wrDraw(); wrWork(); };
  f.onclick = ev => { const d = ev.target.dataset?.wrdel; if (d != null) { WR.rows.splice(+d, 1); WR.typed = true; wrDraw(); wrWork(); } };
  $('#wradd').onclick = () => { const l = WR.rows[WR.rows.length - 1]; WR.rows.push([wrShow(WR.length), l[1], l[2]]); wrDraw(); const c = $(`#wrf [data-wr="${WR.rows.length - 1}:0"]`); c.focus(); c.select(); };
  f.onsubmit = ev => { ev.preventDefault(); if (!WR.els) return wrWork(); const { els, drop, rep } = WR; $('#dlg').close(); let first; change(m => { m.els = m.els.filter(x => !drop.includes(x.id)); els.forEach(x => { const n = add(m, x); first ||= n.id; }); }); S.sel = new Set([first]); side(); draw(); toast(`${rep.pieces === 1 ? 'The wall is' : `The wall is built in ${rep.pieces} level pieces that step with the heights, and is`} ${num(rep.length)} ft long with ${num(rep.face)} SF of face. Undo takes it back.`); };
}
async function wrWork() {      // the walls and the price for what the window says now
  const ask = WR.ask = (WR.ask || 0) + 1, z = feet(WR.zero), rows = WR.rows.map(x => [wrStation(x[0]), feet(x[1]), feet(x[2])]); WR.els = null; WR.rep = null; WR.err = '';
  if (rows.some(x => x.some(v => v == null || Number.isNaN(v))) || !Number.isFinite(z)) { WR.err = 'Fill in every height, such as 418.5 or 418\'6.'; return wrSum(); }
  WR.busy = true; wrSum(); let r = null, bad = ''; try { r = await api('/api/modeler/wallrun', { json: { model: S.model, pid, id: WR.id, rows, path: WR.path, zero: z, bury: feet(WR.bury) || 0, type: WR.type, rail: WR.rail, work: WR.work, slope: WR.slope, drain: WR.drain, design: WR.design } }); } catch (x) { bad = x.message; }
  if (ask !== WR.ask || !$('#wrf')) return; WR.busy = false; WR.err = bad; if (r) { WR.els = r.els; WR.drop = r.drop; WR.rep = r.report; } wrSum();
}
function wrSum() {
  const q = WR.rep, box = $('#wrsum'); if (!box) return; $('#wrok').disabled = !WR.els;
  box.innerHTML = WR.err ? `<p class="bad" role="alert"><b>${esc(WR.err)}</b></p>` : !q ? '<p>Working out the wall and its price…</p>' : `<p><b>${num(q.length)} ft of wall, ${num(q.face)} SF of face</b>, ${num(q.seen)} SF of it above the ground, at most ${num(q.high, 1)} ft${q.cost ? `. <b>${usd(Math.round(q.cost.total))}</b> at this project’s prices with ${num(q.cost.hours)} labor hours` : ''}.${q.dig ? ` Dig ${num(q.dig)} CY and put ${num(q.refill)} CY back: ${num(q.dig - q.refill)} CY are left over.` : q.refill ? ` ${num(q.refill)} CY of backfill.` : ''}${q.railing ? ` ${num(q.railing)} ft of railing or fence.` : ''}</p>${q.high > 4 && !WR.design ? '<p><b>Walls that hold more than about 4 ft usually need an engineer’s sealed design.</b></p>' : ''}`;
}
function siteBar() {
  const box = `<label>${S.spot ? 'Height of the next spot' : 'Height of the corners'} <input type="text" data-o="gz" value="${esc(S.opt.gz || '')}" placeholder="0" style="width:74px"></label>`;
  return S.spot ? box : box + `<label>Zero above floor <input type="text" data-o="sz" value="${esc(S.opt.sz || '')}" placeholder="0" style="width:74px"></label>`;
}
function siteBarSet(o) { if (o !== 'gz') return false; if (Number.isNaN(feet(S.opt.gz || ''))) { delete S.opt.gz; toast('Type a height such as 2\'6, -1 or 750mm.', true); } options(); return true; }
function siteSpot(p) {      // a click on the plan while spot heights are added
  const e = E[S.spot]; if (!e) { S.spot = null; return options(); }
  if (!inside(p, e.poly)) return toast('Click inside the ground. To change a corner, type its height on the right.', true);
  if ([...e.poly, ...(e.spots || [])].some(q => D(p, q) < .25)) return toast('There is a height at that place already.', true);
  change(() => { (e.spots ||= []).push([r3(p[0]), r3(p[1]), r3(gzNow())]); }); S.sel = new Set([e.id]); side();
}
function siteSpots(e) { setTool('shape'); S.spot = e.id; S.sel = new Set([e.id]); options(); side(); draw(); toast('Type a height above, then click where the ground has it. Esc ends.'); }
function siteDraw(id, r, on) {
  const p = r.plan, t = S.T[E[id].type]; g.beginPath(); path(p.poly); g.fillStyle = t.color; g.globalAlpha = .13; g.fill(); g.globalAlpha = 1;
  g.beginPath(); for (const [a, b] of p.lines || []) { g.moveTo(...X(a)); g.lineTo(...X(b)); } g.strokeStyle = on ? P.sel : P.soft; g.lineWidth = .8; g.stroke();
  g.beginPath(); path(p.poly); g.setLineDash([9, 4, 2, 4]); g.strokeStyle = on ? P.sel : P.ink; g.lineWidth = on ? 2 : 1.1; g.stroke(); g.setLineDash([]);
  if (V.s < 1.2 && !on) return; g.fillStyle = on ? P.sel : P.ink; g.font = '11px Inter, system-ui, sans-serif'; g.textAlign = 'left'; g.textBaseline = 'middle';
  for (const s of p.spots || []) { const q = X(s); g.beginPath(); g.moveTo(q[0] - 4, q[1]); g.lineTo(q[0] + 4, q[1]); g.moveTo(q[0], q[1] - 4); g.lineTo(q[0], q[1] + 4); g.strokeStyle = on ? P.sel : P.ink; g.lineWidth = 1.2; g.stroke(); if (V.s >= 2.2 || on) g.fillText(hgt(s[2]), q[0] + 6, q[1] - 7); }
}
function lotDraw(r, t, on) {      // stalls, trees and the like on the plan
  const p = r.plan; if (p.sym && V.s > 3) return figure(p.sym, t.color, on, false); g.beginPath(); path(p.poly); if (t.draw === 'stall') { if (on) { g.fillStyle = P.sel; g.globalAlpha = .18; g.fill(); g.globalAlpha = 1; } g.beginPath(); } else { g.fillStyle = t.color; g.globalAlpha = .6; g.fill(); g.globalAlpha = 1; }
  for (const [a, b] of p.mark) { g.moveTo(...X(a)); g.lineTo(...X(b)); } g.strokeStyle = on ? P.sel : P.ink; g.lineWidth = on ? 2 : 1; g.stroke();
}
function canopies() {      // what stands open over this level is dashed on its plan
  const hi = above(S.level); if (!hi || !S.sol || S.hideKinds.has('Roofs')) return; for (const e of S.model.els) { const p = S.sol.els[e.id]?.plan?.poly; if (e.kind !== 'roof' || !/^R-CANOPY/.test(e.type) || e.level !== hi.id || !p || S.hid.has(e.id)) continue; g.beginPath(); path(p); g.setLineDash([9, 5]); g.lineWidth = 1.2; g.strokeStyle = S.sel.has(e.id) ? P.sel : P.soft; g.stroke(); g.setLineDash([]); }
}
// A canopy over paving stands high enough for a truck: 13 ft 6 in is the height most states allow on the road, and a foot more
const TRUCK = 14.5, overDrive = poly => S.model.els.some(e => e.kind === 'shape' && e.type === 'Z-PAVE' && e.phase !== 'demo' && inside(core(poly), e.poly));
const siteHit = (p, e, r) => e.poly.some((q, i) => nearest(p, e.poly[(i || e.poly.length) - 1], q).d < r) || (e.spots || []).some(s => D(p, s) < r * 1.4);
function siteProps(e) {
  const r = S.sol?.els[e.id], n = e.poly.length, pads = S.model.els.filter(x => x.kind === 'shape' && S.T[x.type]?.pad && S.sol?.els[x.id]), sum = k => pads.reduce((a, x) => a + (S.sol.els[x.id].q[k] || 0), 0) / 27;
  const one = (name, i, v, del) => `<tr><td>${name}</td><td><input type="text" data-p="s.gh:${i}" value="${esc(hgt(v))}" aria-label="Height of ${name.toLowerCase()}" style="width:86px"></td><td>${del ? `<button class="x" data-a="spotdel" data-i="${i - n}" aria-label="Delete ${name.toLowerCase()}">×</button>` : ''}</td></tr>`;
  return row('Zero above floor', inp('s.z', hgt(e.z), '0')) + `<table style="margin:8px 0"><thead><tr><th>Ground height</th><th></th><th></th></tr></thead><tbody>${e.poly.map((_, i) => one(`Corner ${i + 1}`, i, (e.edge || [])[i] || 0)).join('')}${(e.spots || []).map((s, i) => one(`Spot ${i + 1}`, n + i, s[2], true)).join('')}</tbody></table>`
    + `<div class="btns"><button class="sh-btn sm" data-a="spots">Add spot heights</button><button class="sh-btn sm" data-a="slabpads">Pads under the slabs on grade</button><button class="sh-btn sm" data-a="restlawn">Lawn on the rest</button></div>`
    + `<p>${r?.plan.step ? `Lines on the plan are ${num(r.plan.step, 1)} ft of height apart. ` : ''}${pads.length ? `The ${pads.length === 1 ? 'pad' : pads.length + ' pads'} on it cut ${num(sum('cut'))} CY and fill ${num(sum('fill'))} CY.` : 'Draw pads, paving, walks and lawn on it with the Ground and site tool: each is cut into this ground or filled up to it, down to its own underside.'}</p>`;
}
const padTable = q => `<div class="qs">${[['Footprint', `${num(q.plan || 0, 1)} SF`], ['Perimeter', ft(q.perimeter || 0)], ['Thickness', ft(q.height || 0)], ['Cut out of the ground', `${num((q.cut || 0) / 27, 1)} CY`], ['Filled up to it', `${num((q.fill || 0) / 27, 1)} CY`], ...(q.curb ? [['Curb', ft(q.curb)]] : [])].map(([a, b]) => `<span>${a}</span><b>${b}</b>`).join('')}</div>`;
// parking stalls: a row that turns its heads to the nearest edge of the paving, 9 ft a stall
const isStall = t => t?.draw === 'stall', stallRow = () => Math.max(1, Math.min(100, Math.round(Number(S.opt.stalls) || 1)));
const stallBar = () => `<label>Stalls in a row <input type="text" data-o="stalls" value="${esc(S.opt.stalls || '')}" placeholder="1" style="width:46px"></label>`;
function stallAt(p, t) {
  let b = null; for (const e of S.model.els) { if (!isPad(e) || !/^Z-PAVE/.test(e.type) || !inside(p, e.poly)) continue; e.poly.forEach((q, i) => { const a = e.poly[(i || e.poly.length) - 1], n = nearest(p, a, q); if (D(a, q) > t.d / 2 && n.d < t.d * 1.1 && (!b || n.d < b.n.d)) b = { a, q, n, e }; }); }
  if (!b) return null; const L = D(b.a, b.q), u = [(b.q[0] - b.a[0]) / L, (b.q[1] - b.a[1]) / L], m = b.a.map((x, i) => x + u[i] * b.n.t * L), s = inside([m[0] - u[1] * .5, m[1] + u[0] * .5], b.e.poly) ? 1 : -1, v = [-u[1] * s, u[0] * s], W = t.w * stallRow();
  let k = b.n.t * L; if (W <= L) k = Math.max(W / 2, Math.min(L - W / 2, k));      // the whole row stays along the edge
  return { p: b.a.map((x, i) => r3(x + u[i] * k + v[i] * t.d / 2)), rot: ((Math.round(Math.atan2(-v[1], -v[0]) * 1800 / Math.PI) / 10 - 90) % 360 + 360) % 360, kind: 'on' };
}
// how high the ground stands at a place, from its drawn triangles; null off the ground
function groundAt(p) {
  let best = null; for (const e of S.model.els) { const M = isGround(e) && mesh[e.id]; if (!M) continue;
    for (const { tri: m } of M.parts) for (let i = 0; i < m.length; i += 9) {
      const [ax, ay, az, bx, by, bz, cx, cy, cz] = m.subarray(i, i + 9), d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy); if (Math.abs(d) < 1e-6) continue;
      const u = ((by - cy) * (p[0] - cx) + (cx - bx) * (p[1] - cy)) / d, v = ((cy - ay) * (p[0] - cx) + (ax - cx) * (p[1] - cy)) / d; if (u < -1e-5 || v < -1e-5 || u + v > 1 + 1e-5) continue;
      const z = u * az + v * bz + (1 - u - v) * cz; if (best == null || z > best) best = z; } }
  return best;
}
// a retaining wall drawn by hand: its foot 8 in under the lower end of the ground, 4 ft of face unless a height is typed
function holdAt(a, b, h, foot) { const g = [a, b].map(groundAt).filter(z => z != null), z = g.length ? Math.min(...g) - lev(S.level).elev : 0; return { base: r3(foot ?? z - .667), height: r3(h || 4.667) }; }
const LIES = [['1', 'On the ground, as it slopes'], ['', 'Flat, at one height']], opts = (a, v) => a.map(([x, n]) => `<option value="${x}"${x === v ? ' selected' : ''}>${n}</option>`).join('');
// a new pad: paving, walks and lawn lie on the ground unless told otherwise, a building pad is flat with its top 4 in under the floor
const padLies = () => S.model.els.some(isGround) && (S.opt.slie ?? (S.T[S.pick.shape].lies ? '1' : '')) === '1';
const padDeep = () => zNow('sh') > 0 ? zNow('sh') : S.T[S.pick.shape].deep || 1;
const padFoot = () => zNow('sz') ?? (S.pick.shape === 'Z-PAD' ? -1 / 3 : 0) - padDeep();
const padOpt = () => ({ kind: 'shape', type: S.pick.shape, level: S.level, form: 'pull', h: r3(padDeep()), z: r3(padFoot()), ...(padLies() ? { lies: true } : {}) });
const padBar = () => `<label>Thickness <input type="text" data-o="sh" value="${esc(S.opt.sh || '')}" placeholder="${esc(ft(S.T[S.pick.shape].deep || 1))}" style="width:74px"></label>${S.model.els.some(isGround) ? `<label>Lies <select data-o="slie">${opts(LIES, padLies() ? '1' : '')}</select></label>` : ''}${padLies() ? '' : `<label>Underside above floor <input type="text" data-o="sz" value="${esc(S.opt.sz || '')}" placeholder="${esc(ft(padFoot()))}" style="width:74px"></label>`}`;
const CURB = [['', 'None'], ['concrete', 'Concrete curb'], ['asphalt', 'Asphalt curb']];
const padForm = e => row('Thickness', inp('s.h', ft(e.h))) + row('Lies', `<select data-p="s.lies">${opts(LIES, e.lies ? '1' : '')}</select>`) + (e.lies ? '' : row('Underside above floor', inp('s.z', ft(e.z), '0'))) + (/^Z-(PAVE|WALK)/.test(e.type) || e.curb ? row('Curb', `<select data-p="s.curb">${opts(CURB, e.curb || '')}</select>`) : '') + (e.holes?.length ? row('Openings', `<span>${e.holes.length} <button class="lnk" data-a="noholes">Remove all</button></span>`) : '') + padProps(e);
const padProps = e => isPad(e) ? `${row('Make it larger all round by', inp('s.grow', '', "such as 6'"))}${e.lies ? '' : `<div class="btns"><button class="sh-btn sm" data-a="retain">${S.model.els.some(x => x.holds === e.id) ? 'Redo the retaining walls' : 'Retaining walls round it'}</button></div>`}` : '';
const spread = P => Math.abs(P.reduce((a, p, i) => { const q = P[(i + 1) % P.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2;
function sideOut(P, d) {      // every side of an outline moved out by d, corners joined again
  const s = P.reduce((a, p, i) => { const q = P[(i + 1) % P.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0) > 0 ? 1 : -1, L = P.map((p, i) => { const q = P[(i + 1) % P.length], l = D(p, q) || 1, u = [(q[0] - p[0]) / l, (q[1] - p[1]) / l]; return { p: [p[0] + u[1] * d * s, p[1] - u[0] * d * s], u }; });
  return P.map((_, i) => { const a = L[(i || P.length) - 1], b = L[i], x = a.u[0] * b.u[1] - a.u[1] * b.u[0]; if (Math.abs(x) < 1e-6) return b.p.map(r3); const t = ((b.p[0] - a.p[0]) * b.u[1] - (b.p[1] - a.p[1]) * b.u[0]) / x; return [r3(a.p[0] + a.u[0] * t), r3(a.p[1] + a.u[1] * t)]; });
}
function siteField(e, k, v) {      // a height typed on the right
  const i = +k.slice(3), n = feet(v), m = e.poly.length; if (n == null || Number.isNaN(n)) { toast('Type a height such as 2\'6, -1 or 750mm.', true); return side(); }
  change(() => { if (i < m) { e.edge = e.poly.map((_, j) => (e.edge || [])[j] || 0); e.edge[i] = r3(n); } else e.spots[i - m][2] = r3(n); });
}
function siteSpotDel(e, i) { change(() => { e.spots.splice(i, 1); if (!e.spots.length) delete e.spots; }); }
function siteLawn(e) {      // one lawn over the whole lot: it stops at buildings, paving and walks by itself
  if (S.model.els.some(x => x.kind === 'shape' && S.T[x.type]?.rest && x.lies && x.over === e.id)) return toast('This ground already has its lawn. It fits itself to what you draw.', true);
  change(m => { S.sel = new Set([add(m, { kind: 'shape', type: 'Z-LAWN', level: e.level, form: 'pull', poly: clone(e.poly), h: S.T['Z-LAWN'].deep, z: r3((e.z || 0) - S.T['Z-LAWN'].deep), lies: true, over: e.id }).id]); }); side(); toast('The lawn covers the lot and stops at buildings, paving and walks, also at those you draw later.');
}
const digSlabs = l => lev(l).elev <= -4 && above(l) ? S.model.els.filter(f => f.kind === 'floor' && f.level === l && !f.phase && onGround(S.T[f.type]) && S.sol?.els[f.id] && !S.model.els.some(x => x.kind === 'shape' && S.T[x.type]?.pad && x.phase !== 'demo' && (x.from === f.id || x.poly && inside(core(f.poly), x.poly)))) : [];      // basement slabs whose digging is not counted yet
function digOut(l) {      // the pit of a basement: flat ground round the building where none is drawn, and a pad under the slab, 2 ft past the new walls
  const slabs = digSlabs(l), up = above(l), room = 2, base = 1 / 3; if (!slabs.length || !up) return; const low = houseLike() ? 2 / 3 : 0, bare = !S.model.els.some(isGround);
  const stood = S.model.els.filter(w => w.kind === 'wall' && (w.level === l || w.level === up.id) && w.phase === 'old' && w.a);
  change(m => {
    if (bare) { const P = m.els.filter(w => w.kind === 'wall' && w.a).flatMap(w => [w.a, w.b]), x = P.map(p => p[0]), y = P.map(p => p[1]), a = [Math.min(...x) - 20, Math.min(...y) - 20], b = [Math.max(...x) + 20, Math.max(...y) + 20]; add(m, { kind: 'shape', type: 'Z-GROUND', level: up.id, form: 'ground', poly: [a, [b[0], a[1]], b, [a[0], b[1]]].map(p => p.map(r3)), edge: [0, 0, 0, 0], z: r3(-low) }); }
    for (const f of slabs) { const free = f.poly.map((p, i) => { const q = f.poly[(i + 1) % f.poly.length], c = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]; return stood.some(w => nearest(c, w.a, w.b).d < 1) ? 0 : room; }); add(m, { kind: 'shape', type: 'Z-PAD', level: l, form: 'pull', poly: swell(f.poly, free), h: base, z: r3(S.sol.els[f.id].z[0] - lev(l).elev - base), from: f.id }); }
  });
  toast(`The pit goes 2 ft past the new walls and down to the stone under the slab.${bare ? ` The ground is taken as flat${low ? `, ${ft(low)} below ${up.name}` : ` at ${up.name}`}: to change it, select it and type its heights.` : ''} Sloping the banks, shoring and the fill outside the walls are not counted.`);
}
function swell(P, by) {      // an outline with each side moved outward by its own distance
  const n = P.length, s = P.reduce((t, a, i) => { const b = P[(i + 1) % n]; return t + a[0] * b[1] - b[0] * a[1]; }, 0) > 0 ? 1 : -1, L = P.map((a, i) => { const b = P[(i + 1) % n], l = D(a, b) || 1, u = [(b[0] - a[0]) / l, (b[1] - a[1]) / l]; return { p: [a[0] + u[1] * s * by[i], a[1] - u[0] * s * by[i]], u }; });
  return P.map((p, i) => { const a = L[(i + n - 1) % n], b = L[i], k = a.u[0] * b.u[1] - a.u[1] * b.u[0]; if (Math.abs(k) < .02) return b.p.map(r3); const t = ((b.p[0] - a.p[0]) * b.u[1] - (b.p[1] - a.p[1]) * b.u[0]) / k; return [r3(a.p[0] + a.u[0] * t), r3(a.p[1] + a.u[1] * t)]; });
}
function sitePads(e) {      // a pad under every slab on the ground, on whatever level it lies (a basement slab too), down to the underside of its stone
  const base = 1 / 3, made = [], have = S.model.els.filter(x => x.kind === 'shape' && S.T[x.type]?.pad);
  const slabs = S.model.els.filter(f => f.kind === 'floor' && !f.phase && (S.T[f.type].cost || []).some(c => /^(CONC-SOG|SLAB-BASE)/.test(c[0])) && !have.some(x => x.from === f.id));
  if (!slabs.length) return toast(have.length ? 'Every slab on the ground has its pad.' : 'There is no slab on the ground yet. Draw the floor first, or draw a pad with the Ground and site tool.', true);
  change(m => { for (const f of slabs) { const r = S.sol.els[f.id], under = r.z[0] - lev(f.level).elev; made.push(add(m, { kind: 'shape', type: 'Z-PAD', level: f.level, form: 'pull', poly: clone(f.poly), h: base, z: r3(under - base), from: f.id }).id); } });
  S.sel = new Set(made); side(); toast(`${made.length === 1 ? 'A pad' : made.length + ' pads'} went in under the slab${made.length === 1 ? '' : 's'}, 4 in below for the stone. The cut and fill are on the Estimate tab.`);
}
