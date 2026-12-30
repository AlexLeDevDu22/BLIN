// The crowd of the page /simulation, in WebGL 2 without a library: a city at night, seen twice. A tower is a line of machines, a window is a person,
// and it is lit as often as this person gets words. On the left the same machines each work alone, on the right they work together.
// The graphics card places the towers and the windows, so a hundred thousand people cost the page nothing.
const VERTEX = `#version 300 es
precision highp float; precision highp sampler2D;
uniform sampler2D cells; uniform vec2 screen, panel, grid; uniform float horizon, sky, lens, front, eye, most, shown, time, lit, kind, people;
out vec4 color; out vec2 at;
uniform float lines; const float LIFE = 3.;  // seconds that a token rises
const float HALF = .31;  // of the width of a tower; its street takes the rest
float hash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
void put(vec3 p) {  // the eye is above the street and looks straight ahead: the walls stay upright
  float d = p.z + front; vec2 px = vec2(panel.x + panel.y * .5 + lens * p.x / d, horizon - lens * (p.y - eye) / d);
  gl_Position = vec4((px.x / screen.x * 2. - 1.) * d, (1. - px.y / screen.y * 2.) * d, (1. - 2. / d) * d, d);
}
vec3 dye(float j) { float k = hash(j + 2.); return k < .7 ? vec3(1., .87, .52) : k < .88 ? vec3(1., .95, .84) : vec3(.62, .78, 1.); }
void main() {
  int v = gl_VertexID; float j = kind > 2.5 ? 0. : kind < .5 ? float(v / 18) : kind < 1.5 ? floor(float(v / 6) / most) : float(v / 6);
  vec2 home = texelFetch(cells, ivec2(int(j) % 1024, int(j) / 1024), 0).xy; float step = HALF * 2. / grid.x, story = step * (1.12 + .7 * hash(j + 7.)), up = clamp(shown - j, 0., 1.), tall = (grid.y + .5) * story * up;
  float far = home.y + front, fog = smoothstep(7., 60., far); vec2 q = vec2[6](vec2(0., 0.), vec2(1., 0.), vec2(0., 1.), vec2(0., 1.), vec2(1., 0.), vec2(1., 1.))[v % 6]; at = q * 2. - 1.;
  if (kind < .5) {  // the walls: the front, the roof, and the side that is turned to the eye
    int face = (v / 6) % 3; float side = home.x > 0. ? -HALF : HALF;
    put(vec3(home.x, 0., home.y) + (face == 0 ? vec3((q.x - .5) * 2. * HALF, q.y * tall, -HALF) : face == 1 ? vec3((q.x - .5) * 2. * HALF, tall, (q.y - .5) * 2. * HALF) : vec3(side, q.y * tall, (q.x - .5) * 2. * HALF)));
    vec3 wall = face == 0 ? mix(vec3(.030, .050, .090), vec3(.052, .084, .145), q.y) : face == 1 ? vec3(.085, .130, .205) : vec3(.020, .034, .062);
    color = vec4(mix(wall + lit * vec3(.030, .020, .006), vec3(.05, .07, .12) + lit * vec3(.16, .10, .04), fog * .75), 1.); at = vec2(0.);
  } else if (kind < 1.5) {  // the windows
    float i = float(v / 6), n = i - j * most, beat = time * (.22 + .3 * hash(i + .5)) + hash(i) * 40., now = floor(beat), turn = smoothstep(.0, .35, fract(beat));
    float on = mix(step_(hash(i * .37 + now - 1.)), step_(hash(i * .37 + now)), turn), wide = lens / far * step, thin = max(1., 1.5 / (wide * .6));
    vec3 c = vec3(home.x - HALF + (mod(n, grid.x) + .5) * step, (floor(n / grid.x) + .62) * story * up, home.y - HALF - .004);
    put(c + vec3((q.x - .5) * step * .62 * thin, (q.y - .5) * story * .56 * thin, 0.)); vec3 warm = mix(dye(j), vec3(1., .93, .78), .3 * hash(i + 3.));
    float b = on * (.62 + .5 * hash(i + 9.)); color = vec4(warm * b + vec3(.035, .055, .095) * (1. - on), 1.) * min(1., 1.7 / thin) * up; if (i >= people) color = vec4(0.); at = vec2(0.);
  } else if (kind > 2.5) {  // the tokens: they leave the roofs, as many as are computed
    float i = float(v / 6), beat = time / LIFE + hash(i + .5), k = fract(beat), h = hash(i * .61 + floor(beat) * 7.); j = floor(h * h * min(shown, lines)); home = texelFetch(cells, ivec2(int(j) % 1024, int(j) / 1024), 0).xy; far = home.y + front;
    float px = far / lens, side = hash(i * 1.7 + floor(beat)) - .5, roof = (grid.y + .5) * step * (1.12 + .7 * hash(j + 7.)), high = eye + (horizon - sky) * px;  // up to the figure above the city
    put(vec3(home.x + side * HALF * 1.6 + (q.x - .5) * max(.045, 2.2 * px), mix(roof, high, k) + (q.y - .5) * max(.2, 11. * px), home.y - HALF));
    color = vec4(1., .93, .36, 1.) * (1. - k * k) * smoothstep(0., .1, k); at = vec2(0.);  // with its own alpha: in the sky, no tower is behind it
  } else {  // the light that a tower spreads around it
    vec3 c = vec3(home.x, tall * .55, home.y - HALF); float r = 1.15; put(c + vec3((q.x - .5) * 2. * r, (q.y - .5) * 2. * r, 0.)); color = vec4(dye(j) * lit * mix(.17, .05, fog) * up, 0.);
  }
}`;
const PAINT = `#version 300 es
precision highp float; in vec4 color; in vec2 at; uniform float kind; out vec4 o;
void main() { float d = kind > 1.5 && kind < 2.5 ? max(0., 1. - length(at)) : 1.; o = color * d * d; }`;
const LIFE = 3;  // as above
const SIDE = 1024;  // the width of the table of the places of the towers

/** null: this browser has no WebGL 2, and the page does without. */
export function city(canvas, calm) {
  const gl = canvas.getContext("webgl2", {alpha: true, antialias: true, premultipliedAlpha: true}); if (!gl) return null;
  const vertex = VERTEX.replace("void main() {", "float step_(float h) { return h < lit ? 1. : 0.; }\nvoid main() {"), p = gl.createProgram();
  for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, PAINT]]) { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(p, s); }
  gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || "the city does not build");
  gl.useProgram(p); gl.bindVertexArray(gl.createVertexArray()); gl.clearColor(0, 0, 0, 0); gl.enable(gl.BLEND);
  const at = Object.fromEntries(["screen", "panel", "grid", "horizon", "sky", "lens", "front", "eye", "most", "shown", "time", "lit", "kind", "people", "lines"].map((n) => [n, gl.getUniformLocation(p, n)]));
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); for (const x of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, x, gl.NEAREST);
  const to = {people: 0, lines: 1, most: 1, lit: [0, 0], sparks: [0, 0]}; let shown = 1, on = 0, placed = 0, fan = 0;
  const high = (lines) => 1.95 + 0.95 * Math.log10(lines);  // of the eye, in towers: the larger the city, the higher
  /** The towers fill what the eye sees, row after row up to the horizon, from the middle of each. */
  function place(open, front) {
    fan = open * front; placed = Math.ceil(to.lines / SIDE) * SIDE; const spots = new Float32Array(placed * 2); let n = 0;
    for (let z = 0; n < placed; z++) for (let i = 0, wide = Math.max(0, Math.floor((z + front) * open - 0.2)); i <= wide * 2 && n < placed; i++) { const x = (i % 2 ? 1 : -1) * Math.ceil(i / 2); spots.set([x + Math.sign(x) * Math.floor(Math.abs(x) / 4) * 0.35, z + Math.floor(z / 5) * 0.5], 2 * n++); }  // an avenue every few towers
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG32F, SIDE, placed / SIDE, 0, gl.RG, gl.FLOAT, spots);
  }
  return {
    dot: 1,
    /** So many people, on lines of so many. lit: how often a window is lit on the left, and on the right. tokens: computed each second, on each side. */
    set(people, most, lit, fresh, tokens = [0, 0]) {
      const need = Math.max(...tokens, 1) * LIFE / Math.min(600, 40 * people / Math.max(1, most) + 1), ten = 10 ** Math.floor(Math.log10(need)); this.dot = Math.max(1, [1, 2, 5, 10].find((n) => n * ten >= need) * ten); to.sparks = tokens.map((n) => Math.round(n * LIFE / this.dot));  // what a rising light stands for: the same on both sides
      Object.assign(to, {people, most: Math.max(1, Math.ceil(most)), lit}); to.lines = Math.max(1, Math.ceil(people / to.most)); if (fresh) on = 0; if (to.lines > placed) placed = 0;
    },
    /** split: where the second city begins. horizon: its height. sky: where the tokens fade. All in pixels of the page. */
    draw(t, dt, split, horizon, sky = 0) {
      const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2, Math.sqrt(3e6 / Math.max(1, w * h))), W = Math.round(w * dpr), H = Math.round(h * dpr); if (!W || !H) return;
      if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
      const eye = high(shown), front = eye * 1.5, lens = (h - horizon) * 1.5 * 0.97, open = Math.max(split, w - split) / 2 / lens;  // the feet of the first row are at the bottom
      if (!placed || Math.abs(open * high(to.lines) * 1.5 / fan - 1) > 0.02) place(open, high(to.lines) * 1.5);
      const k = calm ? 1 : 1 - Math.exp(-dt * 3); shown += (to.lines - shown) * k; if (Math.abs(to.lines - shown) < 0.02) shown = to.lines; on += (1 - on) * (calm ? 1 : 1 - Math.exp(-dt * 1.8));
      gl.disable(gl.SCISSOR_TEST); gl.viewport(0, 0, W, H); gl.depthMask(true); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); if (!to.people) return;
      const cols = Math.max(1, Math.round(Math.sqrt(to.most * 0.62))), n = Math.min(to.lines, Math.ceil(shown));
      gl.uniform2f(at.screen, w, h); gl.uniform2f(at.grid, cols, Math.ceil(to.most / cols)); gl.uniform1f(at.horizon, horizon); gl.uniform1f(at.sky, sky); gl.uniform1f(at.lens, lens); gl.uniform1f(at.front, front); gl.uniform1f(at.eye, eye); gl.uniform1f(at.most, to.most); gl.uniform1f(at.shown, shown); gl.uniform1f(at.time, t / 1000); gl.uniform1f(at.people, to.people); gl.uniform1f(at.lines, to.lines);
      gl.enable(gl.SCISSOR_TEST);
      [[0, split], [split, w - split]].forEach(([x, wide], i) => {
        gl.scissor(Math.round(x * dpr), 0, Math.round(wide * dpr), H); gl.uniform2f(at.panel, x, wide); gl.uniform1f(at.lit, to.lit[i] * on);
        const paint = (kind, count) => { gl.uniform1f(at.kind, kind); gl.drawArrays(gl.TRIANGLES, 0, count); };
        gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.blendFunc(gl.ONE, gl.ZERO); paint(0, n * 18); gl.depthMask(false); gl.blendFunc(gl.ONE, gl.ONE); paint(1, n * to.most * 6); gl.disable(gl.DEPTH_TEST); paint(2, n * 6); if (!calm) paint(3, to.sparks[i] * 6);
      });
    },
  };
}
