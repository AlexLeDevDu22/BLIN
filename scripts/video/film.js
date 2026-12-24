"use strict";
// The film: every scene, its words, its camera, and what the music underlines. 120 beats a minute: a beat is 0.5 s, a bar
// 2 s, and every scene starts on a bar. FOOTAGE, REGION, STEPS and RACE come from build.py. Every figure shown is
// measured, or says on screen that it is simulated, or a test.

const SCENES = [], N = 24;
const scene = (id, d, enter, build) => SCENES.push({id, d, enter, build});
const CENTER = {x: 0, w: W, align: "center"};
const all = (list, t) => list.forEach((x) => x.draw(t));
const line = (i, u = 46, n = N) => (i - (n - 1) / 2) * u;
const MUTED = "#9DAEC4", PASS = "#5DD39E", FAIL = "#FF6363";
const NAMES = {"512 GB workstation": "workstation", "96 GB graphics card": "card", "128 GB mini PC": "mini-pc"}, COLOURS = Object.keys(C).slice(0, 6);
const round = (n) => n < 1e6 ? (+n.toPrecision(2)).toLocaleString("en") : n < 1e9 ? `${+(n / 1e6).toPrecision(2)} million` : `${+(n / 1e9).toPrecision(2)} billion`;

const title = (el, text, at, out, o = {}) => new Words(el, text, {x: 110, y: 70, w: 1700, size: 82, at, out, step: 0.045, dur: 0.5, ...o});
const sub = (el, text, at, out, o = {}) => new Words(el, text, {x: 113, y: 172, w: 1720, size: 38, body: true, at, out, step: 0.018, dur: 0.35, color: MUTED, ...o});
// a box of HTML that slides in at `at`
function box(el, html, at, out, style = {}, from = [0, 40]) {
  const e = add(el, "div", "", html, {position: "absolute", ...style}), base = style.transform || "";
  return {el: e, draw(t) { const k = seg(t, at, 0.6), o = seg(t, out, 0.3, E.in); e.style.opacity = t < at ? 0 : clamp(k * 1.4) * (1 - o); e.style.transform = `${base} translate(${from[0] * (1 - k)}px, ${from[1] * (1 - k)}px)`; }};
}
const note = (el, text, at, out) => box(el, text, at, out, {left: 113, bottom: 44, font: "400 25px/1.3 var(--body)", color: MUTED, width: 1700}, [0, 12]);
const flow = (from, to, t, {every = 0.5, dur = 1, n = 60, start = 0, stop = 1e9, y = 0, z = 0, c = WHITE, size = 190} = {}) => {
  const out = [];
  for (let s = 0; s < n; s++) { const st = start + s * every, q = (t - st) / dur; if (st < stop && q > 0 && q < 1) out.push({x: lerp(from, to, q), y, z, c, size, tail: 260, a: Math.min(1, q * 8, (1 - q) * 8)}); }
  return out;
};
function canvas(el) { const c = add(el, "canvas"); c.width = W; c.height = H; return c.getContext("2d"); }
function dot(g, x, y, d, c, a = 1) { g.globalAlpha = a; g.drawImage(glow(c), x - d / 2, y - d / 2, d, d); g.globalAlpha = 1; }

// behind figures: the same glass, far away, with words going through
function backdrop(el, tint = "#5C7196") {
  const g = new Glass(el); g.el.style.opacity = 0.34;
  return (t) => { const sp = flow(-2100, 2100, t, {every: 0.5, dur: 2.4, start: -2.4}), pl = [...Array(34).keys()].map((i) => ({x: line(i, 110, 34), h: 760, w: 460, th: 10, c: rgb(tint), a: 0.13})); pl.forEach((p) => p.lit = near(p, sp, 110) * 0.4); g.draw({yaw: 0.95 - t * 0.018, pitch: 0.1, dist: 2500 - t * 18, cy: 640}, pl, sp); };
}

// ---------------------------------------------------------------- 1. the problem: flying through a giant model
scene("hook", 10, "cut", (el, cue) => {
  const g = new Glass(el), say = [
    new Words(el, "2.78 trillion parameters.", {...CENTER, y: 440, size: 170, at: 0.05, out: 1.75, step: 0.05, dur: 0.35, kind: "slam"}),
    new Words(el, "1,560 GB of memory.", {...CENTER, y: 440, size: 190, at: 2, out: 3.75, step: 0.05, dur: 0.35, kind: "slam"}),
    new Words(el, "The largest open AI fits in no machine.", {...CENTER, y: 720, size: 100, at: 4, out: 5.75, step: 0.04, dur: 0.35}),
    new Words(el, "So we split it.", {...CENTER, y: 420, size: 230, at: 6, out: 9.5, step: 0.09, dur: 0.4, kind: "slam"})];
  const kinds = ["workstation", "card", "server", "mini-pc"], icons = kinds.map((n) => new Icon(el, n, 0, 0, 260, 0.8)), names = COLOURS;
  [0.05, 2, 6].forEach((t, i) => cue(t, "hit", [0.8, 0.8, 1][i])); [4, 4.25, 4.5, 4.75].forEach((t) => cue(t, "tick")); cue(4.6, "riser", 1.4); cue(9.3, "whoosh");
  return (t) => {
    all(say, t);
    icons.forEach((ic, j) => ic.draw({drawn: seg(t, 4 + j * 0.25, 0.35, E.io), a: t > 4 + j * 0.25 ? 1 - seg(t, 5.7, 0.25, E.in) : 0, x: 420 + j * 360, y: 480}));
    const burst = seg(t, 6, 3.4, E.soft), plates = [], sparks = [];
    for (let i = 0; i < 60; i++) {
      const n1 = noise(i) - 0.5, n2 = noise(i + 70) - 0.5, n3 = noise(i + 140) - 0.5, c = mix(rgb("#7F95B5"), rgb(C[names[i % 6]]), seg(t, 6, 0.5));
      plates.push({x: line(i, 90, 60) + n1 * 1500 * burst, y: n2 * 2100 * burst, z: n3 * 2600 * burst, h: 720 - 330 * burst, w: 560 - 260 * burst, th: 10, c, a: seg(t, i * 0.004, 0.3) * (t > 4 && t < 6 ? lerp(1, 0.16, seg(t, 3.8, 0.4)) : 0.85), lit: 0.75 * Math.exp(-Math.max(0, t - 6) * 2) * (t > 6 ? 1 : 0)});
    }
    if (t < 6) sparks.push(...flow(-2900, 2900, t, {every: 0.25, dur: 1.3, start: -1.3, size: 260}));
    plates.forEach((p) => p.lit = Math.max(p.lit, near(p, sparks, 120)));
    g.el.style.opacity = t < 4 ? 0.5 : t < 6 ? 0.8 : 0.72;
    g.draw({yaw: keys([[0, 1.32], [2, 1.05], [4, 0.6], [6, 0.52], [10, 0.86]], t), pitch: keys([[0, 0.02], [4, 0.2], [10, 0.1]], t), dist: keys([[0, 900], [2, 1700], [4, 3600], [6, 3000], [9.2, 2300], [10, 900, E.in]], t), x: keys([[0, -1500], [2, -300], [4, 0], [10, 0]], t), cy: 540}, plates, sparks);
  };
});

// ---------------------------------------------------------------- 2. the name
scene("title", 6, "flash", (el, cue) => {
  const g = new Glass(el), say = [
    new Words(el, "B L I N", {...CENTER, y: 230, size: 440, at: 0, step: 0.05, dur: 0.4, kind: "slam"}),
    new Words(el, "The largest open AIs on Earth,", {...CENTER, y: 700, size: 78, at: 0.75, step: 0.05}),
    new Words(el, "run by thousands of machines.", {...CENTER, y: 790, size: 78, at: 1.25, step: 0.05})];
  const pill = add(el, "div", "pill", "Bittensor testnet, subnet 733", {left: W / 2, top: 930}), names = COLOURS;
  cue(0, "drop"); cue(3, "hit", 0.5);
  return (t) => {
    all(say, t);
    const k = seg(t, 3, 0.5); pill.style.opacity = k; pill.style.transform = `translateX(-50%) scale(${lerp(1.5, 1, k)})`;
    const sparks = flow(-1900, 1900, t, {every: 0.25, dur: 1.6, start: -1.6}), plates = [...Array(36).keys()].map((i) => ({x: line(i, 88, 36), h: 620, w: 420, th: 10, c: rgb(C[names[(i / 6 | 0) % 6]]), a: 0.42}));
    plates.forEach((p) => p.lit = near(p, sparks, 110) * 0.7);
    g.el.style.opacity = 0.5; g.draw({yaw: 0.62 + t * 0.05, pitch: 0.1, dist: 2300 - t * 90, cy: 500}, plates, sparks, {floor: -330});
  };
});

// ---------------------------------------------------------------- 3. one word through a giant, followed by the camera
scene("pipeline", 18, "zoom", (el, cue) => {
  const g = new Glass(el), P = [["Paris", 24], ["Berlin", 23], ["Madrid", 23], ["Milan", 23]], M = 93, gap = 190, U = 12.5, tint = COLOURS.slice(0, 4);
  const from = P.map((_, k) => P.slice(0, k).reduce((s, p) => s + p[1], 0)), gi = (i) => from.findLastIndex((f) => i >= f), x = (i) => (i - 46) * U + (gi(i) - 1.5) * gap;
  const gates = [x(0) - 170, x(M - 1) + 170], joints = [1, 2, 3].map((k) => (x(from[k] - 1) + x(from[k])) / 2);
  const say = [
    title(el, "One giant, four machines.", 0.2, 5.6), sub(el, "Kimi K3.1 Pro has 93 layers. Each machine loads only its own, and computes in turn.", 0.7, 5.6),
    title(el, "What travels is tiny.", 6, 9.6), sub(el, "The weights and the memory of the conversation never leave a machine.", 6.4, 9.6),
    title(el, "From machine to machine, straight.", 10, 13.6), sub(el, "Encrypted. The validator sends the words, gets the answer, and can recompute any part.", 10.4, 13.6),
    title(el, "Then speculation: several words per trip.", 14, 17.8), sub(el, "The last machine guesses the next words with a draft layer. The line checks them in one pass.", 14.4, 17.8)];
  const card = (label, value, more, at, out, left) => box(el, `<small>${label}</small><b>${value}</b><span>${more}</span>`, at, out, {left, top: 806, width: 520}, [0, 50]);
  const cards = [card("a word, inside the model", "7,168 numbers", "each layer changes them", 6.5, 9.6, 113), card("on the wire, for each word", "15 to 67 KB", "8 bits, one scale per 32 values", 7, 9.6, 700), card("read, for each word", "135 of 1,560 GB", "a few experts wake in each layer", 7.5, 9.6, 1287),
    card("direct links", "×1.7 to ×2.2", "tokens per second, against a relay (simulated)", 10.5, 13.6, 113), card("a link kept warm", "88 → 43 ms", "to deliver a word, 40 ms away", 11, 13.6, 700), card("a silent machine", "Left in 5 s", "the answer moves to another line", 11.5, 13.6, 1287)];
  cards.forEach((c) => c.el.className = "card");
  const labels = P.map(([city, k]) => add(el, "div", "label", `${city}<small>${k} layers</small>`)), icons = P.map((_, k) => new Icon(el, "workstation", 0, 0, 96, 1, C[tint[k]]));
  const foot = note(el, "An example: four 512 GB workstations. Sizes read in the published file. Kimi has no draft layer; DeepSeek V4 and GLM 5.3 have one.", 1.5, 5.6);
  const drafts = ["The", " sky", " is", " blue"].map((w, i) => box(el, w.trim(), 14.75 + i * 0.25, 17.8, {left: 600 + i * 190, top: 850, padding: "16px 34px", borderRadius: "14px", border: `2px solid ${i ? PASS : C.ivory}`, color: i ? PASS : C.ivory, font: "700 54px/1.1 var(--sign)"}, [120, 0]));
  const legend = box(el, "white: computed &nbsp; <b style='color:#5DD39E'>green: guessed, then checked in the same trip</b>", 15.75, 17.8, {left: 0, width: W, textAlign: "center", top: 962, font: "400 30px/1.3 var(--body)", color: MUTED});
  cue(0.2, "hit", 0.5); [1, 1.25, 1.5, 1.75].forEach((t) => cue(t, "tick")); [6, 10, 14].forEach((t) => { cue(t - 0.25, "whoosh"); cue(t, "hit", 0.5); }); [14.75, 15, 15.25, 15.5].forEach((t) => cue(t, "tick"));
  return (t) => {
    all(say, t); all(cards, t); all(drafts, t); legend.draw(t); foot.draw(t);
    const plates = [], sparks = flow(gates[0] - 260, gates[1] + 300, t, {every: t < 14 ? 1 : 0.5, dur: 2.2, start: -1});
    if (t > 14) for (const s of [...sparks]) for (let k = 1; k < 4; k++) sparks.push({...s, x: s.x - k * 62, c: rgb(PASS), size: 130, tail: 0});
    for (let i = 0; i < M; i++) { const k = seg(t, 0.1 + i * 0.012, 0.6, E.back); plates.push({x: x(i), y: (1 - k) * 700, h: 330, w: 240, th: 4, c: rgb(C[tint[gi(i)]]), a: clamp(k * 2) * 0.62}); }
    gates.forEach((gx, j) => { const k = seg(t, 1 + j * 0.3, 0.6, E.back); plates.push({x: gx, y: (1 - k) * 600, h: 430, w: 320, c: GOLD, gate: true, a: clamp(k * 3)}); });
    plates.forEach((p) => p.lit = near(p, sparks, p.gate ? 60 : 55));
    const cam = {f: 2200, yaw: keys([[0, 1.0], [2, 0.6], [5.6, 0.52], [6.8, 0.95], [9.6, 0.8], [10.8, 0.45], [13.6, 0.38], [14.8, 0.62], [18, 0.5]], t), pitch: keys([[0, 0.1], [6, 0.13], [7, 0.05], [10, 0.16], [18, 0.15]], t),
      dist: keys([[0, 2300], [2, 3900], [5.6, 3750], [6.8, 1850], [9.6, 1750], [10.8, 2350], [13.6, 2250], [14.8, 3900], [18, 3650]], t), x: keys([[0, -600], [2, 0], [5.6, 0], [6.8, joints[0]], [9.6, joints[1]], [10.8, joints[1]], [13.6, joints[1]], [14.8, 0]], t), cy: keys([[0, 540], [5.6, 540], [6.8, 545], [9.6, 545], [10.8, 560], [18, 540]], t)};
    g.draw(cam, plates, sparks, {floor: -185});
    const wide = hold(t, 1.8, 5.6, 0.4);
    P.forEach((_, j) => { const p = g.project(cam, (x(from[j]) + x(from[j] + P[j][1] - 1)) / 2, -190, 120); icons[j].draw({drawn: wide, a: wide, x: p[0], y: 800}); Object.assign(labels[j].style, {left: `${p[0]}px`, top: "856px", opacity: wide}); });
  };
});

// ---------------------------------------------------------------- 4. the planner
const PLAN = [  // six machines that share DeepSeek V4 Pro, as blin/planner.py cuts it: machine, first and last layer, ms per layer, GB lent
  ["workstation", 0, 21, 0.64, 460], ["mini-pc", 21, 26, 2.79, 115], ["mini-pc", 26, 31, 2.79, 115], ["card", 31, 36, 0.43, 88], ["workstation", 36, 57, 0.64, 460], ["card", 57, 61, 0.43, 88]];
scene("planner", 16, "zoom", (el, cue) => {
  const g = new Glass(el), say = [title(el, "The planner measures, then cuts.", 0.2, 5.6), sub(el, "Time per layer, round trip, upload and memory of every machine: measured, never declared.", 0.6, 5.6),
    title(el, "Every machine gets the layers it can carry.", 6, 15.8), sub(el, "Water-filling: all the machines of a line should take the same time. Memory is a hard limit.", 6.4, 15.8)];
  const nice = {workstation: "512 GB workstation", card: "96 GB graphics card", "mini-pc": "128 GB mini PC"}, tint = PLAN.map((_, i) => COLOURS[i]);
  const cards = PLAN.map(([n, , , ms, gb], i) => ({e: add(el, "div", "stat", `<h3 style="color:${C[tint[i]]}">${nice[n]}</h3><p><b>${ms.toFixed(1)}</b> ms per layer</p><p><b>${gb}</b> GB lent</p>`), icon: new Icon(el, n, 0, 0, 104, 1, C[tint[i]]), i}));
  const facts = [box(el, "Neighbours first: each machine is <b>placed</b> by its round trips", 8.5, 15.8, {left: 113, top: 930}), box(el, "<b>4 s</b> to plan 100 machines and 1,560 GB", 10, 15.8, {left: 1120, top: 930})];
  facts.forEach((f) => f.el.className = "fact");
  const foot = note(el, "DeepSeek V4 Pro, 61 layers. Times calculated from layers measured at their true size, and from the memory speed of each machine.", 1, 15.8);
  const tag0 = PLAN.map(([, a, b]) => add(el, "div", "label", `${b - a}<small>layers</small>`, {fontSize: 52}));
  PLAN.forEach((_, i) => cue(0.5 + i * 0.25, "tick")); cue(5.7, "whoosh"); cue(6, "hit", 0.7); [8.5, 10].forEach((t) => cue(t, "hit", 0.35));
  return (t) => {
    all(say, t); all(facts, t); foot.draw(t);
    cards.forEach(({e, icon, i}) => { const k = seg(t, 0.5 + i * 0.25, 0.6, E.back), o = seg(t, 5.5, 0.4, E.in), px = 113 + (i % 3) * 580, py = 280 + (i / 3 | 0) * 340; e.style.opacity = clamp(k) * (1 - o); e.style.transform = `translate(${px}px, ${py + (1 - k) * 90 + o * 160}px) scale(${1 - o * 0.3})`; icon.draw({drawn: k, a: clamp(k) * (1 - o), x: px + 90, y: py + 140 + (1 - k) * 90 + o * 160}); });
    const plates = [], cam = {f: 2300, yaw: lerp(0.75, 0.36, seg(t, 5.6, 2, E.soft)) + (t - 6) * 0.008, pitch: 0.17, dist: lerp(4600, 3500, seg(t, 5.6, 1.6)), cy: 500};
    const X = (i, d) => (i - 30) * 22 + (d - 2.5) * 120, sparks = t > 5.4 ? flow(-1250, 1250, t, {every: 0.45, dur: 2, start: 6.6}) : [];
    if (t > 5.4) PLAN.forEach(([, a, b], d) => { for (let i = a; i < b; i++) { const k = seg(t, 5.6 + d * 0.12 + (i - a) * 0.02, 0.7, E.back); plates.push({x: X(i, d), y: (1 - k) * 500, z: (1 - k) * 900, h: 380, w: 280, th: 6, c: rgb(C[tint[d]]), a: clamp(k * 2) * 0.8}); }
      const p = g.project(cam, (X(a, d) + X(b - 1, d)) / 2, -215, 140), k = seg(t, 6.8 + d * 0.1, 0.5); Object.assign(tag0[d].style, {left: `${p[0]}px`, top: `${p[1] + 14 + (d % 2) * 0}px`, opacity: k * (1 - seg(t, 15.8, 0.2))}); });
    else tag0.forEach((e) => e.style.opacity = 0);
    plates.forEach((p) => p.lit = near(p, sparks)); g.draw(cam, plates, sparks);
  };
});

// ---------------------------------------------------------------- 5. the engine cuts any open model
scene("engine", 14, "wipe", (el, cue) => {
  const far0 = backdrop(el, "#5DD39E"), g = canvas(el), COUNT = [[149, PASS, "the same bits, wherever we cut"], [3, C.gold, "cannot be cut: every layer reads the others"], [4, "#7F95B5", "do not write word after word"], [0, FAIL, "wrong"]];
  const say = [title(el, "Any open model.", 0.2, 6.6), sub(el, "Our engine finds where a model can be cut. We tried all the 156 kinds llama.cpp can build.", 0.6, 6.6),
    title(el, "Cut anywhere. Not one bit changes.", 7, 13.8), sub(el, "Each kind cut at every place, and every bit compared with the whole model.", 7.4, 13.8)];
  const rows = COUNT.map(([n, c, what], i) => ({n: box(el, `${n}`, 3 + i * 0.5, 13.8, {left: 1130, top: 330 + i * 120, width: 170, textAlign: "right", font: "700 92px/1 var(--sign)", color: c}), w: box(el, what, 3.1 + i * 0.5, 13.8, {left: 1335, top: 340 + i * 120, width: 480, font: "400 34px/1.25 var(--body)", color: C.ivory})}));
  const giants = box(el, "Kimi K3.1, DeepSeek V4 and GLM 5.3 among them. Each machine <b>downloads only its layers</b>.", 8.5, 13.8, {left: 113, top: 905}); giants.el.className = "fact";
  const foot = note(el, "Tiny copies with the exact structure of each model and random weights: this proves the cut, not the speed.", 1.5, 13.8);
  const order = [...Array(156).keys()].sort((a, b) => noise(a + 3) - noise(b + 3)), kind = Array(156).fill(0); order.slice(0, 3).forEach((i) => kind[i] = 1); order.slice(3, 7).forEach((i) => kind[i] = 2);
  cue(0.2, "hit", 0.5); for (let i = 0; i < 9; i++) cue(1 + i * 0.25, "tick"); cue(3, "hit", 0.4); cue(7, "drop"); cue(8.5, "hit", 0.4);
  return (t) => { far0(t); all(say, t); rows.forEach((r) => { r.n.draw(t); r.w.draw(t); }); giants.draw(t); foot.draw(t); g.clearRect(0, 0, W, H);
    for (let i = 0; i < 156; i++) { const q = i % 13, r = i / 13 | 0, at = 0.8 + (q + r) * 0.09, k = seg(t, at, 0.5, E.back), o = 1 - seg(t, 13.8, 0.2); if (k <= 0) continue;
      const X = 150 + q * 70, Y = 320 + r * 46, c = rgb(COUNT[kind[i]][1]), wave = Math.exp(-(((t * 6) % 40 - q - r) ** 2) / 3) * (t > 4 ? 1 : 0), s = clamp(k, 0, 1.2);
      g.globalAlpha = o * clamp(k); g.fillStyle = css(mix([24, 42, 68], c, 0.55 + 0.45 * wave)); const cut = 26 * s;  // each model, a small stack of layers that opens where it is cut
      for (let l = 0; l < 4; l++) { g.beginPath(); g.roundRect(X + l * 13 * s + (l > 1 ? 7 * wave : -3 * wave), Y + 15 - cut / 2, 9 * s, cut, 3); g.fill(); } }
    g.globalAlpha = 1; };
});

// ---------------------------------------------------------------- 6. a machine dies in the middle of an answer
scene("failover", 14, "zoom", (el, cue) => {
  const g = canvas(el), say = [title(el, "A machine goes silent, mid-answer.", 0.2, 5.8), sub(el, "No goodbye: its network freezes. Each side pings the other every 2 seconds.", 0.6, 5.8),
    title(el, "The answer does not stop.", 7, 13.8), sub(el, "It resumes on another line from the last token. The lost attempt is not paid.", 7.4, 13.8)];
  const V = [960, 600], A = [["workstation", 480, 420], ["card", 1440, 420]], B = [["mini-pc", 480, 800], ["server", 1440, 800]];
  const icons = [...A, ...B].map(([n, x, y]) => new Icon(el, n, x, y, 150, 1)), text = "The fog in the harbor of the old harbor town was thick and grey, a blanket that seemed to swallow the sails of the ships that passed by.".split(" ");
  const out = add(el, "div", "answer", ""), spans = text.map((w) => add(out, "span", "", `${w} `)), clock = add(el, "div", "num", "", {left: 1440, top: 250, fontSize: 84, transform: "translateX(-50%)", color: FAIL}), done = box(el, "<b>200 of 200</b> tokens &nbsp; <b>1</b> failover &nbsp; silence noticed in <b>5.2 s</b>, it was 38", 10, 13.8, {left: 113, top: 1000});
  done.el.className = "fact";
  const OFF = 2.5, ON = 6.5; cue(OFF, "fail"); [3.5, 4.5, 5.5].forEach((t) => cue(t, "tick")); cue(ON, "drop"); cue(10, "hit", 0.4);
  const at = text.map((_, i) => i < 8 ? 0.7 + i * 0.22 : ON + 0.4 + (i - 8) * 0.24);
  return (t) => {
    all(say, t); done.draw(t); g.clearRect(0, 0, W, H);
    const dead = t > OFF, moved = t > ON, z = keys([[0, 1.12], [2.4, 1], [3, 1.14], [6.3, 1.18], [7.2, 1], [14, 1.04]], t), fx = keys([[0, 960], [2.4, 960], [3.2, 1150], [6.3, 1150], [7.2, 960]], t);
    const P = ([x, y]) => [W / 2 + (x - fx) * z, 600 + (y - 600) * z];
    [[A, dead, !moved], [B, false, moved]].forEach(([L, broken, active], l) => {
      const pts = [L[0], ["v", ...V], L[1]].map((p) => P([p[1], p[2]]));
      for (let k = 0; k < 2; k++) { const off = broken && k === 1; g.beginPath(); g.moveTo(...pts[k]); g.lineTo(...pts[k + 1]); g.setLineDash(off ? [10, 16] : []); g.lineWidth = active ? 4 : 2; g.strokeStyle = off ? css(rgb(FAIL), 0.7) : css(GOLD, active ? 0.75 : 0.22); g.stroke(); }
      g.setLineDash([]); g.globalCompositeOperation = "lighter";
      if (active) for (let s = 0; s < 6; s++) { const q = ((t * 0.9 + s / 6) % 1) * 2, k = Math.min(1, q | 0), u = q - k; if (broken && (k === 1 || t > OFF + 0.6)) continue; dot(g, lerp(pts[k][0], pts[k + 1][0], u), lerp(pts[k][1], pts[k + 1][1], u), 90, WHITE); }
      g.globalCompositeOperation = "source-over";
    });
    // the validator pings the silent machine: rings go out, nothing comes back
    const v = P(V); if (dead && !moved) for (let r = 0; r < 3; r++) { const q = (t - 3 - r) / 1.2; if (q > 0 && q < 1) { g.beginPath(); g.arc(...v, 60 + q * 420, 0, 7); g.strokeStyle = css(rgb(FAIL), 0.6 * (1 - q)); g.lineWidth = 4; g.stroke(); } }
    const boom = seg(t, ON, 0.9, E.soft); if (t > ON && boom < 1) { g.beginPath(); g.arc(...v, 60 + boom * 900, 0, 7); g.strokeStyle = css(GOLD, 0.8 * (1 - boom)); g.lineWidth = 8; g.stroke(); }
    dot(g, ...v, 260, GOLD, 0.5); g.beginPath(); g.arc(...v, 58 * z, 0, 7); g.fillStyle = "#0B1524"; g.fill(); g.strokeStyle = C.gold; g.lineWidth = 8; g.stroke();
    g.beginPath(); g.moveTo(v[0] - 24, v[1]); g.lineTo(v[0] - 6, v[1] + 19); g.lineTo(v[0] + 26, v[1] - 19); g.lineCap = "round"; g.lineWidth = 10; g.stroke();
    [...A, ...B].forEach(([n, x, y], i) => { const p = P([x, y]), gone = i === 1 && dead, act = (i < 2) !== moved; dot(g, ...p, 330, gone ? rgb(FAIL) : rgb(C[n]), gone ? 0.25 : act ? 0.45 : 0.15); icons[i].el.style.setProperty("--c", gone ? FAIL : C[n]); icons[i].draw({x: p[0], y: p[1], s: z, a: gone ? lerp(1, 0.3, seg(t, OFF, 0.5)) : act ? 1 : 0.45, rot: gone && t < OFF + 0.4 ? Math.sin(t * 70) * 5 : 0}); });
    clock.style.opacity = dead && !moved ? 1 : 0; clock.style.left = `${P([1440, 0])[0]}px`; clock.textContent = `${Math.min(5.2, (t - OFF) * 1.3).toFixed(1)} s`;
    spans.forEach((s, i) => { const k = seg(t, at[i], 0.3); s.style.opacity = t > at[i] ? k : 0; s.style.color = i < 8 ? C.workstation : C["mini-pc"]; });
  };
});

// ---------------------------------------------------------------- 7. the cheater
scene("cheat", 14, "zoom", (el, cue) => {
  const g = new Glass(el), say = [title(el, "Trust nobody. Recompute.", 0.2, 5.6), sub(el, "The validator recomputes a part of the work, drawn at random, and compares the numbers.", 0.6, 5.6),
    title(el, "A cheater earns nothing.", 7.5, 13.8, {tint: {nothing: FAIL}}), sub(el, "The validator draws one layer of the finished work and computes it again. A lie means a ban.", 7.9, 13.8)];
  const honest = [-5.53, 0.29, -1.68, -3.48, -3.41, -1.90, -2.80, 0.46], lies = [14.0, 13.1, 12.8, 12.7, 11.3, 11.0, 11.0, 10.8];  // filmed on the Docker network
  const cell = (v, r, i, c) => add(el, "div", "cell", v.toFixed(r ? 1 : 2).replace("-", "−"), {left: 760 + i * 128, top: 690 + r * 92, color: c});
  const rows = [honest.map((v, i) => cell(v, 0, i, C.gold)), lies.map((v, i) => cell(v, 1, i, C.ivory))];
  const heads = [box(el, "Validator, recomputed", 1.5, 13.8, {left: 113, top: 700, font: "700 38px/1.2 var(--sign)", color: C.gold}), box(el, "Miner, claimed", 1.75, 13.8, {left: 113, top: 792, font: "700 38px/1.2 var(--sign)", color: C.ivory})];
  const stamp = add(el, "div", "stamp", "AUDIT FAILED"), facts = [box(el, "Caught in <b>25 s</b> on the testnet", 9, 13.8, {left: 113, top: 930}), box(el, "Honest machines accused: <b>0</b>", 9.5, 13.8, {left: 760, top: 930}), box(el, "Unpaid probation: <b>3 audits</b>", 10, 13.8, {left: 1310, top: 930})];
  facts.forEach((f) => f.el.className = "fact");
  honest.forEach((_, i) => cue(2 + i * 0.25, "tick")); cue(4, "riser", 2); cue(6, "fail"); cue(7.5, "hit", 0.7); [9, 9.5, 10].forEach((t) => cue(t, "tick"));
  return (t) => {
    all(say, t); all(heads, t); all(facts, t);
    rows.forEach((r, k) => r.forEach((c, i) => { const q = seg(t, 2 + i * 0.25 + k * 0.1, 0.35), bad = k && t > 4.25 + i * 0.12; c.style.opacity = q; c.style.transform = `translateY(${(1 - q) * 30}px)`; if (k) { c.style.color = bad ? FAIL : C.ivory; c.style.borderColor = bad ? FAIL : "#2C4162"; } }));
    const st = seg(t, 6, 0.3, E.back), out = seg(t, 6.6, 1.4, E.in); stamp.style.opacity = t > 6 ? 1 - seg(t, 7.2, 0.3) : 0; stamp.style.transform = `translate(-50%, -50%) rotate(-7deg) scale(${lerp(2.6, 1, st)})`;
    const names = ["workstation", "cheater", "server"], plates = [], sparks = [...flow(-800, 800, t, {every: 0.5, dur: 1.5, stop: 5.6}), ...flow(-800, 800, t, {every: 0.5, dur: 1.5, start: 8.4})], shut = seg(t, 7.4, 0.9, E.io);
    for (let i = 0; i < N; i++) { const k = i / 8 | 0, bad = k === 1, c = bad ? mix(rgb(C.cheater), rgb(FAIL), seg(t, 4.3, 1)) : rgb(C[names[k]]); plates.push({x: line(i) + (k - 1) * 90 * (1 - shut) - (k - 1) * shut * 180, y: bad ? -out * 900 : 0, z: bad ? out * 700 : 0, h: 300, w: 220, c, a: bad ? 1 - out : 1}); }
    const scan = hold(t, 1.6, 5.4, 0.3); if (scan > 0.01) plates.push({x: Math.sin((t - 1.6) * 1.65) * 200, h: 440, w: 330, c: GOLD, gate: true, lit: 0.6, a: scan});
    plates.forEach((p) => p.lit = Math.max(p.gate ? 0.5 : 0, near(p, sparks)));
    g.draw({f: 2200, yaw: keys([[0, 0.8], [2, 0.55], [6, 0.62], [14, 0.4]], t), pitch: 0.12, dist: keys([[0, 3400], [2, 2900], [5.8, 2450], [6.3, 2750], [14, 2600]], t), cy: 450}, plates, sparks);
  };
});

// ---------------------------------------------------------------- 8. from one line to the Earth
scene("scale", 22, "zoom", (el, cue) => {
  const earth = add(el, "img", "", "", {position: "absolute", left: 0, top: 0, width: W, height: H, transformOrigin: `${REGION.from[0]}px ${REGION.from[1]}px`}); earth.src = REGION.lights; loading.push(earth.decode());
  const g = canvas(el), veil = add(el, "div", "layer", "", {background: "linear-gradient(#060C16FF, #060C16E6 17%, #060C1600 32%, #060C1600 72%, #060C16F2 90%)"});
  const say = [title(el, "One line.", 0.3, 3.4), sub(el, "A few machines, together, hold a whole Kimi K3.1 Pro.", 0.6, 3.4), title(el, `One region: ${REGION.kinds.length} machines, one validator.`, 4, 8.8), sub(el, "Lines of neighbours form, words flow, the validator checks. Planned by the real planner.", 4.4, 8.8),
    title(el, "Cheaters light up. They get cut off.", 9, 12.8, {tint: {Cheaters: FAIL}}), title(el, "Then a hundred thousand machines.", 13.5, 21.8), sub(el, "Every light holds a few layers of the largest open AI. No machine ever talks to the whole network.", 14, 21.8)];
  const nums = [[round(REGION.world.lines), "copies of the giant awake"], [round(REGION.world["users at once"]), "people answered at once"], [round(REGION.world.tok_s * 86400), "tokens a day"]].map(([a, b], i) => { const e = box(el, `<b>${a}</b><span>${b}</span>`, 15.5 + i * 0.5, 21.8, {left: 113 + i * 560, top: 868}); e.el.className = "big"; return e; });
  const sim = box(el, "Simulation", 4, 21.8, {right: 90, top: 60, padding: "10px 24px", border: `2px solid ${MUTED}`, borderRadius: "99px", color: MUTED, font: "700 28px/1.2 var(--sign)"}, [0, 0]);
  const far = REGION.xy.map(([x, y]) => Math.hypot(x, y)).sort((a, b) => a - b), R = far[Math.floor(far.length * 0.97)];
  const pos = REGION.xy.map(([x, y], i) => { const d = Math.hypot(x, y) || 1, a = Math.atan2(y, x) + (noise(i) - 0.5) * 0.5, r = Math.sqrt(Math.min(1, d / R)) * 0.92 + noise(i + 900) * 0.08; return [Math.cos(a) * r, -Math.sin(a) * r]; });
  for (const [k, half] of [[0, 850], [1, 385]]) { const v = pos.map((p) => p[k]), lo = Math.min(...v), hi = Math.max(...v); pos.forEach((p) => p[k] = ((p[k] - lo) / (hi - lo) * 2 - 1) * half); }  // the region fills the screen
  const hub = [0, 1].map((k) => { const v = pos.map((p) => p[k]).sort((a, b) => a - b); return v[v.length >> 1]; });
  const LINES = REGION.lines.map((l) => l.map((p) => Array.isArray(p) ? p[0] : p));
  const mid = (l) => [0, 1].map((k) => l.reduce((s, i) => s + pos[i][k], 0) / l.length), wide = (l, c = mid(l)) => Math.max(...l.map((i) => Math.max(Math.abs(pos[i][0] - c[0]) / 620, Math.abs(pos[i][1] - c[1]) / 270)));
  const apart = (l) => Math.min(...l.flatMap((i, k) => l.slice(k + 1).map((j) => Math.max(Math.abs(pos[i][0] - pos[j][0]) / 300, Math.abs(pos[i][1] - pos[j][1]) / 270)))) / wide(l);  // above 1: no two labels touch
  const looks = (l) => Math.min(1, apart(l)) * new Set(l.map((i) => REGION.kinds[i])).size, home = LINES.filter((l) => l.length > 2 && l.length < 7).reduce((b, l) => looks(l) > looks(b) ? l : b), c0 = mid(home);
  const bad = LINES.map((l, i) => i).filter((i) => i % 29 === 7).slice(0, 6), badDev = new Map(bad.map((l, k) => [LINES[l][0], 9.2 + k * 0.4]));
  const z0 = -Math.log(wide(home));
  const tags = home.map((i) => add(el, "div", "label", REGION.kinds[i])), marks = home.map((i) => new Icon(el, NAMES[REGION.kinds[i]], 0, 0, 130, 1));
  cue(0.3, "hit", 0.4); cue(3.4, "riser", 1.6); cue(4, "whoosh"); cue(5, "hit", 0.7); [...badDev.values()].forEach((t) => cue(t, "tick")); cue(11.8, "riser", 1.7); cue(13.5, "drop"); [15.5, 16, 16.5].forEach((t) => cue(t, "hit", 0.4));
  return (t) => {
    all(say, t); all(nums, t); sim.draw(t); g.clearRect(0, 0, W, H);
    const z = Math.exp(keys([[0, z0], [3.2, z0 - 0.12], [7, 0], [12.6, -0.08], [14.6, -4.2, E.io]], t)), back = seg(t, 1, 6, E.io), go = seg(t, 12.6, 2, E.io);
    const cx = lerp(c0[0], 0, back), cy = lerp(c0[1], 0, back), ox = lerp(W / 2, REGION.from[0], go), oy = lerp(610, REGION.from[1], go), a = 1 - seg(t, 13.8, 0.8);
    earth.style.opacity = seg(t, 12.9, 1); earth.style.transform = `translateY(${70 * seg(t, 13, 2, E.io)}px) scale(${keys([[12.6, 7], [15, 1.12], [22, 1]], t)})`;
    if (a <= 0) return tags.forEach((e, k) => { e.style.opacity = 0; marks[k].draw({a: 0}); });
    const at = (i) => [ox + (pos[i][0] - cx) * z, oy + (pos[i][1] - cy) * z], relay = [ox + (hub[0] - cx) * z, oy + (hub[1] - cy) * z], w = clamp(z, 0.3, 2.2);
    LINES.forEach((l, j) => {
      const on = l === home ? 1 : seg(t, 3 + Math.hypot(...pos[l[0]]) / 300 + noise(j) * 0.6, 0.6); if (on <= 0) return;
      const hit = badDev.get(l[0]), cut = hit ? seg(t, hit + 0.9, 0.4) : 0, c = hit && t > hit ? rgb(FAIL) : GOLD;
      g.globalAlpha = a * on * (1 - cut) * (l === home ? 0.9 : 0.4); g.strokeStyle = css(c); g.lineWidth = 1.5 * w; g.beginPath(); l.forEach((i, k) => k ? g.lineTo(...at(i)) : g.moveTo(...at(i))); g.stroke();
      const q0 = (t * 0.55 + noise(j + 300)) % 1, n = l.length - 1; if (n < 1 || cut) return;
      const q = q0 * n, k = Math.min(n - 1, q | 0), p = at(l[k]), r = at(l[k + 1]); g.globalCompositeOperation = "lighter"; dot(g, lerp(p[0], r[0], q - k), lerp(p[1], r[1], q - k), 30 * w, WHITE, a * on); g.globalCompositeOperation = "source-over";
    });
    // the relay looks at one line after another
    for (let s = 0; s < 14 && t > 4.5; s++) { const u = t * 1.4 + s * 0.37, i = Math.floor(noise(Math.floor(u) * 13 + s) * pos.length), q = u % 1, p = at(i); g.globalAlpha = a * 0.5 * (1 - q); g.strokeStyle = C.gold; g.lineWidth = 1.2; g.beginPath(); g.moveTo(...relay); g.lineTo(...p); g.stroke(); }
    REGION.kinds.forEach((k, i) => {
      const own = home.includes(i), on = own ? 1 : seg(t, 2.8 + Math.hypot(...pos[i]) / 300 + noise(i + 50) * 0.5, 0.5, E.back); if (on <= 0) return;
      const hit = badDev.get(i), red = hit && t > hit, gone = hit ? seg(t, hit + 0.9, 0.5) : 0, p = at(i), c = red ? rgb(FAIL) : rgb(C[NAMES[k]]), r = (red ? 9 : 5) * w * on * (1 - gone);
      dot(g, ...p, r * 7, c, a * 0.5); g.globalAlpha = a; g.fillStyle = css(mix(c, [255, 255, 255], 0.25)); g.beginPath(); g.arc(...p, Math.max(0, r), 0, 7); g.fill();
      if (red) { const q = (t - hit) / 0.9; if (q < 1) { g.globalAlpha = a * (1 - q); g.strokeStyle = FAIL; g.lineWidth = 3; g.beginPath(); g.arc(...p, 10 + q * 60, 0, 7); g.stroke(); } }
    });
    tags.forEach((e, k) => { const p = at(home[k]); Object.assign(e.style, {left: `${p[0]}px`, top: `${p[1] + 34}px`, opacity: hold(t, 0.5 + k * 0.3, 3.2, 0.3)}); marks[k].draw({x: p[0], y: p[1] - 90, drawn: seg(t, 0.4 + k * 0.3, 0.5), a: hold(t, 0.4 + k * 0.3, 3.2, 0.3)}); });
    g.globalAlpha = a * seg(t, 4, 1); g.fillStyle = "#0B1524"; g.strokeStyle = C.gold; g.lineWidth = 5; g.beginPath(); g.arc(...relay, 17 * Math.min(w, 1.2), 0, 7); g.fill(); g.stroke(); g.globalAlpha = 1;
  };
});

// ---------------------------------------------------------------- 9. it runs: the scale model, and the testnet
scene("live", 18, "wipe", (el, cue) => {
  const shot = new Shot(el, "flow", [[0, "stage", 0], [18, "stage", 9]], {cam: [[0, [960, 540, 1]], [6, [960, 520, 1.04]], [8.5, [960, 494, 1.24]], [18, [1010, 494, 1.3]]], tilt: [[0, [10, -14, 0.72]], [2, [5, -7, 0.8]], [7, [0, 0, 0.92]], [8.5, [0, 0, 1]]]}), scrim = add(el, "div", "scrim"), top = add(el, "div", "layer", "", {background: "linear-gradient(#060C16, #060C16 21%, #060C1600 31%)"});
  const say = [title(el, "It already runs.", 0.2, 7.6), sub(el, "A scale model, filmed live: six simulated machines share a small AI, as large ones share a giant.", 0.6, 7.6),
    title(el, "On the Bittensor testnet, subnet 733.", 8, 17.8), sub(el, "Machines on different networks, one model. The giants come next.", 8.4, 17.8)];
  const model = box(el, "Pictures: the scale model", 0.8, 17.8, {right: 90, top: 60, padding: "10px 24px", border: `2px solid ${MUTED}`, borderRadius: "99px", color: MUTED, font: "700 28px/1.2 var(--sign)"}, [0, 0]);
  const nums = [["9,001", "checks of the work passed"], ["25 s", "to catch a cheater"], ["12 s", "to replace a lost machine"], ["42", "attacks listed, 41 with a defence tested"]].map(([a, b], i) => { const e = box(el, `<b>${a}</b><span>${b}</span>`, 9.5 + i * 0.5, 17.8, {left: 113 + i * 440, top: 880, width: 420}); e.el.className = "big"; return e; });
  cue(0.2, "hit", 0.5); cue(7.6, "whoosh"); cue(8, "drop"); [9.5, 10, 10.5, 11].forEach((t) => cue(t, "hit", 0.35));
  return (t) => { shot.draw(t); all(say, t); all(nums, t); model.draw(t); top.style.opacity = 1; scrim.style.opacity = seg(t, 8, 0.8); };
});

// ---------------------------------------------------------------- 10. the same question, before and after
scene("race", 14, "zoom", (el, cue) => {
  const far0 = backdrop(el, "#EDBE4F");
  const say = [title(el, "Same machines. Same question. Real speed.", 0.2, 13.8), sub(el, "The first 128 tokens of a Python file, on the six simulated machines, at the measured speed.", 0.6, 13.8)];
  const T0 = 1.5, sides = RACE.map((r, i) => { const e = add(el, "div", "code", `<h3>${i ? "Today" : "The start"}</h3><pre></pre>`, {left: 113 + i * 860, top: 262, width: 834, height: 650, borderColor: i ? C.gold : "#2C4162"}), v = add(el, "div", "rowval", "", {left: 135 + i * 860, top: 925, fontSize: 56, color: i ? C.gold : MUTED}), body = r.text.replace(/^```python\n/, "").replace(/\n\n\n/g, "\n\n"); return {e, v, r, body, pre: e.querySelector("pre"), end: T0 + r.ttft_ms / 1000 + (r.tokens - 1) / r.decode_tok_s}; });
  cue(T0, "drop"); cue(sides[1].end, "hit", 0.9); if (sides[0].end < 13.5) cue(sides[0].end, "tick");
  return (t) => { far0(t); all(say, t); sides.forEach((s, i) => { const k = seg(t, 0.7 + i * 0.2, 0.6), o = 1 - seg(t, 13.8, 0.2), done = clamp((t - T0 - s.r.ttft_ms / 1000) * s.r.decode_tok_s / (s.r.tokens - 1)); s.e.style.opacity = s.v.style.opacity = k * o; s.e.style.transform = `translateY(${(1 - k) * 60}px)`; s.e.style.boxShadow = i && done >= 1 ? `0 0 ${80 * Math.exp(-(t - s.end) * 1.5) + 24}px ${C.gold}66` : "";
    s.pre.textContent = s.body.slice(0, Math.floor(done * s.body.length)) + (done < 1 && t > T0 ? "\u2588" : ""); s.v.textContent = `${s.r.decode_tok_s.toFixed(0)} tok/s, ${done < 1 ? "" : "done in "}${clamp(t - T0, 0, s.end - T0).toFixed(1)} s`; }); };
});

// ---------------------------------------------------------------- 11. nine optimisations, one by one
scene("speed", 22, "wipe", (el, cue) => {
  const far0 = backdrop(el, "#5C7196");
  const g = canvas(el), say = [title(el, "Nine optimizations, measured one by one.", 0.2, 15.4), sub(el, "Same six machines, same small model, same ten questions, before and after each step.", 0.6, 15.4), title(el, "Same machines. Same answers. Faster.", 16, 21.8)];
  const X0 = 190, X1 = 1330, Y0 = 860, Y1 = 330, X = (i) => lerp(X0, X1, i / 9), at = (i) => 1 + i * 1.5, name = add(el, "div", "t", "", {left: 1390, top: 330, width: 470, fontSize: 62}), why = add(el, "div", "t b", "", {left: 1392, top: 500, width: 440, fontSize: 32, color: MUTED});
  const WHY = ["The code of 18 December.", "Water-filling, memory limits, an express line for the first users.", "Our own matrix kernels for the small batches of this network.", "The model's own multi-token head drafts, the line verifies in one trip.", "Copies what already stands in the text. Twice as fast on an edit.", "Picks the number of drafts before each trip, from their confidence.", "Hidden states in half the bytes, one scale for 32 values.", "Long questions advance in pieces, on several machines at once.", "Questions that wait for a machine are computed together.", "A follow-up question only has its new words read."];
  const n1 = add(el, "div", "num", "", {left: 1390, top: 690, fontSize: 110, color: C.gold}), n2 = add(el, "div", "num", "", {left: 1390, top: 840, fontSize: 110, color: C.card}), l1 = add(el, "div", "t b", "tok/s, one user", {left: 1610, top: 738, fontSize: 28}), l2 = add(el, "div", "t b", "tok/s, network full", {left: 1610, top: 888, fontSize: 28});
  const BIG = [["×2.8", "one user", "9.5 to 27 tok/s"], ["×2.6", "network full", "56 to 147 tok/s"], ["÷4.7", "first word, 500-word question", "4.1 s to 0.87 s"], ["÷14", "next question of a chat", "2.6 s to 0.18 s"]].map(([a, b, c], i) => { const e = box(el, `<b>${a}</b><h4>${b}</h4><span>${c}</span>`, 16.25 + i * 0.25, 21.8, {left: 113 + i * 432, top: 330, width: 400}, [0, 120]); e.el.className = "huge"; return e; });
  const effort = box(el, "One second of computing made <b>12.6</b> tokens. Now it makes <b>31.3</b>.", 18, 21.8, {left: 113, top: 800}); effort.el.className = "fact";
  const foot = note(el, "Docker network of six simulated machines, real engine, timings calibrated on two real chips. Every figure is in docs/PERFORMANCE.md.", 1, 21.8);
  STEPS.forEach((_, i) => cue(at(i), "hit", i ? 0.4 : 0.3)); cue(14.6, "riser", 1.4); cue(16, "drop"); [16.5, 16.75, 17].forEach((t) => cue(t, "tick"));
  return (t) => { far0(t);
    all(say, t); all(BIG, t); effort.draw(t); foot.draw(t); g.clearRect(0, 0, W, H);
    const out = 1 - seg(t, 15.4, 0.4, E.in), u = keys([[at(0), 0], ...STEPS.slice(1).flatMap((_, i) => [[at(i + 1) - 0.9 + 0.5, i], [at(i + 1) + 0.35, i + 1, E.io]])], t), i = clamp(Math.floor((t - 1) / 1.5), 0, 9), k = seg(t, at(i), 0.4), val = (s, c) => { const a = Math.floor(s), b = Math.min(9, a + 1); return lerp(STEPS[a][c], STEPS[b][c], s - a); };
    [name, why, n1, n2, l1, l2].forEach((e) => e.style.opacity = t < 1 ? 0 : out); g.globalAlpha = out;
    name.textContent = STEPS[i][0]; name.style.opacity = out * (t < 1 ? 0 : k); name.style.transform = `translateX(${(1 - k) * 60}px)`; why.textContent = WHY[i]; why.style.opacity = out * (t < 1 ? 0 : k);
    n1.textContent = val(u, 1).toFixed(0); n2.textContent = val(u, 2).toFixed(0);
    g.strokeStyle = "#2C4162"; g.lineWidth = 2; for (let r = 0; r < 4; r++) { const y = lerp(Y0, Y1, r / 3); g.beginPath(); g.moveTo(X0, y); g.lineTo(X1, y); g.stroke(); }
    g.font = "400 24px Avenir Next"; g.fillStyle = MUTED; g.textAlign = "right"; [["0", 0], ["×1", 1], ["×2", 2], ["×3", 3]].forEach(([s, v]) => g.fillText(s, X0 - 24, lerp(Y0, Y1, v / 3) + 8)); g.textAlign = "left"; g.fillText("speed, against the start", X0, Y1 - 24);
    for (const [c, col] of [[2, C.card], [1, C.gold]]) {
      const Y = (s) => lerp(Y0, Y1, val(s, c) / STEPS[0][c] / 3); g.beginPath(); for (let s = 0; s <= u + 1e-6; s += 0.02) s ? g.lineTo(X(s), Y(s)) : g.moveTo(X(0), Y(0)); g.strokeStyle = col; g.lineWidth = 7; g.lineJoin = "round"; g.shadowColor = col; g.shadowBlur = 24; g.stroke(); g.shadowBlur = 0;
      for (let s = 0; s <= 9; s++) if (u >= s - 0.02 && t > 1) { g.beginPath(); g.arc(X(s), Y(s), 9, 0, 7); g.fillStyle = "#0B1524"; g.fill(); g.strokeStyle = col; g.lineWidth = 5; g.stroke(); }
      dot(g, X(u), Y(u), 130, rgb(col), out);
      g.globalAlpha = out;
    }
    g.globalAlpha = 1;
  };
});

// ---------------------------------------------------------------- 12. what the giants asked for
scene("giants", 14, "zoom", (el, cue) => {
  const far0 = backdrop(el, "#4FC3F7"), say = [title(el, "Then we tuned it for giants.", 0.2, 13.8), sub(el, "In a mixture of experts, every word wakes its own. The engine and the planner had to follow.", 0.6, 13.8)];
  const G = [["×4.3", "one conversation in a giant", "21.7 → 5.0 ms a pass, two true-size layers", "measured"], ["×11", "eight conversations at once", "230 → 20 ms, places apart in memory", "measured"], ["÷2", "to deliver a word, 40 ms away", "88 → 43 ms: a link is kept warm", "measured"],
    ["×2.2", "direct links", "82 → 183 tokens per second, 40 machines", "simulated"], ["×1.3", "no guesses on a full line", "265 → 337 tokens per second", "simulated"], ["128", "conversations on one line", "a line carried 8 before", "in the code"]];
  const cards = G.map(([a, b, c, d], i) => { const e = box(el, `<b>${a}</b><h4>${b}</h4><span>${c}</span><small style="color:${d === "measured" ? PASS : MUTED}">${d}</small>`, 1 + i * 0.5, 13.8, {left: 113 + (i % 3) * 578, top: 270 + (i / 3 | 0) * 365, width: 548, height: 340}, [0, 100]); e.el.className = "huge gain"; return e; });
  G.forEach((_, i) => cue(1 + i * 0.5, "hit", 0.4)); cue(12.8, "riser", 1.2);
  return (t) => { far0(t); all(say, t); all(cards, t); };
});

// ---------------------------------------------------------------- 13. the economy
scene("economy", 18, "wipe", (el, cue) => {
  const far0 = backdrop(el, "#EDBE4F");
  const g = canvas(el), say = [title(el, "Paid for verified work. Nothing else.", 0.2, 9.6), sub(el, "The validator turns audited work into weights on chain. The chain pays the miners.", 0.6, 9.6),
    title(el, "A machine earns its own speed.", 10, 17.8), sub(el, "Share of the rewards against share of the computing power, on the six simulated machines.", 10.4, 17.8)];
  const node = (html, x, y, at, c, w = 380) => { const e = box(el, html, at, 9.6, {left: x - w / 2, top: y - 85, width: w, borderColor: c}); e.el.className = "node"; return {e, x, y, at, c}; };
  const NODES = [node("<b>Bittensor</b><span>emissions of the subnet</span>", 330, 420, 1, C.gold), node("<b>Customers</b><span>pay for tokens (planned)</span>", 330, 720, 1.5, C.card), node("<b>Subnet 733</b><span>validator: plans, checks, scores</span>", 960, 570, 2, C.gold, 440),
    node("<b>41 %</b><span>miners: the machines</span>", 1590, 350, 3, C.server), node("<b>41 %</b><span>validators and stakers</span>", 1590, 570, 3.5, C["mini-pc"]), node("<b>18 %</b><span>subnet owner</span>", 1590, 790, 4, C.workstation)];
  const EDGES = [[0, 2], [1, 2], [2, 3], [2, 4], [2, 5]], formula = box(el, "pay follows layers held &nbsp;×&nbsp; tokens kept, <b>once the audit passes</b>", 5, 9.6, {left: 0, width: W, textAlign: "center", top: 930, font: "700 46px/1.2 var(--sign)", color: C.ivory}); formula.el.className = "formula";
  const SH = [["Workstation", 39.3, 34.8, "workstation"], ["GPU server", 24.6, 26.1, "card"], ["Mini PC", 17.3, 17.4, "mini-pc"], ["CPU server", 8.6, 10.3, "server"], ["Old PC", 8.6, 8.7, "old-pc"], ["Old server", 1.6, 2.6, "old-server"]];
  const bars = SH.map(([n, p, c, k], i) => ({n: add(el, "div", "rowname", n, {top: 285 + i * 98}), a: add(el, "div", "bar", "", {left: 480, top: 288 + i * 98, height: 32, background: C[k]}), b: add(el, "div", "bar", "", {left: 480, top: 326 + i * 98, height: 16, background: "#5B6F8E"}), v: add(el, "div", "rowval", `${p.toFixed(1)} %`, {top: 278 + i * 98, fontSize: 44}), p, c, at: 10.75 + i * 0.25}));
  const key = box(el, "Coloured: rewards. Grey: computing power. <b>Splitting a machine in two earns nothing more.</b>", 12.5, 17.8, {left: 113, top: 915, font: "400 34px/1.3 var(--body)", color: C.ivory});
  const f1 = note(el, "Bittensor's default split of a subnet's emissions; an owner can change it within limits. On the testnet, points have no value.", 4, 9.6);
  NODES.forEach((n) => cue(n.at, "tick")); cue(5, "hit", 0.5); cue(9.75, "whoosh"); cue(10, "hit", 0.4); bars.forEach((b) => cue(b.at, "tick"));
  return (t) => { far0(t);
    all(say, t); NODES.forEach((n) => n.e.draw(t)); all([formula, key, f1], t); g.clearRect(0, 0, W, H);
    const o = 1 - seg(t, 9.5, 0.3); if (o > 0) EDGES.forEach(([a, b], j) => { const A = NODES[a], B = NODES[b], k = seg(t, Math.max(A.at, B.at), 0.6, E.io); if (k <= 0) return; const p = [A.x + (a === 2 ? 225 : 195), A.y], q = [B.x - (b === 2 ? 225 : 195), B.y], m = (p[0] + q[0]) / 2, at = (u) => { const v = 1 - u; return [v ** 3 * p[0] + 3 * v * v * u * m + 3 * v * u * u * m + u ** 3 * q[0], v ** 3 * p[1] + 3 * v * v * u * p[1] + 3 * v * u * u * q[1] + u ** 3 * q[1]]; };
      g.globalAlpha = o * 0.6; g.strokeStyle = a === 1 ? C.card : C.gold; g.setLineDash(a === 1 ? [10, 12] : []); g.lineWidth = 3; g.beginPath(); for (let u = 0; u <= k; u += 0.02) u ? g.lineTo(...at(u)) : g.moveTo(...p); g.stroke(); g.setLineDash([]);
      if (k >= 1) for (let s = 0; s < 4; s++) dot(g, ...at((t * 0.5 + s / 4 + j * 0.1) % 1), 60, a === 1 ? rgb(C.card) : GOLD, o); });
    const w = hold(t, 10.3, 17.8, 0.3); bars.forEach((b) => { const k = seg(t, b.at, 1); b.a.style.width = `${k * b.p * 28}px`; b.b.style.width = `${k * b.c * 28}px`; b.v.style.left = `${505 + k * Math.max(b.p, b.c) * 28}px`; [b.n, b.a, b.b, b.v].forEach((e) => e.style.opacity = w * clamp(k * 3)); });
  };
});

// ---------------------------------------------------------------- 14. who needs it
scene("uses", 14, "zoom", (el, cue) => {
  const g = new Glass(el), say = [title(el, "Who needs it?", 0.2, 13.8), sub(el, "Whoever wants a giant to stay open, and work that can wait a little.", 0.5, 13.8)];
  const U = [["Giants that vanish", "Together AI removed DeepSeek V4 Pro twice this year. Here, a model stays as long as machines hold it.", "workstation"], ["Work by the thousands", "Evaluate, label, extract, summarise overnight: many answers at once matter more than one very fast.", "card"], ["Owners of a large machine", "Alone, it cannot hold a giant. On a line, it earns, and its owner may use the giant it serves.", "mini-pc"], ["Programs that exist", "The API speaks OpenAI's language. A choice instead of a text takes one single pass.", "server"]];
  const cards = U.map(([a, b, c], i) => { const e = box(el, `<b style="color:${C[c]}">${a}</b><span>${b}</span>`, 1 + i * 0.75, 13.8, {left: 113 + (i % 2) * 860, top: 290 + (i / 2 | 0) * 340, width: 820, height: 310, borderColor: css(rgb(C[c]), 0.6)}, [i % 2 ? 120 : -120, 0]); e.el.className = "use"; return e; });
  cards.forEach((_, i) => cue(1 + i * 0.75, "hit", 0.35)); cue(12.6, "riser", 1.4);
  const foot = note(el, "Together AI: its public list of deprecations, read on 23 December 2026. No paying customer yet.", 4, 13.8);
  return (t) => { all(say, t); all(cards, t); foot.draw(t); const sp = flow(-1900, 1900, t, {every: 0.4, dur: 2, start: -2}), pl = [...Array(30).keys()].map((i) => ({x: line(i, 110, 30), h: 700, w: 420, th: 10, c: rgb("#5C7196"), a: 0.14})); pl.forEach((p) => p.lit = near(p, sp, 110) * 0.4); g.el.style.opacity = 0.5; g.draw({yaw: 0.7 + t * 0.02, pitch: 0.1, dist: 2500, cy: 600}, pl, sp); };
});

// ---------------------------------------------------------------- 15. next to Chutes
scene("chutes", 14, "zoom", (el, cue) => {
  const far0 = backdrop(el, "#5C7196");
  const say = [title(el, "Chutes scales up. BLIN scales out.", 0.2, 13.8), sub(el, "Chutes is the reference on Bittensor. We add machines that cannot hold a giant alone.", 0.6, 13.8)];
  const ROWS = [["", "Chutes, SN64", "BLIN, SN733"], ["A miner brings", "GPU servers with TDX CPUs", "one machine: workstation, card, mini PC"], ["A model runs on", "one miner's GPU server", "a line of strangers' machines"], ["Trust comes from", "hardware attestation", "computing the work again"], ["One person alone", "is answered faster", "waits for the internet between machines"], ["Best at", "live chat, today", "giants, for many people at once"]];
  const rows = ROWS.map((r, i) => { const e = add(el, "div", `vs${i ? "" : " head"}`, r.map((c) => `<div>${c}</div>`).join(""), {top: i ? 372 + (i - 1) * 116 : 280}); return {e, at: 0.9 + i * 0.75}; }), glowbar = add(el, "div", "", "", {position: "absolute", left: 1087, top: 262, width: 746, height: 700, borderRadius: "22px", border: `2px solid ${C.gold}`, background: "#EDBE4F14"});
  const foot = note(el, "Chutes: from its public miner documentation, December 2026. BLIN: what our code does today on testnet.", 5, 13.8);
  rows.forEach((r) => cue(r.at, "tick")); cue(5.5, "hit", 0.6);
  return (t) => { far0(t); all(say, t); foot.draw(t); rows.forEach((r) => { const k = seg(t, r.at, 0.6), o = seg(t, 13.8, 0.2); r.e.style.opacity = k * (1 - o); r.e.style.transform = `translateX(${(1 - k) * 120}px)`; }); const k = seg(t, 5.5, 0.6); glowbar.style.opacity = k * (1 - seg(t, 13.8, 0.2)); glowbar.style.transform = `scale(${lerp(1.08, 1, k)})`; };
});

// ---------------------------------------------------------------- 16. the end
scene("close", 14, "flash", (el, cue) => {
  const earth = add(el, "img", "", "", {position: "absolute", left: 0, top: 0, width: W, height: H, opacity: 0.5}); earth.src = REGION.lights; loading.push(earth.decode());
  const veil = add(el, "div", "layer", "", {background: "radial-gradient(75% 75% at 50% 50%, #060C16E6, #060C1666)"}), g = new Glass(el);
  const say = [new Words(el, "No machine is enough.", {...CENTER, y: 320, size: 150, at: 0.1, out: 3.7, step: 0.06}), new Words(el, "Thousands are.", {...CENTER, y: 490, size: 150, at: 1, out: 3.7, step: 0.06}),
    new Words(el, "B L I N", {...CENTER, y: 130, size: 300, at: 4, kind: "slam", dur: 0.4}), new Words(el, "Bittensor Lightweight Intelligence Network", {...CENTER, y: 480, size: 44, body: true, at: 4.5, color: MUTED})];
  const links = [["Website", "blin.garinio.com", C.gold], ["Code, open source", "github.com/AlexLeDevDu22/BLIN", C.ivory]].map(([a, b, c], i) => { const e = box(el, `<span>${a}</span><b style="color:${c}">${b}</b>`, 5 + i * 0.5, 99, {left: 360, top: 610 + i * 165, width: 1200}, [0, 60]); e.el.className = "link"; return e; });
  const net = box(el, "Subnet 733, Bittensor testnet", 6.5, 99, {left: 0, width: W, textAlign: "center", top: 965, font: "700 36px/1 var(--sign)", color: MUTED}), dark = add(el, "div", "layer", "", {background: "#060C16"});
  cue(0, "drop"); cue(2.8, "riser", 1.2); cue(4, "drop"); [5, 5.5].forEach((t) => cue(t, "hit", 0.4)); cue(11, "end");
  return (t) => { all(say, t); all(links, t); net.draw(t); earth.style.transform = `scale(${1.25 - t * 0.017})`; dark.style.opacity = seg(t, 12.6, 1.2, E.io);
    const sp = flow(-1900, 1900, t, {every: 0.5, dur: 1.8, start: 3}), a = seg(t, 4, 0.6), names = COLOURS, pl = [...Array(30).keys()].map((i) => ({x: line(i, 100, 30), y: (1 - a) * 500, h: 560, w: 420, th: 10, c: rgb(C[names[i / 5 | 0]]), a: 0.3 * a})); pl.forEach((p) => p.lit = near(p, sp, 110) * 0.6); g.el.style.opacity = 0.35; g.draw({yaw: 0.6 + t * 0.02, pitch: 0.1, dist: 2300, cy: 330}, pl, sp); };
});

// ---------------------------------------------------------------- the projector
const FILM = {scenes: [], cues: [], duration: 0};
const wipe = document.getElementById("wipe").getContext("2d"), flash = document.getElementById("flash");
async function load() {
  let at = 0;
  for (const s of SCENES) {
    Object.assign(s, {at, el: add(document.getElementById("film"), "div", "scene")});
    s.draw = s.build(s.el, (t, kind, v = 1) => FILM.cues.push({t: +(s.at + t).toFixed(3), kind, v}));
    if (s.enter !== "cut") FILM.cues.push({t: at - 0.3, kind: "whoosh", v: 1});
    FILM.scenes.push({id: s.id, at, d: s.d}); at += s.d;
  }
  FILM.duration = at; FILM.cues.sort((a, b) => a.t - b.t);
  await Promise.all(loading);
  return FILM;
}
const PANES = [...COLOURS, ...COLOURS.slice(0, 2)].map((n) => rgb(C[n]));
function drawWipe(u) {  // coloured glass sweeps across the screen; the cut is behind it, at u = 0
  wipe.clearRect(0, 0, W, H);
  if (Math.abs(u) >= 1) return;
  const w = W / 7, skew = 130;
  PANES.forEach((c, i) => {
    const x = (i - 0.5) * w - Math.sign(u) * Math.abs(u) ** 1.6 * W * (1.35 + 0.55 * noise(i + 2)) - skew / 2;
    wipe.beginPath(); wipe.moveTo(x, H); wipe.lineTo(x + skew, 0); wipe.lineTo(x + skew + w + 70, 0); wipe.lineTo(x + w + 70, H); wipe.closePath();
    const g = wipe.createLinearGradient(0, H, 0, 0); g.addColorStop(0, css(mix(c, [11, 21, 36], 0.62))); g.addColorStop(1, css(mix(c, [11, 21, 36], 0.18)));
    wipe.fillStyle = g; wipe.fill();
    wipe.beginPath(); wipe.moveTo(x, H); wipe.lineTo(x + skew, 0); wipe.lineWidth = 7; wipe.strokeStyle = css(mix(c, [255, 255, 255], 0.6)); wipe.stroke();
  });
}
async function seek(t) {
  loading = [];
  let u = 1, white = 0;
  SCENES.forEach((s, i) => {
    const q = t - s.at, on = q >= 0 && q < s.d, next = SCENES[i + 1];
    s.el.style.display = on ? "" : "none";
    if (s.enter === "wipe" && Math.abs(q) < 0.42) u = q / 0.42;
    if (s.enter === "flash" && q >= 0 && q < 0.7) white = (1 - q / 0.7) ** 2 * 0.8;
    if (!on) return;
    const a = s.enter === "zoom" ? 1 - seg(q, 0, 0.5) : 0, b = next?.enter === "zoom" ? seg(q, s.d - 0.3, 0.3, E.in) : 0;
    s.el.style.transform = a || b ? `scale(${1 + b * 0.9 + a * 0.3})` : ""; s.el.style.filter = a || b ? `blur(${(a + b) * 14}px)` : "";
    s.draw(q);
  });
  drawWipe(u);
  flash.style.background = C.ivory; flash.style.opacity = white;
  await Promise.all(loading);
}
