/* The Drawings window: describe a building, look through its sheets, correct them, and see what BidLine has learned.
   Everything drawn and learned comes from the server (drawserver.py). */
'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pid = new URLSearchParams(location.search).get('pid') || '', url = `/api/projects/${encodeURIComponent(pid)}/drawings`;
const S = { d: null, n: 0, zoom: 0, brief: { use: 'house', stories: 1, row: '', width: '', depth: '', fitting: 0, seats: '', service: 'table', exams: '', procedure: false, offices: 3, confs: 1, sprinklers: false, old: '', beds: 3, baths: 2, sf: '', garage: 0, basement: false, finish: false, walkout: false, over: false, roof: 'gable', cover: 'shingle', walls: 'siding', pitch: 6, mirror: false, seed: 0, rooms: {}, name: '', text: '', site: true, lot_w: '', lot_d: '', yard_front: '', yard_side: '', yard_rear: '' }, busy: false };
const ROOMS = [['living', 'Living room'], ['kitchen', 'Kitchen and dining'], ['bed1', 'Primary bedroom'], ['bed', 'Other bedrooms'], ['laundry', 'Laundry']];
const OFFICE = [['office', 'Private offices'], ['conference', 'Conference room'], ['reception', 'Reception'], ['breakroom', 'Break room']];
const USES = [['house', 'House'], ['store', 'Store fit-out'], ['office', 'Office fit-out'], ['restaurant', 'Restaurant fit-out'], ['clinic', 'Clinic fit-out']], AREA = { store: [900, 6000, 2000], office: [1500, 6500, 2400], restaurant: [1200, 4000, 2200], clinic: [1700, 3600, 2400] }, sized = u => u === 'house' ? ROOMS : u === 'office' ? OFFICE : [];

async function api(u, o = {}) {
  const r = await fetch(u, { method: o.method || (o.json || o.body ? 'POST' : 'GET'), headers: o.json ? { 'Content-Type': 'application/json' } : {}, body: o.json ? JSON.stringify(o.json) : o.body });
  let j = {}; try { j = await r.json(); } catch { /* not JSON */ }
  if (!r.ok) throw Object.assign(new Error(j.error || 'BidLine did not answer. Is it still running?'), { info: j });
  return j;
}
let tt; const toast = (t, bad) => { const e = $('#toast'); e.textContent = t; e.className = bad ? 'bad' : ''; e.hidden = false; clearTimeout(tt); tt = setTimeout(() => { e.hidden = true; }, bad ? 7000 : 4500); };
const dialog = h => { $('#dlg').innerHTML = h; $('#dlg').showModal(); };
const opt = (v, list) => list.map(([k, n]) => `<option value="${k}"${String(k) === String(v) ? ' selected' : ''}>${n}</option>`).join('');

/* ---------------- the description */
function form() {
  const b = S.brief, z = S.d?.learned?.sizes || {};
  $('#brief').innerHTML = `<h2>What to draw</h2>
  <label>Kind of building<select name="use">${opt(b.use, USES)}</select></label>
  <label>Describe it<textarea name="text" placeholder="${b.use === 'store' ? 'Store, 30 x 80 ft, two fitting rooms' : b.use === 'office' ? '2,400 sf office, 4 private offices, one conference room' : b.use === 'restaurant' ? 'Restaurant, 2,400 sf, 60 seats, table service' : b.use === 'clinic' ? 'Clinic, 2,400 sf, 4 exam rooms, one provider office' : '3 bed, 2 bath brick house, 1,500 sf, 2-car garage, hip roof'}">${esc(b.text)}</textarea></label>
  <div id="cannot"></div>
  <label>Name on the sheets<input name="name" value="${esc(b.name)}" placeholder="${esc(S.d?.name || '')}"></label>
  ${b.use === 'house' ? `<div class="two">
  <label>Stories<select name="stories">${opt(b.stories || 1, [[1, 'One'], [2, 'Two']])}</select></label>
  ${b.stories === 2 ? `<label>Where it stands<select name="row">${opt(b.row || '', [['', 'On its own'], ['end', 'End of a row'], ['middle', 'Middle of a row']])}</select></label>` : ''}
  <label>Bedrooms<select name="beds">${opt(Math.min(town(b) ? 3 : 5, Math.max(b.beds, b.stories === 2 ? 2 : 1)), (town(b) ? [2, 3] : b.stories === 2 ? [2, 3, 4, 5] : [1, 2, 3, 4, 5]).map(x => [x, x]))}</select></label>
  <label>Baths<select name="baths">${opt(Math.min(town(b) ? 2 : 3, b.baths), (town(b) ? [1, 2] : [1, 2, 3]).map(x => [x, x]))}</select></label>
  <label>Floor area, SF<input name="sf" type="number" min="${b.stories === 2 ? 1500 : 500}" max="${town(b) ? 1850 : b.stories === 2 ? 3750 : 3500}" step="10" value="${b.sf || ''}" placeholder="BidLine picks"></label>
  <label>Garage<select name="garage">${opt(Math.min(town(b) ? 1 : 2, b.garage), [[0, 'None'], [1, town(b) ? '1 car, under the front rooms' : '1 car'], ...(town(b) ? [] : [[2, '2 cars']])])}</select></label>${town(b) ? '' : `
  <label>Roof<select name="roof">${opt(b.roof, [['gable', 'Gable'], ['hip', 'Hip']])}</select></label>`}
  <label>Slope, in 12<input name="pitch" type="number" min="3" max="12" step="0.5" value="${b.pitch}"></label>
  <label>Roofing<select name="cover">${opt(b.cover, [['shingle', 'Shingles'], ['metal', 'Metal']])}</select></label>
  <label>Outside walls<select name="walls">${opt(b.walls, [['siding', 'Fiber cement'], ['vinyl', 'Vinyl'], ['brick', 'Brick']])}</select></label>
  <label style="grid-column:1/-1">Heating, hot water and cooking<select name="heat">${opt(b.heat || 'electric', [['electric', 'Electric, with a heat pump'], ['gas', 'Natural gas, with a furnace']])}</select></label></div>
  <label class="ck"><input type="checkbox" name="sprinklers"${b.sprinklers ? ' checked' : ''}><span>Fire sprinklers: heads, pipe and valves</span></label>
${town(b) && b.garage ? '' : `  <label class="ck"><input type="checkbox" name="basement"${b.basement ? ' checked' : ''}><span>Basement under the house</span></label>
  <label class="ck" style="margin-left:22px"><input type="checkbox" name="finish"${b.basement && b.finish ? ' checked' : ''}><span>Finished: recreation room, bedroom and bath</span></label>
`}${town(b) ? '' : `  <label class="ck" style="margin-left:22px"><input type="checkbox" name="walkout"${b.basement && b.walkout ? ' checked' : ''}><span>Open to the back, where the ground falls</span></label>`}${b.stories === 2 && !town(b) ? `
  <label class="ck"><input type="checkbox" name="over"${b.over && b.garage ? ' checked' : ''}><span>Rooms over the garage</span></label>` : ''}${town(b) ? `
  <p style="color:var(--muted);line-height:1.4;margin:0">BidLine draws and prices one home of the row, with its own half of each wall it shares. It has two or three bedrooms and a basement or a one-car garage, not both. The lot, the driveway, the street work and the pipes to the street serve the whole row and are not in the set or the price. Some states and towns, New Jersey among them, want sprinklers in new townhouses. Ask before you leave them out.</p>` : siteForm(b)}` : fitForm(b)}
  <label class="ck"><input type="checkbox" name="mirror"${b.mirror ? ' checked' : ''}><span>Mirror the plan left to right</span></label>
  ${sized(b.use).length ? `<details${Object.keys(b.rooms).length ? ' open' : ''}><summary>Room sizes, SF</summary><div class="two">${sized(b.use).map(([k, n]) => `<label>${n}<input type="number" min="20" max="900" name="r_${k}" value="${b.rooms[k] ?? ''}" placeholder="${Math.round(z[k] || 0)}"></label>`).join('')}</div>
  <p style="color:var(--muted);line-height:1.4;margin:0">Empty boxes use the sizes BidLine has learned, shown in gray. The drawn size comes close to these; it bends so the rooms fit together.</p></details>` : ''}
  <button class="sh-btn primary" id="go">Draw the set</button>`;
}
/* one home of a row */
const town = b => b.stories === 2 && !!b.row;
/* the lot a house stands on */
const LOT = [['lot_w', 'Lot width, ft', 30, 1000, 'BidLine picks'], ['lot_d', 'Lot depth, ft', 50, 2000, 'BidLine picks'], ['yard_front', 'Front setback, ft', 0, 300, 25], ['yard_side', 'Side setback, ft', 0, 300, 10], ['yard_rear', 'Rear setback, ft', 0, 300, 30]];
const HIGH = [['h_fl', 'Lot, front left'], ['h_fr', 'Lot, front right'], ['h_bl', 'Lot, back left'], ['h_br', 'Lot, back right'], ['k_fl', 'House, front left'], ['k_fr', 'House, front right'], ['k_bl', 'House, back left'], ['k_br', 'House, back right'], ['floor_at', 'First floor']];
const siteForm = b => `
  <label class="ck"><input type="checkbox" name="site"${b.site === false ? '' : ' checked'}><span>Site plan, with driveway, walk, lawn and street lines in the estimate</span></label>
  <details${LOT.some(([k]) => b[k]) ? ' open' : ''}><summary>Lot and setbacks</summary><div class="two">${LOT.map(([k, n, lo, hi, ph]) => `<label>${n}<input type="number" min="${lo}" max="${hi}" name="${k}" value="${b[k] || (b[k] === 0 && k.startsWith('yard') ? 0 : '')}" placeholder="${ph}"></label>`).join('')}</div>
  <p style="color:var(--muted);line-height:1.4;margin:0">Empty boxes use the sizes in gray. The lot is assumed until a survey is made, and the town's zoning sets the yards.</p></details>
  <details${HIGH.some(([k]) => b[k] || b[k] === 0) ? ' open' : ''}><summary>Heights of the ground, from a survey</summary><div class="two">${HIGH.map(([k, n]) => `<label>${n}<input type="number" step="0.01" min="-500" max="20000" name="${k}" value="${b[k] ?? ''}" placeholder="assumed"></label>`).join('')}</div>
  <p style="color:var(--muted);line-height:1.4;margin:0">Fill in the four corners of the lot, and those of the house if you know them. Left and right are as seen from the street. BidLine picks the first floor's height if you leave it empty. With no heights, the lot falls 2% to the street and to the back.</p></details>
  ${b.basement && b.walkout ? `<label>Ground beside the open basement<select name="wings">${opt(b.wings || 'auto', [['auto', 'Follow the heights above'], ['no', 'Slopes down along the house'], ['yes', 'Held up by retaining walls']])}</select></label>` : ''}`;
/* a store, an office, a restaurant or a clinic inside an existing building */
const fitForm = b => `<p style="color:var(--muted);line-height:1.4;margin:0">BidLine lays out new work inside an existing one-story space with the storefront at one end and a rear door at the other.</p><div class="two">
  <label>Width of the front, ft<input name="width" type="number" min="22" max="80" step="0.5" value="${b.width || ''}" placeholder="BidLine picks"></label>
  <label>Depth, ft<input name="depth" type="number" min="36" max="130" step="0.5" value="${b.depth || ''}" placeholder="BidLine picks"></label>
  <label>Floor area, SF<input name="sf" type="number" min="${AREA[b.use][0]}" max="${AREA[b.use][1]}" step="10" value="${b.sf || ''}" placeholder="${AREA[b.use][2]}"></label>
  <label>Restrooms<select name="baths">${opt(b.baths, [[0, 'As needed'], [1, 1], [2, 2], ...(b.use === 'office' ? [[4, 4]] : [])])}</select></label>
  ${b.use === 'store' ? `<label>Fitting rooms<select name="fitting">${opt(b.fitting, [[0, 'None'], [1, 1], [2, 2], [3, 3], [4, 4]])}</select></label>`
    : b.use === 'restaurant' ? `<label>Seats<input name="seats" type="number" min="16" max="110" value="${b.seats || ''}" placeholder="As many as fit"></label><label>Service<select name="service">${opt(b.service, [['table', 'At the table'], ['counter', 'At an order counter']])}</select></label>`
    : b.use === 'clinic' ? `<label>Exam rooms<select name="exams">${opt(b.exams || '', [['', 'BidLine picks'], ...[2, 3, 4, 5, 6].map(x => [x, x])])}</select></label><label>Provider offices<select name="offices">${opt(b.offices, [0, 1, 2, 3].map(x => [x, x || 'None']))}</select></label>`
    : `<label>Private offices<select name="offices">${opt(b.offices, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(x => [x, x || 'None']))}</select></label><label>Conference rooms<select name="confs">${opt(b.confs, [[0, 'None'], [1, 1], [2, 2]])}</select></label>`}</div>${b.use === 'clinic' ? `
  <label class="ck"><input type="checkbox" name="procedure"${b.procedure ? ' checked' : ''}><span>A procedure room</span></label>` : ''}
  <label class="ck"><input type="checkbox" name="sprinklers"${b.sprinklers ? ' checked' : ''}><span>The building has sprinklers: draw heads and pipe for this space</span></label>
  <label>What stands there now<select name="old">${opt(b.old || '', [['', 'An empty shell'], ['store', 'An old store'], ['office', 'An old office']])}</select></label>
  <details${b.bldg ? ' open' : ''}><summary>The whole building</summary><div class="two"><label>Width along the street, ft<input name="bldg" type="number" min="22" max="1000" step="0.5" value="${b.bldg || ''}" placeholder="not drawn"></label>
  <label>This space is<select name="bldg_at">${opt(b.bldg_at || '', [['', 'Not sure'], ['left', 'At the left end'], ['middle', 'In the middle'], ['right', 'At the right end']])}</select></label>
  <label>Or feet from the left end<input name="bldg_left" type="number" min="0" max="978" step="0.5" value="${b.bldg_left ?? ''}" placeholder=""></label></div>
  <p style="color:var(--muted);line-height:1.4;margin:0">With a width, the set gets a sheet with the whole front, a plan of where this space is, and its rear. Left and right are as seen from the street.</p></details>
  <p style="color:var(--muted);line-height:1.4;margin:0">For an old store or office, BidLine assumes the usual rooms, takes them out on a demolition plan and prices the removal. Correct them after someone has measured the space.</p>`;
function readForm() {
  const f = $('#brief'), b = S.brief, v = n => f.elements[n].value;
  Object.assign(b, { text: v('text'), name: v('name').trim(), mirror: f.elements.mirror.checked, sf: v('sf') ? +v('sf') : '' });
  b.rooms = Object.fromEntries(sized(b.use).filter(([k]) => v('r_' + k)).map(([k]) => [k, +v('r_' + k)]));
  if (b.use !== 'house') {
    const w = +v('width') || '', d = +v('depth') || '';
    Object.assign(b, { baths: +v('baths'), width: w, depth: d, sprinklers: f.elements.sprinklers.checked, old: v('old'), bldg: +v('bldg') || '', bldg_at: v('bldg_at'), bldg_left: v('bldg_left') === '' ? '' : +v('bldg_left') }, b.use === 'store' ? { fitting: +v('fitting') } : b.use === 'restaurant' ? { seats: +v('seats') || '', service: v('service') } : b.use === 'clinic' ? { exams: +v('exams') || '', offices: +v('offices'), procedure: f.elements.procedure.checked } : { offices: +v('offices'), confs: +v('confs') });
    return;
  }
  Object.assign(b, { stories: +v('stories'), beds: +v('beds'), baths: +v('baths'), cover: v('cover'), walls: v('walls'), heat: v('heat'), pitch: +v('pitch') || 6 });
  if (f.elements.garage) b.garage = +v('garage');
  if (f.elements.roof) b.roof = v('roof');      // a townhouse has no choice, so this stays as it was
  if (f.elements.site) {
    b.site = f.elements.site.checked;
    for (const [k] of [...LOT, ...HIGH]) b[k] = v(k) === '' ? '' : +v(k);
  }
  b.row = f.elements.row ? v('row') : '';
  if (f.elements.sprinklers) b.sprinklers = f.elements.sprinklers.checked;
  if (f.elements.wings) b.wings = v('wings');
  for (const k of ['basement', 'finish', 'walkout']) if (f.elements[k]) b[k] = f.elements[k].checked;
  if (f.elements.over) b.over = f.elements.over.checked && b.garage > 0;
}
function use(u) {
  readForm(); const b = S.brief; b.use = u; b.rooms = {}; b.sf = b.width = b.depth = ''; b.baths = u === 'house' ? 2 : 0; b.offices = u === 'clinic' ? 1 : 3; b.exams = ''; b.procedure = false; b.seed = 0; form();
}
/* a townhouse with a garage stands on the ground, without a basement */
function parked() { readForm(); if (S.brief.garage) S.brief.basement = S.brief.finish = false; form(); }
async function readText() {
  const t = $('#brief').elements.text.value; if (!t.trim()) { $('#cannot').innerHTML = ''; return; }
  try {
    const r = await api('/api/drawings/read', { json: { text: t } });
    if (r.brief.use !== S.brief.use && (r.brief.use !== 'house' || /\b(house|home|bed)/i.test(t))) use(r.brief.use);
    if (S.brief.use === 'house' && r.brief.stories && (r.brief.stories !== S.brief.stories || (r.brief.row || '') !== (S.brief.row || ''))) { readForm(); S.brief.stories = r.brief.stories; S.brief.row = r.brief.row || ''; if (town(S.brief)) S.brief.garage = 0; form(); }
    const f = $('#brief').elements, most = { garage: 2, baths: S.brief.use === 'house' ? 3 : S.brief.use === 'office' ? 4 : 2, beds: 5, fitting: 4, offices: S.brief.use === 'clinic' ? 3 : 10, exams: 6, confs: 2 };
    for (const [k, v] of Object.entries(r.brief)) if (f[k] && k !== 'use') { if (f[k].type === 'checkbox') f[k].checked = !!v; else f[k].value = most[k] !== undefined ? Math.min(most[k], Math.floor(v)) : v; const d = v && f[k].closest?.('details'); if (d) d.open = true; }
    if (town(S.brief) && f.garage.value === '1') parked();
    $('#cannot').innerHTML = r.cannot.length ? `<div class="warn">Not drawn yet: ${esc(r.cannot.join(', '))}. BidLine draws the rest as ${{ house: town(S.brief) ? 'a townhouse' : S.brief.stories === 2 ? 'a two-story house' : 'a one-story house', store: 'a store', office: 'an office suite', restaurant: 'a restaurant', clinic: 'a clinic' }[S.brief.use]}.</div>` : '';
  } catch (e) { toast(e.message, true); }
}
async function run(what, f) {
  if (S.busy) return; S.busy = true; $('#sub').textContent = what; const g = $('#go'); if (g) g.disabled = true;
  try { S.d = await f(); } catch (e) { toast(e.message, true); } finally { S.busy = false; paint(); }
}
const make = () => run('Drawing', () => api(url + '/make', { json: { brief: S.brief } }));

/* ---------------- the sheets */
function paint() {
  const d = S.d; if (!d) return;
  const g = $('#go'); if (g) g.disabled = false;
  $('#pname').textContent = d.name || 'Make drawings';
  $('#pdf').hidden = !d.source; $('#pdf').href = url + '/sheets.pdf?dl=1';
  $('#model').textContent = d.source === 'model' ? 'Edit the building' : 'Edit in the building model'; $('#model').hidden = !d.source;
  if (!d.source) { $('#sub').textContent = 'No drawings yet'; $('#tabs').innerHTML = ''; $('#bar').innerHTML = ''; $('#view').innerHTML = '<div class="none"><b>Describe a house and BidLine draws the set</b>It lays out the rooms, then draws a cover, floor plan, roof plan, elevations, sections, schedules, foundation plan and electrical plan to scale. A house can have one or two stories; either can have a basement, finished or not, and a two-story house can have rooms over the garage or be one home of a row.</div>'; right(); return; }
  if (S.n < 0) S.n = Math.max(0, d.sheets.findIndex(s => s.no === 'A-101'));      // a set opens on its first floor plan
  S.n = Math.min(S.n, d.sheets.length - 1);
  $('#sub').textContent = `${d.sheets.length} sheets, ${d.size} in. Not for construction until a licensed professional reviews them.`;
  $('#tabs').innerHTML = d.sheets.map((s, i) => `<button role="tab" data-n="${i}" aria-selected="${i === S.n}"><b>${esc(s.no)}</b>${esc(s.title)}</button>`).join('');
  sheet(); bar(); right();
}
function sheet() {
  const v = $('#view'), w = v.clientWidth - 24, h = v.clientHeight - 24, r = { '11x17': 17 / 11, '24x18': 4 / 3, '36x24': 1.5, '42x30': 1.4, '48x36': 4 / 3 }[S.d.size] || 1.5;
  const fit = Math.max(300, Math.min(w, h * r)), W = S.zoom ? fit * S.zoom : fit, px = Math.min(5200, Math.round(W * (devicePixelRatio || 1) / 200 + .5) * 200);
  v.innerHTML = `<img alt="Sheet ${esc(S.d.sheets[S.n].no)}, ${esc(S.d.sheets[S.n].title)}" class="${S.zoom ? 'big' : ''}" style="width:${W}px;height:${W / r}px" src="${url}/sheet/${S.n}.png?w=${px}&k=${S.d.key}" draggable="false">`;
}
function bar() {
  const d = S.d, m = d.made;
  $('#bar').innerHTML = `<button class="sh-btn" data-z="-1">Zoom out</button><button class="sh-btn" data-z="1">Zoom in</button>` + (d.source === 'draft'
    ? `<span class="gap">Plan ${(d.brief.seed % m.options) + 1} of ${m.options}, ${m.heated.toLocaleString()} SF</span><button class="sh-btn" data-a="next">Show another plan</button><button class="sh-btn" data-a="pass" title="BidLine leans away from plans like this">Not like this</button><button class="sh-btn" data-a="keep" title="BidLine leans toward plans like this">Good, more like this</button>`
    : `<span class="gap">Drawn from the project’s building model</span>${m ? '<button class="sh-btn" data-a="draft">Back to the draft</button>' : ''}`);
}

/* ---------------- checks, corrections, learning */
function right() {
  const d = S.d, L = d.learned, o = d.options || {}; let h = '';
  if (d.source) {
    const bad = d.checks.filter(c => !c[0]), good = d.checks.filter(c => c[0]);
    h += `<h2>Checks</h2>${bad.map(c => `<div class="no">${esc(c[1])}</div>`).join('') || `<div class="ok">All ${good.length} checks pass.</div>`}<details><summary>What was checked</summary>${good.map(c => `<div class="ok">${esc(c[1])}</div>`).join('')}<p>${d.sheets.some(s => s.key === 'exits') ? 'These are common model-code and federal accessibility figures. The code adopted where the building stands decides.' : 'These are common one-family code figures. The code where the house will stand may ask for more.'}</p></details>`;
    if (d.changes?.length) h += `<h2>Your changes to the rooms</h2>${d.changes.map(c => `<p>${esc(c.name)}: ${Math.round(c.from)} to ${Math.round(c.to)} SF</p>`).join('')}<button class="sh-btn primary" data-a="changes">Learn these sizes</button>`;
    const nk = Object.fromEntries(d.notes.map(n => [n.key, 1]));
    h += `<h2>Sheets and notes</h2><label>Sheet size<select id="size">${opt(o.size || '', [['', `Fit the drawing (${d.size})`], ['36x24', '36 x 24 in'], ['42x30', '42 x 30 in'], ['48x36', '48 x 36 in'], ['24x18', '24 x 18 in'], ['11x17', '11 x 17 in']])}</select></label>
    <details id="dn"${S.dn ? ' open' : ''}><summary>Choose sheets and notes</summary>${(d.sheets.some(s => s.key === 'exits') || S.brief.use !== 'house' && d.source === 'draft' ? FIT : ALL).filter(([k]) => !['framing', 'panel', 'plumbing', 'riser', 'air', 'airsched', 'review', 'inside', 'wallsec', 'mexits', 'edge', 'stairs', 'stairplan', 'whole', 'hardware', 'counter', 'typdet', 'msite', 'mframe', 'alts', 'own', 'gas', 'kitchen', 'hood', 'exam'].includes(k) || k === 'framing' && d.brief?.stories === 2 || d.sheets.some(s => s.key === k) || (d.options?.off || []).includes(k)).map(([k, n]) => `<label class="ck"><input type="checkbox" data-sheet="${k}"${d.sheets.some(s => s.key === k) ? ' checked' : ''}><span>${n}</span></label>`).join('')}<hr style="border:0;border-top:1px solid var(--line)">${d.notes.filter(n => n.key !== 'own').map(n => `<label class="ck"><input type="checkbox" data-note="${n.key}" checked><span>${esc(n.text)}</span></label>`).join('')}
    <label>Your own notes, one on each line<textarea id="own" rows="3">${esc((o.own_notes || []).join('\n'))}</textarea></label></details>
    <button class="sh-btn" data-a="apply">Use for this set</button><button class="sh-btn" data-a="always">Use from now on</button>`;
    if (d.source === 'draft') h += `<p>${Object.keys(d.brief.rooms).length ? '<button class="sh-btn" data-a="rooms">Learn my room sizes</button>' : ''}${d.brief.use === 'house' ? '<button class="sh-btn" data-a="defaults" title="Walls, roof shape, roofing and slope">Start with these materials next time</button>' : ''}</p>`;
  }
  h += `<h2>What BidLine has learned</h2><p>BidLine measures plan sets and keeps the numbers: sheet size, lettering, line weights, scales, which subjects the notes cover, and room sizes. It does not keep or copy the drawings, and no picture model is trained on them. Each lesson below can be taken out.</p>
  <button class="sh-btn" data-a="add">Learn from a plan set (PDF)</button><span id="job" role="status"></span>
  ${L.my_sets.map(s => `<div class="les"><div>${esc(s.name)}<small>Your set, ${s.sheets} sheets${Object.keys(s.rooms).length ? ', room sizes for ' + Object.keys(s.rooms).map(k => ({ living: 'living', kitchen: 'kitchen', bed1: 'primary bedroom', bed: 'bedrooms', bath: 'baths', laundry: 'laundry', den: 'den' }[k])).join(', ') : ''}. Counts double.</small></div><button data-del="${s.id}">Remove</button></div>`).join('')}
  ${L.lessons.map(x => `<div class="les"><div>${esc(x.text)}<small>${esc(x.at)}</small></div><button data-del="${x.id}">Remove</button></div>`).join('')}
  ${L.taste.length ? `<p style="margin-top:10px">Your choices so far lean ${L.taste.map(t => `${t.value > 0 ? 'toward' : 'away from'} ${esc(t.text)}`).join(', ')}.</p>` : ''}
  <details><summary>Starting habits, from ${L.start_sets.length} plan sets</summary>${L.start_sets.map(s => `<p>${esc(s.name)}, ${s.sheets} sheets measured</p>`).join('')}</details>`;
  $('#right').innerHTML = h;
  if ($('#dn')) $('#dn').ontoggle = () => { S.dn = $('#dn').open; };
}
const ALL = [['mexits', 'Exits and occupants'], ['demo', 'Demolition plan'], ['grading', 'Grading and drainage plan'], ['plan', 'Floor plan'], ['roof', 'Roof plan'], ['elevations', 'Exterior elevations'], ['section', 'Building and wall sections'], ['wallsec', 'Wall section'], ['stairplan', 'Stair plans and section'], ['stairs', 'Stair details'], ['edge', 'Roof edge details'], ['schedules', 'Schedules'], ['hardware', 'Door hardware sets'], ['foundation', 'Foundation plan'], ['framing', 'Floor framing plans'], ['electrical', 'Electrical plan'], ['panel', 'Panel schedule'], ['plumbing', 'Plumbing plan'], ['riser', 'Plumbing riser diagrams'], ['air', 'Heating and cooling plan'], ['airsched', 'Heating and cooling schedules'], ['gas', 'Gas piping'], ['msite', 'Site plan from the modeler\'s ground'], ['mframe', 'Framing plans laid out in the modeler'], ['review', 'Notes for the engineer and the energy review'], ['inside', 'Kitchen and bath walls'], ['typdet', 'Typical details'], ['alts', 'Alternates'], ['own', 'Sheets laid out by hand']];
const FIT = [['exits', 'Exits and occupants'], ['demo', 'Demolition plan'], ['plan', 'Floor plan'], ['ceiling', 'Ceiling and lighting plan'], ['storefront', 'Storefront, section and partitions'], ['whole', 'The whole building'], ['restroom', 'Restroom plan and heights'], ['inside', 'Cabinet walls'], ['counter', 'Sales counter or reception desk'], ['typdet', 'Partition and door details'], ['schedules', 'Schedules'], ['hardware', 'Door hardware sets'], ['kitchen', 'Kitchen equipment plan and schedule'], ['hood', 'Kitchen hood, roof and air'], ['exam', 'Exam rooms'], ['power', 'Power and data plan'], ['panel', 'Panel schedule'], ['plumbing', 'Plumbing plan'], ['riser', 'Plumbing riser diagrams'], ['air', 'Heating and cooling plan'], ['airsched', 'Heating and cooling schedules'], ['fireplan', 'Sprinkler plan'], ['firesched', 'Sprinkler piping and schedules'], ['gas', 'Gas piping'], ['msite', 'Site plan from the modeler\'s ground'], ['mframe', 'Framing plans laid out in the modeler'], ['review', 'Notes for the engineer and the energy review'], ['inside', 'Kitchen and bath walls'], ['typdet', 'Typical details'], ['alts', 'Alternates'], ['own', 'Sheets laid out by hand']];
function options(learn) {
  const o = S.d.options || {}, off = $$('[data-sheet]').filter(x => !x.checked).map(x => x.dataset.sheet), on = $$('[data-sheet]').filter(x => x.checked).map(x => x.dataset.sheet);
  const drop = [...new Set([...(o.notes_off || []), ...$$('[data-note]').filter(x => !x.checked).map(x => x.dataset.note)])];
  return { size: $('#size').value, off, on, notes_off: drop, own_notes: $('#own').value.split('\n').map(t => t.trim()).filter(Boolean), learn };
}
const put = (learn, t) => run('Drawing', async () => { const d = await api(url + '/options', { method: 'PUT', json: options(learn) }); toast(t); return d; });
async function teach(what, t) { try { const r = await api(url + '/teach', { json: { what } }); S.d.learned = r.learned; right(); toast(r.taught ? t : 'There was nothing new to learn.'); } catch (e) { toast(e.message, true); } }
async function toModel(replace) {
  if (S.d.source === 'model') { location.href = '/modeler/?pid=' + encodeURIComponent(pid); return; }
  try { await api(url + '/source', { json: { copy: true, replace } }); location.href = '/modeler/?pid=' + encodeURIComponent(pid); } catch (e) {
    if (!e.info?.has_model) return toast(e.message, true);
    dialog('<h2>Replace the building model?</h2><p>This project already has a building model. Editing this draft puts it in place of that one, and the old one cannot be brought back.</p><div class="ft"><button class="sh-btn" data-x>Keep the old one</button><button class="sh-btn danger" id="rep">Replace it</button></div>');
    $('#rep').onclick = () => { $('#dlg').close(); toModel(true); };
  }
}
async function learnSet(f) {
  const b = new FormData(); b.append('file', f); $('#job').textContent = 'Sending the file';
  try {
    const { job } = await api('/api/drawings/sets', { body: b });
    for (;;) {
      await new Promise(r => setTimeout(r, 700)); const j = await api('/api/drawings/sets/' + job);
      if ($('#job')) $('#job').textContent = j.step || '';
      if (j.state === 'failed') throw new Error(j.error);
      if (j.state === 'done') { S.d = await api(url); paint(); form(); toast(`BidLine measured ${j.set.sheets} sheets of ${j.set.name}. The next set uses them.`); return; }
    }
  } catch (e) { if ($('#job')) $('#job').textContent = ''; toast(e.message, true); }
}

/* ---------------- events */
/* Clicking Draw right after typing a description: the description is read first, then the set is drawn. Reading it can also rebuild the
   form under the pointer (a restaurant described while House is picked), and the browser then drops the click, so it is given back here. */
$('#brief').addEventListener('pointerdown', e => { const go = e.target.closest('#go'); S.press = go && { go, x: e.clientX, y: e.clientY }; });
addEventListener('pointerup', e => { const p = S.press; S.press = null; if (p && !p.go.isConnected && Math.hypot(e.clientX - p.x, e.clientY - p.y) < 12) $('#brief').requestSubmit(); });
$('#brief').addEventListener('submit', async e => { e.preventDefault(); await S.reading; readForm(); S.brief.seed = 0; S.zoom = 0; S.n = S.d?.source ? S.n : -1; make(); });
$('#brief').addEventListener('change', e => { if (e.target.name === 'text') S.reading = readText(); if (['walkout', 'basement'].includes(e.target.name)) { const g = $('#brief').elements; if (e.target === g.walkout && g.walkout.checked) g.basement.checked = true; if (!g.basement.checked) { g.finish.checked = false; if (g.walkout) g.walkout.checked = false; } readForm(); form(); return; } if (e.target.name === 'use') { $('#brief').elements.text.value = ''; use(e.target.value); } if (['stories', 'row'].includes(e.target.name)) { const was = town(S.brief); readForm(); S.brief.seed = 0; if (!was && town(S.brief)) S.brief.garage = S.brief.basement ? 0 : Math.min(1, S.brief.garage); if (was && !town(S.brief)) S.brief.site = true; form(); } if (e.target.name === 'garage' && town(S.brief)) { parked(); return; } const g = $('#brief').elements; if (g.over && e.target === g.over && g.over.checked && g.garage.value === '0') g.garage.value = '1'; if (g.over && e.target === g.garage && g.garage.value === '0') g.over.checked = false; if (g.basement && (e.target === g.finish || e.target === g.walkout) && e.target.checked) g.basement.checked = true; });
$('#tabs').addEventListener('click', e => { const b = e.target.closest('[data-n]'); if (b) { S.n = +b.dataset.n; S.zoom = 0; paint(); } });
$('#bar').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.z) { S.zoom = Math.max(0, Math.min(5, b.dataset.z > 0 ? (S.zoom || 1) * 1.6 : (S.zoom || 1) / 1.6)); if (S.zoom <= 1.05) S.zoom = 0; sheet(); return; }
  const a = b.dataset.a;
  if (a === 'next') { S.brief = { ...S.brief, ...S.d.brief, sf: S.d.brief.sf || '' }; S.brief.seed = (S.d.brief.seed + 1) % S.d.made.options; make(); }
  if (a === 'keep') teach('keep', 'Noted. BidLine leans toward plans like this.');
  if (a === 'pass') teach('pass', 'Noted. BidLine leans away from plans like this.');
  if (a === 'draft') run('Drawing', () => api(url + '/source', { json: { use: 'draft' } }));
});
$('#right').addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return; const a = b.dataset.a;
  if (b.dataset.del) { try { await api('/api/drawings/learned/' + b.dataset.del, { method: 'DELETE' }); S.d = await api(url); paint(); form(); } catch (x) { toast(x.message, true); } }
  if (a === 'apply') put(false, 'This set is redrawn.');
  if (a === 'always') put(true, 'This set is redrawn, and later sets start this way.');
  if (a === 'rooms') teach('rooms', 'Learned. Later plans lean toward these room sizes.');
  if (a === 'changes') teach('changes', 'Learned. Later plans lean toward these room sizes.');
  if (a === 'defaults') teach('defaults', 'Later sets start with these materials.');
  if (a === 'add') $('#file').click();
});
$('#file').onchange = e => { if (e.target.files[0]) learnSet(e.target.files[0]); e.target.value = ''; };
$('#model').onclick = () => toModel(false);
$('#dlg').addEventListener('click', e => { if (e.target.closest('[data-x]')) $('#dlg').close(); });
{ let p = null; const v = $('#view');
  v.addEventListener('pointerdown', e => { if (e.target.tagName !== 'IMG' || e.button) return; p = { x: e.clientX, y: e.clientY, l: v.scrollLeft, t: v.scrollTop, m: 0 }; if (S.zoom) v.setPointerCapture(e.pointerId); });
  v.addEventListener('pointermove', e => { if (!p) return; p.m = Math.max(p.m, Math.hypot(e.clientX - p.x, e.clientY - p.y)); if (S.zoom) { v.scrollLeft = p.l - e.clientX + p.x; v.scrollTop = p.t - e.clientY + p.y; } });
  v.addEventListener('pointerup', e => { if (!p) return; const c = p; p = null; if (c.m > 4) return; const im = v.querySelector('img'), r = im.getBoundingClientRect(), fx = (e.clientX - r.left) / r.width, fy = (e.clientY - r.top) / r.height; if (S.zoom) S.zoom = 0; else S.zoom = 2.8; sheet(); if (S.zoom) { const q = v.querySelector('img'); v.scrollLeft = fx * q.offsetWidth - v.clientWidth / 2; v.scrollTop = fy * q.offsetHeight - v.clientHeight / 2; } });
}
let rz; addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => { if (S.d?.source) sheet(); }, 150); });

(async () => {
  try {
    if (!pid) {
      const L = await api('/api/projects');
      dialog(`<h2>Make drawings</h2><p>Pick the project the drawings belong to.</p>${L.map(p => `<p style="margin:0"><a class="sh-btn" style="width:100%;justify-content:flex-start;margin-bottom:6px" href="?pid=${encodeURIComponent(p.id)}">${esc(p.name || p.id)}</a></p>`).join('') || '<p>You have no projects yet.</p>'}<form id="np"><label>New project<input name="name" placeholder="Name" required></label><div class="ft"><button class="sh-btn primary">Create project</button></div></form>`);
      $('#dlg').addEventListener('cancel', e => e.preventDefault());
      $('#np').onsubmit = async e => { e.preventDefault(); const p = await api('/api/projects', { json: { name: e.target.elements.name.value, kind: 'gc' } }); location.search = '?pid=' + encodeURIComponent(p.id); };
      $('#sub').textContent = ''; $('#model').hidden = true; return;
    }
    $('#back').href = '/#p/' + pid;
    const [d, l] = await Promise.all([api(url), api('/api/drawings/learned')]); S.d = d;
    S.brief = { ...S.brief, ...l.defaults, ...(d.brief || {}) }; if (!S.brief.sf) S.brief.sf = '';
    S.n = d.source ? -1 : 0; form(); paint();
  } catch (e) { $('#sub').textContent = ''; toast(e.message, true); }
})();
