// The crowd of the page /simulation, in WebGL 2 without a library: one light for each person, tied to the line that answers them.
// The people of a line have its colour, and the line in the middle is the one that the page draws below.
// The graphics card places them all, so a hundred thousand cost the page nothing.
const COMMON = `#version 300 es
precision highp float;
uniform vec2 middle, spin, clear; uniform float haze, time, most, reach, wide, aspect, tall;
out vec3 color; out float light;
float hash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
/** The place of a line: the first in the middle, the next ones round it. */
vec3 home(float j) { if (j < .5) return vec3(0.); float r = sqrt(j) * .8, a = (j - 1.) * 2.39996; return vec3(cos(a) * r, sin(r * 9.4 / reach - time * .5) * reach * .04, sin(a) * r); }
/** The place of a person, round the line. */
vec3 seat(float i) { float g = hash(i + .37), a = i * 2.39996 + time * (.06 + .1 * g), d = .2 + .27 * sqrt(hash(i)), y = g * 2. - 1.; return home(floor(i / most)) + d * vec3(cos(a) * sqrt(1. - y * y), y * .8, sin(a) * sqrt(1. - y * y)); }
vec3 dye(float j) { float k = j < .5 ? 0. : hash(j + 2.); return j < .5 ? vec3(1., .8, .42) : k < .34 ? vec3(1., .56, .36) : k < .67 ? vec3(.68, .5, 1.) : vec3(.3, .7, 1.); }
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
  float i = float(gl_VertexID), j = floor(i / most); vec3 at = seat(i); color = mix(dye(j), vec3(1.), .25);
  light = .5 + .7 * pow(.5 + .5 * cos(6.2832 * (time * .4 - length(at - home(j)) * 1.4 + hash(j))), 5.);  // the words go out from the line to its people
  show(at, .1);
}`;
const TIE = COMMON + `
void main() { float i = float(gl_VertexID / 2), j = floor(i / most); bool end = gl_VertexID % 2 == 1; color = dye(j); light = end ? .1 : .42; show(end ? seat(i) : home(j), .1); }`;
const LINE = COMMON + `
void main() { float j = float(gl_VertexID); color = haze > .5 ? dye(j) : mix(dye(j), vec3(1.), .4); light = haze > .5 ? .2 : 1.; show(home(j), haze > .5 ? 1.9 : .34); }`;
const PAINT = `#version 300 es
precision mediump float; in vec3 color; in float light; uniform float glow; out vec4 o;
void main() { if (glow > 1.5) { o = vec4(color * light, light); return; } float d = length(gl_PointCoord - .5) * 2.; float a = max(0., 1. - d); vec3 c = color * light * (glow > .5 ? a * a * a : a * a * .8 + smoothstep(.55, .3, d) * .9); o = vec4(c, max(c.r, max(c.g, c.b))); }`;

/** null: this browser has no WebGL 2, and the page does without. */
export function galaxy(canvas, calm) {
  const gl = canvas.getContext("webgl2", {alpha: true, antialias: false, premultipliedAlpha: true}); if (!gl) return null;
  const build = (vertex) => {
    const p = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, PAINT]]) { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(p, s); }
    gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || "the lights of the crowd do not build");
    return {p, at: (name) => gl.getUniformLocation(p, name)};
  };
  const people = build(PERSON), lines = build(LINE), ties = build(TIE), now = {people: 1, lines: 1}, to = {people: 0, lines: 1, most: 1}, hand = [0, 0], turn = [0, 0];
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
      const reach = Math.sqrt(now.lines) * 0.8 + 0.5, count = to.people ? Math.min(to.people, Math.round(now.people)) : 0;
      gl.viewport(0, 0, W, H); gl.clear(gl.COLOR_BUFFER_BIT);
      const paint = ({p, at}, n, glow, haze = 0) => {
        gl.useProgram(p); gl.uniform2f(at("middle"), where.x / w * 2 - 1, 1 - where.y / h * 2); gl.uniform2f(at("spin"), t / 1000 * 0.035 + turn[0], 0.37 + turn[1]);
        gl.uniform2f(at("clear"), 1 - where.low / h * 2, 1 - where.high / h * 2); gl.uniform1f(at("time"), t / 1000); gl.uniform1f(at("most"), to.most); gl.uniform1f(at("reach"), reach); gl.uniform1f(at("wide"), where.half / h * 2); gl.uniform1f(at("aspect"), w / h); gl.uniform1f(at("tall"), H); gl.uniform1f(at("glow"), glow); gl.uniform1f(at("haze"), haze);
        gl.drawArrays(glow === 2 ? gl.LINES : gl.POINTS, 0, n);
      };
      if (count) { const n = Math.ceil(count / to.most); paint(lines, n, 1, 1); paint(ties, count * 2, 2); paint(lines, n, 1); paint(people, count, 0); }
      return where.half * 0.5 / reach;  // the size of a line on the screen, in pixels
    },
  };
}
