/* Ceilings, the phases of a remodel, and sizing drawn runs by flow, for the building modeler (app.js). The quantities come from
   app/bim.py, bimphase.py and bimflow.py. */
'use strict';
// ---------------------------------------------------------------- phases: existing, to be removed, new
const PHASE = { '': 'New', old: 'Existing, stays', demo: 'To be removed' }, PH_RED = '#C8463C';
const phOf = e => { const o = e && owner(e) && E[owner(e)]; return o?.phase === 'demo' ? 'demo' : e?.phase || ''; };
const phased = () => S.model.els.some(e => e.phase && e.kind !== 'room');
const phShown = ph => !(S.phs === 'before' && !ph || S.phs === 'after' && ph === 'demo');       // S.phs: '' everything, 'before' the work or 'after' it
const CEIL_HIDES = new Set(['floor', 'footing', 'stair', 'railing', 'roof']);
// Whether an object is on the plan as it is being looked at: by phase, and floor plan or ceiling plan
function onPlan(e) {
  if (e.kind !== 'room' && !phShown(phOf(e))) return false;
  if (e.kind === 'ceiling') return !!S.clg || S.sel.has(e.id);
  if (!S.clg) return true; if (CEIL_HIDES.has(e.kind)) return S.sel.has(e.id);
  const r = S.sol?.els[e.id]; return !['item', 'shape'].includes(e.kind) || !r?.z || r.z[0] - lev(r.level).elev > 6.5;
}
// The plan's colors for what stands today; what comes out has a shape of its own
function phPens(ph, fn) { if (ph !== 'old') return fn(); const keep = P; P = { ...P, wall: dark() ? '#5B6B76' : '#B3BEC6', ink: P.soft }; try { fn(); } finally { P = keep; } }
function demoShape(r, on) {
  const p = r.plan, col = on ? P.sel : PH_RED; if (!p) return; g.save(); g.setLineDash([6, 4]); g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath();
  if (p.c) { const n = [-p.u[1], p.u[0]], q = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => [p.c[0] + p.u[0] * a * p.w / 2 + n[0] * b * p.t / 2, p.c[1] + p.u[1] * a * p.w / 2 + n[1] * b * p.t / 2]); path(q); g.fillStyle = P.paper; g.fill(); }
  else if (p.poly) { path(p.poly); if (['wall', 'column', 'item', 'stair', 'shape'].includes(r.kind)) { g.globalAlpha = .16; g.fillStyle = col; g.fill(); g.globalAlpha = 1; } }
  else { path(p.path || [p.a, p.b], false); g.lineWidth = Math.max(2, Math.min(5, (p.w || 0) * V.s)); }
  g.stroke(); g.restore();
}
const phaseRow = es => { const v = new Set(es.map(e => e.phase || '')); const o = es.length === 1 && owner(es[0]) && E[owner(es[0])]?.phase === 'demo'; return o ? row('Phase', `<span>Comes out with its ${es[0].host ? 'wall' : 'stair'}</span>`) : row('Phase', `<select data-p="phase">${v.size > 1 ? '<option selected disabled>Mixed</option>' : ''}${Object.entries(PHASE).map(([k, n]) => `<option value="${k}"${v.size === 1 && v.has(k) ? ' selected' : ''}>${n}</option>`).join('')}</select>`); };
function setPhase(es, v) {      // what a wall carries goes along with it when it had the same phase
  const all = new Set(es); for (const e of es) for (const o of S.model.els) if (owner(o) === e.id && (o.phase || '') === (e.phase || '')) all.add(o);
  for (const e of all) if (e.kind === 'room') delete e.redo;
  for (const e of all) if (e.kind === 'grid') continue; else { if (v && !(e.kind === 'room' && v === 'demo')) e.phase = v; else delete e.phase; if (v !== 'old') delete e.skin; }
}
const HUNG = /^(EL|FA|PL)-/;
function hungOn(w, ph) {      // outlets, alarms and fixtures against a wall, on either side, that are in the same phase as it
  const L = D(w.a, w.b), u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L]; if (w.bulge || !(L > 0)) return [];
  return S.model.els.filter(e => { const t = S.T[e.type]; if (e.kind !== 'item' || e.level !== w.level || (e.phase || '') !== ph || !(t.cost || []).some(c => HUNG.test(c[0]))) return false;
    const v = [e.p[0] - w.a[0], e.p[1] - w.a[1]], s = v[0] * u[0] + v[1] * u[1], off = Math.abs(v[0] * -u[1] + v[1] * u[0]); return s > -.1 && s < L + .1 && off < S.T[w.type].thick / 24 + (t.d || 1) / 2 + .3; });
}
function demolish(p) {
  const id = hit(p), e = E[id]; if (!e) return toast('Click a wall, door, ceiling, fixture or anything else that comes out.');
  if (e.kind === 'grid') return; if (e.kind === 'room') { S.sel = new Set([id]); side(); return toast('For a room, tick what comes out of it on the right.'); }
  if (owner(e) && E[owner(e)]?.phase === 'demo') return toast(`It comes out with its ${e.host ? 'wall' : 'stair'}.`);
  if (e.kind === 'wall' && e.phase !== 'demo' && !S.opt.demoall) { const L = wLen(e), u = [(e.b[0] - e.a[0]) / L, (e.b[1] - e.a[1]) / L], cut = runBetween(e, (p[0] - e.a[0]) * u[0] + (p[1] - e.a[1]) * u[1]); if (cut) return demoPart(e, cut, L, u); }
  const was = e.phase || '', hung = e.kind === 'wall' ? hungOn(e, was) : []; change(() => setPhase([e, ...hung], was === 'demo' ? 'old' : 'demo'));
  if (hung.length) toast(was === 'demo' ? `The wall stays, with ${hung.length} item${hung.length > 1 ? 's' : ''} on it.` : `${hung.length} item${hung.length > 1 ? 's' : ''} on this wall come${hung.length > 1 ? '' : 's'} out with it: outlets, alarms or fixtures. Click one to keep it.`);
}
function demoPart(e, [from, to], L, u) {      // only the stretch between the walls that meet it comes out
  const spot = s => [r3(e.a[0] + u[0] * s), r3(e.a[1] + u[1] * s)], ph = e.phase || ''; let hung = [];
  change(m => { let id = e.id; if (to < L) cutWall(m, id, to, spot(to)); if (from > 0) id = cutWall(m, id, from, spot(from)).id; const w = m.els.find(x => x.id === id); hung = hungOn(w, ph); setPhase([w, ...hung], 'demo'); });
  toast(`${ft(to - from)} of this wall come out, between the walls that meet it.${hung.length ? ` ${hung.length} item${hung.length > 1 ? 's' : ''} on it go${hung.length > 1 ? '' : 'es'} too.` : ''} For all ${ft(L)} of it, undo and tick The whole wall in the bar.`);
}
// What stands stays, and its covering or its openings are new: roofing, siding, windows, doors (bimphase.recover prices the covering)
const SKIN = { roof: ['New roofing', /^ROOF-/], wall: ['New siding', /^(BRICK-VEN|FC-SIDING|VINYL-SIDING|MTL-PANEL)$/] };
const skinOk = t => SKIN[t?.kind] && (t.cost || []).some(c => SKIN[t.kind][1].test(c[0]));
function skinRow(es) {
  const k = es[0].kind, v = new Set(es.map(e => e.skin || '')); if (!es.every(e => e.kind === k && e.phase === 'old' && skinOk(S.T[e.type]))) return '';
  const level = k === 'roof' && es.every(e => ['flat', 'shaped'].includes(e.shape || S.T[e.type].shape || 'flat')), l = kindTypes(k).filter(t => skinOk(t) && !(level && (t.cost || []).some(c => /^ROOF-(SHINGLE|METAL)$/.test(c[0])))), seen = {}, name = t => { const c = (t.cost || []).filter(c => SKIN[k][1].test(c[0])).map(c => c[0]).join(); if (seen[c] && !v.has(t.id)) return ''; seen[c] = 1; return k === 'wall' ? (/siding|veneer/.test(t.name) ? t.name.match(/[^,]*(siding|veneer)[^,]*/)[0] : t.name).replace(/ on .*$/, '').trim().replace(/^./, x => x.toUpperCase()) : t.name.replace(/ on .*$/, ''); };
  return row(SKIN[k][0], `<select data-p="skin">${v.size > 1 ? '<option selected disabled>Mixed</option>' : ''}<option value="">None, it stays as it is</option>${l.map(t => [t.id, name(t)]).filter(x => x[1]).map(([i, n]) => `<option value="${esc(i)}"${v.size === 1 && v.has(i) ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select>`);
}
function renewRow(es) { return es.every(e => ['window', 'door', 'item'].includes(e.kind) && e.phase === 'old') ? `<div class="btns"><button class="sh-btn sm" data-a="renew">Replace with ${es.length > 1 ? 'new ones' : 'a new one'}</button></div>` : ''; }
function renew(es) {      // the old one comes out and one like it goes into the same place
  let made = []; change(m => { made = es.map(e => { const x = clone(e); delete x.id; delete x.mark; delete x.phase; const o = m.els.find(y => y.id === e.id); o.phase = 'demo'; return add(m, x).id; }); }); S.sel = new Set(made); side(); draw();
  const ks = new Set(es.map(e => e.kind)), w = ks.size > 1 || ks.has('item') ? '' : es[0].kind; if (!w) return toast(es.length > 1 ? `${es.length} fixtures and cabinets come out and new ones like them go in. Click one to pick another type.` : 'The old one comes out and a new one goes in. Pick another type on the right if you want one.'); toast(`${es.length > 1 ? `${es.length} ${w}s come out and ${es.length} new ones` : `The ${w} comes out and a new one`} go${es.length > 1 ? '' : 'es'} in. Pick another type on the right if you want one.`);
}
const stands = k => S.model.els.filter(e => e.kind === k && e.phase === 'old' && (k === 'window' ? E[e.host]?.phase === 'old' : skinOk(S.T[e.type])));
function renewAll(k) {      // one press for the whole building
  const es = stands(k); if (!es.length) return; if (k === 'window') return renew(es); change(m => { for (const e of m.els) if (es.some(x => x.id === e.id)) e.skin = e.type; }); S.sel = new Set(es.map(e => e.id)); side(); draw();
  toast(k === 'roof' ? 'The old roofing comes off and new goes on. Pick another roofing on the right if you want one.' : `The old siding of ${es.length} walls comes off and new goes on. Pick another siding on the right if you want one.`);
}
const renewBtns = () => [['roof', 'New roofing'], ['wall', 'New siding'], ['window', 'New windows']].filter(([k]) => stands(k).some(e => !e.skin)).map(([k, n]) => `<button class="sh-btn sm" data-a="renew${k}">${n}</button>`).join('');
// The plumbing fixtures, cabinets and appliances that stand in a room
const roomOld = e => { const P = S.sol?.els[e?.id]?.plan?.poly; return P ? S.model.els.filter(x => x.kind === 'item' && x.level === e.level && (x.phase === 'old' || x.phase === 'demo' && !S.model.els.some(y => y.kind === 'item' && !y.phase && y.level === x.level && D(y.p, x.p) < 1)) && ['Plumbing', 'Casework', 'Equipment', 'Bath'].includes(S.T[x.type].sys) && inside(x.p, P)) : []; };
const roomNew = e => { const n = roomOld(e).length; return n ? `<div class="btns"><button class="sh-btn sm" data-a="renewroom" title="The old ones come out and new ones like them go into the same places">New fixtures and cabinets (${n})</button></div>` : ''; };
// Studs and board against the room side of concrete and block walls, as when a basement is finished (bimphase.LINER)
const LINER = [['wood', '2x4 studs, insulated, board'], ['steel', 'Steel studs, insulated, board'], ['strips', 'Furring strips and board']];
const bareWall = w => { const t = S.T[w.type], c = (t?.cost || []).map(x => x[0]); return w.kind === 'wall' && !w.bulge && w.phase !== 'demo' && !t.retain && (t.shell === 'wall' || c.some(x => /^CONC-WALL|^CMU-|^PC-/.test(x)) && !c.some(x => /^WD-WALL|^PART-|^DRY-|^CFMF/.test(x))); };
function linerRow(es) { return es.every(bareWall) ? row('Room side', `<select data-p="liner" title="What goes on the side where rooms are">${linePick(new Set(es.map(e => e.liner || '')))}`) : ''; }
const linePick = v => `${v.size > 1 ? '<option selected disabled>Mixed</option>' : ''}<option value="">Bare</option>${LINER.map(([k, n]) => `<option value="${k}"${v.size === 1 && v.has(k) ? ' selected' : ''}>${n}</option>`).join('')}</select>`;
// The bare walls round a room (concrete, block or a metal building's), seen from inside it
const boardOn = (w, p) => { if (!bareWall(w)) return 0; const k = w.liner || S.model.els.find(r => r.kind === 'room' && r.liner && r.level === w.level && inside(p, S.sol?.els[r.id]?.plan?.poly || []))?.liner; return { wood: 4.5, steel: 4.25, strips: 1.5 }[k] / 12 || 0; };      // how far the board stands in front of a wall
const roomBare = e => { const P = S.sol?.els[e?.id]?.plan?.poly; return P ? S.model.els.filter(w => w.level === e.level && bareWall(w) && !underground(w) && [.1, .3, .5, .7, .9].some(f => { const L = D(w.a, w.b) || 1, n = [-(w.b[1] - w.a[1]) / L, (w.b[0] - w.a[0]) / L], k = S.T[w.type].thick / 24 + .5, p = [w.a[0] + (w.b[0] - w.a[0]) * f, w.a[1] + (w.b[1] - w.a[1]) * f]; return [1, -1].some(s => inside([p[0] + n[0] * k * s, p[1] + n[1] * k * s], P)); })) : []; };
// what stands against a bare wall comes forward with the board that goes on it, and goes back when the board goes
function boardMoves(fn) {
  const on = here().flatMap(o => { const t = o.kind === 'item' && !o.phase && S.T[o.type]; if (!t || !(t.back || spreadKind(t) === 'wall')) return []; let b = null;
    for (const w of here()) if (w.kind === 'wall' && !w.bulge && bareWall(w)) { const n = nearest(o.p, w.a, w.b), off = n.d - S.T[w.type].thick / 24 - boardOn(w, o.p) - (o.d || t.d) / 2; if (n.t > 0 && n.t < 1 && Math.abs(off) < .3 && (!b || n.d < b.n.d)) b = { o, w, n, was: boardOn(w, o.p) }; } return b ? [b] : []; });
  fn(); for (const { o, w, n, was } of on) { const go = boardOn(w, o.p) - was; if (go) o.p = [0, 1].map(i => r3(o.p[i] + (o.p[i] - n.q[i]) / n.d * go)); }
}
const lineRow = e => e.liner || roomBare(e).length ? row('Bare walls', `<select data-p="liner" title="What goes on the concrete, block and metal building walls round this room">${linePick(new Set([e.liner || '']))}`) : '';
const lineMany = es => es.some(e => e.liner || roomBare(e).length) ? row('Bare walls', `<select data-p="liner" title="What goes on the concrete, block and metal building walls round these rooms">${linePick(new Set(es.map(e => e.liner || '')))}`) : '';
const stripRow = e => row('Take out first', ticks('strip', [['floor', 'Floor finish'], ['ceiling', 'Ceiling'], ['walls', 'Wall board']], e.strip)) + (e.strip?.includes('walls') ? row('Walls get', ticks('rebuild', [['board', 'New board'], ['insul', 'Insulation, outside walls']], e.rebuild)) : '') + gutBtn(e) + roomNew(e);
// Everything out of a room that stands: finishes down to the framing, and what stands or hangs in it. The walls, doors, windows and stairs stay
const GUT = ['floor', 'ceiling', 'walls'], inRoom = e => { const P = S.sol?.els[e?.id]?.plan?.poly; return P ? S.model.els.filter(x => x.kind === 'item' && x.level === e.level && x.phase === 'old' && !S.T[x.type].stop && inside(x.p, P)) : []; };
const vaultBtn = e => e.phase !== 'old' && roofOver(e) && !S.model.els.some(x => x.kind === 'ceiling' && x.level === e.level && x.vault && inside(e.p, x.poly)) ? '<div class="btns"><button class="sh-btn sm" data-a="roomvault" title="A vaulted ceiling: it rises with the roof over this room">Slope the ceiling with the roof</button></div>' : '';
const gutBtn = e => e.phase === 'old' && (inRoom(e).length || GUT.some(k => !e.strip?.includes(k))) ? '<div class="btns"><button class="sh-btn sm" data-a="gut" title="Takes out the floor finish, ceiling, wall board, fixtures, cabinets, lights and outlets. The walls, doors and windows stay">Take everything out of this room</button></div>' : '';
function gutRoom(e) {
  const out = inRoom(e); change(() => { e.strip = [...GUT]; e.rebuild = ['board', 'insul']; const on = REDO.map(([k]) => k).filter(k => e[k]); if (on.length) e.redo = on; for (const x of out) x.phase = 'demo'; });
  toast(`The floor finish, the ceiling and the wall board come out${out.length ? `, with ${out.length} fixture${out.length > 1 ? 's' : ''}, cabinet${out.length > 1 ? 's' : ''}, light${out.length > 1 ? 's' : ''} or outlet${out.length > 1 ? 's' : ''}` : ''}. New board, insulation in the outside walls and the finishes named here go in.`);
}
// In a room that stands already only the finishes ticked here are new work. Picking another finish ticks it
const REDO = [['floor', 'Floor'], ['base_f', 'Base'], ['walls', 'Walls'], ['ceiling', 'Ceiling']], ticks = (p, L, on) => `<span>${L.map(([k, n]) => `<label style="margin-right:10px;white-space:nowrap"><input type="checkbox" data-p="${p}" value="${k}"${on?.includes(k) ? ' checked' : ''}> ${n}</label>`).join('')}</span>`;
const redoRow = e => e.phase === 'old' ? row('New here', ticks('redo', REDO.filter(([k]) => e[k]), e.redo)) : '';
function redo(e, k, on) {      // a new floor or ceiling takes the old one out first, which can be unticked
  const s = new Set(e.redo || []), x = new Set(e.strip || []); on ? s.add(k) : s.delete(k); if (['floor', 'ceiling'].includes(k)) on ? x.add(k) : x.delete(k);
  if (s.size) e.redo = [...s]; else delete e.redo; if (x.size) e.strip = [...x]; else delete e.strip;
}
function refinish(e, k, v) {
  const had = e[k]; change(() => { if (v) e[k] = v; else delete e[k]; redo(e, k, !!v); if (!had && e.strip) { e.strip = e.strip.filter(x => x !== k); if (!e.strip.length) delete e.strip; } });
  if (v) toast(`The new ${{ floor: 'floor', base_f: 'base', walls: 'wall finish', ceiling: 'ceiling' }[k]} is priced${had && ['floor', 'ceiling'].includes(k) ? ', and so is taking out the old one. Untick “Take out first” if it stays under the new one' : ''}. The other finishes stay as they are.`);
}
function phaseSide() {      // the Remodel part of the right side
  if (!S.model.els.length) return ''; const c = { '': 0, old: 0, demo: 0 }; for (const e of S.model.els) if (e.kind !== 'room' && e.kind !== 'grid') c[phOf(e)]++;
  if (!c.old && !c.demo) return `<section><h3>Remodel</h3><p>Working on a building that stands already? Mark what is drawn as existing. Then what you draw next is new, and the Demolish tool marks what comes out.</p><div class="btns"><button class="sh-btn sm" data-a="allold">Mark everything as existing</button></div></section>`;
  return `<section><h3>Remodel</h3><div class="qs">${Object.entries(PHASE).map(([k, n]) => `<span>${n}</span><b>${num(c[k])}</b>`).join('')}</div>${row('Show', `<select id="phs2">${phOpts()}</select>`)}<div class="btns">${c[''] ? '<button class="sh-btn sm" data-a="allold">Mark the new ones as existing</button>' : ''}${renewBtns()}</div></section>`;
}
const phOpts = () => [['', 'All phases'], ['before', 'Before the work'], ['after', 'After the work']].map(([k, n]) => `<option value="${k}"${(S.phs || '') === k ? ' selected' : ''}>${n}</option>`).join('');
// An existing outside wall that an addition puts indoors: siding off, board on, and the windows that would look into a room come out (bimphase.py)
const bothSides = w => { const far = S.T[w.type].thick / 24 + .4, L = D(w.a, w.b) || 1, u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L], sp = (S.sol?.spaces || []).filter(s => s.level === w.level), at = (d, s) => sp.some(x => inside([w.a[0] + u[0] * d - u[1] * far * s, w.a[1] + u[1] * d + u[0] * far * s], x.poly)); return d => at(d, 1) && at(d, -1); };
const indoorWindows = w => { const both = bothSides(w); return S.model.els.filter(o => o.host === w.id && o.kind === 'window' && o.phase === 'old' && both(o.at)); };
function goIndoors(w) { const out = indoorWindows(w), on = !w.indoors || out.length; change(() => { if (on) { w.indoors = true; out.forEach(o => { o.phase = 'demo'; }); } else delete w.indoors; }); toast(on ? `The wall is an inside wall now: siding off and board on that side.${out.length ? ` ${out.length} window${out.length > 1 ? 's come' : ' comes'} out and the hole${out.length > 1 ? 's are' : ' is'} closed.` : ''}` : 'The wall is left as it was.'); }
function markOld() { const l = S.model.els.filter(e => !e.phase && e.kind !== 'grid'), n = l.filter(e => e.kind !== 'room').length; change(() => l.forEach(e => { e.phase = 'old'; })); toast(`${num(n)} objects are existing now and are not priced. Room finishes stay as they are too, unless you change a room.`); }
document.addEventListener('change', e => { if (e.target.id === 'phs' || e.target.id === 'phs2') { S.phs = e.target.value; e.target.blur(); refresh(); } if (e.target.id === 'clg') { S.clg = e.target.checked; refresh(); } });
const planBoxes = () => (S.tool === 'ceiling' || S.model.els.some(e => e.kind === 'ceiling') ? `<label><input type="checkbox" id="clg"${S.clg ? ' checked' : ''}>Ceilings</label>` : '') + (phased() ? `<select id="phs" aria-label="Phases shown">${phOpts()}</select>` : '');

// ---------------------------------------------------------------- ceilings
const lidZ = e => e.z ?? S.T[e.type].z ?? 9;
function ceilShape(id, r, on) {
  const e = E[id], t = S.T[e.type], p = r.plan, q = X(e.p && inside(e.p, p.poly) ? e.p : core(p.poly)); g.save(); g.beginPath(); path(p.poly); for (const h of p.holes) path(h);
  if (S.clg) { g.fillStyle = t.color; g.globalAlpha = dark() ? .12 : .5; g.fill('evenodd'); g.globalAlpha = 1; }
  g.strokeStyle = on ? P.sel : P.soft; g.lineWidth = on ? 2 : 1; if (!S.clg) g.setLineDash([7, 4]); g.stroke(); g.setLineDash([]);
  if (S.clg && t.tile && Math.min(...t.tile) * V.s > 7) {      // tile lines, centered in the ceiling
    g.clip('evenodd'); const xs = p.poly.map(a => a[0]), ys = p.poly.map(a => a[1]), lo = [Math.min(...xs), Math.min(...ys)], hi = [Math.max(...xs), Math.max(...ys)], c = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2]; g.beginPath(); g.strokeStyle = P.line; g.lineWidth = 1;
    for (let k = -Math.floor((c[0] - lo[0]) / t.tile[0]); c[0] + k * t.tile[0] < hi[0]; k++) { const x = c[0] + k * t.tile[0]; g.moveTo(...X([x, lo[1]])); g.lineTo(...X([x, hi[1]])); }
    for (let k = -Math.floor((c[1] - lo[1]) / t.tile[1]); c[1] + k * t.tile[1] < hi[1]; k++) { const y = c[1] + k * t.tile[1]; g.moveTo(...X([lo[0], y])); g.lineTo(...X([hi[0], y])); } g.stroke(); }
  g.restore(); const w = (Math.max(...p.poly.map(a => a[0])) - Math.min(...p.poly.map(a => a[0]))) * V.s, name = t.name.replace(' ceiling', ''); if (V.s > 3.2 && S.clg) { const hi2 = p.peak ? `${ft(p.h)} to ${ft(p.peak)}` : ft(p.h); if (p.ridges?.length) { g.beginPath(); for (const [a, b] of p.ridges) { g.moveTo(...X(a)); g.lineTo(...X(b)); } g.strokeStyle = P.soft; g.lineWidth = 1; g.stroke(); } text(w > name.length * 5.6 ? `${name}, ${hi2}` : hi2, [q[0], q[1] + 22], 10.5, on ? P.sel : P.ink); }
}
const ceilBar = () => `<label>Place <select data-o="cdraw"><option value="">Click a room</option><option value="1"${S.opt.cdraw ? ' selected' : ''}>Draw the outline</option></select></label><label>Height above floor <input type="text" data-o="cz" value="${esc(S.opt.cz || '')}" placeholder="${esc(ft(S.T[typeOf('ceiling')].z ?? 9))}"></label><button class="sh-btn sm" data-o="auto">Fill every room here</button>`;
// Until a type is picked by hand, a ceiling is of the kind the room's finishes name
const LIDFOR = { 'DRY-WOOD': 'L-H-GWB', 'CLG-GWB': 'L-GWB', 'CLG-VINYL': 'L-VINYL' };
function ceilOpt(room) { const z = feet(S.opt.cz || ''), by = !S.chose?.ceiling && LIDFOR[E[room]?.ceiling]; return { kind: 'ceiling', type: S.T[by] ? by : typeOf('ceiling'), level: S.level, ...(z > 0 ? { z } : {}) }; }
const lidAt = (p, z) => S.model.els.find(e => e.kind === 'ceiling' && e.level === S.level && phOf(e) !== 'demo' && inside(p, e.poly) && (z == null || Math.abs(lidZ(e) - z) < .1));
function ceilIn(p) {      // a ceiling that fills the closed space around a point
  const s = (S.sol?.spaces || []).filter(x => x.level === S.level && inside(p, x.poly)).sort((a, b) => a.area - b.area)[0], o = ceilOpt(s?.room); if (!s) return toast('Walls do not close a space here. Pick “Draw the outline” to draw this ceiling.', true);
  const had = lidAt(p, lidZ(o)); if (had) { S.sel = new Set([had.id]); side(); draw(); return toast('This room has a ceiling at that height already. It is selected, so you can change it on the right.'); }
  change(m => { S.sel = new Set([add(m, { ...o, poly: s.poly, p: p.map(r3) }).id]); }); side();
}
function ceilAll() {
  const names = Object.fromEntries(S.model.els.filter(e => e.kind === 'room').map(e => [e.id, e.name || ''])), all = (S.sol?.spaces || []).filter(s => s.level === S.level), sp = roomsToDo(all, s => s.room), left = all.length - sp.length, todo = sp.filter(s => !lidAt(s.room ? E[s.room].p : core(s.poly)) && !/stair|shaft|elevator/i.test(names[s.room] || ''));
  if (!todo.length) return toast(sp.length ? 'Every room here has a ceiling, apart from stairs and shafts.' : 'No walls close a space on this level yet.', true); S.clg = true;
  change(m => todo.forEach(s => add(m, { ...ceilOpt(s.room), poly: s.poly, p: s.room ? [...E[s.room].p] : core(s.poly) }))); toast(`${todo.length} ceiling${todo.length > 1 ? 's' : ''} added${sp.length - todo.length ? `. Left out: ${sp.length - todo.length} that ha${sp.length - todo.length > 1 ? 've' : 's'} one already or ${sp.length - todo.length > 1 ? 'are' : 'is'} a stair or shaft` : ''}.${left ? ` The ${left > 1 ? `${left} existing rooms are` : 'existing room is'} left as ${left > 1 ? 'they are' : 'it is'}.` : ''}`);
}
const inLid = e => S.model.els.filter(x => x.kind === 'item' && x.level === e.level && phOf(x) !== 'demo' && inside(x.p, e.poly) && !(e.holes || []).some(h => inside(x.p, h)) && (x.z ?? S.T[x.type].z ?? 0) > 6.5);
function ceilProps(e) {
  const n = inLid(e).filter(x => Math.abs((x.z ?? S.T[x.type].z) - lidOver(e, x.p)) > .01).length;
  const slopes = !!e.vault, over = roofOver(e);
  return row(slopes ? 'Low side above floor' : 'Above floor', inp('z', ft(e.z), ft(S.T[e.type].z ?? 9))) + (slopes || over ? row('Shape', `<select data-p="lidshape"><option value="">Flat</option><option value="1"${slopes ? ' selected' : ''}>Slopes with the roof</option></select>`) : '') + (slopes ? row('Slope, in 12', inp('vault', e.vault)) + (S.sol?.els[e.id]?.plan?.peak ? row('Peak above floor', `<span>${ft(S.sol.els[e.id].plan.peak)}</span>`) : '') : '') + row('Edges follow', `<select data-p="fills"><option value="1">The walls of its room</option><option value=""${e.p ? '' : ' selected'}>Nothing</option></select>`) + (e.holes?.length ? row('Openings', `<span>${e.holes.length} <button class="lnk" data-a="noholes">Remove all</button></span>`) : '')
    + (n ? `<div class="btns"><button class="sh-btn sm" data-a="tolid" title="Lights, air outlets and sprinkler heads under this ceiling">Bring ${n} item${n > 1 ? 's' : ''} to this height</button></div>` : '');
}
function toLid(e) { change(() => inLid(e).forEach(x => { x.z = lidOver(e, x.p); })); }
// ---- a ceiling that slopes with the roof over it
const lidOver = (e, p) => { const t = S.sol?.els[e.id]?.plan?.tilt; if (!t) return lidZ(e); const f = t.find(x => inside(p, x[0])) || t[0]; return r3(f[1][0] * p[0] + f[1][1] * p[1] + f[1][2]); };
const roofOver = e => { const c = e.p || core(e.poly), up = r => lev(r.level).elev + (r.offset || 0); return S.model.els.filter(r => r.kind === 'roof' && r.phase !== 'demo' && up(r) > lev(e.level).elev + 5 && !['flat', 'shaped'].includes(r.shape || S.T[r.type].shape || 'flat') && inside(c, r.poly)).sort((a, b) => up(a) - up(b))[0]; };
const atLid = (type, p) => { const t = S.T[type], l = (t.z ?? 0) >= 7.5 && !t.onroof && !t.back && lidAt(p), z = l && lidOver(l, p); return l && Math.abs(z - t.z) > .05 ? { z } : {}; };      // a light or an air outlet hangs from the ceiling that is there
const trussed = r => (S.T[r.type].cost || []).some(c => c[0] === 'WD-TRUSS');
function lidTilt(e, on) {      // half the slope of the roof under trusses, which is what a scissor truss leaves, and all of it under rafters
  const r = roofOver(e); if (on && !r) return toast('No sloped roof stands over this ceiling yet. Draw the roof first, and give it a gable, hip or shed shape.', true); if (!on) return change(() => { delete e.vault; });
  const steep = r.shape === 'vault' ? 24 : r.pitch ?? S.T[r.type].pitch ?? 4, top = lev(r.level).elev + (r.offset || 0) - lev(e.level).elev, W = S.model.els.filter(w => w.kind === 'wall' && w.level === e.level && w.a && !w.bulge && w.phase !== 'old' && w.phase !== 'demo' && !w.height && !w.top && !w.roof && !S.T[w.type].ext && e.poly.some((p, i) => { const q = e.poly[(i + 1) % e.poly.length], m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]; return D(p, q) > .5 && nearest(m, w.a, w.b).d < S.T[w.type].thick / 24 + .2; }));
  change(() => { e.vault = r3(trussed(r) ? steep / 2 : steep); if (Math.abs((e.z ?? lidZ(e)) - top) > .01) e.z = r3(Math.floor((top - S.T[e.type].thick / 12) * 96) / 96); W.forEach(w => { w.roof = r.id; }); });
  toast(`The ceiling slopes ${+e.vault.toFixed(2)} in 12, from ${ft(e.z)} up.${W.length ? ` ${W.length} inside wall${W.length > 1 ? 's go' : ' goes'} up to the roof with it.` : ''}${trussed(r) ? ' Scissor trusses cost more than flat ones: ask your truss supplier, since the starter price is for ordinary trusses.' : ''}`);
}
function vaultRoom(e) {      // from the room itself: its ceiling, sloped
  const s = spaceOf(e.id); if (!s) return; let had = lidAt(e.p); if (!had) { let id; change(m => { id = add(m, { ...ceilOpt(e.id), poly: s.poly, p: [...e.p] }).id; }); had = E[id]; } lidTilt(had, true); S.sel = new Set([had.id]); side(); draw();
}

// ---------------------------------------------------------------- sizing drawn runs by what they carry
const FLOWS = /^(Supply air|Return air|Exhaust air|Cold water|Domestic water|Hot water|Sanitary|Fire protection)$/;
const canFlow = e => isRun(e.kind) && FLOWS.test(S.T[e.type].sys || '') && !fam(S.T[e.type]).startsWith('tray') && phOf(e) !== 'demo';
let flowTry = 0;
async function sizeFlow(run, start) {
  if (!E[run]) return; const me = ++flowTry, box = $('#dlg'), was = box.open; let r; const no = (k, d) => Number(S.opt[k]) > 0 ? Number(S.opt[k]) : d;
  try { r = await api('/api/modeler/flow', { json: { model: S.model, pid, run, start: start || null, rate: no('frate', 1), deep: Math.max(6, no('fdeep', 14)), public: !!S.opt.fpub, hazard: S.opt.fhaz || 'light' } }); } catch (x) { return toast(x.message, true); } if (me !== flowTry || was && !box.open) return;      // changed again, or closed, while it was worked out
 
  const q = r.report, thing = { air: 'air outlet', water: 'fixture', drain: 'fixture', heads: 'sprinkler head' }[q.flow], n = (k, w) => `${num(k)} ${w}${k === 1 ? '' : 's'}`, d = q.cost, on = q.level === S.level;
  const at = { unit: 'the unit', riser: 'the riser', largest: 'its largest end', guess: 'the end BidLine picked', picked: 'the end you picked' }[q.why];
  dialog(`<h2>Size ${esc(q.system.toLowerCase())} by flow</h2><p>${n(q.outlets, thing)}${q.flow === 'air' ? `, ${num(q.total)} CFM in all` : q.flow === 'water' ? `, likely demand ${num(q.gpm)} gallons a minute` : q.flow === 'drain' ? `, ${num(q.total)} drainage fixture units` : ''}. The flow comes from <b>${at}</b>${on ? '' : ` on ${esc(lev(q.level).name)}`}, at ${num(q.start[0], 1)} ft, ${num(q.start[1], 1)} ft. <button class="lnk" id="fpick">Pick another end</button></p>${q.why === 'guess' ? '<p class="wn" style="cursor:default">More than one end could be the start. Check this one.</p>' : ''}
    <div style="display:flex;gap:16px;flex-wrap:wrap">${q.flow === 'air' ? `<label class="fr"><span>CFM per SF</span><input type="text" data-fo="frate" value="${esc(S.opt.frate || '')}" placeholder="1" style="width:60px"></label><label class="fr"><span>Deepest duct, in</span><input type="text" data-fo="fdeep" value="${esc(S.opt.fdeep || '')}" placeholder="14" style="width:60px"></label>` : q.flow === 'heads' ? `<label class="fr"><span>Use</span><select data-fo="fhaz">${S.lib.hazards.filter(([k]) => k !== 'extra').map(([k, m]) => `<option value="${k}"${(S.opt.fhaz || 'light') === k ? ' selected' : ''}>${esc(m)}</option>`).join('')}</select></label>` : `<label class="fr"><span>Building</span><select data-fo="fpub"><option value="">Home or apartment</option><option value="1"${S.opt.fpub ? ' selected' : ''}>Public or business</option></select></label>`}</div>
    <table><thead><tr><th>Size</th><th class="n">As drawn, ft</th><th class="n">By flow, ft</th></tr></thead><tbody>${q.sizes.map(([s, a, b]) => `<tr><td>${esc(s)}</td><td class="n">${a ? num(a, 1) : ''}</td><td class="n">${b ? num(b, 1) : ''}</td></tr>`).join('')}</tbody></table>
    ${d ? `<p style="margin-top:12px">${Math.abs(d.total) < 1 ? 'The price stays the same.' : `<b>${usd(Math.abs(Math.round(d.total)))} ${d.total > 0 ? 'more' : 'less'}</b> at this project’s prices, ${num(Math.abs(d.hours), 1)} labor hours ${d.hours > 0 ? 'more' : 'fewer'}.`}${q.flow === 'air' && q.lb[0] !== q.lb[1] ? ` Sheet metal goes from ${num(q.lb[0])} to ${num(q.lb[1])} lb in the whole model.` : ''}</p>` : ''}
    ${q.small.length ? `<p><b>${n(q.small.length, 'existing run')} ${q.small.length > 1 ? 'are' : 'is'} too small for this flow:</b> ${q.small.slice(0, 4).map(x => esc(x[1])).join('; ')}${q.small.length > 4 ? ` and ${q.small.length - 4} more` : ''}. Existing runs keep their size.</p>` : ''}
    ${q.off.length ? `<p><b>${n(q.off.length, thing)} on ${q.off.length > 1 ? 'these levels are' : 'this level is'} not on these runs</b> and ${q.off.length > 1 ? 'are' : 'is'} not counted. <button class="lnk" id="foff">Show</button></p>` : ''}${q.dead > 1 ? `<p>${num(q.dead)} ft leads to nothing, so it keeps its size.</p>` : ''}${q.wide ? `<p><b>The main comes to ${esc(q.wide)}, too much air for one duct of this depth.</b> Allow a deeper duct, or feed the floor from two units.</p>` : ''}${q.fixed.length ? `<p>${q.fixed.map(esc).join(', ')} ${q.fixed.length > 1 ? 'come' : 'comes'} in one size, so BidLine left ${q.fixed.length > 1 ? 'them' : 'it'}. Pick a type with a list of sizes to size it.</p>` : ''}
    <p class="note">${{ air: `Airflow is ${num(no('frate', 1), 2).replace(/\.?0+$/, '')} CFM for each square foot of room, shared by its outlets, unless you typed another on an outlet. Ducts are sized for an even pressure loss of 0.08 inch per 100 ft.`, water: 'Sizes come from the likely demand and the speed of the water.', drain: 'Sizes come from the fixtures past each point, for a level drain.', heads: 'Sizes come from a table of heads fed, for steel pipe.' }[q.flow]} These are sizes for an estimate. The designer of the system has to calculate the real ones.</p>
    <div class="ft"><button class="sh-btn" data-x>Cancel</button><button class="sh-btn primary" id="fok"${q.changed ? '' : ' disabled'}>${q.changed ? 'Use these sizes' : 'Sizes are right already'}</button></div>`);
  $('#fpick').onclick = () => { $('#dlg').close(); S.flowRun = run; setTool('flow'); }; if ($('#foff')) $('#foff').onclick = () => { $('#dlg').close(); S.sel = new Set(q.off); S.level = E[q.off[0]].level; refresh(); };
  $$('#dlg [data-fo]').forEach(x => { x.onchange = () => { S.opt[x.dataset.fo] = x.value; sizeFlow(run, start); }; });
  $('#fok').onclick = () => { $('#dlg').close(); change(m => { const by = Object.fromEntries(r.put.map(e => [e.id, e])); m.els = m.els.map(e => by[e.id] || e); for (const e of m.els) if (r.cfm[e.id]) e.cfm = r.cfm[e.id]; r.add.forEach(e => add(m, e)); }); toast(`Sized by flow.${q.split ? ` ${n(q.split, 'run')} ${q.split > 1 ? 'were' : 'was'} added where a main changes size.` : ''}`); };
}
