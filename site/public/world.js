// The world behind the page, in WebGL 2 without a library. One set of blocks travels through the scenes: 93 floors of 64
// blocks are the layers of the giant model, and the others are machines. A scene gives each block a place, a size and a
// colour; the graphics card moves them from one scene to the next, so nothing is computed per block at each frame.

import {LAKES, LAND} from "./land.js";

const FLOORS = 93, SIDE = 8, RISE = 0.36, SHEET = 0.4, TOWER = FLOORS * SIDE * SIDE, HIGH = FLOORS * RISE;
const STEEL = [0.30, 0.42, 0.60], GOLD = [0.93, 0.70, 0.28];
export const KIND = {studio: [0.96, 0.90, 0.78], gpu: [0.31, 0.74, 0.97], mini: [1.0, 0.56, 0.33], gaming: [0.68, 0.53, 0.98]};
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), lerp = (a, b, k) => a + (b - a) * k;
const smooth = (k) => k * k * (3 - 2 * k);
const rnd = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

// ---- small matrices, by columns
const norm = (v) => { const l = Math.hypot(...v) || 1; return v.map((x) => x / l); };
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
function view(eye, to, roll) {
  const z = norm([eye[0] - to[0], eye[1] - to[1], eye[2] - to[2]]), a = norm(cross([0, 1, 0], z)), b = cross(z, a), c = Math.cos(roll), s = Math.sin(roll);
  const x = a.map((v, i) => v * c + b[i] * s), y = b.map((v, i) => v * c - a[i] * s);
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

// The ring over the machines: a rope of 8 strands, that turns one way, as the current that the machines feed. A block of it is (angle round the ring, angle round the rope, distance).
const RING = 25, TWIST = 5, STRANDS = 8, MIDDLE = 25, TILT = 1.02, SPIN = -0.04, ROLL = -0.05;
/** Where a stream enters the ring, at this angle, and the way the current goes there. */
export function mouth(th) {
  const c = Math.cos(TILT), s = Math.sin(TILT), r = RING + 2.9, z = Math.sin(th) * r, w = -Math.cos(th);
  return {at: [Math.cos(th) * r, MIDDLE - z * s, z * c], way: [Math.sin(th), -w * s, w * c]};
}
export function rope(a, b, d, time) {  // the same as rope() below, for the lights
  const th = a + time * SPIN, ph = b + a * TWIST + time * ROLL, x = Math.cos(th) * (RING + d * Math.cos(ph)), y = d * Math.sin(ph), z = Math.sin(th) * (RING + d * Math.cos(ph)), c = Math.cos(TILT), s = Math.sin(TILT);
  return [x, y * c - z * s + MIDDLE, y * s + z * c];
}

const HEAD = `#version 300 es
precision highp float; precision highp int;`;
const NOISE = `
float hash(vec3 p) { p = fract(p * .3183 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y), mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }
float cloud(vec3 p) { return noise(p) * .5 + noise(p * 2.1) * .27 + noise(p * 4.3) * .15 + noise(p * 8.7) * .08; }`;
const BLOCK = [HEAD + `
layout(location=0) in vec3 p; layout(location=1) in vec3 n;
layout(location=2) in vec3 a; layout(location=3) in vec3 sa; layout(location=4) in vec4 ca;
layout(location=5) in vec3 b; layout(location=6) in vec3 sb; layout(location=7) in vec4 cb;
layout(location=8) in vec3 id;  // a number of its own, its part of the model (-1: a machine; -2, -3...: the foot of a part), its floor
uniform mat4 M; uniform float k, lift, time, lit, turn, tint, mirror, order, card; uniform vec3 globe; uniform vec2 ring;
uniform vec4 part[16], heart[16];  // part: its light, burst (0 to 1.5), lies, comes (1 to 0). heart: its middle
out vec3 q, half_, nn, wn, wp; out vec4 col; out float seed, bad; flat out float model;
// a place, with the way up and the way along of a block that stands there
void place(vec3 v, float g, float r, out vec3 at, out vec3 up, out vec3 along) {
  at = v; up = vec3(0., 1., 0.); along = vec3(1., 0., 0.);
  if (g > .5) { vec3 c = vec3(0., globe.z, 0.), d = v - c; d = vec3(d.x * cos(turn) + d.z * sin(turn), d.y, -d.x * sin(turn) + d.z * cos(turn));
    at = c + d; up = normalize(d); along = normalize(cross(vec3(0., 1., 0.), up)); }
  if (r > .5 && id.y >= 0.) {
    float th = v.x + time * ${SPIN}, ph = v.y + v.x * ${TWIST}. + time * ${ROLL}; vec3 side = vec3(cos(th), 0., sin(th)), way = vec3(-sin(th), 0., cos(th));
    up = side * cos(ph) + vec3(0., sin(ph), 0.); at = side * ${RING}. + up * v.z;
    along = normalize(way * (${RING}. + v.z * cos(ph)) + ${TWIST}. * v.z * (vec3(0., cos(ph), 0.) - side * sin(ph)));
    mat3 T = mat3(1., 0., 0., 0., ${Math.cos(TILT)}, ${Math.sin(TILT)}, 0., ${-Math.sin(TILT)}, ${Math.cos(TILT)});
    at = T * at + vec3(0., ${MIDDLE}., 0.); up = T * up; along = T * along; }
}
void main() {
  // order: the layers move one after the other, from the first (1) or from the last (-1); 0: all together
  bool one = order != 0. && id.y >= 0.; float turn_ = (order > 0. ? id.z / 93. : 1. - id.z / 93.) + id.x * .06;
  float t = clamp(one ? k * 2.3 - turn_ * 1.226 : k * 1.7 - id.x * .7, 0., 1.); t = t * t * (3. - 2. * t);
  vec3 pa, ua, la, pb, ub, lb; place(a, globe.x, ring.x, pa, ua, la); place(b, globe.y, ring.y, pb, ub, lb);
  vec3 at = mix(pa, pb, t), s = mix(sa, sb, t), Y = normalize(mix(ua, ub, t) + 1e-4), X = mix(la, lb, t); X = normalize(X - Y * dot(X, Y) + 1e-4); vec3 Z = cross(X, Y);
  col = mix(ca, cb, t); seed = id.x; bad = 0.; model = id.y;
  float mid = sin(t * 3.14159) * (id.y < 0. ? max(globe.x, globe.y) : 1.);  // the machines leave the floor only for the globe
  at.y += mid * lift * (.35 + id.x); at.xz += mid * lift * (one ? .08 : .4) * vec2(sin(id.x * 60.), cos(id.x * 60.));
  if (id.y >= 0.) {  // the work goes through the layers, one after the other
    float wave = max(0., 1. - abs(fract(id.z / 93. + time * (mix(ring.x, ring.y, t) > .5 ? .09 : -.09)) - .5) * 9.); col.a += wave * wave * .9 * (1. - tint);
    if (id.z < 5.) col = mix(col, vec4(1., .72, .25, .9), card); else col.rgb *= 1. - .6 * card;  // what one graphics card holds
    if (tint > 0.) {
      vec4 w = part[int(id.y)]; col.a += w.x * tint; bad = w.z * tint;
      float B = min(w.y, 1.) * tint, r1 = fract(id.x * 31.), r2 = fract(id.x * 57.), C = clamp(w.w * 1.7 - r2 * .7, 0., 1.) * tint;
      if (B > 0.) {  // it bursts, and its layers fall on the floor
        vec2 away = normalize(at.xz - heart[int(id.y)].xz + (vec2(r1, r2) - .5) * 5.);
        at.xz += away * B * (2.5 + 13. * r1); at.y = at.y * (1. - B * B) + 4. * B * (1. - B) * (2. + 9. * r2) + .14 * B * B;
        Y = normalize(Y + X * sin(r1 * 40.) * B * (1. - B) * 5.); X = normalize(X - Y * dot(X, Y)); Z = cross(X, Y);
        s *= 1. - clamp((w.y - 1.) * 2., 0., 1.); col.rgb *= 1. - .5 * B; bad *= 1. - B; }
      if (C > 0.) at += vec3((r1 - .5) * 26., 5. + 9. * r2, -75.) * C * C;  // the layers of the next machine come from the horizon
    } }
  else if (id.y < -1.5 && tint > 0.) { vec4 w = part[int(-id.y - 1.5)]; at.y -= 1.8 * max(min(w.y, 1.), w.w) * tint; }
  float g = mix(globe.x, globe.y, t);  // how much this block belongs to the globe
  if (g > 0.) { float on = step(id.x, lit); s *= mix(vec3(1.), mix(vec3(.6, .3, .6), vec3(1.), on), g); at += Y * s.y * .5 * g; col = mix(col, vec4(mix(vec3(.16, .23, .34), col.rgb, on), mix(.0, col.a, on)), g); }
  half_ = s * .5; q = p * s; nn = n; mat3 B = mat3(X, Y, Z); wn = B * n; wp = at + B * q;
  gl_Position = M * vec4(wp.x, wp.y * mirror, wp.z, 1.);
}`, HEAD + `
in vec3 q, half_, nn, wn, wp; in vec4 col; in float seed, bad; flat in float model; uniform vec3 eye, fog; uniform float time, thick, mirror, shade; out vec4 o;
void main() {
  if (mirror < 0. && wp.y < 0.) discard;
  vec3 d = half_ - abs(q); vec3 f = mix(d, vec3(9.), abs(nn)); float edge = min(f.x, min(f.y, f.z));
  vec3 from = vec3(eye.x, eye.y * mirror, eye.z), v = normalize(from - wp), N = normalize(wn), L = normalize(vec3(.55, .62, .56));
  float far = length(wp - from), w = clamp(far * .0011, .012, .2), line = 1. - smoothstep(w * .4, w * 1.3, edge);
  float sun = max(dot(N, L), 0.), sky = .5 + .5 * N.y, side = max(dot(N, normalize(vec3(-.8, .1, .3))), 0.);
  float shine = pow(max(dot(N, normalize(L + v)), 0.), 38.), rim = pow(1. - max(dot(N, v), 0.), 4.);
  if (model > -.5) line *= step(edge, min(d.x, d.z) + .001) * .35 + .1;
  vec3 base = mix(col.rgb, vec3(1., .16, .12), bad);
  vec3 c = base * (.07 + .15 * sky + .74 * sun) + vec3(.05, .11, .22) * side + vec3(1., .93, .8) * shine * .35 + vec3(.25, .42, .7) * rim * .35;
  c *= mix(1., mix(.35, 1., smoothstep(0., 2.6, wp.y)), shade);  // darker at the foot
  float g = max(col.a, bad);
  // small lights on the sides of a machine at work
  float across = abs(nn.x) > .5 ? q.z : q.x, high = q.y / max(half_.y, .001), cell = floor(across * 5. + seed * 40.), on = step(.52, fract(sin(cell * 41.3 + floor(seed * 900.) * 7.1 + floor(time * 1.3 + seed * 9.)) * 951.1));
  float slot = (1. - abs(nn.y)) * step(abs(high), .34) * step(.22, fract(across * 5. + seed * 40.)) * on * smoothstep(220., 40., far) * step(model, -.5) * shade;
  c += base * line * (.14 + g * 1.5) + mix(base, vec3(1., .86, .6), .45 * (1. - bad)) * slot * (.15 + g * 2.4) + base * g * (.3 + g * .5) * (model > -.5 ? .62 : 1.);
  c = mix(c, fog, 1. - exp(-pow(far * thick, 2.)));
  o = vec4(c, 1.);
}`];
const FLOOR = [HEAD + `
layout(location=0) in vec2 p; uniform mat4 M; uniform float size, y; out vec3 wp; void main() { wp = vec3(p.x * size, y, p.y * size); gl_Position = M * vec4(wp, 1.); }`, HEAD + `
in vec3 wp; uniform vec3 eye, fog; uniform float thick, alpha, warm; out vec4 o;
void main() {
  vec3 v = eye - wp; float far = length(v), r = length(wp.xz), mist = 1. - exp(-pow(far * thick, 2.));
  float glass = mix(.86, .5, pow(1. - v.y / far, 3.));  // a dark polished floor: the flatter the look, the more it reflects
  vec3 c = vec3(.012, .022, .042) + vec3(.55, .36, .12) * exp(-r * r / 260.) * warm * .6 + vec3(.04, .07, .13) * exp(-r * r / 2600.);
  o = vec4(mix(c, fog, mist), mix(glass, 1., mist) * alpha);
}`];
const SKY = [HEAD + `
layout(location=0) in vec2 p; out vec2 u; void main() { u = p; gl_Position = vec4(p, 1., 1.); }`, HEAD + `
in vec2 u; uniform vec3 fog, high; uniform vec2 at; uniform float aspect, ball, time, roll; out vec4 o;
void main() {
  vec2 d = (u - at) * vec2(aspect, 1.); d = vec2(d.x * cos(roll) - d.y * sin(roll), d.x * sin(roll) + d.y * cos(roll)); float up = max(d.y, 0.);
  vec3 plain = mix(high, fog, exp(-up * 1.9)) + vec3(.10, .055, .02) * exp(-up * 7.) * (1. - exp(-up * 30.)) * exp(-d.x * d.x * .5);
  vec3 c = mix(plain, mix(high * .7, fog * .8, exp(-dot(d, d) * .8)), ball);
  for (int i = 0; i < 2; i++) {
    vec2 g = gl_FragCoord.xy / (i == 0 ? 26. : 61.), cell = floor(g); float h = fract(sin(dot(cell + float(i) * 37., vec2(12.99, 78.23))) * 43758.5);
    vec2 star = fract(g) - .5 - (vec2(fract(h * 71.), fract(h * 137.)) - .5) * .8;
    c += mix(vec3(.55, .66, .9), vec3(.95, .82, .62), fract(h * 311.)) * step(.8, h) * exp(-dot(star, star) * (i == 0 ? 500. : 1500.)) * (i == 0 ? .35 : .9) * (.7 + .3 * sin(time * (.5 + h) + h * 90.)) * smoothstep(.1, .7, mix(up, 1., ball));
  }
  o = vec4(c, 1.);
}`];
// The Earth: our coasts, the lights of our cities, clouds, and a sun far on the left
const BALL = [HEAD + `
layout(location=0) in vec3 p; uniform mat4 M; uniform vec3 c; uniform float r; out vec3 n, wp; void main() { n = p; wp = c + p * r; gl_Position = M * vec4(wp, 1.); }`, HEAD + NOISE + `
in vec3 n, wp; uniform vec3 eye; uniform float alpha, turn, time, lit; uniform sampler2D earth; out vec4 o;
void main() {
  vec3 N = normalize(n), v = normalize(eye - wp), L = normalize(vec3(-.72, .5, .42)), e = vec3(N.x * cos(turn) - N.z * sin(turn), N.y, N.x * sin(turn) + N.z * cos(turn));
  float rough = noise(e * 26.) + noise(e * 61.) * .5 - .75; vec2 uv = vec2(atan(-e.z, e.x) / 6.28319 + .5, .5 - asin(clamp(e.y + rough * .006, -1., 1.)) / 3.14159) + vec2(rough * .0022, 0.);
  // textureGrad: the seam of the map, at 180 degrees, must not be blurred
  vec2 dx = dFdx(e.xy) * .3, dy = dFdy(e.xy) * .3; vec3 t = textureGrad(earth, uv, dx, dy).rgb;
  float land = smoothstep(.38, .6, t.r), shelf = textureLod(earth, uv, 4.5).r, coast = smoothstep(.12, .5, t.r) * (1. - smoothstep(.5, .92, t.r));
  float hills = cloud(e * 7.) - .5, slope = (cloud(e * 7. + L * .12) - .5 - hills) * 5.;
  float day = smoothstep(-.35, .9, dot(N, L)), rim = pow(1. - max(dot(N, v), 0.), 2.6);
  vec3 sea = mix(vec3(.008, .024, .058), vec3(.02, .085, .15), smoothstep(.02, .7, shelf)), ground = mix(vec3(.05, .083, .11), vec3(.135, .15, .15), clamp(hills * 2.2 + .5, 0., 1.)) * (1. - slope * .7);
  ground = mix(ground, vec3(.24, .29, .35), smoothstep(.86, .97, abs(e.y) + hills * .12));  // ice
  vec3 c = mix(sea, ground, land) * (.32 + 1.5 * day);
  c += vec3(.75, .8, .85) * pow(max(dot(N, normalize(L + v)), 0.), 60.) * (1. - land) * .22;
  c += vec3(.12, .26, .38) * coast * (.35 + .65 * day);
  float sky = smoothstep(.52, .78, cloud(e * 4.2 + vec3(time * .006, 0., 0.))) * .5; c = mix(c, vec3(.2, .26, .34) * (.25 + day), sky * .55);
  c += vec3(1., .62, .24) * (pow(t.g, 1.6) * 1.1 + textureLod(earth, uv, 3.).g * .22) * (1. - .55 * day) * (.35 + .65 * lit) * (1. - sky * .5);
  c += vec3(.12, .32, .72) * rim * (.25 + .95 * day);
  o = vec4(c, alpha);
}`];
const AIR = [BALL[0], HEAD + `
in vec3 n, wp; uniform vec3 eye; uniform float alpha; out vec4 o;
void main() { vec3 N = normalize(n), v = normalize(wp - eye); float d = dot(N, v), day = smoothstep(-.6, .9, dot(N, normalize(vec3(-.72, .5, .42))));
  o = vec4(vec3(.16, .36, .70) * pow(clamp(d * 1.75, 0., 1.), 4.6) * (.12 + .75 * day) * alpha, 1.); }`];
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
in vec2 u; uniform sampler2D t, b, b2; uniform float fade, rush; uniform vec2 to_; out vec4 o;
void main() {
  vec3 c = texture(t, u).rgb;
  if (rush > .01) { vec2 d = (u - to_) * rush * .16; c *= .22; for (int i = 1; i < 9; i++) c += texture(t, u - d * float(i) / 8.).rgb * .0975; }  // speed
  c += texture(b, u).rgb * .55 + texture(b2, u).rgb * .75; float m = max(max(c.r, c.g), c.b) + 1e-4, to = 1. - exp(-m * 1.22);
  c = mix(c * to / m, vec3(to), smoothstep(1.6, 6., m) * .6); vec2 d = u - .5; c *= 1. - dot(d, d) * .5;
  float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5) - .5; o = vec4((c + n * .014) * fade, 1.); }`];

/** Where the parts of the model stand once they have left: a road that turns, from the left to the far right. */
export const road = (i, n) => [(i - (n - 1) / 2) * 11.5, Math.sin(i * 1.15 + 0.6) * 12];

export class World {
  constructor(canvas, {parts, kinds, cities, small}) {
    const gl = this.gl = canvas.getContext("webgl2", {antialias: false, alpha: false, powerPreference: "high-performance"});
    if (!gl) throw new Error("no WebGL 2");
    Object.assign(this, {canvas, parts, kinds, small, count: TOWER + (small ? 900 : 1900), time: 0, turn: 2.2, lit: 0.2, fade: 0, warm: 1, sharp: 1, sparks: [], wires: [], part: new Float32Array(64), heart: new Float32Array(64)});
    parts.forEach((n, i) => { const [x, z] = road(i, parts.length); this.heart.set([x, 0.9 + n * RISE / 2, z, 0], i * 4); });
    this.programs = Object.fromEntries(Object.entries({BLOCK, FLOOR, SKY, BALL, AIR, SPARK, WIRE, BLUR, LAST}).map(([k, v]) => [k, this.program(...v)]));
    this.sphere(cities);
    this.scenes = {scatter: this.scatter(), ring: this.ring(), tower: this.tower(), slices: this.slices(), line: this.line(), wake: this.tower(), globe: this.globe()};
    this.buffers = Object.fromEntries(Object.entries(this.scenes).map(([k, s]) => [k, {at: this.buffer(s.at), size: this.buffer(s.size), col: this.buffer(s.col)}]));
    this.meshes(); this.earth(cities);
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
    return this.make((i) => { const r = 16 + rnd(i) * 95, a = rnd(i * 2.7) * 6.28; return [[r * Math.cos(a), 0.2 + rnd(i * 4.1) ** 4 * 26, r * Math.sin(a)], [0.3, 0.18, 0.5], [...STEEL, rnd(i * 1.3) > 0.8 ? 0.7 : 0]]; }, (i) => this.plain(i));
  }
  ring() {  // one thing made of many: each strand is held by machines of every kind, one after the other
    const long = 2 * Math.PI / (TOWER / STRANDS), kinds = Object.values(KIND);
    return this.make((i, f) => {
      const s = i % STRANDS, j = Math.floor(i / STRANDS), a = (j + 0.5) * long, held = Math.floor(j / 31 + s * 2.6), loose = rnd(i * 3.3) > 0.985, c = kinds[Math.floor(rnd(held * 5.7 + s * 13) * 4)];
      return [[a, s / STRANDS * 2 * Math.PI, 2.5 + rnd(held + s * 40) * 0.5 + (loose ? rnd(i) ** 2 * 5 : 0)], loose ? [0.16, 0.16, 0.16] : [long * RING * 1.02, 0.75, 1.5], [...c.map((v, x) => lerp(STEEL[x], v, 0.75)), loose ? 1.2 : 0.02 + (rnd(i * 1.9) > 0.92 ? 0.8 : 0)]];
    }, (i) => this.plain(i));
  }
  tower() {
    const block = [1.045, RISE * SHEET, 1.045];  // a layer is one sheet, and the light passes between two of them
    return this.make((i, f, x, z) => [[x, (f + 0.5) * RISE, z], block, [...STEEL.map((v) => v * (0.8 + 0.4 * rnd(i * 1.9))), 0.03]], (i) => this.plain(i));
  }
  slices() {
    const gap = 2.3;
    return this.make((i, f, x, z) => { const [p] = this.partOf(f), a = (p - (this.parts.length - 1) / 2) * 0.13, c = Math.cos(a), s = Math.sin(a); return [[x * c - z * s, (f + 0.5) * RISE + p * gap, x * s + z * c], [1.045, RISE * SHEET, 1.045], [...KIND[this.kinds[p]].map((v) => v * 0.8), 0.18]]; }, (i) => this.plain(i));
  }
  line() {
    const n = this.parts.length, spots = [...Array(n).keys()].map((i) => road(i, n));
    return this.make((i, f, x, z) => { const [p, up] = this.partOf(f), [cx, cz] = spots[p]; return [[cx + x * 0.72, 0.9 + (up + 0.5) * RISE, cz + z * 0.72], [0.725, RISE * SHEET, 0.725], [...KIND[this.kinds[p]].map((v) => v * 0.8), 0.14]]; },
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
    const s = this.small ? 0.13 : 0.1, kinds = Object.values(KIND);
    const put = (i) => [this.points[i].map((v, j) => v * this.R + (j === 1 ? this.up : 0)), [s, 0.08 + rnd(i * 4.9) ** 5 * 0.9, s], [...kinds[Math.floor(rnd(i * 3.1) * 4)], 0.25 + rnd(i) ** 2 * 1.3]];
    return this.make((i) => put(i), (_, i) => put(i));
  }
  earth(cities) {  // a map of the world: red, the land; green, the lights of the cities
    const gl = this.gl, c = document.createElement("canvas"), W = c.width = this.small ? 2048 : 4096, H = c.height = W / 2, g = c.getContext("2d"), at = (lon, lat) => [(lon + 180) / 360 * W, (90 - lat) / 180 * H];
    const shape = (list, color) => { g.fillStyle = color; for (const l of list) {  // through the middles of the sides: no corner is sharp
      const p = []; for (let i = 0; i < l.length; i += 2) p.push(at(l[i], l[i + 1]));
      const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; g.beginPath(); g.moveTo(...mid(p.at(-1), p[0]));
      p.forEach((a, i) => { const n = p[(i + 1) % p.length], q = Math.min(0.5, W / 700 / Math.hypot(a[0] - n[0], a[1] - n[1])), b = p.at(i - 1), r = Math.min(0.5, W / 700 / Math.hypot(a[0] - b[0], a[1] - b[1])); g.lineTo(lerp(a[0], b[0], r), lerp(a[1], b[1], r)); g.quadraticCurveTo(...a, lerp(a[0], n[0], q), lerp(a[1], n[1], q)); });
      g.closePath(); g.fill(); } };
    g.fillStyle = "#000"; g.fillRect(0, 0, W, H); shape(LAND, "#f00"); shape(LAKES, "#000");
    g.globalCompositeOperation = "lighter";
    for (const [lat, lon, people] of cities) {
      const [x, y] = at(lon, lat), r = W / 4096 * (7 + 7 * Math.sqrt(people)), wide = 1 / Math.max(0.2, Math.cos(lat * Math.PI / 180)), light = g.createRadialGradient(0, 0, 0, 0, 0, r);
      light.addColorStop(0, "rgba(0,255,0,.95)"); light.addColorStop(0.25, "rgba(0,255,0,.32)"); light.addColorStop(1, "rgba(0,255,0,0)");
      g.setTransform(wide, 0, 0, 1, x, y); g.fillStyle = light; g.fillRect(-r, -r, 2 * r, 2 * r);
    }
    this.map = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.map); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c); gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }
  town(i) { const j = (TOWER + i) * 3; return [...this.scenes.tower.at.slice(j, j + 3)]; }  // a machine of the plain
  /** Colours the floors of the tower that machines hold: [kind, ...] from the bottom; the others wait, as shadows. */
  fill(kinds, awake) {
    const {col, size} = this.scenes.wake;
    for (let i = 0; i < TOWER; i++) {
      const kind = kinds[Math.floor(i / 64)], c = kind ? KIND[kind] : [0.10, 0.15, 0.24], s = kind ? 1 : 0.62;
      col.set([...c.map((v) => v * (kind ? 0.85 : 1)), kind ? (awake ? 0.45 + rnd(i) * 0.8 : 0.2) : 0], i * 4);
      size.set([1.045 * s, RISE * SHEET, 1.045 * s], i * 3);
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
    for (let i = 0; i < this.count; i++) { const f = Math.floor(i / 64); ids.set(i < TOWER ? [rnd(i * 1.37), this.partOf(f)[0], f] : [rnd(i * 1.37), i - TOWER < this.parts.length ? TOWER - i - 2 : -1, 0], i * 3); }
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
    // light brighter than white, where the graphics card can keep it: it is what makes the glow
    this.deep ??= gl.getExtension("EXT_color_buffer_float") || gl.getExtension("EXT_color_buffer_half_float") ? gl.RGBA16F : gl.RGBA8;
    const target = (tw, th) => {
      const tex = gl.createTexture(), fb = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, this.deep, tw, th, 0, gl.RGBA, this.deep === gl.RGBA8 ? gl.UNSIGNED_BYTE : gl.HALF_FLOAT, null);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
      return {fb, tex, w: tw, h: th};
    };
    const fb = gl.createFramebuffer(), rb = [gl.createRenderbuffer(), gl.createRenderbuffer()], n = Math.min(4, ...gl.getInternalformatParameter(gl.RENDERBUFFER, this.deep, gl.SAMPLES).slice(0, 1));
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    [[this.deep, gl.COLOR_ATTACHMENT0], [gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT]].forEach(([format, where], i) => { gl.bindRenderbuffer(gl.RENDERBUFFER, rb[i]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, format, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, where, gl.RENDERBUFFER, rb[i]); });
    const part = (n) => target(Math.ceil(w / n), Math.ceil(h / n));
    this.targets = [{fb, rb}, target(w, h), part(4), part(4), part(16), part(16)];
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
  draw({from, to, k, cam, tint = 0, lift = 9, floor = 1, ball = 0, thick = 0.0058, order = 0, card = 0, rush = 0}) {
    this.resize();
    const gl = this.gl, {w, h} = this, fog = [0.045, 0.088, 0.155], high = [0.012, 0.024, 0.048];
    const dx = cam.to[0] - cam.eye[0], dz = cam.to[2] - cam.eye[2], sky = (cam.to[1] - cam.eye[1]) / Math.hypot(dx, dz) / Math.tan(cam.fov / 2);  // the horizon is this far under the middle
    this.M = times(lens(cam.fov, this.aspect, 1, 600, ...cam.shift), view(cam.eye, cam.to, cam.roll));
    const common = {M: this.M, eye: cam.eye, fog, thick, time: this.time, aspect: this.aspect};
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.targets[0].fb);
    gl.viewport(0, 0, w, h); gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE); gl.depthMask(true); gl.disable(gl.BLEND);
    gl.clear(gl.DEPTH_BUFFER_BIT | gl.COLOR_BUFFER_BIT);
    gl.bindVertexArray(this.plainVao);
    gl.depthMask(false); gl.disable(gl.CULL_FACE); gl.disable(gl.DEPTH_TEST);
    this.use("SKY", {...common, high, ball, roll: cam.roll, at: [cam.shift[0], cam.shift[1] - (1 - ball) * sky]}); this.attribute(0, this.mesh.quad, 2); gl.disableVertexAttribArray(1); gl.drawArrays(gl.TRIANGLES, 0, 6);
    gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    const blocks = (mirror) => {
      gl.disable(gl.BLEND); gl.enable(gl.CULL_FACE); gl.cullFace(mirror < 0 ? gl.FRONT : gl.BACK); gl.bindVertexArray(this.vao);
      this.attribute(0, this.mesh.box, 3, 24, 0); this.attribute(1, this.mesh.box, 3, 24, 12);
      const [A, B] = [this.buffers[from], this.buffers[to]];
      [[2, A.at, 3], [3, A.size, 3], [4, A.col, 4], [5, B.at, 3], [6, B.size, 3], [7, B.col, 4], [8, this.mesh.ids, 3]].forEach(([i, b, n]) => this.attribute(i, b, n, 0, 0, 1));
      const is = (name) => [from === name ? 1 : 0, to === name ? 1 : 0];
      this.use("BLOCK", {...common, k, lift, tint, mirror, order, card, heart: this.heart, shade: floor, turn: this.turn, lit: this.lit, globe: [...is("globe"), this.up], ring: is("ring"), part: this.part});
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 36, this.count);
      gl.cullFace(gl.BACK); gl.bindVertexArray(this.plainVao); gl.enable(gl.BLEND);
    };
    if (floor > 0.01) {
      if (this.sharp > 0.7) blocks(-1);  // what the floor reflects: the same world, upside down
      gl.disable(gl.CULL_FACE); this.use("FLOOR", {...common, size: 400, y: 0, alpha: floor, warm: this.warm}); this.attribute(0, this.mesh.quad, 2); gl.disableVertexAttribArray(1); gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    if (ball > 0.01) {
      gl.enable(gl.CULL_FACE); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.map); this.attribute(0, this.mesh.ball, 3); gl.disableVertexAttribArray(1);
      const u = {...common, c: [0, this.up, 0], r: this.R * smooth(ball), alpha: ball, turn: this.turn, lit: this.lit};
      gl.uniform1i(this.use("BALL", u).earth, 0); gl.drawArrays(gl.TRIANGLES, 0, this.mesh.balls);
      gl.cullFace(gl.FRONT); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false); this.use("AIR", {...u, r: u.r * 1.2}); gl.drawArrays(gl.TRIANGLES, 0, this.mesh.balls);
      gl.cullFace(gl.BACK); gl.depthMask(true); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    }
    blocks(1);

    // light: lines, then sparks, added to what is there
    gl.bindVertexArray(this.plainVao); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false);
    for (const [name, list, mode] of [["WIRE", this.wires, gl.LINES], ["SPARK", this.sparks, gl.POINTS]]) {
      if (!list.length) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.mesh.free); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(list), gl.DYNAMIC_DRAW);
      this.use(name, {...common, px: h}); this.attribute(0, this.mesh.free, 4, 32, 0); this.attribute(1, this.mesh.free, 4, 32, 16); gl.drawArrays(mode, 0, list.length / 8);
    }
    gl.disableVertexAttribArray(1); gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.depthMask(true);

    const [, full, one, two, three, four] = this.targets, quad = (name, fb, tw, th, u, texs) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.viewport(0, 0, tw, th);
      const at = this.use(name, u);
      texs.forEach(([key, tex], i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, tex); gl.uniform1i(at[key], i); });
      this.attribute(0, this.mesh.quad, 2); gl.drawArrays(gl.TRIANGLES, 0, 6);
    };
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.targets[0].fb); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, full.fb);
    gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    quad("BLUR", one.fb, one.w, one.h, {d: [1.3 / one.w, 0], cut: 0.62}, [["t", full.tex]]);
    quad("BLUR", two.fb, two.w, two.h, {d: [0, 1.3 / two.h], cut: 0}, [["t", one.tex]]);
    quad("BLUR", three.fb, three.w, three.h, {d: [1.4 / three.w, 0], cut: 0}, [["t", two.tex]]);
    quad("BLUR", four.fb, four.w, four.h, {d: [0, 1.4 / four.h], cut: 0}, [["t", three.tex]]);
    quad("LAST", null, w, h, {fade: this.fade, rush, to_: cam.shift.map((v) => v / 2 + 0.5)}, [["t", full.tex], ["b", two.tex], ["b2", four.tex]]);
  }
  spark(p, size, c, a = 1) { this.sparks.push(...p, size, ...c, a); }
  wire(a, b, c, x, y = x) { this.wires.push(...a, 1, ...c, x, ...b, 1, ...c, y); }
}
export {FLOORS, HIGH, RISE, clamp, lerp, smooth, rnd, GOLD};
