// What the camera sees: each scene is a function of the time. Colours are light, not screen values.
const hex = (h) => [1, 3, 5].map((i) => { const c = parseInt(h.slice(i, i + 2), 16) / 255; return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; });
const mul = (a, k) => a.map((v) => v * k), mix = (a, b, k) => a + (b - a) * k, clamp = (x) => Math.max(0, Math.min(1, x)), ease = (x) => { x = clamp(x); return x * x * x * (x * (x * 6 - 15) + 10); };
export const LEMON = hex("#F4DC3C"), BLUE = hex("#16233D"), NIGHT = hex("#070A11"), PAPER = hex("#F2F3F1");

/** The night: dark blue layers on a dark floor, and words of light that cross them. */
export const night = (o = {}) => ({
  eye: [-3.4, 9.2, 13.2], aim: [.5, .2, .1], fov: 34, lens: .05, focus: 15, row: [.118, .078, 9, .17], blade: 99, start: -8.6, tall: [1.05, 1.05, 1.05, 1.02], soft: .012, clean: 3,
  shift: [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]], glow: hex("#FFD33C"), shine: 0, edge: .75,
  skin: [.016, .02, .028], skinF: [.2, .23, .28], ground: [.006, .008, .012], groundF: [.05, .055, .065], sky: [.006, .009, .016], low: [.002, .003, .005], answerSkin: [.5, .36, .05], mist: [.002, .003, .006], page: [0, 0, 0], plain: 0, limit: 14, rough: [.36, .34, .3, .3], fog: .012,
  boxes: [{at: [-2, 12, -13], u: [11, 0, 0], v: [0, 2.2, 2], e: [2.6, 3, 3.9]}, {at: [14, 9, 6], u: [0, 0, 4], v: [-1.6, 2.4, 0], e: [1.6, 1.9, 2.5]}], exposure: 1.5, bloom: .1, dark: .5, grain: .01, ...o});

const noise = (a, b) => { const v = Math.sin(a * 41.7 + b * 289.3) * 43758.5453; return v - Math.floor(v); };
/** The day: the page is the floor. Large soft lamps, ink layers, an answer in plain lemon. */
export const PAGE = "#F4F5F2";
export const day = (o = {}) => night({clean: 3, skin: [.013, .017, .027], skinF: [.05, .055, .065], ground: [.8, .8, .8], groundF: [0, 0, 0], sky: [.9, .9, .9], low: [.8, .8, .8], answerSkin: [.9, .66, .028], mist: [.8, .8, .8], page: hex(PAGE), plain: 1, limit: 9, rough: [.4, .6, .4, 0], fog: 0,
  boxes: [{at: [-8, 15, -7], u: [6, 0, 0], v: [0, 2.4, 5], e: [5.2, 5.2, 5.2]}, {at: [13, 9, 9], u: [-3, 0, 4], v: [-1.4, 2.4, -1], e: [1.6, 1.6, 1.6]}], exposure: 1, bloom: 0, dark: 0, grain: 0, ...o});
/** Words of light: where each one is (x), how wide, how strong. They light the layers that they cross, and raise them a little. */
export const crossed = (words, {h = 1.05, vary = .05, rise = .05, lag = [0, .35, 0]} = {}) => (b, id, x) => { let l = 0; for (const [at, w, k] of words) l += k * Math.exp(-.5 * ((x - at + lag[b]) / w) ** 2); return [h * (1 + vary * (noise(id, b) - .5)), rise * Math.min(1, l / 6), l]; };
const ring = (t, T) => 2 * Math.PI * t / T, add = (a, b) => a.map((v, i) => v + b[i]), turn = (t, T, r) => [r[0] * Math.sin(ring(t, T)), r[1] * Math.sin(ring(t, T) + 1.1), r[2] * Math.cos(ring(t, T))];
/** Words that leave every `every` seconds and take `long` to cross, in a film that turns in T seconds. Two things come of it: the layers, and how much the answer shines. */
export const flow = (t, {T = 10, every = T / 3, long = 5.6, force = 6.5, width = .17, rest = 1.1, beat = 1.2, ...more} = {}) => {
  const words = []; let shine = rest;
  for (let n = 0; n < Math.round(T / every); n++) { const k = ((t - n * every) % T + T) % T; if (k < long) words.push([mix(-10.2, 4.6, k / long), width, force * clamp(k * 2)]); const late = ((t - n * every - long * .965) % T + T) % T; shine += beat * clamp(late * 5) * Math.exp(-late * 1.5); }
  return {layer: crossed(words, more), shine};
};
/** A camera that goes from one place to the next, softly, and never quite stops. keys: [second, eye, aim, angle] */
const travel = (t, keys) => { let i = 0; while (i < keys.length - 2 && t >= keys[i + 1][0]) i++; const [a, e, l, f] = keys[i], [b, e1, l1, f1] = keys[i + 1], k = ease((t - a) / (b - a)), m = (p, q) => p.map((v, n) => mix(v, q[n], k)); return {eye: m(e, e1), aim: m(l, l1), fov: mix(f, f1, k)}; };
const PER = 9, UNIT = 27, PITCH = .118, GAP = .17, THIN = .078, G = PER * PITCH + GAP, START = -8.6;
/** A layer between its place in the whole block (k = 0) and its place once the model is cut (k = 1). */
const opened = (id, k) => { const j = id % PER, side = j === 0 ? -1 : j === PER - 1 ? 1 : 0; return [mix(PITCH + (side ? GAP / 2 : 0) + .004, THIN, k), side * GAP / 4 * (1 - k)]; };
/** How it works, in one shot of 22 seconds: cut (0), cross (5), check (11), pay (16.5). */
const HOW = 22;
function how(t) {
  t = ((t % HOW) + HOW) % HOW; const cutting = mix(-9.4, 4.9, ease((t - .9) / 2.9)), closing = mix(-9.4, 4.9, 1 - ease((t - 19.6) / 2)), blade = t < .9 ? -99 : t < 3.8 ? cutting : t < 19.6 ? 99 : t < 21.6 ? closing : -99;
  const words = [5.1, 6.5, 7.9].map((a) => (t - a) / 3.3).filter((k) => k > 0 && k < 1).map((k) => [mix(-10.2, 4.8, k), .17, 1.5 * clamp(k * 9)]);
  const layer = (b, id, x, m) => {
    const k = t > 19 ? ease((closing - x) / 2.2) : t < 4.6 ? ease((cutting - x) / 2.2) : 1; let [w, dx] = opened(id, t > 19 && t < 19.6 ? 1 : k), h = 1.05, y = 0, l = 0;
    if (blade > -50 && blade < 50) l += 2.2 * Math.exp(-.5 * ((x - blade + .12) / .14) ** 2);
    for (const [at, r, q] of words) l += q * Math.exp(-.5 * ((x - at + [0, .35, 0][b]) / r) ** 2); y += .07 * Math.min(1, l);
    // check: one layer of each machine, drawn now, comes up and is computed again
    const pick = Math.floor(noise(m * 3.1 + 7, b * 5.7 + 2) * 7) + 1, when = 11.5 + 1.7 * noise(m * 1.7 + 1, b * 2.3 + 4); if (id % PER === pick) { const up = ease((t - when) / .8) * (1 - ease((t - when - 2.1) / .8)); y += .62 * up; l += 1.25 * ease((t - when - .7) / .35) * (1 - ease((t - when - 2) / .5)); }
    // pay: from the answer back to every machine that worked
    const back = 16.9 + (4.4 - (START + (m + .5) * G)) * .105, paid = ease((t - back) / .35) * (1 - ease((t - back - .9) / .9)); l += .95 * paid; y += .1 * ease((t - back) / .3) * (1 - ease((t - back - .35) / .7));
    return [h, y, l, w, dx];
  };
  let shine = 0; for (const a of [5.1, 6.5, 7.9]) { const late = t - a - 3.2; if (late > 0) shine += .5 * clamp(late * 6) * Math.exp(-late * 1.9); } shine += .5 * ease((t - 16.3) / .4) * (1 - ease((t - 17) / 1.2));
  const cam = travel(t, [[0, [-2.6, 13.4, 15.8], [.1, -.35, .1], 33], [4.4, [-3.4, 12.2, 15.6], [0, -.35, .2], 33], [6.6, [-7.6, 6.9, 12], [.3, -.15, .5], 34], [10.4, [-5.6, 6.7, 12.9], [.8, -.1, .4], 34], [12.6, [-.6, 8.4, 14.2], [.25, .15, .2], 33.5], [16, [1.2, 8.7, 14.4], [.3, .15, .2], 33.5], [18.4, [.4, 12.4, 15.8], [.1, -.3, .1], 33], [HOW, [-2.6, 13.4, 15.8], [.1, -.35, .1], 33]]);
  return day({...cam, focus: Math.hypot(...cam.eye.map((v, i) => v - cam.aim[i])), lens: .045, blade, layer, shine, tall: [1.05, 1.05, 1.05, 1.02]});
}
/** A network without end. One place in three is empty: when the camera comes near, a machine comes down and takes it. */
const JOIN = 9;
function join(t) {
  const at = (t % JOIN) / JOIN * 3, x0 = at * G, first = -17.01, far = 4.5 * G, speed = (3 * far + 3 * G) / JOIN; // all repeats after three machines, so the film has no end
  const layer = (b, id, x) => {
    const m = Math.floor((x - first) / G), late = (m + b) % 3 === 0, age = (at - (m - 15.6) - .3 * [1, 0, 2][b]) * JOIN / 3, k = late ? ease(age / 1.7) : 1;
    const w = (((x - t * speed + [0, 2.2, 4.1][b]) % far) + far) % far - far / 2, l = !late || age > 1.6 ? 6 * Math.exp(-.5 * (w / .19) ** 2) : 0; return [late && age < 0 ? 0 : 1.05 * (1 + .06 * (noise(id % PER, b) - .5)), 7 * (1 - k), l];
  };
  return night({eye: [x0 - 4.4, 5.9, 9.8], aim: [x0 + .8, .1, -1.1], fov: 36, focus: 10.7, lens: .07, start: first, endless: true, layer, shine: 0, fog: .03, boxes: [{at: [x0 - 2, 14, -15], u: [16, 0, 0], v: [0, 2.4, 2], e: [2.6, 3, 3.9]}, {at: [x0 + 14, 9, 6], u: [0, 0, 4], v: [-1.6, 2.4, 0], e: [1.6, 1.9, 2.5]}]});
}
const HERO = {eye: [4.1, 7.9, 16.4], aim: [.15, -2.2, 0], fov: 36}, TALL = {eye: [-13.5, 7.4, 4.6], aim: [.6, -1.7, .2], fov: 46};
/** From the opening film to the mark seen from above, exactly as it is drawn: the page plays it as it scrolls, then lays its own drawing on it (home.js).
    wide: the part of the picture that the mark takes at the end, across. ratio: of the picture. home.js knows both */
export const TURN = 4, LAST = TURN - 1 / 24;
function seen(from, wide, ratio) {
  const at = from.eye.map((v, i) => v - from.aim[i]), far = Math.hypot(...at), tan = (a) => Math.tan(a * Math.PI / 360), TOP = 1.05, N = night();
  const a0 = Math.atan2(at[0], at[2]), up0 = Math.asin(at[1] / far), view0 = 2 * far * tan(from.fov), view1 = 460 / UNIT / wide / ratio;
  return (t) => {
    const x = clamp(t / LAST), k = x * x * (3 - 2 * x), a = a0 * (1 - k), up = mix(up0, Math.PI / 2 - 1e-4, k), fov = mix(from.fov, 14, k), view = view0 * (view1 / view0) ** k * (1 - .13 * Math.sin(Math.PI * k)), d = view / 2 / tan(fov), aim = from.aim.map((v, i) => mix(v, [0, TOP, 0][i], k));
    return night({eye: add(aim, [d * Math.cos(up) * Math.sin(a), d * Math.sin(up), d * Math.cos(up) * Math.cos(a)]), aim, fov, focus: mix(16, d, k), lens: .06, fog: .012 * far / d, tall: [TOP, TOP, TOP, mix(1.02, TOP, k)], ...flow(10 / 3 + x * 5.75), skin: N.skin.map((v) => v * (1 + 3 * k)), boxes: [...N.boxes, {at: [-7, 13 + 30 * (1 - k), 11], u: [7, 0, 0], v: [0, 2.2, -2.2], e: [3.4 * k, 4 * k, 5.2 * k]}]});
  };
}
export const SCENES = {
  hero: (t) => night({...HERO, eye: add(HERO.eye, turn(t, 10, [.9, .3, .6])), focus: 16, lens: .06, ...flow(t)}),
  tall: (t) => night({...TALL, eye: add(TALL.eye, turn(t, 10, [.5, .3, .8])), focus: 14, lens: .06, ...flow(t)}),
  how, join, turn: seen(HERO, .7, 16 / 9), rise: seen(TALL, .7, 9 / 16),
};
