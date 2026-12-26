/* More ways to change what is selected in the building modeler: repeat it in a row or around a circle, rotate it by any angle,
   split a wall in two, bring two walls to a corner, make a parallel copy, and line several objects up or space them evenly. Loaded before app.js, which owns the model and the helpers used here. */
'use strict';
const editPts = e => e.a ? [e.a, e.b] : [...pts0(e), ...lidPts(e), ...(e.holes || []).flat(), ...(e.pts || []), ...(e.spots || []), ...(e.faces || []).flat(), ...(e.dormers || []).map(y => y.p)];
const editSel = () => [...S.sel].map(i => E[i]).filter(Boolean);
const editLen = s => { const t = String(s || '').trim(), neg = /^[-−]/.test(t), n = feet(t.replace(/^[-−+]\s*/, '')); return t === '' ? 0 : neg ? -n : n; };   // a length that may point left or down
const straight = e => e && e.kind === 'wall' && !e.bulge;
// The buttons this file adds under what is selected
function editActs(e) {
  const es = editSel(), two = es.length === 2 && es.every(straight) && es[0].level === es[1].level;
  return `<button class="sh-btn sm" data-a="repeat">Repeat</button>${cookLine(es).length ? '<button class="sh-btn sm" data-a="hood">Put a hood over it</button>' : ''}${isLift(e) ? '<button class="sh-btn sm" data-a="shaft">Walls round the shaft</button>' : ''}${e?.host || e?.stair ? '' : '<button class="sh-btn sm" data-a="rotby">Rotate by an angle</button>'}${es.length === 1 && straight(e) ? '<button class="sh-btn sm" data-a="splitw">Split</button>' : ''}${two ? '<button class="sh-btn sm" data-a="corner">Bring to a corner</button>' : ''}${es.length === 1 && e?.a && !e.host && !e.bulge ? '<button class="sh-btn sm" data-a="offs">Parallel copy</button>' : ''}${es.filter(x => !x.host && !x.stair).length > 1 ? '<button class="sh-btn sm" data-a="lineup">Line up</button>' : ''}<button class="sh-btn sm" data-a="partcost">What it costs</button><button class="sh-btn sm" data-a="altnew">Save as an alternate</button>`;
}

// ---- rotate by any angle, about the middle of what is selected
const editBox = es => { const P = es.flatMap(e => pts0(e)), xs = P.map(p => p[0]), ys = P.map(p => p[1]); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
const editMid = es => { const b = editBox(es); return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; };
function rotateSel(deg, es = editSel(), c = null) {
  es = es.filter(e => e && !e.host && !e.stair); if (!es.length || !deg) return false; c ||= editMid(es);
  const a = deg * Math.PI / 180, co = Math.cos(a), si = Math.sin(a), turn = v => (((v || 0) + deg) % 360 + 360) % 360;
  return change(() => { for (const e of es) {
    for (const p of editPts(e)) { const x = p[0] - c[0], y = p[1] - c[1]; p[0] = r3(c[0] + x * co - y * si); p[1] = r3(c[1] + x * si + y * co); }
    if (e.kind === 'shape') { if (e.fall || e.p) e.dir = turn(e.dir); } else if (e.kind === 'stair' || e.kind === 'roof' && e.shape === 'slope') e.dir = turn(e.dir); else if (e.p && e.kind !== 'room') e.rot = turn(e.rot);
  } });
}
function rotateAsk() {
  if (!editSel().some(e => !e.host && !e.stair)) return toast('Doors, windows and railings turn with what they belong to. Select the wall or the stair.', true);
  dialog(`<form id="rf"><h2>Rotate by an angle</h2><p>What is selected turns about its middle. A positive angle turns it to the left, as the hands of a clock run backward.</p>${row('Angle, degrees', '<input type="text" id="ra" value="45" inputmode="decimal" required>')}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Rotate</button></div></form>`); $('#ra').select();
  $('#rf').onsubmit = ev => { ev.preventDefault(); const d = Number($('#ra').value.replace(',', '.').replace('°', '')); if (!Number.isFinite(d) || Math.abs(d) > 360) return toast('Type an angle between -360 and 360.', true); $('#dlg').close(); rotateSel(d); };
}

// ---- repeat in a row: copies at an even step. Doors and windows on their own repeat along their wall
function repeatSel(n, dx, dy, ring) {      // ring: { c: the middle of the circle, deg: the angle between copies }
  const es = editSel(); if (!es.length || !(n >= 1)) return 0; let made = 0; const u = S.undo.length;
  if (es.every(e => e.host)) {
    change(m => { for (const e of es) { const w = E[e.host], L = wLen(w), hw = (e.w || S.T[e.type].w) / 2; for (let k = 1; k <= n; k++) { const at = r3(e.at + dx * k); if (at < hw - .01 || at > L - hw + .01) break; if (m.els.some(o => o.host === e.host && Math.abs(o.at - at) < hw + (o.w || S.T[o.type].w) / 2 - .01)) continue; const x = clone(e); delete x.id; delete x.mark; x.at = at; add(m, x); made++; } } });
    return made;
  }
  const ids = new Set(es.map(e => e.id)); for (const e of S.model.els) if (owner(e) && ids.has(owner(e))) ids.add(e.id);
  const list = clone(S.model.els.filter(e => ids.has(e.id) && (!owner(e) || ids.has(owner(e))))).sort((a, b) => (owner(a) ? 1 : 0) - (owner(b) ? 1 : 0)), lvl = e => e.level || list.find(x => x.id === owner(e))?.level || S.level;
  const by = {}; for (const e of list) (by[lvl(e)] ||= []).push(e); const all = [];
  for (let k = 1; k <= n; k++) for (const l in by) { const got = put(by[l], l, ring ? [0, 0] : [dx * k, dy * k]); if (ring) rotateSel(ring.deg * k, got.map(i => E[i]), ring.c); made += got.length; all.push(...got); }
  if (S.undo.length > u + 1) S.undo.splice(u + 1);       // one Undo takes the whole row back
  S.sel = new Set([...es.map(e => e.id), ...all]); refresh(); return made;
}
function repeatAsk(round) {
  const es = editSel(); if (!es.length) return; const hosted = es.every(e => e.host); if (!hosted && es.every(e => e.host || e.stair)) return toast('Select the stair with its railings, or the wall with its doors.', true);
  if (round === true && !hosted) return ringAsk(es);
  dialog(`<form id="pf"><h2>Repeat in a row</h2><p>${hosted ? 'Each copy stands this far along its wall from the one before. Copies that would run past the end of the wall, or into another door or window, are left out.' : 'Each copy is moved by the same step from the one before. Use a minus sign to go left or down.'}</p>${row('How many copies', '<input type="text" id="pn" value="3" inputmode="numeric" required>')}${hosted ? row('Step along the wall', '<input type="text" id="px" value="6\'" required>') : row('Step to the right', '<input type="text" id="px" value="20\'">') + row('Step up the plan', '<input type="text" id="py" value="0">')}<div class="ft">${hosted ? '' : '<button type="button" class="sh-btn" id="pr" style="margin-right:auto">Around a circle instead</button>'}<button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Repeat</button></div></form>`); $('#pn').select();
  if ($('#pr')) $('#pr').onclick = () => repeatAsk(true);
  $('#pf').onsubmit = ev => { ev.preventDefault(); const n = Number($('#pn').value), dx = editLen($('#px').value), dy = hosted ? 0 : editLen($('#py').value);
    if (!Number.isInteger(n) || n < 1 || n > 200) return toast('Type how many copies, from 1 to 200.', true); if (Number.isNaN(dx) || Number.isNaN(dy) || !dx && !dy) return toast('Type the step as a length, such as 20\' or 6\' 8".', true);
    if (n * es.length > 2000) return toast('That would make more than 2,000 objects. Repeat fewer at a time.', true);
    $('#dlg').close(); const made = repeatSel(n, dx, dy); toast(made ? `${made} ${made === 1 ? 'copy' : 'objects'} added. Undo takes them back.` : 'No copy fits on the wall at that step.', !made); };
}

// ---- split a straight wall in two
function splitWall(w, s) {
  const L = wLen(w); if (!straight(w) || !(s > .25) || !(s < L - .25)) return 'Pick a place at least 3 in from each end of the wall.';
  const ops = S.model.els.filter(e => e.host === w.id); if (ops.some(e => Math.abs(e.at - s) < (e.w || S.T[e.type].w) / 2 + .05)) return 'A door or window stands there. Split the wall beside it.';
  const p = [r3(w.a[0] + (w.b[0] - w.a[0]) * s / L), r3(w.a[1] + (w.b[1] - w.a[1]) * s / L)];
  change(m => { cutWall(m, w.id, s, p); });
  return '';
}
function cutWall(m, id, s, p) {      // the wall ends s feet along, at p, and a second one like it goes on from there with its doors and windows
  const me = m.els.find(e => e.id === id), x = clone(me); delete x.id; delete x.mark; delete x.panels; x.a = [...p]; const n = add(m, x); me.b = [...p]; delete me.panels; for (const e of m.els) if (e.host === id && e.at > s) { e.host = n.id; e.at = r3(e.at - s); } return n;
}
// The stretch of a wall between the walls that meet it on either side of a place d feet along: [from, to], or null when nothing meets it
function runBetween(w, d) {
  if (!straight(w)) return null; const L = wLen(w), u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L], half = S.T[w.type].thick / 24 + .3, ops = S.model.els.filter(e => e.host === w.id), at = [];
  for (const x of S.model.els) if (x.kind === 'wall' && x.id !== w.id && x.level === w.level && x.phase !== 'demo' && !S.T[x.type].retain) for (const q of [x.a, x.b]) { const v = [q[0] - w.a[0], q[1] - w.a[1]], s = v[0] * u[0] + v[1] * u[1]; if (s > .5 && s < L - .5 && Math.abs(v[1] * u[0] - v[0] * u[1]) < half) at.push(r3(s)); }
  const ok = at.filter(s => !ops.some(e => Math.abs(e.at - s) < (e.w || S.T[e.type].w) / 2 + .05)), from = Math.max(0, ...ok.filter(s => s < d)), to = Math.min(L, ...ok.filter(s => s > d)); return from > 0 || to < L ? [from, to] : null;
}
function splitAsk(w) {
  if (!straight(w)) return toast('Only a straight wall can be split.', true); const L = wLen(w);
  dialog(`<form id="sf"><h2>Split this wall</h2><p>The wall is ${ft(L)} long. It becomes two walls that meet at the place you give, each with its own doors and windows, so one part can get another type or height.</p>${row('Distance from its start', `<input type="text" id="sa" value="${esc(ft(L / 2))}" required>`)}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Split</button></div></form>`); $('#sa').select();
  $('#sf').onsubmit = ev => { ev.preventDefault(); const s = feet($('#sa').value); if (Number.isNaN(s)) return toast('Type the distance as a length, such as 12\' 6".', true); const bad = splitWall(w, s); if (bad) return toast(bad, true); $('#dlg').close(); toast('The wall is now two walls.'); };
}

// ---- bring two straight walls to the corner where their lines cross: each is made longer or cut back
function cornerWalls() {
  const es = editSel(); if (es.length !== 2 || !es.every(straight) || es[0].level !== es[1].level) return toast('Select two straight walls on the same level.', true);
  const [a, b] = es, d1 = [a.b[0] - a.a[0], a.b[1] - a.a[1]], d2 = [b.b[0] - b.a[0], b.b[1] - b.a[1]], den = d1[0] * d2[1] - d1[1] * d2[0];
  if (Math.abs(den) < 1e-6 * Math.hypot(...d1) * Math.hypot(...d2) + 1e-9 || Math.abs(den) / (Math.hypot(...d1) * Math.hypot(...d2)) < .02) return toast('These walls run the same way, so they never meet.', true);
  const t = ((b.a[0] - a.a[0]) * d2[1] - (b.a[1] - a.a[1]) * d2[0]) / den, X = [r3(a.a[0] + d1[0] * t), r3(a.a[1] + d1[1] * t)];
  const far = Math.max(...es.map(w => Math.min(D(w.a, X), D(w.b, X)))); if (far > 300) return toast('Their lines cross more than 300 ft away. Draw the corner instead.', true);
  const did = change(() => { for (const w of es) { const k = D(w.a, X) < D(w.b, X) ? 'a' : 'b'; if (D(w[k], X) > .001) stretch(w, k, [...X]); } });
  toast(did ? 'The two walls now meet at a corner.' : 'These walls already meet there.');
}

// ---- repeat around a circle: copies turned about a middle point that is given from the middle of what is selected
function ringAsk(es) {
  dialog(`<form id="gf"><h2>Repeat around a circle</h2><p>The copies go around a middle point, each turned by the same angle from the one before. Say where that point is, measured from the middle of what is selected.</p>${row('How many in all', '<input type="text" id="gn" value="6" inputmode="numeric" required>')}${row('Middle point, to the right', '<input type="text" id="gx" value="0">')}${row('Middle point, up the plan', '<input type="text" id="gy" value="10\'">')}${row('Over an angle of, degrees', '<input type="text" id="ga" value="360" inputmode="decimal">')}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Repeat</button></div></form>`); $('#gn').select();
  $('#gf').onsubmit = ev => { ev.preventDefault(); const n = Number($('#gn').value), x = editLen($('#gx').value), y = editLen($('#gy').value), a = Number($('#ga').value.replace(',', '.').replace('°', ''));
    if (!Number.isInteger(n) || n < 2 || n > 200) return toast('Type how many there are to be in all, from 2 to 200.', true); if (Number.isNaN(x) || Number.isNaN(y) || !x && !y) return toast('Type where the middle point is, such as 10\' up the plan.', true);
    if (!Number.isFinite(a) || !a || Math.abs(a) > 360) return toast('Type the angle the copies are spread over, up to 360.', true);
    const m = editMid(es.filter(e => !e.host && !e.stair)), step = Math.abs(a) === 360 ? a / n : a / (n - 1);
    $('#dlg').close(); const made = repeatSel(n - 1, 0, 0, { c: [m[0] + x, m[1] + y], deg: step }); toast(`${made} objects added around the circle. Undo takes them back.`); };
}

// ---- a parallel copy of a wall, beam, strip footing or anything drawn from one point to another
function offsetAsk(e) {
  if (!e?.a || e.host || e.bulge) return toast('Select one straight wall, beam or strip footing.', true);
  dialog(`<form id="of"><h2>Parallel copy</h2><p>A copy is made beside this one, the same length, with its doors and windows. The distance is from middle to middle.</p>${row('Distance', '<input type="text" id="od" value="10\'" required>')}${row('Side', '<select id="os"><option value="1">To the left of its direction</option><option value="-1">To the right of its direction</option></select>')}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Copy</button></div></form>`); $('#od').select();
  $('#of').onsubmit = ev => { ev.preventDefault(); const d = feet($('#od').value); if (Number.isNaN(d) || !(d > 0)) return toast('Type the distance as a length, such as 10\'.', true);
    const L = D(e.a, e.b) || 1, k = Number($('#os').value) * d / L; $('#dlg').close(); S.sel = new Set([e.id]); const made = repeatSel(1, -(e.b[1] - e.a[1]) * k, (e.b[0] - e.a[0]) * k); S.sel = new Set([...S.sel].filter(i => i !== e.id)); refresh(); toast(`${made === 1 ? 'The copy is' : `${made} objects are`} in. Undo takes ${made === 1 ? 'it' : 'them'} back.`); };
}

// ---- line several objects up, or space them evenly
function lineUp(how) {
  const es = editSel().filter(e => !e.host && !e.stair); if (es.length < 2) return toast('Select two or more objects that stand on their own.', true);
  const B = es.map(e => editBox([e])), all = editBox(es), ax = 'lcr'.includes(how) || how === 'sx' ? 0 : 1, lo = b => b[ax], hi = b => b[ax + 2], mid = b => (lo(b) + hi(b)) / 2, move = [];
  if (how === 'sx' || how === 'sy') { if (es.length < 3) return toast('Select three or more objects to space them evenly.', true);
    const o = es.map((e, i) => i).sort((i, j) => mid(B[i]) - mid(B[j])), a = mid(B[o[0]]), z = mid(B[o[o.length - 1]]); o.forEach((i, k) => move.push([es[i], a + (z - a) * k / (o.length - 1) - mid(B[i])])); }
  else { const to = { l: all[0], r: all[2], b: all[1], t: all[3], c: (all[0] + all[2]) / 2, m: (all[1] + all[3]) / 2 }[how], at = { l: lo, b: lo, r: hi, t: hi, c: mid, m: mid }[how]; es.forEach((e, i) => move.push([e, to - at(B[i])])); }
  const u = S.undo.length; let n = 0; for (const [e, d] of move) if (Math.abs(d) > .0005) { const v = [0, 0]; v[ax] = d; if (change(() => shift(v, new Set([e.id])))) n++; }
  if (S.undo.length > u + 1) S.undo.splice(u + 1); refresh(); toast(n ? `${n} moved. Undo takes it back.` : 'They already stand that way.');
}
function lineAsk() {
  const b = (k, t) => `<button type="button" class="sh-btn sm" data-lu="${k}">${t}</button>`;
  dialog(`<h2>Line up</h2><p>Each object is moved straight across or straight up the plan. Doors and windows go with their walls.</p><div class="btns">${b('l', 'Left sides')}${b('c', 'Middles, across')}${b('r', 'Right sides')}</div><div class="btns">${b('t', 'Top sides')}${b('m', 'Middles, up and down')}${b('b', 'Bottom sides')}</div><div class="btns">${b('sx', 'Space evenly across')}${b('sy', 'Space evenly up and down')}</div><div class="ft"><button class="sh-btn" data-x>Close</button></div>`);
  $$('[data-lu]').forEach(x => x.onclick = () => { $('#dlg').close(); lineUp(x.dataset.lu); });
}

// ---- what the selected part of the building adds to the estimate: the quick way to price an alternate
async function partCost() {
  const ids = editSel().map(e => e.id); if (!ids.length) return toast('Select walls, floors or anything else that is part of the building.', true);
  toast('Pricing the building with and without it'); let r; try { r = await api('/api/modeler/part', { json: { model: S.model, pid, ids } }); } catch (x) { return toast(x.message || 'That part could not be priced.', true); }
  $('#toast').hidden = true; const share = r.all ? Math.round(r.total / r.all * 1000) / 10 : 0, few = r.rows.slice(0, 40);
  dialog(`<h2>What it costs</h2><p><b>${usd(Math.round(r.total))}</b> for ${num(r.count)} object${r.count === 1 ? '' : 's'}, ${num(r.hours, 1)} labor hours. That is ${num(share, 1)}% of the ${usd(Math.round(r.all))} the building model comes to at this project’s prices, before overhead, profit and job costs.</p>
    <p>This is the building priced with these objects, less the building priced without them, so it is what an alternate that leaves them out would take off. Doors and windows count with their wall.</p>
    <table style="margin-top:8px"><thead><tr><th>Line</th><th>From</th><th class="n">Quantity</th><th class="n">Amount</th></tr></thead><tbody>${few.map(x => `<tr><td>${esc(x.desc)}</td><td>${esc(x.source)}</td><td class="n">${num(x.qty, 1)} ${esc(x.unit)}</td><td class="n">${x.total < 0 ? '-' : ''}${usd(Math.abs(Math.round(x.total)))}</td></tr>`).join('') || '<tr><td colspan="4">Nothing in the estimate changes with these objects. They may have no price, or stand already.</td></tr>'}</tbody></table>
    ${r.rows.length > few.length ? `<p class="note">And ${r.rows.length - few.length} smaller lines.</p>` : ''}${r.rows.some(x => x.total < 0) ? '<p class="note">A line with a minus is work the building needs only when these objects are left out.</p>' : ''}
    <div class="ft"><button class="sh-btn primary" data-x>Close</button></div>`);
}

// ---- alternates: named sets of objects priced apart from the base bid. They are kept in the model (model.alts), go to the
// project with the estimate, and print in the proposal only when the switch on the Estimate page is on (app/bim.py alternates)
const altWord = a => a.kind === 'add' ? 'adds to the bid' : 'comes out of the bid';
const altList = () => { const L = S.model.alts || []; return L.length ? `<section><h3>Alternates</h3>${L.map(a => `<div class="rf" style="display:flex"><button class="lnk" style="flex:1;text-align:left" data-a="altsel" data-i="${esc(a.id)}">${esc(a.name)}, ${a.ids.length} object${a.ids.length === 1 ? '' : 's'}, ${altWord(a)}</button><button class="x" data-a="altdel" data-i="${esc(a.id)}" aria-label="Delete alternate ${esc(a.name)}">×</button></div>`).join('')}<p>Their prices are on the Estimate page.</p></section>` : ''; };
function altAsk() {
  const ids = editSel().map(e => e.id); if (!ids.length) return toast('Select the objects the alternate is about.', true); const n = (S.model.alts || []).length + 1;
  if (n > 40) return toast('A model holds up to 40 alternates.', true);
  dialog(`<form id="af"><h2>Save as an alternate</h2><p>An alternate is a price the client can take or leave. BidLine prices the building with ${ids.length === 1 ? 'this object and without it' : `these ${num(ids.length)} objects and without them`}, and keeps the difference beside the estimate.</p>${row('Name', `<input type="text" id="an" value="Alternate ${n}" maxlength="60" required>`)}${row(ids.length === 1 ? 'This object' : 'These objects', ids.length === 1 ? '<select id="ak"><option value="deduct">Is in the base bid. The alternate leaves it out.</option><option value="add">Is not in the base bid. The alternate adds it.</option></select>' : '<select id="ak"><option value="deduct">Are in the base bid. The alternate leaves them out.</option><option value="add">Are not in the base bid. The alternate adds them.</option></select>')}<p class="note">With the second choice the base bid no longer counts ${ids.length === 1 ? 'this object. It stays' : 'these objects. They stay'} in the drawings and schedules.</p><div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Save</button></div></form>`); $('#an').select();
  $('#af').onsubmit = ev => { ev.preventDefault(); const a = { id: 'al' + Date.now().toString(36), name: $('#an').value.trim() || `Alternate ${n}`, kind: $('#ak').value, ids }; change(m => { (m.alts ||= []).push(a); }); $('#dlg').close(); side(); toast(`${a.name} is saved. Its price is on the Estimate page.`); };
}
const altActs = { altnew: altAsk, altsel: d => { const a = (S.model.alts || []).find(x => x.id === d.i); if (!a) return; S.sel = new Set(a.ids.filter(i => E[i])); if (S.tool !== 'select') setTool('select'); refresh(); },
  altdel: d => change(m => { m.alts = (m.alts || []).filter(x => x.id !== d.i); if (!m.alts.length) { delete m.alts; delete m.alts_print; } }) };
// The card on the Estimate page, and its switch
function altCard(j) {
  if (!j.alts?.length) return ''; const sold = Object.fromEntries((j.alts_sent || []).map(x => [x.id, x.amount])), amt = v => `${v < 0 ? 'Deduct ' : 'Add '}${usd(Math.abs(Math.round(v)))}`;
  return `<div class="card flush" id="altcard" style="margin-top:16px"><div class="card-h"><div><h2>Alternates</h2><p>Prices the client can take or leave. They are not in the total above${j.alts.some(a => a.kind === 'add') ? ', and the objects of an alternate that adds are not in the base bid' : ''}.</p></div><label style="display:flex;gap:7px;align-items:center;white-space:nowrap"><input type="checkbox" id="altprint"${j.alts_print ? ' checked' : ''}> Print them in the proposal</label></div><div class="dt-wrap"><table class="dt"><thead><tr><th>Alternate</th><th class="n">Objects</th><th class="n">Labor hours</th><th class="n">Material and labor</th><th class="n">In the project, with overhead and profit</th></tr></thead><tbody>${j.alts.map(a => `<tr><td class="wrap">${esc(a.name)}</td><td class="n">${num(a.count)}</td><td class="n">${num(a.hours, 1)}</td><td class="n">${amt(a.amount)}</td><td class="n">${a.id in sold ? amt(sold[a.id]) : 'Send to the project first'}</td></tr>`).join('')}</tbody></table></div><p class="note" style="padding:0 16px 12px">${j.alts_print ? 'They print in the proposal and the client files after you send to the project.' : 'They stay out of the proposal and the client files until the box is ticked.'} Send again after a change so the project has the new amounts.</p></div>`;
}
function altWire() { const b = $('#altprint'); if (b) b.onchange = () => { change(m => { if (b.checked) m.alts_print = true; else delete m.alts_print; }); toast(b.checked ? 'Alternates will print in the proposal once you send to the project again.' : 'Alternates stay out of the proposal. Send to the project again to take them out of it.'); }; }

// ---- several of one kind at once: the fields they share, each set for all of them
const MANY = { wall: [['height', 'Height', 'to level above'], ['base', 'Base', '0']], door: [['w', 'Width'], ['h', 'Height']], window: [['w', 'Width'], ['h', 'Height'], ['sill', 'Sill']], room: [['floor', 'Floor'], ['base_f', 'Base'], ['walls', 'Walls'], ['ceiling', 'Ceiling'], ['height', 'Ceiling height', '']],
  column: [['height', 'Height', 'to level above'], ['offset', 'Offset', '0']], footing: [['offset', 'Offset', '0']], floor: [['offset', 'Offset', '0']], beam: [['offset', 'Top above level', '0']], railing: [['height', 'Height']], item: [['z', 'Above floor'], ['rot', 'Rotation, °']] };
const FINISH = new Set(['floor', 'base_f', 'walls', 'ceiling']);
const manyOf = es => es.length > 1 && es.every(e => e && e.kind === es[0].kind) && MANY[es[0].kind] || [];
function manyRows(es) {
  const old = es.some(e => e.kind === 'room' && e.phase === 'old');      // existing rooms get new finishes one at a time, since the old ones come out
  return manyOf(es).filter(([k]) => !(old && FINISH.has(k))).map(([k, name, none]) => {
    const all = new Set(es.map(e => e[k] ?? '')), v = all.size === 1 ? [...all][0] : null, own = new Set(es.map(e => S.T[e.type]?.[k]));
    if (FINISH.has(k)) return row(name, v == null ? fin(k, '').replace('>', '><option selected disabled>Mixed</option>').replace(/( selected)(?!.*disabled)/, '') : fin(k, v));
    return row(name, inp(k, v == null || v === '' ? '' : k === 'rot' ? v : ft(v), v == null ? 'Mixed' : none ?? (own.size === 1 && [...own][0] != null ? (k === 'rot' ? '0' : ft([...own][0])) : k === 'rot' ? '0' : 'by its type')));
  }).join('');
}
function manySet(k, v) {      // true when the field was one of these
  const es = [...S.sel].map(i => E[i]).filter(Boolean); if (es.length !== S.sel.size || !manyOf(es).some(x => x[0] === k)) return false;
  const n = FINISH.has(k) ? v || null : k === 'rot' ? (v === '' ? null : Number(v)) : feet(v); if (Number.isNaN(n)) { toast('Type a length such as 9\' 6".', true); side(); return true; }
  if (['w', 'h', 'height'].includes(k) && n != null && n <= 0) { toast('Type a size above zero.', true); side(); return true; }
  change(() => { for (const e of es) { if (e.kind === 'wall' && k === 'height') { if (e.prof) continue; delete e.top; } if (n == null) delete e[k]; else e[k] = n; } }); return true;
}

// Moves a level to another height, past other levels too. before: what the same step does first
function levelTo(id, n, before) {
  let kept = 0, upTo = ''; change(m => { before?.(m); const up = {}, was = {}; m.levels.forEach((l, i) => { up[l.id] = m.levels[i + 1]?.id; was[l.id] = l.elev; }); const old = [...m.levels], by = n - lev(id).elev; lev(id).elev = n; m.levels.sort((a, b) => a.elev - b.elev);
      for (const e of m.els) if (isRun(e.kind) && Array.isArray(e.zs) && was[e.level] != null) e.zs = e.zs.map(z => { const Z = was[e.level] + z, own = old.filter(l => was[l.id] <= Z + .01).pop() || old[0]; return r3(Z + (own.id === id ? by : 0) - lev(e.level).elev); });      // a riser's end stays at the level it reaches
      const now = {}; m.levels.forEach((l, i) => { now[l.id] = m.levels[i + 1]?.id; });
      for (const e of m.els) if (e.kind === 'wall' && !e.top && !e.height && !e.roof && S.T[e.type]?.ext && now[e.level] === id && up[e.level] && up[e.level] !== id) { e.top = up[e.level]; kept++; upTo = up[e.level]; } });      // a level slipped in between, such as a mezzanine: the outside walls keep their height
    if (kept) toast(`${lev(id).name} now lies between two levels. The ${kept} outside wall${kept > 1 ? 's' : ''} below still run${kept > 1 ? '' : 's'} up to ${lev(upTo).name}; inside walls stop under ${lev(id).name}.`);
}
// ---- a new level: above the others, or between two of them, as for a mezzanine
function levelAsk() {
  const L = S.model.levels, top = L[L.length - 1], pr = L[L.length - 2], name = z => { const i = L.filter(l => l.elev < z).length + 1; let n = `Level ${i}`, k = i; while (L.some(l => l.name === n)) n = `Level ${++k}`; return n; };
  const up = r3(top.elev + (pr ? top.elev - pr.elev : 10)); let own = false;
  dialog(`<form id="lvf"><h2>Add a level</h2><p>The model has ${L.map(l => `${esc(l.name)} at ${ft(l.elev)}`).join(', ')}. A level can also go between two others, as for a mezzanine.</p>${row('Height', `<input type="text" name="z" value="${esc(ft(up))}">`)}${row('Name', `<input type="text" name="n" maxlength="60" value="${esc(name(up))}">`)}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Add level</button></div></form>`);
  const f = $('#lvf'); f.z.focus(); f.z.select(); f.n.oninput = () => { own = true; }; f.z.oninput = () => { const z = feet(f.z.value); if (!own && z != null && !Number.isNaN(z)) f.n.value = name(z); };
  f.onsubmit = ev => { ev.preventDefault(); const z = feet(f.z.value); if (z == null || Number.isNaN(z)) return toast('Type a height such as 10\' or 12\'6.', true); if (L.some(l => Math.abs(l.elev - z) < .5)) return toast('There is a level at this height already.', true);
    const n = f.n.value.trim() || name(z); $('#dlg').close(); const id = freeLevel(S.model); levelTo(id, r3(z), m => m.levels.push({ id, name: n, elev: up })); setLevel(id); };
}
