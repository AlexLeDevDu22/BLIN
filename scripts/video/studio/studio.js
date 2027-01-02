// A small film studio: it follows rays of light through a scene, hundreds for each pixel, and adds them up. Soft shadows, reflections, the blur of the
// lens and of the movement all come from that. One thing stands on the stage: the mark of BLIN, in one piece or cut into the layers of a model.
//   const s = studio(canvas); s.draw(scene(0), scene(1 / 60), 128)        // what a scene holds: scenes.js
// No library. What is drawn here is never run on the website, which only plays the films (studio.py).

export const MARK = {  // the logo: corners and radii, in its box of 460 by 270 (site/public/brand)
  top: [[[-30.2, 70], [82.8, 0], [268.1, 0], [328.7, 60.7], [286.3, 103.1], [253.2, 70]], [12, 24.2, 71.9, 14, 14, 54.3]],
  middle: [[[-30.2, 170], [82.8, 100], [240.8, 100], [275.8, 135], [240.8, 170]], [12, 24.2, 24.2, 14, 24.2]],
  bottom: [[[-30.2, 270], [82.8, 200], [253.2, 200], [286.3, 166.9], [328.7, 209.3], [268.1, 270]], [12, 24.2, 54.3, 14, 14, 71.9]],
  answer: [[[296.8, 135], [381.3, 50.5], [465.8, 135], [381.3, 219.5]], [14, 14, 14, 14]],
};
const UNIT = 27, WIDE = [-10, 10], DEEP = [-7, 7], TW = 960, TH = 672;  // 27 of the logo are 1 on the stage, its middle is at 0

/** The outline of a polygon with rounded corners, as many short lines. */
function outline([corners, radii]) {
  const n = corners.length, out = [];
  for (let i = 0; i < n; i++) {
    const [vx, vy] = corners[i], a = corners[(i + n - 1) % n], b = corners[(i + 1) % n], la = Math.hypot(a[0] - vx, a[1] - vy), lb = Math.hypot(b[0] - vx, b[1] - vy);
    const ax = (a[0] - vx) / la, ay = (a[1] - vy) / la, bx = (b[0] - vx) / lb, by = (b[1] - vy) / lb, half = Math.acos(ax * bx + ay * by) / 2, r = radii[i], t = r / Math.tan(half);
    const lm = Math.hypot(ax + bx, ay + by), k = r / Math.sin(half), cx = vx + (ax + bx) / lm * k, cy = vy + (ay + by) / lm * k;
    const p = Math.atan2(vy + ay * t - cy, vx + ax * t - cx); let q = Math.atan2(vy + by * t - cy, vx + bx * t - cx); while (q - p > Math.PI) q -= 2 * Math.PI; while (q - p < -Math.PI) q += 2 * Math.PI;
    for (let j = 0; j <= 24; j++) { const u = p + (q - p) * j / 24; out.push([(cx + r * Math.cos(u) - 230) / UNIT, (cy + r * Math.sin(u) - 135) / UNIT]); }
  }
  return out;
}
/** For each point of the stage, how far each of the four shapes is. Negative inside. */
function distances() {
  const out = new Float32Array(TW * TH * 4);
  Object.values(MARK).forEach((shape, c) => {
    const o = outline(shape), n = o.length;
    for (let y = 0; y < TH; y++) for (let x = 0; x < TW; x++) {
      const px = WIDE[0] + (x + .5) / TW * (WIDE[1] - WIDE[0]), py = DEEP[0] + (y + .5) / TH * (DEEP[1] - DEEP[0]); let best = 1e9, inside = false;
      for (let i = 0, j = n - 1; i < n; j = i++) {
        const ax = o[j][0], ay = o[j][1], dx = o[i][0] - ax, dy = o[i][1] - ay, l = dx * dx + dy * dy, t = l ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l)) : 0, ex = px - ax - dx * t, ey = py - ay - dy * t;
        best = Math.min(best, ex * ex + ey * ey); if (o[i][1] > py !== ay > py && px < (ax - o[i][0]) * (py - o[i][1]) / (ay - o[i][1]) + o[i][0]) inside = !inside;
      }
      out[(y * TW + x) * 4 + c] = Math.sqrt(best) * (inside ? -1 : 1);
    }
  });
  return out;
}

const VERT = `#version 300 es
in vec2 p; out vec2 uv; void main() { uv = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`;

const TRACE = `#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
in vec2 uv; layout(location=0) out vec4 color; layout(location=1) out vec4 shape; layout(location=2) out vec4 extra;
uniform sampler2D mark, table, picks; uniform vec2 size; uniform int from, rays;
uniform vec3 eye, aim, eye1, aim1; uniform float fov, lens, focus;       // where the camera is when the exposure starts, and when it ends
uniform vec4 row; uniform vec2 blade; uniform float start;                               // from a layer to the next, its thickness, layers in a machine, between two machines
uniform vec4 tall, tall1; uniform float soft, power;                       // the heights of the three bars and of the answer. power: of all the layers that shine
uniform vec3 shift[4], shift1[4]; uniform bool apart, endless;                    // where the three bars and the answer are
uniform vec3 glow; uniform vec2 shine; uniform float edge;
uniform vec3 skin, skinF, ground, groundF, sky, low, answerSkin, mist; uniform vec4 rough;  // rough: layers, floor, answer, grain of the floor
uniform float fog, limit; uniform vec3 page; uniform vec3 boxAt[3], boxU[3], boxV[3], boxE[3]; uniform int boxes; uniform float most;
const float PI = 3.14159265; const vec2 LO = vec2(${WIDE[0]}., ${DEEP[0]}.), HI = vec2(${WIDE[1]}., ${DEEP[1]}.);

// ---- chance, well spread: Sobol points, shuffled for each pixel (Burley 2020)
uint seed; int pair; uint number;
uint mixed(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return x; }
uint back(uint x) { x = (x >> 16) | (x << 16); x = ((x & 0xff00ff00u) >> 8) | ((x & 0x00ff00ffu) << 8); x = ((x & 0xf0f0f0f0u) >> 4) | ((x & 0x0f0f0f0fu) << 4); x = ((x & 0xccccccccu) >> 2) | ((x & 0x33333333u) << 2); return ((x & 0xaaaaaaaau) >> 1) | ((x & 0x55555555u) << 1); }
uint shuffled(uint x, uint s) { x = back(x); x += s; x ^= x * 0x6c50b47cu; x ^= x * 0xb82f1e52u; x ^= x * 0xc7afe638u; x ^= x * 0x8d22f6e6u; return back(x); }
vec2 rnd() {
  uint s = mixed(seed + uint(pair++) * 0x9e3779b9u), i = shuffled(number, s), y = 0u, v = 0x80000000u;
  for (uint k = i; k != 0u; k >>= 1) { if ((k & 1u) != 0u) y ^= v; v ^= v >> 1; }
  return vec2(float(shuffled(back(i), mixed(s + 1u)) >> 8), float(shuffled(y, mixed(s + 2u)) >> 8)) / 16777216.;
}
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.7, 289.3))) * 43758.5453); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }

// ---- the stage
float now;  // 0 to 1, in the exposure
vec4 flat4(vec2 p) { vec2 q = clamp(p, LO + .03, HI - .03); return texture(mark, (q - LO) / (HI - LO)) + length(p - q); }
vec3 layer(float x) {  // the middle of the nearest layer, its number, how far the next one may begin
  float G = row.z * row.x + row.w, k = floor((x - start) / G), f = x - start - k * G, j = clamp(floor(f / row.x), 0., row.z - 1.);
  if (f > row.z * row.x + row.w * .5) { k += 1.; j = 0.; }
  float c = start + k * G + (j + .5) * row.x, l = row.x * .5 + (j < .5 ? row.w * .5 : 0.), r = row.x * .5 + (j > row.z - 1.5 ? row.w * .5 : 0.); return vec3(c, k * row.z + j, min(x - c + l, c + r - x));
}
// the table: for each bar and each layer, its height, how high it floats, its light, and the highest point around it. Two rows: start and end of the exposure
vec4 layerOf(float id, int bar) { int x = clamp(int(id), 0, 255); return mix(texelFetch(table, ivec2(x, bar * 4), 0), texelFetch(table, ivec2(x, bar * 4 + 1), 0), now); }
vec2 sizeOf(float id, int bar) { int x = clamp(int(id), 0, 255); return mix(texelFetch(table, ivec2(x, bar * 4 + 2), 0), texelFetch(table, ivec2(x, bar * 4 + 3), 0), now).xy; }
float block(vec3 q) { q += soft; return min(max(q.x, max(q.y, q.z)), 0.) + length(max(q, 0.)) - soft; }
vec3 where(int i) { return mix(shift[i], shift1[i], now); }
float bar(vec3 p, int i, float d2) {
  float h = mix(tall[i], tall1[i], now), edge = mix(blade.x, blade.y, now), whole = 1e9; if (edge < 12.) whole = max(block(vec3(-1., d2, abs(p.y - h * .5) - h * .5)), edge - p.x); if (edge < -9.5) return whole;
  vec3 l = layer(p.x); vec4 L = layerOf(l.y, i); float next = max(l.z, .004), up = max(d2, p.y - L.w); if (L.x <= 0.) return min(whole, max(next, up));
  vec2 S = sizeOf(l.y, i); return min(whole, max(min(block(vec3(abs(p.x - l.x - S.y) - S.x * .5, d2, abs(p.y - L.y - L.x * .5) - L.x * .5)), max(next, up)), p.x - edge));
}
const float ROW = ${(100 / UNIT).toFixed(5)}, HALF = ${(35 / UNIT).toFixed(5)};
float rowOf(float z) { return floor(z / ROW + .5); }
float moved(float r) { return abs(r) < 1.5 ? 0. : (row.z * row.x + row.w) * floor(hash(vec2(r, 3.)) * 7. - 3.); }
float scene(vec3 p, out int id) {
  float best; id = 1;
  if (endless) { float r = rowOf(p.z), z = abs(p.z - r * ROW), d = z - HALF; id = int(mod(r + 301., 3.)) + 1; best = d > .25 ? d : bar(vec3(p.x + moved(r), p.yz), id - 1, d); return min(best, max(ROW - HALF - z, .004)); }
  if (apart) {
    best = 1e9;
    for (int i = 0; i < 4; i++) { vec3 q = p - where(i); float d2 = flat4(q.xz)[i], h = mix(tall.w, tall1.w, now), d = i == 3 ? block(vec3(-1., d2, abs(q.y - h * .5) - h * .5)) : d2 > .5 ? d2 : bar(q, i, d2); if (d < best) { best = d; id = i + 1; } }
    return best;
  }
  vec4 d = flat4(p.xz); int i = d.x < d.y ? d.x < d.z ? 0 : 2 : d.y < d.z ? 1 : 2; float h = mix(tall.w, tall1.w, now), a = block(vec3(-1., d.w, abs(p.y - h * .5) - h * .5));
  best = d[i] > .25 ? d[i] : bar(p, i, d[i]); id = i + 1; if (a < best) { best = a; id = 4; } return best;
}
struct Hit { float t; int id; vec3 at, n; };
Hit follow(vec3 o, vec3 d, float far) {
  Hit h; h.t = far; h.id = 0;
  if (d.y < -1e-5) { float t = -o.y / d.y; if (t > 1e-4 && t < h.t) { h.t = t; h.id = 5; h.n = vec3(0, 1, 0); } }
  vec3 w = endless ? vec3(24., most, 60.) : vec3(11., most, 7.), a = (vec3(-w.x, 0., -w.z) - o) / d, b = (w - o) / d, n = min(a, b), f = max(a, b); float t = max(max(n.x, n.y), max(n.z, 0.)), end = min(min(f.x, f.y), min(f.z, h.t)); int id;
  for (int i = 0; i < (endless ? 320 : 150) && t < end; i++) { float s = scene(o + d * t, id); if (s < 4e-4 + 1e-4 * t) { h.t = t; h.id = id; break; } t += s; }
  h.at = o + d * h.t;
  if (h.id > 0 && h.id < 5) { int k; vec2 e = vec2(1, -1) * 7e-4; h.n = normalize(e.xyy * scene(h.at + e.xyy, k) + e.yyx * scene(h.at + e.yyx, k) + e.yxy * scene(h.at + e.yxy, k) + e.xxx * scene(h.at + e.xxx, k)); }
  return h;
}
vec3 light(Hit h) {  // what a surface gives by itself
  if (h.id == 4) {
    vec3 q = h.at - (apart ? where(3) : vec3(0.)); vec2 m = q.xz - vec2(${((381.3 - 230) / UNIT).toFixed(5)}, 0.); float r = length(m), up = clamp(q.y / max(tall.w, .01), 0., 1.), core = h.n.y > .7 ? .5 + .75 * exp(-r * r * .42) : mix(1.1, .42, up);
    return mix(glow, vec3(dot(glow, vec3(.3, .6, .1))), .16 * core) * mix(shine.x, shine.y, now) * core; }
  if (h.id == 0 || h.id == 5) return vec3(0.);
  vec3 q = h.at - (apart ? where(h.id - 1) : vec3(0.)); if (endless) q.x += moved(rowOf(q.z)); if (q.x > mix(blade.x, blade.y, now)) return vec3(0.); float e = layerOf(layer(q.x).y, h.id - 1).z;
  return glow * e * (abs(h.n.x) > .7 ? 1. : edge);
}

// ---- light and matter
mat3 basis(vec3 n) { float s = n.z >= 0. ? 1. : -1., a = -1. / (s + n.z), b = n.x * n.y * a; return mat3(vec3(1. + s * n.x * n.x * a, s * b, -s * n.x), vec3(b, s + n.y * n.y * a, -n.y), n); }
vec3 facet(vec3 v, float a, vec2 u) {  // a small mirror of a rough surface, among those that are seen (Heitz 2018)
  vec3 h = normalize(vec3(a * v.xy, v.z)); float l = dot(h.xy, h.xy); vec3 s = l > 0. ? vec3(-h.y, h.x, 0.) / sqrt(l) : vec3(1, 0, 0), t = cross(h, s); float r = sqrt(u.x), f = 2. * PI * u.y, x = r * cos(f), y = r * sin(f), k = .5 * (1. + h.z);
  y = (1. - k) * sqrt(1. - x * x) + k * y; vec3 m = x * s + y * t + sqrt(max(0., 1. - x * x - y * y)) * h; return normalize(vec3(a * m.xy, max(0., m.z)));
}
vec3 panel(int i, vec3 o, vec3 d, float far) {  // the lamps are seen in reflections only, never by the camera
  vec3 n = cross(boxU[i], boxV[i]); float k = dot(d, n), t = dot(boxAt[i] - o, n) / k; if (t < 1e-3 || t > far || k > 0.) return vec3(0.);
  vec3 q = o + d * t - boxAt[i]; float u = dot(q, boxU[i]) / dot(boxU[i], boxU[i]), v = dot(q, boxV[i]) / dot(boxV[i], boxV[i]); return abs(u) < 1. && abs(v) < 1. ? boxE[i] * smoothstep(1., .8, abs(u)) * smoothstep(1., .8, abs(v)) : vec3(0.);
}
vec3 direct(vec3 p, vec3 n) {  // one ray to one of the lights
  vec2 c = rnd(), u = rnd(); float pw = power > 0. ? .4 : 0., pa = max(shine.x, shine.y) > .02 && !endless ? .25 : 0., pb = 1. - pw - pa; vec3 o = p + n * 2e-3;
  if (c.x < pw) {  // a layer that shines, more often when it shines more
    vec4 k = texelFetch(picks, ivec2(min(int(c.y * 1024.), 1023), 0), 0); int b = int(k.x); vec4 L = layerOf(k.y, b); vec3 s = apart ? where(b) : vec3(0.);
    float side = p.x > k.z + s.x ? 1. : -1., mid = (float(b) - 1.) * ${(100 / UNIT).toFixed(5)}; vec2 S = sizeOf(k.y, b); vec3 q = s + vec3(k.z + S.y + side * S.x * .5, L.y + u.x * L.x, mid + (u.y * 2. - 1.) * ${(35 / UNIT).toFixed(5)}), d = q - o; float r2 = dot(d, d); d /= sqrt(r2);
    float cs = dot(n, d), cl = -d.x * side; if (cs <= 0. || cl <= 0.) return vec3(0.);
    Hit t = follow(o, d, sqrt(r2) + .1); if (t.id != b + 1 || distance(t.at, q) > .03) return vec3(0.);
    return light(t) * cs * cl / r2 * L.x * ${(70 / UNIT).toFixed(5)} / (k.w * pw) / PI;
  }
  if (c.x < pw + pa) {
    vec3 s = apart ? where(3) : vec3(0.), m = s + vec3(${((381.3 - 230) / UNIT).toFixed(5)}, 0., 0.); float h = tall.w, a = ${(59.75 / UNIT).toFixed(5)}, top = 4. * a * a, all = top + 8. * a * h, g = c.y * all; vec3 q, ln; vec2 x = vec2(.70710678), y = vec2(-.70710678, .70710678);
    if (g < top) { vec2 f = (u * 2. - 1.) * a; q = m + vec3(x.x * f.x + y.x * f.y, h, x.y * f.x + y.y * f.y); ln = vec3(0, 1, 0); }
    else { int f = int((g - top) / (2. * a * h)); vec2 d = f == 0 ? x : f == 1 ? -x : f == 2 ? y : -y, e = vec2(-d.y, d.x) * (u.x * 2. - 1.) * a; q = m + vec3(d.x * a + e.x, u.y * h, d.y * a + e.y); ln = vec3(d.x, 0., d.y); }
    vec3 d = q - o; float r2 = dot(d, d); d /= sqrt(r2); float cs = dot(n, d), cl = -dot(d, ln); if (cs <= 0. || cl <= 0.) return vec3(0.);
    Hit t = follow(o, d, sqrt(r2) + .1); if (t.id != 4 || distance(t.at, q) > .12) return vec3(0.);
    return light(t) * cs * cl / r2 * all / pa / PI;
  }
  if (boxes == 0) return vec3(0.);
  int i = int(c.y * float(boxes)); vec2 f = u * 2. - 1.; vec3 q = boxAt[i] + boxU[i] * f.x + boxV[i] * f.y, d = q - o, ln = cross(boxU[i], boxV[i]); float area = length(ln) * 4., r2 = dot(d, d); ln = normalize(ln); d /= sqrt(r2);
  float cs = dot(n, d), cl = -dot(d, ln); if (cs <= 0. || cl <= 0.) return vec3(0.);
  if (follow(o, d, sqrt(r2)).id != 0) return vec3(0.);
  return boxE[i] * smoothstep(1., .8, abs(f.x)) * smoothstep(1., .8, abs(f.y)) * cs * cl / r2 * area * float(boxes) / pb / PI;
}
vec4 first; float kind;
vec3 above(vec3 d) { return mix(low, sky, smoothstep(-.1, .8, d.y)); }
vec3 open(vec3 p) {  // the light that the floor would get if nothing stood on it
  vec3 s = vec3(0.); for (int i = 0; i < 16; i++) { float u = (float(i) + .5) / 16.; s += above(vec3(0., sqrt(u), 0.)) / 16.; }
  for (int i = 0; i < boxes; i++) { vec3 ln = cross(boxU[i], boxV[i]); float area = length(ln) * 4.; ln = normalize(ln);
    for (int k = 0; k < 64; k++) { vec2 f = (vec2(float(k % 8), float(k / 8)) + .5) / 4. - 1.; vec3 d = boxAt[i] + boxU[i] * f.x + boxV[i] * f.y - p; float r2 = dot(d, d); d /= sqrt(r2); s += boxE[i] * smoothstep(1., .8, abs(f.x)) * smoothstep(1., .8, abs(f.y)) * max(d.y, 0.) * max(-dot(d, ln), 0.) / r2 * area / 64. / PI; } }
  return s;
}
vec3 path(vec3 o, vec3 d) {
  vec3 sum = vec3(0.), by = vec3(1.); bool seen = true;  // seen: the last ray was a reflection, so a light that it meets was not counted yet
  for (int b = 0; b < 5; b++) {
    Hit h = follow(o, d, 400.); if (b == 0) { first = h.id == 0 ? vec4(0., 0., 0., 60.) : vec4(h.n, h.t); kind = float(h.id) + .5 * clamp(dot(light(h), vec3(.3, .6, .1)), 0., 1.); }
    if (b > 0 && seen) for (int i = 0; i < boxes; i++) sum += by * panel(i, o, d, h.t);
    if (b == 0 && fog > 0.) { float k = exp(-fog * max(h.t - 6., 0.)); sum += mist * (1. - k); by *= k; }
    if (h.id == 0) { sum += b == 0 && page.x > 0. ? page : by * above(d); break; }
    if (seen || endless && abs(h.at.z) > ROW * 1.5) sum += by * light(h);
    vec3 own = h.id == 5 ? ground : h.id == 4 ? answerSkin : skin, F0 = h.id == 5 ? groundF : h.id == 4 ? vec3(.045) : skinF; float a = h.id == 5 ? rough.y * (1. + rough.w * (noise(h.at.xz * 3.1) + .5 * noise(h.at.xz * 9.7) - .75)) : h.id == 4 ? rough.z : rough.x; a = max(a * a, .002);
    mat3 M = basis(h.n); vec3 v = -d * M; v.z = max(v.z, 1e-3); vec3 F = F0 + (1. - F0) * pow(1. - v.z, 5.) * (1. - sqrt(a)) ; float s = max(F.x, max(F.y, F.z)), m = max(own.x, max(own.y, own.z)) * (1. - s), ps = clamp(s / (s + m + 1e-4), .08, .92); vec2 c = rnd(), u = rnd();
    o = h.at + h.n * 1.5e-3;
    if (b == 0 && h.id == 5 && page.x > 0.) { by = page / open(h.at); sum += by * direct(h.at, h.n); float r = sqrt(u.x), f = 2. * PI * u.y; d = M * vec3(r * cos(f), r * sin(f), sqrt(1. - u.x)); seen = false; continue; }
    if (c.x < ps) {
      vec3 n = facet(v, a, u), l = reflect(-v, n); if (l.z <= 0.) break; float l2 = a * a, g = 2. / (1. + sqrt(1. + l2 * (1. - l.z * l.z) / (l.z * l.z)));
      by *= (F0 + (1. - F0) * pow(1. - max(dot(v, n), 0.), 5.) * (1. - sqrt(a))) * g / ps; d = M * l; seen = true;
    } else {
      by *= own * (1. - s) / (1. - ps); sum += by * direct(h.at, h.n); float r = sqrt(u.x), f = 2. * PI * u.y; d = M * vec3(r * cos(f), r * sin(f), sqrt(1. - u.x)); seen = false;
    }
    float q = max(by.x, max(by.y, by.z)); if (q < .004) break; if (b > 1) { if (c.y > q) break; by /= min(q, 1.); }
  }
  return sum;
}
void main() {
  vec3 sum = vec3(0.); vec4 shapes = vec4(0.); float sq = 0., kinds = 0., extraL = 0.; seed = mixed(uint(gl_FragCoord.x) + uint(gl_FragCoord.y) * 8192u);
  for (int i = 0; i < rays; i++) {
    number = uint(from + i); pair = 0; vec2 j = rnd(), l = rnd(); now = rnd().x;
    vec3 e = mix(eye, eye1, now), f = normalize(mix(aim, aim1, now) - e), x = normalize(cross(f, vec3(0, 1, 0))), y = cross(x, f); vec2 q = ((gl_FragCoord.xy - .5 + j) / size * 2. - 1.) * vec2(size.x / size.y, 1.) * tan(fov * .5);
    vec3 d = f + q.x * x + q.y * y, to = e + d * focus; float r = sqrt(l.x) * lens, t = 2. * PI * l.y; e += (x * cos(t) + y * sin(t)) * r; vec3 c = path(e, normalize(to - e));
    c *= min(1., limit / max(max(c.r, max(c.g, c.b)), 1e-4)); sum += c; shapes += first; kinds += kind; float l1 = log2(1. + 8. * dot(c, vec3(.3, .6, .1))); sq += l1 * l1; extraL += l1;  // a ray that found a lamp by luck must not leave a white point
  }
  color = vec4(sum, float(rays)); shape = shapes; extra = vec4(extraL, sq, kinds, 0.);
}`;

const CLEAN = `#version 300 es
precision highp float; in vec2 uv; layout(location=0) out vec4 color; layout(location=1) out vec4 shape; layout(location=2) out vec4 extra;
uniform sampler2D light, forms, more; uniform int stride; uniform float strength;  // light: the colour and its doubt. stride 0: prepares
float lum(vec3 c) { return log2(1. + 8. * dot(c, vec3(.3, .6, .1))); }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), size = textureSize(light, 0); vec4 c = texelFetch(light, p, 0), f = texelFetch(forms, p, 0), m = texelFetch(more, p, 0); shape = f; extra = m;
  if (stride == 0) { float n = c.a, top = 0.; c.rgb /= n; for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (x != 0 || y != 0) { vec4 q = texelFetch(light, clamp(p + ivec2(x, y), ivec2(0), size - 1), 0); top = max(top, dot(q.rgb, vec3(.3, .6, .1)) / max(q.a, 1.)); } float me = dot(c.rgb, vec3(.3, .6, .1)); if (me > top * 1.6) c.rgb *= top / me; f /= n; m /= n; float v = max(m.y - m.x * m.x, 0.) / n; color = vec4(c.rgb, v); shape = f; extra = m; return; }
  float v = 0., w = 0.; for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { float k = x * y != 0 ? 1. : x + y != 0 ? 2. : 4.; v += k * texelFetch(light, clamp(p + ivec2(x, y), ivec2(0), size - 1), 0).a; w += k; } v /= w;
  float l = lum(c.rgb), sl = strength * sqrt(v) + 4e-3; vec4 sum = vec4(0.); w = 0.; float h[3] = float[3](.375, .25, .0625);
  for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
    ivec2 q = p + ivec2(x, y) * stride; if (q.x < 0 || q.y < 0 || q.x >= size.x || q.y >= size.y) continue; vec4 d = texelFetch(light, q, 0), g = texelFetch(forms, q, 0); float a = h[abs(x)] * h[abs(y)];
    a *= exp(-abs(lum(d.rgb) - l) / sl) * exp(-dot(g.xyz - f.xyz, g.xyz - f.xyz) * 24.) * exp(-abs(g.w - f.w) / (.02 * f.w * float(stride) * .35 + .03)) * exp(-abs(texelFetch(more, q, 0).z - m.z) * 6.); sum += vec4(d.rgb, d.a * a) * a; w += a; }
  color = vec4(sum.rgb / w, sum.a / (w * w));
}`;

const DEVELOP = `#version 300 es
precision highp float; in vec2 uv; out vec4 color;
uniform sampler2D light; uniform vec2 size; uniform float exposure, bloom, dark, grain, frame, plain;
vec3 soft(float l) { vec2 s = exp2(l) / size; vec3 c = vec3(0.); float w = 0.; for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) { float k = exp(-.45 * float(x * x + y * y)); c += k * textureLod(light, uv + vec2(x, y) * s * .75, l).rgb; w += k; } return c / w; }
vec3 neutral(vec3 c) {  // Khronos PBR Neutral: a colour stays what it is until it is too bright
  float x = min(c.r, min(c.g, c.b)), o = x < .08 ? x - 6.25 * x * x : .04; c -= o; float p = max(c.r, max(c.g, c.b)); if (p < .76) return c; float d = 1. - .76, n = 1. - d * d / (p + d - .76); c *= n / p; return mix(c, vec3(n), 1. - 1. / (.15 * (p - n) + 1.)); }
float hash(vec3 p) { p = fract(p * .1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
void main() {
  vec3 c = textureLod(light, uv, 0.).rgb; if (bloom > 0.) c = mix(c, (soft(2.) + soft(3.5) + soft(5.) + soft(6.5)) * .25, bloom);
  vec2 q = uv - .5; c *= exposure * mix(1., smoothstep(1.05, .25, length(q * vec2(1.1, 1.))), dark);
  if (plain < .5) c = neutral(c); else c = mix(c, 1. - .04 * exp(-(c - .96) / .04), step(.96, c)); c = clamp(c, 0., 1.); c = mix(c * 12.92, 1.055 * pow(max(c, 0.), vec3(1. / 2.4)) - .055, step(.0031308, c));
  c += (hash(vec3(gl_FragCoord.xy, frame)) + hash(vec3(gl_FragCoord.yx, frame + 7.)) - 1.) * grain; color = vec4(c, 1.);
}`;

export function studio(canvas) {
  const g = canvas.getContext("webgl2", {antialias: false, preserveDrawingBuffer: true}); g.getExtension("EXT_color_buffer_float"); g.getExtension("EXT_float_blend"); g.getExtension("OES_texture_float_linear");
  const program = (frag) => {
    const p = g.createProgram(); for (const [kind, text] of [[g.VERTEX_SHADER, VERT], [g.FRAGMENT_SHADER, frag]]) { const s = g.createShader(kind); g.shaderSource(s, text); g.compileShader(s); if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(s)); g.attachShader(p, s); }
    g.bindAttribLocation(p, 0, "p"); g.linkProgram(p); if (!g.getProgramParameter(p, g.LINK_STATUS)) throw new Error(g.getProgramInfoLog(p)); const at = {}; return {p, at: (n) => at[n] ??= g.getUniformLocation(p, n)};
  };
  const trace = program(TRACE), clean = program(CLEAN), develop = program(DEVELOP), W = canvas.width, H = canvas.height; g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW); g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0);
  const texture = (w, h, inner, kind, data, min) => { const t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t); g.texImage2D(g.TEXTURE_2D, 0, inner, w, h, 0, g.RGBA, kind, data); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, min); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MAG_FILTER, g.LINEAR); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE); return t; };
  const far = texture(TW, TH, g.RGBA32F, g.FLOAT, distances(), g.LINEAR), table = texture(256, 12, g.RGBA32F, g.FLOAT, null, g.NEAREST), picks = texture(1024, 1, g.RGBA32F, g.FLOAT, null, g.NEAREST);
  const set = () => { const all = [0, 1, 2].map(() => texture(W, H, g.RGBA32F, g.FLOAT, null, g.LINEAR)), fb = g.createFramebuffer(); g.bindFramebuffer(g.FRAMEBUFFER, fb); all.forEach((t, i) => g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0 + i, g.TEXTURE_2D, t, 0)); g.drawBuffers([0, 1, 2].map((i) => g.COLOR_ATTACHMENT0 + i)); return {all, fb}; };
  const raw = set(), A = set(), B = set(), use = (unit, t) => { g.activeTexture(g.TEXTURE0 + unit); g.bindTexture(g.TEXTURE_2D, t); };
  const pad = (list, n, k) => Array.from({length: n}, (_, i) => list[i] ?? Array(k).fill(0)).flat();
  function put(s, e) {
    const u = trace.at, one = (n, v) => g.uniform1f(u(n), v), three = (n, v) => g.uniform3f(u(n), ...v), four = (n, v) => g.uniform4f(u(n), ...v);
    g.uniform2f(u("size"), W, H); three("eye", s.eye); three("aim", s.aim); three("eye1", e.eye); three("aim1", e.aim); one("fov", s.fov * Math.PI / 180); one("lens", s.lens); one("focus", s.focus);
    four("row", s.row); g.uniform2f(u("blade"), s.blade, e.blade); one("start", s.start); four("tall", s.tall); four("tall1", e.tall); one("soft", s.soft);
    // the table of the layers. A layer is [height, how high it floats, its light], given by the scene for a bar (0 1 2), its number and its place
    const [pitch, , per, gap] = s.row, G = per * pitch + gap, data = new Float32Array(256 * 12 * 4), lights = []; let high = 0;
    for (let b = 0; b < 3; b++) for (const [r, at] of [[0, s], [1, e]]) {
      const all = Array.from({length: 256}, (_, id) => { const x = s.start + Math.floor(id / per) * G + (id % per + .5) * pitch; const [h, y, l, w = s.row[1], dx = 0] = at.layer?.(b, id, x, Math.floor(id / per)) ?? [at.tall[b], 0, 0]; return [h, y, l, x, w, dx]; });
      all.forEach(([h, y, l, x, w, dx], id) => { let m = 0; for (let k = Math.max(0, id - 2); k <= Math.min(255, id + 2); k++) m = Math.max(m, all[k][0] + all[k][1]); high = Math.max(high, m); data.set([h, y, l, m + .002], ((b * 4 + r) * 256 + id) * 4); data.set([w, dx], ((b * 4 + 2 + r) * 256 + id) * 4); if (r === 0 && l > .01 && h > 0 && (s.endless || x > -9.6 && x < 4)) lights.push([b, id, x, l * h]); });
    }
    const power = lights.reduce((a, l) => a + l[3], 0), chosen = new Float32Array(4096); let n = 0, done = 0;
    for (const [b, id, x, l] of lights) { done += l; const to = Math.round(done / power * 1024), k = to - n; for (; n < to; n++) chosen.set([b, id, x, k / 1024], n * 4); }
    use(1, table); g.texSubImage2D(g.TEXTURE_2D, 0, 0, 0, 256, 12, g.RGBA, g.FLOAT, data); use(2, picks); g.texSubImage2D(g.TEXTURE_2D, 0, 0, 0, 1024, 1, g.RGBA, g.FLOAT, chosen); g.uniform1i(u("table"), 1); g.uniform1i(u("picks"), 2); one("power", power);
    g.uniform3fv(u("shift"), s.shift.flat()); g.uniform3fv(u("shift1"), e.shift.flat()); g.uniform1i(u("endless"), +!!s.endless); g.uniform1i(u("apart"), +(s.shift.flat().some(Boolean) || e.shift.flat().some(Boolean)));
    three("glow", s.glow); g.uniform2f(u("shine"), s.shine, e.shine); one("edge", s.edge); for (const k of ["skin", "skinF", "ground", "groundF", "sky", "low", "answerSkin", "mist", "page"]) three(k, s[k]); four("rough", s.rough); one("fog", s.fog); one("limit", s.limit);
    for (const [n, k] of [["boxAt", "at"], ["boxU", "u"], ["boxV", "v"], ["boxE", "e"]]) g.uniform3fv(u(n), pad(s.boxes.map((b) => b[k]), 3, 3)); g.uniform1i(u("boxes"), s.boxes.length);
    one("most", Math.max(high, s.tall[3], e.tall[3]) + Math.max(0, ...s.shift.map((v) => v[1]), ...e.shift.map((v) => v[1])) + .1);
  }
  return {
    /** s: the scene when the exposure starts. e: when it ends. rays: for each pixel. */
    async draw(s, e, rays, frame = 0, each = 4) {
      g.bindFramebuffer(g.FRAMEBUFFER, raw.fb); g.viewport(0, 0, W, H); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT); g.useProgram(trace.p); put(s, e); use(0, far); g.uniform1i(trace.at("mark"), 0);
      g.enable(g.BLEND); g.blendFunc(g.ONE, g.ONE);
      for (let n = 0; n < rays; n += each) { g.uniform1i(trace.at("from"), n); g.uniform1i(trace.at("rays"), Math.min(each, rays - n)); g.drawArrays(g.TRIANGLES, 0, 3); const f = g.fenceSync(g.SYNC_GPU_COMMANDS_COMPLETE, 0); g.flush(); while (g.clientWaitSync(f, 0, 0) === g.TIMEOUT_EXPIRED) await new Promise((r) => { const c = new MessageChannel(); c.port1.onmessage = r; c.port2.postMessage(0); }); g.deleteSync(f); }
      g.disable(g.BLEND); let from = raw, to = A; g.useProgram(clean.p); ["light", "forms", "more"].forEach((n, i) => g.uniform1i(clean.at(n), i)); g.uniform1f(clean.at("strength"), s.clean);
      for (const k of s.clean ? [0, 1, 2, 4, 8, 16] : [0]) { g.bindFramebuffer(g.FRAMEBUFFER, to.fb); from.all.forEach((t, i) => use(i, t)); g.uniform1i(clean.at("stride"), k); g.drawArrays(g.TRIANGLES, 0, 3); [from, to] = [to, to === A ? B : A]; }
      g.bindFramebuffer(g.FRAMEBUFFER, null); g.useProgram(develop.p); use(0, from.all[0]); g.generateMipmap(g.TEXTURE_2D); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.LINEAR_MIPMAP_LINEAR); const u = develop.at; g.uniform1i(u("light"), 0); g.uniform2f(u("size"), W, H); for (const k of ["exposure", "bloom", "dark", "grain", "plain"]) g.uniform1f(u(k), s[k]); g.uniform1f(u("frame"), frame); g.drawArrays(g.TRIANGLES, 0, 3); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.LINEAR); g.finish();
      const wrong = g.getError(); if (wrong) throw new Error("WebGL " + wrong);
    },
  };
}
