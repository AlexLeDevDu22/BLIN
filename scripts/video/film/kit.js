// What both films are made of: time, turns, texts, slabs, machines. Everything is a function of the instant alone, so that any picture can be drawn on its own.
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, u) => a + (b - a) * u, mixes = (a, b, u) => a.map((x, i) => x + (b[i] - x) * u);
export const ease = (u) => (u = clamp(u), u * u * u * (u * (6 * u - 15) + 10)), out = (u) => 1 - (1 - clamp(u)) ** 4, in_ = (u) => clamp(u) ** 3;
/** Goes a little too far, then settles. */
export const land = (u) => u <= 0 ? 0 : u >= 1 ? 1 : 1 - Math.exp(-6.5 * u) * Math.cos(7.5 * u) * (1 - u) ** .6;
export const during = (t, from, to, f = ease) => f((t - from) / (to - from));
/** 0 before, 1 between, 0 after. */
export const while_ = (t, from, to, rise = .5, fall = .5) => out((t - from) / rise) * (1 - ease((t - to) / fall));
export const hash = (i, k = 0) => { const x = Math.sin(i * 127.1 + k * 311.7 + 13.7) * 43758.5453; return x - Math.floor(x); };
export const axis = (x, y, z, a) => { const s = Math.sin(a / 2) / Math.hypot(x, y, z); return [x * s, y * s, z * s, Math.cos(a / 2)]; };
export const mul = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
export const turn = (q, v) => { const [x, y, z, w] = q, a = y * v[2] - z * v[1] + w * v[0], b = z * v[0] - x * v[2] + w * v[1], c = x * v[1] - y * v[0] + w * v[2]; return [v[0] + 2 * (y * c - z * b), v[1] + 2 * (z * a - x * c), v[2] + 2 * (x * b - y * a)]; };
export const slerp = (a, b, u) => { const s = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3] < 0 ? -1 : 1, q = a.map((x, i) => x * (1 - u) + b[i] * s * u), l = Math.hypot(...q); return q.map((x) => x / l); };
export const ID = [0, 0, 0, 1], add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], NO = [0, 0, 0];
/** A turn around the vertical: 0 looks to the camera in front (+z). */
export const yaw = (a) => axis(0, 1, 0, a), FLAT = axis(1, 0, 0, -Math.PI / 2);  // FLAT: lying on the floor, read from the front

export const INK = [.006, .008, .013], IVORY = [1.35, 1.3, 1.2], LEMON = [4.4, 1.75, .05], LEMON_INK = [1.45, .78, .01], RED = [3.2, .09, .05], GLASS = [.008, .01, .015], WHITE = [.86, .865, .84], GREY = [.34, .355, .375], STEEL = [.16, .168, .185], MUTED = [.115, .135, .16];
export const dim = (c, k) => [c[0] * k, c[1] * k, c[2] * k];

/** Smooth passage through values at given times: [[t, v, v…], …]. The speed never jumps (monotone cubic, so that it never goes too far either). */
export function path(keys) {
  const n = keys.length, D = keys[0].length - 1, T = keys.map((k) => k[0]), m = Array.from({length: D}, (_, d) => { const s = []; for (let i = 0; i + 1 < n; i++) s.push((keys[i + 1][d + 1] - keys[i][d + 1]) / (T[i + 1] - T[i]));
    return keys.map((_, i) => { if (i === 0 || i === n - 1) return 0; const a = s[i - 1], b = s[i]; if (a * b <= 0) return 0; const h0 = T[i] - T[i - 1], h1 = T[i + 1] - T[i], w1 = 2 * h1 + h0, w2 = h1 + 2 * h0; return (w1 + w2) / (w1 / a + w2 / b); }); });
  return (t) => { if (t <= T[0]) return keys[0].slice(1); if (t >= T[n - 1]) return keys[n - 1].slice(1); let i = 0; while (t >= T[i + 1]) i++; const h = T[i + 1] - T[i], u = (t - T[i]) / h, u2 = u * u, u3 = u2 * u;
    return m.map((md, d) => (2 * u3 - 3 * u2 + 1) * keys[i][d + 1] + (u3 - 2 * u2 + u) * h * md[i] + (3 * u2 - 2 * u3) * keys[i + 1][d + 1] + (u3 - u2) * h * md[i + 1]); };
}
/** The camera: [t, where it looks (x, y, z), distance, turn around, height angle, field of view, lens], turned into an eye. Angles in degrees. */
export const camera = (keys) => { const p = path(keys); return (t) => { const [x, y, z, d, a, e, fov, lens] = p(t), A = (a + Math.sin(t * .31) * .7) * Math.PI / 180, E = (e + Math.sin(t * .23 + 1) * .35) * Math.PI / 180; return {at: [x, y, z], eye: [x + d * Math.sin(A) * Math.cos(E), y + d * Math.sin(E), z + d * Math.cos(A) * Math.cos(E)], fov: fov * Math.PI / 180, lens: lens * d / 100, focus: d, scale: Math.max(.6, d / 62)}; }; };

/** All the texts of a film in a few pictures, and the signs one by one for the numbers that move. */
export function texts(world, list) {
  const c = document.createElement("canvas"); c.width = c.height = 4096; const g = c.getContext("2d"), at = {}; g.textBaseline = "alphabetic"; let x, y, row, here = []; const clean = () => { g.fillStyle = "#000"; g.fillRect(0, 0, c.width, c.height); g.fillStyle = "#fff"; x = y = 24; row = 0; here = []; }, full = () => { const s = world.sheet(c); for (const k of here) at[k].sheet = s; clean(); }; clean();
  const put = (key, text, font, px, spacing) => { g.font = `${font.replace("PX", px + "px")}`; g.letterSpacing = spacing * px + "px"; const w = Math.ceil(g.measureText(text).width) + px * .2, h = px * 1.36; if (x + w > c.width - 24) { x = 24; y += row + 20; row = 0; } if (w > c.width - 48) throw Error("no room for " + text); if (y + h > c.height) { full(); g.font = `${font.replace("PX", px + "px")}`; } here.push(key); g.fillText(text, x + px * .1, y + px); at[key] = {u: [x / c.width, y / c.height, (x + w) / c.width, (y + h) / c.height], w: w / px, h: h / px, adv: (g.measureText(text).width) / px}; x += w + 20; row = Math.max(row, h); };
  const FONT = {b: ["650 PX Geist", -.045], m: ["540 PX Geist", -.025], c: ["500 PX 'Geist Mono'", -.02]};
  for (const [key, kind, px, text] of list) put(key, text ?? key, FONT[kind][0], px, FONT[kind][1]);
  for (const s of "0123456789.,%×$+−") put("b" + s, s, FONT.b[0], 300, 0);
  full();
  /** text, where its foot is, its turn, the height of an em, its colour, how much (0 to 1), align (0 left, .5 middle, 1 right), written from/to. */
  const say = (key, p, q, em, colour, a = 1, align = 0, from = -1, to = 2) => { const s = at[key]; if (!s) throw Error("no text " + key); if (a <= .002) return 0; const w = s.w * em / 2, h = s.h * em / 2, m = turn(q, [(s.w - .2) * em * (.5 - align), em * (1 - s.h / 2), 0]); world.flat2(s.sheet, add(p, m), q, w, h, s.u, colour, a, from, to); return (s.w - .2) * em; };
  const number = (text, p, q, em, colour, a = 1, align = 0) => { const wide = (s) => at["b" + s].adv * .96, all = [...text].reduce((n, s) => n + wide(s), 0); let o = -align * all * em;
    for (const s of text) { const g = at["b" + s], w = wide(s); if (a > .002) world.flat2(g.sheet, add(p, turn(q, [o + w * em / 2, em * (1 - g.h / 2), 0])), q, g.w * em / 2, g.h * em / 2, g.u, colour, a); o += w * em; } return all * em; };
  return {say, number, at};
}

/** A graphics card, standing on its long side: 2.8 long, 1.15 high, .5 thick, times s. on: its light. spin: the turn of its fans. */
export function card(w, p, q, s, {on = 1, spin = 0, fine = 1, tint = STEEL} = {}) {
  const put = (x, y, z, hx, hy, hz, r, c, rough, e = NO, kind = 0, qq = ID, open = 1) => w.box(add(p, turn(q, [x * s, y * s, z * s])), qq === ID ? q : mul(q, qq), [hx * s, hy * s, hz * s], r * s, c, rough, e, kind, open);
  put(0, .62, -.04, 1.4, .55, .19, .045, tint, .42, NO, 2); put(0, .62, -.245, 1.38, .53, .02, .012, GLASS, .3, NO, 1); put(0, .05, -.2, .8, .05, .012, .006, [.75, .5, .12], .3, NO, 2);
  put(-1.43, .6, -.05, .018, .6, .24, .01, [.5, .52, .55], .3, NO, 2); put(0, 1.165, 0, 1.1, .012, .03, .008, [.02, .02, .02], .3, dim(LEMON, on * .8));
  if (!fine) { for (const x of [-.72, .72]) put(x, .62, .152, .46, .46, .012, .012, [.01, .012, .016], .3, NO, 0); return; }
  for (const x of [-.72, .72]) { put(x, .62, .13, .5, .5, .03, .03, [.012, .014, .018], .5); for (let i = 0; i < 24; i++) { const a = i / 24 * 6.2832; put(x + Math.cos(a) * .485, .62 + Math.sin(a) * .485, .165, .066, .016, .022, .008, [.3, .31, .33], .3, NO, 2, axis(0, 0, 1, a + Math.PI / 2)); }
    for (let i = 0; i < 9; i++) { const a = i / 9 * 6.2832 + spin * (x < 0 ? 1 : -1); put(x + Math.cos(a) * .27, .62 + Math.sin(a) * .27, .172, .19, .062, .008, .006, [.03, .034, .04], .38, NO, 0, mul(axis(0, 0, 1, a + .35), axis(1, 0, 0, .5))); } put(x, .62, .18, .1, .1, .03, .028, [.05, .055, .065], .25, NO, 2); }
}
/** A server of a data centre: a tall case, its drawers, its lights. Width 2, depth 2.4, height 5, times s. */
export function rack(w, p, q, s, t, lights = 1) {
  const put = (x, y, z, hx, hy, hz, r, c, rough, e = NO, kind = 0) => w.box(add(p, turn(q, [x * s, y * s, z * s])), q, [hx * s, hy * s, hz * s], r * s, c, rough, e, kind, 1);
  put(0, 2.5, -.06, 1, 2.5, 1.14, .05, [.05, .054, .062], .45, NO, 0);
  for (let i = 0; i < 11; i++) { const y = .34 + i * .435; put(0, y, 1.1, .9, .19, .05, .025, [.11, .117, .13], .4, NO, 2); for (let k = 0; k < 8; k++) put(-.62 + k * .125, y, 1.155, .045, .12, .008, .006, [.01, .011, .013], .5); const on = hash(i * 7 + Math.floor(t * 5 + hash(i) * 5)) > .35 ? 1 : .15; put(.7, y + .05, 1.155, .025, .025, .01, .008, [.02, .02, .02], .3, [.9 * on * lights, .95 * on * lights, on * lights]); put(.7, y - .06, 1.155, .025, .025, .01, .008, [.02, .02, .02], .3, [.5 * lights, .55 * lights, .6 * lights]); }
}
/** A computer: a low white case that layers stand in. wide: half its length along the line. */
export function computer(w, p, q, wide, {deep = 5.4, high = 1.1, light = LEMON, on = 1, c = WHITE} = {}) {
  w.box(add(p, [0, high, 0]), q, [wide, high, deep], .32, c, .5, NO, 0, 1); w.box(add(p, turn(q, [0, high, deep + .01])), q, [Math.min(wide * .55, 2.2), .1, .05], .04, [.03, .03, .03], .3, dim(light, on), 0, 1);
}

/** When the words of a film are heard: at(sentence, word, the n-th time), from(sentence), till(sentence). */
export async function cues(film) {
  const {said} = await (await fetch(`./said/${film}.json?${Date.now()}`)).json();
  return {from: (s) => said[s].at, till: (s) => said[s].words.at(-1)[2], at: (s, word, n = 0) => { const x = said[s].words.filter((x) => x[0].toLowerCase().replace(/[^a-z0-9-]/g, "") === word)[n]; if (!x) throw Error(`no "${word}" in ${s}`); return x[1]; }};
}
/** The logo, read in its own drawing (1,092 wide) and cut into slices: [x, from y, to y, is it the lemon]. */
export async function mark() {
  const still = new Blob([(await (await fetch("/site/public/brand/blin.svg")).text()).replace(/<style>[^]*?<\/style>/, "")], {type: "image/svg+xml"}), i = new Image();  // without its animation
  await new Promise((ok, no) => { i.onload = ok; i.onerror = no; i.src = URL.createObjectURL(still); }); const c = document.createElement("canvas"); c.width = 728; c.height = 540; const g = c.getContext("2d", {willReadFrequently: true}); g.drawImage(i, 0, 0, 728, 540); const d = g.getImageData(0, 0, 728, 540).data, l = [];
  for (let x = 0; x < 728; x++) for (let y = 0, a = -1; y <= 540; y++) { const o = (y * 728 + x) * 4, on = y < 540 && d[o + 3] > 127; if (on && a < 0) a = y; if (!on && a >= 0) { l.push([(x + .5) * 1.5, a / 2, y / 2, d[(Math.floor((a + y) / 2) * 728 + x) * 4] > 127]); a = -1; } }
  return l;
}
/** Where slab i is while shapes follow one another. moves: [{to(i, t), at(i): when it leaves, dur, lift: how high, f}]. Gives the slab, and the last move that is over. */
export function between(moves, start, i, t) {
  let k = moves.length - 1; const u = moves.map((m) => (t - m.at(i)) / m.dur); while (k >= 0 && u[k] < 1) k--; let s = k < 0 ? start(i, t) : moves[k].to(i, t);
  for (let n = k + 1; n < moves.length; n++) if (u[n] > 0) { const b = moves[n].to(i, t), x = (moves[n].f ?? ease)(u[n]), v = clamp(u[n]), l = 4 * v * (1 - v) * moves[n].lift; s = {p: add(mixes(s.p, b.p, x), [0, l, 0]), q: slerp(s.q, b.q, x), h: mixes(s.h, b.h, x), r: mix(s.r, b.r, x), e: mixes(s.e, b.e, x).map((c) => Math.max(0, c)), open: mix(s.open, b.open, x), gone: s.gone}; }
  return {s, k, u};
}
