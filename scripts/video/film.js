"use strict";
// The edit: every scene, its words, its camera, and what the music should underline. 120 beats a minute:
// a beat is 0.5 s, a bar is 2 s, and every scene starts on a bar. FOOTAGE comes from build.py.

const SCENES = [], N = 24;
const scene = (id, d, enter, build) => SCENES.push({id, d, enter, build});
const CENTER = {x: 0, w: W, align: "center"};
const IDEA = [["laptop", 11], ["raspberry-pi", 6], ["phone", 7]];
const group = (i, parts) => { let g = 0, n = parts[0][1]; while (i >= n) n += parts[++g][1]; return g; };
const all = (list, t) => list.forEach((x) => x.draw(t));

class Caption {  // a title and a line at the bottom of the footage
  constructor(el, title, sub, at, out, opt = {}) {
    this.at = at; this.out = out;
    this.a = new Words(el, title, {x: 90, y: sub ? 846 : 892, w: 1740, size: 84, at, out, ...opt});
    this.b = sub ? new Words(el, sub, {x: 94, y: 950, w: 1740, size: 37, body: true, at: at + 0.35, out: out + 0.05, step: 0.02, dur: 0.4}) : null;
  }
  draw(t) { this.a.draw(t); this.b?.draw(t); }
}
const scrim = (el, caps) => { const s = add(el, "div", "scrim"); return {draw(t) { s.style.opacity = Math.max(...caps.map((c) => hold(t, c.at - 0.2, c.out + 0.1, 0.35))); }}; };
function tag(el, text, at, out, c = C.gold) {
  const e = add(el, "div", "tag", text, {"--c": c});
  return {el: e, draw(t) { const k = hold(t, at, out, 0.5); e.style.opacity = k; e.style.transform = `translateX(${(k - 1) * 80}px)`; }};
}
// footage that swoops in from the depth at `at`
const swoop = (at, side = 1) => [[at, [26, -24 * side, 0.55]], [at + 1.3, [0, 0, 1], E.out]];
const line = (i, u = 46) => (i - (N - 1) / 2) * u;

// ---------------------------------------------------------------- 1. the problem
scene("hook", 10, "cut", (el, cue) => {
  const g = new Glass(el), where = [["laptop", "laptop.", 2], ["phone", "phone.", 2.5], ["raspberry-pi", "Raspberry Pi.", 3]], say = [
    new Words(el, "The best open AI models", {...CENTER, y: 450, size: 150, at: 0.2, out: 1.75, step: 0.06}),
    new Words(el, "don't fit in your", {...CENTER, y: 640, size: 120, at: 1.9, out: 4, step: 0.03, dur: 0.35}),
    ...where.map(([c, w, at], i) => new Words(el, w, {...CENTER, y: 780, size: 190, at, out: where[i + 1]?.[2] - 0.28 || 4, step: 0.03, dur: 0.3, kind: "slam", color: C[c]})),
    new Words(el, "They fit in all of them.", {...CENTER, y: 690, size: 150, at: 4.25, out: 5.6, step: 0.04}),
    new Words(el, "Together.", {...CENTER, y: 130, size: 220, at: 6, out: 8.4, kind: "slam"})];
  const icons = where.map(([n]) => new Icon(el, n, W / 2, 370, 460, 0.7));
  where.forEach(([, , t]) => cue(t, "hit", 0.55)); cue(0.1, "drone"); cue(4.25, "tick"); cue(6, "hit", 0.9); cue(6.5, "riser", 3.4); cue(9.2, "whoosh");
  const order = [...Array(N).keys()].sort((a, b) => noise(a) - noise(b));
  return (t) => {
    all(say, t);
    icons.forEach((ic, j) => {
      const at = where[j][2], end = where[j + 1]?.[2] ?? 9, row = seg(t, 4.1, 0.5), away = seg(t, 5.4, 0.45, E.in), seen = t >= at && (t < end || t >= 4.1) ? 1 : 0;
      ic.draw({drawn: t < 4 ? seg(t, at, 0.35, E.io) : 1, a: seen * (1 - away), x: lerp(W / 2, 520 + 440 * j, row), y: 370 + away * 130, s: lerp(1, 0.66, row) * (1 - 0.06 * Math.exp(-(t - at) * 6)) * (1 - away * 0.5)});
    });
    const fly = seg(t, 8.6, 1.4, E.in), plates = [], sparks = [];
    for (let i = 0; i < N; i++) {
      const k = seg(t, 5.4 + order[i] * 0.035, 0.8, E.out), c = rgb(C[IDEA[group(i, IDEA)][0]]);
      plates.push({x: line(i), y: (1 - k) * (500 * (noise(i + 9) - 0.3)), z: (1 - k) * 1600 * (noise(i + 40) - 0.2), h: 330, w: 240, c, a: clamp(k * 2) * (t > 5.4 ? 1 : 0)});
    }
    for (let s = 0; s < 22; s++) { const st = 6.3 + 3 * (1 - (1 - s / 22) ** 1.7), q = (t - st) / 0.9; if (q > 0 && q < 1) sparks.push({x: lerp(-900, 900, q), c: WHITE, size: 190, tail: 260, a: Math.min(1, q * 8, (1 - q) * 8)}); }
    if (t < 2) sparks.push({x: lerp(-420, 420, t / 2), y: -190, c: WHITE, size: 150, tail: 300 * clamp(t), a: clamp(t * 2) * (1 - seg(t, 1.6, 0.3, E.lin))});
    plates.forEach((p) => p.lit = near(p, sparks));
    g.draw({yaw: lerp(t < 2 ? 0 : 0.62 + (t - 5.4) * 0.05, 1.5, fly), pitch: 0.14 * (1 - fly), dist: lerp(t < 2 ? 1500 : 1480, 260, fly), cy: 610, x: lerp(0, -380, fly)}, plates, sparks, {floor: t > 5.4 ? -185 : null});
  };
});

// ---------------------------------------------------------------- 2. the name
scene("title", 6, "flash", (el, cue) => {
  const g = new Glass(el), say = [
    new Words(el, "B L I N", {...CENTER, y: 250, size: 440, at: 0, step: 0.06, dur: 0.45, kind: "slam", out: 5.7}),
    new Words(el, "One AI model. Many everyday devices.", {...CENTER, y: 720, size: 84, at: 1, out: 5.7, step: 0.06}),
    new Words(el, "Bittensor Lightweight Intelligence Network", {...CENTER, y: 838, size: 42, body: true, at: 2, out: 5.7, step: 0.05, color: "#9DAEC4"})];
  const pill = add(el, "div", "pill", "Subnet 733 on Bittensor testnet", {left: W / 2, top: 934});
  cue(0, "drop"); cue(1, "tick"); cue(3, "hit", 0.5);
  const names = Object.keys(C).slice(0, 6);
  return (t) => {
    all(say, t);
    const k = seg(t, 3, 0.5) * (1 - seg(t, 5.7, 0.2));
    pill.style.opacity = k; pill.style.transform = `translateX(-50%) scale(${lerp(1.5, 1, k)})`;
    const sparks = [0, 1, 2, 3, 4, 5].map((s) => ({x: -1500 + ((t * 1500 + s * 620) % 3600), c: WHITE, size: 200, tail: 330, a: 0.8}));
    const plates = [...Array(36).keys()].map((i) => ({x: line(i, 88) - 520, h: 620, w: 420, th: 10, c: rgb(C[names[(i / 6 | 0) % 6]]), a: 0.42 * seg(t, i * 0.012, 0.5)}));
    plates.forEach((p) => p.lit = near(p, sparks, 110) * 0.7);
    g.el.style.opacity = 0.55;
    g.draw({yaw: 0.62 + t * 0.035, pitch: 0.1, dist: 2100 - t * 50, cy: 500}, plates, sparks, {floor: -330});
  };
});

// ---------------------------------------------------------------- 3. the idea
scene("idea", 20, "wipe", (el, cue) => {
  const g = new Glass(el), say = [
    new Words(el, "A language model is a stack of layers.", {x: 120, y: 96, size: 92, at: 0.3, out: 4.7}),
    new Words(el, "BLIN cuts it into slices.", {x: 120, y: 96, size: 92, at: 5, out: 8.7, step: 0.09}),
    new Words(el, "Every word crosses every device.", {x: 120, y: 96, size: 92, at: 9, out: 13.7}),
    new Words(el, "Between two devices, always the validator.", {x: 120, y: 96, size: 92, at: 14, out: 19.6, tint: {validator: C.gold}}),
    new Words(el, "It times every step. It can check any of them.", {x: 124, y: 206, size: 40, body: true, at: 15.5, out: 19.6, step: 0.03}),
    new Words(el, "Why is the sky blue?", {x: 120, y: 946, w: 620, size: 48, at: 9.2, out: 19.6, color: "#9DAEC4"})];
  const answer = "Air scatters blue light the most.".split(" ").map((w, i) => ({w, at: 10.5 + i * 0.5}));
  const row = add(el, "div", "t", "", {left: 640, top: 930, width: 1200, fontSize: 70});
  const words = answer.map((a) => add(row, "span", "", `${a.w} `, {display: "inline-block", marginRight: 20, whiteSpace: "pre"}));
  const count = add(el, "div", "num", "", {left: 1500, top: 770}), unit = add(el, "div", "label", "layers", {left: 1590, top: 924, color: "#9DAEC4"});
  const icons = IDEA.map(([n]) => new Icon(el, n, 0, 0, 110, 1)), labels = IDEA.map(([n, k]) => add(el, "div", "label", `${n === "phone" ? "Phone" : n === "laptop" ? "Laptop" : "Raspberry Pi"}<small>${k} layers</small>`));
  for (let i = 0; i < 12; i++) cue(0.5 + i / 6, "glass", i);
  [6, 6.5].forEach((t) => cue(t, "slice")); answer.forEach((a, i) => cue(a.at, "note", i)); cue(14, "whoosh"); [14.5, 14.75, 15, 15.25].forEach((t) => cue(t, "tick"));
  return (t) => {
    all(say, t);
    const n = clamp(Math.floor((t - 0.5) * 12) + 1, 0, N), out = 1 - seg(t, 4.7, 0.3, E.in);
    count.textContent = n; count.style.opacity = unit.style.opacity = (t > 0.5 ? 1 : 0) * out; count.style.transform = `translateX(${n > 9 ? 0 : 45}px)`;
    const cuts = [seg(t, 6, 0.7, E.back), seg(t, 6.5, 0.7, E.back)], gap = 150;
    const shift = [-gap * (cuts[0] + cuts[1]) / 2, gap * (cuts[0] - cuts[1]) / 2, gap * (cuts[0] + cuts[1]) / 2];
    const x = (i) => line(i) + shift[group(i, IDEA)];
    const sparks = [], first = x(0) - 110, last = x(N - 1) + 130;
    for (let s = 0; s < 21; s++) { const q = (t - 9.5 - s * 0.5) / 1.0; if (q > 0 && q < 1) sparks.push({x: lerp(first - 60, last + 60, q), c: WHITE, size: 210, tail: 280, a: Math.min(1, q * 8, (1 - q) * 8)}); }
    const plates = [];
    for (let i = 0; i < N; i++) {
      const k = seg(t, 0.5 + i / 12, 0.5, E.back), gi = group(i, IDEA), own = seg(t, (gi === 0 ? 6 : gi === 1 ? 6.25 : 6.5) + noise(i) * 0.15, 0.5);
      plates.push({x: x(i), y: (1 - k) * 620, h: 330, w: 240, c: mix(rgb("#A9BCD6"), rgb(C[IDEA[gi][0]]), own), a: t < 0.5 + i / 12 ? 0 : 1});
    }
    plates.forEach((p, i) => p.lit = Math.max(near(p, sparks), Math.exp(-Math.max(0, t - 0.65 - i / 12) * 5) * (t > 0.6 + i / 12 ? 0.6 : 0)));
    const gates = [first, (x(10) + x(11)) / 2, (x(16) + x(17)) / 2, last];
    gates.forEach((gx, j) => { const k = seg(t, 14.4 + j * 0.25, 0.5, E.back); if (t > 14.4 + j * 0.25) plates.push({x: gx, y: (1 - k) * 600, h: 430, w: 320, c: GOLD, gate: true, lit: near({x: gx}, sparks, 60), a: clamp(k * 3)}); });
    for (const [j, st] of [[0, 6], [1, 6.5]]) { const q = (t - st + 0.12) / 0.3, gx = (x(j ? 16 : 10) + x(j ? 17 : 11)) / 2; if (q > 0 && q < 1) for (let s = 0; s < 9; s++) sparks.push({x: gx, y: lerp(420, -300, clamp(q * 1.5 - s * 0.06)), c: GOLD, size: 260 - s * 22, a: 1 - q}); }
    const cam = {f: 2600, yaw: keys([[0, 0.82], [5, 0.7], [9, 0.56], [14, 0.54], [20, 0.66]], t), pitch: 0.13, dist: keys([[0, 2900], [5, 2950], [8, 3150], [20, 2950]], t), cy: t < 5 ? 560 : lerp(560, 520, seg(t, 5, 1.5, E.io))};
    g.draw(cam, plates, sparks, {floor: -185});
    IDEA.forEach(([, k], j) => {
      const mid = j === 0 ? (x(0) + x(10)) / 2 : j === 1 ? (x(11) + x(16)) / 2 : (x(17) + x(23)) / 2, p = g.project(cam, mid, -190, 120), s = seg(t, 6.8 + j * 0.18, 0.5);
      icons[j].draw({drawn: s, a: s, x: p[0], y: 768}); Object.assign(labels[j].style, {left: `${p[0]}px`, top: `${816 + (1 - s) * 30}px`, opacity: s});
    });
    answer.forEach((a, i) => { const k = seg(t, a.at, 0.4); Object.assign(words[i].style, {opacity: t > a.at ? (1 - seg(t, 19.6, 0.3)) : 0, transform: `translateY(${(1 - k) * 30}px) scale(${lerp(1.35, 1, k)})`, textShadow: `0 0 ${40 * (1 - seg(t, a.at, 0.9, E.soft))}px ${C.ivory}`}); });
  };
});

// ---------------------------------------------------------------- 4. every open model
scene("models", 14, "zoom", (el, cue) => {
  const g = new Glass(el), list = MODELS.map((m, i) => ({...m, z: -i * 620})), say = [
    new Words(el, "Every open model is a stack like this.", {x: 120, y: 80, size: 92, at: 0.3, out: 4.2}),
    new Words(el, "The bigger the model, the more devices.", {x: 120, y: 80, size: 92, at: 4.5, out: 9.2}),
    new Words(el, "Our test runs a small one.", {x: 120, y: 80, size: 92, at: 9.5, out: 13.6}),
    new Words(el, "Same cut, same checks, same pay for all the others.", {x: 124, y: 190, size: 40, body: true, at: 10.2, out: 13.6, step: 0.03})];
  const names = list.map((m, i) => add(el, "div", "label", `${m.name}<small style="font-size: 30px">${m.layers} layers, ${i ? `${Math.ceil(m.billions * 1.07 / 2).toLocaleString("en")} devices` : "a few devices"}</small>`, {textAlign: "right", fontSize: 50}));
  const colours = Object.keys(C).slice(0, 6);
  cue(0.3, "hit", 0.6); list.forEach((_, i) => i && cue(1.2 + i * 0.62, "glass", Math.min(i, 11))); cue(9.5, "hit", 0.7);
  return (t) => {
    all(say, t);
    // the camera steps back along the models, then comes home to the first one
    const back = keys([[0, 0], [1.2, 0], [8.4, 1], [9.3, 1], [11, 0]], t), far = back * (list.length - 1), home = seg(t, 9.3, 1.7, E.io);
    const cam = {f: 1900, cx: lerp(1060, 1180, back), yaw: lerp(0.62, 0.5, back), pitch: lerp(0.13, 0.26, back), dist: lerp(2050, 2900, back), x: lerp(0, 60, back), z: -far * 620 * 0.94, cy: 600}, plates = [], sparks = [];
    list.forEach((m, j) => {
      const on = seg(t, j ? 1 + j * 0.62 : 0, 0.7), gone = clamp((list[j].z - cam.z - 900) / 700), a = on * (1 - gone);  // those behind the camera fade
      const left = -(N - 1) / 2 * 46;
      if (a > 0.01) for (let i = 0; i < m.layers; i++) plates.push({x: left + i * 46, y: (1 - on) * 260, z: m.z, h: 330, w: 240, c: rgb(C[colours[(i / Math.max(4, m.layers / 12) | 0) % 6]]), a: a * (j && home ? 1 - 0.8 * home : 1)});
      if (on > 0.9) for (let s = 0; s < 4; s++) { const len = m.layers * 46 + 500, q = ((t * 0.55 + s / 4 + j * 0.13) % 1); sparks.push({x: left - 250 + q * len, z: m.z, c: WHITE, size: 180, tail: 260, a: a * Math.min(1, q * 8, (1 - q) * 8)}); }
      const p = g.project(cam, left - 90, -40, m.z + 120), near0 = clamp((p[2] - 0.3) / 0.2);
      Object.assign(names[j].style, {left: `${p[0]}px`, top: `${p[1]}px`, opacity: a * near0 * (j ? (1 - home) * clamp((cam.pitch - 0.17) / 0.04) : 1), transform: `translate(-100%, -50%) scale(${clamp(p[2] * 1.2, 0.4, 1)})`, transformOrigin: "100% 50%"});
    });
    for (const p of plates) p.lit = near(p, sparks.filter((s) => s.z === p.z));
    g.draw(cam, plates, sparks);
  };
});

// ---------------------------------------------------------------- 5. devices join
scene("join", 18, "wipe", (el, cue) => {
  const shot = new Shot(el, "join", [[2.8, "all", 1], [4, "laptop", 0], [6.6, "pi-zero", 3], [9.4, "plan", 0], [12.2, "ready", 0.2], [18, "ready", 6]],
    {tilt: swoop(2.8), cam: [[2.8, [960, 540, 1]], [4.4, Shot.fit([150, 330, 1620, 500], {pad: 0, foot: 270})], [8.6, Shot.fit([150, 330, 1620, 500], {pad: 0, foot: 270})], [10, Shot.fit(FOOTAGE.join.marks.all.box, {pad: 0, foot: 190})], [18, Shot.fit(FOOTAGE.join.marks.all.box, {pad: -12, foot: 190, max: 1.2})]]});
  const front = add(el, "div", "layer"), names = [["gaming-pc", "Gaming PC"], ["laptop", "Laptop"], ["raspberry-pi", "Raspberry Pi"], ["phone", "Phone"], ["tablet", "Tablet"], ["pi-zero", "Pi Zero"]];
  const icons = names.map(([n], i) => new Icon(front, n, 285 + i * 270, 400, 210, 0.9)), labels = names.map(([, l], i) => add(front, "div", "label", l, {left: 285 + i * 270, top: 530}));
  const say = new Words(front, "Any device can join.", {...CENTER, y: 690, size: 150, at: 0.5, out: 2.5, step: 0.12});
  const caps = [new Caption(el, "They join, one by one.", "Each with its own speed, memory and network delay.", 4, 6.5),
    new Caption(el, "The validator measures them.", "On its own clock, not on their word.", 6.8, 9.2),
    new Caption(el, "Then it shares out the layers.", "More to the fast ones, fewer to the slow ones: nobody waits.", 9.6, 13.2),
    new Caption(el, "Now they answer, together.", "Each line is one whole copy of the model.", 13.6, 17.6)], s = scrim(el, caps);
  const t1 = tag(el, "Time-lapse", 3.6, 12), t2 = tag(el, "Simulation: one laptop plays every device, so it is slower than the real ones", 12.5, 17.6, C.phone);
  el.append(...caps.flatMap((c) => [c.a.el, c.b.el])); el.append(front);
  names.forEach((_, i) => cue(0.1 + i * 0.25, "pop", i)); cue(2.6, "whoosh"); cue(12, "hit", 0.8);
  return (t) => {
    if (t >= 2.6) shot.draw(Math.max(t, 2.8));
    shot.el.style.opacity = seg(t, 2.7, 0.25, E.lin);
    const away = seg(t, 2.5, 0.45, E.in);
    front.style.opacity = 1 - away; front.style.transform = `scale(${1 + away * 1.4})`; front.style.filter = away > 0 ? `blur(${away * 18}px)` : "";
    icons.forEach((ic, i) => { const k = seg(t, 0.1 + i * 0.25, 0.5, E.back); ic.draw({drawn: seg(t, 0.1 + i * 0.25, 0.6, E.io), a: t > 0.1 + i * 0.25 ? 1 : 0, s: lerp(0.4, 1, k)}); labels[i].style.opacity = seg(t, 0.3 + i * 0.25, 0.3); });
    say.draw(t); s.draw(t); all(caps, t); t1.draw(t); t2.draw(t);
  };
});

// ---------------------------------------------------------------- 6. follow one word
scene("flow", 18, "zoom", (el, cue) => {
  const F = FOOTAGE.flow, seen = F.track.filter((p) => p[1] != null), go = seen[0][0], stage = F.marks.stage.box;
  let end = seen.findIndex((p, i) => i && p[1] < seen[i - 1][1] - 100); end = seen[end < 0 ? seen.length - 1 : end - 1][0];  // the first trip only
  const pins = [[0, "stage", 2], [2.4, "slow", 0.3], [3.4, go], [12.4, end], [13.6, "fast", 0.4], [18, "fast", 4.8]];
  const trip = seen.filter((p) => p[0] <= end);
  const at = (r) => { const i = clamp(trip.findIndex((p) => p[0] > r), 1, trip.length - 1), k = clamp((r - trip[i - 1][0]) / (trip[i][0] - trip[i - 1][0])); return [lerp(trip[i - 1][1], trip[i][1], k), trip[i][2]]; };
  const shot = new Shot(el, "flow", pins, {cam: [[0, [960, 540, 1]]]});
  const caps = [new Caption(el, "Each device runs its own layers,", "", 3.6, 7.4), new Caption(el, "then the validator passes the word on.", "", 7.8, 12.2)], s = scrim(el, caps);
  const say = new Words(el, "Follow one word.", {...CENTER, y: 450, size: 200, at: 0.2, out: 2.1, kind: "slam", step: 0.12});
  const full = new Words(el, "Now, everyone at once.", {...CENTER, y: 400, size: 170, at: 13.5, out: 15, kind: "slam"});
  const big = new Caption(el, "No device ever waits.", "While it works on your word, the others work on someone else's.", 15.2, 17.7), s2 = scrim(el, [big]);
  const t1 = tag(el, "One real word, in slow motion", 3.6, 12.4);
  el.append(...[...caps, big].flatMap((c) => [c.a.el, c.b?.el].filter(Boolean)));
  cue(0.2, "hit", 0.7); cue(3.4, "slow", 9); cue(12.6, "riser", 0.9); cue(13.5, "hit", 1);
  return (t) => {
    const r = shot.real(t), [x, y] = at(r), z = keys([[2.4, 1], [4, 1.62], [11.6, 1.62], [13.4, 1], [18, 1.06]], t);
    const k = clamp((z - 1) / 0.62), half = W / 2 / z;
    shot.cam = [[0, [lerp(960, clamp(x + 60, stage[0] + half - 60, 1920 - half + 20), k), lerp(540, y + 130 / z, k), z]]];
    shot.draw(t);
    shot.el.style.filter = `brightness(${1 - 0.72 * hold(t, 0, 2.1, 0.3) - 0.72 * hold(t, 13.4, 15, 0.2)}) blur(${9 * hold(t, 0, 2.1, 0.3)}px)`;
    s.draw(t); s2.draw(t); all(caps, t); big.draw(t); say.draw(t); full.draw(t); t1.draw(t);
  };
});

// ---------------------------------------------------------------- 7. many questions at once
scene("load", 14, "zoom", (el, cue) => {
  const P = FOOTAGE.proof.facts.curve, one = P[0].s, top = P[P.length - 1], four = P.find((p) => p.n === 4), sec = (v) => `${v.toFixed(v < 10 ? 1 : 0)} s`;
  const c = add(el, "canvas"), g = c.getContext("2d"); c.width = W; c.height = H;
  const say = [new Words(el, "One question.", {x: 120, y: 80, size: 110, at: 0.2, out: 2.2}), new Words(el, "Four questions, the same time.", {x: 120, y: 80, size: 110, at: 2.5, out: 7.2, tint: {Four: C.gold}}),
    new Words(el, "Past the limit, add devices.", {x: 120, y: 80, size: 110, at: 7.5, out: 13.6}), new Words(el, "More devices, more lines, a higher limit.", {x: 124, y: 206, size: 40, body: true, at: 8.3, out: 13.6, step: 0.03}),
    new Words(el, "Measured on our simulation, six devices played by one laptop.", {x: 124, y: 1010, size: 27, body: true, at: 1, out: 13.6, step: 0.01, color: "#8296AF"})];
  cue(0.2, "hit", 0.6); cue(0.9, "pop", 0); cue(2.5, "hit", 0.7); [3, 3.25, 3.5].forEach((t, i) => cue(t, "pop", i + 1)); cue(7.3, "whoosh"); P.slice(4).forEach((_, i) => cue(8 + i * 0.35, "pop", i + 4));
  return (t) => {
    all(say, t);
    g.clearRect(0, 0, W, H);
    const wide = seg(t, 7.2, 1.2, E.io), nx = lerp(4.6, top.n + 1.2, wide), sy = lerp(one * 4.8, top.n * one * 1.08, wide), fade = seg(t, 0.4, 0.5) * (1 - seg(t, 13.6, 0.3));
    const X = (n) => lerp(190, 1560, (n - 1) / (nx - 1)), Y = (v) => lerp(880, 330, v / sy), upTo = t < 7.4 ? keys([[0, 1], [2.8, 1], [3.6, 4]], t, E.io) : keys([[7.4, 4], [8.2, 4], [10.4, top.n]], t, E.io);
    const at = (n) => { const i = clamp(P.findIndex((p) => p.n >= n), 1, P.length - 1), [a, b] = [P[i - 1], P[i]]; return lerp(a.s, b.s, clamp((n - a.n) / (b.n - a.n))); };
    g.globalAlpha = fade; g.lineJoin = g.lineCap = "round"; g.textBaseline = "middle";
    g.strokeStyle = "#2C4162"; g.lineWidth = 3; g.beginPath(); g.moveTo(190, 880); g.lineTo(1800, 880); g.stroke();
    g.font = "400 30px 'Avenir Next'"; g.fillStyle = "#9DAEC4"; g.textAlign = "center";
    (wide < 0.5 ? [1, 2, 3, 4] : [1, 4, 8, 12, 16, 24]).forEach((n) => g.fillText(n, X(n), 920)); g.fillText("questions asked at the same moment", 875, 968);
    // the gap: the time that working together saves
    const steps = [...Array(61).keys()].map((i) => 1 + (upTo - 1) * i / 60);
    g.beginPath(); steps.forEach((n, i) => i ? g.lineTo(X(n), Y(n * one)) : g.moveTo(X(n), Y(n * one))); [...steps].reverse().forEach((n) => g.lineTo(X(n), Y(at(n)))); g.closePath(); g.fillStyle = "rgba(93,211,158,.13)"; g.fill();
    g.setLineDash([3, 16]); g.strokeStyle = "#8FA3BD"; g.lineWidth = 6; g.beginPath(); g.moveTo(X(1), Y(one)); g.lineTo(X(upTo), Y(upTo * one)); g.stroke(); g.setLineDash([]);
    g.strokeStyle = "#5DD39E"; g.lineWidth = 11; g.beginPath(); steps.forEach((n, i) => i ? g.lineTo(X(n), Y(at(n))) : g.moveTo(X(n), Y(at(n)))); g.stroke();
    P.forEach((p) => { if (p.n > upTo + 0.01) return; g.beginPath(); g.arc(X(p.n), Y(p.s), 15, 0, 7); g.fillStyle = "#5DD39E"; g.fill(); g.lineWidth = 6; g.strokeStyle = "#0B1524"; g.stroke(); });
    const label = (text, small, n, v, colour, dy) => { g.textAlign = "left"; g.font = "700 58px 'DIN Alternate'"; g.fillStyle = colour; g.fillText(text, X(n) + 34, Y(v) + dy); g.font = "400 30px 'Avenir Next'"; g.fillStyle = "#9DAEC4"; g.fillText(small, X(n) + 34, Y(v) + dy + 46); };
    const k = seg(t, 0.9, 0.4); g.globalAlpha = fade * k * (1 - seg(t, 2.4, 0.3)); label(sec(one), "for one question", 1, one, C.ivory, -70);
    g.globalAlpha = fade * seg(t, 3.5, 0.4) * (1 - seg(t, 7, 0.3)); label(sec(four.s), "together, on BLIN", 4, four.s, "#5DD39E", -14); label(sec(4 * one), "one after the other", 4, 4 * one, "#C5D0DE", 8);
    g.globalAlpha = fade * seg(t, 10.4, 0.4); label(sec(top.s), "together", top.n, top.s, "#5DD39E", -14); label(sec(top.n * one), "one by one", top.n, top.n * one, "#C5D0DE", 8);
    g.globalAlpha = 1;
  };
});

// ---------------------------------------------------------------- 8. ask
scene("ask", 20, "wipe", (el, cue) => {
  const F = FOOTAGE.ask, m = F.marks;
  const shot = new Shot(el, "ask", [[1.9, "field", -0.4], [5.6, "send", 0], [7, "first", 0.3], [15.6, "done", 0], [20, "done", 4]],
    {tilt: swoop(1.9, -1), cam: [[1.9, Shot.fit(m.lab.box, {pad: 0, max: 1.25})], [3.2, Shot.fit(m.field.box, {pad: 120, foot: 200, max: 1.9})], [5.7, Shot.fit(m.field.box, {pad: 120, foot: 200, max: 1.9})], [7.4, [960, 600, 1.04]], [11, [960, 610, 1.08]],
      [13, Shot.fit(m.done.box, {pad: 60, foot: 240, max: 1.9, dx: 0})], [20, Shot.fit(m.done.box, {pad: 40, foot: 240, max: 1.95})]]});
  shot.click("field", 1); shot.click("send", 0.9);
  const say = new Words(el, "Ask it anything.", {...CENTER, y: 440, size: 200, at: 0.15, out: 1.65, kind: "type", step: 0.055});
  const caps = [new Caption(el, "Your question takes the fastest line.", "In gold, on its way through the devices.", 7, 11.4),
    new Caption(el, `${["", "One device", "Two devices", "Three devices", "Four devices", "Five devices"][F.facts.devices] || "Several devices"}, one answer.`, "None of them could hold the model alone.", 12, 19.6)], s = scrim(el, caps);
  el.append(...caps.flatMap((c) => [c.a.el, c.b.el]));
  for (let i = 0; i < 14; i++) cue(0.15 + i * 0.055, "key"); cue(1.7, "whoosh");
  const a = shot.when("field") + 0.2, b = shot.when("send") - 0.4; for (let x = a; x < b; x += 0.09) cue(x, "key", 0.5); cue(shot.when("send"), "click"); cue(7, "hit", 0.6);
  return (t) => {
    say.draw(t); shot.el.style.opacity = seg(t, 1.8, 0.25, E.lin); if (t > 1.7) shot.draw(Math.max(t, 1.9));
    s.draw(t); all(caps, t);
  };
});

// ---------------------------------------------------------------- 9. check
scene("check", 16, "wipe", (el, cue) => {
  const m = FOOTAGE.proof.marks, ok = Object.keys(m).find((k) => k.startsWith("match") && m[k].t > m.check.t + 9);
  const shot = new Shot(el, "proof", [[2.8, ok, -9], [16, ok, 4.2]], {tilt: swoop(2.8),
    cam: [[2.8, [960, 540, 1]], [4.4, Shot.fit(m.check.box, {pad: 16, foot: 270, max: 2.4})], [16, Shot.fit(m.check.box, {pad: 8, foot: 270, max: 2.45})]]});
  const say = [new Words(el, "These are strangers' devices.", {...CENTER, y: 360, size: 150, at: 0.1, out: 2.6, step: 0.08}), new Words(el, "Trust none of them.", {...CENTER, y: 560, size: 150, at: 1.1, out: 2.6, kind: "slam", step: 0.1, color: C.gold})];
  const caps = [new Caption(el, "The validator secretly redoes some of the work.", "Nobody knows which part, so nobody can skip any.", 3.4, 7.3),
    new Caption(el, "Same work, same numbers.", "On top, what the device sent. Below, what the validator finds.", 7.7, 11.4), new Caption(el, "They match, so the device gets paid.", "No match, no pay.", 11.8, 15.6)], s = scrim(el, caps);
  el.append(...caps.flatMap((c) => [c.a.el, c.b.el]));
  cue(1.1, "hit", 0.8); cue(2.6, "whoosh"); cue(11.8, "ding");
  return (t) => { all(say, t); shot.el.style.opacity = seg(t, 2.7, 0.25, E.lin); if (t > 2.6) shot.draw(Math.max(t, 2.8)); s.draw(t); all(caps, t); };
});

// ---------------------------------------------------------------- 10. pay
const PLAN = {after: 41, power: 41};  // tests/test_planner.py
scene("pay", 18, "zoom", (el, cue) => {
  const m = FOOTAGE.proof.marks;
  const shot = new Shot(el, "proof", [[1.8, "pay", 18], [9.2, "pay", 25.4]], {tilt: swoop(1.8, -1), cam: [[1.8, [960, 540, 1]], [3.3, Shot.fit(m.pay.box, {pad: 20, foot: 270, max: 2})], [9.2, Shot.fit(m.pay.box, {pad: 4, foot: 270, max: 2.1})]]});
  const say = new Words(el, "Pay follows work.", {...CENTER, y: 440, size: 200, at: 0.1, out: 1.6, kind: "slam", step: 0.12});
  const caps = [new Caption(el, "Big or small, paid for the work they really do.", "The same price for every layer. Only checked work counts.", 2.4, 5.6), new Caption(el, "Written on the Bittensor chain.", "These rewards are the weights our validator writes.", 6, 8.7)], s = scrim(el, caps);
  el.append(...caps.flatMap((c) => [c.a.el, c.b.el]));
  const L = add(el, "div", "layer"), words = [
    new Words(L, "Small devices count too.", {x: 150, y: 130, size: 130, at: 9.3, out: 17.6}),
    new Words(L, "Together, the four smallest of our six earn", {x: 154, y: 330, size: 44, body: true, at: 10.2, out: 17.6, step: 0.03}),
    new Words(L, "of the rewards", {x: 1086, y: 720, size: 54, body: true, at: 11.5, out: 17.6}),
    new Words(L, `for ${PLAN.power}% of the computing power. No bonus, no charity: just their work.`, {x: 154, y: 860, size: 44, body: true, at: 13, out: 17.6, step: 0.03}),
    new Words(L, "The planner's figures for the six devices of the test.", {x: 154, y: 985, size: 27, body: true, at: 10.5, out: 17.6, step: 0.01, color: "#8296AF"})];
  const small = ["raspberry-pi", "phone", "tablet", "pi-zero"].map((n, i) => new Icon(L, n, 230 + i * 210, 570, 190, 0.9));
  const share = add(L, "div", "num", "", {left: 1080, top: 420, fontSize: 290});
  cue(0.1, "hit", 0.8); cue(1.6, "whoosh"); cue(9, "whoosh"); small.forEach((_, i) => cue(10 + i * 0.25, "pop", i)); cue(11.3, "riser", 1); cue(12.4, "hit", 0.8);
  return (t) => {
    say.draw(t); shot.el.style.opacity = hold(t, 1.7, 8.9, 0.25); if (t > 1.6 && t < 9.4) shot.draw(clamp(t, 1.8, 9.2));
    s.draw(t); all(caps, t); all(words, t);
    small.forEach((ic, i) => { const at = 10 + i * 0.25; ic.draw({drawn: seg(t, at, 0.5, E.io), a: t > at ? 1 - seg(t, 17.6, 0.3) : 0, s: seg(t, at, 0.5, E.back)}); });
    const up = seg(t, 11.3, 1.1, E.io);
    share.textContent = `${Math.round(PLAN.after * up)}%`; share.style.color = css(mix(rgb("#8FA3BD"), rgb(C.gold), up)); share.style.opacity = seg(t, 11.2, 0.3) * (1 - seg(t, 17.6, 0.3)); share.style.transform = `scale(${1 + 0.08 * Math.sin(Math.PI * up)})`;
  };
});

// ---------------------------------------------------------------- 11. anyone can join
scene("grow", 12, "wipe", (el, cue) => {
  const m = FOOTAGE.grow.marks;
  const shot = new Shot(el, "grow", [[1.5, "add", -0.5], [4.6, "ok", 0], [6, "joined", 0.2], [8.2, "ready", -1], [12, "ready", 8.5]], {tilt: swoop(1.5),
    cam: [[1.5, [960, 540, 1]], [2.6, Shot.fit([m.lab.box[0], m.lab.box[1] + 120, m.lab.box[2], 640], {pad: 10, foot: 60, max: 1.6})], [4.7, Shot.fit([m.lab.box[0], m.lab.box[1] + 120, m.lab.box[2], 640], {pad: 10, foot: 60, max: 1.6})], [6.4, Shot.fit(m.stage.box, {pad: 0, foot: 330, max: 1.3})], [12, Shot.fit(m.stage.box, {pad: -6, foot: 330, max: 1.35})]]});
  shot.click("add", 0.6); shot.click("ok", 0.8);
  const say = new Words(el, "Anyone can join.", {...CENTER, y: 440, size: 200, at: 0.1, out: 1.35, kind: "slam", step: 0.1});
  const caps = [new Caption(el, "Plug in an old laptop.", "It dials in, no port to open, no setup at home.", 5, 8), new Caption(el, "The lines make room for it.", "Every device moves over, in seconds.", 8.4, 11.6)], s = scrim(el, caps), t1 = tag(el, "Time-lapse", 5.2, 11.6);
  el.append(...caps.flatMap((c) => [c.a.el, c.b.el]));
  cue(0.1, "hit", 0.7); cue(1.4, "whoosh"); cue(shot.when("add"), "click"); cue(shot.when("ok"), "click"); cue(8.4, "hit", 0.7);
  return (t) => { say.draw(t); shot.el.style.opacity = seg(t, 1.4, 0.25, E.lin); if (t > 1.3) shot.draw(Math.max(t, 1.5)); s.draw(t); all(caps, t); t1.draw(t); };
});

// ---------------------------------------------------------------- 12. pull the plug
scene("unplug", 22, "wipe", (el, cue) => {
  const F = FOOTAGE.unplug, m = F.marks, u = m.unplug.box;
  const shot = new Shot(el, "unplug", [[1.7, "send", 0.5], [4.4, "unplug", -1.2], [6, "unplug", 0], [7.6, "gone", 1.4], [11.6, "ready", 0], [13.6, "again", 0.3], [22, "again", 8.6]], {tilt: swoop(1.7, -1),
    cam: [[1.7, [960, 540, 1]], [3.8, [960, 560, 1.03]], [5.1, Shot.fit([u[0] - 220, u[1] - 110, u[2] + 330, u[3] + 220], {pad: 20, max: 2})], [6.2, Shot.fit([u[0] - 220, u[1] - 110, u[2] + 330, u[3] + 220], {pad: 20, max: 2.05})], [7.1, Shot.fit(m.stage.box, {pad: 0, foot: 330, max: 1.2})], [14.4, Shot.fit(m.stage.box, {pad: -6, foot: 330, max: 1.24})], [17, Shot.fit([940, 190, 590, 230], {pad: 10, foot: 260, max: 1.9})], [22, Shot.fit([940, 190, 590, 230], {pad: 0, foot: 260, max: 2})]]});
  shot.click("unplug", 1.1);
  const say = new Words(el, "Now, pull the plug.", {...CENTER, y: 440, size: 200, at: 0.1, out: 1.5, kind: "slam", step: 0.1});
  const caps = [new Caption(el, "A story is being written.", "", 2.3, 4.6), new Caption(el, "The gaming PC is gone.", "In the middle of a sentence.", 7, 9.9), new Caption(el, "The five others share its layers.", `Every line is back ${Math.round(F.facts.seconds)} seconds after the cut.`, 10.3, 13.5),
    new Caption(el, "And the story goes on.", "Not a word is lost.", 14, 21.6)], s = scrim(el, caps);
  el.append(...caps.flatMap((c) => [c.a.el, c.b?.el].filter(Boolean)));
  cue(0.1, "hit", 0.8); cue(1.6, "whoosh"); cue(6, "cut", 8); cue(7, "shatter"); cue(12, "riser", 2); cue(14, "drop");
  return (t) => { say.draw(t); shot.el.style.opacity = seg(t, 1.6, 0.25, E.lin); if (t > 1.5) shot.draw(Math.max(t, 1.7)); const q = t - 6; shot.el.style.transform = q > 0 && q < 0.4 ? `translate(${Math.sin(q * 90) * 12 * (1 - q / 0.4)}px, ${Math.cos(q * 70) * 8 * (1 - q / 0.4)}px)` : "";
    shot.el.style.filter = `saturate(${1 - 0.8 * hold(t, 6, 10.3, 0.15)})`; s.draw(t); all(caps, t); };
});

// ---------------------------------------------------------------- 13. a liar
scene("cheat", 20, "wipe", (el, cue) => {
  const m = FOOTAGE.cheat.marks, full = [960, 560, 1.03], panel = Shot.fit(m.check.box, {pad: 14, foot: 250, max: 2.4}), b = m.lies.box;
  const lag = m.caught.t - m.lies.t, words = Shot.fit([b[0] + b[2] * 0.42, b[1], b[2] * 0.58, b[3]], {pad: 10, foot: 230, max: 1.7});
  const shot = new Shot(el, "cheat", [[2.2, "plug", 0], [4.4, "joined", 1], [6.8, "lies", -0.5], [10.2, "lies", Math.min(3, lag * 0.6)], [11.4, "caught", -0.2], [12.4, "verdict", -1.7], [15.7, "verdict", 1.6], [17, "ready", 2.4], [20, "ready", 7.8]], {tilt: swoop(2.2),
    cam: [[2.2, [960, 540, 1]], [4, full], [6.4, full], [7.6, words], [11.3, words], [11.9, panel], [15.7, panel], [16.9, Shot.fit(m.stage.box, {pad: 0, foot: 190})], [20, Shot.fit(m.stage.box, {pad: -14, foot: 190, max: 1.2})]]});
  const red = add(el, "div", "layer", "", {background: "#3A0A12"}), front = add(el, "div", "layer");
  const ghosts = [C.red, C["gaming-pc"], C.ivory].map((c) => new Words(front, "What if a device lies?", {...CENTER, y: 440, size: 180, at: 0.1, out: 1.9, step: 0.07, kind: "up", color: c}));
  const caught = new Words(front, "Caught.", {...CENTER, y: 300, size: 420, at: 11.5, out: 12.6, kind: "slam", dur: 0.35, color: C.red});
  const caps = [new Caption(el, "At first, the cheater works honestly.", "It earns trust, like everyone else.", 3.6, 6.5), new Caption(el, "Then it makes its numbers up.", "Its line starts to write nonsense.", 6.9, 11.1),
    new Caption(el, "Its numbers don't match.", "The validator redid the work. The check fails.", 13, 15.7), new Caption(el, "No pay. Thrown out.", "Its pending rewards are wiped. Its layers go to honest devices.", 16.1, 19.6)], s = scrim(el, caps), t1 = tag(el, "Time-lapse", 3, 6.6, C.red);
  el.append(...caps.flatMap((c) => [c.a.el, c.b.el])); el.append(red, front);
  cue(0.1, "alarm"); cue(2, "whoosh"); cue(9.4, "riser", 2); cue(11.5, "caught"); cue(16, "hit", 0.8);
  return (t) => {
    const j = Math.floor(t * 12); ghosts.slice(0, 2).forEach((w, i) => { w.draw(t); const on = noise(j + i * 7) > 0.55 ? 1 : 0; w.el.style.transform = `translate(${(i ? 1 : -1) * (6 + 22 * noise(j) * on)}px, ${(noise(j + 3) - 0.5) * 16 * on}px)`; w.el.style.mixBlendMode = "screen"; w.el.style.opacity = 0.75; }); ghosts[2].draw(t);
    shot.el.style.opacity = seg(t, 2.1, 0.25, E.lin); if (t > 2) shot.draw(Math.max(t, 2.2));
    const b = hold(t, 11.5, 12.5, 0.12); red.style.opacity = 0.72 * b; const q = t - 11.5; shot.el.style.transform = q > 0 && q < 0.5 ? `translate(${Math.sin(q * 80) * 18 * (1 - q * 2)}px, ${Math.cos(q * 60) * 12 * (1 - q * 2)}px)` : "";
    shot.el.style.filter = b > 0 ? `blur(${b * 7}px)` : ""; caught.draw(t); s.draw(t); all(caps, t); t1.draw(t);
  };
});

// ---------------------------------------------------------------- 14. the real network
const UIDS = ["#2FC4AE", "#C9DA62", "#4FC3F7", "#FF9A5A", "#A98BF5", "#6CCB6A", "#F07FB0", "#5C82F5"];  // the dashboard's colour of each uid
const team = (a) => (a.length > 1 ? `${a.slice(0, -1).join(", ")} and ${a.at(-1)}` : a[0]).replace(/^a/, "A") + ".";  // ["a Mac", "a Pi"] → "A Mac and a Pi."
if (FOOTAGE.real && FOOTAGE.phone) scene("real", 28, "wipe", (el, cue) => {  // filmed on the public testnet, on real devices
  const F = FOOTAGE.real.facts, g = new Glass(el), front = [new Words(el, "That was the simulation.", {...CENTER, y: 440, size: 130, at: 0.2, out: 1.7, step: 0.05}), new Words(el, "This is the real one.", {...CENTER, y: 420, size: 200, at: 2, out: 3.7, kind: "slam", step: 0.08, color: C.gold})];
  const parts = F.line, kinds = {mac: ["laptop", "MacBook Air"], pi: ["raspberry-pi", "Raspberry Pi 5"], iphone: ["phone", "iPhone 15"]};
  // each device in the colour of its uid, as the dashboard and the app show it
  const tint = (n) => { const p = parts.find((q) => q[0] === n); return p && p[3] != null ? UIDS[p[3] % 8] : C[kinds[n][0]]; };
  const say = [
    new Words(el, team(parts.map(([n]) => ({mac: "a MacBook", pi: "a Raspberry Pi", iphone: "an iPhone"})[n])), {x: 120, y: 96, size: 92, at: 4.1, out: 8.4, step: 0.06, tint: {MacBook: tint("mac"), Raspberry: tint("pi"), Pi: tint("pi"), iPhone: tint("iphone")}}),
    new Words(el, "One model, on Bittensor's public test network.", {x: 124, y: 206, size: 44, body: true, at: 5.6, out: 8.4, step: 0.04}),
    new Words(el, "The Mac joins with our app.", {x: 120, y: 44, w: 1700, size: 84, at: 9.2, out: 12.7}), new Words(el, "One click. No account, no wallet.", {x: 124, y: 150, w: 1700, size: 40, body: true, at: 10, out: 12.7, step: 0.03}),
    new Words(el, "It downloads only its layers.", {x: 120, y: 44, w: 1700, size: 84, at: 13, out: 16.2}), new Words(el, "Not the whole model: the part it will run.", {x: 124, y: 150, w: 1700, size: 40, body: true, at: 13.8, out: 16.2, step: 0.03}),
    new Words(el, "And it gets to work.", {x: 120, y: 44, w: 1700, size: 84, at: 16.5, out: 19.7, tint: {work: tint("mac")}}), new Words(el, "Every flash is a word crossing its layers, on the Mac and on the whole line.", {x: 124, y: 150, w: 1700, size: 40, body: true, at: 17.3, out: 19.7, step: 0.03})];
  const icons = parts.map(([n]) => { const i = new Icon(el, kinds[n][0], 0, 0, 120, 1); i.el.style.setProperty("--c", tint(n)); return i; }), labels = parts.map(([n, a, b]) => add(el, "div", "label", `${kinds[n][1]}<small>${b - a} layers</small>`));
  const phone = new Phone(el, "phone", [[8.8, "join", -1.5], [10.6, "join", 0], [12.9, "download", 0.2], [16, "download", 8], [16.4, "work", 0], [20.2, "work", 3.8]], "mac wide");
  const shot = new Shot(el, "real", [[19.8, "all", 1], [28, "all", 9.2]], {tilt: swoop(19.8), cam: [[19.8, [960, 540, 1]], [21, [960, 650, 1.1]], [28, [960, 670, 1.16]]]});
  const caps = [new Caption(el, "Live, on subnet 733.", "Registered on the chain, checked by the validator, paid for their work.", 20.8, 27.6)], s = scrim(el, caps), t1 = tag(el, "Real devices, public testnet, real time", 20.8, 27.6, tint("mac"));
  el.append(caps[0].a.el, caps[0].b.el);
  cue(0.2, "tick"); cue(2, "hit", 1); [4.4, 4.9, 5.4].forEach((t, i) => cue(t, "pop", i)); cue(8.6, "whoosh"); cue(10.6, "click"); cue(13, "tick"); cue(16.5, "hit", 0.8); cue(19.7, "whoosh"); cue(20.8, "hit", 0.6);
  return (t) => {
    all(front, t); all(say, t);
    const group3 = (i) => parts.findIndex(([, a, b]) => i >= a && i < b), gap = keys([[3.8, 60], [4.2, 60], [5.6, 250]], t), x = (i) => line(i, 44) + (group3(i) - (parts.length - 1) / 2) * gap, sparks = [], plates = [], on = seg(t, 3.7, 0.5) * (1 - seg(t, 8.4, 0.4));
    for (let s = 0; s < 14; s++) { const q = (t - 4.3 - s * 0.45) / 1.4; if (q > 0 && q < 1) sparks.push({x: lerp(x(0) - 220, x(23) + 220, q), c: WHITE, size: 190, tail: 240, a: on * Math.min(1, q * 8, (1 - q) * 8)}); }
    for (let i = 0; i < N; i++) plates.push({x: x(i), h: 330, w: 240, c: rgb(tint(parts[group3(i)][0])), a: on * seg(t, 3.7 + i * 0.02, 0.4)});
    const cuts = [0, ...parts.map((p) => p[2])];
    cuts.forEach((c, j) => plates.push({x: j === 0 ? x(0) - 130 : j === parts.length ? x(23) + 140 : (x(c - 1) + x(c)) / 2, h: 430, w: 320, c: GOLD, gate: true, a: on * seg(t, 5.2, 0.4)}));
    plates.forEach((p) => p.lit = near(p, sparks, p.gate ? 60 : 70));
    const cam = {f: 2600, yaw: keys([[3.6, 0.8], [6, 0.56], [9, 0.62]], t), pitch: 0.13, dist: 3500, cy: 520};
    g.draw(cam, plates, sparks, {floor: -185});
    parts.forEach(([, a, b], j) => { const p = g.project(cam, (x(a) + x(b - 1)) / 2, -190, 120), k = seg(t, 4.4 + j * 0.5, 0.5) * on; icons[j].draw({drawn: k, a: k, x: p[0], y: 748}); Object.assign(labels[j].style, {left: `${p[0]}px`, top: "800px", opacity: k}); });
    const up = seg(t, 8.6, 0.9, E.out) * (1 - seg(t, 19.5, 0.4, E.in));
    phone.el.style.opacity = up; phone.draw(clamp(t, 8.8, 20.2), {x: 960, y: 650 + (1 - up) * 760, ry: lerp(-16, 0, up) + Math.sin(t * 0.6) * 1.5, s: lerp(0.94, 1, up)});
    shot.el.style.opacity = seg(t, 19.7, 0.3, E.lin); if (t > 19.6) shot.draw(Math.max(t, 19.8));
    s.draw(t); all(caps, t); t1.draw(t);
  };
});

// ---------------------------------------------------------------- 14b. the iPhone, filmed on itself
if (FOOTAGE.iphone) scene("iphone", 28, "wipe", (el, cue) => {
  const ip = UIDS[3], pi = UIDS[5], mac = UIDS[4];  // their uids on subnet 733, as the app colours them
  const say = [
    new Words(el, "And the iPhone.", {x: 120, y: 250, w: 1000, size: 130, at: 0.3, out: 4.3, step: 0.06, tint: {iPhone: ip}}),
    new Words(el, "Filmed on an iPhone 15. First, the app says what this is: a demo on the test network, with nothing to earn.", {x: 126, y: 430, w: 900, size: 40, body: true, at: 1, out: 4.3, step: 0.02}),
    new Words(el, "Two taps to join.", {x: 120, y: 250, w: 1000, size: 120, at: 4.6, out: 11.8, step: 0.06}),
    new Words(el, "It measures its speed, then downloads only its 13 layers: 570 MB, not the whole model.", {x: 126, y: 420, w: 900, size: 40, body: true, at: 5.4, out: 11.8, step: 0.02}),
    new Words(el, "Then it answers.", {x: 120, y: 250, w: 1000, size: 120, at: 12.2, out: 19.4, step: 0.06}),
    new Words(el, "Every flash is a word crossing the iPhone's layers, in its own GPU.", {x: 126, y: 420, w: 900, size: 40, body: true, at: 13, out: 19.4, step: 0.02}),
    new Words(el, "One model,\nthree devices.", {x: 120, y: 200, w: 1000, size: 120, at: 19.8, out: 27.6, step: 0.06, tint: {three: C.gold}}),
    new Words(el, "iPhone: layers 1 to 13.\nRaspberry Pi: layer 14.\nMac: 15 to 24, and the words.", {x: 126, y: 500, w: 900, size: 44, body: true, at: 20.8, out: 27.6, step: 0.04, tint: {iPhone: ip, Raspberry: pi, Pi: pi, Mac: mac}})];
  const phone = new Phone(el, "iphone", [[0.6, "open", 0], [1, "notice", 0], [3.4, "notice", 3.4], [4.4, "join", -2.3], [5.6, "join", 0], [11.6, "ready", -1], [12.6, "ready", 0], [13.6, "work", 0], [17.2, "stats", 0], [19.6, "network", -0.5], [28, "models", -0.4]]);
  const t1 = tag(el, "Time-lapse: 42 seconds in 6", 6, 11.6), t2 = tag(el, "Real time, public testnet", 12.4, 19.2, ip);
  [t1, t2].forEach((x) => Object.assign(x.el.style, {top: "880px", left: "120px"}));
  cue(0.3, "hit", 0.7); cue(0.6, "click"); cue(4.6, "tick"); cue(5.6, "click"); cue(6, "whoosh"); cue(12.6, "hit", 0.8); cue(19.8, "hit", 0.6); [20.8, 21.4, 22].forEach((t, i) => cue(t, "pop", i));
  return (t) => {
    all(say, t); t1.draw(t); t2.draw(t);
    const up = seg(t, 0, 0.9, E.out);
    phone.el.style.opacity = up; phone.draw(clamp(t, 0.6, 28), {x: 1390, y: 540 + (1 - up) * 700, ry: lerp(-26, -12, up) + Math.sin(t * 0.5) * 2, s: 1});
  };
});

// ---------------------------------------------------------------- 14c. try it: the test clients
if (FOOTAGE.clients) scene("clients", 14, "wipe", (el, cue) => {
  const dir = FOOTAGE.clients.dir, cols = [[250, "iPhone", "The BLIN app"], [800, "Mac", "The BLIN app"], [1500, "Linux and macOS", "The blin client, in a terminal"]];
  const say = [new Words(el, "Try it yourself.", {...CENTER, y: 40, size: 100, at: 0.2, step: 0.07}),
    new Words(el, "Test versions, free, no wallet. The apps are on their way to the App Store.", {...CENTER, y: 900, size: 36, body: true, at: 6, step: 0.02}),
    new Words(el, "curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh", {...CENTER, y: 962, size: 25, body: true, at: 7.4, kind: "type", step: 0.012, color: C.gold}),
    new Words(el, "A demo on the test network: nothing to earn yet.", {...CENTER, y: 1016, size: 24, body: true, at: 9.5, step: 0.02, color: "#9DAEC4"})];
  const frames = [
    add(el, "div", "handset", `<img src="${dir}/iphone.jpeg">`, {height: 620}),
    add(el, "div", "handset mac", `<img src="${dir}/mac.jpeg" style="height:auto;width:100%">`, {width: 700, height: "auto"}),
    add(el, "div", "", `<img src="${dir}/terminal.svg" style="width:100%;display:block">`, {position: "absolute", left: 0, top: 0, width: 640, borderRadius: "14px", overflow: "hidden", boxShadow: "0 60px 140px #000C"})];
  const labels = cols.map(([, a, b]) => add(el, "div", "label", `${a}<small>${b}</small>`));
  [1, 1.8, 2.6].forEach((t, i) => cue(t, "pop", i)); cue(0.2, "hit", 0.6); cue(7.4, "tick");
  return (t) => {
    all(say, t);
    frames.forEach((f, i) => {
      const k = seg(t, 1 + i * 0.8, 0.7, E.out), [x] = cols[i];
      f.style.opacity = k; f.style.transform = `translate(${x}px, ${480 + (1 - k) * 120}px) translate(-50%, -50%) scale(${lerp(0.9, 1, k)})`;
      Object.assign(labels[i].style, {left: `${x}px`, top: "800px", opacity: seg(t, 1.4 + i * 0.8, 0.5)});
    });
  };
});

// ---------------------------------------------------------------- 15. the end
scene("close", 18, "flash", (el, cue) => {
  const g = new Glass(el), icons = ["laptop", "phone", "raspberry-pi"].map((n) => new Icon(el, n, W / 2, 360, 420, 0.7)), at = [0, 1.5, 3];
  const say = [["Every old laptop.", "laptop"], ["Every phone.", "phone"], ["Every Raspberry Pi.", "raspberry-pi"]].map(([s, c], i) => new Words(el, s, {...CENTER, y: 660, size: 170, at: at[i], out: at[i] + 1.3, step: 0.06, tint: Object.fromEntries(s.replace(".", "").split(" ").slice(1).filter((w) => w !== "old").map((w) => [w, C[c]]))}));
  say.push(new Words(el, "Every device counts.", {...CENTER, y: 150, size: 170, at: 4.5, out: 6.8, kind: "slam", step: 0.1}), new Words(el, "B L I N", {...CENTER, y: 190, size: 400, at: 8, step: 0.06, kind: "slam"}), new Words(el, "Open AI models, run by everyone.", {...CENTER, y: 610, size: 88, at: 9, step: 0.07}),
    new Words(el, "github.com/AlexLeDevDu22/BLIN", {...CENTER, y: 760, size: 58, at: 10.5, kind: "type", step: 0.025, color: C.gold}), new Words(el, "2026 Bittensor Global Hackathon. Track 1, build a subnet.", {...CENTER, y: 980, size: 30, body: true, at: 12, step: 0.02, color: "#9DAEC4"}));
  const pill = add(el, "div", "pill", "Subnet 733 on Bittensor testnet", {left: W / 2, top: 872}), dark = add(el, "div", "layer", "", {background: "#060C16"});
  at.forEach((t) => cue(t, "hit", 0.6)); cue(4.5, "hit", 0.9); cue(6, "riser", 2); cue(8, "drop"); cue(16, "end");
  const names = Object.keys(C).slice(0, 6);
  return (t) => {
    all(say, t);
    icons.forEach((ic, j) => ic.draw({drawn: seg(t, at[j], 0.5, E.io), a: t >= at[j] && t < at[j] + 1.45 ? 1 : 0, s: 1 - 0.06 * Math.exp(-(t - at[j]) * 6)}));
    const k = seg(t, 11.5, 0.5); pill.style.opacity = k; pill.style.transform = `translateX(-50%) scale(${lerp(1.4, 1, k)})`;
    const sparks = []; for (let s = 0; s < 26; s++) { const q = (t - 5 - s * 0.5) / 1.5; if (q > 0 && q < 1) sparks.push({x: lerp(-1300, 1300, q), c: WHITE, size: 200, tail: 300, a: Math.min(1, q * 8, (1 - q) * 8)}); }
    const plates = [...Array(N).keys()].map((i) => { const q = seg(t, 4.5 + noise(i) * 0.6, 0.9); return {x: line(i, lerp(46, 92, seg(t, 7.4, 1, E.io))), y: (1 - q) * 700 * (noise(i + 5) - 0.5), z: (1 - q) * 1800 * (noise(i + 60) - 0.3), h: 330, w: 240, c: rgb(C[names[i / 4 | 0]]), a: t > 4.5 ? clamp(q * 2) * lerp(1, 0.5, seg(t, 7.8, 0.6)) : 0}; });
    plates.forEach((p) => p.lit = near(p, sparks));
    g.draw({yaw: 0.5 + (t - 4.5) * 0.02, pitch: 0.13, dist: 1800, cy: lerp(640, 560, seg(t, 7.4, 1, E.io))}, plates, sparks, {floor: -185});
    dark.style.opacity = seg(t, 16.6, 1.2, E.io);
  };
});

// ---------------------------------------------------------------- the projector
const FILM = {scenes: [], cues: [], duration: 0};
const wipe = document.getElementById("wipe").getContext("2d"), flash = document.getElementById("flash");
function load() {
  let at = 0;
  for (const s of SCENES) {
    Object.assign(s, {at, el: add(document.getElementById("film"), "div", "scene")});
    s.draw = s.build(s.el, (t, kind, v = 1) => FILM.cues.push({t: +(s.at + t).toFixed(3), kind, v}));
    if (s.enter === "wipe") FILM.cues.push({t: at - 0.3, kind: "sweep", v: 1});
    if (s.enter === "zoom") FILM.cues.push({t: at - 0.3, kind: "whoosh", v: 1});
    FILM.scenes.push({id: s.id, at, d: s.d}); at += s.d;
  }
  FILM.duration = at; FILM.cues.sort((a, b) => a.t - b.t);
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
    if (s.enter === "flash" && q >= 0 && q < 0.9) white = (1 - q / 0.9) ** 2;
    if (!on) return;
    const a = s.enter === "zoom" ? 1 - seg(q, 0, 0.45) : 0, b = next?.enter === "zoom" ? seg(q, s.d - 0.28, 0.28, E.in) : 0;
    s.el.style.transform = a || b ? `scale(${1 + b * 0.5 - a * 0.16})` : ""; s.el.style.filter = a || b ? `blur(${(a + b) * 16}px)` : "";
    s.draw(q);
  });
  drawWipe(u);
  flash.style.background = C.ivory; flash.style.opacity = white;
  await Promise.all(loading);
}
