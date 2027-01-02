// The mark as an object of black glass, drawn live: one mesh, one camera, no library. home.js says where the camera is.
const TOP = 30, ROUND = 1.7, PITCH = 10.1, GAP = 1.1;  // in the units of the drawing of the mark (460 by 270)

const COMMON = `#version 300 es
precision highp float;
uniform vec3 eye, words[4]; uniform float lit, shine, time;
const vec3 LEMON = vec3(1., .5, .03), FULL = vec3(2.7, .98, .035);  // its light around it, and itself
// light that passes at x, in a bar: each word is (place, strength, -)
float word(float x, float wide) { float l = 0.; for (int i = 0; i < 4; i++) { float d = (x - words[i].x) / wide; l += words[i].y * exp(-d * d); } return l; }
`;
const VERT = COMMON + `
layout(location = 0) in vec3 at; layout(location = 1) in vec3 normal; layout(location = 2) in vec4 part;  // part: middle of its layer, bar (3: the answer), two small tilts
uniform mat4 view; uniform float mirror; out vec3 P, N; out vec4 K;
void main() {
  P = at; N = normal; K = part;
  if (part.y < 2.5) { float l = word(part.x + (part.y == 1. ? 10. : 0.), 9.); P.y += step(1., at.y) * 2.2 * min(l, 1.); if (normal.y > .5) N = normalize(N + vec3(part.z, 0., part.w)); }
  vec3 Q = P; Q.y *= mirror; gl_Position = view * vec4(Q, 1.);
}`;
const LIGHT = COMMON + `
uniform vec3 boxAt[5], boxU[5], boxV[5], boxE[5];
float answer(vec2 p) { p = abs(mat2(.7071, -.7071, .7071, .7071) * (p - vec2(151.3, 0.))); vec2 d = p - 53.; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - 14.; }
/** What a polished face sees: the lamps of a studio, large and soft, and the answer. rough: how much it blurs them. */
vec3 studio(vec3 P, vec3 R, float rough) {
  vec3 c = mix(vec3(.004, .005, .008), vec3(.016, .02, .03), smoothstep(-.2, 1., R.y));
  for (int i = 0; i < 5; i++) {
    vec3 n = cross(boxU[i], boxV[i]); float t = dot(boxAt[i] - P, n) / dot(R, n); if (t <= 0.) continue;
    vec3 h = P + R * t - boxAt[i]; float a = dot(h, boxU[i]) / dot(boxU[i], boxU[i]), b = dot(h, boxV[i]) / dot(boxV[i], boxV[i]);
    float sa = .12 + rough * t / length(boxU[i]), sb = .12 + rough * t / length(boxV[i]);
    c += boxE[i] * (1. - smoothstep(1. - sa, 1. + sa, abs(a))) * (1. - smoothstep(1. - sb, 1. + sb, abs(b))) * (.04 + .96 * pow(smoothstep(-1., 1., b), 2.2));  // bright at one edge, it fades to the other
  }
  c *= lit;
  vec3 to = vec3(151.3, 14., 0.) - P; float near = max(dot(to, R), 0.), off = length(to - R * near); c += LEMON * shine * .9 * exp(-pow(off / (52. + rough * near), 2.)) * step(1., near);
  return c;
}
vec3 seen(vec3 c) { c = 1. - exp(-c * 1.25); return mix(12.92 * c, 1.055 * pow(c, vec3(1. / 2.4)) - .055, step(.0031308, c)); }
float grain(vec2 p) { return (fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453) - .5) / 255.; }  // or the soft lights show steps
`;
const OBJECT = LIGHT + `
in vec3 P, N; in vec4 K; uniform float mirror; out vec4 color;
void main() {
  vec3 n = normalize(N), v = normalize(eye - P), r = reflect(-v, n); float f = pow(1. - max(dot(n, v), 0.), 5.), up = clamp(P.y / ${TOP}., 0., 1.); vec3 c;
  if (K.y < 2.5) {
    float shift = K.y == 1. ? 10. : 0., l = word(mix(K.x, P.x, .55) + shift, 7.), wide = word(P.x + shift, 30.), flank = smoothstep(.9, .3, abs(n.y)), edge = smoothstep(.15, .5, n.y) * smoothstep(.995, .9, n.y), open = mix(.12 + .88 * up * up, 1., step(.5, n.y));
    c = vec3(.0012, .0016, .0026) + studio(P, r, .03) * (mix(.034, .5, edge) + .95 * f) * open;
    c += FULL * l * (.75 + .25 * up) + LEMON * wide * (.006 + .11 * flank * open + .1 * edge);
    c += LEMON * shine * .16 * flank * max(n.x, 0.) * up * exp(-max(answer(P.xz), 0.) / 46.);
  } else {
    c = FULL * (.66 + .16 * up + .07 * shine - .12 * length(P.xz - vec2(151.3, 0.)) / 60.); c += studio(P, r, .04) * (.05 + .3 * smoothstep(.15, .5, n.y) * smoothstep(.995, .9, n.y) + .9 * f);
  }
  color = vec4(seen(c) * mix(.55 * up * up, 1., step(0., mirror)) + grain(gl_FragCoord.xy), 1.);
}`;
const FLOOR_V = COMMON + `layout(location = 0) in vec3 at; uniform mat4 view; uniform float mirror; out vec3 P; void main() { P = mirror > 0. ? vec3(151.3 + at.x * 260., ${TOP}., at.z * 260.) : vec3(at.x * 2600., 0., at.z * 2600.); gl_Position = view * vec4(P, 1.); }`;
const FLOOR = LIGHT + `
in vec3 P; uniform float mirror; out vec4 color;
void main() {
  float d = max(answer(P.xz), 0.);
  if (mirror > 0.) { color = vec4(LEMON * shine * (.2 * exp(-d / 9.) + .07 * exp(-d / 34.)) * smoothstep(250., 90., length(P.xz - vec2(151.3, 0.))), 1.); return; }  // the air around the answer
  vec3 v = normalize(eye - P), r = reflect(-v, vec3(0., 1., 0.)); float f = pow(1. - v.y, 5.);
  vec3 c = studio(P, r, .3) * (.02 + .3 * f) + LEMON * shine * (.3 * exp(-d / 16.) + .05 * exp(-d / 70.));
  for (int i = 0; i < 4; i++) for (int b = 0; b < 3; b++) { vec2 q = vec2(P.x - words[i].x + (b == 1 ? 10. : 0.), max(abs(P.z - float(b - 1) * 100.) - 35., 0.)); c += LEMON * words[i].y * .22 * exp(-dot(q, q) / 620.); }
  color = vec4(seen(c * exp(-length(P.xz) / 900.)) + grain(gl_FragCoord.xy), .72 - .3 * f);
}`;

/** The outline of a path as points, in the axes of the scene: the middle of the mark at 0. */
function outline(d) { const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", d); const n = Math.ceil(p.getTotalLength() / 1.6), all = []; for (let i = 0; i < n; i++) { const {x, y} = p.getPointAtLength(p.getTotalLength() * i / n); all.push([x - 230, y - 135]); } return all; }
/** The part of an outline between two places. */
function slice(points, from, to) {
  for (const [at, side] of [[from, 1], [to, -1]]) points = points.flatMap((a, i) => { const b = points[(i + 1) % points.length], ia = (a[0] - at) * side >= 0, ib = (b[0] - at) * side >= 0, k = (at - a[0]) / (b[0] - a[0]), m = [at, a[1] + (b[1] - a[1]) * k]; return ia ? ib ? [a] : [a, m] : ib ? [m] : []; });
  return points.filter((a, i) => { const b = points[(i + 1) % points.length]; return Math.hypot(a[0] - b[0], a[1] - b[1]) > .02; });
}
/** A solid with soft edges, from the floor to TOP. tag: what the light must know of it. */
function solid(points, tag, out) {
  const turns = (i) => { const [a, b, c] = [points.at(i - 1), points[i], points[(i + 1) % points.length]], u = [b[0] - a[0], b[1] - a[1]], v = [c[0] - b[0], c[1] - b[1]]; return (u[0] * v[0] + u[1] * v[1]) / Math.hypot(...u) / Math.hypot(...v) < .8; };
  const sharp = points.filter((_, i) => turns(i)); points = points.filter((a) => sharp.every((b) => a === b || Math.hypot(a[0] - b[0], a[1] - b[1]) > ROUND * 1.5));  // or the soft edges cross each other in the corners
  const n = points.length, edge = points.map((a, i) => { const b = points[(i + 1) % n], l = Math.hypot(b[0] - a[0], b[1] - a[1]); return [(b[1] - a[1]) / l, (a[0] - b[0]) / l]; });
  const mid = points.reduce((a, p) => [a[0] + p[0] / n, a[1] + p[1] / n], [0, 0]), put = (p, m) => out.push(...p, ...m, ...tag);
  const rings = [[0, 0, 0], ...[0, 30, 60, 90].map((a) => { const r = a * Math.PI / 180; return [ROUND * (1 - Math.cos(r)), TOP - ROUND + ROUND * Math.sin(r), r]; })];
  const corner = (i, e) => { const a = edge[(i + n - 1) % n], b = edge[i % n], dot = a[0] * b[0] + a[1] * b[1], m = [(a[0] + b[0]) / (1 + dot), (a[1] + b[1]) / (1 + dot)], s = dot > .9 ? [(a[0] + b[0]) / Math.hypot(a[0] + b[0], a[1] + b[1]), (a[1] + b[1]) / Math.hypot(a[0] + b[0], a[1] + b[1])] : edge[e]; return {p: points[i % n], m, s}; };
  for (let i = 0; i < n; i++) {
    const a = corner(i, i), b = corner(i + 1, i), to = ({p, m, s}, [k, y, r]) => [[p[0] - m[0] * k, y, p[1] - m[1] * k], [s[0] * Math.cos(r), Math.sin(r), s[1] * Math.cos(r)]];
    for (let j = 0; j + 1 < rings.length; j++) { const q = [to(a, rings[j]), to(b, rings[j]), to(b, rings[j + 1]), to(a, rings[j + 1])]; for (const k of [0, 1, 2, 0, 2, 3]) put(...q[k]); }
    put([mid[0], TOP, mid[1]], [0, 1, 0]); for (const c of [a, b]) put(to(c, rings[4])[0], [0, 1, 0]);
  }
}

/** parts: the paths of the three bars, and of the answer. Gives null where the browser cannot draw it. */
export function logo(canvas, parts) {
  const g = canvas.getContext("webgl2", {antialias: true, alpha: false, powerPreference: "high-performance"}); if (!g) return null;
  const program = (...texts) => { const p = g.createProgram(); texts.forEach((t, i) => { const s = g.createShader(i ? g.FRAGMENT_SHADER : g.VERTEX_SHADER); g.shaderSource(s, t); g.compileShader(s); g.attachShader(p, s); }); g.linkProgram(p); return p; };
  const object = program(VERT, OBJECT), floor = program(FLOOR_V, FLOOR), names = {};
  for (const p of [object, floor]) { if (!g.getProgramParameter(p, g.LINK_STATUS)) { console.warn(g.getProgramInfoLog(p), ...g.getAttachedShaders(p).map((s) => g.getShaderInfoLog(s))); return null; } names[p === object ? "o" : "f"] = new Proxy({}, {get: (all, n) => all["$" + n] ??= {at: g.getUniformLocation(p, n)}}); }
  const mesh = []; let seed = 7; const any = () => (seed = seed * 16807 % 2147483647) / 2147483647 - .5;
  parts.forEach((d, b) => {
    const line = outline(d); if (b === 3) return solid(line, [0, 3, 0, 0], mesh);
    const xs = line.map((p) => p[0]), x0 = Math.min(...xs), x1 = Math.max(...xs), n = Math.round((x1 - x0) / PITCH), w = (x1 - x0) / n;
    for (let i = 0; i < n; i++) { const a = x0 + i * w, cut = slice(line, i ? a + GAP / 2 : a - 1, i < n - 1 ? a + w - GAP / 2 : x1 + 1); if (cut.length > 2) solid(cut, [a + w / 2, b, any() * .022, any() * .012], mesh); }
  });
  const buffer = (data, sizes) => { const v = g.createVertexArray(); g.bindVertexArray(v); g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array(data), g.STATIC_DRAW); let o = 0; const all = sizes.reduce((a, s) => a + s) * 4; sizes.forEach((s, i) => { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, s, g.FLOAT, false, all, o); o += s * 4; }); return v; };
  const solids = buffer(mesh, [3, 3, 4]), plane = buffer([-1, 0, -1, 1, 0, -1, -1, 0, 1, 1, 0, 1], [3]), count = mesh.length / 10;

  /** cam: {az, el: its angles; x, z: what it looks at, on the top of the mark; scale: pixels for a unit there; up: how far above the middle of the window that point is, in windows; fov}. time: in seconds. lit: the lamps, from 0 to 1. */
  return function draw(cam, time, lit, W, H) {
    const {az, el, x, z, scale, up, fov} = cam, y = TOP - ROUND, d = H / 2 / Math.tan(fov / 2) / scale, dir = [Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)], right = [Math.cos(az), 0, -Math.sin(az)];
    const top = [dir[1] * right[2] - dir[2] * right[1], dir[2] * right[0] - dir[0] * right[2], dir[0] * right[1] - dir[1] * right[0]], eye = [x + d * dir[0], y + d * dir[1], z + d * dir[2]], dot = (a) => -(a[0] * eye[0] + a[1] * eye[1] + a[2] * eye[2]);
    const fy = 1 / Math.tan(fov / 2), fx = fy * H / W, n = d * .08, far = d * 6 + 3000, A = (far + n) / (n - far), B = 2 * far * n / (n - far), row = (i) => i < 3 ? [right[i], top[i], dir[i]] : [dot(right), dot(top), dot(dir)];
    const view = [0, 1, 2, 3].flatMap((i) => { const [a, b, c] = row(i); return [a * fx, b * fy - c * 2 * up, c * A + (i === 3 ? B : 0), -c]; });
    const words = [], LONG = 4.2, EVERY = 10 / 3; let shine = 0;
    for (let i = 0; i < 4; i++) { const k = ((time - i * EVERY) % (4 * EVERY) + 4 * EVERY) % (4 * EVERY) / LONG, late = (k - .93) * LONG; words.push(-262 + 440 * k, k < 1 ? Math.min(1, k * 5) * Math.min(1, Math.max(0, (.97 - k) * 12)) : 0, 0); if (late > 0) shine += Math.min(1, late * 4) * Math.exp(-late * 1.1); }
    // the lamps: two long ones behind, a large one above that slides with the time, one on each side
    const s = Math.sin(time * .42), lamps = [[[-60, 330, -360], [330, 0, 0], [0, 60, 54], [4.4, 5, 6.2]], [[-90 + 130 * s, 620, 40], [70, 0, -42], [120, 0, 200], [9, 10, 12]], [[380, 240, 160], [0, 0, 110], [-44, 66, 0], [3, 3.4, 4.2]], [[-420, 200, 60], [0, 0, 190], [30, 70, 0], [3, 3.4, 4.4]], [[120, 420, -700], [520, 0, 0], [0, 26, 10], [9, 10, 12]]];
    g.viewport(0, 0, canvas.width, canvas.height); g.clearColor(.008, .012, .02, 1); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT); g.enable(g.DEPTH_TEST);
    for (const [p, u] of [[object, names.o], [floor, names.f]]) {
      g.useProgram(p); g.uniformMatrix4fv(u.view.at, false, view); g.uniform3fv(u.eye.at, eye); g.uniform3fv(u["words[0]"].at, words); g.uniform1f(u.lit.at, lit); g.uniform1f(u.shine.at, (.55 + .6 * shine) * lit);
      ["boxAt", "boxU", "boxV", "boxE"].forEach((n, i) => g.uniform3fv(u[n + "[0]"].at, lamps.flatMap((l) => l[i])));
    }
    const pass = (p, u, v, mirror, mode, n) => { g.useProgram(p); g.uniform1f(u.mirror.at, mirror); g.bindVertexArray(v); g.drawArrays(mode, 0, n); };
    g.disable(g.BLEND); pass(object, names.o, solids, -1, g.TRIANGLES, count); g.clear(g.DEPTH_BUFFER_BIT);  // what the floor reflects
    g.enable(g.BLEND); g.blendFuncSeparate(g.SRC_ALPHA, g.ONE_MINUS_SRC_ALPHA, g.ZERO, g.ONE); pass(floor, names.f, plane, -1, g.TRIANGLE_STRIP, 4);
    g.disable(g.BLEND); pass(object, names.o, solids, 1, g.TRIANGLES, count);
    g.enable(g.BLEND); g.disable(g.DEPTH_TEST); g.blendFuncSeparate(g.ONE, g.ONE, g.ZERO, g.ONE); pass(floor, names.f, plane, 1, g.TRIANGLE_STRIP, 4); g.enable(g.DEPTH_TEST);
  };
}
