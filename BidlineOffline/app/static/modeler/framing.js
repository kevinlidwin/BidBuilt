/* Joists and beams: the window that lays out what carries a floor or a flat roof, for the building modeler (app.js). The layout and
   the sizes come from app/bimjoist.py. */
'use strict';
const FR = { opt: {}, at: '', try: 0 };
const frWhat = { joist: 'joist', beam: 'infill beam', wood: 'joist', plank: 'plank', truss: 'truss' };
function frStart(e) {      // the floor or roof the window opens on: what is selected, else the one over this level
  const L = FR.targets, z = lev(S.level).elev;
  return (e && L.find(x => x.id === (e.set || e.id)) || L.find(x => x.z > z + 5 && !x.done) || L.find(x => x.z > z + 5) || L[L.length - 1]).id;
}
async function frameUp(e) {
  let r; try { r = await api('/api/modeler/framing', { json: { model: S.model } }); } catch (x) { return toast(x.message, true); }
  if (!r.targets.length) return toast('There is no roof or upper floor to frame yet. Draw one first.', true);
  FR.targets = r.targets; FR.at = frStart(e); const slow = setTimeout(() => working('Working out the framing and its price. The first time takes up to half a minute.'), 700); try { return await frameShow(); } finally { clearTimeout(slow); }
}
async function frameShow() {
  const me = ++FR.try, o = FR.opt[FR.at] ||= {}, box = $('#dlg'), was = box.open;
  const len = k => { const n = feet(o[k] || ''); return n > 0 ? n : null; }, no = k => o[k] !== undefined && o[k] !== '' && Number(o[k]) >= 0 ? Number(o[k]) : null; let r;
  try { r = await api('/api/modeler/framing', { json: { model: S.model, pid, target: FR.at, across: o.way ? o.way === 'across' : null, oc: len('oc'), span: len('span'), reach: len('reach'), live: no('live'), dead: no('dead'), edge: o.edge || 'auto', inside: o.inside ?? null, pads: o.pads ?? true } }); } catch (x) { return toast(x.message, true); }
  if (me !== FR.try || was && !box.open) return;      // changed again, or closed, while it was worked out
  const q = r.report, w = frWhat[q.family], own = q.family === 'wood' || q.family === 'plank' || q.family === 'truss', W = w[0].toUpperCase() + w.slice(1), old = r.drop.length || E[FR.at]?.frame, n = (k, t) => `${num(k)} ${t}${k === 1 ? '' : t === 'truss' ? 'es' : 's'}`;
  const pick = (k, L) => `<select data-fr="${k}">${L.map(([v, t]) => `<option value="${v}"${(o[k] || '') === v ? ' selected' : ''}>${t}</option>`).join('')}</select>`;
  const txt = (k, ph) => `<input type="text" data-fr="${k}" value="${esc(o[k] || '')}" placeholder="${esc(ph)}" style="width:72px">`, lab = (t, h) => `<label class="fr"><span>${t}</span>${h}</label>`, tick = (k, t, on) => `<label style="display:flex;gap:7px;align-items:center;white-space:nowrap"><input type="checkbox" data-fr="${k}"${on ? ' checked' : ''}> ${t}</label>`;
  $('#toast').hidden = true;
  dialog(`<h2>Lay out joists and beams</h2><div style="display:flex;gap:10px 16px;flex-wrap:wrap;align-items:end">${lab('Frame', `<select id="frat">${r.targets.map(t => `<option value="${esc(t.id)}"${t.id === FR.at ? ' selected' : ''}>${esc(t.name)}, ${num(t.area)} SF</option>`).join('')}</select>`)}
    ${lab(`${W}${w === 'truss' ? 'es' : 's'} run`, pick('way', [['', 'The way that costs less'], ['along', 'Along the long side'], ['across', 'Across the long side']]))}${lab('Widest spacing', txt('oc', ft(q.oc)))}${lab(`Longest ${w}`, txt('span', ft(q.span)))}${lab('Longest beam', txt('reach', ft(q.reach)))}
    ${lab('Live or snow, lb per SF', txt('live', String(q.live)))}${lab('Its own weight, lb per SF', txt('dead', String(q.dead)))}${lab('Outside edge rests on', pick('edge', [['', 'What the wall type allows'], ['walls', 'The outside walls'], ['frame', 'Beams and columns']]))}
    ${tick('inside', 'Inside walls carry it too', q.inside)}${tick('pads', 'Pads under new columns', o.pads ?? true)}</div>
    <table style="margin-top:12px"><thead><tr><th>What goes in</th><th class="n">Pieces</th><th class="n">Feet</th><th class="n">Longest</th></tr></thead><tbody>${own ? `<tr><td>${esc(q.name)}, ${ft(q.oc)} apart</td><td class="n">${num(q.joists)}</td><td class="n">${num(q.feet)}</td><td class="n">${ft(q.longest)}</td></tr>` : ''}${q.rows.map(([t, k, f, l]) => `<tr><td>${esc(t)}</td><td class="n">${num(k)}</td><td class="n">${f ? num(f) : ''}</td><td class="n">${l ? ft(l) : ''}</td></tr>`).join('')}</tbody></table>
    ${q.cost && old && Math.abs(q.cost.total) < 1 ? '<p style="margin-top:12px">The price stays as it is now.</p>' : q.cost ? `<p style="margin-top:12px"><b>${q.cost.total < 0 ? 'Down ' : ''}${usd(Math.abs(Math.round(q.cost.total)))}</b> ${old ? 'against the model as it is, ' : ''}at this project’s prices, ${num(q.cost.hours, 1)} labor hours.${q.other > q.cost.total + 1 && !old ? ` Turned the other way it comes to ${usd(Math.round(q.other))}.` : ''}${q.lb ? ` Steel beams and columns weigh ${num(q.lb)} lb, ${num(q.psf, 1)} lb for each SF.` : ''}</p>` : ''}
    <p>${q.carried === q.edges ? 'The outside walls carry the edges.' : q.carried ? `The outside walls carry ${q.carried} of ${q.edges} sides. The others get beams and columns.` : 'Beams and columns go all around, because the outside walls do not carry a floor or roof.'}${q.stacked?.[0] ? ` ${n(q.stacked[0], 'column')} ${q.stacked[0] === 1 ? 'is' : 'are'} sized for what stands on ${q.stacked[0] === 1 ? 'it' : 'them'} from the levels above as well${q.stacked[1] ? `, with ${n(q.stacked[1], 'larger pad')}` : ''}.` : ''}${own ? ` The price of this ${E[FR.at].kind} includes its ${w}${w === 'truss' ? 'es' : 's'} by the SF, so they are counted here but not priced again.` : ''}</p>
    ${q.notes.map(x => `<p class="wn" style="cursor:default">${esc(x)}</p>`).join('')}${old ? '<p><b>This takes the place of the framing laid out here before</b>, with any change you made to it. Beams and columns you drew yourself stay.</p>' : ''}
    <p class="note">These are sizes for an estimate, from the loads above. ${q.family === 'joist' ? 'The starter price of a joist is by the foot, whatever its depth. ' : ''}Connections, bracing, wind and earthquake are not worked out. A structural engineer has to design the real frame.</p>
    <div class="ft"><button class="sh-btn" data-x>Cancel</button><button class="sh-btn primary" id="frok">Put it in the model</button></div>`);
  $('#frat').onchange = ev => { FR.at = ev.target.value; frameShow(); };
  $$('#dlg [data-fr]').forEach(x => { x.onchange = () => {
    const k = x.dataset.fr, v = x.type === 'checkbox' ? x.checked : x.value.trim(), isLen = ['oc', 'span', 'reach'].includes(k);
    if (v && (isLen && !(feet(v) > 0) || ['live', 'dead'].includes(k) && !(Number(v) >= 0))) { x.value = o[k] || ''; return toast(isLen ? 'Type a length such as 5 or 6\'8.' : 'Type a number such as 30.', true); }
    if (v === '') delete o[k]; else o[k] = v; frameShow(); }; });
  $('#frok').onclick = () => {
    box.close();
    change(m => {
      const gone = new Set(r.drop); m.els = m.els.filter(e => !gone.has(e.id));
      for (const t of r.types) if (!S.T[t.id]) (m.types ||= []).push({ ...t, custom: true });
      const e = m.els.find(x => x.id === FR.at); if (r.frame) e.frame = r.frame; else delete e.frame; r.add.forEach(x => add(m, x)); for (const [i, t] of r.retype || []) { const o = m.els.find(x => x.id === i); if (o) o.type = t; }
    });
    toast(`${own ? `${n(q.joists, w)}${r.add.length ? ' and ' : ''}` : ''}${r.add.length || !own ? `${n(r.add.length, 'piece')} of framing` : ''} went in under ${r.targets.find(t => t.id === FR.at).name}. Select a piece to change it or to lay it out again.`);
  };
}
function frameSee(e) { S.hid[S.hid.has(e.set) ? 'delete' : 'add'](e.set); refresh(); bar3(); }      // the roof or floor over it, out of sight or back
const canFrame = e => (e.kind === 'floor' && !(S.T[e.type].cost || []).some(c => /^(CONC-SOG|SLAB-BASE)/.test(c[0])) || e.kind === 'roof' && (e.shape || S.T[e.type].shape || 'flat') === 'flat') && e.phase !== 'demo';
function frameSide(e) {      // on the right, for a floor, a roof or a piece that was laid out
  const shell = e.set && E[e.set] && S.T[E[e.set].type]?.shell ? E[e.set] : e.kind === 'roof' && S.T[e.type]?.shell && e.phase !== 'demo' ? e : null;
  if (shell) { const has = S.model.els.some(x => x.set === shell.id); return row('Frames apart, at most', `<input type="text" id="shbay" value="${esc(FR.bay || "25'")}">`) + `<div class="btns"><button class="sh-btn sm${has ? '' : ' primary'}" data-a="shell">${has ? 'Place frames again' : 'Place frames'}</button>${has ? `<button class="sh-btn sm" data-a="frameall">Select all of them</button>${e === shell ? '' : `<button class="sh-btn sm" data-a="framesee">${S.hid.has(e.set) ? 'Show' : 'Hide'} the roof</button>`}` : ''}</div>`; }
  if (e.set && E[e.set]) return row('Laid out for', `<span>${esc(S.T[E[e.set].type]?.name || '')}</span>`) + `<div class="btns"><button class="sh-btn sm" data-a="framing">Lay out again</button><button class="sh-btn sm" data-a="frameall">Select all of it</button><button class="sh-btn sm" data-a="framesee">${S.hid.has(e.set) ? 'Show' : 'Hide'} what it carries</button></div>`;
  if (!canFrame(e)) return '';
  return (e.frame ? row(esc(e.frame.name), `<span>${ft(e.frame.oc)} apart</span>`) : '') + '<div class="btns"><button class="sh-btn sm" data-a="framing">Lay out joists and beams</button>' + (S.sol?.els[e.id]?.plan?.open ? '<button class="sh-btn sm primary" data-a="edgerail">Railing along the open edges</button>' : '') + '</div>';
}
function edgeRail(e) {      // a railing along every edge of a floor that has no wall, railing or stair (plan.open, from app/bimedge.py)
  const P = S.sol?.els[e.id]?.plan?.open; if (!P) return; const z = S.sol.els[e.id].z[1], st = S.model.els.filter(x => x.kind === 'stair' && Math.abs((S.sol.els[x.id]?.z[1] ?? 1e9) - z) < 1), near = S.model.els.find(x => x.kind === 'railing' && st.some(y => x.stair === y.id || x.rim === y.id));
  const type = near?.type || typeOf('railing'), off = r3(z - lev(e.level).elev); change(m => { for (const path of P) add(m, { kind: 'railing', type, level: e.level, path: path.map(p => p.map(r3)), ...(Math.abs(off) > .02 ? { offset: off } : {}) }); });
  toast(`${ft(P.reduce((a, p) => a + p.reduce((b, q, i) => b + (i ? D(p[i - 1], q) : 0), 0), 0))} of railing added along the open edges. It leaves the way in from the stair free.`);
}
function accessSide() {      // wheelchair access on the right: what looks too tight (app/bimaccess.py)
  const a = S.model.access && S.sol?.access, k = a?.looked, n = (c, w) => `${num(c)} ${w}${c === 1 ? '' : 's'}`;
  let h = `<section><h3>Wheelchair access <button data-a="access">${S.model.access ? 'Turn off' : 'Check'}</button></h3>`;
  if (!a) return h + `<p>${S.model.access ? 'Checking.' : 'Lists doors, halls, toilet rooms and ramps that look too tight or too steep for a wheelchair, and too few accessible parking stalls, by the measurements of the ADA Standards.'}</p></section>`;
  h += a.rows.map((x, i) => `<button class="wn" data-aw="${i}">${esc(x.text)} <small>ADA ${esc(x.rule)}</small></button>`).join('');
  h += `<p>${a.rows.length ? '' : 'Nothing looks too tight. '}Looked at ${n(k.doors, 'door')}, ${n(k.halls, 'hall')}, ${n(k.toilets, 'toilet room')}, ${n(k.ramps || 0, 'ramp')} and ${n(k.stalls || 0, 'parking stall')}. Halls and toilet rooms are found by their room names.</p>`;
  if (a.house) h += '<p>The ADA does not cover a private house. Use this list if the home should work for a wheelchair.</p>';
  return h + '<p class="note">A list to check, not a code review. Heights, hardware, floor slopes, thresholds, grab bars and the space beside a door’s latch are not looked at, and state or local rules can ask for more. A door’s clear opening is taken as its leaf less 2 in.</p></section>';
}
function accessGo(i) { const x = S.sol.access.rows[i]; S.sel = new Set(x.ids.filter(k => E[k])); if (x.level) S.level = x.level; refresh(); v3.fit?.(p => x.ids.includes(p.key)); }
async function shellUp(e) {      // steel frames under a metal building's roof: columns, rafters and a pier under each column (app/bimmetal.py)
  const id = e.kind === 'roof' ? e.id : e.set, typed = $('#shbay')?.value || "25'", bay = feet(typed); if (!(bay > 0)) return toast('Type the distance between frames, such as 25\'.', true);
  FR.bay = typed; let r; try { r = await api('/api/modeler/shell', { json: { model: S.model, id, bay } }); } catch (x) { return toast(x.message, true); }
  change(m => { m.els = m.els.filter(x => !r.drop.includes(x.id)); r.add.forEach(x => add(m, x)); }); S.sel = new Set([id]); refresh();
  const n = r.add.filter(x => x.kind === 'column').length; toast(`${n / 2} frames: ${n} columns with a pier under each, and the rafters. The roof's price holds the steel.`);
}
function frameAll(e) { const id = e.set || e.id; S.sel = new Set(S.model.els.filter(x => x.set === id).map(x => x.id)); side(); draw(); }
function frameMark(e, r) {      // which way the joists inside a floor run: an arrow with both ends
  const f = e.frame, p = r.plan?.poly; if (!f || !p || V.s < 3.2) return;
  if (f.lines) { g.save(); g.strokeStyle = P.ink; g.globalAlpha = .45; g.lineWidth = .7; g.beginPath(); for (const x of f.lines) { g.moveTo(...X([x[0], x[1]])); g.lineTo(...X([x[2], x[3]])); } g.stroke(); g.restore(); return; }
  const a = f.dir * Math.PI / 180, u = [Math.cos(a), Math.sin(a)], h = Math.min(6, Math.sqrt(r.q.area) / 5), mid = core(p), c = [mid[0] - u[1] * h * .6, mid[1] + u[0] * h * .6], A = X([c[0] - u[0] * h, c[1] - u[1] * h]), B = X([c[0] + u[0] * h, c[1] + u[1] * h]), t = Math.atan2(B[1] - A[1], B[0] - A[0]);
  g.save(); g.strokeStyle = P.ink; g.lineWidth = 1.3; g.beginPath(); g.moveTo(...A); g.lineTo(...B);
  for (const [q, k] of [[A, 1], [B, -1]]) for (const s of [-.45, .45]) { g.moveTo(...q); g.lineTo(q[0] + Math.cos(t + s) * 8 * k, q[1] + Math.sin(t + s) * 8 * k); }
  g.stroke(); g.restore();
}
