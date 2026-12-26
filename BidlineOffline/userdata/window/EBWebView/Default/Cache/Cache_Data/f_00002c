/* The modeler's 3D view: BidLine's own WebGL 2 renderer, with no outside library.
   A batch is one set of triangles and edge lines. Each vertex carries the number of its part, and two small textures hold
   every part's colour and state (hidden, selected, pointed at, see-through, level), so selecting or hiding thousands of
   objects only changes a texture. Z is up and units are feet, as in the model. */
(function () {
'use strict';
const VS = `#version 300 es
precision highp float;precision highp sampler2D;
in vec3 pos;in float slot;
uniform mat4 mvp;uniform sampler2D colors,states;uniform float lift[64];uniform int pass;
out vec3 vp;out vec3 wp;flat out vec4 col;flat out vec4 st;flat out float id;
void main(){
  ivec2 t=ivec2(int(slot)%1024,int(slot)/1024);
  col=texelFetch(colors,t,0);st=texelFetch(states,t,0);id=slot;
  vec3 p=pos;p.z+=lift[int(st.a*255.+.5)];
  wp=pos;vp=p;
  gl_Position=mvp*vec4(p,1.);
  bool see=col.a<.99||st.b>.5;
  if(st.r>.5||(pass==0&&see)||(pass==1&&!see))gl_Position=vec4(2.,2.,2.,1.);
}`;
const FS = `#version 300 es
precision highp float;precision highp int;
in vec3 vp;in vec3 wp;flat in vec4 col;flat in vec4 st;flat in float id;
uniform vec3 boxA,boxB,eye,sel;uniform vec4 eyeP;uniform int pass,mode,solid;uniform float batch,room;
out vec4 o;
void main(){
  if(any(lessThan(wp,boxA))||any(greaterThan(wp,boxB)))discard;
  if(mode==1){float n=id+1.;o=vec4(mod(n,256.)/255.,mod(floor(n/256.),256.)/255.,mod(floor(n/65536.),256.)/255.,batch/255.);return;}
  if(mode==2){vec3 c=st.g>.5?sel:col.rgb*.42;o=vec4(c,pass==1?.55:1.);return;}
  if(solid==1&&!gl_FrontFacing&&pass==0){o=vec4(.22,.25,.28,1.);return;}
  vec3 n=normalize(cross(dFdx(vp),dFdy(vp)));
  vec3 v=eyeP.w>.5?eyeP.xyz-vp:eye;if(dot(n,v)<0.)n=-n;
  float l=.56+.3*max(0.,dot(n,normalize(vec3(.35,-.55,.76))))+.16*max(0.,dot(n,normalize(vec3(-.7,.4,.3))))+.06*n.z;
  l=mix(l,dot(n*n,vec3(.82,.93,n.z<0.?.95:.89)),room);
  vec3 c=col.rgb*l;
  if(st.g>.5)c=mix(c,sel,.55);
  float a=st.b>.5?.16:(pass==1?col.a:1.);
  if(st.g>.5&&pass==1)a=max(a,.6);
  o=vec4(c,a);
}`;
const m4 = {
  mul(a, b) { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) { let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k]; o[c * 4 + r] = s; } return o; },
};
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const hex = c => [parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16)];

class View3D {
  constructor(canvas, on = {}) {
    this.cv = canvas; this.on = on; this.batches = []; this.err = '';
    const gl = this.gl = canvas.getContext('webgl2', { antialias: true, preserveDrawingBuffer: true });
    if (!gl) { this.err = 'This computer’s browser cannot draw 3D (WebGL 2 is off). The plan, schedules and estimate still work.'; return; }
    this.cam = { t: [20, 14, 5], yaw: -Math.PI / 3.2, pitch: .52, dist: 90, ortho: false };
    this.clip = null; this.explode = 0; this.bounds = [[0, 0, 0], [40, 28, 20]];
    this.prog = this.program(VS, FS);
    this.u = {}; for (const n of ['mvp', 'colors', 'states', 'lift', 'pass', 'boxA', 'boxB', 'eye', 'eyeP', 'sel', 'mode', 'solid', 'batch', 'room']) this.u[n] = gl.getUniformLocation(this.prog, n);
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL);
    this.events(); this.need = false;
  }
  program(v, f) {
    const gl = this.gl, p = gl.createProgram();
    for (const [t, s] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) {
      const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x);
      if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(x));
      gl.attachShader(p, x);
    }
    gl.bindAttribLocation(p, 0, 'pos'); gl.bindAttribLocation(p, 1, 'slot'); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) console.error(gl.getProgramInfoLog(p));
    return p;
  }
  /* parts: [{c:'#rrggbb', a, key, level, tri:Float32Array, line:Float32Array}] or {pos, lin, parts:[{c,a,key,level,t0,tn,l0,ln}]} for one big file */
  set(name, data, solid) {
    if (this.err) return;
    const gl = this.gl; this.drop(name);
    let pos = data.pos, lin = data.lin; const parts = data.parts;
    if (!pos) {
      let n = 0, m = 0; for (const p of parts) { p.t0 = n / 9; p.tn = p.tri.length / 9; n += p.tri.length; p.l0 = m / 6; p.ln = p.line ? p.line.length / 6 : 0; m += p.line ? p.line.length : 0; }
      pos = new Float32Array(n); lin = new Float32Array(m);
      for (const p of parts) { pos.set(p.tri, p.t0 * 9); if (p.line) lin.set(p.line, p.l0 * 6); }
    }
    const st = new Float32Array(pos.length / 3), sl = new Float32Array(lin.length / 3);
    parts.forEach((p, i) => { st.fill(i, p.t0 * 3, (p.t0 + p.tn) * 3); sl.fill(i, p.l0 * 2, (p.l0 + p.ln) * 2); });
    const vao = (a, b) => {
      const v = gl.createVertexArray(), b0 = gl.createBuffer(), b1 = gl.createBuffer(); gl.bindVertexArray(v);
      gl.bindBuffer(gl.ARRAY_BUFFER, b0); gl.bufferData(gl.ARRAY_BUFFER, a, gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, b1); gl.bufferData(gl.ARRAY_BUFFER, b, gl.STATIC_DRAW); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 1, gl.FLOAT, false, 0, 0);
      gl.bindVertexArray(null); return { v, b: [b0, b1], n: a.length / 3 };
    };
    const h = Math.max(1, Math.ceil(parts.length / 1024)), tex = () => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t; };
    const b = { name, parts, tri: vao(pos, st), line: vao(lin, sl), h, col: tex(), sta: tex(), cd: new Uint8Array(1024 * h * 4), sd: new Uint8Array(1024 * h * 4), solid: !!solid, pos };
    parts.forEach((p, i) => { const c = hex(p.c); b.cd.set([c[0], c[1], c[2], Math.round((p.a ?? 1) * 255)], i * 4); });
    gl.bindTexture(gl.TEXTURE_2D, b.col); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1024, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, b.cd);
    this.batches.push(b); this.state(name, () => ({})); this.measure();
  }
  drop(name) {
    const i = this.batches.findIndex(b => b.name === name); if (i < 0) return;
    const gl = this.gl, b = this.batches.splice(i, 1)[0];
    for (const x of [b.tri, b.line]) { gl.deleteVertexArray(x.v); x.b.forEach(y => gl.deleteBuffer(y)); }
    gl.deleteTexture(b.col); gl.deleteTexture(b.sta); this.draw();
  }
  /* fn(part) -> {hide, sel, ghost} */
  state(name, fn) {
    const b = this.batches.find(b => b.name === name); if (!b) return;
    b.parts.forEach((p, i) => { const s = fn(p); p.hidden = !!s.hide; b.sd[i * 4] = s.hide ? 255 : 0; b.sd[i * 4 + 1] = s.sel ? 255 : 0; b.sd[i * 4 + 2] = s.ghost ? 255 : 0; b.sd[i * 4 + 3] = Math.min(63, p.level || 0); });
    const gl = this.gl; gl.bindTexture(gl.TEXTURE_2D, b.sta); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1024, b.h, 0, gl.RGBA, gl.UNSIGNED_BYTE, b.sd); this.draw();
  }
  /* fn(part) -> '#rrggbb', or nothing for its own colour; mark says which set of colours this is, so the same one is not sent twice */
  recolor(name, mark, fn) {
    const b = this.batches.find(b => b.name === name); if (!b || (b.mark || null) === (mark || null)) return; b.mark = mark;
    b.parts.forEach((p, i) => { const c = hex(mark && fn(p) || p.c); b.cd.set(c, i * 4); if (mark) b.cd[i * 4 + 3] = (p.a ?? 1) < 1 ? 150 : 255; else b.cd[i * 4 + 3] = Math.round((p.a ?? 1) * 255); });
    const gl = this.gl; gl.bindTexture(gl.TEXTURE_2D, b.col); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1024, b.h, 0, gl.RGBA, gl.UNSIGNED_BYTE, b.cd); this.draw();
  }
  shot() {      // the picture as it stands, on white
    this.render(); const c = document.createElement('canvas'); c.width = this.cv.width; c.height = this.cv.height; const g = c.getContext('2d'), old = this.cv.style.backgroundColor; this.cv.style.backgroundColor = '#fff'; this.render(); g.drawImage(this.cv, 0, 0); this.cv.style.backgroundColor = old; this.draw(); return c.toDataURL('image/png');
  }
  box(b, only) {
    const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (const p of b.parts) {
      if (only ? !only(p) : p.far) continue;
      if (!p.bb) { const l = [1e9, 1e9, 1e9], h = [-1e9, -1e9, -1e9]; for (let i = p.t0 * 9, e = (p.t0 + p.tn) * 9; i < e; i++) { const k = i % 3, v = b.pos[i]; if (v < l[k]) l[k] = v; if (v > h[k]) h[k] = v; } p.bb = [l, h]; }
      if (!p.tn) continue;
      for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p.bb[0][k]); hi[k] = Math.max(hi[k], p.bb[1][k]); }
    }
    return lo[0] > hi[0] ? null : [lo, hi];
  }
  measure() {
    let o = null; for (const b of this.batches) { const x = this.box(b); if (x) o = o ? [o[0].map((v, k) => Math.min(v, x[0][k])), o[1].map((v, k) => Math.max(v, x[1][k]))] : x; }
    this.bounds = o || [[0, 0, 0], [40, 28, 12]];
  }
  fit(only) {
    if (this.err) return; this.held = !!only;
    let o = null; for (const b of this.batches) { const x = this.box(b, only || (p => !p.hidden && !p.far)); if (x) o = o ? [o[0].map((v, k) => Math.min(v, x[0][k])), o[1].map((v, k) => Math.max(v, x[1][k]))] : x; }
    if (!o) o = this.bounds;
    this.cam.t = o[0].map((v, k) => (v + o[1][k]) / 2);
    const r = Math.max(4, Math.hypot(...sub(o[1], o[0])) / 2), asp = this.cv.clientWidth / Math.max(1, this.cv.clientHeight);
    this.cam.dist = r / Math.sin(.36) * (asp < 1 ? 1 / Math.max(.3, asp) : 1); this.draw();
  }
  look(n) {
    const v = { iso: [-Math.PI / 3.2, .52], top: [-Math.PI / 2, Math.PI / 2], front: [-Math.PI / 2, 0], back: [Math.PI / 2, 0], right: [0, 0], left: [Math.PI, 0] }[n];
    this.cam.yaw = v[0]; this.cam.pitch = v[1]; this.cam.ortho = n !== 'iso'; this.fit();
  }
  basis() {
    const c = this.cam, d = [Math.cos(c.pitch) * Math.cos(c.yaw), Math.cos(c.pitch) * Math.sin(c.yaw), Math.sin(c.pitch)];   // from the target toward the eye
    const r = [-Math.sin(c.yaw), Math.cos(c.yaw), 0], u = cross(d, r); return { d, r, u };
  }
  matrix(w, h) {
    const c = this.cam, { d, r, u } = this.basis(), e = c.t.map((v, k) => v + d[k] * c.dist);
    const view = new Float32Array([r[0], u[0], d[0], 0, r[1], u[1], d[1], 0, r[2], u[2], d[2], 0, -dot(r, e), -dot(u, e), -dot(d, e), 1]);
    const mid = this.bounds[0].map((v, k) => (v + this.bounds[1][k]) / 2), rad = Math.hypot(...sub(this.bounds[1], this.bounds[0])) / 2 + 60 + this.explode * 40, far = Math.hypot(...sub(e, mid)) + rad, asp = w / h, f = 1 / Math.tan(c.fov || .36);
    let P;
    if (c.ortho) { const s = c.dist * Math.tan(.36), n = -rad * 2 - c.dist, F = far * 2; P = new Float32Array([1 / (s * asp), 0, 0, 0, 0, 1 / s, 0, 0, 0, 0, -2 / (F - n), 0, 0, 0, -(F + n) / (F - n), 1]); }
    else { const n = Math.max(.3, Math.min(c.dist * .05, Math.max(.3, Math.hypot(...sub(e, mid)) - rad))); P = new Float32Array([f / asp, 0, 0, 0, 0, f, 0, 0, 0, 0, -(far + n) / (far - n), -1, 0, 0, -2 * far * n / (far - n), 0]); }
    return { m: m4.mul(P, view), d, e };
  }
  draw() { if (!this.need && !this.err) { this.need = true; requestAnimationFrame(() => { this.need = false; this.render(); }); } }
  render(pick) {
    const gl = this.gl, cv = this.cv, dpr = Math.min(2, window.devicePixelRatio || 1), W = Math.max(2, Math.round(cv.clientWidth * dpr)), H = Math.max(2, Math.round(cv.clientHeight * dpr));
    if (cv.clientWidth < 2) return;
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    const css = getComputedStyle(cv).backgroundColor.match(/[\d.]+/g)?.map(Number) || [240, 243, 246];
    gl.viewport(0, 0, W, H); gl.useProgram(this.prog);
    if (pick) { gl.clearColor(0, 0, 0, 0); } else gl.clearColor(css[0] / 255, css[1] / 255, css[2] / 255, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const { m, d, e } = this.matrix(W, H), u = this.u, c = this.clip, big = 1e7;
    gl.uniformMatrix4fv(u.mvp, false, m); gl.uniform3fv(u.eye, d); gl.uniform4f(u.eyeP, ...e, this.cam.ortho ? 0 : 1); gl.uniform3f(u.sel, .15, .45, .98);
    gl.uniform3fv(u.boxA, c ? c[0] : [-big, -big, -big]); gl.uniform3fv(u.boxB, c ? c[1] : [big, big, big]);
    const lift = new Float32Array(64); for (let i = 0; i < 64; i++) lift[i] = i * this.explode; gl.uniform1fv(u.lift, lift);
    gl.uniform1i(u.colors, 0); gl.uniform1i(u.states, 1); gl.uniform1f(u.room, this.walk ? .9 : 0);      // walking, the light comes from all round, as it does in a room
    const each = (pass, mode, kind, only) => this.batches.forEach((b, i) => {
      if (pick && (b.name === 'ghost' || b.name === 'net' || b.name === 'lawn' || b.name === 'lining') || only && b.name !== only) return;
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, b.col); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, b.sta); gl.activeTexture(gl.TEXTURE0);
      gl.uniform1i(u.pass, pass); gl.uniform1i(u.mode, mode); gl.uniform1i(u.solid, c && b.solid ? 1 : 0); gl.uniform1f(u.batch, i + 1);
      const x = b[kind]; if (x.n) { gl.bindVertexArray(x.v); gl.drawArrays(kind === 'tri' ? gl.TRIANGLES : gl.LINES, 0, x.n); }
    });
    gl.disable(gl.BLEND); gl.depthMask(true);
    if (pick) { each(0, 1, 'tri'); each(1, 1, 'tri'); gl.bindVertexArray(null); return; }
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(.4, 1); each(0, 0, 'tri'); gl.disable(gl.POLYGON_OFFSET_FILL); each(0, 2, 'line');
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); each(1, 0, 'tri'); if (!this.quiet) each(1, 2, 'line'); gl.disable(gl.DEPTH_TEST); each(1, 2, 'line', 'ghost'); gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.disable(gl.BLEND);
    gl.bindVertexArray(null); this.on.drawn?.();
  }
  pick(x, y) {
    if (this.err) return null;
    this.render(true); const gl = this.gl, k = this.cv.width / this.cv.clientWidth, b = new Uint8Array(4);
    gl.readPixels(Math.round(x * k), Math.round(this.cv.height - y * k), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, b); this.render();
    if (!b[3]) return null; const B = this.batches[b[3] - 1], n = b[0] + b[1] * 256 + b[2] * 65536 - 1;
    return B && B.parts[n] ? { batch: B.name, part: B.parts[n] } : null;
  }
  /* the line of sight through a point of the picture: {o, d} */
  ray(x, y) {
    const c = this.cam, { d, r, u } = this.basis(), w = this.cv.clientWidth, h = this.cv.clientHeight, k = Math.tan(c.fov || .36), a = (2 * x / w - 1) * k * w / h, b = (1 - 2 * y / h) * k, e = c.t.map((v, i) => v + d[i] * c.dist);
    return c.ortho ? { o: e.map((v, i) => v + (r[i] * a + u[i] * b) * c.dist), d: d.map(v => -v) } : { o: e, d: d.map((v, i) => -v + r[i] * a + u[i] * b) };
  }
  /* where the line of sight meets a level plane, or null when it does not */
  level(x, y, z) { const { o, d } = this.ray(x, y); if (Math.abs(d[2]) < .02) return null; const t = (z - o[2]) / d[2]; return t > 0 || this.cam.ortho ? [o[0] + d[0] * t, o[1] + d[1] * t, z] : null; }
  /* the part under the pointer and the point of it that shows: {batch, part, p, n, corner} */
  hit(x, y) {
    const h = this.pick(x, y); if (!h) return null;
    const { o, d } = this.ray(x, y), b = this.batches.find(q => q.name === h.batch), P = b.pos, lift = Math.min(63, h.part.level || 0) * this.explode, O = [o[0], o[1], o[2] - lift]; let best = null;
    for (let i = h.part.t0 * 9, e = i + h.part.tn * 9; i < e; i += 9) {
      const a = [P[i], P[i + 1], P[i + 2]], u = [P[i + 3] - a[0], P[i + 4] - a[1], P[i + 5] - a[2]], v = [P[i + 6] - a[0], P[i + 7] - a[1], P[i + 8] - a[2]], q = cross(d, v), k = dot(u, q); if (Math.abs(k) < 1e-12) continue;
      const s = sub(O, a), f = dot(s, q) / k; if (f < -1e-6 || f > 1 + 1e-6) continue; const w = cross(s, u), g = dot(d, w) / k; if (g < -1e-6 || f + g > 1 + 1e-6) continue; const t = dot(v, w) / k; if (!best || t < best.t) best = { t, i, u, v };
    }
    if (!best) return { ...h, p: null };
    const p = O.map((v, i) => v + d[i] * best.t), C = [0, 3, 6].map(k => [P[best.i + k], P[best.i + k + 1], P[best.i + k + 2]]), far = q => Math.hypot(...sub(q, p));
    return { ...h, p, corner: C.sort((a, b) => far(a) - far(b))[0] };
  }
  /* whether all of it is in the picture and fills a fair part of it */
  sees() {
    this.measure(); const [lo, hi] = this.bounds, { m } = this.matrix(this.cv.clientWidth || 1, this.cv.clientHeight || 1); let far = 0;
    for (let i = 0; i < 8; i++) { const p = [i & 1 ? hi[0] : lo[0], i & 2 ? hi[1] : lo[1], i & 4 ? hi[2] : lo[2], 1], q = [0, 1, 3].map(k => m[k] * p[0] + m[k + 4] * p[1] + m[k + 8] * p[2] + m[k + 12]); if (q[2] <= 0) return false; far = Math.max(far, Math.abs(q[0] / q[2]), Math.abs(q[1] / q[2])); }
    return far < 1 && far > .3;
  }
  scale() { return this.cv.clientHeight / (2 * this.cam.dist * Math.tan(.36)); }      // pixels a foot, about
  events() {
    const cv = this.cv, at = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }; let s = null;
    cv.addEventListener('contextmenu', e => e.preventDefault());
    cv.addEventListener('pointerdown', e => { cv.setPointerCapture(e.pointerId); cv.focus?.(); s = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, pan: e.button !== 0 || e.shiftKey, moved: false, tool: !!this.on.tool?.() }; if (e.button === 0 && !e.shiftKey && !s.tool) s.grab = !!this.on.grab?.(...at(e), e); });
    cv.addEventListener('pointermove', e => {
      if (!s) { this.on.hover?.(...at(e), e); return; } const dx = e.clientX - s.x, dy = e.clientY - s.y; if (Math.hypot(e.clientX - s.x0, e.clientY - s.y0) > 4) s.moved = true; if (!s.moved) return; s.x = e.clientX; s.y = e.clientY;
      if (s.grab) { this.on.drag?.(...at(e), e); return; } this.held = true;
      const c = this.cam;
      if (s.pan && !this.walk) { const k = 2 * c.dist * Math.tan(.36) / cv.clientHeight, { r, u } = this.basis(); c.t = c.t.map((v, i) => v - r[i] * dx * k + u[i] * dy * k); }
      else if (this.walk) { c.yaw += dx * .004; c.pitch = Math.max(-1.3, Math.min(1.3, c.pitch - dy * .004)); this.on.looked?.(); }
      else { c.yaw -= dx * .008; c.pitch = Math.max(-1.5, Math.min(Math.PI / 2, c.pitch + dy * .008)); if (c.ortho) { c.ortho = false; this.on.turned?.(); } }
      this.draw();
    });
    cv.addEventListener('pointerup', e => { const q = s; s = null; if (q?.grab && q.moved) this.on.drop?.(e); else if (q && !q.moved && e.button === 0) { if (q.tool) this.on.place?.(...at(e), e); else this.on.click?.(this.pick(...at(e)), e); } });
    cv.addEventListener('pointercancel', () => { if (s?.grab) this.on.drop?.(null); s = null; }); cv.addEventListener('pointerleave', () => { if (!s) this.on.leave?.(); });
    cv.addEventListener('dblclick', e => { if (this.on.tool?.()) return this.on.twice?.(e); const r = cv.getBoundingClientRect(); this.on.dbl?.(this.pick(e.clientX - r.left, e.clientY - r.top), e); });
    cv.addEventListener('wheel', e => { e.preventDefault(); if (this.walk) return this.walk(-Math.sign(e.deltaY) * 1.5); this.held = true; this.cam.dist = Math.max(1.5, Math.min(20000, this.cam.dist * Math.exp(e.deltaY * .0012))); this.draw(); }, { passive: false });
    new ResizeObserver(() => this.draw()).observe(cv);
  }
}
window.View3D = View3D;
})();
