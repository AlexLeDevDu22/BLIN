// The world behind the page, in WebGL 2 without a library. One set of blocks travels through the scenes: 93 floors of 64
// blocks are the layers of the giant model, and the others are machines. A scene gives each block a place, a size and a
// colour; the graphics card moves them from one scene to the next, so nothing is computed per block at each frame.

const FLOORS = 93, SIDE = 8, RISE = 0.36, TOWER = FLOORS * SIDE * SIDE, HIGH = FLOORS * RISE;
const STEEL = [0.30, 0.42, 0.60], GOLD = [0.93, 0.70, 0.28];
export const KIND = {studio: [0.96, 0.90, 0.78], gpu: [0.31, 0.74, 0.97], mini: [1.0, 0.56, 0.33], gaming: [0.68, 0.53, 0.98]};
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), lerp = (a, b, k) => a + (b - a) * k;
const smooth = (k) => k * k * (3 - 2 * k);
const rnd = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

// ---- small matrices, by columns
const norm = (v) => { const l = Math.hypot(...v) || 1; return v.map((x) => x / l); };
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
function view(eye, to) {
  const z = norm([eye[0] - to[0], eye[1] - to[1], eye[2] - to[2]]), x = norm(cross([0, 1, 0], z)), y = cross(z, x);
  return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1];
}
function times(a, b) {
  const o = new Float32Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
  return o;
}
function lens(fov, aspect, near, far, sx, sy) {  // sx, sy: where the middle of the picture falls on the screen
  const f = 1 / Math.tan(fov / 2);
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, -sx, -sy, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0];
}

const HEAD = `#version 300 es
precision highp float; precision highp int;`;
const BLOCK = [HEAD + `
layout(location=0) in vec3 p; layout(location=1) in vec3 n;
layout(location=2) in vec3 a; layout(location=3) in vec3 sa; layout(location=4) in vec4 ca;
layout(location=5) in vec3 b; layout(location=6) in vec3 sb; layout(location=7) in vec4 cb;
layout(location=8) in vec3 id;  // a number of its own, its part of the model (-1: a machine), its floor
uniform mat4 M; uniform float k, lift, time, aspect, lit, turn, tint; uniform vec3 mouse, globe; uniform vec4 part[16];
out vec3 q, half_, nn, wp; out vec4 col; out float seed; out float bad;
void main() {
  float t = clamp(k * 1.7 - id.x * .7, 0., 1.); t = t * t * (3. - 2. * t);
  vec3 at = mix(a, b, t), s = mix(sa, sb, t); col = mix(ca, cb, t); seed = id.x; bad = 0.;
  float mid = sin(t * 3.14159);
  at.y += mid * lift * (.35 + id.x); at.xz += mid * lift * .4 * vec2(sin(id.x * 60.), cos(id.x * 60.));
  if (id.y >= 0. && tint > 0.) { vec4 w = part[int(id.y)]; at.y += w.y * tint; s *= mix(1., w.w, tint); col.a += w.x * tint; bad = w.z * tint; }
  float g = mix(globe.x, globe.y, t);  // how much this block belongs to the globe
  if (g > 0.) { vec3 c = vec3(0., globe.z, 0.), d = at - c; float x = d.x * cos(turn) + d.z * sin(turn), z = -d.x * sin(turn) + d.z * cos(turn);
    at = mix(at, c + vec3(x, d.y, z), g); float on = step(id.x, lit); s *= mix(1., mix(.55, 1., on), g); col = mix(col, vec4(mix(vec3(.16, .23, .34), col.rgb, on), mix(.0, col.a, on)), g); }
  vec4 c = M * vec4(at, 1.); vec2 m = c.xy / c.w - mouse.xy; m.x *= aspect;
  float near = mouse.z * exp(-dot(m, m) * 26.) * (1. - g);
  if (id.y >= 0.) { at += normalize(vec3(at.x, .001, at.z)) * near * 1.1; col.a += near * .8; } else { at.y += near * 1.4; col.a += near * .5; }
  half_ = s * .5; q = p * s; nn = n; wp = at + q; gl_Position = M * vec4(wp, 1.);
}`, HEAD + `
in vec3 q, half_, nn, wp; in vec4 col; in float seed; in float bad; uniform vec3 eye, fog; uniform float time, thick; out vec4 o;
void main() {
  vec3 d = half_ - abs(q); vec3 f = mix(d, vec3(9.), abs(nn)); float edge = min(f.x, min(f.y, f.z));
  float far = length(wp - eye), w = clamp(far * .0011, .012, .2);
  float line = 1. - smoothstep(w * .4, w * 1.3, edge);
  float sun = max(dot(nn, normalize(vec3(.55, .62, .56))), 0.), sky = .5 + .5 * nn.y, side = max(dot(nn, normalize(vec3(-.8, .1, .3))), 0.);
  vec3 base = mix(col.rgb, vec3(1., .16, .12), bad);
  vec3 c = base * (.10 + .16 * sky + .62 * sun) + vec3(.05, .11, .22) * side;
  // small windows on the sides: a machine at work
  float across = abs(nn.x) > .5 ? q.z : q.x, high = q.y / max(half_.y, .001);
  float cell = floor(across * 5. + seed * 40.), on = step(.52, fract(sin(cell * 41.3 + floor(seed * 900.) * 7.1 + floor(time * 1.3 + seed * 9.)) * 951.1));
  float slot = (1. - abs(nn.y)) * step(abs(high), .34) * step(.22, fract(across * 5. + seed * 40.)) * on * smoothstep(220., 40., far);
  float g = max(col.a, bad);
  c += base * line * (.16 + g * .9) + mix(base, vec3(1., .86, .6), .45 * (1. - bad)) * slot * (.12 + g * 1.5) + base * g * .22;
  c = mix(c, fog, 1. - exp(-pow(far * thick, 2.)));
  o = vec4(c, 1.);
}`];
const FLOOR = [HEAD + `
layout(location=0) in vec2 p; uniform mat4 M; uniform float size, y; out vec3 wp; void main() { wp = vec3(p.x * size, y, p.y * size); gl_Position = M * vec4(wp, 1.); }`, HEAD + `
in vec3 wp; uniform vec3 eye, fog, glow; uniform float thick, alpha, warm; out vec4 o;
void main() {
  float far = length(wp - eye); vec2 g = abs(fract(wp.xz / 6.) - .5) * 6.; float l = min(3. - g.x, 3. - g.y), w = far * .0016;
  vec3 c = vec3(.018, .032, .058) + vec3(.05, .085, .14) * (1. - smoothstep(w * .5, w * 1.6, l)) * .55;
  float r = length(wp.xz - glow.xy); c += vec3(.55, .36, .12) * exp(-r * r / 260.) * warm + vec3(.05, .09, .16) * exp(-r * r / 2600.);
  c = mix(c, fog, 1. - exp(-pow(far * thick, 2.)));
  o = vec4(c, alpha);
}`];
const SKY = [HEAD + `
layout(location=0) in vec2 p; out vec2 u; void main() { u = p; gl_Position = vec4(p, 1., 1.); }`, HEAD + `
in vec2 u; uniform vec3 fog, high; uniform vec2 at; uniform float aspect, ball, time; out vec4 o;
void main() {
  vec2 d = (u - at) * vec2(aspect, 1.); float up = max(u.y - at.y, 0.);
  vec3 plain = mix(high, fog, exp(-up * 1.9)) + vec3(.10, .055, .02) * exp(-up * 7.) * exp(-d.x * d.x * .5);
  vec3 c = mix(plain, mix(high, fog * 1.25, exp(-dot(d, d) * .8)), ball);
  vec2 g = gl_FragCoord.xy / 3.; vec2 cell = floor(g / 14.); float h = fract(sin(dot(cell, vec2(12.99, 78.23))) * 43758.5);
  vec2 star = fract(g / 14.) - .5 - (vec2(fract(h * 71.), fract(h * 137.)) - .5) * .8;
  c += vec3(.55, .66, .85) * step(.86, h) * exp(-dot(star, star) * 420.) * (.45 + .4 * sin(time * (.5 + h) + h * 90.)) * smoothstep(.1, .7, mix(up, 1., ball));
  o = vec4(c, 1.);
}`];
const BALL = [HEAD + `
layout(location=0) in vec3 p; uniform mat4 M; uniform vec3 c; uniform float r; out vec3 n, wp; void main() { n = p; wp = c + p * r; gl_Position = M * vec4(wp, 1.); }`, HEAD + `
in vec3 n, wp; uniform vec3 eye; uniform float alpha; out vec4 o;
void main() { vec3 v = normalize(eye - wp); float f = pow(1. - max(dot(normalize(n), v), 0.), 3.);
  o = vec4(vec3(.018, .034, .062) + vec3(.10, .22, .42) * f + vec3(.03, .05, .08) * max(dot(normalize(n), normalize(vec3(.5, .6, .5))), 0.), alpha); }`];
const SPARK = [HEAD + `
layout(location=0) in vec4 p; layout(location=1) in vec4 c; uniform mat4 M; uniform float px; out vec4 col;
void main() { gl_Position = M * vec4(p.xyz, 1.); gl_PointSize = clamp(p.w * px / gl_Position.w, 1., 260.); col = c; }`, HEAD + `
in vec4 col; out vec4 o; void main() { vec2 d = gl_PointCoord * 2. - 1.; float r = dot(d, d); if (r > 1.) discard; o = vec4(col.rgb * col.a * (pow(1. - r, 3.) + 1.6 * exp(-r * 40.)), 1.); }`];
const WIRE = [HEAD + `
layout(location=0) in vec4 p; layout(location=1) in vec4 c; uniform mat4 M; out vec4 col; void main() { gl_Position = M * vec4(p.xyz, 1.); col = c; }`, HEAD + `
in vec4 col; out vec4 o; void main() { o = vec4(col.rgb * col.a, 1.); }`];
const PASS = `
layout(location=0) in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`;
const BLUR = [HEAD + PASS, HEAD + `
in vec2 u; uniform sampler2D t; uniform vec2 d; uniform float cut; out vec4 o;
void main() { vec3 c = vec3(0.); float s = 0.; for (int i = -6; i <= 6; i++) { float w = exp(-float(i * i) / 14.); c += max(texture(t, u + d * float(i)).rgb - cut, 0.) * w; s += w; } o = vec4(c / s, 1.); }`];
const LAST = [HEAD + PASS, HEAD + `
in vec2 u; uniform sampler2D t, b; uniform float fade; out vec4 o;
void main() { vec3 c = texture(t, u).rgb + texture(b, u).rgb * 1.5; c = c / (1. + max(max(c.r, c.g), c.b) * .16); vec2 d = u - .5; c *= 1. - dot(d, d) * .45;
  float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5) - .5; o = vec4((c + n * .012) * fade, 1.); }`];

/** Where the parts of the model stand once they have left: a road that turns, from the left to the far right. */
export const road = (i, n) => [(i - (n - 1) / 2) * 11.5, Math.sin(i * 1.15 + 0.6) * 12];

export class World {
  constructor(canvas, {parts, kinds, cities, small}) {
    const gl = this.gl = canvas.getContext("webgl2", {antialias: false, alpha: false, powerPreference: "high-performance"});
    if (!gl) throw new Error("no WebGL 2");
    Object.assign(this, {canvas, parts, kinds, small, count: TOWER + (small ? 900 : 1900), time: 0, turn: 2.2, lit: 0.2, mouse: [0, 0, 0], fade: 0, warm: 1, sharp: 1, sparks: [], wires: [], part: new Float32Array(64)});
    for (let i = 0; i < 16; i++) this.part[i * 4 + 3] = 1;
    this.programs = Object.fromEntries(Object.entries({BLOCK, FLOOR, SKY, BALL, SPARK, WIRE, BLUR, LAST}).map(([k, v]) => [k, this.program(...v)]));
    this.sphere(cities);
    this.scenes = {scatter: this.scatter(), tower: this.tower(), slices: this.slices(), line: this.line(), wake: this.tower(), globe: this.globe()};
    this.buffers = Object.fromEntries(Object.entries(this.scenes).map(([k, s]) => [k, {at: this.buffer(s.at), size: this.buffer(s.size), col: this.buffer(s.col)}]));
    this.meshes();
  }

  // ---- the scenes: a place, a size, a colour and a light for each block
  make(tower, machine) {
    const n = this.count, at = new Float32Array(n * 3), size = new Float32Array(n * 3), col = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) {
      const f = Math.floor(i / 64), c = i % 64, x = c % 8, z = c >> 3;
      const [p, s, k] = i < TOWER ? tower(i, f, (x - 3.5) * 1.04, (z - 3.5) * 1.04) : machine(i - TOWER, i);
      at.set(p, i * 3); size.set(s, i * 3); col.set(k, i * 4);
    }
    return {at, size, col};
  }
  partOf(f) { let i = 0; while (f >= this.parts[i]) f -= this.parts[i++]; return [i, f]; }
  plain(i, keep = () => 1) {  // the machines of the plain, out to the horizon
    const r = 13 + Math.sqrt(rnd(i + 0.3)) * 120, a = rnd(i + 7.7) * Math.PI * 2, x = Math.round(r * Math.cos(a) / 3) * 3, z = Math.round(r * Math.sin(a) / 3) * 3;
    const kind = Object.values(KIND)[Math.floor(rnd(i * 3.1) * 4)], h = 0.5 + rnd(i * 1.7) ** 3 * 2.4, w = 0.9 + rnd(i * 2.3) * 0.7, k = keep(x, z);
    return [[x, h * k / 2, z], [w * k, h * k, w * k], [...kind.map((v) => v * 0.55), rnd(i * 5.1) > 0.6 ? 0.5 : 0.08]];
  }
  scatter() {
    return this.make((i, f, x, z) => { const r = 16 + rnd(i) * 95, a = rnd(i * 2.7) * 6.28; return [[r * Math.cos(a), 0.2 + rnd(i * 4.1) ** 4 * 26, r * Math.sin(a)], [0.5, 0.18, 0.5], [...STEEL, rnd(i * 1.3) > 0.8 ? 0.7 : 0]]; }, (i) => this.plain(i));
  }
  tower() {
    const block = [0.98, RISE * 0.86, 0.98];
    return this.make((i, f, x, z) => [[x, (f + 0.5) * RISE, z], block, [...STEEL.map((v, j) => lerp(v, GOLD[j], rnd(i * 1.9) > 0.93 ? 0.8 : 0)), rnd(i * 1.9) > 0.93 ? 0.55 : 0.05]], (i) => this.plain(i));
  }
  slices() {
    const gap = 2.3;
    return this.make((i, f, x, z) => { const [p] = this.partOf(f), a = (p - 5) * 0.13, c = Math.cos(a), s = Math.sin(a); return [[x * c - z * s, (f + 0.5) * RISE + p * gap, x * s + z * c], [0.96, RISE * 0.84, 0.96], [...KIND[this.kinds[p]].map((v) => v * 0.8), 0.18]]; }, (i) => this.plain(i));
  }
  line() {
    const n = this.parts.length, spots = [...Array(n).keys()].map((i) => road(i, n));
    return this.make((i, f, x, z) => { const [p, up] = this.partOf(f), [cx, cz] = spots[p]; return [[cx + x * 0.72, 0.9 + (up + 0.5) * RISE, cz + z * 0.72], [0.69, RISE * 0.84, 0.69], [...KIND[this.kinds[p]].map((v) => v * 0.8), 0.14]]; },
      (i) => i < n ? [[spots[i][0], 0.4, spots[i][1]], [7.4, 0.8, 7.4], [0.13, 0.19, 0.29, 0.3]] : (([p, s, c]) => [p, s, c.map((v) => v * 0.34)])(this.plain(i, (x, z) => spots.some(([a, b]) => Math.hypot(x - a, z - b) < 8) ? 0 : 0.7)));
  }
  sphere(cities) {
    const all = cities.reduce((s, c) => s + c[2], 0), points = [];
    for (let i = 0; i < this.count; i++) {
      let r = rnd(i * 7.13 + 0.5) * all, j = 0;
      while ((r -= cities[j][2]) > 0 && j < cities.length - 1) j++;
      const spread = 0.5 + rnd(i * 2.2) * 2.2, a = rnd(i * 9.4) * 6.28, lat = (cities[j][0] + Math.sin(a) * spread) * Math.PI / 180, lon = (cities[j][1] + Math.cos(a) * spread) * Math.PI / 180;
      points.push([Math.cos(lat) * Math.cos(lon), Math.sin(lat), -Math.cos(lat) * Math.sin(lon)]);
    }
    Object.assign(this, {points, R: 15, up: 17});
    // lines of machines that are neighbours: from a machine to the nearest one that is not taken yet
    this.chains = [];
    const pool = points.slice(0, 1400), taken = new Set();
    for (let c = 0; c < 150; c++) {
      let at = Math.floor(rnd(c * 3.3) * pool.length); const chain = [];
      for (let k = 0; k < 7 && at >= 0; k++) {
        taken.add(at); chain.push(pool[at]);
        let best = -1, least = 0.42;
        for (let j = 0; j < pool.length; j++) if (!taken.has(j)) { const d = Math.hypot(pool[j][0] - pool[at][0], pool[j][1] - pool[at][1], pool[j][2] - pool[at][2]); if (d < least && d > 0.045) { least = d; best = j; } }
        at = best;
      }
      if (chain.length > 2) this.chains.push(chain);
    }
  }
  globe() {
    const s = this.small ? 0.15 : 0.115, kinds = Object.values(KIND);
    const put = (i) => [this.points[i].map((v, j) => v * (this.R + 0.05) + (j === 1 ? this.up : 0)), [s, s, s], [...kinds[Math.floor(rnd(i * 3.1) * 4)], 0.1 + rnd(i) ** 3 * 0.9]];
    return this.make((i) => put(i), (_, i) => put(i));
  }
  town(i) { const j = (TOWER + i) * 3; return [...this.scenes.tower.at.slice(j, j + 3)]; }  // a machine of the plain
  /** Colours the floors of the tower that machines hold: [kind, ...] from the bottom; the others wait, as shadows. */
  fill(kinds, awake) {
    const {col, size} = this.scenes.wake;
    for (let i = 0; i < TOWER; i++) {
      const kind = kinds[Math.floor(i / 64)], c = kind ? KIND[kind] : [0.10, 0.15, 0.24], s = kind ? 1 : 0.62;
      col.set([...c.map((v) => v * (kind ? 0.85 : 1)), kind ? (awake ? 0.45 + rnd(i) * 0.8 : 0.2) : 0], i * 4);
      size.set([0.98 * s, RISE * 0.86 * s, 0.98 * s], i * 3);
    }
    const gl = this.gl, b = this.buffers.wake;
    gl.bindBuffer(gl.ARRAY_BUFFER, b.col); gl.bufferSubData(gl.ARRAY_BUFFER, 0, col);
    gl.bindBuffer(gl.ARRAY_BUFFER, b.size); gl.bufferSubData(gl.ARRAY_BUFFER, 0, size);
  }

  // ---- WebGL
  program(vs, fs) {
    const gl = this.gl, p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name.replace("[0]", ""); u[name] = gl.getUniformLocation(p, name); }
    return {p, u};
  }
  buffer(data, type = this.gl.ARRAY_BUFFER) { const gl = this.gl, b = gl.createBuffer(); gl.bindBuffer(type, b); gl.bufferData(type, data, gl.STATIC_DRAW); return b; }
  meshes() {
    const gl = this.gl, box = [];
    for (const [axis, sign] of [[0, 1], [0, -1], [1, 1], [1, -1], [2, 1], [2, -1]]) {
      const n = [0, 0, 0], u = (axis + 1) % 3, v = (axis + 2) % 3; n[axis] = sign;
      const corner = (a, b) => { const p = [0, 0, 0]; p[axis] = sign / 2; p[u] = a / 2; p[v] = b / 2; return [...p, ...n]; };
      const [a, b, c, d] = [corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1)];
      box.push(...(sign > 0 ? [a, b, c, a, c, d] : [a, c, b, a, d, c]).flat());
    }
    const ids = new Float32Array(this.count * 3);
    for (let i = 0; i < this.count; i++) { const f = Math.floor(i / 64); ids.set(i < TOWER ? [rnd(i * 1.37), this.partOf(f)[0], f] : [rnd(i * 1.37), -1, 0], i * 3); }
    const ball = [], N = 48;
    for (let i = 0; i < N; i++) for (let j = 0; j < N * 2; j++) {
      const at = (a, b) => { const t = a / N * Math.PI, f = b / N * Math.PI; return [Math.sin(t) * Math.cos(f), Math.cos(t), Math.sin(t) * Math.sin(f)]; };
      const [a, b, c, d] = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)]; ball.push(...a, ...c, ...b, ...a, ...d, ...c);
    }
    this.mesh = {box: this.buffer(new Float32Array(box)), ids: this.buffer(ids), quad: this.buffer(new Float32Array([-1, -1, 1, -1, 1, 1, -1, -1, 1, 1, -1, 1])), ball: this.buffer(new Float32Array(ball)), balls: ball.length / 3, free: gl.createBuffer()};
    this.vao = gl.createVertexArray(); this.plainVao = gl.createVertexArray();
  }
  use(name, u) {
    const gl = this.gl, {p, u: at} = this.programs[name];
    gl.useProgram(p);
    for (const [k, v] of Object.entries(u)) {
      if (!at[k]) continue;
      if (typeof v === "number") gl.uniform1f(at[k], v);
      else if (v.length === 16) gl.uniformMatrix4fv(at[k], false, v);
      else gl[`uniform${v.length > 4 ? 4 : v.length}fv`](at[k], v);
    }
    return at;
  }
  attribute(i, buffer, n, stride = 0, offset = 0, each = 0) { const gl = this.gl; gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, stride, offset); gl.vertexAttribDivisor(i, each); }
  resize() {
    const gl = this.gl, dpr = Math.min(devicePixelRatio || 1, 1.6) * this.sharp, w = Math.round(this.canvas.clientWidth * dpr), h = Math.round(this.canvas.clientHeight * dpr);
    if (this.w === w && this.h === h) return;
    Object.assign(this, {w, h, dpr, aspect: w / h});
    this.canvas.width = w; this.canvas.height = h;
    for (const t of this.targets || []) { gl.deleteFramebuffer(t.fb); t.tex && gl.deleteTexture(t.tex); (t.rb || []).forEach((r) => gl.deleteRenderbuffer(r)); }
    const target = (tw, th) => {
      const tex = gl.createTexture(), fb = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, tw, th, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
      return {fb, tex, w: tw, h: th};
    };
    const fb = gl.createFramebuffer(), rb = [gl.createRenderbuffer(), gl.createRenderbuffer()], n = Math.min(4, gl.getParameter(gl.MAX_SAMPLES));
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    [[gl.RGBA8, gl.COLOR_ATTACHMENT0], [gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT]].forEach(([format, where], i) => { gl.bindRenderbuffer(gl.RENDERBUFFER, rb[i]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, format, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, where, gl.RENDERBUFFER, rb[i]); });
    const bw = Math.ceil(w / 4), bh = Math.ceil(h / 4);
    this.targets = [{fb, rb}, target(w, h), target(bw, bh), target(bw, bh)];
  }

  /** Where a point of the world falls on the page, in CSS pixels; null behind the camera. */
  project(p) {
    const M = this.M, c = [0, 1, 3].map((r) => M[r] * p[0] + M[4 + r] * p[1] + M[8 + r] * p[2] + M[12 + r]);
    return c[2] > 0 ? [(c[0] / c[2] * 0.5 + 0.5) * this.canvas.clientWidth, (0.5 - c[1] / c[2] * 0.5) * this.canvas.clientHeight] : null;
  }
  spun(p, r = this.R) {  // a point of the turning globe
    const [x, y, z] = p, c = Math.cos(this.turn), s = Math.sin(this.turn);
    return [(x * c + z * s) * r, y * r + this.up, (-x * s + z * c) * r];
  }

  /** from, to: names of scenes, k: 0 to 1 between them. cam: {eye, to, fov, shift}. */
  draw({from, to, k, cam, tint = 0, lift = 9, floor = 1, ball = 0, thick = 0.0058}) {
    this.resize();
    const gl = this.gl, {w, h} = this, fog = [0.045, 0.088, 0.155], high = [0.012, 0.024, 0.048];
    const dx = cam.to[0] - cam.eye[0], dz = cam.to[2] - cam.eye[2], sky = (cam.to[1] - cam.eye[1]) / Math.hypot(dx, dz) / Math.tan(cam.fov / 2);  // the horizon is this far under the middle
    this.M = times(lens(cam.fov, this.aspect, 1, 600, ...cam.shift), view(cam.eye, cam.to));
    const common = {M: this.M, eye: cam.eye, fog, thick, time: this.time, aspect: this.aspect};
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.targets[0].fb);
    gl.viewport(0, 0, w, h); gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE); gl.depthMask(true); gl.disable(gl.BLEND);
    gl.clear(gl.DEPTH_BUFFER_BIT | gl.COLOR_BUFFER_BIT);
    gl.bindVertexArray(this.plainVao);
    gl.depthMask(false); gl.disable(gl.CULL_FACE); gl.disable(gl.DEPTH_TEST);
    this.use("SKY", {...common, high, ball, at: [cam.shift[0], cam.shift[1] - (1 - ball) * sky]}); this.attribute(0, this.mesh.quad, 2); gl.disableVertexAttribArray(1); gl.drawArrays(gl.TRIANGLES, 0, 6);
    gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    if (floor > 0.01) { this.use("FLOOR", {...common, size: 400, y: 0, glow: [0, 0, 0], alpha: floor, warm: this.warm}); this.attribute(0, this.mesh.quad, 2); gl.drawArrays(gl.TRIANGLES, 0, 6); }
    if (ball > 0.01) { gl.enable(gl.CULL_FACE); this.use("BALL", {...common, c: [0, this.up, 0], r: this.R * smooth(ball), alpha: ball}); this.attribute(0, this.mesh.ball, 3); gl.drawArrays(gl.TRIANGLES, 0, this.mesh.balls); }
    gl.disable(gl.BLEND); gl.enable(gl.CULL_FACE);

    gl.bindVertexArray(this.vao);
    this.attribute(0, this.mesh.box, 3, 24, 0); this.attribute(1, this.mesh.box, 3, 24, 12);
    const [A, B] = [this.buffers[from], this.buffers[to]];
    [[2, A.at, 3], [3, A.size, 3], [4, A.col, 4], [5, B.at, 3], [6, B.size, 3], [7, B.col, 4], [8, this.mesh.ids, 3]].forEach(([i, b, n]) => this.attribute(i, b, n, 0, 0, 1));
    this.use("BLOCK", {...common, k, lift, tint, mouse: this.mouse, turn: this.turn, lit: this.lit, globe: [from === "globe" ? 1 : 0, to === "globe" ? 1 : 0, this.up], part: this.part});
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 36, this.count);

    // light: lines, then sparks, added to what is there
    gl.bindVertexArray(this.plainVao); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false);
    for (const [name, list, mode] of [["WIRE", this.wires, gl.LINES], ["SPARK", this.sparks, gl.POINTS]]) {
      if (!list.length) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.mesh.free); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(list), gl.DYNAMIC_DRAW);
      this.use(name, {...common, px: h}); this.attribute(0, this.mesh.free, 4, 32, 0); this.attribute(1, this.mesh.free, 4, 32, 16); gl.drawArrays(mode, 0, list.length / 8);
    }
    gl.disableVertexAttribArray(1); gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.depthMask(true);

    const [, full, one, two] = this.targets, quad = (name, fb, tw, th, u, texs) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.viewport(0, 0, tw, th);
      const at = this.use(name, u);
      texs.forEach(([key, tex], i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, tex); gl.uniform1i(at[key], i); });
      this.attribute(0, this.mesh.quad, 2); gl.drawArrays(gl.TRIANGLES, 0, 6);
    };
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.targets[0].fb); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, full.fb);
    gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    quad("BLUR", one.fb, one.w, one.h, {d: [1.3 / one.w, 0], cut: 0.42}, [["t", full.tex]]);
    quad("BLUR", two.fb, two.w, two.h, {d: [0, 1.3 / two.h], cut: 0}, [["t", one.tex]]);
    quad("LAST", null, w, h, {fade: this.fade}, [["t", full.tex], ["b", two.tex]]);
  }
  spark(p, size, c, a = 1) { this.sparks.push(...p, size, ...c, a); }
  wire(a, b, c, x, y = x) { this.wires.push(...a, 1, ...c, x, ...b, 1, ...c, y); }
}
export {FLOORS, HIGH, RISE, clamp, lerp, smooth, rnd, GOLD};
