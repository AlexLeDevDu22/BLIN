"use strict";
// The film: every scene, its words, its camera, and what the music underlines. 120 beats a minute: a beat is 0.5 s, a bar
// 2 s, and every scene starts on a bar. FOOTAGE, MODELS, REGION and STEPS come from build.py. Every figure shown is
// measured, or says on screen that it is simulated, calculated or a test.

const SCENES = [], N = 24;
const scene = (id, d, enter, build) => SCENES.push({id, d, enter, build});
const CENTER = {x: 0, w: W, align: "center"};
const all = (list, t) => list.forEach((x) => x.draw(t));
const line = (i, u = 46, n = N) => (i - (n - 1) / 2) * u;
const MUTED = "#9DAEC4", PASS = "#5DD39E", FAIL = "#FF6363";
const KIND = {...C, "old-pc": "#5C82F5"};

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
    new Words(el, "397 billion parameters.", {...CENTER, y: 440, size: 170, at: 0.05, out: 1.75, step: 0.05, dur: 0.35, kind: "slam"}),
    new Words(el, "400 GB of memory.", {...CENTER, y: 440, size: 190, at: 2, out: 3.75, step: 0.05, dur: 0.35, kind: "slam"}),
    new Words(el, "It fits in none of your devices.", {...CENTER, y: 720, size: 118, at: 4, out: 5.75, step: 0.04, dur: 0.35}),
    new Words(el, "So we split it.", {...CENTER, y: 420, size: 230, at: 6, out: 9.5, step: 0.09, dur: 0.4, kind: "slam"})];
  const kinds = ["phone", "laptop", "raspberry-pi", "gaming-pc"], icons = kinds.map((n) => new Icon(el, n, 0, 0, 260, 0.8)), names = Object.keys(C).slice(0, 6);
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
    new Words(el, "A distributed inference engine,", {...CENTER, y: 700, size: 78, at: 0.75, step: 0.05}),
    new Words(el, "made of the devices people already own.", {...CENTER, y: 790, size: 78, at: 1.25, step: 0.05})];
  const pill = add(el, "div", "pill", "Bittensor testnet, subnet 733", {left: W / 2, top: 930}), names = Object.keys(C).slice(0, 6);
  cue(0, "drop"); cue(3, "hit", 0.5);
  return (t) => {
    all(say, t);
    const k = seg(t, 3, 0.5); pill.style.opacity = k; pill.style.transform = `translateX(-50%) scale(${lerp(1.5, 1, k)})`;
    const sparks = flow(-1900, 1900, t, {every: 0.25, dur: 1.6, start: -1.6}), plates = [...Array(36).keys()].map((i) => ({x: line(i, 88, 36), h: 620, w: 420, th: 10, c: rgb(C[names[(i / 6 | 0) % 6]]), a: 0.42}));
    plates.forEach((p) => p.lit = near(p, sparks, 110) * 0.7);
    g.el.style.opacity = 0.5; g.draw({yaw: 0.62 + t * 0.05, pitch: 0.1, dist: 2300 - t * 90, cy: 500}, plates, sparks, {floor: -330});
  };
});

// ---------------------------------------------------------------- 3. one token through the pipeline, followed by the camera
scene("pipeline", 18, "zoom", (el, cue) => {
  const g = new Glass(el), P = [["phone", 13, "iPhone"], ["raspberry-pi", 1, "Raspberry Pi"], ["laptop", 10, "Mac"]], gap = 230;
  const gi = (i) => i < 13 ? 0 : i < 14 ? 1 : 2, x = (i) => line(i) + (gi(i) - 1) * gap;
  const gates = [x(0) - 150, (x(12) + x(13)) / 2, (x(13) + x(14)) / 2, x(23) + 170];
  const say = [
    title(el, "Pipeline parallelism, over the internet.", 0.2, 5.6), sub(el, "24 transformer layers, cut into contiguous shards. Each device loads only its own weights.", 0.7, 5.6),
    title(el, "Only hidden states travel.", 6, 9.6), sub(el, "The weights and the attention cache never leave the device.", 6.4, 9.6),
    title(el, "The validator relays every hop.", 10, 13.6, {tint: {validator: C.gold}}), sub(el, "It times each device, keeps what goes in and out, and can recompute any shard.", 10.4, 13.6),
    title(el, "Then speculation: several tokens per trip.", 14, 17.8), sub(el, "The last device drafts with the model's own MTP head. The line verifies every draft in one pass.", 14.4, 17.8)];
  const card = (label, value, more, at, out, left) => box(el, `<small>${label}</small><b>${value}</b><span>${more}</span>`, at, out, {left, top: 806, width: 520}, [0, 50]);
  const cards = [card("hidden state", "1,024 values", "one vector per token", 6.5, 9.6, 113), card("on the wire", "int8, 1,088 bytes", "half of float16, one scale per 32 values", 7, 9.6, 700), card("same next token", "99.3 %", "against the full-precision model", 7.5, 9.6, 1287),
    card("every hop", "Timed", "on the validator's own clock", 10.5, 13.6, 113), card("relay", "18,000 hops / s", "on one CPU core, without decoding", 11, 13.6, 700), card("a silent device", "Left in 5 s", "the answer moves to another line", 11.5, 13.6, 1287)];
  cards.forEach((c) => c.el.className = "card");
  const labels = P.map(([n, k, name]) => add(el, "div", "label", `${name}<small>${k} layer${k > 1 ? "s" : ""}</small>`)), icons = P.map(([n]) => new Icon(el, n, 0, 0, 96, 1));
  const drafts = ["The", " sky", " is", " blue"].map((w, i) => box(el, w.trim(), 14.75 + i * 0.25, 17.8, {left: 600 + i * 190, top: 850, padding: "16px 34px", borderRadius: "14px", border: `2px solid ${i ? PASS : C.ivory}`, color: i ? PASS : C.ivory, font: "700 54px/1.1 var(--sign)"}, [120, 0]));
  const legend = box(el, "white: computed &nbsp; <b style='color:#5DD39E'>green: drafted, then verified in the same trip</b>", 15.75, 17.8, {left: 0, width: W, textAlign: "center", top: 962, font: "400 30px/1.3 var(--body)", color: MUTED});
  cue(0.2, "hit", 0.5); [1, 1.25, 1.5].forEach((t) => cue(t, "tick")); [6, 10, 14].forEach((t) => { cue(t - 0.25, "whoosh"); cue(t, "hit", 0.5); }); [14.75, 15, 15.25, 15.5].forEach((t) => cue(t, "tick"));
  return (t) => {
    all(say, t); all(cards, t); all(drafts, t); legend.draw(t);
    const plates = [], sparks = flow(gates[0] - 260, gates[3] + 300, t, {every: t < 14 ? 1 : 0.5, dur: 1.9, start: -1});
    if (t > 14) for (const s of [...sparks]) for (let k = 1; k < 4; k++) sparks.push({...s, x: s.x - k * 62, c: rgb(PASS), size: 130, tail: 0});
    for (let i = 0; i < N; i++) { const k = seg(t, 0.1 + i * 0.03, 0.6, E.back); plates.push({x: x(i), y: (1 - k) * 700, h: 330, w: 240, c: rgb(C[P[gi(i)][0]]), a: clamp(k * 2)}); }
    gates.forEach((gx, j) => { const k = seg(t, 1 + j * 0.12, 0.6, E.back); plates.push({x: gx, y: (1 - k) * 600, h: 430, w: 320, c: GOLD, gate: true, a: clamp(k * 3)}); });
    plates.forEach((p) => p.lit = near(p, sparks, p.gate ? 60 : 70));
    const mid = (gates[1] + gates[2]) / 2;
    const cam = {f: 2200, yaw: keys([[0, 1.0], [2, 0.6], [5.6, 0.52], [6.8, 0.95], [9.6, 0.8], [10.8, 0.4], [13.6, 0.5], [14.8, 0.62], [18, 0.5]], t), pitch: keys([[0, 0.1], [6, 0.13], [7, 0.05], [10, 0.16], [18, 0.15]], t),
      dist: keys([[0, 2100], [2, 3300], [5.6, 3150], [6.8, 1950], [9.6, 1800], [10.8, 2050], [13.6, 1900], [14.8, 3250], [18, 3000]], t), x: keys([[0, -600], [2, 0], [5.6, 0], [6.8, gates[1] - 40], [9.6, gates[2]], [10.8, mid], [13.6, mid], [14.8, 0]], t), cy: keys([[0, 540], [5.6, 540], [6.8, 545], [9.6, 545], [10.8, 560], [18, 540]], t)};
    g.draw(cam, plates, sparks, {floor: -185});
    const wide = hold(t, 1.8, 5.6, 0.4);
    P.forEach((_, j) => { const m = j === 0 ? x(6) : j === 1 ? x(13) : (x(14) + x(23)) / 2, p = g.project(cam, m, -190, 120); icons[j].draw({drawn: wide, a: wide, x: p[0], y: 810}); Object.assign(labels[j].style, {left: `${p[0]}px`, top: "866px", opacity: wide}); });
  };
});

// ---------------------------------------------------------------- 4. the planner
const PLAN = [  // docs/perf/09-conversation-cache.json: device, first and last layer, ms per layer, MiB lent, line
  ["laptop", 0, 13, 1.81, 973, 0], ["gaming-pc", 13, 24, 1.38, 973, 0],
  ["pi-zero", 0, 2, 9.7, 578, 1], ["raspberry-pi", 2, 14, 2.8, 973, 1], ["tablet", 14, 23, 4.36, 730, 1], ["phone", 23, 24, 2.35, 790, 1]];
scene("planner", 14, "zoom", (el, cue) => {
  const g = new Glass(el), say = [title(el, "The orchestrator measures, then cuts.", 0.2, 5.6), sub(el, "Time per layer, round trip, upload and memory of every device: measured, never declared.", 0.6, 5.6),
    title(el, "Every device gets the layers it can carry.", 6, 13.8), sub(el, "Water-filling: all the stages of a line should take the same time. Memory is a hard limit.", 6.4, 13.8)];
  const nice = {laptop: "Laptop", "gaming-pc": "Gaming PC", "pi-zero": "Pi Zero", "raspberry-pi": "Raspberry Pi 5", tablet: "Tablet", phone: "Phone"};
  const cards = PLAN.map(([n, , , ms, mib], i) => ({e: add(el, "div", "stat", `<h3 style="color:${C[n]}">${nice[n]}</h3><p><b>${ms.toFixed(1)}</b> ms per layer</p><p><b>${mib}</b> MiB lent</p>`), icon: new Icon(el, n, 0, 0, 104, 1), i}));
  const facts = [box(el, "<b>203</b> ways to group these six devices", 8, 13.8, {left: 113, top: 985}), box(el, "<b>1</b> plan found: the best of them all", 9, 13.8, {left: 745, top: 985}), box(el, "<b>99 %</b> of a full search, at 500", 10, 13.8, {left: 1360, top: 985})];
  facts.forEach((f) => f.el.className = "fact");
  const tag0 = PLAN.map(([n, a, b]) => add(el, "div", "label", `${nice[n]}<small>${b - a} layer${b - a > 1 ? "s" : ""}</small>`, {fontSize: 28}));
  PLAN.forEach((_, i) => cue(0.5 + i * 0.25, "tick")); cue(5.7, "whoosh"); cue(6, "hit", 0.7); [8, 9, 10].forEach((t) => cue(t, "hit", 0.35));
  return (t) => {
    all(say, t); all(facts, t);
    cards.forEach(({e, icon, i}) => { const k = seg(t, 0.5 + i * 0.25, 0.6, E.back), o = seg(t, 5.5, 0.4, E.in), px = 113 + (i % 3) * 580, py = 300 + (i / 3 | 0) * 340; e.style.opacity = clamp(k) * (1 - o); e.style.transform = `translate(${px}px, ${py + (1 - k) * 90 + o * 160}px) scale(${1 - o * 0.3})`; icon.draw({drawn: k, a: clamp(k) * (1 - o), x: px + 90, y: py + 140 + (1 - k) * 90 + o * 160}); });
    const plates = [], sparks = [], cam = {f: 2300, yaw: lerp(0.75, 0.42, seg(t, 5.6, 2, E.soft)) + (t - 6) * 0.008, pitch: 0.17, dist: lerp(4600, 3650, seg(t, 5.6, 1.6)), cy: 545};
    if (t > 5.4) {
      const Y = [255, -255], X = (l, j) => line(l) + j * 95;
      for (const z of [0, 1]) sparks.push(...flow(-1000, 1000, t, {every: z ? 0.75 : 0.4, dur: z ? 2.3 : 1.3, start: 6.6, y: Y[z]}));
      let j = 0, prev = -1;
      PLAN.forEach(([n, a, b, , , l], d) => { j = l === prev ? j + 1 : 0; prev = l; const off = j - (l ? 1.5 : 0.5); for (let i = a; i < b; i++) { const k = seg(t, 5.6 + d * 0.1 + (i - a) * 0.03, 0.7, E.back); plates.push({x: X(i, off), y: Y[l] + (1 - k) * 500, z: (1 - k) * 900, h: 290, w: 220, c: rgb(C[n]), a: clamp(k * 2), l}); }
        const p = g.project(cam, (X(a, off) + X(b - 1, off)) / 2, Y[l] - 165, 110), k = seg(t, 6.8 + d * 0.1, 0.5); Object.assign(tag0[d].style, {left: `${p[0]}px`, top: `${p[1] + 6}px`, opacity: k * (1 - seg(t, 13.8, 0.2))}); });
      plates.forEach((p) => p.lit = near(p, sparks.filter((s) => s.y === (p.l ? -255 : 255))));
    } else tag0.forEach((e) => e.style.opacity = 0);
    g.draw(cam, plates, sparks);
  };
});

// ---------------------------------------------------------------- 5. a device dies in the middle of an answer
scene("failover", 14, "zoom", (el, cue) => {
  const g = canvas(el), say = [title(el, "A device goes silent, mid-answer.", 0.2, 5.8), sub(el, "No goodbye: its network freezes. Each side pings the other every 2 seconds.", 0.6, 5.8),
    title(el, "The answer does not stop.", 7, 13.8), sub(el, "It resumes on another line from the last token. The lost attempt is not paid.", 7.4, 13.8)];
  const V = [960, 600], A = [["laptop", 480, 420], ["phone", 1440, 420]], B = [["gaming-pc", 480, 800], ["raspberry-pi", 1440, 800]];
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
    // the validator pings the silent phone: rings go out, nothing comes back
    const v = P(V); if (dead && !moved) for (let r = 0; r < 3; r++) { const q = (t - 3 - r) / 1.2; if (q > 0 && q < 1) { g.beginPath(); g.arc(...v, 60 + q * 420, 0, 7); g.strokeStyle = css(rgb(FAIL), 0.6 * (1 - q)); g.lineWidth = 4; g.stroke(); } }
    const boom = seg(t, ON, 0.9, E.soft); if (t > ON && boom < 1) { g.beginPath(); g.arc(...v, 60 + boom * 900, 0, 7); g.strokeStyle = css(GOLD, 0.8 * (1 - boom)); g.lineWidth = 8; g.stroke(); }
    dot(g, ...v, 260, GOLD, 0.5); g.beginPath(); g.arc(...v, 58 * z, 0, 7); g.fillStyle = "#0B1524"; g.fill(); g.strokeStyle = C.gold; g.lineWidth = 8; g.stroke();
    g.beginPath(); g.moveTo(v[0] - 24, v[1]); g.lineTo(v[0] - 6, v[1] + 19); g.lineTo(v[0] + 26, v[1] - 19); g.lineCap = "round"; g.lineWidth = 10; g.stroke();
    [...A, ...B].forEach(([n, x, y], i) => { const p = P([x, y]), gone = i === 1 && dead, act = (i < 2) !== moved; dot(g, ...p, 330, gone ? rgb(FAIL) : rgb(C[n]), gone ? 0.25 : act ? 0.45 : 0.15); icons[i].el.style.setProperty("--c", gone ? FAIL : C[n]); icons[i].draw({x: p[0], y: p[1], s: z, a: gone ? lerp(1, 0.3, seg(t, OFF, 0.5)) : act ? 1 : 0.45, rot: gone && t < OFF + 0.4 ? Math.sin(t * 70) * 5 : 0}); });
    clock.style.opacity = dead && !moved ? 1 : 0; clock.style.left = `${P([1440, 0])[0]}px`; clock.textContent = `${Math.min(5.2, (t - OFF) * 1.3).toFixed(1)} s`;
    spans.forEach((s, i) => { const k = seg(t, at[i], 0.3); s.style.opacity = t > at[i] ? k : 0; s.style.color = i < 8 ? C.laptop : C["gaming-pc"]; });
  };
});

// ---------------------------------------------------------------- 6. the cheater
scene("cheat", 14, "zoom", (el, cue) => {
  const g = new Glass(el), say = [title(el, "Trust nobody. Recompute.", 0.2, 5.6), sub(el, "The validator kept what went in. It replays a random shard and compares the logits.", 0.6, 5.6),
    title(el, "A cheater earns nothing.", 7.5, 13.8, {tint: {nothing: FAIL}}), sub(el, "Pay waits for a passed audit. A failed one means a ban, and a weight of zero on chain.", 7.9, 13.8)];
  const honest = [-5.53, 0.29, -1.68, -3.48, -3.41, -1.90, -2.80, 0.46], lies = [14.0, 13.1, 12.8, 12.7, 11.3, 11.0, 11.0, 10.8];  // filmed on the Docker network
  const cell = (v, r, i, c) => add(el, "div", "cell", v.toFixed(r ? 1 : 2).replace("-", "−"), {left: 760 + i * 128, top: 690 + r * 92, color: c});
  const rows = [honest.map((v, i) => cell(v, 0, i, C.gold)), lies.map((v, i) => cell(v, 1, i, C.ivory))];
  const heads = [box(el, "Validator, recomputed", 1.5, 13.8, {left: 113, top: 700, font: "700 38px/1.2 var(--sign)", color: C.gold}), box(el, "Miner, claimed", 1.75, 13.8, {left: 113, top: 792, font: "700 38px/1.2 var(--sign)", color: C.ivory})];
  const stamp = add(el, "div", "stamp", "AUDIT FAILED"), facts = [box(el, "Caught in <b>172 s</b> on our test", 9, 13.8, {left: 113, top: 930}), box(el, "Honest devices accused: <b>0</b>", 9.5, 13.8, {left: 760, top: 930}), box(el, "Unpaid probation: <b>3 audits</b>", 10, 13.8, {left: 1310, top: 930})];
  facts.forEach((f) => f.el.className = "fact");
  honest.forEach((_, i) => cue(2 + i * 0.25, "tick")); cue(4, "riser", 2); cue(6, "fail"); cue(7.5, "hit", 0.7); [9, 9.5, 10].forEach((t) => cue(t, "tick"));
  return (t) => {
    all(say, t); all(heads, t); all(facts, t);
    rows.forEach((r, k) => r.forEach((c, i) => { const q = seg(t, 2 + i * 0.25 + k * 0.1, 0.35), bad = k && t > 4.25 + i * 0.12; c.style.opacity = q; c.style.transform = `translateY(${(1 - q) * 30}px)`; if (k) { c.style.color = bad ? FAIL : C.ivory; c.style.borderColor = bad ? FAIL : "#2C4162"; } }));
    const st = seg(t, 6, 0.3, E.back), out = seg(t, 6.6, 1.4, E.in); stamp.style.opacity = t > 6 ? 1 - seg(t, 7.2, 0.3) : 0; stamp.style.transform = `translate(-50%, -50%) rotate(-7deg) scale(${lerp(2.6, 1, st)})`;
    const names = ["laptop", "cheater", "phone"], plates = [], sparks = [...flow(-800, 800, t, {every: 0.5, dur: 1.5, stop: 5.6}), ...flow(-800, 800, t, {every: 0.5, dur: 1.5, start: 8.4})], shut = seg(t, 7.4, 0.9, E.io);
    for (let i = 0; i < N; i++) { const k = i / 8 | 0, bad = k === 1, c = bad ? mix(rgb(C.cheater), rgb(FAIL), seg(t, 4.3, 1)) : rgb(C[names[k]]); plates.push({x: line(i) + (k - 1) * 90 * (1 - shut) - (k - 1) * shut * 180, y: bad ? -out * 900 : 0, z: bad ? out * 700 : 0, h: 300, w: 220, c, a: bad ? 1 - out : 1}); }
    const scan = hold(t, 1.6, 5.4, 0.3); if (scan > 0.01) plates.push({x: Math.sin((t - 1.6) * 1.65) * 200, h: 440, w: 330, c: GOLD, gate: true, lit: 0.6, a: scan});
    plates.forEach((p) => p.lit = Math.max(p.gate ? 0.5 : 0, near(p, sparks)));
    g.draw({f: 2200, yaw: keys([[0, 0.8], [2, 0.55], [6, 0.62], [14, 0.4]], t), pitch: 0.12, dist: keys([[0, 3400], [2, 2900], [5.8, 2450], [6.3, 2750], [14, 2600]], t), cy: 450}, plates, sparks);
  };
});

// ---------------------------------------------------------------- 7. from one line to the Earth
scene("scale", 22, "zoom", (el, cue) => {
  const earth = add(el, "img", "", "", {position: "absolute", left: 0, top: 0, width: W, height: H, transformOrigin: `${REGION.from[0]}px ${REGION.from[1]}px`}); earth.src = REGION.lights; loading.push(earth.decode());
  const g = canvas(el), veil = add(el, "div", "layer", "", {background: "linear-gradient(#060C16FF, #060C16E6 17%, #060C1600 32%, #060C1600 72%, #060C16F2 90%)"});
  const say = [title(el, "One line.", 0.3, 3.4), sub(el, "A few devices, together, hold one whole model.", 0.6, 3.4), title(el, "One region: 488 devices, one relay.", 4, 8.8), sub(el, "Lines form, tokens flow, the validator audits. The real planner and router, on a virtual clock.", 4.4, 8.8),
    title(el, "Cheaters light up. They get cut off.", 9, 12.8, {tint: {Cheaters: FAIL}}), title(el, "Then a million devices.", 13.5, 21.8), sub(el, "Every light computes a part of the model. No device ever talks to the whole network.", 14, 21.8)];
  const nums = [["2,097", "regions"], ["5.9 million", "users at once"], ["29 million", "tokens per second"]].map(([a, b], i) => { const e = box(el, `<b>${a}</b><span>${b}</span>`, 15.5 + i * 0.5, 21.8, {left: 113 + i * 560, top: 868}); e.el.className = "big"; return e; });
  const sim = box(el, "Simulation", 4, 21.8, {right: 90, top: 60, padding: "10px 24px", border: `2px solid ${MUTED}`, borderRadius: "99px", color: MUTED, font: "700 28px/1.2 var(--sign)"}, [0, 0]);
  const far = REGION.xy.map(([x, y]) => Math.hypot(x, y)).sort((a, b) => a - b), R = far[Math.floor(far.length * 0.97)];
  const pos = REGION.xy.map(([x, y], i) => { const d = Math.hypot(x, y) || 1, a = Math.atan2(y, x) + (noise(i) - 0.5) * 0.5, r = Math.sqrt(Math.min(1, d / R)) * 0.92 + noise(i + 900) * 0.08; return [Math.cos(a) * r, -Math.sin(a) * r]; });
  for (const [k, half] of [[0, 850], [1, 385]]) { const v = pos.map((p) => p[k]), lo = Math.min(...v), hi = Math.max(...v); pos.forEach((p) => p[k] = ((p[k] - lo) / (hi - lo) * 2 - 1) * half); }  // the region fills the screen
  const hub = [0, 1].map((k) => { const v = pos.map((p) => p[k]).sort((a, b) => a - b); return v[v.length >> 1]; });
  const LINES = REGION.lines.map((l) => l.map((p) => Array.isArray(p) ? p[0] : p)), first = LINES.reduce((b, l, i) => l.length === 3 && Math.hypot(...pos[l[0]]) < 420 && b < 0 ? i : b, -1), home = LINES[Math.max(0, first)], c0 = [0, 1].map((k) => home.reduce((s, i) => s + pos[i][k], 0) / home.length);
  const bad = LINES.map((l, i) => i).filter((i) => i % 29 === 7).slice(0, 6), badDev = new Map(bad.map((l, k) => [LINES[l][0], 9.2 + k * 0.4]));
  const span = Math.max(...home.map((i) => Math.abs(pos[i][0] - c0[0]) / 620, 0), ...home.map((i) => Math.abs(pos[i][1] - c0[1]) / 270)), z0 = -Math.log(span);
  const nice = {"gaming-pc": "Gaming PC", laptop: "Laptop", "raspberry-pi": "Raspberry Pi", phone: "Phone", tablet: "Tablet", "old-pc": "Old PC"}, tags = home.map((i) => add(el, "div", "label", nice[REGION.kinds[i]])), marks = home.map((i) => new Icon(el, GLYPHS[REGION.kinds[i]] ? REGION.kinds[i] : "gaming-pc", 0, 0, 130, 1));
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
      const hit = badDev.get(i), red = hit && t > hit, gone = hit ? seg(t, hit + 0.9, 0.5) : 0, p = at(i), c = red ? rgb(FAIL) : rgb(KIND[k]), r = (red ? 9 : 5) * w * on * (1 - gone);
      dot(g, ...p, r * 7, c, a * 0.5); g.globalAlpha = a; g.fillStyle = css(mix(c, [255, 255, 255], 0.25)); g.beginPath(); g.arc(...p, Math.max(0, r), 0, 7); g.fill();
      if (red) { const q = (t - hit) / 0.9; if (q < 1) { g.globalAlpha = a * (1 - q); g.strokeStyle = FAIL; g.lineWidth = 3; g.beginPath(); g.arc(...p, 10 + q * 60, 0, 7); g.stroke(); } }
    });
    tags.forEach((e, k) => { const p = at(home[k]); Object.assign(e.style, {left: `${p[0]}px`, top: `${p[1] + 34}px`, opacity: hold(t, 0.5 + k * 0.3, 3.2, 0.3)}); marks[k].draw({x: p[0], y: p[1] - 90, drawn: seg(t, 0.4 + k * 0.3, 0.5), a: hold(t, 0.4 + k * 0.3, 3.2, 0.3)}); });
    g.globalAlpha = a * seg(t, 4, 1); g.fillStyle = "#0B1524"; g.strokeStyle = C.gold; g.lineWidth = 5; g.beginPath(); g.arc(...relay, 17 * Math.min(w, 1.2), 0, 7); g.fill(); g.stroke(); g.globalAlpha = 1;
  };
});

// ---------------------------------------------------------------- 8. the apps, three real devices
scene("apps", 22, "wipe", (el, cue) => {
  const g = new Glass(el), say = [title(el, "It already runs. On your devices.", 0.2, 7.6), sub(el, "One tap or one command. The same engine, the same proof, the same subnet.", 0.6, 7.6),
    new Words(el, "One line.\nThree real devices.", {x: 113, y: 180, w: 1000, size: 112, at: 8.3, out: 21.8, step: 0.06}), sub(el, "Filmed on the iPhone, live on the Bittensor testnet.", 9, 21.8, {y: 440, w: 950})];
  const mac = new Phone(el, "phone", [[0, "work", 0], [8, "work", 8]], "mac wide"), dir = FOOTAGE.clients.dir;
  const cli = add(el, "div", "shot", `<div class="term"><img src="${dir}/terminal.svg"></div>`), tm = cli.firstChild;
  const phone = new Phone(el, "iphone", [[0, "join", -1], [2, "join", 1], [5, "ready", 0], [8, "work", 1], [9.5, "network", 0], [14.9, "network", 4.8], [15, "network", 8.9], [22, "network", 15.9]]);
  const labels = [["iOS", 330, "#FF9A5A"], ["macOS", 960, "#A98BF5"], ["Linux", 1580, "#6CCB6A"]].map(([n, x, c], i) => box(el, n, 1 + i * 0.5, 7.5, {left: x, top: 960, transform: "translateX(-50%)", font: "700 60px/1 var(--sign)", color: c}));
  const parts = [["phone", "iPhone 15", "13 layers"], ["raspberry-pi", "Raspberry Pi 5", "1 layer"], ["laptop", "MacBook Air M5", "10 layers and the output"]].map(([n, a, b], i) => { const e = box(el, `<b>${a}</b><span>${b}</span>`, 10 + i * 0.5, 21.8, {left: 230, top: 560 + i * 118}, [-60, 0]); e.el.className = "big small"; return {e, ic: new Icon(el, n, 160, 604 + i * 118, 84, 1), at: 10 + i * 0.5}; });
  const live = box(el, "<b>9,001</b> audits passed, <b>0</b> cheaters, live on screen", 13, 21.8, {left: 113, top: 945}); live.el.className = "fact";
  const src = `${FOOTAGE.clients.dir}/terminal.svg`; loading.push(new Promise((r) => { const i = new Image(); i.onload = i.onerror = r; i.src = src; }));
  [0.5, 1, 1.5].forEach((t) => cue(t, "hit", 0.45)); cue(7.6, "whoosh"); cue(8.3, "drop"); [10, 10.5, 11, 13].forEach((t) => cue(t, "tick"));
  return (t) => {
    all(say, t); all(labels, t); live.draw(t);
    parts.forEach(({e, ic, at}) => { e.draw(t); ic.draw({drawn: seg(t, at, 0.5), a: hold(t, at, 21.8, 0.3)}); });
    const go = seg(t, 7.5, 1.3, E.io), a = seg(t, 0.4, 1), b = seg(t, 0.8, 1), c = seg(t, 1.2, 1), drift = Math.sin(t * 0.7) * 6;
    phone.draw(t, {x: lerp(330, 1500, go), y: lerp(1500, 610, a) - 70 * go + drift, ry: lerp(16, -9 + (t - 8) * 0.5, go), s: lerp(0.68, 1.02, go)});
    mac.body.style.opacity = tm.style.opacity = 1 - go; phone.el.style.zIndex = 2;
    mac.draw(Math.min(t, 8), {x: 960, y: lerp(1500, 590, b) - drift + go * 200, s: 0.56 * (1 - go * 0.3)});
    tm.style.transform = `translate(${1580}px, ${lerp(1500, 590, c) + drift + go * 200}px) translate(-50%, -50%) rotateY(-16deg) scale(${1 - go * 0.3})`;
    const sp = flow(-1600, 1600, t, {every: 0.5, dur: 2, start: -2}), pl = [...Array(30).keys()].map((i) => ({x: line(i, 110, 30), h: 560, w: 420, th: 10, c: rgb(["#FF9A5A", "#6CCB6A", "#A98BF5"][i / 10 | 0]), a: 0.16})); pl.forEach((p) => p.lit = near(p, sp, 110) * 0.5); g.el.style.opacity = 0.5 - 0.34 * go; g.draw({yaw: 0.8, pitch: 0.1, dist: 2600, cy: 620}, pl, sp);
  };
});

// ---------------------------------------------------------------- 9. real answers, on real devices
scene("results", 10, "zoom", (el, cue) => {
  const far0 = backdrop(el, "#4FC3F7");
  const say = [title(el, "Two devices. One home internet line.", 0.2, 9.8), sub(el, "MacBook Air M5 and Raspberry Pi 5, 15 ms apart, 1.2 GB lent by each. Qwen3.5-0.8B, 8 bits.", 0.6, 9.8)];
  const R = [["Edit a file", 123.3, C["gaming-pc"]], ["Extract a list", 73.6, C.phone], ["Write code", 39.4, C["raspberry-pi"]], ["Reasoning", 38.5, C.tablet], ["Summary", 36.5, C.laptop], ["Chat", 28.4, C.gold]];
  const rows = R.map(([n, v, c], i) => ({n: add(el, "div", "rowname", n, {top: 290 + i * 108}), b: add(el, "div", "bar", "", {left: 480, top: 300 + i * 108, height: 58, background: `linear-gradient(90deg, ${css(rgb(c), 0.35)}, ${c})`}), v: add(el, "div", "rowval", "", {top: 292 + i * 108}), val: v, at: 1 + i * 0.25}));
  const unit = box(el, "tokens per second, one user", 1, 9.8, {left: 1000, top: 925, font: "400 30px/1.2 var(--body)", color: MUTED});
  const foot = note(el, "Measured on 19 December 2026, local chain, one run per question. Then the link froze: that is how we found, and fixed, the 38 s wait.", 2, 9.8);
  R.forEach((_, i) => cue(1 + i * 0.25, "tick")); cue(2.75, "hit", 0.5);
  return (t) => { far0(t); all(say, t); unit.draw(t); foot.draw(t); rows.forEach((r) => { const k = seg(t, r.at, 1.5), o = clamp(k * 3); r.b.style.width = `${k * r.val * 9}px`; r.b.style.boxShadow = `0 0 ${30 + 12 * Math.sin(t * 6 + r.at * 9)}px #ffffff22`; r.v.style.left = `${505 + k * r.val * 9}px`; r.v.textContent = (r.val * k).toFixed(0); r.n.style.opacity = r.v.style.opacity = o; }); };
});

// ---------------------------------------------------------------- 10. the same question, before and after
scene("race", 14, "zoom", (el, cue) => {
  const far0 = backdrop(el, "#EDBE4F");
  const say = [title(el, "Same devices. Same question. Real speed.", 0.2, 13.8), sub(el, "A Python file to edit, on the six-device network, played back at the speed that was measured.", 0.6, 13.8)];
  const T0 = 1.5, sides = RACE.map((r, i) => { const e = add(el, "div", "code", `<h3>${i ? "Today" : "The start"}</h3><pre></pre>`, {left: 113 + i * 860, top: 262, width: 834, height: 650, borderColor: i ? C.gold : "#2C4162"}), v = add(el, "div", "rowval", "", {left: 135 + i * 860, top: 925, fontSize: 56, color: i ? C.gold : MUTED}), body = r.text.replace(/^```python\n/, "").replace(/\n\n\n/g, "\n\n"); return {e, v, r, body, pre: e.querySelector("pre"), end: T0 + r.ttft_ms / 1000 + (r.tokens - 1) / r.decode_tok_s}; });
  cue(T0, "drop"); cue(sides[1].end, "hit", 0.9); if (sides[0].end < 13.5) cue(sides[0].end, "tick");
  return (t) => { far0(t); all(say, t); sides.forEach((s, i) => { const k = seg(t, 0.7 + i * 0.2, 0.6), o = 1 - seg(t, 13.8, 0.2), done = clamp((t - T0 - s.r.ttft_ms / 1000) * s.r.decode_tok_s / (s.r.tokens - 1)); s.e.style.opacity = s.v.style.opacity = k * o; s.e.style.transform = `translateY(${(1 - k) * 60}px)`; s.e.style.boxShadow = i && done >= 1 ? `0 0 ${80 * Math.exp(-(t - s.end) * 1.5) + 24}px ${C.gold}66` : "";
    s.pre.textContent = s.body.slice(0, Math.floor(done * s.body.length)) + (done < 1 && t > T0 ? "\u2588" : ""); s.v.textContent = `${s.r.decode_tok_s.toFixed(0)} tok/s, ${done < 1 ? "" : "done in "}${clamp(t - T0, 0, s.end - T0).toFixed(1)} s`; }); };
});

// ---------------------------------------------------------------- 11. nine optimisations, one by one
scene("speed", 22, "wipe", (el, cue) => {
  const far0 = backdrop(el, "#5C7196");
  const g = canvas(el), say = [title(el, "Nine optimizations, measured one by one.", 0.2, 15.4), sub(el, "Same six devices, same ten questions, before and after each step.", 0.6, 15.4), title(el, "Same devices. Same answers. Faster.", 16, 21.8)];
  const X0 = 190, X1 = 1330, Y0 = 860, Y1 = 330, X = (i) => lerp(X0, X1, i / 9), at = (i) => 1 + i * 1.5, name = add(el, "div", "t", "", {left: 1390, top: 330, width: 470, fontSize: 62}), why = add(el, "div", "t b", "", {left: 1392, top: 500, width: 440, fontSize: 32, color: MUTED});
  const WHY = ["The code of 18 December.", "Water-filling, memory limits, an express line for the first users.", "Our own matrix kernels for the small batches of this network.", "The model's own multi-token head drafts, the line verifies in one trip.", "Copies what already stands in the text. Twice as fast on an edit.", "Picks the number of drafts before each trip, from their confidence.", "Hidden states in half the bytes, one scale for 32 values.", "Long prompts advance in pieces, on several devices at once.", "Questions that wait for a device are computed together.", "A follow-up question only has its new words read."];
  const n1 = add(el, "div", "num", "", {left: 1390, top: 690, fontSize: 110, color: C.gold}), n2 = add(el, "div", "num", "", {left: 1390, top: 840, fontSize: 110, color: C["gaming-pc"]}), l1 = add(el, "div", "t b", "tok/s, one user", {left: 1610, top: 738, fontSize: 28}), l2 = add(el, "div", "t b", "tok/s, network full", {left: 1610, top: 888, fontSize: 28});
  const BIG = [["×2.8", "one user", "9.5 to 27 tok/s"], ["×2.6", "network full", "56 to 147 tok/s"], ["÷4.7", "first word, 500-word question", "4.1 s to 0.87 s"], ["÷14", "next question of a chat", "2.6 s to 0.18 s"]].map(([a, b, c], i) => { const e = box(el, `<b>${a}</b><h4>${b}</h4><span>${c}</span>`, 16.25 + i * 0.25, 21.8, {left: 113 + i * 432, top: 330, width: 400}, [0, 120]); e.el.className = "huge"; return e; });
  const effort = box(el, "One second of computing made <b>12.6</b> tokens. Now it makes <b>31.3</b>.", 18, 21.8, {left: 113, top: 800}); effort.el.className = "fact";
  const foot = note(el, "Docker network of six simulated devices, real engine, timings calibrated on a Raspberry Pi 5 and an M5. Every figure is in docs/PERFORMANCE.md.", 1, 21.8);
  STEPS.forEach((_, i) => cue(at(i), "hit", i ? 0.4 : 0.3)); cue(14.6, "riser", 1.4); cue(16, "drop"); [16.5, 16.75, 17].forEach((t) => cue(t, "tick"));
  return (t) => { far0(t);
    all(say, t); all(BIG, t); effort.draw(t); foot.draw(t); g.clearRect(0, 0, W, H);
    const out = 1 - seg(t, 15.4, 0.4, E.in), u = keys([[at(0), 0], ...STEPS.slice(1).flatMap((_, i) => [[at(i + 1) - 0.9 + 0.5, i], [at(i + 1) + 0.35, i + 1, E.io]])], t), i = clamp(Math.floor((t - 1) / 1.5), 0, 9), k = seg(t, at(i), 0.4), val = (s, c) => { const a = Math.floor(s), b = Math.min(9, a + 1); return lerp(STEPS[a][c], STEPS[b][c], s - a); };
    [name, why, n1, n2, l1, l2].forEach((e) => e.style.opacity = t < 1 ? 0 : out); g.globalAlpha = out;
    name.textContent = STEPS[i][0]; name.style.opacity = out * (t < 1 ? 0 : k); name.style.transform = `translateX(${(1 - k) * 60}px)`; why.textContent = WHY[i]; why.style.opacity = out * (t < 1 ? 0 : k);
    n1.textContent = val(u, 1).toFixed(0); n2.textContent = val(u, 2).toFixed(0);
    g.strokeStyle = "#2C4162"; g.lineWidth = 2; for (let r = 0; r < 4; r++) { const y = lerp(Y0, Y1, r / 3); g.beginPath(); g.moveTo(X0, y); g.lineTo(X1, y); g.stroke(); }
    g.font = "400 24px Avenir Next"; g.fillStyle = MUTED; g.textAlign = "right"; [["0", 0], ["×1", 1], ["×2", 2], ["×3", 3]].forEach(([s, v]) => g.fillText(s, X0 - 24, lerp(Y0, Y1, v / 3) + 8)); g.textAlign = "left"; g.fillText("speed, against the start", X0, Y1 - 24);
    for (const [c, col] of [[2, C["gaming-pc"]], [1, C.gold]]) {
      const Y = (s) => lerp(Y0, Y1, val(s, c) / STEPS[0][c] / 3); g.beginPath(); for (let s = 0; s <= u + 1e-6; s += 0.02) s ? g.lineTo(X(s), Y(s)) : g.moveTo(X(0), Y(0)); g.strokeStyle = col; g.lineWidth = 7; g.lineJoin = "round"; g.shadowColor = col; g.shadowBlur = 24; g.stroke(); g.shadowBlur = 0;
      for (let s = 0; s <= 9; s++) if (u >= s - 0.02 && t > 1) { g.beginPath(); g.arc(X(s), Y(s), 9, 0, 7); g.fillStyle = "#0B1524"; g.fill(); g.strokeStyle = col; g.lineWidth = 5; g.stroke(); }
      dot(g, X(u), Y(u), 130, rgb(col), out);
      g.globalAlpha = out;
    }
    g.globalAlpha = 1;
  };
});

// ---------------------------------------------------------------- 11. bigger models
scene("models", 12, "zoom", (el, cue) => {
  const g = new Glass(el), list = [["Qwen3.5-0.8B", "Runs today", 24], ["Qwen3.5-4B", "", 32], ["Qwen3.5-27B", "", 64], ["Qwen3.5-397B", "", 60]].map(([n, s, l], i) => ({n, s, l, b: MODELS.find((m) => m.name === n).billions, z: -i * 900})), names = Object.keys(C).slice(0, 6);
  const say = [title(el, "The cut is the same for every model.", 0.2, 5.8), sub(el, "A bigger model is a longer line. Small devices lend 2 GB each.", 0.6, 5.8), title(el, "The bigger the model, the more it needs a network.", 6, 11.8, {size: 74}), sub(el, "Measured on 0.8B. Sizes of the others are calculated, at 8 bits: our next milestone.", 6.4, 11.8)];
  const labels = list.map((m) => add(el, "div", "label", `${m.n}<small style="font-size:32px;color:${m.s ? PASS : MUTED}">${m.s || `${Math.ceil(m.b * 1.07 / 2)} devices`}</small>`, {fontSize: 54, textAlign: "right"}));
  list.forEach((_, i) => cue(0.4 + i * 1.5, "hit", 0.4 + i * 0.12)); cue(11.4, "whoosh");
  return (t) => {
    all(say, t);
    const back = keys([[0, 0], [0.8, 0], [6.4, 1], [12, 1.1]], t), cam = {f: 1900, cx: 1130, yaw: lerp(0.62, 0.46, back), pitch: lerp(0.12, 0.27, back), dist: lerp(1900, 2700, back), z: -back * 2700 * 0.9, cy: 640}, plates = [], sparks = [];
    list.forEach((m, j) => {
      const on = seg(t, 0.2 + j * 1.4, 0.8), a = on * (1 - clamp((m.z - cam.z - 1300) / 900)), L = -520;
      for (let i = 0; i < m.l; i++) plates.push({x: L + i * 46, y: (1 - on) * 300, z: m.z, h: 330, w: 240, c: rgb(C[names[(i / Math.max(4, m.l / 12) | 0) % 6]]), a});
      sparks.push(...flow(L - 200, L + m.l * 46 + 300, t, {every: 0.6, dur: 2 + m.l / 30, start: 0.6 + j * 1.4, z: m.z}).map((s) => ({...s, a: s.a * a})));
      const p = g.project(cam, L - 190, 0, m.z + 120); Object.assign(labels[j].style, {left: `${p[0]}px`, top: `${p[1]}px`, opacity: a * seg(t, 0.4 + j * 1.4, 0.4), transform: `translate(-100%, -50%) scale(${clamp(p[2] * 1.4, 0.55, 1)})`, transformOrigin: "100% 50%"});
    });
    plates.forEach((p) => p.lit = near(p, sparks.filter((s) => s.z === p.z))); g.draw(cam, plates, sparks);
  };
});

// ---------------------------------------------------------------- 12. the economy
scene("economy", 26, "wipe", (el, cue) => {
  const far0 = backdrop(el, "#EDBE4F");
  const g = canvas(el), say = [title(el, "Paid for verified work. Nothing else.", 0.2, 9.6), sub(el, "The validator turns audited work into weights on chain. The chain pays the miners.", 0.6, 9.6),
    title(el, "A small device earns its own speed.", 10, 17.6), sub(el, "Share of the rewards against share of the computing power, six-device network.", 10.4, 17.6),
    title(el, "When is it worth it?", 18, 25.8), sub(el, "A Raspberry Pi 5 that is already at home, at full load all day.", 18.4, 25.8)];
  const node = (html, x, y, at, c, w = 380) => { const e = box(el, html, at, 9.6, {left: x - w / 2, top: y - 85, width: w, borderColor: c}); e.el.className = "node"; return {e, x, y, at, c}; };
  const NODES = [node("<b>Bittensor</b><span>emissions of the subnet</span>", 330, 420, 1, C.gold), node("<b>Customers</b><span>pay for tokens (planned)</span>", 330, 720, 1.5, C["gaming-pc"]), node("<b>Subnet 733</b><span>validator: plans, relays, audits</span>", 960, 570, 2, C.gold, 420),
    node("<b>41 %</b><span>miners: the devices</span>", 1590, 350, 3, C.phone), node("<b>41 %</b><span>validators and stakers</span>", 1590, 570, 3.5, C["raspberry-pi"]), node("<b>18 %</b><span>subnet owner</span>", 1590, 790, 4, C.laptop)];
  const EDGES = [[0, 2], [1, 2], [2, 3], [2, 4], [2, 5]], formula = box(el, "pay follows layers held &nbsp;×&nbsp; tokens kept, <b>once the audit passes</b>", 5, 9.6, {left: 0, width: W, textAlign: "center", top: 930, font: "700 46px/1.2 var(--sign)", color: C.ivory}); formula.el.className = "formula";
  const SH = [["Gaming PC", 40.1, 33.9, "gaming-pc"], ["Laptop", 19.3, 25.5, "laptop"], ["Phone", 18.3, 17.0, "phone"], ["Raspberry Pi 5", 12.2, 12.1, "raspberry-pi"], ["Tablet", 8.1, 8.5, "tablet"], ["Pi Zero", 2.0, 3.0, "pi-zero"]];
  const bars = SH.map(([n, p, c, k], i) => ({n: add(el, "div", "rowname", n, {top: 285 + i * 98}), a: add(el, "div", "bar", "", {left: 480, top: 288 + i * 98, height: 32, background: C[k]}), b: add(el, "div", "bar", "", {left: 480, top: 326 + i * 98, height: 16, background: "#5B6F8E"}), v: add(el, "div", "rowval", `${p.toFixed(1)} %`, {top: 278 + i * 98, fontSize: 44}), p, c, at: 10.75 + i * 0.25}));
  const key = box(el, "Coloured: share of the rewards. Grey: share of the computing power. <b>The four small devices: 41 % of both.</b>", 12.5, 17.6, {left: 113, top: 915, font: "400 34px/1.3 var(--body)", color: C.ivory});
  const cost = [["10 W", "measured under full load"], ["0.24 kWh", "a day"], ["€0.06", "a day, at €0.25 per kWh"]].map(([a, b], i) => { const e = box(el, `<b>${a}</b><h4>${b}</h4>`, 19 + i * 0.5, 25.8, {left: 113 + i * 580, top: 300, width: 530}, [0, 100]); e.el.className = "huge"; return e; });
  const verdict = box(el, "Above 6 cents of rewards a day, the electricity is paid.", 21.5, 25.8, {left: 113, top: 700, width: 1700, font: "700 52px/1.25 var(--sign)", color: C.gold}), truth = box(el, "Today BLIN is on testnet: its rewards have no market value. We promise no profit; mainnet will tell.", 22.5, 25.8, {left: 113, top: 800, width: 1700, font: "400 36px/1.35 var(--body)", color: C.ivory});
  const f1 = note(el, "Bittensor's default split of a subnet's emissions; an owner can change it within limits.", 4, 9.6), f2 = note(el, "Power of the board alone, without its supply: Raspberry Pi's own test, 10.1 W with its cooler.", 19.5, 25.8);
  NODES.forEach((n) => cue(n.at, "tick")); cue(5, "hit", 0.5); cue(9.75, "whoosh"); cue(10, "hit", 0.4); bars.forEach((b) => cue(b.at, "tick")); cue(17.75, "whoosh"); [19, 19.5, 20].forEach((t) => cue(t, "hit", 0.45)); cue(21.5, "drop");
  return (t) => { far0(t);
    all(say, t); NODES.forEach((n) => n.e.draw(t)); all([formula, key, verdict, truth, f1, f2, ...cost], t); g.clearRect(0, 0, W, H);
    const o = 1 - seg(t, 9.5, 0.3); if (o > 0) EDGES.forEach(([a, b], j) => { const A = NODES[a], B = NODES[b], k = seg(t, Math.max(A.at, B.at), 0.6, E.io); if (k <= 0) return; const p = [A.x + (a === 2 ? 215 : 195), A.y], q = [B.x - (b === 2 ? 215 : 195), B.y], m = (p[0] + q[0]) / 2, at = (u) => { const v = 1 - u; return [v ** 3 * p[0] + 3 * v * v * u * m + 3 * v * u * u * m + u ** 3 * q[0], v ** 3 * p[1] + 3 * v * v * u * p[1] + 3 * v * u * u * q[1] + u ** 3 * q[1]]; };
      g.globalAlpha = o * 0.6; g.strokeStyle = b === 2 && a === 1 ? C["gaming-pc"] : C.gold; g.setLineDash(a === 1 ? [10, 12] : []); g.lineWidth = 3; g.beginPath(); for (let u = 0; u <= k; u += 0.02) u ? g.lineTo(...at(u)) : g.moveTo(...p); g.stroke(); g.setLineDash([]);
      if (k >= 1) for (let s = 0; s < 4; s++) dot(g, ...at((t * 0.5 + s / 4 + j * 0.1) % 1), 60, a === 1 ? rgb(C["gaming-pc"]) : GOLD, o); });
    const w = hold(t, 10.3, 17.6, 0.3); bars.forEach((b) => { const k = seg(t, b.at, 1); b.a.style.width = `${k * b.p * 28}px`; b.b.style.width = `${k * b.c * 28}px`; b.v.style.left = `${505 + k * Math.max(b.p, b.c) * 28}px`; [b.n, b.a, b.b, b.v].forEach((e) => e.style.opacity = w * clamp(k * 3)); });
  };
});

// ---------------------------------------------------------------- 13. next to Chutes
scene("chutes", 14, "zoom", (el, cue) => {
  const far0 = backdrop(el, "#5C7196");
  const say = [title(el, "Chutes scales up. BLIN scales out.", 0.2, 13.8), sub(el, "Chutes is the reference for serverless inference on Bittensor. We open another supply.", 0.6, 13.8)];
  const ROWS = [["", "Chutes, SN64", "BLIN, SN733"], ["Hardware", "GPU servers with TDX CPUs", "Phones, laptops, Raspberry Pis, PCs"], ["A model runs on", "one miner's GPU server", "a line of devices that share its layers"], ["Trust comes from", "hardware attestation", "recomputing the work"], ["To join", "a Kubernetes cluster", "one app, or one command"], ["Best at", "speed, very large models today", "background work, on idle hardware"]];
  const rows = ROWS.map((r, i) => { const e = add(el, "div", `vs${i ? "" : " head"}`, r.map((c) => `<div>${c}</div>`).join(""), {top: i ? 372 + (i - 1) * 116 : 280}); return {e, at: 0.9 + i * 0.75}; }), glowbar = add(el, "div", "", "", {position: "absolute", left: 1165, top: 262, width: 650, height: 700, borderRadius: "22px", border: `2px solid ${C.gold}`, background: "#EDBE4F14"});
  const foot = note(el, "Chutes: from its public miner documentation, December 2026. BLIN: what our code does today on testnet.", 5, 13.8);
  rows.forEach((r) => cue(r.at, "tick")); cue(5.5, "hit", 0.6);
  return (t) => { far0(t); all(say, t); foot.draw(t); rows.forEach((r) => { const k = seg(t, r.at, 0.6), o = seg(t, 13.8, 0.2); r.e.style.opacity = k * (1 - o); r.e.style.transform = `translateX(${(1 - k) * 120}px)`; }); const k = seg(t, 5.5, 0.6); glowbar.style.opacity = k * (1 - seg(t, 13.8, 0.2)); glowbar.style.transform = `scale(${lerp(1.08, 1, k)})`; };
});

// ---------------------------------------------------------------- 14. who needs it
scene("uses", 12, "zoom", (el, cue) => {
  const g = new Glass(el), say = [title(el, "Who is it for?", 0.2, 11.8), sub(el, "Work where cost and throughput matter more than the last millisecond.", 0.5, 11.8)];
  const U = [["Correct, extract, classify", "Thousands of documents overnight. Our fastest tasks: 57 to 101 tok/s for one user.", "gaming-pc"], ["Agents in the background", "Long conversations stay in the cache of a line: the next answer starts in 0.18 s.", "raspberry-pi"], ["Fleets that sleep", "Schools, offices, labs: hundreds of machines, already paid for, idle every night.", "laptop"], ["Open models, open supply", "No data center to rent: the supply is the crowd, and all the code is public.", "phone"]];
  const cards = U.map(([a, b, c], i) => { const e = box(el, `<b style="color:${C[c]}">${a}</b><span>${b}</span>`, 1 + i * 0.75, 11.8, {left: 113 + (i % 2) * 860, top: 300 + (i / 2 | 0) * 320, width: 820, height: 280, borderColor: css(rgb(C[c]), 0.6)}, [i % 2 ? 120 : -120, 0]); e.el.className = "use"; return e; });
  cards.forEach((_, i) => cue(1 + i * 0.75, "hit", 0.35)); cue(10.6, "riser", 1.4);
  const foot = note(el, "Speeds measured on the six-device simulation. No paying customer yet: the OpenAI-compatible API is our next step.", 4, 11.8);
  return (t) => { all(say, t); all(cards, t); foot.draw(t); const sp = flow(-1900, 1900, t, {every: 0.4, dur: 2, start: -2}), pl = [...Array(30).keys()].map((i) => ({x: line(i, 110, 30), h: 700, w: 420, th: 10, c: rgb("#5C7196"), a: 0.14})); pl.forEach((p) => p.lit = near(p, sp, 110) * 0.4); g.el.style.opacity = 0.5; g.draw({yaw: 0.7 + t * 0.02, pitch: 0.1, dist: 2500, cy: 600}, pl, sp); };
});

// ---------------------------------------------------------------- 15. the end
scene("close", 14, "flash", (el, cue) => {
  const earth = add(el, "img", "", "", {position: "absolute", left: 0, top: 0, width: W, height: H, opacity: 0.5}); earth.src = REGION.lights; loading.push(earth.decode());
  const veil = add(el, "div", "layer", "", {background: "radial-gradient(75% 75% at 50% 50%, #060C16E6, #060C1666)"}), g = new Glass(el);
  const say = [new Words(el, "The next data center", {...CENTER, y: 320, size: 150, at: 0.1, out: 3.7, step: 0.06}), new Words(el, "is already in your pocket.", {...CENTER, y: 490, size: 150, at: 1, out: 3.7, step: 0.06}),
    new Words(el, "B L I N", {...CENTER, y: 130, size: 300, at: 4, kind: "slam", dur: 0.4}), new Words(el, "Bittensor Lightweight Intelligence Network", {...CENTER, y: 480, size: 44, body: true, at: 4.5, color: MUTED})];
  const links = [["Website", "blin.garinio.com", C.gold], ["Code, open source", "github.com/AlexLeDevDu22/BLIN", C.ivory]].map(([a, b, c], i) => { const e = box(el, `<span>${a}</span><b style="color:${c}">${b}</b>`, 5 + i * 0.5, 99, {left: 360, top: 610 + i * 165, width: 1200}, [0, 60]); e.el.className = "link"; return e; });
  const net = box(el, "Subnet 733, Bittensor testnet", 6.5, 99, {left: 0, width: W, textAlign: "center", top: 965, font: "700 36px/1 var(--sign)", color: MUTED}), dark = add(el, "div", "layer", "", {background: "#060C16"});
  cue(0, "drop"); cue(2.8, "riser", 1.2); cue(4, "drop"); [5, 5.5].forEach((t) => cue(t, "hit", 0.4)); cue(11, "end");
  return (t) => { all(say, t); all(links, t); net.draw(t); earth.style.transform = `scale(${1.25 - t * 0.017})`; dark.style.opacity = seg(t, 12.6, 1.2, E.io);
    const sp = flow(-1900, 1900, t, {every: 0.5, dur: 1.8, start: 3}), a = seg(t, 4, 0.6), names = Object.keys(C).slice(0, 6), pl = [...Array(30).keys()].map((i) => ({x: line(i, 100, 30), y: (1 - a) * 500, h: 560, w: 420, th: 10, c: rgb(C[names[i / 5 | 0]]), a: 0.3 * a})); pl.forEach((p) => p.lit = near(p, sp, 110) * 0.6); g.el.style.opacity = 0.35; g.draw({yaw: 0.6 + t * 0.02, pitch: 0.1, dist: 2300, cy: 330}, pl, sp); };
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
const PANES = ["gaming-pc", "laptop", "raspberry-pi", "phone", "tablet", "pi-zero", "gaming-pc", "laptop"].map((n) => rgb(C[n]));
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
