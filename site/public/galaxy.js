// The crowd of the page /simulation, in WebGL 2 without a library: one light for each person, gathered round the line that answers them.
// The graphics card places them all, so a hundred thousand cost the page nothing.
const COMMON = `#version 300 es
precision highp float;
uniform vec2 middle, spin, clear; uniform float haze, time, most, reach, wide, aspect, tall;
out vec3 color; out float light;
float hash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
/** The place of a line: the first in the middle, the next ones farther and farther, along three arms. */
vec3 home(float j) { float r = j < .5 ? 0. : sqrt(j) * .9, a = mod(j, 3.) * 2.0944 + 4.6 * pow(r / reach, .7) + (hash(j) + hash(j + 5.) - 1.) * 1.15; return vec3(cos(a) * r, sin(r * 1.5 * 6.28 / reach - time * .5) * reach * .05 + (hash(j + 7.) - .5) * reach * .16 * exp(-r / reach * 2.5), sin(a) * r); }
/** Orange in the middle, then violet, then blue. */
vec3 dye(float far) { return mix(mix(vec3(1., .6, .33), vec3(.68, .46, 1.), smoothstep(.04, .42, far)), vec3(.28, .7, 1.), smoothstep(.42, .95, far)); }
void show(vec3 p, float size) {
  p /= reach; float c = cos(spin.x), s = sin(spin.x); p = vec3(p.x * c + p.z * s, p.y, p.z * c - p.x * s);
  c = cos(spin.y); s = sin(spin.y); p = vec3(p.x, p.y * c - p.z * s, p.y * s + p.z * c);
  float w = 2.5 - p.z, px = size / reach * wide * tall * 1.25 / w, least = 1.5;
  gl_Position = vec4(p.x * wide * 2.5 / aspect + middle.x * w, p.y * wide * 2.5 + middle.y * w, 0., w);
  gl_PointSize = clamp(px, least, 260.); light *= min(1., pow(px / least, .8)) * (1.15 - .3 * w / 2.5);
  float y = gl_Position.y / w; light *= mix(.1, 1., smoothstep(clear.x - .02, clear.x + .16, y)) * mix(.16, 1., smoothstep(clear.y + .06, clear.y - .06, y));  // it goes dark behind the words
}`;
const PERSON = COMMON + `
void main() {
  float i = float(gl_VertexID), j = floor(i / most), h = hash(i), g = hash(i + .37), a = i * 2.39996 + time * (.1 + .16 * g), d = .1 + .62 * pow(h, .8), y = g * 2. - 1.;
  vec3 at = home(j) + d * vec3(cos(a) * sqrt(1. - y * y), y * .8, sin(a) * sqrt(1. - y * y)); float far = length(at.xz) / reach;
  color = dye(far + g * .16 - .05);
  color = mix(color, vec3(1., .95, .86), step(.86, hash(i + 3.1)));
  light = .34 + .9 * pow(.5 + .5 * cos(6.2832 * (time * .3 - d * 1.4 + hash(j))), 5.);  // the words go out from the line to its people
  show(at, .105 + .07 * hash(i + 9.));
}`;
const LINE = COMMON + `
void main() { float j = float(gl_VertexID); vec3 at = home(j); color = haze > .5 ? dye(length(at.xz) / reach) : vec3(1., .78, .36); light = haze > .5 ? .15 + .4 * exp(-7. * length(at.xz) / reach) : .75 + .25 * cos(6.2832 * (time * .3 + hash(j))); show(at, haze > .5 ? 3.4 : .5); }`;
const PAINT = `#version 300 es
precision mediump float; in vec3 color; in float light; uniform float glow; out vec4 o;
void main() { float d = length(gl_PointCoord - .5) * 2.; float a = max(0., 1. - d); vec3 c = color * light * (glow > .5 ? a * a * a : a * a * .8 + smoothstep(.55, .3, d) * .9); o = vec4(c, max(c.r, max(c.g, c.b))); }`;

/** null: this browser has no WebGL 2, and the page does without. */
export function galaxy(canvas, calm) {
  const gl = canvas.getContext("webgl2", {alpha: true, antialias: false, premultipliedAlpha: true}); if (!gl) return null;
  const build = (vertex) => {
    const p = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, PAINT]]) { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(p, s); }
    gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || "the lights of the crowd do not build");
    return {p, at: (name) => gl.getUniformLocation(p, name)};
  };
  const people = build(PERSON), lines = build(LINE), now = {people: 1, lines: 1}, to = {people: 0, lines: 1, most: 1}, hand = [0, 0], turn = [0, 0];
  gl.bindVertexArray(gl.createVertexArray()); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.clearColor(0, 0, 0, 0);
  if (!calm) addEventListener("pointermove", (e) => { hand[0] = e.clientX / innerWidth - 0.5; hand[1] = e.clientY / innerHeight - 0.5; }, {passive: true});
  return {
    /** So many people, on lines of so many. */
    set(all, most) { Object.assign(to, {people: all, most: Math.max(1, most), lines: Math.max(1, Math.ceil(all / most))}); },
    /** where: the middle of the crowd on the canvas, half its width, and between which heights no word is in the way, in pixels. */
    draw(t, dt, where) {
      const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2, Math.sqrt(2.6e6 / Math.max(1, w * h))), W = Math.round(w * dpr), H = Math.round(h * dpr); if (!W || !H) return;
      if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
      const k = calm ? 1 : 1 - Math.exp(-dt * 3.2); for (const x of ["people", "lines"]) now[x] = Math.exp(Math.log(now[x]) + (Math.log(Math.max(1, to[x])) - Math.log(now[x])) * k);
      turn[0] += (hand[0] * 0.5 - turn[0]) * k; turn[1] += (hand[1] * 0.22 - turn[1]) * k;
      const reach = Math.sqrt(now.lines) * 0.9 + 0.75, count = to.people ? Math.min(to.people, Math.round(now.people)) : 0;
      gl.viewport(0, 0, W, H); gl.clear(gl.COLOR_BUFFER_BIT);
      const paint = ({p, at}, n, glow, haze = 0) => {
        gl.useProgram(p); gl.uniform2f(at("middle"), where.x / w * 2 - 1, 1 - where.y / h * 2); gl.uniform2f(at("spin"), t / 1000 * 0.035 + turn[0], 0.37 + turn[1]);
        gl.uniform2f(at("clear"), 1 - where.low / h * 2, 1 - where.high / h * 2); gl.uniform1f(at("time"), t / 1000); gl.uniform1f(at("most"), to.most); gl.uniform1f(at("reach"), reach); gl.uniform1f(at("wide"), where.half / h * 2); gl.uniform1f(at("aspect"), w / h); gl.uniform1f(at("tall"), H); gl.uniform1f(at("glow"), glow); gl.uniform1f(at("haze"), haze);
        gl.drawArrays(gl.POINTS, 0, n);
      };
      if (count) { const n = Math.ceil(count / to.most); paint(lines, n, 1, 1); paint(lines, n, 1); paint(people, count, 0); }
    },
  };
}
