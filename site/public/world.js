// The world behind the page, in WebGL 2 without a library. One set of blocks travels through the scenes: 93 floors of 64
// blocks are the layers of the giant model, and the others are machines. A scene gives each block a place, a size and a
// colour; the graphics card moves them from one scene to the next, so nothing is computed per block at each frame.

import {LAKES, LAND} from "./land.js";

const FLOORS = 93, SIDE = 8, RISE = 0.36, SHEET = 0.4, TOWER = FLOORS * SIDE * SIDE, HIGH = FLOORS * RISE;
const PIXELS = 1.35e6;  // of the picture, at most: the words are drawn by the browser, and stay sharp
const STEEL = [0.30, 0.42, 0.60], GOLD = [0.94, 0.82, 0.30];
export const KIND = {studio: [0.93, 0.92, 0.88], gpu: [0.38, 0.53, 0.86], mini: [0.34, 0.41, 0.53], gaming: [0.66, 0.74, 0.90]};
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

const HEAD = `#version 300 es
precision highp float; precision highp int;`;
const SUN = "normalize(vec3(-.72, .5, .42))", PASS = `
layout(location=0) in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`;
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
uniform mat4 M; uniform float k, lift, time, lit, turn, tint, mirror, order, card; uniform vec3 globe, eye; uniform vec2 ring;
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
  mat3 B = mat3(X, Y, Z); vec3 S = mix(vec3(-1.), vec3(1.), step(0., (vec3(eye.x, eye.y * mirror, eye.z) - at) * B));  // the three sides of the block that the visitor sees: the others are not drawn
  half_ = s * .5; q = p * S * s; nn = n * S; wn = B * nn; wp = at + B * q; if (mirror < 0.) wp.y = max(wp.y, 0.);
  gl_Position = M * vec4(wp.x, wp.y * mirror, wp.z, 1.);
}`, HEAD + `
in vec3 q, half_, nn, wn, wp; in vec4 col; in float seed, bad; flat in float model; uniform vec3 eye, fog; uniform float time, thick, mirror, shade; out vec4 o;
void main() {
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
    vec2 g = (u * vec2(aspect, 1.) + 9.) * (i == 0 ? 17. : 7.2), cell = floor(g); float h = fract(sin(dot(cell + float(i) * 37., vec2(12.99, 78.23))) * 43758.5);
    vec2 star = fract(g) - .5 - (vec2(fract(h * 71.), fract(h * 137.)) - .5) * .8;
    c += mix(vec3(.55, .66, .9), vec3(.95, .82, .62), fract(h * 311.)) * step(.8, h) * exp(-dot(star, star) * (i == 0 ? 500. : 1500.)) * (i == 0 ? .35 : .9) * (.7 + .3 * sin(time * (.5 + h) + h * 90.)) * smoothstep(.1, .7, mix(up, 1., ball));
  }
  o = vec4(c, 1.);
}`];
// The Earth: our coasts, the lights of our cities, clouds. It is painted once on two maps (BAKE); a sun, far on the left, lights them (BALL)
const BAKE = [HEAD + PASS, HEAD + NOISE + `
in vec2 u; uniform sampler2D map; uniform float sky; out vec4 o;
void main() {
  float lat = (.5 - u.y) * 3.14159265, lon = (u.x - .5) * 6.2831853; vec3 e = vec3(cos(lat) * cos(lon), sin(lat), -cos(lat) * sin(lon));
  float rough = noise(e * 26.) + noise(e * 61.) * .5 - .75; vec2 uv = vec2(u.x + rough * .0022, .5 - asin(clamp(e.y + rough * .006, -1., 1.)) / 3.14159265);
  vec2 t = textureLod(map, uv, 0.).rg; float land = smoothstep(.38, .6, t.r), shelf = textureLod(map, uv, 4.5).r, coast = smoothstep(.12, .5, t.r) * (1. - smoothstep(.5, .92, t.r));
  if (sky > .5) { o = vec4(land, smoothstep(.52, .78, cloud(e * 4.2)), 0., 1.); return; }
  float hills = cloud(e * 7.) - .5, slope = (cloud(e * 7. + ${SUN} * .12) - .5 - hills) * 5.;
  vec3 sea = mix(vec3(.008, .024, .058), vec3(.02, .085, .15), smoothstep(.02, .7, shelf)), ground = mix(vec3(.05, .083, .11), vec3(.135, .15, .15), clamp(hills * 2.2 + .5, 0., 1.)) * (1. - slope * .7);
  ground = mix(ground, vec3(.24, .29, .35), smoothstep(.86, .97, abs(e.y) + hills * .12));  // ice
  o = vec4(sqrt(max(mix(sea, ground, land) + vec3(.07, .15, .22) * coast, 0.)), (pow(t.g, 1.6) * 1.1 + textureLod(map, uv, 3.).g * .22) / 1.4);
}`];
const BALL = [HEAD + `
layout(location=0) in vec3 p; uniform mat4 M; uniform vec3 c; uniform float r; out vec3 n, wp; void main() { n = p; wp = c + p * r; gl_Position = M * vec4(wp, 1.); }`, HEAD + `
in vec3 n, wp; uniform vec3 eye; uniform float alpha, turn, time, lit; uniform sampler2D ground, mask; out vec4 o;
void main() {
  vec3 N = normalize(n), v = normalize(eye - wp), L = ${SUN}, e = vec3(N.x * cos(turn) - N.z * sin(turn), N.y, N.x * sin(turn) + N.z * cos(turn));
  // textureGrad: the seam of the map, at 180 degrees, must not be blurred
  vec2 uv = vec2(atan(-e.z, e.x) / 6.2831853 + .5, .5 - asin(clamp(e.y, -1., 1.)) / 3.14159265), dx = dFdx(e.xy) * .3, dy = dFdy(e.xy) * .3; vec4 t = textureGrad(ground, uv, dx, dy);
  float land = textureGrad(mask, uv, dx, dy).r, sky = textureGrad(mask, uv + vec2(time * .0005, 0.), dx, dy).g * .5, day = smoothstep(-.35, .9, dot(N, L)), rim = pow(1. - max(dot(N, v), 0.), 2.6);
  vec3 c = t.rgb * t.rgb * (.32 + 1.5 * day) + vec3(.75, .8, .85) * pow(max(dot(N, normalize(L + v)), 0.), 60.) * (1. - land) * .22;
  c = mix(c, vec3(.2, .26, .34) * (.25 + day), sky * .55) + vec3(1., .62, .24) * t.a * 1.4 * (1. - .55 * day) * (.35 + .65 * lit) * (1. - sky * .5) + vec3(.12, .32, .72) * rim * (.25 + .95 * day);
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
// Lights that run along fixed ways, as in a glass thread: the ways are written once, and the graphics card moves the lights
const FLOW = [HEAD + `
layout(location=0) in vec3 p; layout(location=1) in vec3 way; layout(location=2) in vec4 f; layout(location=3) in vec4 c; layout(location=4) in vec2 g;
uniform mat4 M; uniform float time, ring; uniform vec2 px; out vec4 col; out vec2 look; out float side, train;
vec3 at(vec3 v) {
  if (ring < .5) return v;
  float th = v.x + time * ${SPIN}, ph = v.y + v.x * ${TWIST}. + time * ${ROLL}, r = ${RING}. + v.z * cos(ph), y = v.z * sin(ph), z = sin(th) * r;
  return vec3(cos(th) * r, y * ${Math.cos(TILT)} - z * ${Math.sin(TILT)} + ${MIDDLE}., y * ${Math.sin(TILT)} + z * ${Math.cos(TILT)});
}
void main() {  // f: its side (-1, 1), its place in the train of lights, its width, the trains that pass each second. g: the tail of a light, the glow of the thread
  vec4 A = M * vec4(at(p), 1.), B = M * vec4(at(p + way * .04), 1.); vec2 d = normalize((B.xy / B.w - A.xy / A.w) * px + 1e-6);
  A.xy += vec2(-d.y, d.x) * f.x * max(f.z * px.y / A.w, 1.4) * 2. / px * A.w;
  gl_Position = A; col = c; look = g; side = f.x; train = f.y + time * f.w;
}`, HEAD + `
in vec4 col; in vec2 look; in float side, train; uniform float k; out vec4 o;
void main() {
  float x = fract(train), light = exp(-x / look.x) * smoothstep(0., look.x * .35, x), wide = exp(-side * side * mix(16., 3., light)) * (1. - side * side);
  o = vec4(mix(col.rgb, vec3(1., .94, .84), light * light * .7) * (look.y + light * 3.4) * col.a * wide * k, 1.);
}`];
const LESS = [HEAD + PASS, HEAD + `
in vec2 u; uniform sampler2D t; uniform vec2 d; uniform float cut; out vec4 o;  // a quarter of the size: 4 reads between the pixels see all 16
vec3 glow(float x, float y) { return max(texture(t, u + d * vec2(x, y)).rgb - cut, 0.); }
void main() { o = vec4((glow(1., 1.) + glow(-1., 1.) + glow(1., -1.) + glow(-1., -1.)) * .25, 1.); }`];
const BLUR = [HEAD + PASS, HEAD + `
in vec2 u; uniform sampler2D t; uniform vec2 d; out vec4 o;
void main() {  // each read, between two pixels, takes both
  vec3 c = texture(t, u).rgb; float s = 1.;
  for (float i = 1.; i < 9.; i += 2.) { float a = exp(-i * i / 24.), b = exp(-(i + 1.) * (i + 1.) / 24.), w = a + b; vec2 x = d * (i + b / w); c += (texture(t, u + x).rgb + texture(t, u - x).rgb) * w; s += 2. * w; }
  o = vec4(c / s, 1.); }`];
const LAST = [HEAD + PASS, HEAD + `
in vec2 u; uniform sampler2D t, b, b2; uniform float fade, rush, aspect; uniform vec2 to_; uniform vec3 dim; out vec4 o;
void main() {
  vec3 c = texture(t, u).rgb;
  if (rush > .01) { vec2 d = (u - to_) * rush * .16; c *= .28; for (int i = 1; i < 6; i++) c += texture(t, u - d * float(i) / 5.).rgb * .144; }  // speed
  c += texture(b, u).rgb * .55 + texture(b2, u).rgb * .75; float m = max(max(c.r, c.g), c.b) + 1e-4, to = 1. - exp(-m * 1.22);
  c = mix(c * to / m, vec3(to), smoothstep(1.6, 6., m) * .6); vec2 d = u - .5; c *= 1. - dot(d, d) * .5;
  // the words stay readable: darker on the left, at the bottom, or around the drawings on the right
  float x = (d.x * .966 * aspect + d.y * .259) / (.966 * aspect + .259) + .5, dark = max(dim.x * .9 * (1. - smoothstep(.1, .62, x)), max(dim.y * .94 * (1. - smoothstep(.28, .7, u.y)), dim.z * .85 * clamp(1. - length((u - vec2(.79, .38)) / vec2(.26, .6)), 0., 1.)));
  c = mix(c, vec3(.0235, .047, .086), dark);
  float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5) - .5; o = vec4((c + n * .014) * fade, 1.); }`];

/** Where the parts of the model stand once they have left: a road that turns, from the left to the far right. */
export const road = (i, n) => [(i - (n - 1) / 2) * 11.5, Math.sin(i * 1.15 + 0.6) * 12];

export class World {
  constructor(canvas, {parts, kinds, cities, small}) {
    const gl = this.gl = canvas.getContext("webgl2", {antialias: false, alpha: false, depth: false});
    if (!gl) throw new Error("no WebGL 2");
    Object.assign(this, {canvas, parts, kinds, small, count: TOWER + (small ? 900 : 1900), time: 0, turn: 2.2, lit: 0.2, fade: 0, warm: 1, sharp: 1, sparks: [], wires: [], flows: {}, cities, part: new Float32Array(64), heart: new Float32Array(64)});
    parts.forEach((n, i) => { const [x, z] = road(i, parts.length); this.heart.set([x, 0.9 + n * RISE / 2, z, 0], i * 4); });
    this.programs = Object.fromEntries(Object.entries({BLOCK, FLOOR, SKY, BAKE, BALL, AIR, SPARK, WIRE, FLOW, LESS, BLUR, LAST}).map(([k, v]) => [k, this.program(...v)]));
    this.sphere(cities);
    this.scenes = {scatter: this.scatter(), ring: this.ring(), tower: this.tower(), slices: this.slices(), line: this.line(), wake: this.tower(), globe: this.globe()};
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
  earth() {  // a map of the world: red, the land; green, the lights of the cities. Then what the ground and the clouds look like
    if (this.ground) return;
    const gl = this.gl, c = document.createElement("canvas"), W = c.width = this.small ? 2048 : 4096, H = c.height = W / 2, g = c.getContext("2d"), at = (lon, lat) => [(lon + 180) / 360 * W, (90 - lat) / 180 * H];
    const shape = (list, color) => { g.fillStyle = color; for (const l of list) {  // through the middles of the sides: no corner is sharp
      const p = []; for (let i = 0; i < l.length; i += 2) p.push(at(l[i], l[i + 1]));
      const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; g.beginPath(); g.moveTo(...mid(p.at(-1), p[0]));
      p.forEach((a, i) => { const n = p[(i + 1) % p.length], q = Math.min(0.5, W / 700 / Math.hypot(a[0] - n[0], a[1] - n[1])), b = p.at(i - 1), r = Math.min(0.5, W / 700 / Math.hypot(a[0] - b[0], a[1] - b[1])); g.lineTo(lerp(a[0], b[0], r), lerp(a[1], b[1], r)); g.quadraticCurveTo(...a, lerp(a[0], n[0], q), lerp(a[1], n[1], q)); });
      g.closePath(); g.fill(); } };
    g.fillStyle = "#000"; g.fillRect(0, 0, W, H); shape(LAND, "#f00"); shape(LAKES, "#000");
    g.globalCompositeOperation = "lighter";
    const dot = document.createElement("canvas"), o = dot.getContext("2d"), R = dot.width = dot.height = 64, light = o.createRadialGradient(R / 2, R / 2, 0, R / 2, R / 2, R / 2);
    light.addColorStop(0, "rgba(0,255,0,.95)"); light.addColorStop(0.25, "rgba(0,255,0,.32)"); light.addColorStop(1, "rgba(0,255,0,0)"); o.fillStyle = light; o.fillRect(0, 0, R, R);
    for (const [lat, lon, people] of this.cities) { const [x, y] = at(lon, lat), r = W / 4096 * (7 + 7 * Math.sqrt(people)), wide = r / Math.max(0.2, Math.cos(lat * Math.PI / 180)); g.drawImage(dot, x - wide, y - r, 2 * wide, 2 * r); }
    const texture = (w, h, from) => {
      const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); from ? gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, from) : gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    gl.activeTexture(gl.TEXTURE0); const map = texture(W, H, c), fb = gl.createFramebuffer(); gl.generateMipmap(gl.TEXTURE_2D);
    const paint = (w, sky) => {
      const t = texture(w, w / 2); gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); gl.viewport(0, 0, w, w / 2);
      gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.bindVertexArray(this.plainVao); gl.bindTexture(gl.TEXTURE_2D, map); gl.uniform1i(this.use("BAKE", {sky}).map, 0); this.attribute(0, this.mesh.quad, 2); gl.drawArrays(gl.TRIANGLES, 0, 6);
      gl.bindTexture(gl.TEXTURE_2D, t); gl.generateMipmap(gl.TEXTURE_2D); return t;
    };
    this.ground = paint(W, 0); this.mask = paint(W / 2, 1); gl.deleteTexture(map); gl.deleteFramebuffer(fb);
  }
  /** Writes ways for lights, once. ways: {points, color(0 to 1) with its strength, speed, gap between two lights, tail, thread, width, seed}. on: "ring", or "globe" to turn with it. */
  flow(name, ways, on) {
    const gl = this.gl, out = [], ends = [], vao = gl.createVertexArray();
    for (const {points: p, color, speed, gap, tail, thread = 0, width, seed} of ways) {
      const n = p.length - 1, less = (a, b) => a.map((v, i) => v - b[i]), dir = p.map((_, i) => norm(less(p[Math.min(n, i + 1)], p[Math.max(0, i - 1)]))), far = [0];
      for (let i = 1; i <= n; i++) far.push(far[i - 1] + Math.hypot(...less(p[i], p[i - 1])));
      for (let i = 0; i < n; i++) for (const [j, side] of [[i, -1], [i + 1, -1], [i + 1, 1], [i, -1], [i + 1, 1], [i, 1]]) out.push(...p[j], ...dir[j], side, seed - far[j] / gap, width, speed / gap, ...color(far[j] / far[n]), tail / gap, thread);
      ends.push(out.length / 16);
    }
    gl.bindVertexArray(vao); const b = this.buffer(new Float32Array(out)); [[0, 3, 0], [1, 3, 3], [2, 4, 6], [3, 4, 10], [4, 2, 14]].forEach(([i, n, at]) => this.attribute(i, b, n, 64, at * 4));
    this.flows[name] = {vao, ends, on};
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
    for (const axis of [0, 1, 2]) for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      const p = [0, 0, 0], n = [0, 0, 0]; n[axis] = 1; p[axis] = 0.5; p[(axis + 1) % 3] = a / 2; p[(axis + 2) % 3] = b / 2; box.push(...p, ...n);
    }
    const ids = new Float32Array(this.count * 3);
    for (let i = 0; i < this.count; i++) { const f = Math.floor(i / 64); ids.set(i < TOWER ? [rnd(i * 1.37), this.partOf(f)[0], f] : [rnd(i * 1.37), i - TOWER < this.parts.length ? TOWER - i - 2 : -1, 0], i * 3); }
    const ball = [], N = 48;
    for (let i = 0; i < N; i++) for (let j = 0; j < N * 2; j++) {
      const at = (a, b) => { const t = a / N * Math.PI, f = b / N * Math.PI; return [Math.sin(t) * Math.cos(f), Math.cos(t), Math.sin(t) * Math.sin(f)]; };
      const [a, b, c, d] = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)]; ball.push(...a, ...c, ...b, ...a, ...d, ...c);
    }
    this.mesh = {box: this.buffer(new Float32Array(box)), sides: this.buffer(new Uint16Array([0, 4, 8].flatMap((i) => [i, i + 1, i + 2, i, i + 2, i + 3])), gl.ELEMENT_ARRAY_BUFFER), ids: this.buffer(ids), quad: this.buffer(new Float32Array([-1, -1, 1, -1, 1, 1, -1, -1, 1, 1, -1, 1])), ball: this.buffer(new Float32Array(ball)), balls: ball.length / 3, free: gl.createBuffer()};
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
    const gl = this.gl, cw = this.canvas.clientWidth, ch = this.canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 1.6, Math.sqrt(PIXELS / (cw * ch))) * this.sharp, w = Math.round(cw * dpr), h = Math.round(ch * dpr);
    if (this.w === w && this.h === h) return;
    Object.assign(this, {w, h, dpr, aspect: w / h});
    this.canvas.width = w; this.canvas.height = h;
    for (const t of this.targets || []) { gl.deleteFramebuffer(t.fb); t.tex && gl.deleteTexture(t.tex); (t.rb || []).forEach((r) => gl.deleteRenderbuffer(r)); }
    // light brighter than white, where the graphics card can keep it: it is what makes the glow
    this.deep ??= gl.getExtension("EXT_color_buffer_float") ? [gl.R11F_G11F_B10F, gl.RGB, gl.HALF_FLOAT] : gl.getExtension("EXT_color_buffer_half_float") ? [gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT] : [gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE];
    const target = (tw, th) => {
      const tex = gl.createTexture(), fb = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, this.deep[0], tw, th, 0, this.deep[1], this.deep[2], null);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
      return {fb, tex, w: tw, h: th};
    };
    const fb = gl.createFramebuffer(), rb = [gl.createRenderbuffer(), gl.createRenderbuffer()], n = Math.min(this.sharp < 1 ? 2 : 4, ...gl.getInternalformatParameter(gl.RENDERBUFFER, this.deep[0], gl.SAMPLES).slice(0, 1));
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    [[this.deep[0], gl.COLOR_ATTACHMENT0], [gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT]].forEach(([format, where], i) => { gl.bindRenderbuffer(gl.RENDERBUFFER, rb[i]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, format, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, where, gl.RENDERBUFFER, rb[i]); });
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

  /** from, to: names of scenes, k: 0 to 1 between them. cam: {eye, to, fov, shift}. flows: [name, light, part of the ways]. dim: what is darker for the words. */
  draw({from, to, k, cam, tint = 0, lift = 9, floor = 1, ball = 0, thick = 0.0058, order = 0, card = 0, rush = 0, flows = [], dim = [0, 0, 0]}) {
    this.resize(); if (ball > 0.01) this.earth();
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
      gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE); gl.bindVertexArray(this.vao); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.mesh.sides);
      this.attribute(0, this.mesh.box, 3, 24, 0); this.attribute(1, this.mesh.box, 3, 24, 12);
      const [A, B] = [this.buffers[from], this.buffers[to]];
      [[2, A.at, 3], [3, A.size, 3], [4, A.col, 4], [5, B.at, 3], [6, B.size, 3], [7, B.col, 4], [8, this.mesh.ids, 3]].forEach(([i, b, n]) => this.attribute(i, b, n, 0, 0, 1));
      const is = (name) => [from === name ? 1 : 0, to === name ? 1 : 0];
      this.use("BLOCK", {...common, k, lift, tint, mirror, order, card, heart: this.heart, shade: floor, turn: this.turn, lit: this.lit, globe: [...is("globe"), this.up], ring: is("ring"), part: this.part});
      gl.drawElementsInstanced(gl.TRIANGLES, 18, gl.UNSIGNED_SHORT, 0, this.count);
      gl.bindVertexArray(this.plainVao); gl.enable(gl.BLEND);
    };
    if (floor > 0.01) {
      if (this.sharp > 0.7) blocks(-1);  // what the floor reflects: the same world, upside down
      gl.disable(gl.CULL_FACE); this.use("FLOOR", {...common, size: 400, y: 0, alpha: floor, warm: this.warm}); this.attribute(0, this.mesh.quad, 2); gl.disableVertexAttribArray(1); gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    if (ball > 0.01) {
      gl.enable(gl.CULL_FACE); [this.ground, this.mask].forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); }); this.attribute(0, this.mesh.ball, 3); gl.disableVertexAttribArray(1);
      const u = {...common, c: [0, this.up, 0], r: this.R * smooth(ball), alpha: ball, turn: this.turn, lit: this.lit};
      const maps = this.use("BALL", u); gl.uniform1i(maps.ground, 0); gl.uniform1i(maps.mask, 1); gl.drawArrays(gl.TRIANGLES, 0, this.mesh.balls);
      gl.cullFace(gl.FRONT); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false); this.use("AIR", {...u, r: u.r * 1.2}); gl.drawArrays(gl.TRIANGLES, 0, this.mesh.balls);
      gl.cullFace(gl.BACK); gl.depthMask(true); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    }
    blocks(1);

    // light, added to what is there: the ways, lines, then sparks
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false); gl.disable(gl.CULL_FACE);
    for (const [name, light, part = 1] of flows) {
      const {vao, ends, on} = this.flows[name], c = Math.cos(this.turn), s = Math.sin(this.turn), n = Math.ceil(ends.length * part); if (light < 0.01 || !n) continue;
      gl.bindVertexArray(vao); this.use("FLOW", {...common, M: on === "globe" ? times(this.M, [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, this.up, 0, 1]) : this.M, ring: on === "ring" ? 1 : 0, px: [w, h], k: light}); gl.drawArrays(gl.TRIANGLES, 0, ends[n - 1]);
    }
    gl.bindVertexArray(this.plainVao);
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
    gl.invalidateFramebuffer(gl.READ_FRAMEBUFFER, [gl.COLOR_ATTACHMENT0, gl.DEPTH_ATTACHMENT]);  // the next picture does not need them
    let from_ = full, cut = 0.6;
    for (const [a, b] of [[one, two], [three, four]]) {  // two glows: a small one, then a wide one made from it
      quad("LESS", a.fb, a.w, a.h, {d: [1 / from_.w, 1 / from_.h], cut}, [["t", from_.tex]]);
      quad("BLUR", b.fb, b.w, b.h, {d: [1 / a.w, 0]}, [["t", a.tex]]);
      quad("BLUR", a.fb, a.w, a.h, {d: [0, 1 / a.h]}, [["t", b.tex]]);
      from_ = a; cut = 0;
    }
    quad("LAST", null, w, h, {fade: this.fade, rush, dim, aspect: this.aspect, to_: cam.shift.map((v) => v / 2 + 0.5)}, [["t", full.tex], ["b", one.tex], ["b2", three.tex]]);
  }
  spark(p, size, c, a = 1) { this.sparks.push(...p, size, ...c, a); }
  wire(a, b, c, x, y = x) { this.wires.push(...a, 1, ...c, x, ...b, 1, ...c, y); }
}
export {FLOORS, HIGH, RISE, clamp, lerp, smooth, rnd, GOLD};
