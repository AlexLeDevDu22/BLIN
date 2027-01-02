// A small studio for the films: everything is a box with soft edges, a text, or a picture. One picture of the film is the mean of many takes: each has its
// own instant (blur of what moves), place of the lens (depth), point of the lamp (soft shadows) and tilt of the floor (soft reflections).
const LEMON = [1, .68, .045];

const HEAD = `#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
uniform vec3 eye, mid, sun, sunE; uniform vec4 day, spark[16]; uniform float mirror, lit, seed, skyE, scale; uniform vec2 tilt; uniform mat4 view, shade;
const vec3 LEMON = vec3(${LEMON.map((x) => x.toFixed(3))});
float dayAt(vec2 p) { return 1. - smoothstep(day.z - day.w, day.z, length(p - day.xy)); }
`;
const SOLID_V = HEAD + `
layout(location = 0) in vec3 corner; layout(location = 1) in vec3 normal;
layout(location = 2) in vec4 a0; layout(location = 3) in vec4 a1; layout(location = 4) in vec4 a2; layout(location = 5) in vec4 a3; layout(location = 6) in vec4 a4;
out vec3 P, N, L; flat out vec4 C, G; flat out vec3 H;
vec3 turn(vec4 q, vec3 v) { return v + 2. * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
void main() {
  float r = min(a0.w, min(a2.x, min(a2.y, a2.z))); vec3 l = corner * (a2.xyz - r) + normal * r;
  P = a0.xyz + turn(a1, l); N = turn(a1, normal); L = l; H = a2.xyz; C = a3; G = a4;
  vec3 Q = P; if (mirror < 0.) { Q.xz += tilt * max(Q.y, 0.); Q.y = -Q.y; }
  gl_Position = view * vec4(Q, 1.); if (a2.w < .5) gl_Position = vec4(2., 2., 2., 1.);
}`;
const LIGHT = HEAD + `
uniform sampler2D depth; uniform vec3 boxAt[5], boxU[5], boxV[5], boxE[5]; uniform vec4 shadow;  // shadow: blur of an edge, for each unit of height; side of the map in the world; its points; 0: none
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
/** How much of the lamp of this take reaches P. What is far from what hides the lamp has a softer shadow. */
float seenBySun(vec3 P, vec3 N) {
  vec4 q = shade * vec4(P + N * .05 * scale + sun * .03 * scale, 1.); vec3 s = q.xyz * .5 + .5; if (any(lessThan(s.xy, vec2(.002))) || any(greaterThan(s.xy, vec2(.998))) || s.z > 1.) return 1.;
  float a = 6.2832 * hash(gl_FragCoord.xy + seed * 17.13), far = 0., n = 0., deep = shadow.w;  // deep: the depth of the map in the world
  vec2 wide = vec2(shadow.x * 7. * scale / shadow.y);
  for (int i = 0; i < 7; i++) { float r = sqrt((float(i) + .5) / 7.), t = a + float(i) * 2.39996; float d = texture(depth, s.xy + vec2(cos(t), sin(t)) * r * wide).r; if (d < s.z - .0004) { far += (s.z - d) * deep; n += 1.; } }
  if (n < .5) return 1.;
  vec2 soft = vec2(max(shadow.x * far / n / shadow.y, .7 / shadow.z)); float got = 0.;
  for (int i = 0; i < 12; i++) { float r = sqrt((float(i) + .5) / 12.), t = a + float(i) * 2.39996; got += step(s.z - .0004, texture(depth, s.xy + vec2(cos(t), sin(t)) * r * soft).r); }
  return got / 12.;
}
const vec3 PAPER = vec3(2.3, 2.38, 2.14);
vec3 floorAt(vec2 p) { return mix(vec3(.006, .008, .012), PAPER, dayAt(p)); }
/** Tall lamps all around, with dark between them: they slide on what is polished when the camera goes by. */
float ring(vec3 P, vec3 R, float rough) {
  vec2 o = (P.xz - mid.xz) / scale, d = R.xz; float a = dot(d, d) + 1e-5, b = dot(o, d), t = (-b + sqrt(max(b * b - a * (dot(o, o) - 21000.), 0.))) / a, h = P.y / scale + R.y * t, p = atan(o.y + d.y * t, o.x + d.x * t), c = 0.;
  const vec3 at[7] = vec3[7](vec3(-2.75, .17, .9), vec3(-1.95, .30, 1.), vec3(-1.05, .09, 1.2), vec3(-.35, .26, .8), vec3(.55, .12, 1.), vec3(1.45, .34, .6), vec3(2.45, .12, 1.1));
  for (int i = 0; i < 7; i++) { float x = abs(mod(p - at[i].x + 3.14159, 6.28318) - 3.14159); c += at[i].z * (1. - smoothstep(at[i].y - .03 - rough, at[i].y + .03 + rough, x)) * (.35 + .65 * smoothstep(at[i].y, -at[i].y, p - at[i].x)); }
  return c * smoothstep(2. - 60. * rough, 16. + 60. * rough, h) * smoothstep(120. + 60. * rough, 50., h);
}
/** What a polished face sees from P in the direction R: the lamps, large and soft, the sky or the night, and the floor. */
vec3 studio(vec3 P, vec3 R, float rough) {
  float D = dayAt(P.xz); vec3 sky = mix(mix(vec3(.004, .005, .008), vec3(.02, .025, .036), smoothstep(-.1, 1., R.y)), mix(vec3(1.1, 1.13, 1.15), vec3(.1, .12, .16), smoothstep(0., .6, R.y)), D), c = sky; vec3 M = vec3(R.x, abs(R.y), R.z); c += vec3(2.1, 2.35, 2.8) * ring(P, M, rough) * mix(1., .9, D) * (R.y < 0. ? .55 : 1.);
  for (int i = 0; i < 5; i++) {
    vec3 n = cross(boxU[i], boxV[i]), at = boxAt[i] * scale + mid; float t = dot(at - P, n) / dot(R, n); if (t <= 0.) continue;
    vec3 h = (P + R * t - at) / scale; float a = dot(h, boxU[i]) / dot(boxU[i], boxU[i]), b = dot(h, boxV[i]) / dot(boxV[i], boxV[i]), far = t / scale;
    float sa = .1 + rough * far / length(boxU[i]), sb = .1 + rough * far / length(boxV[i]);
    c += boxE[i] * mix(1., .8, D) * (1. - smoothstep(1. - sa, 1. + sa, abs(a))) * (1. - smoothstep(1. - sb, 1. + sb, abs(b))) * (.05 + .95 * pow(smoothstep(-1., 1., b), 2.));  // bright at one edge, it fades to the other
  }
  c *= lit;
  if (R.y < 0.) { float t = -P.y / min(R.y, -1e-3); vec2 f = P.xz + R.xz * t; float near = smoothstep(0., 7. * scale, t + P.y); float below = smoothstep(.02 + rough, -.02 - rough, R.y), Df = dayAt(f); c = mix(c, c * .6 * (1. - Df) + floorAt(f) * mix(.3, 1., near), below); }
  for (int i = 0; i < 16; i++) if (spark[i].w > 0.) { vec3 to = spark[i].xyz - P; float near = max(dot(to, R), 0.), off = length(to - R * near); c += LEMON * spark[i].w * 2.2 * exp(-pow(off / ((1.1 + rough * 3.) * scale + .12 * near), 2.)) * step(1e-3, near); }
  return c;
}
/** The light of the words on their way, on something matt. */
vec3 wordsOn(vec3 P, vec3 N) { vec3 c = vec3(0.); for (int i = 0; i < 16; i++) if (spark[i].w > 0.) { vec3 to = (spark[i].xyz - P) / scale; float d = dot(to, to); c += LEMON * spark[i].w * (.35 + .65 * max(dot(N, normalize(to)), 0.)) * 5. / (5. + d) / (1. + d * .03); } return c; }
`;
const SOLID = LIGHT + `
in vec3 P, N, L; flat in vec4 C, G; flat in vec3 H; out vec4 color;  // C: colour, roughness. G: light of its own, 1: black glass, 2: metal; how open the place around it is
void main() {
  if (mirror < 0. && P.y < 0.) discard;
  vec3 n = normalize(N), v = normalize(eye - P); if (mirror < 0.) v = normalize(vec3(eye.x, -eye.y, eye.z) - P);
  vec3 r = reflect(-v, n); float f = pow(1. - max(dot(n, v), 0.), 5.), up = clamp(L.y / H.y * .5 + .5, 0., 1.), D = dayAt(P.xz), rough = C.w, glass = step(.5, G.w) * step(G.w, 1.5), metal = step(1.5, G.w);
  float open = fract(G.w * .999999) * 2.; open = mix(open + (1. - open) * (.1 + .9 * up * up), 1., smoothstep(.45, .75, abs(n.y)));
  float sunny = max(dot(n, sun), 0.); if (sunny > 0.) sunny *= seenBySun(P, n);
  vec3 E = sunE * sunny * mix(.14, 2.5, D) + skyE * mix(vec3(.015, .018, .026), vec3(.1, .104, .108) + vec3(.42, .42, .4) * max(-n.y * .8 + .25, 0.), D) + wordsOn(P, n) * (1. - glass) * .5;
  vec3 spec = studio(P, r, rough * .35 + .012) * mix(1., mix(1., .42, smoothstep(.1, -.1, r.y)), glass * D) * mix(1., .55 + .45 * smoothstep(0., .25, sunny + .2), D * .6);
  vec3 F0 = mix(vec3(mix(.045, mix(.05, .02, D), glass)), C.rgb, metal), F = F0 + (1. - F0) * f * (1. - rough * .7);
  vec3 c = C.rgb * (1. - metal * .9) * (1. - glass * .7) * E + spec * F * mix(open, 1., .15);
  if (glass > .5) {  // the light of a word goes through it, and comes out by its edges
    float l = 0., wide = 0.; for (int i = 0; i < 16; i++) if (spark[i].w > 0.) { vec3 to = (spark[i].xyz - P) / scale; float d2 = dot(to, to); l += spark[i].w * exp(-to.x * to.x / 1.1 - (to.y * to.y + to.z * to.z) / 34.); wide += spark[i].w * exp(-d2 / 60.); }
    float edge = smoothstep(.12, .5, 1. - max(max(abs(n.x), abs(n.y)), abs(n.z)));
    c += LEMON * (l * (1.5 + 1.1 * up) + wide * (.05 + .5 * edge) + edge * spec.g * .12);
  }
  float rim = smoothstep(.1, .5, 1. - max(max(abs(n.x), abs(n.y)), abs(n.z))); c += G.rgb * mix(1., .62 + .3 * (1. - up) + .9 * rim + .5 * f, glass);
  color = vec4(c * (mirror < 0. ? exp(-P.y / (16. * scale)) : 1.), 1.);
}`;
const FLOOR_V = HEAD + `layout(location = 0) in vec2 at; out vec3 P; void main() { P = vec3(eye.x + at.x * 9000., 0., eye.z + at.y * 9000.); gl_Position = view * vec4(P, 1.); }`;
const FLOOR = LIGHT + `
in vec3 P; out vec4 color; uniform vec3 back;
void main() {
  vec3 v = normalize(eye - P); float D = dayAt(P.xz), f = pow(1. - v.y, 5.), far = length(P - eye), sunny = max(sun.y, 0.) * seenBySun(P, vec3(0., 1., 0.));
  vec3 paper = PAPER * (sunE * sunny + skyE * vec3(.03, .032, .034)), c = mix(vec3(.0035, .0045, .007) + studio(P, reflect(-v, vec3(0., 1., 0.)), .3) * (.012 + .1 * f), paper, D);
  c += wordsOn(P, vec3(0., 1., 0.)) * mix(.16, .22, D);
  float rim = exp(-pow((length(P.xz - day.xy) - day.z + day.w * .5) / (day.w * .5 + .01), 2.)) * step(.01, day.z); c += LEMON * rim * .5 * smoothstep(900., 200., day.z);
  float fog = smoothstep(260., 1500., far / scale); c = mix(c, back, fog);
  color = vec4(c, mix(mix(.70 - .35 * f, .965 - .42 * f, D), 1., fog));
}`;
const FLAT_V = HEAD + `
layout(location = 0) in vec2 at; layout(location = 2) in vec4 a0; layout(location = 3) in vec4 a1; layout(location = 4) in vec4 a2; layout(location = 5) in vec4 a3; layout(location = 6) in vec4 a4;
out vec2 uv, in01; flat out vec4 C, G; out vec3 P; vec3 turn(vec4 q, vec3 v) { return v + 2. * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
void main() { in01 = at * .5 + .5; uv = vec2(mix(a2.x, a2.z, in01.x), mix(a2.w, a2.y, in01.y)); P = a0.xyz + turn(a1, vec3(at.x * a0.w, at.y * a4.x, 0.)); C = a3; G = a4;
  vec3 Q = P; if (mirror < 0.) { Q.xz += tilt * max(Q.y, 0.); Q.y = -Q.y; } gl_Position = view * vec4(Q, 1.); }`;
const FLAT = HEAD + `
in vec2 uv, in01; flat in vec4 C, G; in vec3 P; uniform sampler2D ink; out vec4 color;  // C: colour and how much of it. G: -, from where to where it is written, 1: a picture with its colours
void main() {
  if (mirror < 0. && P.y < 0.) discard;
  float a = smoothstep(G.y - .001, G.y + .03, in01.x) * (1. - smoothstep(G.z, G.z + .03, in01.x)); vec4 t = texture(ink, uv);
  color = G.w > .5 ? vec4(pow(t.rgb, vec3(2.2)) * C.rgb, t.a * C.a * a) : vec4(C.rgb, t.r * C.a * a); color.a *= mirror < 0. ? exp(-P.y / (9. * scale)) * .8 : 1.; color.rgb *= color.a;
}`;
const SCREEN_V = `#version 300 es
layout(location = 0) in vec2 at; out vec2 uv; void main() { uv = at * .5 + .5; gl_Position = vec4(at, 0., 1.); }`;
const COPY = `#version 300 es
precision highp float; uniform sampler2D a; in vec2 uv; out vec4 color; uniform vec4 how;  // blur: how.xy is a step. or one take, how.z
void main() { if (how.w < .5) { color = min(texture(a, uv), vec4(60.)) * how.z; return; }
  vec3 c = vec3(0.); float n = 0.; for (int i = -6; i <= 6; i++) { float w = exp(-float(i * i) / 14.); c += min(texture(a, uv + how.xy * float(i)).rgb, vec3(how.w > 1.5 ? 60. : 14.)) * w; n += w; } color = vec4(c / n, 1.); }`;
const FINISH = `#version 300 es
precision highp float; uniform sampler2D a, b1, b2, b3; uniform vec4 look; in vec2 uv; out vec4 color;  // look: exposure, bloom, corners, black
float grain(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))) - .5; }
void main() {
  vec3 c = texture(a, uv).rgb, b = texture(b1, uv).rgb * .5 + texture(b2, uv).rgb * .3 + texture(b3, uv).rgb * .2; c = mix(c, b, look.y); vec2 q = uv - .5; c *= 1. - look.z * dot(q, q);
  c *= look.x; c = 1. - exp(-c); c = mix(12.92 * c, 1.055 * pow(c, vec3(1. / 2.4)) - .055, step(.0031308, c));
  c = mix(c, c * c * (3. - 2. * c), .22) * (1. - look.w); color = vec4(c + grain(gl_FragCoord.xy) / 255., 1.);
}`;

const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], unit = (a) => { const l = Math.hypot(...a); return a.map((x) => x / l); };
const basis = (z, up = [0, 1, 0]) => { const x = unit(cross(up, z)); return [x, cross(z, x), z]; };
/** A matrix that sees the world from eye with these axes, then does [sx, sy, a, b] (perspective) or an orthographic box. */
const seeing = ([x, y, z], eye, p) => [0, 1, 2, 3].flatMap((i) => { const a = i < 3 ? x[i] : -dot(x, eye), b = i < 3 ? y[i] : -dot(y, eye), c = i < 3 ? z[i] : -dot(z, eye), w = i === 3 ? 1 : 0;
  return p.ortho ? [a / p.ortho, b / p.ortho, -c / p.deep * 2 - w, w] : [a * p.fx - c * p.ox, b * p.fy - c * p.oy, c * p.A + w * p.B, -c]; });
const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };

/** A box with soft edges, as 6 faces of a grid: the outer rings are the edge. */
function boxMesh(k) {
  const v = [], idx = [], line = []; for (const s of [-1, 1]) for (let i = 0; i <= k; i++) line.push([s, Math.tan(Math.PI / 4 * (s < 0 ? 1 - i / k : i / k))]);
  for (let axis = 0; axis < 3; axis++) for (const side of [-1, 1]) {
    const first = v.length / 6, n = line.length, u = (axis + 1) % 3, w = (axis + 2) % 3;
    for (const [sb, tb] of line) for (const [sa, ta] of line) { const c = [0, 0, 0], m = [0, 0, 0]; c[axis] = side; c[u] = sa; c[w] = sb; m[axis] = side; m[u] = sa * ta; m[w] = sb * tb; v.push(...c, ...unit(m)); }
    for (let j = 0; j + 1 < n; j++) for (let i = 0; i + 1 < n; i++) { const a = first + j * n + i, q = [a, a + 1, a + n + 1, a, a + n + 1, a + n]; idx.push(...(side > 0 ? q : q.reverse())); }
  }
  return [new Float32Array(v), new Uint16Array(idx)];
}

export class World {
  constructor(canvas, W, H) {
    const g = this.g = canvas.getContext("webgl2", {antialias: false, alpha: false, preserveDrawingBuffer: true, powerPreference: "high-performance"}); Object.assign(this, {W, H, canvas, boxes: new Float32Array(20 * 60000), flats: new Float32Array(20 * 4000), n: 0, m: 0, sheets: []});
    canvas.width = W; canvas.height = H; for (const e of ["EXT_color_buffer_float", "EXT_float_blend", "OES_texture_float_linear"]) if (!g.getExtension(e)) throw Error("no " + e); this.sharp = g.getExtension("EXT_texture_filter_anisotropic");
    const made = (...t) => { const p = g.createProgram(); t.forEach((x, i) => { const s = g.createShader(i ? g.FRAGMENT_SHADER : g.VERTEX_SHADER); g.shaderSource(s, x); g.compileShader(s); if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw Error(g.getShaderInfoLog(s)); g.attachShader(p, s); }); g.linkProgram(p); if (!g.getProgramParameter(p, g.LINK_STATUS)) throw Error(g.getProgramInfoLog(p));
      const at = {}; for (let i = 0, n = g.getProgramParameter(p, g.ACTIVE_UNIFORMS); i < n; i++) { const u = g.getActiveUniform(p, i); at[u.name.replace("[0]", "")] = g.getUniformLocation(p, u.name); } return {p, at}; };
    this.solid = made(SOLID_V, SOLID); this.dark = made(SOLID_V, `#version 300 es\nprecision highp float; void main() {}`); this.floor = made(FLOOR_V, FLOOR); this.flat = made(FLAT_V, FLAT); this.copy = made(SCREEN_V, COPY); this.finish = made(SCREEN_V, FINISH);
    const buf = (data, kind = g.ARRAY_BUFFER) => { const b = g.createBuffer(); g.bindBuffer(kind, b); g.bufferData(kind, data, g.STATIC_DRAW); return b; }, inst = (b) => { g.bindBuffer(g.ARRAY_BUFFER, b); for (let i = 0; i < 5; i++) { g.enableVertexAttribArray(2 + i); g.vertexAttribPointer(2 + i, 4, g.FLOAT, false, 80, 16 * i); g.vertexAttribDivisor(2 + i, 1); } };
    this.boxBuf = g.createBuffer(); this.flatBuf = g.createBuffer(); this.mesh = [3, 1].map((k) => { const [v, i] = boxMesh(k), a = g.createVertexArray(); g.bindVertexArray(a); buf(v); g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 3, g.FLOAT, false, 24, 0); g.enableVertexAttribArray(1); g.vertexAttribPointer(1, 3, g.FLOAT, false, 24, 12); buf(i, g.ELEMENT_ARRAY_BUFFER); inst(this.boxBuf); return {a, n: i.length}; });
    const quad = new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]); this.quad = g.createVertexArray(); g.bindVertexArray(this.quad); buf(quad); g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0);
    this.cards = g.createVertexArray(); g.bindVertexArray(this.cards); buf(quad); g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0); inst(this.flatBuf); g.bindVertexArray(null);
    const tex = (w, h, f, filter = g.LINEAR) => { const t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t); g.texStorage2D(g.TEXTURE_2D, 1, f, w, h); for (const [k, v] of [[g.TEXTURE_MIN_FILTER, filter], [g.TEXTURE_MAG_FILTER, filter], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v); return t; };
    const target = (w, h, f, deep) => { const t = tex(w, h, f), b = g.createFramebuffer(); g.bindFramebuffer(g.FRAMEBUFFER, b); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0); if (deep) { const d = g.createRenderbuffer(); g.bindRenderbuffer(g.RENDERBUFFER, d); g.renderbufferStorage(g.RENDERBUFFER, g.DEPTH_COMPONENT32F, w, h); g.framebufferRenderbuffer(g.FRAMEBUFFER, g.DEPTH_ATTACHMENT, g.RENDERBUFFER, d); } return {t, b, w, h}; };
    this.take = target(W, H, g.RGBA16F, true); this.sum = target(W, H, g.RGBA32F); this.soft = [4, 8, 16, 32].map((k) => [0, 1].map(() => target(Math.ceil(W / k), Math.ceil(H / k), g.RGBA16F)));
    this.SIDE = 2048; this.map = {t: tex(this.SIDE, this.SIDE, g.DEPTH_COMPONENT32F, g.NEAREST), b: g.createFramebuffer()}; g.bindFramebuffer(g.FRAMEBUFFER, this.map.b); g.framebufferTexture2D(g.FRAMEBUFFER, g.DEPTH_ATTACHMENT, g.TEXTURE_2D, this.map.t, 0); g.drawBuffers([g.NONE]); g.readBuffer(g.NONE);
    this.blank = this.sheet(Object.assign(document.createElement("canvas"), {width: 4, height: 4}));
  }
  /** A picture or a canvas of texts, for the flats. */
  sheet(image, colours = false) {
    const g = this.g, t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t); g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL, false); g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); if (colours) g.texImage2D(g.TEXTURE_2D, 0, g.RGBA8, g.RGBA, g.UNSIGNED_BYTE, image); else g.texImage2D(g.TEXTURE_2D, 0, g.R8, g.RED, g.UNSIGNED_BYTE, image);
    g.generateMipmap(g.TEXTURE_2D); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.LINEAR_MIPMAP_LINEAR); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE); if (this.sharp) g.texParameterf(g.TEXTURE_2D, this.sharp.TEXTURE_MAX_ANISOTROPY_EXT, 8); this.sheets.push(t); return this.sheets.length - 1;
  }
  /** Another picture on the same sheet, of the same size: a film in the film. */
  again(sheet, image) { const g = this.g; g.bindTexture(g.TEXTURE_2D, this.sheets[sheet]); g.texSubImage2D(g.TEXTURE_2D, 0, 0, 0, g.RGBA, g.UNSIGNED_BYTE, image); g.generateMipmap(g.TEXTURE_2D); image.close(); }
  /** p: middle, q: turn, h: half sizes, r: soft edge, c: colour, rough, e: its own light, kind: 0 matt, 1 black glass, 2 metal; open: 0 to 1, is the place around it empty. */
  box(p, q, h, r, c, rough, e, kind = 0, open = 1) { const b = this.boxes, o = this.n++ * 20; b[o] = p[0]; b[o + 1] = p[1]; b[o + 2] = p[2]; b[o + 3] = r; b[o + 4] = q[0]; b[o + 5] = q[1]; b[o + 6] = q[2]; b[o + 7] = q[3]; b[o + 8] = h[0]; b[o + 9] = h[1]; b[o + 10] = h[2]; b[o + 11] = 1; b[o + 12] = c[0]; b[o + 13] = c[1]; b[o + 14] = c[2]; b[o + 15] = rough; b[o + 16] = e[0]; b[o + 17] = e[1]; b[o + 18] = e[2]; b[o + 19] = kind + .4999 * open; }
  /** A rectangle of a sheet: p middle, q turn, w and h half sizes, uv where it is in the sheet, c colour, a how much, from/to: the part that is written. */
  flat2(sheet, p, q, w, h, uv, c, a, from = -1, to = 2, picture = 0) { const b = this.flats, o = this.m++ * 20; b.set([p[0], p[1], p[2], w, q[0], q[1], q[2], q[3], uv[0], uv[1], uv[2], uv[3], c[0], c[1], c[2], a, h, from, to, picture], o); (this.order ||= []).push(sheet); }

  /** One picture. scene(t) fills the boxes and the flats, and gives {eye, at, fov, focus, lens, day, sparks, lit, look…}. */
  draw(scene, t, takes, shutter) {
    const g = this.g, {W, H} = this; g.bindFramebuffer(g.FRAMEBUFFER, this.sum.b); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT); let s;
    for (let i = 0; i < takes; i++) {
      this.n = this.m = 0; this.order = []; s = scene(t + shutter * ((i * 7 % takes + .5) / takes - .5), this);  // the instants are not in the order of the lamps, or a shadow would follow the time
      this.one(s, i, takes); g.bindFramebuffer(g.FRAMEBUFFER, this.sum.b); g.viewport(0, 0, W, H); g.enable(g.BLEND); g.blendFunc(g.ONE, g.ONE); g.disable(g.DEPTH_TEST); this.screen(this.copy, {a: this.take.t}, {how: [0, 0, 1 / takes, 0]});
    }
    g.disable(g.BLEND); g.disable(g.DEPTH_TEST); let from = this.sum.t;
    for (const [a, b] of this.soft) for (const [to, dir] of [[a, [1.6 / a.w, 0]], [b, [0, 1.6 / a.h]]]) { g.bindFramebuffer(g.FRAMEBUFFER, to.b); g.viewport(0, 0, to.w, to.h); this.screen(this.copy, {a: from}, {how: [...dir, 0, a === this.soft[0][0] ? 1 : 2]}); from = to.t; }
    g.bindFramebuffer(g.FRAMEBUFFER, null); g.viewport(0, 0, W, H); this.screen(this.finish, {a: this.sum.t, b1: this.soft[1][1].t, b2: this.soft[2][1].t, b3: this.soft[3][1].t}, {look: [s.exposure ?? 1, s.bloom ?? .12, s.corners ?? .3, s.black ?? 0]});
  }
  screen(prog, textures, vectors) { const g = this.g; g.useProgram(prog.p); Object.entries(textures).forEach(([k, t], i) => { g.activeTexture(g.TEXTURE0 + i); g.bindTexture(g.TEXTURE_2D, t); g.uniform1i(prog.at[k], i); }); for (const k in vectors) g.uniform4fv(prog.at[k], vectors[k]); g.bindVertexArray(this.quad); g.drawArrays(g.TRIANGLE_STRIP, 0, 4); }

  one(s, i, takes) {
    const g = this.g, {W, H, SIDE} = this, u = halton(i + 1, 2), w = halton(i + 1, 3), scale = s.scale ?? 1;
    // the lens: a point of its disc, and what is at the distance of the focus stays still
    const z0 = unit(s.eye.map((e, k) => e - s.at[k])), ax = basis(z0, s.top), lr = Math.sqrt(halton(i + 1, 5)) * (s.lens ?? 0), la = 6.2832 * halton(i + 1, 7), fy = 1 / Math.tan(s.fov / 2), fx = fy * H / W, focus = s.focus ?? Math.hypot(...s.eye.map((e, k) => e - s.at[k])), dx = lr * Math.cos(la), dy = lr * Math.sin(la);
    const eye = s.eye.map((e, k) => e + ax[0][k] * dx + ax[1][k] * dy), near = focus * .03, far = focus * 12 + 6000;
    const view = seeing(ax, eye, {fx, fy, A: (far + near) / (near - far), B: 2 * far * near / (near - far), ox: (u - .5) * 2 / W + dx * fx / focus + (s.shift?.[0] ?? 0), oy: (w - .5) * 2 / H + dy * fy / focus + (s.shift?.[1] ?? 0)});
    // the light: one take for the lamp, one for the sky. Each counts twice
    const sky = i % 2 === 1, j = i >> 1, n = Math.max(1, takes >> 1), a = (j + .5) / n, b = halton(j + 1, 3); let sun, sunE, blur;
    if (sky) { const e = Math.sqrt(.06 + .94 * a), r = Math.sqrt(1 - e * e), p = 6.2832 * b; sun = [r * Math.cos(p), e, r * Math.sin(p)]; const k = 1.5 / Math.max(e, .25); sunE = [k * .97, k, k * 1.05].map((x) => x * .46); blur = 1.5 / Math.sqrt(n); }
    else { const k = unit(s.key ?? [-.42, .8, .44]), [x, y] = basis(k), r = Math.sqrt(a) * .2, p = 6.2832 * b; sun = unit(k.map((c, q) => c + x[q] * r * Math.cos(p) + y[q] * r * Math.sin(p))); sunE = [1.62, 1.6, 1.55]; blur = .42 / Math.sqrt(n); }
    const wide = s.wide ?? Math.min(focus * .95, 400), deep = wide * 4, sx = basis(sun, Math.abs(sun[1]) > .98 ? [1, 0, 0] : [0, 1, 0]), sat = s.at.map((c, k) => c + sun[k] * deep / 2), shade = seeing(sx, sat, {ortho: wide, deep});
    const sparks = new Float32Array(64); (s.sparks ?? []).slice(0, 16).forEach((p, k) => sparks.set(p, 4 * k)); const time = s.time ?? 0, sl = Math.sin(time * .42);
    const lamps = [[[-20, 110, -120], [110, 0, 0], [0, 20, 18], [4.4, 5, 6.2]], [[-30 + 43 * sl, 206, 13], [24, 0, -14], [40, 0, 66], [9, 10, 12]], [[127, 80, 53], [0, 0, 36], [-15, 22, 0], [3, 3.4, 4.2]], [[-140, 66, 20], [0, 0, 40], [15, 24, 0], [2.4, 2.8, 3.6]], [[10, 60, 170], [70, 0, 0], [0, 16, -10], [1.6, 1.8, 2.2]]];
    const set = (q, mirror) => { const at = q.at, f = {lit: s.lit ?? 1, seed: i + 1, skyE: 1, scale, mirror}, v3 = {eye, mid: [s.at[0], 0, s.at[2]], sun, sunE, back: s.back}; g.useProgram(q.p); g.uniformMatrix4fv(at.view, false, view); if (at.shade) g.uniformMatrix4fv(at.shade, false, shade);
      for (const k in f) if (at[k]) g.uniform1f(at[k], f[k]); for (const k in v3) if (at[k]) g.uniform3fv(at[k], v3[k]); if (at.day) g.uniform4fv(at.day, s.day); if (at.spark) g.uniform4fv(at.spark, sparks); if (at.shadow) g.uniform4fv(at.shadow, [blur, wide * 2, SIDE, deep]);
      if (at.tilt) g.uniform2fv(at.tilt, [(halton(i + 1, 11) - .5) * (s.polish ?? .16), (halton(i + 1, 13) - .5) * (s.polish ?? .16)]); ["boxAt", "boxU", "boxV", "boxE"].forEach((k, c) => at[k] && g.uniform3fv(at[k], lamps.flatMap((l) => l[c]))); if (at.depth) { g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, this.map.t); g.uniform1i(at.depth, 0); } };
    g.bindBuffer(g.ARRAY_BUFFER, this.boxBuf); g.bufferData(g.ARRAY_BUFFER, this.boxes.subarray(0, this.n * 20), g.STREAM_DRAW); g.bindBuffer(g.ARRAY_BUFFER, this.flatBuf); g.bufferData(g.ARRAY_BUFFER, this.flats.subarray(0, this.m * 20), g.STREAM_DRAW);
    const mesh = this.mesh[s.plain ? 1 : 0], solids = () => { g.bindVertexArray(mesh.a); g.drawElementsInstanced(g.TRIANGLES, mesh.n, g.UNSIGNED_SHORT, 0, this.n); };
    g.enable(g.DEPTH_TEST); g.disable(g.BLEND); g.depthMask(true); g.bindFramebuffer(g.FRAMEBUFFER, this.map.b); g.viewport(0, 0, SIDE, SIDE); g.clear(g.DEPTH_BUFFER_BIT); g.useProgram(this.dark.p); g.uniformMatrix4fv(this.dark.at.view, false, shade); g.uniform1f(this.dark.at.mirror, 1); if (this.dark.at.tilt) g.uniform2f(this.dark.at.tilt, 0, 0); if (this.n) solids();
    g.bindFramebuffer(g.FRAMEBUFFER, this.take.b); g.viewport(0, 0, W, H); g.clearColor(...s.back, 1); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
    const flats = (mirror) => { if (!this.m) return; set(this.flat, mirror); g.enable(g.BLEND); g.blendFunc(g.ONE, g.ONE_MINUS_SRC_ALPHA); g.depthMask(false); g.bindVertexArray(this.cards); g.activeTexture(g.TEXTURE0); g.uniform1i(this.flat.at.ink, 0);
      for (let a = 0; a < this.m;) { let b = a + 1; while (b < this.m && this.order[b] === this.order[a]) b++; g.bindTexture(g.TEXTURE_2D, this.sheets[this.order[a]]); g.bindBuffer(g.ARRAY_BUFFER, this.flatBuf); for (let k = 0; k < 5; k++) g.vertexAttribPointer(2 + k, 4, g.FLOAT, false, 80, 16 * k + a * 80); g.drawArraysInstanced(g.TRIANGLE_STRIP, 0, 4, b - a); a = b; } g.depthMask(true); g.disable(g.BLEND); };
    if (s.floor !== false) { set(this.solid, -1); if (this.n) solids(); flats(-1); g.clear(g.DEPTH_BUFFER_BIT); set(this.floor, 1); g.enable(g.BLEND); g.blendFunc(g.SRC_ALPHA, g.ONE_MINUS_SRC_ALPHA); g.bindVertexArray(this.quad); g.drawArrays(g.TRIANGLE_STRIP, 0, 4); g.disable(g.BLEND); }
    set(this.solid, 1); if (this.n) solids(); flats(1);
  }
}
