// pitch.mp4, in one shot: the same slabs of black glass are the demand, a model, the services that sell it, the machines that share it, the market and the logo.
import {add, axis, between, camera, card, clamp, computer, cues, dim, during, ease, FLAT, GLASS, GREY, hash, ID, in_, INK, IVORY, land, LEMON, LEMON_INK, MUTED, mark, mix, mixes, mul, NO, out, path, rack, RED, STEEL, texts, turn, while_, WHITE, yaw} from "./kit.js";

export default async function (w) {
  const {at, from, till} = await cues("pitch"), brand = await mark();
  const T = texts(w, [
    ["480", "b", 300, "480 trillion"], ["tokens", "m", 130, "tokens a month, at Google"], ["may25", "m", 130, "May 2025"], ["may26", "m", 130, "May 2026"], ["trillion", "b", 300, "trillion"],
    ["open", "b", 260, "open models"], ["share", "m", 110, "of all tokens on OpenRouter"], ["dec25", "m", 130, "December 2025"], ["nov26", "m", 130, "November 2026"],
    ["1560", "b", 420, "1,560 GB"], ["kimi", "m", 130, "Kimi K3.1 Pro, an open model"], ["96", "b", 300, "96 GB"], ["rtx", "m", 130, "a large graphics card"],
    ["31s", "b", 300, "31 services"], ["11d", "b", 300, "11 did not match"], ["iclr", "m", 110, "Gao, Liang, Guestrin, ICLR 2025"],
    ["ask", "m", 200, "Why is the sky blue?"], ["ans1", "m", 200, "The sky appears blue because"], ["ans2", "m", 200, "sunlight is scattered…"],
    ["s1", "b", 200, "0.8 billion"], ["s2", "b", 200, "397 billion"], ["s3", "b", 200, "2.8 trillion"], ["par", "m", 110, "parameters"], ["speed", "b", 200, "speed"], ["soon", "m", 130, "soon"],
    ["chutes", "b", 260, "Chutes"], ["whole", "m", 130, "whole servers"], ["blin", "b", 260, "BLIN"], ["one", "m", 130, "one graphics card"],
    ["drawn", "b", 200, "drawn at random"], ["again", "b", 200, "computed again"], ["diff", "b", 200, "not the same"], ["outof", "b", 200, "out, and not paid"],
    ["97", "b", 420, "97 GB"], ["ds", "m", 130, "DeepSeek V4 Flash"], ["14c", "b", 260, "14 computers"], ["16", "m", 130, "16 GB each, no graphics card"], ["14of", "b", 200, "14 of 14 checked"], ["full", "m", 96, "The sky appears blue because sunlight is scattered in all directions by the gases"], ["full2", "m", 96, "and particles in Earth's atmosphere…"],
    ["judge", "b", 260, "Judge miners"], ["read", "b", 260, "Read a million pages"],
    ["2025", "m", 200, "2025"], ["2030", "m", 200, "2030"], ["106", "b", 260, "$106 billion"], ["255", "b", 300, "$255 billion"], ["inf", "m", 130, "AI inference, a year. Forecast: MarketsandMarkets"], ["url", "m", 260, "blin.garinio.com"],
  ]);
  const N = 320, M = 93, group = (i) => Math.floor(i * M / N), first = Array.from({length: N}, (_, i) => i === 0 || group(i) !== group(i - 1));
  const C = 84;  // the middle of the stage

  // the instants that matter
  const grow = at("grew", "grew") - .15, grown = at("grew", "times") + .1, fall = from("open") - .55, lie = fall + .75, third = at("open", "third"), most = at("open", "more"), gather = from("large") - .5, huge = gather + 1.5, here = at("large", "and"), cardIn = at("large", "graphics") - .5;
  const split = from("trust") - .5, scan = at("trust", "thirty-one") - .2, seen = at("trust", "eleven"), close = till("trust") + .2, cut = at("cut", "cut");
  const hold = at("cut", "each"), word = at("cut", "word"), comes = at("cut", "answer"), name = at("cut", "this"), small = at("sizes", "small"), medium = at("sizes", "medium"), big = at("sizes", "enormous"), pay = at("sizes", "pay"), speed = at("sizes", "soon");
  const chutes = at("chutes", "chutes"), one = at("chutes", "blin"), lineUp = at("chutes", "line"), serve = at("chutes", "together"), draw = at("check", "drawn"), again = at("check", "computed"), wrong = at("check", "if"), gone = at("check", "machine"), works = from("works") - .5, fourteen = at("works", "fourteen"), check = at("works", "check"), browser = at("works", "browser");
  const uses = from("uses") - .3, judge = at("uses", "judge"), teams = at("uses", "teams") - .3, pages = at("uses", "million"), sleeps = at("uses", "card") - .5, wake = at("uses", "sleeps"), year = from("market") - .4, money = at("market", "two") - .2, demand = at("market", "demand"), there = at("market", "machines"), sign = at("market", "blin") + 1, END = till("market") + 5.4;

  // 1. the tower: one slab for 10 trillion tokens a month. 48 in May 2025, 320 a year later. Then it falls on its side, and it is a row
  const arrive = (i) => i < 48 ? .1 + i * .012 : mix(grow, grown, Math.pow((i - 48) / (N - 48), .8)) - .55;
  const count = (t) => { let n = 0; for (let i = 48; i < N; i++) n += ease((t - arrive(i) - .25) / .3); return 48 + n; };
  function tower(i, t) {
    const u = (t - arrive(i)) / .62, k = out(u), y = (i + .5) * .5, a = hash(i) * 6.28 + (1 - k) * 2.2, far = (1 - k) * (i < 48 ? 14 : 70);
    const tip = t < fall ? 0 : t < lie ? ((t - fall) / (lie - fall)) ** 2.6 : 1 - .035 * Math.exp(-(t - lie) * 7) * Math.abs(Math.sin((t - lie) * 11)), phi = tip * Math.PI / 2;
    const X = Math.cos(a) * far - 4.5, Y = y + (1 - k) * (i < 48 ? 3 : 26), Z = Math.sin(a) * far, c = Math.cos(phi), s = Math.sin(phi);
    const q = mul(axis(0, 0, 1, Math.PI / 2 - phi), axis(1, .3, .2, (1 - k) * 2.5));
    return {p: [4.5 + X * c + Y * s, Y * c - X * s, Z], q, h: [.2, 4.5, 4.5].map((x) => x * clamp(u * 6)), r: .06, e: dim(LEMON, i < 48 ? .9 * (1 - during(t, fall, lie)) : .5 * Math.exp(-Math.max(0, t - arrive(i) - .3) * 2.6) * clamp(u * 2)), open: .5, gone: u <= 0};
  }
  // 2. lying there, the row is the whole of what people ask. Light: the part of the open models
  const front = (t) => mix(during(t, at("open", "moving"), third + .2) * .31, .78, during(t, most - .15, most + 1.3, (u) => ease(u))) * N;
  function row(i, t) { const s = tower(i, t), f = front(t), on = clamp(f - i), bump = Math.exp(-(((i - f) / 9) ** 2)) * clamp(f / 20) * (1 - during(t, most + 1, most + 1.9)); return {...s, p: add(s.p, [0, bump * 3 + on * 1.2, 0]), h: [.2, 4.5 + on * 1.2, 4.5], e: mixes(s.e, dim(LEMON, .85 + bump * .6), on)}; }
  // 3. the model: 93 layers, one wall. What a large card can hold of it: 96 of 1,560 GB
  const fits = 93 * 96 / 1560;
  function wall(i, t) { const g = group(i), on = clamp(fits - g) * during(t, cardIn + .1 + g * .07, cardIn + .6 + g * .07, out); return {p: [C + (g - (M - 1) / 2) * 2.1, 18, -18], q: ID, h: [1, 18, 16], r: .16, e: dim(LEMON, Math.max(on * .8, .55 * Math.exp(-(((((t - huge + 3) * .62) % 1.7 - g / M - .1) / .035) ** 2)) * during(t, huge - .6, huge) * (1 - during(t, cardIn - .5, cardIn - .1)))), open: .35}; }
  // 4. thirty-one services: three layers each, closed like boxes
  const other = new Set([2, 4, 9, 11, 14, 17, 20, 21, 25, 28, 30]), line = (t) => mix(C - 92, C + 92, during(t, scan, seen + .9, (u) => clamp(u)));
  function boxes(i, t) { const g = group(i), b = Math.floor(g / 3), j = g % 3 - 1, x = C + (b % 8 - 3.5) * 19 + (b > 23 ? 9.5 : 0), z = 20 - Math.floor(b / 8) * 24, o = land((line(t) - x) / 184 * (seen + .9 - scan) / .7), bad = other.has(b), show = during(t, seen + .9, seen + 2.2);
    return {p: [x + j * (2.12 + o * 1.9), 6 + (j === 0 ? o * 2.2 : 0) + show * (bad ? 7 + Math.sin(t * 2.2 + b) * .5 : 0), z], q: ID, h: [1, 6, 5.5], r: .16, e: j === 0 ? mixes(NO, bad ? RED : IVORY, clamp(o) * (bad ? .9 : mix(.75, .12, show))) : NO, open: .5}; }
  // 5. all of it again in one block, and the cut. Nineteen machines, five layers each
  const mach = (g) => Math.floor(g / 5), X = (m) => C + (m - 9) * 15, half = (g) => g < 47 ? -1 : 1;
  function loaf(i, t) { const g = group(i), u = out((t - cut) / .3); return {p: [C + (g - 46) * .9 + half(g) * u * 5, 12, -10], q: axis(0, 0, 1, -half(g) * u * .05), h: [.42, 12, 11], r: .1, e: dim(LEMON, .9 * Math.exp(-Math.abs(g - 46.5) / 2.2) * during(t, cut - .04, cut + .02) * Math.exp(-Math.max(0, t - cut) * 3)), open: .2}; }
  const words = (t) => { const l = [], run = (a, b, x0, x1) => t > a && t < b && l.push([mix(x0, x1, (t - a) / (b - a)), Math.min(1, (t - a) * 5, (b - t) * 5)]);
    run(word - .1, comes + .1, -95, 245); for (let k = 0; k < 9; k++) { const a = comes + .5 + k * .8; if (a < pay) run(a, a + 1.9, -60, 232); }
    for (let k = 0, a = pay; a < one - .5 && k < 60; k++) { const f = during(a, speed - .1, speed + 1.6), d = mix(3.4, 1.05, f); run(a, a + d, -60, 232); a += mix(.9, .1, f); } for (let a = serve + .8; a < draw + .2; a += .62) run(a, a + 1.9, -60, 232); return l; };
  const glow = (x, t) => { let e = 0; for (const [p, a] of words(t)) { const d = p - x; e = Math.max(e, a * (d > 0 ? Math.exp(-d / 9) : Math.exp(d / 1.5))); } return e; };
  const seat = (i) => { const g = group(i), m = mach(g); return X(m) + (g % 5 - 2) * 2.1; };
  function line5(i, t) { const x = seat(i), e = glow(x, t); return {p: [x, 7.3 + e * .9, 0], q: ID, h: [.5, 5, 4.5], r: .1, e: dim(LEMON, e * .95), open: .7}; }
  // 7. the layers wait above, then come down on graphics cards, five on each. 8. two of them are drawn: 47 is right, 57 is not
  const Z = 58, A = 47, B = 57, card1 = (m) => m === 1 ? one - .1 : lineUp + .05 + Math.abs(m - 1) * .07;
  const drawnAt = (t) => t < wrong - .3 ? mix(0, A, out((t - draw + .55) / 1.3)) : mix(A, B, out((t - wrong + .2) / .8)), okA = again + 1.15, badB = gone - .25;
  const lifted = (g, t) => g === A ? land((t - draw - .75) / .7) * (1 - ease((t - okA - .55) / .5)) : g === B ? land((t - wrong - .45) / .6) * (1 - ease((t - badB - .5) / .4)) : 0;
  function sky(i, t) { const x = seat(i); return {p: [x + 40, 95 + 6 * Math.sin(x * .05 + t), 20], q: axis(0, 0, 1, .3), h: [.5, 5, 4.5], r: .1, e: NO, open: .7}; }
  function onCards(i, t) { const g = group(i), x = seat(i), e = glow(x, t), d = t > draw - .6 && t < works ? Math.exp(-(((g - drawnAt(t)) / .55) ** 2)) * (1 - during(t, badB + .2, badB + .6)) : 0, l = lifted(g, t), red = g === B ? during(t, badB - .05, badB + .05) * (1 - during(t, gone + .9, gone + 1.3)) : 0, m = mach(g), fl = m === 11 ? in_((t - gone - .1) / .7) * (1 - out((t - gone - 1.2) / .7)) : 0;
    return {p: [x, 5.3 + l * 10.5 + e * .8 - fl * 16, Z], q: ID, h: [.5, 5, 4.5], r: .1, e: mixes(dim(LEMON, Math.max(e * .95, d * .9, l * .55)), dim(RED, .8), Math.max(red, m === 11 ? during(t, gone - .1, gone + .1) * (1 - during(t, gone + .9, gone + 1.2)) : 0)), open: .7}; }
  // 9. ninety-seven gigabytes: 43 layers on fourteen computers, as they were shared on 31 December 2026
  const SHARE = [3, 4, 4, 4, 4, 3, 3, 3, 3, 3, 2, 2, 2, 3], LAYERS = SHARE.flatMap((n, k) => Array.from({length: n}, (_, j) => [k, j - (n - 1) / 2])), PX = (k) => C + (k - 6.5) * 17, run14 = [fourteen + .5, fourteen + 2.6];
  const pulse = (x, t) => { let e = 0; for (let k = 0; k < 9 && run14[0] + k * 1.15 < uses - .4; k++) { const d = mix(-40, 300, (t - run14[0] - k * 1.15) / 2.1) - (x + 30); e = Math.max(e, d > 0 ? Math.exp(-d / 11) : Math.exp(d / 2)); } return e; };
  function pcs(i, t) { const [k, o] = LAYERS[Math.floor(group(i) * 43 / M)], x = PX(k) + o * 2.3, e = pulse(x, t); return {p: [x, 9.6 + e * 1.2, 0], q: ID, h: [.55, 5.4, 4.6], r: .1, e: dim(LEMON, e * .95), open: .6}; }
  // 10. judged: the same layers are marks, and they are put in order
  const score = Array.from({length: 43}, (_, k) => .12 + .88 * hash(k, 9)), place = score.map((v, k) => score.filter((x, j) => x > v || (x === v && j < k)).length);
  function marks(i, t) { const k = Math.floor(group(i) * 43 / M), u = ease((t - judge - .25 - hash(k, 3) * .35) / .9), h = 2 + 17 * score[k], x = C + (mix(k, place[k], u) - 21) * 4, top = Math.exp(-((((t - judge - .2) * 62 - k) / 2) ** 2)) + (place[k] < 3 ? during(t, judge + 1.1, judge + 1.5) : 0); return {p: [x, h, Math.sin(Math.PI * u) * 14 * (place[k] > k ? 1 : -1)], q: ID, h: [1.45, h, 1.9], r: .22, e: dim(LEMON, Math.min(1, top) * .9), open: .8}; }
  // the gate that reads: pages go through it
  function gate(i, t) { const k = Math.floor(group(i) * 43 / M), e = .55 + .45 * Math.sin(t * 16 - k * .9); return {p: [C + (k - 21) * 1.25, 12, 0], q: ID, h: [.34, 12, 9], r: .1, e: dim(LEMON, t > pages - .5 ? Math.max(0, e) ** 3 * .9 : 0), open: .6}; }
  // one computer, where a card sleeps. Then the market: a town of slabs, and the town is the logo
  const PC = [C, 0, 0];
  function inCard(i, t) { const k = Math.floor(group(i) * 43 / M); return {p: [C + 1 + (k - 21) * .16, 13, 1], q: ID, h: [.05, 1.2, .2], r: .02, e: NO, open: .3}; }
  const GX = 64, GZ = 44, TOWN = GX * GZ, LX = 232 / 1092, OZ = 10;
  const bill = (c) => 106.15 * (254.98 / 106.15) ** (c / (GX - 1)), town = Array.from({length: TOWN}, (_, n) => { const c = Math.floor(n / GZ), r = n % GZ, back = r / (GZ - 1), h = bill(c) * .25 * mix(.16 + .6 * hash(n, 4), 1, back ** 3); return {c, x: C + (c - (GX - 1) / 2) * 7.4 + (hash(n, 1) - .5) * 1.6, z: 120 - r * 7.2 + (hash(n, 2) - .5) * 1.6, h, hx: 1.6 + hash(n, 5) * 1.5, hz: 1.6 + hash(n, 6) * 1.5, s: brand[Math.floor(n * brand.length / TOWN)], first: n === 0 || Math.floor(n * brand.length / TOWN) !== Math.floor((n - 1) * brand.length / TOWN)}; });
  const order = town.map((b, n) => n).sort((a, b) => town[a].x - town[b].x); order.forEach((n, k) => { const m = Math.floor(k * brand.length / TOWN); town[n].s = brand[m]; town[n].first = k === 0 || m !== Math.floor((k - 1) * brand.length / TOWN); });
  const SKIN = [.011, .014, .021], YELLOW = [1, .69, .04];
  function market(t) {
    if (t < year) return; const sweep = mix(-.1, 1.15, (t - year) / (money + 1.1 - year));
    for (let n = 0; n < TOWN; n++) {
      const b = town[n], f = b.c / GX, near = Math.hypot(b.x - C, b.z - 4) < 15, u = land((sweep - f * .8 - hash(n, 7) * .12) * 2.2); if (u <= 0) continue;
      const wave = Math.exp(-((((t - demand) * 1.5 - f * 1.2 - .05) / .12) ** 2)) + Math.exp(-((((t - there) * 1.5 - (1 - f) * 1.2 - .05) / .12) ** 2)), lit = Math.max(hash(n, 8 + Math.floor(t * 1.6 + hash(n) * 4)) > .965 ? .5 : 0, Math.min(1, wave) * (.35 + .65 * hash(n, 11)));
      const g = clamp((t - sign + .35 - hash(n, 12) * .55 - Math.abs(f - .5) * .3) / 1.25), k = ease(g); if (g >= 1 && !b.first) continue; if (near && k <= 0 && t < year + .9) continue;
      const h = b.h * u * (1 + wave * .12), [sx, y0, y1, yellow] = b.s, P0 = [b.x, h, b.z], P1 = [C + (sx - 546) * LX, .55, OZ + ((y0 + y1) / 2 - 135) * LX];
      const p = k > 0 ? [mix(P0[0], P1[0], k), mix(h, .55, k) + 26 * 4 * k * (1 - k) * hash(n, 13), mix(P0[2], P1[2], k)] : P0, hh = k > 0 ? [mix(b.hx, .76 * LX, k), mix(h, .55, k), mix(b.hz, (y1 - y0) / 2 * LX, k)] : [b.hx, h, b.hz];
      w.box(p, ID, hh, k > .98 ? .02 : .12, yellow ? mixes(SKIN, YELLOW, k) : SKIN, mix(.35, .9, k), dim(LEMON, lit * (1 - k) * .9), 0, mix(.7, 1, k));
    }
  }
  const moves = [  // from one shape to the next: when slab i leaves, how long it travels, how high
    {to: row, at: () => lie, dur: 1e-3, lift: 0},
    {to: wall, at: (i) => gather + hash(group(i)) * .45, dur: 1.05, lift: 14},
    {to: boxes, at: (i) => split + hash(Math.floor(group(i) / 3), 2) * .5, dur: 1.05, lift: 10},
    {to: loaf, at: (i) => close + hash(group(i), 5) * .25, dur: .75, lift: 8},
    {to: line5, at: (i) => cut + .1 + Math.abs(mach(group(i)) - 9) * .03 + (group(i) % 5) * .012, dur: 1.0, lift: 9, f: land},
    {to: sky, at: (i) => chutes - .55 + mach(group(i)) * .02, dur: 1.1, lift: 0, f: in_},
    {to: onCards, at: (i) => serve - .1 + mach(group(i)) * .055 + (group(i) % 5) * .02, dur: .75, lift: 0, f: (u) => u < .8 ? in_(u / .8) : 1 - .03 * Math.sin((u - .8) / .2 * Math.PI)},
    {to: pcs, at: (i) => works + hash(group(i), 7) * .5, dur: 1.1, lift: 16},
    {to: marks, at: (i) => uses + Math.floor(group(i) * 43 / M) * .012, dur: .9, lift: 6},
    {to: gate, at: (i) => teams - .1 + Math.floor(group(i) * 43 / M) * .008, dur: .8, lift: 5},
    {to: inCard, at: (i) => wake - .1 + Math.floor(group(i) * 43 / M) * .008, dur: .75, lift: 5},
  ];
  function slabs(t) { for (let i = 0; i < N; i++) { const {s, k, u} = between(moves, tower, i, t); if (!s.gone && !(k >= 1 && u[1] > 1 && !first[i]) && k < moves.length - 1) w.box(s.p, s.q, s.h, s.r, GLASS, .08, s.e, 1, s.open); } }
  const cam = camera([  // t, looks at x y z, distance, turn, height, field, lens
    [0, 13, 15, 0, 62, 22, 5, 34, .5], [grow, 13, 17, 0, 66, 16, 5, 34, .5], [mix(grow, grown, .62), 24, 116, 0, 120, 10, -4, 34, .4], [grown + .15, 40, 86, 0, 292, 4, 2, 36, .2], [fall - .1, 42, 82, 0, 282, 1, 3, 36, .2],
    [lie + .1, 62, 10, 0, 140, -24, 12, 34, .4], [third + .2, 58, 10, 0, 96, -30, 12, 34, .5], [most + 1.4, 112, 12, 0, 112, -20, 14, 34, .5], [gather + .2, 96, 14, 0, 150, -10, 10, 34, .4],
    [huge, 74, 32, -10, 222, 20, 4, 36, .2], [here, 62, 32, 0, 206, 27, 4.5, 36, .2], [cardIn + .7, 10, 11, 18, 92, 24, 5, 34, .5], [split - .1, 18, 12, 14, 96, 20, 6, 34, .5],
    [split + 1.4, C, 4, -12, 170, 6, 20, 34, .3], [scan + .6, C - 10, 2, -14, 150, -8, 27, 34, .3], [seen + 1.4, C + 4, 4, -14, 158, 4, 25, 34, .3], [close + .5, C, 10, -10, 128, 16, 9, 34, .3], [cut, C, 11, -8, 104, 22, 7, 34, .3], [cut + .9, C, 6, 0, 190, 20, 16, 34, .25], [word - .3, -46, 7.5, 0, 74, -26, 12, 34, .5],
    [mix(word, comes, .5), 74, 7.5, 0, 66, -22, 11, 34, .5], [comes + .2, 249, 8, 0, 88, -18, 9, 34, .5], [name + .1, 264, 13, 0, 118, 10, 8, 34, .4], [name + 1.7, 266, 13, 0, 112, -4, 7, 34, .5], [small - .3, 120, 8, 6, 190, 20, 22, 34, .3],
    [small + .5, 2, 2, 50, 184, -20, 34, 34, .2], [big + 1, 24, 2, 46, 222, -16, 36, 34, .2], [speed + 2, 30, 2, 46, 212, -10, 37, 34, .2], [chutes + .5, -70, 15, Z, 108, 8, 5, 34, .4],
    [one + .2, -62, 14, Z, 100, 2, 4.5, 34, .4], [one + 1.5, -50, 9, Z, 72, -10, 5, 34, .5], [lineUp + .2, -20, 8, Z, 84, -24, 8, 34, .4], [serve + .5, 70, 8, Z, 180, -16, 13, 34, .25], [draw - .9, 60, 9, Z, 132, -26, 11, 34, .3],
    [draw + .7, X(9) + 1, 15, Z, 62, -12, 7, 34, .6], [again + 1.2, X(9) + 3, 15.5, Z, 56, 8, 6, 34, .6], [wrong + .7, X(11), 15, Z, 60, 12, 7, 34, .6], [gone + .5, X(11) + 1, 14, Z + 2, 66, -4, 9, 34, .6],
    [works + .9, C, 19, 0, 168, -12, 9, 34, .2], [fourteen + .8, C - 8, 14, 4, 172, 8, 15, 34, .2], [check + .6, C + 6, 8, 8, 140, 10, 15, 34, .2], [uses - .1, C, 9, 2, 150, 2, 13, 34, .2], [uses + 2, C, 12, 2, 150, 0, 10, 34, .2],
    [teams + .5, C, 13, 0, 164, 8, 13, 34, .2], [pages + 1.4, C, 13, 0, 158, -8, 15, 34, .2], [sleeps - .1, C, 13, 0, 132, -4, 12, 34, .3], [wake, C + 2, 14, 0, 66, 16, 6, 34, .6], [wake + .8, C + 1, 13, 0, 58, 20, 6, 34, .6],
    [year + .1, C, 14, 0, 92, 14, 9, 34, .4], [money + .6, C + 4, 44, -50, 585, -12, 15, 34, .1], [there, C + 2, 44, -50, 600, 5, 18, 34, .1], [sign + .1, C, 10, 0, 440, 2, 48, 34, .1], [sign + 1.5, C, 0, 16, 300, 0, 80, 34, .1], [END, C, 0, 16, 282, 0, 76, 34, .1],
  ]);
  const dayAt = (t) => t < cut ? 0 : 40 * (Math.exp(Math.min(12, (t - cut) * 4.2)) - 1);
  const many = (n, a, step, kind, d, g) => Array.from({length: n}, (_, k) => [a + k * step, kind, d, g * (1 - .5 * k / n)]);
  const sounds = [  // second, what, how long, how loud
    ...many(10, .25, .07, "glass", 0, .05), [grown, "riser", grown - grow, .2], [grown, "thud", 0, .55], [lie - .25, "whoosh", 1, .3], [lie, "thud", 0, .6], [most + .2, "whoosh", 1.2, .16], [gather + .7, "whoosh", 1.4, .26], [huge + .15, "thud", 0, .55], [cardIn, "whoosh", 1, .24], ...many(6, cardIn + .2, .08, "glass", 0, .06),
    [split + .6, "whoosh", 1.4, .24], [scan + .3, "whoosh", 1.8, .14], [seen + .05, "fail", 0, .2], [cut, "riser", 1.9, .34], [cut, "drop", 0, .85], ...many(12, hold - .3, .07, "glass", 0, .07), [word + .7, "whoosh", 1.8, .13], [name + .25, "thud", 0, .4],
    ...[small, medium, big].map((t) => [t + .15, "thud", 0, .3]), ...many(8, pay + .2, .06, "tick", 0, .1), [speed + 1, "whoosh", 1.4, .16], [chutes + .1, "thud", 0, .4], [one + .15, "glass", 0, .2], ...many(18, lineUp + .3, .07, "tick", 0, .09), ...many(14, serve + .5, .07, "glass", 0, .06),
    [draw, "whoosh", 1.2, .16], [okA, "yes", 0, .16], [badB, "fail", 0, .26], [gone + .5, "thud", 0, .4], [works + .5, "whoosh", 1.4, .22], ...many(14, fourteen - .2, .05, "glass", 0, .05), ...many(14, check + .1, .075, "tick", 0, .1), [check + 1.25, "yes", 0, .13],
    [uses + .4, "whoosh", 1, .2], [judge + .7, "whoosh", 1, .14], [teams + .2, "whoosh", 1, .18], ...many(20, pages, .14, "tick", 0, .035), [sleeps + .5, "thud", 0, .35], [wake + .4, "yes", 0, .13], [money + .2, "riser", 2.6, .17], [money + .2, "thud", 0, .5], [demand + .6, "whoosh", 1.3, .15], [there + .6, "whoosh", 1.3, .15], [sign + .5, "whoosh", 1.5, .3], [sign + 1.2, "drop", 0, .5],
  ];
  return {seconds: END, sounds, scene(t) {
    const c = cam(t); slabs(t); const night = IVORY, q0 = ID;
    // 1
    const n = count(t) * 10, a1 = 1 - during(t, fall - .25, fall + .15), top = Math.max(24, count(t) * .5), face = yaw(.12);
    if (t < fall + .3) {
      const late = during(t, grow, grow + .5), big = during(t, grow + .2, grown); T.say("may25", [9.6, 20.8, 4], face, 2.1, dim(night, .75), out((t - .45) / .6) * a1, 0, -1, mix(-.1, 1.1, out((t - .45) / .8))); T.say("480", [9.5, 15.8, 4], face, 4.6, night, out((t - .2) / .5) * a1, 0, -1, mix(-.1, 1.1, out((t - .2) / .8))); T.say("tokens", [9.6, 12.6, 4], face, 2.1, dim(night, .75), out((t - .6) / .6) * a1, 0, -1, mix(-.1, 1.1, out((t - .6) / .9)));
      if (late > 0) { const em = mix(4.6, 30, big), wide = T.number(Math.round(n).toLocaleString("en-US"), [9, top - em * .98, 4.6], face, em, LEMON.map((x) => x * .55), late * a1); T.say("trillion", [9, top - em * 1.75, 4.6], face, em * .72, night, late * a1); T.say("may26", [9.4, top - em * 2.4, 4.6], face, em * .38, dim(night, .75), during(t, grown - .5, grown) * a1); }
    }
    // 2
    const a2 = while_(t, lie + .15, gather - .15, .5, .4); if (a2 > 0) { const f = front(t), x = 4.5 + f * .5, p = f / N * 100; T.number(Math.round(p) + "%", [x - 1, 12.5, 2], yaw(-.3), 12, LEMON.map((v) => v * .55), a2 * clamp(f / 8), 1);
      T.say("open", [x + 1, 17.2, 2], yaw(-.3), 4.6, night, a2 * clamp(f / 8)); T.say("share", [x + 1.2, 13.6, 2], yaw(-.3), 2.5, dim(night, .75), a2 * clamp(f / 8)); const d = during(t, most - .1, most + .3); T.say("dec25", [x + 1.2, 22.4, 2], yaw(-.3), 2.3, dim(night, .6), a2 * clamp(f / 8) * (1 - d)); T.say("nov26", [x + 1.2, 22.4, 2], yaw(-.3), 2.3, dim(night, .6), a2 * d); }
    // 3
    const a3 = while_(t, huge - .2, split + .1, .6, .3); if (a3 > 0) { T.say("1560", [C - 20, 56, -2], yaw(.35), 34, night, a3, .5, -1, mix(-.1, 1.1, out((t - huge + .2) / 1))); T.say("kimi", [C - 20, 41, -2], yaw(.35), 9, dim(night, .7), a3, .5, -1, mix(-.1, 1.1, out((t - huge) / 1))); }
    if (t > cardIn - .6 && t < split + .8) { const u = out((t - cardIn + .5) / .9), v = in_((t - split) / .7); card(w, [mix(-40, -4, u) - v * 60, 0, mix(70, 24, u) + v * 20], yaw(mix(1.6, .42, u)), 8.2, {on: during(t, cardIn, cardIn + .5), spin: t * 9}); }
    const a4 = while_(t, cardIn + .35, split - .05, .5, .3); if (a4 > 0) { T.say("96", [15, 14.5, 26], yaw(.4), 8, LEMON.map((v) => v * .55), a4); T.say("rtx", [15.2, 11, 26], yaw(.4), 2.9, night, a4); }
    // 4
    const a5 = while_(t, split + .9, close, .5, .3), b5 = during(t, seen - .1, seen + .3); if (a5 > 0) { const y5 = mix(20, 23.6, ease((t - seen + .5) / 1)); T.say("31s", [C, y5, -66], q0, 15, night, a5 * (1 - b5), .5); T.say("11d", [C, y5, -66], q0, 15, [2.6, .35, .25], a5 * b5, .5, -1, mix(-.1, 1.1, out((t - seen + .1) / .8))); T.say("iclr", [C, y5 - 5.2, -66], q0, 4.2, dim(night, .55), a5 * b5, .5); }
    for (let b = 0; b < 31; b++) for (let k = 0; k < 3; k++) { const a = split + 1.5 + hash(b, k) * 1.1 + k * 1.3, u = (t - a) / 1.5; if (u > 0 && u < 1 && a < scan - .3) { const x = C + (b % 8 - 3.5) * 19 + (b > 23 ? 9.5 : 0), z = 20 - Math.floor(b / 8) * 24; w.box([x + 2 * Math.sin(u * 3 + b), 12 + 7 * out(u), z], yaw(.3 * Math.sin(u * 2 + b)), [2.6 * (1 - u * u), .7 * (1 - u * u), .1], .09, IVORY.map((v) => v * .6), .5, IVORY.map((v) => v * (1 - u) * .8), 0, 1); } }
    if (t > scan && t < seen + 1) w.box([line(t), .3, -16], q0, [.25, .25, 52], .2, GLASS, .3, IVORY.map((v) => v * 3), 0, 1);
    // 5
    if (t > cut - .5 && t < cut + .5) { const y = mix(90, 14, in_((t - cut + .5) / .5)) ; w.box([C + .45, y + (t > cut ? (t - cut) * 30 : 0), -10], q0, [.1, 24, 16], .08, GLASS, .3, dim(LEMON, 2.4 * (1 - during(t, cut + .05, cut + .4))), 0, 1); }
    if (t > cut) for (let m = 0; m < 19; m++) { const u = out((t - hold + .5 - Math.abs(m - 9) * .035) / .7), e = glow(X(m), t); const dn = ease((t - chutes + .4 - m * .02) / .6); if (u > 0 && dn < 1) computer(w, [X(m), -2.6 + 2.6 * (u - dn), 0], q0, m === 18 ? 4.4 : 6.1, {on: .25 + e}); }
    const a6 = while_(t, hold + .9, word + .5, .5, .5); if (a6 > 0) { const x = mix(-150, -108, out((t - hold - .9) / .9)) + 46 * in_((t - word + .1) / .6); T.say("ask", [x, 7.5, 5], q0, 6.4, INK, a6, .5); }
    const a7 = while_(t, comes, small - .2, .3, .5); if (a7 > 0) { const k = (t - comes) / 1.5; T.say("ans1", [236, 11.5, 4], q0, 5.2, INK, a7, 0, -1, clamp(k * 1.15, 0, 1.1)); T.say("ans2", [236, 5.2, 4], q0, 5.2, INK, a7, 0, -1, clamp(k * 1.15 - 1, 0, 1.1)); }
    const a7b = while_(t, name + .2, small - .3, .5, .4); if (a7b > 0) T.say("blin", [262, 21, -16], q0, 22, INK, a7b, .5, -1, mix(-.1, 1.1, out((t - name - .2) / .7)));
    // 6
    const rows = [[1, 84, small], [5, 42, medium]], left = X(0) - 6.1;
    rows.forEach(([n, z, a], r) => { const u = out((t - a + .15) / .7) * (1 - ease((t - chutes + .2) / .6)); if (u > 0) for (let m = 0; m < n; m++) { const v = out((t - a + .15 - m * .05) / .6) * u; computer(w, [X(m), -2.6 + 2.6 * v, z], q0, 6.1, {on: 1}); for (let j = 0; j < (r ? 5 : 3); j++) { const h = land((t - a - m * .05 - j * .04) / .8) * u; if (h > 0) w.box([X(m) + (j - (r ? 2 : 1)) * 2.1, 2.2 + 5 * h, z], q0, [.5, 5 * h, 4.5], .1, GLASS, .08, dim(LEMON, .9 * glow(X(m) + j * 2 + 60 * (r + 1), t)), 1, .7); } } });
    [["s1", 84, small, 1], ["s2", 42, medium, 6], ["s3", 0, big, 12]].forEach(([k, z, a, coins]) => { const v = while_(t, a, chutes - .3, .5, .4); if (v <= 0) return; const wide = T.say(k, [left, .15, z + 15], FLAT, 8, INK, v, 0, -1, mix(-.1, 1.1, out((t - a) / .7))); T.say("par", [left + wide + 2, .15, z + 15], FLAT, 4, MUTED, v, 0);
      for (let c = 0; c < coins; c++) { const u = out((t - pay - c * .05) / .5); if (u > 0 && v > .01) w.box([left - 9, .5 + c * 1.1 + (1 - u) * 26, z], yaw(.3 + hash(c) * .4), [3, .5, 3].map((x) => x * Math.min(1, v * 3)), .22, [1, .68, .045], .3, NO, 0, 1); } });
    const sv = while_(t, speed - .2, chutes - .3, .5, .4); if (sv > 0) { const u = during(t, speed + .1, speed + 1.6); w.box([44, .5, 84], q0, [34 * sv, .5, 1], .4, [.7, .71, .69], .5, NO); w.box([10 + 34 * u * sv, .55, 84], q0, [34 * u * sv, .56, 1.04], .4, [1, .68, .045], .35, NO); w.box([10 + 68 * u, 1.6, 84], q0, [2.2, 1.6, 3.6], .5, GLASS, .1, NO, 1); const wide = T.say("speed", [10, .15, 99], FLAT, 8, INK, sv); T.say("soon", [12 + wide, .15, 99], FLAT, 4, MUTED, sv); }
    // 7
    const rk = out((t - chutes + .25) / .9) * (1 - ease((t - works) / .8)); if (rk > 0) { rack(w, [-92, -26 + 26 * rk, Z], yaw(.2), 5, t); const a = rk * (1 - during(t, lineUp + .3, lineUp + .8)); T.say("chutes", [-92, 33, Z], q0, 6, INK, a, .5); T.say("whole", [-92, 28.6, Z], q0, 3.4, MUTED, a, .5); }
    for (let m = 0; m < 19; m++) { const a = card1(m), u = (t - a) / (m === 1 ? .8 : .5), leave = ease((t - works - hash(m) * .4) / .7), fell = m === 11 ? in_((t - gone - .1) / .7) : 0, back = m === 11 ? out((t - gone - 1.15) / .7) : 0; if (u <= 0 || leave >= 1) continue;
      const h = m === 1 ? -8 * (1 - out(u)) : 30 * (1 - in_(u)) + (u > 1 ? Math.abs(Math.sin((u - 1) * 4)) * Math.exp(-(u - 1) * 4) * 1.2 : 0), at1 = [X(m), h - leave * 9 - fell * 4, Z + 7 + fell * 16], big = m === 1 ? 1 : 1;
      if (fell < 1) card(w, at1, mul(yaw(m === 1 ? mix(-.5, 0, during(t, one, lineUp)) : 0), axis(1, 0, 0, fell * 1.5)), 4.6 * big, {on: m === 11 && t > gone - .2 ? 0 : 1, spin: t * 10 + m, fine: 1}); if (back > 0) card(w, [X(m), 30 * (1 - back) - leave * 9, Z + 7], q0, 4.6, {on: 1, spin: t * 10}); }
    const ca = while_(t, one - .05, lineUp + .1, .5, .4); T.say("blin", [X(1), 14.6, Z + 7], q0, 6, INK, ca, .5); T.say("one", [X(1), 10.2, Z + 7], q0, 3.4, MUTED, ca, .5);
    const all = while_(t, serve + 1, draw - 1.3, .5, .6); if (all > 0) T.say("1560", [66, 33, Z], yaw(-.2), 17, INK, all, .5, -1, mix(-.1, 1.1, out((t - serve - 1) / .9)));
    // 8. the same layer, computed again by another: slice after slice. The same numbers: the two are one. Not the same: out
    for (const [g, a, end, bad] of [[A, again - .1, okA, 0], [B, wrong + .5, badB, 1]]) { const u = (t - a) / 1, l = lifted(g, t), x = X(mach(g)) + (g % 5 - 2) * 2.1, k = ease((t - end + .35) / .35), fade = bad ? 1 - during(t, gone + .2, gone + .5) : 1 - during(t, end, end + .12); if (u > 0 && fade > .01 && t < works) for (let n = 0; n < 20; n++) { const v = out((u - n * .036) / .25); if (v > 0) w.box([x + mix(9, bad ? 2.4 : 0, k) + (1 - v) * 8, .6 + n * .5 + l * 10.5, Z], q0, [(bad ? .3 : .5) * fade, .235, 4.5 * v], .07, GLASS, .1, bad ? dim(RED, .35 + .65 * k) : dim(LEMON, .25 + .6 * k + .5 * (1 - v)), 1, 1); } }
    const say8 = (key, a, b, x, colour = INK) => { const v = while_(t, a, b, .4, .3); T.say(key, [x, 26, Z], q0, 4.2, colour, v, .5, -1, mix(-.1, 1.1, out((t - a) / .5))); };
    say8("drawn", draw - .1, again - .45, X(9)); say8("again", again - .12, wrong - .1, X(9)); say8("diff", badB - .3, gone + .2, X(11), [1.3, .04, .02]); say8("outof", gone + .3, works + .1, X(11));
    // 9
    const w9 = while_(t, works - .1, uses + .3, .6, .6); if (w9 > 0) { for (let k = 0; k < 14; k++) { const u = out((t - works - .2 - k * .05) / .7) * (1 - ease((t - uses - k * .03) / .6)), ok = during(t, check + k * .075, check + .2 + k * .075); if (u > 0) { computer(w, [PX(k), -10 + 10 * u, 0], q0, 6.9, {high: 4.4, deep: 6, on: .25 + ok * .9 + pulse(PX(k), t)}); if (ok > 0) { const p = [PX(k), 6.2, 6.15]; w.box([p[0] - .62, p[1] - .28, p[2]], axis(0, 0, 1, -.78), [.62 * ok, .2, .1], .08, INK, .5, NO); w.box([p[0] + .5, p[1] + .18, p[2]], axis(0, 0, 1, .78), [1.25 * ok, .2, .1], .08, INK, .5, NO); } } } }
    const t9 = while_(t, works + .5, run14[0] + .5, .5, .4); T.say("97", [C, 31, -14], q0, 27, INK, t9, .5, -1, mix(-.1, 1.1, out((t - works - .5) / .9))); T.say("ds", [C, 24.5, -14], q0, 5, MUTED, t9, .5);
    const t9b = while_(t, fourteen - .1, check - .2, .4, .4); T.say("14c", [C - 58, .15, 23], FLAT, 11, INK, t9b); T.say("16", [C - 57.4, .15, 31], FLAT, 5.6, MUTED, t9b); const ba = while_(t, run14[0] + .7, uses - .1, .4, .4); T.say("full", [C, 28, -14], q0, 4.1, INK, ba, .5, -1, mix(-.05, 1.05, clamp((t - run14[0] - .7) / 1.6))); T.say("full2", [C, 22.6, -14], q0, 4.1, INK, ba, .5, -1, mix(-.05, 1.05, clamp((t - run14[0] - 2.3) / .8)));
    // 10
    const title = (key, a, b, y, z, em = 15) => { const v = while_(t, a, b, .5, .35); T.say(key, [C, y, z], q0, em, INK, v, .5, -1, mix(-.1, 1.1, out((t - a) / .7))); };
    title("judge", judge - .2, teams - .1, 42.5, -16); title("read", at("uses", "pages") - .3, sleeps, 38, -22);
    if (t > teams - .4 && t < wake + .6) for (let n = 0; n < 520; n++) { const up = out((t - teams + .3 - hash(n, 1) * .3) / .6), go = pages - .5 + n * (wake - pages - .1) / 520, u = clamp((t - go) / .95), col = n % 13, row = 39 - Math.floor(n / 13), c2 = n % 8, r2 = Math.floor(n / 8), dn = ease((t - wake - .1 - hash(n, 2) * .2) / .5);
      const A0 = [C - 64 - (col % 4) * 9.5 - (col > 7 ? 3 : 0), .1 + row * .42 - 20 * (1 - up), -12 + Math.floor(col / 4) * 11], B0 = [C + 62 + (c2 % 4) * 9.5, .1 + r2 * .42 - 32 * dn, -6 + Math.floor(c2 / 4) * 12], M0 = [C, 12, 0], e = ease(u), p = e < .5 ? mixes(A0, M0, e * 2) : mixes(M0, B0, e * 2 - 1); p[1] += 15 * Math.sin(Math.PI * e) * (e < .5 ? 1 : .8) * Math.abs(Math.cos(Math.PI * e)) ** .6;
      const q = mul(yaw((1 - e) * (hash(n, 3) - .5) * .5), axis(0, 0, 1, -Math.sin(2 * Math.PI * e) * .5)); if (p[1] < -2) continue; w.box(p, q, [3.1, .17, 4.1], .05, [.93, .93, .91], .7, NO, 0, 1); if (e > .5) w.box(add(p, turn(q, [-.4, .2, -1.2 + hash(n, 4) * 2.4])), q, [2, .05, .34], .03, [1, .68, .045], .5, NO, 0, 1); }
    const pc = out((t - sleeps) / .8) * (1 - ease((t - year - .6) / .8)); if (pc > 0) { const y = -34 + 34 * pc, on = during(t, wake + .1, wake + .6), put = (x, yy, z, h, c, rough = .5, e = NO, kind = 0) => w.box([C + x, yy + y, z], q0, h, Math.min(.35, ...h), c, rough, e, kind, 1);
      put(0, 15, -7.5, [11, 15, .5], STEEL); put(0, 30.2, 0, [11.5, .6, 8], [.2, .21, .225]); put(0, .6, 0, [11.5, .6, 8], [.2, .21, .225]); put(-11, 15, 0, [.5, 15, 8], [.2, .21, .225]); put(11, 15, 0, [.5, 15, 8], [.2, .21, .225]); put(-1, 17, -6.7, [8.6, 11, .3], [.03, .035, .045], .5); put(-3, 23, -6, [2.2, 2.2, .6], GREY, .4, NO, 2); for (let k = 0; k < 4; k++) put(1.6 + k * .9, 23, -5.6, [.2, 3.4, .9], [.05, .055, .065], .4, dim(LEMON, on * .25)); put(0, 3.6, -2, [10, 2.4, 5], [.03, .033, .04], .5); put(11.45, 24, 0, [.12, .5, .5], GLASS, .3, dim(LEMON, on)); put(0, 29.3, 6.8, [9.5, .12, .12], GLASS, .3, dim(LEMON, on * .8));
      card(w, [C - .6, 8.2 + y, 0], q0, 6.6, {on, spin: 14 * Math.max(0, t - wake) ** 1.4}); }
    // 11
    market(t); const m0 = while_(t, year + .5, sign - .5, .5, .35), m1 = while_(t, money, sign - .5, .5, .35);
    T.say("106", [C - 236, 74, -192], q0, 26, INK, m0); T.say("2025", [C - 235, 57, -192], q0, 14, MUTED, m0); T.say("255", [C + 250, 156, -192], q0, 50, INK, m1, 1, -1, mix(-.1, 1.1, out((t - money) / .8))); T.say("2030", [C + 248, 135, -192], q0, 20, MUTED, m1, 1); T.say("inf", [C - 190, .15, 142], FLAT, 11, MUTED, m1);
    T.say("url", [C, .15, OZ + 53], FLAT, 11, INK, out((t - sign - 1.6) / .8), .5, -1, mix(-.1, 1.1, out((t - sign - 1.6) / .9)));
    const sparks = t >= word - .1 ? words(t).map(([x, a]) => [x, 8, t > one ? Z : 0, a * .9]) : t < fall ? [[0, top + 2, 0, during(t, grow, grow + .5) * (1 - during(t, grown, fall)) * 1.2]] : [];
    const R = dayAt(t), d = during(t, cut + .35, cut + 1.1);
    return {...c, back: mixes([.0035, .0045, .007], [2.3, 2.38, 2.14], d), day: [C, -10, R, 1 + R * .25], sparks, time: t, lit: 1, bloom: mix(.12, .015, d), corners: mix(.5, .12, d), black: 1 - during(t, 0, .5)};
  }};
}
